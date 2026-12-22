#!/usr/bin/env bash
# Carga el data mart en una instancia PostgreSQL TEMPORAL (no toca el servidor instalado)
# y guarda la salida real de psql en ../entrega/evidencia/.
# Uso (Git Bash): bash probar_carga.sh
set -euo pipefail
cd "$(dirname "$0")"
PG="${PG_BIN:-/d/Programs/PostgreSQL/17/bin}"
PUERTO="${PG_PUERTO:-5499}"
TMPD="$(mktemp -d)"
EVID=../entrega/evidencia
mkdir -p "$EVID"
export PGCLIENTENCODING=UTF8 LANG=C LC_MESSAGES=C PGOPTIONS='-c lc_messages=C'

"$PG/initdb" -D "$TMPD/datos" -U postgres -A trust -E UTF8 --locale=C >"$TMPD/initdb.log"
"$PG/pg_ctl" -D "$TMPD/datos" -o "-p $PUERTO -c listen_addresses=127.0.0.1" -l "$TMPD/pg.log" -w start >/dev/null
trap '"$PG/pg_ctl" -D "$TMPD/datos" -m fast -w stop >/dev/null; rm -rf "$TMPD"' EXIT

P=("$PG/psql" -X -h 127.0.0.1 -p "$PUERTO" -U postgres -v ON_ERROR_STOP=1)
"${P[@]}" -d postgres -q -c "CREATE DATABASE prorridre_dwh"
D=("${P[@]}" -d prorridre_dwh)

{ "${D[@]}" -c "SELECT version()"; "${D[@]}" -f sql/01_ddl.sql -f sql/02_carga.sql; } >"$EVID/01_creacion_y_carga.txt" 2>&1

{
  "${D[@]}" -c "\dt dwh.*"
  "${D[@]}" -c "SELECT table_name AS tabla, (xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM dwh.%I', table_name), false, true, '')))[1]::text::int AS filas FROM information_schema.tables WHERE table_schema='dwh' AND table_type='BASE TABLE' ORDER BY 1"
  "${D[@]}" -c "\d dwh.fact_oportunidad"
} >"$EVID/02_tablas_creadas.txt" 2>&1

{
  "${D[@]}" -f sql/03_kpis.sql
  "${D[@]}" -c "SELECT sum(solicitudes) AS solicitudes, sum(monto_base) AS monto_base, sum(monto_ponderado) AS monto_ponderado, sum(con_monto_estimado) AS con_monto_estimado, sum(sin_monto) AS sin_monto FROM dwh.v_kpi1_pipeline"
  "${D[@]}" -c "SELECT tipo_beneficiario, sum(aprobadas) AS aprobadas, sum(perdidas) AS perdidas, round(100.0*sum(aprobadas)/nullif(sum(aprobadas)+sum(perdidas),0),1) AS conversion_pct FROM dwh.v_kpi2_conversion GROUP BY 1 ORDER BY 1"
  "${D[@]}" -c "SELECT count(dias_ciclo) AS contratos, round(avg(dias_ciclo),1) AS promedio, percentile_cont(0.5) WITHIN GROUP (ORDER BY dias_ciclo) AS mediana FROM dwh.fact_oportunidad"
  "${D[@]}" -c "SELECT t.anio, count(*) AS ordenes, sum(f.monto_vigente) AS monto_vigente FROM dwh.fact_pedido f JOIN dwh.dim_tiempo t ON t.sk_fecha=f.sk_fecha_emision GROUP BY 1 ORDER BY 1"
} >"$EVID/03_kpis.txt" 2>&1

{
  "${D[@]}" -c "SELECT nomenclatura, unidad, cantidad, es_estancada AS detenida, metodo_estimacion AS metodo_etl, n_comparables AS n_etl, monto_estimado AS monto_etl, metodo_sql, n_sql, monto_sql, coincide FROM dwh.v_estimacion_montos ORDER BY es_estancada, sk_oportunidad"
  "${D[@]}" -c "SELECT count(*) AS abiertas_en_cero, count(monto_estimado) AS estimadas, count(*) FILTER (WHERE monto_estimado IS NULL) AS sin_base, count(*) FILTER (WHERE NOT coincide) AS diferencias FROM dwh.v_estimacion_montos"
  "${D[@]}" -c "DO \$\$ BEGIN IF EXISTS (SELECT 1 FROM dwh.v_estimacion_montos WHERE NOT coincide) THEN RAISE EXCEPTION 'El recalculo en SQL no coincide con el ETL'; END IF; END \$\$"
} >"$EVID/04_estimacion.txt" 2>&1

# Cifras de los tres KPI calculadas por PostgreSQL, para compararlas con CSV, API y PDF
"${D[@]}" -t -A -c "SELECT json_build_object(
  'pipeline', (SELECT json_build_object('items', count(*), 'base', sum(monto_base), 'ponderado', sum(monto_pipeline_ponderado),
               'estimados', sum(monto_es_estimado), 'sin_monto', count(*) FILTER (WHERE monto_base IS NULL))
               FROM dwh.fact_oportunidad WHERE es_abierta = 1 AND es_estancada = 0),
  'estancados', (SELECT json_build_object('items', count(*), 'base', sum(monto_base)) FROM dwh.fact_oportunidad WHERE es_estancada = 1),
  'conversion', (SELECT json_build_object('aprobadas', sum(es_aprobada), 'cerradas', sum(es_cerrada),
               'tasa', round(100.0 * sum(es_aprobada) / sum(es_cerrada), 1)) FROM dwh.fact_oportunidad),
  'ciclo', (SELECT json_build_object('n', count(dias_ciclo), 'promedio', round(avg(dias_ciclo), 1),
               'mediana', percentile_cont(0.5) WITHIN GROUP (ORDER BY dias_ciclo)) FROM dwh.fact_oportunidad))" >"$EVID/05_cifras_kpi.json"

echo "Carga correcta. Evidencia en $EVID"
