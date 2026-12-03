// TicketDrams · interacciones comunes
(function () {
  // Notificaciones: se cierran solas (los errores duran más)
  document.querySelectorAll(".toast").forEach(function (t) {
    var cerrar = function () { t.classList.add("hide"); setTimeout(function () { t.remove(); }, 300); };
    t.querySelector(".toast-close").addEventListener("click", cerrar);
    setTimeout(cerrar, t.classList.contains("toast-error") ? 9000 : 5500);
  });
  // Filas clicables
  document.querySelectorAll("tr[data-href]").forEach(function (tr) {
    tr.classList.add("row-link");
    tr.addEventListener("click", function (e) { if (!e.target.closest("a,button,form")) window.location = tr.dataset.href; });
  });
  // Confirmación antes de operaciones que mueven dinero
  document.querySelectorAll("form[data-confirm]").forEach(function (f) {
    f.addEventListener("submit", function (e) { if (!window.confirm(f.dataset.confirm)) e.preventDefault(); });
  });
  // Evitar doble envío
  document.querySelectorAll("form[method=post]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (e.defaultPrevented) return;
      var b = f.querySelector("button[type=submit]");
      if (b) { setTimeout(function () { b.disabled = true; b.style.opacity = .7; }, 0); }
    });
  });
  // Estilo común de los gráficos
  if (window.Chart) {
    Chart.defaults.font.family = "Inter, system-ui, sans-serif";
    Chart.defaults.font.size = 12;
    Chart.defaults.color = "#7D7896";
    Chart.defaults.plugins.legend.display = false;
    Chart.defaults.plugins.tooltip.backgroundColor = "#1A1033";
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
    Chart.defaults.plugins.tooltip.titleFont = { weight: "600" };
    Chart.defaults.scale.grid.color = "#EFEDF5";
    Chart.defaults.scale.border.display = false;
  }
})();
window.usd = function (v) {
  return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 0 });
};
