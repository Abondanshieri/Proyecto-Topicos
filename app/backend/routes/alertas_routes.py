"""Alertas calculadas en el momento a partir del data mart, del inventario y de la medida de Internet.

No se guardan: si la condición deja de cumplirse, la alerta desaparece.
"""
import logging

from fastapi import APIRouter

from routes import kpi_routes
from routes.infra_routes import ahora, medir_internet, resumen_revision

router = APIRouter(prefix="/api/alertas", tags=["Alertas"])
logger = logging.getLogger(__name__)

EJECUCION_BAJA = 60  # % del PIM devengado por debajo del cual una obra se marca


def _solicitudes_detenidas():
    abiertas = kpi_routes.ciclo(anio=None, provincia=None, categoria=None)["abiertas"]
    detenidas = [s for s in abiertas["items"] if s["estancada"]]
    if not detenidas:
        return []
    return [{
        "id": "solicitudes-detenidas",
        "nivel": "alta",
        "titulo": "Solicitudes detenidas",
        "cifra": len(detenidas),
        "unidad": "solicitud" if len(detenidas) == 1 else "solicitudes",
        "fecha": kpi_routes.fecha_corte().isoformat(),
        "fuente": "OECE/SEACE",
        "criterio": f"En curso hace más de {abiertas['dias_estancada']} días a la fecha de corte.",
        "destino": {"vista": "ejecutiva", "subtab": None, "etiqueta": "Abrir Resumen"},
        "columnas": {"valor": "Antigüedad", "monto": "Monto"},
        "elementos": [{
            "nombre": s["material"],
            "detalle": s["obra"],
            "referencia": s["nomenclatura"],
            "clave": s["nomenclatura"],
            "valor": f"{s['dias']} días",
            "monto": s["monto_base"],
            "estimado": s["monto_es_estimado"],
        } for s in detenidas],
    }]


def _obras():
    catalogo = kpi_routes.obras(anio=None, provincia=None, categoria=None)["obras"]
    vigentes = [o for o in catalogo if o["pim"]]
    corte = kpi_routes.fecha_corte().isoformat()
    destino = {"vista": "logistica", "subtab": None, "etiqueta": "Abrir Obras"}
    alertas = []

    def elemento(obra, valor):
        return {"nombre": obra["nombre"], "detalle": obra["provincia_etiqueta"], "referencia": f"CUI {obra['cui']}", "clave": obra["cui"],
                "valor": valor, "monto": obra["pim"], "estimado": False}

    bajas = sorted((o for o in vigentes if o["ejecucion_pim"] is not None and o["ejecucion_pim"] < EJECUCION_BAJA),
                   key=lambda o: o["ejecucion_pim"])
    if bajas:
        alertas.append({
            "id": "obras-baja-ejecucion", "nivel": "alta", "titulo": "Obras con baja ejecución",
            "cifra": len(bajas), "unidad": "obra" if len(bajas) == 1 else "obras",
            "fecha": corte, "fuente": "MEF",
            "criterio": f"Devengado menor al {EJECUCION_BAJA} % del PIM 2026.",
            "destino": destino, "columnas": {"valor": "Ejecución", "monto": "PIM 2026"},
            "elementos": [elemento(o, f"{o['ejecucion_pim']:.1f} % ejecutado") for o in bajas],
        })
    sin_avance = [o for o in vigentes if o["avance_fisico"] is None]
    if sin_avance:
        alertas.append({
            "id": "obras-sin-avance", "nivel": "media", "titulo": "Obras sin avance publicado",
            "cifra": len(sin_avance), "unidad": "obra" if len(sin_avance) == 1 else "obras",
            "fecha": corte, "fuente": "MEF",
            "criterio": "Con presupuesto 2026 y sin avance físico publicado.",
            "destino": destino, "columnas": {"valor": "Avance físico", "monto": "PIM 2026"},
            "elementos": [elemento(o, "Sin avance") for o in sin_avance],
        })
    return alertas


def _equipos():
    revision = resumen_revision()
    sin_respuesta = revision["equipos_sin_respuesta"]
    if not sin_respuesta:
        return []
    desde = f" desde {revision['desde_ip']}" if revision["desde_ip"] else ""
    return [{
        "id": "equipos-sin-respuesta",
        "nivel": "media",
        "titulo": "Equipos sin respuesta",
        "cifra": len(sin_respuesta),
        "unidad": "equipo" if len(sin_respuesta) == 1 else "equipos",
        "fecha": revision["fecha"],
        "fuente": "Revisión de red",
        "criterio": f"No contestaron al ping{desde} en la última revisión. Un equipo apagado también cuenta.",
        "destino": {"vista": "infraestructura", "subtab": "redinv", "etiqueta": "Abrir inventario"},
        "columnas": {"valor": "Estado", "monto": None},
        "elementos": [{
            "nombre": e["nombre"] or "Sin nombre",
            "detalle": ", ".join(filter(None, [e["tipo"], e["oficina"], f"Piso {e['piso']}" if e["piso"] else ""])),
            "referencia": e["ip"],
            "clave": e["id"],
            "valor": "Sin respuesta",
            "monto": None,
            "estimado": False,
        } for e in sin_respuesta],
    }]


def _internet():
    medida = medir_internet(vigencia=30)
    if medida["internet_online"]:
        return []
    return [{
        "id": "internet-caido", "nivel": "alta", "titulo": "Sin salida a Internet",
        "cifra": None, "unidad": "", "fecha": medida["medido_al"], "fuente": "Medición del servidor",
        "criterio": "El servidor no pudo abrir conexión con 1.1.1.1 ni con 8.8.8.8.",
        "destino": {"vista": "infraestructura", "subtab": "redestado", "etiqueta": "Abrir conexión"},
        "columnas": None, "elementos": [],
    }]


@router.get("")
def listar_alertas():
    alertas, no_disponibles = [], []
    for origen, calcular in (("Internet", _internet), ("Solicitudes", _solicitudes_detenidas),
                             ("Obras", _obras), ("Equipos", _equipos)):
        try:
            alertas.extend(calcular())
        except Exception:  # una fuente caída no debe ocultar las demás
            logger.exception("No se pudieron calcular las alertas de %s", origen)
            no_disponibles.append(origen)
    alertas.sort(key=lambda a: a["nivel"] != "alta")
    return {"alertas": alertas, "total": len(alertas), "no_disponibles": no_disponibles, "calculado_al": ahora()}
