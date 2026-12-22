/* PRORRIDRE — Sesión y permisos. Solo valen las sesiones que firma el servidor. */
const Auth = {
  SESSION_KEY: "prorridre_session",
  TOKEN_KEY: "prorridre_token",
  SIN_SERVIDOR: "Sin conexión con el servidor.",
  API: `${window.location.protocol.startsWith("http") ? window.location.origin : "http://127.0.0.1:8000"}/api/auth`,

  /* Secciones que ve cada rol. */
  PERMISOS: {
    "Directivo": ["ejecutiva", "logistica", "infraestructura", "alertas", "reportes"],
    "TI Admin": ["ejecutiva", "logistica", "infraestructura", "alertas", "reportes", "sistema"],
    "Residente de Obra": ["logistica", "alertas", "reportes"],
    "Abastecimiento": ["logistica", "alertas", "reportes"]
  },

  guardar(session, token) {
    localStorage.setItem(this.SESSION_KEY, JSON.stringify(session));
    localStorage.setItem(this.TOKEN_KEY, token);
  },

  borrar() {
    localStorage.removeItem(this.SESSION_KEY);
    localStorage.removeItem(this.TOKEN_KEY);
  },

  /* Sesión guardada con un token del servidor que no haya vencido. */
  getSession() {
    try {
      const sesion = JSON.parse(localStorage.getItem(this.SESSION_KEY));
      const partes = (localStorage.getItem(this.TOKEN_KEY) || "").split(".");
      if (!sesion?.rol || partes.length !== 3) return null;
      const { exp } = JSON.parse(atob(partes[1].replace(/-/g, "+").replace(/_/g, "/")));
      return exp * 1000 > Date.now() ? sesion : null;
    } catch {
      return null;
    }
  },

  isAuthenticated() {
    return this.getSession() !== null;
  },

  hasAccess(modulo) {
    const rol = this.getSession()?.rol;
    // Un rol desconocido recibe los permisos más limitados.
    return Boolean(rol) && (this.PERMISOS[rol] || this.PERMISOS["Abastecimiento"]).includes(modulo);
  },

  protect() {
    if (this.isAuthenticated()) return true;
    this.borrar();
    window.location.replace("index.html");
    return false;
  },

  logout() {
    this.borrar();
    window.location.replace("index.html");
  },

  async hayServidor() {
    try {
      return (await fetch(new URL("/", this.API), { cache: "no-store", signal: AbortSignal.timeout(3000) })).ok;
    } catch {
      return false;
    }
  },

  async enviar(ruta, cuerpo) {
    let respuesta;
    try {
      respuesta = await fetch(`${this.API}/${ruta}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cuerpo),
        signal: AbortSignal.timeout(8000)
      });
    } catch {
      return { success: false, sinServidor: true, message: this.SIN_SERVIDOR };
    }
    const datos = await respuesta.json().catch(() => null);
    if (!respuesta.ok || !datos?.token || !datos.session) {
      const detalle = typeof datos?.detail === "string" ? datos.detail : `Error ${respuesta.status} del servidor.`;
      return { success: false, status: respuesta.status, message: detalle };
    }
    this.guardar(datos.session, datos.token);
    return { success: true, session: datos.session, token: datos.token };
  },

  entrar(username, password) {
    return this.enviar("login", { username, password });
  },

  registrar(datos) {
    return this.enviar("register", datos);
  },

  /* Pregunta al servidor si la sesión sigue siendo válida y refresca el rol.
     Devuelve "ok", "invalida" o "sin-servidor". */
  async verificar() {
    const token = localStorage.getItem(this.TOKEN_KEY);
    if (!this.getSession()) return "invalida";
    try {
      const respuesta = await fetch(`${this.API}/me`, { cache: "no-store", headers: { Authorization: `Bearer ${token}` }, signal: AbortSignal.timeout(4000) });
      if (respuesta.status === 401 || respuesta.status === 404) return "invalida";
      if (!respuesta.ok) return "sin-servidor";
      this.guardar(await respuesta.json(), token);
      return "ok";
    } catch {
      return "sin-servidor";
    }
  }
};

/* Versiones anteriores guardaban cuentas creadas sin servidor en este navegador. */
localStorage.removeItem("prorridre_custom_users");
