/* ═══════════════════════════════════════════════════════════════
   PRORRIDRE — Resumen (puesto de mando) y Obras (lista y ficha).
   Todo sale de /api/kpi/*. Sin servidor no hay datos de respaldo.
   Todo texto que viene de los datos pasa por esc() antes de innerHTML.
   Interfaz pública: iniciar, cargarEjecutiva, cargarObras, cargarCompras,
   verObra(cui | nombre), verSolicitud(nomenclatura), datosResumen y
   los formatos decimal, entero, porcentaje, fecha y mes.
   ═══════════════════════════════════════════════════════════════ */

const KpiUI = (() => {
  const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  const POR_PAGINA = 25;
  const COLORES = { aprobadas: "#12a074", perdidas: "#bb2a60", vigentes: "#2a47e0", detenidas: "#e99b0c" };
  const NOMBRES = { aprobadas: "Aprobadas", perdidas: "No logradas", vigentes: "En curso", detenidas: "Detenidas" };
  const anclado = window.matchMedia("(min-width: 1900px)");

  const estado = {
    filtros: null,
    pm: { datos: null, cola: "todas", detalle: null, anterior: null, origen: null, dimension: "por_provincia", dimensionCiclo: "por_obra", pendiente: null },
    ob: { obras: null, ciclo: null, sel: null, orden: { campo: "pim", sentido: -1 }, panel: "ordenes", pagina: 0, pendiente: null, ordenes: [] },
    turno: { resumen: 0, obras: 0, pedidos: 0, tabla: 0 }
  };

  /* ── Formatos ── */
  const $ = id => document.getElementById(id);
  const entero = n => Number(n || 0).toLocaleString("es-PE");
  const decimal = n => n === null || n === undefined ? "—" : Number(n).toLocaleString("es-PE", { maximumFractionDigits: 1 });
  const porcentaje = n => n === null || n === undefined ? "—" : `${decimal(n)}%`;
  const plural = (n, uno, varios) => `${entero(n)} ${n === 1 ? uno : varios}`;
  const mes = clave => /^\d{4}-\d{2}$/.test(clave) ? `${MESES[Number(clave.slice(5)) - 1]} ${clave.slice(0, 4)}` : clave;
  const fecha = iso => iso ? iso.split("-").reverse().join("/") : "—";
  const soles = n => n === null || n === undefined ? "—" : `S/. ${Number(n).toLocaleString("es-PE", { maximumFractionDigits: 0 })}`;
  const solesCortos = n => {
    if (n === null || n === undefined) return "—";
    if (n >= 1e6) return `S/. ${(n / 1e6).toLocaleString("es-PE", { maximumFractionDigits: 2 })} M`;
    if (n >= 1e4) return `S/. ${decimal(n / 1e3)} mil`;
    return soles(n);
  };
  const limitar = n => Math.max(0, Math.min(100, Number(n) || 0));
  /* Los materiales llegan en mayúsculas: se muestran como frase sin tocar códigos (B5, S-50). */
  const legible = texto => {
    const original = String(texto || "");
    if (original !== original.toUpperCase()) return original;
    const frase = original.split(" ").map(p => /\d/.test(p) ? p : p.toLowerCase()).join(" ").replace(/\bkw\b/g, "kW").replace(/\b(pvc|hdpe|uit)\b/g, s => s.toUpperCase());
    return frase.charAt(0).toUpperCase() + frase.slice(1);
  };
  const estimado = '<span class="estimado">estimado</span>';
  const vacio = texto => `<p class="linea-vacia">${esc(texto)}</p>`;
  const dato = (nombre, valor, clase = "") => `<div class="${clase}"><dt>${nombre}</dt><dd>${valor}</dd></div>`;
  const mas = (titulo, contenido) => `<details class="mas"><summary>${titulo}</summary><div>${contenido}</div></details>`;

  /* Fila con barra; con "accion" es un botón. partes: [{ clase, ancho }] */
  function fila({ nombre, valor, extra, partes, accion, pulsada, tip }) {
    const etiqueta = accion ? "button" : "div";
    return `<li><${etiqueta} class="fila"${accion ? ` type="button" ${accion} aria-pressed="${Boolean(pulsada)}"` : ""}${tip ? ` data-tip="${esc(tip)}"` : ""}>
      <span class="fila-nombre" title="${esc(nombre)}">${esc(nombre)}</span>
      <span class="fila-valor">${esc(valor)}${extra ? `<small>${esc(extra)}</small>` : ""}</span>
      <span class="barra" aria-hidden="true">${partes.map(p => `<i class="${p.clase || ""}" style="width:${limitar(p.ancho)}%"></i>`).join("")}</span>
    </${etiqueta}></li>`;
  }

  /* Columnas apiladas. col: { rotulo, cifra, tip, partes: [{ clase, alto }], accion, pulsada, hueco } */
  function columnas(lista, densas = false) {
    return `<div class="columnas${densas ? " densas" : ""}">${lista.map(c => {
      const etiqueta = c.accion ? "button" : "div";
      const pila = c.partes.filter(p => p.alto > 0).map(p => `<i class="${p.clase}" style="height:max(2px, ${limitar(p.alto)}%)"></i>`).join("");
      return `<${etiqueta} class="columna${c.hueco ? " hueco" : ""}"${c.accion ? ` type="button" ${c.accion} aria-pressed="${Boolean(c.pulsada)}"` : ' role="img"'} data-tip="${esc(c.tip)}" aria-label="${esc(c.tip.replace(/\n/g, ", "))}">
        ${densas ? "" : `<b>${esc(c.cifra ?? "")}</b>`}<span class="pila">${pila}</span><small>${esc(c.rotulo ?? "")}</small></${etiqueta}>`;
    }).join("")}</div>`;
  }

  /* ── Globo de datos al señalar o enfocar una marca ── */
  function iniciarGlobo() {
    let globo = null;
    const quitar = () => { globo?.remove(); globo = null; };
    const poner = (marca, x, y) => {
      if (!globo) {
        globo = document.createElement("div");
        globo.className = "dtip";
        globo.setAttribute("aria-hidden", "true");
        document.body.appendChild(globo);
      }
      globo.textContent = marca.dataset.tip;
      const { offsetWidth: ancho, offsetHeight: alto } = globo;
      globo.style.left = `${Math.max(8, Math.min(window.innerWidth - ancho - 8, x - ancho / 2))}px`;
      globo.style.top = `${y - alto - 12 < 8 ? y + 18 : y - alto - 12}px`;
    };
    ["view-ejecutiva", "view-logistica"].forEach(id => {
      const vista = $(id);
      vista.addEventListener("pointermove", e => {
        const marca = e.target.closest("[data-tip]");
        if (marca) poner(marca, e.clientX, e.clientY);
        else quitar();
      });
      vista.addEventListener("pointerleave", quitar);
      vista.addEventListener("click", quitar);
      vista.addEventListener("focusin", e => {
        const marca = e.target.closest("[data-tip]");
        if (!marca || !marca.matches(":focus-visible")) return;
        const caja = marca.getBoundingClientRect();
        poner(marca, caja.left + caja.width / 2, caja.top);
      });
      vista.addEventListener("focusout", quitar);
    });
    window.addEventListener("scroll", quitar, true);
  }

  /* ── Datos compartidos ── */
  function mostrarError(id, error) {
    const caja = $(id);
    caja.hidden = !error;
    if (error) caja.querySelector("p").textContent = error.message;
  }

  function llenarSelect(id, opciones) {
    const select = $(id);
    if (!select) return;
    const primera = select.options[0];
    const actual = select.value;
    select.replaceChildren(primera, ...opciones.map(([valor, texto]) => new Option(texto, valor)));
    select.value = opciones.some(([valor]) => String(valor) === actual) ? actual : "";
  }

  const marcarPuestos = ids => ids.forEach(id => $(id).classList.toggle("puesto", Boolean($(id).value)));

  const promesas = {};
  function unaVez(clave, pedir) {
    promesas[clave] ??= pedir().catch(error => {
      delete promesas[clave];
      throw error;
    });
    return promesas[clave];
  }

  const cargarFiltros = () => unaVez("filtros", () => Api.kpi("filtros").then(f => {
    estado.filtros = f;
    const anios = f.anios.map(a => [a, a]);
    const provincias = f.provincias.map(p => [p.valor, p.etiqueta]);
    const categorias = f.categorias.map(c => [c, c]);
    ["fAnio", "fOcAnio"].forEach(id => llenarSelect(id, anios));
    ["fProvincia", "fObraProvincia"].forEach(id => llenarSelect(id, provincias));
    ["fCategoria", "fOcCategoria"].forEach(id => llenarSelect(id, categorias));
    return f;
  }));

  /* ══════════════════════════════════════
     RESUMEN
     ══════════════════════════════════════ */
  const filtrosResumen = () => ({ anio: $("fAnio").value, provincia: $("fProvincia").value, categoria: $("fCategoria").value });

  async function cargarEjecutiva() {
    const turno = ++estado.turno.resumen;
    const mesa = $("contenidoEjecutiva");
    mesa.classList.add("cargando");
    try {
      await cargarFiltros();
      const f = filtrosResumen();
      marcarPuestos(["fAnio", "fProvincia", "fCategoria"]);
      $("fLimpiar").hidden = !(f.anio || f.provincia || f.categoria);
      const [pipeline, conversion, ciclo, historia] = await Promise.all([
        Api.kpi("pipeline", f), Api.kpi("conversion", f), Api.kpi("ciclo", f),
        /* La serie por año ignora el filtro de año para poder cambiarlo desde ella */
        f.anio ? Api.kpi("conversion", { ...f, anio: "" }) : null
      ]);
      if (turno !== estado.turno.resumen) return;
      estado.pm.datos = { pipeline, conversion, ciclo, historia: historia || conversion };
      mostrarError("errorEjecutiva", null);
      mesa.hidden = false;
      pintarInstrumentos();
      pintarCortes();
      pintarCola();
      const pendiente = estado.pm.pendiente;
      estado.pm.pendiente = null;
      if (pendiente) abrirDetalle({ tipo: "solicitud", id: pendiente });
      else pintarDetalle();
    } catch (error) {
      if (turno !== estado.turno.resumen) return;
      /* Sin datos nuevos no se dejan cifras de un filtro anterior a la vista. */
      mesa.hidden = true;
      mostrarError("errorEjecutiva", error);
    } finally {
      if (turno === estado.turno.resumen) mesa.classList.remove("cargando");
    }
  }

  function cifraAnimada(id, valor, formato, sufijo = "") {
    const caja = $(id);
    if (!caja.querySelector("span")) caja.innerHTML = "<span></span><small></small>";
    UI.contar(caja.querySelector("span"), valor, formato);
    caja.querySelector("small").textContent = valor === null || valor === undefined ? "" : sufijo;
  }

  function pintarInstrumentos() {
    const { pipeline: p, conversion: c, ciclo } = estado.pm.datos;
    cifraAnimada("kpiPipelineValor", p.ponderado, solesCortos);
    $("kpiPipelineGrafico").innerHTML = p.base ? `<span class="inst-barra"><i class="trama" style="width:${limitar(100 * p.ponderado / p.base)}%"></i></span>` : "";
    $("kpiPipelineDetalle").textContent = p.items
      ? `de ${solesCortos(p.base)} en ${plural(p.items, "solicitud en curso", "solicitudes en curso")}${p.items_sin_monto ? ` (${entero(p.items_sin_monto)} sin monto)` : ""}`
      : "Sin solicitudes en curso";

    cifraAnimada("kpiConversionValor", c.tasa, porcentaje);
    $("kpiConversionGrafico").innerHTML = c.cerradas ? `<span class="inst-barra"><i class="si" style="width:${limitar(c.tasa)}%"></i><i class="no" style="width:${limitar(100 - c.tasa)}%"></i></span>` : "";
    $("kpiConversionDetalle").textContent = c.cerradas ? `${entero(c.aprobadas)} aprobadas de ${entero(c.cerradas)} cerradas` : "Sin solicitudes cerradas";

    cifraAnimada("kpiCicloValor", ciclo.n ? ciclo.promedio : null, decimal, "días");
    const maximo = Math.max(1, ...ciclo.histograma.map(h => h.n));
    $("kpiCicloGrafico").innerHTML = ciclo.n ? `<span class="silueta">${ciclo.histograma.map(h =>
      `<i class="${enTramo(ciclo.mediana, h) ? "fuerte" : ""}" style="height:${limitar(100 * h.n / maximo)}%"></i>`).join("")}</span>` : "";
    $("kpiCicloDetalle").textContent = ciclo.n ? `Mediana ${decimal(ciclo.mediana)} días, ${plural(ciclo.n, "contrato", "contratos")}` : "Sin contratos firmados";
  }

  const enTramo = (valor, h) => valor >= h.desde && (h.hasta === null || valor < h.hasta + 1);

  /* ── Campo de solicitudes ── */
  const abiertas = () => estado.pm.datos.ciclo.abiertas;
  const tipSolicitud = s => `${legible(s.material)}\n${plural(s.dias, "día abierta", "días abierta")}`;

  function grupos() {
    const { conversion, pipeline, ciclo } = estado.pm.datos;
    const individuales = detenida => ciclo.abiertas.items.filter(s => s.estancada === detenida).map(s => ({ id: s.nomenclatura, tip: tipSolicitud(s) }));
    const cantidades = { aprobadas: conversion.aprobadas, perdidas: conversion.perdidas, vigentes: pipeline.items, detenidas: ciclo.abiertas.estancadas };
    return Object.keys(NOMBRES).map(clave => ({
      clave, nombre: NOMBRES[clave], color: COLORES[clave], n: cantidades[clave],
      items: clave === "vigentes" ? individuales(false) : clave === "detenidas" ? individuales(true) : null
    }));
  }

  function grupoActivo() {
    const d = estado.pm.detalle;
    if (!d) return null;
    if (d.tipo === "conversion") return d.foco || null;
    if (d.tipo === "pipeline") return d.foco || null;
    return d.tipo === "detenidas" ? "detenidas" : null;
  }

  function pintarCampo() {
    const lista = grupos();
    const activo = grupoActivo();
    $("recorridoTotal").textContent = entero(lista.reduce((suma, g) => suma + g.n, 0));
    const tramos = $("canalDestinos");
    if (!tramos.childElementCount) {
      tramos.innerHTML = lista.map(g => `<button type="button" class="tramo" style="--c:${g.color}" data-grupo="${g.clave}" aria-pressed="false" aria-controls="pmDetalle"><i aria-hidden="true"></i><strong class="num">—</strong><span>${g.nombre}</span></button>`).join("");
    }
    lista.forEach(g => {
      const boton = tramos.querySelector(`[data-grupo="${g.clave}"]`);
      UI.contar(boton.querySelector("strong"), g.n, n => entero(Math.round(n)));
      boton.setAttribute("aria-pressed", String(g.clave === activo));
    });
    $("canalAgua").setAttribute("role", "img");
    $("canalAgua").setAttribute("aria-label", lista.map(g => `${g.nombre}: ${entero(g.n)}`).join(", "));
    Flujo.pintar($("canalAgua"), lista, {
      activo,
      elegida: estado.pm.detalle?.tipo === "solicitud" ? estado.pm.detalle.id : null,
      alTocarGrupo: tocarGrupo,
      alTocarCelda: id => abrirDetalle({ tipo: "solicitud", id })
    });
  }

  function tocarGrupo(clave) {
    if (grupoActivo() === clave) {
      estado.pm.cola = "todas";
      pintarCola();
      cerrarDetalle();
      return;
    }
    if (clave === "vigentes" || clave === "detenidas") {
      estado.pm.cola = clave;
      pintarCola();
    }
    abrirDetalle(clave === "detenidas" ? { tipo: "detenidas" }
      : clave === "vigentes" ? { tipo: "pipeline", foco: "vigentes" }
        : { tipo: "conversion", foco: clave });
  }

  function pintarCortes() {
    const { conversion, historia } = estado.pm.datos;
    const anio = $("fAnio").value;
    const anios = historia.por_anio.filter(g => g.clave);
    const tope = Math.max(1, ...anios.map(g => g.cerradas));
    $("pmAnios").innerHTML = anios.length ? columnas(anios.map(g => ({
      rotulo: g.etiqueta,
      cifra: porcentaje(Math.round(g.tasa)),
      tip: `${g.etiqueta}\n${entero(g.aprobadas)} aprobadas\n${entero(g.perdidas)} no logradas`,
      partes: [{ clase: "no", alto: 100 * g.perdidas / tope }, { clase: "si", alto: 100 * g.aprobadas / tope }],
      accion: `data-anio="${g.clave}"`,
      pulsada: String(g.clave) === anio
    }))) : vacio("Sin cierres.");
    const categoria = $("fCategoria").value;
    $("pmMateriales").innerHTML = conversion.por_categoria.length ? conversion.por_categoria.map(g => fila({
      nombre: g.etiqueta, valor: porcentaje(g.tasa), extra: `${entero(g.aprobadas)}/${entero(g.cerradas)}`,
      partes: [{ clase: "si", ancho: g.tasa }, { clase: "no", ancho: 100 - g.tasa }],
      accion: `data-categoria="${esc(g.clave)}"`, pulsada: g.clave === categoria
    })).join("") : `<li>${vacio("Sin cierres.")}</li>`;
  }

  /* ── Solicitudes que requieren acción ── */
  function itemSolicitud(s, { monto = false } = {}) {
    const { dias_estancada: limite, items } = abiertas();
    const escala = Math.max(limite * 1.5, ...items.map(x => x.dias));
    const actual = estado.pm.detalle?.tipo === "solicitud" && estado.pm.detalle.id === s.nomenclatura;
    const importe = !monto ? "" : s.monto_base === null ? "Sin monto. " : `<b>${solesCortos(s.monto_base)}</b> ${s.monto_es_estimado ? `${estimado} ` : ""}`;
    return `<li><button type="button" class="item${s.estancada ? " parada" : ""}" data-sol="${esc(s.nomenclatura)}" aria-current="${actual}">
      <span class="item-nombre" title="${esc(legible(s.material))}">${esc(legible(s.material))}</span>
      <span class="item-obra" title="${esc(s.obra)}">${importe}${esc(s.obra)}</span>
      <span class="item-dias">${entero(s.dias)}<small>días</small></span>
      <span class="edad" aria-hidden="true"><i style="width:${limitar(100 * s.dias / escala)}%"></i><b style="left:${limitar(100 * limite / escala)}%"></b></span>
      <span class="solo-lector">${s.estancada ? "Detenida" : "En curso"}</span>
    </button></li>`;
  }

  function pintarCola() {
    const a = abiertas();
    const cuenta = { todas: a.total, detenidas: a.estancadas, vigentes: a.total - a.estancadas };
    $("colaFiltro").querySelectorAll("[data-cola]").forEach(b => {
      b.querySelector("b").textContent = entero(cuenta[b.dataset.cola]);
      b.setAttribute("aria-pressed", String(b.dataset.cola === estado.pm.cola));
    });
    const lista = a.items.filter(s => estado.pm.cola === "todas" || s.estancada === (estado.pm.cola === "detenidas"));
    $("colaLista").innerHTML = lista.length ? lista.map(s => itemSolicitud(s)).join("") : `<li>${vacio("Nada pendiente con estos filtros.")}</li>`;
  }

  /* ── Panel de detalle ── */
  function metodoEstimacion() {
    const p = estado.pm.datos.pipeline;
    const v = p.validacion_estimacion;
    return `${p.metodo_estimacion ? `<p>Monto estimado: ${esc(p.metodo_estimacion)}.</p>` : ""}${v && v.error_mediano_pct !== null
      ? `<p>Probado sobre ${entero(v.evaluadas)} adjudicadas: error mediano ${porcentaje(v.error_mediano_pct)}; ${porcentaje(v.dentro_30_pct)} queda dentro de ±30%.</p>` : ""}`;
  }

  const lineaFiltro = () => ($("fAnio").value || $("fProvincia").value || $("fCategoria").value ? " con estos filtros" : "");
  /* El total de las detenidas lleva la marca solo si incluye algún monto estimado. */
  const marcaDetenidas = () => (abiertas().items.some(s => s.estancada && s.monto_es_estimado) ? ` ${estimado}` : "");

  const VISTAS_DETALLE = {
    pipeline() {
      const p = estado.pm.datos.pipeline;
      const mayor = p.por_categoria[0]?.ponderado || 0;
      const vigentes = abiertas().items.filter(s => !s.estancada);
      return ["Pipeline ponderado", `
        <div><p class="d-cifra">${soles(p.ponderado)}</p>${estimado}
          <p class="d-sub">${p.items ? `de ${soles(p.base)} en ${plural(p.items, "solicitud en curso", "solicitudes en curso")}` : `Sin solicitudes en curso${lineaFiltro()}.`}</p></div>
        ${p.por_categoria.length ? `<section><h3>Por material</h3><ul class="filas">${p.por_categoria.map(c => fila({
          nombre: c.categoria, valor: solesCortos(c.ponderado), extra: entero(c.items),
          partes: [{ clase: "trama", ancho: mayor ? 100 * c.ponderado / mayor : 0 }],
          accion: `data-categoria="${esc(c.categoria)}"`, pulsada: c.categoria === $("fCategoria").value
        })).join("")}</ul></section>` : ""}
        ${p.por_mes.length ? `<section><h3>Mes de cierre estimado</h3><ul class="filas">${p.por_mes.map(m => fila({
          nombre: mes(m.mes), valor: solesCortos(m.ponderado), extra: plural(m.items, "solicitud", "solicitudes"),
          partes: [{ clase: "trama", ancho: p.ponderado ? 100 * m.ponderado / p.ponderado : 0 }]
        })).join("")}</ul></section>` : ""}
        ${vigentes.length ? `<section><h3>En curso</h3><ul class="cola-simple filas">${vigentes.map(s => itemSolicitud(s, { monto: true })).join("")}</ul></section>` : ""}
        ${p.estancados.items ? `<dl class="datos">${dato("Detenidas, no suman", `${entero(p.estancados.items)} por ${solesCortos(p.estancados.base)}${marcaDetenidas()}`, "ancho")}</dl>` : ""}
        ${mas("Cómo se estima", `<p>Cada solicitud en curso (abierta ${entero(abiertas().dias_estancada)} días o menos) aporta su monto multiplicado por la probabilidad de aprobarse. Con filtro de año cuenta el cierre estimado.</p>${metodoEstimacion()}`)}`];
    },

    conversion(d) {
      const c = estado.pm.datos.conversion;
      const foco = d.foco;
      const dimension = estado.pm.dimension;
      const lista = [...c[dimension]];
      if (foco) lista.sort((a, b) => b[foco] - a[foco]);
      const tope = Math.max(1, ...lista.map(g => foco ? g[foco] : g.cerradas));
      const filtro = { por_provincia: ["provincia", "fProvincia"], por_categoria: ["categoria", "fCategoria"], por_anio: ["anio", "fAnio"] }[dimension];
      const filas = lista.map(g => fila({
        nombre: g.etiqueta,
        valor: foco ? entero(g[foco]) : porcentaje(g.tasa),
        extra: foco ? `de ${entero(g.cerradas)}` : `${entero(g.aprobadas)}/${entero(g.cerradas)}`,
        partes: foco ? [{ clase: foco === "perdidas" ? "no" : "si", ancho: 100 * g[foco] / tope }]
          : [{ clase: "si", ancho: g.tasa }, { clase: "no", ancho: 100 - g.tasa }],
        accion: filtro && g.clave ? `data-${filtro[0]}="${esc(g.clave)}"` : "",
        pulsada: filtro && String(g.clave) === $(filtro[1]).value
      })).join("");
      const cabeza = foco
        ? `<p class="d-cifra">${entero(c[foco])}<small>de ${entero(c.cerradas)} cerradas</small></p>`
        : `<p class="d-cifra">${porcentaje(c.tasa)}</p><p class="d-sub">${entero(c.aprobadas)} aprobadas y ${entero(c.perdidas)} no logradas</p>`;
      return [foco ? NOMBRES[foco] : "Tasa de conversión", `
        <div>${cabeza}</div>
        ${c.cerradas ? `<div class="segmentos" role="group" aria-label="Agrupar por">${[["por_provincia", "Provincia"], ["por_categoria", "Material"], ["por_tipo_beneficiario", "Beneficiario"], ["por_anio", "Año"]]
          .map(([k, t]) => `<button type="button" data-dim="${k}" aria-pressed="${k === dimension}">${t}</button>`).join("")}</div>
        <ul class="filas">${filas}</ul>
        ${foco ? "" : '<ul class="clave"><li style="--c:var(--d-si)"><i></i>Aprobadas</li><li style="--c:var(--d-no)"><i></i>No logradas</li></ul>'}` : vacio(`Sin solicitudes cerradas${lineaFiltro()}.`)}
        ${mas("Cómo se calcula", "<p>Aprobadas entre cerradas. No lograda: desierta, nula o cancelada. Las abiertas no entran. El año es el de cierre.</p>")}`];
    },

    ciclo() {
      const c = estado.pm.datos.ciclo;
      const topeHisto = Math.max(1, ...c.histograma.map(h => h.n));
      const topeMes = Math.max(1, ...c.por_mes.map(m => m.promedio || 0));
      const dimension = estado.pm.dimensionCiclo;
      const lista = [...c[dimension]].sort((a, b) => b.promedio - a.promedio);
      const tope = Math.max(1, ...lista.map(g => g.promedio));
      return ["Tiempo de ciclo de aprobación", !c.n ? vacio(`Sin contratos firmados${lineaFiltro()}.`) : `
        <div><p class="d-cifra">${decimal(c.promedio)}<small>días en promedio</small></p><p class="d-sub">Mediana ${decimal(c.mediana)} días, ${plural(c.n, "contrato", "contratos")}</p></div>
        <section><h3>Contratos según días</h3><div class="d-alto">${columnas(c.histograma.map(h => ({
          rotulo: h.hasta === null ? `${h.desde}+` : h.desde,
          cifra: h.n ? entero(h.n) : "",
          tip: `${h.hasta === null ? `${h.desde} días o más` : `${h.desde} a ${h.hasta} días`}\n${plural(h.n, "contrato", "contratos")}`,
          partes: [{ clase: `violeta${enTramo(c.mediana, h) ? " fuerte" : ""}`, alto: 100 * h.n / topeHisto }]
        })))}</div></section>
        <section><h3>Promedio por mes de cierre</h3><div class="d-alto">${columnas(c.por_mes.map(m => ({
          rotulo: m.mes.endsWith("-01") ? m.mes.slice(0, 4) : "",
          tip: m.n ? `${mes(m.mes)}\n${decimal(m.promedio)} días\n${plural(m.n, "contrato", "contratos")}` : `${mes(m.mes)}\nSin contratos`,
          partes: [{ clase: "violeta fuerte", alto: 100 * (m.promedio || 0) / topeMes }]
        })), true)}</div></section>
        <div class="segmentos" role="group" aria-label="Agrupar por">${[["por_obra", "Obra"], ["por_categoria", "Material"]]
          .map(([k, t]) => `<button type="button" data-dimciclo="${k}" aria-pressed="${k === dimension}">${t}</button>`).join("")}</div>
        <ul class="filas">${lista.map(g => fila({
          nombre: g.etiqueta, valor: `${decimal(g.promedio)} d`, extra: entero(g.n),
          partes: [{ clase: "violeta", ancho: 100 * g.promedio / tope }],
          accion: dimension === "por_obra" ? `data-obra="${esc(g.etiqueta)}"` : `data-categoria="${esc(g.etiqueta)}"`,
          pulsada: dimension === "por_categoria" && g.etiqueta === $("fCategoria").value
        })).join("")}</ul>
        ${mas("Cómo se calcula", "<p>Días entre la publicación de la convocatoria y el contrato. La mediana es el punto medio. Junto a cada grupo va el número de contratos.</p>")}`];
    },

    detenidas() {
      const a = abiertas();
      const lista = a.items.filter(s => s.estancada);
      const base = estado.pm.datos.pipeline.estancados.base;
      return ["Detenidas", !lista.length ? vacio(`Ninguna solicitud detenida${lineaFiltro()}.`) : `
        <div><p class="d-cifra">${entero(lista.length)}<small>abiertas más de ${entero(a.dias_estancada)} días</small></p>
          <p class="d-sub">${soles(base)} fuera del pipeline${marcaDetenidas()}</p></div>
        <ul class="filas">${lista.map(s => itemSolicitud(s, { monto: true })).join("")}</ul>
        ${mas("Cómo se calcula", `<p>Antigüedad contada desde la convocatoria hasta el corte (${fecha(estado.filtros.fecha_corte)}).</p>${metodoEstimacion()}`)}`];
    },

    solicitud(d) {
      const a = abiertas();
      const s = a.items.find(x => x.nomenclatura === d.id);
      if (!s) return null;
      const escala = Math.max(a.dias_estancada * 1.5, s.dias);
      const monto = s.monto_base === null ? "Sin comparables suficientes" : `${soles(s.monto_base)}${s.monto_es_estimado ? ` ${estimado}` : ""}`;
      return ["Solicitud", `
        <div><p class="d-nombre">${esc(legible(s.material))}</p><span class="chip ${s.estancada ? "parada" : "curso"}">${s.estancada ? "Detenida" : "En curso"}</span></div>
        <div style="--c:${COLORES[s.estancada ? "detenidas" : "vigentes"]}"><p class="d-cifra">${entero(s.dias)}<small>${s.dias === 1 ? "día abierta" : "días abierta"}</small></p>
          <span class="edad edad-grande" role="img" aria-label="Se considera detenida al pasar los ${entero(a.dias_estancada)} días"><i style="width:${limitar(100 * s.dias / escala)}%"></i><b style="left:${limitar(100 * a.dias_estancada / escala)}%"></b></span>
          <p class="nota">Marca: ${entero(a.dias_estancada)} días</p></div>
        <dl class="datos">
          ${dato("Monto base", monto, "ancho")}
          ${dato("Convocada", fecha(s.publicacion))}
          ${dato("Cierre estimado", `${fecha(s.cierre_estimado)} ${estimado}`)}
          ${dato("Categoría", esc(s.categoria))}
          ${dato("Proceso", esc(s.nomenclatura), "ancho")}
          ${dato("Obra", esc(s.obra), "ancho")}
        </dl>
        <button type="button" class="btn btn-sm btn-primary" data-obra="${esc(s.obra)}">Abrir la obra</button>
        ${s.monto_es_estimado || s.base_comparacion ? mas("Cómo se estima", `${s.base_comparacion ? `<p>Base: ${esc(s.base_comparacion)}.</p>` : ""}${metodoEstimacion()}`) : ""}`];
    }
  };

  function pintarDetalle() {
    if (!estado.pm.datos) return;
    const panel = $("pmDetalle");
    const d = estado.pm.detalle || (anclado.matches ? { tipo: "pipeline" } : null);
    let vista = d && VISTAS_DETALLE[d.tipo](d);
    if (d && !vista) { // la solicitud ya no está con estos filtros
      estado.pm.detalle = null;
      vista = anclado.matches ? VISTAS_DETALLE.pipeline({}) : null;
    }
    panel.hidden = !vista;
    $("contenidoEjecutiva").classList.toggle("con-detalle", Boolean(vista) && !anclado.matches);
    if (vista) {
      const cuerpo = $("pmDetalleCuerpo");
      const clave = `${d.tipo}:${d.id || d.foco || ""}`;
      const desplazado = cuerpo.dataset.clave === clave ? cuerpo.scrollTop : 0;
      $("pmDetalleTitulo").textContent = vista[0];
      cuerpo.innerHTML = vista[1];
      cuerpo.dataset.clave = clave;
      cuerpo.scrollTop = desplazado;
    }
    $("pmDetalleVolver").hidden = !estado.pm.anterior;
    const tipo = estado.pm.detalle?.foco ? null : estado.pm.detalle?.tipo;
    document.querySelectorAll(".inst[data-abre]").forEach(b => b.setAttribute("aria-expanded", String(b.dataset.abre === tipo)));
    $("colaLista").querySelectorAll("[data-sol]").forEach(b =>
      b.setAttribute("aria-current", String(estado.pm.detalle?.tipo === "solicitud" && estado.pm.detalle.id === b.dataset.sol)));
    pintarCampo();
  }

  /* Cómo volver a encontrar el control que abrió el panel, aunque se haya redibujado. */
  function huella(elemento) {
    if (!elemento?.closest?.("#view-ejecutiva")) return null;
    const dato = ["abre", "grupo", "sol"].find(k => elemento.dataset?.[k]);
    if (!dato) return null;
    const zona = elemento.closest("#colaLista, #canalDestinos, .pm-instrumentos");
    if (!zona) return null;
    return `${zona.id ? `#${zona.id}` : ".pm-instrumentos"} [data-${dato}="${CSS.escape(elemento.dataset[dato])}"]`;
  }

  function abrirDetalle(detalle) {
    const dentro = $("pmDetalle").contains(document.activeElement);
    estado.pm.anterior = detalle.tipo === "solicitud" && dentro && estado.pm.detalle?.tipo !== "solicitud" ? estado.pm.detalle : null;
    estado.pm.origen = huella(document.activeElement) || estado.pm.origen;
    estado.pm.detalle = detalle;
    pintarDetalle();
    if (estado.pm.detalle) $("pmDetalleTitulo").focus({ preventScroll: anclado.matches });
  }

  function cerrarDetalle() {
    estado.pm.detalle = null;
    estado.pm.anterior = null;
    pintarDetalle();
    if (estado.pm.origen) document.querySelector(estado.pm.origen)?.focus({ preventScroll: true });
    estado.pm.origen = null;
  }

  /* Tras redibujar, el foco vuelve a la misma marca. */
  async function sinPerderFoco(recargar, atributo, valor) {
    const zona = document.activeElement?.closest?.("#pmDetalleCuerpo, #pmAnios, #pmMateriales, #ocCategorias")?.id;
    await recargar();
    if (zona) $(zona).querySelector(`[data-${atributo}="${CSS.escape(valor)}"]`)?.focus({ preventScroll: true });
  }

  /* Tocar un grupo filtra todo el tablero; tocarlo otra vez quita el filtro. */
  function filtrarPor(id, atributo, valor) {
    $(id).value = $(id).value === valor ? "" : valor;
    sinPerderFoco(cargarEjecutiva, atributo, valor);
  }

  function iniciarResumen() {
    const vista = $("view-ejecutiva");
    ["fAnio", "fProvincia", "fCategoria"].forEach(id => $(id).addEventListener("change", cargarEjecutiva));
    $("fLimpiar").addEventListener("click", () => {
      ["fAnio", "fProvincia", "fCategoria"].forEach(id => { $(id).value = ""; });
      $("fAnio").focus(); // el botón se oculta al quitar los filtros
      cargarEjecutiva();
    });
    vista.addEventListener("click", evento => {
      const boton = evento.target.closest("button");
      if (!boton) return;
      const d = boton.dataset;
      if (boton.id === "pmDetalleCerrar") cerrarDetalle();
      else if (boton.id === "pmDetalleVolver") {
        estado.pm.detalle = estado.pm.anterior;
        estado.pm.anterior = null;
        pintarDetalle();
        $("pmDetalleTitulo").focus();
      } else if ("reintentar" in d) cargarEjecutiva();
      else if (d.abre) {
        if (estado.pm.detalle?.tipo === d.abre && !estado.pm.detalle.foco) cerrarDetalle();
        else abrirDetalle({ tipo: d.abre });
      } else if (d.grupo) tocarGrupo(d.grupo);
      else if (d.sol) abrirDetalle({ tipo: "solicitud", id: d.sol });
      else if (d.cola) {
        estado.pm.cola = d.cola;
        pintarCola();
      } else if (d.dim) {
        estado.pm.dimension = d.dim;
        pintarDetalle();
        $("pmDetalleCuerpo").querySelector(`[data-dim="${d.dim}"]`)?.focus();
      } else if (d.dimciclo) {
        estado.pm.dimensionCiclo = d.dimciclo;
        pintarDetalle();
        $("pmDetalleCuerpo").querySelector(`[data-dimciclo="${d.dimciclo}"]`)?.focus();
      } else if (d.obra) verObra(d.obra);
      else if (d.categoria) filtrarPor("fCategoria", "categoria", d.categoria);
      else if (d.provincia) filtrarPor("fProvincia", "provincia", d.provincia);
      else if (d.anio) filtrarPor("fAnio", "anio", d.anio);
    });
    vista.addEventListener("keydown", evento => {
      if (evento.key === "Escape" && estado.pm.detalle) cerrarDetalle();
    });
    anclado.addEventListener("change", pintarDetalle);
  }

  function verSolicitud(nomenclatura) {
    estado.pm.pendiente = nomenclatura;
    /* Sin filtros, para que la solicitud pedida esté entre las cargadas. */
    ["fAnio", "fProvincia", "fCategoria"].forEach(id => { $(id).value = ""; });
    switchView("ejecutiva");
  }

  /* ══════════════════════════════════════
     OBRAS: lista y ficha
     ══════════════════════════════════════ */
  const angosto = window.matchMedia("(max-width: 899px)");
  const ASIGNACION = {
    SIN_ASIGNAR: "Sin obra identificada",
    META_MEF_2026: "Por número de meta del MEF",
    META_INFERIDA_DE_PROCESOS: "Por meta inferida de los procesos",
    TEXTO: "Por el texto de la orden"
  };
  const obtenerObras = () => unaVez("obras", () => Api.kpi("obras"));
  const obtenerCiclo = () => unaVez("ciclo", () => Api.kpi("ciclo"));
  const obraElegida = () => estado.ob.obras?.find(o => o.cui === estado.ob.sel) || null;

  function ordenadas() {
    const provincia = $("fObraProvincia").value;
    const texto = $("fObraBuscar").value.trim().toLocaleLowerCase("es");
    const { campo, sentido } = estado.ob.orden;
    return estado.ob.obras
      .filter(o => (!provincia || o.provincia === provincia) &&
        (!texto || `${o.nombre} ${o.distrito} ${o.cui}`.toLocaleLowerCase("es").includes(texto)))
      .sort((a, b) => {
        if (campo === "nombre") return sentido * a.nombre.localeCompare(b.nombre, "es");
        const x = a[campo], y = b[campo];
        if (x === null || y === null) return (x === null) - (y === null); // sin dato, siempre al final
        return sentido * (x - y) || b.ordenes - a.ordenes;
      });
  }

  const miniatura = valor => valor === null ? '<span class="sin-dato">—</span>'
    : `<span class="mini" aria-hidden="true"><i style="width:${limitar(valor)}%"></i></span><span class="num">${porcentaje(Math.round(valor))}</span>`;

  function exportarObras() {
    const lista = estado.ob.visibles || [];
    UI.descargarCSV(`obras_prorridre_${new Date().toISOString().slice(0, 10)}.csv`, [
      { titulo: "CUI", valor: "cui" }, { titulo: "Obra", valor: "nombre" }, { titulo: "Provincia", valor: "provincia_etiqueta" },
      { titulo: "Avance físico (%)", valor: "avance_fisico" }, { titulo: "Ejecución del PIM (%)", valor: "ejecucion_pim" },
      { titulo: "PIM 2026 (S/)", valor: "pim" }, { titulo: "Órdenes", valor: "ordenes" },
      { titulo: "Monto ordenado (S/)", valor: "monto_ordenes" }, { titulo: "Solicitudes abiertas", valor: "items_abiertos" }
    ], lista);
  }

  function pintarLista() {
    if (!estado.ob.obras) return;
    marcarPuestos(["fObraProvincia"]);
    const lista = ordenadas();
    estado.ob.visibles = lista;
    $("obFilas").innerHTML = lista.length ? lista.map(o => `
      <tr data-cui="${esc(o.cui)}">
        <td><button type="button" class="ob-nombre" title="${esc(o.nombre)}"><span>${esc(o.nombre)}</span><small>${esc(o.provincia_etiqueta)}</small></button></td>
        <td class="d">${miniatura(o.avance_fisico)}</td>
        <td class="d col-ancha num">${porcentaje(o.ejecucion_pim)}</td>
        <td class="d col-media num">${solesCortos(o.pim)}</td>
        <td class="d num">${entero(o.ordenes)}</td>
        <td class="d col-ancha num">${solesCortos(o.monto_ordenes)}</td>
        <td class="d col-ancha num">${entero(o.items_abiertos)}</td>
      </tr>`).join("") : `<tr><td colspan="7">${vacio("Ninguna obra coincide.")}</td></tr>`;
    document.querySelectorAll(".ob-tabla thead [data-orden]").forEach(b => {
      const activa = b.dataset.orden === estado.ob.orden.campo;
      if (activa) b.parentElement.setAttribute("aria-sort", estado.ob.orden.sentido > 0 ? "ascending" : "descending");
      else b.parentElement.removeAttribute("aria-sort");
    });
    marcarElegida();
    pintarCartera();
  }

  function marcarElegida() {
    $("obFilas").querySelectorAll("tr[data-cui]").forEach(tr => {
      const elegida = tr.dataset.cui === estado.ob.sel;
      tr.classList.toggle("elegida", elegida);
      tr.querySelector(".ob-nombre").setAttribute("aria-current", String(elegida));
    });
    $("obCartera").setAttribute("aria-current", String(estado.ob.sel === ""));
  }

  async function pintarCartera() {
    const provincia = $("fObraProvincia").value;
    try {
      const p = await unaVez(`cartera:${provincia}`, () => Api.kpi("pedidos", { provincia }));
      if (provincia === $("fObraProvincia").value) $("obCarteraCifra").textContent = entero(p.ordenes);
    } catch {
      $("obCarteraCifra").textContent = "—";
    }
  }

  async function cargarObras() {
    try {
      await cargarFiltros();
      const [datos, ciclo] = await Promise.all([obtenerObras(), obtenerCiclo()]);
      estado.ob.obras = datos.obras;
      estado.ob.ciclo = ciclo;
      mostrarError("errorLogistica", null);
      $("obMesa").hidden = false;
      const pendiente = estado.ob.pendiente;
      estado.ob.pendiente = null;
      if (pendiente !== null) {
        const hallada = datos.obras.find(o => o.cui === pendiente || o.nombre === pendiente);
        $("fObraBuscar").value = "";
        $("fObraProvincia").value = "";
        estado.ob.sel = hallada ? hallada.cui : "";
        estado.ob.pagina = 0;
        $("obMesa").classList.add("ver-ficha");
      } else if (estado.ob.sel === undefined || estado.ob.sel === null) {
        estado.ob.sel = ordenadas()[0]?.cui ?? "";
      }
      pintarLista();
      if (pendiente !== null) $("obFilas").querySelector("tr.elegida")?.scrollIntoView({ block: "nearest" });
      pintarFicha();
      cargarOrdenes();
    } catch (error) {
      $("obMesa").hidden = true;
      mostrarError("errorLogistica", error);
    }
  }

  function elegirObra(cui) {
    estado.ob.sel = cui;
    estado.ob.pagina = 0;
    $("fOcBuscar").value = "";
    $("obMesa").classList.add("ver-ficha");
    marcarElegida();
    pintarFicha();
    cargarOrdenes();
    if (angosto.matches) {
      window.scrollTo(0, 0);
      $("obFichaNombre").focus({ preventScroll: true });
    }
  }

  function medida(titulo, valor, pie, clase = "") {
    return `<div class="medida ${clase}">
      <p><span>${titulo}</span><strong class="${valor === null ? "sin-dato" : ""}">${valor === null ? "Sin dato" : porcentaje(valor)}</strong></p>
      ${valor === null ? "" : `<span class="pista" aria-hidden="true"><i style="width:${limitar(valor)}%"></i></span>`}
      <small>${pie}</small></div>`;
  }

  function pintarFicha() {
    const o = obraElegida();
    $("obFicha").classList.toggle("cartera", !o);
    $("obFichaMas").open = false;
    if (o) {
      const contratos = estado.ob.ciclo.por_obra.find(g => g.etiqueta === o.nombre);
      $("obFichaNombre").textContent = o.nombre;
      $("obFichaNombre").title = o.nombre;
      $("obFichaLugar").textContent = `${[o.distrito, o.provincia_etiqueta].filter(Boolean).join(", ")}. CUI ${o.cui}`;
      $("obMedidas").innerHTML = medida("Avance físico", o.avance_fisico, o.costo_actualizado === null ? "Costo sin dato" : `Obra de ${solesCortos(o.costo_actualizado)}`) +
        medida("Presupuesto 2026 devengado", o.ejecucion_pim, o.pim === null ? "Sin presupuesto publicado" : `${solesCortos(o.devengado)} de ${solesCortos(o.pim)}`, "verde");
      $("obCifras").innerHTML = dato("Costo actualizado", solesCortos(o.costo_actualizado)) + dato("PIM 2026", solesCortos(o.pim)) +
        dato("Órdenes vigentes", solesCortos(o.monto_ordenes)) +
        dato("Días hasta contrato", contratos ? `${decimal(contratos.promedio)}<small>${plural(contratos.n, "contrato", "contratos")}</small>` : "—");
      $("obSegOrdenes").textContent = entero(o.ordenes);
      $("obSegSolicitudes").textContent = entero(o.items_proceso);
    } else {
      const provincia = $("fObraProvincia").value;
      const lista = estado.ob.obras.filter(x => !provincia || x.provincia === provincia);
      const suma = campo => lista.reduce((t, x) => t + (x[campo] || 0), 0);
      const avances = lista.filter(x => x.avance_fisico !== null);
      const pim = suma("pim");
      $("obFichaNombre").textContent = "Todas las órdenes";
      $("obFichaNombre").title = "";
      $("obFichaLugar").textContent = provincia ? `Provincia ${$("fObraProvincia").selectedOptions[0].text}` : "Todas las provincias";
      $("obMedidas").innerHTML = medida("Avance físico promedio", avances.length ? Math.round(10 * suma("avance_fisico") / avances.length) / 10 : null, `${entero(avances.length)} obras con dato`) +
        medida("Presupuesto 2026 devengado", pim ? Math.round(1000 * suma("devengado") / pim) / 10 : null, pim ? `${solesCortos(suma("devengado"))} de ${solesCortos(pim)}` : "Sin presupuesto publicado", "verde");
      $("obCifras").innerHTML = dato("Obras", entero(lista.length)) + dato("PIM 2026", solesCortos(pim)) +
        dato("Órdenes en obras", solesCortos(suma("monto_ordenes")));
    }
    $("obFichaDetalle").innerHTML = `${o && o.nombre_oficial !== o.nombre ? `<p><b>Nombre registrado:</b> ${esc(o.nombre_oficial)}</p>` : ""}
      <p><b>Avance físico:</b> parte construida de la obra. <b>PIM:</b> presupuesto autorizado para 2026. <b>Devengado:</b> gasto ya reconocido. <b>CUI:</b> código único de inversión.</p>
      <p><b>Orden:</b> encargo a un proveedor, de compra o de servicio. El monto vigente no suma las anuladas. La obra de cada orden se deduce de su meta o de su texto.</p>
      <p>Fuentes: MEF (obra y presupuesto), SEACE (solicitudes), OECE (órdenes).${o?.origen === "REAL_SEACE" ? " Esta obra figura solo en SEACE." : ""}</p>`;
    ponerPanel(o ? estado.ob.panel : "ordenes");
    pintarSolicitudes(o);
  }

  function ponerPanel(panel) {
    $("obCuerpo").dataset.panel = panel;
    $("obSeg").querySelectorAll("[data-panel]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.panel === panel)));
  }

  function pintarSolicitudes(o) {
    if (!o) {
      $("obSolicitudes").innerHTML = "";
      return;
    }
    const lista = estado.ob.ciclo.abiertas.items.filter(s => s.obra === o.nombre);
    const contratos = estado.ob.ciclo.por_obra.find(g => g.etiqueta === o.nombre);
    $("obSolicitudes").innerHTML = !o.items_proceso ? vacio("Sin solicitudes registradas.") : `
      <h3>Solicitudes</h3>
      <dl class="datos">${dato("Total", entero(o.items_proceso))}${dato("Cerradas", entero(o.items_proceso - o.items_abiertos))}${dato("Abiertas", entero(o.items_abiertos))}${contratos ? dato("Mediana a contrato", `${decimal(contratos.mediana)} días`) : ""}</dl>
      ${lista.length ? `<ul class="sols">${lista.map(s => `
        <li><details class="sol">
          <summary>
            <span class="item-nombre" title="${esc(legible(s.material))}">${esc(legible(s.material))}</span>
            <span class="chip ${s.estancada ? "parada" : "curso"}">${s.estancada ? "Detenida" : "En curso"}, ${entero(s.dias)} d</span>
          </summary>
          <dl class="datos">
            ${dato("Monto base", s.monto_base === null ? "Sin comparables" : `${soles(s.monto_base)}${s.monto_es_estimado ? ` ${estimado}` : ""}`, "ancho")}
            ${s.base_comparacion ? dato("Base de comparación", esc(s.base_comparacion), "ancho") : ""}
            ${dato("Convocada", fecha(s.publicacion))}${dato("Cierre estimado", `${fecha(s.cierre_estimado)} ${estimado}`)}
            ${dato("Proceso", esc(s.nomenclatura), "ancho")}
          </dl>
          <button type="button" class="btn btn-sm btn-ghost" data-ver-solicitud="${esc(s.nomenclatura)}">Ver en Resumen</button>
        </details></li>`).join("")}</ul>` : vacio("Sin solicitudes abiertas.")}`;
  }

  /* ── Órdenes ── */
  const filtrosOrdenes = () => ({
    anio: $("fOcAnio").value, categoria: $("fOcCategoria").value,
    obra: estado.ob.sel || "", provincia: estado.ob.sel ? "" : $("fObraProvincia").value
  });

  function motivoSinOrdenes(f) {
    const meta = estado.filtros;
    if (f.anio && meta?.ordenes_desde && (f.anio < meta.ordenes_desde.slice(0, 4) || f.anio > meta.ordenes_hasta.slice(0, 4))) {
      return `Sin órdenes de ${f.anio}: hay datos del ${fecha(meta.ordenes_desde)} al ${fecha(meta.ordenes_hasta)}.`;
    }
    return f.anio || f.categoria || f.provincia ? "Ninguna orden con estos filtros." : "Sin órdenes publicadas.";
  }

  function errorOrdenes(error) {
    $("ocTotal").textContent = "";
    $("ocMeses").innerHTML = "";
    $("ocCategorias").innerHTML = "";
    $("comprasTableBody").innerHTML = `<tr><td colspan="4">${vacio(error.message)}</td></tr>`;
    $("comprasTotal").textContent = "";
    $("comprasPrev").disabled = $("comprasNext").disabled = true;
  }

  async function cargarOrdenes() {
    const turno = ++estado.turno.pedidos;
    estado.ob.pagina = 0;
    const f = filtrosOrdenes();
    marcarPuestos(["fOcAnio", "fOcCategoria"]);
    $("fOcLimpiar").hidden = !(f.anio || f.categoria || $("fOcBuscar").value);
    $("ocVistas").classList.add("cargando");
    try {
      const p = await Api.kpi("pedidos", f);
      if (turno !== estado.turno.pedidos) return;
      $("ocTotal").textContent = p.ordenes
        ? `${plural(p.ordenes, "orden", "órdenes")}, ${soles(p.monto_vigente)} vigentes${p.anuladas ? `, ${plural(p.anuladas, "anulada", "anuladas")}` : ""}${!estado.ob.sel && !f.provincia && p.sin_obra ? `, ${entero(p.sin_obra)} sin obra identificada` : ""}`
        : "";
      pintarMeses(p, f);
      const tope = Math.max(1, ...p.por_categoria.map(c => c.monto_vigente));
      $("ocCategorias").innerHTML = p.por_categoria.length ? p.por_categoria.map(c => fila({
        nombre: c.etiqueta, valor: solesCortos(c.monto_vigente), extra: plural(c.ordenes, "orden", "órdenes"),
        partes: [{ ancho: 100 * c.monto_vigente / tope }],
        accion: `data-occat="${esc(c.etiqueta)}"`, pulsada: c.etiqueta === f.categoria
      })).join("") : `<li>${vacio(motivoSinOrdenes(f))}</li>`;
      await cargarTabla();
    } catch (error) {
      if (turno === estado.turno.pedidos) errorOrdenes(error);
    } finally {
      if (turno === estado.turno.pedidos) $("ocVistas").classList.remove("cargando");
    }
  }

  function pintarMeses(p, f) {
    const serie = p.por_mes;
    const mayor = serie.reduce((a, m) => ((m.monto_vigente || 0) > (a?.monto_vigente || 0) ? m : a), null);
    if (!mayor) {
      $("ocMeses").innerHTML = vacio(motivoSinOrdenes(f));
      return;
    }
    const pocos = serie.length <= 14;
    $("ocMeses").innerHTML = `
      <p class="meses-titulo">Monto vigente por mes. Máximo ${solesCortos(mayor.monto_vigente)} en ${mes(mayor.mes)}${serie.some(m => m.sin_datos) ? '<span class="clave-hueco">sin datos publicados</span>' : ""}</p>
      <div class="meses-marco">${columnas(serie.map((m, i) => ({
        rotulo: pocos ? MESES[Number(m.mes.slice(5)) - 1] : m.mes.endsWith("-01") || i === 0 ? m.mes.slice(0, 4) : "",
        tip: m.sin_datos ? `${mes(m.mes)}\nSin órdenes publicadas` : `${mes(m.mes)}\n${soles(m.monto_vigente)}\n${plural(m.ordenes, "orden", "órdenes")}`,
        hueco: m.sin_datos,
        partes: [{ clase: "", alto: 100 * (m.monto_vigente || 0) / mayor.monto_vigente }]
      })), true)}</div>`;
  }

  const chipOrden = texto => `<span class="chip ${texto === "Anulada" ? "no" : texto === "Devengada" ? "si" : "curso"}">${esc(texto)}</span>`;

  async function cargarTabla() {
    const turno = ++estado.turno.tabla;
    const f = filtrosOrdenes();
    const q = $("fOcBuscar").value.trim();
    try {
      const datos = await Api.kpi("ordenes", { ...f, q, limite: POR_PAGINA, desde: estado.ob.pagina * POR_PAGINA });
      if (turno !== estado.turno.tabla) return;
      estado.ob.ordenes = datos.items;
      $("comprasTableBody").innerHTML = datos.items.length ? datos.items.map((o, i) => `
        <tr class="oc-fila" data-i="${i}">
          <td class="num">${fecha(o.fecha)}</td>
          <td class="oc-desc"><button type="button" class="oc-abrir" aria-expanded="false"><span>${esc(legible(o.descripcion))}</span><small>${esc(o.proveedor)}</small></button></td>
          <td class="d num">${o.es_anulada ? `<s>${soles(o.monto)}</s>` : soles(o.monto)}</td>
          <td>${chipOrden(o.estado)}</td>
        </tr>`).join("") : `<tr><td colspan="4">${vacio(q ? `Ninguna orden contiene “${q}”.` : motivoSinOrdenes(f))}</td></tr>`;
      $("comprasTableBody").closest(".rollo").scrollTop = 0;
      $("comprasTotal").textContent = datos.total ? `${entero(datos.desde + 1)}–${entero(datos.desde + datos.items.length)} de ${entero(datos.total)}` : "";
      $("comprasPrev").disabled = estado.ob.pagina === 0;
      $("comprasNext").disabled = datos.desde + datos.items.length >= datos.total;
    } catch (error) {
      if (turno === estado.turno.tabla) errorOrdenes(error);
    }
  }

  function alternarOrden(tr) {
    const boton = tr.querySelector(".oc-abrir");
    if (tr.nextElementSibling?.classList.contains("oc-mas")) {
      tr.nextElementSibling.remove();
      boton.setAttribute("aria-expanded", "false");
      return;
    }
    const o = estado.ob.ordenes[Number(tr.dataset.i)];
    const monto = n => n === null ? "—" : `S/. ${Number(n).toLocaleString("es-PE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    boton.setAttribute("aria-expanded", "true");
    tr.insertAdjacentHTML("afterend", `<tr class="oc-mas"><td colspan="4">
      <dl class="datos">
        ${dato("Descripción", esc(o.descripcion), "ancho")}
        ${dato("Proveedor", esc(o.proveedor), "ancho")}
        ${dato("Número", esc(o.numero_orden))}${dato("Tipo", esc(o.tipo_orden))}${dato("Contratación", esc(o.tipo_contratacion))}${dato("Categoría", esc(o.categoria))}
        ${dato("Monto emitido", monto(o.monto))}${dato("Monto vigente", monto(o.monto_vigente))}
        ${dato("Obra", o.obra ? esc(o.obra) : "Sin identificar", "ancho")}
        ${o.obra ? dato("Cómo se asignó", esc(ASIGNACION[o.asignacion_obra] || o.asignacion_obra), "ancho") : ""}
      </dl>
      ${o.obra && o.cui !== estado.ob.sel ? `<button type="button" class="btn btn-sm btn-ghost" data-ir-obra="${esc(o.cui)}">Abrir la obra</button>` : ""}
    </td></tr>`);
  }

  function iniciarObras() {
    const vista = $("view-logistica");
    $("fObraBuscar").addEventListener("input", pintarLista);
    $("fObraProvincia").addEventListener("change", () => {
      pintarLista();
      if (estado.ob.sel === "") {
        pintarFicha();
        cargarOrdenes();
      }
    });
    ["fOcAnio", "fOcCategoria"].forEach(id => $(id).addEventListener("change", cargarOrdenes));
    let espera = null;
    $("fOcBuscar").addEventListener("input", () => {
      clearTimeout(espera);
      espera = setTimeout(() => {
        estado.ob.pagina = 0;
        $("fOcLimpiar").hidden = !($("fOcAnio").value || $("fOcCategoria").value || $("fOcBuscar").value);
        if ($("fOcBuscar").value) ponerModo("lista");
        cargarTabla();
      }, 300);
    });
    vista.addEventListener("click", evento => {
      const boton = evento.target.closest("button");
      const filaObra = evento.target.closest("#obFilas tr[data-cui]");
      if (filaObra) return elegirObra(filaObra.dataset.cui);
      const filaOrden = evento.target.closest("tr.oc-fila");
      if (filaOrden) return alternarOrden(filaOrden);
      if (!boton) return;
      const d = boton.dataset;
      if (boton.id === "obExportar") return exportarObras();
      if (boton.id === "obCartera") elegirObra("");
      else if (boton.id === "obVolver") {
        $("obMesa").classList.remove("ver-ficha");
        (vista.querySelector('.ob-nombre[aria-current="true"]') || $("obCartera")).focus();
      } else if (boton.id === "comprasPrev" || boton.id === "comprasNext") {
        estado.ob.pagina = Math.max(0, estado.ob.pagina + (boton.id === "comprasNext" ? 1 : -1));
        cargarTabla();
      } else if (boton.id === "fOcLimpiar") {
        ["fOcAnio", "fOcCategoria", "fOcBuscar"].forEach(id => { $(id).value = ""; });
        $("fOcAnio").focus();
        cargarOrdenes();
      } else if ("reintentar" in d) cargarObras();
      else if (d.orden) {
        const mismo = estado.ob.orden.campo === d.orden;
        estado.ob.orden = { campo: d.orden, sentido: mismo ? -estado.ob.orden.sentido : d.orden === "nombre" ? 1 : -1 };
        pintarLista();
      } else if (d.panel && boton.closest("#obSeg")) {
        estado.ob.panel = d.panel;
        ponerPanel(d.panel);
      } else if (d.modo) ponerModo(d.modo);
      else if (d.occat) {
        $("fOcCategoria").value = $("fOcCategoria").value === d.occat ? "" : d.occat;
        sinPerderFoco(cargarOrdenes, "occat", d.occat);
      } else if (d.verSolicitud) verSolicitud(d.verSolicitud);
      else if (d.irObra) elegirObra(d.irObra);
    });
    /* Flechas para recorrer la lista sin soltar el teclado. */
    $("obFilas").addEventListener("keydown", evento => {
      const paso = { ArrowDown: 1, ArrowUp: -1 }[evento.key];
      if (!paso) return;
      const botones = [...$("obFilas").querySelectorAll(".ob-nombre")];
      const destino = botones[botones.indexOf(evento.target) + paso];
      if (!destino) return;
      evento.preventDefault();
      destino.focus();
      if (!angosto.matches) elegirObra(destino.closest("tr").dataset.cui);
    });
  }

  function ponerModo(modo) {
    $("ocVistas").dataset.modo = modo;
    $("ocModo").querySelectorAll("[data-modo]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.modo === modo)));
  }

  function verObra(referencia) {
    estado.ob.pendiente = referencia;
    switchView("logistica");
  }

  /* Compatibilidad: abre la cartera completa de órdenes dentro de Obras. */
  function cargarCompras() {
    estado.ob.sel = "";
    return cargarObras();
  }

  function iniciar() {
    if (window.Chart) { // los gráficos de otros módulos heredan la tipografía
      Chart.defaults.font.family = '"Atkinson Next", "Segoe UI", system-ui, sans-serif';
      Chart.defaults.color = "#596388";
    }
    iniciarGlobo();
    iniciarResumen();
    iniciarObras();
  }

  /* Cifras del data mart para el informe */
  async function datosResumen() {
    const [filtros, pipeline, conversion, ciclo, pedidos, obras] = await Promise.all(
      ["filtros", "pipeline", "conversion", "ciclo", "pedidos", "obras"].map(recurso => Api.kpi(recurso)));
    return { filtros, pipeline, conversion, ciclo, pedidos, obras };
  }

  return { iniciar, cargarEjecutiva, cargarObras, cargarCompras, verObra, verSolicitud, datosResumen, decimal, entero, porcentaje, fecha, mes };
})();
