"""Mediciones del equipo servidor y revisión bajo demanda de los equipos del inventario.

Todo lo que se devuelve se mide en el momento. Lo que no se puede medir va como ``None``.
"""
import ipaddress
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import psutil
from fastapi import APIRouter, HTTPException

from database import get_db

router = APIRouter(prefix="/api/infraestructura", tags=["Mediciones del servidor y de la red"])

ES_WINDOWS = os.name == "nt"
CODIFICACION = "cp850" if ES_WINDOWS else "utf-8"
DESTINOS_INTERNET = (("1.1.1.1", 53), ("8.8.8.8", 53))
MARCAS_WIFI = ("wi-fi", "wifi", "wlan", "wireless", "inalámbric", "wlp")
MARCAS_CABLE = ("ethernet", "área local", "local area", "eth", "enp", "eno")
MARCAS_VIRTUALES = ("virtual", "host-only", "vbox", "vmnet", "vethernet", "hyper-v", "wsl", "loopback", "bluetooth")

_candado_revision = threading.Lock()
_ultima_medida_internet = None  # (instante monotónico, resultado)


def ahora():
    return datetime.now().isoformat(timespec="seconds")


def medir_internet(vigencia=0):
    """Abre una conexión TCP a un DNS público. ``vigencia``: segundos que se reutiliza la medida."""
    global _ultima_medida_internet
    if vigencia and _ultima_medida_internet and time.monotonic() - _ultima_medida_internet[0] < vigencia:
        return _ultima_medida_internet[1]
    resultado = {"internet_online": False, "internet_ms": None, "internet_destino": None}
    for destino, puerto in DESTINOS_INTERNET:
        inicio = time.perf_counter()
        try:
            with socket.create_connection((destino, puerto), timeout=1.2):
                milisegundos = round((time.perf_counter() - inicio) * 1000, 1)
        except OSError:
            continue
        resultado = {"internet_online": True, "internet_ms": milisegundos, "internet_destino": destino}
        break
    resultado["medido_al"] = ahora()
    _ultima_medida_internet = (time.monotonic(), resultado)
    return resultado


def hacer_ping(ip, espera_ms=900):
    """Devuelve (responde, milisegundos, es_menor_que). Solo cuenta una respuesta ICMP con TTL:
    Windows también termina sin error cuando contesta «host de destino inaccesible»."""
    destino = str(ipaddress.IPv4Address(ip))
    if ES_WINDOWS:
        orden = ["ping", "-n", "1", "-w", str(espera_ms), destino]
    else:
        orden = ["ping", "-c", "1", "-W", str(max(1, round(espera_ms / 1000))), destino]
    try:
        proceso = subprocess.run(orden, capture_output=True, timeout=espera_ms / 1000 + 2)
    except (OSError, subprocess.SubprocessError):
        return False, None, False
    salida = proceso.stdout.decode(CODIFICACION, errors="ignore").lower()
    if "ttl=" not in salida:
        return False, None, False
    tiempo = re.search(r"(?:tiempo|time)\s*([=<])\s*(\d+(?:[.,]\d+)?)\s*m", salida)
    if not tiempo:
        return True, None, False
    return True, float(tiempo.group(2).replace(",", ".")), tiempo.group(1) == "<"


def _ip_de_salida():
    """IP local que usaría el equipo. Un ``connect`` UDP no envía ningún paquete."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexion:
            conexion.connect(("10.255.255.255", 1))
            ip = conexion.getsockname()[0]
    except OSError:
        return None
    return None if ip.startswith(("127.", "0.", "169.254.")) else ip


def puerta_de_enlace_e_ip():
    """(puerta de enlace, IP local) según la tabla de rutas; ``None`` en lo que no se pueda leer."""
    if ES_WINDOWS:
        try:
            salida = subprocess.run(["route", "print", "-4", "0.0.0.0"], capture_output=True, timeout=3).stdout
            rutas = re.findall(
                r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+(?:\.\d+){3})\s+(\d+(?:\.\d+){3})\s+(\d+)",
                salida.decode(CODIFICACION, errors="ignore"),
                re.MULTILINE,
            )
        except (OSError, subprocess.SubprocessError):
            rutas = []
        if rutas:
            puerta, ip, _ = min(rutas, key=lambda ruta: int(ruta[2]))
            return puerta, ip
    return None, _ip_de_salida()


def _interfaz_de(ip):
    """(nombre, MAC) de la tarjeta de red que tiene esa IP."""
    if not ip:
        return None, None
    for nombre, direcciones in psutil.net_if_addrs().items():
        if any(d.family == socket.AF_INET and d.address == ip for d in direcciones):
            mac = next((d.address for d in direcciones if d.family == psutil.AF_LINK), None)
            return nombre, mac.upper().replace("-", ":") if mac else None
    return None, None


def _medio(nombre):
    texto = (nombre or "").lower()
    if any(marca in texto for marca in MARCAS_WIFI):
        return "wifi"
    if any(marca in texto for marca in MARCAS_VIRTUALES):
        return None
    return "cable" if any(marca in texto for marca in MARCAS_CABLE) else None


@router.get("/mi-conexion")
def mi_conexion():
    """Conexión del equipo donde corre el servidor."""
    puerta, ip = puerta_de_enlace_e_ip()
    nombre, mac = _interfaz_de(ip)
    estadistica = psutil.net_if_stats().get(nombre) if nombre else None
    medio = _medio(nombre)
    responde, milisegundos, es_menor = hacer_ping(puerta) if puerta else (None, None, False)
    return {
        "equipo": socket.gethostname(),
        "conectado": ip is not None,
        "cable_conectado": medio == "cable",
        "solo_wifi": medio == "wifi",
        "tipo_conexion": medio,
        "interfaz_nombre": nombre,
        "velocidad_mbps": (estadistica.speed or None) if estadistica else None,
        "ip_local": ip,
        "mac_address": mac,
        "gateway_lan": puerta,
        "gateway_responde": responde,
        "ping_gateway_ms": milisegundos,
        "ping_gateway_menor": es_menor,
        "ultimo_registro": resumen_revision()["fecha"],
        **medir_internet(),
    }


@router.get("/servidor")
def estado_servidor():
    """Uso de procesador, memoria y disco del equipo donde corre el servidor."""
    memoria = psutil.virtual_memory()
    unidad = Path(__file__).resolve().anchor or "/"
    disco = psutil.disk_usage(unidad)
    gigas = 1024 ** 3
    return {
        "equipo": socket.gethostname(),
        "cpu_pct": psutil.cpu_percent(interval=0.3),
        "nucleos": psutil.cpu_count(),
        "ram_pct": memoria.percent,
        "ram_total_gb": round(memoria.total / gigas, 1),
        "ram_libre_gb": round(memoria.available / gigas, 1),
        "disco_unidad": unidad,
        "disco_pct": disco.percent,
        "disco_total_gb": round(disco.total / gigas, 1),
        "disco_libre_gb": round(disco.free / gigas, 1),
        "encendido_desde": datetime.fromtimestamp(psutil.boot_time()).isoformat(timespec="seconds"),
        "medido_al": ahora(),
    }


def _es_equipo(ip):
    """Las direcciones .0 y .255 son de la red, no de un equipo."""
    return not ip.endswith((".0", ".255"))


def resumen_revision():
    """Resultado de la última revisión de equipos. ``fecha`` es ``None`` si nunca se hizo."""
    conn = get_db()
    try:
        ultima = conn.execute("SELECT fecha, ip_servidor FROM revisiones_red ORDER BY id DESC LIMIT 1").fetchone()
        # Las revisiones anteriores a esta tabla solo dejaron la fecha en cada equipo que respondió.
        fecha = ultima["fecha"] if ultima else conn.execute(
            "SELECT MAX(ultima_vista) FROM dispositivos_red").fetchone()[0]
        equipos = [dict(fila) for fila in conn.execute(
            "SELECT id, ip, nombre, oficina, piso, tipo, estado_red, ultima_vista FROM dispositivos_red "
            "ORDER BY ip COLLATE NOCASE, id").fetchall() if _es_equipo(fila["ip"])]
    finally:
        conn.close()
    sin_respuesta = [e for e in equipos if e["estado_red"] == "sin_respuesta"] if fecha else []
    return {
        "fecha": fecha,
        "desde_ip": ultima["ip_servidor"] if ultima else None,
        "total": len(equipos),
        "responden": sum(e["estado_red"] == "activo" for e in equipos) if fecha else 0,
        "sin_respuesta": len(sin_respuesta),
        "equipos_sin_respuesta": sin_respuesta,
    }


@router.get("/revision")
def ultima_revision():
    return resumen_revision()


@router.post("/revisar-equipos")
def revisar_equipos():
    """Hace ping a cada equipo del inventario (no recorre la subred ni agrega equipos)."""
    if not shutil.which("ping"):
        raise HTTPException(status_code=503, detail="Este servidor no tiene la orden «ping»; no se puede revisar.")
    if not _candado_revision.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Ya hay una revisión en curso.")
    try:
        ip_servidor = puerta_de_enlace_e_ip()[1]
        if not ip_servidor:
            raise HTTPException(status_code=503, detail="El servidor no tiene conexión de red; no se revisó ningún equipo.")
        conn = get_db()
        try:
            equipos, subredes = [], set()
            for fila in conn.execute("SELECT id, ip FROM dispositivos_red").fetchall():
                try:
                    ipaddress.IPv4Address(fila["ip"])
                except ValueError:
                    continue
                if _es_equipo(fila["ip"]):
                    equipos.append((fila["id"], fila["ip"]))
                    subredes.add(fila["ip"].rsplit(".", 1)[0])
        finally:
            conn.close()
        # Fuera de la oficina, revisar borraría el último registro válido con falsos «sin respuesta».
        if equipos and ip_servidor.rsplit(".", 1)[0] not in subredes:
            raise HTTPException(status_code=409, detail=f"El servidor ({ip_servidor}) no está en la red del inventario; "
                                "se conserva el último registro.")

        with ThreadPoolExecutor(max_workers=32) as grupo:
            respuestas = list(grupo.map(lambda equipo: (equipo[0], hacer_ping(equipo[1])[0]), equipos))

        fecha = ahora()
        responden = sum(responde for _, responde in respuestas)
        if respuestas and not responden:
            raise HTTPException(status_code=409, detail=f"Ningún equipo respondió desde {ip_servidor}; "
                                "se conserva el último registro.")
        conn = get_db()
        try:
            with conn:
                for identificador, responde in respuestas:
                    if responde:
                        conn.execute("UPDATE dispositivos_red SET estado_red='activo', ultima_vista=? WHERE id=?",
                                     (fecha, identificador))
                    else:
                        conn.execute("UPDATE dispositivos_red SET estado_red='sin_respuesta' WHERE id=?",
                                     (identificador,))
                conn.execute(
                    "INSERT INTO revisiones_red (fecha, ip_servidor, revisados, responden) VALUES (?, ?, ?, ?)",
                    (fecha, ip_servidor, len(respuestas), responden))
        finally:
            conn.close()
    finally:
        _candado_revision.release()
    return resumen_revision()
