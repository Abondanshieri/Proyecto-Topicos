/* PRORRIDRE — "El campo de solicitudes": cada cuadro es una solicitud real,
   agrupada por lo que pasó con ella. Los grupos con detalle individual (las
   abiertas) permiten tocar la solicitud exacta; los demás, el grupo.
   Flujo.pintar(contenedor, grupos, opciones)
     grupos    [{ clave, nombre, n, color, items?: [{ id, tip }] }]
     opciones  { activo, elegida, alTocarGrupo(clave), alTocarCelda(id) } */
const Flujo = (() => {
  const SEPARACION = .75;  /* hueco entre grupos, en anchos de celda */
  const CELDA_MAXIMA = 48;
  let ultimo = null;
  let observador = null;
  let medida = ""; /* tamaño del último dibujo */

  /* Número de filas que deja las celdas más grandes dentro del espacio disponible. */
  function encajar(cantidades, ancho, alto) {
    const total = cantidades.reduce((suma, n) => suma + n, 0);
    let mejor = { filas: 1, lado: 0 };
    for (let filas = 1; filas <= Math.min(90, total); filas += 1) {
      const columnas = cantidades.reduce((suma, n) => suma + Math.ceil(n / filas), 0) + SEPARACION * (cantidades.length - 1);
      const lado = Math.min(ancho / columnas, alto / filas);
      if (lado > mejor.lado) mejor = { filas, lado };
    }
    mejor.lado = Math.min(CELDA_MAXIMA, mejor.lado);
    return mejor;
  }

  function dibujar(estreno = false) {
    if (!ultimo) return;
    const { caja, grupos, opciones } = ultimo;
    const visibles = grupos.filter(g => g.n > 0);
    caja.classList.toggle("enfocado", visibles.some(g => g.clave === opciones.activo));
    if (!visibles.length) {
      caja.innerHTML = '<p class="linea-vacia">Sin solicitudes con estos filtros.</p>';
      return;
    }
    const ancho = caja.clientWidth;
    const alto = caja.clientHeight;
    medida = `${ancho}x${alto}`;
    if (!ancho || !alto) return;
    const { filas, lado } = encajar(visibles.map(g => g.n), ancho, alto);
    const hueco = Math.max(1.5, lado * .16);
    const usado = lado * (visibles.reduce((s, g) => s + Math.ceil(g.n / filas), 0) + SEPARACION * (visibles.length - 1));
    let x = Math.max(0, (ancho - usado) / 2);
    const y = Math.max(0, (alto - filas * lado) / 2);
    const cuadro = (lado - hueco).toFixed(2);
    const radio = (lado * .18).toFixed(2);

    const partes = visibles.map(g => {
      const columnas = Math.ceil(g.n / filas);
      const activo = g.clave === opciones.activo ? " activo" : "";
      let trozo = `<rect data-grupo="${g.clave}" x="${x.toFixed(2)}" y="${y.toFixed(2)}" width="${(columnas * lado).toFixed(2)}" height="${(filas * lado).toFixed(2)}" fill="transparent"/>`;
      for (let i = 0; i < g.n; i += 1) {
        const item = g.items?.[i];
        const elegida = item && item.id === opciones.elegida ? " elegida" : "";
        trozo += `<rect class="celda${activo}${elegida}" data-grupo="${g.clave}"${item ? ` data-id="${esc(item.id)}"` : ""} data-tip="${esc(item ? item.tip : `${g.nombre}: ${g.n.toLocaleString("es-PE")}`)}" x="${(x + Math.floor(i / filas) * lado).toFixed(2)}" y="${(y + (i % filas) * lado).toFixed(2)}" width="${cuadro}" height="${cuadro}" rx="${radio}" fill="${g.color}"/>`;
      }
      x += (columnas + SEPARACION) * lado;
      return trozo;
    }).join("");

    caja.classList.toggle("estreno", estreno);
    caja.innerHTML = `<svg viewBox="0 0 ${ancho} ${alto}" aria-hidden="true">${partes}</svg>`;
  }

  function pintar(caja, grupos, opciones) {
    const estreno = !caja.querySelector("svg");
    ultimo = { caja, grupos, opciones };
    if (!observador) {
      observador = new ResizeObserver(() => {
        if (`${caja.clientWidth}x${caja.clientHeight}` !== medida) dibujar();
      });
      observador.observe(caja);
      caja.addEventListener("click", evento => {
        const celda = evento.target.closest("[data-grupo]");
        if (!celda) return;
        if (celda.dataset.id) ultimo.opciones.alTocarCelda(celda.dataset.id);
        else ultimo.opciones.alTocarGrupo(celda.dataset.grupo);
      });
    }
    dibujar(estreno);
  }

  return { pintar };
})();
