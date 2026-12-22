/* PRORRIDRE — Conexión: medidas reales del equipo servidor y última comprobación del inventario.
   Sin enlace, la Red sigue disponible con el último inventario registrado. */

let medicionEnCurso = null;

/* La piden a la vez el armazón y el visor 3D: se comparte la misma medición. */
function diagnosticarCableMiEquipo() {
  medicionEnCurso ||= medirRed().finally(() => { medicionEnCurso = null; });
  return medicionEnCurso;
}

async function medirRed() {
  const boton = document.getElementById("btnDiagCable");
  if (boton) boton.disabled = true;
  try {
    const [conexion, servidor, revision] = await Promise.allSettled(
      [Api.getMiConexion(), Api.getServidor(), Api.getRevision()]);
    pintarConexion(conexion);
    pintarServidor(servidor);
    pintarComprobacion(revision);
    if (typeof InventoryUI !== "undefined" && InventoryUI.needsReload) InventoryUI.load();
    if (conexion.status === "fulfilled") await window.Network3D?.updateStatus(conexion.value);
  } finally {
    if (boton) boton.disabled = false;
  }
}

/* Señal de la barra de la Red: solo aparece cuando el servidor midió que no hay enlace. */
const textoSinConexion = fecha => fecha ? `Sin conexión · último registro ${fechaCorta(fecha)}` : "Sin conexión";

function pintarNodo(id, { estado = "", valor = "", detalle = "", oculto = false }) {
  const nodo = document.getElementById(id);
  if (!nodo) return;
  nodo.hidden = oculto;
  nodo.dataset.estado = estado;
  nodo.querySelector("b").textContent = valor;
  nodo.querySelector("small").textContent = detalle;
}

function pintarDatos(id, filas) {
  document.getElementById(id).innerHTML = filas
    .filter(([, valor]) => valor !== null && valor !== undefined && valor !== "")
    .map(([nombre, valor]) => `<div><dt>${nombre}</dt><dd>${esc(valor)}</dd></div>`).join("");
}

function pintarConexion(resultado) {
  const titular = document.getElementById("conTitular");
  const aviso = document.getElementById("redEnlace");
  if (!titular) return;

  if (resultado.status === "rejected") {
    titular.textContent = "No se pudo medir";
    aviso.textContent = "";
    ["conEquipo", "conPuerta", "conInternet"].forEach(id => pintarNodo(id, { oculto: true }));
    pintarDatos("conDatos", [["Motivo", resultado.reason.message]]);
    return;
  }

  const d = resultado.value;
  const medio = { wifi: "Wi-Fi", cable: "Cable" }[d.tipo_conexion] || "";
  aviso.textContent = d.conectado ? "" : textoSinConexion(d.ultimo_registro);
  if (!d.conectado) titular.textContent = "Sin conexión";
  else if (!d.internet_online) titular.textContent = "Sin salida a Internet";
  else {
    const enlace = medio || d.interfaz_nombre || "Red local";
    titular.textContent = d.velocidad_mbps ? `${enlace} a ${d.velocidad_mbps} Mbps` : enlace;
  }

  pintarNodo("conEquipo", { estado: d.conectado ? "ok" : "falla", valor: d.equipo, detalle: d.ip_local || "" });
  pintarNodo("conPuerta", {
    oculto: !d.gateway_lan,
    estado: d.gateway_responde ? "ok" : d.internet_online ? "" : "falla",
    valor: d.gateway_lan || "",
    detalle: !d.gateway_responde ? "no responde al ping"
      : d.ping_gateway_ms === null ? "responde" : `${d.ping_gateway_menor ? "<" : ""}${d.ping_gateway_ms} ms`
  });
  pintarNodo("conInternet", {
    estado: d.internet_online ? "ok" : "falla",
    valor: d.internet_online ? `${d.internet_ms} ms` : "Sin respuesta",
    detalle: d.internet_destino || ""
  });
  pintarDatos("conDatos", [
    ["Interfaz", d.interfaz_nombre],
    ["Medio", medio],
    ["Velocidad del enlace", d.velocidad_mbps ? `${d.velocidad_mbps} Mbps` : null],
    ["IP", d.ip_local],
    ["MAC", d.mac_address],
    ["Medido", fechaCorta(d.medido_al)]
  ]);
}

function pintarServidor(resultado) {
  const cuerpo = document.getElementById("conMedidores");
  if (!cuerpo) return;
  const desde = document.getElementById("conServidorDesde");
  if (resultado.status === "rejected") {
    desde.textContent = "";
    cuerpo.innerHTML = `<p class="vacio">${esc(resultado.reason.message)}</p>`;
    return;
  }
  const s = resultado.value;
  const medidor = (nombre, porcentaje, detalle) => `<div class="medidor${porcentaje >= 90 ? " alto" : ""}">
    <span>${nombre}</span><strong class="num">${Math.round(porcentaje)}%</strong>
    <div class="medidor-barra" aria-hidden="true"><i style="width:${Math.min(100, porcentaje)}%"></i></div>
    <small>${esc(detalle)}</small></div>`;
  document.getElementById("conServidorNombre").textContent = s.equipo;
  desde.textContent = `Encendido desde ${fechaCorta(s.encendido_desde)}`;
  cuerpo.innerHTML =
    medidor("Procesador", s.cpu_pct, `${s.nucleos} núcleos`) +
    medidor("Memoria", s.ram_pct, `${s.ram_libre_gb} GB libres de ${s.ram_total_gb}`) +
    medidor(`Disco ${s.disco_unidad}`, s.disco_pct, `${s.disco_libre_gb} GB libres de ${s.disco_total_gb}`);
}

function pintarComprobacion(resultado) {
  const cuerpo = document.getElementById("conComprobacion");
  if (!cuerpo) return;
  if (resultado.status === "rejected") {
    cuerpo.innerHTML = `<p class="vacio">${esc(resultado.reason.message)}</p>`;
    return;
  }
  const r = resultado.value;
  if (!r.fecha) {
    cuerpo.innerHTML = `<p class="nota">Sin comprobación todavía.</p><button type="button" class="btn btn-sm btn-ghost" data-respuesta="">Ver inventario</button>`;
    return;
  }
  cuerpo.innerHTML = `<p class="con-cifra"><strong class="num">${r.responden}</strong> de ${r.total} responden</p>
    <div class="medidor-barra" aria-hidden="true"><i style="width:${r.total ? r.responden / r.total * 100 : 0}%"></i></div>
    <p class="nota">Comprobado ${esc(fechaCorta(r.fecha))}</p>
    <button type="button" class="btn btn-sm btn-ghost" data-respuesta="${r.sin_respuesta ? "sin_respuesta" : ""}">${r.sin_respuesta ? `Ver ${r.sin_respuesta} sin respuesta` : "Ver inventario"}</button>`;
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("conComprobacion")?.addEventListener("click", evento => {
    const boton = evento.target.closest("[data-respuesta]");
    if (boton) InventoryUI.showByResponse(boton.dataset.respuesta);
  });
  document.querySelector('#view-infraestructura [data-subtab="redestado"]')
    ?.addEventListener("click", () => diagnosticarCableMiEquipo());
  document.addEventListener("revision:lista", () => diagnosticarCableMiEquipo());
  ["online", "offline"].forEach(tipo => window.addEventListener(tipo, () => diagnosticarCableMiEquipo()));
});
