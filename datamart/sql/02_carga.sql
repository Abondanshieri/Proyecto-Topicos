-- Ejecutar con psql desde la carpeta datamart:  psql -d <base> -v ON_ERROR_STOP=1 -f sql/01_ddl.sql -f sql/02_carga.sql
\encoding UTF8
BEGIN;
\copy dwh.dim_tiempo (sk_fecha,fecha,anio,trimestre,mes,nombre_mes,anio_mes,dia,nombre_dia) FROM 'salida/dim_tiempo.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.dim_obra (sk_obra,cui,nombre,provincia,distrito,costo_actualizado,avance_fisico,pim_anio,devengado_anio,origen) FROM 'salida/dim_obra.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.dim_beneficiario (sk_beneficiario,nombre,tipo,provincia,distrito,habitantes,origen) FROM 'salida/dim_beneficiario.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.dim_material (sk_material,codigo_cubso,descripcion,categoria,objeto,origen) FROM 'salida/dim_material.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.dim_modalidad (sk_modalidad,modalidad,origen) FROM 'salida/dim_modalidad.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.dim_etapa (sk_etapa,etapa,grupo,origen) FROM 'salida/dim_etapa.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.dim_proveedor (sk_proveedor,ruc,razon_social,tipo_persona,origen) FROM 'salida/dim_proveedor.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.dim_tipo_orden (sk_tipo_orden,tipo_orden,tipo_contratacion,estado,origen) FROM 'salida/dim_tipo_orden.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.dim_categoria (sk_categoria,categoria,origen) FROM 'salida/dim_categoria.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.fact_oportunidad (sk_fecha_publicacion,sk_fecha_cierre_estimada,sk_fecha_cierre,sk_obra,sk_beneficiario,sk_material,sk_modalidad,sk_etapa,nomenclatura,id_item,unidad,cantidad,monto_referencial,cantidad_adjudicada,monto_adjudicado,monto_estimado,monto_base,origen_monto,monto_es_estimado,metodo_estimacion,n_comparables,probabilidad,monto_pipeline_ponderado,es_abierta,es_estancada,es_aprobada,es_perdida,es_cerrada,cierre_aproximado,dias_hasta_adjudicacion,dias_ciclo) FROM 'salida/fact_oportunidad.csv' WITH (FORMAT csv, HEADER true)
\copy dwh.fact_pedido (sk_fecha_emision,sk_proveedor,sk_tipo_orden,sk_categoria,sk_obra,asignacion_obra,numero_orden,descripcion,monto,monto_vigente,es_anulada,cantidad_ordenes) FROM 'salida/fact_pedido.csv' WITH (FORMAT csv, HEADER true)
COMMIT;
