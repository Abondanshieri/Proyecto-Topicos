/* PRORRIDRE — Actualizar datos: abre el portal oficial, recibe el archivo y muestra qué cambió. */
(() => {
  const PORTALES = {
    procesos: "https://contratacionesabiertas.oece.gob.pe/descargas",
    ordenes: "https://bi.seace.gob.pe/pentaho/api/repos/%3Apublic%3Aportal%3Adatosabiertos.html/content?userid=public&password=key"
  };
  const sesion = Auth.getSession();
  const boton = document.getElementById("btnCarga");
  if (!sesion || !["Directivo", "TI Admin"].includes(sesion.rol)) return;

  const tarjeta = (clave, titulo, formato) => `
    <a class="carga-portal" id="portal-${clave}" href="${PORTALES[clave]}" target="_blank" rel="noopener noreferrer">
      <b>${titulo}</b><span>${formato}</span>
      <em>Abrir portal <svg class="ico" aria-hidden="true"><use href="#i-net-flecha"/></svg></em>
    </a>`;

  const dialogo = document.createElement("dialog");
  dialogo.className = "carga";
  dialogo.setAttribute("aria-labelledby", "cargaTitulo");
  dialogo.innerHTML = `
    <header><h2 id="cargaTitulo">Actualizar datos</h2>
      <button type="button" class="icono-btn" data-cerrar aria-label="Cerrar">✕</button></header>
    <div data-paso="subir">
      <h3><i>1</i> Descargar</h3>
      <div class="carga-portales">
        ${tarjeta("procesos", "Procesos de selección", "Botón .CSV del mes")}
        ${tarjeta("ordenes", "Órdenes de compra", "Excel del mes")}
      </div>
      <h3><i>2</i> Subir</h3>
      <label class="carga-zona" id="cargaZona">
        <svg class="ico" aria-hidden="true"><use href="#i-net-descargar"/></svg>
        <b>Arrastre el archivo</b><span>o haga clic para elegirlo</span>
        <input type="file" id="cargaArchivo" accept=".zip,.xlsx">
      </label>
      <p class="carga-error" role="alert" hidden></p>
    </div>
    <div data-paso="proceso" hidden aria-live="polite">
      <div class="carga-giro" aria-hidden="true"></div><p class="carga-nombre"></p><b>Actualizando indicadores…</b>
    </div>
    <div data-paso="listo" hidden aria-live="polite">
      <div class="carga-ok" aria-hidden="true"><svg class="ico"><use href="#i-net-check"/></svg></div>
      <h3 class="carga-titular"></h3>
      <dl class="carga-cambios"></dl>
      <button type="button" class="btn btn-primary" data-ver>Ver indicadores</button>
    </div>`;
  document.body.append(dialogo);

  const q = s => dialogo.querySelector(s);
  const paso = nombre => dialogo.querySelectorAll("[data-paso]").forEach(p => { p.hidden = p.dataset.paso !== nombre; });
  const n = valor => Number(valor).toLocaleString("es-PE");
  const dia = iso => iso.split("-").reverse().join("/");
  let cargado = false, ocupado = false;

  function fallo(mensaje) {
    paso("subir");
    const aviso = q(".carga-error");
    aviso.textContent = mensaje;
    aviso.hidden = false;
  }

  async function subir(archivo) {
    if (!archivo || ocupado) return;
    ocupado = true;
    q(".carga-error").hidden = true;
    q(".carga-nombre").textContent = archivo.name;
    paso("proceso");
    const cuerpo = new FormData();
    cuerpo.append("archivo", archivo);
    try {
      const respuesta = await fetch(`${API_BASE}/datos/subir`, {
        method: "POST", body: cuerpo,
        headers: { Authorization: `Bearer ${localStorage.getItem("prorridre_token") || ""}` }
      });
      const r = await respuesta.json().catch(() => null);
      if (!respuesta.ok || !r) return fallo(typeof r?.detail === "string" ? r.detail : "No se pudo procesar el archivo.");
      if (!r.registros) return fallo(`El archivo no trae registros de PRORRIDRE${r.periodo ? ` (${r.periodo})` : ""}.`);
      cargado = true;
      q(".carga-titular").textContent = `${n(r.registros)} ${r.tipo === "órdenes" ? "órdenes" : "procesos"} cargados`;
      const fila = (nombre, a, b) => `<div><dt>${nombre}</dt><dd><s>${a}</s><strong>${b}</strong></dd></div>`;
      q(".carga-cambios").innerHTML =
        fila("Solicitudes", n(r.antes.solicitudes), n(r.ahora.solicitudes)) +
        fila("Órdenes", n(r.antes.ordenes), n(r.ahora.ordenes)) +
        fila("Datos al", dia(r.antes.fecha_corte), dia(r.ahora.fecha_corte));
      paso("listo");
    } catch {
      fallo(SIN_SERVIDOR);
    } finally {
      ocupado = false;
      q("#cargaArchivo").value = "";
    }
  }

  boton.hidden = false;
  boton.addEventListener("click", () => { paso("subir"); q(".carga-error").hidden = true; dialogo.showModal(); });
  q("[data-cerrar]").addEventListener("click", () => dialogo.close());
  q("[data-ver]").addEventListener("click", () => dialogo.close());
  dialogo.addEventListener("close", () => { if (cargado) location.reload(); });
  q("#cargaArchivo").addEventListener("change", e => subir(e.target.files[0]));
  const zona = q("#cargaZona");
  ["dragenter", "dragover"].forEach(t => zona.addEventListener(t, e => { e.preventDefault(); zona.classList.add("encima"); }));
  ["dragleave", "drop"].forEach(t => zona.addEventListener(t, e => { e.preventDefault(); zona.classList.remove("encima"); }));
  zona.addEventListener("drop", e => subir(e.dataTransfer.files[0]));
})();
