/* Voice onboarding: record, visualise, send to /api/transcribe-audio/, fall back to the browser's own speech recognition. */
(function () {
  "use strict";
  var root = document.querySelector("[data-recorder]");
  if (!root) return;
  var mic = root.querySelector("[data-mic]");
  var wave = root.querySelector("[data-wave]");
  var bars = wave.querySelectorAll("i");
  var timeEl = root.querySelector("[data-time]");
  var statusEl = root.querySelector("[data-rec-status]");
  var textarea = document.getElementById("g-text");
  var csrf = (document.querySelector("[name=csrfmiddlewaretoken]") || {}).value;
  var tokenEl = document.querySelector("[data-voice-token]");
  var player = root.querySelector("[data-voice-player]");
  var audioEl = root.querySelector("[data-voice-audio]");
  var originalEl = root.querySelector("[data-original]");
  var uploadInput = document.querySelector("[data-audio-upload]");
  var recorder = null, chunks = [], stream = null, started = 0, timer = null, analyser = null, raf = null, speech = null, speechText = "";

  var setStatus = function (msg) { statusEl.textContent = msg; };
  var lang = function () { return (root.querySelector("[name=rec_lang]:checked") || {}).value || "en"; };
  var fmt = function (s) { return Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0"); };

  var canRecord = !!(navigator.mediaDevices && window.MediaRecorder);
  if (!canRecord) {
    mic.disabled = true;
    setStatus("Recording isn't supported in this browser — upload a voice note or type below.");
  }

  var draw = function () {
    if (!analyser) return;
    var data = new Uint8Array(analyser.frequencyBinCount);
    analyser.getByteFrequencyData(data);
    var step = Math.floor(data.length / bars.length) || 1;
    bars.forEach(function (b, i) { b.style.height = Math.max(12, Math.min(100, data[i * step] / 2.2)) + "%"; });
    raf = requestAnimationFrame(draw);
  };

  var start = function () {
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (s) {
      stream = s; chunks = []; speechText = "";
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = function (e) { if (e.data.size) chunks.push(e.data); };
      recorder.onstop = upload;
      recorder.start();
      try {
        var ctx = new (window.AudioContext || window.webkitAudioContext)();
        analyser = ctx.createAnalyser(); analyser.fftSize = 128;
        ctx.createMediaStreamSource(stream).connect(analyser);
        draw();
      } catch (e) { /* visualiser is optional */ }
      var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (SR && lang() === "en") {
        speech = new SR(); speech.continuous = true; speech.lang = "en-ZW";
        speech.onresult = function (e) { for (var i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) speechText += e.results[i][0].transcript + " "; };
        try { speech.start(); } catch (e) { speech = null; }
      }
      started = Date.now();
      timer = setInterval(function () {
        var secs = (Date.now() - started) / 1000;
        timeEl.textContent = fmt(secs);
        if (secs >= 180) stop();
      }, 250);
      mic.classList.add("is-recording"); mic.setAttribute("aria-label", "Stop recording");
      mic.innerHTML = '<i class="bi bi-stop-fill"></i>';
      wave.classList.add("is-live");
      setStatus("Listening… tap again when you're done");
    }).catch(function () {
      setStatus("Microphone access was blocked. Allow it in your browser settings, or type below.");
    });
  };

  var stop = function () {
    if (recorder && recorder.state !== "inactive") recorder.stop();
    if (speech) { try { speech.stop(); } catch (e) {} }
    if (stream) stream.getTracks().forEach(function (t) { t.stop(); });
    clearInterval(timer); cancelAnimationFrame(raf); analyser = null;
    bars.forEach(function (b) { b.style.height = ""; });
    mic.classList.remove("is-recording"); mic.setAttribute("aria-label", "Start recording");
    mic.innerHTML = '<i class="bi bi-mic-fill"></i>';
    wave.classList.remove("is-live");
  };

  var upload = function () {
    var blob = new Blob(chunks, { type: (recorder && recorder.mimeType) || "audio/webm" });
    send(blob, "voice-note.webm");
  };

  var send = function (blob, name) {
    var body = new FormData();
    body.append("audio", blob, name);
    body.append("language", lang());
    setStatus("Writing down what you said…");
    mic.disabled = true;
    fetch(root.dataset.endpoint, { method: "POST", body: body, headers: { "X-CSRFToken": csrf }, credentials: "same-origin" })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || d.detail || "Upload failed"); return d; }); })
      .then(function (d) {
        if (d.voice_token && tokenEl) tokenEl.value = d.voice_token;
        if (d.voice_url && audioEl) { audioEl.src = d.voice_url; player.hidden = false; }
        if (originalEl) {
          var showOriginal = d.original && d.original !== d.transcript;
          originalEl.hidden = !showOriginal;
          if (showOriginal) originalEl.textContent = "“" + d.original + "”";
        }
        var text = (d && d.transcript) || speechText.trim();
        if (text) {
          textarea.value = (textarea.value ? textarea.value.trim() + " " : "") + text;
          setStatus(d && d.transcript ? "Done — check the text below." : "Transcribed in your browser — check the text below.");
        } else {
          setStatus(d.error ? "Your voice note is saved, but it couldn't be written down automatically (" + d.error + "). Please type what you said below." : "We couldn't make out the recording. Try again closer to the phone, or type below.");
        }
      })
      .catch(function (err) {
        if (err && err.message && err.message !== "Failed to fetch") { setStatus(err.message); return; }
        if (speechText.trim()) { textarea.value = speechText.trim(); setStatus("Transcribed in your browser — check the text below."); }
        else setStatus("No connection to the transcription service. Type your description below.");
      })
      .finally(function () { mic.disabled = !canRecord; textarea.focus(); });
  };

  if (uploadInput) {
    uploadInput.addEventListener("change", function () {
      var f = uploadInput.files && uploadInput.files[0];
      if (f) send(f, f.name);
      uploadInput.value = "";
    });
  }

  mic.addEventListener("click", function () {
    if (recorder && recorder.state === "recording") stop(); else start();
  });
})();
