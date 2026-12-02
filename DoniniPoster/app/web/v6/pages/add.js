// «Добавить товары» 6.0: с компьютера (папки на нужную очередь), из альбомов WeChat (微商相册), из каталога своего сайта.
const AD = {tab: store("v6addTab") || "pc", up: {}, shops: []};
const CAT = {page: 1, items: [], cat: "", running: new Set(), done: {}, fail: {}, refreshedAt: 0, busy: false, loading: false, more: false, total: null};
const MEN_RE = /m[eę]sk|męż|\bmen\b|\bmens\b/i;
const lineOpts = (cur, auto) => (auto ? `<option value="__auto" ${cur === "__auto" ? "selected" : ""}>Сама по категории сайта</option>` : "") +
  App.boards().map(l => `<option value="${esc(l.id)}" ${l.id === cur ? "selected" : ""}>${esc(l.name)}</option>`).join("");

App.page({id: "add", title: "Добавить", icon: "plus", order: 3,
  render(el){
    el.innerHTML = `<h1>Добавить товары</h1>
      <div class="qtabs" id="adTabs"><button data-at="pc">С компьютера</button><button data-at="wechat">Из WeChat (微商相册)</button><button data-at="site">Из каталога моего сайта</button></div>
      <div id="adBody"></div>`;
    $("#adTabs").onclick = e => { const b = e.target.closest("[data-at]"); if(b){ AD.tab = b.dataset.at; store("v6addTab", AD.tab); drawAddTab(); } };
    drawAddTab();
  },
  refresh(){ if(AD.tab === "pc") drawPc(); },
});

function drawAddTab(){
  $$("#adTabs [data-at]").forEach(b => b.classList.toggle("on", b.dataset.at === AD.tab));
  const body = $("#adBody"); body.__h = ""; body.onclick = null; body.onchange = null;
  if(AD.tab === "pc") drawPc();
  if(AD.tab === "wechat") drawWechat();
  if(AD.tab === "site") drawCatalog();
}

// ---------- с компьютера ----------
function drawPc(){
  const body = $("#adBody"); if(!body || AD.tab !== "pc") return;
  const card = q => { const u = AD.up[q.id];
    return `<div class="drop dcard" data-dl="${esc(q.id)}"><b>${esc(q.name)}</b><span class="small muted">ждут: ${q.waiting}</span>
      ${u && u.total && u.done < u.total ? `<div class="pbar"><i style="width:${Math.round(u.done / u.total * 100)}%"></i></div><div class="small">загружаю ${u.done} из ${u.total}…</div>` : ""}
      ${u && u.msg ? `<div class="small" style="color:${u.err ? "var(--err)" : "var(--acc)"}">${esc(u.msg)}</div>` : ""}</div>`; };
  const boards = App.boards(), site = App.Q.queues.filter(q => q.id === "site" || (q.group !== "insta" && !boards.includes(q))), insta = App.Q.queues.filter(q => q.group === "insta");
  const html = `<div class="small muted" style="margin-bottom:12px">Перетащите папки с фото на нужную очередь или нажмите на неё и выберите папку. Можно много папок сразу, ZIP тоже.
      В названии папки можно указать размер <b>26x16</b>, цену <b>699zl</b> и свой код <b>#83300</b>. Можно и просто положить папку в «Очередь/&lt;очередь&gt;»: программа сама её увидит.</div>
    <h2>Доски объявлений</h2><div class="dgrid">${boards.map(card).join("")}</div>
    ${site.length ? `<h2 style="margin-top:18px">Мой сайт</h2><div class="dgrid">${site.map(card).join("")}</div>` : ""}
    ${insta.length ? `<h2 style="margin-top:18px">Instagram</h2><div class="dgrid">${insta.map(card).join("")}</div>` : ""}
    <div class="row" style="margin-top:16px"><button class="btn" data-h="newQueue">${ic("plus")}Новая очередь</button><span class="small muted">если для товаров нет подходящей очереди</span></div>`;
  if(body.__h === html) return;
  body.innerHTML = html; body.__h = html;
  body.onclick = e => { if(e.target.closest('[data-h="newQueue"]')) return newQueueForm(); const d = e.target.closest("[data-dl]"); if(d) pickFolder(d.dataset.dl, addUpload); };
  $$("[data-dl]", body).forEach(d => {
    d.ondragover = e => { e.preventDefault(); d.classList.add("over"); };
    d.ondragleave = () => d.classList.remove("over");
    d.ondrop = async e => { e.preventDefault(); d.classList.remove("over"); addUpload(d.dataset.dl, await collectDropped(e.dataTransfer)); };
  });
}
async function addUpload(line, items){
  const u = AD.up[line] = {};
  await sendFiles(line, items, u, () => { if($("#adBody")) { $("#adBody").__h = ""; drawPc(); } });
  setTimeout(() => { if(AD.up[line] === u){ delete AD.up[line]; drawPc(); } }, 20000);
}

// ---------- WeChat ----------
async function drawWechat(){
  const body = $("#adBody");
  body.innerHTML = `<div class="panel pad"><div class="row"><h2 style="margin:0;flex:1">Альбомы поставщиков</h2><button class="btn" id="szOpen">Открыть 微商相册 в браузере</button></div>
    <div class="small muted" style="margin:6px 0 10px">Откройте в браузере альбом поставщика один раз, и он появится здесь со списком разделов. Дальше выберите раздел и очередь и нажмите «Скачать в очередь».
      Альбом откроется в фоновом окне, фото скачаются в очередь, окно закроется само.</div><div id="szShops"><div class="muted small">Загружаю…</div></div></div>`;
  $("#szOpen").onclick = () => { if(!App.Q.ext_online) return toast("Расширение в браузере не отвечает", true); ext({type: "openTab", url: "https://www.szwego.com/"}); };
  try{ AD.shops = (await api("/api/szwego/shops")).shops; }catch(e){ AD.shops = []; }
  const box = $("#szShops"); if(!box) return;
  if(!AD.shops.length){ box.innerHTML = `<div class="empty">Пока нет альбомов. Нажмите «Открыть 微商相册 в браузере» и откройте альбом поставщика.</div>`; return; }
  box.innerHTML = `<table class="pt">${AD.shops.map(sh => `<tr data-shop="${esc(sh.id)}">
      <td><b>${esc(sh.name)}</b> <button class="btn sm ghost" data-sh="rename">Переименовать</button><div class="small muted">разделов: ${sh.tags.length}</div></td>
      <td><select class="sel" data-k="tag" style="max-width:260px"><option value="">весь альбом</option>${sh.tags.map(t => `<option value="${esc(t.id)}">${esc(t.name)} (${t.count})</option>`).join("")}</select></td>
      <td><select class="sel" data-k="line">${lineOpts(store("szLine_" + sh.id) || (App.Q.queues.find(q => q.name.toLowerCase() === String(sh.name || "").toLowerCase()) || {}).id)}</select></td>
      <td><label class="small"><input type="checkbox" data-k="new" checked> только новые</label></td>
      <td class="ra"><button class="btn sm go" data-sh="go">Скачать в очередь</button><button class="btn sm" data-sh="open">Открыть</button><button class="btn sm ghost" data-sh="del" title="Убрать из списка">✕</button></td></tr>`).join("")}</table>`;
  box.onchange = e => { const row = e.target.closest("[data-shop]"); if(row && e.target.dataset.k === "line") store("szLine_" + row.dataset.shop, e.target.value); };
  box.onclick = async e => {
    const b = e.target.closest("[data-sh]"); if(!b) return;
    const row = b.closest("[data-shop]"), sh = AD.shops.find(x => x.id === row.dataset.shop);
    if(b.dataset.sh === "open"){ if(!App.Q.ext_online) return toast("Расширение в браузере не отвечает", true); return ext({type: "openTab", url: sh.url}); }
    if(b.dataset.sh === "rename"){ const n = await ask("Название альбома", "Название", sh.name); if(n){ await act(() => post("/api/szwego/shop/rename", {id: sh.id, name: n})); drawWechat(); } return; }
    if(b.dataset.sh === "del"){ if(await confirmBox("Убрать альбом из списка?", "Откроете его в браузере, и он появится снова.", "Убрать")){ await act(() => post("/api/szwego/shop/rename", {id: sh.id, delete: true})); drawWechat(); } return; }
    if(b.dataset.sh === "go"){
      if(!App.Q.ext_online) return toast("Расширение в браузере не отвечает: WeChat скачивается через браузер, где вы вошли в аккаунт", true);
      const tag = $('[data-k="tag"]', row);
      const msg = {type: "szwegoAll", url: sh.url, tag: tag.value, tagName: tag.selectedOptions[0].textContent.replace(/\s*\(\d+\)$/, ""),
        line: $('[data-k="line"]', row).value, only_new: $('[data-k="new"]', row).checked};
      b.disabled = true; b.textContent = "Скачиваю… (ход в «Журнал»)";
      const r = await ext(msg, 3600000);
      b.disabled = false; b.textContent = "Скачать в очередь";
      if(r && r.ok) toast(`Готово: «${r.tagName}»: в очередь ${r.done}, уже были ${r.skipped}, без размера ${r.noSize}${r.errors ? `, ошибок ${r.errors}` : ""}`);
      else toast("Не получилось: " + ((r && r.error) || "расширение не ответило"), true);
      refresh();
    }
  };
}

// ---------- каталог своего сайта ----------
async function fetchT(url, ms = 30000){
  const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), ms);
  try{ return await (await fetch(url, {signal: ctl.signal})).json(); } finally { clearTimeout(t); }
}
function drawCatalog(){
  const body = $("#adBody");
  const ck = (id, key, label, hint = "") => `<label class="small" title="${esc(hint)}"><input type="checkbox" id="${id}" ${store(key) === "1" ? "checked" : ""}> ${label}</label>`;
  body.innerHTML = `<div class="panel pad">
    <div class="row"><h2 style="margin:0;flex:1">Товары с doninisklep.com в очередь для досок</h2><span id="pullInfo" class="small muted"></span></div>
    <div class="catf">
      <label class="field">Категория<select id="catCats"><option value="">загружаю категории…</option></select></label>
      <label class="field">Бренд<select id="catBrand"><option value="">все бренды</option></select></label>
      <label class="field">Поиск<input id="catSearch" placeholder="название, модель, артикул…"></label>
      <label class="field">Кладу в очередь<select id="pullLine">${lineOpts(store("pullLine") || "__auto", true)}</select></label>
    </div>
    <div class="row">${ck("catHide", "catHide", "скрыть уже в очереди")}${ck("catHideWas", "catHideWas", "скрыть добавленные раньше", "Не показывать товары, которые уже добавляли в очередь раньше")}${ck("catNoMen", "catNoMen", "без «Męska…»", "Скрыть унисекс-товары «Męska damska…»")}
      <span class="spacer"></span><button class="btn" id="catReload">Обновить с сайта</button><button class="btn" id="catAll">Все на странице</button><button class="btn go" id="catAllF">Скачать все по фильтру</button><button class="btn danger hidden" id="pullStop">Стоп</button></div>
    <div class="small muted" style="margin-top:8px">Нажмите на товар, и он скачается в очередь. Можно нажимать подряд.</div>
    <div id="catProg" class="banner hidden"><b id="catProgT"></b><div class="pbar" style="flex-basis:100%"><i id="catProgBar" style="width:0%"></i></div></div></div>
    <div id="catGrid" class="catgrid"></div>
    <div class="row" style="justify-content:center;margin-top:12px;flex-direction:column;gap:6px"><div id="catCount" class="small muted"></div><button class="btn hidden" id="catMore">Показать ещё</button></div>`;
  const on = (id, ev, fn) => { $("#" + id)[ev] = fn; };
  on("pullLine", "onchange", e => store("pullLine", e.target.value));
  ["catHide", "catHideWas", "catNoMen"].forEach(id => on(id, "onchange", e => { store(id, e.target.checked ? "1" : ""); catRender(); }));
  on("catBrand", "onchange", () => { store("catBrand", $("#catBrand").value); catLoad(true); });
  let t = null; on("catSearch", "oninput", () => { clearTimeout(t); t = setTimeout(() => catLoad(true), 500); });
  on("catCats", "onchange", e => { CAT.cat = e.target.value; store("catCat", CAT.cat); catLoad(true); });
  on("catReload", "onclick", () => catRefresh(true));
  on("catMore", "onclick", () => { CAT.page++; catLoad(false); });
  on("catAll", "onclick", async () => { const ids = CAT.items.filter(p => !p.in_queue).map(p => p.id); if(!ids.length) return toast("Все товары на странице уже в очереди");
    if(await confirmBox(`Скачать в очередь ${ids.length} товаров?`, "Все товары, которые сейчас видны на странице и ещё не в очереди.", "Скачать")) catPull(ids); });
  on("catAllF", "onclick", catAllFiltered);
  on("pullStop", "onclick", async () => { await post("/api/woo/pull/stop"); pullStatus(); });
  $("#catGrid").onclick = async e => { const tl = e.target.closest(".ptile"); if(!tl) return; const p = CAT.items.find(x => String(x.id) === tl.dataset.pid); if(!p) return;
    if(p.in_queue && !(await confirmBox("Этот товар уже в очереди", "Скачать ещё раз? Будет вторая копия.", "Скачать ещё раз"))) return; catPull([p.id]); };
  const obs = new IntersectionObserver(ents => { if(ents.some(x => x.isIntersecting) && CAT.more && !CAT.loading){ CAT.page++; catLoad(false); } }, {rootMargin: "600px"});
  obs.observe($("#catMore"));
  catRefresh(false); pullStatus();
}
setInterval(() => { if(App.cur.id === "add" && AD.tab === "site" && CAT.page === 1 && $("#catSearch") && !$("#catSearch").value && Date.now() - CAT.refreshedAt > 110000) catRefresh(false); }, 20000);
async function catRefresh(manual){
  if(CAT.busy || (CAT.running.size && !manual)) return;
  CAT.busy = true; CAT.refreshedAt = Date.now();
  const btn = $("#catReload"); if(btn) btn.disabled = true;
  try{
    let err = "";
    try{ const r = await fetchT("/api/woo/lists?fresh=1");
      if(!r.categories) err = r.detail || "сайт не ответил";
      else{ const cats = r.categories.filter(c => c.count > 0).sort((a, b) => b.count - a.count);
        const byId = Object.fromEntries(r.categories.map(c => [c.id, c]));
        const root = c => { let x = c, k = 0; while(x && x.parent && byId[x.parent] && k++ < 10) x = byId[x.parent]; return (x && x.name) || ""; };
        const pick = (rootRe, nameRe, notRe) => cats.filter(c => rootRe.test(root(c)) && nameRe.test(c.name) && !(notRe && notRe.test(c.name)));
        const PRESETS = [["Женские сумки (все)", pick(/niej/i, /torebk/i)], ["Женские рюкзаки", pick(/niej/i, /plecak/i)],
          ["Мужские сумки (все)", pick(/niego/i, /torb|torebk|kopert|listono|saszet/i, /podr[óo]ż/i)], ["Мужские рюкзаки", pick(/niego/i, /plecak/i)]].filter(([, l]) => l.length);
        const pval = l => l.map(c => c.id).join(",");
        let sc = store("catCat") || "";
        if(sc && !cats.some(c => String(c.id) === sc) && !PRESETS.some(([, l]) => pval(l) === sc)) sc = "";
        CAT.cat = sc;
        if(!$("#catCats")) return;
        $("#catCats").innerHTML = `<option value="">все категории</option>` +
          (PRESETS.length ? `<optgroup label="Подборки">` + PRESETS.map(([nm, l]) => `<option value="${pval(l)}" ${pval(l) === sc ? "selected" : ""}>${esc(nm)} · ${l.reduce((a, c) => a + c.count, 0)}</option>`).join("") + `</optgroup><optgroup label="Категории сайта">` : "") +
          cats.map(c => `<option value="${c.id}" ${String(c.id) === sc ? "selected" : ""}>${esc(c.name)} · ${c.count}</option>`).join("") + (PRESETS.length ? `</optgroup>` : ""); }
    }catch(e){ err = e.name === "AbortError" ? "сайт doninisklep.com долго не отвечает" : String(e.message || e); }
    if(!$("#catCats")) return;
    if(err && $("#catCats").options.length < 2){ $("#catCats").innerHTML = `<option value="">категории не загрузились</option>`; toast("Категории не загрузились: " + err, true); }
    try{ const b = await fetchT("/api/woo/brands?fresh=1"); if(b.brands && $("#catBrand")){ $("#catBrand").innerHTML = `<option value="">все бренды</option>` + b.brands.filter(x => x.count).map(x => `<option value="${x.id}">${esc(x.name)} (${x.count})</option>`).join("");
      const sb = store("catBrand") || ""; if([...$("#catBrand").options].some(o => o.value === sb)) $("#catBrand").value = sb; } }catch(e){}
    await catLoad(true);
    if(manual) toast("Каталог обновлён с сайта");
  } finally { CAT.busy = false; if(btn) btn.disabled = false; }
}
function catQuery(pg){ const q = new URLSearchParams({category: CAT.cat, brand: $("#catBrand").value, search: $("#catSearch").value.trim(), page: pg ?? CAT.page});
  if($("#catNoMen").checked) q.set("no_men", "1"); return q; }
function catFilterName(){
  const cat = CAT.cat ? ($("#catCats").selectedOptions[0] || {textContent: ""}).textContent.replace(/\s*·.*$/, "") : "";
  const br = $("#catBrand").value ? $("#catBrand").selectedOptions[0].textContent.replace(/\s*\(\d+\)$/, "") : "";
  const q = $("#catSearch").value.trim();
  return [br, cat, q && `«${q}»`].filter(Boolean).join(" · ") || "весь каталог";
}
function catCountUpd(){
  const t = CAT.total, n = CAT.items.length, c = $("#catCount"); if(!c) return;
  c.textContent = !n ? "" : t ? (n >= t || !CAT.more ? `Загружено всё: ${n} из ${t}` : `Загружено ${n} из ${t}, листайте вниз, подгрузится ещё`) : (CAT.more ? `Загружено ${n}, листайте вниз` : `Это конец каталога: ${n} шт.`);
}
async function catLoad(reset){
  if(!$("#catGrid") || (!reset && CAT.loading)) return;
  CAT.loading = true;
  try{
    $("#catAllF").textContent = `Скачать все: ${catFilterName()}`;
    if(reset){ CAT.page = 1; CAT.items = []; CAT.total = null; CAT.more = false; $("#catGrid").innerHTML = `<div class="empty">Загружаю товары с сайта…</div>`; }
    $("#catMore").classList.add("hidden");
    let r = null, er = "";
    try{ r = await fetchT("/api/woo/catalog?" + catQuery(), 45000); }catch(e){ er = e.name === "AbortError" ? "Сайт doninisklep.com долго не отвечает." : "Программа не ответила."; }
    if(!$("#catGrid")) return;
    if(!r || !r.products){ $("#catGrid").innerHTML = `<div class="empty">${esc(er || (r && r.detail) || "Сайт не подключён: очередь «Мой сайт» → «Настройки очереди».")}<br><button class="btn sm" style="margin-top:8px" id="catRetry">Ещё раз</button></div>`;
      $("#catRetry").onclick = () => catRefresh(true); return; }
    CAT.items = CAT.items.concat(r.products); if(r.total) CAT.total = r.total; CAT.more = !!r.more;
    $("#catMore").classList.toggle("hidden", !r.more);
    catRender();
  } finally { CAT.loading = false; catCountUpd(); }
}
function catRender(){
  const g = $("#catGrid"); if(!g) return;
  const hide = $("#catHide").checked, hideWas = $("#catHideWas").checked, noMen = $("#catNoMen").checked;
  const list = CAT.items.filter(p => !(hide && p.in_queue) && !(hideWas && p.was_added && !p.in_queue) && !(noMen && MEN_RE.test(p.name || "")));
  g.innerHTML = list.length ? list.map(p => { const d = CAT.done[p.id];
    return `<div class="ptile ${p.in_queue ? "done" : ""}" data-pid="${p.id}" title="${esc(p.name)}">
      ${d || p.in_queue ? `<span class="bdg">в очереди</span>` : p.was_added ? `<span class="bdg was" title="Уже добавляли раньше (сейчас в очереди нет: выставлен или убран)">добавляли${/^\d{4}-\d\d-\d\d$/.test(p.was_added) ? " " + p.was_added.slice(8, 10) + "." + p.was_added.slice(5, 7) : ""}</span>` : ""}
      <img loading="lazy" src="${esc(p.img)}" alt="">
      ${CAT.running.has(p.id) ? `<div class="ovl">Скачиваю…</div>` : d && Date.now() - d.t < 4000 ? `<div class="ovl ok">Добавлено в «${esc(d.line)}»</div>` : CAT.fail[p.id] ? `<div class="ovl er">Не скачалось, нажмите ещё раз</div>` : ""}
      <div class="pi"><b>${esc(p.brand || "")}</b> ${esc(p.size || "")}<br><span class="muted">${p.price ? esc(p.price) + " zł · " : ""}${p.photos} фото${p.sku ? " · " + esc(p.sku) : ""}</span></div></div>`; }).join("")
    : `<div class="empty">${$("#catBrand").value || $("#catSearch").value.trim() || hide ? `Ничего не найдено (${esc(catFilterName())}). <button class="btn sm" id="catReset">Сбросить фильтры</button>` : "В этой категории товаров нет"}</div>`;
  const rs = $("#catReset"); if(rs) rs.onclick = () => { $("#catBrand").value = ""; $("#catSearch").value = ""; $("#catHide").checked = false; store("catHide", ""); catLoad(true); };
}
async function catPull(ids){
  ids = ids.filter(id => !CAT.running.has(id)); if(!ids.length) return;
  ids.forEach(id => { CAT.running.add(id); delete CAT.fail[id]; }); catRender();
  toast(ids.length > 1 ? `Скачиваю ${ids.length} товаров…` : "Скачиваю в очередь…");
  const r = await act(() => post("/api/woo/pull_ids", {ids, line: $("#pullLine").value}));
  if(!r || r.ok === false){ if(r) toast(r.error, true); ids.forEach(id => CAT.running.delete(id)); catRender(); return; }
  setTimeout(pullStatus, 800);
}
async function catAllFiltered(){
  const b = $("#catAllF"), old = b.textContent; b.disabled = true; b.textContent = "Считаю товары…";
  let r; try{ r = await api("/api/woo/catalog_ids?" + catQuery()); }catch(e){ return toast(e.message, true); } finally { b.disabled = false; b.textContent = old; }
  const name = catFilterName();
  if(!r.total) return toast(`${name}: товаров с фото нет`);
  if(!r.new.length){ if(await confirmBox(`${name}: все ${r.total} уже в очереди`, "Скачать ещё раз? Будут вторые копии.", "Скачать ещё раз")) catPull(r.ids); return; }
  const skip = r.total - r.new.length;
  if(await confirmBox(`Скачать в очередь ${r.new.length} товаров?`, `${name}: ${r.total} товаров на сайте${skip ? `, ${skip} уже в очереди, их пропущу` : ""}.`, `Скачать ${r.new.length}`)) catPull(r.new);
}
async function pullStatus(){
  let st; try{ st = await (await fetch("/api/woo/pull/status")).json(); }catch(e){ return; }
  if(!$("#catGrid")) return;
  $("#pullStop").classList.toggle("hidden", !st.running);
  $("#pullInfo").textContent = st.running ? `скачиваю ${st.done} из ${st.total}${st.errors ? `, ошибок ${st.errors}` : ""}…` : (st.msg || "");
  let changed = false;
  for(const [id, line] of Object.entries(st.done_ids || {})){ const k = Number(id);
    if(CAT.running.has(k)){ CAT.running.delete(k); CAT.done[k] = {line, t: Date.now()}; changed = true; const it = CAT.items.find(x => x.id === k); if(it) it.in_queue = true; } }
  for(const id of st.failed_ids || []){ const k = Number(id); if(CAT.running.has(k)){ CAT.running.delete(k); CAT.fail[k] = 1; changed = true; toast("Товар не скачался: сайт не ответил. Нажмите ещё раз.", true); } }
  const pr = $("#catProg");
  if(st.running || CAT.running.size){ pr.classList.remove("hidden"); $("#catProgT").textContent = `Скачиваю в очередь: ${st.done} из ${st.total}${st.errors ? `, ошибок ${st.errors}` : ""}`;
    $("#catProgBar").style.width = (st.total ? Math.round(st.done / st.total * 100) : 5) + "%"; }
  else if(Object.keys(st.done_ids || {}).length){ pr.classList.remove("hidden");
    $("#catProgT").textContent = `Готово: добавлено ${Object.keys(st.done_ids).length} в «${[...new Set(Object.values(st.done_ids))].join("», «")}»${st.errors ? `, не скачалось ${st.errors}` : ""}`; $("#catProgBar").style.width = "100%"; }
  if(changed){ catRender(); setTimeout(catRender, 4200); refresh(); }
  if(!st.running && CAT.running.size){ CAT.running.clear(); catRender(); }
  if((st.running || CAT.running.size) && App.cur.id === "add") setTimeout(pullStatus, 1000);
}
