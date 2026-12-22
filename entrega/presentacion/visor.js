/* ---------- Visor de código: botón en todas las diapositivas (tecla C) ---------- */
(() => {
  const D = window.CODIGO; if (!D) return;
  const el = (tag, props = {}, ...hijos) => { const n = Object.assign(document.createElement(tag), props); n.append(...hijos); return n; };
  const boton = el("button", { type: "button", className: "abrir-codigo", innerHTML: "&lt;/&gt; Ver código <kbd>C</kbd>" });
  const pestanas = el("div", { role: "tablist" }); pestanas.style.cssText = "display:flex;flex-wrap:wrap;gap:.4em";
  const lista = el("select", { ariaLabel: "Abrir otro archivo" }, el("option", { value: "", textContent: "Otro archivo…" }),
    ...Object.entries(D.archivos).map(([k, a]) => el("option", { value: k, textContent: a.ruta.split("/").pop() })));
  const menos = el("button", { type: "button", textContent: "A−" }), mas = el("button", { type: "button", textContent: "A+" });
  const marca = el("button", { type: "button", textContent: "Siguiente resaltado ↓" }), cerrar = el("button", { type: "button", textContent: "Cerrar (Esc)" });
  const ruta = el("div", { className: "ruta" }), pre = el("pre", { tabIndex: 0 }), lado = el("aside");
  const visor = el("div", { id: "visor", role: "dialog", ariaLabel: "Código del proyecto" },
    el("header", {}, pestanas, lista, el("div", { className: "derecha" }, marca, menos, mas, cerrar)),
    el("div", { className: "cuerpo" }, el("div", { className: "hoja" }, ruta, pre), lado));
  document.body.append(boton, visor);
  let tam = 16, tramos = [], cual = 0;
  const saltar = i => { if (!tramos.length) return; cual = i % tramos.length; const l = pre.children[tramos[cual][0] - 1]; pre.scrollTop = l.offsetTop - pre.offsetTop - tam * 3; pre.scrollLeft = 0; };
  function pintar(clave, rangos) {
    const a = D.archivos[clave]; tramos = [...rangos].sort((x, y) => x[0] - y[0]);
    ruta.textContent = a.ruta + " · " + a.lineas.length + " líneas";
    pre.innerHTML = a.lineas.map((t, i) => `<div${tramos.some(([p, u]) => i + 1 >= p && i + 1 <= u) ? ' class="sel"' : ""}><b>${i + 1}</b><span>${t || " "}</span></div>`).join("");
    marca.hidden = tramos.length < 2; pre.scrollTop = 0; saltar(0);
  }
  function ver(vista, boton_) {
    [...pestanas.children].forEach(p => p.setAttribute("aria-selected", p === boton_));
    lista.value = "";
    const hijos = [el("h3", { textContent: vista.t }), el("ul", {}, ...vista.p.map(t => el("li", { textContent: t })))];
    if (vista.tabla) {
      const { titulo, cab, filas } = vista.tabla, fila = (tag, f) => el("tr", {}, ...f.map(t => el(tag, { textContent: t })));
      hijos.push(el("table", {}, el("caption", { textContent: titulo }), ...(filas.length === 1
        ? cab.map((c, i) => el("tr", {}, el("th", { textContent: c }), el("td", { textContent: filas[0][i] })))
        : [fila("th", cab), ...filas.map(f => fila("td", f))])));
    }
    if (vista.q) hijos.push(el("div", { className: "pregunta" }, el("b", { textContent: "Si pregunta: " + vista.q[0] }), vista.q[1]));
    lado.replaceChildren(...hijos);
    pintar(vista.a, vista.r);
  }
  function abrir() {
    const i = [...document.querySelectorAll(".slide")].findIndex(s => s.classList.contains("activa"));
    pestanas.replaceChildren(...D.diapos[i].map(vista => { const p = el("button", { type: "button", className: "pestana", role: "tab", textContent: vista.t }); p.onclick = () => ver(vista, p); return p; }));
    visor.classList.add("ver"); ver(D.diapos[i][0], pestanas.firstChild); pre.focus({ preventScroll: true });
  }
  const salir = () => { visor.classList.remove("ver"); document.activeElement?.blur(); };
  boton.onclick = () => { boton.blur(); abrir(); };
  cerrar.onclick = salir;
  marca.onclick = () => saltar(cual + 1);
  lista.onchange = () => { if (!lista.value) return; [...pestanas.children].forEach(p => p.setAttribute("aria-selected", false)); lado.replaceChildren(el("h3", { textContent: "Archivo completo" })); pintar(lista.value, []); };
  const zoom = d => { tam = Math.max(12, Math.min(26, tam + d)); visor.style.setProperty("--tam", tam + "px"); saltar(cual); };
  menos.onclick = () => zoom(-2); mas.onclick = () => zoom(2);
  // En captura: con el visor abierto las teclas no cambian de diapositiva
  addEventListener("keydown", e => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const c = e.key === "c" || e.key === "C";
    if (!visor.classList.contains("ver")) { if (c) { e.stopPropagation(); abrir(); } return; }
    e.stopPropagation();
    if (c || e.key === "Escape") { e.preventDefault(); salir(); }
  }, true);
})();
