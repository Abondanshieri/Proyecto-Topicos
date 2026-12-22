/* PRORRIDRE — Sistema: estado del servicio, cuentas y bitácora (solo perfil de Informática).
   Todo lo que se muestra lo calcula el servidor en /api/admin. */

const Sistema = (() => {
  const $ = id => document.getElementById(id);
  const ACCIONES = {
    acceso: ["Ingreso", "si"], acceso_fallido: ["Ingreso fallido", "no"], acceso_bloqueado: ["Cuenta bloqueada", "no"],
    acceso_denegado: ["Ingreso denegado", "no"], cuenta_creada: ["Cuenta creada", "curso"], registro_rechazado: ["Registro rechazado", "parada"],
    perfil_cambiado: ["Cambio de perfil", "curso"], cuenta_activada: ["Cuenta activada", "si"], cuenta_desactivada: ["Cuenta desactivada", "parada"]
  };
  const estado = { seccion: "estado", cuentas: null, filtro: "" };
  const numero = n => Number(n).toLocaleString("es-PE");
  const fechaHora = t => t ? t.replace("T", " ").slice(0, 16).split(" ").map((x, i) => i ? x : x.split("-").reverse().join("/")).join(" ") : "—";
  const chip = (texto, clase) => `<span class="chip ${clase}">${esc(texto)}</span>`;

  function mensaje(texto, error = false) {
    $("sisEstado").textContent = texto;
    $("sisEstado").classList.toggle("es-error", error);
  }

  function cifra(etiqueta, valor, pie = "") {
    return `<div class="sis-cifra"><span>${esc(etiqueta)}</span><strong>${esc(valor)}</strong>${pie ? `<small>${esc(pie)}</small>` : ""}</div>`;
  }

  async function pintarEstado() {
    const e = await Api.admin("/estado");
    const todos = e.controles_correctos === e.controles.length;
    $("sisCuerpo").innerHTML = `
      <div class="sis-rejilla">
        ${cifra("Versión", e.version, `Python ${e.python}`)}
        ${cifra("Hora del servidor", fechaHora(e.servidor_hora).slice(11), fechaHora(e.servidor_hora).slice(0, 10))}
        ${cifra("Datos al", fechaHora(e.fecha_corte).slice(0, 10), `${numero(e.solicitudes.total)} solicitudes`)}
        ${cifra("Cuentas activas", `${e.cuentas.activas} de ${e.cuentas.total}`)}
        ${cifra("Ingresos fallidos (24 h)", numero(e.accesos_fallidos_24h), e.accesos_fallidos_24h ? "Revise la bitácora" : "Sin incidentes")}
        ${cifra("Clave de sesión", e.clave_en_entorno ? "En entorno" : "En archivo", "Fuera del código fuente")}
      </div>
      <section class="panel sis-panel">
        <div class="panel-cabeza"><h2>Integridad del data mart</h2>${chip(todos ? "Todos los controles correctos" : "Hay controles con error", todos ? "si" : "no")}
          <span class="nota al-final">${e.controles_correctos} de ${e.controles.length} controles · ${numero(e.filas_total)} filas cargadas</span></div>
        <div class="panel-cuerpo sin-relleno">
          <div class="table-responsive"><table class="data-table">
            <thead><tr><th scope="col">Tabla</th><th scope="col" class="derecha">Filas</th><th scope="col">Archivo actualizado</th></tr></thead>
            <tbody>${e.tablas.map(t => `<tr><td><code>${esc(t.tabla)}</code></td><td class="derecha num">${numero(t.filas)}</td><td>${fechaHora(t.actualizado)}</td></tr>`).join("")}</tbody>
          </table></div>
          <details class="mas sis-controles"><summary>Ver los ${e.controles.length} controles de integridad</summary>
            <ul>${e.controles.map(c => `<li>${chip(c.correcto ? "Correcto" : `${c.huerfanas} con error`, c.correcto ? "si" : "no")} <code>${esc(c.control)}</code></li>`).join("")}</ul>
          </details>
        </div>
      </section>`;
  }

  async function pintarCuentas() {
    const datos = await Api.admin("/usuarios");
    estado.cuentas = datos;
    const yo = Auth.getSession()?.username;
    $("sisCuerpo").innerHTML = `
      <section class="panel sis-panel">
        <div class="panel-cabeza"><h2>Cuentas</h2><span class="nota al-final">Quien se registra elige Residente de obra o Abastecimiento; los demás perfiles se asignan aquí.</span></div>
        <div class="panel-cuerpo sin-relleno"><div class="table-responsive"><table class="data-table apilable">
          <thead><tr><th scope="col">Persona</th><th scope="col">Cargo</th><th scope="col">Perfil</th><th scope="col">Último ingreso</th><th scope="col">Estado</th><th scope="col"><span class="solo-lector">Acción</span></th></tr></thead>
          <tbody>${datos.usuarios.map(u => `<tr data-id="${u.id}">
            <td data-etiqueta="Persona"><b>${esc(u.nombre)}</b><br><small class="nota">${esc(u.username)} · DNI ${esc(u.dni)}</small></td>
            <td data-etiqueta="Cargo">${esc(u.cargo)}</td>
            <td data-etiqueta="Perfil"><select class="campo sis-rol" aria-label="Perfil de ${esc(u.nombre)}">${datos.roles.map(r => `<option value="${esc(r)}"${r === u.rol ? " selected" : ""}>${esc(r === "TI Admin" ? "Informática (administración)" : r)}</option>`).join("")}</select></td>
            <td data-etiqueta="Último ingreso">${fechaHora(u.ultimo_acceso)}</td>
            <td data-etiqueta="Estado">${chip(u.activo ? "Activa" : "Desactivada", u.activo ? "si" : "parada")}</td>
            <td><button type="button" class="btn btn-sm ${u.activo ? "btn-danger" : "btn-secondary"} sis-activo"${u.username === yo ? " disabled title=\"No puede desactivar su propia cuenta\"" : ""}>${u.activo ? "Desactivar" : "Activar"}</button></td>
          </tr>`).join("")}</tbody>
        </table></div></div>
      </section>`;
  }

  async function cambiarCuenta(fila, cambio) {
    mensaje("Guardando…");
    try {
      await Api.admin(`/usuarios/${fila.dataset.id}`, { metodo: "PUT", cuerpo: cambio });
      mensaje("Cambio guardado y anotado en la bitácora.");
    } catch (error) {
      mensaje(error.message, true);
    }
    await pintarCuentas();
  }

  async function pintarBitacora() {
    const datos = await Api.admin(`/auditoria?limite=200${estado.filtro ? `&accion=${encodeURIComponent(estado.filtro)}` : ""}`);
    estado.eventos = datos.eventos;
    const resumen = Object.entries(datos.ultimos_7_dias).map(([a, n]) => `${(ACCIONES[a] || [a])[0]}: ${n}`).join(" · ");
    $("sisCuerpo").innerHTML = `
      <section class="panel sis-panel">
        <div class="panel-cabeza">
          <h2>Bitácora de seguridad</h2>
          <select class="campo sis-filtro" id="sisFiltro" aria-label="Filtrar por hecho"><option value="">Todos los hechos</option>
            ${Object.entries(ACCIONES).map(([a, [t]]) => `<option value="${a}"${a === estado.filtro ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>
          <button class="btn btn-sm btn-ghost" type="button" id="sisCsv"><svg class="ico" aria-hidden="true"><use href="#i-net-descargar"/></svg>CSV</button>
          <span class="nota al-final">Últimos 7 días — ${esc(resumen || "sin hechos")}</span>
        </div>
        <div class="panel-cuerpo sin-relleno"><div class="table-responsive"><table class="data-table apilable">
          <thead><tr><th scope="col">Fecha</th><th scope="col">Hecho</th><th scope="col">Usuario</th><th scope="col">Detalle</th><th scope="col">Equipo</th></tr></thead>
          <tbody>${datos.eventos.length ? datos.eventos.map(ev => {
            const [texto, clase] = ACCIONES[ev.accion] || [ev.accion, ""];
            return `<tr><td data-etiqueta="Fecha" class="num">${fechaHora(ev.fecha)}</td><td data-etiqueta="Hecho">${chip(texto, clase)}</td>
              <td data-etiqueta="Usuario">${esc(ev.usuario)}</td><td data-etiqueta="Detalle">${esc(ev.detalle)}</td><td data-etiqueta="Equipo" class="num">${esc(ev.ip)}</td></tr>`;
          }).join("") : '<tr><td colspan="5"><p class="vacio">Sin hechos registrados.</p></td></tr>'}</tbody>
        </table></div></div>
      </section>`;
  }

  async function mostrar() {
    $("sisError").hidden = true;
    $("sisCuerpo").setAttribute("aria-busy", "true");
    try {
      await ({ estado: pintarEstado, cuentas: pintarCuentas, bitacora: pintarBitacora })[estado.seccion]();
      if (!$("sisEstado").classList.contains("es-error") && estado.seccion !== "cuentas") mensaje(`Actualizado a las ${new Date().toTimeString().slice(0, 5)}`);
    } catch (error) {
      $("sisError").hidden = false;
      $("sisError").querySelector("p").textContent = error.message;
    }
    $("sisCuerpo").removeAttribute("aria-busy");
  }

  function iniciar() {
    document.querySelectorAll("[data-sis]").forEach(boton => boton.addEventListener("click", () => {
      estado.seccion = boton.dataset.sis;
      document.querySelectorAll("[data-sis]").forEach(b => {
        b.classList.toggle("active", b === boton);
        b.setAttribute("aria-selected", String(b === boton));
      });
      mensaje("");
      mostrar();
    }));
    $("sisActualizar").addEventListener("click", () => { mensaje(""); mostrar(); });
    $("sisCuerpo").addEventListener("change", evento => {
      if (evento.target.matches(".sis-rol")) cambiarCuenta(evento.target.closest("tr"), { rol: evento.target.value });
      if (evento.target.id === "sisFiltro") { estado.filtro = evento.target.value; mostrar(); }
    });
    $("sisCuerpo").addEventListener("click", evento => {
      const boton = evento.target.closest(".sis-activo");
      if (boton) cambiarCuenta(boton.closest("tr"), { activo: boton.textContent.trim() === "Activar" });
      if (evento.target.closest("#sisCsv")) {
        UI.descargarCSV(`bitacora_prorridre_${new Date().toISOString().slice(0, 10)}.csv`, [
          { titulo: "Fecha", valor: "fecha" }, { titulo: "Hecho", valor: e => (ACCIONES[e.accion] || [e.accion])[0] },
          { titulo: "Usuario", valor: "usuario" }, { titulo: "Detalle", valor: "detalle" }, { titulo: "Equipo", valor: "ip" }
        ], estado.eventos || []);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", iniciar);
  return { cargar: mostrar };
})();
