/* Smart Dzimbabwe — shared behaviour. No framework, progressive enhancement only. */
(function () {
  "use strict";
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* Header: transparent over the hero, solid once scrolled */
  var header = document.querySelector("[data-header]");
  if (header && header.classList.contains("site-header--overlay")) {
    var onScroll = function () { header.classList.toggle("is-scrolled", window.scrollY > 40); };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* Mobile menu */
  var toggle = document.querySelector("[data-nav-toggle]");
  if (toggle && header) {
    toggle.addEventListener("click", function () {
      var open = header.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.querySelector(".bi").className = open ? "bi bi-x-lg" : "bi bi-list";
    });
  }

  /* Toasts */
  document.querySelectorAll("[data-toast]").forEach(function (t, i) {
    var close = function () { t.classList.add("is-leaving"); setTimeout(function () { t.remove(); }, 300); };
    var btn = t.querySelector("[data-dismiss]");
    if (btn) btn.addEventListener("click", close);
    if (!t.classList.contains("toast--error")) setTimeout(close, 6000 + i * 800);
  });

  /* Reveal on scroll */
  var reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window && !reduceMotion) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add("is-visible"); io.unobserve(e.target); }
      });
    }, { rootMargin: "0px 0px -8% 0px" });
    reveals.forEach(function (el) { io.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add("is-visible"); });
  }

  /* Hero video: pick a source that suits the connection, pause when off-screen */
  var video = document.querySelector("[data-hero-video]");
  if (video && !reduceMotion) {
    var conn = navigator.connection || {};
    var saveData = conn.saveData || /(^|-)2g$/.test(conn.effectiveType || "");
    if (!saveData) {
      var src = window.innerWidth >= 900 ? video.dataset.srcLarge : video.dataset.srcSmall;
      video.src = src;
      video.load();
      var play = video.play();
      if (play && play.catch) play.catch(function () {});
      if ("IntersectionObserver" in window) {
        new IntersectionObserver(function (entries) {
          entries.forEach(function (e) { if (e.isIntersecting) { video.play().catch(function () {}); } else { video.pause(); } });
        }).observe(video);
      }
    }
  }

  /* Prevent double-submits; show a spinner on the button that was pressed */
  document.querySelectorAll("form[data-once]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (form.dataset.sent) { e.preventDefault(); return; }
      form.dataset.sent = "1";
      var btn = e.submitter || form.querySelector("[type=submit]");
      if (btn) {
        btn.classList.add("is-loading");
        // Keep the button's name/value in the POST even though it becomes disabled
        if (btn.name) {
          var h = document.createElement("input");
          h.type = "hidden"; h.name = btn.name; h.value = btn.value || "1";
          form.appendChild(h);
        }
      }
    });
  });

  /* Confirm destructive actions */
  document.querySelectorAll("[data-confirm]").forEach(function (el) {
    el.addEventListener("click", function (e) {
      if (!window.confirm(el.dataset.confirm)) e.preventDefault();
    });
  });

  /* Auto-submit filter controls */
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { el.form && el.form.requestSubmit ? el.form.requestSubmit() : el.form.submit(); });
  });

  /* File dropzones with a live preview */
  document.querySelectorAll(".dropzone input[type=file]").forEach(function (input) {
    var zone = input.closest(".dropzone");
    var label = zone.querySelector("[data-file-label]");
    var preview = zone.querySelector(".dropzone__preview");
    ["dragenter", "dragover"].forEach(function (ev) { zone.addEventListener(ev, function () { zone.classList.add("is-over"); }); });
    ["dragleave", "drop"].forEach(function (ev) { zone.addEventListener(ev, function () { zone.classList.remove("is-over"); }); });
    input.addEventListener("change", function () {
      var files = Array.prototype.slice.call(input.files || []);
      zone.classList.toggle("has-file", files.length > 0);
      if (label) label.textContent = files.length === 0 ? label.dataset.empty : (files.length === 1 ? files[0].name : files.length + " files selected");
      if (preview) {
        preview.innerHTML = "";
        var f = files[0];
        if (f && /^image\//.test(f.type)) { var img = new Image(); img.src = URL.createObjectURL(f); preview.appendChild(img); }
        else if (f && /^video\//.test(f.type)) { var v = document.createElement("video"); v.src = URL.createObjectURL(f); v.muted = true; preview.appendChild(v); }
      }
    });
  });

  /* Offline indicator + service worker */
  var offline = document.querySelector("[data-offline]");
  var setOnline = function () { if (offline) offline.classList.toggle("is-shown", !navigator.onLine); };
  window.addEventListener("online", setOnline);
  window.addEventListener("offline", setOnline);
  setOnline();
  if ("serviceWorker" in navigator && location.protocol !== "file:") {
    window.addEventListener("load", function () { navigator.serviceWorker.register("/sw.js").catch(function () {}); });
  }
})();
