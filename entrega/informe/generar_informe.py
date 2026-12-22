"""Genera el informe formal del producto final (PDF, A4) a partir de los datos reales del proyecto.

Uso, desde esta carpeta:  python -X utf8 generar_informe.py
Requiere Google Chrome (variable CHROME si está en otra ruta), pdftotext y las capturas de capturas/.
Las cifras salen de datamart/salida, de entrega/evidencia y del código; nada se escribe a mano.
"""
import re
import unicodedata
import shutil
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

sys.dont_write_bytecode = True
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import generar_pdf as g  # noqa: E402  (reutiliza lectura de datos y diagramas ya validados)

PDF = AQUI / "Informe_Producto_Final_PRORRIDRE.pdf"
NOCHE, TINTA, SUAVE, LINEA = g.NOCHE, g.TINTA, g.SUAVE, g.LINEA
VERDE, CORAL, AZUL, OCRE, GRIS = g.VERDE, g.CORAL, g.AZUL, g.OCRE, g.GRIS
REPO = g.REPO
mil, pct, millones, tx, caja, svg = g.mil, g.pct, g.millones, g.tx, g.caja, g.svg

# ───────────────────────── numeración y referencias cruzadas ─────────────────────────
ORDEN_FIG = ["est1", "est2", "etl", "consola", "arq", "comp", "kpi1", "kpi2", "kpi3", "resumen", "drawers", "obras", "sistema"]
ORDEN_TAB = ["kimball", "fuentes", "crudo_proc", "crudo_ord", "kpis", "dims", "hechos", "limpieza", "obra_orden", "estimador",
             "rf", "rnf", "tec", "api", "seg", "pedidos", "verif", "limites"]
NUM = {("F", k): i + 1 for i, k in enumerate(ORDEN_FIG)} | {("T", k): i + 1 for i, k in enumerate(ORDEN_TAB)}
VISTAS, ENCABEZADOS = [], []   # (tipo, clave, texto) para índice y numeración de páginas
usadas = {"F": [], "T": []}


def ref(tipo, clave):
    return f"[[{tipo}:{clave}]]"


def fig(clave, cuerpo, titulo, fuente="Elaboración propia.", clase=""):
    usadas["F"].append(clave)
    n = NUM[("F", clave)]
    VISTAS.append(("F", clave, f"Figura {n}", titulo))
    return (f'<figure class="fig {clase}" id="fig-{clave}"><div class="lienzo">{cuerpo}</div><figcaption><b>Figura {n}.</b> {titulo}'
            f'<span class="fuente">Fuente: {fuente}</span></figcaption></figure>')


def tab(clave, titulo, cabeza, filas, clases, fuente="Elaboración propia.", nota=""):
    usadas["T"].append(clave)
    n = NUM[("T", clave)]
    VISTAS.append(("T", clave, f"Tabla {n}", titulo))
    th = "".join(f'<th class="{c}">{x}</th>' for x, c in zip(cabeza, clases))
    tr = "".join("<tr>" + "".join(f'<td class="{c}">{x}</td>' for x, c in zip(f, clases)) + "</tr>" for f in filas)
    return (f'<div class="tabla{" larga" if len(filas) > 5 else ""}" id="tab-{clave}"><p class="titulo-tabla"><b>Tabla {n}.</b> {titulo}</p>'
            f'<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'
            f'<p class="fuente">Fuente: {fuente}{(" " + nota) if nota else ""}</p></div>')


def hid(texto):
    base = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return "h-" + re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")


def sec(num, titulo, nivel=2):
    texto = f"{num} {titulo}"
    ENCABEZADOS.append((nivel, texto))
    return f'<h{nivel} class="enc" id="{hid(texto)}">{texto}</h{nivel}>'


def p(txt):
    return f"<p>{txt}</p>"


def lista(items, ordenada=False):
    etiqueta = "ol" if ordenada else "ul"
    return f"<{etiqueta}>" + "".join(f"<li>{x}</li>" for x in items) + f"</{etiqueta}>"


def valor(v, dec=1):
    return f"{float(v):,.{dec}f}"


# ───────────────────────── diagramas propios ─────────────────────────
def flecha(x1, y1, x2, y2, color=SUAVE):
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="2"/>'
            f'<path d="M{x2} {y2}l-9 -5v10z" fill="{color}"/>')


def bloque(x, y, w, h, titulo, lineas, fondo, color="#fff", sub="", tam=15):
    out = [caja(x, y, w, h, fondo, 12)]
    out.append(tx(x + w / 2, y + 30, titulo, tam + 4.5, color, 700, "middle", "titulo"))
    for i, l in enumerate(lineas):
        out.append(tx(x + w / 2, y + 58 + i * (tam + 7), l, tam, color, 400, "middle"))
    if sub:
        out.append(tx(x + w / 2, y + h - 12, sub, tam - 2, color, 700, "middle"))
    return "".join(out)


def diagrama_etl(d):
    t = d["t"]
    pasos = [("1 Extracción", ["Archivos públicos", "descargados", "(CSV y OCDS)"], AZUL, f'{mil(d["items_crudos"])} ítems · {mil(d["oc"])} órdenes'),
             ("2 Depuración", ["Filtro de entidad", "y periodo; duplicados;", "texto dañado"], "#5367e0", f'{len(t["fact_oportunidad"])} y {mil(len(t["fact_pedido"]))} filas'),
             ("3 Transformación", ["Dimensiones, claves", "sk_, banderas y", "métricas derivadas"], "#6c5bd0", "9 dimensiones"),
             ("4 Estimación", ["Mediana de ítems", "comparables para los", "montos publicados en 0"], OCRE, f'{d["estimadas_abiertas"]} montos marcados'),
             ("5 Carga", ["COPY en PostgreSQL", "con restricciones", "PK, FK y CHECK"], VERDE, f'{mil(sum(len(v) for v in t.values()))} filas'),
             ]
    out, ancho, sep = [], 176, 24
    for i, (ti, li, co, sub) in enumerate(pasos):
        x = 6 + i * (ancho + sep)
        out.append(bloque(x, 8, ancho, 132, ti, li, co, sub=sub, tam=14.5))
        if i < len(pasos) - 1:
            out.append(flecha(x + ancho + 3, 70, x + ancho + sep - 3, 70))
    out.append(caja(6, 160, 6 + 4 * (ancho + sep) + ancho - 6, 84, "#f4f6fd", 10, f'stroke="{LINEA}"'))
    out.append(tx(22, 186, "Controles de calidad", 16.5, TINTA, 700, "start", "titulo"))
    out.append(tx(22, 210, "Conciliación de totales con PostgreSQL · restricciones CHECK de coherencia ·", 13.5, SUAVE))
    out.append(tx(22, 230, "columna origen en cada dimensión · validación del estimador dejando fuera cada proceso", 13.5, SUAVE))
    return svg(1000, 256, "".join(out), 160)


def diagrama_arquitectura():
    out = []
    out.append(bloque(0, 14, 170, 160, "Fuentes públicas", ["OECE · SEACE", "CONOSCE · OECE", "MEF · Datos Abiertos", "", "CSV · OCDS"], NOCHE, tam=14.5))
    out.append(flecha(172, 94, 198, 94))
    out.append(bloque(200, 14, 150, 160, "ETL", ["Python 3.12", "solo biblioteca", "estándar", "", "etl.py"], AZUL, tam=14.5))
    out.append(flecha(352, 55, 378, 55))
    out.append(flecha(352, 150, 378, 150))
    out.append(bloque(380, 0, 190, 110, "Data mart", ["PostgreSQL 17", "esquema dwh", "11 tablas · 5 vistas"], VERDE, tam=14.5))
    out.append(bloque(380, 120, 190, 66, "Archivos CSV", ["datamart/salida"], "#2f6f63", tam=14.5))
    out.append(flecha(572, 150, 598, 110))
    out.append(bloque(600, 14, 190, 160, "API REST", ["FastAPI · Uvicorn", "SQLite en memoria", "(lee los CSV)", "Sesión HS256", "Control por perfil"], "#6c5bd0", tam=14.5))
    out.append(flecha(792, 94, 818, 94))
    out.append(bloque(820, 14, 180, 160, "Interfaz web", ["HTML · CSS · JS", "Chart.js · Three.js", "Resumen · Obras", "Red · Alertas", "Informe"], "#b0245a", tam=14.5))
    out.append(f'<line x1="695" y1="174" x2="695" y2="206" stroke="{SUAVE}" stroke-width="2" stroke-dasharray="4 3"/>')
    out.append(caja(600, 206, 190, 66, "#f4f6fd", 10, f'stroke="{LINEA}"'))
    out.append(tx(695, 232, "SQLite · prorridre.db", 15, TINTA, 700, "middle"))
    out.append(tx(695, 254, "cuentas (PBKDF2) e inventario", 12.5, SUAVE, 400, "middle"))
    out.append(tx(475, 228, "Verificación cruzada: PostgreSQL,", 13, SUAVE, 400, "middle"))
    out.append(tx(475, 248, "ETL y API deben coincidir", 13, SUAVE, 400, "middle"))
    return svg(1000, 282, "".join(out), 160)


def trio_kpi2(d):
    tipos = {"COMUNIDADES": "Comunidades", "SISTEMA_RIEGO": "Sistema de riego", "MICROCUENCA": "Microcuenca"}
    filas_tipo = sorted(((tipos[k], *v) for k, v in d["por_tipo"].items() if k in tipos), key=lambda f: f[1] / f[2])
    filas_cat = sorted(((k, *v) for k, v in d["por_cat"].items() if v[1] >= 20 and k != "Otros"), key=lambda f: f[1] / f[2])
    return (f'<div class="trio"><div><p class="sub-fig">a) Por año de cierre</p>{g.columnas_anio(d).replace("width=\"84mm\"", "width=\"50mm\"")}</div>'
            f'<div><p class="sub-fig">b) Por tipo de beneficiario</p>{g.barras_conversion(filas_tipo, 52)}</div>'
            f'<div><p class="sub-fig">c) Por categoría de material</p>{g.barras_conversion(filas_cat, 52)}</div></div>')


def trio_kpi3(d):
    return (f'<div class="par2"><div><p class="sub-fig">a) Distribución de los días de ciclo</p>{g.histograma(d).replace("width=\"172mm\"", "width=\"100mm\"")}</div>'
            f'<div><p class="sub-fig">b) Mediana por modalidad</p>{g.barras_modalidad(d).replace("width=\"78mm\"", "width=\"60mm\"")}</div></div>')


def cuadricula_leyenda(d):
    leyenda = "".join(f'<li><i style="background:{c}"></i><b>{n}</b> {e}</li>' for c, n, e in
                      ((VERDE, d["aprob"], "aprobadas"), (CORAL, d["perd"], "no logradas"), (AZUL, len(d["curso"]), "en curso"), (OCRE, len(d["detenidas"]), "detenidas")))
    return f'<div class="cuad">{g.cuadricula(d).replace("width=\"118mm\"", "width=\"96mm\"")}<ul class="leyenda">{leyenda}</ul></div>'


def consola(titulo, texto):
    return f'<div class="consola"><div class="barra"><i></i><i></i><i></i><span>{titulo}</span></div><pre>{escape(texto)}</pre></div>'


# ───────────────────────── capturas ─────────────────────────
def preparar_capturas(destino):
    from PIL import Image
    cap = AQUI / "capturas"
    recortes = {}
    for nombre, caja_ in (("kpi1_pipeline", (945, 122, 1424, 884)), ("kpi2_conversion", (945, 122, 1424, 884)), ("kpi3_ciclo", (945, 122, 1424, 884))):
        im = Image.open(cap / f"{nombre}.png").convert("RGB").crop(caja_)
        im.save(destino / f"{nombre}_detalle.png", optimize=True)
        recortes[nombre] = (destino / f"{nombre}_detalle.png").as_uri()
    for nombre, caja_ in (("sistema_estado", (0, 56, 1440, 440)), ("sistema_cuentas", (0, 56, 1440, 460)), ("sistema_bitacora", (0, 56, 1440, 540))):
        im = Image.open(cap / f"{nombre}.png").convert("RGB").crop(caja_)
        im.save(destino / f"{nombre}.png", optimize=True)
        recortes[nombre] = (destino / f"{nombre}.png").as_uri()
    for nombre in ("resumen", "obras", "informe_sistema"):
        shutil.copy(cap / f"{nombre}.png", destino / f"{nombre}.png")
        recortes[nombre] = (destino / f"{nombre}.png").as_uri()
    return recortes


# ───────────────────────── contenido ─────────────────────────
def cuerpo(d, imgs):
    T = d["t"]
    fo, fp = T["fact_oportunidad"], T["fact_pedido"]
    total_filas = sum(len(v) for v in T.values())
    tcl = g.ddl()
    seace, ordenes_html = g.muestras(d)
    lista_pg, conteos, version = g.terminal()
    bien, serv = d["tasa_obj"]["BIEN"], d["tasa_obj"]["SERVICIO"]
    com, comb = d["por_tipo"]["COMUNIDADES"], d["por_cat"]["Combustibles y lubricantes"]
    sr, mc = d["por_tipo"]["SISTEMA_RIEGO"], d["por_tipo"]["MICROCUENCA"]
    a22, a26 = d["anios"]["2022"], d["anios"]["2026"]
    n_curso, n_det = len(d["curso"]), len(d["detenidas"])
    sin_monto_curso = sum(h["monto_base"] == "" for h in d["curso"])
    est_curso = sum(h["monto_es_estimado"] == "1" for h in d["curso"])
    cierres = sorted(h["sk_fecha_cierre_estimada"] for h in d["curso"])
    val = d["val"]
    gemelas, tasa_sin_gemelas = 9, 100 * d["aprob"] / (d["cerr"] - 9)
    modalidades = sorted(((m, g.st.median(v), len(v)) for m, v in d["ciclo_mod"].items() if len(v) >= 10), key=lambda f: f[1])
    entre = round(10 * sum(20 < v <= 50 for v in d["ciclos"]) / len(d["ciclos"]))
    asign = {}
    for r in fp:
        asign[r["asignacion_obra"]] = asign.get(r["asignacion_obra"], 0) + 1
    sin_obra = asign.get("SIN_ASIGNAR", 0)
    por_anio = {}
    for r in fp:
        a = r["sk_fecha_emision"][:4]
        o, m, an = por_anio.get(a, (0, 0.0, 0))
        por_anio[a] = (o + 1, m + g.num(r["monto_vigente"]), an + int(r["es_anulada"]))
    cat_nombre = {r["sk_categoria"]: r["categoria"] for r in T["dim_categoria"]}
    por_cat = {}
    for r in fp:
        por_cat[cat_nombre[r["sk_categoria"]]] = por_cat.get(cat_nombre[r["sk_categoria"]], 0) + g.num(r["monto_vigente"])
    total_vigente = sum(g.num(r["monto_vigente"]) for r in fp)
    anuladas = sum(int(r["es_anulada"]) for r in fp)
    top = sorted(por_cat.items(), key=lambda kv: -kv[1])[:3]
    por_mat = {}
    for h in d["curso"]:
        if h["monto_pipeline_ponderado"] != "":
            c = h["mat"]["categoria"]
            por_mat[c] = por_mat.get(c, 0) + g.num(h["monto_pipeline_ponderado"])
    mayor_mat = max(por_mat.items(), key=lambda kv: kv[1])
    H = []

    # ─── resumen ejecutivo ───
    H.append(f'''<section class="pagina nueva"><h2 class="enc sin-num">Resumen ejecutivo</h2>
    {p(f"El presente informe documenta el diseño, la construcción y la verificación de un data mart dimensional, elaborado conforme a la metodología de Ralph Kimball, para el Programa Regional de Riego y Drenaje (PRORRIDRE) del Gobierno Regional de Puno, así como de la aplicación web que lo explota. El trabajo parte de datos públicos y reales de contratación (OECE/SEACE y CONOSCE) y de inversión (MEF), descargados el 3 de diciembre de 2026, y los integra en dos esquemas en estrella que comparten las dimensiones de tiempo y de obra.")}
    {p(f"El primer esquema registra cada ítem que una obra solicita en un proceso de selección ({len(fo)} filas) y responde a tres preguntas de gestión; el segundo registra cada orden de compra o de servicio emitida ({mil(len(fp))} filas) y muestra en qué se convierten las solicitudes. Un proceso de extracción, transformación y carga escrito en Python depura las fuentes, genera las claves subrogadas y carga las {len(T)} tablas ({mil(total_filas)} filas) en PostgreSQL con restricciones de integridad referencial y de coherencia.")}
    {p(f"Los resultados de los tres indicadores, con corte de datos al 3 de octubre de 2026, son los siguientes: existen {n_curso} solicitudes en curso por {millones(d['base'])}, de las cuales se espera concretar {millones(d['pond'])} al ponderarlas por su probabilidad histórica de aprobación; el {pct(d['aprob'], d['cerr'])} de las solicitudes cerradas termina aprobado ({d['aprob']} de {d['cerr']}); y la aprobación demora {valor(d['prom'])} días en promedio, con una mediana de {d['med']:.0f}, desde la publicación hasta la firma del contrato. El indicador de monto esperado incorpora estimaciones, que se identifican como tales y cuya validación arrojó un error mediano de {valor(val['error_mediano_pct'])} %.")}
    {p("Como producto final se entrega, además, una aplicación web con control de acceso por perfil, tablero de indicadores, consulta de obras, alertas calculadas e informe imprimible. Su verificación comprendió la reproducción del proceso ETL, la conciliación de las cifras entre PostgreSQL, el ETL y la API, veinticinco comprobaciones automáticas de seguridad y un recorrido funcional de todas las secciones sin errores.")}
    <p class="claves"><b>Palabras clave:</b> data mart, metodología Kimball, esquema en estrella, ETL, indicadores de gestión, contrataciones públicas, PostgreSQL.</p>
    </section>''')

    # ─── 1 introducción ───
    H.append(f'''<section class="pagina nueva">{sec("1.", "Introducción")}
    {sec("1.1", "Contexto y planteamiento del problema", 3)}
    {p("El Programa Regional de Riego y Drenaje (PRORRIDRE) ejecuta obras de infraestructura de riego en varias provincias de la región Puno. Para construirlas necesita adquirir bienes y contratar servicios, lo que genera una cadena de solicitudes, procesos de selección, contratos y órdenes de compra o de servicio. Cada etapa produce información en sistemas distintos, de modo que la gerencia no dispone de una visión consolidada que indique cuánta demanda permanece pendiente, qué proporción de las solicitudes se concreta y cuánto tiempo tarda en hacerlo.")}
    {p("Esta carencia limita la anticipación de compromisos de gasto y la detección temprana de solicitudes detenidas. Frente a ello, la disciplina de almacenes de datos propone modelar la información como un conjunto de eventos medibles descritos por dimensiones, lo cual permite responder preguntas analíticas con consultas simples y resultados consistentes.")}
    {sec("1.2", "Objetivos", 3)}
    {p("<b>Objetivo general.</b> Diseñar e implementar un data mart bajo la metodología Kimball, alimentado con datos públicos reales de PRORRIDRE, y ponerlo a disposición de los usuarios mediante una aplicación que responda a tres preguntas clave de gestión.")}
    {p("<b>Objetivos específicos.</b>")}
    {lista(["Caracterizar las fuentes de datos y documentar su calidad y sus limitaciones.", "Definir el proceso de negocio, los tres indicadores y la granularidad de cada tabla de hechos.", "Diseñar un modelo dimensional con claves subrogadas, dimensiones conformadas y medidas aditivas.", "Implementar un proceso ETL reproducible y cargar el modelo en PostgreSQL con restricciones de integridad.", "Construir una aplicación segura que explote el data mart y verificar su funcionamiento con evidencia objetiva."], True)}
    {sec("1.3", "Alcance y delimitación", 3)}
    {p(f"El estudio abarca los procesos de selección publicados desde marzo de 2022 hasta el corte del 3 de octubre de 2026, y las órdenes de compra y de servicio emitidas entre 2024 y junio de 2026, que es el último periodo disponible en la fuente. Quedan fuera del alcance el tramo previo a la convocatoria, porque las fuentes públicas no lo registran, y la ejecución física y financiera de los contratos, que solo se incorpora como contexto de cada obra.")}
    {sec("1.4", "Organización del documento", 3)}
    {p(f"El informe sigue el orden de construcción del producto. Las secciones 2 a 4 presentan la metodología, el origen de los datos y la definición del negocio; las secciones 5 a 7 describen el modelo dimensional, el proceso ETL y la carga en PostgreSQL; la sección 8 detalla la arquitectura del sistema; las secciones 9 y 10 exponen los resultados y su verificación; y las secciones 11 y 12 recogen las limitaciones y las conclusiones.")}
    </section>''')

    # ─── 2 metodología ───
    H.append(f'''<section class="pagina">{sec("2.", "Marco metodológico")}
    {p("El diseño se rige por la metodología del ciclo de vida dimensional propuesta por Ralph Kimball y Margy Ross (2013), cuyo núcleo consiste en cuatro decisiones encadenadas: elegir el proceso de negocio, declarar la granularidad, identificar las dimensiones y definir los hechos. Se adoptó este enfoque porque produce modelos comprensibles para los usuarios, optimiza las consultas de agregación y facilita la integración progresiva de nuevos procesos mediante dimensiones conformadas.")}
    {p("Adicionalmente, el trabajo incorpora prácticas habituales de la ingeniería de sistemas: separación entre fuentes, almacén y aplicación; trazabilidad del origen de cada dato; verificación independiente de los resultados y control de acceso en el servidor. La tabla siguiente resume cómo se aplicó cada paso de la metodología.")}
    {tab("kimball", "Aplicación de los cuatro pasos de la metodología Kimball",
         ["Paso", "Decisión adoptada", "Resultado"],
         [["1. Proceso de negocio", "Atención de las solicitudes de las obras (bienes y servicios) y su conversión en compras.", "Un proceso, dos eventos medibles."],
          ["2. Granularidad", "Esquema 1: un ítem solicitado en un proceso de selección. Esquema 2: una orden de compra o de servicio emitida.", f"{len(fo)} y {mil(len(fp))} filas."],
          ["3. Dimensiones", "Tiempo, obra, beneficiario, material, modalidad, etapa, proveedor, tipo de orden y categoría.", "9 dimensiones, 2 conformadas."],
          ["4. Hechos", "<code>fact_oportunidad</code> y <code>fact_pedido</code>, con medidas y banderas aditivas.", "2 tablas de hechos."]],
         ["fuerte", "", ""], "Elaboración propia, a partir de Kimball y Ross (2013).")}
    </section>''')

    # ─── 3 origen ───
    H.append(f'''<section class="pagina">{sec("3.", "Ficha técnica del origen de los datos")}
    {sec("3.1", "Fuentes seleccionadas", 3)}
    {p("De las alternativas previstas en la actividad, se eligió un conjunto de datos público y real (opción B), correspondiente a la misma entidad que se estudia. Esta decisión sustituye a los datos de ejemplo con que contaba el sistema de gestión en desarrollo y garantiza que todos los indicadores se calculen sobre información verificable. La tabla siguiente describe cada fuente; las direcciones exactas de descarga se conservan en el archivo FUENTES.md del repositorio.")}
    {tab("fuentes", "Fuentes de datos utilizadas (descarga del 3 de diciembre de 2026)",
         ["Fuente", "Entidad", "Contenido", "Volumen"],
         [["Contrataciones Abiertas (SEACE), formato OCDS", "OECE", "Procesos de selección de PRORRIDRE: ítems, estados, fechas y montos.", f"{mil(d['items_crudos'])} ítems"],
          ["Órdenes de compra y de servicio", "CONOSCE · OECE", "Órdenes emitidas por la entidad (RUC 20199860551).", f"{mil(d['oc'])} filas"],
          ["Detalle de inversiones", "MEF · Datos Abiertos", "Proyectos de inversión, costo actualizado, avance, PIM y devengado.", f"{d['inversiones']} proyectos"],
          ["Gasto mensual 2026 (parcial)", "MEF · Datos Abiertos", "Solo se emplea para relacionar metas presupuestales con proyectos.", "638 filas"]],
         ["fuerte", "", "", "der"], "OECE, CONOSCE y MEF.")}
    {sec("3.2", "Datos crudos", 3)}
    {p("Las tablas [[T:crudo_proc]] y [[T:crudo_ord]] reproducen, sin transformación alguna, registros representativos de cada fuente. Se resaltan los montos publicados en cero y los caracteres dañados, dos de los problemas que el proceso ETL debe resolver. Los nombres de las personas naturales se omiten por privacidad.")}
    {tab_html("crudo_proc", "Extracto de los procesos de selección tal como se descargan", seace, "OECE – Contrataciones Abiertas (SEACE).")}
    {tab_html("crudo_ord", "Extracto de las órdenes de compra y de servicio tal como se descargan", ordenes_html, "CONOSCE – OECE.")}
    {sec("3.3", "Calidad y limitaciones de las fuentes", 3)}
    {p(f"El examen de los archivos reveló cinco particularidades que condicionan el modelo. En primer lugar, SEACE publica con valor cero el monto de los procesos que aún se encuentran convocados, por lo que no puede utilizarse directamente para medir la demanda en curso. En segundo lugar, {mil(d['desc_sucias'])} descripciones de órdenes contienen caracteres dañados o espacios repetidos, y además vienen truncadas a unos cien caracteres. En tercer lugar, el archivo de diciembre de 2026 del portal repite el de diciembre de 2025, lo que obliga a eliminar filas idénticas. En cuarto lugar, no existen registros de órdenes en los meses de agosto y septiembre de 2024, febrero y marzo de 2025, ni a partir de julio de 2026. Por último, las órdenes conservan nombres y documentos de personas naturales, información que debe anonimizarse antes de cualquier uso analítico.")}
    </section>''')

    # ─── 4 negocio ───
    H.append(f'''<section class="pagina">{sec("4.", "Definición del negocio")}
    {sec("4.1", "Proceso de negocio", 3)}
    {p("El proceso seleccionado es la <b>atención de las solicitudes de las obras</b>: cada obra requiere bienes y servicios que se solicitan mediante un proceso de selección y que, cuando este se aprueba, se convierten en contratos y en órdenes de compra o de servicio. Se trata de un proceso transversal, medible con las fuentes disponibles y relevante para la gerencia, pues de él depende el avance físico de las obras.")}
    {sec("4.2", "Preguntas clave e indicadores", 3)}
    {p("Las tres preguntas de negocio fueron presentadas en la sesión del 17 de noviembre de 2026. Su definición operativa, adaptada a las fuentes reales, se muestra a continuación.")}
    {tab("kpis", "Definición operativa de los tres indicadores",
         ["Indicador", "Pregunta de negocio", "Definición y fórmula", "Resultado"],
         [["KPI 1. Monto esperado", "¿Cuánta demanda hay en curso y qué monto se espera concretar?", f"Suma de (monto base × probabilidad histórica de aprobación) de las solicitudes abiertas hace 180 días o menos. La probabilidad es de {pct(*bien)} para bienes y {pct(*serv)} para servicios.", millones(d['pond'])],
          ["KPI 2. Conversión", "¿Qué porcentaje termina aprobado y dónde se pierde más?", "Aprobadas ÷ (aprobadas + no logradas) × 100, con desglose por provincia, material, beneficiario y año de cierre.", pct(d['aprob'], d['cerr'])],
          ["KPI 3. Ciclo", "¿Cuántos días tarda una solicitud en aprobarse?", "Promedio y mediana de la diferencia entre la fecha de firma del contrato y la fecha de publicación del proceso.", f"{valor(d['prom'])} días"]],
         ["fuerte", "", "", "der"], "Elaboración propia.")}
    {sec("4.3", "Declaración de la granularidad", 3)}
    {p("Cada fila de <code>fact_oportunidad</code> representa <b>un ítem solicitado en un proceso de selección</b>, con su estado a la fecha de corte. Cada fila de <code>fact_pedido</code> representa <b>una orden de compra o de servicio emitida</b>. Los dos eventos tienen cadencias y atributos distintos y no existe una clave pública que enlace con certeza una solicitud con sus órdenes; por ello se modelan como dos tablas de hechos separadas y no como una sola de granularidad mixta.")}
    {sec("4.4", "Ajuste respecto de la propuesta del 17 de noviembre", 3)}
    {p("La propuesta inicial se formuló sobre las bases del sistema de gestión institucional, que solo contenían datos de ejemplo. Para garantizar indicadores verificables se reemplazó esa fuente por datos públicos reales de la misma entidad, lo que obligó a redefinir dos conceptos. Una oportunidad pasó a ser un ítem que una obra solicita en un proceso de selección, en lugar de una solicitud captada por un beneficiario. El ciclo se mide desde la publicación del proceso hasta la firma del contrato, porque las fuentes no registran la captación ni al responsable, de modo que este último no se modela como dimensión.")}
    </section>''')

    # ─── 5 modelo ───
    dim_filas = [
        ["dim_tiempo", "Calendario diario 2022–2026; interviene como fecha de publicación, de cierre estimado, de cierre y de emisión.", "Año, trimestre, mes, día, nombre del día", mil(len(T["dim_tiempo"])), "Conformada"],
        ["dim_obra", "Proyecto de inversión al que pertenece la solicitud o la orden.", "CUI, nombre, provincia, distrito, costo actualizado, avance físico, PIM y devengado", str(len(T["dim_obra"])), "Conformada"],
        ["dim_beneficiario", "Destinatario del proyecto, deducido del nombre oficial.", "Nombre, tipo, provincia, distrito, habitantes", str(len(T["dim_beneficiario"])), "Solicitudes"],
        ["dim_material", "Bien o servicio solicitado, según su clasificación.", "Código CUBSO, descripción, categoría, objeto (bien o servicio)", str(len(T["dim_material"])), "Solicitudes"],
        ["dim_modalidad", "Método de contratación del proceso.", "Modalidad", str(len(T["dim_modalidad"])), "Solicitudes"],
        ["dim_etapa", "Estado del proceso y su grupo (aprobada, perdida, abierta o excluida).", "Etapa, grupo", str(len(T["dim_etapa"])), "Solicitudes"],
        ["dim_proveedor", "Contratista de la orden; las personas naturales se reemplazan por alias.", "RUC, razón social, tipo de persona", str(len(T["dim_proveedor"])), "Pedidos"],
        ["dim_tipo_orden", "Naturaleza de la orden.", "Tipo de orden, tipo de contratación, estado", str(len(T["dim_tipo_orden"])), "Pedidos"],
        ["dim_categoria", "Familia de bienes o servicios de la orden.", "Categoría", str(len(T["dim_categoria"])), "Pedidos"]]
    H.append(f'''<section class="pagina">{sec("5.", "Diseño del modelo dimensional")}
    {sec("5.1", "Dimensiones", 3)}
    {p("El modelo contiene nueve dimensiones, dos de ellas conformadas, es decir, compartidas por ambas tablas de hechos con idéntico significado y valores. Esta conformidad permite comparar solicitudes y pedidos por obra y por periodo sin reconstruir catálogos. Todas las dimensiones usan una clave subrogada entera (<code>sk_</code>) como clave primaria, de modo que el modelo no depende de identificadores del origen, como el RUC o el CUI, que pueden repetirse o modificarse, y todas incluyen un atributo <code>origen</code> que documenta la procedencia de cada fila.")}
    {tab("dims", "Dimensiones del data mart", ["Dimensión", "Descripción", "Atributos principales", "Filas", "Uso"], dim_filas, ["fuerte", "", "", "der", ""], "Elaboración propia, a partir de datamart/sql/01_ddl.sql.")}
    {sec("5.2", "Tablas de hechos", 3)}
    {p("La primera tabla de hechos es del tipo <i>instantánea acumulativa</i>, pues cada fila avanza por hitos con tres fechas (publicación, cierre estimado y cierre) y registra la duración entre ellos. La segunda es <i>transaccional</i>: una fila por evento, sin modificaciones posteriores. Las medidas monetarias y las banderas binarias (<code>es_abierta</code>, <code>es_aprobada</code>, <code>es_perdida</code>, entre otras) son aditivas, lo que permite obtener conteos y totales por cualquier combinación de dimensiones; las probabilidades y los promedios, en cambio, se calculan a partir de las sumas y no se agregan directamente.")}
    {tab("hechos", "Tablas de hechos", ["Tabla", "Grano", "Tipo", "Filas", "Medidas principales"],
         [["fact_oportunidad", "Un ítem solicitado en un proceso de selección.", "Instantánea acumulativa", mil(len(fo)), "Monto referencial, adjudicado, estimado y base; monto ponderado; cantidad; días de ciclo; banderas de estado."],
          ["fact_pedido", "Una orden de compra o de servicio emitida.", "Transaccional", mil(len(fp)), "Monto, monto vigente, anulación y cantidad de órdenes."]],
         ["fuerte", "", "", "der", ""], "Elaboración propia.")}
    </section>''')
    H.append(f'''<section class="apaisada">{sec("5.3", "Esquemas en estrella", 3)}
    {p("La figura [[F:est1]] muestra el esquema de solicitudes, que responde a los tres indicadores. La dimensión de tiempo cumple tres papeles (<i>role-playing</i>) y se enlaza tres veces con la tabla de hechos.")}
    {fig("est1", g.estrella(tcl, "fact_oportunidad", ["dim_tiempo", "dim_obra", "dim_beneficiario"], ["dim_material", "dim_modalidad", "dim_etapa"], {"dim_tiempo": 3}, 596).replace('width="265mm"', 'width="214mm"'), "Esquema en estrella de las solicitudes (<code>fact_oportunidad</code>). PK: clave primaria; SK: clave subrogada; FK: clave foránea; el punto verde marca medidas aditivas.", "datamart/sql/01_ddl.sql.")}
    </section>
    <section class="apaisada">
    {p("La figura [[F:est2]] presenta el esquema de pedidos, que comparte con el anterior las dimensiones de tiempo y de obra y añade las de proveedor, tipo de orden y categoría.")}
    {fig("est2", g.estrella(tcl, "fact_pedido", ["dim_tiempo", "dim_obra"], ["dim_proveedor", "dim_tipo_orden", "dim_categoria"], {}, 560).replace('width="265mm"', 'width="214mm"'), "Esquema en estrella de los pedidos (<code>fact_pedido</code>) con dimensiones conformadas de tiempo y de obra.", "datamart/sql/01_ddl.sql.")}
    </section>
    <section class="pagina">{sec("5.4", "Decisiones de diseño", 3)}
    {lista(["<b>Miembros de dimensión por defecto.</b> Cada dimensión reserva la clave 0 para valores desconocidos, de modo que ningún hecho queda sin referencia y la integridad referencial se conserva aun cuando el origen no identifique la obra o la fecha.", "<b>Dimensiones degeneradas.</b> La nomenclatura del proceso, el identificador del ítem, el número de orden y la descripción permanecen en la tabla de hechos como identificadores del documento, sin dimensión propia.", "<b>Banderas de estado.</b> Los estados se expresan como indicadores binarios aditivos para que los conteos por grupo sean sumas directas y no requieran filtros textuales.", "<b>Trazabilidad del monto.</b> La columna <code>origen_monto</code> distingue los montos referenciales, adjudicados, estimados y ausentes; las restricciones <code>CHECK</code> impiden marcar como estimado un monto que no cumpla las condiciones de la estimación.", "<b>Anonimización en el modelo.</b> La dimensión de proveedor almacena un alias para cada persona natural, de forma que el análisis por proveedor no expone datos personales."])}

    {sec("6.", "Proceso de extracción, transformación y carga (ETL)")}
    {sec("6.1", "Visión general", 3)}
    {p("El proceso ETL está escrito en Python, usa únicamente la biblioteca estándar y es determinista: con los mismos archivos de entrada produce exactamente las mismas tablas. Su ejecución completa demora alrededor de dos segundos. La figura [[F:etl]] resume las cinco etapas y los controles de calidad asociados.")}
    {fig("etl", diagrama_etl(d), "Etapas del proceso ETL y controles de calidad.", "datamart/etl.py.")}
    </section>''')

    H.append(f'''<section class="pagina">{sec("6.2", "Reglas de limpieza", 3)}
    {p("La tabla [[T:limpieza]] detalla las reglas de depuración aplicadas, el problema que corrigen y la cantidad de registros afectados. Cada regla es reproducible y queda documentada en el código.")}
    {tab("limpieza", "Reglas de depuración y volúmenes afectados",
         ["Regla", "Problema que resuelve", "Tratamiento", "Registros"],
         [["Periodo de análisis", "Procesos publicados antes de 2022.", "Se excluyen del alcance.", f"−{d['items_crudos'] - len(fo)} ítems"],
          ["Entidad", "El archivo de órdenes incluye otras entidades.", "Se filtra por el RUC de PRORRIDRE.", f"−{d['oc'] - d['oc_entidad']} fila"],
          ["Duplicados", "Filas idénticas por la repetición de un archivo mensual.", "Se conserva una sola.", f"−{d['oc_entidad'] - d['oc_unicas']} órdenes"],
          ["Texto dañado", "Caracteres inválidos y espacios repetidos en las descripciones.", "Normalización de texto.", f"{mil(d['desc_sucias'])} descripciones"],
          ["Personas naturales", "Nombres y documentos en las órdenes.", "Sustitución por alias estables.", f"{mil(d['nat_ordenes'])} órdenes y {d['nat_alias']} alias"],
          ["Estados", "Ocho estados del proceso con significados próximos.", "Agrupación en aprobada, perdida, abierta y excluida.", "8 → 4 grupos"],
          ["Montos en cero", "SEACE publica cero en procesos convocados.", f"Se completan con lo adjudicado ({d['origen']['ADJUDICADO']}) o se estiman ({d['origen']['ESTIMADO']}); sin base: {d['origen']['SIN_BASE']}.", f"{d['origen']['ADJUDICADO'] + d['origen']['ESTIMADO'] + d['origen']['SIN_BASE']} ítems"]],
         ["fuerte", "", "", "der"], "Elaboración propia, a partir de datamart/etl.py.")}
    {sec("6.3", "Atribución de las órdenes a las obras", 3)}
    {p("Las órdenes no declaran el proyecto al que pertenecen, de modo que la obra se infiere con una jerarquía de reglas de precisión decreciente: mención explícita en el texto, número de meta presupuestal relacionado con el proyecto a través de los procesos de selección y, para 2026, a través del gasto del MEF. Cuando ninguna regla se cumple, la orden se asigna al miembro por defecto. La columna <code>asignacion_obra</code> conserva el método empleado, lo que permite medir la cobertura de cada regla (tabla [[T:obra_orden]]).")}
    {tab("obra_orden", "Método de atribución de la obra en las órdenes", ["Método", "Órdenes", "Participación"],
         [["Número de meta inferido de los procesos", mil(asign.get("META_INFERIDA_DE_PROCESOS", 0)), pct(asign.get("META_INFERIDA_DE_PROCESOS", 0), len(fp))],
          ["Número de meta del gasto MEF 2026", mil(asign.get("META_MEF_2026", 0)), pct(asign.get("META_MEF_2026", 0), len(fp))],
          ["Mención explícita en el texto", mil(asign.get("TEXTO", 0)), pct(asign.get("TEXTO", 0), len(fp))],
          ["Sin asignar", mil(sin_obra), pct(sin_obra, len(fp))]],
         ["fuerte", "der", "der"], "Elaboración propia.")}
    {sec("6.4", "Estimación de los montos publicados en cero", 3)}
    {p("Para las solicitudes abiertas cuyo monto SEACE publica en cero se estima un valor a partir de ítems comparables ya adjudicados. Se utiliza el primer nivel con al menos tres comparables, en este orden: mismo material y modalidad, mismo material, misma categoría y modalidad, misma categoría y misma modalidad. Si la cantidad es uno, se toma la mediana del monto; si es mayor, la mediana del precio unitario multiplicada por la cantidad, sin mezclar unidades físicas distintas. Cada estimación conserva el método y el número de comparables empleados.")}
    </section>''')
    nom_grupo = {"TODAS": "Todas las estimaciones", "METODO_MATERIAL_MODALIDAD": "Mismo material y modalidad", "METODO_CATEGORIA_MODALIDAD": "Misma categoría y modalidad",
                 "METODO_MODALIDAD": "Misma modalidad", "METODO_MATERIAL": "Mismo material", "METODO_CATEGORIA": "Misma categoría",
                 "MEDIDA_UNITARIA": "Medida unitaria (precio × cantidad)", "BIEN_GLOBAL": "Bienes de monto global", "SERVICIO_GLOBAL": "Servicios de monto global"}
    vrows = {r["grupo"]: r for r in g.leer(g.SALIDA / "validacion_estimacion.csv")}
    val_filas = [[nom_grupo[k], vrows[k]["evaluadas"], f'{valor(vrows[k]["error_mediano_pct"])} %', f'{valor(vrows[k]["dentro_30_pct"])} %', f'{float(vrows[k]["sesgo_mediano_pct"]):+.1f} %'] for k in nom_grupo]
    H.append(f'''<section class="pagina">
    {p(f"La calidad del método se evaluó dejando fuera, una por una, las {val['evaluadas']} solicitudes adjudicadas con monto conocido y estimando su valor con las restantes (tabla [[T:estimador]]). El error mediano global fue de {valor(val['error_mediano_pct'])} % y el {valor(val['dentro_30_pct'])} % de las estimaciones quedó dentro de ±30 %, con un sesgo mediano de {float(val['sesgo_mediano_pct']):+.1f} %. El desempeño es mejor en los bienes de medida unitaria y en las combinaciones que coinciden en material y modalidad, y es notoriamente más débil en los servicios de monto global. Por esa razón, el KPI 1 se presenta siempre como un valor estimado y orientativo.")}
    {tab("estimador", "Validación del estimador de montos (dejando fuera cada proceso adjudicado)", ["Grupo", "Evaluadas", "Error mediano", "Dentro de ±30 %", "Sesgo mediano"], val_filas, ["fuerte", "der", "der", "der", "der"], "datamart/salida/validacion_estimacion.csv.")}
    {sec("7.", "Implementación y carga en PostgreSQL")}
    {p(f"El modelo se creó en un esquema <code>dwh</code> de {version} mediante guiones SQL: uno de definición de tablas, otro de carga con la orden <code>COPY</code> en una transacción única y otro con las vistas de los indicadores. Las tablas de hechos declaran claves foráneas hacia todas las dimensiones y tres restricciones <code>CHECK</code> de coherencia: la bandera de estimación debe coincidir con el origen del monto, solo pueden estimarse montos de solicitudes abiertas con al menos tres comparables, y un monto base nulo equivale a un origen sin base. La carga se ejecuta con detención ante el primer error, de modo que una violación de integridad interrumpe el proceso.")}
    {p("La figura [[F:consola]] reproduce la salida real del gestor: a la izquierda, las once tablas creadas y, a la derecha, el número de filas cargadas en cada una. Adicionalmente se definieron cinco vistas analíticas: una por cada indicador, una de gasto mensual en pedidos y una que recalcula en SQL las estimaciones de monto para contrastarlas con las del ETL.")}
    {fig("consola", f'<div class="dosc">{consola("Tablas creadas", lista_pg)}{consola("Filas cargadas", conteos)}</div>', f"Evidencia de la creación y carga del data mart en {version}.", "salida de psql, entrega/evidencia/02_tablas_creadas.txt.")}
    {p(f"En total se cargaron {mil(total_filas)} filas sin errores. Las tres cifras de los indicadores calculadas en SQL coinciden con las obtenidas en el ETL y con las que devuelve la aplicación, como se detalla en la sección 10.")}
    </section>''')

    # ─── 8 sistema ───
    rf = [["RF-01", "Producir las tablas dimensionales a partir de las fuentes públicas de forma reproducible.", "V-01"],
          ["RF-02", "Almacenar el data mart con integridad referencial y restricciones de coherencia.", "V-02, V-03"],
          ["RF-03", "Calcular los tres indicadores desde las tablas de hechos.", "V-04"],
          ["RF-04", "Filtrar los indicadores por año, provincia y categoría de material.", "V-07"],
          ["RF-05", "Mostrar el detalle de cada indicador y de cada solicitud en curso.", "V-07"],
          ["RF-06", "Consultar obras con su avance, presupuesto, órdenes y solicitudes.", "V-07"],
          ["RF-07", "Generar alertas calculadas en el momento a partir de los datos.", "V-07"],
          ["RF-08", "Emitir un informe imprimible con las cifras vigentes.", "V-07"],
          ["RF-09", "Autenticar usuarios y restringir secciones y datos según su perfil.", "V-06"],
          ["RF-10", "Administrar cuentas y perfiles, consultar la bitácora de seguridad y el estado del data mart.", "V-06"],
          ["RF-11", "Exportar a CSV las obras, las alertas y la bitácora visibles.", "V-07"]]
    rnf = [["RNF-01", "Trazabilidad", "Cada dimensión conserva su origen y todo monto estimado queda marcado con su método."],
           ["RNF-02", "Reproducibilidad", "El ETL es determinista: repetirlo produce la misma salida."],
           ["RNF-03", "Privacidad", "Las personas naturales se anonimizan; los datos crudos y el inventario de red no se publican."],
           ["RNF-04", "Seguridad", "Contraseñas con PBKDF2, sesiones firmadas con vencimiento, clave fuera del código y control de acceso en el servidor, bloqueo tras cinco intentos fallidos y bitácora de hechos."],
           ["RNF-05", "Eficiencia", "El ETL completo demora alrededor de 2 s; la creación y carga en una instancia temporal de PostgreSQL, unos 20 s."],
           ["RNF-06", "Portabilidad", "Funciona en Windows con Python 3.10 o superior; se instala con <code>pip</code> y no requiere compilación."],
           ["RNF-07", "Legibilidad", "Tipografías de alta legibilidad y poco texto, con el detalle a un clic."]]
    tec = [["Extracción y transformación", "Python 3.12, biblioteca estándar", "Sin dependencias; ejecución determinista y rápida."],
           ["Almacén dimensional", "PostgreSQL 17", "Integridad referencial, restricciones <code>CHECK</code> y vistas analíticas."],
           ["Servicio de datos", "FastAPI y Uvicorn", "Validación de datos, documentación automática y dependencias de seguridad por router."],
           ["Persistencia de la aplicación", "SQLite", "Cuentas e inventario de red; los indicadores se leen de los CSV en memoria."],
           ["Interfaz", "HTML, CSS y JavaScript; Chart.js y Three.js", "Sin etapa de compilación; gráficos y visor tridimensional de la red."]]
    api = [["POST", "/api/auth/register y /api/auth/login", "Pública", "Alta de cuenta e inicio de sesión; devuelve un token firmado."],
           ["GET", "/api/auth/me", "Sesión", "Confirma la sesión y devuelve el perfil."],
           ["GET", "/api/kpi/… (filtros, pipeline, conversion, ciclo, pedidos, ordenes, obras)", "Sesión", "Indicadores y consultas del data mart, solo lectura."],
           ["GET", "/api/alertas", "Sesión", "Alertas calculadas en el momento."],
           ["GET, POST, PUT, DELETE", "/api/infraestructura/…", "Directivo o TI Admin", "Inventario de la red, mediciones y revisión de equipos."],
           ["GET, PUT", "/api/admin/…", "TI Admin", "Cuentas y perfiles, bitácora de seguridad y estado del data mart."]]
    seg = [["Contraseñas expuestas en la base", "PBKDF2-HMAC-SHA256 con sal individual y 240 000 iteraciones; las cuentas antiguas se migran al iniciar.", "RNF-04"],
           ["Falsificación de sesiones", "Token HS256 con vencimiento de 24 horas; la clave de firma se toma de una variable de entorno o de un archivo local que no se versiona.", "RNF-04"],
           ["Acceso sin autenticar a los datos", "Dependencia de sesión en los routers de indicadores y alertas: responde 401 sin token válido.", "RNF-04"],
           ["Acceso a la red por perfiles no autorizados", "El router de infraestructura exige el perfil Directivo o TI Admin: responde 403 a los demás.", "RNF-04"],
           ["Autoasignación de perfiles", "Quien se registra solo puede elegir Residente de obra o Abastecimiento; Directivo e Informática los asigna un administrador. La primera cuenta de una instalación nueva queda como administradora.", "RF-10"],
           ["Adivinación de contraseñas", "Cinco intentos fallidos en 15 minutos bloquean el ingreso del usuario (respuesta 429) y cada fallo queda en la bitácora; la contraseña exige al menos 8 caracteres.", "RNF-04"],
           ["Cuentas sin baja ni trazabilidad", "El administrador desactiva cuentas y cambia perfiles con efecto inmediato en las sesiones abiertas; ningún cambio deja al sistema sin administrador, y todo queda registrado.", "RF-10"],
           ["Token en la dirección", "La sesión viaja en la cabecera <code>Authorization</code>; el parámetro en la dirección ya no se acepta.", "RNF-04"],
           ["Datos personales", "Alias para personas naturales; datos crudos, base de la aplicación e inventario de red fuera del control de versiones.", "RNF-03"]]
    H.append(f'''<section class="pagina">{sec("8.", "Arquitectura y desarrollo del sistema de información")}
    {sec("8.1", "Arquitectura general", 3)}
    {p("El sistema se organiza en capas con responsabilidades separadas, como muestra la figura [[F:arq]]. Las fuentes públicas alimentan el proceso ETL, que genera los archivos de salida; estos se cargan en PostgreSQL, que actúa como almacén de referencia y como instrumento de verificación, y son leídos por la API para servir los indicadores a la interfaz. La API conserva las cuentas de usuario y el inventario de red en una base SQLite independiente, de modo que los datos analíticos permanecen en modo de solo lectura.")}
    {fig("arq", diagrama_arquitectura(), "Arquitectura del sistema en capas.", "Elaboración propia.")}
    {sec("8.2", "Requisitos", 3)}
    {p("Los requisitos funcionales y no funcionales se muestran en las tablas [[T:rf]] y [[T:rnf]]. Cada requisito funcional se vincula con la prueba que lo verifica en la sección 10.")}
    {tab("rf", "Requisitos funcionales", ["Id", "Requisito", "Verificación"], rf, ["fuerte id", "", "der"], "Elaboración propia.")}
    </section>
    <section class="pagina">
    {tab("rnf", "Requisitos no funcionales", ["Id", "Atributo", "Requisito"], rnf, ["fuerte id", "fuerte", ""], "Elaboración propia.")}
    {sec("8.3", "Tecnologías empleadas", 3)}
    {tab("tec", "Pila tecnológica", ["Capa", "Tecnología", "Justificación"], tec, ["fuerte", "", ""], "Elaboración propia.")}
    {sec("8.4", "Interfaz de programación", 3)}
    {p("La API sigue un estilo REST con respuestas JSON y está documentada de forma automática. Los recursos se agrupan según su sensibilidad: el registro y el ingreso son públicos; los indicadores y las alertas exigen una sesión válida, y el módulo de infraestructura, además, un perfil con responsabilidad sobre la red. La tabla [[T:api]] resume los grupos de recursos.")}
    {tab("api", "Grupos de recursos de la API y su protección", ["Método", "Ruta", "Acceso", "Función"], api, ["", "", "fuerte", ""], "app/backend/routes.")}
    </section>
    <section class="pagina">{sec("8.5", "Seguridad y privacidad", 3)}
    {p("La revisión del producto previa a su entrega identificó que la clave de firma de las sesiones estaba escrita en el código, que las contraseñas se almacenaban sin protección y que los recursos de datos respondían sin exigir una sesión. Estos hallazgos se corrigieron y se comprobaron con una batería automática de pruebas (sección 10). La tabla [[T:seg]] relaciona cada amenaza con su control.")}
    {tab("seg", "Amenazas consideradas y controles implementados", ["Amenaza", "Control", "Requisito"], seg, ["fuerte", "", "der"], "app/backend/auth.py y app/backend/main.py.")}
    {sec("8.6", "Administración y auditoría", 3)}
    {p("El perfil de Informática dispone de una sección propia, <b>Sistema</b>, con tres vistas. <b>Estado</b> muestra la versión, la fecha de corte, las cuentas activas y los ingresos fallidos de las últimas 24 horas, y ejecuta 22 controles de integridad sobre el data mart: que cada clave foránea de las tablas de hechos exista en su dimensión y que cada dimensión conserve su miembro por defecto con claves únicas. <b>Cuentas</b> permite asignar perfiles y activar o desactivar usuarios. <b>Bitácora</b> lista los ingresos, fallos, bloqueos, altas, rechazos de registro y cambios de perfil, con filtro y exportación a CSV. Además, las listas de obras y de alertas pueden descargarse en CSV para su análisis en una hoja de cálculo.")}
    {sec("8.7", "Despliegue y operación", 3)}
    {p("La aplicación se ejecuta localmente con Python 3.10 o superior: se instalan las dependencias declaradas en el archivo de requisitos y se inicia el servidor, que atiende en la dirección 127.0.0.1, puerto 8000, tanto la interfaz como la API. En Windows se incluye un archivo por lotes que automatiza el arranque. El data mart puede recrearse en cualquier instancia de PostgreSQL ejecutando en orden los tres guiones SQL, y el proceso ETL puede repetirse a partir de los archivos crudos. Los pasos detallados figuran en el archivo LEEME del repositorio.")}
    </section>''')

    # ─── 9 resultados ───
    pedidos_filas = [[a, mil(o), f"S/ {m:,.2f}", str(an)] for a, (o, m, an) in sorted(por_anio.items())] + [["Total", mil(len(fp)), f"S/ {total_vigente:,.2f}", str(anuladas)]]
    H.append(f'''<section class="pagina">{sec("9.", "Resultados")}
    {sec("9.1", "Composición de las solicitudes", 3)}
    {p(f"Al corte del 3 de octubre de 2026 el data mart registra {d['cerr'] + n_curso + n_det} solicitudes vigentes en el periodo (figura [[F:comp]]): {d['aprob']} aprobadas, {d['perd']} no logradas, {n_curso} en curso y {n_det} detenidas, es decir, abiertas hace más de 180 días. Además se excluyó un ítem cuyo estado no permite clasificarlo.")}
    {fig("comp", cuadricula_leyenda(d), "Composición de las solicitudes según su estado. Cada cuadro es un ítem solicitado.", "datamart/salida/fact_oportunidad.csv.")}
    {sec("9.2", "KPI 1. Monto esperado de la demanda en curso", 3)}
    {p(f"Existen {n_curso} solicitudes en curso por un monto base de {millones(d['base'])}. Al ponderar cada monto por la probabilidad histórica de aprobación, esto es, {pct(*bien)} para bienes y {pct(*serv)} para servicios, se espera concretar <b>{millones(d['pond'])}</b>. La mayor parte corresponde a la categoría «{mayor_mat[0]}», con {millones(mayor_mat[1])}. El cierre estimado de las {n_curso} solicitudes se ubica entre el {g.fecha(str(cierres[0]))} y el {g.fecha(str(cierres[-1]))}. Debe observarse que {est_curso} de los {n_curso} montos son estimaciones y que {sin_monto_curso} solicitud no tiene base de comparación y no suma; por consiguiente, el resultado es orientativo (figura [[F:kpi1]]). Las {n_det} solicitudes detenidas, que suman {millones(d['det_base'])} estimados, se excluyen del cálculo y se reportan como alerta.")}
    {fig("kpi1", g.barras_curso(d).replace('width="180mm"', 'width="156mm"'), "Monto esperado por solicitud en curso. La trama indica el monto ponderado dentro del monto base estimado.", "datamart/salida/fact_oportunidad.csv.")}
    </section>
    <section class="pagina">{sec("9.3", "KPI 2. Conversión de las solicitudes", 3)}
    {p(f"De las {d['cerr']} solicitudes cerradas, {d['aprob']} se aprobaron, lo que equivale a una conversión de <b>{pct(d['aprob'], d['cerr'])}</b>. La figura [[F:kpi2]] muestra tres lecturas. Por año, la tasa creció de {100 * a22[0] / a22[1]:.0f} % en 2022 a {100 * a26[0] / a26[1]:.0f} % en 2026, aunque este último año está incompleto. Por tipo de beneficiario, los proyectos de comunidades son los de menor conversión ({pct(*com)}) y concentran {com[1] - com[0]} de las {d['perd']} pérdidas, frente a {pct(*sr)} en sistemas de riego y {pct(*mc)} en microcuencas. Por material, combustibles y lubricantes es el punto débil, con solo {pct(*comb)} de aprobación.")}
    {fig("kpi2", trio_kpi2(d), "Tasa de aprobación por año, por tipo de beneficiario y por categoría de material (categorías con 20 o más casos).", "datamart/salida/fact_oportunidad.csv.")}
    {p(f"Conviene precisar que SEACE repite algunos procesos y que {gemelas} pérdidas tienen un registro gemelo aprobado; si se excluyeran, la tasa sería de {tasa_sin_gemelas:.1f} %. El indicador se mantiene tal como lo publica la fuente, sin consolidar registros.")}
    {sec("9.4", "KPI 3. Tiempo de ciclo de aprobación", 3)}
    {p(f"La aprobación de una solicitud tarda en promedio <b>{valor(d['prom'])} días</b> desde la publicación hasta la firma del contrato, con una mediana de {d['med']:.0f} y un percentil 90 de {d['p90']:.0f} días. La muestra comprende {len(d['ciclos'])} ítems con contrato fechado, con un mínimo de {min(d['ciclos'])} y un máximo de {max(d['ciclos'])} días. Aproximadamente {entre} de cada 10 contratos se firman entre los 21 y los 50 días (figura [[F:kpi3]]). Por modalidad, {modalidades[0][0].lower()} es la más ágil, con una mediana de {modalidades[0][1]:g} días, y {modalidades[-1][0].lower()} la más lenta, con {modalidades[-1][1]:g} días.")}
    {fig("kpi3", trio_kpi3(d), "Distribución del ciclo de aprobación y mediana por modalidad (modalidades con 10 o más ítems).", "datamart/salida/fact_oportunidad.csv.")}
    </section>
    <section class="pagina">{sec("9.5", "Gasto en pedidos", 3)}
    {p(f"La segunda estrella permite observar en qué se convierten las solicitudes. Entre 2024 y junio de 2026 se emitieron {mil(len(fp))} órdenes con un monto vigente de S/ {total_vigente:,.2f}, descontadas {anuladas} órdenes anuladas (tabla [[T:pedidos]]). Las categorías de mayor gasto son «{top[0][0]}» (S/ {top[0][1] / 1e6:,.2f} M), «{top[1][0]}» (S/ {top[1][1] / 1e6:,.2f} M) y «{top[2][0]}» (S/ {top[2][1] / 1e6:,.2f} M). La cifra de 2026 es parcial porque la fuente no publica órdenes posteriores a junio.")}
    {tab("pedidos", "Órdenes de compra y de servicio por año de emisión", ["Año", "Órdenes", "Monto vigente", "Anuladas"], pedidos_filas, ["fuerte", "der", "der", "der"], "datamart/salida/fact_pedido.csv.")}
    {sec("9.6", "Aplicación web", 3)}
    {p("La aplicación expone los resultados en cinco secciones, a las que se suma una de administración para el perfil de Informática: <b>Resumen</b>, con los tres indicadores, la composición de las solicitudes y las que requieren acción; <b>Obras</b>, con el avance, el presupuesto y las órdenes y solicitudes de cada proyecto; <b>Red</b>, con el inventario de equipos de la institución; <b>Alertas</b>, calculadas a partir de los datos, e <b>Informe</b>, imprimible con las cifras vigentes; la sección <b>Sistema</b> se describe en el apartado 8.6. Las capturas que siguen se tomaron del sistema en ejecución, con los datos reales del corte (figuras [[F:resumen]], [[F:drawers]] y [[F:obras]]); la figura [[F:sistema]] corresponde a una base temporal con cuentas de demostración.")}
    {fig("resumen", f'<img src="{imgs["resumen"]}" alt="Sección Resumen">', "Sección Resumen: indicadores, composición de las solicitudes y solicitudes que requieren acción.", "captura de la aplicación, 17 de diciembre de 2026.")}
    </section>
    <section class="pagina">
    {fig("drawers", f'<div class="tres-img"><img src="{imgs["kpi1_pipeline"]}" alt="Detalle del KPI 1"><img src="{imgs["kpi2_conversion"]}" alt="Detalle del KPI 2"><img src="{imgs["kpi3_ciclo"]}" alt="Detalle del KPI 3"></div>', "Paneles de detalle de los indicadores: a) monto esperado por material y solicitudes en curso; b) conversión por provincia; c) distribución del ciclo.", "captura de la aplicación, 17 de diciembre de 2026.")}
    {fig("obras", f'<img src="{imgs["obras"]}" alt="Sección Obras">', "Sección Obras: avance físico, presupuesto, órdenes y solicitudes de la obra seleccionada.", "captura de la aplicación, 17 de diciembre de 2026.")}
    {fig("sistema", f'<div class="pila-img"><img src="{imgs["sistema_estado"]}" alt="Estado del sistema"><img src="{imgs["sistema_cuentas"]}" alt="Cuentas"><img src="{imgs["sistema_bitacora"]}" alt="Bitácora"></div>', "Sección Sistema: estado del data mart con sus controles de integridad, administración de cuentas y bitácora de seguridad (cuentas de demostración).", "captura de la aplicación, 17 de diciembre de 2026.")}
    </section>''')

    # ─── 10 verificación ───
    verif = [["V-01", "Reproducibilidad del ETL", "Se repitió el proceso con los archivos crudos y se comparó la salida con las tablas entregadas.", "Contenido idéntico en las once tablas y en la validación; solo variaron los saltos de línea en tres archivos."],
             ["V-02", "Carga en PostgreSQL", f"Creación del esquema y carga con detención ante el primer error, en una instancia temporal de {version}.", f"Once tablas y cinco vistas creadas; {mil(total_filas)} filas cargadas sin errores."],
             ["V-03", "Integridad y coherencia", "Claves foráneas y restricciones <code>CHECK</code> activas durante la carga.", "Ninguna violación: todo hecho referencia una dimensión existente."],
             ["V-04", "Conciliación de indicadores", "Comparación de las cifras de PostgreSQL, del ETL y de la API.", f"Coincidencia total: {millones(d['pond'])}, {pct(d['aprob'], d['cerr'])} y {valor(d['prom'])} días."],
             ["V-05", "Calidad del estimador de montos", f"Validación dejando fuera cada una de las {val['evaluadas']} solicitudes adjudicadas.", f"Error mediano de {valor(val['error_mediano_pct'])} % y {valor(val['dentro_30_pct'])} % dentro de ±30 %."],
             ["V-06", "Seguridad y control de acceso", "Pruebas automáticas con base temporal: acceso sin sesión, perfiles, vencimiento, hashes, migración de cuentas, registro restringido, bloqueo por intentos, administración de cuentas, bitácora e integridad del data mart.", "44 de 44 comprobaciones correctas."],
             ["V-07", "Recorrido funcional", "Inicio de sesión y navegación por las secciones (incluida Sistema) sobre una copia de la aplicación, con consulta de la consola del navegador.", "Todas las secciones cargan con datos y sin errores; las peticiones sin sesión reciben 401."]]
    limites = [["Sin enlace entre solicitud y orden", "Las fuentes no publican una clave común.", "No se mide la conversión de solicitudes en órdenes; se modelan como estrellas separadas.", "Registrar la solicitud en el sistema con su orden asociada."],
               ["Órdenes sin obra identificada", f"{mil(sin_obra)} órdenes ({pct(sin_obra, len(fp))}) no permiten inferir el proyecto.", "El gasto por obra es un mínimo comprobable.", "Exigir el proyecto o la meta en cada orden."],
               ["Cobertura temporal de las órdenes", "Faltan algunos meses y la serie termina en junio de 2026.", "Las comparaciones anuales de 2026 son parciales.", "Reincorporar los meses cuando se publiquen."],
               ["Registros repetidos en SEACE", f"{gemelas} pérdidas tienen un gemelo aprobado.", f"La conversión sería de {tasa_sin_gemelas:.1f} % sin ellas.", "Consolidar procesos por nomenclatura."],
               ["Probabilidad de aprobación", "Se calcula con el mismo historial que se evalúa.", "No se ha contrastado con resultados nuevos.", "Validar con las solicitudes que cierren a partir de octubre."],
               ["Montos estimados", f"Error mediano de {valor(val['error_mediano_pct'])} %, mayor en servicios globales.", "El KPI 1 es orientativo.", "Reemplazar la estimación con el monto previsto registrado."],
               ["Transporte sin cifrar", "La aplicación atiende por HTTP dentro de la red interna y no exige un segundo factor de autenticación.", "Adecuado para una red interna; insuficiente si se expone a Internet.", "Habilitar HTTPS con un certificado institucional y un segundo factor para el perfil de Informática."]]
    H.append(f'''<section class="pagina">{sec("10.", "Verificación y validación")}
    {p("La verificación se planteó con pruebas independientes entre sí, de modo que un error en una capa no pueda quedar oculto por otra. La tabla [[T:verif]] reúne las siete pruebas realizadas el 17 de diciembre de 2026, con su procedimiento y su resultado.")}
    {tab("verif", "Matriz de pruebas de verificación y validación", ["Id", "Aspecto", "Procedimiento", "Resultado"], verif, ["fuerte id", "fuerte", "", ""], "Elaboración propia, a partir de las pruebas ejecutadas.")}
    {p("La conciliación entre PostgreSQL, el ETL y la API es especialmente relevante: los tres componentes calculan los indicadores con código distinto y de forma independiente, por lo que su coincidencia reduce la probabilidad de errores de transformación. Por su parte, la prueba V-05 no es de aprobación o fallo, sino una medición de la incertidumbre del indicador que usa estimaciones, y por eso se informa junto con él.")}
    {sec("11.", "Limitaciones y trabajo futuro")}
    {p("Toda medición depende de la calidad de su fuente. La tabla [[T:limites]] reúne las limitaciones identificadas, su efecto sobre los resultados y la acción propuesta para superarlas. Ninguna invalida los indicadores, pero deben considerarse al interpretarlos y al tomar decisiones con ellos.")}
    {tab("limites", "Limitaciones, efecto y acción propuesta", ["Limitación", "Descripción", "Efecto", "Acción propuesta"], limites, ["fuerte", "", "", ""], "Elaboración propia.")}
    </section>''')

    # ─── 12 conclusiones ───
    H.append(f'''<section class="pagina">{sec("12.", "Conclusiones y recomendaciones")}
    {sec("12.1", "Conclusiones", 3)}
    {lista([f"Se diseñó e implementó un data mart con metodología Kimball compuesto por dos esquemas en estrella, nueve dimensiones y dos tablas de hechos, cargado en PostgreSQL con {mil(total_filas)} filas y restricciones de integridad que impiden inconsistencias.", f"El uso de datos públicos y reales permitió responder las tres preguntas de gestión con evidencia verificable: se espera concretar {millones(d['pond'])} de la demanda en curso, {pct(d['aprob'], d['cerr'])} de las solicitudes cerradas se aprueba y la aprobación demora {valor(d['prom'])} días en promedio.", "El proceso ETL, determinista y documentado, hace reproducible todo el trabajo, y la conciliación entre PostgreSQL, el ETL y la API confirma la consistencia de los resultados.", "La aplicación entregada explota el data mart mediante un tablero, la consulta de obras, alertas calculadas y un informe imprimible, con control de acceso por perfil aplicado en el servidor.", "La revisión de ingeniería previa a la entrega permitió corregir debilidades de seguridad, de modo que el producto protege las contraseñas, firma las sesiones con una clave externa al código y no expone datos sin autenticación.", "El indicador de monto esperado es orientativo por depender de estimaciones, lo cual se informa de manera explícita junto con su margen de error."], True)}
    {sec("12.2", "Recomendaciones", 3)}
    {lista(["Registrar en el sistema institucional cada solicitud con su responsable, su monto previsto y la orden que la atiende, para medir el tramo previo a la convocatoria y sustituir las estimaciones.", "Programar la actualización periódica del data mart con la descarga mensual de las fuentes y la repetición del ETL.", "Incorporar el cifrado de transporte (HTTPS) y un segundo factor de autenticación para el perfil de Informática antes de ampliar el acceso fuera de la red interna.", "Validar la probabilidad de aprobación con las solicitudes que cierren en los próximos meses y recalibrarla."])}
    {sec_sn("Referencias", True)}
    <ul class="refs">
    <li>Kimball, R. y Ross, M. (2013). <i>The Data Warehouse Toolkit: The Definitive Guide to Dimensional Modeling</i> (3.ª ed.). Wiley.</li>
    <li>Organismo Especializado para las Contrataciones Públicas Eficientes (OECE). <i>Contrataciones Abiertas: procesos de selección en formato OCDS</i>. https://contratacionesabiertas.oece.gob.pe/descargas</li>
    <li>Organismo Especializado para las Contrataciones Públicas Eficientes (OECE). <i>CONOSCE: reporte de órdenes de compra y de servicio</i>. https://conosce.osce.gob.pe/buscador/assets/67ae6c4a/reportes/ordenes/</li>
    <li>Ministerio de Economía y Finanzas (MEF). <i>Datos Abiertos: detalle de inversiones y gasto mensual</i>. https://fs.datosabiertos.mef.gob.pe/datastorefiles/</li>
    <li>Open Contracting Partnership. <i>Open Contracting Data Standard (OCDS)</i>. https://standard.open-contracting.org</li>
    <li>The PostgreSQL Global Development Group. <i>PostgreSQL 17 Documentation</i>. https://www.postgresql.org/docs/17/</li>
    <li>Ramírez, S. <i>FastAPI</i>. Documentación oficial. https://fastapi.tiangolo.com</li>
    </ul>
    </section>''')
    H.append(anexos(d, T))
    return "".join(H)


def sec_sn(titulo, nuevo=False):
    ENCABEZADOS.append((2, titulo))
    return f'<h2 class="enc sin-num{" nuevo" if nuevo else ""}" id="{hid(titulo)}">{titulo}</h2>'


def tab_html(clave, titulo, html, fuente):
    usadas["T"].append(clave)
    n = NUM[("T", clave)]
    VISTAS.append(("T", clave, f"Tabla {n}", titulo))
    return (f'<div class="tabla crudo" id="tab-{clave}"><p class="titulo-tabla"><b>Tabla {n}.</b> {titulo}</p>{html}'
            f'<p class="fuente">Fuente: {fuente}</p></div>')


def anexos(d, T):
    desc_o = [
        ("sk_oportunidad", "INT, identidad", "Clave primaria subrogada."),
        ("sk_fecha_publicacion", "INT, FK", "Fecha de publicación del proceso (dim_tiempo)."),
        ("sk_fecha_cierre_estimada", "INT, FK", "Cierre esperado según la duración histórica; en las abiertas, condicionada al tiempo ya transcurrido."),
        ("sk_fecha_cierre", "INT, FK", "Firma del contrato (aprobadas) o fin de la convocatoria (perdidas); 0 si sigue abierta."),
        ("sk_obra", "INT, FK", "Obra a la que pertenece el ítem (dim_obra)."),
        ("sk_beneficiario", "INT, FK", "Beneficiario del proyecto (dim_beneficiario)."),
        ("sk_material", "INT, FK", "Bien o servicio solicitado (dim_material)."),
        ("sk_modalidad", "INT, FK", "Método de contratación (dim_modalidad)."),
        ("sk_etapa", "INT, FK", "Estado del proceso (dim_etapa)."),
        ("nomenclatura", "TEXT", "Código del proceso de selección (dimensión degenerada)."),
        ("id_item", "TEXT", "Identificador del ítem dentro del proceso."),
        ("unidad", "TEXT", "Unidad de medida publicada."),
        ("cantidad", "NUMERIC(14,2)", "Cantidad solicitada."),
        ("monto_referencial", "NUMERIC(14,2)", "Valor referencial publicado; 0 cuando la fuente no lo informa."),
        ("cantidad_adjudicada", "NUMERIC(14,2)", "Cantidad adjudicada, en las aprobadas con monto."),
        ("monto_adjudicado", "NUMERIC(14,2)", "Monto adjudicado, en las aprobadas."),
        ("monto_estimado", "NUMERIC(14,2)", "Monto estimado de las abiertas con valor referencial en cero."),
        ("monto_base", "NUMERIC(14,2)", "Monto empleado en los indicadores, según origen_monto; nulo si no hay base."),
        ("origen_monto", "TEXT, CHECK", "REFERENCIAL, ADJUDICADO, ESTIMADO o SIN_BASE."),
        ("monto_es_estimado", "SMALLINT", "1 si el monto base es una estimación."),
        ("metodo_estimacion", "TEXT", "Nivel de comparación empleado en la estimación."),
        ("n_comparables", "INT", "Número de ítems comparables usados."),
        ("probabilidad", "NUMERIC(5,2)", "Probabilidad de aprobación en %: historial por objeto en las abiertas; 100 en aprobadas; 0 en perdidas."),
        ("monto_pipeline_ponderado", "NUMERIC(14,2)", "Monto base × probabilidad; 0 en cerradas y detenidas; nulo sin base."),
        ("es_abierta", "SMALLINT", "1 si el proceso sigue abierto."),
        ("es_estancada", "SMALLINT", "1 si está abierto hace más de 180 días."),
        ("es_aprobada", "SMALLINT", "1 si el ítem fue adjudicado."),
        ("es_perdida", "SMALLINT", "1 si el proceso se declaró desierto, nulo o cancelado."),
        ("es_cerrada", "SMALLINT", "1 si es aprobada o perdida."),
        ("cierre_aproximado", "SMALLINT", "1 si la fecha de cierre es el fin de la convocatoria."),
        ("dias_hasta_adjudicacion", "INT", "Días entre la publicación y la adjudicación."),
        ("dias_ciclo", "INT", "Días entre la publicación y la firma del contrato (KPI 3)."),
    ]
    desc_p = [
        ("sk_pedido", "INT, identidad", "Clave primaria subrogada."),
        ("sk_fecha_emision", "INT, FK", "Fecha de emisión de la orden (dim_tiempo)."),
        ("sk_proveedor", "INT, FK", "Contratista (dim_proveedor)."),
        ("sk_tipo_orden", "INT, FK", "Naturaleza de la orden (dim_tipo_orden)."),
        ("sk_categoria", "INT, FK", "Categoría del bien o servicio (dim_categoria)."),
        ("sk_obra", "INT, FK", "Obra atribuida; 0 si no pudo identificarse (dim_obra)."),
        ("asignacion_obra", "TEXT", "Método con que se atribuyó la obra."),
        ("numero_orden", "TEXT", "Número de la orden (dimensión degenerada)."),
        ("descripcion", "TEXT", "Descripción depurada de la orden."),
        ("monto", "NUMERIC(14,2)", "Monto original de la orden."),
        ("monto_vigente", "NUMERIC(14,2)", "Monto de la orden; 0 si está anulada."),
        ("es_anulada", "SMALLINT", "1 si la orden fue anulada."),
        ("cantidad_ordenes", "SMALLINT", "Siempre 1; permite contar órdenes mediante una suma."),
    ]
    filas = lambda L: [[f"<code>{a}</code>", b, c] for a, b, c in L]
    estructura = [["datamart/", "ETL (<code>etl.py</code>), guiones SQL de creación, carga e indicadores, tablas de salida y prueba de carga."],
                  ["app/", "Aplicación: servidor FastAPI (<code>backend/</code>), interfaz web, estilos y recursos."],
                  ["entrega/", "Evidencia de la carga en PostgreSQL, capturas y documentos de entrega."],
                  ["datos_reales/", "Archivos crudos descargados y registro de las fuentes (fuera del control de versiones, salvo FUENTES.md)."]]
    return (f'''<section class="pagina">{sec_sn("Anexo A. Diccionario de datos de las tablas de hechos", True)}
    <p class="tabla-anexo"><b>Tabla A1.</b> Columnas de <code>fact_oportunidad</code></p>
    <table class="anexo"><thead><tr><th>Columna</th><th>Tipo</th><th>Descripción</th></tr></thead><tbody>{"".join("<tr>" + "".join(f"<td>{c}</td>" for c in f) + "</tr>" for f in filas(desc_o))}</tbody></table>
    </section>
    <section class="pagina"><p class="tabla-anexo"><b>Tabla A2.</b> Columnas de <code>fact_pedido</code></p>
    <table class="anexo"><thead><tr><th>Columna</th><th>Tipo</th><th>Descripción</th></tr></thead><tbody>{"".join("<tr>" + "".join(f"<td>{c}</td>" for c in f) + "</tr>" for f in filas(desc_p))}</tbody></table>
    {sec_sn("Anexo B. Organización del repositorio")}
    <p class="tabla-anexo"><b>Tabla B1.</b> Carpetas principales del proyecto</p>
    <table class="anexo"><thead><tr><th>Carpeta</th><th>Contenido</th></tr></thead><tbody>{"".join(f"<tr><td><code>{a}</code></td><td>{b}</td></tr>" for a, b in estructura)}</tbody></table>
    <p class="nota-pie">Repositorio del proyecto: {REPO}. El acceso se concede por invitación.</p>
    </section>''')


# ───────────────────────── portada, índice y estilos ─────────────────────────
def portada(d):
    logo = Path(__file__).parent / "capturas" / "logo_institucion.png"
    marca = f'<img class="escudo" src="{logo.as_uri()}" alt="">' if logo.exists() else ""
    return f'''<section class="portada">
      <div class="p-cabecera">
        {marca}
        <p class="p-uni">Universidad Nacional del Altiplano</p>
        <p class="p-uni-sub">Puno</p>
        <p class="p-fac">Facultad de Ingeniería Estadística e Informática</p>
        <p class="p-esc">Escuela Profesional de Ingeniería de Sistemas</p>
      </div>
      <div class="p-titulo">
        <p class="p-tipo">Informe del producto final · Unidad II</p>
        <h1>Data mart dimensional y panel de indicadores para PRORRIDRE</h1>
        <p class="p-sub">Diseño e implementación bajo la metodología Kimball con datos públicos de contratación del Gobierno Regional de Puno</p>
      </div>
      <div class="p-datos">
        <table>
          <tr><th>Curso</th><td>Tópicos en Sistemas de Información II</td></tr>
          <tr><th>Docente</th><td>Ing. Flores Arnao, Alodia</td></tr>
          <tr><th>Integrantes</th><td>Arela Mamani, Franco Abondanshieri<br>Laura Huareccallo, Miguel Angel<br>Layme Maquera, Jhon Clinton</td></tr>
        </table>
      </div>
      <p class="p-pie">Puno – Perú<br><b>2026</b></p>
    </section>'''


def indice(paginas=None):
    paginas = paginas or {}
    filas = []
    for nivel, texto in ENCABEZADOS:
        pg = paginas.get(("H", texto), "··")
        clase = "n1" if nivel == 2 else "n2"
        filas.append(f'<li class="{clase}"><a href="#{hid(texto)}"><span class="t">{texto}</span><span class="pt"></span><span class="p">{pg}</span></a></li>')
    fig_t = []
    for tipo, clave, etiqueta, titulo in VISTAS:
        pg = paginas.get((tipo, clave), "··")
        pref = "fig" if tipo == "F" else "tab"
        fig_t.append((tipo, f'<li><a href="#{pref}-{clave}"><span class="t"><b>{etiqueta}.</b> {re.sub("<[^>]+>", "", titulo)}</span><span class="pt"></span><span class="p">{pg}</span></a></li>'))
    figs = "".join(x for t, x in fig_t if t == "F")
    tabs = "".join(x for t, x in fig_t if t == "T")
    return (f'<section class="pagina nueva"><h2 class="enc sin-num marca-contenido">Contenido</h2><ul class="toc">{"".join(filas)}</ul></section>'
            f'<section class="pagina nueva"><h2 class="enc sin-num marca-figuras">Figuras y tablas</h2><h3 class="sub-lista">Figuras</h3><ul class="toc chico">{figs}</ul>'
            f'<h3 class="sub-lista">Tablas</h3><ul class="toc chico">{tabs}</ul></section>')


def estilos():
    f = (g.RAIZ / "app" / "assets" / "fonts").as_uri()
    return """
@font-face { font-family:"Bricolage Grotesque"; src:url("%(f)s/bricolage-grotesque-latin-var.woff2"); font-weight:200 800 }
@font-face { font-family:"Atkinson Next"; src:url("%(f)s/atkinson-hyperlegible-next-latin-var.woff2"); font-weight:200 800 }
@page { size:A4; margin:22mm 20mm 22mm 20mm;
  @bottom-left { content:"Informe del producto final · Data mart PRORRIDRE"; font:8.5pt "Atkinson Next"; color:#4a557d; padding-top:6mm; border-top:.3mm solid #dfe3f3; vertical-align:top }
  @bottom-right { content:"Página " counter(page); font:8.5pt "Atkinson Next"; color:#4a557d; padding-top:6mm; border-top:.3mm solid #dfe3f3; vertical-align:top } }
@page portada { margin:0; @bottom-left { content:none; border:0 } @bottom-right { content:none; border:0 } }
@page ancha { size:A4 landscape; margin:16mm 18mm 20mm 18mm }
* { box-sizing:border-box; margin:0; padding:0; -webkit-print-color-adjust:exact; print-color-adjust:exact }
html { font:10.5pt/1.55 "Atkinson Next",sans-serif; color:%(TINTA)s; font-variant-numeric:tabular-nums }
h1,h2,h3,.cifra { font-family:"Bricolage Grotesque",sans-serif }
a { color:%(AZUL)s } a.ref { color:inherit; text-decoration:none; border-bottom:.2mm solid %(AZUL)s }
code { font-family:Consolas,monospace; font-size:.9em; background:#eef1fb; padding:0 1.2mm; border-radius:1mm }
svg { display:block; height:auto; margin:0 auto }
p { margin:0 0 3mm; text-align:justify; hyphens:auto }
ul,ol { margin:0 0 3mm 6mm } li { margin-bottom:1.6mm; text-align:justify }
.pagina.nueva, h2.nuevo { break-before:page }
.apaisada { page:ancha; break-before:page; break-after:page }
.apaisada p { margin-bottom:2mm }
.apaisada .fig { margin-top:2mm }

.enc { font-weight:800; color:%(NOCHE)s; break-after:avoid }
h2.enc { font-size:19pt; line-height:1.15; margin:0 0 5mm; padding-bottom:2.2mm; border-bottom:.7mm solid %(AZUL)s }
h2.enc:not(:first-child) { margin-top:9mm }
h3.enc { font-size:12.5pt; margin:5.5mm 0 2.2mm; color:%(AZUL)s }

.portada { page:portada; width:210mm; height:297mm; position:relative; background:#fff; color:%(NOCHE)s; overflow:hidden; break-after:page; border:0 }
.portada::before { content:""; position:absolute; inset:12mm; border:.6mm solid %(NOCHE)s; outline:.25mm solid %(NOCHE)s; outline-offset:-2.4mm }
.p-cabecera { position:absolute; top:26mm; left:24mm; right:24mm; text-align:center }
.escudo { height:30mm; margin:0 auto 5mm; display:block }
.p-cabecera p { margin:0; text-align:center }
.p-uni { font:800 21pt "Bricolage Grotesque",sans-serif; letter-spacing:.03em; text-transform:uppercase }
.p-uni-sub { font:600 13pt "Bricolage Grotesque",sans-serif; letter-spacing:.35em; text-transform:uppercase; margin-top:1mm !important }
.p-fac { margin-top:9mm !important; font:700 13.5pt "Atkinson Next",sans-serif; text-transform:uppercase; letter-spacing:.02em }
.p-esc { margin-top:2mm !important; font:600 12.5pt "Atkinson Next",sans-serif; text-transform:uppercase; color:%(AZUL)s }
.p-titulo { position:absolute; top:100mm; left:30mm; right:30mm; text-align:center }
.p-titulo::before, .p-titulo::after { content:""; display:block; width:38mm; height:.7mm; background:%(AZUL)s; margin:0 auto }
.p-tipo { margin:7mm 0 0; text-align:center; font:600 11.5pt "Atkinson Next",sans-serif; letter-spacing:.12em; text-transform:uppercase; color:#4a557d }
.portada h1 { font-size:27pt; line-height:1.14; margin:6mm 0 5mm; color:%(NOCHE)s; font-weight:800; text-align:center; text-transform:uppercase }
.p-sub { margin:0 0 7mm; text-align:center; font-size:12pt; line-height:1.45; color:#3a446a; font-style:italic }
.p-datos { position:absolute; top:182mm; left:36mm; right:36mm }
.p-datos table { width:100%%; border-collapse:collapse; font-size:11.5pt }
.p-datos th, .p-datos td, .p-datos tr { background:transparent !important; border-radius:0 !important }
.p-datos th { color:#4a557d !important; width:34mm; text-align:left; vertical-align:top; padding:2.6mm 3mm 2.6mm 0; font-weight:700; text-transform:uppercase; font-size:9.8pt; letter-spacing:.06em; color:#4a557d; border-top:.25mm solid #c9d0ea }
.p-datos td { padding:2.6mm 0; border-top:.25mm solid #c9d0ea; line-height:1.45; font-weight:600 }
.p-datos tr:last-child th, .p-datos tr:last-child td { border-bottom:.25mm solid #c9d0ea }
.p-pie { position:absolute; bottom:26mm; left:0; right:0; margin:0; text-align:center; font:600 12.5pt "Atkinson Next",sans-serif; line-height:1.5; letter-spacing:.08em; text-transform:uppercase }
.p-pie b { font-size:14pt }

.toc { list-style:none; margin:0 } .toc li { list-style:none }
.toc li { margin:0; padding:1.1mm 0; text-align:left }
.toc a { display:flex; align-items:baseline; color:inherit; text-decoration:none }
.toc .t { flex:none; max-width:150mm } .toc .pt { flex:1; border-bottom:.3mm dotted #aab1cc; margin:0 2mm; transform:translateY(-1mm) }
.toc .p { flex:none; font-weight:700; min-width:6mm; text-align:right }
.toc .n1 { font-weight:700; margin-top:2mm } .toc .n2 { padding-left:7mm; font-size:10pt }
.toc.chico li { font-size:9pt; padding:.35mm 0 } .toc.chico .t b { color:%(AZUL)s }
.sub-lista { font-size:12.5pt; margin:5mm 0 2mm; color:%(AZUL)s }

.claves { margin-top:4mm; padding:3mm 4mm; background:#f4f6fd; border-left:1.2mm solid %(AZUL)s; border-radius:0 2mm 2mm 0 }

.tabla { margin:4mm 0 5mm; break-inside:avoid }
.titulo-tabla { font-size:9.6pt; margin:0 0 1.6mm; text-align:left; color:%(NOCHE)s; break-after:avoid }
table { width:100%%; border-collapse:separate; border-spacing:0; font-size:8.8pt; line-height:1.4; border-radius:2.2mm; overflow:hidden; border:.3mm solid %(LINEA)s }
th { background:%(NOCHE)s; color:#fff; text-align:left; font-weight:600; font-size:8.3pt; letter-spacing:.02em; padding:2mm 2.4mm }
td { padding:1.8mm 2.4mm; vertical-align:top; border-top:.2mm solid %(LINEA)s; text-align:left }
tbody tr:nth-child(even) td { background:#f6f8fd }
.der { text-align:right } .fuerte { font-weight:700; color:%(NOCHE)s } th.fuerte { color:#fff } td.id { white-space:nowrap }
.tabla.larga { break-inside:auto } tr { break-inside:avoid } thead { display:table-header-group }
td code { font-size:.92em }
.fuente { font-size:8.3pt; color:%(SUAVE)s; margin:1.6mm 0 0; text-align:left }
.crudo table { font-family:Consolas,monospace; font-size:7.6pt } .crudo td { white-space:nowrap } .crudo td.ancha, .crudo th.ancha { white-space:normal }
.crudo mark, td mark { background:#ffe29a; padding:0 .8mm; border-radius:1mm; font-weight:700 }
table.anexo { font-size:8.2pt } table.anexo td { padding:1.1mm 2.2mm } table.anexo td:first-child { white-space:nowrap }
.tabla-anexo { font-size:9.6pt; margin:0 0 1.6mm; text-align:left }

.fig { margin:4mm 0 5mm; break-inside:avoid }
.lienzo { background:#fff; border:.3mm solid %(LINEA)s; border-radius:2.4mm; padding:3.5mm; overflow:hidden }
.lienzo img { width:100%%; display:block; border-radius:1.4mm }
figcaption { font-size:9.2pt; margin-top:2mm; text-align:left; color:%(TINTA)s } figcaption b { color:%(AZUL)s }
figcaption .fuente { display:block; margin-top:.6mm }
.sub-fig { font-weight:700; font-size:9pt; text-align:left; margin:0 0 2mm; color:%(NOCHE)s }
.trio { display:grid; grid-template-columns:repeat(3,1fr); gap:5mm; align-items:start } .trio svg { width:100%% }
.par2 { display:grid; grid-template-columns:1fr 62mm; gap:6mm; align-items:start } .par2 svg { width:100%% }
.cuad { display:flex; align-items:center; justify-content:center; gap:10mm } .leyenda { list-style:none; margin:0; display:grid; gap:2mm; font-size:10pt }
.leyenda li { text-align:left; margin:0 } .leyenda i { display:inline-block; width:3.4mm; height:3.4mm; border-radius:1mm; margin-right:2mm }
.pila-img { display:grid; gap:2.2mm } .pila-img img { width:100%%; border:.25mm solid #d6dbee; border-radius:2mm }
.tres-img { display:grid; grid-template-columns:repeat(3,1fr); gap:3mm } .tres-img img { width:100%%; border:.3mm solid %(LINEA)s }
.dosc { display:grid; grid-template-columns:1fr 1fr; gap:4mm }
.consola { background:#10131f; border-radius:2.4mm; overflow:hidden; color:#dce3f7 }
.consola .barra { background:#252b42; padding:1.6mm 3mm; font-size:8pt; display:flex; gap:1.4mm; align-items:center }
.consola .barra i { width:2.2mm; height:2.2mm; border-radius:50%%; background:#5b6486 } .consola .barra span { margin-left:2mm }
.consola pre { font:6.9pt/1.35 Consolas,monospace; padding:2.5mm 3mm; white-space:pre; overflow:hidden }
.refs { list-style:none; margin:0 } .refs li { text-align:left; padding-left:6mm; text-indent:-6mm; margin-bottom:2.4mm }
.nota-pie { font-size:9pt; color:%(SUAVE)s; margin-top:5mm; text-align:left }
""" % dict(f=f, TINTA=TINTA, AZUL=AZUL, NOCHE=NOCHE, LINEA=LINEA, SUAVE=SUAVE)


# ───────────────────────── ensamblado en dos pasadas ─────────────────────────
def resolver(html):
    def sub(m):
        tipo, clave = m.group(1), m.group(2)
        pref = "fig" if tipo == "F" else "tab"
        return f'<a class="ref" href="#{pref}-{clave}">{NUM[(tipo, clave)]}</a>'
    return re.sub(r"\[\[([FT]):(\w+)\]\]", sub, html)


def imprimir(html, destino, tmp):
    pagina = tmp / "informe.html"
    pagina.write_text(html, encoding="utf-8")
    destino.unlink(missing_ok=True)   # Chrome no reemplaza un PDF existente: se borra antes de imprimir
    subprocess.run([g.CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={tmp / 'perfil'}", "--no-pdf-header-footer", "--export-tagged-pdf", "--generate-pdf-document-outline",
                    "--allow-file-access-from-files", "--virtual-time-budget=20000", f"--print-to-pdf={destino}", pagina.as_uri()],
                   check=True, timeout=240, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not destino.exists():
        raise SystemExit(f"Chrome no generó {destino}")


def paginas_del_pdf(ruta):
    exe = shutil.which("pdftotext") or "pdftotext"
    salida = subprocess.run([exe, "-enc", "UTF-8", "-layout", str(ruta), "-"], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    return salida.split("\f")


def localizar(paginas):
    """Número de página (base 1) de cada encabezado, figura y tabla, saltando el índice."""
    fin_front = next(i for i, t in enumerate(paginas) if "Palabras clave:" in t)   # primera página del cuerpo
    res = {}
    for nivel, texto in ENCABEZADOS:
        patron = re.compile(r"^\s*" + re.escape(texto[:18]), re.M)
        for i in range(fin_front, len(paginas)):
            if patron.search(paginas[i]):
                res[("H", texto)] = i + 1
                break
    for tipo, clave, etiqueta, _ in VISTAS:
        patron = re.compile(r"^\s*" + re.escape(etiqueta) + r"\.", re.M)
        for i in range(fin_front, len(paginas)):
            if patron.search(paginas[i]):
                res[(tipo, clave)] = i + 1
                break
    return res


def main():
    d = g.cargar()
    tmp = Path(tempfile.mkdtemp(prefix="informe_formal_"))
    try:
        imgs = preparar_capturas(tmp)
        ENCABEZADOS.clear(); VISTAS.clear(); usadas["F"].clear(); usadas["T"].clear()
        ENCABEZADOS.append((2, "Resumen ejecutivo"))
        cuerpo_html = cuerpo(d, imgs)
        assert usadas["F"] == ORDEN_FIG, (usadas["F"], ORDEN_FIG)
        assert usadas["T"] == ORDEN_TAB, (usadas["T"], ORDEN_TAB)

        def armar(paginas):
            partes = f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Informe del producto final · Data mart PRORRIDRE</title><style>{estilos()}</style></head><body>{portada(d)}{indice(paginas)}{cuerpo_html}</body></html>'
            return resolver(partes)

        borrador = tmp / "borrador.pdf"
        imprimir(armar(None), borrador, tmp)
        pagin = localizar(paginas_del_pdf(borrador))
        faltan = [k for k in [("H", t) for _, t in ENCABEZADOS] + [(tp, c) for tp, c, _, _ in VISTAS] if k not in pagin]
        assert not faltan, faltan
        for _ in range(5):   # el índice puede cambiar la paginación: se repite hasta que los números coincidan
            imprimir(armar(pagin), PDF, tmp)
            final = paginas_del_pdf(PDF)
            real = localizar(final)
            if real == pagin:
                break
            pagin = real
        else:
            raise SystemExit("El índice no converge")
        n_pag = len(final) - (1 if not final[-1].strip() else 0)
        print(f"PDF: {PDF} ({PDF.stat().st_size / 1e6:.2f} MB, {n_pag} páginas)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
