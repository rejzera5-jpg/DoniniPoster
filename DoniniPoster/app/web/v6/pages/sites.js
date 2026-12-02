// «Сайты и сценарии» 6.0. Слева список сайтов, справа выбранный сайт:
//  1) какие очереди сюда выставляются и ПО КАКОЙ ЗАПИСИ (своя очереди или общая сайта), в какую категорию сайта;
//  2) все записи сайта: для чего каждая, кто по ней выставляет, шаги обычными словами;
//  3) настройки сайта (сбоку).
// Правило выбора записи (как в программе): своя запись очереди → иначе общая запись сайта → иначе товар сюда не пойдёт.
const SI = {find: store("v6siteFind") || "", sel: store("v6siteSel") || "", full: {}, root: ""};
api("/api/app/paths").then(p => { SI.root = p.root; }).catch(() => {});
const TYPE_TXT = {ext: "в моём браузере (расширение)", plugin: "в программе, без браузера", scenario: "браузер программы, в фоне", manual: "в моём браузере"};
const CURRENCIES = ["", "EUR", "PLN", "RON", "HUF", "CZK"];
const scName = k => k === "default" ? "Общая запись сайта" : k === "__edit" ? "Исправление названия" : `Своя запись для «${(App.q(k) || {}).name || k}»`;
const siteQueues = () => App.boards().slice().sort((a, b) => (a.group !== "main") - (b.group !== "main") || a.name.localeCompare(b.name));
const recFor = (s, q) => s.scenarios[q.id] ? q.id : s.scenarios.default ? "default" : null;   // по какой записи пойдёт очередь
const needRec = (s, q) => q.sites.includes(s.id) && !recFor(s, q);

// шаги записи обычными словами
const PH = {"{title}": "название товара", "{body}": "описание товара", "{price}": "цену", "{size}": "размер", "{code}": "код товара", "{brand}": "бренд", "{model}": "модель телефона"};
function stepText(st){
  const l = st.label || "", v = String(st.value ?? "");
  if(st.action === "goto") return ["открыть", /^(открыть|страница)/i.test(l) ? l[0].toUpperCase() + l.slice(1) : `Открыть страницу${l ? " «" + l + "»" : ""}`, st.url || ""];
  if(st.action === "fill"){ const ph = Object.keys(PH).filter(k => v.includes(k)); return ["вписать", ph.length && v.trim() === ph.join(" ") ? `В поле «${l}» вписать ${ph.map(k => PH[k]).join(" и ")}` : `В поле «${l}» вписать «${v}»`, ""]; }
  if(st.action === "upload") return ["фото", "Загрузить фото товара", ""];
  if(st.action === "publish") return ["опубликовать", `Нажать «${l}», объявление публикуется`, ""];
  if(st.action === "check") return ["выбрать", `Отметить «${l}»`, st.optional ? "если есть на странице" : ""];
  if(["select", "selectText", "pick", "choose"].includes(st.action)) return ["выбрать", `Выбрать «${l}»${v && !/^\d+$/.test(v) ? ": " + v : ""}`, ""];
  if(st.action === "click") return ["нажать", `Нажать «${l}»`, st.optional ? "если есть на странице" : ""];
  if(st.action === "wait") return ["пауза", "Подождать", ""];
  return [st.action, l, ""];
}
// что выбирается на сайте по этой записи (категория, состояние, доставка…): галочки, списки и нажатия, кроме «Далее» и публикации
const NAV_RE = /dalej|nastavi|next|weiter|continue|tovább|pokrač|continuar|далее|zaczynam|^ok$|predaj|dodaj og|feladom|plaats|publi/i;
function recCategory(steps){
  const pi = pubIndex(steps);
  const cut = t => t.length > 38 ? t.slice(0, 36) + "…" : t;
  return (steps || []).filter((st, i) => i !== pi && st.label && !st.optional &&
      (["check", "select", "selectText", "pick", "choose"].includes(st.action) || (st.action === "click" && !NAV_RE.test(st.label))))
    .map(st => cut(st.label)).join(" › ");
}
// какой шаг публикует: отмеченный «Опубликовать», иначе (как в расширении) последняя кнопка записи
const PUBLISH_RE = /zveřejn|opublikuj|veröffentlich|anzeige aufgeben|plaats (je )?advertentie|plaatsen|predaj oglas|objavi oglas|подать объявление|опубликовать|feladás|hirdetés feladása|publicar|publică|publish|dodaj ogłoszenie/i;
function pubIndex(steps){
  steps = steps || [];
  const ff = steps.findIndex(x => x.action === "fill" || x.action === "upload");
  const p = steps.findIndex((x, k) => x.action === "publish" && !(ff >= 0 && k < ff)); if(p >= 0) return p;
  for(let k = steps.length - 1; k > ff && k >= steps.length - 3; k--) if(steps[k].action === "click" && PUBLISH_RE.test(steps[k].label || "")) return k;
  const last = steps.length - 1; return last > ff && steps[last] && steps[last].action === "click" ? last : -1;
}
const hasPublish = steps => pubIndex(steps) >= 0;

// ---------- список сайтов слева ----------
function siteListHtml(){
  const qs = siteQueues(), used = s => qs.some(q => q.sites.includes(s.id)), f = SI.find.trim().toLowerCase();
  const all = App.Q.sites.filter(s => s.type !== "plugin").sort((a, b) => (!a.enabled - !b.enabled) || (!used(a) - !used(b)) || a.name.localeCompare(b.name));
  const list = all.filter(s => !f || s.name.toLowerCase().includes(f) || (s.lang || "").toLowerCase() === f);
  return list.map(s => { const n = qs.filter(q => q.sites.includes(s.id)).length, need = qs.filter(q => needRec(s, q)).length;
    return `<button class="sl ${s.id === SI.sel ? "on" : ""} ${s.enabled ? "" : "off"}" data-sel="${s.id}"><i class="dot ${s.enabled ? "run" : ""}"></i>
      <span><b>${esc(s.name)}</b><small>${s.enabled ? "" : "выключен · "}${esc(s.lang || "")} · очередей: ${n}</small></span>${need ? `<em title="Нет записи для ${need} очередей">${need}</em>` : ""}</button>`; }).join("")
    || `<div class="small muted" style="padding:10px">Не найдено</div>`;
}

// ---------- выбранный сайт справа ----------
function siteDetailHtml(s){
  const full = SI.full[s.id], qs = siteQueues(), on = qs.filter(q => q.sites.includes(s.id)), off = qs.filter(q => !q.sites.includes(s.id));
  const steps = k => (full && full.scenarios[k]) || [];
  const cat = k => { const c = recCategory(steps(k)); return c ? `<div class="cat" title="Категория и что отмечается на сайте по этой записи">выбирается на сайте: ${esc(c)}</div>` : ""; };
  const recs = Object.entries(s.scenarios).filter(([, n]) => n).sort(([a], [b]) => (b === "default") - (a === "default"));
  const whoUses = k => k === "default" ? on.filter(q => !s.scenarios[q.id]) : on.filter(q => q.id === k);
  return `<div class="sdh">
      <div><h2>${esc(s.name)}</h2><div class="small muted">${esc((App.META.langs.find(l => l.code === s.lang) || {}).name || s.lang || "")} · ${esc(TYPE_TXT[s.type] || s.type)}${s.today ? ` · сегодня выставлено ${s.today}` : ""}</div></div>
      <span class="spacer"></span>
      <label class="sw" title="Выключенный сайт пропускается во всех очередях"><input type="checkbox" data-f="enabled" ${s.enabled ? "checked" : ""}><i></i><span>${s.enabled ? "сайт включён" : "сайт выключен"}</span></label>
      <button class="btn sm ${s.title_brand ? "go" : ""}" data-sa="brand" title="Писать бренд в название объявления на этом сайте">${s.title_brand ? "бренд в названии" : "без бренда в названии"}</button>
      <button class="btn sm" data-sa="login">Войти на сайт</button><button class="btn sm" data-sa="settings">${ic("gear")}Настройки сайта</button></div>
    ${s.enabled ? "" : `<div class="banner">Сайт выключен: сюда сейчас ничего не выставляется ни из одной очереди. Включите переключателем справа вверху.</div>`}
    <div class="rule small">Как выбирается запись: если у очереди есть <b>своя запись</b>, товар идёт по ней. Если своей нет, по <b>общей записи сайта</b>. Если нет ни той, ни другой, товар сюда не пойдёт.</div>

    <div class="sec"><div class="row"><h3>Что сюда выставляется и по какой записи</h3><span class="spacer"></span>
      ${off.length ? `<select class="sel" data-addq><option value="">+ Выставлять сюда ещё очередь…</option>${off.map(q => `<option value="${q.id}">${esc(q.name)}</option>`).join("")}</select>` : ""}</div>
      ${on.length ? `<table class="pt"><tr><th style="width:24%">Очередь</th><th>Товар пойдёт по записи</th><th style="width:330px"></th></tr>${on.map(q => { const k = recFor(s, q);
        return `<tr data-q="${q.id}"><td><a href="#" data-go="queue" data-p="${q.id}"><b>${esc(q.name)}</b></a><div class="small muted">ждут: ${q.waiting}</div></td>
          <td>${k ? `<span class="rk ${k === "default" ? "gen" : "own"}">${k === "default" ? "общая запись сайта" : "своя запись очереди"}</span> <span class="small muted">${s.scenarios[k]} шагов${full && !hasPublish(steps(k)) ? ", не отмечена кнопка «Опубликовать»" : ""}</span>${cat(k)}`
            : `<span class="rk no">записи нет, товары сюда не пойдут</span>`}</td>
          <td class="ra">${k ? `<button class="btn sm" data-steps="${k}">Шаги</button>` : ""}
            <button class="btn sm ${k ? "" : "go"}" data-recq="${q.id}">${s.scenarios[q.id] ? "Перезаписать свою" : k ? "Записать свою" : "Записать"}</button>
            <button class="btn sm ghost" data-offq="${q.id}" title="Не выставлять эту очередь на этот сайт">✕</button></td></tr>`; }).join("")}</table>`
        : `<div class="empty">Сюда пока не выставляется ни одна очередь. Выберите очередь в списке справа вверху.</div>`}
    </div>

    <div class="sec"><div class="row"><h3>Записи этого сайта</h3><span class="spacer"></span><button class="btn sm" data-sa="rec">Записать новую…</button></div>
      <div class="small muted" style="margin-bottom:8px">Запись: как программа выставляет объявление на этом сайте (какие страницы открыть, какую категорию выбрать, куда вписать название и цену). Записывается один раз.</div>
      ${recs.length ? `<div class="recs">${recs.map(([k, n]) => { const who = whoUses(k);
        return `<div class="rec"><div class="row"><b>${esc(scName(k))}</b><span class="spacer"></span>${full && !hasPublish(steps(k)) ? `<span class="tag warn">нет «Опубликовать»</span>` : ""}<span class="small muted">${n} шагов</span></div>
          ${cat(k)}
          <div class="small" style="margin-top:4px">${who.length ? `По ней выставляются: <b>${who.map(q => esc(q.name)).join(", ")}</b>` : `<span class="muted">${k === "default" ? "Сейчас по ней ничего не выставляется: у всех очередей этого сайта свои записи" : "Эта очередь сейчас не выставляется на этот сайт"}</span>`}</div>
          <div class="row" style="margin-top:8px"><button class="btn sm" data-steps="${k}">Шаги</button>${s.type === "scenario" ? `<button class="btn sm" data-test="${k}">Тест</button>` : ""}
            <button class="btn sm" data-rerec="${k}">Перезаписать</button><span class="spacer"></span><button class="btn sm ghost danger" data-delsc="${k}">Удалить</button></div></div>`; }).join("")}</div>`
        : `<div class="empty">Записей ещё нет. Нажмите «Войти на сайт», потом «Записать новую…» и один раз выставьте объявление вручную.</div>`}
    </div>`;
}

function drawSites(el, soft){
  if(!App.Q) return;
  const sites = App.Q.sites.filter(s => s.type !== "plugin");
  if(!sites.some(s => s.id === SI.sel)) SI.sel = (sites.find(s => s.enabled) || sites[0] || {}).id || "";
  const s = App.site(SI.sel);
  if(s && !SI.full[s.id]) api(`/api/site/${s.id}`).then(f => { SI.full[s.id] = f; drawSites(el); }).catch(() => {});
  const qs = siteQueues(), todo = sites.flatMap(x => qs.filter(q => needRec(x, q)).map(q => [x, q]));
  const plug = App.Q.sites.filter(x => x.type === "plugin");
  const h = `<div class="row"><h1>Сайты и сценарии</h1><span class="spacer"></span>
      <button class="btn" data-sa="folder">${ic("folder")}Где хранятся записи</button><button class="btn go" data-sa="new">${ic("plus")}Добавить сайт</button></div>
    ${todo.length ? `<div class="banner"><b>Нет записи, эти товары не пойдут:</b>${todo.map(([x, q]) => `<button class="btn sm warn" data-rec="${x.id}|${q.id}">${esc(x.name)} → ${esc(q.name)}: записать</button>`).join("")}</div>` : ""}
    <div class="smd"><div class="slist panel"><input class="search" id="siFind" placeholder="Найти сайт или страну (PL)" value="${esc(SI.find)}"><div id="siList">${siteListHtml()}</div></div>
      <div class="sdet panel pad">${s ? siteDetailHtml(s) : `<div class="empty">Выберите сайт слева</div>`}</div></div>
    ${plug.map(x => `<div class="panel pad row small" style="margin-top:10px"><b>${esc(x.name)}</b><span class="muted">очередь «Мой сайт»: загрузка в программе без браузера, запись не нужна.</span><span class="spacer"></span>
      <button class="btn sm" data-go="queue" data-p="site">Открыть «Мой сайт»</button></div>`).join("")}`;
  if(soft && (el.__h === h || document.querySelector(".drawer") || (document.activeElement && document.activeElement.matches("#main input, #main select")))) return;
  const sc = $(".sdet", el) ? $(".sdet", el).scrollTop : 0;
  el.innerHTML = h; el.__h = h;
  if($(".sdet", el)) $(".sdet", el).scrollTop = sc;
}
const reloadSite = async (id) => { delete SI.full[id]; await refresh(); drawSites($("#main")); };

async function sitesClick(e){
  const el = $("#main"), t = e.target;
  const sel = t.closest("[data-sel]"); if(sel){ SI.sel = sel.dataset.sel; store("v6siteSel", SI.sel); return drawSites(el); }
  const rb = t.closest("[data-rec]"); if(rb){ const [sid, qid] = rb.dataset.rec.split("|"); return recordModal(App.site(sid), qid); }
  const b = t.closest("[data-sa]"), s = App.site(SI.sel);
  if(b && b.dataset.sa === "new") return addSiteModal();
  if(b && b.dataset.sa === "folder") return post("/api/open_folder", {path: (SI.root || "") + "\\data\\sites"});
  if(!s) return;
  const pick = (a) => { const x = t.closest(`[${a}]`); return x ? x.getAttribute(a) : null; };
  let k;
  if((k = pick("data-steps")) !== null) return stepsModal(s.id, k);
  if((k = pick("data-recq")) !== null) return startRecord(s, k);
  if((k = pick("data-rerec")) !== null) return startRecord(s, k);
  if((k = pick("data-test")) !== null) return act(() => post(`/api/site/${s.id}/test`, {line: k}), "Тест запущен: программа заполнит форму и остановится перед «Опубликовать»");
  if((k = pick("data-offq")) !== null){ const q = App.q(k);
    if(await confirmBox(`Не выставлять «${q.name}» на ${s.name}?`, "Запись не удаляется, её можно будет снова использовать.", "Не выставлять"))
      if(await act(() => post(`/api/queue/${q.id}/edit`, {sites: q.sites.filter(x => x !== s.id)}), `${s.name}: больше не выставляем «${q.name}»`)) reloadSite(s.id);
    return; }
  if((k = pick("data-delsc")) !== null){
    const who = k === "default" ? siteQueues().filter(q => q.sites.includes(s.id) && !s.scenarios[q.id]) : [App.q(k)].filter(q => q && q.sites.includes(s.id));
    if(!(await confirmBox(`Удалить: ${scName(k)}?`, who.length ? `По ней сейчас выставляются: ${who.map(q => q.name).join(", ")}. ${k === "default" ? "Они перестанут выставляться сюда, пока не записать снова." : "Очередь перейдёт на общую запись сайта, если она есть."}` : "Сейчас по ней ничего не выставляется.", "Удалить запись", true))) return;
    const full = await api(`/api/site/${s.id}`); delete full.scenarios[k];
    if(await act(() => post(`/api/site/${s.id}`, {scenarios: full.scenarios}), "Запись удалена")) reloadSite(s.id);
    return; }
  if(!b) return;
  if(b.dataset.sa === "brand"){ if(await act(() => post(`/api/site/${s.id}`, {title_brand: !s.title_brand}), !s.title_brand ? `${s.name}: бренд пишется в название` : `${s.name}: без бренда в названии`)) reloadSite(s.id); }
  if(b.dataset.sa === "login") return siteLogin(s);
  if(b.dataset.sa === "rec") return recordModal(s, null);
  if(b.dataset.sa === "settings") return siteDrawer(s.id);
}
async function sitesChange(e){
  const t = e.target, s = App.site(SI.sel); if(!s) return;
  if(t.matches("[data-addq]")){ const q = App.q(t.value); if(!q) return;
    if(await act(() => post(`/api/queue/${q.id}/edit`, {sites: [...q.sites, s.id]}), `${s.name}: теперь выставляем «${q.name}»${recFor(s, q) ? " (по общей записи сайта)" : ""}`)){
      await reloadSite(s.id); if(!recFor(s, q)) recordModal(App.site(s.id), q.id); }
    return; }
  if(t.dataset.f === "enabled" && await act(() => post(`/api/site/${s.id}`, {enabled: t.checked}), t.checked ? `${s.name} включён` : `${s.name} выключен: туда ничего не выставляется`)) reloadSite(s.id);
}
async function siteLogin(s){
  if(s.type === "scenario") return act(() => post(`/api/site/${s.id}/open`), "Окно браузера программы открыто, войдите в аккаунт");
  if(!App.Q.ext_online) return toast("Расширение в браузере не отвечает", true);
  await ext({type: "openTab", url: s.start_url}); toast("Сайт открыт в браузере, войдите в аккаунт");
}

// ---------- настройки сайта (сбоку): только поля ----------
function siteDrawer(sid){
  const s = App.site(sid); if(!s) return;
  $$(".drawer").forEach(x => x.remove());
  const box = document.createElement("div"); box.className = "drawer"; document.body.appendChild(box);
  const close = () => { box.remove(); removeEventListener("keydown", k); drawSites($("#main")); };
  const k = e => { if(e.key === "Escape" && !document.querySelector(".ov:not(.hidden),.lb")) close(); };
  addEventListener("keydown", k);
  const num = (f, label, hint, extra = "") => `<label class="field">${label}<input type="number" data-f="${f}" value="${s[f] ?? ""}" ${extra}><small class="muted">${hint}</small></label>`;
  box.innerHTML = `<div class="dh"><h2>Настройки: ${esc(s.name)}</h2><span class="spacer"></span><button class="btn sm ghost" data-m="close">Закрыть</button></div>
    <div class="db">
      <div class="small muted" style="margin-bottom:6px">Поля сохраняются сразу, как только вы их поменяли.</div>
      <h3>Сайт</h3><div class="g2">
        <label class="field">Название<input data-f="name" value="${esc(s.name)}"></label>
        <label class="field">Адрес, с которого начинать<input data-f="start_url" value="${esc(s.start_url)}"></label>
        ${s.type === "plugin" ? "" : `<label class="field">Как выставлять<select data-f="type"><option value="ext" ${s.type === "ext" ? "selected" : ""}>в моём браузере, расширение (лучше)</option><option value="scenario" ${s.type === "scenario" ? "selected" : ""}>браузер программы, в фоне</option></select></label>`}
      </div>
      <h3>Текст и цена</h3><div class="g2">
        <label class="field">Язык текстов<select data-f="lang">${App.META.langs.map(l => `<option value="${l.code}" ${l.code === s.lang ? "selected" : ""}>${l.code}: ${esc(l.name)}</option>`).join("")}</select></label>
        <label class="field">Валюта<select data-f="currency">${CURRENCIES.map(c => `<option value="${c}" ${c === (s.currency || "") ? "selected" : ""}>${c || "по стране"}</option>`).join("")}</select></label>
        ${num("title_spaces", "Пробелов после названия", "некоторые сайты требуют", 'min="0" max="10"')}
        <label class="field checkline"><span><input type="checkbox" data-f="title_brand" ${s.title_brand ? "checked" : ""}> писать бренд в название</span></label>
      </div>
      <h3>Ограничения</h3><div class="g2">
        ${num("max_photos", "Максимум фото", "лишние фото не загружаются")}${num("daily_limit", "Объявлений в день, не больше", "пусто: без ограничения")}
        ${s.type === "scenario" ? num("min_interval_min", "Пауза между объявлениями, мин", "", 'step="0.5"') : ""}
        ${s.type === "scenario" ? `<label class="field checkline"><span><input type="checkbox" data-f="confirm_before_publish" ${s.confirm_before_publish ? "checked" : ""}> перед публикацией ждать моего нажатия</span></label>` : ""}
      </div>
    </div>
    <div class="df"><button class="btn danger" data-m="del">Удалить сайт</button><span class="spacer"></span><button class="btn" data-m="close">Закрыть</button></div>`;
  box.addEventListener("change", async e => {
    const f = e.target.dataset.f; if(!f) return;
    let v = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    if(e.target.type === "number") v = Number(String(v).replace(",", "."));
    if(await act(() => post(`/api/site/${s.id}`, {[f]: v}), "Сохранено")){ delete SI.full[s.id]; refresh(); }
  });
  box.addEventListener("click", async e => {
    const m = e.target.closest("[data-m]"); if(!m) return;
    if(m.dataset.m === "close") return close();
    if(m.dataset.m === "del"){ if(!(await confirmBox(`Удалить сайт ${s.name}?`, "Удалятся сайт и все его записи. Это не вернуть.", "Удалить сайт", true))) return;
      if(await act(() => api(`/api/site/${s.id}`, {method: "DELETE"}), "Сайт удалён")){ SI.sel = ""; await refresh(); close(); } }
  });
}

// ---------- запись сценария ----------
function recordModal(s, pre){
  const qs = App.boards().slice().sort((a, b) => (!a.sites.includes(s.id) - !b.sites.includes(s.id)) || a.name.localeCompare(b.name));
  const row = (id, name, note, cls) => `<button type="button" class="${cls || ""} ${id === (pre || "default") ? "on" : ""}" data-line="${esc(id)}" data-name="${esc(name.toLowerCase())}"><b>${esc(name)}</b><span>${note}</span></button>`;
  const usersGen = qs.filter(q => q.sites.includes(s.id) && !s.scenarios[q.id]).map(q => q.name);
  const list = row("default", "Общая запись сайта", (s.scenarios.default ? `есть (${s.scenarios.default} шагов), перезаписать. ` : "") + (usersGen.length ? `по ней пойдут: ${usersGen.join(", ")}` : "для очередей без своей записи"))
    + qs.map(q => row(q.id, `Своя для «${q.name}»`, s.scenarios[q.id] ? `есть (${s.scenarios[q.id]} шагов), перезаписать`
        : q.sites.includes(s.id) ? (s.scenarios.default ? "сейчас идёт по общей записи; своя нужна, если другая категория на сайте" : "записи нет, товары не пойдут") : "очередь сюда пока не выставляется",
        q.sites.includes(s.id) && !s.scenarios[q.id] && !s.scenarios.default ? "need" : "")).join("");
  const ov = modal(`<h2>Записать: ${esc(s.name)}</h2>
    <div class="small muted">Общая запись подходит всем очередям. Своя запись нужна, если товары этой очереди на сайте идут в другую категорию.</div>
    <input class="search" id="rcFind" placeholder="Найти очередь" style="width:100%;margin-top:10px">
    <div class="qpick rcl" id="rcList">${list}</div>
    <ol class="small muted" style="padding-left:18px;margin:12px 0 0;display:grid;gap:3px"><li>Откроется сайт с тёмной панелью Donini.</li><li>Выставляйте объявление как обычно: категория, галочки, город, кликами.</li>
      <li>Название, описание, цена, размер, код: кликните в поле сайта, потом на панели кнопку «Название» (и т.д.).</li><li>Фото: просто кнопка загрузки фото на сайте.</li>
      <li>Перед публикацией на панели «Следующий клик = Опубликовать», потом кнопка сайта: она запомнится, но не нажмётся. Затем «Готово».</li></ol>
    <div class="acts"><button class="btn" data-x>Отмена</button><button class="btn go" id="rcGo">Начать запись</button></div>`);
  let line = pre || "default";
  const lst = $("#rcList", ov), lbl = () => { const c = lst.querySelector("button.on"); $("#rcGo", ov).textContent = `Начать запись: ${c ? c.querySelector("b").textContent : "общая"}`; };
  lst.onclick = e => { const b = e.target.closest("button"); if(!b) return; lst.querySelectorAll(".on").forEach(x => x.classList.remove("on")); b.classList.add("on"); line = b.dataset.line; lbl(); };
  lst.ondblclick = e => { if(e.target.closest("button")) $("#rcGo", ov).click(); };
  $("#rcFind", ov).oninput = e => { const f = e.target.value.trim().toLowerCase(); lst.querySelectorAll("button").forEach(b => { b.style.display = !f || b.dataset.name.includes(f) ? "" : "none"; }); };
  lbl(); const cur = lst.querySelector(".on"); if(cur) setTimeout(() => cur.scrollIntoView({block: "nearest"}), 0);
  $("#rcGo", ov).onclick = () => { ov.remove(); startRecord(s, line); };
}
async function startRecord(s, line){
  if(s.type === "scenario") return act(() => post(`/api/site/${s.id}/record`, {line}), "Открываю сайт для записи (до минуты)…");
  if(!App.Q.ext_online) return toast("Расширение в браузере не отвечает, запись невозможна", true);
  const r = await ext({type: "record", site: s.id, line: line || "default"}, 30000);
  (!r || r.ok === false) ? toast((r && r.error) || "Не получилось начать запись", true) : toast("Запись началась в браузере. В конце нажмите «Готово» на тёмной панели");
  delete SI.full[s.id];
}
// шаги записи: что делает каждый шаг, обычными словами; можно поменять вписываемый текст или удалить шаг
async function stepsModal(siteId, line){
  const site = await api(`/api/site/${siteId}`), steps = site.scenarios[line] || [];
  const ov = modal("", "wide"), box = $(".modal", ov);
  const keep = () => $$("input[data-i]", box).forEach(i => steps[+i.dataset.i].value = i.value);
  const draw = () => { const c = recCategory(steps);
    box.innerHTML = `<h2>${esc(site.name)}: ${esc(scName(line))}</h2>
    <div class="small muted">${c ? `Выбирается на сайте: <b>${esc(c)}</b>. ` : ""}Так программа выставляет объявление, шаг за шагом. Можно поменять вписываемый текст или удалить лишний шаг.
      Подставляется само: {title} название, {body} описание, {price} цена, {size} размер, {code} код.</div>
    <ol class="steps">${steps.map((st, i) => { const pub = i === pubIndex(steps); let [tag, txt, note] = stepText(st);
      if(pub && st.action !== "publish"){ tag = "опубликовать"; txt = `Нажать «${st.label || "кнопку"}», объявление публикуется`; }
      return `<li class="${pub ? "pub" : ""}"><span class="n">${i + 1}</span><span class="tag ${pub ? "ok" : ""}">${esc(tag)}</span>
        <div><div>${esc(txt)}</div>${note ? `<div class="small muted">${esc(note)}</div>` : ""}
          ${st.action === "fill" ? `<input class="cell" data-i="${i}" value="${esc(st.value)}" title="Что вписывается">` : ""}</div>
        <button class="btn sm ghost" data-del="${i}" title="Удалить шаг">✕</button></li>`; }).join("")}</ol>
    ${hasPublish(steps) ? "" : `<div class="banner">В записи не отмечена кнопка «Опубликовать»: объявление заполнится, но не опубликуется. Перезапишите и в конце нажмите «Следующий клик = Опубликовать».</div>`}
    <div class="acts"><button class="btn" data-x>Закрыть</button><button class="btn go" id="stSave">Сохранить шаги</button></div>`;
    $("#stSave", box).onclick = async () => { keep(); site.scenarios[line] = steps; if(await act(() => post(`/api/site/${siteId}`, {scenarios: site.scenarios}), "Шаги сохранены")){ ov.remove(); reloadSite(siteId); } }; };
  box.addEventListener("click", e => { const d = e.target.closest("[data-del]"); if(!d) return; keep(); steps.splice(+d.dataset.del, 1); draw(); });
  draw();
}
function addSiteModal(){
  const ov = modal(`<h2>Новый сайт</h2>
    <div class="g3" style="grid-template-columns:1fr 1fr">
      <label class="field">Название<input id="nsName" placeholder="Bazos.cz"></label><label class="field">Адрес сайта<input id="nsUrl" placeholder="https://www.bazos.cz/"></label>
      <label class="field">Язык текстов<select id="nsLang">${App.META.langs.map(l => `<option value="${l.code}">${l.code}: ${esc(l.name)}</option>`).join("")}</select></label>
      <label class="field">Как выставлять<select id="nsType"><option value="ext">в моём браузере, расширение (лучше)</option><option value="scenario">браузер программы, в фоне</option></select></label></div>
    <div class="small muted">Дальше: «Войти на сайт» и «Записать новую…» один раз.</div>
    <div class="acts"><button class="btn" data-x>Отмена</button><button class="btn go" id="nsGo">Добавить сайт</button></div>`);
  $("#nsName", ov).focus();
  $("#nsGo", ov).onclick = async () => {
    const r = await act(() => post("/api/site_new", {name: $("#nsName", ov).value, start_url: $("#nsUrl", ov).value, lang: $("#nsLang", ov).value, type: $("#nsType", ov).value}));
    if(r){ ov.remove(); SI.sel = r.id; store("v6siteSel", r.id); await refresh(); drawSites($("#main")); toast("Сайт добавлен. Дальше: «Войти на сайт» и «Записать новую…»"); }
  };
}

App.page({id: "sites", title: "Сайты", icon: "globe", order: 4,
  badge: Q => ({n: Q.sites.filter(s => s.type !== "plugin" && App.boards().some(q => needRec(s, q))).length, err: true}),
  tabs: [
    {id: "sites", title: "Сайты и сценарии",
      render(el, param){ if(param) { SI.sel = param; store("v6siteSel", param); }
        el.onclick = sitesClick; el.onchange = sitesChange;
        el.oninput = e => { if(e.target.id === "siFind"){ SI.find = e.target.value; store("v6siteFind", SI.find); $("#siList").innerHTML = siteListHtml(); } };
        drawSites(el); },
      refresh(el){ drawSites(el, true); }},
    {id: "edits", title: "Исправить объявления", render(el){ drawEdits(el); }},
    {id: "acc", title: "Аккаунты и входящие", legacy: "acc"},
  ]});
