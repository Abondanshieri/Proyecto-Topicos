/* PRORRIDRE — Cliente de la API local. Sin datos de respaldo: si el servidor no responde, lanza error. */

// Mismo origen que la página, para que funcione desde cualquier equipo de la LAN.
const API_ORIGIN = window.location.protocol.startsWith("http") ? window.location.origin : "http://127.0.0.1:8000";
const API_BASE = `${API_ORIGIN}/api`;
const SIN_SERVIDOR = "No se pudo conectar con el servidor. Inicie el sistema con INICIAR_SISTEMA_PRORRIDRE.bat.";

const Api = {
  /** Petición JSON. El error lleva `status` y, si la IP está repetida, `equipo`. */
  async pedir(ruta, { metodo = "GET", cuerpo } = {}) {
    let respuesta;
    try {
      respuesta = await fetch(`${API_BASE}${ruta}`, {
        method: metodo,
        cache: "no-store",
        headers: {
          Authorization: `Bearer ${localStorage.getItem("prorridre_token") || ""}`,
          ...(cuerpo ? { "Content-Type": "application/json" } : {})
        },
        body: cuerpo ? JSON.stringify(cuerpo) : undefined
      });
    } catch {
      throw new Error(SIN_SERVIDOR);
    }
    const datos = await respuesta.json().catch(() => null);
    if (respuesta.ok && datos !== null) return datos;
    if (respuesta.status === 401 && typeof Auth !== "undefined") Auth.logout();
    const detalle = datos?.detail;
    const error = new Error(typeof detalle === "string" ? detalle : detalle?.message || `Error ${respuesta.status} del servidor.`);
    error.status = respuesta.status;
    error.equipo = detalle?.equipo || null;
    throw error;
  },

  /** KPIs, obras y órdenes del data mart. */
  kpi(recurso, filtros = {}) {
    const params = new URLSearchParams(
      Object.entries(filtros).filter(([, valor]) => valor !== "" && valor !== null && valor !== undefined)
    );
    return this.pedir(`/kpi/${recurso}${params.toString() ? `?${params}` : ""}`);
  },

  admin(ruta, opciones) { return this.pedir(`/admin${ruta}`, opciones); },

  getAlertas() { return this.pedir("/alertas"); },
  getMiConexion() { return this.pedir("/infraestructura/mi-conexion"); },
  getServidor() { return this.pedir("/infraestructura/servidor"); },
  getRevision() { return this.pedir("/infraestructura/revision"); },
  revisarEquipos() { return this.pedir("/infraestructura/revisar-equipos", { metodo: "POST" }); },

  inventario(ruta, opciones) {
    return this.pedir(`/infraestructura/dispositivos${ruta}`, opciones);
  },
  getNetworkInventory() { return this.inventario(""); },
  createNetworkDevice(device) { return this.inventario("", { metodo: "POST", cuerpo: device }); },
  updateNetworkDevice(id, changes) { return this.inventario(`/${encodeURIComponent(id)}`, { metodo: "PUT", cuerpo: changes }); },
  deleteNetworkDevice(id) { return this.inventario(`/${encodeURIComponent(id)}`, { metodo: "DELETE" }); },
  getNetworkDeviceHistory(id) { return this.inventario(`/${encodeURIComponent(id)}/historial`); },
  undoNetworkDeviceChange(id) { return this.inventario(`/${encodeURIComponent(id)}/deshacer`, { metodo: "POST" }); }
};
