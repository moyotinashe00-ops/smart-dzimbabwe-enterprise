/* Explore: 3D gallery ring and map view */
(function () {
  "use strict";

  /* ---------------------------------------------------------- 3D ring */
  var stage = document.querySelector("[data-ring]");
  if (stage) {
    var track = stage.querySelector("[data-ring-track]");
    var items = Array.prototype.slice.call(track.querySelectorAll(".ring__item"));
    var n = items.length;
    var detail = document.querySelector("[data-ring-detail]");
    var counter = stage.querySelector("[data-ring-count]");
    var step = 360 / Math.max(n, 1);
    var current = 0;
    var rotation = 0;

    var radius = function () {
      var w = items[0] ? items[0].offsetWidth : 260;
      // Spread cards so neighbours don't overlap; keep small rings from collapsing.
      return Math.round(Math.max(w * 1.15, (w + 34) / (2 * Math.tan(Math.PI / Math.max(n, 3)))));
    };

    var layout = function () {
      var r = radius();
      items.forEach(function (el, i) {
        el.style.transform = "rotateY(" + (i * step) + "deg) translateZ(" + r + "px)";
      });
      track.style.transform = "translateZ(" + (-r) + "px) rotateY(" + rotation + "deg)";
      track.dataset.r = r;
    };

    var show = function () {
      var idx = ((current % n) + n) % n;
      items.forEach(function (el, i) { el.classList.toggle("is-front", i === idx); el.setAttribute("aria-hidden", i === idx ? "false" : "true"); });
      var el = items[idx];
      if (counter) counter.textContent = (idx + 1) + " / " + n;
      if (detail && el) {
        detail.querySelector("[data-d-title]").textContent = el.dataset.title;
        detail.querySelector("[data-d-place]").textContent = el.dataset.place + (el.dataset.level ? " · " + el.dataset.level : "");
        detail.querySelector("[data-d-host]").textContent = "Hosted by " + el.dataset.host;
        detail.querySelector("[data-d-price]").textContent = el.dataset.price;
        detail.querySelector("[data-d-why]").textContent = el.dataset.why ? "· " + el.dataset.why : "";
        detail.querySelector("[data-d-url]").href = el.dataset.url;
      }
    };

    var go = function (delta) {
      current += delta;
      rotation = -current * step;
      track.style.transform = "translateZ(" + (-track.dataset.r) + "px) rotateY(" + rotation + "deg)";
      show();
    };

    stage.querySelector("[data-ring-prev]").addEventListener("click", function () { go(-1); });
    stage.querySelector("[data-ring-next]").addEventListener("click", function () { go(1); });
    stage.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight") { go(1); e.preventDefault(); }
      if (e.key === "ArrowLeft") { go(-1); e.preventDefault(); }
      if (e.key === "Enter") { var el = items[((current % n) + n) % n]; if (el) location.href = el.dataset.url; }
    });

    // Drag / swipe to spin; a tap on the front card opens it.
    var startX = null, startRot = 0, moved = false;
    stage.addEventListener("pointerdown", function (e) {
      if (e.target.closest("button")) return;
      startX = e.clientX; startRot = rotation; moved = false;
      track.classList.add("is-dragging");
      stage.setPointerCapture(e.pointerId);
    });
    stage.addEventListener("pointermove", function (e) {
      if (startX === null) return;
      var dx = e.clientX - startX;
      if (Math.abs(dx) > 4) moved = true;
      rotation = startRot + dx * 0.35;
      track.style.transform = "translateZ(" + (-track.dataset.r) + "px) rotateY(" + rotation + "deg)";
    });
    var end = function (e) {
      if (startX === null) return;
      track.classList.remove("is-dragging");
      if (!moved) {
        var card = e.target.closest && e.target.closest(".ring__item");
        if (card && card.classList.contains("is-front")) { location.href = card.dataset.url; return; }
        if (card) { current = Number(card.dataset.index); }
      } else {
        current = Math.round(-rotation / step);
      }
      startX = null;
      go(0);
    };
    stage.addEventListener("pointerup", end);
    stage.addEventListener("pointercancel", end);
    stage.addEventListener("wheel", function (e) {
      if (Math.abs(e.deltaX) > Math.abs(e.deltaY) && Math.abs(e.deltaX) > 20) { go(e.deltaX > 0 ? 1 : -1); e.preventDefault(); }
    }, { passive: false });

    window.addEventListener("resize", layout);
    layout();
    show();
  }

  /* -------------------------------------------------------------- map */
  var mapEl = document.getElementById("map");
  var dataEl = document.getElementById("map-points");
  if (mapEl && dataEl) {
    var boot = function () {
      if (!window.L) { setTimeout(boot, 60); return; }
      var points = JSON.parse(dataEl.textContent);
      var map = L.map(mapEl, { scrollWheelZoom: false, zoomControl: true }).setView([-19.0, 29.8], 6);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        // OpenStreetMap's own tiles: free with this credit line, no key needed. (CARTO's tiles now
        // need an API key away from localhost.) Swap in a keyed provider here if traffic grows.
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
      }).addTo(map);
      var colors = { quiet: "#1c6b4c", steady: "#4c7a93", busy: "#c98a0c", saturated: "#c8102e" };
      var markers = {};
      var bounds = [];
      var esc = function (s) { var d = document.createElement("div"); d.textContent = s; return d.innerHTML; };
      points.forEach(function (p) {
        var icon = L.divIcon({
          className: "", iconSize: [30, 30], iconAnchor: [15, 30], popupAnchor: [0, -28],
          html: '<div class="pin" style="--crowd-color:' + (colors[p.level] || colors.steady) + '"><span>$' + esc(p.price) + "</span></div>"
        });
        var m = L.marker([p.lat, p.lng], { icon: icon, title: p.title }).addTo(map);
        m.bindPopup('<a class="map-pop" href="' + p.url + '" style="text-decoration:none;color:inherit">' +
          (p.img ? '<img src="' + p.img + '" alt="">' : "") +
          "<strong>" + esc(p.title) + "</strong><span class=\"small muted\">" + esc(p.dest) + " · $" + esc(p.price) + "</span></a>");
        markers[p.id] = m;
        bounds.push([p.lat, p.lng]);
      });
      if (bounds.length > 1) map.fitBounds(bounds, { padding: [40, 40], maxZoom: 9 });
      else if (bounds.length === 1) map.setView(bounds[0], 9);
      document.querySelectorAll("[data-map-item]").forEach(function (el) {
        el.addEventListener("mouseenter", function () { var m = markers[el.dataset.mapItem]; if (m) m.openPopup(); });
        el.addEventListener("focus", function () { var m = markers[el.dataset.mapItem]; if (m) m.openPopup(); });
      });
    };
    boot();
  }
})();
