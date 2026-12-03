/* Pase tipo billetera · TicketDrams
   Dibuja cada ticket como una tarjeta vertical (1080 × 1920) con el QR, lista para
   guardarse en la galería o la billetera del celular. En celulares usa el menú de
   compartir del sistema (Guardar imagen, Google Wallet "Agregar a Wallet" desde
   foto, WhatsApp…); en computadora la descarga como PNG. */
(function () {
  var W = 1080, H = 1920;

  function cargar(src) {
    return new Promise(function (ok) {
      if (!src) return ok(null);
      var i = new Image(); i.onload = function () { ok(i); }; i.onerror = function () { ok(null); }; i.src = src;
    });
  }

  function qrImagen(boton) {
    var svg = boton.closest(".stub").querySelector("svg");
    if (!svg) return Promise.resolve(null);
    var xml = new XMLSerializer().serializeToString(svg);
    return cargar("data:image/svg+xml;charset=utf-8," + encodeURIComponent(xml));
  }

  function redondeado(c, x, y, w, h, r) {
    c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
    c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
  }

  function lineas(c, texto, max) {
    var palabras = texto.split(" "), out = [], l = "";
    palabras.forEach(function (p) { var t = l ? l + " " + p : p; if (c.measureText(t).width > max && l) { out.push(l); l = p; } else l = t; });
    if (l) out.push(l); return out;
  }

  function dibujar(d, poster, qr) {
    var cv = document.createElement("canvas"); cv.width = W; cv.height = H;
    var c = cv.getContext("2d"), F = '"Inter", "Segoe UI", Arial, sans-serif';
    // fondo
    var g = c.createLinearGradient(0, 0, W, H); g.addColorStop(0, "#160F2E"); g.addColorStop(.55, "#3B1A78"); g.addColorStop(1, "#7C3AED");
    c.fillStyle = g; c.fillRect(0, 0, W, H);
    // tarjeta
    redondeado(c, 60, 60, W - 120, H - 120, 56); c.save(); c.clip();
    c.fillStyle = "#fff"; c.fillRect(60, 60, W - 120, H - 120);
    // cabecera con el afiche
    var hh = 640;
    c.save(); c.beginPath(); c.rect(60, 60, W - 120, hh); c.clip();
    if (poster) {
      var esc = Math.max((W - 120) / poster.width, hh / poster.height);
      c.drawImage(poster, 60 + ((W - 120) - poster.width * esc) / 2, 60 + (hh - poster.height * esc) / 2, poster.width * esc, poster.height * esc);
    } else { c.fillStyle = "#3B1A78"; c.fillRect(60, 60, W - 120, hh); }
    var sh = c.createLinearGradient(0, 60, 0, 60 + hh); sh.addColorStop(0, "rgba(22,15,46,.35)"); sh.addColorStop(1, "rgba(22,15,46,.92)");
    c.fillStyle = sh; c.fillRect(60, 60, W - 120, hh);
    c.restore();
    c.fillStyle = "#fff"; c.font = "800 40px " + F; c.fillText("TicketDrams", 110, 140);
    c.font = "600 30px " + F; c.fillStyle = "#F9A8D4"; c.fillText((d.categoria || "").toUpperCase(), 110, 470);
    c.fillStyle = "#fff"; c.font = "800 66px " + F;
    lineas(c, d.evento, W - 220).slice(0, 2).forEach(function (t, i) { c.fillText(t, 110, 550 + i * 74); });
    c.restore();
    // datos
    var y = 790;
    function campo(x, y, et, val, ancho, tam) {
      c.fillStyle = "#7D7896"; c.font = "600 26px " + F; c.fillText(et.toUpperCase(), x, y);
      c.fillStyle = "#160F2E"; c.font = "800 " + (tam || 38) + "px " + F;
      lineas(c, val, ancho).slice(0, 2).forEach(function (t, i) { c.fillText(t, x, y + 48 + i * 46); });
    }
    campo(110, y, "Fecha", d.fecha, 560); campo(720, y, "Hora", d.hora, 260);
    campo(110, y + 150, "Localidad", d.localidad, 380); campo(500, y + 150, "Asiento", d.asiento, 480);
    campo(110, y + 300, "Lugar", d.lugar, 860, 34);
    if (d.titular) campo(110, y + 420, "Titular", d.titular, 860, 34);
    // línea perforada
    c.setLineDash([18, 14]); c.strokeStyle = "#D9D3EA"; c.lineWidth = 4;
    c.beginPath(); c.moveTo(110, 1370); c.lineTo(W - 110, 1370); c.stroke(); c.setLineDash([]);
    c.fillStyle = "#160F2E"; c.beginPath(); c.arc(60, 1370, 34, 0, 7); c.arc(W - 60, 1370, 34, 0, 7); c.fill();
    // QR
    var q = 330;
    if (qr) c.drawImage(qr, (W - q) / 2, 1400, q, q);
    c.fillStyle = "#160F2E"; c.font = "800 40px ui-monospace, Consolas, monospace"; c.textAlign = "center";
    c.fillText(d.codigo, W / 2, 1786);
    c.fillStyle = "#7D7896"; c.font = "500 26px " + F; c.fillText("Un solo ingreso · presenta este QR en la puerta", W / 2, 1830);
    return cv;
  }

  function guardar(boton) {
    var d = boton.dataset;
    return Promise.all([cargar(d.poster), qrImagen(boton)]).then(function (r) {
      var cv = dibujar(d, r[0], r[1]);
      return new Promise(function (ok) { cv.toBlob(function (b) { ok({ blob: b, nombre: "TicketDrams-" + d.codigo + ".png" }); }, "image/png"); });
    });
  }

  function descargar(a) {
    var u = URL.createObjectURL(a.blob), l = document.createElement("a");
    l.href = u; l.download = a.nombre; document.body.appendChild(l); l.click(); l.remove(); setTimeout(function () { URL.revokeObjectURL(u); }, 4000);
  }

  function compartir(archivos) {
    var files = archivos.map(function (a) { return new File([a.blob], a.nombre, { type: "image/png" }); });
    var movil = /Android|iPhone|iPad/i.test(navigator.userAgent);
    if (movil && navigator.canShare && navigator.canShare({ files: files })) {
      return navigator.share({ files: files, title: "Mis entradas TicketDrams" }).catch(function () {});
    }
    archivos.forEach(descargar);
  }

  document.querySelectorAll("[data-wallet]").forEach(function (b) {
    b.addEventListener("click", function () {
      var t = b.innerHTML; b.disabled = true; b.innerHTML = '<i class="ti ti-loader-2"></i>Preparando…';
      guardar(b).then(function (a) { return compartir([a]); }).finally(function () { b.disabled = false; b.innerHTML = t; });
    });
  });
  var todos = document.querySelector("[data-wallet-todos]");
  if (todos) todos.addEventListener("click", function () {
    var bs = Array.prototype.slice.call(document.querySelectorAll("[data-wallet]"));
    Promise.all(bs.map(guardar)).then(compartir);
  });
})();
