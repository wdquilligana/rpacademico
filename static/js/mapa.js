/* Mapa del recinto y selección de asientos · TicketDrams
   Dibuja el plano según el lugar (estadio, coliseo, teatro o escenario), deja tocar
   una zona para ver sus asientos y elegirlos. Los asientos elegidos se envían en
   campos ocultos asientos_<localidad> y se apartan 10 minutos al continuar. */
(function () {
  var datos = document.getElementById("dataMapa");
  var svg = document.getElementById("mapa");
  if (!datos || !svg) return;
  var M = JSON.parse(datos.textContent);
  var L = M.localidades, orden = M.orden;
  var COL = ["#EC4899", "#A855F7", "#6366F1", "#0EA5E9", "#14B8A6", "#F59E0B"];
  var color = {}; orden.forEach(function (c, i) { color[c] = COL[i % COL.length]; });
  var sel = {};            // {localidad: [números]}
  var actual = null;       // localidad abierta
  Object.keys(M.previa || {}).forEach(function (c) { if (L[c]) sel[c] = M.previa[c].slice(); });

  function total() { var n = 0; for (var c in sel) n += sel[c].length; return n; }
  function dinero(v) { return "$" + v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function fila(i) { var s = ""; i += 1; while (i) { var r = (i - 1) % 26; s = String.fromCharCode(65 + r) + s; i = Math.floor((i - 1) / 26); } return s; }
  function etiqueta(c, n) { var k = L[c].cols; return "Fila " + fila(Math.floor((n - 1) / k)) + " · Asiento " + ((n - 1) % k + 1); }

  // ---------- Zonas de cada tipo de recinto ----------
  var PLANOS = {
    estadio: {
      zonas: [
        { k: "palco", kw: ["palco", "vip"] }, { k: "tribuna", kw: ["tribuna", "occidental"] },
        { k: "preferencia", kw: ["preferencia", "oriental"] }, { k: "general", kw: ["general", "norte", "sur"] }],
      fondo: '<rect x="20" y="12" width="560" height="356" rx="150" fill="#EEF2EA"/>' +
        '<rect x="172" y="108" width="256" height="164" rx="40" fill="#C2410C" opacity=".22"/>' +
        '<rect x="186" y="118" width="228" height="144" rx="6" fill="#3E9B4F"/>' +
        '<g stroke="#fff" stroke-width="1.6" fill="none" opacity=".9"><rect x="194" y="126" width="212" height="128"/><line x1="300" y1="126" x2="300" y2="254"/>' +
        '<circle cx="300" cy="190" r="20"/><rect x="194" y="160" width="28" height="60"/><rect x="378" y="160" width="28" height="60"/></g>' +
        '<text x="300" y="194" text-anchor="middle" font-size="10" fill="#fff" font-weight="700" opacity=".85">CANCHA</text>',
      formas: {
        preferencia: ['M160 34 L440 34 L418 100 L182 100 Z', [300, 72]],
        tribuna: ['M182 280 L418 280 L440 346 L160 346 Z', [300, 330]],
        palco: ['M250 280 L350 280 L356 306 L244 306 Z', [300, 297]],
        general: ['M150 44 C52 96 52 284 150 336 L174 274 C124 248 124 132 174 106 Z|M450 44 C548 96 548 284 450 336 L426 274 C476 248 476 132 426 106 Z',
          [100, 190, -90], [500, 190, 90]]
      },
      nombres: { general: ["General Norte", "General Sur"] }
    },
    coliseo: {  // Coliseo General Rumiñahui: cancha con sillas, tribunas a los lados, preferencia al fondo y general arriba
      zonas: [{ k: "cancha", kw: ["butaca", "silla", "vip", "cancha", "pista", "box", "golden"] }, { k: "palco", kw: ["palco"] },
        { k: "tribuna", kw: ["tribuna"] }, { k: "preferencia", kw: ["preferencia"] }, { k: "general", kw: ["general", "galería", "galeria"] }],
      fondo: '<rect x="22" y="12" width="556" height="364" rx="34" fill="#F1EEF8"/>' +
        '<rect x="232" y="66" width="136" height="24" rx="5" fill="#160F2E"/><text x="300" y="82" fill="#fff" font-size="10.5" font-weight="800" text-anchor="middle">ESCENARIO</text>',
      formas: {
        general: ['M30 64 L90 64 L90 330 L510 330 L510 64 L570 64 L570 356 Q570 370 556 370 L44 370 Q30 370 30 356 Z', [60, 200, -90], [540, 200, 90], [300, 352]],
        tribuna: ['M98 64 L164 64 L164 276 L98 276 Z|M502 64 L436 64 L436 276 L502 276 Z', [131, 170, -90], [469, 170, 90]],
        preferencia: ['M98 284 L502 284 L502 322 L98 322 Z', [300, 302]],
        palco: ['M30 20 L150 20 L150 56 L30 56 Z|M450 20 L570 20 L570 56 L450 56 Z', [90, 36], [510, 36]],
        cancha: ['M176 98 L424 98 L424 276 L176 276 Z', [300, 186]]
      },
      nombres: { general: ["General", "General", "General"], tribuna: ["Tribuna", "Tribuna"], palco: ["Palco", "Palco"] },
      vacia: { cancha: '<rect x="176" y="98" width="248" height="178" rx="4" fill="#E9C48F"/><rect x="186" y="108" width="228" height="158" fill="none" stroke="#fff" stroke-width="1.5"/><line x1="300" y1="108" x2="300" y2="266" stroke="#fff" stroke-width="1.5"/><circle cx="300" cy="187" r="18" fill="none" stroke="#fff" stroke-width="1.5"/>' }
    },
    toros: {  // Plaza de Toros Quito: ruedo al centro con el escenario y graderíos circulares
      zonas: [{ k: "ruedo", kw: ["ruedo", "vip", "cancha", "box", "golden", "pista", "arena"] },
        { k: "barrera", kw: ["barrera", "palco", "butaca", "platea"] }, { k: "preferencia", kw: ["preferencia", "tendido", "tribuna"] },
        { k: "general", kw: ["general", "sol", "sombra", "galería", "galeria"] }],
      fondo: '<circle cx="300" cy="192" r="190" fill="#F1EEF8"/>',
      formas: {
        general: [anillo(300, 192, 186, 186, 158, 158), [300, 362]],
        preferencia: [anillo(300, 192, 150, 150, 120, 120), [300, 326]],
        barrera: [anillo(300, 192, 112, 112, 80, 80), [300, 289]],
        ruedo: ['M228 192 a72 72 0 1 0 144 0 a72 72 0 1 0 -144 0 Z', [300, 214]]
      },
      vacia: { ruedo: '<circle cx="300" cy="192" r="72" fill="#E8D5A9"/>' },
      encima: '<rect x="262" y="138" width="76" height="22" rx="5" fill="#160F2E"/><text x="300" y="153" fill="#fff" font-size="10" font-weight="800" text-anchor="middle">ESCENARIO</text>'
    },
    teatro: {
      zonas: [{ k: "platea", kw: ["platea", "luneta", "vip", "orquesta"] }, { k: "palco", kw: ["palco"] },
        { k: "balcon", kw: ["balcón", "balcon", "galería", "galeria", "general", "mezanine"] }],
      fondo: '<rect x="20" y="10" width="560" height="360" rx="22" fill="#F4F1FA"/>' +
        '<path d="M190 22 L410 22 L410 50 Q300 66 190 50 Z" fill="#160F2E"/><text x="300" y="42" fill="#fff" font-size="11" font-weight="800" text-anchor="middle">ESCENARIO</text>',
      formas: {
        platea: ['M180 74 Q300 92 420 74 L466 238 Q300 266 134 238 Z', [300, 170]],
        palco: ['M70 70 L118 70 L106 254 L58 254 Z|M482 70 L530 70 L542 254 L494 254 Z', [88, 162], [512, 162]],
        balcon: ['M118 262 Q300 296 482 262 L506 344 Q300 380 94 344 Z', [300, 322]]
      },
      nombres: { palco: ["Palco izq.", "Palco der."] }
    }
  };

  function anillo(cx, cy, rx1, ry1, rx2, ry2) {
    return "M" + (cx - rx1) + " " + cy + " a" + rx1 + " " + ry1 + " 0 1 0 " + 2 * rx1 + " 0 a" + rx1 + " " + ry1 + " 0 1 0 " + -2 * rx1 + " 0 Z " +
      "M" + (cx - rx2) + " " + cy + " a" + rx2 + " " + ry2 + " 0 1 1 " + 2 * rx2 + " 0 a" + rx2 + " " + ry2 + " 0 1 1 " + -2 * rx2 + " 0 Z";
  }

  // Asigna cada localidad del evento a una zona del plano (por nombre y, si no, por precio)
  function asignar(plano) {
    var zonaDe = {}, libre = plano.zonas.map(function (z) { return z.k; });
    orden.forEach(function (c) {
      var n = L[c].nombre.toLowerCase();
      var z = plano.zonas.filter(function (z) { return libre.indexOf(z.k) >= 0 && z.kw.some(function (k) { return n.indexOf(k) >= 0; }); })[0];
      if (z) { zonaDe[z.k] = c; libre.splice(libre.indexOf(z.k), 1); }
    });
    orden.forEach(function (c) {
      var ya = Object.keys(zonaDe).some(function (k) { return zonaDe[k] === c; });
      if (!ya && libre.length) { zonaDe[libre.shift()] = c; }
    });
    return zonaDe;
  }

  function texto(x, y, t, size, peso, col) {
    return '<text x="' + x + '" y="' + y + '" text-anchor="middle" font-size="' + size + '" font-weight="' + peso + '" fill="' + col + '" pointer-events="none">' + t + "</text>";
  }

  function dibujar() {
    var h = "", plano = PLANOS[M.tipo];
    if (!plano) return dibujarEscenario();
    var zonaDe = asignar(plano);
    h += plano.fondo;
    plano.zonas.forEach(function (z) {
      var forma = plano.formas[z.k], c = zonaDe[z.k], l = c && L[c];
      if (!c && plano.vacia && plano.vacia[z.k]) { h += plano.vacia[z.k]; return; }
      var agot = l && l.disponibles === 0;
      var fill = !l ? "#DCD7E8" : agot ? "#BDB7CC" : color[c];
      var clase = "zona" + (l && !agot ? " activa" : "") + (actual === c ? " on" : "") + (actual && actual !== c ? " dim" : "");
      forma[0].split("|").forEach(function (d) {
        h += '<path class="' + clase + '" data-loc="' + (c || "") + '" d="' + d + '" fill="' + fill + '" fill-rule="evenodd"/>';
      });
      for (var i = 1; i < forma.length; i++) {
        var p = forma[i], nombres = (plano.nombres || {})[z.k];
        var nom = l ? (nombres && forma.length > 2 ? nombres[i - 1] : l.nombre) : (nombres ? nombres[i - 1] : z.k);
        var col = l ? "#fff" : "#8A84A0";
        var et = texto(p[0], p[1] - 2, nom.toUpperCase(), 12, 800, col) +
          texto(p[0], p[1] + 13, l ? (agot ? "AGOTADO" : dinero(l.precio)) : "No habilitada", 11, 600, col);
        h += p[2] ? '<g transform="rotate(' + p[2] + " " + p[0] + " " + (p[1] + 5) + ')">' + et + "</g>" : et;
      }
    });
    if (plano.encima) h += plano.encima;
    svg.innerHTML = h;
  }

  function dibujarEscenario() {
    var h = '<rect x="20" y="10" width="560" height="360" rx="22" fill="#F4F1FA"/><rect x="210" y="22" width="180" height="34" rx="8" fill="#160F2E"/>' +
      texto(300, 44, "ESCENARIO", 13, 800, "#fff");
    var cx = 300, cy = 56, n = orden.length;
    orden.forEach(function (c, k) {
      var l = L[c], r1 = 46 + k * (250 / n), r2 = 46 + (k + 1) * (250 / n) - 8;
      var d = "M" + (cx - r2) + " " + cy + " A" + r2 + " " + r2 + " 0 0 0 " + (cx + r2) + " " + cy + " L" + (cx + r1) + " " + cy + " A" + r1 + " " + r1 + " 0 0 1 " + (cx - r1) + " " + cy + "Z";
      var agot = l.disponibles === 0;
      var clase = "zona" + (agot ? "" : " activa") + (actual === c ? " on" : "") + (actual && actual !== c ? " dim" : "");
      h += '<path class="' + clase + '" data-loc="' + c + '" d="' + d + '" fill="' + (agot ? "#BDB7CC" : color[c]) + '"/>';
      var ry = cy + (r1 + r2) / 2;
      h += texto(cx, ry + 2, l.nombre.toUpperCase(), 12.5, 800, "#fff") + texto(cx, ry + 17, agot ? "AGOTADO" : dinero(l.precio), 11, 600, "#fff");
    });
    svg.innerHTML = h;
  }

  // ---------- Asientos ----------
  var panel = document.getElementById("asientos");
  function abrir(c) {
    if (!c || !L[c] || L[c].disponibles === 0) return;
    actual = c; dibujar(); pintarAsientos();
    document.querySelectorAll(".loc-row[data-loc]").forEach(function (r) { r.classList.toggle("on", r.dataset.loc === c); });
    panel.hidden = false;
    if (window.innerWidth < 900) panel.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function pintarAsientos() {
    var l = L[actual], ocup = {}, bloq = {}, mios = {};
    l.ocupados.forEach(function (n) { ocup[n] = 1; }); l.bloqueados.forEach(function (n) { bloq[n] = 1; });
    (sel[actual] || []).forEach(function (n) { mios[n] = 1; });
    document.getElementById("as-titulo").textContent = l.nombre;
    document.getElementById("as-precio").textContent = dinero(l.precio) + " c/u · " + l.disponibles + " libres";
    var filas = Math.ceil(l.aforo / l.cols), h = "";
    for (var f = 0; f < filas; f++) {
      h += '<div class="as-fila"><span class="as-letra">' + fila(f) + "</span>";
      for (var k = 0; k < l.cols; k++) {
        var n = f * l.cols + k + 1;
        if (n > l.aforo) { h += '<span class="as-hueco"></span>'; continue; }
        var est = mios[n] ? "mio" : ocup[n] ? "ocupado" : bloq[n] ? "apartado" : "libre";
        var pasillo = l.cols >= 16 && (k === Math.floor(l.cols / 4) || k === l.cols - Math.floor(l.cols / 4)) ? " pasillo" : "";
        h += '<button type="button" class="as ' + est + pasillo + '" data-n="' + n + '" title="' + etiqueta(actual, n) + '"' +
          (est === "ocupado" || est === "apartado" || !M.abierta ? " disabled" : "") + ">" + (k + 1) + "</button>";
      }
      h += '<span class="as-letra">' + fila(f) + "</span></div>";
    }
    document.getElementById("as-grid").innerHTML = h;
    resumen();
  }

  function tocar(n) {
    var lista = sel[actual] || (sel[actual] = []), i = lista.indexOf(n);
    if (i >= 0) lista.splice(i, 1);
    else {
      if (total() >= M.max) { aviso(M.ya_tiene ? "Ya tienes " + M.ya_tiene + " entradas para este evento: solo puedes elegir " + M.max + " más (máximo " + (M.max + M.ya_tiene) + " por persona)."
        : "Puedes comprar máximo " + M.max + " entradas por persona para cada evento."); return; }
      lista.push(n);
    }
    if (!lista.length) delete sel[actual];
    pintarAsientos();
  }

  function mejores(cuantos) {
    var l = L[actual], no = {};
    l.ocupados.concat(l.bloqueados).forEach(function (n) { no[n] = 1; });
    Object.keys(sel).forEach(function (c) { if (c !== actual) return; sel[c].forEach(function (n) { delete no[n]; }); });
    var cupo = M.max - (total() - (sel[actual] || []).length);
    cuantos = Math.min(cuantos, cupo);
    if (cuantos <= 0) { aviso(M.max ? "Ya elegiste el máximo de " + M.max + " entradas." : "Ya llegaste al máximo de entradas por persona para este evento."); return; }
    // busca asientos juntos en la misma fila, lo más cerca del centro y de adelante
    var mejor = null, filas = Math.ceil(l.aforo / l.cols);
    for (var f = 0; f < filas && !mejor; f++) {
      var cand = [];
      for (var k = 0; k + cuantos <= l.cols; k++) {
        var ok = true, tramo = [];
        for (var j = 0; j < cuantos; j++) { var n = f * l.cols + k + j + 1; if (n > l.aforo || no[n]) { ok = false; break; } tramo.push(n); }
        if (ok) cand.push({ t: tramo, d: Math.abs(k + cuantos / 2 - l.cols / 2) });
      }
      if (cand.length) { cand.sort(function (a, b) { return a.d - b.d; }); mejor = cand[0].t; }
    }
    if (!mejor) { aviso("No hay " + cuantos + " asientos juntos en esta zona. Elígelos uno por uno."); return; }
    sel[actual] = mejor; pintarAsientos();
  }

  function resumen() {
    var cont = document.getElementById("resumen"), h = "", sub = 0, n = 0;
    orden.forEach(function (c) {
      (sel[c] || []).slice().sort(function (a, b) { return a - b; }).forEach(function (s) {
        n++; sub += L[c].precio;
        h += '<span class="seat-chip" style="--c:' + color[c] + '"><b>' + L[c].nombre + "</b> " + etiqueta(c, s) +
          '<button type="button" data-q="' + c + ":" + s + '" aria-label="Quitar">×</button></span>';
      });
      var inp = document.querySelector('input[name="asientos_' + c + '"]');
      if (inp) inp.value = (sel[c] || []).join(",");
      var cnt = document.querySelector('.loc-row[data-loc="' + c + '"] .cnt');
      if (cnt) cnt.textContent = (sel[c] || []).length ? (sel[c].length + " elegido" + (sel[c].length > 1 ? "s" : "")) : "";
    });
    cont.innerHTML = h || '<span class="muted">Toca una zona del mapa y elige tus asientos.</span>';
    document.getElementById("sub").textContent = dinero(sub);
    document.getElementById("cuantos").textContent = n + " de " + M.max;
    var go = document.getElementById("go"); if (go) go.disabled = n === 0;
  }

  function aviso(t) {
    var a = document.getElementById("as-aviso"); a.textContent = t; a.hidden = false;
    clearTimeout(aviso.t); aviso.t = setTimeout(function () { a.hidden = true; }, 3200);
  }

  svg.addEventListener("click", function (e) { var z = e.target.closest(".zona.activa"); if (z) abrir(z.dataset.loc); });
  document.querySelectorAll(".loc-row[data-loc]").forEach(function (r) { r.addEventListener("click", function () { abrir(r.dataset.loc); }); });
  document.getElementById("as-grid").addEventListener("click", function (e) { var b = e.target.closest(".as"); if (b && !b.disabled) tocar(parseInt(b.dataset.n)); });
  document.getElementById("resumen").addEventListener("click", function (e) {
    var b = e.target.closest("[data-q]"); if (!b) return; var p = b.dataset.q.split(":");
    sel[p[0]].splice(sel[p[0]].indexOf(parseInt(p[1])), 1); if (!sel[p[0]].length) delete sel[p[0]];
    if (actual) pintarAsientos(); else resumen();
  });
  document.querySelectorAll("[data-mejores]").forEach(function (b) { b.addEventListener("click", function () {
    mejores(parseInt(document.getElementById("as-cant").value || 1)); }); });
  document.querySelectorAll("[data-cant]").forEach(function (b) { b.addEventListener("click", function () {
    var i = document.getElementById("as-cant"); i.value = Math.max(1, Math.min(M.max, parseInt(i.value || 1) + parseInt(b.dataset.cant))); }); });
  document.getElementById("as-cerrar").addEventListener("click", function () { actual = null; panel.hidden = true; dibujar();
    document.querySelectorAll(".loc-row.on").forEach(function (r) { r.classList.remove("on"); }); });

  dibujar(); resumen();
  var primera = Object.keys(sel)[0]; if (primera) abrir(primera);
})();
