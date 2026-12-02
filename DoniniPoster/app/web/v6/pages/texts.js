// «Тексты и бренды» 6.0: шаблоны текста (слева список, справа текст по странам — правится прямо тут),
// замыливание бренда на фото, Donini Manager (старое окно, вкладкой). Правки шаблона пишутся туда же, где правки Manager.
const TX = {sel: store("v6tplSel") || "", d: null, lang: 0, reset: {}, dirty: false};
const BL = {data: null, sig: "", n: 0};

// ---------- шаблоны ----------
function tplList(){
  const qs = App.Q.queues.filter(q => q.group !== "insta");
  return App.META.types.map(t => ({...t, qs: qs.filter(q => q.template === t.id)}))
    .sort((a, b) => (b.qs.length > 0) - (a.qs.length > 0));
}
function drawTexts(el){
  const list = tplList();
  if(!list.some(t => t.id === TX.sel)) TX.sel = (list[0] || {}).id || "";
  const item = t => `<button class="sl ${t.id === TX.sel ? "on" : ""} ${t.qs.length ? "" : "off"}" data-tpl="${esc(t.id)}">
    <span><b>${esc(t.label)}</b><small>${t.qs.length ? esc(t.qs.map(q => q.name).join(", ")) : "ни одна очередь не использует"}</small></span></button>`;
  el.innerHTML = `<div class="row"><h1>Шаблоны текста</h1><span class="spacer"></span>
      <button class="btn" id="txImp">Импорт кода шаблонов</button><button class="btn" id="txMgr">Открыть в Donini Manager</button></div>
    <div class="small muted" style="margin-top:6px;max-width:900px">Из шаблона берутся название и описание объявлений для каждой страны. Выберите шаблон слева, поправьте текст и сохраните: он поменяется у всех очередей с этим шаблоном.</div>
    <div class="smd"><div class="panel slist">${list.map(item).join("")}</div><div id="txBox"><div class="empty">Загружаю…</div></div></div>`;
  el.onclick = async e => {
    const t = e.target.closest("[data-tpl]");
    if(t){ if(TX.dirty && !(await confirmBox("Текст не сохранён", "Перейти к другому шаблону без сохранения?", "Перейти"))) return;
      TX.sel = t.dataset.tpl; store("v6tplSel", TX.sel); TX.lang = 0; return drawTexts(el); }
    if(e.target.closest("#txImp")) return tplImport(el);
    if(e.target.closest("#txMgr")){ store("plt_productType", TX.sel); return go("texts", null, "manager"); }
    const li = e.target.closest("[data-li]");
    if(li){ TX.lang = +li.dataset.li; $$("[data-li]", el).forEach(b => b.classList.toggle("on", b === li)); $$("[data-lang]", el).forEach((p, i) => p.classList.toggle("hidden", i !== TX.lang)); return; }
    const r = e.target.closest("[data-reset]");
    if(r){ TX.reset[r.dataset.reset] = true; TX.dirty = true; r.closest("[data-lang]").querySelectorAll("input,textarea").forEach(i => i.disabled = true); r.textContent = "вернётся после сохранения"; r.disabled = true; return; }
    if(e.target.closest("#txSave")) return tplSave(el);
    if(e.target.closest("#txUndo")){ TX.dirty = false; return tplLoad(); }
  };
  el.oninput = e => { if(e.target.closest("[data-lang]")){ TX.dirty = true; $("#txSaveBar").classList.remove("hidden"); } };
  el.onchange = async e => {
    const s = e.target.closest("#txAddQ"); if(!s || !s.value) return;
    const q = App.q(s.value);
    if(await confirmBox(`Поставить шаблон очереди «${q.name}»?`, "Новые объявления этой очереди будут с текстом из этого шаблона. Товары со своим текстом (✏️) не поменяются.", "Поставить")){
      if(await act(() => post(`/api/queue/${q.id}/edit`, {template: TX.sel}), "Шаблон поставлен")){ await refresh(); return drawTexts(el); } }
    s.value = "";
  };
  tplLoad();
}
async function tplLoad(){
  const sel = TX.sel; if(!sel) return;
  let d; try{ d = await api(`/api/template/${enc(sel)}/text`); }catch(e){ if($("#txBox")) $("#txBox").innerHTML = `<div class="empty">${esc(e.message)}</div>`; return; }
  if(sel !== TX.sel || !$("#txBox")) return;
  TX.d = d; TX.reset = {}; TX.dirty = false; if(TX.lang >= d.langs.length) TX.lang = 0;
  const t = tplList().find(x => x.id === sel) || {qs: []};
  const free = App.boards().filter(q => q.template !== sel);
  $("#txBox").innerHTML = `<div class="panel pad">
      <div class="row"><h2 style="margin:0">${esc(d.label)}</h2><span class="spacer"></span>
        <select id="txAddQ" class="btn sm"><option value="">Поставить этот шаблон очереди…</option>${free.map(q => `<option value="${esc(q.id)}">${esc(q.name)}</option>`).join("")}</select></div>
      <div class="small muted" style="margin-top:4px">${t.qs.length ? `Берут текст: <b>${esc(t.qs.map(q => q.name).join(", "))}</b>${t.qs.length > 1 ? ". Правка поменяет текст у всех этих очередей" : ""}.` : "Ни одна очередь сейчас не берёт текст из этого шаблона."}
        Код товара добавится в конец названия сам, бренд встанет после названия.${d.size ? ` Размер у каждого товара свой (здесь для примера: ${esc(d.size)}).` : ""}</div>
      <div class="ltabs">${d.langs.map((x, i) => `<button data-li="${i}" class="${i === TX.lang ? "on" : ""} ${x.sites.length ? "" : "dim"}" title="${x.sites.length ? esc(x.sites.join(", ")) : "нет сайтов этой страны у очередей шаблона"}">${esc(x.country)}${x.edited ? " ✎" : ""}</button>`).join("")}</div>
      <div class="txl">${d.langs.map((x, i) => `<div class="${i === TX.lang ? "" : "hidden"}" data-lang="${x.lang}">
        <div class="row"><span class="small muted">${x.sites.length ? "Сайты: " + esc(x.sites.join(", ")) : "Сайтов этой страны у очередей шаблона нет"}</span>${x.edited ? `<span class="tag warn">поправлен</span>` : ""}<span class="spacer"></span>
          ${x.edited ? `<button class="btn sm" data-reset="${x.lang}" title="Убрать правку: текст как в исходном шаблоне">Вернуть исходный</button>` : ""}</div>
        <label class="field">Название (без кода)<input data-k="title" value="${esc(x.title)}"></label>
        <label class="field">Описание<textarea data-k="body" rows="14">${esc(x.body)}</textarea></label></div>`).join("")}</div>
      <div class="row" id="txSaveBar" style="margin-top:6px">
        <label class="small" style="display:flex;gap:6px;flex:1"><input type="checkbox" id="txApply" ${t.qs.length ? "checked" : "disabled"}>
          применить ко всем товарам этих очередей${d.own ? ` (у ${d.own} товаров свой текст или свой шаблон: они тоже возьмут этот)` : ""}</label>
        <button class="btn" id="txUndo">Отменить правки</button><button class="btn go" id="txSave">Сохранить текст</button></div></div>`;
}
async function tplSave(el){
  const langs = {};
  $$("[data-lang]", el).forEach(c => { const l = c.dataset.lang; langs[l] = TX.reset[l] ? {reset: true} : {title: $('[data-k="title"]', c).value, body: $('[data-k="body"]', c).value}; });
  const apply = $("#txApply").checked;
  const r = await act(() => post(`/api/template/${enc(TX.sel)}/text`, {langs, apply}));
  if(!r) return;
  toast((r.changed ? "Текст сохранён" : "Текст не менялся") + (apply && r.applied ? `. Ещё ${r.applied} товаров переведены на шаблон` : ""));
  TX.dirty = false; tplLoad();
}
function tplImport(el){
  const ov = modal(`<h2>Импорт шаблонов из Donini Manager</h2>
    <div class="small muted">В Donini нажмите «Скопировать мои шаблоны текста» и вставьте код сюда. В тексте можно писать <b>{size}</b>.</div>
    <label class="field">Код<textarea id="tplCode" rows="5" style="height:auto;padding:8px 10px" placeholder="PLT-ШАБЛОНЫ-1:..."></textarea></label>
    <div class="acts"><button class="btn" data-x>Отмена</button><button class="btn go" id="tplGo">Импортировать</button></div>`);
  $("#tplGo", ov).onclick = async () => { const r = await act(() => post("/api/templates/import", {code: $("#tplCode", ov).value}));
    if(r){ App.META = await api("/api/meta"); ov.remove(); toast(`Импортировано шаблонов: ${r.count}`); drawTexts(el); } };
}

// ---------- замыливание бренда ----------
function drawBlur(el){
  const qs = App.Q.queues;
  el.innerHTML = `<div class="row"><h1>Замыливание бренда</h1><span class="spacer"></span><span id="blStat" class="small"></span><button class="btn" id="blPause">${ic("pause")}Пауза</button></div>
    <div class="small muted" style="margin:6px 0 12px;max-width:900px">Программа находит на фото надписи с брендом (коробки, пакеты, пыльники, бирки) и размывает только их, товар остаётся чётким.
      Оригиналы сохраняются, любое фото можно вернуть. Пока товар ждёт замыливания, он не выставляется. Значки без букв не замыливаются.</div>
    <div class="ed">
      <div class="panel pad"><div class="stp"><b>1</b>Замылить сейчас</div>
        <label class="field">Коды товаров (через пробел, запятую или с новой строки)<textarea id="blCodes" rows="3" style="height:auto;padding:8px 10px" placeholder="89783 89784 89785"></textarea></label>
        <label class="field">или вся очередь (товары, которые ещё не выставлены)<select id="blLine"><option value="">не выбрано</option>${qs.map(q => `<option value="${esc(q.id)}">${esc(q.name)} (ждут ${q.waiting})</option>`).join("")}</select></label>
        <div class="row"><button class="btn go" id="blAdd">Замылить</button><span class="small muted">Ещё способ: в очереди отметьте товары и нажмите «Замылить бренд».</span></div></div>
      <div class="panel pad"><div class="stp"><b>2</b>Само, для новых товаров</div>
        <div class="field">Замыливать все новые товары этих очередей</div>
        <div class="checks">${qs.map(q => `<label><input type="checkbox" data-blauto="${esc(q.id)}" ${q.blur_brand ? "checked" : ""}>${esc(q.name)}</label>`).join("")}</div>
        <div class="row" style="align-items:flex-end;margin-top:8px">
          <label class="field" style="flex:1;margin-bottom:0">Готовые после замыливания класть в очередь<select id="blTo"><option value="">оставлять в своей очереди</option>${qs.map(q => `<option value="${esc(q.id)}">${esc(q.name)}</option>`).join("")}</select></label>
          <button class="btn" id="blMoveNow" title="Переложить в эту очередь товары, которые уже замылены">Переложить уже готовые</button></div></div>
    </div>
    <div class="panel pad" style="margin-top:12px"><div class="row"><b>Товары</b><span class="spacer"></span><button class="btn sm" id="blClear">Убрать готовые из списка</button></div>
      <div id="blList" style="margin-top:8px"><div class="empty">Загружаю…</div></div></div>`;
  BL.sig = "";
  el.onclick = async e => {
    const id = e.target.closest("button,[data-blview]") ? (e.target.closest("[id]") || {}).id : "";
    if(id === "blAdd"){
      const codes = $("#blCodes").value.split(/[\s,;]+/).filter(Boolean), line = $("#blLine").value;
      if(!codes.length && !line) return toast("Впишите коды или выберите очередь", true);
      const r = await act(() => post("/api/blur/add", {codes, line}));
      if(r){ toast(`На замыливание: ${r.count}`); $("#blCodes").value = ""; $("#blLine").value = ""; BL.sig = ""; blLoad(); } return;
    }
    if(id === "blPause"){ await act(() => post("/api/blur/pause", {on: !(BL.data && BL.data.paused)})); BL.sig = ""; return blLoad(); }
    if(id === "blClear"){ const r = await act(() => post("/api/blur/forget", {all_done: true})); if(r){ toast(`Убрано из списка: ${r.count}`); BL.sig = ""; blLoad(); } return; }
    if(id === "blMoveNow"){ const to = $("#blTo").value; if(!to) return toast("Сначала выберите очередь", true);
      if(!(await confirmBox("Переложить готовые?", "Все уже замыленные товары перейдут в эту очередь и начнут выставляться на её сайты.", "Переложить"))) return;
      const r = await act(() => post("/api/blur/to_line", {line: to, now: true})); if(r){ toast(`Переложено: ${r.moved}`); BL.sig = ""; blLoad(); } return; }
    const v = e.target.closest("[data-blview]"); if(v) return blView(v.dataset.blview);
    const rs = e.target.closest("[data-blrest]");
    if(rs){ if(!(await confirmBox("Вернуть оригиналы?", "Все фото этого товара станут как были, без замыливания.", "Вернуть"))) return;
      const r = await act(() => post("/api/blur/restore", {id: rs.dataset.blrest})); if(r){ toast(`Возвращено фото: ${r.count}`); BL.sig = ""; blLoad(); } return; }
    const ag = e.target.closest("[data-blagain]"); if(ag){ if(await act(() => post("/api/blur/add", {ids: [ag.dataset.blagain]}))){ BL.sig = ""; blLoad(); } return; }
    const fg = e.target.closest("[data-blforget]"); if(fg){ await act(() => post("/api/blur/forget", {ids: [fg.dataset.blforget]})); BL.sig = ""; blLoad(); }
  };
  el.onchange = async e => {
    if(e.target.id === "blTo"){ const r = await act(() => post("/api/blur/to_line", {line: e.target.value}));
      if(r) toast(e.target.value ? "Готовые после замыливания пойдут в эту очередь" : "Готовые остаются в своей очереди"); return; }
    const c = e.target.closest("[data-blauto]");
    if(c){ await act(() => post(`/api/queue/${c.dataset.blauto}/edit`, {blur_brand: c.checked}), c.checked ? "Новые товары очереди будут замыливаться сами" : "Автозамыливание выключено"); refresh(); }
  };
  blLoad();
}
async function blLoad(){
  let r; try{ r = await api("/api/blur/list"); }catch(e){ return; }
  BL.data = r; BL.n = r.left || 0;
  if(!$("#blList")) return;
  if($("#blTo") && document.activeElement !== $("#blTo")) $("#blTo").value = r.to_line || "";
  const p = $("#blPause"); p.innerHTML = r.paused ? `${ic("play")}Продолжить` : `${ic("pause")}Пауза`; p.classList.toggle("go", !!r.paused);
  const done = r.rows.filter(x => x.status === "done").length, err = r.rows.filter(x => x.status === "error").length;
  $("#blStat").innerHTML = (r.paused ? `<span style="color:var(--brass)">на паузе</span> · ` : "") + `ждут: <b>${r.left}</b> · готово: ${done}` + (err ? ` · <span style="color:var(--err)">ошибок: ${err}</span>` : "");
  const sig = JSON.stringify(r.rows.map(x => [x.id, x.status, x.blurred, x.files.length])) + r.paused;
  if(sig === BL.sig) return; BL.sig = sig;
  if(!r.rows.length){ $("#blList").innerHTML = `<div class="empty">Пока пусто. Впишите коды или выберите очередь сверху.</div>`; return; }
  const st = x => x.status === "work" ? `<span class="tag ok">замыливаю…</span>` : x.status === "wait" ? `<span class="tag">ждёт</span>` :
    x.status === "error" ? `<span class="rk no" title="${esc(x.error)}">ошибка</span>` :
    x.blurred ? `<span class="tag ok">замылено фото: ${x.blurred} из ${x.total}</span>` : `<span class="tag">бренд не найден (${x.total} фото)</span>`;
  $("#blList").innerHTML = `<table class="pt"><tr><th style="width:56px"></th><th>Код</th><th>Товар</th><th>Очередь</th><th>Что с ним</th><th></th></tr>` +
    r.rows.map(x => `<tr><td>${x.thumb ? `<img class="th" ${x.blurred ? `data-blview="${x.id}"` : ""} src="/api/thumb?path=${enc(x.thumb)}&v=${enc(x.at)}${x.blurred}">` : ""}</td>
      <td class="code">${esc(x.code)}</td><td>${esc(x.name)}${x.archived ? ` <span class="small muted">(выставлен)</span>` : ""}</td><td class="small">${esc(x.line)}</td><td>${st(x)}</td>
      <td class="ra">${x.blurred ? `<button class="btn sm" data-blview="${x.id}">Было / стало</button><button class="btn sm" data-blrest="${x.id}" title="Вернуть все оригиналы">Вернуть</button>` : ""}
        ${["done", "error"].includes(x.status) ? `<button class="btn sm" data-blagain="${x.id}" title="Проверить фото ещё раз">Ещё раз</button><button class="btn sm ghost" data-blforget="${x.id}" title="Убрать из списка (фото останутся как есть)">✕</button>` : ""}</td></tr>`).join("") + `</table>`;
}
function blView(id){
  const x = BL.data.rows.find(r => r.id === id); if(!x) return;
  const t = Date.now(), src = p => `/api/photo?path=${enc(p)}&v=${t}`;
  const ov = modal(`<h2>${esc(x.code)}: ${esc(x.name)}</h2>
    <div class="small muted">Слева оригинал, справа то, что пойдёт в объявление. Нажмите на фото, чтобы открыть крупно.</div>
    <div style="max-height:68vh;overflow:auto;margin-top:10px">${x.files.map((f, i) => `<div class="row" style="align-items:flex-start;margin-bottom:10px">
      <img data-big="${i}" data-side="orig" src="${src(f.orig)}" style="width:280px;max-height:280px;object-fit:contain;background:#eee;border-radius:6px;cursor:zoom-in">
      <img data-big="${i}" data-side="new" src="${src(f.path)}" style="width:280px;max-height:280px;object-fit:contain;background:#eee;border-radius:6px;cursor:zoom-in">
      <div class="small" style="max-width:170px"><b>${esc(f.name)}</b><br>надпись: ${esc(f.text)}<br><br><button class="btn sm" data-r1="${esc(f.name)}">Вернуть оригинал</button></div></div>`).join("")}</div>
    <div class="acts"><button class="btn" data-x>Закрыть</button></div>`, "wide");
  ov.addEventListener("click", async e => {
    const im = e.target.closest("[data-big]"); if(im) return blBig(x, +im.dataset.big, im.dataset.side, t);
    const b = e.target.closest("[data-r1]"); if(!b) return;
    if(await act(() => post("/api/blur/restore", {id, name: b.dataset.r1}), "Оригинал возвращён")){ b.closest(".row").style.opacity = .4; b.disabled = true; BL.sig = ""; }
  });
}
// крупно: ← → другое фото, пробел — было/стало, Esc — закрыть
function blBig(x, i, side, t){
  const el = document.createElement("div"); el.className = "lb"; el.style.zIndex = 60;
  const draw = () => { const f = x.files[i];
    el.innerHTML = `<div class="top"><b>Фото ${i + 1} из ${x.files.length}</b>
        <button class="btn sm ${side === "orig" ? "go" : ""}" data-s="orig">Было</button><button class="btn sm ${side === "new" ? "go" : ""}" data-s="new">Стало</button>
        <span class="spacer"></span><span class="small" style="opacity:.7">← → другое фото · пробел: было/стало</span><button class="btn sm" data-a="close">Закрыть (Esc)</button></div>
      <div class="stage"><button class="nav2" style="left:16px" data-a="prev">‹</button><img src="/api/photo?path=${enc(side === "orig" ? f.orig : f.path)}&v=${t}"><button class="nav2" style="right:16px" data-a="next">›</button></div>`; };
  const close = () => { el.remove(); removeEventListener("keydown", key, true); };
  const step = d => { i = (i + d + x.files.length) % x.files.length; draw(); };
  const key = e => { if(e.key === "Escape"){ e.stopPropagation(); close(); } else if(e.key === "ArrowLeft") step(-1); else if(e.key === "ArrowRight") step(1);
    else if(e.key === " "){ e.preventDefault(); side = side === "orig" ? "new" : "orig"; draw(); } };
  el.addEventListener("click", e => { const s = e.target.closest("[data-s]"); if(s){ side = s.dataset.s; return draw(); }
    const a = e.target.closest("[data-a]"); if(!a) return; a.dataset.a === "close" ? close() : step(a.dataset.a === "prev" ? -1 : 1); });
  addEventListener("keydown", key, true); draw(); document.body.appendChild(el);
}
setInterval(() => { if(App.cur.id === "texts" && App.cur.tab === "blur") blLoad(); else api("/api/blur/list").then(r => { BL.n = r.left || 0; }).catch(() => {}); }, 5000);

App.page({id: "texts", title: "Тексты и бренды", icon: "text", order: 5, badge: () => BL.n ? {n: BL.n} : null,
  tabs: [{id: "tpl", title: "Шаблоны текста", render(el){ drawTexts(el); }},
         {id: "blur", title: "Замыливание бренда", render(el){ drawBlur(el); }},
         {id: "manager", title: "Donini Manager", src: "/manager"}]});
