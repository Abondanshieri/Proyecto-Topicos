# Data mart PRORRIDRE (metodología Kimball)

## 1. Proceso de negocio
Atención de solicitudes de las obras (bienes y servicios) y su conversión en pedidos.

## 2. Granularidad
- `fact_oportunidad`: un ítem requerido en un proceso de selección, con su estado a la fecha de corte.
- `fact_pedido`: una orden de compra o de servicio emitida.

## 3. Dimensiones
Compartidas: `dim_tiempo`, `dim_obra`.
Oportunidad: `dim_beneficiario`, `dim_material`, `dim_modalidad`, `dim_etapa`.
Pedido: `dim_proveedor`, `dim_tipo_orden`, `dim_categoria`.

## 4. Real, derivado y estimado
| Tipo | Qué |
|---|---|
| Real (OECE/SEACE, MEF) | procesos, ítems, valores referenciales, montos y cantidades adjudicados, estados, fechas, contratos, órdenes, proveedores, obras |
| Derivado | beneficiario y su tipo (lo que declara el nombre oficial del proyecto), categoría (reglas de texto), obra de la orden (texto o número de meta, ver `asignacion_obra`), probabilidad (tasa histórica), fecha de cierre estimada (mediana histórica; en las abiertas, condicionada al tiempo transcurrido), cierre de las perdidas (fin de convocatoria) |
| Estimado | `monto_estimado`: solo en solicitudes abiertas que SEACE publica en cero |

No hay datos aleatorios ni inventados. `origen_monto` dice de dónde sale `monto_base`:
`REFERENCIAL`, `ADJUDICADO` (referencial en cero), `ESTIMADO` o `SIN_BASE` (queda vacío).

## 5. Estimación del monto
Referencias: ítems aprobados con monto adjudicado, del mismo objeto y la misma medida
(cantidad 1: mediana del monto; cantidad mayor: mediana del precio unitario × cantidad, sin
mezclar unidades físicas). Se usa el primer nivel con al menos 3 comparables: material y
modalidad, material, categoría y modalidad, categoría, modalidad (solo montos globales).
Quedan `metodo_estimacion` y `n_comparables`. La prueba dejando fuera cada proceso
adjudicado está en `salida/validacion_estimacion.csv`; el error es alto (sobre todo en
servicios de monto global), así que el monto es orientativo.

## 6. Ejecución
    python -X utf8 etl.py
    psql -d prorridre_dwh -v ON_ERROR_STOP=1 -f sql/01_ddl.sql -f sql/02_carga.sql -f sql/03_kpis.sql
    bash probar_carga.sh    # alternativa: PostgreSQL temporal, guarda la evidencia

`sql/03_kpis.sql` incluye `dwh.v_estimacion_montos`, que recalcula las estimaciones en SQL;
`probar_carga.sh` falla si alguna difiere de la del ETL.

## 7. Estado
La carga se probó en PostgreSQL. La aplicación conectada al data mart está en `../app/`.

El PDF de entrega, con los dos diagramas estrella y las figuras, se genera desde
`../entrega/` con `python -X utf8 generar_pdf.py` (requiere Google Chrome y los datos crudos
de `../datos_reales/`).
