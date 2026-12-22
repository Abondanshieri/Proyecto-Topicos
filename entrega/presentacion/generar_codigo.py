"""Genera codigo.js (visor de código de la presentación) desde los archivos reales del proyecto.

Ejecutar tras cambiar el código:  python -X utf8 generar_codigo.py
Los tramos resaltados se ubican por texto, no por número de línea: si un texto deja de existir, falla.
"""
import html
import json
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
ARCHIVOS = {
    "ddl": "datamart/sql/01_ddl.sql",
    "carga": "datamart/sql/02_carga.sql",
    "kpis": "datamart/sql/03_kpis.sql",
    "etl": "datamart/etl.py",
    "importar": "datamart/importar.py",
    "api": "app/backend/routes/kpi_routes.py",
}
TEXTO = {k: (RAIZ / v).read_text(encoding="utf-8").splitlines() for k, v in ARCHIVOS.items()}

PALABRAS = {
    "py": "def class return for in if elif else and or not import from with as None True False lambda try except raise yield global continue",
    "sql": "SELECT FROM WHERE JOIN ON USING GROUP BY ORDER CREATE OR REPLACE VIEW TABLE SCHEMA DROP AS AND NOT NULL "
           "REFERENCES PRIMARY KEY CHECK INT TEXT NUMERIC SMALLINT FILTER CASE WHEN THEN ELSE END IS IN WITH DISTINCT "
           "LIMIT OFFSET HAVING LEFT CROSS BEGIN COMMIT VALUES IF EXISTS CASCADE",
}


def colorear(linea, idioma):
    comentario = r"#.*" if idioma == "py" else r"--.*"
    patron = (rf"(?P<s>\"[^\"\n]*\"|'[^'\n]*')|(?P<c>{comentario})"
              rf"|(?P<k>\b(?:{'|'.join(PALABRAS[idioma].split())})\b)|(?P<n>\b\d[\d_.]*\b)")
    sale, fin = "", 0
    for m in re.finditer(patron, linea):
        sale += html.escape(linea[fin:m.start()]) + f"<i class={m.lastgroup}>{html.escape(m[0])}</i>"
        fin = m.end()
    return sale + html.escape(linea[fin:])


def tramo(archivo, desde, hasta=None, n=1):
    """Líneas (desde 1) a resaltar: de la línea que contiene `desde` a la que contiene `hasta`, o n líneas."""
    lineas = TEXTO[archivo]
    a = next((i for i, x in enumerate(lineas) if desde in x), None)
    assert a is not None, f"{archivo}: no está «{desde}»"
    if hasta is None:
        return [a + 1, a + n]
    b = next((i for i in range(a, len(lineas)) if hasta in lineas[i]), None)
    assert b is not None, f"{archivo}: no está «{hasta}» después de «{desde}»"
    return [a + 1, b + 1]


def v(archivo, nombre, puntos, *tramos, tabla=None, pregunta=None):
    return {"a": archivo, "t": nombre, "p": puntos, "r": [tramo(archivo, *x) for x in tramos],
            "tabla": tabla, "q": pregunta}


# Salidas tomadas de entrega/evidencia/03_kpis.txt (PostgreSQL 17): se leen del archivo, no se copian a mano
EVID = (RAIZ / "entrega/evidencia/03_kpis.txt").read_text(encoding="utf-8-sig").splitlines()


def salida(titulo, primera):
    """Tabla de psql cuya cabecera empieza por `primera`."""
    i = next(i for i, x in enumerate(EVID) if x.split("|")[0].strip() == primera)
    filas = []
    for x in EVID[i + 2:]:
        if x.startswith("("):
            break
        filas.append([c.strip() for c in x.split("|")])
    return {"titulo": titulo, "cab": [c.strip() for c in EVID[i].split("|")], "filas": filas}


RESUMEN = salida("Salida en PostgreSQL", "conversion_pct")
KPI1 = salida("SELECT sobre v_kpi1_pipeline (totales)", "solicitudes")
KPI2 = salida("Conversión por tipo de beneficiario", "tipo_beneficiario")
KPI3 = salida("Ciclo en PostgreSQL", "contratos")

CONSULTA_KPI = v("kpis", "Los 3 KPI en una consulta", [
    "Esta consulta saca los tres indicadores directo de la tabla de hechos.",
    "Conversión: aprobadas ÷ cerradas. Ciclo: promedio de días_ciclo. Pipeline: suma del monto ponderado."],
    ("-- Resumen para verificar", "FROM dwh.fact_pedido;"), tabla=RESUMEN,
    pregunta=["¿Dónde está el KPI en la base de datos?",
              "En 03_kpis.sql: una vista por KPI (v_kpi1, v_kpi2, v_kpi3) y esta consulta de resumen."])

V_KPI1 = v("kpis", "KPI 1 en la base", [
    "Vista v_kpi1_pipeline: suma monto × probabilidad de lo que sigue en curso.",
    "es_abierta = 1 y es_estancada = 0: lo cerrado y lo detenido no entra.",
    "Se puede cortar por mes, material, tipo de beneficiario y etapa."],
    ("-- KPI 1:", "GROUP BY 1, 2, 3, 4;"), tabla=KPI1,
    pregunta=["¿Qué es una vista?", "Una consulta guardada con nombre: no copia datos, los calcula al pedirlos."])
V_KPI2 = v("kpis", "KPI 2 en la base", [
    "Vista v_kpi2_conversion: 100 × aprobadas ÷ cerradas.",
    "nullif evita dividir entre cero.",
    "Solo entran las cerradas (es_cerrada = 1), fechadas por su cierre."],
    ("-- KPI 2:", "GROUP BY 1, 2, 3, 4, 5;"), tabla=KPI2,
    pregunta=["¿Por qué no se divide entre todas las solicitudes?",
              "Las abiertas todavía no tienen resultado: meterlas bajaría la tasa sin motivo."])
V_KPI3 = v("kpis", "KPI 3 en la base", [
    "Vista v_kpi3_ciclo: promedio y mediana de dias_ciclo.",
    "percentile_cont(0.5) es la mediana.",
    "Solo cuentan las solicitudes con contrato firmado."],
    ("-- KPI 3:", "GROUP BY 1, 2, 3, 4;"), tabla=KPI3,
    pregunta=["¿Por qué promedio y mediana?", "Unos pocos procesos muy largos suben el promedio; la mediana no se mueve tanto."])

GRUPOS = ('grupos = {"CONVOCADO"', '"CANCELADO": "PERDIDA"')

DIAPOS = [
    [v("ddl", "Todo el modelo", ["El esquema dwh: 9 dimensiones y 2 tablas de hechos.",
        "Este archivo crea todas las tablas desde cero."], ("-- Data mart PRORRIDRE", "CREATE SCHEMA dwh;"),
        ("CREATE TABLE dwh.fact_oportunidad", None), ("CREATE TABLE dwh.fact_pedido", None))],
    [V_KPI1, V_KPI2, V_KPI3],
    [v("etl", "Cómo se leen las fuentes", ["El programa lee los archivos descargados, sin modificarlos.",
        "Tres fuentes: SEACE (procesos), CONOSCE (órdenes) y MEF (inversiones)."],
        ("def leer(ruta):", "return list(csv.DictReader(f))"), ('inversiones = {r["CODIGO_UNICO"]', None),
        ('procesos = {r["id"]: r for r in ocds("main")}', None), ('leer(ENT / "oece_ordenes', None),
        pregunta=["¿De dónde salen los datos?", "De portales del Estado: SEACE, CONOSCE y MEF."])],
    [v("etl", "Filtros y duplicados", ["Fuera lo publicado o emitido antes de 2018.",
        "Órdenes: solo el RUC de PRORRIDRE y sin filas idénticas."],
        ("if pub.year < 2018:", None, 2), ('.year < 2018:  # alcance', None, 2), ('if r["RUC_ENTIDAD"] != RUC_PRORRIDRE:', "vistas.add(huella)"),
        pregunta=["¿Cómo detectan un duplicado?", "Se compara toda la fila, salvo el nombre del archivo de origen."]),
     v("etl", "Datos personales y estados", ["Persona natural: se guarda un alias, no su nombre ni su RUC (Ley 29733).",
        "Ocho estados de SEACE se traducen a cuatro grupos."],
        ('natural = not ruc.startswith("20")', 'prov = ["", alias'), GRUPOS)],
    [v("ddl", "El grano y los hechos", ["El grano está escrito como comentario sobre cada tabla de hechos.",
        "Las columnas es_... valen 1 o 0: sumarlas cuenta solicitudes."],
        ("-- Grano: un ítem requerido", None, 3), ("es_abierta SMALLINT", "dias_ciclo INT"),
        ("-- Grano: una orden", None, 2),
        pregunta=["¿Qué es el grano?", "Lo que representa una sola fila de la tabla de hechos."]),
     v("ddl", "Las dimensiones", ["Nueve tablas dim_, cada una con su clave sk_."],
        ("CREATE TABLE dwh.dim_tiempo", "CREATE TABLE dwh.dim_categoria"))],
    [v("ddl", "Llaves foráneas", ["Cada sk_ del hecho REFERENCES una dimensión: esa es la estrella.",
        "sk_fecha_... y sk_obra aparecen en las dos: son las dimensiones conformadas."],
        ("sk_fecha_publicacion INT NOT NULL", "sk_etapa INT NOT NULL"),
        ("sk_fecha_emision INT NOT NULL", "sk_obra INT NOT NULL")),
     v("etl", "Claves subrogadas", ["La clave es un número correlativo que genera el programa.",
        "La fila 0 es el «no identificado»: ningún hecho queda sin dimensión."], ("class Dim:", "return self.idx[natural]"),
        pregunta=["¿Por qué no usar el código original?",
                  "Puede faltar o cambiar; la clave subrogada es propia, estable y pequeña."])],
    [v("etl", "Juntar las 6 piezas", ["Adjudicaciones, contratos y sus ítems se cruzan por proceso e id.",
        "Si hubo varias adjudicaciones, vale la más reciente."],
        ('adj = {(r["main_id"], r["id"]): r', 'con_item = {(r["main_id"]'))],
    [v("etl", "Los seis pasos", ["Revisa la fecha, traduce el estado, encuentra la obra y cuenta los días."],
        ('pub = fecha(p["tender_datePublished"])', None, 3), ("grupo = grupos.get(etapa", None),
        ('cui = obra_de(texto, p["planning_budget_projectID"])', None),
        ('ciclo = (f_con - pub).days', None), ('"sk_modalidad": d_mod.clave', None)),
     v("etl", "Cómo encuentra la obra", ["Primero por el código de inversión; si no, por el texto."],
        ("def obra_de(texto", 'return ""'))],
    [v("etl", "La fila que se guarda", ["Cada solicitud termina como una fila de números y marcas."],
        ("hechos.append({", '"dias_ciclo": ciclo,')),
     v("ddl", "La tabla que la recibe", ["La misma fila, con tipos y reglas."],
        ("CREATE TABLE dwh.fact_oportunidad", "CHECK ((monto_base IS NULL)"))],
    [v("etl", "La orden de compra", ["Cada orden vigente es una fila de fact_pedido.",
        "Una anulada se conserva, pero su monto vigente es 0."],
        ("pedidos.append({", '"cantidad_ordenes": 1,'),
        pregunta=["¿Cómo saben a qué obra va una orden?",
                  "Por el texto o el número de meta; si no se puede, queda como no identificada (3,965 de 5,319)."]),
     v("ddl", "fact_pedido", ["Grano: una orden de compra o de servicio."],
        ("CREATE TABLE dwh.fact_pedido", "es_anulada SMALLINT, cantidad_ordenes"))],
    [v("carga", "La carga", ["\\copy sube cada CSV a su tabla.",
        "Todo va dentro de BEGIN y COMMIT: o entra completo o no entra nada."],
        ("BEGIN;", None), ("\\copy dwh.fact_oportunidad", None, 2), ("COMMIT;", None)),
     v("ddl", "Reglas de la base", ["CHECK y REFERENCES: la base rechaza datos incoherentes."],
        ("origen_monto TEXT NOT NULL CHECK", None), ("CHECK (monto_es_estimado = (origen_monto", "CHECK ((monto_base IS NULL)")),
     v("kpis", "Verificación en SQL", ["SQL recalcula cada estimado desde los hechos y lo compara con el del ETL."],
        ("CREATE OR REPLACE VIEW dwh.v_estimacion_montos", "objetivo AS ("), ("AS coincide", None))],
    [v("ddl", "1 · Crear las tablas", ["Claves sk_, llaves foráneas y el comentario del grano."],
        ("-- Grano: un ítem requerido", "sk_etapa INT NOT NULL")),
     v("etl", "2 · Limpiar y transformar", ["Se ejecuta con: python -X utf8 etl.py"], ("def main():", None, 2)),
     v("carga", "3 · Cargar", ["Un \\copy por tabla."], ("BEGIN;", "COMMIT;")),
     CONSULTA_KPI],
    [v("etl", "Las marcas de cada cubo", ["Cada color sale de estas marcas: abierta, detenida, aprobada o perdida."],
        ("abierta = int(grupo", "ciclo = (f_con - pub).days"), ('"es_abierta": abierta,', '"es_cerrada": int('))],
    [CONSULTA_KPI, V_KPI1, V_KPI2, V_KPI3],
    [V_KPI1,
     v("etl", "La probabilidad", ["Probabilidad = aprobadas ÷ (aprobadas + perdidas), para bienes y para servicios.",
        "Ponderado = monto × probabilidad. Lo detenido vale 0."],
        ('for obj in ("goods", "services"):', "tasa[obj] = g / (g + l)"),
        ('"probabilidad": round(', 'else round(base_monto * tasa[obj], 2)),'),
        pregunta=["¿De dónde sale 79.8 %?", "Del historial: bienes aprobados entre bienes ya cerrados."]),
     v("api", "En el sistema", ["El servidor filtra lo abierto y vigente, y suma."],
        ('@router.get("/pipeline")', 'estancados = [f for f in abiertos'))],
    [v("etl", "La estimación", ["Busca al menos 3 compras comparables, del nivel más fino al más general.",
        "Toma la mediana: un valor raro no la arrastra."],
        ("MIN_COMPARABLES = 3", None), ("NIVELES = (", None, 7), ("def estimar(objetivo", 'return None, "SIN_BASE", 0'),
        pregunta=["¿Qué tan preciso es?", "Probado en 416 ítems ya adjudicados, el error típico es 29 %. Es orientativo."]),
     v("etl", "Cómo se probó", ["Se oculta cada proceso adjudicado, se estima con el resto y se compara."],
        ("def validar(referencias):", "error = None if valor is None"))],
    [V_KPI2,
     v("api", "En el sistema", ["La misma regla en el servidor: aprobadas ÷ cerradas."],
        ('@router.get("/conversion")', '"tasa": round(100 * aprobadas / total, 1)'))],
    [V_KPI3,
     v("etl", "Los días", ["dias_ciclo = fecha de firma del contrato − fecha de publicación."],
        ("ciclo = (f_con - pub).days", None)),
     v("api", "En el sistema", ["Promedio y mediana de los mismos días."], ("def _estadisticos(filas):", "@router.get(\"/ciclo\")"))],
    [v("api", "Del clic a la respuesta", ["El servidor carga las 11 tablas en memoria (SQLite) en la primera consulta.",
        "consultar() ejecuta SQL de solo lectura.", "La respuesta son números; el navegador dibuja."],
        ("def _cargar():", "return conn"), ("def consultar(sql", "return [dict(fila)"),
        ("def _oportunidades(", '""", parametros)'), ('@router.get("/conversion")', None, 5),
        pregunta=["¿Por qué SQLite y no PostgreSQL en la web?",
                  "Para que la demo corra sin instalar nada. Lee los mismos CSV que se cargan en PostgreSQL."])],
    [v("api", "Las consultas del sistema", ["Cada @router.get es una dirección que la página consulta."],
        *[(f'@router.get("/{x}")', None, 2) for x in ("filtros", "pipeline", "conversion", "ciclo", "pedidos", "ordenes", "obras")])],
    [v("etl", "De dónde sale cada monto", ["Referencial, adjudicado, estimado o sin base: queda anotado en origen_monto."],
        ("if referencial > 0:", 'base_monto, origen_monto = None, "SIN_BASE"')),
     v("ddl", "La base lo exige", ["Un monto estimado solo se acepta si está abierto y tiene 3 o más comparables."],
        ("CHECK (monto_es_estimado = 0 OR", None))],
]

# Diapositiva 21: la demo
DIAPOS.insert(20, [
    v("importar", "Subir datos nuevos", ["Recibe el ZIP o el Excel tal como se descargan, y vuelve a ejecutar el ETL.",
        "Si algo falla, los datos quedan como estaban."], ("def incorporar(ruta):", "return resultado"),
        pregunta=["¿Y si suben el mismo archivo dos veces?", "No se duplica: cada proceso y cada orden reemplaza a su versión anterior."]),
    v("importar", "Órdenes repetidas", ["Un Excel mensual trae órdenes de otros meses: se actualiza orden por orden."],
        ("filas, columnas = _leer(ORDENES)", 'return {"tipo": "órdenes", "registros": len(nuevas)')),
])

datos = {
    "archivos": {k: {"ruta": ARCHIVOS[k], "lineas": [colorear(x, "py" if ARCHIVOS[k].endswith("py") else "sql")
                                                     for x in TEXTO[k]]} for k in ARCHIVOS},
    "diapos": DIAPOS,
}
salida = "window.CODIGO=" + json.dumps(datos, ensure_ascii=False).replace("</", "<\\/") + ";\n"
(AQUI / "codigo.js").write_text(salida, encoding="utf-8", newline="\n")
print(f"codigo.js: {len(DIAPOS)} diapositivas, {sum(map(len, DIAPOS))} vistas, {len(salida)} bytes")
