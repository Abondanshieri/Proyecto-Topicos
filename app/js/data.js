/* PRORRIDRE — Utilidades de formato. */

function esc(valor) {
  return String(valor ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[c]);
}

function formatSoles(n) {
  return "S/. " + Number(n || 0).toLocaleString("es-PE", { minimumFractionDigits: 0, maximumFractionDigits: 0 });
}

/* "2026-11-24T11:39:15" o "2026-10-03" → "24/11/2026, 11:39" o "03/10/2026" */
function fechaCorta(iso) {
  if (!iso) return "—";
  const [dia, hora] = String(iso).split("T");
  const texto = dia.split("-").reverse().join("/");
  return hora ? `${texto}, ${hora.slice(0, 5)}` : texto;
}
