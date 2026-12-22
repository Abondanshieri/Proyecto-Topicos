/* PRORRIDRE — Inventario de red: tabla, filtros y ficha lateral. Todo se lee y se guarda en la base local. */
const InventoryUI = {
  devices: [],
  filtered: [],
  current: null,
  savedId: null,
  sortField: "ip",
  sortDirection: 1,
  toastTimer: null,

  types: [
    ["Computadora", "pc"], ["Laptop", "laptop"], ["Impresora", "impresora"], ["Servidor", "servidor"],
    ["Switch", "conmutador"], ["Router", "globo"], ["Deco", "red"], ["Celular/otro", "net-movil"], ["Desconocido", "info"]
  ],
  statusNames: { validado: "Validado", corregido: "Corregido", pendiente: "Pendiente" },
  netNames: { activo: "Responde", sin_respuesta: "Sin respuesta", desconocido: "Sin comprobar" },
  fieldNames: {
    ip: "IP", subred: "Subred", nombre: "Nombre", mac: "MAC", tipo: "Tipo", oficina: "Oficina", piso: "Piso",
    estado_validacion: "Revisión", usuario: "Usuario", fabricante: "Fabricante", observacion: "Observación",
    asignacion_original: "Asignación original", estado_red: "Respuesta"
  },
  actionNames: {
    crear: "Registrado", actualizar: "Modificado", eliminar: "Eliminado",
    deshacer_creacion: "Registro deshecho", deshacer_eliminacion: "Recuperado", deshacer_actualizacion: "Cambio deshecho"
  },
  formFields: ["nombre", "ip", "mac", "tipo", "piso", "oficina", "usuario", "estado_validacion", "fabricante", "observacion"],
  filterIds: ["inventorySearch", "inventoryFloorFilter", "inventoryTypeFilter", "inventoryOfficeFilter",
    "inventoryStatusFilter", "inventoryNetFilter", "inventorySubnetFilter"],

  byId(id) { return document.getElementById(id); },
  icon(name) { return `<svg class="ico" aria-hidden="true"><use href="#i-${name}"/></svg>`; },
  iconOf(type) { return this.types.find(([name]) => name === type)?.[1] || "info"; },
  floorName(floor) { return Number(floor) ? `Piso ${floor}` : "Sin piso"; },

  netMark(device) {
    const state = this.netNames[device.estado_red] ? device.estado_red : "desconocido";
    return `<span class="inv-red es-${state}">${this.netNames[state]}</span>`;
  },

  async load() {
    const body = this.byId("networkInventoryBody");
    if (!body) return false;
    try {
      const result = await Api.getNetworkInventory();
      this.devices = result.dispositivos;
      this.needsReload = false;
      this.fillSelect("inventoryOfficeFilter", "Oficina", result.oficinas);
      this.fillSelect("inventorySubnetFilter", "Subred", result.subredes);
      this.byId("fichaOficinas").innerHTML = result.oficinas.map(office => `<option value="${esc(office)}"></option>`).join("");
      const review = result.validacion;
      this.byId("inventoryProgressLabel").textContent =
        `${review.validado} validados, ${review.corregido} corregidos, ${review.pendiente} pendientes`;
      this.render();
      this.loadCheck();
      return true;
    } catch (error) {
      this.needsReload = true;
      // Con una lectura previa se conserva la tabla: es el último inventario conocido.
      if (this.devices.length) this.showToast(`Sin actualizar. ${error.message}`, true);
      else body.innerHTML = `<tr><td colspan="8" class="vacio"><p>${esc(error.message)}</p><button type="button" class="btn btn-sm btn-ghost" data-action="reload">Reintentar</button></td></tr>`;
      return false;
    }
  },

  fillSelect(id, label, values) {
    const select = this.byId(id);
    const current = select.value;
    select.innerHTML = `<option value="">${label}</option>` +
      values.map(value => `<option value="${esc(value)}">${esc(value)}</option>`).join("");
    if (values.includes(current)) select.value = current;
  },

  /* ── Comprobación de respuesta ── */
  async loadCheck() {
    try {
      const check = await Api.getRevision();
      this.byId("inventoryCheckInfo").textContent = check.fecha
        ? `Comprobado ${fechaCorta(check.fecha)}: responden ${check.responden} de ${check.total}`
        : "Respuesta sin comprobar";
    } catch {
      this.byId("inventoryCheckInfo").textContent = "";
    }
  },

  async check() {
    const button = this.byId("inventoryCheck");
    const label = button.querySelector("span");
    button.disabled = true;
    label.textContent = "Comprobando…";
    try {
      const result = await Api.revisarEquipos();
      await this.afterChange();
      this.showToast(`Responden ${result.responden} de ${result.total} equipos.`);
      document.dispatchEvent(new CustomEvent("revision:lista"));
    } catch (error) {
      this.showToast(error.message, true);
    } finally {
      button.disabled = false;
      label.textContent = "Comprobar";
    }
  },

  /* ── Tabla ── */
  getFiltered() {
    const value = id => this.byId(id).value;
    const query = value("inventorySearch").trim().toLocaleLowerCase();
    const matches = (filter, field) => !value(filter) || String(field ?? "") === value(filter);
    return this.devices.filter(device =>
      (!query || [device.ip, device.nombre, device.mac, device.usuario]
        .some(text => String(text || "").toLocaleLowerCase().includes(query))) &&
      matches("inventoryFloorFilter", device.piso) &&
      matches("inventoryTypeFilter", device.tipo) &&
      matches("inventoryOfficeFilter", device.oficina) &&
      matches("inventoryStatusFilter", device.estado_validacion) &&
      matches("inventoryNetFilter", device.estado_red) &&
      matches("inventorySubnetFilter", device.subred)
    ).sort((left, right) => this.sortDirection * String(left[this.sortField] ?? "")
      .localeCompare(String(right[this.sortField] ?? ""), "es", { numeric: true, sensitivity: "base" }));
  },

  render() {
    const body = this.byId("networkInventoryBody");
    if (!body) return;
    this.filterIds.forEach(id => this.byId(id).classList.toggle("con-valor", Boolean(this.byId(id).value)));
    this.byId("inventoryClearFilters").hidden = !this.filterIds.some(id => this.byId(id).value);
    document.querySelectorAll("#networkInventory th").forEach(th => {
      if (th.querySelector("[data-sort]")?.dataset.sort === this.sortField) {
        th.setAttribute("aria-sort", this.sortDirection === 1 ? "ascending" : "descending");
      } else th.removeAttribute("aria-sort");
    });

    this.filtered = this.getFiltered();
    const total = this.devices.length;
    this.byId("inventoryResultsCount").textContent = this.filtered.length === total
      ? `${total} equipos` : `${this.filtered.length} de ${total} equipos`;

    if (!this.filtered.length) {
      body.innerHTML = `<tr><td colspan="8" class="vacio"><p>${total ? "Nada coincide." : "Sin equipos registrados."}</p><button type="button" class="btn btn-sm btn-ghost" data-action="${total ? "clear" : "add"}">${total ? "Limpiar filtros" : "Agregar equipo"}</button></td></tr>`;
      return;
    }

    body.innerHTML = this.filtered.map(device => `<tr data-id="${device.id}"${device.id === this.savedId ? ' class="fila-guardada"' : ""}>
      <td class="c-nombre"><button type="button" class="inv-abrir">${this.icon(this.iconOf(device.tipo))}<span><b>${esc(device.nombre || "Sin nombre")}</b><small>${esc(device.oficina || this.floorName(device.piso))}</small></span></button></td>
      <td class="c-ip font-mono">${esc(device.ip)}</td>
      <td class="c-tipo">${esc(device.tipo)}</td>
      <td class="c-oficina" title="${esc(device.oficina)}">${esc(device.oficina || "—")}</td>
      <td class="c-piso num">${Number(device.piso) || "—"}</td>
      <td class="c-mac font-mono">${esc(device.mac || "—")}</td>
      <td class="c-revision"><span class="inv-revision es-${esc(device.estado_validacion)}">${this.statusNames[device.estado_validacion] || "Pendiente"}</span></td>
      <td class="c-red">${this.netMark(device)}</td>
    </tr>`).join("");
    this.savedId = null;
  },

  clearFilters() {
    this.filterIds.forEach(id => { this.byId(id).value = ""; });
    this.render();
  },

  /* Abre el inventario mostrando solo los equipos con esa respuesta ("" = todos). */
  showByResponse(state) {
    this.clearFilters();
    this.byId("inventoryNetFilter").value = state;
    this.render();
    switchSubTab(document.querySelector('#view-infraestructura [data-subtab="redinv"]'), "infraestructura");
  },

  /* ── Ficha lateral ── */
  openCard(device = null) {
    this.current = device;
    const form = this.byId("inventoryDeviceForm");
    const values = device || { tipo: "Computadora", piso: 0, estado_validacion: "pendiente" };
    this.formFields.forEach(name => { form.elements.namedItem(name).value = values[name] ?? ""; });
    this.byId("inventoryFormError").textContent = "";
    this.byId("fichaTitulo").textContent = device ? device.nombre || device.ip : "Nuevo equipo";
    this.byId("fichaRed").innerHTML = device
      ? this.netMark(device) + (device.ultima_vista ? `<span>visto ${esc(fechaCorta(device.ultima_vista))}</span>` : "")
      : "";
    ["fichaEliminar", "fichaDeshacer", "fichaDetalle", "fichaHistorial"].forEach(id => { this.byId(id).hidden = !device; });
    this.byId("fichaDetalle").open = false;
    this.byId("fichaHistorial").open = false;
    this.byId("inventoryHistoryContent").textContent = "";
    if (device) {
      const extra = [
        ["Subred", device.subred], ["Institución", device.institucion], ["Asignación original", device.asignacion_original],
        ["Fuente", device.fuente_origen]
      ].filter(([, text]) => text);
      this.byId("fichaDatos").innerHTML = extra.map(([name, text]) => `<div><dt>${name}</dt><dd>${esc(text)}</dd></div>`).join("");
    }
    UI.abrir("fichaEquipo");
    if (!device) form.elements.namedItem("nombre").focus();
  },

  closeCard() { UI.cerrar("fichaEquipo"); },

  errorText(error) {
    if (error.equipo) return `Esa IP ya la usa ${error.equipo}.`;
    if (error.status === 422) return "Revise la IP (192.168.1.100) y la MAC (AA:BB:CC:DD:EE:FF).";
    return error.message;
  },

  async save(event) {
    event.preventDefault();
    const device = this.current;
    const errorBox = this.byId("inventoryFormError");
    const submit = this.byId("inventorySaveButton");
    let data = Object.fromEntries(new FormData(event.currentTarget));
    errorBox.textContent = "";
    if (!data.ip.trim()) {
      errorBox.textContent = "Falta la IP.";
      return;
    }
    if (device) {
      data = Object.fromEntries(Object.entries(data)
        .filter(([name, value]) => value.trim() !== String(device[name] ?? "").trim()));
      if (!Object.keys(data).length) {
        this.closeCard();
        return;
      }
    }
    if ("piso" in data) data.piso = Number(data.piso);
    submit.disabled = true;
    try {
      const saved = device
        ? await Api.updateNetworkDevice(device.id, data)
        : await Api.createNetworkDevice(data);
      this.savedId = saved.id;
      this.closeCard();
      await this.afterChange();
      const remarked = device?.estado_validacion === "validado" && !data.estado_validacion && saved.estado_validacion === "corregido";
      this.showToast(!device ? "Equipo agregado." : remarked ? "Guardado. Quedó como «Corregido»." : "Guardado.");
    } catch (error) {
      errorBox.textContent = this.errorText(error);
    } finally {
      submit.disabled = false;
    }
  },

  /* ── Historial ── */
  historyValue(field, value) {
    if (field === "piso") return this.floorName(value);
    if (value === null || value === undefined || value === "") return "vacío";
    if (field === "estado_validacion") return this.statusNames[value] || String(value);
    if (field === "estado_red") return this.netNames[value] || String(value);
    return String(value);
  },

  // La base guarda la hora universal; aquí se muestra la hora local.
  historyDate(text) {
    const date = new Date(`${String(text).replace(" ", "T")}Z`);
    return Number.isNaN(date.getTime()) ? String(text) : date.toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
  },

  changedFields(event) {
    const before = event.valores_anteriores || {};
    const after = event.valores_nuevos || {};
    return Object.keys(after)
      .filter(field => this.fieldNames[field] && before[field] !== after[field])
      .map(field => ({ field, before: this.historyValue(field, before[field]), after: this.historyValue(field, after[field]) }));
  },

  historyDetail(event) {
    if (event.accion.endsWith("actualizar") || event.accion.endsWith("actualizacion")) {
      return this.changedFields(event)
        .map(change => `<li><b>${this.fieldNames[change.field]}</b> <s>${esc(change.before)}</s> <span class="solo-lector">pasó a</span>${this.icon("net-flecha")} ${esc(change.after)}</li>`)
        .join("");
    }
    const values = ["eliminar", "deshacer_creacion"].includes(event.accion) ? event.valores_anteriores : event.valores_nuevos;
    const text = [values?.nombre, values?.ip].filter(Boolean).join(", ");
    return text ? `<li>${esc(text)}</li>` : "";
  },

  async showHistory(id) {
    const content = this.byId("inventoryHistoryContent");
    content.textContent = "Cargando…";
    try {
      const history = await Api.getNetworkDeviceHistory(id);
      if (this.current?.id !== id) return;
      content.innerHTML = history.length
        ? `<ol class="historial">${history.map(event => `<li><header><strong>${esc(this.actionNames[event.accion] || event.accion)}</strong><time>${esc(this.historyDate(event.creado_al))}</time></header><ul>${this.historyDetail(event)}</ul></li>`).join("")}</ol>`
        : '<p class="nota">Sin cambios.</p>';
    } catch (error) {
      content.textContent = error.message;
    }
  },

  async afterChange() {
    await this.load();
    await window.Network3D?.refreshInventoryBuilding(this.devices);
  },

  async undoLast(id) {
    try {
      const [last] = await Api.getNetworkDeviceHistory(id);
      if (!last || last.accion === "deshacer_eliminacion") {
        this.showToast("No hay cambios por deshacer.");
        return;
      }
      const creating = last.accion === "crear";
      const accepted = await this.confirmar({
        titulo: creating ? "¿Deshacer el registro?" : "¿Deshacer el último cambio?",
        texto: creating
          ? "El equipo saldrá del inventario."
          : this.changedFields(last).map(change => `${this.fieldNames[change.field]}: vuelve a «${change.before}»`).join("\n"),
        aceptar: "Deshacer",
        peligro: creating
      });
      if (!accepted) return;
      await Api.undoNetworkDeviceChange(id);
      this.savedId = id;
      await this.afterChange();
      const restored = this.devices.find(device => device.id === id);
      if (restored) this.openCard(restored);
      else this.closeCard();
      this.showToast("Cambio deshecho.");
    } catch (error) {
      this.showToast(error.message, true);
    }
  },

  async deleteDevice(device) {
    const name = device.nombre || device.ip;
    const accepted = await this.confirmar({ titulo: `¿Eliminar ${name}?`, texto: device.ip, aceptar: "Eliminar", peligro: true });
    if (!accepted) return;
    try {
      await Api.deleteNetworkDevice(device.id);
      this.closeCard();
      await this.afterChange();
      this.showToast(`Se eliminó ${name}.`, false, {
        texto: "Recuperar",
        alPulsar: async () => {
          try {
            await Api.undoNetworkDeviceChange(device.id);
            this.savedId = device.id;
            await this.afterChange();
            this.showToast(`${name} volvió al inventario.`);
          } catch (error) {
            this.showToast(error.message, true);
          }
        }
      });
    } catch (error) {
      this.showToast(error.message, true);
    }
  },

  /* ── Avisos y confirmación ── */
  showToast(message, isError = false, action = null) {
    let toast = this.byId("inventoryToast");
    if (!toast) {
      toast = document.createElement("div");
      toast.id = "inventoryToast";
      toast.setAttribute("role", "status");
    }
    // Dentro del diálogo abierto, para que no quede tapado por su fondo.
    ([...document.querySelectorAll("dialog[open]")].pop() || document.body).appendChild(toast);
    toast.innerHTML = `${this.icon(isError ? "alerta" : "net-check")}<span>${esc(message)}</span>`;
    if (action) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = action.texto;
      button.addEventListener("click", () => {
        toast.classList.remove("visible");
        action.alPulsar();
      });
      toast.appendChild(button);
    }
    toast.className = `inventory-toast${isError ? " inventory-toast-error" : ""}${action ? " con-accion" : ""} visible`;
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => toast.classList.remove("visible", "con-accion"),
      action ? 15000 : Math.max(3500, String(message).length * 65));
  },

  confirmar({ titulo, texto, aceptar = "Aceptar", peligro = false }) {
    const dialog = this.byId("inventoryConfirmModal");
    if (dialog.open) return Promise.resolve(false);
    this.byId("inventoryConfirmTitle").textContent = titulo;
    this.byId("inventoryConfirmText").textContent = texto;
    const ok = this.byId("inventoryConfirmOk");
    ok.textContent = aceptar;
    ok.className = `btn btn-sm ${peligro ? "btn-danger" : "btn-primary"}`;
    dialog.returnValue = "";
    dialog.showModal();
    return new Promise(resolve => dialog.addEventListener("close", () => resolve(dialog.returnValue === "si"), { once: true }));
  },

  exportCsv() {
    if (!this.filtered.length) {
      this.showToast("No hay equipos que descargar.", true);
      return;
    }
    const columns = ["ip", "subred", "nombre", "mac", "tipo", "oficina", "piso_nombre", "estado_validacion"];
    // Un texto que empiece como fórmula no debe ejecutarse al abrir el archivo en una hoja de cálculo.
    const safe = value => /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
    const rows = [columns, ...this.filtered.map(device => columns.map(column => safe(String(device[column] ?? ""))))];
    const csv = "﻿" + rows.map(row => row.map(value => `"${value.replace(/"/g, '""')}"`).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "inventario-red.csv";
    link.click();
    URL.revokeObjectURL(url);
  },

  initialize() {
    const body = this.byId("networkInventoryBody");
    if (!body) return;
    const options = list => list.map(([value, text]) => `<option value="${value}">${text}</option>`).join("");
    const typeOptions = options(this.types.map(([name]) => [name, name]));
    const form = this.byId("inventoryDeviceForm");
    this.byId("inventoryTypeFilter").insertAdjacentHTML("beforeend", typeOptions);
    form.elements.namedItem("tipo").innerHTML = typeOptions;
    form.elements.namedItem("piso").innerHTML = options(Array.from({ length: 8 }, (_, floor) => [floor, this.floorName(floor)]));

    const on = (id, event, handler) => this.byId(id).addEventListener(event, handler);
    this.filterIds.forEach(id => on(id, "input", () => this.render()));
    on("inventoryClearFilters", "click", () => {
      this.clearFilters();
      this.byId("inventorySearch").focus();
    });
    on("inventoryAddButton", "click", () => this.openCard());
    on("inventoryCheck", "click", () => this.check());
    on("inventoryExportCsv", "click", () => this.exportCsv());
    form.addEventListener("submit", event => this.save(event));
    on("fichaEliminar", "click", () => this.current && this.deleteDevice(this.current));
    on("fichaDeshacer", "click", () => this.current && this.undoLast(this.current.id));
    on("fichaHistorial", "toggle", event => { if (event.target.open && this.current) this.showHistory(this.current.id); });
    on("inventoryConfirmOk", "click", () => this.byId("inventoryConfirmModal").close("si"));
    on("inventoryConfirmCancel", "click", () => this.byId("inventoryConfirmModal").close("no"));

    body.addEventListener("click", event => {
      const action = event.target.closest("button[data-action]")?.dataset.action;
      if (action === "reload") return this.load();
      if (action === "clear") return this.clearFilters();
      if (action === "add") return this.openCard();
      const id = Number(event.target.closest("tr[data-id]")?.dataset.id);
      const device = this.devices.find(item => item.id === id);
      if (device) this.openCard(device);
    });
    body.addEventListener("keydown", event => {
      if (!["ArrowDown", "ArrowUp"].includes(event.key)) return;
      const row = event.target.closest("tr");
      const next = event.key === "ArrowDown" ? row?.nextElementSibling : row?.previousElementSibling;
      if (!next) return;
      event.preventDefault();
      next.querySelector(".inv-abrir")?.focus();
    });
    document.querySelector("#networkInventory thead").addEventListener("click", event => {
      const field = event.target.closest("button[data-sort]")?.dataset.sort;
      if (!field) return;
      this.sortDirection = this.sortField === field ? -this.sortDirection : 1;
      this.sortField = field;
      this.render();
    });

    window.abrirModalNuevoDispositivo = () => this.openCard();
    this.load();
  }
};

/* Botón «Recargar equipos» de la vista 3D: vuelve a leer el inventario guardado (no escanea la red). */
window.actualizarEdificio = async button => {
  if (button) button.disabled = true;
  const loaded = await InventoryUI.load();
  await window.Network3D?.refreshInventoryBuilding(InventoryUI.devices);
  if (button) button.disabled = false;
  if (loaded) InventoryUI.showToast(`${InventoryUI.devices.length} equipos.`);
};

document.addEventListener("DOMContentLoaded", () => InventoryUI.initialize());
