/* PRORRIDRE — Utilidades de interfaz compartidas.
   UI.contar(el, valor, formato)  cifra que avanza desde el valor anterior hasta el nuevo
   UI.deslizador(contenedor)      marca que se desliza hasta la pestaña activa (se aplica solo a
                                  la barra principal, .view-tabs y .segmentos al cargar la página)
   UI.reducido()                  true si la persona pidió menos movimiento
   UI.descargarCSV(nombre, columnas, filas)  baja un CSV; columnas: [{titulo, valor: campo|función}]
   UI.cajon(titulo, contenido, {ancho})  abre el cajón lateral común; contenido: nodo o HTML ya
                                  escapado con esc()
   UI.abrir(id) / UI.cerrar(id)   abre o cierra un <dialog>; sin id, cierra el cajón común
   En el HTML: [data-abrir="id"] abre un dialog y [data-cerrar] cierra el que lo contiene. */

/* esc() es global para toda la aplicación; aquí queda garantizado. */
if (typeof window.esc !== "function") {
  window.esc = valor => String(valor ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[c]);
}

const UI = (() => {
  const consulta = window.matchMedia("(prefers-reduced-motion: reduce)");
  const reducido = () => consulta.matches;
  const turnos = new WeakMap();

  function contar(el, valor, formato = String) {
    if (!el) return;
    const turno = (turnos.get(el) || 0) + 1;
    turnos.set(el, turno);
    if (valor === null || valor === undefined || Number.isNaN(Number(valor))) {
      delete el.dataset.valor;
      el.textContent = "—";
      return;
    }
    const fin = Number(valor);
    const primera = el.dataset.valor === undefined;
    const inicio = primera ? 0 : Number(el.dataset.valor);
    el.dataset.valor = fin;
    // La cifra final queda escrita aunque la pestaña esté en segundo plano y no haya fotogramas.
    if (reducido() || document.hidden || inicio === fin) {
      el.textContent = formato(fin);
      return;
    }
    const duracion = primera ? 600 : 300;
    const decimales = Number.isInteger(fin) ? 0 : 1;
    const arranque = performance.now();
    const paso = ahora => {
      if (turnos.get(el) !== turno) return;
      const t = Math.min(1, Math.max(0, (ahora - arranque) / duracion));
      const suave = 1 - Math.pow(1 - t, 4);
      el.textContent = formato(t === 1 ? fin : Number((inicio + (fin - inicio) * suave).toFixed(decimales)));
      if (t < 1) requestAnimationFrame(paso);
    };
    requestAnimationFrame(paso);
  }

  function deslizador(contenedor) {
    if (!contenedor || contenedor.dataset.deslizador) return;
    contenedor.dataset.deslizador = "1";
    const piezas = [...contenedor.children];
    const marca = document.createElement(contenedor.tagName === "UL" ? "li" : "span");
    marca.className = "deslizador";
    marca.setAttribute("aria-hidden", "true");
    contenedor.appendChild(marca);

    const mover = () => {
      const activo = contenedor.querySelector('.active, [aria-pressed="true"], [aria-selected="true"]');
      if (!activo || !activo.offsetWidth) return;
      const caja = contenedor.getBoundingClientRect();
      const pieza = activo.getBoundingClientRect();
      const x = pieza.left - caja.left + contenedor.scrollLeft - contenedor.clientLeft;
      const y = pieza.top - caja.top + contenedor.scrollTop - contenedor.clientTop;
      marca.style.width = `${pieza.width}px`;
      marca.style.height = `${pieza.height}px`;
      marca.style.transform = `translate(${x}px, ${y}px)`;
      contenedor.classList.add("con-deslizador");
      if (!marca.classList.contains("animado")) requestAnimationFrame(() => marca.classList.add("animado"));
    };

    new MutationObserver(cambios => {
      if (cambios.some(c => c.target !== marca && c.target !== contenedor)) mover();
    }).observe(contenedor, { subtree: true, attributes: true, attributeFilter: ["class", "aria-pressed", "aria-selected"] });
    // También las pestañas: un contador que aparece cambia su ancho sin cambiar el del contenedor.
    const tamanos = new ResizeObserver(mover);
    [contenedor, ...piezas].forEach(el => tamanos.observe(el));
    document.fonts?.ready.then(mover);
    mover();
  }

  function abrir(id) {
    const dialogo = document.getElementById(id);
    if (dialogo && !dialogo.open) dialogo.showModal();
    return dialogo;
  }

  function cerrar(id = "cajonComun") {
    document.getElementById(id)?.close();
  }

  function cajon(titulo, contenido, { ancho = false } = {}) {
    let dialogo = document.getElementById("cajonComun");
    if (!dialogo) {
      dialogo = document.createElement("dialog");
      dialogo.id = "cajonComun";
      dialogo.setAttribute("aria-labelledby", "cajonComunTitulo");
      dialogo.innerHTML = '<div class="cajon-cabeza"><h2 id="cajonComunTitulo"></h2><button type="button" class="btn-icono" data-cerrar aria-label="Cerrar"><svg class="ico" aria-hidden="true"><use href="#i-x"/></svg></button></div><div class="cajon-cuerpo"></div>';
      document.body.appendChild(dialogo);
    }
    dialogo.className = ancho ? "cajon ancho" : "cajon";
    dialogo.querySelector("#cajonComunTitulo").textContent = titulo;
    const cuerpo = dialogo.querySelector(".cajon-cuerpo");
    if (contenido instanceof Node) cuerpo.replaceChildren(contenido);
    else cuerpo.innerHTML = contenido ?? "";
    if (!dialogo.open) dialogo.showModal();
    cuerpo.scrollTop = 0;
    return dialogo;
  }

  let pulsado = null;
  document.addEventListener("pointerdown", evento => { pulsado = evento.target; });
  document.addEventListener("click", evento => {
    const objetivo = evento.target;
    if (!(objetivo instanceof Element)) return;
    const abre = objetivo.closest("[data-abrir]");
    if (abre) abrir(abre.dataset.abrir);
    objetivo.closest("[data-cerrar]")?.closest("dialog")?.close();
    // Pulsar fuera del cajón lo cierra (no si el gesto empezó dentro).
    if (objetivo.matches("dialog.cajon") && pulsado === objetivo && evento.clientX < objetivo.getBoundingClientRect().left) objetivo.close();
  });

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".nav-principal ul, .view-tabs, .segmentos").forEach(deslizador);
  });

  /* Descarga un CSV (UTF-8 con BOM, separador de coma) que abre bien en Excel. */
  function descargarCSV(nombre, columnas, filas) {
    const celda = v => {
      const texto = v === null || v === undefined ? "" : String(v);
      return /[",\n\r]/.test(texto) ? `"${texto.replace(/"/g, '""')}"` : texto;
    };
    const lineas = [columnas.map(c => celda(c.titulo)).join(",")]
      .concat(filas.map(f => columnas.map(c => celda(typeof c.valor === "function" ? c.valor(f) : f[c.valor])).join(",")));
    const blob = new Blob(["\ufeff" + lineas.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const enlace = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: nombre });
    document.body.append(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
  }

  return { contar, deslizador, reducido, cajon, abrir, cerrar, descargarCSV };
})();
