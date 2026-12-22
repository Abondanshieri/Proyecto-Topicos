/* PRORRIDRE — Armazón: permisos, navegación y estado del servidor.
   Avisa a los módulos con los eventos de document "vista:cambio" {vista} y
   "subvista:cambio" {vista, subvista}. */

if (!Auth.protect()) throw new Error("Sin sesión");

const VISTAS = {
  ejecutiva: "Resumen",
  logistica: "Obras",
  infraestructura: "Red",
  alertas: "Alertas",
  reportes: "Informe",
  sistema: "Sistema"
};

let vistaActual = "";

function icono(nombre, clase = "ico") {
  return `<svg class="${clase}" aria-hidden="true"><use href="#i-${nombre}"/></svg>`;
}

/* Un módulo que falle no debe dejar sin funcionar al resto. */
function intentar(accion) {
  const informar = error => console.error(error);
  try {
    Promise.resolve(accion()).catch(informar);
  } catch (error) {
    informar(error);
  }
}

/* ══ Cuenta y permisos ══ */
function pintarCuenta() {
  const sesion = Auth.getSession();
  const nombre = sesion.nombre || sesion.username || "";
  const iniciales = nombre.split(" ").filter(Boolean).slice(0, 2).map(p => p[0]).join("").toUpperCase();
  document.getElementById("userName").textContent = nombre;
  document.getElementById("userRole").textContent = sesion.rol;
  document.getElementById("userIniciales").textContent = iniciales || "··";
  document.getElementById("userIniciales").setAttribute("aria-label", `Cuenta de ${nombre}`);
}

const primeraPermitida = () => Object.keys(VISTAS).find(v => Auth.hasAccess(v));

function aplicarPermisos() {
  document.querySelectorAll(".nav-principal a[data-view]").forEach(a => {
    a.closest("li").hidden = !Auth.hasAccess(a.dataset.view);
  });
  document.querySelector(".barra-app .marca").dataset.view = primeraPermitida() || "";
}

/* ══ Navegación ══ */
function mostrarVista(vista) {
  vistaActual = vista;
  document.querySelectorAll(".view-panel[id^='view-']").forEach(p => p.classList.toggle("active", p.id === `view-${vista}`));
  document.querySelectorAll(".nav-principal a[data-view]").forEach(a => {
    const activa = a.dataset.view === vista;
    a.classList.toggle("active", activa);
    if (activa) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  document.getElementById("pageTitle").textContent = VISTAS[vista];
  document.title = `${VISTAS[vista]} — PRORRIDRE`;
}

const subvistaDe = vista => document.querySelector(`#view-${vista} .view-tab.active[data-subtab]`)?.dataset.subtab || "";

function cargarVista(vista) {
  if (vista === "ejecutiva") intentar(() => KpiUI.cargarEjecutiva());
  if (vista === "logistica") intentar(() => subvistaDe(vista) === "compras" ? KpiUI.cargarCompras() : KpiUI.cargarObras?.());
  if (vista === "sistema") intentar(() => Sistema.cargar());
  if (vista === "infraestructura") {
    intentar(() => window.diagnosticarCableMiEquipo?.());
    intentar(() => window.Network3D?.verificarConexionCable?.());
  }
}

function avisarCambio(nombre, detalle) {
  document.dispatchEvent(new CustomEvent(nombre, { detail: detalle }));
}

function switchView(viewId) {
  if (!VISTAS[viewId] || !Auth.hasAccess(viewId)) return;
  document.querySelectorAll("dialog.cajon[open]").forEach(d => d.close());
  mostrarVista(viewId);
  history.replaceState(null, "", `#${viewId}`);
  window.scrollTo(0, 0);
  cargarVista(viewId);
  avisarCambio("vista:cambio", { vista: viewId });
}

function switchSubTab(btn, parentView) {
  if (!btn) return;
  const subtab = btn.dataset.subtab;
  btn.closest(".view-tabs")?.querySelectorAll(".view-tab").forEach(t => {
    t.classList.toggle("active", t === btn);
    if (t === btn) t.setAttribute("aria-current", "true");
    else t.removeAttribute("aria-current");
  });
  document.getElementById(`view-${parentView}`)?.querySelectorAll("[id^='subtab-']")
    .forEach(p => p.classList.toggle("active", p.id === `subtab-${subtab}`));
  if (parentView === "logistica") intentar(() => subtab === "compras" ? KpiUI.cargarCompras() : KpiUI.cargarObras?.());
  avisarCambio("subvista:cambio", { vista: parentView, subvista: subtab });
}

const vistaDeLaDireccion = () => {
  const vista = window.location.hash.slice(1);
  return VISTAS[vista] && Auth.hasAccess(vista) ? vista : "";
};

function prepararBarra() {
  const cuenta = document.getElementById("cuenta");
  document.querySelector(".barra-app").addEventListener("click", evento => {
    const enlace = evento.target.closest("a[data-view]");
    if (!enlace) return;
    evento.preventDefault();
    switchView(enlace.dataset.view);
  });
  document.addEventListener("click", evento => {
    if (cuenta.open && !cuenta.contains(evento.target)) cuenta.open = false;
  });
  cuenta.addEventListener("keydown", evento => {
    if (evento.key !== "Escape" || !cuenta.open) return;
    cuenta.open = false;
    cuenta.querySelector("summary").focus();
  });
  window.addEventListener("hashchange", () => {
    const vista = vistaDeLaDireccion();
    if (vista && vista !== vistaActual) switchView(vista);
  });
}

/* ══ Fecha de corte y servidor ══ */
async function pintarFechaCorte() {
  const { fecha_corte: corte } = await Api.kpi("filtros");
  if (!corte) return;
  const lugar = document.getElementById("statusDatos");
  lugar.textContent = `Datos al ${corte.split("-").reverse().join("/")}`;
  lugar.hidden = false;
}

let sinServidor = false;
async function vigilarServidor() {
  const estado = await Auth.verificar();
  if (estado === "invalida") return Auth.logout();
  const caido = estado !== "ok";
  document.getElementById("avisoSistema").hidden = !caido;
  // Al volver el servidor se recargan los datos de la vista abierta.
  if (sinServidor && !caido) {
    cargarVista(vistaActual);
    intentar(pintarFechaCorte);
  }
  sinServidor = caido;
}

/* ══ Arranque ══ */
pintarCuenta();
aplicarPermisos();
mostrarVista(vistaDeLaDireccion() || primeraPermitida());

document.addEventListener("DOMContentLoaded", () => {
  prepararBarra();
  intentar(() => KpiUI.iniciar());
  intentar(() => iniciarModulos());
  switchView(vistaActual);
  intentar(pintarFechaCorte);

  const reintentar = document.getElementById("reintentarServidor");
  reintentar.addEventListener("click", async () => {
    reintentar.disabled = true;
    await vigilarServidor();
    reintentar.disabled = false;
  });
  intentar(vigilarServidor);
  setInterval(() => { if (!document.hidden) intentar(vigilarServidor); }, 30000);
  window.addEventListener("offline", () => intentar(vigilarServidor));
});
