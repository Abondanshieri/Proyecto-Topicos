import os
import sqlite3

from auth import es_hash, hash_password

DB_PATH = os.environ.get("PRORRIDRE_DB") or os.path.join(os.path.dirname(__file__), "prorridre.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Crea lo que falte. Nunca borra tablas ni filas de una base existente.

    Única modificación de datos: las contraseñas guardadas en texto plano por versiones
    anteriores se convierten a PBKDF2 (la contraseña no cambia).
    """
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        dni TEXT UNIQUE NOT NULL,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        nombre TEXT NOT NULL,
        cargo TEXT NOT NULL,
        rol TEXT NOT NULL,
        avatar TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS dispositivos_red (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ip TEXT NOT NULL COLLATE NOCASE UNIQUE,
        subred TEXT NOT NULL,
        nombre TEXT NOT NULL DEFAULT '',
        mac TEXT NOT NULL DEFAULT '',
        fabricante TEXT NOT NULL DEFAULT '',
        tipo TEXT NOT NULL,
        tipo_fijado INTEGER NOT NULL DEFAULT 0,
        oficina TEXT NOT NULL DEFAULT '',
        piso INTEGER NOT NULL DEFAULT 0,
        estado_validacion TEXT NOT NULL DEFAULT 'pendiente',
        observacion TEXT NOT NULL DEFAULT '',
        institucion TEXT NOT NULL DEFAULT 'PRORRIDRE',
        asignacion_original TEXT NOT NULL DEFAULT '',
        actualizado_al TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        usuario TEXT NOT NULL DEFAULT '',
        estado_red TEXT NOT NULL DEFAULT 'desconocido',
        ultima_vista TEXT,
        fuente_origen TEXT NOT NULL DEFAULT 'Inventario institucional',
        confirmado_piso INTEGER NOT NULL DEFAULT 0
    )
    """)

    cursor.execute("PRAGMA table_info(dispositivos_red)")
    existing_columns = {row[1] for row in cursor.fetchall()}
    migrations = {
        "usuario": "ALTER TABLE dispositivos_red ADD COLUMN usuario TEXT NOT NULL DEFAULT ''",
        "estado_red": "ALTER TABLE dispositivos_red ADD COLUMN estado_red TEXT NOT NULL DEFAULT 'desconocido'",
        "ultima_vista": "ALTER TABLE dispositivos_red ADD COLUMN ultima_vista TEXT",
        "fuente_origen": "ALTER TABLE dispositivos_red ADD COLUMN fuente_origen TEXT NOT NULL DEFAULT 'Inventario institucional'",
        "confirmado_piso": "ALTER TABLE dispositivos_red ADD COLUMN confirmado_piso INTEGER NOT NULL DEFAULT 0",
    }
    for column, statement in migrations.items():
        if column not in existing_columns:
            cursor.execute(statement)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS historial_dispositivos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        dispositivo_id INTEGER NOT NULL,
        accion TEXT NOT NULL,
        valores_anteriores TEXT NOT NULL,
        valores_nuevos TEXT NOT NULL,
        creado_al TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS revisiones_red (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha TEXT NOT NULL,
        ip_servidor TEXT NOT NULL,
        revisados INTEGER NOT NULL,
        responden INTEGER NOT NULL
    )
    """)

    cursor.execute("PRAGMA table_info(usuarios)")
    columnas_usuarios = {fila[1] for fila in cursor.fetchall()}
    if "activo" not in columnas_usuarios:
        cursor.execute("ALTER TABLE usuarios ADD COLUMN activo INTEGER NOT NULL DEFAULT 1")
    if "creado_al" not in columnas_usuarios:
        cursor.execute("ALTER TABLE usuarios ADD COLUMN creado_al TEXT")
    if "ultimo_acceso" not in columnas_usuarios:
        cursor.execute("ALTER TABLE usuarios ADD COLUMN ultimo_acceso TEXT")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS auditoria (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha TEXT NOT NULL,
        usuario TEXT NOT NULL DEFAULT '',
        accion TEXT NOT NULL,
        detalle TEXT NOT NULL DEFAULT '',
        ip TEXT NOT NULL DEFAULT ''
    )
    """)

    for id_usuario, clave in cursor.execute("SELECT id, password FROM usuarios").fetchall():
        if not es_hash(clave):
            cursor.execute("UPDATE usuarios SET password = ? WHERE id = ?", (hash_password(clave), id_usuario))

    conn.commit()
    conn.close()


def ahora():
    """Fecha y hora local, a segundos, para la bitácora."""
    import datetime
    return datetime.datetime.now().isoformat(sep=" ", timespec="seconds")


def registrar_evento(accion, usuario="", detalle="", ip=""):
    """Anota un hecho de seguridad o administración. Un fallo al anotar no debe frenar la operación."""
    try:
        conn = get_db()
        conn.execute("INSERT INTO auditoria (fecha, usuario, accion, detalle, ip) VALUES (?, ?, ?, ?, ?)",
                     (ahora(), usuario, accion, detalle, ip))
        conn.commit()
        conn.close()
    except sqlite3.Error:
        pass
