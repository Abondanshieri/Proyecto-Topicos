"""Carga de datos nuevos desde la interfaz: recibe el archivo del portal y actualiza el data mart."""
import logging
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, UploadFile

from database import registrar_evento
from routes import kpi_routes

router = APIRouter(prefix="/api/datos", tags=["Datos"])
LIMITE = 300 * 1024 * 1024
_en_curso = threading.Lock()


def _resumen():
    fila = kpi_routes.consultar(
        "SELECT (SELECT count(*) FROM fact_oportunidad) AS solicitudes, (SELECT count(*) FROM fact_pedido) AS ordenes")[0]
    return {**fila, "fecha_corte": kpi_routes.fecha_corte().isoformat()}


@router.get("/estado")
def estado():
    return _resumen()


@router.post("/subir")
def subir(archivo: UploadFile, request: Request):
    sys.path.insert(0, str(kpi_routes.DATAMART_DIR.parent))
    from importar import ArchivoNoValido, incorporar

    if archivo.size and archivo.size > LIMITE:
        raise HTTPException(status_code=413, detail="El archivo supera los 300 MB.")
    if not _en_curso.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Ya se está procesando otro archivo.")
    try:
        antes = _resumen()
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "subido.bin"
            with open(ruta, "wb") as destino:
                shutil.copyfileobj(archivo.file, destino)
            try:
                resultado = incorporar(ruta)
            except ArchivoNoValido as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            except Exception as error:
                logging.exception("No se pudo incorporar el archivo")
                raise HTTPException(status_code=500, detail="No se pudo procesar. Sus datos no cambiaron.") from error
        kpi_routes.recargar()
        registrar_evento("datos_cargados", archivo.filename or "", f"{resultado['tipo']}: {resultado['registros']}",
                         request.client.host if request.client else "")
        return {**resultado, "antes": antes, "ahora": _resumen()}
    finally:
        _en_curso.release()
