/* PRORRIDRE — Alertas e informe. Solo cifras calculadas por el servidor.
   app.js llama a iniciarModulos(). */

const alertas = { datos: null, elegida: "", pendiente: null };

/* Los nombres del Estado llegan en mayúsculas; se leen mejor como oración. */
const enOracion = texto => {
  const t = String(texto ?? "");
  return t === t.toLocaleUpperCase("es") ? t.charAt(0) + t.slice(1).toLocaleLowerCase("es") : t;
};

const cifraDe = alerta => alerta.cifra === null ? "" : `${alerta.cifra} ${alerta.unidad}`;

/* ══════════════════════════════════════
   ALERTAS: lista y detalle
   ══════════════════════════════════════ */
function exportarAlertas() {
  const lista = alertas.datos?.alertas || [];
  UI.descargarCSV(`alertas_prorridre_${new Date().toISOString().slice(0, 10)}.csv`, [
    { titulo: "Nivel", valor: "nivel" }, { titulo: "Alerta", valor: "titulo" }, { titulo: "Cifra", valor: "cifra" },
    { titulo: "Unidad", valor: "unidad" }, { titulo: "Fuente", valor: "fuente" }, { titulo: "Criterio", valor: "criterio" },
    { titulo: "Elementos", valor: a => (a.elementos || []).length }
  ], lista);
}

function cargarAlertas() {
  alertas.pendiente ||= leerAlertas().finally(() => { alertas.pendiente = null; });
  return alertas.pendiente;
}

async function leerAlertas() {
  const estado = document.getElementById("alertasCalculo");
  const boton = document.getElementById("alertasActualizar");
  if (!estado) return;
  boton.disabled = true;
  try {
    const datos = await Api.getAlertas();
    alertas.datos = datos;
    document.getElementById("badge-alertas").textContent = datos.total || "";
    estado.textContent = `Al ${fechaCorta(datos.calculado_al)}` +
      (datos.no_disponibles.length ? `. Sin datos de: ${datos.no_disponibles.join(", ")}` : "");
    if (!datos.alertas.some(a => a.id === alertas.elegida)) alertas.elegida = datos.alertas[0]?.id || "";
    pintarListaAlertas();
    pintarDetalleAlerta();
  } catch (error) {
    estado.textContent = alertas.datos ? `Sin actualizar. ${error.message}` : error.message;
  } finally {
    boton.disabled = false;
  }
}

function pintarListaAlertas() {
  const lista = alertas.datos.alertas;
  document.getElementById("alertFullList").innerHTML = lista.length
    ? lista.map(a => `<li><button type="button" class="al-item es-${esc(a.nivel)}" data-alerta="${esc(a.id)}" aria-current="${a.id === alertas.elegida}">
        <strong class="al-cifra num">${a.cifra === null ? icono("alerta") : esc(a.cifra)}</strong>
        <span class="al-titulo">${esc(a.titulo)}</span>
        <small>${a.nivel === "alta" ? "Prioridad alta" : "Prioridad media"}, ${esc(fechaCorta(a.fecha))}</small>
      </button></li>`).join("")
    : '<li class="vacio">Sin alertas.</li>';
}

function pintarDetalleAlerta() {
  const panel = document.getElementById("alertaDetalle");
  const alerta = alertas.datos.alertas.find(a => a.id === alertas.elegida);
  if (!alerta) {
    panel.innerHTML = "";
    return;
  }
  const accede = Auth.hasAccess(alerta.destino.vista);
  const { columnas } = alerta;
  const filas = alerta.elementos.map((e, indice) => {
    const nombre = `<span class="recorte" title="${esc(e.nombre)}">${esc(enOracion(e.nombre))}</span><small>${esc([e.referencia, enOracion(e.detalle)].filter(Boolean).join(", "))}</small>`;
    const monto = !columnas?.monto ? "" : `<td class="derecha num" data-etiqueta="${esc(columnas.monto)}"><div>${e.monto === null ? "Sin monto" : formatSoles(e.monto)}${e.estimado ? ' <span class="estimado">estimado</span>' : ""}</div></td>`;
    return `<tr><td data-etiqueta="Nombre"><div>${accede ? `<button type="button" class="al-elemento" data-elemento="${indice}">${nombre}</button>` : nombre}</div></td>
      <td class="num" data-etiqueta="${esc(columnas?.valor || "")}"><div>${esc(e.valor)}</div></td>${monto}</tr>`;
  }).join("");

  panel.innerHTML = `<div class="panel-cabeza">
      <h2>${esc(alerta.titulo)}</h2><span class="nota">${esc(cifraDe(alerta))}</span>
      ${accede ? `<button type="button" class="btn btn-sm btn-secondary al-final" data-destino>${esc(alerta.destino.etiqueta)}</button>` : ""}
    </div>
    <div class="panel-cuerpo sin-relleno">${columnas
      ? `<table class="data-table apilable al-tabla"><thead><tr><th>Nombre</th><th>${esc(columnas.valor)}</th>${columnas.monto ? `<th class="derecha">${esc(columnas.monto)}</th>` : ""}</tr></thead><tbody>${filas}</tbody></table>`
      : `<p class="vacio">${esc(alerta.criterio)}</p>`}</div>
    <div class="panel-pie"><details class="mas"><summary>Ver detalle</summary><p class="nota">${esc(alerta.criterio)} Fuente: ${esc(alerta.fuente)}, ${esc(fechaCorta(alerta.fecha))}.</p></details></div>`;
}

/* Lleva a la vista donde se atiende; con un elemento, abre justo ese. */
function irAlDestino(alerta, elemento) {
  const { vista, subtab } = alerta.destino;
  if (!Auth.hasAccess(vista)) return;
  if (elemento && vista === "ejecutiva") return KpiUI.verSolicitud(elemento.clave);
  if (elemento && vista === "logistica") return KpiUI.verObra(elemento.clave);
  switchView(vista);
  if (alerta.id === "equipos-sin-respuesta") {
    InventoryUI.showByResponse("sin_respuesta");
    const equipo = elemento && InventoryUI.devices.find(d => d.id === elemento.clave);
    if (equipo) InventoryUI.openCard(equipo);
    return;
  }
  const pestana = subtab && document.querySelector(`#view-${vista} [data-subtab="${subtab}"]`);
  if (pestana) switchSubTab(pestana, vista);
}

function prepararAlertas() {
  const lista = document.getElementById("alertFullList");
  const detalle = document.getElementById("alertaDetalle");
  lista?.addEventListener("click", evento => {
    const boton = evento.target.closest("[data-alerta]");
    if (!boton) return;
    alertas.elegida = boton.dataset.alerta;
    lista.querySelectorAll("[data-alerta]").forEach(b => b.setAttribute("aria-current", String(b === boton)));
    pintarDetalleAlerta();
    if (window.matchMedia("(max-width: 899px)").matches) {
      detalle.scrollIntoView({ behavior: UI.reducido() ? "auto" : "smooth", block: "start" });
      detalle.focus({ preventScroll: true });
    }
  });
  detalle?.addEventListener("click", evento => {
    const alerta = alertas.datos?.alertas.find(a => a.id === alertas.elegida);
    if (!alerta) return;
    const fila = evento.target.closest("[data-elemento]");
    if (fila) irAlDestino(alerta, alerta.elementos[Number(fila.dataset.elemento)]);
    else if (evento.target.closest("[data-destino]")) irAlDestino(alerta);
  });
}

/* ══════════════════════════════════════
   INFORME: una hoja
   ══════════════════════════════════════ */
let textoInforme = "";
let informeEnCurso = false;

function avisoInforme(texto) {
  document.getElementById("informeEstado").textContent = texto;
}

/* Reúne las cifras una sola vez; de aquí salen la hoja y el texto que se copia. */
function armarInforme({ filtros, pipeline, conversion, ciclo, pedidos, obras }, avisos) {
  const { decimal, entero, porcentaje, fecha } = KpiUI;
  const resumen = obras.resumen;
  // El nombre de la clave es heredado: cuenta las solicitudes con monto estimado.
  const estimadas = pipeline.items_monto_estimado;
  const sinMonto = pipeline.items_sin_monto;
  return {
    fechas: `Emitido el ${new Date().toLocaleDateString("es-PE")}. Datos al ${fecha(filtros.fecha_corte)}; órdenes hasta el ${fecha(filtros.ordenes_hasta)}.`,
    cifras: [
      { nombre: "Pipeline ponderado", valor: formatSoles(pipeline.ponderado), detalle: `${entero(pipeline.items)} solicitudes en curso`, estimado: estimadas > 0 },
      { nombre: "Tasa de conversión", valor: porcentaje(conversion.tasa), detalle: `${entero(conversion.aprobadas)} aprobadas de ${entero(conversion.cerradas)} cerradas` },
      { nombre: "Tiempo de ciclo de aprobación", valor: `${decimal(ciclo.promedio)} días`, detalle: `Mediana ${decimal(ciclo.mediana)} días` }
    ],
    datos: [
      ["Monto de las solicitudes en curso", formatSoles(pipeline.base)],
      ["Solicitudes detenidas", `${entero(ciclo.abiertas.estancadas)} de ${entero(ciclo.abiertas.total)} abiertas`],
      ["Órdenes publicadas", `${entero(pedidos.ordenes)}, ${formatSoles(pedidos.monto_vigente)} vigentes`],
      ["Órdenes anuladas", entero(pedidos.anuladas)],
      ["PIM 2026 de las obras", formatSoles(resumen.pim)],
      ["Devengado", `${formatSoles(resumen.devengado)} (${porcentaje(resumen.ejecucion_pim)})`],
      ["Avance físico promedio", `${porcentaje(resumen.avance_fisico_promedio)} en ${entero(resumen.con_avance_fisico)} de ${entero(resumen.total)} obras`]
    ],
    obras: obras.obras.filter(o => o.pim).map(o => ({
      nombre: enOracion(o.nombre),
      provincia: o.provincia_etiqueta,
      ejecucion: porcentaje(o.ejecucion_pim),
      avance: o.avance_fisico === null ? "Sin dato" : porcentaje(o.avance_fisico)
    })),
    alertas: avisos
      ? avisos.alertas.map(a => [a.titulo, cifraDe(a), fechaCorta(a.fecha)])
      : null,
    nota: `${estimadas > 0 ? `Monto estimado en ${entero(estimadas)} de ${entero(pipeline.items)} solicitudes en curso. ` : ""}${sinMonto > 0 ? `Sin monto, no suman: ${entero(sinMonto)}. ` : ""}Fuentes: OECE/SEACE y MEF.`
  };
}

function informeComoTexto(informe) {
  return [
    "INFORME PRORRIDRE — Gobierno Regional de Puno",
    informe.fechas,
    "",
    ...informe.cifras.map(c => `${c.nombre}: ${c.valor}${c.estimado ? " (estimado)" : ""}. ${c.detalle}.`),
    "",
    ...informe.datos.map(([nombre, valor]) => `${nombre}: ${valor}`),
    "",
    "OBRAS (ejecución del PIM / avance físico)",
    ...informe.obras.map(o => `- ${o.nombre} (${o.provincia}): ${o.ejecucion} / ${o.avance}`),
    "",
    "ALERTAS",
    ...(informe.alertas === null ? ["No disponibles."] : informe.alertas.length
      ? informe.alertas.map(([titulo, cifra, fecha]) => `- ${titulo}${cifra ? `: ${cifra}` : ""} (${fecha})`)
      : ["Sin alertas."]),
    "",
    informe.nota
  ].join("\n");
}

function informeComoHoja(informe) {
  return `<header class="inf-membrete">
      <img src="assets/logo.jpg" alt="">
      <div><h2>Informe PRORRIDRE</h2><p>Gobierno Regional de Puno. ${esc(informe.fechas)}</p></div>
    </header>
    <div class="inf-cifras">${informe.cifras.map(c => `<section${c.estimado ? ' class="es-estimado"' : ""}>
      <h3>${esc(c.nombre)}</h3><strong class="num">${esc(c.valor)}</strong>
      <p>${esc(c.detalle)}${c.estimado ? ' <span class="estimado">estimado</span>' : ""}</p></section>`).join("")}
    </div>
    <div class="inf-cuerpo">
      <section class="inf-obras"><h3>Obras</h3>
        <table class="data-table"><thead><tr><th>Obra</th><th class="derecha">Ejecución</th><th class="derecha">Avance físico</th></tr></thead>
        <tbody>${informe.obras.map(o => `<tr><td><span class="recorte" title="${esc(o.nombre)}">${esc(o.nombre)}</span></td><td class="derecha num">${esc(o.ejecucion)}</td><td class="derecha num">${esc(o.avance)}</td></tr>`).join("")}</tbody></table>
      </section>
      <div class="inf-lado">
        <section><h3>Cifras</h3><dl>${informe.datos.map(([nombre, valor]) => `<div><dt>${esc(nombre)}</dt><dd class="num">${esc(valor)}</dd></div>`).join("")}</dl></section>
        <section><h3>Alertas</h3>${informe.alertas?.length
          ? `<dl>${informe.alertas.map(([titulo, cifra, fecha]) => `<div><dt>${esc(titulo)}</dt><dd>${esc(cifra || fecha)}</dd></div>`).join("")}</dl>`
          : `<p class="nota">${informe.alertas ? "Sin alertas." : "No disponibles."}</p>`}</section>
      </div>
    </div>
    <footer class="inf-nota">${esc(informe.nota)}</footer>`;
}

async function generateSummary() {
  if (informeEnCurso) return;
  informeEnCurso = true;
  const boton = document.getElementById("btnGenSummary");
  const hoja = document.getElementById("summaryContent");
  boton.disabled = true;
  avisoInforme("Reuniendo las cifras…");
  try {
    const [cifras, avisos] = await Promise.all([KpiUI.datosResumen(), Api.getAlertas().catch(() => null)]);
    const informe = armarInforme(cifras, avisos);
    textoInforme = informeComoTexto(informe);
    hoja.innerHTML = informeComoHoja(informe);
    document.getElementById("textoManual").hidden = true;
    boton.textContent = "Actualizar";
    avisoInforme("");
  } catch (error) {
    avisoInforme(`${textoInforme ? "Sin actualizar." : "No se pudo crear."} ${error.message}`);
  } finally {
    informeEnCurso = false;
    boton.disabled = false;
    document.getElementById("btnCopiarResumen").disabled = !textoInforme;
    document.getElementById("btnImprimirResumen").disabled = !textoInforme;
  }
}

/* En la LAN por http no hay portapapeles moderno: se usa la copia por selección. */
function copiarPorSeleccion(texto) {
  const area = document.createElement("textarea");
  area.value = texto;
  area.setAttribute("readonly", "");
  area.style.cssText = "position:fixed;top:0;left:0;opacity:0";
  document.body.appendChild(area);
  area.select();
  let copiado = false;
  try { copiado = document.execCommand("copy"); } catch { copiado = false; }
  area.remove();
  return copiado;
}

async function copiarResumen() {
  if (!textoInforme) return;
  let copiado = false;
  if (navigator.clipboard && window.isSecureContext) {
    copiado = await navigator.clipboard.writeText(textoInforme).then(() => true, () => false);
  }
  if (copiado || copiarPorSeleccion(textoInforme)) {
    avisoInforme("Copiado.");
    return;
  }
  const manual = document.getElementById("textoManual");
  manual.value = textoInforme;
  manual.hidden = false;
  manual.select();
  avisoInforme("Pulse Ctrl+C para copiar.");
}

function imprimirResumen() {
  if (textoInforme) window.print();
}

window.addEventListener("beforeprint", () => {
  if (textoInforme && document.getElementById("view-reportes")?.classList.contains("active")) {
    document.body.classList.add("imprime-informe");
  }
});
window.addEventListener("afterprint", () => document.body.classList.remove("imprime-informe"));

function iniciarModulos() {
  prepararAlertas();
  document.addEventListener("vista:cambio", ({ detail }) => {
    if (detail.vista === "alertas") cargarAlertas();
    if (detail.vista === "reportes" && !textoInforme) generateSummary();
  });
  document.addEventListener("revision:lista", () => cargarAlertas());
  if (Auth.hasAccess("alertas")) cargarAlertas();
}
