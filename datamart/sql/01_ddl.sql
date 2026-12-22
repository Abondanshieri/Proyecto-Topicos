-- Data mart PRORRIDRE (Kimball): dos estrellas con dimensiones compartidas (tiempo y obra)
DROP SCHEMA IF EXISTS dwh CASCADE;
CREATE SCHEMA dwh;

CREATE TABLE dwh.dim_tiempo (
  sk_fecha INT PRIMARY KEY, fecha DATE, anio INT, trimestre INT, mes INT,
  nombre_mes TEXT, anio_mes TEXT, dia INT, nombre_dia TEXT);

CREATE TABLE dwh.dim_obra (
  sk_obra INT PRIMARY KEY, cui TEXT, nombre TEXT NOT NULL, provincia TEXT, distrito TEXT,
  costo_actualizado NUMERIC(16,2), avance_fisico NUMERIC(6,2), pim_anio NUMERIC(16,2),
  devengado_anio NUMERIC(16,2), origen TEXT);

CREATE TABLE dwh.dim_beneficiario (
  sk_beneficiario INT PRIMARY KEY, nombre TEXT NOT NULL, tipo TEXT, provincia TEXT,
  distrito TEXT, habitantes INT, origen TEXT);

CREATE TABLE dwh.dim_material (
  sk_material INT PRIMARY KEY, codigo_cubso TEXT, descripcion TEXT NOT NULL,
  categoria TEXT, objeto TEXT, origen TEXT);

CREATE TABLE dwh.dim_modalidad (sk_modalidad INT PRIMARY KEY, modalidad TEXT NOT NULL, origen TEXT);
CREATE TABLE dwh.dim_etapa (sk_etapa INT PRIMARY KEY, etapa TEXT NOT NULL, grupo TEXT NOT NULL, origen TEXT);
CREATE TABLE dwh.dim_proveedor (sk_proveedor INT PRIMARY KEY, ruc TEXT, razon_social TEXT NOT NULL, tipo_persona TEXT, origen TEXT);
CREATE TABLE dwh.dim_tipo_orden (sk_tipo_orden INT PRIMARY KEY, tipo_orden TEXT, tipo_contratacion TEXT, estado TEXT, origen TEXT);
CREATE TABLE dwh.dim_categoria (sk_categoria INT PRIMARY KEY, categoria TEXT NOT NULL, origen TEXT);

-- Grano: un ítem requerido en un proceso de selección (solicitud de atención de la obra).
-- monto_base = referencial publicado; si SEACE publica cero, el adjudicado; si sigue abierta,
-- el estimado con solicitudes comparables ya adjudicadas. NULL = no hay base para estimar.
CREATE TABLE dwh.fact_oportunidad (
  sk_oportunidad INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  sk_fecha_publicacion INT NOT NULL REFERENCES dwh.dim_tiempo,
  sk_fecha_cierre_estimada INT NOT NULL REFERENCES dwh.dim_tiempo,
  sk_fecha_cierre INT NOT NULL REFERENCES dwh.dim_tiempo,
  sk_obra INT NOT NULL REFERENCES dwh.dim_obra,
  sk_beneficiario INT NOT NULL REFERENCES dwh.dim_beneficiario,
  sk_material INT NOT NULL REFERENCES dwh.dim_material,
  sk_modalidad INT NOT NULL REFERENCES dwh.dim_modalidad,
  sk_etapa INT NOT NULL REFERENCES dwh.dim_etapa,
  nomenclatura TEXT, id_item TEXT, unidad TEXT, cantidad NUMERIC(14,2),
  monto_referencial NUMERIC(14,2), cantidad_adjudicada NUMERIC(14,2), monto_adjudicado NUMERIC(14,2),
  monto_estimado NUMERIC(14,2), monto_base NUMERIC(14,2),
  origen_monto TEXT NOT NULL CHECK (origen_monto IN ('REFERENCIAL','ADJUDICADO','ESTIMADO','SIN_BASE')),
  monto_es_estimado SMALLINT NOT NULL, metodo_estimacion TEXT, n_comparables INT,
  probabilidad NUMERIC(5,2), monto_pipeline_ponderado NUMERIC(14,2),
  es_abierta SMALLINT, es_estancada SMALLINT, es_aprobada SMALLINT, es_perdida SMALLINT,
  es_cerrada SMALLINT, cierre_aproximado SMALLINT, dias_hasta_adjudicacion INT, dias_ciclo INT,
  CHECK (monto_es_estimado = (origen_monto = 'ESTIMADO')::int),
  CHECK (monto_es_estimado = 0 OR (es_abierta = 1 AND monto_estimado IS NOT NULL AND n_comparables >= 3)),
  CHECK ((monto_base IS NULL) = (origen_monto = 'SIN_BASE')));

-- Grano: una orden de compra o de servicio emitida
CREATE TABLE dwh.fact_pedido (
  sk_pedido INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  sk_fecha_emision INT NOT NULL REFERENCES dwh.dim_tiempo,
  sk_proveedor INT NOT NULL REFERENCES dwh.dim_proveedor,
  sk_tipo_orden INT NOT NULL REFERENCES dwh.dim_tipo_orden,
  sk_categoria INT NOT NULL REFERENCES dwh.dim_categoria,
  sk_obra INT NOT NULL REFERENCES dwh.dim_obra,
  asignacion_obra TEXT, numero_orden TEXT, descripcion TEXT, monto NUMERIC(14,2),
  monto_vigente NUMERIC(14,2), es_anulada SMALLINT, cantidad_ordenes SMALLINT);
