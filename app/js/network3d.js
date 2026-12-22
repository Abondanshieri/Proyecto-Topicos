/* PRORRIDRE — Edificio en 3D. Inventario real de /api/infraestructura/dispositivos.
   Primera parte: cálculo puro (sin DOM ni WebGL), probado con Node.
   Segunda parte: el visor (clase PRORRIDRENetwork3D → window.Network3D). */
(() => {

const NETWORK3D_CONFIG = Object.freeze({
  floors: [1, 2, 3, 4, 5, 6, 7],
  floorSpacing: 5.8,
  explodedSpacing: 10,
  nodeSpacing: 3.2,
  innerMargin: 2.4,
  slabThickness: 0.36,
  zoneGap: 6,
  nodeHeight: 2.6,
  typeOrder: ["PC", "LAPTOP", "IMPRESORA", "SERVIDOR", "ROUTER", "SWITCH", "MOVIL_IOT", "DESCONOCIDO"],
  gatewayPrincipal: "192.168.1.1",
  gatewaySecundario: "192.168.68.1",
  centrales: ["192.168.1.1", "192.168.1.101", "192.168.68.1"],
});

// Los mismos colores en la leyenda (css/visor3d.css) y en las figuras.
const NETWORK3D_COLORES = Object.freeze({ activo: 0x2fd39a, sin_respuesta: 0xf2aa1f, desconocido: 0xaab4d8 });
const NETWORK3D_ESTADOS = Object.freeze({ activo: "Responde", sin_respuesta: "Sin respuesta", desconocido: "Sin comprobar" });
const NETWORK3D_TIPOS = Object.freeze({
  PC: "Computadora", LAPTOP: "Laptop", IMPRESORA: "Impresora", SERVIDOR: "Servidor",
  ROUTER: "Router", SWITCH: "Switch", MOVIL_IOT: "Celular o Wi-Fi", DESCONOCIDO: "Sin identificar",
});

function numericIp(ip) {
  const octets = String(ip || "").split(".").map(Number);
  return octets.length === 4 && octets.every(value => Number.isInteger(value) && value >= 0 && value <= 255)
    ? octets
    : [999, 999, 999, 999];
}

function compareIp(a, b) {
  const left = numericIp(a);
  const right = numericIp(b);
  for (let index = 0; index < 4; index += 1) {
    if (left[index] !== right[index]) return left[index] - right[index];
  }
  return 0;
}

function isValidDeviceIp(ip) {
  const octets = numericIp(ip);
  return octets[0] !== 999 && octets[3] !== 0 && octets[3] !== 255;
}

function normalizeText(value) {
  return String(value ?? "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
}

function deviceTypeKey(type) {
  const value = normalizeText(type);
  if (value.includes("laptop") || value.includes("portatil")) return "LAPTOP";
  if (value.includes("impresora") || value.includes("printer") || value.includes("canon") || value.includes("epson") || value.includes("kyocera")) return "IMPRESORA";
  if (value.includes("servidor") || value.includes("server") || value.includes("rack") || value.includes("nas")) return "SERVIDOR";
  if (value.includes("router") || value.includes("gateway") || value.includes("apu")) return "ROUTER";
  if (value.includes("switch")) return "SWITCH";
  if (value.includes("deco") || value.includes("celular") || value.includes("movil") || value.includes("iot")) return "MOVIL_IOT";
  if (value.includes("computadora") || value === "pc" || value.includes("desktop") || value.includes("workstation")) return "PC";
  return "DESCONOCIDO";
}

function deviceState(device) {
  return device.estado_red === "activo" || device.estado_red === "sin_respuesta" ? device.estado_red : "desconocido";
}

// Zona donde se dibuja el equipo: "infra", "iot", "1".."7" o "0" (sin piso).
function zoneOf(device) {
  const type = device._type || deviceTypeKey(device.tipo);
  if (NETWORK3D_CONFIG.centrales.includes(device.ip) || ["ROUTER", "SERVIDOR", "SWITCH"].includes(type)) return "infra";
  if (type === "MOVIL_IOT") return "iot";
  const floor = Number(device.piso);
  return NETWORK3D_CONFIG.floors.includes(floor) ? String(floor) : "0";
}

function zoneName(key) {
  if (key === "infra") return "Centrales";
  if (key === "iot") return "Celulares y Wi-Fi";
  if (key === "0") return "Sin piso";
  if (key === "all") return "Todo el edificio";
  return `Piso ${key}`;
}

function prepareDevices(list) {
  return (list || [])
    .filter(device => isValidDeviceIp(device.ip))
    .map(device => {
      const prepared = { ...device, piso: Number.isInteger(Number(device.piso)) ? Number(device.piso) : 0 };
      prepared._type = deviceTypeKey(device.tipo);
      prepared._zone = zoneOf(prepared);
      prepared._key = String(device.id ?? device.ip);
      return prepared;
    });
}

// Orden de lectura: pisos de arriba abajo, luego centrales, celulares y sin piso.
const NETWORK3D_ZONAS = Object.freeze(["7", "6", "5", "4", "3", "2", "1", "infra", "iot", "0"]);

function classify(devices) {
  const groups = new Map(NETWORK3D_ZONAS.map(key => [key, []]));
  devices.forEach(device => groups.get(device._zone).push(device));
  groups.forEach(list => list.sort((a, b) =>
    (NETWORK3D_CONFIG.typeOrder.indexOf(a._type) - NETWORK3D_CONFIG.typeOrder.indexOf(b._type)) || compareIp(a.ip, b.ip)));
  return groups;
}

function zoneSummary(groups) {
  return NETWORK3D_ZONAS.map(key => {
    const list = groups.get(key) || [];
    const count = state => list.filter(device => deviceState(device) === state).length;
    return { key, total: list.length, activo: count("activo"), sin_respuesta: count("sin_respuesta"), desconocido: count("desconocido") };
  });
}

function gridSize(count) {
  const columns = Math.max(1, Math.ceil(Math.sqrt(Math.max(count, 1) * 1.6)));
  const rows = Math.max(1, Math.ceil(Math.max(count, 1) / columns));
  const side = NETWORK3D_CONFIG.innerMargin * 2;
  return {
    columns, rows,
    width: Math.max(14, columns * NETWORK3D_CONFIG.nodeSpacing + side),
    depth: Math.max(11, rows * NETWORK3D_CONFIG.nodeSpacing + side),
  };
}

// Posición de cada zona y de cada equipo para una separación entre pisos dada.
function layoutBuilding(groups, spacing = NETWORK3D_CONFIG.floorSpacing) {
  const { floors, zoneGap, nodeSpacing, slabThickness } = NETWORK3D_CONFIG;
  const floorGrid = gridSize(Math.max(0, ...floors.map(floor => groups.get(String(floor)).length)));
  const zones = new Map();
  floors.forEach(floor => zones.set(String(floor), { ...floorGrid, cx: 0, cz: 0, y: (floor - 1) * spacing }));

  const infra = gridSize(groups.get("infra").length);
  zones.set("infra", { ...infra, cx: -(floorGrid.width + infra.width) / 2 - zoneGap, cz: 0, y: 0 });
  const iot = gridSize(groups.get("iot").length);
  const loose = gridSize(groups.get("0").length);
  const stack = iot.depth + loose.depth + 3;
  zones.set("iot", { ...iot, cx: (floorGrid.width + iot.width) / 2 + zoneGap, cz: stack / 2 - iot.depth / 2, y: 0 });
  zones.set("0", { ...loose, cx: (floorGrid.width + loose.width) / 2 + zoneGap, cz: -stack / 2 + loose.depth / 2, y: 0 });

  const positions = new Map();
  groups.forEach((list, key) => {
    const zone = zones.get(key);
    const rows = Math.max(1, Math.ceil(list.length / zone.columns));
    list.forEach((device, index) => {
      positions.set(device._key, {
        x: zone.cx + (index % zone.columns - (zone.columns - 1) / 2) * nodeSpacing,
        y: zone.y + slabThickness / 2,
        z: zone.cz + (Math.floor(index / zone.columns) - (rows - 1) / 2) * nodeSpacing,
      });
    });
  });
  return { zones, positions, floorGrid, spacing };
}

// Las ocho esquinas de cada zona pedida: es lo que la cámara debe encuadrar.
function zoneCorners(layout, keys) {
  const half = NETWORK3D_CONFIG.slabThickness / 2;
  const points = [];
  keys.forEach(key => {
    const zone = layout.zones.get(key);
    if (!zone) return;
    for (const x of [zone.cx - zone.width / 2, zone.cx + zone.width / 2]) {
      for (const y of [zone.y - half, zone.y + NETWORK3D_CONFIG.nodeHeight]) {
        for (const z of [zone.cz - zone.depth / 2, zone.cz + zone.depth / 2]) points.push([x, y, z]);
      }
    }
  });
  return points;
}

const NETWORK3D_VISTAS = Object.freeze({
  general: [0.46, 0.5, 1],
  planta: [0, 1, 0.002],
  frontal: [0, 0.07, 1],
});

const vec = {
  add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
  sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  scale: (a, s) => [a[0] * s, a[1] * s, a[2] * s],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  norm: a => { const length = Math.hypot(...a) || 1; return [a[0] / length, a[1] / length, a[2] / length]; },
};

/* Encuadre: centro y distancia para que todos los puntos quepan mirando desde `direction`.
   tanV y tanH son las tangentes de media apertura de la zona libre del lienzo. */
function fitCameraToPoints(points, direction, tanV, tanH, { margin = 1.06, minDistance = 14 } = {}) {
  const dir = vec.norm(direction);
  const right = vec.norm(vec.cross([0, 1, 0], dir));
  const up = vec.cross(dir, right);
  const bounds = [0, 1, 2].map(axis => [Math.min(...points.map(p => p[axis])), Math.max(...points.map(p => p[axis]))]);
  let center = bounds.map(([min, max]) => (min + max) / 2);
  const distanceFor = target => points.reduce((distance, point) => {
    const offset = vec.sub(point, target);
    const depth = vec.dot(offset, dir);
    return Math.max(distance,
      depth + (Math.abs(vec.dot(offset, right)) / tanH) * margin,
      depth + (Math.abs(vec.dot(offset, up)) / tanV) * margin);
  }, minDistance);
  let distance = distanceFor(center);
  // La perspectiva descentra la figura: se corrige el centro y se vuelve a medir.
  for (let pass = 0; pass < 3; pass += 1) {
    let minX = Infinity; let maxX = -Infinity; let minY = Infinity; let maxY = -Infinity;
    points.forEach(point => {
      const offset = vec.sub(point, center);
      const reach = Math.max(0.1, distance - vec.dot(offset, dir));
      const x = vec.dot(offset, right) / (reach * tanH);
      const y = vec.dot(offset, up) / (reach * tanV);
      minX = Math.min(minX, x); maxX = Math.max(maxX, x); minY = Math.min(minY, y); maxY = Math.max(maxY, y);
    });
    center = vec.add(center, vec.add(
      vec.scale(right, ((minX + maxX) / 2) * distance * tanH),
      vec.scale(up, ((minY + maxY) / 2) * distance * tanV)));
    distance = distanceFor(center);
  }
  return { target: center, distance, position: vec.add(center, vec.scale(dir, distance)) };
}

function toOrbit(position, target) {
  const [x, y, z] = vec.sub(position, target);
  const radius = Math.hypot(x, y, z) || 0.001;
  return { target: [...target], radius, theta: Math.atan2(x, z), phi: Math.acos(Math.max(-1, Math.min(1, y / radius))) };
}

function fromOrbit({ target, radius, theta, phi }) {
  return vec.add(target, [radius * Math.sin(phi) * Math.sin(theta), radius * Math.cos(phi), radius * Math.sin(phi) * Math.cos(theta)]);
}

const easeInOut = t => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

// La cámara viaja rodeando el punto mirado (no en línea recta, para no atravesar el edificio).
function mixOrbit(from, to, t) {
  let turn = (to.theta - from.theta) % (Math.PI * 2);
  if (turn > Math.PI) turn -= Math.PI * 2;
  if (turn < -Math.PI) turn += Math.PI * 2;
  return {
    target: from.target.map((value, axis) => value + (to.target[axis] - value) * t),
    radius: from.radius * (to.radius / from.radius) ** t,
    theta: from.theta + turn * t,
    phi: from.phi + (to.phi - from.phi) * t,
  };
}

function matchesFilters(device, { type = "", state = "", showIoT = true } = {}) {
  if (type && device._type !== type) return false;
  if (state && deviceState(device) !== state) return false;
  return showIoT || device._zone !== "iot";
}

// Búsqueda sin tildes por nombre, IP, MAC, usuario u oficina. Los aciertos exactos van primero.
function searchDevices(devices, query, limit = 8) {
  const term = normalizeText(query);
  if (!term) return [];
  const compactMac = term.replace(/[:-]/g, "");
  const scored = [];
  devices.forEach(device => {
    const name = normalizeText(device.nombre);
    const ip = String(device.ip || "");
    const mac = normalizeText(device.mac).replace(/[:-]/g, "");
    let score = 0;
    if (ip === term || name === term) score = 100;
    else if (/^\.?\d{1,3}$/.test(term) && ip.endsWith(`.${term.replace(".", "")}`)) score = 90;
    else if (name.startsWith(term)) score = 80;
    else if (name.includes(term)) score = 70;
    else if (ip.includes(term)) score = 60;
    else if (compactMac.length >= 4 && /^[0-9a-f]+$/.test(compactMac) && mac.includes(compactMac)) score = 50;
    else if ([device.usuario, device.oficina].some(value => normalizeText(value).includes(term))) score = 40;
    if (score) scored.push({ device, score });
  });
  return scored.sort((a, b) => b.score - a.score || compareIp(a.device.ip, b.device.ip)).slice(0, limit).map(item => item.device);
}

// Lista para anterior/siguiente: lo que cumple los filtros, dentro de la zona aislada.
function navigationList(groups, filters = {}) {
  const zone = filters.zone || "all";
  const list = [];
  NETWORK3D_ZONAS.forEach(key => {
    if (zone !== "all" && zone !== key) return;
    groups.get(key).forEach(device => { if (matchesFilters(device, filters)) list.push(device); });
  });
  return list;
}

function stepKey(keys, current, delta) {
  if (!keys.length) return null;
  const index = keys.indexOf(current);
  if (index < 0) return delta < 0 ? keys[keys.length - 1] : keys[0];
  return keys[(index + delta + keys.length * Math.ceil(Math.abs(delta) / keys.length + 1)) % keys.length];
}

function centralDevice(devices) {
  return devices.find(device => device.ip === NETWORK3D_CONFIG.gatewayPrincipal)
    || devices.find(device => device._type === "ROUTER")
    || devices.find(device => device._zone === "infra")
    || null;
}

/* Camino esquemático hasta el equipo central: equipo → centro del piso → montante → central.
   Un equipo de la subred 192.168.68.x pasa por su router; esa unión entre routers no está confirmada.
   No representa el recorrido físico de los cables. */
function pathToCentral(device, devices, layout) {
  const central = centralDevice(devices);
  if (!device || !central || central._key === device._key) return null;
  const secondary = devices.find(item => item.ip === NETWORK3D_CONFIG.gatewaySecundario);
  const viaSecondary = Boolean(secondary) && secondary._key !== central._key && secondary._key !== device._key
    && String(device.ip).startsWith("192.168.68.");
  const gate = viaSecondary ? secondary : central;
  const lift = 0.2;
  const at = key => { const p = layout.positions.get(key); return [p.x, p.y + lift, p.z]; };
  const start = at(device._key);
  const end = at(gate._key);
  const zone = layout.zones.get(device._zone);
  const points = [start];
  const stops = [device.nombre || device.ip];
  if (/^[1-7]$/.test(device._zone)) {
    const floorY = zone.y + NETWORK3D_CONFIG.slabThickness / 2 + lift;
    const riserX = -zone.width / 2 + 0.7;
    points.push([start[0], floorY, 0], [riserX, floorY, 0], [riserX, end[1], 0]);
    stops.push(zoneName(device._zone));
  } else if (device._zone !== gate._zone) {
    points.push([start[0], end[1], end[2]]);
  }
  points.push(end);
  stops.push(gate.nombre || gate.ip);
  let unconfirmed = null;
  const unconfirmedLink = viaSecondary || device.ip === NETWORK3D_CONFIG.gatewaySecundario;
  if (viaSecondary) {
    unconfirmed = [end, at(central._key)];
    stops.push(central.nombre || central.ip);
  } else if (unconfirmedLink) {
    unconfirmed = points.splice(0, points.length);
  }
  return { points, unconfirmed, stops, central };
}

const rectsOverlap = (a, b) => a.left < b.left + b.width && a.left + a.width > b.left && a.top < b.top + b.height && a.top + a.height > b.top;

/* Rótulos sin encimarse: por prioridad, cada uno prueba encima, a un lado, al otro y más arriba.
   El que no cabe no se dibuja (salvo los forzados: el seleccionado y el que está bajo el puntero). */
function placeLabels(items, area, occupied = [], limit = 40) {
  const taken = [...occupied];
  const placed = [];
  [...items].sort((a, b) => b.priority - a.priority).forEach(item => {
    if (placed.length >= limit && !item.force) return;
    const { x, y, width, height } = item;
    const options = [
      { left: x - width / 2, top: y - height - 6 },
      { left: x + 10, top: y - height / 2 },
      { left: x - width - 10, top: y - height / 2 },
      { left: x - width / 2, top: y - height * 2 - 14, leader: true },
    ];
    const inside = box => box.left >= 2 && box.top >= 2 && box.left + width <= area.width - 2 && box.top + height <= area.height - 2;
    let choice = options.find(option => {
      const box = { ...option, width, height };
      return inside(box) && !taken.some(other => rectsOverlap(box, other));
    });
    if (!choice) {
      if (!item.force) return;
      choice = {
        left: Math.max(2, Math.min(area.width - width - 2, options[0].left)),
        top: Math.max(2, Math.min(area.height - height - 2, options[0].top)),
      };
    }
    taken.push({ left: choice.left, top: choice.top, width, height });
    placed.push({ ...item, left: choice.left, top: choice.top, leader: Boolean(choice.leader) });
  });
  return placed;
}

// Solo se afirma la falta de enlace cuando la revisión lo dice; nunca se afirma que hay conexión.
function hasNoLink(status) {
  if (!status) return false;
  if (status.conectado === false || status.lan_operativa === false) return true;
  return status.cable_conectado === false && status.solo_wifi !== true && status.wifi_conectado !== true;
}

// Huella del inventario: si no cambió, refrescar no toca la escena ni la vista.
function inventorySignature(devices) {
  return devices.map(d => [d._key, d.ip, d.nombre, d.mac, d.tipo, d.piso, d.estado_red, d.ultima_vista, d.estado_validacion,
    d.usuario, d.oficina, d.fabricante, d.observacion, d.fuente_origen].join("\u0001")).sort().join("\u0002");
}

const NETWORK3D_CORE = Object.freeze({
  NETWORK3D_CONFIG, NETWORK3D_ZONAS, NETWORK3D_VISTAS, numericIp, compareIp, isValidDeviceIp, normalizeText,
  deviceTypeKey, deviceState, zoneOf, zoneName, prepareDevices, classify, zoneSummary, gridSize, layoutBuilding,
  zoneCorners, fitCameraToPoints, toOrbit, fromOrbit, easeInOut, mixOrbit, matchesFilters, searchDevices,
  navigationList, stepKey, centralDevice, pathToCentral, placeLabels, rectsOverlap, hasNoLink, inventorySignature, vec,
});
if (typeof module !== "undefined" && module.exports) module.exports = NETWORK3D_CORE;

if (typeof window === "undefined" || typeof document === "undefined") return;

/* ══════════ Visor ══════════ */

const NETWORK3D_FONDO = 0x0b1230;
const NETWORK3D_VISTA_GUARDADA = "prorridre.visor3d";

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

const movimientoReducido = window.matchMedia("(prefers-reduced-motion: reduce)");
const deviceName = device => device.nombre || device.ip;
const hex = number => `#${number.toString(16).padStart(6, "0")}`;
const formatDate = value => {
  const date = value ? new Date(value) : null;
  return date && !Number.isNaN(date.getTime())
    ? date.toLocaleString("es-PE", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
    : "";
};
const icon = name => `<svg class="ico" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const notify = (message, isError = false) => {
  if (typeof InventoryUI !== "undefined" && InventoryUI.showToast) InventoryUI.showToast(message, isError);
  else console.warn(message);
};

class PRORRIDRENetwork3D {
  constructor(containerId) {
    this.container = document.getElementById(containerId);
    this.canvasArea = document.getElementById("net3dCanvasArea");
    this.devices = [];
    this.byKey = new Map();
    this.groups = classify([]);
    this.layout = layoutBuilding(this.groups);
    this.signature = null;
    this.zone = "all";
    this.view = "general";
    this.filterType = "";
    this.filterState = "";
    this.showIoT = true;
    this.showLinks = false;
    this.showPath = true;
    this.exploded = false;
    this.spacing = NETWORK3D_CONFIG.floorSpacing;
    this.selected = null;
    this.hovered = null;
    this.ghostAbove = 0;
    this.userMoved = false;
    this.needsFit = true;
    this.visible = false;
    this.insets = { left: 0, right: 0, top: 0, bottom: 0 };
    this.uiBoxes = [];
    this.nodeRefs = new Map();
    this.nodeLabels = new Map();
    this.zoneTags = new Map();
    this.loadTurn = 0;
    this.loadedAt = 0;
    this.pointers = new Set();
    if (!this.container || !this.canvasArea) return;
    this.buildUi();
    this.bindUi();
    this.load();
  }

  byId(id) { return document.getElementById(id); }

  /* ── Interfaz superpuesta ── */
  buildUi() {
    const types = Object.entries(NETWORK3D_TIPOS).map(([key, name]) => `<option value="${key}">${name}</option>`).join("");
    const zones = ["1", "2", "3", "4", "5", "6", "7", "infra", "iot", "0"]
      .map(key => `<option value="${key}">${zoneName(key)}</option>`).join("");
    this.container.classList.add("v3d");
    this.container.insertAdjacentHTML("beforeend", `
      <div class="v3d-cima">
      <div class="v3d-barra">
        <div class="v3d-buscar">
          ${icon("net-lupa")}
          <input id="net3dSearch" type="search" autocomplete="off" spellcheck="false" placeholder="Nombre, IP o MAC" aria-label="Buscar un equipo" aria-controls="net3dSearchResults">
          <div id="net3dSearchResults" class="v3d-resultados" hidden></div>
        </div>
        <details id="network3dControls" class="v3d-filtros">
          <summary class="v3d-btn">Filtros <b id="net3dFilterCount" hidden></b></summary>
          <div class="v3d-menu">
            <label>Piso o zona<select id="net3dFloorFilter"><option value="all">Todo el edificio</option>${zones}</select></label>
            <label>Tipo<select id="net3dTypeFilter"><option value="">Todos</option>${types}</select></label>
            <label>Estado<select id="net3dStateFilter"><option value="">Todos</option>${Object.entries(NETWORK3D_ESTADOS).map(([key, name]) => `<option value="${key}">${name}</option>`).join("")}</select></label>
            <button id="net3dIoT" type="button" class="v3d-btn" aria-pressed="true">Celulares y Wi-Fi</button>
            <details class="mas"><summary>Figuras y controles</summary>
              <ul>
                <li>Pantalla con torre: computadora</li><li>Pantalla plegada: laptop</li><li>Caja con bandeja: impresora</li>
                <li>Bloque alto: servidor</li><li>Disco con antenas: router</li><li>Caja plana: switch</li>
                <li>Esfera: celular o Wi-Fi</li><li>Cubo: sin identificar</li>
              </ul>
              <ul>
                <li>Arrastrar: girar · rueda o pellizco: acercar</li><li>Clic derecho o dos dedos: desplazar</li>
                <li>Doble clic: enfocar</li><li>Arrastrar un equipo a otro piso: moverlo</li>
                <li><kbd>←↑→↓</kbd> girar · <kbd>Mayús</kbd>+flechas desplazar</li>
                <li><kbd>+</kbd> <kbd>−</kbd> acercar · <kbd>1</kbd>–<kbd>7</kbd> piso · <kbd>0</kbd> todo</li>
                <li><kbd>N</kbd> <kbd>P</kbd> siguiente y anterior · <kbd>R</kbd> inicio · <kbd>Esc</kbd> salir</li>
              </ul>
            </details>
          </div>
        </details>
      </div>
      <div class="v3d-vistas" role="group" aria-label="Vistas">
        <button type="button" class="v3d-btn" data-vista="general" aria-pressed="true">General</button>
        <button type="button" class="v3d-btn" data-vista="planta" aria-pressed="false">Planta</button>
        <button type="button" class="v3d-btn" data-vista="frontal" aria-pressed="false">Frontal</button>
        <button id="net3dExplode" type="button" class="v3d-btn v3d-corte" aria-pressed="false">Separar pisos</button>
        <button id="net3dLinks" type="button" class="v3d-btn" aria-pressed="false" title="Esquema de conexiones; no es el recorrido de los cables">Conexiones</button>
        <button id="net3dReset" type="button" class="v3d-btn" title="Vista inicial (R)">Inicio</button>
      </div>
      <div class="v3d-acciones">
        <button id="btnConectarPcModal" type="button" class="v3d-btn v3d-primario" aria-label="Agregar equipo">${icon("mas")}<span>Equipo</span></button>
        <button id="btnRunIpScan" type="button" class="v3d-btn" aria-label="Recargar el inventario" title="Recargar el inventario">${icon("refrescar")}</button>
      </div>
      </div>
      <nav id="network3dCounters" class="v3d-pisos" aria-label="Pisos y zonas"></nav>
      <div class="v3d-pie">
        <div id="network3dLegend" class="v3d-estados" role="group" aria-label="Filtrar por estado"></div>
        <div class="v3d-seguir" role="group" aria-label="Seguir equipos">
          <button type="button" class="v3d-btn v3d-paso" data-seguir="-1" aria-label="Equipo anterior (P)">‹</button>
          <output id="net3dPosition"></output>
          <button type="button" class="v3d-btn v3d-paso" data-seguir="1" aria-label="Equipo siguiente (N)">›</button>
          <button id="net3dTour" type="button" class="v3d-btn" aria-pressed="false">Recorrer sin respuesta</button>
        </div>
      </div>
      <canvas id="net3dMinimap" class="v3d-mapa" role="img" aria-label="Plano del edificio y posición de la cámara. Toque una zona para ir a ella."></canvas>
      <aside id="network3dPanel" class="v3d-ficha" aria-label="Equipo seleccionado" hidden></aside>
      <div id="network3dEmpty" class="v3d-vacio" role="status" hidden></div>
      <div id="network3dError" class="v3d-aviso" role="alert" hidden></div>
      <p id="net3dAnnounce" class="solo-lector" aria-live="polite"></p>
    `);
    this.canvasArea.tabIndex = 0;
    this.canvasArea.setAttribute("role", "application");
    this.canvasArea.setAttribute("aria-label", "Edificio en 3D. Flechas para girar, más y menos para acercar, números para elegir piso.");
    this.canvasArea.insertAdjacentHTML("beforeend", `<div class="v3d-rotulos" aria-hidden="true"></div><p class="v3d-soltar" hidden></p>`);
    this.labelLayer = this.canvasArea.querySelector(".v3d-rotulos");
    this.dropHint = this.canvasArea.querySelector(".v3d-soltar");
    if (window.matchMedia("(max-width: 700px)").matches) this.byId("net3dSearch").placeholder = "Buscar equipo";
  }

  bindUi() {
    const on = (id, type, handler) => this.byId(id).addEventListener(type, handler);
    on("net3dFloorFilter", "change", event => this.selectFloor(event.target.value || "all"));
    on("net3dTypeFilter", "change", event => this.setFilter("filterType", event.target.value));
    on("net3dStateFilter", "change", event => this.setFilter("filterState", event.target.value));
    on("net3dIoT", "click", () => this.setFilter("showIoT", !this.showIoT));
    on("net3dExplode", "click", () => this.toggleExploded());
    on("net3dLinks", "click", () => {
      this.showLinks = !this.showLinks;
      this.refreshLinks();
      this.applyState();
    });
    on("net3dReset", "click", () => this.resetView());
    on("net3dTour", "click", () => (this.tour ? this.stopTour() : this.startTour()));
    on("btnConectarPcModal", "click", () => window.abrirModalNuevoDispositivo?.());
    on("btnRunIpScan", "click", async event => {
      const button = event.currentTarget;
      button.disabled = true;
      if (window.actualizarEdificio) await window.actualizarEdificio(button);
      else await this.load();
      button.disabled = false;
    });
    this.container.querySelector(".v3d-vistas").addEventListener("click", event => {
      const button = event.target.closest("[data-vista]");
      if (button) this.setView(button.dataset.vista);
    });
    this.container.querySelector(".v3d-seguir").addEventListener("click", event => {
      const button = event.target.closest("[data-seguir]");
      if (button) { this.stopTour(); this.follow(Number(button.dataset.seguir)); }
    });
    on("network3dCounters", "click", event => {
      const button = event.target.closest("button[data-ver-piso]");
      if (!button) return;
      const key = button.dataset.verPiso;
      this.selectFloor(this.zone === key ? "all" : key);
    });
    on("network3dLegend", "click", event => {
      const button = event.target.closest("button[data-estado]");
      if (button) this.setFilter("filterState", this.filterState === button.dataset.estado ? "" : button.dataset.estado);
    });
    on("network3dEmpty", "click", event => {
      if (event.target.closest("[data-net3d='quitar']")) this.resetView();
      if (event.target.closest("[data-net3d='agregar']")) window.abrirModalNuevoDispositivo?.();
    });
    on("network3dError", "click", event => {
      if (event.target.closest("[data-net3d='reintentar']")) this.load();
      if (event.target.closest("[data-net3d='cerrar']")) this.hideError();
    });
    on("network3dPanel", "click", event => this.onPanelClick(event));
    on("network3dPanel", "change", () => this.syncSaveButton());
    on("net3dSearch", "input", event => this.showSearchResults(event.target.value));
    on("net3dSearch", "focus", event => this.showSearchResults(event.target.value));
    on("net3dSearch", "keydown", event => this.onSearchKey(event));
    on("net3dSearchResults", "keydown", event => this.onSearchKey(event));
    on("net3dSearchResults", "click", event => {
      const button = event.target.closest("button[data-key]");
      if (button) this.goTo(button.dataset.key);
    });
    on("net3dMinimap", "click", event => this.onMinimapClick(event));
    document.addEventListener("pointerdown", event => {
      if (!event.target.closest?.(".v3d-buscar")) this.clearSearchResults();
      const filters = this.byId("network3dControls");
      if (filters.open && !filters.contains(event.target)) filters.open = false;
    });
    document.addEventListener("keydown", event => this.onKey(event));
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) { this.stopTour(); this.cancelFrame(); } else this.requestRender();
    });
    window.addEventListener("resize", () => { this.updateHeight(); this.resize(); });
    window.addEventListener("pagehide", () => this.saveView());
    document.fonts?.ready.then(() => { [...this.nodeLabels.values(), ...this.zoneTags.values()].forEach(item => { item.width = 0; }); this.resize(); });
    if (typeof IntersectionObserver !== "undefined") {
      new IntersectionObserver(entries => this.setVisible(entries.at(-1).isIntersecting)).observe(this.container);
    } else this.setVisible(true);
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => this.resize()).observe(this.container);
  }

  setVisible(visible) {
    this.visible = visible;
    if (!visible) { this.stopTour(); this.cancelFrame(); return; }
    this.updateHeight();
    this.resize();
    // La barra de la Red puede cambiar de alto al llegar sus datos: se mide de nuevo.
    setTimeout(() => { if (this.visible) { this.updateHeight(); this.resize(); } }, 400);
    if (this.loadedAt && Date.now() - this.loadedAt > 60000) this.load();
    this.requestRender();
  }

  // El visor llega hasta el borde inferior de la ventana, sea cual sea el alto de la cabecera.
  updateHeight() {
    const rect = this.container.getBoundingClientRect();
    if (!rect.width) return;
    let top = rect.top + window.scrollY;
    let below = 0;
    for (let node = this.container.parentElement; node && node !== document.body; node = node.parentElement) {
      top += node.scrollTop;
      below += parseFloat(getComputedStyle(node).paddingBottom) || 0;
    }
    const height = Math.max(400, Math.floor(window.innerHeight - top - Math.min(below, 24)));
    this.container.style.setProperty("--v3d-alto", `${height}px`);
  }

  /* ── Datos ── */
  async load() {
    const turn = ++this.loadTurn;
    if (!this.signature) this.showLoading();
    try {
      const response = await Api.getNetworkInventory();
      if (!response || !Array.isArray(response.dispositivos)) throw new Error("La respuesta no trae equipos.");
      if (turn !== this.loadTurn) return;
      this.hideError();
      this.setDevices(response.dispositivos);
      this.loadedAt = Date.now();
    } catch (error) {
      if (turn === this.loadTurn) this.showError(error.message);
    }
  }

  // Sin cambios no se toca nada; con cambios se reconstruye sin mover la cámara ni perder la selección.
  setDevices(list) {
    const devices = prepareDevices(list);
    const signature = inventorySignature(devices);
    if (signature === this.signature) return;
    this.devices = devices;
    this.byKey = new Map(devices.map(device => [device._key, device]));
    this.groups = classify(devices);
    this.layout = layoutBuilding(this.groups, this.spacing);
    this.lastSeen = devices.map(device => device.ultima_vista).filter(Boolean).sort().at(-1) || null;
    if (this.selected && !this.byKey.has(this.selected)) this.selected = null;
    this.stopTour();
    this.renderCounters();
    if (!this.renderer && !this.initScene()) return;
    this.signature = signature;
    this.rebuild();
    this.renderPanel();
    this.applyState();
    if (this.needsFit) this.resize();
  }

  refreshInventoryBuilding() { return this.load(); }

  // Quien revisa la conexión avisa aquí. Con enlace o sin él, el edificio se ve igual:
  // solo cambia la línea del pie y se aprovecha para volver a leer el inventario.
  async updateStatus(data) {
    if (data) {
      const offline = hasNoLink(data);
      if (offline !== this.offline) { this.offline = offline; this.renderLegend(); }
    }
    if (Array.isArray(data?.dispositivos) && data.dispositivos.every(item => item && item.ip && "estado_red" in item)) {
      this.setDevices(data.dispositivos);
    } else if (this.loadedAt && Date.now() - this.loadedAt > 20000) await this.load();
  }

  async verificarConexionCable() { await this.updateStatus(null); }

  showLoading() {
    const box = this.byId("network3dError");
    box.hidden = false;
    box.className = "v3d-aviso es-carga";
    box.textContent = "Cargando equipos…";
  }

  showError(message, retry = true) {
    const box = this.byId("network3dError");
    box.hidden = false;
    box.className = `v3d-aviso ${this.signature ? "es-linea" : "es-error"}`;
    box.title = message || "";
    const text = !retry ? message : this.signature ? "Sin actualizar: se ve la última lectura." : "No se pudo leer el inventario.";
    box.innerHTML = `<span>${escapeHtml(text)}</span>${retry ? `<button type="button" class="v3d-btn" data-net3d="reintentar">Reintentar</button>` : ""}${this.signature ? `<button type="button" class="v3d-btn" data-net3d="cerrar" aria-label="Cerrar aviso">${icon("x")}</button>` : ""}`;
  }

  hideError() { this.byId("network3dError").hidden = true; }

  announce(text) { this.byId("net3dAnnounce").textContent = text; }

  /* ── Escena ── */
  initScene() {
    try {
      if (typeof THREE === "undefined" || !THREE.OrbitControls) throw new Error("Falta la librería 3D.");
      this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    } catch (error) {
      console.error("[Network3D] No se puede dibujar en 3D", error);
      this.showError("Este navegador no dibuja en 3D. Los equipos están en la pestaña de inventario.", false);
      return false;
    }
    const renderer = this.renderer;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.domElement.className = "v3d-lienzo";
    this.canvasArea.prepend(renderer.domElement);
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(NETWORK3D_FONDO);
    this.scene.fog = new THREE.Fog(NETWORK3D_FONDO, 100, 400);
    this.camera = new THREE.PerspectiveCamera(36, 2, 0.5, 2000);
    this.camera.position.set(40, 45, 90);

    this.controls = new THREE.OrbitControls(this.camera, renderer.domElement);
    Object.assign(this.controls, {
      enableDamping: true, dampingFactor: 0.14, rotateSpeed: 0.75, zoomSpeed: 0.9, panSpeed: 0.9,
      screenSpacePanning: true, minDistance: 7, maxDistance: 700, maxPolarAngle: Math.PI * 0.495,
    });
    this.controls.addEventListener("change", () => this.requestRender());
    this.controls.addEventListener("start", () => { this.userMoved = true; this.tween = null; });
    this.controls.addEventListener("end", () => this.saveView());

    const grid = new THREE.GridHelper(240, 60, 0x2b3a75, 0x1b2656);
    grid.position.y = -0.45;
    this.scene.add(grid);
    this.world = new THREE.Group();
    this.marks = new THREE.Group();
    this.linkGroup = new THREE.Group();
    this.scene.add(this.world, this.linkGroup, this.marks);

    this.raycaster = new THREE.Raycaster();
    this.matrix = new THREE.Matrix4();
    this.color = new THREE.Color();
    this.vector = new THREE.Vector3();
    this.geometries = this.buildGeometries();
    this.bindCanvas();
    renderer.domElement.addEventListener("webglcontextlost", event => event.preventDefault());
    renderer.domElement.addEventListener("webglcontextrestored", () => this.requestRender());
    return true;
  }

  /* Cada tipo de equipo es una sola geometría con las caras sombreadas de antemano: sin luces que
     quemen los colores, la cara de frente muestra exactamente el color de la leyenda. */
  buildGeometries() {
    const box = (w, h, d, x, y, z) => new THREE.BoxGeometry(w, h, d).translate(x, y, z);
    const cylinder = (r, h, sides, x, y, z) => new THREE.CylinderGeometry(r, r, h, sides).translate(x, y, z);
    const parts = {
      PC: [box(1.5, 1, 0.12, -0.3, 1.05, 0), box(0.18, 0.46, 0.16, -0.3, 0.32, 0), box(0.72, 0.09, 0.55, -0.3, 0.045, 0.06), box(0.5, 1.28, 0.8, 0.84, 0.64, 0)],
      LAPTOP: [box(1.7, 0.14, 1.15, 0, 0.07, 0.12), box(1.7, 1.08, 0.1, 0, 0.68, -0.5)],
      IMPRESORA: [box(1.7, 0.86, 1.3, 0, 0.43, 0), box(1.2, 0.3, 0.85, 0, 1.01, -0.15), box(1.15, 0.08, 0.42, 0, 0.5, 0.84)],
      SERVIDOR: [box(1.35, 2.4, 1.35, 0, 1.2, 0), box(1, 0.12, 0.06, 0, 1.85, 0.7), box(1, 0.12, 0.06, 0, 1.45, 0.7), box(1, 0.12, 0.06, 0, 1.05, 0.7)],
      ROUTER: [cylinder(0.9, 0.42, 22, 0, 0.21, 0), cylinder(0.07, 1.25, 6, -0.5, 1, -0.25), cylinder(0.07, 1.25, 6, 0, 1, -0.25), cylinder(0.07, 1.25, 6, 0.5, 1, -0.25)],
      SWITCH: [box(1.95, 0.55, 1.15, 0, 0.275, 0), box(1.5, 0.12, 0.06, 0, 0.3, 0.6)],
      MOVIL_IOT: [new THREE.SphereGeometry(0.56, 16, 12).translate(0, 0.56, 0)],
      DESCONOCIDO: [box(1.02, 1.02, 1.02, 0, 0.51, 0)],
    };
    return Object.fromEntries(Object.entries(parts).map(([type, list]) => [type, this.mergeShaded(list)]));
  }

  mergeShaded(list) {
    const positions = [];
    const colors = [];
    list.forEach(source => {
      const geometry = source.index ? source.toNonIndexed() : source;
      const position = geometry.getAttribute("position");
      const normal = geometry.getAttribute("normal");
      for (let i = 0; i < position.count; i += 1) {
        const ny = normal.getY(i);
        const nz = normal.getZ(i);
        const shade = Math.max(0.5, Math.min(1, 0.76 + 0.24 * Math.max(nz, 0) + 0.17 * Math.max(ny, 0)
          - 0.08 * Math.max(-nz, 0) - 0.26 * Math.max(-ny, 0) - 0.07 * Math.max(-normal.getX(i), 0)));
        positions.push(position.getX(i), position.getY(i), position.getZ(i));
        colors.push(shade, shade, shade);
      }
      if (geometry !== source) geometry.dispose();
      source.dispose();
    });
    const merged = new THREE.BufferGeometry();
    merged.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    merged.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
    merged.computeBoundingSphere();
    return merged;
  }

  // Libera la memoria de la tarjeta gráfica; las geometrías de los equipos se reutilizan.
  clearGroup(group) {
    const shared = new Set(Object.values(this.geometries || {}));
    group.traverse(child => {
      if (child.geometry && !shared.has(child.geometry)) child.geometry.dispose();
      [].concat(child.material || []).forEach(material => material.dispose());
      if (child.isInstancedMesh) child.dispose();
    });
    group.clear();
  }

  rebuild() {
    this.clearGroup(this.world);
    this.slabs = new Map();
    this.meshes = [];
    this.nodeRefs.clear();
    this.nodeLabels.forEach(item => item.element.remove());
    this.nodeLabels.clear();
    this.zoneTags.forEach(item => item.element.remove());
    this.zoneTags.clear();
    this.hovered = null;

    const basic = options => new THREE.MeshBasicMaterial(options);
    const unit = new THREE.BoxGeometry(1, 1, 1);
    NETWORK3D_ZONAS.forEach(key => {
      const zone = this.layout.zones.get(key);
      const list = this.groups.get(key);
      const isFloor = /^[1-7]$/.test(key);
      if (!isFloor && !list.length) return;
      const group = new THREE.Group();
      const color = isFloor ? (Number(key) % 2 ? 0x202c62 : 0x27356f) : key === "infra" ? 0x27408f : key === "iot" ? 0x2e2a68 : 0x2a3252;
      const geometry = new THREE.BoxGeometry(zone.width, NETWORK3D_CONFIG.slabThickness, zone.depth);
      const slab = new THREE.Mesh(geometry, basic({ color, transparent: true, opacity: 0.88 }));
      slab.userData.zone = key;
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry),
        new THREE.LineBasicMaterial({ color: 0x7284d6, transparent: true, opacity: 0.8 }));
      group.add(slab, edges);
      // Franja del borde delantero: reparto de la zona entre sin respuesta, sin comprobar y los que responden.
      const bars = [];
      let from = -zone.width / 2;
      ["sin_respuesta", "desconocido", "activo"].forEach(state => {
        const amount = list.filter(device => deviceState(device) === state).length;
        if (!amount) return;
        const width = (amount / list.length) * zone.width;
        const bar = new THREE.Mesh(unit.clone(), basic({ color: NETWORK3D_COLORES[state], transparent: true }));
        bar.scale.set(Math.max(0.05, width - 0.12), 0.46, 0.14);
        bar.position.set(from + width / 2, -0.05, zone.depth / 2 + 0.08);
        from += width;
        bars.push(bar);
        group.add(bar);
      });
      group.position.set(zone.cx, zone.y, zone.cz);
      this.world.add(group);
      this.slabs.set(key, { group, slab, edges, bars });
      this.createZoneTag(key, list);
    });
    unit.dispose();

    // Cuatro aristas verticales: los siete pisos se leen como un solo edificio.
    const { width, depth } = this.layout.floorGrid;
    const corners = [];
    [-1, 1].forEach(x => [-1, 1].forEach(z => corners.push(x * width / 2, 0, z * depth / 2, x * width / 2, 1, z * depth / 2)));
    const pillarGeometry = new THREE.BufferGeometry();
    pillarGeometry.setAttribute("position", new THREE.Float32BufferAttribute(corners, 3));
    this.pillars = new THREE.LineSegments(pillarGeometry, new THREE.LineBasicMaterial({ color: 0x46579f, transparent: true, opacity: 0.55 }));
    this.pillars.scale.y = 6 * this.spacing;
    this.world.add(this.pillars);

    const byType = new Map();
    this.devices.forEach(device => {
      if (!byType.has(device._type)) byType.set(device._type, []);
      byType.get(device._type).push(device);
    });
    this.ghosts = [];
    byType.forEach((list, type) => {
      // Dos copias por tipo: la sólida y la traslúcida, para atenuar pisos sin que tapen al aislado.
      const [mesh, ghost] = [basic({ vertexColors: true }), basic({ vertexColors: true, transparent: true, opacity: 0.17, depthWrite: false })]
        .map(material => {
          const copy = new THREE.InstancedMesh(this.geometries[type], material, list.length);
          copy.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
          copy.frustumCulled = false;
          copy.userData.keys = list.map(device => device._key);
          list.forEach((device, index) => copy.setColorAt(index, this.color.setHex(NETWORK3D_COLORES[deviceState(device)])));
          this.world.add(copy);
          return copy;
        });
      list.forEach((device, index) => this.nodeRefs.set(device._key, { mesh, ghost, index, visible: true, dimmed: false }));
      this.meshes.push(mesh);
      this.ghosts.push(ghost);
    });
    this.refreshLinks();
  }

  createZoneTag(key, list) {
    const element = document.createElement("div");
    element.className = "v3d-tag";
    const silent = list.filter(device => deviceState(device) === "sin_respuesta").length;
    const name = /^[1-7]$/.test(key) ? `P${key}` : zoneName(key);
    element.innerHTML = `<b>${name}</b><span>${list.length}</span>${silent ? `<i>${silent}</i>` : ""}`;
    this.labelLayer.appendChild(element);
    this.zoneTags.set(key, { element, width: 0, height: 0 });
  }

  /* ── Estado visual: filtros, piso aislado, selección ── */
  filters(extra = {}) {
    return { zone: this.zone, type: this.filterType, state: this.filterState, showIoT: this.showIoT, ...extra };
  }

  zoneVisual(key) {
    if (!this.showIoT && key === "iot") return "oculta";
    const above = this.ghostAbove && /^[1-7]$/.test(key) && Number(key) > this.ghostAbove;
    if (this.zone !== "all" && this.zone !== key) return this.view === "planta" ? "oculta" : "tenue";
    return above ? (this.view === "planta" ? "oculta" : "tenue") : "plena";
  }

  applyState() {
    if (!this.renderer) return;
    this.slabs.forEach((parts, key) => {
      const visual = this.zoneVisual(key);
      const dim = visual === "tenue";
      parts.group.visible = visual !== "oculta";
      parts.slab.material.opacity = dim ? 0.1 : 0.88;
      parts.slab.material.depthWrite = !dim;
      parts.edges.material.opacity = dim ? 0.22 : this.zone === key ? 1 : 0.75;
      parts.edges.material.color.setHex(this.zone === key ? 0xdbe2ff : 0x7284d6);
      parts.bars.forEach(bar => { bar.material.opacity = dim ? 0.28 : 1; bar.material.depthWrite = !dim; });
    });
    this.pillars.visible = this.view !== "planta";
    this.nodeRefs.forEach((ref, key) => {
      const device = this.byKey.get(key);
      const visual = this.zoneVisual(device._zone);
      ref.visible = visual !== "oculta" && matchesFilters(device, this.filters());
      ref.dimmed = visual === "tenue";
    });
    this.updateInstances();
    this.updateMarks();
    this.updateEmpty();
    this.syncControls();
    this.requestRender();
  }

  updateInstances() {
    this.nodeRefs.forEach((ref, key) => {
      const position = this.layout.positions.get(key);
      const device = this.byKey.get(key);
      const selected = key === this.selected;
      const ghosted = ref.dimmed && !selected;
      const scale = !ref.visible ? 0 : selected ? 1.28 : key === this.hovered ? 1.14 : 1;
      const place = (mesh, size) => {
        this.matrix.makeScale(size, size, size).setPosition(position.x, position.y, position.z);
        mesh.setMatrixAt(ref.index, this.matrix);
        mesh.setColorAt(ref.index, this.color.setHex(NETWORK3D_COLORES[deviceState(device)]));
      };
      place(ref.mesh, ghosted ? 0 : scale);
      place(ref.ghost, ghosted ? scale * 0.86 : 0);
    });
    [...this.meshes, ...this.ghosts].forEach(mesh => {
      mesh.instanceMatrix.needsUpdate = true;
      mesh.instanceColor.needsUpdate = true;
    });
  }

  // Un tramo grueso entre dos puntos (las líneas de WebGL miden siempre un píxel).
  tube(from, to, radius, material) {
    const start = new THREE.Vector3(...from);
    const direction = new THREE.Vector3(...to).sub(start);
    const length = direction.length();
    if (length < 0.01) return null;
    const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, length, 6, 1, true), material);
    mesh.position.copy(start).addScaledVector(direction, 0.5);
    mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction.normalize());
    mesh.renderOrder = 5;
    return mesh;
  }

  ring(position, inner, outer, color) {
    const mesh = new THREE.Mesh(new THREE.RingGeometry(inner, outer, 40),
      new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide, transparent: true, depthTest: false, fog: false }));
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(position.x, position.y + 0.05, position.z);
    mesh.renderOrder = 6;
    return mesh;
  }

  // Selección evidente (anillo, marco y haz) y camino hasta el equipo central.
  updateMarks() {
    this.clearGroup(this.marks);
    this.route = null;
    const device = this.byKey.get(this.selected);
    if (!device) return;
    const position = this.layout.positions.get(device._key);
    const white = () => new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.96, depthTest: false, fog: false });
    this.marks.add(this.ring(position, 1.5, 1.8, 0xffffff));
    const shell = new THREE.BoxGeometry(3, 3.2, 2.5);
    const frame = new THREE.LineSegments(new THREE.EdgesGeometry(shell),
      new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.7, depthTest: false, fog: false }));
    shell.dispose();
    frame.position.set(position.x, position.y + 1.62, position.z);
    frame.renderOrder = 6;
    this.marks.add(frame);
    const beam = this.tube([position.x, position.y + 3.2, position.z], [position.x, position.y + 6.4, position.z], 0.05, white());
    this.marks.add(beam);

    this.route = pathToCentral(device, this.devices, this.layout);
    if (!this.route || !this.showPath) return;
    const material = white();
    material.color.setHex(0xb9c6ff);
    const add = mesh => mesh && this.marks.add(mesh);
    const { points, unconfirmed } = this.route;
    for (let i = 1; i < points.length; i += 1) add(this.tube(points[i - 1], points[i], 0.13, material));
    if (unconfirmed) {
      for (let i = 1; i < unconfirmed.length; i += 1) {
        const a = unconfirmed[i - 1];
        const delta = vec.sub(unconfirmed[i], a);
        const length = Math.hypot(...delta);
        for (let at = 0; at < length; at += 1.25) {
          add(this.tube(vec.add(a, vec.scale(delta, at / length)), vec.add(a, vec.scale(delta, Math.min(length, at + 0.65) / length)), 0.13, material));
        }
      }
    }
    const central = this.layout.positions.get(this.route.central._key);
    this.marks.add(this.ring(central, 1.35, 1.6, 0x8ea2ff));
  }

  // Esquema de todas las conexiones: una sola malla de líneas, por rápido que sea el edificio.
  refreshLinks() {
    if (!this.linkGroup) return;
    this.clearGroup(this.linkGroup);
    if (!this.showLinks) return;
    const solid = [];
    const loose = [];
    const seen = new Set();
    const push = (target, points) => {
      for (let i = 1; i < points.length; i += 1) {
        const id = `${points[i - 1].join()}|${points[i].join()}`;
        if (seen.has(id)) continue;
        seen.add(id);
        target.push(...points[i - 1], ...points[i]);
      }
    };
    navigationList(this.groups, this.filters()).forEach(device => {
      const route = pathToCentral(device, this.devices, this.layout);
      if (!route) return;
      if (route.unconfirmed) push(loose, route.unconfirmed);
      push(solid, route.points);
    });
    [[solid, new THREE.LineBasicMaterial({ color: 0x8ea2ff, transparent: true, opacity: 0.5 })],
      [loose, new THREE.LineDashedMaterial({ color: 0xaab4d8, dashSize: 0.6, gapSize: 0.5 })]].forEach(([points, material]) => {
      if (!points.length) { material.dispose(); return; }
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
      const lines = new THREE.LineSegments(geometry, material);
      lines.computeLineDistances();
      this.linkGroup.add(lines);
    });
  }

  setSpacing(spacing) {
    this.spacing = spacing;
    this.layout = layoutBuilding(this.groups, spacing);
    this.slabs.forEach((parts, key) => { parts.group.position.y = this.layout.zones.get(key).y; });
    this.pillars.scale.y = 6 * spacing;
  }

  /* ── Cámara ── */
  resize() {
    if (!this.renderer) return;
    const width = this.canvasArea.clientWidth;
    const height = this.canvasArea.clientHeight;
    if (!width || !height) return;
    const changed = width !== this.width || height !== this.height;
    this.width = width;
    this.height = height;
    if (changed) {
      this.renderer.setSize(width, height, false);
      this.camera.aspect = width / height;
    }
    this.measureUi();
    this.shownInsets = { ...this.insets };
    this.applyOffset();
    if (this.needsFit && this.signature) this.firstFit();
    else if (changed && !this.userMoved) this.frameView(false);
    this.requestRender();
  }

  // Los controles flotan sobre el lienzo: se mide cuánto tapan para centrar el edificio en lo libre.
  measureUi() {
    if (!this.width) return;
    // Si la barra superior o el pie ocupan dos líneas, lo que va debajo se corre.
    this.container.style.setProperty("--v3d-cima", `${this.container.querySelector(".v3d-cima").offsetHeight + 18}px`);
    this.container.style.setProperty("--v3d-pie", `${this.container.querySelector(".v3d-pie").offsetHeight + 18}px`);
    const origin = this.canvasArea.getBoundingClientRect();
    const boxOf = element => {
      if (!element || element.hidden) return null;
      const rect = element.getBoundingClientRect();
      return rect.width && rect.height
        ? { left: rect.left - origin.left, top: rect.top - origin.top, width: rect.width, height: rect.height } : null;
    };
    const part = selector => boxOf(this.container.querySelector(selector));
    const top = [".v3d-buscar", ".v3d-filtros > summary", ".v3d-vistas", ".v3d-acciones"].map(part).filter(Boolean);
    const rail = part(".v3d-pisos");
    const states = part(".v3d-estados");
    const follow = part(".v3d-seguir");
    const panel = part(".v3d-ficha");
    const map = part(".v3d-mapa");
    const narrow = this.width < 700;
    this.uiBoxes = [...top, rail, states, follow, panel, map].filter(Boolean);
    const lowest = Math.min(this.height, ...[states, follow].filter(Boolean).map(box => box.top));
    this.insets = {
      top: Math.max(0, ...top.map(box => box.top + box.height)) + 6,
      left: rail ? rail.left + rail.width + 6 : 0,
      right: panel && !narrow ? this.width - panel.left + 6 : 0,
      bottom: panel && narrow ? this.height - panel.top : this.height - lowest + 4,
    };
  }

  applyOffset() {
    const { left, right, top, bottom } = this.shownInsets;
    const shiftX = (left - right) / 2;
    const shiftY = (top - bottom) / 2;
    this.camera.setViewOffset(this.width, this.height, -shiftX, -shiftY, this.width, this.height);
  }

  // Cambió lo que tapa el lienzo (se abrió o cerró la ficha): el encuadre se desliza.
  layoutChanged() {
    if (!this.width) return;
    this.measureUi();
    if (movimientoReducido.matches) this.shownInsets = { ...this.insets };
    this.requestRender();
  }

  tangents() {
    const base = Math.tan((this.camera.fov * Math.PI) / 360);
    const freeWidth = Math.max(160, this.width - this.insets.left - this.insets.right);
    const freeHeight = Math.max(160, this.height - this.insets.top - this.insets.bottom);
    return { v: (base * freeHeight) / this.height, h: (base * freeWidth) / this.height };
  }

  orbit() {
    return toOrbit(this.camera.position.toArray(), this.controls.target.toArray());
  }

  applyOrbit(orbit) {
    this.controls.target.fromArray(orbit.target);
    this.camera.position.fromArray(fromOrbit(orbit));
    this.camera.lookAt(this.controls.target);
  }

  moveTo(goal, animate = true) {
    // Se agota la inercia pendiente para que no tuerza el destino.
    this.controls.enableDamping = false;
    this.controls.update();
    this.controls.enableDamping = true;
    if (!animate || movimientoReducido.matches || !this.visible) {
      this.tween = null;
      this.applyOrbit(goal);
      this.saveView();
    } else this.tween = { from: this.orbit(), to: goal, start: performance.now(), duration: 520 };
    this.requestRender();
  }

  frameView(animate = true) {
    if (!this.renderer || !this.width) return;
    // En pantallas angostas la vista general se centra en el edificio; las otras zonas, desde el selector.
    const keys = this.zone !== "all" ? [this.zone]
      : NETWORK3D_ZONAS.filter(key => /^[1-7]$/.test(key) || (this.width >= 700 && this.groups.get(key).length && (this.showIoT || key !== "iot")));
    const direction = this.view === "general" && this.zone !== "all" ? [0.28, 0.9, 1] : NETWORK3D_VISTAS[this.view];
    const { v, h } = this.tangents();
    const fit = fitCameraToPoints(zoneCorners(this.layout, keys), direction, v, h);
    this.moveTo(toOrbit(fit.position, fit.target), animate);
  }

  firstFit() {
    this.needsFit = false;
    const saved = this.readView();
    if (saved) {
      this.zone = saved.zone === "all" || this.layout.zones.has(saved.zone) ? saved.zone : "all";
      this.view = NETWORK3D_VISTAS[saved.view] ? saved.view : "general";
      this.filterType = saved.type || "";
      this.filterState = saved.state || "";
      this.showIoT = saved.showIoT !== false;
      this.showLinks = Boolean(saved.showLinks);
      this.exploded = Boolean(saved.exploded);
      this.selected = this.byKey.has(saved.selected) ? saved.selected : null;
      this.userMoved = Boolean(saved.userMoved);
      this.setSpacing(this.exploded ? NETWORK3D_CONFIG.explodedSpacing : NETWORK3D_CONFIG.floorSpacing);
      this.renderPanel();
      this.refreshLinks();
    }
    this.measureUi();
    this.shownInsets = { ...this.insets };
    this.applyOffset();
    this.applyState();
    if (saved?.userMoved && saved.orbit) this.applyOrbit(saved.orbit);
    else this.frameView(false);
  }

  saveView() {
    if (!this.controls || this.needsFit) return;
    try {
      sessionStorage.setItem(NETWORK3D_VISTA_GUARDADA, JSON.stringify({
        orbit: this.tween ? this.tween.to : this.orbit(), zone: this.zone, view: this.view, type: this.filterType,
        state: this.filterState, showIoT: this.showIoT, showLinks: this.showLinks, exploded: this.exploded,
        selected: this.selected, userMoved: this.userMoved,
      }));
    } catch { /* sin almacenamiento disponible: la vista dura lo que dure la página */ }
  }

  readView() {
    try { return JSON.parse(sessionStorage.getItem(NETWORK3D_VISTA_GUARDADA)); } catch { return null; }
  }

  setView(view) {
    this.stopTour();
    this.ghostAbove = 0;
    if (this.autoZone && view !== "planta") this.zone = "all";
    this.autoZone = false;
    this.view = view;
    if (view === "general") this.zone = "all";
    // Una planta de todo el edificio solo mostraría el último piso: se elige uno.
    if (view === "planta" && this.zone === "all") {
      const chosen = this.byKey.get(this.selected)?._zone
        || NETWORK3D_ZONAS.find(key => /^[1-7]$/.test(key) && this.groups.get(key).length) || "1";
      this.zone = chosen;
      this.autoZone = true;
    }
    this.userMoved = false;
    this.dropHiddenSelection();
    this.refreshLinks();
    this.applyState();
    this.frameView();
  }

  selectFloor(key) {
    this.stopTour();
    this.zone = String(key);
    this.autoZone = false;
    this.ghostAbove = 0;
    if (this.zone === "all" && this.view === "planta") this.view = "general";
    if (this.zone === "iot") this.showIoT = true;
    this.userMoved = false;
    this.dropHiddenSelection();
    this.refreshLinks();
    this.applyState();
    this.frameView();
    this.announce(zoneName(this.zone));
  }

  focusDevice(key) {
    const device = this.byKey.get(key);
    if (!device || !this.renderer) return;
    // Los pisos de encima se vuelven traslúcidos para que no tapen el equipo seguido.
    this.ghostAbove = /^[1-7]$/.test(device._zone) ? Number(device._zone) : 0;
    this.applyState();
    const position = this.layout.positions.get(key);
    const current = this.orbit();
    this.userMoved = true;
    this.moveTo({
      target: [position.x, position.y + 1.2, position.z],
      radius: this.width < 700 ? 32 : 23,
      theta: Math.abs(current.theta) > 1.2 ? 0.45 : current.theta,
      phi: this.view === "planta" ? 0.002 : 0.98,
    });
  }

  toggleExploded(force = !this.exploded) {
    if (force === this.exploded || !this.renderer) return;
    this.exploded = force;
    const to = force ? NETWORK3D_CONFIG.explodedSpacing : NETWORK3D_CONFIG.floorSpacing;
    this.spreading = { from: this.spacing, to, start: performance.now(), duration: movimientoReducido.matches || !this.visible ? 0 : 420 };
    this.tween = null;
    this.syncControls();
    if (this.spreading.duration) this.requestRender();
    else this.stepSpread(performance.now());
  }

  stepSpread(now) {
    const { from, to, start, duration } = this.spreading;
    const progress = duration ? Math.min(1, Math.max(0, (now - start) / duration)) : 1;
    const previous = this.spacing;
    this.setSpacing(from + (to - from) * easeInOut(progress));
    this.updateInstances();
    this.updateMarks();
    if (!this.userMoved) this.frameView(false);
    else {
      // Quien ya eligió dónde mirar sigue mirando el mismo piso.
      const lift = this.controls.target.y * (this.spacing / previous - 1);
      this.controls.target.y += lift;
      this.camera.position.y += lift;
    }
    if (progress < 1) return;
    this.spreading = null;
    this.refreshLinks();
    this.saveView();
  }

  resetView() {
    this.stopTour();
    this.zone = "all";
    this.view = "general";
    this.autoZone = false;
    this.filterType = "";
    this.filterState = "";
    this.showIoT = true;
    this.ghostAbove = 0;
    this.selected = null;
    this.hovered = null;
    this.userMoved = false;
    this.clearSearch();
    this.renderPanel();
    this.toggleExploded(false);
    this.refreshLinks();
    this.applyState();
    this.frameView();
  }

  /* ── Dibujo: solo cuando algo cambia y el edificio está a la vista ── */
  requestRender() {
    if (this.frameId || !this.renderer || !this.visible || document.hidden) return;
    this.frameId = requestAnimationFrame(now => this.renderFrame(now));
  }

  cancelFrame() {
    if (this.frameId) cancelAnimationFrame(this.frameId);
    this.frameId = 0;
  }

  renderFrame(now) {
    this.frameId = 0;
    if (!this.width) return;
    let again = false;
    if (this.spreading) {
      this.stepSpread(now);
      again = Boolean(this.spreading);
    }
    if (this.tween) {
      const { from, to, start, duration } = this.tween;
      const progress = Math.min(1, Math.max(0, (now - start) / duration));
      this.applyOrbit(mixOrbit(from, to, easeInOut(progress)));
      if (progress < 1) again = true;
      else { this.tween = null; this.saveView(); }
    } else if (this.controls.update()) again = true;
    let sliding = false;
    Object.keys(this.insets).forEach(side => {
      const gap = this.insets[side] - this.shownInsets[side];
      if (Math.abs(gap) > 0.6) { this.shownInsets[side] += gap * 0.22; sliding = true; }
      else this.shownInsets[side] = this.insets[side];
    });
    this.applyOffset();
    const distance = this.camera.position.distanceTo(this.controls.target);
    this.scene.fog.near = distance + 30;
    this.scene.fog.far = distance + 210;
    this.renderer.render(this.scene, this.camera);
    this.updateLabels();
    this.drawMinimap();
    if (again || sliding) this.requestRender();
  }

  project(x, y, z) {
    this.vector.set(x, y, z).project(this.camera);
    if (this.vector.z > 1 || Math.abs(this.vector.x) > 1.05 || Math.abs(this.vector.y) > 1.05) return null;
    return { x: ((this.vector.x + 1) / 2) * this.width, y: ((1 - this.vector.y) / 2) * this.height };
  }

  nodeLabel(key) {
    let label = this.nodeLabels.get(key);
    if (label) return label;
    const device = this.byKey.get(key);
    const element = document.createElement("div");
    element.innerHTML = `<b>${escapeHtml(deviceName(device))}</b><small>${escapeHtml(device.nombre ? device.ip : NETWORK3D_TIPOS[device._type])}</small>`;
    this.labelLayer.appendChild(element);
    label = { element, width: 0, height: 0, mode: "" };
    this.nodeLabels.set(key, label);
    return label;
  }

  // Rótulos nítidos en HTML: se proyectan, se ordenan por importancia y no se enciman.
  updateLabels() {
    const items = [];
    this.zoneTags.forEach((tag, key) => {
      const zone = this.layout.zones.get(key);
      const visual = this.zoneVisual(key);
      const point = visual !== "oculta" && this.project(zone.cx - zone.width / 2, zone.y, zone.cz + zone.depth / 2);
      if (!point) return;
      if (!tag.width) { tag.width = tag.element.offsetWidth; tag.height = tag.element.offsetHeight; }
      tag.element.classList.toggle("tenue", visual === "tenue");
      items.push({ ref: tag, x: point.x - tag.width / 2 - 4, y: point.y + tag.height / 2 + 6, width: tag.width, height: tag.height, priority: visual === "tenue" ? 400 : 700 });
    });
    const centralKey = this.route && this.showPath ? this.route.central._key : null;
    this.nodeRefs.forEach((ref, key) => {
      if (!ref.visible) return;
      const selected = key === this.selected;
      const hovered = key === this.hovered;
      const important = selected || hovered || key === centralKey;
      if (ref.dimmed && !important) return;
      const position = this.layout.positions.get(key);
      const distance = this.camera.position.distanceTo(this.vector.set(position.x, position.y, position.z));
      const isolated = this.zone !== "all" && this.byKey.get(key)._zone === this.zone;
      if (!important && !isolated && distance > 46) return;
      const point = this.project(position.x, position.y + (selected ? 3.3 : 2.1), position.z);
      if (!point) return;
      const label = this.nodeLabel(key);
      const mode = `v3d-rotulo is-${deviceState(this.byKey.get(key))}${selected ? " es-elegido" : hovered ? " es-apuntado" : ""}`;
      if (label.mode !== mode || !label.width) {
        label.mode = mode;
        label.element.className = mode;
        label.width = label.element.offsetWidth;
        label.height = label.element.offsetHeight;
      }
      items.push({
        ref: label, x: point.x, y: point.y, width: label.width, height: label.height, force: selected || hovered,
        priority: selected ? 1000 : hovered ? 900 : key === centralKey ? 800 : 600 - Math.min(500, distance),
      });
    });
    const placed = placeLabels(items, { width: this.width, height: this.height }, this.uiBoxes, 46);
    const shown = new Set();
    placed.forEach(item => {
      shown.add(item.ref);
      const { element } = item.ref;
      element.style.transform = `translate3d(${Math.round(item.left)}px, ${Math.round(item.top)}px, 0)`;
      element.classList.add("visible");
      element.classList.toggle("con-guia", item.leader);
    });
    [...this.nodeLabels.values(), ...this.zoneTags.values()].forEach(label => {
      if (!shown.has(label)) label.element.classList.remove("visible");
    });
  }

  /* ── Plano pequeño: dónde está cada zona y desde dónde se mira ── */
  drawMinimap() {
    const canvas = this.byId("net3dMinimap");
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(width * ratio)) { canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio); }
    const context = canvas.getContext("2d");
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);
    const keys = NETWORK3D_ZONAS.filter(key => /^[1-7]$/.test(key) || this.groups.get(key).length);
    const corners = zoneCorners(this.layout, keys);
    const xs = corners.map(p => p[0]);
    const zs = corners.map(p => p[2]);
    const minX = Math.min(...xs); const maxX = Math.max(...xs); const minZ = Math.min(...zs); const maxZ = Math.max(...zs);
    const scale = Math.min((width - 16) / (maxX - minX), (height - 30) / (maxZ - minZ));
    const offsetX = width / 2 - ((minX + maxX) / 2) * scale;
    const offsetY = (height - 10) / 2 - ((minZ + maxZ) / 2) * scale;
    const px = x => offsetX + x * scale;
    const pz = z => offsetY + z * scale;
    this.mapView = { scale, offsetX, offsetY, keys };
    const isFloor = /^[1-7]$/.test(this.zone);
    keys.filter(key => !/^[1-7]$/.test(key) || key === (isFloor ? this.zone : "1")).forEach(key => {
      const zone = this.layout.zones.get(key);
      const active = this.zone === key;
      context.fillStyle = active ? "#3a4c9c" : "#233067";
      context.strokeStyle = active ? "#ffffff" : "#5668b8";
      context.lineWidth = active ? 1.5 : 1;
      context.fillRect(px(zone.cx - zone.width / 2), pz(zone.cz - zone.depth / 2), zone.width * scale, zone.depth * scale);
      context.strokeRect(px(zone.cx - zone.width / 2), pz(zone.cz - zone.depth / 2), zone.width * scale, zone.depth * scale);
      if (/^[1-7]$/.test(key) && !isFloor) return;
      this.groups.get(key).forEach(device => {
        if (!this.nodeRefs.get(device._key)?.visible) return;
        const p = this.layout.positions.get(device._key);
        context.fillStyle = hex(NETWORK3D_COLORES[deviceState(device)]);
        context.fillRect(px(p.x) - 1.5, pz(p.z) - 1.5, 3, 3);
      });
    });
    const chosen = this.layout.positions.get(this.selected);
    if (chosen) {
      context.strokeStyle = "#ffffff";
      context.lineWidth = 2;
      context.beginPath(); context.arc(px(chosen.x), pz(chosen.z), 4, 0, Math.PI * 2); context.stroke();
    }
    // La cámara puede estar muy lejos: se dibuja en el borde, apuntando a lo que mira.
    const target = [px(this.controls.target.x), pz(this.controls.target.z)];
    const angle = this.orbit().theta;
    const reach = Math.min(width, height) * 0.38;
    const eye = [
      Math.max(5, Math.min(width - 5, target[0] + Math.sin(angle) * reach)),
      Math.max(5, Math.min(height - 12, target[1] + Math.cos(angle) * reach)),
    ];
    const heading = Math.atan2(target[1] - eye[1], target[0] - eye[0]);
    context.fillStyle = "rgba(255, 255, 255, .16)";
    context.beginPath(); context.moveTo(...eye); context.arc(eye[0], eye[1], reach, heading - 0.34, heading + 0.34); context.closePath(); context.fill();
    context.fillStyle = "#ffffff";
    context.beginPath(); context.arc(eye[0], eye[1], 3.5, 0, Math.PI * 2); context.fill();
    context.fillStyle = "#b9c4f5";
    context.font = '600 10px "Atkinson Next", "Segoe UI", sans-serif';
    context.textAlign = "center";
    context.fillText("frente", width / 2, height - 3);
  }

  onMinimapClick(event) {
    if (!this.mapView) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const x = (event.clientX - rect.left - this.mapView.offsetX) / this.mapView.scale;
    const z = (event.clientY - rect.top - this.mapView.offsetY) / this.mapView.scale;
    const side = ["infra", "iot", "0"].find(key => {
      if (!this.mapView.keys.includes(key)) return false;
      const zone = this.layout.zones.get(key);
      return Math.abs(x - zone.cx) <= zone.width / 2 && Math.abs(z - zone.cz) <= zone.depth / 2;
    });
    if (side) { this.selectFloor(side); return; }
    const orbit = this.orbit();
    this.userMoved = true;
    this.moveTo({ ...orbit, target: [x, orbit.target[1], z] });
  }

  /* ── Selector de pisos, estados y controles ── */
  renderCounters() {
    const summary = zoneSummary(this.groups);
    const silentTotal = summary.reduce((sum, item) => sum + item.sin_respuesta, 0);
    const short = { all: "Todo", infra: "Cen", iot: "Cel", 0: "S/P" };
    const long = { all: "Todo", infra: "Centrales", iot: "Celulares", 0: "Sin piso" };
    const row = (item) => {
      const isFloor = /^[1-7]$/.test(item.key);
      const label = isFloor ? `<em>Piso </em>${item.key}` : `<em>${long[item.key]}</em><abbr>${short[item.key]}</abbr>`;
      let from = 0;
      const stops = ["sin_respuesta", "desconocido", "activo"].map(state => {
        const to = from + (item.total ? (item[state] / item.total) * 100 : 0);
        const stop = `${hex(NETWORK3D_COLORES[state])} ${from}% ${to}%`;
        from = to;
        return stop;
      }).join(", ");
      const name = `${zoneName(item.key)}: ${item.total} equipos${item.sin_respuesta ? `, ${item.sin_respuesta} sin respuesta` : ""}`;
      return `<button type="button" data-ver-piso="${item.key}" class="${item.total ? "" : "vacio"}" aria-pressed="false" aria-label="${name}" title="${name}"><span class="v3d-nom">${label}</span><span class="v3d-num">${item.total}</span><i class="v3d-callados">${item.sin_respuesta || ""}</i>${item.key === "all" || !item.total ? "" : `<span class="v3d-franja" style="background:linear-gradient(90deg, ${stops})"></span>`}</button>`;
    };
    const floors = summary.filter(item => /^[1-7]$/.test(item.key));
    const sides = summary.filter(item => !/^[1-7]$/.test(item.key) && item.total);
    this.byId("network3dCounters").innerHTML = row({ key: "all", total: this.devices.length, sin_respuesta: silentTotal })
      + floors.map(row).join("") + (sides.length ? `<hr>${sides.map(row).join("")}` : "");
    this.renderLegend();
  }

  renderLegend() {
    const legend = this.byId("network3dLegend");
    const count = state => this.devices.filter(device => deviceState(device) === state).length;
    const words = { activo: "responden", sin_respuesta: "sin respuesta", desconocido: "sin comprobar" };
    const date = formatDate(this.lastSeen);
    // La falta de enlace se avisa una sola vez: en la barra de la Red si existe, y si no aquí.
    const last = date ? `Último registro ${date}` : "";
    const record = !this.offline ? last : this.byId("redEnlace") ? "" : `Sin conexión${last ? ` · ${last.toLowerCase()}` : ""}`;
    legend.innerHTML = Object.entries(words).map(([state, word]) =>
      `<button type="button" data-estado="${state}" aria-pressed="${this.filterState === state}" aria-label="${count(state)} ${word}: filtrar" title="${count(state)} ${word}"><i class="is-${state}"></i><b>${count(state)}</b><span>${word}</span></button>`
    ).join("") + (record ? `<small>${escapeHtml(record)}</small>` : "");
    this.layoutChanged();
  }

  setFilter(name, value) {
    this.stopTour();
    this[name] = value;
    if (name === "showIoT" && !value && this.zone === "iot") this.zone = "all";
    this.dropHiddenSelection();
    this.refreshLinks();
    this.applyState();
    this.saveView();
  }

  // No queda una ficha abierta de un equipo que la persona acaba de dejar fuera de la vista.
  dropHiddenSelection() {
    const device = this.byKey.get(this.selected);
    if (!device) return;
    if (matchesFilters(device, this.filters()) && (this.zone === "all" || this.zone === device._zone)) return;
    this.selected = null;
    this.renderPanel();
    this.layoutChanged();
  }

  syncControls() {
    this.container.querySelectorAll("[data-vista]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.vista === this.view)));
    const explode = this.byId("net3dExplode");
    explode.textContent = this.exploded ? "Juntar pisos" : "Separar pisos";
    explode.setAttribute("aria-pressed", String(this.exploded));
    this.byId("net3dLinks").setAttribute("aria-pressed", String(this.showLinks));
    this.byId("net3dIoT").setAttribute("aria-pressed", String(this.showIoT));
    this.byId("net3dFloorFilter").value = this.zone;
    this.byId("net3dTypeFilter").value = this.filterType;
    this.byId("net3dStateFilter").value = this.filterState;
    const active = [this.filterType, this.filterState, !this.showIoT].filter(Boolean).length;
    const badge = this.byId("net3dFilterCount");
    badge.hidden = !active;
    badge.textContent = active || "";
    this.container.querySelectorAll("[data-ver-piso]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.verPiso === this.zone)));
    this.container.querySelectorAll("[data-estado]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.estado === this.filterState)));
    const keys = this.tour ? this.tour.keys : navigationList(this.groups, this.filters()).map(device => device._key);
    const index = keys.indexOf(this.selected);
    this.byId("net3dPosition").textContent = index >= 0 ? `${index + 1} / ${keys.length}` : `${keys.length} equipo${keys.length === 1 ? "" : "s"}`;
    const silent = navigationList(this.groups, this.filters({ state: "sin_respuesta" })).length;
    const tour = this.byId("net3dTour");
    tour.innerHTML = this.tour ? "Detener" : `Recorrer<span> sin respuesta</span>`;
    tour.setAttribute("aria-pressed", String(Boolean(this.tour)));
    tour.disabled = !this.tour && !silent;
  }

  updateEmpty() {
    const box = this.byId("network3dEmpty");
    const any = navigationList(this.groups, this.filters()).length > 0;
    box.hidden = any;
    if (any) return;
    const filtered = this.filterType || this.filterState || !this.showIoT;
    box.innerHTML = !this.devices.length
      ? `<span>Sin equipos registrados.</span><button type="button" class="v3d-btn v3d-primario" data-net3d="agregar">Agregar equipo</button>`
      : `<span>${filtered ? "Ningún equipo coincide." : `${zoneName(this.zone)}: sin equipos.`}</span><button type="button" class="v3d-btn v3d-primario" data-net3d="quitar">Ver todo</button>`;
  }

  /* ── Seguir un equipo ── */
  select(key, { focus = false } = {}) {
    if (!this.byKey.has(key)) return;
    if (key !== this.selected) this.ghostAbove = 0;
    this.selected = key;
    this.renderPanel();
    this.layoutChanged();
    if (focus) this.focusDevice(key);
    else this.applyState();
    const device = this.byKey.get(key);
    this.announce(`${deviceName(device)}, ${NETWORK3D_ESTADOS[deviceState(device)]}, ${zoneName(device._zone)}`);
    this.saveView();
  }

  follow(delta) {
    const keys = navigationList(this.groups, this.filters()).map(device => device._key);
    const key = stepKey(keys, this.selected, delta);
    if (key) this.select(key, { focus: true });
  }

  // Recorre de arriba abajo los equipos sin respuesta (dentro del piso y tipo elegidos).
  startTour() {
    const keys = navigationList(this.groups, this.filters({ state: "sin_respuesta" })).map(device => device._key);
    if (!keys.length) return;
    this.tour = { keys };
    this.select(keys.includes(this.selected) ? this.selected : keys[0], { focus: true });
    this.tour.timer = setInterval(() => this.select(stepKey(keys, this.selected, 1), { focus: true }), 3000);
  }

  stopTour() {
    if (!this.tour) return;
    clearInterval(this.tour.timer);
    this.tour = null;
    if (this.renderer) this.syncControls();
  }

  /* ── Ficha del equipo ── */
  renderPanel() {
    const panel = this.byId("network3dPanel");
    const device = this.byKey.get(this.selected);
    if (!device) {
      panel.hidden = true;
      panel.innerHTML = "";
      panel.dataset.key = "";
      this.panelDevice = null;
      this.container.classList.remove("con-ficha");
      return;
    }
    const same = panel.dataset.key === device._key;
    const detailOpen = same && panel.querySelector("details")?.open;
    // Una relectura no borra lo que la persona estaba cambiando y aún no guardó.
    const pending = same && !this.byId("network3dPanelSave")?.disabled
      ? { floor: this.byId("network3dPanelFloor").value, type: this.byId("network3dPanelType").value } : null;
    const state = deviceState(device);
    const floor = NETWORK3D_CONFIG.floors.includes(device.piso) ? device.piso : 0;
    const types = ["Computadora", "Laptop", "Impresora", "Servidor", "Switch", "Router", "Deco", "Celular/otro", "Desconocido"];
    if (device.tipo && !types.includes(device.tipo)) types.push(device.tipo);
    const route = pathToCentral(device, this.devices, this.layout);
    const way = !route ? "Equipo central" : `${route.stops.slice(1).join(" → ")}${route.unconfirmed ? " · tramo sin confirmar" : ""}`;
    const review = { validado: "Validado", corregido: "Corregido", pendiente: "Pendiente" }[device.estado_validacion];
    const rows = [["MAC", device.mac], ["Usuario", device.usuario], ["Oficina", device.oficina], ["Fabricante", device.fabricante],
      ["Revisión", review], ["Última respuesta", formatDate(device.ultima_vista)], ["Origen", device.fuente_origen], ["Observación", device.observacion]]
      .filter(([, value]) => value)
      .map(([label, value]) => `<div><dt>${label}</dt><dd>${escapeHtml(value)}</dd></div>`).join("");
    panel.innerHTML = `
      <header><div><h3>${escapeHtml(deviceName(device))}</h3><p>${escapeHtml(device.ip)} · ${escapeHtml(device.tipo || NETWORK3D_TIPOS[device._type])}</p></div>
        <button id="network3dPanelClose" type="button" class="v3d-btn" aria-label="Cerrar la ficha">${icon("x")}</button></header>
      <p class="v3d-estado is-${state}"><i></i><b>${NETWORK3D_ESTADOS[state]}</b><span>${zoneName(device._zone)}</span></p>
      <div class="v3d-ficha-acciones">
        <button type="button" class="v3d-btn" data-ficha="enfocar">Enfocar</button>
        <button type="button" class="v3d-btn" data-ficha="camino" aria-pressed="${this.showPath}" ${route ? "" : "disabled"}>Camino</button>
      </div>
      ${this.showPath || !route ? `<p class="v3d-camino">${escapeHtml(way)}</p>` : ""}
      <div class="v3d-editar">
        <label>Piso<select id="network3dPanelFloor" data-original="${floor}">${Array.from({ length: 8 }, (_, value) => `<option value="${value}" ${floor === value ? "selected" : ""}>${value ? `Piso ${value}` : "Sin piso"}</option>`).join("")}</select></label>
        <label>Tipo<select id="network3dPanelType" data-original="${escapeHtml(device.tipo || "Desconocido")}">${types.map(type => `<option value="${escapeHtml(type)}" ${(device.tipo || "Desconocido") === type ? "selected" : ""}>${escapeHtml(type)}</option>`).join("")}</select></label>
      </div>
      <button id="network3dPanelSave" type="button" class="v3d-btn v3d-primario" data-device-id="${escapeHtml(device.id)}" disabled>Guardar cambios</button>
      <details class="mas" ${detailOpen ? "open" : ""}><summary>Ver detalle</summary>
        <dl>${rows || "<div><dd>Sin más datos registrados.</dd></div>"}</dl>
        ${route ? "<p>El camino es un esquema según el inventario, no el recorrido de los cables.</p>" : ""}
      </details>`;
    panel.dataset.key = device._key;
    panel.hidden = false;
    this.panelDevice = device;
    this.container.classList.add("con-ficha");
    if (pending) {
      this.byId("network3dPanelFloor").value = pending.floor;
      this.byId("network3dPanelType").value = pending.type;
      this.syncSaveButton();
    }
  }

  openPanel(device) { this.select(String(device.id ?? device.ip)); }

  closePanel() {
    this.stopTour();
    const hadFocus = this.byId("network3dPanel").contains(document.activeElement);
    this.selected = null;
    this.ghostAbove = 0;
    this.renderPanel();
    this.layoutChanged();
    this.applyState();
    if (hadFocus) this.canvasArea.focus({ preventScroll: true });
    this.saveView();
  }

  onPanelClick(event) {
    this.stopTour();
    if (event.target.closest("#network3dPanelClose")) { this.closePanel(); return; }
    if (event.target.closest("#network3dPanelSave")) { this.savePanelChanges(); return; }
    if (event.target.closest("summary")) { requestAnimationFrame(() => this.layoutChanged()); return; }
    const action = event.target.closest("[data-ficha]")?.dataset.ficha;
    if (action === "enfocar") this.focusDevice(this.selected);
    if (action === "camino") {
      this.showPath = !this.showPath;
      this.renderPanel();
      this.byId("network3dPanel").querySelector("[data-ficha='camino']")?.focus();
      this.applyState();
      if (this.showPath) this.framePath();
    }
  }

  // Encuadra el camino completo, del equipo al central, sin cambiar el ángulo de mirada.
  framePath() {
    if (!this.route) return;
    const points = [...this.route.points, ...(this.route.unconfirmed || [])].flatMap(([x, y, z]) => [[x - 2, y, z - 2], [x + 2, y + 3, z + 2]]);
    const direction = vec.sub(this.camera.position.toArray(), this.controls.target.toArray());
    const { v, h } = this.tangents();
    const fit = fitCameraToPoints(points, direction, v, h);
    this.userMoved = true;
    this.moveTo(toOrbit(fit.position, fit.target));
  }

  syncSaveButton() {
    const floor = this.byId("network3dPanelFloor");
    const type = this.byId("network3dPanelType");
    if (!floor || !type) return;
    this.byId("network3dPanelSave").disabled = floor.value === floor.dataset.original && type.value === type.dataset.original;
  }

  /* ── Edición: el mismo flujo del inventario ── */
  async savePanelChanges() {
    const device = this.panelDevice;
    if (!device) return;
    const floor = Number(this.byId("network3dPanelFloor").value);
    const type = this.byId("network3dPanelType").value;
    const changes = { piso: floor };
    if (type !== device.tipo) changes.tipo = type;
    if (floor !== Number(device.piso)) changes.confirmado_piso = true;
    this.byId("network3dPanelSave").disabled = true;
    if (!await this.updateDevice(device, changes)) this.syncSaveButton();
  }

  async updateDevice(device, changes) {
    try {
      if (!Api.updateNetworkDevice) throw new Error("No se puede guardar desde esta pantalla.");
      await Api.updateNetworkDevice(device.id, changes);
    } catch (error) {
      notify(`${error.message || "Error al guardar."} No se guardó el cambio.`, true);
      return false;
    }
    this.byId("network3dPanel").dataset.key = "";
    await this.load();
    this.renderPanel();
    if (typeof InventoryUI !== "undefined") await InventoryUI.load?.();
    notify("Cambio guardado");
    return true;
  }

  async confirmMove(device, floor) {
    const name = deviceName(device);
    const target = floor ? `Piso ${floor}` : "Sin piso asignado";
    const options = {
      titulo: `¿Mover ${name} a ${target}?`,
      texto: `Ahora está en: ${Number(device.piso) ? `Piso ${device.piso}` : "Sin piso asignado"}.\nEl cambio se guarda en el inventario.`,
      aceptar: "Sí, mover",
    };
    const accepted = typeof InventoryUI !== "undefined" && InventoryUI.confirmar
      ? await InventoryUI.confirmar(options) : window.confirm(options.titulo);
    if (accepted) await this.updateDevice(device, { piso: floor, confirmado_piso: true });
  }

  /* ── Buscador ── */
  showSearchResults(query) {
    const results = this.byId("net3dSearchResults");
    if (!String(query || "").trim()) { this.clearSearchResults(); return; }
    const matches = searchDevices(this.devices, query);
    results.innerHTML = matches.length ? matches.map(device =>
      `<button type="button" data-key="${escapeHtml(device._key)}"><i class="is-${deviceState(device)}" title="${NETWORK3D_ESTADOS[deviceState(device)]}"></i><b>${escapeHtml(deviceName(device))}</b><span>${escapeHtml(device.nombre ? device.ip : NETWORK3D_TIPOS[device._type])} · ${zoneName(device._zone)}</span></button>`
    ).join("") : "<p>Sin coincidencias.</p>";
    results.hidden = false;
  }

  clearSearchResults() {
    const results = this.byId("net3dSearchResults");
    if (!results) return;
    results.hidden = true;
    results.innerHTML = "";
  }

  clearSearch() {
    const input = this.byId("net3dSearch");
    if (input) input.value = "";
    this.clearSearchResults();
  }

  onSearchKey(event) {
    const input = this.byId("net3dSearch");
    const buttons = [...this.byId("net3dSearchResults").querySelectorAll("button")];
    const index = buttons.indexOf(event.target);
    if (event.key === "Escape") {
      if (this.byId("net3dSearchResults").hidden && !input.value) return;
      event.stopPropagation();
      event.preventDefault();
      this.clearSearch();
      input.focus();
    } else if (event.key === "Enter" && event.target === input) {
      event.preventDefault();
      this.search();
    } else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && buttons.length) {
      event.preventDefault();
      event.stopPropagation();
      const next = index + (event.key === "ArrowDown" ? 1 : -1);
      if (next < 0) input.focus();
      else buttons[Math.min(next, buttons.length - 1)].focus();
    }
  }

  search(query) {
    const term = String(query || this.byId("net3dSearch")?.value || "").trim();
    if (!term) return;
    const [first] = searchDevices(this.devices, term, 1);
    if (first) this.goTo(first._key);
    else this.showSearchResults(term);
  }

  // Salto directo: si un filtro o el piso aislado esconden el equipo, se quitan.
  goTo(key) {
    const device = this.byKey.get(key);
    if (!device) return;
    this.stopTour();
    if (this.filterType && device._type !== this.filterType) this.filterType = "";
    if (this.filterState && deviceState(device) !== this.filterState) this.filterState = "";
    if (device._zone === "iot") this.showIoT = true;
    if (this.zone !== "all" && this.zone !== device._zone) this.zone = "all";
    if (this.view === "planta") this.zone = device._zone;
    this.clearSearchResults();
    this.refreshLinks();
    this.select(key, { focus: true });
    this.canvasArea.focus({ preventScroll: true });
  }

  /* ── Ratón y gestos táctiles (girar, acercar y desplazar los resuelve OrbitControls) ── */
  bindCanvas() {
    // En captura: se decide antes que OrbitControls si el gesto empieza sobre un equipo.
    this.canvasArea.addEventListener("pointerdown", event => this.onPointerDown(event), true);
    window.addEventListener("pointermove", event => this.onPointerMove(event));
    window.addEventListener("pointerup", event => this.onPointerUp(event));
    window.addEventListener("pointercancel", event => this.onPointerCancel(event));
    this.canvasArea.addEventListener("pointerleave", () => { if (!this.press) this.setHovered(null); });
    this.renderer.domElement.addEventListener("wheel", () => { this.userMoved = true; this.tween = null; this.stopTour(); }, { passive: true });
  }

  pointerRay(event) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    this.raycaster.setFromCamera({ x: (x / rect.width) * 2 - 1, y: 1 - (y / rect.height) * 2 }, this.camera);
    return { x, y };
  }

  pick(event) {
    const { x, y } = this.pointerRay(event);
    const usable = key => {
      const ref = this.nodeRefs.get(key);
      return ref?.visible && (!ref.dimmed || key === this.selected);
    };
    for (const hit of this.raycaster.intersectObjects(this.meshes, false)) {
      const key = hit.object.userData.keys[hit.instanceId];
      if (usable(key)) return key;
    }
    // Las figuras lejanas son pequeñas: se acepta el equipo más cercano al puntero.
    let best = null;
    let reach = event.pointerType === "touch" ? 24 : 12;
    this.nodeRefs.forEach((ref, key) => {
      if (!usable(key)) return;
      const position = this.layout.positions.get(key);
      const point = this.project(position.x, position.y + 0.7, position.z);
      const gap = point ? Math.hypot(point.x - x, point.y - y) : Infinity;
      if (gap < reach) { reach = gap; best = key; }
    });
    return best;
  }

  slabAt(event) {
    this.pointerRay(event);
    const slabs = [...this.slabs.entries()].filter(([key]) => this.zoneVisual(key) !== "oculta" && (this.press?.dragging || this.zoneVisual(key) === "plena"));
    const hit = this.raycaster.intersectObjects(slabs.map(([, parts]) => parts.slab), false)[0];
    return hit ? { key: hit.object.userData.zone, point: hit.point } : null;
  }

  onPointerDown(event) {
    if (event.target !== this.renderer.domElement) return;
    this.pointers.add(event.pointerId);
    this.stopTour();
    this.tween = null;
    this.canvasArea.focus({ preventScroll: true });
    if (this.pointers.size > 1 || event.button > 0) { this.cancelPress(); return; }
    const key = this.pick(event);
    // Con el dedo solo se arrastra el equipo ya elegido, para no mover nada al girar.
    const draggable = Boolean(key) && (event.pointerType !== "touch" || key === this.selected);
    this.press = { key, draggable, id: event.pointerId, x: event.clientX, y: event.clientY, moved: false, dragging: false };
    if (draggable) this.controls.enabled = false;
  }

  onPointerMove(event) {
    const press = this.press;
    if (press && press.id === event.pointerId) {
      if (!press.moved && Math.hypot(event.clientX - press.x, event.clientY - press.y) <= 7) return;
      press.moved = true;
      if (!press.draggable) { this.userMoved = true; return; }
      press.dragging = true;
      this.dragOver(event, press);
      return;
    }
    if (!this.renderer || event.pointerType !== "mouse" || event.buttons || event.target !== this.renderer.domElement || this.hoverFrame) return;
    this.hoverFrame = requestAnimationFrame(() => {
      this.hoverFrame = 0;
      this.setHovered(this.pick(event));
    });
  }

  dragOver(event, press) {
    const hit = this.slabAt(event);
    const device = this.byKey.get(press.key);
    if (!device) return;
    press.target = hit && /^[0-7]$/.test(hit.key) && Number(hit.key) !== device.piso ? Number(hit.key) : null;
    this.removeGhost();
    if (press.target !== null) {
      this.ghost = this.ring({ x: hit.point.x, y: hit.point.y, z: hit.point.z }, 0.9, 1.25, 0xffffff);
      this.scene.add(this.ghost);
    }
    const rect = this.canvasArea.getBoundingClientRect();
    this.dropHint.hidden = false;
    this.dropHint.textContent = press.target === null ? "Lleve el equipo a otro piso" : `Soltar en ${zoneName(String(press.target))}`;
    this.dropHint.style.transform = `translate3d(${event.clientX - rect.left + 14}px, ${event.clientY - rect.top + 14}px, 0)`;
    this.renderer.domElement.style.cursor = "grabbing";
    this.requestRender();
  }

  removeGhost() {
    if (!this.ghost) return;
    this.scene.remove(this.ghost);
    this.ghost.geometry.dispose();
    this.ghost.material.dispose();
    this.ghost = null;
  }

  cancelPress() {
    this.press = null;
    if (!this.controls) return;
    this.controls.enabled = true;
    this.removeGhost();
    this.dropHint.hidden = true;
    this.renderer.domElement.style.cursor = "";
    this.requestRender();
  }

  onPointerCancel(event) {
    this.pointers.delete(event.pointerId);
    if (this.press?.id === event.pointerId) this.cancelPress();
  }

  onPointerUp(event) {
    this.pointers.delete(event.pointerId);
    const press = this.press;
    if (!press || press.id !== event.pointerId) {
      if (this.controls && !this.pointers.size) this.controls.enabled = true;
      return;
    }
    this.cancelPress();
    if (press.dragging) {
      const device = this.byKey.get(press.key);
      if (device && press.target !== null && press.target !== undefined) this.confirmMove(device, press.target);
      return;
    }
    if (press.moved) return;
    const now = performance.now();
    const last = this.lastTap;
    const double = Boolean(last) && now - last.time < 360 && Math.hypot(event.clientX - last.x, event.clientY - last.y) < 28;
    this.lastTap = double ? null : { time: now, x: event.clientX, y: event.clientY, key: press.key };
    // Al abrirse la ficha el encuadre se corre: el segundo toque vale para el equipo del primero.
    const key = (double && last.key) || press.key;
    if (key) { this.select(key, { focus: double }); return; }
    if (!double) return;
    const hit = this.slabAt(event);
    if (hit) this.selectFloor(this.zone === hit.key ? "all" : hit.key);
  }

  setHovered(key) {
    if (this.hovered === key || !this.renderer) return;
    this.hovered = key;
    this.renderer.domElement.style.cursor = key ? "pointer" : "";
    this.updateInstances();
    this.requestRender();
  }

  /* ── Teclado ── */
  nudge({ turn = 0, tilt = 0, zoom = 1, panX = 0, panY = 0 }) {
    const orbit = this.orbit();
    orbit.theta += turn;
    orbit.phi = Math.max(0.002, Math.min(Math.PI * 0.495, orbit.phi + tilt));
    orbit.radius = Math.max(7, Math.min(700, orbit.radius * zoom));
    if (panX || panY) {
      const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrix, 0);
      const up = new THREE.Vector3().setFromMatrixColumn(this.camera.matrix, 1);
      orbit.target = right.multiplyScalar(panX * orbit.radius).addScaledVector(up, panY * orbit.radius)
        .add(this.controls.target).toArray();
    }
    this.userMoved = true;
    this.stopTour();
    this.moveTo(orbit, false);
  }

  onKey(event) {
    if (!this.visible || !this.renderer || event.defaultPrevented) return;
    const target = event.target;
    if (target !== document.body && !this.container.contains(target)) return;
    if (document.querySelector(".inventory-modal:not([hidden]), dialog[open]")) return;
    const filters = this.byId("network3dControls");
    if (event.key === "Escape") {
      if (filters.open) { filters.open = false; filters.querySelector("summary").focus(); }
      else if (this.tour) this.stopTour();
      else if (this.selected) this.closePanel();
      else if (this.zone !== "all") this.selectFloor("all");
      else if (this.userMoved || this.view !== "general") this.setView("general");
      else return;
      event.preventDefault();
      return;
    }
    if (event.ctrlKey || event.metaKey || event.altKey || target.matches?.("input, select, textarea")) return;
    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
    const pan = event.shiftKey;
    const actions = {
      ArrowLeft: () => this.nudge(pan ? { panX: -0.05 } : { turn: -0.12 }),
      ArrowRight: () => this.nudge(pan ? { panX: 0.05 } : { turn: 0.12 }),
      ArrowUp: () => this.nudge(pan ? { panY: 0.05 } : { tilt: -0.09 }),
      ArrowDown: () => this.nudge(pan ? { panY: -0.05 } : { tilt: 0.09 }),
      "+": () => this.nudge({ zoom: 0.85 }),
      "=": () => this.nudge({ zoom: 0.85 }),
      "-": () => this.nudge({ zoom: 1.18 }),
      r: () => this.resetView(),
      n: () => { this.stopTour(); this.follow(1); },
      p: () => { this.stopTour(); this.follow(-1); },
      f: () => this.focusDevice(this.selected),
      0: () => this.selectFloor("all"),
      "/": () => this.byId("net3dSearch").focus(),
    };
    NETWORK3D_CONFIG.floors.forEach(floor => { actions[floor] = () => this.selectFloor(this.zone === String(floor) ? "all" : String(floor)); });
    if (!actions[key]) return;
    event.preventDefault();
    actions[key]();
  }
}

window.addEventListener("DOMContentLoaded", () => {
  if (!document.getElementById("network3dContainer")) return;
  window.Network3D = new PRORRIDRENetwork3D("network3dContainer");
  window.buscarDispositivo3D = query => window.Network3D.search(query);
  window.seleccionarPrimerResultado3D = () => window.Network3D.search();
  window.limpiarBusqueda3D = () => window.Network3D.clearSearch();
  window.seleccionarDispositivoBuscado = query => window.Network3D.search(query);
});
})();
