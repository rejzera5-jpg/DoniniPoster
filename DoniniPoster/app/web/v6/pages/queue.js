// Страница очереди 6.0: шапка с запуском и счётчиками, все инструменты на виду по группам, список товаров,
// карточка товара сбоку, настройки очереди отдельной вкладкой. Все кнопки — те же команды программы, что в окне 5.0.
const QP = {id: null, tab: "wait", view: "list", list: [], total: 0, sig: "", sel: new Set(), last: null, ext: null, blur: "", up: null, find: ""};
const ST_TXT = {pending: "ждёт", running: "выставляется", done: "опубликовано", error: "ошибка", skipped: "пропущен"};
const qCur = () => App.q(QP.id);
const isSiteQ = () => QP.id === "site";

App.page({id: "queue", title: "Очередь",
  render(el, id){
    if(id !== QP.id){ Object.assign(QP, {id, tab: "wait", view: "list", list: [], sig: "", sel: new Set(), find: ""}); }
    const q = qCur(); if(!q){ el.innerHTML = `<h1>Очередь не найдена</h1>`; return; }
    el.innerHTML = `<div id="qpHead"></div><div class="qtabs"><button data-view="list">Товары</button><button data-view="set">Настройки очереди</button></div><div id="qpBody"></div>`;
    el.onclick = qpClick; el.onchange = qpChange; el.oninput = e => { if(e.target.id === "qpFind"){ QP.find = e.target.value; drawList(); } };
    drawHead(); drawBody(); loadList(true); loadExt(); blurStat();
  },
  refresh(){ drawHead(); },
});
setInterval(() => { if(App.cur.id === "queue"){ loadList(); loadExt(); } }, 4000);
setInterval(() => { if(App.cur.id === "queue") blurStat(); }, 6000);

// ---------- шапка: имя, состояние, Старт/Пауза/Стоп, счётчики ----------
function drawHead(){
  const q = qCur(), box = $("#qpHead"); if(!q || !box) return;
  const waitBr = q.run === "run" && !isSiteQ() && !q.working;
  let status = "";
  if(isSiteQ()) status = q.status || "";
  else if(q.run === "run" && App.Q.auto && App.Q.auto.owner === "program"){
    const A = App.Q.auto, wu = A.waitUntil && A.waitFor === A.pid ? A.waitUntil : 0, left = Math.round((wu - Date.now()) / 1000);
    status = (left > 0 ? `следующий товар через ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}` : "идёт выставление") + `, за этот запуск: ${A.count || 0}` + (A.lineName && A.lineName.includes(",") ? `, вместе: ${A.lineName}` : "");
  }
  const hint = isSiteQ() ? "Загрузка на doninisklep.com идёт в самой программе, без браузера." + (q.also && q.also.length ? ` Сюда же идут товары из: ${q.also.join(", ")}.` : "")
    : !q.sites.length ? "У очереди не выбраны сайты: откройте «Настройки очереди» и отметьте сайты."
    : "Пауза: текущий товар доделается, новые не начнутся. Стоп: вкладки закроются сразу, товары останутся в очереди.";
  const B = QP.ext && QP.ext.batch && QP.ext.batch.line === q.id ? QP.ext.batch : null;
  const cnt = (k, n, l, cls = "") => `<button class="${QP.tab === k && QP.view === "list" ? "on" : ""} ${cls}" data-tab="${k}"><b>${n}</b><span>${l}</span></button>`;
  const h = `<div class="qh"><h1>${esc(q.name)}</h1><span class="state"><i class="dot ${q.run}"></i>${waitBr ? "запущена, ждёт браузер" : RUNL[q.run]}</span>
      ${runBtns(q).replaceAll("btn sm", "btn")}
      <button class="btn ghost" data-q="folder">${ic("folder")}Папка</button>
      <div class="counts">${cnt("wait", q.waiting, "ждут")}${cnt("err", q.errors, "ошибки", q.errors ? "e" : "")}${cnt("done", q.done_today, "сегодня выставлено")}${cnt("done", q.all, "всего в очереди")}</div></div>
    <div class="small muted qhint">${esc(status ? status + ". " : "")}${esc(hint)}</div>
    ${isSiteQ() ? "" : sitesRow(q)}
    ${B ? `<div class="banner"><b>Пачка: ${esc(B.lineName)} → ${esc(B.siteName)}</b><span>выставлено ${B.done || 0} из ${B.target}${B.skipped ? `, пропущено ${B.skipped}` : ""}, следующий товар откроется сам</span><span class="spacer"></span><button class="btn sm danger" data-q="batchStop">Остановить пачку</button></div>` : ""}`;
  if(box.__h !== h){ box.innerHTML = h; box.__h = h; }
  $$(".qtabs [data-view]").forEach(b => b.classList.toggle("on", b.dataset.view === QP.view));
}
// куда выставлять: сайты одной строкой, нажатие сразу включает или выключает сайт для этой очереди
const boardSitesFor = (q) => App.Q.sites.filter(s => s.id !== "doninisklep" && s.id !== "donini_tools" && (q.id === "insta") === s.id.startsWith("instagram"));
function sitesRow(q){
  const list = boardSitesFor(q).sort((a, b) => q.sites.includes(b.id) - q.sites.includes(a.id));
  return `<div class="qsites"><b>Куда выставлять:</b>${list.map(s => { const on = q.sites.includes(s.id) && s.enabled, noSc = !s.scenarios[q.id] && !s.scenarios.default;
      return `<span class="stw"><button class="st ${on ? "on" : ""} ${on && noSc ? "warn" : ""}" data-stog="${s.id}" title="${on ? "Выставляем сюда. Нажмите, чтобы не выставлять" : "Нажмите, чтобы выставлять сюда"}${noSc ? ". Нет сценария: товары не пойдут, пока не записать" : ""}">
        <i>${on ? "✓" : "+"}</i>${esc(s.name)}${on && !noSc ? `<small>${s.scenarios[q.id] ? "своя запись" : "общая запись"}</small>` : ""}</button>${on && noSc ? `<button class="btn sm warn" data-srec="${s.id}" title="Без сценария товары на этот сайт не пойдут">Записать сценарий</button>` : ""}</span>`; }).join("")}
    ${(n => `<span class="small muted">${n ? `${n} из ${list.length}` : `<span style="color:var(--brass)">ни одного сайта не выбрано</span>`}</span>`)(list.filter(s => q.sites.includes(s.id) && s.enabled).length)}</div>`;
}
// одно нажатие: «выставлять сюда». Если сайт был выключен в «Сайты», он включается сам.
async function toggleSite(sid){
  const q = qCur(), s = App.site(sid), name = s.name, inList = q.sites.includes(sid), on = inList && s.enabled;
  if(on){
    if(await act(() => post(`/api/queue/${q.id}/edit`, {sites: q.sites.filter(x => x !== sid)}), `${name}: больше не выставляем из «${q.name}»`)){ await refresh(); QP.sig = ""; loadList(true); }
    return;
  }
  if(!inList && !(await act(() => post(`/api/queue/${q.id}/edit`, {sites: [...q.sites, sid]})))) return;
  if(!s.enabled && !(await act(() => post(`/api/site/${sid}`, {enabled: true})))) return;
  const noSc = !s.scenarios[q.id] && !s.scenarios.default;
  toast(noSc ? `${name}: выбран, но нет сценария. Нажмите «Записать сценарий» рядом, иначе товары туда не пойдут` : `${name}: выставляем сюда (уже выставленные товары тоже пойдут, без дублей)`, noSc);
  await refresh(); QP.sig = ""; loadList(true);
}
async function loadExt(){ if(!App.Q || !App.Q.ext_online){ QP.ext = null; return; } const r = await ext({type: "status"}, 6000); QP.ext = r && r.ok !== false ? r : null; drawHead(); }
async function blurStat(){
  const q = qCur(); if(!q || isSiteQ()) return;
  try{ const r = await api("/api/blur/list"), mine = r.rows.filter(x => x.line === q.name);
    const w = mine.filter(x => ["wait", "work"].includes(x.status)).length, d = mine.filter(x => x.status === "done").length;
    QP.blur = (r.paused ? "замыливание на паузе · " : "") + (w ? `замыливается: ${w}` : "") + (w && d ? " · " : "") + (d ? `замылено: ${d}` : "");
    const el = $("#qpBlurSt"); if(el) el.textContent = QP.blur; }catch(e){}
}

// ---------- вкладка «Товары»: инструменты, загрузка, список ----------
function drawBody(){
  const box = $("#qpBody"); if(!box) return;
  if(QP.view === "set") return drawSet(box);
  const q = qCur(), site = isSiteQ(), b = (a, t, hint = "", cls = "") => `<button class="btn sm ${cls}" data-b="${a}" title="${esc(hint)}">${t}</button>`;
  const others = App.Q.queues.filter(l => (l.id === "site") === site && l.id !== q.id && l.group !== "insta");
  box.innerHTML = `<div class="tools">
      <div class="grp"><small>Товары</small><div>${b("add", ic("plus") + "Добавить папки", "Выбрать папки с товарами на компьютере")}${b("top", "Первыми", "Эти товары выставятся раньше остальных")}${b("price", "Цена")}${b("size", q.template === "phonecases" ? "Модель" : "Размер")}
        <select class="sel" data-bs="template"><option value="">Шаблон…</option><option value="__line">как у очереди</option>${tplOpts("")}</select>
        ${others.length ? `<select class="sel" data-bs="line"><option value="">В другую очередь…</option>${others.map(l => `<option value="${esc(l.id)}">${esc(l.name)}</option>`).join("")}</select>` : ""}</div></div>
      <div class="grp"><small>Фото и бренд</small><div>${b("qc", "Проверить фото", "Найти недокачанные и неподходящие фото")}${site ? "" : b("blur", "Замылить бренд", "Размыть надписи с брендом на коробках, пакетах, бирках", "blur")}${b("ai_brand", "Бренд по фото", "ИИ смотрит фото и ставит бренд (ключ: Настройки → Бренд по фото)")}${b("brand_on", "С брендом")}${b("brand_off", "Без бренда")}</div></div>
      <div class="grp"><small>Тексты</small><div>${b("tpledit", "Посмотреть и поправить текст", "Текст объявления по странам: поправить и применить ко всем товарам очереди", "go")}${b("texts_reset", "По шаблону", "Вернуть тексты товаров к шаблону очереди")}${b("mgr", "Donini Manager", "Открыть шаблон в Donini Manager")}</div></div>
      <div class="grp"><small>Сайт</small><div>${site ? b("sitephotos", "Проверить фото на сайте", "Найти и убрать битые фото и повторы на doninisklep.com") : b("batch", "Пачкой на один сайт", "Выставить много товаров подряд на один сайт") + b("sizes", "Размеры с моего сайта", "Подставить размеры тем, у кого их нет")}</div></div>
      <span class="spacer"></span>
      <div class="grp"><small>&nbsp;</small><div>${b("retry", "Повторить ошибки", "", "go")}${b("remove", "Убрать", "Убрать из очереди, папки уйдут в «_удалено»", "danger")}${b("clear", "Очистить очередь", "Убрать все невыставленные товары", "danger")}</div></div>
    </div>
    <div class="scope" id="qpScope"></div>
    ${site ? "" : `<label class="small muted autoblur"><input type="checkbox" id="qpBlurAuto" ${q.blur_brand ? "checked" : ""}> новые товары этой очереди замыливать сами <span id="qpBlurSt">${esc(QP.blur)}</span></label>`}
    <div class="drop" id="qpDrop"><b>Перетащите сюда папки с товарами</b> или нажмите, чтобы выбрать. Можно много папок сразу, ZIP тоже. Новые товары получат коды и встанут в очередь.<div id="qpUp"></div></div>
    <div class="panel"><div class="lhead"><input class="search" id="qpFind" placeholder="Найти в очереди: код, название, бренд" value="${esc(QP.find)}">
      <select class="sel" data-bs="recent"><option value="">Отметить недавние…</option><option value="30">за 30 минут</option><option value="60">за 1 час</option><option value="180">за 3 часа</option><option value="1440">за сутки</option></select>
      <span class="spacer"></span><span class="small muted" id="qpCount"></span></div><div id="qpList"></div></div>`;
  const drop = $("#qpDrop");
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = async e => { e.preventDefault(); drop.classList.remove("over"); uploadTo(QP.id, await collectDropped(e.dataTransfer)); };
  drawList(); drawUp();
}
function drawScope(){
  const el = $("#qpScope"); if(!el) return;
  const n = QP.sel.size, vis = visible().length;
  el.className = "scope" + (n ? " sel" : "");
  el.innerHTML = n ? `Выбрано товаров: <b>${n}</b>. Кнопки выше применятся только к ним. <a href="#" data-q="unsel">Снять выбор</a>`
    : `Кнопки выше применятся ко всем товарам в списке (${vis}). Отметьте товары галочками, чтобы применить только к ним. Shift+щелчок отмечает подряд.`;
}

async function loadList(force){
  if(App.cur.id !== "queue" || !QP.id || QP.view !== "list") return;
  if(!force && (document.querySelector(".ov:not(.hidden),.lb,.drawer") || (document.activeElement && document.activeElement.matches("#qpList input")))) return;
  const want = QP.id + "/" + QP.tab;
  let d; try{ d = await api(`/api/queue/${QP.id}/products?tab=${QP.tab}&limit=500`); }catch(e){ return; }
  if(want !== QP.id + "/" + QP.tab) return;
  const sig = JSON.stringify(d.products.map(p => [p.id, p.price, p.size, p.template, p.no_brand, p.own_text, p.photos, p.brand, p.sites.map(s => s.status)])) + d.total;
  if(sig === QP.sig && !force) return;
  QP.sig = sig; QP.list = d.products; QP.total = d.total;
  for(const id of [...QP.sel]) if(!QP.list.some(p => p.id === id)) QP.sel.delete(id);
  drawList();
}
const visible = () => { const f = QP.find.trim().toLowerCase(); return f ? QP.list.filter(p => `${p.code} ${p.name} ${p.brand}`.toLowerCase().includes(f)) : QP.list; };
function drawList(){
  const box = $("#qpList"); if(!box) return;
  const q = qCur(), VIS = visible(), live = QP.tab !== "done";
  drawScope();
  $("#qpCount").textContent = QP.total > QP.list.length ? `показаны ${QP.list.length} из ${QP.total}` : `${VIS.length} товаров`;
  if(!QP.list.length){ box.innerHTML = `<div class="empty">${QP.tab === "wait" ? `Здесь пусто. Перетащите папки с товарами в рамку выше или положите их в папку ${esc(folderOf(q))}: через несколько секунд они появятся здесь.` : QP.tab === "err" ? "Ошибок нет." : "Сегодня ещё ничего не выставлено."}</div>`; return; }
  if(!VIS.length){ box.innerHTML = `<div class="empty">Ничего не найдено по «${esc(QP.find)}»</div>`; return; }
  const all = VIS.every(p => QP.sel.has(p.id));
  box.innerHTML = `<table class="pt"><tr><th style="width:30px"><input type="checkbox" data-selall ${all ? "checked" : ""}></th><th style="width:56px"></th><th style="width:70px">Код</th><th>Товар</th><th style="width:130px">${q.template === "phonecases" ? "Модель" : "Размер"}</th><th style="width:84px">Цена, zł</th><th style="width:28%">Сайты</th><th style="width:150px"></th></tr>` +
    VIS.map(p => {
      const meta = [p.brand || !p.no_brand ? `<button class="tag ${p.no_brand ? "off" : ""}" data-a="brand" title="${p.no_brand ? "Без бренда на всех сайтах: нажмите, чтобы включить" : "С брендом: нажмите, чтобы убрать"}">${p.brand ? esc(p.brand) : "бренд"}${p.no_brand ? " (скрыт)" : ""}</button>` : "",
        p.template ? `<span class="tag">шаблон: ${esc(tplLabel(p.template))}</span>` : "", p.own_text ? `<span class="tag warn">свой текст</span>` : "",
        p.qc_bad ? `<span class="tag">убрано фото: ${p.qc_bad}</span>` : "", p.photos_manual ? `<span class="tag ok">фото вручную</span>` : "",
        `<span>${p.photos} фото</span>`, QP.tab === "done" && p.archived_at ? `<span>выставлен ${esc(fmtDate(p.archived_at))}</span>` : ""].filter(Boolean).join("");
      const chips = p.sites.map(s => s.status === "done" && s.url ? `<a class="chip ok" href="${esc(s.url)}" target="_blank" title="Открыть объявление">${esc(s.name)} ✓</a>`
        : `<span class="chip ${s.status === "error" ? "err" : s.status === "running" ? "wait" : s.status === "done" ? "ok" : ""}" ${s.status === "error" ? `data-err="${s.id}" style="cursor:pointer"` : ""} title="${esc(ST_TXT[s.status] || s.status)}${s.error ? ": " + esc(s.error) : ""}">${esc(s.name)}${s.status === "error" ? " !" : s.status === "skipped" ? " —" : ""}</span>`).join("") || `<span class="small" style="color:var(--brass)">нет сайтов</span>`;
      return `<tr data-pid="${p.id}" class="${QP.sel.has(p.id) ? "on" : ""}">
        <td><input type="checkbox" data-sel ${QP.sel.has(p.id) ? "checked" : ""}></td>
        <td>${p.thumb ? `<img class="th" loading="lazy" src="${p.thumb}" data-a="photos" title="Фото крупно: можно убрать лишние">` : ""}</td>
        <td class="code">${esc(p.code)}</td>
        <td><a href="#" class="pn" data-a="card" title="Открыть карточку товара">${esc(p.name)}</a><div class="meta">${meta}</div></td>
        <td>${live ? `<input class="cell" data-edit="size" value="${esc(p.size)}" placeholder="—">` : esc(p.size)}</td>
        <td>${live ? `<input class="cell ${+p.price > 0 ? "" : "noprice"}" data-edit="price" value="${esc(p.price || "")}" placeholder="цена!" title="${+p.price > 0 ? "" : "Без цены доски не дают выставить"}">` : esc(p.price || "")}</td>
        <td><span class="chips">${chips}</span></td>
        <td class="ra">${live && p.sites.some(s => s.status === "error") ? `<button class="btn sm go" data-a="retry">Повторить</button>` : ""}
          <button class="btn sm ghost" data-a="card">Карточка</button>${live ? `<button class="btn sm ghost" data-a="remove" title="Убрать из очереди">✕</button>` : ""}</td></tr>`;
    }).join("") + `</table>`;
}

// ---------- щелчки ----------
let shiftDown = false;
document.addEventListener("mousedown", e => { shiftDown = e.shiftKey; }, true);
async function qpClick(e){
  const t = e.target;
  const v = t.closest("[data-view]"); if(v){ QP.view = v.dataset.view; drawHead(); drawBody(); if(QP.view === "list") loadList(true); return; }
  const tb = t.closest("[data-tab]"); if(tb){ QP.tab = tb.dataset.tab; QP.view = "list"; QP.sel.clear(); QP.sig = ""; drawHead(); drawBody(); return loadList(true); }
  const qa = t.closest("[data-q]"); if(qa){ e.preventDefault(); return queueAct(qa.dataset.q); }
  const stg = t.closest("[data-stog]"); if(stg) return toggleSite(stg.dataset.stog);
  const srec = t.closest("[data-srec]"); if(srec) return recordModal(App.site(srec.dataset.srec), QP.id);
  const r = t.closest("[data-h]"); if(r && r.dataset.h === "run") return runQueue(QP.id, r.dataset.s);
  const bb = t.closest("[data-b]"); if(bb) return doBulk(bb.dataset.b);
  if(t.closest("#qpDrop")) return pickFolder(QP.id);
  if(t.matches("[data-selall]")){ t.checked ? visible().forEach(p => QP.sel.add(p.id)) : QP.sel.clear(); return drawList(); }
  const tr = t.closest("tr[data-pid]"); if(!tr) return;
  const pid = tr.dataset.pid, p = QP.list.find(x => x.id === pid);
  if(t.matches("[data-sel]")){
    const ids = $$("#qpList tr[data-pid]").map(r => r.dataset.pid), i = ids.indexOf(pid), j = ids.indexOf(QP.last), on = t.checked;
    if(shiftDown && j >= 0) ids.slice(Math.min(i, j), Math.max(i, j) + 1).forEach(id => on ? QP.sel.add(id) : QP.sel.delete(id)); else on ? QP.sel.add(pid) : QP.sel.delete(pid);
    QP.last = pid; return drawList();
  }
  const er = t.closest("[data-err]"); if(er) return errModal(p, er.dataset.err);
  const a = t.closest("[data-a]"); if(!a) return; e.preventDefault();
  const k = a.dataset.a;
  if(k === "card") return cardDrawer(pid);
  if(k === "photos") return quickPhotos(pid);
  if(k === "retry") await act(() => post(`/api/product/${pid}/retry`, {}), "Снова в очереди");
  if(k === "brand") await act(() => post(`/api/product/${pid}`, {no_brand: !p.no_brand}), p.no_brand ? "Товар с брендом" : "Товар без бренда на всех сайтах");
  if(k === "remove"){ if(!(await confirmBox(`Убрать товар ${p.code} из очереди?`, "Папка с фото перенесётся в «_удалено», оттуда её можно вернуть.", "Убрать", true))) return;
    await act(() => api(`/api/product/${pid}`, {method: "DELETE"}), "Убрано"); }
  QP.sig = ""; loadList(true); refresh();
}
async function qpChange(e){
  const t = e.target;
  if(t.id === "qpBlurAuto"){ await act(() => post(`/api/queue/${QP.id}/edit`, {blur_brand: t.checked}), t.checked ? "Новые товары будут замыливаться сами" : "Автозамыливание выключено"); return refresh(); }
  const s = t.closest("[data-bs]");
  if(s && s.value){ const v = s.value; s.value = "";
    if(s.dataset.bs === "recent"){ const since = Date.now() - v * 60000; QP.list.forEach(p => { if(new Date(p.added).getTime() >= since) QP.sel.add(p.id); }); return drawList(); }
    return doBulk(s.dataset.bs, s.dataset.bs === "template" && v === "__line" ? "" : v); }
  const i = t.closest("[data-edit]");
  if(i){ const pid = i.closest("tr").dataset.pid;
    if(await act(() => post(`/api/product/${pid}`, {[i.dataset.edit]: i.value}))){ toast(i.dataset.edit === "price" ? "Цена сохранена" : "Сохранено"); i.blur(); QP.sig = ""; loadList(true); } }
}

// ---------- действия над товарами: выбранными или всеми в списке ----------
async function doBulk(action, value){
  const q = qCur();
  const queueWide = {add: 1, preview: 1, tpledit: 1, mgr: 1, batch: 1, sitephotos: 1, clear: 1, texts_reset: 1, sizes: 1};
  if(queueWide[action]) return queueAct(action);
  let ids = [...QP.sel];
  if(action === "retry" && !ids.length){
    ids = QP.list.filter(p => p.sites.some(s => s.status === "error")).map(p => p.id);
    if(!ids.length) return toast("В этом списке нет товаров с ошибками");
  }
  if(!ids.length){
    ids = visible().map(p => p.id);
    if(!ids.length) return toast("В списке нет товаров", true);
    const name = {top: "Первыми", price: "Цена", size: "Размер", template: "Шаблон", line: "В другую очередь", qc: "Проверить фото", blur: "Замылить бренд", ai_brand: "Бренд по фото", brand_on: "С брендом", brand_off: "Без бренда", remove: "Убрать"}[action] || action;
    if(!(await confirmBox(`${name}: ко всем товарам в списке?`, `Товары не отмечены, поэтому действие применится ко всем ${ids.length} товарам в списке «${q.name}».`, `Да, ко всем ${ids.length}`, action === "remove"))) return;
  }
  if(action === "ai_brand"){ toast(`Смотрю фото ${ids.length} товаров…`); const r = await act(() => post("/api/queue/ai_brand", {ids})); if(r) r.ok === false ? toast(r.error, true) : toast(`Бренд найден: ${r.found}` + (r.miss ? `, не понял: ${r.miss}` : "")); }
  else if(action === "blur"){ const r = await act(() => post("/api/blur/add", {ids})); if(r) toast(`На замыливание: ${r.count}. Ход виден в «Тексты и бренды → Замыливание»`); blurStat(); }
  else if(action === "qc"){ const r = await act(() => post("/api/queue/qc_recheck", {ids})); if(r) toast(`Проверяю фото: ${r.count} товаров`); }
  else {
    if(action === "remove" && QP.sel.size && !(await confirmBox(`Убрать выбранные товары (${ids.length})?`, "Папки перенесутся в «_удалено», их можно вернуть.", "Убрать", true))) return;
    if(action === "price"){ value = await ask(`Цена для ${ids.length} товаров`, "Цена, zł"); if(!value) return; }
    if(action === "size"){ value = await ask(`${q.template === "phonecases" ? "Модель" : "Размер"} для ${ids.length} товаров`, "Например 30x20x10"); if(value === null) return; }
    const r = await act(() => post("/api/products/bulk", {ids, action, value}));
    if(r) toast(`Готово: ${r.done}`);
    if(action === "remove" || action === "line") QP.sel.clear();
  }
  QP.sig = ""; setTimeout(() => loadList(true), 600); refresh();
}

// ---------- действия очереди ----------
async function queueAct(a){
  const q = qCur();
  if(a === "folder") return post("/api/open_folder", {path: folderOf(q)});
  if(a === "unsel"){ QP.sel.clear(); return drawList(); }
  if(a === "batchStop"){ await ext({type: "batchStop"}); return loadExt(); }
  if(a === "add") return pickFolder(q.id);
  if(a === "preview") return previewModal(q.id);
  if(a === "tpledit") return tplEditModal(q.id);
  if(a === "mgr") return openManager(q.template);
  if(a === "batch") return batchModal(q);
  if(a === "sitephotos") return sitePhotoModal();
  if(a === "texts_reset"){ if(!(await confirmBox("Все тексты по шаблону?", `У товаров «${q.name}», где текст поправлен вручную, вернётся текст шаблона.`, "Вернуть шаблон"))) return;
    const r = await act(() => post("/api/queue/texts_reset", {only: isSiteQ() ? "site" : "boards", line: q.id})); if(r) toast(r.reset ? `Тексты по шаблону: ${r.reset} товаров` : "Все товары и так берут текст из шаблона"); }
  if(a === "sizes"){ toast("Беру размеры с сайта…"); const r = await act(() => post("/api/queue/sizes_from_site", {ids: QP.list.filter(p => !p.size).map(p => p.id)}));
    if(r) toast(r.candidates ? `Размер подставлен: ${r.done}${r.missing ? `, не найден: ${r.missing}` : ""}` : "Нет товаров без размера, скачанных с моего сайта"); }
  if(a === "clear"){
    if(!q.total) return toast("Очередь и так пуста");
    if(!(await confirmBox(`Очистить «${q.name}»?`, `Все невыставленные товары (${q.total}) уберутся из очереди, их папки перенесутся в «_удалено» внутри папки очереди. Выставленные товары не затрагиваются.`, `Очистить: ${q.total} товаров`, true))) return;
    const r = await act(() => post("/api/queue/clear", {only: isSiteQ() ? "site" : "boards", line: q.id}));
    if(r) toast(`Убрано: ${r.removed}` + (r.failed ? `, не получилось: ${r.failed}` : ""));
  }
  QP.sig = ""; loadList(true); refresh();
}
function openManager(tpl){ if(tpl) store("plt_productType", tpl); go("texts", null, "manager"); }

function errModal(p, sid){
  const s = p.sites.find(x => x.id === sid) || {};
  const ov = modal(`<h2>${esc(p.code)}: ошибка на ${esc(s.name)}</h2>
    <div class="banner err">${esc(s.error || "без описания")}</div>
    ${s.shot ? `<img src="${s.shot}" style="max-width:100%;border-radius:10px;border:1px solid var(--line);margin-top:10px">` : ""}
    <div class="small muted" style="margin-top:10px">Если сайт поменял форму, перезапишите сценарий: Сайты → Сайты и сценарии → «Записать». Если выставили сами, нажмите «Выставлено вручную».</div>
    <div class="acts"><button class="btn" data-m="card">Карточка</button><span class="spacer"></span><button class="btn" data-m="skip">Пропустить этот сайт</button><button class="btn" data-m="mark_done">Выставлено вручную</button><button class="btn go" data-m="retry">Повторить</button></div>`);
  ov.addEventListener("click", async e => {
    const m = e.target.closest("[data-m]"); if(!m) return;
    if(m.dataset.m === "card"){ ov.remove(); return cardDrawer(p.id); }
    await act(() => post(`/api/product/${p.id}/${m.dataset.m}`, {site: sid}), {retry: "Снова в очереди на этот сайт", mark_done: "Отмечено как выставленное", skip: "Сайт пропущен"}[m.dataset.m]);
    ov.remove(); QP.sig = ""; loadList(true); refresh();
  });
}

// ---------- карточка товара (сбоку) ----------
async function cardDrawer(pid){
  let d; try{ d = await api(`/api/product/${pid}/card`); }catch(e){ return toast(e.message, true); }
  let sel = [...d.photos], off = [...d.others];
  const ST = {done: "выставлен", error: "ошибка", pending: "ждёт", running: "выставляется", skipped: "пропущен"};
  $$(".drawer").forEach(x => x.remove());
  const box = document.createElement("div"); box.className = "drawer"; document.body.appendChild(box);
  const close = () => { box.remove(); removeEventListener("keydown", esc_); };
  const esc_ = e => { if(e.key === "Escape" && !document.querySelector(".lb,.ov:not(.hidden)")) close(); };
  addEventListener("keydown", esc_);
  const ph = (list, isOff) => list.map((x, i) => `<div class="ph ${!isOff && i === 0 ? "main" : ""}" draggable="${!isOff}" data-i="${i}" data-off="${isOff ? 1 : 0}">
      <img loading="lazy" src="/api/thumb?path=${enc(x)}">
      ${isOff && d.qc_bad && d.qc_bad[x] ? `<span class="why">${esc(d.qc_bad[x])}</span>` : ""}
      ${isOff ? `<span class="n" data-on="${i}">+ вернуть</span>` : `<span class="n">${i === 0 ? "главное" : i + 1}</span>
      <div class="bt"><button data-ph="left" title="Левее">◀</button><button data-ph="main" title="Главным">★</button><button data-ph="right" title="Правее">▶</button><button data-ph="off" title="Не использовать">✕</button></div>`}</div>`).join("");
  const isCase = () => (d.lines.find(l => l.id === (($("#cdLine", box) || {}).value || d.line)) || {}).template === "phonecases" || d.template === "phonecases";
  const keep = () => $("#cdBrand", box) ? {b: $("#cdBrand", box).value, s: $("#cdSize", box).value, p: $("#cdPrice", box).value, l: $("#cdLine", box).value, t: $("#cdTpl", box).value, wb: $("#cdWithBrand", box).checked} : null;
  const draw = () => {
    const k = keep();
    box.innerHTML = `<div class="dh"><h2><span class="code">${esc(d.code)}</span> ${esc(d.name)}</h2><span class="spacer"></span><button class="btn sm ghost" data-m="close">Закрыть</button></div>
      <div class="db">
        <b class="small">Фото в объявлении: ${sel.length}</b> <span class="small muted">первое главное; перетаскивайте мышкой, нажмите, чтобы открыть крупно</span>
        <div class="phgrid">${ph(sel, false) || `<span style="color:var(--brass)">Нет фото, верните ниже</span>`}</div>
        ${off.length ? `<b class="small muted">Не используются:</b><div class="phgrid off">${ph(off, true)}</div>` : ""}
        <div class="g2">
          <label class="field">Очередь<select id="cdLine">${d.lines.map(l => `<option value="${esc(l.id)}" ${l.id === d.line ? "selected" : ""}>${esc(l.name)}</option>`).join("")}</select></label>
          <label class="field">Шаблон текста<select id="cdTpl"><option value="">как у очереди</option>${d.types.map(t => `<option value="${esc(t.id)}" ${t.id === d.template_own ? "selected" : ""}>${esc(t.label)}</option>`).join("")}</select></label>
          <label class="field">Бренд ${d.brand_manual ? "" : "(найден сам)"}<input id="cdBrand" value="${esc(d.brand)}"></label>
          <label class="field">${isCase() ? "Модель телефона" : "Размер"}<input id="cdSize" value="${esc(d.size)}"></label>
          <label class="field">Цена, zł<input id="cdPrice" value="${esc(d.price ?? "")}"></label>
          <label class="field checkline"><span><input type="checkbox" id="cdWithBrand" ${d.no_brand ? "" : "checked"}> выгружать с брендом</span></label>
        </div>
        <div class="field">Сайты этого товара (снимите галочку, чтобы пропустить сайт)<div class="chips">${d.sites.map(x => x.status === "done"
          ? `<a class="chip ok" ${x.url ? `href="${esc(x.url)}" target="_blank"` : ""}>${esc(x.name)} ✓</a>`
          : `<label class="chip ${x.status === "error" ? "err" : ""}" title="${esc(x.error || "")}"><input type="checkbox" data-site="${esc(x.id)}" ${x.status !== "skipped" ? "checked" : ""}> ${esc(x.name)}: ${ST[x.status] || x.status}</label>`).join("") || `<span class="muted small">нет</span>`}</div></div>
        <div class="row"><button class="btn sm" data-m="texts">Тексты по странам</button>${d.folder_exists ? `<button class="btn sm" data-m="folder">${ic("folder")}Папка</button>` : ""}${d.locked ? `<button class="btn sm" data-m="reset">Фото как в папке</button>` : ""}</div>
      </div>
      <div class="df"><button class="btn" data-m="close">Отмена</button><button class="btn go" data-m="save">Сохранить</button></div>`;
    if(k){ $("#cdBrand", box).value = k.b; $("#cdSize", box).value = k.s; $("#cdPrice", box).value = k.p; $("#cdLine", box).value = k.l; $("#cdTpl", box).value = k.t; $("#cdWithBrand", box).checked = k.wb; }
  };
  draw();
  const build = () => [...sel.map((x, k) => ({path: x, off: false, main: k === 0})), ...off.map(x => ({path: x, off: true}))];
  box.addEventListener("click", async e => {
    const on = e.target.closest("[data-on]"); if(on){ sel.push(off.splice(+on.dataset.on, 1)[0]); return draw(); }
    const img = e.target.closest(".ph img");
    if(img){ const el = img.closest(".ph"), isOff = el.dataset.off === "1";
      return lightbox(build(), (isOff ? sel.length : 0) + +el.dataset.i, (it, a) => {
        if(a === "main") sel.unshift(sel.splice(sel.indexOf(it.path), 1)[0]);
        if(a === "off") off.push(sel.splice(sel.indexOf(it.path), 1)[0]);
        if(a === "on") sel.push(off.splice(off.indexOf(it.path), 1)[0]);
        draw(); const items = build(); return {items, index: items.findIndex(x => x.path === it.path)}; }); }
    const b = e.target.closest("[data-ph]");
    if(b){ const i = +b.closest(".ph").dataset.i;
      if(b.dataset.ph === "left" && i > 0) [sel[i - 1], sel[i]] = [sel[i], sel[i - 1]];
      if(b.dataset.ph === "right" && i < sel.length - 1) [sel[i + 1], sel[i]] = [sel[i], sel[i + 1]];
      if(b.dataset.ph === "main") sel.unshift(sel.splice(i, 1)[0]);
      if(b.dataset.ph === "off") off.push(sel.splice(i, 1)[0]);
      return draw(); }
    const m = e.target.closest("[data-m]"); if(!m) return;
    if(m.dataset.m === "close") return close();
    if(m.dataset.m === "folder") return post("/api/open_folder", {path: d.folder});
    if(m.dataset.m === "texts"){ close(); return textsModal(pid); }
    if(m.dataset.m === "reset"){ await act(() => post(`/api/product/${pid}`, {photos_reset: true}), "Фото как в папке"); close(); QP.sig = ""; return loadList(true); }
    if(m.dataset.m === "save"){
      if(!sel.length) return toast("Оставьте хотя бы одно фото", true);
      const skip = {}; $$("[data-site]", box).forEach(c => skip[c.dataset.site] = c.checked);
      const body = {template: $("#cdTpl", box).value, no_brand: !$("#cdWithBrand", box).checked, brand: $("#cdBrand", box).value, size: $("#cdSize", box).value,
        price: $("#cdPrice", box).value, line: $("#cdLine", box).value, skip_sites: skip};
      if(sel.join("|") !== d.photos.join("|") || off.length !== d.others.length) body.photos = sel;
      if(await act(() => post(`/api/product/${pid}`, body), "Карточка сохранена")){ close(); QP.sig = ""; loadList(true); refresh(); }
    }
  });
  box.addEventListener("change", e => { if(e.target.id === "cdLine") draw(); });
  let dragI = null;
  box.addEventListener("dragstart", e => { const p = e.target.closest('.ph[data-off="0"]'); if(p) dragI = +p.dataset.i; });
  box.addEventListener("dragover", e => { if(dragI !== null && e.target.closest('.ph[data-off="0"]')) e.preventDefault(); });
  box.addEventListener("drop", e => { const p = e.target.closest('.ph[data-off="0"]'); if(p && dragI !== null){ e.preventDefault(); e.stopPropagation(); sel.splice(+p.dataset.i, 0, sel.splice(dragI, 1)[0]); dragI = null; draw(); } });
}
async function quickPhotos(pid){
  let d; try{ d = await api(`/api/product/${pid}/card`); }catch(e){ return; }
  let sel = [...d.photos], off = [...d.others];
  if(!sel.length && !off.length) return toast("У товара нет фото", true);
  const build = () => [...sel.map((x, k) => ({path: x, off: false, main: k === 0})), ...off.map(x => ({path: x, off: true}))];
  lightbox(build(), 0, (it, a) => {
    if(a === "main") sel.unshift(sel.splice(sel.indexOf(it.path), 1)[0]);
    if(a === "off"){ if(sel.length <= 1){ toast("Должно остаться хотя бы одно фото", true); return null; } off.push(sel.splice(sel.indexOf(it.path), 1)[0]); }
    if(a === "on") sel.push(off.splice(off.indexOf(it.path), 1)[0]);
    post(`/api/product/${pid}`, {photos: sel}).then(() => { toast(a === "off" ? "Фото убрано из объявления" : a === "on" ? "Фото возвращено" : "Главное фото выбрано"); QP.sig = ""; loadList(true); });
    const items = build(); return {items, index: items.findIndex(x => x.path === it.path)};
  });
}
async function textsModal(pid){
  let d; try{ d = await api(`/api/product/${pid}/texts`); }catch(e){ return toast(e.message, true); }
  if(!d.langs.length) return toast("У этого товара нет сайтов", true);
  const ov = modal(`<h2>Текст товара ${esc(d.code)}</h2>
    <div class="small muted">Так текст вставится на сайты. Правка только для этого товара. «По шаблону» вернёт текст шаблона.</div>
    <div class="txl">${d.langs.map(x => `<div class="panel pad" data-lang="${x.lang}">
      <div class="row"><b>${esc(x.country)}</b><span class="small muted">${esc(x.sites.join(", "))}</span>${x.edited ? `<span class="tag warn">изменён</span>` : ""}<span class="spacer"></span><button class="btn sm" data-reset="${x.lang}">По шаблону</button></div>
      <label class="field">Название<input data-k="title" value="${esc(x.title)}"></label>
      <label class="field">Описание<textarea data-k="body" rows="6">${esc(x.body)}</textarea></label></div>`).join("")}</div>
    <div class="acts"><button class="btn" data-x>Отмена</button><button class="btn go" id="txSave">Сохранить</button></div>`, "wide");
  ov.addEventListener("click", e => { const r = e.target.closest("[data-reset]"); if(!r) return;
    const x = d.langs.find(y => y.lang === r.dataset.reset), c = $(`[data-lang="${x.lang}"]`, ov);
    $('[data-k="title"]', c).value = x.auto_title; $('[data-k="body"]', c).value = x.auto_body; });
  $("#txSave", ov).onclick = async () => {
    const body = {}; $$("[data-lang]", ov).forEach(c => body[c.dataset.lang] = {title: $('[data-k="title"]', c).value, body: $('[data-k="body"]', c).value});
    if(await act(() => post(`/api/product/${pid}/texts`, body), "Текст сохранён")){ ov.remove(); QP.sig = ""; loadList(true); }
  };
}
// текст шаблона очереди: посмотреть по странам, поправить и применить ко всем товарам очереди
async function tplEditModal(lid){
  let d; try{ d = await api(`/api/queue/${lid}/template_text`); }catch(e){ return toast(e.message, true); }
  const q = App.q(lid), others = d.used_by.filter(n => n !== q.name);
  let cur = 0;
  const ov = modal(`<h2>Текст объявлений: «${esc(q.name)}»</h2>
    <div class="small muted">Шаблон <b>«${esc(d.label)}»</b>. Код товара добавится в конец названия сам, бренд встанет после названия.
      ${d.size ? `Размер в строке «Размер» у каждого товара подставится свой (здесь для примера: ${esc(d.size)}).` : ""}</div>
    ${others.length ? `<div class="banner" style="margin-top:8px">Этот же шаблон у очередей: <b>${esc(others.join(", "))}</b>. Правка поменяет текст и у них.</div>` : ""}
    <div class="ltabs">${d.langs.map((x, i) => `<button data-li="${i}" class="${i ? "" : "on"} ${x.sites.length ? "" : "dim"}" title="${x.sites.length ? esc(x.sites.join(", ")) : "у этой очереди нет сайтов этой страны"}">${esc(x.country)}${x.edited ? " ✎" : ""}</button>`).join("")}</div>
    <div class="txl">${d.langs.map((x, i) => `<div class="panel pad ${i ? "hidden" : ""}" data-lang="${x.lang}">
      <div class="row"><span class="small muted">${esc(x.sites.join(", ") || x.lang)}</span>${x.edited ? `<span class="tag warn">поправлен</span>` : ""}<span class="spacer"></span>
        ${x.edited ? `<button class="btn sm" data-reset="${x.lang}" title="Убрать правку: текст как в исходном шаблоне">Вернуть исходный</button>` : ""}</div>
      <label class="field">Название (без кода)<input data-k="title" value="${esc(x.title)}"></label>
      <label class="field">Описание<textarea data-k="body" rows="12">${esc(x.body)}</textarea></label></div>`).join("")}</div>
    <label class="small" style="display:flex;gap:6px;margin-top:10px"><input type="checkbox" id="teApply" checked>
      применить ко всем товарам очереди${d.own ? ` (у ${d.own} товаров свой текст или свой шаблон: они тоже возьмут этот текст)` : ""}</label>
    <div class="acts"><button class="btn" data-x>Отмена</button><button class="btn go" id="teSave">Сохранить текст</button></div>`, "wide");
  const reset = {};
  ov.addEventListener("click", e => {
    const t = e.target.closest("[data-li]");
    if(t){ cur = +t.dataset.li; $$("[data-li]", ov).forEach(b => b.classList.toggle("on", b === t)); $$("[data-lang]", ov).forEach((p, i) => p.classList.toggle("hidden", i !== cur)); return; }
    const r = e.target.closest("[data-reset]");
    if(r){ reset[r.dataset.reset] = true; r.closest("[data-lang]").querySelectorAll("input,textarea").forEach(i => i.disabled = true); r.textContent = "вернётся после сохранения"; r.disabled = true; }
  });
  $("#teSave", ov).onclick = async () => {
    const langs = {};
    $$("[data-lang]", ov).forEach(c => { const l = c.dataset.lang; langs[l] = reset[l] ? {reset: true} : {title: $('[data-k="title"]', c).value, body: $('[data-k="body"]', c).value}; });
    const apply = $("#teApply", ov).checked;
    const r = await act(() => post(`/api/queue/${lid}/template_text`, {langs, apply}));
    if(!r) return;
    ov.remove();
    toast((r.changed ? "Текст сохранён" : "Текст не менялся") + (apply ? `. Все товары очереди берут этот текст${r.applied ? ` (ещё ${r.applied} переведены на него)` : ""}` : ""));
    QP.sig = ""; loadList(true);
  };
}
async function previewModal(lid){
  const q = App.q(lid);
  const ov = modal(`<h2>Текст объявления: «${esc(q.name)}»</h2>
    <label class="field">Страна<select id="pvLang">${App.META.langs.map(l => `<option value="${l.code}">${l.code}: ${esc(l.name)}</option>`).join("")}</select></label>
    <pre id="pvText" class="panel pad" style="white-space:pre-wrap;margin:0;font:inherit;max-height:50vh;overflow:auto"></pre>
    <div class="acts"><button class="btn" data-x>Закрыть</button></div>`, "wide");
  const load = async () => { const r = await act(() => api(`/api/preview?line=${enc(lid)}&lang=${$("#pvLang", ov).value}&size=${enc(q.default_size || "")}&code=83278&price=${q.default_price || 0}`));
    if(r) $("#pvText", ov).textContent = `${r.title}\n\n${r.body}\n\nЦена: ${r.price} ${r.currency}`; };
  $("#pvLang", ov).onchange = load; load();
}
async function batchModal(q){
  if(!App.Q.ext_online) return toast("Расширение в браузере не отвечает", true);
  const sites = q.sites.filter(s => (App.site(s) || {}).type === "ext");
  if(!sites.length) return toast("У очереди нет сайтов «в моём браузере»", true);
  const pub = await ext({type: "pubGet"}) || {};
  const ov = modal(`<h2>Пачкой на один сайт: «${esc(q.name)}»</h2>
    <div class="small muted">Откроется одна вкладка сайта; после публикации там же откроется следующий товар. Удобно, когда хотите выставить, например, 10 сумок только на Kleinanzeigen.</div>
    <div class="g3"><label class="field">Сайт<select id="bSite">${sites.map(s => `<option value="${esc(s)}">${esc(App.siteName(s))}</option>`).join("")}</select></label>
      <label class="field">Сколько, шт<input id="bCount" type="number" min="1" value="${esc(store("bCount_" + q.id) || 10)}"></label>
      <label class="field">Пауза между товарами, сек<input id="bPause" type="number" min="0" value="${esc(pub.batchPause ?? 15)}"></label></div>
    <div class="acts"><button class="btn" data-x>Отмена</button><button class="btn go" id="bGo">${ic("play")}Выставить пачкой</button></div>`);
  $("#bGo", ov).onclick = async () => {
    const n = Number($("#bCount", ov).value) || 10; store("bCount_" + q.id, String(n));
    await ext({type: "pubSet", batchPause: Math.max(0, Number($("#bPause", ov).value) || 0)});
    const r = await ext({type: "batchStart", line: q.id, site: $("#bSite", ov).value, target: n}, 30000);
    if(!r || r.ok === false) return toast((r && r.error) || "Расширение не ответило", true);
    ov.remove(); toast("Пачка запущена"); loadExt();
  };
}

// ---------- вкладка «Настройки очереди» ----------
function drawSet(box){
  const q = qCur();
  const boardSites = App.Q.sites.filter(s => s.id !== "doninisklep" && (q.id === "insta") === s.id.startsWith("instagram"));
  box.innerHTML = `<div class="panel pad setq">
    <h2>Основное</h2>
    <div class="g3">
      <label class="field">Название<input id="qsName" value="${esc(q.name)}"></label>
      <label class="field">Шаблон текста<select id="qsTpl">${tplOpts(q.template)}</select></label>
      <label class="field">Цена по умолчанию, zł<input id="qsPrice" value="${esc(q.default_price || "")}"></label>
      <label class="field">${q.template === "phonecases" ? "Модель по умолчанию" : "Размер по умолчанию"}<input id="qsSize" value="${esc(q.default_size || "")}" placeholder="например 26*16 cm"></label>
      <label class="field">Где показывать<select id="qsGroup"><option value="main" ${q.group === "main" ? "selected" : ""}>в основных очередях</option><option value="more" ${q.group !== "main" ? "selected" : ""}>в остальных</option></select></label>
    </div>
    <div class="row small"><button class="btn sm" id="qsMgr">Поправить текст шаблона</button><button class="btn sm" id="qsPrev">Как выглядит текст</button><span class="muted">Папка: ${esc(folderOf(q))}</span></div>
    ${isSiteQ() ? `<div id="wooBox" style="margin-top:18px"></div>` : `
    <h2 style="margin-top:20px">Мой сайт (doninisklep.com)</h2>
    <label class="small"><input type="checkbox" id="qsToSite" ${q.to_site ? "checked" : ""}> загружать товары этой очереди и на мой сайт, включая уже выставленные на доски</label>
    <div class="row" style="align-items:flex-end"><label class="field" style="flex:1;min-width:280px">Товар-образец для этой очереди: ссылка, ID или артикул (пусто: общий образец сайта)
      <input id="qsWooTpl" value="${esc(q.woo_template || "")}" placeholder="https://doninisklep.com/produkt/…"></label><button class="btn" id="qsWooChk" style="margin-bottom:10px">Проверить образец</button></div>
    <div id="qsWooInfo" class="small"></div>
    <div class="row small"><span class="muted">Цена на сайте:</span>
      <label><input type="radio" name="qsPriceT" value="queue" ${q.woo_price_tpl ? "" : "checked"}> из очереди</label>
      <label><input type="radio" name="qsPriceT" value="tpl" ${q.woo_price_tpl ? "checked" : ""}> как у образца</label></div>
    <div class="small muted">Каждый товар станет копией образца (категория, описание, атрибуты), меняются фото, код, бренд и ${q.template === "phonecases" ? "модель" : "размер"}. Загрузка идёт, когда у очереди «Мой сайт» нажат «Старт».</div>
    <div class="row" style="margin-top:20px"><h2 style="margin:0">На какие сайты выставлять</h2><span class="spacer"></span><button class="btn sm" data-go="sites" data-t="sites">Все сайты и сценарии</button></div>
    <table class="pt" id="qsSites"><tr><th style="width:36px"></th><th>Сайт</th><th>Сценарий</th><th>Бренд в названии</th><th></th></tr>
    ${boardSites.map(s => { const own = s.scenarios[q.id], gen = s.scenarios.default;
      return `<tr><td><input type="checkbox" value="${s.id}" ${q.sites.includes(s.id) ? "checked" : ""}></td>
        <td><b>${esc(s.name)}</b>${s.enabled ? "" : ` <span class="small muted">(сайт выключен)</span>`}</td>
        <td class="small">${own ? `<span style="color:var(--acc)">свой для этой очереди</span>` : gen ? `<span style="color:var(--acc)">общий</span>` : `<span style="color:var(--err)">нет сценария</span>`}</td>
        <td><button class="btn sm ${s.title_brand ? "go" : ""}" data-qbrand="${s.id}" title="Для этого сайта во всех очередях">${s.title_brand ? "с брендом" : "без бренда"}</button></td>
        <td class="ra"><button class="btn sm" data-qrec="${s.id}">${own ? "Перезаписать сценарий" : "Записать свой"}</button></td></tr>`; }).join("")}</table>
    <div class="small muted">Галочка: выставлять эту очередь на сайт. Добавили сайт: товары, уже выставленные на других сайтах, пойдут и на него (без дублей). Бренд в названии действует для сайта во всех очередях.</div>`}
    <div class="acts"><button class="btn go" id="qsSave">Сохранить настройки</button></div></div>`;
  $("#qsMgr").onclick = () => tplEditModal(q.id);
  $("#qsPrev").onclick = () => previewModal(q.id);
  $$("[data-qbrand]", box).forEach(b => b.onclick = async () => { const s = App.site(b.dataset.qbrand);
    if(await act(() => post(`/api/site/${s.id}`, {title_brand: !s.title_brand}), !s.title_brand ? `${s.name}: бренд пишется в название` : `${s.name}: без бренда`)){ await refresh(); drawSet(box); } });
  $$("[data-qrec]", box).forEach(b => b.onclick = () => recordModal(App.site(b.dataset.qrec), q.id));
  $("#qsSave").onclick = async () => {
    const body = {name: $("#qsName").value, template: $("#qsTpl").value, default_price: $("#qsPrice").value, default_size: $("#qsSize").value, group: $("#qsGroup").value};
    if($("#qsSites")) body.sites = $$("#qsSites input:checked").map(i => i.value);
    if($("#qsToSite")){ body.to_site = $("#qsToSite").checked; body.woo_template = $("#qsWooTpl").value.trim(); body.woo_price_tpl = ($("input[name=qsPriceT]:checked") || {}).value === "tpl"; }
    const goSite = body.to_site && !q.to_site;
    if(await act(() => post(`/api/queue/${q.id}/edit`, body), "Настройки сохранены")){
      await refresh(); drawSet(box);
      const sq = App.q("site");
      if(goSite && sq && sq.run !== "run" && await choose("Загрузить на мой сайт?", `Товары «${q.name}» встанут в очередь на doninisklep.com. Запустить загрузку сейчас?`, [["", "Позже"], ["go", "Запустить загрузку", "go"]]) === "go") runQueue("site", "run");
    }
  };
  const wc = $("#qsWooChk"); if(wc) wc.onclick = async () => {
    const ref = $("#qsWooTpl").value.trim(); if(!ref) return toast("Вставьте ссылку на товар-образец", true);
    $("#qsWooInfo").textContent = "проверяю…";
    const r = await act(() => post("/api/woo/template_check", {ref}));
    $("#qsWooInfo").innerHTML = r ? `<span style="color:var(--acc)">Образец: <b>${esc(r.name)}</b></span>, артикул ${esc(r.sku || "—")}, цена ${esc(r.price || "—")}${r.categories.length ? ", " + esc(r.categories.join(", ")) : ""}` : `<span style="color:var(--err)">не найден</span>`;
  };
  if(isSiteQ()) drawWoo();
}
async function drawWoo(){
  const box = $("#wooBox"); if(!box) return;
  let W; try{ W = await api("/api/woo/config"); }catch(e){ return; }
  const w = W.woo || {};
  box.innerHTML = `<h2>Подключение doninisklep.com</h2>
    <div class="small muted">Ключ: WordPress → WooCommerce → Настройки → Дополнительно → REST API → «Добавить ключ» (Чтение/Запись). Пароль приложения: Пользователи → Профиль → «Пароли приложений».
      В очереди сейчас ${W.left}, загружено ${W.done}${W.errors ? `, <span style="color:var(--err)">ошибок ${W.errors}</span>` : ""}.</div>
    <div class="g3">
      <label class="field">Адрес сайта<input id="w_url" value="${esc(w.url || "")}" placeholder="https://doninisklep.com"></label>
      <label class="field">Consumer key<input id="w_ck" value="${esc(w.ck || "")}" placeholder="ck_..."></label>
      <label class="field">Consumer secret<input id="w_cs" value="${esc(w.cs || "")}" placeholder="cs_..."></label>
      <label class="field">Логин WordPress<input id="w_user" value="${esc(w.wp_user || "")}"></label>
      <label class="field">Пароль приложения<input id="w_pass" value="${esc(w.wp_pass || "")}" placeholder="xxxx xxxx xxxx xxxx"></label>
      <label class="field">Товар-образец: ссылка, ID или артикул<input id="w_tpl" value="${esc(w.template || "")}"></label>
      <label class="field">Публикация<select id="w_status"><option value="publish" ${w.status !== "draft" ? "selected" : ""}>сразу на сайт</option><option value="draft" ${w.status === "draft" ? "selected" : ""}>черновиком (проверю сам)</option></select></label>
      <label class="field">Пауза между товарами, сек<input id="w_pause" value="${esc(w.pause_sec || "10")}"></label>
    </div>
    <div id="wLists" class="g3 hidden"></div><div id="wTplInfo" class="small"></div>
    <div class="row" style="margin-top:10px"><button class="btn" id="wCheck">Проверить подключение</button><button class="btn go" id="wSave">Сохранить подключение</button></div>`;
  let lists = null;
  const form = () => ({url: $("#w_url").value.trim(), ck: $("#w_ck").value.trim(), cs: $("#w_cs").value.trim(), wp_user: $("#w_user").value.trim(),
    wp_pass: $("#w_pass").value.trim(), status: $("#w_status").value, pause_sec: $("#w_pause").value.trim(), template: $("#w_tpl").value.trim(),
    ...(lists ? {category: $("#w_cat").value, brand_attr: $("#w_brand").value, size_attr: $("#w_size").value} : {})});
  $("#wCheck").onclick = async () => {
    const r = await act(() => post("/api/woo/check", form())); if(!r) return;
    lists = r;
    const opt = (arr, cur, empty) => `<option value="">${empty}</option>` + arr.map(x => `<option value="${x.id}" ${String(x.id) === String(cur || "") ? "selected" : ""}>${esc(x.name)}${x.count != null ? ` (${x.count})` : ""}</option>`).join("");
    const guess = (re, cur) => cur || ((r.attributes.find(a => re.test(a.name)) || {}).id || "");
    $("#wLists").innerHTML = `<label class="field">Категория<select id="w_cat">${opt(r.categories, w.category, "без категории")}</select></label>
      <label class="field">Атрибут «Бренд»<select id="w_brand">${opt(r.attributes, guess(/marka|brand|бренд/i, w.brand_attr), "не ставить")}</select></label>
      <label class="field">Атрибут «Размер»<select id="w_size">${opt(r.attributes, guess(/rozmiar|wymiar|size|размер/i, w.size_attr), "не ставить")}</select></label>`;
    $("#wLists").classList.remove("hidden");
    $("#wTplInfo").innerHTML = r.template ? `Образец: <b>${esc(r.template.name)}</b> (артикул ${esc(r.template.sku || "—")}, цена ${esc(r.template.price || "—")})` : "";
    toast("Сайт подключён. Выберите категорию и атрибуты и нажмите «Сохранить подключение»");
  };
  $("#wSave").onclick = () => act(() => post("/api/woo/config", form()), "Подключение сохранено");
}

// ---------- проверка фото на своём сайте ----------
async function sitePhotoModal(){
  const ov = modal(`<h2>Проверка фото на сайте doninisklep.com</h2>
    <div class="small muted">Находит битые, недокачанные, замыленные фото и повторы в товарах сайта. Проверка идёт только по этой кнопке и только по тому, что вы выберете. Убираете найденное вы сами, после просмотра. Файлы в медиатеке не удаляются, у товара всегда остаётся хотя бы одно фото.</div>
    <div class="g3">
      <label class="field">Категория<select id="spCat"><option value="">любая</option></select></label>
      <label class="field">Бренд<select id="spBrand"><option value="">любой</option></select></label>
      <label class="field">Поиск (название, модель)<input id="spSearch" placeholder="например Gucci Marmont"></label>
      <label class="field">Только добавленные с даты<input id="spAfter" type="date"></label>
      <label class="field">Строгость<select id="spLevel"><option value="soft">только явно плохие</option><option value="normal" selected>обычная</option><option value="strict">строже</option></select></label>
    </div>
    <label class="field">Или конкретные товары: ссылки, ID или артикулы через запятую или с новой строки<textarea id="spRefs" rows="2" style="height:auto;padding:8px 10px" placeholder="https://doninisklep.com/produkt/… , 85120, 92112"></textarea></label>
    <div class="row"><button class="btn go" id="spGo">Проверить выбранное</button><label class="small"><input type="checkbox" id="spAll"> весь сайт целиком</label>
      <button class="btn danger hidden" id="spStop">Остановить</button><span class="spacer"></span><span id="spInfo" class="small muted"></span><button class="btn" data-x>Закрыть</button></div>
    <div id="spProg"></div><div id="spRes"></div>`, "wide");
  api("/api/woo/lists").then(r => { $("#spCat", ov).innerHTML += (r.categories || []).filter(c => c.count).sort((a, b) => b.count - a.count).map(c => `<option value="${c.id}">${esc(c.name)} (${c.count})</option>`).join(""); }).catch(() => {});
  api("/api/woo/brands").then(r => { $("#spBrand", ov).innerHTML += (r.brands || []).filter(b => b.count).map(b => `<option value="${b.id}">${esc(b.name)} (${b.count})</option>`).join(""); }).catch(() => {});
  let timer = null;
  const what = () => [$("#spCat", ov).value && $("#spCat", ov).selectedOptions[0].textContent, $("#spBrand", ov).value && $("#spBrand", ov).selectedOptions[0].textContent,
    $("#spSearch", ov).value.trim() && `«${$("#spSearch", ov).value.trim()}»`, $("#spAfter", ov).value && `с ${$("#spAfter", ov).value}`, $("#spRefs", ov).value.trim() && "список товаров",
    $("#spAll", ov).checked && "весь сайт"].filter(Boolean).join(" · ");
  const drawRes = (res) => {
    const prods = (res && res.products) || [];
    if(!prods.length){ $("#spRes", ov).innerHTML = res && res.at ? `<div class="banner ok">Плохих фото не найдено${res.what ? ` (${esc(res.what)})` : ""}: проверено ${res.checked} товаров, ${esc(res.at)}</div>` : ""; return; }
    const isDup = (b) => /^повтор/.test(b.reason);
    const nBad = prods.reduce((a, p) => a + p.bad.filter(b => !b.keep && !isDup(b)).length, 0), nDup = prods.reduce((a, p) => a + p.bad.filter(isDup).length, 0);
    $("#spRes", ov).innerHTML = `<div class="row" style="margin:12px 0 6px"><b style="flex:1">Битых и мыльных: ${nBad}, повторов: ${nDup} <span class="small muted">· товаров: ${prods.length} · ${esc(res.what || "")} · ${esc(res.at)}</span></b>
      ${nDup ? `<button class="btn sm" id="spDup">Отметить и повторы</button>` : ""}<button class="btn go" id="spFix">Убрать отмеченные с сайта</button></div>
      ${nDup ? `<div class="small muted">Повтор: одно и то же фото в галерее дважды (часто главное фото специально повторяют). Повторы не отмечены, уберите их, только если они вам не нужны.</div>` : ""}
      <table class="pt">${prods.map(p => `<tr data-pp="${p.id}"><td style="width:220px"><a href="${esc(p.link)}" target="_blank"><b>${esc(p.name)}</b></a><div class="small muted">${esc(p.sku || "")} · фото ${p.photos}</div></td>
        <td><div class="row">${p.bad.map(b => `<label class="spimg" title="${esc(b.reason)}"><img src="${esc(b.src)}" style="border-color:${b.keep ? "var(--brass)" : "var(--err)"}" loading="lazy">
          <span class="small">${b.keep ? "" : `<input type="checkbox" data-img="${b.id}" ${isDup(b) ? "" : "checked"}> `}${esc(b.reason)}</span></label>`).join("")}</div>
          ${p.bad.some(b => b.keep) ? `<div class="small" style="color:var(--brass)">Все фото товара плохие: убрать нельзя, товар остался бы без фото. Замените фото на сайте вручную.</div>` : ""}</td></tr>`).join("")}</table>`;
    const dd = $("#spDup", ov); if(dd) dd.onclick = () => $$("[data-img]", ov).forEach(c => { c.checked = true; });
    const fx = $("#spFix", ov); if(fx) fx.onclick = async () => {
      const items = $$("[data-pp]", ov).map(tr => ({id: +tr.dataset.pp, image_ids: $$("[data-img]:checked", tr).map(c => +c.dataset.img)})).filter(x => x.image_ids.length);
      const cnt = items.reduce((a, x) => a + x.image_ids.length, 0);
      if(!cnt) return toast("Ничего не отмечено", true);
      if(!(await confirmBox(`Убрать ${cnt} фото из ${items.length} товаров на сайте?`, "Фото снимутся с товаров, файлы в медиатеке останутся.", "Убрать с сайта", true))) return;
      fx.disabled = true; fx.textContent = "Убираю…";
      const r = await act(() => post("/api/woo/photo_fix", {items}));
      if(r) toast(`Убрано ${r.removed} фото из ${r.products} товаров` + (r.errors.length ? `, не получилось: ${r.errors.length}` : ""), !!r.errors.length);
      poll();
    };
  };
  const poll = async () => {
    let st; try{ st = await api("/api/woo/photo_scan/status"); }catch(e){ return; }
    if(!ov.isConnected) return;
    $("#spStop", ov).classList.toggle("hidden", !st.running); $("#spGo", ov).disabled = st.running;
    $("#spInfo", ov).textContent = st.running ? "" : (st.msg || "");
    $("#spProg", ov).innerHTML = st.running ? `<div class="banner"><b>Проверяю: ${st.done} из ${st.total || "?"} товаров</b> (фото проверено: ${st.checked_photos})${st.msg ? ", " + esc(st.msg) : ""}
      <div class="pbar"><i style="width:${st.total ? Math.round(st.done / st.total * 100) : 3}%"></i></div></div>` : "";
    if(!st.running) drawRes(st.result);
    clearTimeout(timer); if(st.running) timer = setTimeout(poll, 1500);
  };
  $("#spGo", ov).onclick = async () => {
    const body = {category: $("#spCat", ov).value, brand: $("#spBrand", ov).value, search: $("#spSearch", ov).value, after: $("#spAfter", ov).value,
      refs: $("#spRefs", ov).value, level: $("#spLevel", ov).value, all: $("#spAll", ov).checked, what: what()};
    if(body.all && !(await confirmBox("Проверить весь сайт целиком?", "Это может занять долго: скачивается каждое фото.", "Проверить весь сайт"))) return;
    if(await act(() => post("/api/woo/photo_scan", body), "Проверка запущена")) setTimeout(poll, 800);
  };
  $("#spStop", ov).onclick = async () => { await post("/api/woo/photo_scan/stop"); poll(); };
  poll();
}

// ---------- загрузка папок (перетаскиванием или выбором) ----------
const UP_EXT = /\.(jpe?g|png|webp|heic|heif|bmp|gif|zip|txt)$/i;
async function collectDropped(dt){
  const out = [], entries = [...(dt.items || [])].map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
  const walk = async (entry, path) => {
    if(entry.isFile){ const f = await new Promise((res, rej) => entry.file(res, rej)); out.push({file: f, rel: path + f.name}); }
    else if(entry.isDirectory){ const reader = entry.createReader(); let batch;
      do { batch = await new Promise((res, rej) => reader.readEntries(res, rej)); for(const e of batch) await walk(e, path + entry.name + "/"); } while(batch.length); }
  };
  if(entries.length){ for(const e of entries) await walk(e, ""); } else for(const f of dt.files || []) out.push({file: f, rel: f.name});
  return out;
}
let pickLine = null, pickCb = null;
const dirPick = Object.assign(document.createElement("input"), {type: "file", multiple: true, className: "hidden"});
dirPick.webkitdirectory = true; document.body.appendChild(dirPick);
dirPick.onchange = e => { const files = [...e.target.files].map(f => ({file: f, rel: f.webkitRelativePath || f.name})); if(pickLine && files.length) (pickCb || uploadTo)(pickLine, files); };
function pickFolder(line, cb = null){ pickLine = line; pickCb = cb; dirPick.value = ""; dirPick.click(); }
// общая загрузка: u = {done, total, msg, err} обновляется по ходу, draw() перерисовывает
async function sendFiles(line, items, u, draw){
  items = items.filter(x => UP_EXT.test(x.rel));
  if(!items.length){ Object.assign(u, {total: 0, msg: "Не нашёл фото в выбранном", err: true}); return draw(); }
  Object.assign(u, {done: 0, total: items.length, msg: "", err: false}); draw();
  try{
    const {token} = await post("/api/upload/begin", {line});
    let i = 0;
    const worker = async () => { while(i < items.length){ const it = items[i++];
      const r = await fetch(`/api/upload/file?token=${token}&rel=${enc(it.rel)}`, {method: "POST", body: it.file});
      if(!r.ok) throw new Error("не загрузился " + it.rel);
      u.done++; if(u.done % 5 === 0 || u.done === u.total) draw(); } };
    await Promise.all([worker(), worker(), worker(), worker()]);
    const r = await post("/api/upload/end", {token});
    u.msg = `Добавлено товаров: ${r.folders}${r.files ? ` (+ ${r.files} отдельных фото)` : ""}. Через пару секунд появятся в очереди.`;
  }catch(e){ u.msg = e.message; u.err = true; }
  u.total = 0; draw(); setTimeout(refresh, 2500);
}
document.addEventListener("dragover", e => e.preventDefault());
document.addEventListener("drop", e => e.preventDefault());
function drawUp(){
  const el = $("#qpUp"); if(!el) return; const u = QP.up;
  el.innerHTML = u ? (u.total && u.done < u.total ? `<div class="pbar"><i style="width:${Math.round(u.done / u.total * 100)}%"></i></div><div class="small">загружаю ${u.done} из ${u.total} файлов…</div>` : "") +
    (u.msg ? `<div class="small" style="margin-top:6px;color:${u.err ? "var(--err)" : "var(--acc)"}">${esc(u.msg)}</div>` : "") : "";
}
async function uploadTo(line, items){
  const u = QP.up = {};
  await sendFiles(line, items, u, drawUp);
  setTimeout(() => { QP.sig = ""; loadList(true); }, 2500);
  setTimeout(() => { if(QP.up === u){ QP.up = null; drawUp(); } }, 15000);
}
