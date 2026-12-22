"""Administración: cuentas, bitácora y estado del sistema. Solo el perfil de Informática (TI Admin)."""
import os
import sqlite3
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

import database
from auth import rol_requerido
from database import get_db, registrar_evento
from routes import kpi_routes
from routes.auth_routes import ROLES_VALIDOS

router = APIRouter(prefix="/api/admin", tags=["Administración"])
solo_admin = Depends(rol_requerido("TI Admin"))

VERSION = "3.1.0"

# Cada clave foránea de las tablas de hechos debe existir en su dimensión.
RELACIONES = (
    ("fact_oportunidad", "sk_fecha_publicacion", "dim_tiempo", "sk_fecha"),
    ("fact_oportunidad", "sk_fecha_cierre_estimada", "dim_tiempo", "sk_fecha"),
    ("fact_oportunidad", "sk_fecha_cierre", "dim_tiempo", "sk_fecha"),
    ("fact_oportunidad", "sk_obra", "dim_obra", "sk_obra"),
    ("fact_oportunidad", "sk_beneficiario", "dim_beneficiario", "sk_beneficiario"),
    ("fact_oportunidad", "sk_material", "dim_material", "sk_material"),
    ("fact_oportunidad", "sk_modalidad", "dim_modalidad", "sk_modalidad"),
    ("fact_oportunidad", "sk_etapa", "dim_etapa", "sk_etapa"),
    ("fact_pedido", "sk_fecha_emision", "dim_tiempo", "sk_fecha"),
    ("fact_pedido", "sk_proveedor", "dim_proveedor", "sk_proveedor"),
    ("fact_pedido", "sk_tipo_orden", "dim_tipo_orden", "sk_tipo_orden"),
    ("fact_pedido", "sk_categoria", "dim_categoria", "sk_categoria"),
    ("fact_pedido", "sk_obra", "dim_obra", "sk_obra"),
)


class CambioUsuario(BaseModel):
    rol: str | None = None
    activo: bool | None = None


def _ip(request: Request) -> str:
    return request.client.host if request.client else ""


@router.get("/usuarios", dependencies=[solo_admin])
def listar_usuarios():
    conn = get_db()
    filas = conn.execute("""
        SELECT id, nombre, username, dni, cargo, rol, activo, creado_al, ultimo_acceso
        FROM usuarios ORDER BY activo DESC, rol, nombre
    """).fetchall()
    conn.close()
    return {"usuarios": [dict(f) | {"activo": bool(f["activo"])} for f in filas], "roles": list(ROLES_VALIDOS)}


@router.put("/usuarios/{id_usuario}")
def cambiar_usuario(id_usuario: int, cambio: CambioUsuario, request: Request, sesion: dict = solo_admin):
    conn = get_db()
    usuario = conn.execute("SELECT id, username, rol, activo FROM usuarios WHERE id = ?", (id_usuario,)).fetchone()
    if usuario is None:
        conn.close()
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    if cambio.rol is not None and cambio.rol not in ROLES_VALIDOS:
        conn.close()
        raise HTTPException(status_code=400, detail="Perfil no válido.")

    rol_nuevo = cambio.rol if cambio.rol is not None else usuario["rol"]
    activo_nuevo = int(cambio.activo) if cambio.activo is not None else usuario["activo"]

    # Nadie puede quitarse a sí mismo el acceso de administrador, ni dejar el sistema sin uno.
    deja_de_administrar = usuario["rol"] == "TI Admin" and usuario["activo"] and (rol_nuevo != "TI Admin" or not activo_nuevo)
    if deja_de_administrar:
        if usuario["id"] == sesion["id"]:
            conn.close()
            raise HTTPException(status_code=400, detail="No puede quitarse a sí mismo el perfil de administrador ni desactivar su cuenta.")
        restantes = conn.execute("SELECT COUNT(*) FROM usuarios WHERE rol = 'TI Admin' AND activo = 1 AND id <> ?", (id_usuario,)).fetchone()[0]
        if restantes == 0:
            conn.close()
            raise HTTPException(status_code=400, detail="Debe quedar al menos un administrador activo.")

    conn.execute("UPDATE usuarios SET rol = ?, activo = ? WHERE id = ?", (rol_nuevo, activo_nuevo, id_usuario))
    conn.commit()
    conn.close()
    if rol_nuevo != usuario["rol"]:
        registrar_evento("perfil_cambiado", sesion["username"], f"{usuario['username']}: {usuario['rol']} → {rol_nuevo}", _ip(request))
    if activo_nuevo != usuario["activo"]:
        registrar_evento("cuenta_activada" if activo_nuevo else "cuenta_desactivada", sesion["username"], usuario["username"], _ip(request))
    return {"success": True}


@router.get("/auditoria", dependencies=[solo_admin])
def auditoria(limite: int = Query(100, ge=1, le=500), accion: str | None = None):
    conn = get_db()
    if accion:
        filas = conn.execute("SELECT fecha, usuario, accion, detalle, ip FROM auditoria WHERE accion = ? ORDER BY id DESC LIMIT ?", (accion, limite)).fetchall()
    else:
        filas = conn.execute("SELECT fecha, usuario, accion, detalle, ip FROM auditoria ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
    resumen = conn.execute("""
        SELECT accion, COUNT(*) AS n FROM auditoria WHERE fecha >= datetime('now', 'localtime', '-7 days') GROUP BY accion
    """).fetchall()
    conn.close()
    return {"eventos": [dict(f) for f in filas], "ultimos_7_dias": {f["accion"]: f["n"] for f in resumen}}


@router.get("/estado", dependencies=[solo_admin])
def estado():
    """Salud del servicio: versiones, data mart cargado y controles de integridad referencial."""
    tablas, fuente = [], kpi_routes.DATAMART_DIR
    for nombre in kpi_routes.TABLAS:
        archivo = Path(fuente) / f"{nombre}.csv"
        filas = kpi_routes.consultar(f"SELECT COUNT(*) AS n FROM {nombre}")[0]["n"]
        tablas.append({
            "tabla": nombre, "filas": filas,
            "actualizado": __import__("datetime").datetime.fromtimestamp(archivo.stat().st_mtime).isoformat(sep=" ", timespec="minutes"),
        })

    controles = []
    for hecho, columna, dim, clave in RELACIONES:
        huerfanas = kpi_routes.consultar(
            f"SELECT COUNT(*) AS n FROM {hecho} h WHERE NOT EXISTS (SELECT 1 FROM {dim} d WHERE d.{clave} = h.{columna})")[0]["n"]
        controles.append({"control": f"{hecho}.{columna} → {dim}", "huerfanas": huerfanas, "correcto": huerfanas == 0})
    for dim, clave in (("dim_tiempo", "sk_fecha"), ("dim_obra", "sk_obra"), ("dim_beneficiario", "sk_beneficiario"), ("dim_material", "sk_material"),
                       ("dim_modalidad", "sk_modalidad"), ("dim_etapa", "sk_etapa"), ("dim_proveedor", "sk_proveedor"),
                       ("dim_tipo_orden", "sk_tipo_orden"), ("dim_categoria", "sk_categoria")):
        miembro = kpi_routes.consultar(f"SELECT COUNT(*) AS n FROM {dim} WHERE {clave} = 0")[0]["n"]
        duplicadas = kpi_routes.consultar(f"SELECT COUNT(*) - COUNT(DISTINCT {clave}) AS n FROM {dim}")[0]["n"]
        controles.append({"control": f"{dim}: miembro 0 y claves únicas", "huerfanas": duplicadas + (0 if miembro == 1 else 1),
                          "correcto": miembro == 1 and duplicadas == 0})

    resumen = kpi_routes.consultar("""
        SELECT SUM(es_aprobada) AS aprobadas, SUM(es_perdida) AS perdidas, SUM(es_abierta) AS abiertas, COUNT(*) AS total
        FROM fact_oportunidad""")[0]

    conn = get_db()
    cuentas = conn.execute("SELECT COUNT(*) AS total, SUM(activo) AS activas FROM usuarios").fetchone()
    bloqueos = conn.execute("SELECT COUNT(*) FROM auditoria WHERE accion = 'acceso_fallido' AND fecha >= datetime('now', 'localtime', '-1 day')").fetchone()[0]
    conn.close()
    base = Path(database.DB_PATH)
    return {
        "version": VERSION,
        "python": sys.version.split()[0],
        "servidor_hora": database.ahora(),
        "fecha_corte": kpi_routes.fecha_corte().isoformat(),
        "datamart_dir": str(fuente),
        "tablas": tablas,
        "filas_total": sum(t["filas"] for t in tablas),
        "controles": controles,
        "controles_correctos": sum(c["correcto"] for c in controles),
        "solicitudes": resumen,
        "base_aplicacion_kb": round(base.stat().st_size / 1024, 1) if base.exists() else 0,
        "cuentas": {"total": cuentas["total"], "activas": cuentas["activas"] or 0},
        "accesos_fallidos_24h": bloqueos,
        "clave_en_entorno": bool(os.environ.get("PRORRIDRE_SECRET")),
    }
