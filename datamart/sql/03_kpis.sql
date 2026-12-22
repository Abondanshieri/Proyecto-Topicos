-- KPI 1: monto ponderado del pipeline por mes de cierre estimado
CREATE OR REPLACE VIEW dwh.v_kpi1_pipeline AS
SELECT t.anio_mes, m.categoria, b.tipo AS tipo_beneficiario, e.etapa,
       count(*) AS solicitudes, sum(f.monto_base) AS monto_base,
       sum(f.monto_pipeline_ponderado) AS monto_ponderado, sum(f.monto_es_estimado) AS con_monto_estimado,
       count(*) FILTER (WHERE f.monto_base IS NULL) AS sin_monto
FROM dwh.fact_oportunidad f
JOIN dwh.dim_tiempo t ON t.sk_fecha = f.sk_fecha_cierre_estimada
JOIN dwh.dim_material m USING (sk_material)
JOIN dwh.dim_beneficiario b USING (sk_beneficiario)
JOIN dwh.dim_etapa e USING (sk_etapa)
WHERE f.es_abierta = 1 AND f.es_estancada = 0
GROUP BY 1, 2, 3, 4;

-- KPI 2: tasa de conversión (aprobadas / cerradas)
CREATE OR REPLACE VIEW dwh.v_kpi2_conversion AS
SELECT t.anio, t.anio_mes, b.tipo AS tipo_beneficiario, b.provincia, m.categoria,
       sum(f.es_aprobada) AS aprobadas, sum(f.es_perdida) AS perdidas,
       round(100.0 * sum(f.es_aprobada) / nullif(sum(f.es_cerrada), 0), 1) AS tasa_conversion
FROM dwh.fact_oportunidad f
JOIN dwh.dim_tiempo t ON t.sk_fecha = f.sk_fecha_cierre
JOIN dwh.dim_material m USING (sk_material)
JOIN dwh.dim_beneficiario b USING (sk_beneficiario)
WHERE f.es_cerrada = 1
GROUP BY 1, 2, 3, 4, 5;

-- KPI 3: días desde la convocatoria hasta la firma del contrato
CREATE OR REPLACE VIEW dwh.v_kpi3_ciclo AS
SELECT t.anio_mes, o.nombre AS obra, m.categoria, b.tipo AS tipo_beneficiario,
       count(f.dias_ciclo) AS contratos,
       sum(f.dias_ciclo) AS suma_dias, round(avg(f.dias_ciclo), 1) AS dias_promedio,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY f.dias_ciclo) AS dias_mediana
FROM dwh.fact_oportunidad f
JOIN dwh.dim_tiempo t ON t.sk_fecha = f.sk_fecha_cierre
JOIN dwh.dim_obra o USING (sk_obra)
JOIN dwh.dim_material m USING (sk_material)
JOIN dwh.dim_beneficiario b USING (sk_beneficiario)
WHERE f.dias_ciclo IS NOT NULL
GROUP BY 1, 2, 3, 4;

-- Apoyo: gasto en pedidos (órdenes) por mes, obra y categoría
CREATE OR REPLACE VIEW dwh.v_pedidos_mensual AS
SELECT t.anio_mes, o.nombre AS obra, c.categoria, sum(f.cantidad_ordenes) AS ordenes,
       sum(f.monto_vigente) AS monto_vigente, sum(f.es_anulada) AS anuladas
FROM dwh.fact_pedido f
JOIN dwh.dim_tiempo t ON t.sk_fecha = f.sk_fecha_emision
JOIN dwh.dim_obra o USING (sk_obra)
JOIN dwh.dim_categoria c USING (sk_categoria)
GROUP BY 1, 2, 3;

-- Verificación del estimador: recalcula en SQL, solo desde los hechos cargados, el monto de cada
-- solicitud abierta publicada en cero y lo compara con el que dejó el ETL.
CREATE OR REPLACE VIEW dwh.v_estimacion_montos AS
WITH h AS (
  SELECT f.*, m.categoria, m.objeto
  FROM dwh.fact_oportunidad f JOIN dwh.dim_material m USING (sk_material)),
objetivo AS (
  SELECT h.*, CASE WHEN cantidad <= 1 THEN 'GLOBAL'
                   WHEN unidad IN ('Unidad', 'Servicio') THEN 'GENERICA' ELSE unidad END AS medida
  FROM h WHERE es_abierta = 1 AND monto_referencial = 0),
adjudicada AS (
  SELECT h.*, CASE WHEN cantidad_adjudicada <= 1 THEN 'GLOBAL'
                   WHEN unidad IN ('Unidad', 'Servicio') THEN 'GENERICA' ELSE unidad END AS medida
  FROM h WHERE es_aprobada = 1 AND monto_adjudicado > 0),
nivel (orden, metodo, por_material, por_categoria, por_modalidad) AS (
  VALUES (1, 'MATERIAL_MODALIDAD', true, false, true), (2, 'MATERIAL', true, false, false),
         (3, 'CATEGORIA_MODALIDAD', false, true, true), (4, 'CATEGORIA', false, true, false),
         (5, 'MODALIDAD', false, false, true)),
candidato AS (
  SELECT o.sk_oportunidad, n.orden, n.metodo, count(*) AS n,
         CASE WHEN o.medida = 'GLOBAL'
              THEN percentile_cont(0.5) WITHIN GROUP (ORDER BY a.monto_adjudicado::float8)
              ELSE percentile_cont(0.5) WITHIN GROUP (ORDER BY a.monto_adjudicado::float8 / a.cantidad_adjudicada::float8)
                   * o.cantidad::float8
         END AS monto
  FROM objetivo o
  CROSS JOIN nivel n
  JOIN adjudicada a ON a.objeto = o.objeto AND a.medida = o.medida
       AND (NOT n.por_material OR a.sk_material = o.sk_material)
       AND (NOT n.por_categoria OR (a.categoria = o.categoria
            AND o.categoria NOT IN ('Otros', 'Sin detalle (solo nombre de obra)')))
       AND (NOT n.por_modalidad OR a.sk_modalidad = o.sk_modalidad)
       AND (n.metodo <> 'MODALIDAD' OR o.medida = 'GLOBAL')
  GROUP BY o.sk_oportunidad, o.medida, o.cantidad, n.orden, n.metodo
  HAVING count(*) >= 3),
elegido AS (SELECT DISTINCT ON (sk_oportunidad) * FROM candidato ORDER BY sk_oportunidad, orden)
SELECT o.sk_oportunidad, o.nomenclatura, o.unidad, o.cantidad, o.es_estancada,
       o.metodo_estimacion, o.n_comparables, o.monto_estimado,
       coalesce(e.metodo, 'SIN_BASE') AS metodo_sql, coalesce(e.n, 0) AS n_sql,
       round(e.monto::numeric, 2) AS monto_sql,
       (o.metodo_estimacion = coalesce(e.metodo, 'SIN_BASE') AND o.n_comparables = coalesce(e.n, 0)
        AND (o.monto_estimado IS NULL) = (e.monto IS NULL)
        AND coalesce(abs(o.monto_estimado - e.monto::numeric), 0) <= 0.01) AS coincide
FROM objetivo o LEFT JOIN elegido e USING (sk_oportunidad);

-- Resumen para verificar la carga
SELECT round(100.0 * sum(es_aprobada) / sum(es_cerrada), 1) AS conversion_pct,
       round(avg(dias_ciclo), 1) AS ciclo_promedio,
       sum(monto_pipeline_ponderado) AS pipeline_ponderado
FROM dwh.fact_oportunidad;
SELECT count(*) AS pedidos, sum(monto_vigente) AS monto_vigente FROM dwh.fact_pedido;
