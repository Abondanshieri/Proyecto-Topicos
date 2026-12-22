import os
from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from auth import rol_requerido, sesion_requerida
from database import init_db
from routes.admin_routes import router as admin_router
from routes.auth_routes import router as auth_router
from routes.datos_routes import router as datos_router
from routes.alertas_routes import router as alertas_router
from routes.infra_routes import router as infra_router
from routes.inventory_routes import router as inventory_router, ensure_inventory_seed
from routes.kpi_routes import router as kpi_router

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

app = FastAPI(
    title="PRORRIDRE — Panel de gestión",
    description="Indicadores de contratación, obras e inventario de red de PRORRIDRE (GORE Puno)",
    version="3.1.0"
)

@app.on_event("startup")
def on_startup():
    init_db()
    ensure_inventory_seed()

# La página y la API salen del mismo origen: no se habilita CORS.
# Registro e ingreso son públicos; indicadores y alertas piden sesión; la red, perfil de TI o directivo.
con_sesion = [Depends(sesion_requerida)]
solo_red = [Depends(rol_requerido("Directivo", "TI Admin"))]
app.include_router(auth_router)
app.include_router(alertas_router, dependencies=con_sesion)
app.include_router(infra_router, dependencies=solo_red)
app.include_router(inventory_router, dependencies=solo_red)
app.include_router(kpi_router, dependencies=con_sesion)
app.include_router(datos_router, dependencies=[Depends(rol_requerido("Directivo", "TI Admin"))])
app.include_router(admin_router)  # cada ruta exige el perfil de Informática

# Montaje de archivos estáticos (CSS, JS, Assets)
css_dir = os.path.join(BASE_DIR, "css")
js_dir = os.path.join(BASE_DIR, "js")
assets_dir = os.path.join(BASE_DIR, "assets")

if os.path.exists(css_dir):
    app.mount("/css", StaticFiles(directory=css_dir), name="css")
if os.path.exists(js_dir):
    app.mount("/js", StaticFiles(directory=js_dir), name="js")
if os.path.exists(assets_dir):
    app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

# Servir Frontend Web
@app.get("/")
@app.get("/index.html", include_in_schema=False)
def serve_index():
    index_path = os.path.join(BASE_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "PRORRIDRE API activa"}

@app.get("/dashboard.html")
def serve_dashboard():
    dash_path = os.path.join(BASE_DIR, "dashboard.html")
    if os.path.exists(dash_path):
        return FileResponse(dash_path)
    return {"message": "Panel no encontrado"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
