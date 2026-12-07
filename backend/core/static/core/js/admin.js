/* Admin dashboard charts and congestion map */
(function () {
  "use strict";
  var read = function (id) { var el = document.getElementById(id); return el ? JSON.parse(el.textContent) : null; };
  var css = getComputedStyle(document.documentElement);
  var c = function (name) { return css.getPropertyValue(name).trim(); };

  if (window.Chart) {
    Chart.defaults.font.family = c("--font-body");
    Chart.defaults.color = c("--granite-700");
    var daily = read("chart-daily-data");
    if (daily) {
      new Chart(document.getElementById("chart-daily"), {
        type: "bar",
        data: { labels: daily.labels, datasets: [{ label: "Bookings", data: daily.values, backgroundColor: c("--msasa"), borderRadius: 4, maxBarThickness: 18 }] },
        options: { maintainAspectRatio: false, plugins: { legend: { display: false } },
          scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } }, y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: c("--granite-100") } } } }
      });
    }
    var dest = read("chart-dest-data");
    if (dest) {
      new Chart(document.getElementById("chart-dest"), {
        type: "bar",
        data: { labels: dest.labels, datasets: [{ label: "USD", data: dest.values, backgroundColor: dest.labels.map(function (_, i) { return i === 0 ? c("--gold") : c("--msasa-600"); }), borderRadius: 4 }] },
        options: { indexAxis: "y", maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (ctx) { return "$" + ctx.parsed.x.toLocaleString(); } } } },
          scales: { x: { grid: { color: c("--granite-100") }, ticks: { callback: function (v) { return "$" + v; } } }, y: { grid: { display: false } } } }
      });
    }
  }

  var mapEl = document.getElementById("admin-map");
  var pts = read("admin-map-data");
  var boot = function () {
    if (!mapEl || !pts) return;
    if (!window.L) { setTimeout(boot, 60); return; }
    var map = L.map(mapEl, { scrollWheelZoom: false }).setView([-19.0, 29.8], 6);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      // OpenStreetMap's own tiles: free with this credit line, no key needed. (CARTO's tiles now
      // need an API key away from localhost.) Swap in a keyed provider here if traffic grows.
      maxZoom: 12,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    }).addTo(map);
    var colors = { quiet: c("--crowd-quiet"), steady: c("--crowd-steady"), busy: c("--crowd-busy"), saturated: c("--crowd-saturated") };
    var bounds = [];
    pts.forEach(function (p) {
      var r = 8 + Math.min(p.pct, 120) / 6;
      L.circleMarker([p.lat, p.lng], { radius: r, color: "#fff", weight: 2, fillColor: colors[p.level] || colors.steady, fillOpacity: .85 })
        .bindTooltip("<strong>" + p.name + "</strong><br>" + p.pct + "% of capacity · " + p.listings + " listings<br>" + p.tier)
        .addTo(map);
      bounds.push([p.lat, p.lng]);
    });
    if (bounds.length) map.fitBounds(bounds, { padding: [24, 24] });
  };
  boot();
})();
