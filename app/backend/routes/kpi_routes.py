"""KPIs y consultas de apoyo sobre el data mart PRORRIDRE (solo lectura).

Carga los CSV de ``datamart/salida`` en una SQLite en memoria (biblioteca estándar).
No usa ni modifica ``prorridre.db``. Los CSV se leen una vez, en la primera consulta;
si se vuelve a ejecutar el ETL hay que reiniciar el servidor.

Variables de entorno opcionales:
  PRORRIDRE_DATAMART_DIR  carpeta de los CSV (por defecto ../../datamart/salida)
  PRORRIDRE_FECHA_CORTE   fecha de corte de procesos, AAAA-MM-DD
"""
import csv
import datetime as dt
import os
import sqlite3
import statistics
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/kpi", tags=["KPIs (data mart)"])

RAIZ_PROYECTO = Path(__file__).resolve().parents[3]
DATAMART_DIR = Path(os.environ.get("PRORRIDRE_DATAMART_DIR") or RAIZ_PROYECTO / "datamart" / "salida")
DIAS_ESTANCADA = 180

TABLAS = (
    "dim_tiempo", "dim_obra", "dim_beneficiario", "dim_material", "dim_modalidad", "dim_etapa",
    "dim_proveedor", "dim_tipo_orden", "dim_categoria", "fact_oportunidad", "fact_pedido",
    "validacion_estimacion",
)
COLUMNAS_NUMERICAS = {
    "anio", "trimestre", "mes", "dia", "costo_actualizado", "avance_fisico", "pim_anio",
    "devengado_anio", "habitantes", "probabilidad", "cantidad", "cantidad_ordenes",
    "cierre_aproximado", "cantidad_adjudicada", "evaluadas", "sin_base", "error_mediano_pct",
    "error_p75_pct", "dentro_30_pct", "sesgo_mediano_pct", "error_total_pct",
}
PREFIJOS_NUMERICOS = ("sk_", "es_", "dias_", "monto", "n_")

# Tipo de beneficiario según lo que declara el nombre oficial del proyecto (ver etl.py)
ETIQUETAS_TIPO = {
    "COMUNIDADES": "Comunidades",
    "SISTEMA_RIEGO": "Sistema de riego",
    "MICROCUENCA": "Microcuenca",
    "UNIDADES_PRODUCTORAS": "Unidades productoras",
    "INSTITUCIONAL": "Institucional",
    "SIN_ESPECIFICAR": "Sin especificar",
    "NO_IDENTIFICADO": "No identificado",
}
METODO_GENERAL = "Mediana de adjudicadas comparables: material, categoría o modalidad (mínimo 3)"
ETIQUETAS_METODO = {
    "MATERIAL_MODALIDAD": "Mismo material y modalidad",
    "MATERIAL": "Mismo material",
    "CATEGORIA_MODALIDAD": "Misma categoría y modalidad",
    "CATEGORIA": "Misma categoría",
    "MODALIDAD": "Misma modalidad",
    "SIN_BASE": "Sin comparables suficientes",
}
ETIQUETAS_PROVINCIA = {
    "AZANGARO": "Azángaro", "CARABAYA": "Carabaya", "CHUCUITO": "Chucuito",
    "EL COLLAO": "El Collao", "HUANCANE": "Huancané", "LAMPA": "Lampa", "MELGAR": "Melgar",
    "MOHO": "Moho", "PUNO": "Puno", "SAN ROMAN": "San Román", "SANDIA": "Sandia",
    "YUNGUYO": "Yunguyo", "NO IDENTIFICADA": "Sin identificar",
}

# Nombre corto para pantalla de las obras cuyo nombre oficial llega en mayúsculas y recortado.
NOMBRES_CORTOS = {
    "2038907": "Irrigación Azángaro II etapa",
    "2228306": "Presa Saguanani",
    "2305521": "Riego Challapampa - Copani",
    "2634779": "Pozos tubulares Huancané - Vilque Chico",
    "2648223": "Riego en 3 unidades - Azángaro y Huancané",
    "2651727": "Riego en 16 unidades - Moho",
    "2681350": "Riego Tobecalén y Chañocahua",
    "2681358": "Riego Albertoni y Aguada - Llusta",
    "2732989": "Presa Aricoma, Cocaña y Viluyo",
    "2732991": "Defensa ribereña del río Sandia",
    "2744144": "Renovación de reservorio y red - Lampa",
}
SIGLAS = {"kw": "kW", "pvc": "PVC", "hdpe": "HDPE", "uit": "UIT"}

_candado = threading.Lock()
_conexion = None


def _en_frase(texto):
    """Pasa a frase lo que SEACE publica en mayúsculas; las palabras con cifras (B5, m3) no cambian."""
    letras = [c for c in texto or "" if c.isalpha()]
    if not letras or sum(c.isupper() for c in letras) < 0.8 * len(letras):
        return texto
    palabras = (p if any(c.isdigit() for c in p) else SIGLAS.get(p.lower(), p.lower()) for p in texto.split(" "))
    frase = " ".join(palabras)
    return frase[:1].upper() + frase[1:]


def _nombres_de_pantalla(conn):
    """Solo cambia la copia en memoria; los CSV del data mart conservan el texto oficial."""
    conn.execute("ALTER TABLE dim_obra ADD COLUMN nombre_oficial TEXT")
    conn.execute("UPDATE dim_obra SET nombre_oficial = nombre")
    conn.executemany("UPDATE dim_obra SET nombre = ? WHERE cui = ?",
                     [(corto, cui) for cui, corto in NOMBRES_CORTOS.items()])
    materiales = conn.execute("SELECT rowid, descripcion FROM dim_material").fetchall()
    conn.executemany("UPDATE dim_material SET descripcion = ? WHERE rowid = ?",
                     [(_en_frase(m["descripcion"]), m["rowid"]) for m in materiales])


def _es_numerica(columna):
    return columna in COLUMNAS_NUMERICAS or columna.startswith(PREFIJOS_NUMERICOS)


def _convertir(columna, valor):
    if valor == "":
        return None
    if not _es_numerica(columna):
        return valor
    numero = float(valor)
    return int(numero) if numero.is_integer() else numero


def _cargar():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    for tabla in TABLAS:
        with open(DATAMART_DIR / f"{tabla}.csv", encoding="utf-8-sig", newline="") as archivo:
            lector = csv.reader(archivo)
            columnas = next(lector)
            definicion = ", ".join(f'"{c}" {"NUMERIC" if _es_numerica(c) else "TEXT"}' for c in columnas)
            conn.execute(f"CREATE TABLE {tabla} ({definicion})")
            marcas = ", ".join("?" * len(columnas))
            conn.executemany(
                f"INSERT INTO {tabla} VALUES ({marcas})",
                ([_convertir(c, v) for c, v in zip(columnas, fila)] for fila in lector),
            )
    _nombres_de_pantalla(conn)
    conn.commit()
    return conn


def fecha_corte():
    """La escribe el ETL: fecha máxima de los procesos cargados."""
    valor = os.environ.get("PRORRIDRE_FECHA_CORTE")
    if not valor:
        valor = (DATAMART_DIR / "fecha_corte.txt").read_text(encoding="utf-8").strip()
    return dt.date.fromisoformat(valor)


def recargar():
    """Tras ejecutar el ETL: la siguiente consulta vuelve a leer los CSV."""
    global _conexion
    with _candado:
        _conexion = None


def consultar(sql, parametros=()):
    """Ejecuta una consulta de solo lectura y devuelve una lista de diccionarios."""
    global _conexion
    with _candado:
        if _conexion is None:
            try:
                _conexion = _cargar()
            except (OSError, StopIteration, ValueError, sqlite3.Error) as error:
                raise HTTPException(
                    status_code=503,
                    detail=f"No se pudo cargar el data mart desde {DATAMART_DIR}: {error}. "
                           "Ejecute datamart/etl.py y reinicie el servidor.",
                ) from error
        return [dict(fila) for fila in _conexion.execute(sql, parametros).fetchall()]


# ── Filtros comunes ──
def _filtro(anio, provincia, categoria, columna_fecha, columna_provincia, columna_categoria):
    clausulas, parametros = [], []
    if anio and columna_fecha:
        clausulas.append(f"{columna_fecha} / 10000 = ?")
        parametros.append(anio)
    if provincia:
        clausulas.append(f"{columna_provincia} = ?")
        parametros.append(provincia)
    if categoria:
        clausulas.append(f"{columna_categoria} = ?")
        parametros.append(categoria)
    return "".join(f" AND {c}" for c in clausulas), parametros


def _oportunidades(anio, provincia, categoria, columna_fecha, condicion="1 = 1"):
    extra, parametros = _filtro(anio, provincia, categoria, columna_fecha, "b.provincia", "m.categoria")
    return consultar(f"""
        SELECT f.*, m.categoria, m.descripcion AS material, d.modalidad, b.provincia,
               b.tipo AS tipo_beneficiario, o.nombre AS obra, o.cui
        FROM fact_oportunidad f
        JOIN dim_material m ON m.sk_material = f.sk_material
        JOIN dim_modalidad d ON d.sk_modalidad = f.sk_modalidad
        JOIN dim_beneficiario b ON b.sk_beneficiario = f.sk_beneficiario
        JOIN dim_obra o ON o.sk_obra = f.sk_obra
        WHERE {condicion}{extra}
    """, parametros)


def _fecha_iso(sk):
    if not sk:
        return None
    texto = str(sk)
    return f"{texto[:4]}-{texto[4:6]}-{texto[6:]}"


def _mes(sk):
    return f"{str(sk)[:4]}-{str(sk)[4:6]}" if sk else None


def _rango_meses(desde, hasta):
    anio, mes = int(desde[:4]), int(desde[5:])
    while f"{anio:04d}-{mes:02d}" <= hasta:
        yield f"{anio:04d}-{mes:02d}"
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)


def _agrupar(filas, clave):
    grupos = {}
    for fila in filas:
        grupos.setdefault(clave(fila), []).append(fila)
    return grupos


def _etiqueta_provincia(valor):
    return ETIQUETAS_PROVINCIA.get(valor, (valor or "Sin identificar").title())


def _suma(filas, columna):
    return round(sum(f[columna] or 0 for f in filas), 2)


def _base_comparacion(fila):
    """Texto corto con la base del monto estimado; None si el monto es publicado."""
    metodo = fila["metodo_estimacion"]
    if not metodo:
        return None
    if metodo == "SIN_BASE":
        return ETIQUETAS_METODO[metodo]
    por_unidad = " · precio por unidad × cantidad" if (fila["cantidad"] or 0) > 1 else ""
    return f"{fila['n_comparables']} adjudicadas · {ETIQUETAS_METODO[metodo].lower()}{por_unidad}"


def _validacion():
    """Precisión medida por el ETL dejando fuera cada proceso adjudicado."""
    filas = consultar("SELECT evaluadas, error_mediano_pct, dentro_30_pct FROM validacion_estimacion "
                      "WHERE grupo = 'TODAS'")
    return filas[0] if filas else None


# ── Opciones de filtro y metadatos ──
@router.get("/filtros")
def filtros():
    anios = consultar("""
        SELECT DISTINCT anio FROM (
          SELECT sk_fecha_cierre / 10000 AS anio FROM fact_oportunidad
          UNION SELECT sk_fecha_cierre_estimada / 10000 FROM fact_oportunidad WHERE es_abierta = 1
          UNION SELECT sk_fecha_emision / 10000 FROM fact_pedido
        ) WHERE anio > 0 ORDER BY anio DESC
    """)
    provincias = consultar("""
        SELECT provincia FROM dim_obra UNION SELECT provincia FROM dim_beneficiario
    """)
    categorias = consultar("""
        SELECT categoria FROM dim_categoria UNION SELECT categoria FROM dim_material
    """)
    ordenes = consultar("SELECT MIN(sk_fecha_emision) AS desde, MAX(sk_fecha_emision) AS hasta "
                        "FROM fact_pedido WHERE sk_fecha_emision > 0")[0]
    return {
        "anios": [f["anio"] for f in anios],
        "provincias": sorted(
            ({"valor": f["provincia"], "etiqueta": _etiqueta_provincia(f["provincia"])}
             for f in provincias if f["provincia"]),
            key=lambda p: (p["valor"] == "NO IDENTIFICADA", p["etiqueta"]),
        ),
        "categorias": sorted((f["categoria"] for f in categorias if f["categoria"]),
                             key=lambda c: (c == "Otros", c)),
        "fecha_corte": fecha_corte().isoformat(),
        "ordenes_desde": _fecha_iso(ordenes["desde"]),
        "ordenes_hasta": _fecha_iso(ordenes["hasta"]),
        "meses_sin_ordenes": _meses_sin_ordenes(),
    }


def _meses_con_ordenes():
    return {f"{str(f['m'])[:4]}-{str(f['m'])[4:]}" for f in consultar(
        "SELECT DISTINCT sk_fecha_emision / 100 AS m FROM fact_pedido WHERE sk_fecha_emision > 0")}


def _meses_sin_ordenes():
    presentes = _meses_con_ordenes()
    if not presentes:
        return []
    return [m for m in _rango_meses(min(presentes), max(presentes)) if m not in presentes]


# ── KPI 1: monto ponderado del pipeline ──
@router.get("/pipeline")
def pipeline(anio: int | None = Query(None, ge=2000, le=2100),
             provincia: str | None = None, categoria: str | None = None):
    """Procesos abiertos y no estancados. El año filtra por la fecha de cierre estimada."""
    abiertos = _oportunidades(anio, provincia, categoria, "f.sk_fecha_cierre_estimada", "f.es_abierta = 1")
    vigentes = [f for f in abiertos if not f["es_estancada"]]
    estancados = [f for f in abiertos if f["es_estancada"]]

    def resumen(filas):
        return {
            "items": len(filas),
            "base": _suma(filas, "monto_base"),
            "ponderado": _suma(filas, "monto_pipeline_ponderado"),
        }

    por_mes = _agrupar(vigentes, lambda f: _mes(f["sk_fecha_cierre_estimada"]) or "Sin fecha")
    por_categoria = _agrupar(vigentes, lambda f: f["categoria"])
    return {
        **resumen(vigentes),
        # Nombre heredado: hoy cuenta las solicitudes con monto estimado
        "items_monto_estimado": sum(f["monto_es_estimado"] for f in vigentes),
        "items_sin_monto": sum(f["monto_base"] is None for f in vigentes),
        "metodo_estimacion": METODO_GENERAL,
        "validacion_estimacion": _validacion(),
        "estancados": {"items": len(estancados), "base": _suma(estancados, "monto_base")},
        "por_mes": [{"mes": m, **resumen(filas)} for m, filas in sorted(por_mes.items())],
        "por_categoria": sorted(
            ({"categoria": c, **resumen(filas)} for c, filas in por_categoria.items()),
            key=lambda g: -g["ponderado"],
        ),
    }


# ── KPI 2: tasa de conversión ──
@router.get("/conversion")
def conversion(anio: int | None = Query(None, ge=2000, le=2100),
               provincia: str | None = None, categoria: str | None = None):
    """Aprobadas / cerradas. El año filtra por la fecha de cierre."""
    cerradas = _oportunidades(anio, provincia, categoria, "f.sk_fecha_cierre", "f.es_cerrada = 1")

    def resumen(filas):
        aprobadas = sum(f["es_aprobada"] for f in filas)
        total = sum(f["es_cerrada"] for f in filas)
        return {
            "aprobadas": aprobadas,
            "perdidas": total - aprobadas,
            "cerradas": total,
            "tasa": round(100 * aprobadas / total, 1) if total else None,
        }

    def desglose(clave, etiqueta=str, por_volumen=True):
        grupos = [{"clave": k, "etiqueta": etiqueta(k), **resumen(v)}
                  for k, v in _agrupar(cerradas, clave).items()]
        return sorted(grupos, key=(lambda g: -g["cerradas"]) if por_volumen else (lambda g: g["clave"]))

    return {
        **resumen(cerradas),
        "por_tipo_beneficiario": desglose(lambda f: f["tipo_beneficiario"],
                                          lambda k: ETIQUETAS_TIPO.get(k, k)),
        "por_provincia": desglose(lambda f: f["provincia"], _etiqueta_provincia),
        "por_categoria": desglose(lambda f: f["categoria"]),
        "por_anio": desglose(lambda f: (f["sk_fecha_cierre"] or 0) // 10000,
                             lambda k: str(k) if k else "Sin fecha", por_volumen=False),
    }


# ── KPI 3: ciclo convocatoria → contrato ──
def _estadisticos(filas):
    dias = [f["dias_ciclo"] for f in filas if f["dias_ciclo"] is not None]
    return {
        "n": len(dias),
        "promedio": round(statistics.mean(dias), 1) if dias else None,
        "mediana": round(statistics.median(dias), 1) if dias else None,
    }


@router.get("/ciclo")
def ciclo(anio: int | None = Query(None, ge=2000, le=2100),
          provincia: str | None = None, categoria: str | None = None):
    """Días entre convocatoria y contrato. El año filtra por la fecha de cierre; en las
    solicitudes abiertas, por la fecha de cierre estimada."""
    contratos = _oportunidades(anio, provincia, categoria, "f.sk_fecha_cierre", "f.dias_ciclo IS NOT NULL")
    abiertas = _oportunidades(anio, provincia, categoria, "f.sk_fecha_cierre_estimada", "f.es_abierta = 1")

    por_mes = _agrupar([f for f in contratos if f["sk_fecha_cierre"]], lambda f: _mes(f["sk_fecha_cierre"]))
    serie = ([{"mes": m, **_estadisticos(por_mes.get(m, []))}
              for m in _rango_meses(min(por_mes), max(por_mes))] if por_mes else [])

    def desglose(clave):
        grupos = [{"etiqueta": k, **_estadisticos(v)} for k, v in _agrupar(contratos, clave).items()]
        return sorted(grupos, key=lambda g: -g["n"])

    ancho = 15
    tramos = _agrupar(contratos, lambda f: min(f["dias_ciclo"] // ancho, 8))
    histograma = [{
        "desde": i * ancho,
        "hasta": None if i == 8 else (i + 1) * ancho - 1,
        "n": len(tramos.get(i, [])),
    } for i in range(9)] if contratos else []

    lista = []
    for f in abiertas:
        publicada = dt.date.fromisoformat(_fecha_iso(f["sk_fecha_publicacion"]))
        lista.append({
            "nomenclatura": f["nomenclatura"],
            "material": f["material"],
            "categoria": f["categoria"],
            "obra": f["obra"],
            "publicacion": publicada.isoformat(),
            "cierre_estimado": _fecha_iso(f["sk_fecha_cierre_estimada"]),
            "dias": (fecha_corte() - publicada).days,
            "estancada": bool(f["es_estancada"]),
            "monto_base": f["monto_base"],  # None: no hay comparables suficientes
            "monto_es_estimado": bool(f["monto_es_estimado"]),
            "metodo_estimacion": ETIQUETAS_METODO.get(f["metodo_estimacion"]),
            "n_comparables": f["n_comparables"],
            "base_comparacion": _base_comparacion(f),
        })
    lista.sort(key=lambda item: -item["dias"])
    edades = [item["dias"] for item in lista]
    return {
        **_estadisticos(contratos),
        "por_mes": serie,
        "por_obra": desglose(lambda f: f["obra"]),
        "por_categoria": desglose(lambda f: f["categoria"]),
        "histograma": histograma,
        "abiertas": {
            "total": len(lista),
            "estancadas": sum(item["estancada"] for item in lista),
            "dias_estancada": DIAS_ESTANCADA,
            "antiguedad_promedio": round(statistics.mean(edades), 1) if edades else None,
            "antiguedad_mediana": statistics.median(edades) if edades else None,
            "items": lista,
        },
    }


# ── Apoyo: pedidos (órdenes de compra y de servicio) ──
def _pedidos(anio, provincia, categoria, obra=None):
    extra, parametros = _filtro(anio, provincia, categoria, "f.sk_fecha_emision", "o.provincia", "c.categoria")
    if obra:
        extra += " AND o.cui = ?"
        parametros.append(obra)
    return consultar(f"""
        SELECT f.sk_fecha_emision, f.sk_obra, f.monto_vigente, f.es_anulada, f.cantidad_ordenes,
               o.nombre AS obra, o.cui, c.categoria
        FROM fact_pedido f
        JOIN dim_obra o ON o.sk_obra = f.sk_obra
        JOIN dim_categoria c ON c.sk_categoria = f.sk_categoria
        WHERE 1 = 1{extra}
    """, parametros)


def _resumen_pedidos(filas):
    return {
        "ordenes": sum(f["cantidad_ordenes"] for f in filas),
        "anuladas": sum(f["es_anulada"] for f in filas),
        "monto_vigente": _suma(filas, "monto_vigente"),
    }


@router.get("/pedidos")
def pedidos(anio: int | None = Query(None, ge=2000, le=2100),
            provincia: str | None = None, categoria: str | None = None,
            obra: str | None = None):
    """Órdenes por mes, categoría y obra. ``obra`` es el código único de inversión."""
    filas = _pedidos(anio, provincia, categoria, obra)
    por_mes = _agrupar([f for f in filas if f["sk_fecha_emision"]], lambda f: _mes(f["sk_fecha_emision"]))
    presentes = _meses_con_ordenes()
    serie = []
    if por_mes:
        # El rango sale de los datos publicados (no del filtro) para mostrar los huecos reales.
        del_periodo = [m for m in presentes if not anio or m.startswith(str(anio))]
        for m in _rango_meses(min(del_periodo), max(del_periodo)):
            if m in presentes:
                serie.append({"mes": m, "sin_datos": False, **_resumen_pedidos(por_mes.get(m, []))})
            else:
                serie.append({"mes": m, "sin_datos": True, "ordenes": None,
                              "anuladas": None, "monto_vigente": None})

    def desglose(clave):
        grupos = [{"etiqueta": k, **_resumen_pedidos(v)} for k, v in _agrupar(filas, clave).items()]
        return sorted(grupos, key=lambda g: -g["monto_vigente"])

    return {
        **_resumen_pedidos(filas),
        "sin_obra": sum(f["cantidad_ordenes"] for f in filas if not f["sk_obra"]),
        "por_mes": serie,
        "meses_sin_datos": [m["mes"] for m in serie if m["sin_datos"]],
        "por_categoria": desglose(lambda f: f["categoria"]),
        "por_obra": desglose(lambda f: f["obra"]),
    }


@router.get("/ordenes")
def ordenes(anio: int | None = Query(None, ge=2000, le=2100),
            provincia: str | None = None, categoria: str | None = None,
            obra: str | None = None, q: str | None = Query(None, max_length=100),
            limite: int = Query(25, ge=1, le=200), desde: int = Query(0, ge=0)):
    """Órdenes de la más reciente a la más antigua. ``obra`` es el código único de inversión."""
    extra, parametros = _filtro(anio, provincia, categoria, "f.sk_fecha_emision", "o.provincia", "c.categoria")
    if obra:
        extra += " AND o.cui = ?"
        parametros.append(obra)
    if q and q.strip():
        patron = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        extra += (" AND (f.numero_orden LIKE ? ESCAPE '\\' OR f.descripcion LIKE ? ESCAPE '\\'"
                  " OR p.razon_social LIKE ? ESCAPE '\\')")
        parametros += [f"%{patron}%"] * 3
    base = f"""
        FROM fact_pedido f
        JOIN dim_obra o ON o.sk_obra = f.sk_obra
        JOIN dim_categoria c ON c.sk_categoria = f.sk_categoria
        JOIN dim_proveedor p ON p.sk_proveedor = f.sk_proveedor
        JOIN dim_tipo_orden t ON t.sk_tipo_orden = f.sk_tipo_orden
        WHERE 1 = 1{extra}
    """
    total = consultar(f"SELECT COUNT(*) AS n {base}", parametros)[0]["n"]
    filas = consultar(f"""
        SELECT f.sk_fecha_emision, f.numero_orden, f.descripcion, f.monto, f.monto_vigente,
               f.es_anulada, f.asignacion_obra, p.razon_social AS proveedor, t.tipo_orden,
               t.tipo_contratacion, t.estado, c.categoria, o.nombre AS obra, o.cui, f.sk_obra
        {base}
        ORDER BY f.sk_fecha_emision DESC, f.numero_orden DESC
        LIMIT ? OFFSET ?
    """, [*parametros, limite, desde])
    for fila in filas:
        fila["fecha"] = _fecha_iso(fila.pop("sk_fecha_emision"))
        if not fila.pop("sk_obra"):
            fila["obra"] = None
    return {"total": total, "desde": desde, "limite": limite, "items": filas}


# ── Apoyo: obras ──
@router.get("/obras")
def obras(anio: int | None = Query(None, ge=2000, le=2100),
          provincia: str | None = None, categoria: str | None = None):
    """Catálogo de obras (dim_obra). Año y categoría filtran las órdenes y los ítems contados."""
    parametros = [provincia] if provincia else []
    catalogo = consultar(
        "SELECT * FROM dim_obra WHERE sk_obra > 0" + (" AND provincia = ?" if provincia else ""),
        parametros)
    por_obra = _agrupar(_pedidos(anio, provincia, categoria), lambda f: f["sk_obra"])
    items = _agrupar(_oportunidades(anio, provincia, categoria, "f.sk_fecha_publicacion"),
                     lambda f: f["sk_obra"])
    lista = []
    for obra in catalogo:
        pim, devengado = obra["pim_anio"], obra["devengado_anio"]
        compras = _resumen_pedidos(por_obra.get(obra["sk_obra"], []))
        procesos = items.get(obra["sk_obra"], [])
        lista.append({
            "cui": obra["cui"],
            "nombre": obra["nombre"],
            "nombre_oficial": obra["nombre_oficial"],
            "provincia": obra["provincia"],
            "provincia_etiqueta": _etiqueta_provincia(obra["provincia"]),
            "distrito": (obra["distrito"] or "").title(),
            "costo_actualizado": obra["costo_actualizado"],
            "avance_fisico": obra["avance_fisico"],
            "pim": pim,
            "devengado": devengado,
            "ejecucion_pim": round(100 * devengado / pim, 1) if pim and devengado is not None else None,
            "origen": obra["origen"],
            "ordenes": compras["ordenes"],
            "monto_ordenes": compras["monto_vigente"],
            "items_proceso": len(procesos),
            "items_abiertos": sum(f["es_abierta"] for f in procesos),
        })
    lista.sort(key=lambda o: (-(o["pim"] or 0), -o["monto_ordenes"], -(o["costo_actualizado"] or 0)))
    avances = [o["avance_fisico"] for o in lista if o["avance_fisico"] is not None]
    pim_total = sum(o["pim"] or 0 for o in lista)
    devengado_total = sum(o["devengado"] or 0 for o in lista)
    return {
        "resumen": {
            "total": len(lista),
            "con_pim": sum(1 for o in lista if o["pim"]),
            "pim": round(pim_total, 2),
            "devengado": round(devengado_total, 2),
            "ejecucion_pim": round(100 * devengado_total / pim_total, 1) if pim_total else None,
            "con_avance_fisico": len(avances),
            "avance_fisico_promedio": round(statistics.mean(avances), 1) if avances else None,
        },
        "obras": lista,
    }
