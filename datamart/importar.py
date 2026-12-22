"""Incorpora al data mart un archivo descargado de los portales del Estado y vuelve a ejecutar el ETL.

- ZIP «CSV» de un mes, de Contrataciones Abiertas (procesos de selección).
- XLSX de órdenes de compra y servicio de un mes, de CONOSCE.
Si algo falla, los datos quedan como estaban.
"""
import csv
import datetime as dt
import io
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

csv.field_size_limit(10**8)
DATAMART = Path(__file__).resolve().parent
ENT = DATAMART.parent / "datos_reales"
ORDENES = ENT / "oece_ordenes_compra_servicio_2018_2026.csv"
ID_ENTIDAD, RUC = "PE-CONSUCODE-10564", "20199860551"
MESES = "ENERO FEBRERO MARZO ABRIL MAYO JUNIO JULIO AGOSTO SEPTIEMBRE OCTUBRE NOVIEMBRE DICIEMBRE".split()
# archivo del ZIP -> (tabla, columna del padre que se conserva, prefijo que se recorta)
PIEZAS = {
    "com_ten_items.csv": ("tender_items", None, "tender/items/0/"),
    "com_awards.csv": ("awards", None, "awards/0/"),
    "com_awa_items.csv": ("awards_items", "awards", "awards/0/items/0/"),
    "com_awa_suppliers.csv": ("awards_suppliers", "awards", "awards/0/suppliers/0/"),
    "com_contracts.csv": ("contracts", None, "contracts/0/"),
    "com_con_items.csv": ("contracts_items", "contracts", "contracts/0/items/0/"),
}


class ArchivoNoValido(ValueError):
    pass


def _leer(ruta):
    if not ruta.exists():
        return [], []
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        return list(r), list(r.fieldnames or [])


def _guardar(ruta, filas, columnas):
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, columnas, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def _unir(columnas, nuevas):
    return columnas + [c for c in dict.fromkeys(k for f in nuevas for k in f) if c not in columnas]


def _procesos_del_zip(z):
    def filas(nombre):
        with z.open(nombre) as b:
            yield from csv.DictReader(io.TextIOWrapper(b, encoding="utf-8-sig", newline=""))

    raiz = "compiledRelease/"
    principales = []
    for x in filas("records.csv"):
        if x.get(raiz + "buyer/id") != ID_ENTIDAD:
            continue
        fila = {k[len(raiz):].replace("/", "_"): v for k, v in x.items() if k.startswith(raiz)}
        principales.append(fila)
    ids = {f["id"] for f in principales}
    tablas = {"main": principales}
    for archivo, (tabla, padre, prefijo) in PIEZAS.items():
        salida = []
        if archivo in z.namelist():
            for x in filas(archivo):
                if x.get(raiz + "id") not in ids:
                    continue
                fila = {k[len(raiz + prefijo):].replace("/", "_"): v for k, v in x.items() if k.startswith(raiz + prefijo)}
                fila["main_id"] = x[raiz + "id"]
                if padre:
                    fila[padre + "_id"] = x[f"{raiz}{padre}/0/id"]
                if fila.get("id") or tabla == "awards_suppliers":
                    salida.append(fila)
        tablas[tabla] = salida
    return tablas


def _incorporar_procesos(ruta):
    with zipfile.ZipFile(ruta) as z:
        nuevas = _procesos_del_zip(z)
    if not nuevas["main"]:
        return {"tipo": "procesos", "registros": 0}
    carpeta = ENT / "seace_procesos"
    ocids = {f["ocid"] for f in nuevas["main"]}
    anio = max(f["tender_datePublished"][:4] for f in nuevas["main"])
    # La versión nueva de un proceso reemplaza a la anterior en cualquier año
    for principal in sorted(carpeta.glob("*_main.csv")):
        filas, columnas = _leer(principal)
        viejos = {f["id"] for f in filas if f.get("ocid") in ocids}
        if not viejos:
            continue
        a = principal.name.split("_")[0]
        _guardar(principal, [f for f in filas if f["id"] not in viejos], columnas)
        for tabla, _, _ in PIEZAS.values():
            hijos, cols = _leer(carpeta / f"{a}_{tabla}.csv")
            _guardar(carpeta / f"{a}_{tabla}.csv", [f for f in hijos if f.get("main_id") not in viejos], cols)
    for tabla, filas_nuevas in nuevas.items():
        destino = carpeta / f"{anio}_{tabla}.csv"
        filas, columnas = _leer(destino)
        _guardar(destino, filas + filas_nuevas, _unir(columnas, filas_nuevas))
    return {"tipo": "procesos", "registros": len(nuevas["main"])}


def _incorporar_ordenes(ruta):
    import openpyxl

    libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    nuevas, meses, cabecera = [], Counter(), None
    try:
        for hoja in libro.worksheets:
            hoja.reset_dimensions()
            cabecera = None
            for fila in hoja.iter_rows(values_only=True):
                v = ["" if c is None else c.strftime("%Y-%m-%d %H:%M:%S") if isinstance(c, dt.datetime) else str(c).strip()
                     for c in fila]
                if cabecera is None:
                    if "RUC_ENTIDAD" in (x.upper() for x in v):
                        cabecera = [x.upper() for x in v]
                    continue
                r = dict(zip(cabecera, v))
                meses[r.get("FECHA_DE_EMISION", "")[:7]] += 1
                if r.get("RUC_ENTIDAD", "").split(".")[0] == RUC:
                    nuevas.append(r)
    finally:
        libro.close()
    if not meses:
        raise ArchivoNoValido("El Excel no es un reporte de órdenes de compra y servicio.")
    anio, mes = meses.most_common(1)[0][0].split("-")
    nombre = f"oc_{anio}_{MESES[int(mes) - 1]}.xlsx"
    periodo = f"{MESES[int(mes) - 1].capitalize()} {anio}"
    if not nuevas:
        return {"tipo": "órdenes", "registros": 0, "periodo": periodo}
    filas, columnas = _leer(ORDENES)
    # Un archivo mensual trae órdenes de otros meses: se actualiza orden por orden, nunca por mes
    clave = lambda r: (r.get("TIPOORDEN", "").strip(), r.get("ORDEN", "").strip(), r.get("NRO_DE_ORDEN", "").split(".")[0])
    ya = {clave(f): f["_archivo"] for f in filas}
    agregadas = sum(clave(r) not in ya for r in nuevas)
    claves = {clave(r) for r in nuevas}
    nuevas = [{"_archivo": ya.get(clave(r), nombre), **r} for r in nuevas]
    _guardar(ORDENES, [f for f in filas if clave(f) not in claves] + nuevas, _unir(columnas or ["_archivo"], nuevas))
    return {"tipo": "órdenes", "registros": len(nuevas), "nuevas": agregadas, "periodo": periodo}


def _tipo(ruta):
    if not zipfile.is_zipfile(ruta):
        raise ArchivoNoValido("Suba el ZIP «CSV» de procesos o el Excel de órdenes, tal como se descargan.")
    with zipfile.ZipFile(ruta) as z:
        nombres = set(z.namelist())
        if sum(i.file_size for i in z.infolist()) > 2 * 1024**3:
            raise ArchivoNoValido("El archivo es demasiado grande.")
    if "records.csv" in nombres:
        return _incorporar_procesos
    if "xl/workbook.xml" in nombres:
        return _incorporar_ordenes
    raise ArchivoNoValido("Ese archivo no es de Contrataciones Abiertas ni de CONOSCE.")


def incorporar(ruta):
    """Devuelve {tipo, registros}. Con registros == 0 no cambia nada."""
    funcion = _tipo(Path(ruta))
    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "datos_reales"
        shutil.copytree(ENT, copia)
        salida = Path(tmp) / "salida"
        shutil.copytree(DATAMART / "salida", salida)
        try:
            resultado = funcion(Path(ruta))
            if resultado["registros"]:
                subprocess.run([sys.executable, "-X", "utf8", str(DATAMART / "etl.py")], check=True,
                               capture_output=True, timeout=600)
        except Exception:
            shutil.copytree(copia, ENT, dirs_exist_ok=True)
            shutil.copytree(salida, DATAMART / "salida", dirs_exist_ok=True)
            raise
    return resultado


if __name__ == "__main__":
    for archivo in sys.argv[1:]:
        print(Path(archivo).name, incorporar(archivo))
