"""Prueba de acceso y contraseñas. Usa una base temporal: no toca prorridre.db.

Uso, desde app/backend:  python -X utf8 prueba_seguridad.py
"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

carpeta = tempfile.mkdtemp(prefix="prorridre_prueba_")
os.environ["PRORRIDRE_DB"] = str(Path(carpeta) / "prueba.db")
os.environ["PRORRIDRE_SECRET"] = "clave-solo-para-la-prueba"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import main  # noqa: E402
from routes import auth_routes  # noqa: E402

resultados = []


def comprobar(nombre, condicion):
    resultados.append((nombre, bool(condicion)))
    print(("  correcto  " if condicion else "  FALLA     ") + nombre)


def cuenta(cliente, usuario, rol):
    r = cliente.post("/api/auth/register", json={
        "dni": f"9{abs(hash(usuario)) % 10**7:07d}", "username": usuario, "password": "clave-de-prueba-1",
        "nombre": usuario, "cargo": "Prueba", "rol": rol})
    return r.json()["token"]


def encabezado(token):
    return {"Authorization": f"Bearer {token}"}


with TestClient(main.app) as c:
    print("Sin sesión")
    for ruta in ("/api/kpi/pipeline", "/api/kpi/conversion", "/api/alertas", "/api/infraestructura/dispositivos",
                 "/api/infraestructura/servidor"):
        comprobar(f"GET {ruta} responde 401", c.get(ruta).status_code == 401)
    comprobar("POST /api/infraestructura/revisar-equipos responde 401", c.post("/api/infraestructura/revisar-equipos").status_code == 401)
    comprobar("GET /api/auth/me responde 401", c.get("/api/auth/me").status_code == 401)
    comprobar("un token armado a mano se rechaza", c.get("/api/kpi/pipeline", headers=encabezado("a.b.c")).status_code == 401)
    comprobar("el token en la URL ya no vale", c.get("/api/auth/me", params={"token": "x"}).status_code == 401)

    print("Contraseñas")
    token_ti = cuenta(c, "prueba_ti", "TI Admin")
    token_res = cuenta(c, "prueba_residente", "Residente de Obra")
    guardado = sqlite3.connect(os.environ["PRORRIDRE_DB"]).execute(
        "SELECT password FROM usuarios WHERE username='prueba_ti'").fetchone()[0]
    comprobar("la contraseña se guarda con PBKDF2, no en texto plano", guardado.startswith("pbkdf2_sha256$") and "clave-de-prueba-1" not in guardado)
    comprobar("verify_password acepta la correcta", auth.verify_password("clave-de-prueba-1", guardado))
    comprobar("verify_password rechaza otra", not auth.verify_password("otra", guardado))
    comprobar("el texto plano ya no se acepta como contraseña guardada", not auth.verify_password("x", "x"))
    mal = c.post("/api/auth/login", json={"username": "prueba_ti", "password": "incorrecta"})
    bien = c.post("/api/auth/login", json={"username": "prueba_ti", "password": "clave-de-prueba-1"})
    comprobar("ingreso con contraseña incorrecta: 401", mal.status_code == 401)
    comprobar("ingreso con contraseña correcta: 200 con token", bien.status_code == 200 and bien.json()["token"])
    comprobar("la respuesta de ingreso no devuelve la contraseña", "password" not in bien.json()["session"])

    print("Migración de cuentas antiguas")
    con = sqlite3.connect(os.environ["PRORRIDRE_DB"])
    con.execute("INSERT INTO usuarios (dni, username, password, nombre, cargo, rol) VALUES ('90000001','antiguo','texto-plano','Antiguo','Prueba','Directivo')")
    con.commit()
    con.close()
    main.init_db()
    migrada = sqlite3.connect(os.environ["PRORRIDRE_DB"]).execute("SELECT password FROM usuarios WHERE username='antiguo'").fetchone()[0]
    comprobar("init_db convierte la clave en texto plano a PBKDF2", migrada.startswith("pbkdf2_sha256$"))
    comprobar("la contraseña original sigue funcionando", c.post("/api/auth/login", json={"username": "antiguo", "password": "texto-plano"}).status_code == 200)
    comprobar("una base vacía no crea cuentas por defecto", sqlite3.connect(os.environ["PRORRIDRE_DB"]).execute(
        "SELECT count(*) FROM usuarios WHERE username='admin'").fetchone()[0] == 0)

    print("Con sesión")
    comprobar("indicadores con sesión: 200", c.get("/api/kpi/pipeline", headers=encabezado(token_res)).status_code == 200)
    comprobar("alertas con sesión: 200", c.get("/api/alertas", headers=encabezado(token_res)).status_code == 200)
    comprobar("/me con sesión: 200", c.get("/api/auth/me", headers=encabezado(token_res)).status_code == 200)
    comprobar("red con perfil de residente: 403", c.get("/api/infraestructura/dispositivos", headers=encabezado(token_res)).status_code == 403)
    comprobar("red con perfil TI Admin: 200", c.get("/api/infraestructura/dispositivos", headers=encabezado(token_ti)).status_code == 200)

    print("Registro")
    def registro(usuario, rol, clave="clave-de-prueba-1"):
        return c.post("/api/auth/register", json={"dni": f"8{abs(hash(usuario)) % 10**7:07d}", "username": usuario, "password": clave,
                                                  "nombre": usuario, "cargo": "Prueba", "rol": rol})
    comprobar("la primera cuenta de la instalación queda como TI Admin",
              sqlite3.connect(os.environ["PRORRIDRE_DB"]).execute("SELECT rol FROM usuarios WHERE username='prueba_ti'").fetchone()[0] == "TI Admin")
    comprobar("pedir el perfil TI Admin al registrarse: 403", registro("intruso_ti", "TI Admin").status_code == 403)
    comprobar("pedir el perfil Directivo al registrarse: 403", registro("intruso_dir", "Directivo").status_code == 403)
    comprobar("contraseña de menos de 8 caracteres: 400", registro("clave_corta", "Abastecimiento", "corta").status_code == 400)
    comprobar("perfil Abastecimiento sí se autoasigna", registro("abastecedor", "Abastecimiento").status_code == 200)

    print("Bloqueo por intentos fallidos")
    for _ in range(auth_routes.MAX_FALLOS):
        c.post("/api/auth/login", json={"username": "abastecedor", "password": "mala"})
    bloqueado = c.post("/api/auth/login", json={"username": "abastecedor", "password": "clave-de-prueba-1"})
    comprobar("tras 5 fallos, ni la contraseña correcta entra: 429", bloqueado.status_code == 429)
    comprobar("otro usuario no se ve afectado", c.post("/api/auth/login", json={"username": "prueba_ti", "password": "clave-de-prueba-1"}).status_code == 200)

    print("Administración")
    comprobar("residente no ve las cuentas: 403", c.get("/api/admin/usuarios", headers=encabezado(token_res)).status_code == 403)
    cuentas = c.get("/api/admin/usuarios", headers=encabezado(token_ti))
    comprobar("TI Admin lista las cuentas: 200", cuentas.status_code == 200 and len(cuentas.json()["usuarios"]) >= 3)
    ids = {u["username"]: u["id"] for u in cuentas.json()["usuarios"]}
    cambio = c.put(f"/api/admin/usuarios/{ids['prueba_residente']}", json={"rol": "Directivo"}, headers=encabezado(token_ti))
    comprobar("TI Admin asigna el perfil Directivo", cambio.status_code == 200)
    comprobar("el nuevo perfil rige de inmediato, sin volver a ingresar",
              c.get("/api/infraestructura/dispositivos", headers=encabezado(token_res)).status_code == 200)
    comprobar("no puede quitarse el perfil de administrador a sí mismo",
              c.put(f"/api/admin/usuarios/{ids['prueba_ti']}", json={"rol": "Directivo"}, headers=encabezado(token_ti)).status_code == 400)
    comprobar("no puede desactivar su propia cuenta",
              c.put(f"/api/admin/usuarios/{ids['prueba_ti']}", json={"activo": False}, headers=encabezado(token_ti)).status_code == 400)
    c.put(f"/api/admin/usuarios/{ids['prueba_residente']}", json={"activo": False}, headers=encabezado(token_ti))
    comprobar("una cuenta desactivada pierde la sesión de inmediato (401)", c.get("/api/kpi/pipeline", headers=encabezado(token_res)).status_code == 401)
    comprobar("una cuenta desactivada no puede ingresar (403)",
              c.post("/api/auth/login", json={"username": "prueba_residente", "password": "clave-de-prueba-1"}).status_code == 403)
    eventos = c.get("/api/admin/auditoria", headers=encabezado(token_ti)).json()["eventos"]
    acciones = {e["accion"] for e in eventos}
    comprobar("la bitácora registra ingresos, fallos, bloqueos y cambios",
              {"acceso", "acceso_fallido", "acceso_bloqueado", "perfil_cambiado", "cuenta_desactivada", "registro_rechazado"} <= acciones)
    estado = c.get("/api/admin/estado", headers=encabezado(token_ti))
    comprobar("estado del sistema: 200", estado.status_code == 200)
    comprobar("todos los controles de integridad del data mart son correctos",
              estado.json()["controles_correctos"] == len(estado.json()["controles"]) > 20)
    comprobar("el estado muestra las 5,703 filas del data mart (más la validación)", estado.json()["filas_total"] >= 5703)

    print("Vencimiento")
    vencido = auth.create_access_token({"id": 1, "rol": "Directivo"}, expires_in=-5)
    comprobar("un token vencido se rechaza", c.get("/api/kpi/pipeline", headers=encabezado(vencido)).status_code == 401)

fallas = [n for n, ok in resultados if not ok]
print(f"\n{len(resultados) - len(fallas)} de {len(resultados)} comprobaciones correctas")
sys.exit(1 if fallas else 0)
