const $ = (id) => document.getElementById(id);
const state = { file: null, mode: "verbatim", lang: "bn", voice: null, voices: {}, modes: [], info: null, busy: false };
const LANG_NAMES = { bn: "Bangla", en: "English" };
let sampleAudio = null;
const EMPTY_LIBRARY = `<p class="empty">Nothing here yet. Finished audiobooks are kept here, even after you close the page.</p>`;

/* theme: auto follows the system; light or dark is saved in this browser */
function setTheme(choice) {
  if (choice === "auto") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = choice;
  try { choice === "auto" ? localStorage.removeItem("theme") : localStorage.setItem("theme", choice); } catch (_) { /* storage blocked */ }
  for (const b of $("theme").children) b.setAttribute("aria-checked", b.dataset.v === choice);
}
for (const b of $("theme").children) b.addEventListener("click", () => setTheme(b.dataset.v));
setTheme(document.documentElement.dataset.theme || "auto");

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = response.statusText;
    try { detail = (await response.json()).detail || detail; } catch (_) { /* not json */ }
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
}

function setStatus(text, isError = false) {
  $("status").textContent = text;
  $("status").className = "status" + (isError ? " err" : "");
}

function refreshButton(keepStatus = false) {
  const needsText = state.mode === "custom" && !$("instructions").value.trim();
  $("go").disabled = state.busy || !state.file || !state.voice || needsText;
  if (!state.busy && !keepStatus) {
    if (!state.file) setStatus("Pick a file to start");
    else if (needsText) setStatus("Tell it what to make");
    else setStatus("Ready when you are · Ctrl + Enter");
  }
}

/* step 1: file */
function formatSize(bytes) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1048576).toFixed(1)} MB`;
}

function chooseFile(file) {
  if (!file) return;
  const ext = "." + file.name.split(".").pop().toLowerCase();
  if (state.info && !state.info.formats.includes(ext)) {
    setStatus(`${ext} files are not supported. Use TXT, Markdown or PDF.`, true);
    return;
  }
  if (state.info && file.size > state.info.max_upload_mb * 1048576) {
    setStatus(`That file is over ${state.info.max_upload_mb} MB.`, true);
    return;
  }
  state.file = file;
  $("fileName").textContent = file.name;
  $("fileMeta").textContent = `${formatSize(file.size)} · click to choose a different file`;
  $("dropEmpty").hidden = true;
  $("dropFull").hidden = false;
  $("drop").classList.add("has");
  if (!$("title").value) $("title").placeholder = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ");
  refreshButton();
}

$("file").addEventListener("change", (e) => chooseFile(e.target.files[0]));
for (const type of ["dragenter", "dragover"]) {
  $("drop").addEventListener(type, (e) => { e.preventDefault(); $("drop").classList.add("over"); });
}
for (const type of ["dragleave", "drop"]) {
  $("drop").addEventListener(type, (e) => { e.preventDefault(); $("drop").classList.remove("over"); });
}
$("drop").addEventListener("drop", (e) => chooseFile(e.dataTransfer.files[0]));

/* step 2: mode */
function renderModes() {
  $("modes").innerHTML = "";
  for (const mode of state.modes) {
    const row = document.createElement("label");
    row.className = "mode";
    row.innerHTML = `<input type="radio" name="mode"><b></b><span></span>`;
    row.querySelector("input").value = mode.key;
    row.querySelector("input").checked = mode.key === state.mode;
    row.querySelector("b").textContent = mode.label;
    row.querySelector("span").textContent = mode.description;
    row.querySelector("input").addEventListener("change", () => {
      state.mode = mode.key;
      $("customBox").hidden = mode.key !== "custom";
      if (mode.key === "custom") $("instructions").focus();
      refreshButton();
    });
    $("modes").appendChild(row);
  }
}
$("instructions").addEventListener("input", refreshButton);

/* aside: language, voice, speed */
async function loadVoices() {
  if (!state.voices[state.lang]) state.voices[state.lang] = await api(`/api/voices?language=${state.lang}`);
  const list = state.voices[state.lang];
  if (!list.some((v) => v.id === state.voice)) state.voice = list[0]?.id || null;
  $("voices").innerHTML = "";
  for (const voice of list) {
    const row = document.createElement("label");
    row.className = "voice";
    row.innerHTML = `<input type="radio" name="voice"><span class="name"></span><button class="link" type="button">Listen</button><small></small>`;
    const input = row.querySelector("input");
    input.value = voice.id;
    input.checked = voice.id === state.voice;
    input.addEventListener("change", () => { state.voice = voice.id; refreshButton(); });
    row.querySelector(".name").textContent = voice.label;
    row.querySelector("small").textContent = voice.description;
    row.querySelector("button").addEventListener("click", (e) => { e.preventDefault(); playSample(voice, e.target); });
    $("voices").appendChild(row);
  }
  refreshButton();
}

async function playSample(voice, button) {
  if (sampleAudio) sampleAudio.pause();
  button.textContent = "Loading";
  try {
    const response = await fetch(`/api/voices/sample?voice=${encodeURIComponent(voice.id)}&speed=${$("speed").value}`);
    if (!response.ok) throw new Error("Could not play the sample");
    sampleAudio = new Audio(URL.createObjectURL(await response.blob()));
    sampleAudio.onended = () => { button.textContent = "Listen"; };
    button.textContent = "Playing";
    await sampleAudio.play();
  } catch (error) {
    button.textContent = "Listen";
    setStatus(error.message, true);
  }
}

for (const button of $("lang").children) {
  button.addEventListener("click", () => {
    state.lang = button.dataset.v;
    for (const b of $("lang").children) {
      b.classList.toggle("on", b === button);
      b.setAttribute("aria-checked", b === button);
    }
    loadVoices();
  });
}
const showSpeed = () => { $("speedVal").textContent = (+$("speed").value).toFixed(2) + "×"; };
$("speed").addEventListener("input", showSpeed);
showSpeed();

/* step 3: build and follow progress */
const STAGES = ["writing", "recording", "saving"];

function showProgress(job) {
  $("progress").hidden = false;
  const current = STAGES.indexOf(job.stage);
  for (const li of $("progress").querySelectorAll("li")) {
    const index = STAGES.indexOf(li.dataset.stage);
    li.className = job.stage === "done" || index < current ? "past" : index === current ? "now" : "";
  }
  $("recCount").textContent = job.total ? `${Math.min(job.done + (job.stage === "recording" ? 1 : 0), job.total)} of ${job.total}` : "";
  const share = job.stage === "done" ? 1 : job.stage === "saving" ? 0.95
    : job.stage === "recording" ? 0.15 + 0.8 * (job.done / Math.max(1, job.total)) : 0.06;
  $("fill").style.width = $("pct").textContent = `${Math.round(share * 100)}%`;
}

/* poll a job until it finishes; resolves with the finished job or throws its error */
async function waitForJob(jobId, onProgress) {
  let job;
  do {
    await new Promise((r) => setTimeout(r, 700));
    job = await api(`/api/jobs/${jobId}`);
    if (job.status === "running") onProgress(job);
  } while (job.status === "queued" || job.status === "running");
  if (job.status === "failed") throw new Error(job.message);
  return job;
}

async function build() {
  if ($("go").disabled) return;
  state.busy = true;
  refreshButton();
  setStatus("Uploading");
  const form = new FormData();
  form.append("file", state.file);
  form.append("mode", state.mode);
  form.append("language", state.lang);
  form.append("voice", state.voice);
  form.append("speed", $("speed").value);
  form.append("instructions", state.mode === "custom" ? $("instructions").value : "");
  form.append("title", $("title").value);
  try {
    const { job_id, characters } = await api("/api/jobs", { method: "POST", body: form });
    setStatus(`Working on ${characters.toLocaleString()} characters of text`);
    showProgress({ stage: "writing", done: 0, total: 0 });
    const job = await waitForJob(job_id, showProgress);
    showProgress(job);
    setStatus("Done. Your audiobook is in the library.");
    await loadBooks(job.book_id);
    setTimeout(() => { $("progress").hidden = true; }, 2500);
  } catch (error) {
    setStatus(error.message, true);
    $("progress").hidden = true;
  } finally {
    state.busy = false;
    refreshButton(true);   // keep the success or error message on screen
  }
}
$("go").addEventListener("click", build);
document.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) build(); });

/* library */
function duration(seconds) {
  const m = Math.floor(seconds / 60), s = Math.round(seconds % 60);
  return m ? `${m} min ${s} s` : `${s} s`;
}

function voiceLabel(id) {
  for (const list of Object.values(state.voices)) {
    const found = list.find((v) => v.id === id);
    if (found) return found.label;
  }
  return id.split("/").pop();
}

/* index of the part being spoken at a given second */
function partAt(timings, seconds) {
  let index = 0;
  while (index + 1 < timings.length && timings[index + 1] <= seconds) index++;
  return index;
}

function highlight(script, index) {
  const lines = script.children;
  if (!lines[index] || lines[index].classList.contains("now")) return;
  for (const line of lines) line.classList.remove("now");
  lines[index].classList.add("now");
  if (!script.hidden) {   // keep the spoken line in view inside the transcript box, not the page
    const line = lines[index];
    if (line.offsetTop < script.scrollTop || line.offsetTop + line.offsetHeight > script.scrollTop + script.clientHeight) {
      script.scrollTo({ top: line.offsetTop - script.clientHeight / 3, behavior: "smooth" });
    }
  }
}

async function loadBooks(freshId) {
  const books = await api("/api/books");
  $("libCount").textContent = books.length ? `${books.length} audiobook${books.length > 1 ? "s" : ""}` : "";
  const box = $("books");
  box.innerHTML = "";
  if (!books.length) {
    box.innerHTML = EMPTY_LIBRARY;
    return;
  }
  const modeLabel = Object.fromEntries(state.modes.map((m) => [m.key, m.label]));
  for (const book of books) {
    const node = $("bookTpl").content.firstElementChild.cloneNode(true);
    node.dataset.id = book.id;
    if (book.id === freshId) node.classList.add("fresh");
    node.querySelector(".book-title").textContent = book.title;
    const date = new Date(book.created_at).toLocaleDateString(undefined, { day: "numeric", month: "short" });
    node.querySelector(".meta").textContent =
      `${LANG_NAMES[book.language]} · ${voiceLabel(book.voice)} · ${duration(book.duration)} · ${modeLabel[book.mode] || book.mode} · ${book.chunks.length} parts · from ${book.source_name} · ${date}`;
    node.querySelector("audio").src = `/api/books/${book.id}/audio`;
    node.querySelector(".dl").href = `/api/books/${book.id}/audio?download=true`;
    const script = node.querySelector(".script");
    const audio = node.querySelector("audio");
    const toggle = node.querySelector(".toggle");
    const showScript = (show) => {
      script.hidden = !show;
      toggle.textContent = show ? "Hide transcript" : "Transcript";
    };
    book.chunks.forEach((chunk, index) => {
      const p = document.createElement("p");
      p.textContent = chunk;
      p.title = "Play from here";
      p.addEventListener("click", () => {
        audio.currentTime = (book.timings[index] || 0) + 0.01;
        highlight(script, index);
        audio.play().catch(() => { /* the browser may block autoplay; the seek still happened */ });
      });
      script.appendChild(p);
    });
    toggle.addEventListener("click", () => showScript(script.hidden));
    audio.addEventListener("play", () => showScript(true));
    audio.addEventListener("timeupdate", () => highlight(script, partAt(book.timings, audio.currentTime)));
    node.querySelector(".rename").addEventListener("click", async () => {
      const title = prompt("New title", book.title);
      if (title === null || !title.trim()) return;
      try { await api(`/api/books/${book.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title }) }); }
      catch (error) { setStatus(error.message, true); }
      loadBooks();
    });
    setUpRevoice(node, book);
    node.querySelector(".del").addEventListener("click", async () => {
      if (!confirm(`Delete "${book.title}"? The audio file will be removed too.`)) return;
      try { await api(`/api/books/${book.id}`, { method: "DELETE" }); }
      catch (error) { setStatus(error.message, true); }
      loadBooks();
    });
    box.appendChild(node);
  }
}

/* record the same transcript again with another voice of the same language, as a new copy */
function setUpRevoice(node, book) {
  const box = node.querySelector(".revoice");
  const select = box.querySelector("select");
  const button = box.querySelector("button");
  const status = box.querySelector(".rv-status");
  for (const voice of (state.voices[book.language] || []).filter((v) => v.id !== book.voice)) {
    const option = document.createElement("option");
    option.value = voice.id;
    option.textContent = `${voice.label}: ${voice.description}`;
    select.appendChild(option);
  }
  node.querySelector(".change").addEventListener("click", () => { box.hidden = !box.hidden; });
  button.addEventListener("click", async () => {
    button.disabled = select.disabled = true;
    status.className = "rv-status";
    status.textContent = "Starting";
    try {
      const { job_id } = await api(`/api/books/${book.id}/revoice`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voice: select.value }),
      });
      const job = await waitForJob(job_id, (j) => { status.textContent = j.message; });
      await loadBooks(job.book_id);
    } catch (error) {
      status.className = "rv-status err";
      status.textContent = error.message;
      button.disabled = select.disabled = false;
    }
  });
}

/* start */
(async function start() {
  try {
    state.info = await api("/api/info");
    state.modes = state.info.modes;
    $("formats").textContent = `TXT, Markdown or PDF, up to ${state.info.max_upload_mb} MB`;
    const real = state.info.narrator === "GeminiClient" && state.info.engine === "OrusEngine";
    $("engine").textContent = real ? "Gemini + Orus TTS ready" : "Demo mode";
    $("engine").title = real ? "" : "Placeholder narration and a test tone instead of speech";
    $("engine").className = "engine " + (real ? "ok" : "warn");
    renderModes();
    await Promise.all([loadVoices(), api("/api/voices?language=en").then((v) => { state.voices.en = v; })]);
    await loadBooks();
  } catch (error) {
    setStatus("Could not reach the server: " + error.message, true);
    $("engine").textContent = "Server unreachable";
    $("engine").className = "engine warn";
    $("books").innerHTML = "";
  }
})();
