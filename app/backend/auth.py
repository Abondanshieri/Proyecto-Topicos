"""Sesiones firmadas (HS256), contraseñas con PBKDF2 y control de acceso por rol.

La clave de firma no está en el código: sale de la variable de entorno PRORRIDRE_SECRET o, si no
existe, de un archivo `.secreto` que se crea en la primera ejecución (no entra en git).
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

from fastapi import Header, HTTPException

ITERACIONES = 240_000
PREFIJO_HASH = "pbkdf2_sha256"
ARCHIVO_SECRETO = Path(__file__).with_name(".secreto")


def _clave_firma() -> bytes:
    desde_entorno = os.environ.get("PRORRIDRE_SECRET")
    if desde_entorno:
        return desde_entorno.encode()
    if not ARCHIVO_SECRETO.is_file():
        ARCHIVO_SECRETO.write_text(secrets.token_hex(32), encoding="ascii")
    return ARCHIVO_SECRETO.read_text(encoding="ascii").strip().encode()


SECRET_KEY = _clave_firma()


# ───────────── contraseñas ─────────────
def hash_password(password: str) -> str:
    sal = secrets.token_hex(16)
    resumen = hashlib.pbkdf2_hmac("sha256", password.encode(), sal.encode(), ITERACIONES).hex()
    return f"{PREFIJO_HASH}${ITERACIONES}${sal}${resumen}"


def es_hash(valor: str) -> bool:
    return valor.startswith(PREFIJO_HASH + "$")


def verify_password(password: str, guardado: str) -> bool:
    if not es_hash(guardado):
        return False
    try:
        _, iteraciones, sal, esperado = guardado.split("$")
        resumen = hashlib.pbkdf2_hmac("sha256", password.encode(), sal.encode(), int(iteraciones)).hex()
    except ValueError:
        return False
    return hmac.compare_digest(resumen, esperado)


# ───────────── sesiones ─────────────
def create_access_token(data: dict, expires_in: int = 86400) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    payload = data.copy()
    payload["exp"] = int(time.time()) + expires_in
    payload["iss"] = "prorridre-backend"

    def b64_encode(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")

    h_str = b64_encode(header)
    p_str = b64_encode(payload)
    signature = hmac.new(SECRET_KEY, f"{h_str}.{p_str}".encode(), hashlib.sha256).digest()
    s_str = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return f"{h_str}.{p_str}.{s_str}"


def verify_token(token: str) -> dict | None:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        h_str, p_str, s_str = parts

        expected_sig = hmac.new(SECRET_KEY, f"{h_str}.{p_str}".encode(), hashlib.sha256).digest()
        actual_sig = base64.urlsafe_b64decode(s_str + "=" * (-len(s_str) % 4))
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None

        payload = json.loads(base64.urlsafe_b64decode(p_str + "=" * (-len(p_str) % 4)).decode())
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None


# ───────────── control de acceso ─────────────
def sesion_requerida(authorization: str | None = Header(default=None)) -> dict:
    """Exige `Authorization: Bearer <token>` válido y devuelve su contenido."""
    esquema, _, token = (authorization or "").partition(" ")
    payload = verify_token(token) if esquema.lower() == "bearer" else None
    if not payload:
        raise HTTPException(status_code=401, detail="Sesión requerida o vencida.")
    # El perfil y el estado de la cuenta se leen de la base: un cambio de rol o una baja rige de inmediato.
    import database
    conn = database.get_db()
    fila = conn.execute("SELECT rol, activo FROM usuarios WHERE id = ?", (payload.get("id"),)).fetchone()
    conn.close()
    if fila is None or not fila["activo"]:
        raise HTTPException(status_code=401, detail="Sesión requerida o vencida.")
    payload["rol"] = fila["rol"]
    return payload


def rol_requerido(*roles: str):
    """Dependencia que además exige que el rol de la sesión esté entre `roles`."""
    def verificar(authorization: str | None = Header(default=None)) -> dict:
        payload = sesion_requerida(authorization)
        if payload.get("rol") not in roles:
            raise HTTPException(status_code=403, detail="Su perfil no tiene acceso a este recurso.")
        return payload
    return verificar
