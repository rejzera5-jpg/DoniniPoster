// Donini Poster 6.0 — основа окна: связь с программой, меню, Ctrl+K, окна, разделы.
// Новый раздел = один файл в pages/ с App.page({...}) и строка <script> в index.html. Пример: v6/КАК_ДОБАВИТЬ_РАЗДЕЛ.md
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const enc = encodeURIComponent;
const ic = (n) => `<svg class="i"><use href="#i-${n}"/></svg>`;
function store(k, v){ try{ if(v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); }catch(e){ return null; } }
function toast(t, err){ const d = document.createElement("div"); d.className = "toast" + (err ? " err" : ""); d.textContent = t; document.body.appendChild(d); setTimeout(() => d.remove(), err ? 6000 : 3200); }
async function api(path, opts = {}){
  const r = await fetch(path, {headers: {"Content-Type": "application/json"}, ...opts, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined});
  if(!r.ok){ let m = r.statusText; try{ m = (await r.json()).detail || m; }catch(e){} throw new Error(m); }
  return r.json();
}
const post = (p, b = {}) => api(p, {method: "POST", body: b});
// выполнить и показать ошибку всплывающим сообщением
async function act(fn, okMsg){ try{ const r = await fn(); if(okMsg) toast(typeof okMsg === "function" ? okMsg(r) : okMsg); return r; }catch(e){ toast(e.message || String(e), true); return null; } }

// ---------- окна ----------
function modal(html, cls = ""){
  const ov = document.createElement("div"); ov.className = "ov";
  ov.innerHTML = `<div class="modal ${cls}">${html}</div>`;
  ov.addEventListener("mousedown", e => { if(e.target === ov) ov.remove(); });
  ov.addEventListener("click", e => { if(e.target.closest("[data-x]")) ov.remove(); });
  document.body.appendChild(ov); return ov;
}
// вопрос «точно?» — true, если нажали главную кнопку
function confirmBox(title, text, okLabel = "Да", danger = false){
  return new Promise(res => {
    const ov = modal(`<h2>${esc(title)}</h2><div class="muted">${esc(text)}</div>
      <div class="acts"><button class="btn" data-x>Отмена</button><button class="btn ${danger ? "danger" : "go"}" id="cOk">${esc(okLabel)}</button></div>`);
    $("#cOk", ov).onclick = () => { ov.remove(); res(true); };
    ov.addEventListener("click", e => { if(e.target.closest("[data-x]")) res(false); });
    ov.addEventListener("mousedown", e => { if(e.target === ov) res(false); });
    $("#cOk", ov).focus();
  });
}

// выбор из нескольких кнопок: [[значение, надпись, класс]] → значение ("" — отмена)
function choose(title, text, buttons){
  return new Promise(res => {
    const ov = modal(`<h2>${esc(title)}</h2><div class="muted">${esc(text)}</div>
      <div class="acts">${buttons.map(([v, t, c]) => `<button class="btn ${c || ""}" data-v="${v}">${esc(t)}</button>`).join("")}</div>`);
    ov.addEventListener("click", e => { const b = e.target.closest("[data-v]"); if(b){ ov.remove(); res(b.dataset.v); } });
    ov.addEventListener("mousedown", e => { if(e.target === ov) res(""); });
  });
}

// спросить одно значение (цена, размер…) — строка или null, если отменили
function ask(title, label, value = ""){
  return new Promise(res => {
    const ov = modal(`<h2>${esc(title)}</h2><label class="field">${esc(label)}<input id="askV" value="${esc(value)}"></label>
      <div class="acts"><button class="btn" data-x>Отмена</button><button class="btn go" id="askOk">OK</button></div>`);
    const i = $("#askV", ov); i.focus(); i.select();
    const ok = () => { const v = i.value; ov.remove(); res(v); };
    $("#askOk", ov).onclick = ok; i.onkeydown = e => { if(e.key === "Enter") ok(); if(e.key === "Escape"){ ov.remove(); res(null); } };
    ov.addEventListener("click", e => { if(e.target.closest("[data-x]")) res(null); });
    ov.addEventListener("mousedown", e => { if(e.target === ov) res(null); });
  });
}
// команда расширению в браузере (через программу)
async function ext(msg, timeout = 15000){ try{ const r = await post("/api/bridge/cmd", {msg, timeout: Math.round(timeout / 1000)}); return r.ok ? r.result : null; }catch(e){ return null; } }
const fmtDate = (s) => s ? String(s).slice(0, 16).replace("T", " ") : "";
const tplLabel = (id) => { const t = App.META.types.find(x => x.id === id); return t ? t.label : (id || "—"); };
const tplOpts = (cur) => App.META.types.map(t => `<option value="${esc(t.id)}" ${t.id === cur ? "selected" : ""}>${esc(t.label)}${t.custom ? " (свой)" : ""}</option>`).join("");
const folderOf = (q) => /^[a-zA-Z]:[\\/]/.test(q.folder) ? q.folder : (App.Q.queue_root + "\\" + q.folder);

// просмотр фото крупно. items: [{path, off, main}], onChange(item, "main"|"off"|"on") → {items, index}
function lightbox(items, start, onChange){
  let i = start;
  const el = document.createElement("div"); el.className = "lb";
  const draw = () => {
    const it = items[i];
    el.innerHTML = `<div class="top"><b>Фото ${i + 1} из ${items.length}</b>
      <span class="chip ${it.off ? "err" : "ok"}">${it.off ? "не используется" : it.main ? "главное" : "в объявлении"}</span><span class="spacer"></span>
      ${onChange ? (it.off ? `<button class="btn sm go" data-lb="on">Вернуть в объявление</button>`
        : `${it.main ? "" : `<button class="btn sm" data-lb="main">Сделать главным</button>`}<button class="btn sm danger" data-lb="off">Не использовать</button>`) : ""}
      <button class="btn sm" data-lb="close">Закрыть (Esc)</button></div>
      <div class="stage"><button class="nav2" style="left:16px" data-lb="prev">‹</button>
        <img src="/api/photo?path=${enc(it.path)}" onerror="this.src='/api/thumb?path=${enc(it.path)}&big=1'">
        <button class="nav2" style="right:16px" data-lb="next">›</button></div>
      <div class="strip">${items.map((x, k) => `<img src="/api/thumb?path=${enc(x.path)}" class="${k === i ? "on" : ""} ${x.off ? "off" : ""}" data-k="${k}">`).join("")}</div>`;
  };
  const go2 = (a) => {
    if(a === "close"){ el.remove(); removeEventListener("keydown", key, true); return; }
    if(a === "prev") i = (i - 1 + items.length) % items.length;
    if(a === "next") i = (i + 1) % items.length;
    if(["main", "off", "on"].includes(a) && onChange){ const r = onChange(items[i], a); if(r){ items = r.items; i = Math.min(r.index ?? i, items.length - 1); } }
    draw();
  };
  const key = (e) => { if(e.key === "Escape"){ e.stopPropagation(); e.preventDefault(); go2("close"); }
    else if(e.key === "ArrowLeft") go2("prev"); else if(e.key === "ArrowRight") go2("next");
    else if(e.key === "Delete" && onChange) go2(items[i].off ? "on" : "off"); };
  el.addEventListener("click", e => { const b = e.target.closest("[data-lb]"); if(b) return go2(b.dataset.lb);
    const t = e.target.closest("[data-k]"); if(t){ i = +t.dataset.k; draw(); } else if(e.target.classList.contains("stage")) go2("close"); });
  addEventListener("keydown", key, true);
  draw(); document.body.appendChild(el);
}

// ---------- программа ----------
const RUNL = {run: "работает", pause: "на паузе", stop: "остановлена"};
const App = {
  Q: null, META: {types: [], langs: []}, pages: {}, actions: [], cur: {id: "home", param: null},
  page(def){ this.pages[def.id] = def; },
  action(def){ this.actions.push(def); },
  q(id){ return (this.Q && this.Q.queues.find(q => q.id === id)) || null; },
  site(id){ return (this.Q && this.Q.sites.find(s => s.id === id)) || null; },
  siteName(id){ return (this.site(id) || {}).name || id; },
  boards(){ return this.Q ? this.Q.queues.filter(q => q.id !== "site" && q.group !== "insta") : []; },
};

async function refresh(){
  try{ App.Q = await api("/api/queues"); }catch(e){ $("#extState").innerHTML = `<span class="bad">●</span> Программа не отвечает`; return; }
  renderNav();
  const p = App.pages[App.cur.id], t = p && p.tabs ? p.tabs.find(x => x.id === App.cur.tab) : null, rf = t ? t.refresh : p && p.refresh;
  if(rf && !document.querySelector(".ov:not(.hidden)")) rf($("#main"), App.cur.param);
}

// ---------- запуск очередей (общий для всех разделов) ----------
async function runQueue(id, state){
  const q = App.q(id); if(!q || q.run === state) return;
  let together = true;
  if(state === "run" && q.id !== "site"){
    const others = App.boards().filter(o => o.id !== q.id && o.run === "run");
    if(others.length){
      const names = others.map(o => o.name).join(", ");
      const c = await choose(`Сейчас выставляется «${names}»`, `Переключиться на «${q.name}»? Текущий товар доделается, «${names}» встанет на паузу. Или запустить вместе: каждый сайт будет выставлять свои товары сам, все сайты одновременно.`,
        [["", "Отмена"], ["together", "Запустить вместе"], ["switch", `Переключиться на «${q.name}»`, "go"]]);
      if(!c) return;
      together = c === "together";
    }
  }
  if(state === "stop" && q.working && !(await confirmBox(`Остановить «${q.name}» сразу?`, "Открытые вкладки закроются, невыставленное останется в очереди.", "Остановить", true))) return;
  const r = await act(() => post(`/api/queue/${q.id}/run`, {state, together}));
  if(r) toast(`«${q.name}»: ${RUNL[state]}` + (r.paused_others && r.paused_others.length ? `, на паузу: ${r.paused_others.join(", ")}` : ""));
  refresh();
}
async function blurQueue(id){
  const q = App.q(id); if(!q) return;
  if(!(await confirmBox(`Замылить бренд в «${q.name}»?`, `На фото всех товаров, которые ждут (${q.waiting}), размоются надписи с брендом: коробки, пакеты, бирки. Оригиналы сохраняются, их можно вернуть в разделе «Тексты и бренды → Замыливание».`, "Замылить"))) return;
  const r = await act(() => post("/api/blur/add", {line: id}));
  if(r) toast(`На замыливание: ${r.count} товаров`);
}

// ---------- меню ----------
function recentQueues(){ try{ return JSON.parse(store("v6recentQ")) || []; }catch(e){ return []; } }
function rememberQueue(id){ if(id) store("v6recentQ", JSON.stringify([id, ...recentQueues().filter(x => x !== id)].slice(0, 5))); }
function renderNav(){
  const Q = App.Q; if(!Q) return;
  const pages = Object.values(App.pages).filter(p => p.icon).sort((a, b) => (a.order || 0) - (b.order || 0));
  const item = (p) => { const b = p.badge ? p.badge(Q) : null;
    return `<button class="nav ${App.cur.id === p.id ? "on" : ""}" data-go="${p.id}">${ic(p.icon)}${esc(p.title)}${b && b.n ? `<span class="n ${b.err ? "err" : ""}">${b.n}</span>` : ""}</button>`; };
  const qs = Q.queues.filter(q => q.group !== "insta");
  const qItem = (q) => `<button class="nav ${App.cur.id === "queue" && App.cur.param === q.id ? "on" : ""}" data-go="queue" data-p="${q.id}" title="${RUNL[q.run]} · ждут ${q.waiting} · всего ${q.all}${q.errors ? ` · ошибок ${q.errors}` : ""}"><i class="dot ${q.run}"></i>${esc(q.name)}<span class="n">${q.errors ? `<i class="edot" title="ошибок: ${q.errors}"></i>` : ""}${q.waiting}${q.all > q.waiting ? `<small style="opacity:.55"> / ${q.all}</small>` : ""}</span></button>`;
  const main = pages.filter(p => p.group !== "bottom"), bottom = pages.filter(p => p.group === "bottom");
  // в меню — только то, что сейчас важно: работают, на паузе с товарами, с ошибками, открытая сейчас (не больше 6);
  // все очереди — в окошке с поиском по кнопке «Все очереди»
  // + очереди, которые вы недавно открывали (не пропадают, когда ушли в другой раздел); порядок постоянный, без прыжков
  const cur = App.cur.id === "queue" ? App.cur.param : null, recent = recentQueues();
  const score = q => (q.id === cur ? 8 : 0) + (recent.includes(q.id) ? 4 : 0) + (q.run === "run" ? 2 : 0) + (q.errors || (q.run === "pause" && q.waiting) ? 1 : 0);
  const keep = new Set(qs.filter(score).sort((a, b) => score(b) - score(a)).slice(0, 8).map(q => q.id));
  const hot = qs.filter(q => keep.has(q.id));
  const sub = `<div class="subq">${hot.map(qItem).join("")}
    <button class="nav" id="allQ" title="Все очереди с поиском">${ic("search")}Все очереди<span class="n">${qs.length}</span></button></div>`;
  $("#nav").innerHTML = main.map(p => item(p) + (p.id === "queues" ? sub : "")).join("") +
    `<div class="side-gap"></div>` + bottom.map(item).join("");
  $("#ver").textContent = "версия " + String(Q.version || "").split("-")[0];
  $("#extState").innerHTML = Q.ext_online ? `<span class="ok">●</span> Расширение на связи` : `<span class="bad">●</span> Расширение не отвечает`;
  $("#tgState").innerHTML = Q.telegram_ok ? `<span class="ok">●</span> Telegram подключён` : `○ Telegram не подключён`;
  $("#counter").textContent = Q.counter ? "#" + Q.counter : "—";
}

// ---------- выбор очереди: окошко с поиском ----------
function queuePicker(){
  const qs = App.Q.queues.filter(q => q.group !== "insta");
  const ov = modal(`<input class="search" id="qpF" placeholder="Название очереди" style="width:100%" autocomplete="off">
    <div class="qpick" id="qpL"></div>
    <div class="acts"><button class="btn sm ghost" data-x>Закрыть</button><button class="btn sm" id="qpNew">${ic("plus")}Новая очередь</button></div>`);
  ov.querySelector(".modal").style.width = "min(460px,92vw)";
  let i = 0, hits = qs;
  const draw = () => { const v = $("#qpF", ov).value.toLowerCase().trim();
    hits = qs.filter(q => q.name.toLowerCase().includes(v)); i = Math.min(i, Math.max(0, hits.length - 1));
    $("#qpL", ov).innerHTML = hits.map((q, k) => `<button class="${k === i ? "on" : ""}" data-k="${k}"><i class="dot ${q.run}"></i>${esc(q.name)}<span>${q.errors ? `<b style="color:var(--err)">${q.errors} ош.</b> · ` : ""}${q.waiting} ждут</span></button>`).join("") || `<div class="muted small" style="padding:10px">Нет такой очереди</div>`; };
  const open = (q) => { if(!q) return; ov.remove(); go("queue", q.id); };
  $("#qpF", ov).oninput = () => { i = 0; draw(); };
  $("#qpF", ov).onkeydown = e => { if(e.key === "ArrowDown"){ i = Math.min(i + 1, hits.length - 1); draw(); e.preventDefault(); }
    if(e.key === "ArrowUp"){ i = Math.max(i - 1, 0); draw(); e.preventDefault(); } if(e.key === "Enter") open(hits[i]); if(e.key === "Escape") ov.remove(); };
  $("#qpL", ov).onclick = e => { const b = e.target.closest("[data-k]"); if(b) open(hits[+b.dataset.k]); };
  $("#qpNew", ov).onclick = () => { ov.remove(); newQueueForm(); };
  draw(); $("#qpF", ov).focus();
}

// ---------- переходы ----------
function go(id, param = null, tab = null){
  const p = App.pages[id] || App.pages.home;
  App.cur = {id: p.id, param};
  store("v6page", JSON.stringify(App.cur));
  if(p.id === "queue") rememberQueue(param);
  const main = $("#main"), box = $("#legacyBox");
  const tabs = p.tabs ? p.tabs : (p.legacy ? [{id: "x", legacy: typeof p.legacy === "function" ? p.legacy(param) : p.legacy}] : null);
  // вкладка может быть новой (render) или пока из окна 5.0 (legacy / src)
  const t = tabs ? (tabs.find(x => x.id === tab) || tabs.find(x => x.id === store("v6tab:" + p.id)) || tabs[0]) : null;
  App.cur.tab = t ? t.id : null;
  const bar = $("#legacyTabs");
  if(tabs) store("v6tab:" + p.id, t.id);
  bar.innerHTML = tabs && tabs.length > 1 ? tabs.map(x => `<button class="${x === t ? "on" : ""}" data-tab="${x.id}">${esc(x.title)}</button>`).join("") : "";
  bar.classList.toggle("hidden", !tabs || tabs.length < 2);
  bar.onclick = e => { const b = e.target.closest("[data-tab]"); if(b) go(id, param, b.dataset.tab); };
  const r = t ? t.render : p.render;
  if(r){
    box.classList.add("hidden"); main.classList.remove("hidden");
    main.innerHTML = ""; main.scrollTop = 0; main.onclick = main.onchange = main.oninput = null;
    r(main, param);
  } else {
    main.classList.add("hidden"); box.classList.remove("hidden");
    Legacy.show(t);
  }
  renderNav();
}
document.addEventListener("click", e => {
  const g = e.target.closest("[data-go]");
  if(g && !e.defaultPrevented){ e.preventDefault(); closePal(); go(g.dataset.go, g.dataset.p || null, g.dataset.t || null); }
});

// ---------- разделы, которые пока показываются из окна 5.0 (все кнопки работают как раньше) ----------
const Legacy = {
  frames: {},
  frame(src){
    if(this.frames[src]) return this.frames[src];
    const f = document.createElement("iframe"); f.className = "legacy"; f.src = src;
    f.addEventListener("load", () => {
      if(src.startsWith("/manager")) return;  // Manager — своя страница: прятать в нём нечего (иначе пропадали его колонки и «Поделиться»)
      try{ const d = f.contentDocument, s = d.createElement("style");
        s.textContent = "aside{display:none!important} body{grid-template-columns:1fr!important}"; d.head.appendChild(s);
        const l = d.createElement("link"); l.rel = "stylesheet"; l.href = "/v6/core/legacy-theme.css"; d.head.appendChild(l);
        d.documentElement.dataset.theme = document.documentElement.dataset.theme; }catch(e){}
    });
    $("#legacyBox").appendChild(f); this.frames[src] = f; return f;
  },
  async ready(f){
    // окно 5.0 готово, когда загрузило очереди и нарисовало меню (Q там объявлен через let и снаружи не виден)
    for(let i = 0; i < 150; i++){ try{ const w = f.contentWindow, v = w.document.getElementById("ver");
      if(typeof w.go === "function" && v && v.textContent !== "…") return w; }catch(e){} await new Promise(r => setTimeout(r, 100)); }
    return null;
  },
  async show(t){
    const src = t.src || "/v5";
    if(t.legacy && !this.frames[src]) store("page", t.legacy);  // окно 5.0 сразу откроется на нужном разделе
    Object.entries(this.frames).forEach(([k, f]) => f.classList.toggle("hidden", k !== src));
    const f = this.frame(src); f.classList.remove("hidden");
    if(t.legacy){ const w = await this.ready(f); if(w){ w.go(t.legacy); if(t.set && w.showSet) w.showSet(t.set); } }
  },
  async call(fn){ const w = await this.ready(this.frame("/v5")); if(w) return fn(w); },
};

// ---------- Ctrl+K: поиск действий, очередей и товаров ----------
let palHits = [], palI = 0, palT = 0;
function openPal(){ $("#ov").classList.remove("hidden"); $("#palQ").value = ""; palI = 0; drawPal([]); $("#palQ").focus(); }
function closePal(){ $("#ov").classList.add("hidden"); }
function palItems(v){
  const acts = App.actions.map(a => ({kind: "Действия", title: a.title, hint: a.section, words: (a.title + " " + (a.hint || "") + " " + a.section).toLowerCase(), a}));
  const qs = (App.Q ? App.Q.queues : []).map(q => ({kind: "Очереди", title: q.name, hint: `${RUNL[q.run]}, ждут ${q.waiting}`, words: ("очередь " + q.name).toLowerCase(), a: {go: ["queue", q.id]}}));
  const all = [...acts, ...qs];
  return v ? all.filter(x => v.split(/\s+/).every(w => x.words.includes(w))) : acts.slice(0, 14);
}
function drawPal(prods){
  const v = $("#palQ").value.toLowerCase().trim();
  palHits = [...palItems(v), ...prods.map(p => ({kind: "Товары", title: `#${p.code} ${p.name || ""}`, hint: p.line, a: {product: p}}))];
  palI = Math.min(palI, Math.max(0, palHits.length - 1));
  let last = "";
  $("#palL").innerHTML = palHits.map((h, k) => (h.kind !== last ? `<div class="cap">${(last = h.kind)}</div>` : "") +
    `<li class="${k === palI ? "on" : ""}" data-k="${k}">${esc(h.title)}<small>${esc(h.hint || "")}</small></li>`).join("") ||
    `<div class="cap">Ничего не нашлось. Попробуйте другое слово или код товара.</div>`;
}
function runHit(h){
  if(!h) return; closePal(); const a = h.a;
  if(a.product){ const q = (App.Q.queues.find(x => x.name === a.product.line) || {}).id;
    if(q) go("queue", q); else go("log");
    return Legacy.call(w => w.searchModal && w.searchModal(String(a.product.code || a.product.name))); }
  if(a.go) return go(...a.go);
  if(a.run) return a.run();
}
document.addEventListener("input", e => {
  if(e.target.id !== "palQ") return;
  palI = 0; drawPal([]);
  const v = e.target.value.trim(); clearTimeout(palT);
  if(v.length >= 3) palT = setTimeout(async () => { try{ const r = await api("/api/search?q=" + enc(v)); if($("#palQ").value.trim() === v) drawPal(r.items.slice(0, 6)); }catch(e){} }, 250);
});
document.addEventListener("keydown", e => {
  if((e.ctrlKey || e.metaKey) && (e.code === "KeyK" || e.key.toLowerCase() === "k")){ e.preventDefault(); openPal(); return; }
  if($("#ov").classList.contains("hidden")) return;
  if(e.key === "Escape") closePal();
  if(e.key === "ArrowDown"){ palI = Math.min(palI + 1, palHits.length - 1); e.preventDefault(); drawPalKeep(); }
  if(e.key === "ArrowUp"){ palI = Math.max(palI - 1, 0); e.preventDefault(); drawPalKeep(); }
  if(e.key === "Enter"){ e.preventDefault(); runHit(palHits[palI]); }
});
function drawPalKeep(){ $$("#palL li").forEach(li => li.classList.toggle("on", +li.dataset.k === palI)); const on = $("#palL li.on"); if(on) on.scrollIntoView({block: "nearest"}); }
document.addEventListener("click", e => {
  if(e.target.id === "ov") return closePal();
  const li = e.target.closest("#palL li"); if(li) return runHit(palHits[+li.dataset.k]);
  if(e.target.closest("#cmdBtn")) return openPal();
  if(e.target.closest("#allQ")) return queuePicker();
  if(e.target.closest("#themeBtn")){ const d = document.documentElement; d.dataset.theme = d.dataset.theme === "dark" ? "light" : "dark"; store("v6theme", d.dataset.theme);
    Object.values(Legacy.frames).forEach(f => { try{ f.contentDocument.documentElement.dataset.theme = d.dataset.theme; }catch(e){} }); }
});

// ---------- плашка «Доступна новая версия» / «Программу обновили» — над всеми разделами ----------
let UPD = null, PEND = null, WEB0 = null, RUN0 = null;
async function updCheck(){
  try{ UPD = await api("/api/update/status"); }catch(e){}
  try{ PEND = await api("/api/app/pending"); if(WEB0 === null){ WEB0 = PEND.web; RUN0 = PEND.running; } }catch(e){}
  const el = $("#topBanner"); if(!el) return;
  let h = "";
  // окно открыто давно, а программу уже обновили (файлы окна или сама программа поменялись) — предложить обновить окно
  if(PEND && (PEND.restart || (WEB0 && PEND.web !== WEB0) || (RUN0 && PEND.running !== RUN0)))
    h = `<b>Программу обновили.</b><span>${PEND.restart ? "Нажмите, чтобы применить: перезапуск около 10 секунд, очереди продолжат сами." : "Обновите окно, чтобы увидеть новое."}</span>
      <span class="spacer"></span><button class="btn sm go" data-upd="apply">${PEND.restart ? "Применить сейчас" : "Обновить окно"}</button>`;
  else if(UPD && UPD.available)
    h = `<b>Доступна новая версия ${esc(UPD.latest)}</b><span>у вас ${esc(UPD.current)}${UPD.notes ? " · " + esc(UPD.notes.split("\n")[0].slice(0, 140)) : ""}</span>
      <span class="spacer"></span><button class="btn sm go" data-upd="install">Обновить</button>`;
  if(el.__h !== h){ el.innerHTML = h; el.__h = h; }
  el.classList.toggle("hidden", !h);
}
async function waitRestart(old){
  const t0 = Date.now();
  while(Date.now() - t0 < 120000){
    await new Promise(r => setTimeout(r, 1500));
    try{ const r = await fetch("/api/version", {cache: "no-store"}); if(r.ok){ const v = (await r.json()).version; if(v && v !== old){ location.reload(); return; } } }catch(e){}
  }
  toast("Программа не ответила за 2 минуты — запустите её ярлыком «Donini Poster»", true);
}
$("#topBanner").addEventListener("click", async e => {
  const b = e.target.closest("[data-upd]"); if(!b) return;
  const old = (await api("/api/version").catch(() => ({}))).version;
  if(b.dataset.upd === "apply"){
    if(!PEND.restart) return location.reload();
    b.disabled = true; b.textContent = "Перезапускаю…";
    if(await act(() => post("/api/app/restart"))) waitRestart(old); return;
  }
  if(!(await confirmBox(`Обновить до версии ${UPD.latest}?`, "Настройки, сценарии и очереди сохранятся. Программа перезапустится сама, около 20 секунд.", "Обновить"))) return;
  b.disabled = true; b.textContent = "Скачиваю обновление…";
  const r = await act(() => post("/api/update/install"));
  if(!r || r.ok === false){ if(r) toast(r.error, true); b.disabled = false; b.textContent = "Обновить"; return; }
  waitRestart(old);
});
setInterval(updCheck, 60000);

// ---------- запуск окна ----------
(function theme(){ const t = store("v6theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"); document.documentElement.dataset.theme = t; })();
async function boot(){
  try{ App.META = await api("/api/meta"); }catch(e){ App.META = {types: [], langs: []}; }
  await refresh();
  let start = {id: "home"}; try{ start = JSON.parse(store("v6page")) || start; }catch(e){}
  if(start.id === "queue" && !App.q(start.param)) start = {id: "home"};
  go(start.id, start.param);
  setInterval(refresh, 3000);
  updCheck();
}
