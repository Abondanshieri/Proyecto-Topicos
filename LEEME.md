# Evidencia 02 — Data Mart PRORRIDRE (metodología Kimball)

Tópicos de Sistemas de Información II — UNA Puno.

## Contenido

| Qué | Dónde |
|---|---|
| **Informe formal del producto final (PDF)** | `entrega/informe/Informe_Producto_Final_PRORRIDRE.pdf` (se regenera con `python -X utf8 entrega/informe/generar_informe.py`) |
| Documento de la Evidencia 02 (PDF) | `entrega/Evidencia02_DataMart_PRORRIDRE.pdf` |
| ETL, scripts SQL y tablas del data mart | `datamart/` (ver su `README.md`) |
| Evidencia de la carga en PostgreSQL | `entrega/evidencia/` |
| Aplicación conectada al data mart | `app/` |
| Origen de los datos | `datos_reales/FUENTES.md` |

## Cargar el data mart en PostgreSQL

Desde la carpeta `datamart/`, con una base vacía llamada `prorridre_dwh`:

    createdb -U postgres prorridre_dwh
    psql -U postgres -d prorridre_dwh -v ON_ERROR_STOP=1 -f sql/01_ddl.sql -f sql/02_carga.sql -f sql/03_kpis.sql

## Abrir la aplicación

Requiere Python 3.10 o superior.

    pip install -r app/backend/requirements.txt
    python app/backend/run_server.py

Abrir <http://127.0.0.1:8000>. La API exige sesión (cabecera `Authorization: Bearer`); la red solo la ven los perfiles Directivo y TI Admin. La clave de firma sale de la variable `PRORRIDRE_SECRET` o de `app/backend/.secreto`, que se crea sola y no se versiona. Una instalación nueva no trae cuentas: crear la primera con **Crear cuenta**.

Prueba de acceso y contraseñas (usa una base temporal): `python -X utf8 app/backend/prueba_seguridad.py`.
 En el paquete ZIP, **Entrar** con los datos de `ACCESO.txt`;
en una copia del repositorio, usar **Crear cuenta**.

## Datos

Las tablas ya transformadas y anonimizadas están en `datamart/salida/`.

El paquete ZIP incluye además dos cosas que **no** están en el repositorio:

| Qué | Dónde |
|---|---|
| Archivos crudos descargados | `datos_reales/` |
| Base de la aplicación, con el inventario de la red institucional y una sola cuenta de acceso | `app/backend/prorridre.db` |
| Usuario y contraseña de esa cuenta | `ACCESO.txt` |

Contienen nombres y RUC de personas naturales y direcciones de la red institucional:
compartirlos solo con quien deba evaluar el trabajo y no publicarlos.

Con los archivos crudos se puede repetir la transformación (desde `datamart/`):

    python -X utf8 etl.py

Sin la base de la aplicación (copia obtenida solo del repositorio), la sección **Red** aparece vacía.
