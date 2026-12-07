/* Listing page: live total, lightbox, share */
(function () {
  "use strict";

  var form = document.querySelector("[data-booking]");
  if (form) {
    var price = parseFloat(form.dataset.price || "0");
    var commission = parseFloat(form.dataset.commission || "0");
    var levy = parseFloat(form.dataset.levy || "0");
    // Same rule as the split engine: work in cents, round each fee half-up, host gets the rest.
    var hostNet = function (t) {
      var c = Math.round(t * 100);
      return (c - Math.round(c * commission) - Math.round(c * levy)) / 100;
    };
    var people = form.querySelector("[name=num_people]");
    var total = form.querySelector("[data-total]");
    var toHost = form.querySelector("[data-to-host]");
    var fmt = function (v) { return "$" + v.toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ","); };
    var update = function () {
      var t = price * parseInt(people.value || "1", 10);
      total.textContent = fmt(t);
      if (toHost) toHost.textContent = fmt(hostNet(t));
    };
    people.addEventListener("change", update);
    update();
  }

  var dataEl = document.getElementById("gallery-photos");
  var box = document.getElementById("lightbox");
  if (dataEl && box) {
    var photos = JSON.parse(dataEl.textContent);
    var img = box.querySelector("[data-lb-img]");
    var count = box.querySelector("[data-lb-count]");
    var thumbs = box.querySelectorAll("[data-lb-thumb]");
    var idx = 0, lastFocus = null;
    var render = function () {
      img.src = photos[idx];
      count.textContent = (idx + 1) + " / " + photos.length;
      thumbs.forEach(function (t, i) { t.classList.toggle("is-active", i === idx); });
    };
    var open = function (i) {
      idx = i; lastFocus = document.activeElement; render();
      box.classList.add("is-open"); document.body.style.overflow = "hidden";
      box.querySelector("[data-lb-close]").focus();
    };
    var close = function () {
      box.classList.remove("is-open"); document.body.style.overflow = "";
      if (lastFocus) lastFocus.focus();
    };
    var move = function (d) { idx = (idx + d + photos.length) % photos.length; render(); };
    document.querySelectorAll("[data-lightbox-index]").forEach(function (el) {
      el.addEventListener("click", function () { open(parseInt(el.dataset.lightboxIndex, 10) || 0); });
    });
    box.querySelector("[data-lb-close]").addEventListener("click", close);
    box.querySelector("[data-lb-prev]").addEventListener("click", function () { move(-1); });
    box.querySelector("[data-lb-next]").addEventListener("click", function () { move(1); });
    thumbs.forEach(function (t) { t.addEventListener("click", function () { idx = parseInt(t.dataset.lbThumb, 10); render(); }); });
    box.addEventListener("click", function (e) { if (e.target === box || e.target.classList.contains("lightbox__stage")) close(); });
    document.addEventListener("keydown", function (e) {
      if (!box.classList.contains("is-open")) return;
      if (e.key === "Escape") close();
      if (e.key === "ArrowRight") move(1);
      if (e.key === "ArrowLeft") move(-1);
    });
    var sx = null;
    box.addEventListener("touchstart", function (e) { sx = e.touches[0].clientX; }, { passive: true });
    box.addEventListener("touchend", function (e) {
      if (sx === null) return;
      var dx = e.changedTouches[0].clientX - sx;
      if (Math.abs(dx) > 50) move(dx < 0 ? 1 : -1);
      sx = null;
    });
  }

  var share = document.querySelector("[data-share]");
  if (share) {
    share.addEventListener("click", function () {
      var data = { title: share.dataset.title, url: location.href };
      if (navigator.share) { navigator.share(data).catch(function () {}); return; }
      if (navigator.clipboard) {
        navigator.clipboard.writeText(location.href).then(function () {
          share.innerHTML = '<i class="bi bi-check2"></i>Link copied';
        });
      }
    });
  }
})();
