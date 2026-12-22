"""ETL del data mart PRORRIDRE (Kimball). Solo biblioteca estándar.

Entrada : ../datos_reales  (OECE/SEACE y MEF, datos públicos)
Salida  : salida/*.csv     (dimensiones y hechos listos para PostgreSQL)

No se genera ningún dato aleatorio ni inventado: todo valor es publicado por la fuente
o derivado de ella con una regla reproducible. El único monto estimado (solicitudes que
SEACE publica en cero y aún no tienen adjudicación) sale de la mediana de solicitudes
reales comparables ya adjudicadas y queda marcado (`monto_es_estimado`, `metodo_estimacion`,
`n_comparables`). Las dimensiones llevan `origen`.
"""
import csv
import datetime as dt
import re
import statistics
import unicodedata
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
ENT = BASE.parent / "datos_reales"
SAL = BASE / "salida"
RUC_PRORRIDRE = "20199860551"
DIAS_ESTANCADA = 180
MIN_COMPARABLES = 3
UNIDADES_GENERICAS = ("Unidad", "Servicio")  # SEACE usa ambas para horas, lotes y servicios
CATEGORIAS_SIN_PERFIL = ("Otros", "Sin detalle (solo nombre de obra)")  # no sirven para comparar
csv.field_size_limit(10**8)


def leer(ruta):
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def ocds(nombre):
    return [r for a in range(2018, 2027)
            for r in leer(ENT / "seace_procesos" / f"{a}_{nombre}.csv")]


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().upper()


def limpio(s):
    return re.sub(r"\s+", " ", (s or "").replace("¿", " ")).strip()


def fecha(s):
    return dt.date.fromisoformat(s[:10]) if s and s.strip() else None


def num(s):
    return round(float(s), 2) if s and s.strip() else 0.0


def sk_fecha(d):
    return int(d.strftime("%Y%m%d")) if d else 0


# ── Catálogo de obras (código único de inversión → patrón en el texto) ──
OBRAS = [
    ("2477014", r"IPARO|AP.?BUCO", "Riego tecnificado Iparo - Apabuco", "SANDIA", "SANDIA"),
    ("2540745", r"HUALLATIR|HUAYLLATIR", "Sistemas de riego Huallatiri - Huayrapata", "MOHO", "HUAYRAPATA"),
    ("2454391", r"SAPANCC?OTA", "Represa Sapanccota", "LAMPA", "PUCARA"),
    ("2435576", r"LACALACA|CALLAZA", "Sistema de riego Lacalaca - Callaza", "CHUCUITO", "HUACULLANI"),
    ("2566500", r"CHAJANA", "Sistema de riego Chajana", "PUNO", "ACORA"),
    ("2429723", r"YANAMAYO", "Riego presurizado microcuenca Yanamayo", "AZANGARO", "AZANGARO"),
    ("2651742", r"CONDORIRI", "Riego microcuenca del río Condoriri", "AZANGARO", "AZANGARO"),
    ("2470845", r"TAHUACO|MACHACMARCA", "Riego tecnificado Tahuaco - Machacmarca", "YUNGUYO", "YUNGUYO"),
    ("2160311", r"YOCARA", "Sistema de riego Yocará", "SAN ROMAN", "JULIACA"),
    ("2505774", r"CAYCHO|CERRO MINAS", "Sistema de riego Caycho y Cerro Minas", "LAMPA", "OCUVIRI"),
    ("2429724", r"SOLITARIO|VILQUE CHICO", "Riego Solitario - Vilque Chico", "HUANCANE", "VILQUE CHICO"),
    ("2196555", r"HUENQUE", "Sistema de riego Huenque - Ilave", "EL COLLAO", "ILAVE"),
    ("2616977", r"PERFORADORA|POZOS? TUBULAR", "Perforación de pozos tubulares", "PUNO", "PUNO"),
]

CATEGORIAS = [
    ("Cemento y concreto", r"CEMENTO|ADITIVO|CONCRETO PREMEZ|DESMOLDANTE|SELLANTE|IMPERMEABILIZANTE|YESO"),
    ("Ensayos, estudios y asistencia técnica", r"ENSAYO|DISENO DE|PRUEBAS? DE|ROTURA DE|TOPOGRAF|GEORE?FERENC|AMBIENTAL|CAPACITACION|ASISTENCIA|ESTUDIO|EXPEDIENTE TECNICO|LEVANTAMIENTO"),
    ("Agregados", r"HORMIGON|ARENA|PIEDRA|AGREGADO|AFIRMADO"),
    ("Tuberías y accesorios de riego", r"TUBER|TUBO|HDPE|PVC|ASPERSOR|VALVULA|CODO|\bTEE\b|UNION|GEOMEMBRANA|GEOTEXTIL|POLIETILENO|RIEGO TECNIFICADO$|ACCESORIOS"),
    ("Combustibles y lubricantes", r"DIESEL|GASOHOL|GASOLINA|PETROLEO|LUBRICANTE|ACEITE|GRASA|COMBUSTIBLE|BALON DE GAS"),
    ("Maquinaria y transporte", r"ALQUILER|EXCAVADORA|VOLQUETE|CARGADOR|TRACTOR|MOTONIVELADORA|RODILLO|CISTERNA|CAMIONETA|FLETE|TRANSPORTE|MOTOBOMBA|GENERADOR"),
    ("Acero, ferretería y herramientas", r"BARRA|ACERO|ALAMBRE|CLAVO|FIERRO|PLANCHA|BRIDA|COMPUERTA|METAL|FERRETERIA|HERRAMIENTA|SOLDA|PINTURA|CERCO"),
    ("Madera", r"MADERA|TRIPLAY|ESTACA"),
    ("Seguridad, EPP y campamento", r"UNIFORME|CHALECO|CASCO|BOTA|GUANTE|BOTIQUIN|CARPA|CAMPAMENTO|SEGURIDAD|\bEPP\b|CASACA|OVEROL|PONCHO"),
    ("Alimentos", r"ALIMENTO|VIVERES|REFRIGERIO"),
    ("Servicios básicos", r"ENERGIA ELECTRICA|INTERNET|AGUA POTABLE|TELEFON|COURIER"),
    ("Oficina, impresión e informática", r"PAPEL|TONER|COMPUTADORA|IMPRESORA|IMPRESION|UTILES|ESCRITORIO|FOTOCOPIA|ARCHIVADOR|PLOTTER|INFORMATIC|AFICHE|BOLETIN"),
    ("Servicios profesionales", r"PERSONAL|PROFESIONAL|CONSULTOR|RESIDENTE|SUPERVIS|ESPECIALIZADO|ESPECIALISTA|LOCACION|AUXILIAR|LEGAL|JEFE"),
    ("Sin detalle (solo nombre de obra)", r"^(META [0-9: -]*)?(CREACION|MEJORAMIENTO|AMPLIACION)"),
]


def categoria(texto):
    t = norm(texto)
    for nombre, patron in CATEGORIAS:
        if re.search(patron, t):
            return nombre
    return "Otros"


def obra_de(texto, cui=""):
    t = norm(texto)
    for o in OBRAS:
        if cui == o[0]:
            return o[0]
    for o in OBRAS:
        if re.search(o[1], t):
            return o[0]
    return ""


# ── Tipo de beneficiario: lo que declara el nombre del proyecto (primera regla que coincide) ──
TIPOS_BENEFICIARIO = [
    ("INSTITUCIONAL", r"ADQUISICION DE MAQUINA"),
    ("COMUNIDADES", r"COMUNIDAD"),
    ("UNIDADES_PRODUCTORAS", r"UNIDADES PRODUCTORAS"),
    ("MICROCUENCA", r"MICRO ?CUENCA"),
    ("SISTEMA_RIEGO", r"SISTEMAS? DE (AGUA .{0,30})?RIEGO|AGUA PARA (EL )?RIEGO|IRRIGACION"),
]


def tipo_beneficiario(textos):
    """Aplica la primera regla presente en la mayoría de los textos oficiales del proyecto."""
    normalizados = [norm(t) for t in textos if t]
    for tipo, patron in TIPOS_BENEFICIARIO:
        if sum(bool(re.search(patron, t)) for t in normalizados) * 2 > len(normalizados):
            return tipo
    return "SIN_ESPECIFICAR"


# ── Estimación del monto de las solicitudes publicadas en cero ──
def medida(unidad, cantidad):
    """GLOBAL: cantidad 1 (lote o servicio completo). UNITARIA: se compara precio por unidad."""
    if cantidad <= 1:
        return "GLOBAL", ""
    return "UNITARIA", "GENERICA" if unidad in UNIDADES_GENERICAS else unidad


# Jerarquía: se usa el primer nivel con al menos MIN_COMPARABLES. La modalidad afina porque
# en la contratación pública separa rangos de cuantía.
NIVELES = (
    ("MATERIAL_MODALIDAD", ("material", "modalidad")),
    ("MATERIAL", ("material",)),
    ("CATEGORIA_MODALIDAD", ("categoria", "modalidad")),
    ("CATEGORIA", ("categoria",)),
    ("MODALIDAD", ("modalidad",)),
)


def comparables(objetivo, campos, referencias):
    """Adjudicadas del mismo objeto (bien/servicio) y misma medida que coinciden en `campos`."""
    forma = medida(objetivo["unidad"], objetivo["cantidad"])
    if "categoria" in campos and objetivo["categoria"] in CATEGORIAS_SIN_PERFIL:
        return []
    if campos == ("modalidad",) and forma[0] != "GLOBAL":  # no se mezclan precios unitarios de cosas distintas
        return []
    return [r for r in referencias
            if r["objeto"] == objetivo["objeto"] and all(r[c] == objetivo[c] for c in campos)
            and medida(r["unidad"], r["cantidad_adjudicada"]) == forma]


def estimar(objetivo, referencias):
    """(monto, método, n): mediana del monto (lote) o del precio unitario por la cantidad."""
    unitaria = medida(objetivo["unidad"], objetivo["cantidad"])[0] == "UNITARIA"
    for metodo, campos in NIVELES:
        grupo = comparables(objetivo, campos, referencias)
        if len(grupo) >= MIN_COMPARABLES:
            if unitaria:
                valor = statistics.median(r["monto_adjudicado"] / r["cantidad_adjudicada"]
                                          for r in grupo) * objetivo["cantidad"]
            else:
                valor = statistics.median(r["monto_adjudicado"] for r in grupo)
            return round(valor, 2), metodo, len(grupo)
    return None, "SIN_BASE", 0


def validar(referencias):
    """Deja fuera cada adjudicada (y todo su proceso), la estima con el resto y compara."""
    pruebas = []
    for r in referencias:
        valor, metodo, _ = estimar(r, [x for x in referencias if x["proceso"] != r["proceso"]])
        error = None if valor is None else (valor - r["monto_adjudicado"]) / r["monto_adjudicado"]
        suma = None if valor is None else (valor, r["monto_adjudicado"])
        pruebas.append((metodo, medida(r["unidad"], r["cantidad"])[0], r["objeto"], suma, error))

    def fila(grupo, elegidas):
        sesgos = [e for *_, e in elegidas if e is not None]
        errores = sorted(map(abs, sesgos))
        sumas = [p[3] for p in elegidas if p[3]]
        n = len(errores)
        return {
            "grupo": grupo, "evaluadas": n, "sin_base": len(elegidas) - n,
            "error_mediano_pct": round(100 * statistics.median(errores), 1) if n else "",
            "error_p75_pct": round(100 * statistics.quantiles(errores, n=4)[2], 1) if n > 1 else "",
            "dentro_30_pct": round(100 * sum(e <= 0.30 for e in errores) / n, 1) if n else "",
            "sesgo_mediano_pct": round(100 * statistics.median(sesgos), 1) if n else "",
            "error_total_pct": (round(100 * (sum(e for e, _ in sumas) / sum(r for _, r in sumas) - 1), 1)
                                if n else ""),
        }

    filas = [fila("TODAS", pruebas)]
    for metodo, _ in NIVELES:
        filas.append(fila(f"METODO_{metodo}", [p for p in pruebas if p[0] == metodo]))
    for forma in ("GLOBAL", "UNITARIA"):
        filas.append(fila(f"MEDIDA_{forma}", [p for p in pruebas if p[1] == forma]))
    filas.append(fila("SERVICIO_GLOBAL", [p for p in pruebas if p[1] == "GLOBAL" and p[2] == "SERVICIO"]))
    filas.append(fila("BIEN_GLOBAL", [p for p in pruebas if p[1] == "GLOBAL" and p[2] == "BIEN"]))
    return filas


class Dim:
    """Dimensión con clave subrogada. La fila 0 es el miembro desconocido."""

    def __init__(self, sk, columnas, desconocido):
        self.sk, self.columnas = sk, columnas
        self.filas = [{sk: 0, **dict(zip(columnas, desconocido))}]
        self.idx = {}

    def clave(self, natural, valores):
        if natural not in self.idx:
            self.idx[natural] = len(self.filas)
            self.filas.append({self.sk: len(self.filas), **dict(zip(self.columnas, valores))})
        return self.idx[natural]


def escribir(nombre, filas):
    with open(SAL / f"{nombre}.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(filas[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    print(f"  {nombre:20s} {len(filas):6d} filas")


def main():
    SAL.mkdir(exist_ok=True)
    inversiones = {r["CODIGO_UNICO"]: r for r in leer(ENT / "mef_inversiones.csv")}

    d_obra = Dim("sk_obra", ["cui", "nombre", "provincia", "distrito", "costo_actualizado",
                             "avance_fisico", "pim_anio", "devengado_anio", "origen"],
                 ["", "No identificada", "NO IDENTIFICADA", "", "", "", "", "", "N/A"])
    d_ben = Dim("sk_beneficiario", ["nombre", "tipo", "provincia", "distrito", "habitantes", "origen"],
                ["No identificado", "NO_IDENTIFICADO", "NO IDENTIFICADA", "", "", "N/A"])
    procesos = {r["id"]: r for r in ocds("main")}
    for cui, _, corto, prov, dist in OBRAS:
        inv = inversiones.get(cui, {})
        oficiales = ([inv["NOMBRE_INVERSION"]] if inv else
                     [p["tender_description"] for p in procesos.values()
                      if obra_de(p["tender_description"], p["planning_budget_projectID"]) == cui])
        d_obra.clave(cui, [cui, corto, prov, dist, inv.get("COSTO_ACTUALIZADO", ""),
                           inv.get("AVANCE_FISICO", ""), inv.get("PIM_ANIO_ACTUAL", ""),
                           inv.get("DEV_ANIO_ACTUAL", ""), "REAL_MEF" if inv else "REAL_SEACE"])
        d_ben.clave(cui, [f"Beneficiarios: {corto}", tipo_beneficiario(oficiales), prov, dist,
                          inv.get("NUM_HABITANTES_BENEF", ""), "DERIVADO_DEL_PROYECTO"])

    for cui, inv in inversiones.items():
        if cui in d_obra.idx:
            continue
        nombre = limpio(inv["NOMBRE_INVERSION"])
        d_obra.clave(cui, [cui, nombre[:150], inv["PROVINCIA"], inv["DISTRITO"], inv["COSTO_ACTUALIZADO"],
                           inv["AVANCE_FISICO"], inv["PIM_ANIO_ACTUAL"], inv["DEV_ANIO_ACTUAL"], "REAL_MEF"])
        d_ben.clave(cui, [f"Beneficiarios: {nombre[:120]}", tipo_beneficiario([nombre]), inv["PROVINCIA"],
                          inv["DISTRITO"], inv["NUM_HABITANTES_BENEF"], "DERIVADO_DEL_PROYECTO"])

    d_mat = Dim("sk_material", ["codigo_cubso", "descripcion", "categoria", "objeto", "origen"],
                ["", "No identificado", "Otros", "", "N/A"])
    d_mod = Dim("sk_modalidad", ["modalidad", "origen"], ["No identificada", "N/A"])
    d_eta = Dim("sk_etapa", ["etapa", "grupo", "origen"], ["NO IDENTIFICADA", "EXCLUIDA", "N/A"])
    grupos = {"CONVOCADO": "ABIERTA", "ADJUDICADO": "APROBADA", "CONSENTIDO": "APROBADA",
              "CONTRATADO": "APROBADA", "DESIERTO": "PERDIDA", "NULO": "PERDIDA",
              "CANCELADO": "PERDIDA", "RETROTRAIDO_POR_RESOLUCION": "EXCLUIDA"}
    for etapa, grupo in grupos.items():
        d_eta.clave(etapa, [etapa, grupo, "REAL_SEACE"])

    # ── Hecho 1: oportunidad = ítem requerido en un proceso de selección ──
    corte = max(fecha(r["date"]) for r in procesos.values())
    adj = {(r["main_id"], r["id"]): r for r in ocds("awards")}
    con = {(r["main_id"], r["id"]): r for r in ocds("contracts")}
    # Un ítem puede tener varias adjudicaciones sucesivas: vale la más reciente (la vigente)
    adj_item, item_adjudicado = {}, {}
    for r in ocds("awards_items"):
        k, a = (r["main_id"], r["id"]), adj.get((r["main_id"], r["awards_id"]))
        if a and (k not in adj_item or a["date"] > adj_item[k]["date"]):
            adj_item[k], item_adjudicado[k] = a, r
    con_item = {(r["main_id"], r["id"]): con.get((r["main_id"], r["contracts_id"])) for r in ocds("contracts_items")}

    base = []
    for it in ocds("tender_items"):
        p = procesos[it["main_id"]]
        pub = fecha(p["tender_datePublished"])
        if pub.year < 2018:
            continue
        k = (it["main_id"], it["id"])
        a, c = adj_item.get(k), con_item.get(k)
        etapa = it["statusDetails"]
        grupo = grupos.get(etapa, "EXCLUIDA")
        f_adj = fecha(a["date"]) if a else None
        f_con = fecha(c["dateSigned"]) if c else None
        if f_adj and f_adj < pub:
            f_adj = None
        if f_con and f_con < pub:
            f_con = None
        base.append((it, p, pub, etapa, grupo, f_adj, f_con))

    cerradas = Counter((p["tender_mainProcurementCategory"], g) for _, p, _, _, g, _, _ in base)
    tasa, mediana, duraciones = {}, {}, {}
    for obj in ("goods", "services"):
        g, l = cerradas[(obj, "APROBADA")], cerradas[(obj, "PERDIDA")]
        tasa[obj] = g / (g + l)
        duraciones[obj] = [(fc - pub).days for _, p, pub, _, _, _, fc in base
                           if fc and p["tender_mainProcurementCategory"] == obj]
        mediana[obj] = int(statistics.median(duraciones[obj]))

    # Atributos de cada ítem y, si está aprobado, su monto y cantidad adjudicados (publicados)
    items, referencias = [], []
    for it, p, pub, etapa, grupo, f_adj, f_con in base:
        obj = p["tender_mainProcurementCategory"]
        mat = it["classification_description"] or it["description"]
        ganado = item_adjudicado.get((it["main_id"], it["id"]), {}) if grupo == "APROBADA" else {}
        monto_adj, cant_adj = num(ganado.get("totalValue_amount")), num(ganado.get("quantity"))
        rasgos = {
            "proceso": it["main_id"],
            "material": (it["classification_id"] or norm(mat), obj),
            "categoria": categoria(mat),
            "objeto": "BIEN" if obj == "goods" else "SERVICIO",
            "modalidad": p["tender_procurementMethodDetails"],
            "unidad": it["unit_name"],
            "cantidad": num(it["quantity"]),
            "monto_adjudicado": monto_adj or None,
            "cantidad_adjudicada": (cant_adj or num(it["quantity"])) if monto_adj else None,
        }
        items.append(rasgos)
        if monto_adj:
            referencias.append(rasgos)

    hechos = []
    for (it, p, pub, etapa, grupo, f_adj, f_con), rasgos in zip(base, items):
        obj = p["tender_mainProcurementCategory"]
        texto = f'{p["tender_description"]} {it["description"]}'
        cui = obra_de(texto, p["planning_budget_projectID"])
        mat = it["classification_description"] or it["description"]
        referencial = num(it["totalValue_amount"])
        estimado_monto, metodo, n_comp = None, "", ""
        if referencial > 0:
            base_monto, origen_monto = referencial, "REFERENCIAL"
        elif rasgos["monto_adjudicado"]:
            base_monto, origen_monto = rasgos["monto_adjudicado"], "ADJUDICADO"
        elif grupo == "ABIERTA":
            estimado_monto, metodo, n_comp = estimar(rasgos, referencias)
            base_monto = estimado_monto
            origen_monto = "ESTIMADO" if estimado_monto is not None else "SIN_BASE"
        else:
            base_monto, origen_monto = None, "SIN_BASE"
        dias_estimados = mediana[obj]
        if grupo == "ABIERTA":  # mediana condicionada a los contratos que tardaron más de lo ya transcurrido
            resto = [d for d in duraciones[obj] if d > (corte - pub).days]
            if resto:
                dias_estimados = int(statistics.median(resto))
        estimado = pub + dt.timedelta(days=dias_estimados)
        if grupo == "APROBADA":
            cierre, aprox = (f_con or f_adj), 0
        elif grupo == "PERDIDA":
            cierre, aprox = fecha(p["tender_tenderPeriod_endDate"]), 1
        else:
            cierre, aprox = None, 0
        abierta = int(grupo == "ABIERTA")
        estancada = int(abierta and (corte - pub).days > DIAS_ESTANCADA)
        ciclo = (f_con - pub).days if (grupo == "APROBADA" and f_con) else ""
        hechos.append({
            "sk_fecha_publicacion": sk_fecha(pub),
            "sk_fecha_cierre_estimada": sk_fecha(estimado),
            "sk_fecha_cierre": sk_fecha(cierre),
            "sk_obra": d_obra.idx.get(cui, 0),
            "sk_beneficiario": d_ben.idx.get(cui, 0),
            "sk_material": d_mat.clave(rasgos["material"], [
                it["classification_id"], limpio(mat), rasgos["categoria"], rasgos["objeto"], "REAL_SEACE"]),
            "sk_modalidad": d_mod.clave(rasgos["modalidad"], [rasgos["modalidad"], "REAL_SEACE"]),
            "sk_etapa": d_eta.idx.get(etapa, 0),
            "nomenclatura": limpio(p["tender_title"]),
            "id_item": it["id"],
            "unidad": it["unit_name"],
            "cantidad": rasgos["cantidad"],
            "monto_referencial": referencial,
            "cantidad_adjudicada": rasgos["cantidad_adjudicada"],
            "monto_adjudicado": rasgos["monto_adjudicado"],
            "monto_estimado": estimado_monto,
            "monto_base": base_monto,
            "origen_monto": origen_monto,
            "monto_es_estimado": int(origen_monto == "ESTIMADO"),
            "metodo_estimacion": metodo,
            "n_comparables": n_comp,
            "probabilidad": round(tasa[obj] * 100, 2) if abierta else (100 if grupo == "APROBADA" else 0),
            "monto_pipeline_ponderado": (0 if not abierta or estancada
                                         else None if base_monto is None
                                         else round(base_monto * tasa[obj], 2)),
            "es_abierta": abierta,
            "es_estancada": estancada,
            "es_aprobada": int(grupo == "APROBADA"),
            "es_perdida": int(grupo == "PERDIDA"),
            "es_cerrada": int(grupo in ("APROBADA", "PERDIDA")),
            "cierre_aproximado": aprox,
            "dias_hasta_adjudicacion": (f_adj - pub).days if f_adj else "",
            "dias_ciclo": ciclo,
        })

    # ── Número de meta presupuestal → obra (la numeración cambia cada año) ──
    candidatos = {}
    for p in procesos.values():
        cui = obra_de(p["tender_description"], p["planning_budget_projectID"])
        m = re.search(r"META\D{0,4}0*(\d{1,3})\b", norm(p["tender_description"]))
        if cui and m:
            candidatos.setdefault((p["tender_datePublished"][:4], int(m[1])), Counter())[cui] += 1
    meta_proceso = {k: v.most_common(1)[0][0] for k, v in candidatos.items() if len(v) == 1}
    meta_mef = {("2026", int(r["SEC_FUNC"])): r["PRODUCTO_PROYECTO"]
                for r in leer(ENT / "mef_gasto_2026_parcial.csv")}

    # ── Hecho 2: pedido = orden de compra o de servicio emitida ──
    d_prov = Dim("sk_proveedor", ["ruc", "razon_social", "tipo_persona", "origen"],
                 ["", "No identificado", "", "N/A"])
    d_tor = Dim("sk_tipo_orden", ["tipo_orden", "tipo_contratacion", "estado", "origen"],
                ["", "", "", "N/A"])
    d_cat = Dim("sk_categoria", ["categoria", "origen"], ["Otros", "DERIVADO"])
    pedidos, vistas, naturales = [], set(), {}
    for r in leer(ENT / "oece_ordenes_compra_servicio_2018_2026.csv"):
        if r["RUC_ENTIDAD"] != RUC_PRORRIDRE:
            continue
        if fecha(r["FECHA_DE_EMISION"]).year < 2018:  # alcance del data mart: 2018 en adelante
            continue
        huella = tuple(v for k, v in r.items() if k != "_archivo")
        if huella in vistas:  # el portal republica archivos: quitar filas idénticas
            continue
        vistas.add(huella)
        ruc = r["RUC_CONTRATISTA"].strip()
        natural = not ruc.startswith("20")
        if natural:  # Ley 29733: no se cargan nombres ni documentos de personas
            alias = naturales.setdefault(ruc, f"Persona natural {len(naturales) + 1:04d}")
            prov = ["", alias, "NATURAL", "REAL_OECE_ANONIMIZADO"]
        else:
            prov = [ruc, limpio(r["NOMBRE_RAZON_CONTRATISTA"]), "JURIDICA", "REAL_OECE"]
        tipo_c = r["TIPODECONTRATACION"]
        tipo_c = ("Hasta 8 UIT" if "hasta 8 UIT" in tipo_c
                  else "Proceso de selección" if "Procesos" in tipo_c
                  else "Catálogo electrónico" if "catálogo" in tipo_c else "Otro")
        desc = limpio(r["DESCRIPCION_ORDEN"])
        cat = categoria(desc)
        cui, via = obra_de(desc), "TEXTO"
        m = re.search(r"META\D{0,4}0*(\d{1,3})\b", norm(desc))
        if not cui and m:
            k = (r["FECHA_DE_EMISION"][:4], int(m[1]))
            if meta_mef.get(k) in d_obra.idx:
                cui, via = meta_mef[k], "META_MEF_2026"
            elif k in meta_proceso:
                cui, via = meta_proceso[k], "META_INFERIDA_DE_PROCESOS"
        if not cui:
            via = "SIN_ASIGNAR"
        anulada = int(r["ESTADOCONTRATACION"] == "Anulada")
        monto = num(r["MONTO_TOTAL_ORDEN_ORIGINAL"])
        pedidos.append({
            "sk_fecha_emision": sk_fecha(fecha(r["FECHA_DE_EMISION"])),
            "sk_proveedor": d_prov.clave(ruc, prov),
            "sk_tipo_orden": d_tor.clave((r["TIPOORDEN"], tipo_c, r["ESTADOCONTRATACION"]),
                                         [r["TIPOORDEN"], tipo_c, r["ESTADOCONTRATACION"], "REAL_OECE"]),
            "sk_categoria": d_cat.clave(cat, [cat, "DERIVADO"]) if cat != "Otros" else 0,
            "sk_obra": d_obra.idx.get(cui, 0),
            "asignacion_obra": via,
            "numero_orden": limpio(r["ORDEN"]),
            "descripcion": "Servicio prestado por persona natural" if natural and cat == "Servicios profesionales" else desc[:200],
            "monto": monto,
            "monto_vigente": 0 if anulada else monto,
            "es_anulada": anulada,
            "cantidad_ordenes": 1,
        })

    # ── Dimensión tiempo (compartida) ──
    claves = {v for h in hechos + pedidos for k, v in h.items() if k.startswith("sk_fecha") and v}
    ini = dt.datetime.strptime(str(min(claves)), "%Y%m%d").date().replace(month=1, day=1)
    fin = dt.datetime.strptime(str(max(claves)), "%Y%m%d").date().replace(month=12, day=31)
    meses = "Enero Febrero Marzo Abril Mayo Junio Julio Agosto Septiembre Octubre Noviembre Diciembre".split()
    dias = "Lunes Martes Miércoles Jueves Viernes Sábado Domingo".split()
    tiempo = [{"sk_fecha": 0, "fecha": "", "anio": 0, "trimestre": 0, "mes": 0,
               "nombre_mes": "Sin fecha", "anio_mes": "Sin fecha", "dia": 0, "nombre_dia": ""}]
    d = ini
    while d <= fin:
        tiempo.append({"sk_fecha": sk_fecha(d), "fecha": d.isoformat(), "anio": d.year,
                       "trimestre": (d.month - 1) // 3 + 1, "mes": d.month,
                       "nombre_mes": meses[d.month - 1], "anio_mes": d.strftime("%Y-%m"),
                       "dia": d.day, "nombre_dia": dias[d.weekday()]})
        d += dt.timedelta(days=1)

    print(f"Fecha de corte de procesos: {corte}")
    (SAL / "fecha_corte.txt").write_text(corte.isoformat(), encoding="utf-8")
    for nombre, filas in (("dim_tiempo", tiempo), ("dim_obra", d_obra.filas),
                          ("dim_beneficiario", d_ben.filas), ("dim_material", d_mat.filas),
                          ("dim_modalidad", d_mod.filas), ("dim_etapa", d_eta.filas),
                          ("dim_proveedor", d_prov.filas),
                          ("dim_tipo_orden", d_tor.filas), ("dim_categoria", d_cat.filas),
                          ("fact_oportunidad", hechos), ("fact_pedido", pedidos),
                          ("validacion_estimacion", validar(referencias))):
        escribir(nombre, filas)

    # ── Resumen de KPIs calculado sobre los hechos ──
    s = lambda c: sum(h[c] or 0 for h in hechos)
    ciclos = [h["dias_ciclo"] for h in hechos if h["dias_ciclo"] != ""]
    pipe = [h for h in hechos if h["es_abierta"] and not h["es_estancada"]]
    print(f"\nKPI1 pipeline: {len(pipe)} ítems, S/ {sum(h['monto_base'] or 0 for h in pipe):,.2f} "
          f"base, S/ {s('monto_pipeline_ponderado'):,.2f} ponderado; "
          f"sin monto {sum(h['monto_base'] is None for h in pipe)}; estancadas {s('es_estancada')}")
    print(f"KPI2 conversión: {100 * s('es_aprobada') / s('es_cerrada'):.1f}% "
          f"({s('es_aprobada')}/{s('es_cerrada')})")
    print(f"KPI3 ciclo: promedio {statistics.mean(ciclos):.1f} d, mediana {statistics.median(ciclos)} d "
          f"(n={len(ciclos)})")
    print(f"Pedidos: {len(pedidos)}, vigente S/ {sum(p['monto_vigente'] for p in pedidos):,.0f}, "
          f"anulados {sum(p['es_anulada'] for p in pedidos)}")
    print(f"Sin obra identificada: oportunidades {sum(not h['sk_obra'] for h in hechos)}/{len(hechos)}, "
          f"pedidos {sum(not p['sk_obra'] for p in pedidos)}/{len(pedidos)}")
    print("Categoría 'Otros' en pedidos:", sum(not p["sk_categoria"] for p in pedidos))
    print("Asignación de obra en pedidos:", dict(Counter(p["asignacion_obra"] for p in pedidos)))
    print("Origen del monto:", dict(Counter(h["origen_monto"] for h in hechos)))
    print("Estimadas por método:", dict(Counter(h["metodo_estimacion"] for h in hechos if h["metodo_estimacion"])))
    for h in hechos:
        if h["es_abierta"]:
            print(f"  {h['nomenclatura'][:34]:34s} {h['unidad']:8s} {h['cantidad']:8.0f} "
                  f"{h['metodo_estimacion']:9s} n={h['n_comparables']:<3} {h['monto_base'] or 0:12,.2f} "
                  f"estancada={h['es_estancada']}")
    print("Validación (dejando fuera cada proceso adjudicado):")
    for f in validar(referencias):
        print("  ", f)


if __name__ == "__main__":
    main()
