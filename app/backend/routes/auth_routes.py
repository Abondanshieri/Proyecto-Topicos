import time

from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from database import ahora, get_db, registrar_evento
from auth import create_access_token, hash_password, sesion_requerida, verify_password

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])

# Control de intentos: 5 fallos seguidos en 15 minutos bloquean ese usuario durante lo que reste de la ventana.
MAX_FALLOS = 5
VENTANA_SEGUNDOS = 15 * 60
_fallos: dict[str, list[float]] = {}

# Quien se registra solo puede elegir estos perfiles; Directivo e Informática los asigna un administrador.
ROLES_AUTOASIGNABLES = ("Residente de Obra", "Abastecimiento")
ROLES_VALIDOS = ("Directivo", "Residente de Obra", "Abastecimiento", "TI Admin")


def _ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _fallos_vigentes(clave: str) -> list[float]:
    limite = time.time() - VENTANA_SEGUNDOS
    vigentes = [t for t in _fallos.get(clave, []) if t > limite]
    _fallos[clave] = vigentes
    return vigentes


class LoginRequest(BaseModel):
    username: str
    password: str
    rol: str | None = None

class RegisterRequest(BaseModel):
    dni: str
    username: str
    password: str
    nombre: str
    cargo: str
    rol: str
    avatar: str | None = None

@router.post("/register")
def register(req: RegisterRequest, request: Request):
    dni_clean = req.dni.strip()
    user_clean = req.username.strip()
    pass_clean = req.password.strip()
    nombre_clean = req.nombre.strip()
    cargo_clean = req.cargo.strip()
    rol_clean = req.rol.strip()

    if not dni_clean or not user_clean or not pass_clean or not nombre_clean:
        raise HTTPException(status_code=400, detail="DNI, usuario, contraseña y nombre son campos obligatorios.")

    if rol_clean not in ROLES_VALIDOS:
        raise HTTPException(status_code=400, detail=f"Rol no válido. Elija uno de: {', '.join(ROLES_VALIDOS)}.")
    if len(pass_clean) < 8:
        raise HTTPException(status_code=400, detail="La contraseña debe tener al menos 8 caracteres.")

    conn = get_db()
    cursor = conn.cursor()
    # La primera cuenta de una instalación nueva queda como administradora; las demás, con el perfil que pidan
    # solo si es de los autoasignables.
    es_primera = cursor.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0
    if es_primera:
        rol_clean = "TI Admin"
    elif rol_clean not in ROLES_AUTOASIGNABLES:
        conn.close()
        registrar_evento("registro_rechazado", user_clean, f"perfil solicitado: {rol_clean}", _ip(request))
        raise HTTPException(status_code=403, detail="Los perfiles Directivo e Informática los asigna un administrador. "
                                                    "Cree la cuenta como Residente de obra o Abastecimiento y solicite el cambio.")
    cursor.execute("SELECT id FROM usuarios WHERE dni = ? OR username = ?", (dni_clean, user_clean))
    existing = cursor.fetchone()
    if existing:
        conn.close()
        raise HTTPException(status_code=400, detail="Ya existe una cuenta registrada con este DNI o nombre de usuario.")

    avatar_val = req.avatar or None
    cursor.execute("""
        INSERT INTO usuarios (dni, username, password, nombre, cargo, rol, avatar, creado_al, ultimo_acceso)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (dni_clean, user_clean, hash_password(pass_clean), nombre_clean, cargo_clean, rol_clean, avatar_val, ahora(), ahora()))
    conn.commit()
    new_id = cursor.lastrowid
    registrar_evento("cuenta_creada", user_clean, f"perfil: {rol_clean}", _ip(request))

    cursor.execute("SELECT id, dni, username, nombre, cargo, rol, avatar FROM usuarios WHERE id = ?", (new_id,))
    user_row = cursor.fetchone()
    conn.close()

    user_dict = dict(user_row)
    token = create_access_token({
        "id": user_dict["id"],
        "username": user_dict["username"],
        "nombre": user_dict["nombre"],
        "rol": user_dict["rol"]
    })

    return {
        "success": True,
        "token": token,
        "session": user_dict,
        "message": "Usuario registrado exitosamente en el sistema."
    }

@router.post("/login")
def login(req: LoginRequest, request: Request):
    clave = req.username.strip().lower()
    fallos = _fallos_vigentes(clave)
    if len(fallos) >= MAX_FALLOS:
        espera = max(1, int((fallos[0] + VENTANA_SEGUNDOS - time.time()) // 60) + 1)
        registrar_evento("acceso_bloqueado", clave, f"{len(fallos)} intentos fallidos", _ip(request))
        raise HTTPException(status_code=429, detail=f"Demasiados intentos fallidos. Espere {espera} min e inténtelo de nuevo.")

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, dni, username, password, nombre, cargo, rol, avatar, activo
        FROM usuarios
        WHERE username = ? OR dni = ?
    """, (req.username, req.username))
    user = cursor.fetchone()

    if not user or not verify_password(req.password, user["password"]):
        conn.close()
        _fallos.setdefault(clave, []).append(time.time())
        registrar_evento("acceso_fallido", clave, "", _ip(request))
        raise HTTPException(status_code=401, detail="DNI/Usuario o contraseña incorrectos.")
    if not user["activo"]:
        conn.close()
        registrar_evento("acceso_denegado", user["username"], "cuenta desactivada", _ip(request))
        raise HTTPException(status_code=403, detail="La cuenta está desactivada. Comuníquese con el administrador.")

    _fallos.pop(clave, None)
    cursor.execute("UPDATE usuarios SET ultimo_acceso = ? WHERE id = ?", (ahora(), user["id"]))
    conn.commit()
    conn.close()
    registrar_evento("acceso", user["username"], "", _ip(request))

    user_dict = dict(user)
    user_dict.pop("activo", None)

    if req.rol and req.rol.strip() and user_dict["rol"] != req.rol.strip():
        raise HTTPException(
            status_code=403,
            detail=f"El rol seleccionado '{req.rol}' no coincide con el perfil asignado ('{user_dict['rol']}')."
        )

    # Crear token
    token = create_access_token({
        "id": user_dict["id"],
        "username": user_dict["username"],
        "nombre": user_dict["nombre"],
        "rol": user_dict["rol"]
    })

    user_dict.pop("password", None)
    return {
        "success": True,
        "token": token,
        "session": user_dict
    }

@router.get("/me")
def get_current_user(payload: dict = Depends(sesion_requerida)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, dni, username, nombre, cargo, rol, avatar
        FROM usuarios WHERE id = ?
    """, (payload["id"],))
    user = cursor.fetchone()
    conn.close()

    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    return dict(user)
