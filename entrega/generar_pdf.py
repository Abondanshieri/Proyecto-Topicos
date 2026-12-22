"""Genera el PDF de la Evidencia 02 (data mart PRORRIDRE, metodología Kimball).

Las cifras y los gráficos se calculan desde ../datamart/salida/*.csv y ../datos_reales (solo
lectura). La evidencia de carga sale de ./evidencia/*.txt y las pantallas de ./capturas/*.png.
El documento se arma en HTML + SVG y se imprime con Google Chrome sin ventana.

Uso:  python -X utf8 generar_pdf.py
      (variable CHROME si el navegador está en otra ruta)
"""
import csv
import json
import os
import re
import shutil
import statistics as st
import subprocess
import sys
import tempfile
from collections import Counter
from html import escape
from pathlib import Path

sys.dont_write_bytecode = True
AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
DM = RAIZ / "datamart"
SALIDA = DM / "salida"
CRUDO = RAIZ / "datos_reales"
sys.path.insert(0, str(DM))
import etl  # noqa: E402  (solo sus funciones de texto; no ejecuta la carga)

csv.field_size_limit(10**8)
PDF = AQUI / "Evidencia02_DataMart_PRORRIDRE.pdf"
REPO = "https://github.com/Abondanshieri/Proyecto-Topicos"
CHROME = os.environ.get("CHROME") or "C:/Program Files/Google/Chrome/Application/chrome.exe"

NOCHE, TINTA, SUAVE, LINEA = "#0f1736", "#121a3a", "#4a557d", "#dfe3f3"
VERDE, CORAL, AZUL, OCRE, GRIS = "#0f9f86", "#b0245a", "#3b4fd8", "#c98200", "#aab1cc"


def leer(ruta):
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def num(v):
    return float(v) if v not in ("", None) else 0.0


def mil(v):
    return f"{v:,.0f}"


def millones(v):
    return f"S/ {v / 1e6:,.2f} M"


def pct(a, b):
    return f"{100 * a / b:.1f} %"


def frase(t):
    """Mayúsculas de SEACE a oración, sin tocar palabras con cifras."""
    t = " ".join((t or "").split())
    letras = [c for c in t if c.isalpha()]
    if not letras or sum(c.isupper() for c in letras) < 0.8 * len(letras):
        return t
    r = " ".join(p if any(c.isdigit() for c in p) else p.lower() for p in t.split(" "))
    r = re.sub(r"\bkw\b", "kW", re.sub(r"\bpvc\b", "PVC", r))
    return r[:1].upper() + r[1:]


def fecha(sk):
    return f"{sk[6:]}/{sk[4:6]}/{sk[:4]}"


# ───────────────────────── datos ─────────────────────────
def cargar():
    d = {}
    nombres = ("dim_tiempo", "dim_obra", "dim_beneficiario", "dim_material", "dim_modalidad", "dim_etapa",
               "dim_proveedor", "dim_tipo_orden", "dim_categoria", "fact_oportunidad", "fact_pedido")
    t = {n: leer(SALIDA / f"{n}.csv") for n in nombres}
    d["t"] = t
    mat = {r["sk_material"]: r for r in t["dim_material"]}
    ben = {r["sk_beneficiario"]: r for r in t["dim_beneficiario"]}
    mod = {r["sk_modalidad"]: r["modalidad"] for r in t["dim_modalidad"]}
    fo = t["fact_oportunidad"]
    for h in fo:
        h["mat"], h["tipo"], h["modalidad"] = mat[h["sk_material"]], ben[h["sk_beneficiario"]]["tipo"], mod[h["sk_modalidad"]]
    cerradas = [h for h in fo if h["es_cerrada"] == "1"]
    d["aprob"] = sum(h["es_aprobada"] == "1" for h in cerradas)
    d["cerr"] = len(cerradas)
    d["perd"] = d["cerr"] - d["aprob"]
    d["curso"] = [h for h in fo if h["es_abierta"] == "1" and h["es_estancada"] == "0"]
    d["detenidas"] = [h for h in fo if h["es_estancada"] == "1"]
    d["excluidas"] = len(fo) - d["cerr"] - len(d["curso"]) - len(d["detenidas"])
    d["base"] = sum(num(h["monto_base"]) for h in d["curso"])
    d["pond"] = sum(num(h["monto_pipeline_ponderado"]) for h in d["curso"])
    d["det_base"] = sum(num(h["monto_base"]) for h in d["detenidas"])
    d["ciclos"] = [int(float(h["dias_ciclo"])) for h in fo if h["dias_ciclo"] != ""]
    d["prom"], d["med"] = st.mean(d["ciclos"]), st.median(d["ciclos"])
    d["p90"] = st.quantiles(d["ciclos"], n=10, method="inclusive")[8]
    d["anios"] = {a: (sum(h["es_aprobada"] == "1" for h in g), len(g)) for a in sorted({h["sk_fecha_cierre"][:4] for h in cerradas})
                  for g in [[h for h in cerradas if h["sk_fecha_cierre"][:4] == a]]}

    def por(clave, base):
        r = {}
        for h in base:
            a, n = r.get(clave(h), (0, 0))
            r[clave(h)] = (a + (h["es_aprobada"] == "1"), n + 1)
        return r

    d["por_tipo"] = por(lambda h: h["tipo"], cerradas)
    d["por_cat"] = por(lambda h: h["mat"]["categoria"], cerradas)
    d["tasa_obj"] = por(lambda h: h["mat"]["objeto"], cerradas)
    d["ciclo_mod"] = {}
    for h in fo:
        if h["dias_ciclo"] != "":
            d["ciclo_mod"].setdefault(h["modalidad"], []).append(int(float(h["dias_ciclo"])))
    d["val"] = {r["grupo"]: r for r in leer(SALIDA / "validacion_estimacion.csv")}["TODAS"]

    # origen y limpieza
    anios = (2024, 2025, 2026)
    main = {r["id"]: r for a in anios for r in leer(CRUDO / "seace_procesos" / f"{a}_main.csv")}
    items = [r for a in anios for r in leer(CRUDO / "seace_procesos" / f"{a}_tender_items.csv")]
    d["items_crudos"], d["main"], d["items"] = len(items), main, items
    ordenes = leer(CRUDO / "oece_ordenes_compra_servicio_2024_2026.csv")
    d["ordenes"] = ordenes
    prop = [r for r in ordenes if r["RUC_ENTIDAD"] == etl.RUC_PRORRIDRE]
    vistas, unicas = set(), []
    for r in prop:
        k = tuple(v for c, v in r.items() if c != "_archivo")
        if k not in vistas:
            unicas.append(r)
        vistas.add(k)
    d["oc"], d["oc_entidad"], d["oc_unicas"] = len(ordenes), len(prop), len(unicas)
    d["desc_sucias"] = sum(r["DESCRIPCION_ORDEN"] != etl.limpio(r["DESCRIPCION_ORDEN"]) for r in unicas)
    d["nat_ordenes"] = sum(not r["RUC_CONTRATISTA"].strip().startswith("20") for r in unicas)
    d["nat_alias"] = sum(r["razon_social"].startswith("Persona natural") for r in t["dim_proveedor"])
    d["sin_obra"] = sum(p["sk_obra"] == "0" for p in t["fact_pedido"])
    d["inversiones"] = len(leer(CRUDO / "mef_inversiones.csv"))
    d["origen"] = Counter(h["origen_monto"] for h in fo)
    d["estimadas_abiertas"] = sum(h["monto_es_estimado"] == "1" for h in fo)

    # las cifras deben ser las mismas que devolvió PostgreSQL
    pg = json.loads((AQUI / "evidencia" / "05_cifras_kpi.json").read_text(encoding="utf-8"))
    assert round(d["pond"], 2) == pg["pipeline"]["ponderado"] and d["aprob"] == pg["conversion"]["aprobadas"]
    assert d["cerr"] == pg["conversion"]["cerradas"] and len(d["ciclos"]) == pg["ciclo"]["n"]
    assert round(d["prom"], 1) == pg["ciclo"]["promedio"]
    return d


def ddl():
    texto = (DM / "sql" / "01_ddl.sql").read_text(encoding="utf-8")
    texto = re.sub(r"--[^\n]*", "", texto)
    tablas = {}
    for nombre, cuerpo in re.findall(r"CREATE TABLE dwh\.(\w+)\s*\((.*?)\);", texto, re.S):
        partes, nivel, actual = [], 0, ""
        for c in cuerpo:
            nivel += (c == "(") - (c == ")")
            if c == "," and nivel == 0:
                partes.append(actual)
                actual = ""
            else:
                actual += c
        partes.append(actual)
        cols = []
        for p in (x.strip() for x in partes):
            if not p or p.upper().startswith("CHECK"):
                continue
            ref = re.search(r"REFERENCES dwh\.(\w+)", p)
            cols.append((p.split()[0], "PRIMARY KEY" in p, ref[1] if ref else None))
        tablas[nombre] = cols
    return tablas


# ───────────────────────── SVG ─────────────────────────
def svg(ancho, alto, cuerpo, mm):
    trama = (f'<defs><pattern id="trama" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
             f'<rect width="8" height="8" fill="{OCRE}"/><rect width="3" height="8" fill="#f2cf85"/></pattern></defs>')
    return f'<svg width="{mm}mm" viewBox="0 0 {ancho} {alto}" xmlns="http://www.w3.org/2000/svg">{trama}{cuerpo}</svg>'


def tx(x, y, t, tam=15, color=TINTA, peso=400, ancla="start", fam="texto", halo=False):
    f = "Bricolage Grotesque" if fam == "titulo" else "Atkinson Next"
    return (f'<text x="{x}" y="{y}" font-size="{tam}" fill="{color}" font-weight="{peso}" text-anchor="{ancla}" '
            f'font-family="{f}"' + (' stroke="#fff" stroke-width="5" paint-order="stroke"' if halo else "") + f'>{escape(str(t))}</text>')


def caja(x, y, w, h, relleno, r=4, extra=""):
    return f'<rect x="{x}" y="{y}" width="{max(w, 0)}" height="{h}" rx="{r}" fill="{relleno}" {extra}/>'


def cuadricula(d):
    colores = [VERDE] * d["aprob"] + [CORAL] * d["perd"] + [AZUL] * len(d["curso"]) + [OCRE] * len(d["detenidas"])
    cols, lado, paso = 19, 21, 26
    c = "".join(caja((i % cols) * paso, (i // cols) * paso, lado, lado, col, 5) for i, col in enumerate(colores))
    filas = (len(colores) - 1) // cols + 1
    return svg(cols * paso - 5, filas * paso - 5, c, 118)


def estrella(tablas, hecho, izquierda, derecha, roles, alto):
    cols = tablas[hecho]
    claves = [c for c in cols if c[1] or c[2]]
    degeneradas = [c for c in cols if c[0] in ("nomenclatura", "id_item", "unidad", "asignacion_obra", "numero_orden", "descripcion")]
    medidas = [c for c in cols if c not in claves and c not in degeneradas]
    fx, fw = 292, 466
    alto_izq = 83 + len(claves) * 19.5 + 34 + len(degeneradas) * 19.5
    fh = max(alto_izq, 83 + len(medidas) * 19.5 + 8)
    fy = (alto - fh) / 2
    out, cajas = [], []

    def dimension(nombre, x, y):
        atributos = tablas[nombre]
        h = 34 + len(atributos) * 17 + 6
        g = [caja(x, y, 218, h, "#ffffff", 10, f'stroke="{AZUL}" stroke-width="1.4"'),
             f'<path d="M{x} {y + 30}V{y + 10}Q{x} {y} {x + 10} {y}H{x + 208}Q{x + 218} {y} {x + 218} {y + 10}V{y + 30}Z" fill="{AZUL}"/>',
             tx(x + 12, y + 21, nombre, 15.5, "#fff", 700)]
        for i, (col, pk, _) in enumerate(atributos):
            yy = y + 48 + i * 17
            g.append(tx(x + 12, yy, col, 13.5, TINTA, 700 if pk else 400))
            if pk:
                g.append(caja(x + 163, yy - 12, 45, 15, "#e7ebfd", 7) + tx(x + 185.5, yy - 1, "PK · SK", 9.5, AZUL, 700, "middle"))
        return "".join(g), h

    for lado, nombres, x in (("i", izquierda, 4), ("d", derecha, 828)):
        alturas = [34 + len(tablas[n]) * 17 + 6 for n in nombres]
        hueco = (alto - 8 - sum(alturas)) / max(len(nombres) - 1, 1)
        y = 4
        for n, h in zip(nombres, alturas):
            cajas.append(dimension(n, x, y)[0])
            medio = y + h / 2
            destino = min(max(medio, fy + 50), fy + fh - 30)
            x1, x2 = (x + 218, fx) if lado == "i" else (x, fx + fw)
            veces = roles.get(n, 1)
            for k in range(veces):
                dy = (k - (veces - 1) / 2) * 13
                cx = (x1 + x2) / 2
                out.append(f'<path d="M{x1} {medio + dy}C{cx} {medio + dy} {cx} {destino + dy} {x2} {destino + dy}" fill="none" stroke="{AZUL}" stroke-width="1.6" opacity=".75"/>')
            signo = 1 if lado == "i" else -1
            out.append(tx(x1 + 9 * signo, medio - (veces - 1) * 7 - 5, "1", 12, AZUL, 700, "middle"))
            out.append(tx(x2 - 9 * signo, destino - (veces - 1) * 7 - 5, "N", 12, AZUL, 700, "middle"))
            y += h + hueco
    out += cajas
    out.append(caja(fx, fy, fw, fh, "#ffffff", 14, f'stroke="{NOCHE}" stroke-width="2"'))
    out.append(f'<path d="M{fx} {fy + 40}V{fy + 14}Q{fx} {fy} {fx + 14} {fy}H{fx + fw - 14}Q{fx + fw} {fy} {fx + fw} {fy + 14}V{fy + 40}Z" fill="{NOCHE}"/>')
    out.append(tx(fx + fw / 2, fy + 27, hecho, 20, "#fff", 700, "middle", "titulo"))
    y = fy + 62
    out.append(tx(fx + 16, y, "Claves", 12.5, SUAVE, 700))
    for i, (col, pk, ref) in enumerate(claves):
        yy = y + 21 + i * 19.5
        sello, fondo, color = ("PK", "#e7ebfd", AZUL) if pk else ("FK", "#fdf0d2", "#7a5000")
        out.append(caja(fx + 14, yy - 12, 24, 15, fondo, 5) + tx(fx + 26, yy - 1, sello, 9.5, color, 700, "middle"))
        out.append(tx(fx + 44, yy, col, 13.5, TINTA, 700 if pk else 400))
    yd = y + 21 + len(claves) * 19.5 + 14
    out.append(tx(fx + 16, yd, "Identificadores del documento", 12.5, SUAVE, 700))
    for i, (col, _, _) in enumerate(degeneradas):
        out.append(tx(fx + 44, yd + 20 + i * 19.5, col, 13.5))
    out.append(f'<line x1="{fx + 238}" y1="{fy + 50}" x2="{fx + 238}" y2="{fy + fh - 12}" stroke="{LINEA}"/>')
    out.append(tx(fx + 254, y, "Medidas e indicadores", 12.5, SUAVE, 700))
    aditivas = {"monto_base", "monto_adjudicado", "monto_estimado", "monto_referencial", "monto_pipeline_ponderado",
                "monto", "monto_vigente", "cantidad_ordenes", "es_aprobada", "es_perdida", "es_cerrada", "es_abierta",
                "es_estancada", "es_anulada"}
    for i, (col, _, _) in enumerate(medidas):
        yy = y + 21 + i * 19.5
        suma = col in aditivas
        if suma:
            out.append(f'<circle cx="{fx + 258}" cy="{yy - 4.5}" r="3.6" fill="{VERDE}"/>')
        out.append(tx(fx + 268, yy, col, 13.5, TINTA, 700 if suma else 400))
    return svg(1050, alto, "".join(out), 265)


def barras_curso(d):
    filas = sorted(d["curso"], key=lambda h: -num(h["monto_base"]))
    tope = max(num(h["monto_base"]) for h in filas)
    out, y, vistos = [], 4, Counter()
    for h in filas:
        nombre = frase(h["mat"]["descripcion"])
        for mal, bien in (("camion", "camión"), ("perforacion", "perforación"), ("hidraulica", "hidráulica")):
            nombre = nombre.replace(mal, bien)
        nombre = nombre if len(nombre) <= 44 else nombre[:42].rstrip() + "…"
        vistos[h["nomenclatura"]] += 1
        codigo = h["nomenclatura"] + (f" (ítem {vistos[h['nomenclatura']]})" if sum(x["nomenclatura"] == h["nomenclatura"] for x in filas) > 1 else "")
        out.append(tx(336, y + 19, nombre, 15, TINTA, 700, "end"))
        out.append(tx(336, y + 37, codigo, 12.5, SUAVE, 400, "end"))
        if h["monto_base"] == "":
            out.append(tx(352, y + 28, "Sin ítems comparables: no suma", 14, SUAVE))
        else:
            b, p = num(h["monto_base"]) / tope * 285, num(h["monto_pipeline_ponderado"]) / tope * 285
            out.append(caja(352, y + 8, b, 31, "#fbedcd", 5))
            out.append(caja(352, y + 8, p, 31, "url(#trama)", 5))
            out.append(tx(352 + b + 9, y + 29, f"S/ {num(h['monto_pipeline_ponderado']):,.0f}", 15, TINTA, 700))
        y += 55
    return svg(740, y, "".join(out), 180)


def columnas_anio(d):
    out = []
    tope = max(n for _, n in d["anios"].values())
    for i, (anio, (a, n)) in enumerate(d["anios"].items()):
        x = 6 + i * 66
        ha, hp = a / tope * 270, (n - a) / tope * 270
        out.append(caja(x, 310 - ha, 46, ha, VERDE, 3))
        out.append(caja(x, 308 - ha - hp, 46, hp, CORAL, 3))
        out.append(tx(x + 23, 298 - ha - hp, f"{100 * a / n:.0f} %", 18, TINTA, 700, "middle"))
        out.append(tx(x + 23, 332, anio, 15, TINTA, 700, "middle"))
        out.append(tx(x + 23, 351, f"{n} casos", 12.5, SUAVE, 400, "middle"))
    return svg(328, 358, "".join(out), 84)


def barras_conversion(filas, mm):
    out, y = [], 2
    for nombre, a, n in filas:
        nombre = nombre.replace("Acero, ferretería y herramientas", "Acero y ferretería").replace("Tuberías y accesorios de riego", "Tuberías y accesorios")
        out.append(tx(0, y + 15, nombre, 15, TINTA, 700))
        out.append(tx(0, y + 34, f"{a} de {n}", 12.5, SUAVE))
        out.append(tx(300, y + 34, f"{100 * a / n:.1f} %", 16, TINTA, 700, "end"))
        out.append(caja(0, y + 41, 300, 12, CORAL, 5))
        out.append(caja(0, y + 41, 300 * a / n, 12, VERDE, 5) + caja(300 * a / n - 1, y + 41, 2.5, 12, "#fff", 0))
        y += 63
    return svg(300, y, "".join(out), mm)


def histograma(d):
    cubos = [0] * 11
    for v in d["ciclos"]:
        cubos[min((v - 1) // 10, 10) if v else 0] += 1
    tope = max(cubos)
    out, base = [], 400
    lineas = ((d["med"], f"Mediana {d['med']:.0f} días", 18, "end", -7), (d["prom"], f"Promedio {d['prom']:.1f}", 18, "start", 7))
    for valor, texto, yy, ancla, dx in lineas:
        x = 20 + (valor - 1) / 10 * 58 + 2
        out.append(f'<line x1="{x}" y1="{yy - 14}" x2="{x}" y2="{base}" stroke="{TINTA}" stroke-width="2" stroke-dasharray="5 4"/>')
        out.append(tx(x + dx, yy, texto, 15.5, TINTA, 700, ancla))
    for i, c in enumerate(cubos):
        x = 20 + i * 58
        h = c / tope * 335
        out.append(caja(x, base - h, 54, h, "#6c5bd0" if i < 10 else GRIS, 4, 'fill-opacity="0.9"'))
        out.append(tx(x + 27, base - h - 8, c, 16, TINTA, 700, "middle", halo=True))
        rotulo = f"{i * 10 + 1}–{i * 10 + 10}" if i < 10 else "+100"
        out.append(tx(x + 27, base + 21, rotulo, 13, TINTA, 400, "middle"))
    out.append(f'<line x1="20" y1="{base}" x2="654" y2="{base}" stroke="{TINTA}"/>')
    out.append(tx(337, base + 46, "Días entre la publicación y la firma del contrato", 13.5, SUAVE, 400, "middle"))
    return svg(660, 452, "".join(out), 172)


def barras_modalidad(d):
    filas = sorted(((m, st.median(v), len(v)) for m, v in d["ciclo_mod"].items() if len(v) >= 10), key=lambda f: -f[1])
    tope = max(f[1] for f in filas)
    out, y = [], 4
    for m, med, n in filas:
        out.append(tx(0, y + 14, m, 14.5, TINTA, 700))
        out.append(caja(0, y + 23, 200 * med / tope, 16, "#6c5bd0", 5))
        out.append(tx(200 * med / tope + 9, y + 37, f"{med:g} días", 15, TINTA, 700))
        out.append(tx(0, y + 57, f"{n} ítems", 12.5, SUAVE))
        y += 78
    return svg(296, y, "".join(out), 78)


# ───────────────────────── documento ─────────────────────────
def hoja(n, titulo, bajada, cuerpo):
    return (f'<section class="hoja"><header><h1>{titulo}</h1><p class="bajada">{bajada}</p></header>'
            f'<div class="cuerpo">{cuerpo}</div><footer><span>Evidencia 02 · Data mart PRORRIDRE · UNA Puno</span><span>{n}</span></footer></section>')


def enlace(ruta, texto):
    url = REPO if not ruta else f"{REPO}/blob/main/{ruta}"
    return f'<a href="{url}">{texto}</a>'


def formula(texto):
    return f'<span class="formula"><b>Fórmula:</b> {texto}</span>'


def tabla(cabeza, filas, clases):
    h = "".join(f'<th class="{c}">{x}</th>' for x, c in zip(cabeza, clases))
    f = "".join("<tr>" + "".join(f'<td class="{c}">{x}</td>' for x, c in zip(fila, clases)) + "</tr>" for fila in filas)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{f}</tbody></table>"


def muestras(d):
    quiero = [("SIE-SIE-4-2023", 0), ("AS-SM-11-2024", 0), ("SIE-SIE-13-2025", 0), ("LP-SM-3-2026", 0)]
    seace = []
    for pref, _ in quiero:
        r = next(r for r in d["items"] if d["main"][r["main_id"]]["tender_title"].startswith(pref))
        m = d["main"][r["main_id"]]
        cero = float(r["totalValue_amount"] or 0) == 0
        seace.append([escape(m["tender_title"]), m["tender_datePublished"][:10], escape(r["classification_description"]),
                      f'{r["quantity"]} {escape(r["unit_name"])}',
                      f'<mark>{r["totalValue_amount"]}</mark>' if cero else r["totalValue_amount"], r["statusDetails"]])
    ords = d["ordenes"]
    elegidas = [next(r for r in ords if "¿" in r["DESCRIPCION_ORDEN"] and r["RUC_CONTRATISTA"].startswith("20447689503")),
                next(r for r in ords if r["ORDEN"].startswith("O/C-98-2024")),
                next(r for r in ords if r["ORDEN"].startswith("O/S-115-2024")),
                next(r for r in ords if r["ORDEN"].startswith("O/S-84-2024"))]
    oc = []
    for r in elegidas:
        natural = not r["RUC_CONTRATISTA"].strip().startswith("20")
        desc = escape(r["DESCRIPCION_ORDEN"].strip()[:58]).replace("¿", "<mark>¿</mark>")
        quien = "<i>persona natural (oculto)</i>" if natural else escape(r["NOMBRE_RAZON_CONTRATISTA"].strip()[:34])
        oc.append([escape(r["ORDEN"].replace("UNIDAD DE ABASTECIMIENTOS", "U.A.").strip()), r["FECHA_DE_EMISION"][:10], desc,
                   r["MONTO_TOTAL_ORDEN_ORIGINAL"], quien])
    return (tabla(["tender_title", "publicado", "descripción", "cantidad", "total", "estado"], seace, ["", "", "ancha", "", "der", ""]),
            tabla(["ORDEN", "emisión", "DESCRIPCION_ORDEN", "monto", "contratista"], oc, ["", "", "ancha", "der", ""]))


def terminal():
    creadas = (AQUI / "evidencia" / "02_tablas_creadas.txt").read_text(encoding="utf-8", errors="replace")
    carga = (AQUI / "evidencia" / "01_creacion_y_carga.txt").read_text(encoding="utf-8", errors="replace")
    lista = creadas[creadas.index("List of relations"):]
    lista = lista[:lista.index("(11 rows)") + 9]
    lista = "\n".join(re.sub(r"\|\s*postgres\s*$|\|\s*Owner\s*$", "", l).rstrip() for l in lista.splitlines())
    ini = creadas.index("tabla       | filas") - 6
    conteos = creadas[creadas.rfind("\n", 0, ini) + 1:]
    conteos = conteos[:conteos.index("(11 rows)") + 9]
    version = re.search(r"PostgreSQL [\d.]+", creadas + carga)[0]
    return lista, conteos.rstrip(), version


def documento(d):
    t = ddl()
    seace, ordenes = muestras(d)
    lista, conteos, version = terminal()
    total_filas = sum(len(v) for v in d["t"].values())
    comunidades = d["por_tipo"]["COMUNIDADES"]
    tipos = {"COMUNIDADES": "Comunidades", "SISTEMA_RIEGO": "Sistema de riego", "MICROCUENCA": "Microcuenca"}
    filas_tipo = sorted(((tipos[k], *v) for k, v in d["por_tipo"].items() if k in tipos), key=lambda f: f[1] / f[2])
    filas_cat = sorted(((k, *v) for k, v in d["por_cat"].items() if v[1] >= 20 and k != "Otros"), key=lambda f: f[1] / f[2])
    cierres = sorted(h["sk_fecha_cierre_estimada"] for h in d["curso"])
    bien, serv = d["tasa_obj"]["BIEN"], d["tasa_obj"]["SERVICIO"]
    comb = d["por_cat"]["Combustibles y lubricantes"]
    cap = (AQUI / "capturas").as_uri()
    h = []

    # 1. portada
    leyenda = "".join(f'<li><i style="background:{c}"></i><b>{n}</b> {e}</li>' for c, n, e in
                      ((VERDE, d["aprob"], "aprobadas"), (CORAL, d["perd"], "no logradas"), (AZUL, len(d["curso"]), "en curso"), (OCRE, len(d["detenidas"]), "detenidas")))
    h.append(f'''<section class="hoja portada">
      <div class="oscura">
        <p class="curso">Evidencia 02 · Tópicos de Sistemas de Información II</p>
        <h1>De la solicitud<br>a la compra</h1>
        <p class="sub">Data mart con metodología Kimball para PRORRIDRE, Programa Regional de Riego y Drenaje del Gobierno Regional de Puno</p>
        <dl><dt>Integrantes</dt><dd>Layme Maquera, Jhon Clinton<br>Laura Huareccallo, Miguel Angel<br>Arela Mamani, Franco Abondanshieri</dd>
        <dt>Docente</dt><dd>Ing. Flores Arnao, Alodia</dd></dl>
        <p class="pie">Universidad Nacional del Altiplano · Puno, diciembre de 2026<br>{enlace("", "github.com/Abondanshieri/Proyecto-Topicos")}</p>
      </div>
      <div class="clara">
        <h2>{d["cerr"] + len(d["curso"]) + len(d["detenidas"])} solicitudes, 2022–2026</h2>
        {cuadricula(d)}
        <ul class="leyenda">{leyenda}</ul>
        <p class="nota">Cada cuadro es un bien o servicio que una obra pidió en un proceso de contratación.</p>
      </div></section>''')

    # 2. respuestas
    tarjeta = lambda q, v, u, fig, txt, color: f'<article style="--c:{color}"><p class="preg">{q}</p><p class="cifra">{v}</p><p class="unidad">{u}</p><div class="mini">{fig}</div><p class="lectura">{txt}</p></article>'
    parte = d["pond"] / d["base"]
    mini1 = svg(300, 96, caja(0, 30, 300, 28, "#fbedcd", 6) + caja(0, 30, 300 * parte, 28, "url(#trama)", 6) +
                tx(0, 20, "esperado", 14, TINTA, 700) + tx(300, 20, "en curso", 14, SUAVE, 400, "end") +
                tx(0, 80, millones(d["pond"]), 14, TINTA, 700) + tx(300, 80, millones(d["base"]), 14, SUAVE, 400, "end"), 72)
    parte2 = d["aprob"] / d["cerr"]
    mini2 = svg(300, 96, caja(0, 30, 300, 28, CORAL, 6) + caja(0, 30, 300 * parte2, 28, VERDE, 6) + caja(300 * parte2 - 1.5, 30, 3, 28, "#fff", 0) +
                tx(0, 20, "aprobadas", 14, TINTA, 700) + tx(300, 20, "no logradas", 14, SUAVE, 400, "end") +
                tx(0, 80, d["aprob"], 14, TINTA, 700) + tx(300, 80, d["perd"], 14, SUAVE, 400, "end"), 72)
    cubos = [sum(1 for v in d["ciclos"] if i * 10 < v <= i * 10 + 10) for i in range(10)]
    mini3 = svg(300, 96, "".join(caja(i * 30, 74 - c / max(cubos) * 68, 27, c / max(cubos) * 68, "#6c5bd0", 3) for i, c in enumerate(cubos)) +
                tx(0, 92, "1 día", 13, SUAVE) + tx(300, 92, "100 días", 13, SUAVE, 400, "end"), 72)
    h.append(hoja(2, "Tres preguntas, tres respuestas", "Las preguntas son las presentadas el 17 de noviembre. Corte de datos: 3 de octubre de 2026.",
        '<div class="tres">' +
        tarjeta("¿Cuánta demanda hay en curso y qué monto se espera concretar?", f'S/ {d["pond"] / 1e6:.2f} M', '<span class="est">estimado</span>', mini1,
                f'Hay <b>{len(d["curso"])} solicitudes en curso</b> por {millones(d["base"])}. Ponderadas por su probabilidad de aprobación, se esperan {millones(d["pond"])}.', OCRE) +
        tarjeta("¿Qué porcentaje termina aprobado y dónde se pierde más?", pct(d["aprob"], d["cerr"]), f'{d["aprob"]} de {d["cerr"]} cerradas', mini2,
                f'<b>Tres de cada cuatro</b> se aprueban. Donde más se pierde es en los proyectos de <b>comunidades</b>: {comunidades[1] - comunidades[0]} de las {d["perd"]} pérdidas.', VERDE) +
        tarjeta("¿Cuántos días tarda una solicitud en aprobarse?", f'{d["prom"]:.1f}', "días en promedio", mini3,
                f'La mitad se firma en <b>{d["med"]:.0f} días o menos</b>; 9 de cada 10, en {d["p90"]:.0f}. Se mide de la publicación a la firma del contrato.', "#6c5bd0") +
        f'</div><p class="alerta"><b>Atención:</b> {len(d["detenidas"])} solicitudes llevan más de 180 días abiertas ({millones(d["det_base"])}, estimado). No se suman a lo esperado.</p>'))

    # 3. origen
    fuentes = "".join(f'<div><p class="n">{n}</p><p class="q">{q}</p><p class="de">{de}</p></div>' for n, q, de in
                      ((mil(d["items_crudos"]), "ítems de procesos de selección", "OECE · Contrataciones Abiertas (SEACE)"),
                       (mil(d["oc"]), "órdenes de compra y servicio", "CONOSCE · OECE"),
                       (mil(d["inversiones"]), "proyectos de inversión", "MEF · Datos Abiertos")))
    h.append(hoja(3, "El origen: datos públicos reales de la entidad", f'Descargados el 3 de diciembre de 2026. Direcciones exactas en {enlace("datos_reales/FUENTES.md", "FUENTES.md")}.',
        f'<div class="fuentes">{fuentes}</div><h3>Así llegan los procesos de selección</h3><div class="crudo">{seace}</div>'
        f'<h3>Así llegan las órdenes</h3><div class="crudo">{ordenes}</div>'
        '<p class="nota">Extracto sin transformar. Resaltado: montos publicados en cero y caracteres dañados. Los nombres de personas naturales se ocultan.</p>'))

    # 4. limpieza
    def paso(n, txt, resta=None):
        r = f'<div class="resta"><b>{resta[0]}</b><span>{resta[1]}</span></div>' if resta else ""
        return f'{r}<div class="hito"><b>{n}</b><span>{txt}</span></div>'
    cambios = "".join(f'<article><p class="n">{n}</p><p class="t">{t_}</p><p class="e">{e}</p></article>' for n, t_, e in
                      ((mil(d["desc_sucias"]), "descripciones reparadas", "«TUBERIA PVC-U DE 2¿» y espacios de más"),
                       (mil(d["nat_ordenes"]), "órdenes anonimizadas", f'Personas naturales convertidas en {d["nat_alias"]} alias'),
                       ("8 → 4", "estados agrupados", "Aprobada, perdida, abierta y excluida"),
                       (str(d["estimadas_abiertas"]), "montos en cero estimados", f'{d["origen"]["ADJUDICADO"]} se completan con lo adjudicado; {d["origen"]["SIN_BASE"]} queda sin monto')))
    h.append(hoja(4, "Limpieza: de archivos sueltos a dos tablas de hechos", f'Transformación en Python. Código completo: {enlace("datamart/etl.py", "datamart/etl.py")}.',
        '<div class="rio"><p class="rotulo">Procesos de selección</p>' +
        paso(mil(d["items_crudos"]), "ítems descargados") +
        paso(mil(len(d["t"]["fact_oportunidad"])), "filas en <code>fact_oportunidad</code>", (f'−{d["items_crudos"] - len(d["t"]["fact_oportunidad"])}', "publicados antes de 2022")) +
        '</div><div class="rio"><p class="rotulo">Órdenes</p>' +
        paso(mil(d["oc"]), "filas descargadas") +
        paso(mil(d["oc_entidad"]), "de PRORRIDRE", (f'−{d["oc"] - d["oc_entidad"]}', "de otra entidad")) +
        paso(mil(d["oc_unicas"]), "filas en <code>fact_pedido</code>", (f'−{d["oc_entidad"] - d["oc_unicas"]}', "repetidas")) +
        f'</div><div class="cambios">{cambios}</div>'))

    # 5. Kimball
    dims = ["Tiempo", "Obra", "Beneficiario", "Material", "Modalidad", "Etapa", "Proveedor", "Tipo de orden", "Categoría"]
    pasos = (("1", "Proceso", "Atender lo que piden las obras y convertirlo en compras."),
             ("2", "Grano", "Una fila por <b>ítem solicitado</b> en un proceso y una fila por <b>orden emitida</b>."),
             ("3", "Dimensiones", '<span class="fichas">' + "".join(f"<em>{x}</em>" for x in dims) + "</span>"),
             ("4", "Hechos", f'<code>fact_oportunidad</code>: {len(d["t"]["fact_oportunidad"])} filas<br><code>fact_pedido</code>: {mil(len(d["t"]["fact_pedido"]))} filas<br>Montos y conteos que se pueden sumar.'))
    h.append(hoja(5, "Los cuatro pasos de Kimball", "Dos eventos distintos, dos granos: por eso hay dos estrellas que comparten tiempo y obra.",
        '<ol class="pasos">' + "".join(f"<li><span>{n}</span><h3>{t_}</h3><p>{x}</p></li>" for n, t_, x in pasos) + "</ol>" +
        '<h3>Qué cambió respecto a lo presentado el 17/11</h3>' +
        tabla(["", "Presentado (sistema ERP–CRM)", "En el data mart (datos públicos)"],
              [["Una oportunidad es", "una solicitud de un beneficiario", "un ítem que una obra pide en un proceso de selección"],
               ["El ciclo se mide", "de la captación a la aprobación", "de la publicación a la firma del contrato"],
               ["Responsable", "dimensión del modelo", "las fuentes no lo publican: no se modela"]], ["fuerte", "", ""]) +
        '<p class="nota">Motivo: las bases del sistema solo tenían datos de ejemplo, así que se cargaron datos públicos reales de la misma entidad.</p>'))

    # 6 y 7. estrellas
    leyenda_e = '<p class="clave"><i class="pk">PK · SK</i> clave subrogada <i class="fk">FK</i> clave foránea <i class="ad"></i> se puede sumar</p>'
    h.append(hoja(6, "Estrella 1: solicitudes", f'Responde los tres KPIs. {len(d["t"]["fact_oportunidad"])} filas, 6 dimensiones; el tiempo cumple tres papeles: publicación y cierres.' + leyenda_e,
        estrella(t, "fact_oportunidad", ["dim_tiempo", "dim_obra", "dim_beneficiario"], ["dim_material", "dim_modalidad", "dim_etapa"], {"dim_tiempo": 3}, 596)))
    h.append(hoja(7, "Estrella 2: pedidos", f'Muestra en qué se convierten las compras. {mil(len(d["t"]["fact_pedido"]))} órdenes, 5 dimensiones; comparte tiempo y obra con la estrella 1.' + leyenda_e,
        estrella(t, "fact_pedido", ["dim_tiempo", "dim_obra"], ["dim_proveedor", "dim_tipo_orden", "dim_categoria"], {}, 560)))

    # 8. carga
    h.append(hoja(8, "Cargado y verificado en PostgreSQL", f'{version}. Salida real de <code>psql</code>; completa en {enlace("entrega/evidencia/02_tablas_creadas.txt", "la evidencia")}. Scripts: {enlace("datamart/sql/01_ddl.sql", "DDL")}, {enlace("datamart/sql/02_carga.sql", "carga")}, {enlace("datamart/sql/03_kpis.sql", "KPIs")}.',
        f'<div class="consolas"><figure><figcaption>11 tablas creadas</figcaption><pre>{escape(lista)}</pre></figure>'
        f'<figure><figcaption>Filas cargadas en cada tabla</figcaption><pre>{escape(conteos)}</pre></figure></div>'
        f'<div class="sellos"><p><b>{mil(total_filas)}</b> filas cargadas</p><p><b>0</b> claves sin dimensión: PostgreSQL las rechazaría</p><p><b>3 KPIs</b> iguales en SQL, en los archivos y en la aplicación</p></div>'))

    # 9. KPI 1
    h.append(hoja(9, "KPI 1: se esperan S/ " + f'{d["pond"] / 1e6:.2f} millones', f'Monto ponderado de las {len(d["curso"])} solicitudes en curso. Cierre estimado entre el {fecha(cierres[0])} y el {fecha(cierres[-1])}.' + formula("suma de (monto base × probabilidad) de las solicitudes abiertas hace 180 días o menos"),
        f'<div class="kpi"><aside><p class="cifra">{millones(d["pond"])}</p><span class="est">estimado</span>'
        f'<p>Cada monto se multiplica por la probabilidad histórica de aprobación: <b>bienes {pct(*bien)}</b>, <b>servicios {pct(*serv)}</b>.</p>'
        f'<div class="cuidado"><b>Léase con cuidado.</b> SEACE publica en cero lo que sigue convocado. Se estimó con la mediana de ítems parecidos ya adjudicados. Al probarlo con {d["val"]["evaluadas"]} montos conocidos, el error mediano fue <b>{float(d["val"]["error_mediano_pct"]):.1f} %</b> y la suma quedó {abs(float(d["val"]["error_total_pct"])):.1f} % por debajo.</div></aside>'
        f'<figure><figcaption><i class="k1"></i> esperado (ponderado) <i class="k2"></i> monto base estimado</figcaption>{barras_curso(d)}</figure></div>'))

    # 10. KPI 2
    h.append(hoja(10, f'KPI 2: se aprueba el {pct(d["aprob"], d["cerr"])}', f'{d["aprob"]} aprobadas y {d["perd"]} no logradas, de {d["cerr"]} solicitudes cerradas. <span class="par"><i style="background:{VERDE}"></i>aprobadas <i style="background:{CORAL}"></i>no logradas</span>' + formula("aprobadas ÷ (aprobadas + no logradas) × 100"),
        f'<div class="trio"><figure><figcaption>Mejora año a año</figcaption>{columnas_anio(d)}'
        f'<p class="hallazgo">Pasó de <b>{100 * d["anios"]["2022"][0] / d["anios"]["2022"][1]:.0f} %</b> en 2022 a <b>{100 * d["anios"]["2026"][0] / d["anios"]["2026"][1]:.0f} %</b> en 2026 (año incompleto).</p></figure>'
        f'<figure><figcaption>Por tipo de beneficiario</figcaption>{barras_conversion(filas_tipo, 78)}'
        f'<p class="hallazgo"><b>Comunidades</b> concentra {comunidades[1] - comunidades[0]} de las {d["perd"]} pérdidas.</p></figure>'
        f'<figure><figcaption>Por material (20 o más casos)</figcaption>{barras_conversion(filas_cat, 78)}'
        f'<p class="hallazgo"><b>Combustibles</b> es el punto débil: solo se aprueba {pct(*comb)}.</p></figure></div>'
        '<p class="nota">El tipo de beneficiario se deduce del nombre oficial del proyecto. SEACE repite algunos procesos: 9 pérdidas tienen un registro gemelo aprobado; sin ellas la tasa sería 76.8 %.</p>'))

    # 11. KPI 3
    h.append(hoja(11, f'KPI 3: la aprobación toma {d["prom"]:.1f} días', f'Promedio sobre {len(d["ciclos"])} ítems con contrato fechado. Mínimo {min(d["ciclos"])} días, máximo {max(d["ciclos"])}.' + formula("promedio de (fecha de firma del contrato − fecha de publicación)"),
        f'<div class="ciclo"><figure><figcaption>{round(10 * sum(20 < v <= 50 for v in d["ciclos"]) / len(d["ciclos"]))} de cada 10 se firman entre 21 y 50 días</figcaption>{histograma(d)}</figure>'
        f'<figure><figcaption>Mediana según la modalidad</figcaption>{barras_modalidad(d)}</figure></div>'))

    # 12. aplicación
    h.append(hoja(12, "Del data mart al tablero", f'La aplicación lee las mismas tablas y permite filtrar y abrir cada solicitud. {enlace("", "Código")}.',
        f'<img class="pantalla" src="{cap}/resumen.png" alt="Pantalla de resumen con los tres KPIs">'))

    # 13. cierre
    clases = (("Real", VERDE, "Procesos, estados, fechas, montos referenciales y adjudicados, órdenes, proveedores y obras."),
              ("Derivado", AZUL, "Beneficiario y su tipo, categorías, obra de cada orden, probabilidad y fechas de cierre estimadas."),
              ("Estimado", OCRE, f'Solo los montos de {d["estimadas_abiertas"]} solicitudes abiertas que SEACE publica en cero.'))
    limites = ("Ninguna clave pública une una solicitud con sus órdenes.",
               f'{mil(d["sin_obra"])} órdenes ({100 * d["sin_obra"] / d["oc_unicas"]:.1f} %) no permiten identificar la obra.',
               "Faltan meses de órdenes y la serie termina en junio de 2026.",
               "La probabilidad sale del mismo historial: aún no se validó con resultados nuevos.",
               "SEACE repite registros de un mismo proceso y no se consolidan.")
    h.append(hoja(13, "Qué tan firme es cada dato", "Y lo que falta para decidir con más seguridad.",
        '<div class="firmeza">' + "".join(f'<article style="--c:{c}"><h3>{n}</h3><p>{x}</p></article>' for n, c, x in clases) + "</div>" +
        '<div class="dos"><div><h3>Límites</h3><ul>' + "".join(f"<li>{x}</li>" for x in limites) + "</ul></div>" +
        '<div><h3>Siguiente paso</h3><p>Registrar en el sistema cada solicitud con su responsable, su monto previsto y la orden que la atiende. Con eso se mide el tramo previo a la convocatoria y se reemplazan las estimaciones.</p>' +
        f'<p class="repo"><b>Todo el trabajo, reproducible:</b><br>{enlace("", "github.com/Abondanshieri/Proyecto-Topicos")}<br><span>Repositorio privado: el acceso se otorga por invitación.</span></p></div></div>'))
    return "".join(h)


def estilos():
    f = (RAIZ / "app" / "assets" / "fonts").as_uri()
    return f"""
@font-face {{ font-family:"Bricolage Grotesque"; src:url("{f}/bricolage-grotesque-latin-var.woff2"); font-weight:200 800 }}
@font-face {{ font-family:"Atkinson Next"; src:url("{f}/atkinson-hyperlegible-next-latin-var.woff2"); font-weight:200 800 }}
@page {{ size:297mm 210mm; margin:0 }}
* {{ box-sizing:border-box; margin:0; padding:0; -webkit-print-color-adjust:exact; print-color-adjust:exact }}
body {{ font:13pt/1.45 "Atkinson Next",sans-serif; color:{TINTA}; font-variant-numeric:tabular-nums }}
h1,h2,h3,.cifra,.n,.hito b,.resta b {{ font-family:"Bricolage Grotesque",sans-serif }}
a {{ color:{AZUL}; text-decoration:underline; text-underline-offset:2px }}
code {{ font-family:Consolas,monospace; font-size:.92em }}
svg {{ display:block; height:auto }}
.hoja {{ width:297mm; height:209.8mm; padding:12mm 16mm 0; position:relative; overflow:hidden; break-after:page; background:#fff }}
.hoja:last-child {{ break-after:auto }}
header h1 {{ font-size:29pt; line-height:1.1; font-weight:800; letter-spacing:-.01em }}
.bajada {{ margin-top:2mm; font-size:13.5pt; color:{SUAVE}; max-width:265mm }}
.cuerpo {{ margin-top:6mm }}
footer {{ position:absolute; left:16mm; right:16mm; bottom:6mm; display:flex; justify-content:space-between; font-size:9.5pt; color:{SUAVE} }}
h3 {{ font-size:15pt; margin:0 0 2.5mm }}
.formula {{ display:block; margin-top:2mm; font-size:11.5pt; color:{TINTA} }}
.nota {{ font-size:11pt; color:{SUAVE}; margin-top:4mm }}
mark {{ background:#ffe29a; padding:0 .8mm; border-radius:1mm; font-weight:700 }}
.est {{ display:inline-block; background:#fbedcd; color:#6d4700; border-radius:9mm; padding:.4mm 3.5mm; font-size:11pt; font-weight:700 }}

.portada {{ padding:0; display:grid; grid-template-columns:140mm 1fr }}
.oscura {{ background:{NOCHE}; color:#e8ebfb; padding:20mm 14mm 12mm 16mm; display:flex; flex-direction:column }}
.oscura a {{ color:#9fdcf3 }}
.curso {{ font-size:12pt; color:#b9c3f0 }}
.oscura h1 {{ font-size:43pt; line-height:1.02; margin:13mm 0 6mm; color:#fff; font-weight:800 }}
.sub {{ font-size:15pt; max-width:105mm }}
.oscura dl {{ margin-top:auto; font-size:12.5pt }}
.oscura dt {{ color:#8f9ccf; font-size:10.5pt; margin-top:4mm }}
.pie {{ margin-top:8mm; font-size:11pt; color:#b9c3f0 }}
.clara {{ padding:17mm 16mm; display:flex; flex-direction:column; align-items:center; justify-content:center; background:#f4f6fd }}
.clara h2 {{ font-size:19pt; margin-bottom:7mm; text-align:center }}
.leyenda {{ list-style:none; display:grid; grid-template-columns:auto auto; gap:2mm 10mm; margin-top:7mm; font-size:13pt }}
.leyenda i,.par i,figcaption i {{ display:inline-block; width:3.6mm; height:3.6mm; border-radius:1mm; margin-right:2mm }}
.clara .nota {{ text-align:center; max-width:100mm }}

.tres {{ display:grid; grid-template-columns:repeat(3,1fr); gap:6mm }}
.tres article {{ border-top:3mm solid var(--c); background:#f4f6fd; border-radius:0 0 4mm 4mm; padding:6mm 6mm 7mm; height:128mm; display:flex; flex-direction:column }}
.preg {{ font-size:14.5pt; font-weight:700; line-height:1.3; min-height:20mm }}
.tres .cifra {{ font-size:45pt; font-weight:800; margin-top:4mm; white-space:nowrap; line-height:1.1 }}
.unidad {{ color:{SUAVE}; margin-top:1mm; min-height:8mm }}
.mini {{ margin-top:5mm }}
.lectura {{ margin-top:auto; font-size:13.5pt }}
.alerta {{ margin-top:6mm; background:#fdf1d8; border-left:2mm solid {OCRE}; padding:3.5mm 5mm; border-radius:2mm }}

.fuentes {{ display:grid; grid-template-columns:repeat(3,1fr); gap:5mm; margin-bottom:6mm }}
.fuentes div {{ background:{NOCHE}; color:#fff; border-radius:3mm; padding:3.5mm 5mm }}
.fuentes .n {{ font-size:25pt; font-weight:800; line-height:1.1 }}
.fuentes .q {{ font-weight:700; font-size:12pt }}
.fuentes .de {{ font-size:10.5pt; color:#b9c3f0 }}
table {{ width:100%; border-collapse:collapse; font-size:11pt }}
th {{ text-align:left; font-size:10pt; color:{SUAVE}; padding:1.6mm 2mm; border-bottom:.5mm solid {TINTA} }}
td {{ padding:1.9mm 2mm; border-bottom:.2mm solid {LINEA}; vertical-align:top }}
.der {{ text-align:right }}
.fuerte {{ font-weight:700 }}
.crudo {{ margin-bottom:4mm }}
.crudo table {{ font-family:Consolas,monospace; font-size:9.6pt; background:#f7f8fd }}
.crudo td {{ white-space:nowrap }}

.rio {{ display:flex; align-items:stretch; gap:4mm; margin-bottom:8mm; height:37mm }}
.rotulo {{ width:42mm; align-self:center; font-weight:700; font-size:14pt; line-height:1.25 }}
.hito {{ background:#f4f6fd; border:.5mm solid {LINEA}; border-radius:3mm; padding:3mm 5mm; display:flex; flex-direction:column; justify-content:center; min-width:46mm }}
.hito b {{ font-size:28pt; line-height:1.05 }}
.hito span {{ font-size:11pt; color:{SUAVE} }}
.resta {{ flex:1; display:flex; flex-direction:column; justify-content:center; align-items:center; text-align:center; position:relative }}
.resta::before {{ content:""; position:absolute; left:0; right:0; top:50%; border-top:.7mm dashed {GRIS} }}
.resta b,.resta span {{ position:relative; background:#fff; padding:0 3mm }}
.resta b {{ font-size:17pt; color:{CORAL}; margin-bottom:2mm }}
.resta span {{ font-size:10.5pt; color:{SUAVE} }}
.cambios {{ display:grid; grid-template-columns:repeat(4,1fr); gap:5mm; margin-top:16mm }}
.cambios article {{ border-top:1.2mm solid {AZUL}; padding-top:4mm }}
.cambios .n {{ font-size:34pt; font-weight:800; line-height:1.05 }}
.cambios .t {{ font-weight:700; font-size:13.5pt; margin-bottom:2mm }}
.cambios .e {{ font-size:11.5pt; color:{SUAVE} }}

.pasos {{ list-style:none; display:grid; grid-template-columns:repeat(4,1fr); gap:5mm; margin-bottom:7mm }}
.pasos li {{ background:#f4f6fd; border-radius:4mm; padding:5mm; height:82mm }}
.pasos li>span {{ display:inline-grid; place-items:center; width:11mm; height:11mm; border-radius:50%; background:{NOCHE}; color:#fff; font-weight:700; margin-bottom:3mm }}
.pasos p {{ font-size:12.5pt }}
.fichas {{ display:flex; flex-wrap:wrap; gap:1.5mm }}
.fichas em {{ font-style:normal; background:#fff; border:.4mm solid {AZUL}; border-radius:6mm; padding:0 2.4mm; font-size:10.5pt }}
.cuerpo>table {{ font-size:12pt }}

.clave {{ display:block; margin-top:1mm; font-size:10.5pt }}
.clave i {{ font-style:normal; border-radius:2mm; padding:.2mm 2mm; font-size:9pt; font-weight:700; margin:0 1mm 0 5mm }}
.clave .pk {{ background:#e7ebfd; color:{AZUL}; margin-left:0 }} .clave .fk {{ background:#fdf0d2; color:#7a5000 }}
.clave .ad {{ display:inline-block; width:2.6mm; height:2.6mm; border-radius:50%; background:{VERDE}; padding:0 }}

.consolas {{ display:grid; grid-template-columns:1fr 1fr; gap:6mm }}
.consolas figure {{ background:#10131f; color:#dce3f7; border-radius:3mm; overflow:hidden; height:116mm }}
.consolas figcaption {{ background:#252b42; padding:2.6mm 5mm; font-size:13pt; font-weight:700 }}
.consolas pre {{ font:12pt/1.4 Consolas,monospace; padding:3mm 5mm }}
.sellos {{ display:flex; gap:5mm; margin-top:9mm }}
.sellos p {{ flex:1; background:#e0f4ef; border-radius:3mm; padding:3mm 4mm; font-size:13pt }}
.sellos b {{ font-family:"Bricolage Grotesque"; font-size:18pt; margin-right:1.5mm }}

figure figcaption {{ font-weight:700; font-size:13pt; margin-bottom:3mm }}
.kpi {{ display:grid; grid-template-columns:74mm 1fr; gap:11mm }}
.kpi aside .cifra {{ font-size:36pt; font-weight:800; line-height:1.1; margin-bottom:2mm }}
.kpi aside p {{ margin-top:4mm; font-size:12.5pt }}
.cuidado {{ margin-top:6mm; background:#fdf1d8; border-radius:3mm; padding:4mm; font-size:12pt }}
.k1,.k2 {{ background:{OCRE} }} .k2 {{ background:#fbedcd; border:.3mm solid {OCRE}; margin-left:6mm }}
.kpi figcaption {{ font-size:11pt; font-weight:400; color:{SUAVE}; text-align:right }}
.trio {{ display:grid; grid-template-columns:84mm 78mm 78mm; justify-content:space-between }}
.trio figure {{ display:flex; flex-direction:column }}
.trio figcaption {{ font-size:14pt }}
.hallazgo {{ margin-top:auto; padding-top:4mm; font-size:12.5pt }}
.par {{ margin-left:8mm }} .par i {{ margin-left:3mm }}
.ciclo {{ display:grid; grid-template-columns:172mm 1fr; gap:13mm }}

.pantalla {{ display:block; width:238mm; margin:0 auto; border:.4mm solid {LINEA}; border-radius:3mm }}

.firmeza {{ display:grid; grid-template-columns:repeat(3,1fr); gap:5mm; margin-bottom:9mm }}
.firmeza article {{ border-top:3mm solid var(--c); background:#f4f6fd; border-radius:0 0 3mm 3mm; padding:4mm 5mm; min-height:40mm }}
.firmeza p {{ font-size:13.5pt }}
.dos {{ display:grid; grid-template-columns:1fr 1fr; gap:12mm }}
.dos ul {{ padding-left:5mm; font-size:13.5pt }} .dos li {{ margin-bottom:3mm }}
.dos p {{ font-size:13.5pt }}
.repo {{ margin-top:6mm; background:{NOCHE}; color:#fff; border-radius:3mm; padding:4mm 5mm }}
.repo a {{ color:#9fdcf3 }} .repo span {{ font-size:10.5pt; color:#b9c3f0 }}
"""


def main():
    d = cargar()
    html = ('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Evidencia 02 · Data mart PRORRIDRE</title>'
            f"<style>{estilos()}</style></head><body>{documento(d)}</body></html>")
    temporal = Path(tempfile.mkdtemp(prefix="informe_"))
    try:
        pagina = temporal / "informe.html"
        pagina.write_text(html, encoding="utf-8")
        if "--html" in sys.argv:
            shutil.copy(pagina, sys.argv[sys.argv.index("--html") + 1])
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={temporal / 'perfil'}",
                        "--no-pdf-header-footer", "--allow-file-access-from-files", "--virtual-time-budget=15000",
                        f"--print-to-pdf={PDF}", pagina.as_uri()], check=True, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        shutil.rmtree(temporal, ignore_errors=True)
    print(f"PDF: {PDF} ({PDF.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
