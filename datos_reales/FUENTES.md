# Fuentes de datos (2018 a 2026, descargadas el 2026-12-22)

| Archivo | Fuente pública | Contenido |
|---|---|---|
| `seace_procesos/` | OECE, Contrataciones Abiertas (OCDS, CC BY 4.0): https://contratacionesabiertas.oece.gob.pe/descargas (archivos anuales vía https://data.open-contracting.org/en/publication/135) | Procesos de selección de PRORRIDRE |
| `oece_ordenes_compra_servicio_2018_2026.csv` | CONOSCE: https://conosce.osce.gob.pe/buscador/assets/67ae6c4a/reportes/ordenes/ | Órdenes de compra y servicio, RUC 20199860551 |
| `mef_inversiones.csv` | MEF Datos Abiertos: https://fs.datosabiertos.mef.gob.pe/datastorefiles/DETALLE_INVERSIONES.csv | Proyectos de inversión de PRORRIDRE |
| `mef_gasto_2026_parcial.csv` | MEF: .../2026-Gasto-Mensual.csv | **Parcial** (638 filas, descarga cortada). Solo se usa para relacionar meta y proyecto; no sirve para totales de presupuesto |

## Limitaciones
- Órdenes sin registros de PRORRIDRE en la fuente o sin cargar: 2018-01, 06 y 08 a 12; 2019-01, 06 y 08 a 12; 2021-09 a 12; 2022-05 a 12; 2024-08 y 09; 2025-02 y 03; 2026-07 en adelante. No se rellenan.
- Los archivos de órdenes de septiembre a diciembre de 2019 se descargaron pero no se cargaron.
- El archivo de diciembre 2026 del portal repetía el de diciembre 2025: las filas idénticas se eliminan en el ETL.
- SEACE publica en cero el monto de los procesos aún convocados.
- Las descripciones de las órdenes vienen cortadas a unos 100 caracteres.
- Estos CSV conservan nombres y RUC de personas naturales tal como se publican. El data mart los anonimiza; no subir esta carpeta a un repositorio público.

## Cómo entran datos nuevos
En el sistema, «Actualizar datos» abre el portal, recibe el ZIP «CSV» de procesos o el Excel de órdenes y vuelve a ejecutar el ETL (`datamart/importar.py`).
