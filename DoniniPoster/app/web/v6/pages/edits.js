// «Исправить объявления» 6.0: поменять название в уже выставленных объявлениях. Порядок шагов сверху вниз:
// 1) что найти (сайты, даты, слово) → 2) на что поменять → 3) проверить список → 4) запустить. Команды те же: /api/edit/*.
const ED = {prev: null, t: null, st: null};
const ymd = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const edBody = () => ({sites: $$("[data-es]").filter(c => c.checked).map(c => c.dataset.es), date: $("#edDate").value, date_to: $("#edDateTo").value,
  find: $("#edFind").value, replace: $("#edRepl").value, keep_title: $("#edKeep").checked});

function drawEdits(el){
  const sites = App.Q.sites.filter(s => s.type === "ext" || s.type === "manual");
  const chosen = (() => { try{ return JSON.parse(store("v6edSites")) || null; }catch(e){ return null; } })();
  el.innerHTML = `<div class="row"><h1>Исправить объявления</h1><span class="spacer"></span><span id="edStatus" class="small"></span></div>
    <div class="small muted" style="margin:6px 0 14px;max-width:900px">Программа сама откроет каждое уже выставленное объявление и поменяет в нём название. Один раз на каждый сайт нужно записать, как исправлять. Очередь в это время не останавливается.</div>
    <div class="ed">
      <div class="panel pad"><div class="stp"><b>1</b>Что исправить</div>
        <div class="field">На каких сайтах</div>
        <div class="checks">${sites.map(s => `<label><input type="checkbox" data-es="${esc(s.id)}" ${(chosen ? chosen.includes(s.id) : /vatera/.test(s.id)) ? "checked" : ""}>${esc(s.name)}</label>`).join("")}</div>
        <div class="g3" style="grid-template-columns:1fr 1fr;margin-top:6px">
          <label class="field">Выставлены с<input id="edDate" type="date" value="${ymd(new Date(Date.now() - 86400000))}"></label>
          <label class="field">по<input id="edDateTo" type="date" value="${ymd(new Date())}"></label></div>
        <label class="field">В названии есть (слово или фраза)<input id="edFind" value="${esc(store("edFind") || "Női és férfi bőr táska hátizsák")}"></label>
      </div>
      <div class="panel pad"><div class="stp"><b>2</b>На что поменять</div>
        <label class="field">Новое название<input id="edRepl" value="${esc(store("edRepl") || "")}" placeholder="пусто: просто убрать слово из шага 1 (например бренд)"></label>
        <label class="small" style="display:flex;gap:6px;margin-top:4px"><input type="checkbox" id="edKeep"> название не менять, только сделать то, что в записи исправления (например «Płeć → Damskie» на OLX.pl)</label>
        <div class="small muted" id="edWhat" style="margin-top:10px"></div>
      </div>
    </div>
    <div class="panel pad" style="margin-top:12px"><div class="row"><div class="stp" style="margin:0"><b>3</b>Что исправится</div><span class="spacer"></span><button class="btn sm" id="edPrevBtn">Обновить список</button></div>
      <div id="edPrev" style="margin-top:10px"></div></div>
    <div class="panel pad" style="margin-top:12px"><div class="stp"><b>4</b>Запустить</div>
      <div class="row">
        <button class="btn" data-e="test" title="Исправит первое объявление на каждом сайте и остановится перед «Сохранить»: нажмёте сами">Проверить на одном</button>
        <button class="btn go" data-e="start">${ic("play")}Исправить все</button>
        <button class="btn" data-e="run" title="Только исправления, без очереди: новые объявления в это время не выставляются">Только исправить, без очереди</button>
        <button class="btn" data-e="pause" id="edPause">${ic("pause")}Пауза</button>
        <span class="spacer"></span><button class="btn danger" data-e="cancel">Отменить исправление</button></div>
      <div class="small muted" style="margin-top:8px">«Исправить все» ставит объявления в работу: они исправляются вперемешку с очередью. «Только исправить» проходит по ним подряд и новые объявления не выставляет.</div></div>`;
  const what = () => { const f = $("#edFind").value.trim(), r = $("#edRepl").value.trim();
    $("#edWhat").innerHTML = $("#edKeep").checked ? "Название останется как есть." : r ? `Название станет: <b>${esc(r)}</b> (код товара останется)` : f ? `Из названия уберётся: <b>${esc(f)}</b>` : `<span style="color:var(--brass)">Впишите новое название или слово, которое убрать</span>`; };
  el.oninput = e => { if(e.target.id === "edFind" || e.target.id === "edRepl"){ store(e.target.id, e.target.value); what(); clearTimeout(ED.t); ED.t = setTimeout(edPreview, 500); } };
  el.onchange = e => { if(e.target.matches("[data-es]")) store("v6edSites", JSON.stringify(edBody().sites)); if(e.target.matches("[data-es], #edDate, #edDateTo, #edKeep")){ what(); edPreview(); } };
  el.onclick = async e => {
    if(e.target.closest("#edPrevBtn")) return edPreview();
    const b = e.target.closest("[data-e]"); if(b) return edAct(b.dataset.e);
    const sv = e.target.closest("[data-esave]"); if(sv) return act(() => post("/api/edit/site", {site: sv.dataset.esave, edit_url: $(`[data-eurl="${sv.dataset.esave}"]`).value}), "Сохранено");
    const rc = e.target.closest("[data-erec]"); if(rc) return edRecord(rc.dataset.erec);
  };
  what(); edPreview();
}
async function edPreview(){
  if(!$("#edPrev")) return;
  try{ ED.prev = await post("/api/edit/preview", edBody()); }catch(e){ return; }
  if(!$("#edPrev")) return;
  $("#edPrev").innerHTML = ED.prev.sites.length ? ED.prev.sites.map(x => `<div class="edsite">
      <div class="row"><b style="font-size:14.5px">${esc(x.name)}: ${x.count} объявлений</b>
        ${x.edit_steps ? `<span class="rk gen">исправление записано (${x.edit_steps} шагов)</span>` : `<span class="rk no">исправление не записано</span>`}
        <span class="spacer"></span><button class="btn sm ${x.edit_steps ? "" : "go"}" data-erec="${esc(x.site)}">${x.edit_steps ? "Перезаписать исправление" : "Записать исправление"}</button></div>
      ${x.no_id ? `<div class="small" style="color:var(--brass);margin-top:4px">У ${x.no_id} нет номера объявления: программа найдёт их по коду через поиск, если так записано.</div>` : ""}
      <div class="row" style="align-items:flex-end"><label class="field" style="flex:1">Страница, где исправлять ({ad_id} номер объявления, {code} код товара)
        <input data-eurl="${esc(x.site)}" value="${esc(x.edit_url || "")}" placeholder="${x.site === "vatera" ? "https://www.vatera.hu/item/mod/?id={ad_id}" : "страница «Мои объявления», где есть поиск"}"></label>
        <button class="btn" data-esave="${esc(x.site)}" style="margin-bottom:10px">Сохранить</button></div>
      ${x.samples.some(s => s.title) ? `<div class="small muted">Например: ${x.samples.slice(0, 3).map(s => `<br>${esc(s.code)}: «${esc(s.title)}»`).join("")}</div>` : ""}</div>`).join("")
    : `<div class="empty">Нет выставленных объявлений за эти даты на выбранных сайтах${!$("#edRepl").value.trim() && $("#edFind").value.trim() ? ` со словом «${esc($("#edFind").value.trim())}»` : ""}.</div>`;
  edStatus();
}
async function edStatus(){
  let r; try{ r = await api("/api/edit/status"); }catch(e){ return; }
  ED.st = r;
  const el = $("#edStatus"); if(!el) return;
  el.innerHTML = (r.left ? `<b>Осталось исправить: ${r.left}</b>${r.errors ? `, <span style="color:var(--err)">с ошибкой: ${r.errors}</span>` : ""} · исправлено: ${r.done}${r.paused ? ` · <span style="color:var(--brass)">на паузе</span>` : ""}${r.run ? ` · <span style="color:var(--acc)">только исправления</span>` : ""}`
    : (r.done ? `<span style="color:var(--acc)">Исправлено: ${r.done}</span>` : "")) +
    (r.manual && r.manual.length ? `<br><span style="color:var(--brass)">Исправить вручную (нет номера объявления): ${esc(r.manual.join(", "))}</span>` : "");
  const p = $("#edPause"); if(p) p.innerHTML = r.paused ? `${ic("play")}Продолжить` : `${ic("pause")}Пауза`;
}
function edRecord(sid){
  post("/api/edit/site", {site: sid, edit_url: $(`[data-eurl="${sid}"]`).value}).catch(() => {});
  const ov = modal(`<h2>Записать исправление: ${esc(App.siteName(sid))}</h2>
    <ol class="small muted" style="padding-left:18px;display:grid;gap:4px"><li>Откроется одно из выставленных объявлений (или страница из поля).</li>
      <li>Откройте редактирование, кликните в поле названия, очистите его и нажмите кнопку «Название» на панели Donini.</li>
      <li>«Следующий клик = Опубликовать», потом кнопка «Сохранить» на сайте, затем «Готово».</li><li>Если объявление нужно сначала найти, впишите код кнопкой «Код» в поиск.</li></ol>
    <div class="acts"><button class="btn" data-x>Отмена</button><button class="btn go" id="erGo">Начать запись</button></div>`);
  $("#erGo", ov).onclick = async () => { ov.remove(); const r = await ext({type: "record", site: sid, line: "__edit"}, 30000);
    (!r || r.ok === false) ? toast((r && r.error) || "Расширение не ответило", true) : toast("Запись началась в браузере"); };
}
async function edAct(a){
  if(a === "pause"){ const r = await api("/api/edit/status"); await act(() => post("/api/edit/pause", {paused: !r.paused})); return edStatus(); }
  if(a === "run"){ const r = await act(() => post("/api/edit/run")); if(r && r.ok === false) toast(r.error, true); else if(r) toast(`Исправляю ${r.count} объявлений, новые не выставляются`); return edStatus(); }
  if(a === "cancel"){ if(!(await confirmBox("Отменить исправление?", "Все задания исправления снимутся. Объявления останутся как есть.", "Отменить исправление", true))) return; await act(() => post("/api/edit/cancel"), "Исправление отменено"); return edStatus(); }
  const keep = $("#edKeep").checked, f = $("#edFind").value.trim(), r = $("#edRepl").value.trim();
  if(!keep && !r && !f) return toast("Впишите новое название или слово, которое убрать", true);
  if(a === "start"){
    await edPreview(); const n = ED.prev ? ED.prev.sites.reduce((s, x) => s + x.count, 0) : 0;
    if(!n) return toast("Не найдено объявлений для исправления", true);
    if(!(await confirmBox(`Исправить ${n} объявлений?`, keep ? "Название не меняется, только то, что в записи исправления." : r ? `Новое название: «${r}».` : `Из названия уберётся «${f}».`, `Исправить ${n}`))) return;
    await act(() => post("/api/edit/start", edBody()), x => `В работе: ${x.count}. Исправления идут, пока работает очередь`);
  }
  if(a === "test"){
    const x = await act(() => post("/api/edit/start", {...edBody(), test: true}));
    if(x) modal(`<h2>Проверка на одном</h2><div class="muted">Программа откроет первое объявление (по одному на каждый выбранный сайт), впишет новое название и <b>остановится перед сохранением</b>.
      Проверьте, что это то объявление и название новое, и нажмите подсвеченную кнопку сами. Пока вы не нажмёте, следующий товар очереди ждёт.</div><div class="acts"><button class="btn go" data-x>Понятно</button></div>`);
  }
  edStatus();
}
setInterval(() => { if(App.cur.id === "sites" && App.cur.tab === "edits") edStatus(); }, 8000);
