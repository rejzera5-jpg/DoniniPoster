// «Аккаунты»: сайты → аккаунты → карточка с данными входа, статистикой и лентой входящих.
// Тот же файл работает и в мобильной версии (/m), там ACC_MOBILE = true.
const ACC_ALL = "__all";
let ACC = null, ACC_CUR = {site: store("acc_site") || ACC_ALL, acct: +store("acc_acct") || null, filter: "all", view: "sites"};
const ACC_ST = {ok: ["ok", "Работает"], open: ["ok", "Профиль открыт"], off: ["off", "Не подключён"], bad: ["bad", "Нужно внимание"]};
const ACC_VIA_MAIL = "Через почту (код из письма)";
const ACC_VIA = ["Google", "Почта и пароль", ACC_VIA_MAIL, "Логин и пароль", "Facebook", "Apple"];
// сайты, где вход без пароля: вписываешь почту → сайт присылает код или ссылку в письме
const accSiteMailLogin = (s) => !!(s && (s.email_login || /wallapop/i.test((s.match || "") + " " + (s.name || "") + " " + (s.url || ""))));
const accDefVia = (s) => accSiteMailLogin(s) ? ACC_VIA_MAIL : "Google";
const accIsMailLogin = (a) => !!a && a.via === ACC_VIA_MAIL;
const accMobile = () => !!window.ACC_MOBILE;

PAGES.acc = { show(){ accLoad(); }, refresh(){ accLoad(true); } };

async function accLoad(quiet){
  try{ ACC = await api("/api/accounts"); }catch(e){ if(!quiet) toast(e.message, true); return; }
  accBadge();
  if(page !== "acc") return;
  if(quiet && (editing($("#page-acc")) || document.querySelector(".ov"))) return;
  accDraw();
}
const accSite = (id) => id === ACC_ALL ? {id, name: "Все входящие", color: "#e5484d", ink: "#fff", letter: "✉"}
  : ACC.sites.find(s => s.id === id) || {id, name: id, color: "#3a3441", ink: "#efe9e2", letter: "?"};
const accById = (id) => ACC.accounts.find(a => a.id === id);
const accUnread = (fn) => ACC.messages.filter(m => m.new && fn(m)).length;
const accFav = (s, sz=32) => `<span class="afav" style="background:${esc(s.color)};color:${esc(s.ink)};width:${sz}px;height:${sz}px">${esc(s.letter)}</span>`;
const accDot = (n) => n ? `<i class="rdot" title="Непрочитанные: ${n}"></i>` : "";
function accWhen(ts){
  const d = new Date(ts * 1000), now = new Date();
  const hm = d.toLocaleTimeString("ru-RU", {hour: "2-digit", minute: "2-digit"});
  return {hm, day: d.toDateString() === now.toDateString() ? "Сегодня"
    : d.toDateString() === new Date(now - 864e5).toDateString() ? "Вчера" : d.toLocaleDateString("ru-RU", {day: "numeric", month: "long"})};
}
function accAgo(ts){
  if(!ts) return "—";
  const m = Math.round((Date.now() / 1000 - ts) / 60);
  return m < 1 ? "только что" : m < 60 ? m + " мин назад" : m < 1440 ? Math.round(m / 60) + " ч назад" : Math.round(m / 1440) + " дн назад";
}
function accBadge(){
  const n = ACC ? accUnread(() => true) : 0, b = $("#nAcc");
  if(b){ b.textContent = n; b.classList.toggle("hidden", !n); }
  if(accMobile()) document.title = (n ? `(${n}) ` : "") + "Аккаунты";
}

// ---------- отрисовка ----------
function accDraw(){
  const root = $("#page-acc");
  if(ACC_CUR.site !== ACC_ALL && !ACC.sites.some(s => s.id === ACC_CUR.site)) ACC_CUR.site = ACC_ALL;
  if(ACC_CUR.site !== ACC_ALL){
    const list = ACC.accounts.filter(a => a.site === ACC_CUR.site);
    if(!list.some(a => a.id === ACC_CUR.acct)) ACC_CUR.acct = (list[0] || {}).id || null;
  }
  store("acc_site", ACC_CUR.site || ""); store("acc_acct", ACC_CUR.acct || "");
  const q = (($("#accQ") || {}).value || "").toLowerCase();
  const all = ACC_CUR.site === ACC_ALL, totalU = accUnread(() => true);
  root.dataset.view = ACC_CUR.view;
  root.innerHTML = `<div class="accgrid ${all ? "allmode" : ""}">
    <section class="acol">
      <div class="ahead"><h2>Сайты</h2><span class="spacer"></span>
        ${accMobile() ? "" : `<button class="sm ghost" id="accPhone" title="Аккаунты на телефоне">📱</button>`}<button class="sm" id="accAddSite" title="Добавить сайт">＋ Сайт</button></div>
      <div class="ascroll">
        <button class="asite all ${all ? "on" : ""}" data-site="${ACC_ALL}"><span class="fwrap">${accFav(accSite(ACC_ALL))}${accDot(totalU)}</span>
          <div><b>Все входящие</b><span>все сайты и аккаунты</span></div>${totalU ? `<span class="acnt">${totalU}</span>` : ""}</button>
        <div class="asep"></div>
        ${ACC.sites.map(s => {
        const n = ACC.accounts.filter(a => a.site === s.id).length, u = accUnread(m => m.site === s.id);
        return `<button class="asite ${s.id === ACC_CUR.site ? "on" : ""}" data-site="${esc(s.id)}"><span class="fwrap">${accFav(s)}${accDot(u)}</span>
          <div><b>${esc(s.name)}</b><span>${n ? n + " акк." : "нет аккаунтов"}</span></div>${u ? `<span class="acnt">${u}</span>` : ""}</button>`; }).join("")}
      </div>
      <div class="ahint small muted">Красная точка — есть непрочитанные сообщения.</div>
    </section>
    <section class="acol">
      <div class="ahead"><button class="sm ghost aback" data-view="sites">‹ Сайты</button><h2>${esc(accSite(ACC_CUR.site).name)}</h2><span class="spacer"></span>
        ${all ? `<button class="sm" id="accBulk">⇪ Добавить много аккаунтов</button>` : `<button class="sm ghost" id="accEditSite" title="Настройки сайта">⚙</button><button class="sm" id="accBulk" title="Добавить много аккаунтов списком">⇪ Списком</button><button class="sm primary" id="accAdd">＋ Аккаунт</button>`}</div>
      ${all ? "" : `<div style="padding:0 10px 8px"><input id="accQ" placeholder="Поиск: имя, почта, телефон" value="${esc(q)}" style="width:100%"></div>`}
      <div class="ascroll" id="accList"></div>
    </section>
    <section class="acol adetail" id="accDetail"></section>
  </div>`;
  if(all){ accDrawAll(); return; }
  accDrawList(); accDrawDetail();
  $("#accQ").oninput = accDrawList;
}

function accDrawList(){
  const q = $("#accQ").value.toLowerCase();
  const list = ACC.accounts.filter(a => a.site === ACC_CUR.site && (a.name + a.login + a.phone + a.note).toLowerCase().includes(q));
  $("#accList").innerHTML = list.length ? list.map(a => {
    const u = accUnread(m => m.acct === a.id), [c, t] = ACC_ST[a.status] || ACC_ST.off, st = (ACC.stats || {})[a.id] || {};
    const qn = (a.queues || []).map(id => (ACC.queues.find(x => x.id === id) || {}).name).filter(Boolean);
    return `<button class="aacct ${a.id === ACC_CUR.acct ? "on" : ""}" data-acct="${a.id}">
      <div class="top">${accDot(u)}<span class="name">${esc(a.name || "Без названия")}</span>${u ? `<span class="acnt">${u}</span>` : ""}<span class="ast ${c}">${t}</span></div>
      <div class="lrow"><span class="login">${esc(a.login || "логин не указан")}</span>
        <span class="aquick ${a.logged ? "in" : ""}" data-quick="${a.id}" role="button" tabindex="0" title="${a.logged ? "Открыть сайт — вход уже выполнен" : "Войти один раз — дальше будет открываться со входом"}">${a.logged ? "🌐 Открыть" : "🔑 Войти"}</span></div>
      <div class="tags">${qn.length ? `<span class="badge q">🗂 ${esc(qn.join(", "))}</span>` : ""}${st.posted_today ? `<span class="badge ok">сегодня выставлено: ${st.posted_today}</span>` : ""}${a.note ? `<span class="badge">${esc(a.note)}</span>` : ""}</div></button>`; }).join("")
    : `<div class="aempty">${q ? "Ничего не найдено." : `На этом сайте пока нет аккаунтов.<br><button class="primary" data-add>＋ Добавить аккаунт</button><br><button data-bulk>⇪ Добавить сразу много</button>`}</div>`;
}

function accMsg(m, showAcct){
  const w = accWhen(m.ts), src = accSite(m.site), a = accById(m.acct);
  const canReply = !!m.link || (src.url && !src.mail);
  return `<div class="amsg ${m.new ? "new" : ""}" data-msg="${m.id}">${accFav(src, 30)}<div class="body">
    <div class="row" style="gap:8px">${m.new ? `<i class="rdot"></i>` : ""}<span class="from">${esc(m.from)}</span>
      ${showAcct && a ? `<span class="badge acc" data-goto="${a.id}" title="Открыть аккаунт">${esc(src.name)} · ${esc(a.name)}</span>` : ""}
      ${showAcct === "mail" || !showAcct || !a ? "" : `<span class="badge to" title="На какую почту пришло">✉ ${esc(a.login)}</span>`}
      <span class="time">${w.hm}</span></div>
    ${m.subject ? `<div class="subj">${esc(m.subject)}</div>` : ""}<p>${esc(m.text)}</p>
    ${m.code ? `<div class="aotp"><span class="digits">${esc(m.code)}</span><button class="sm" data-copy="${esc(m.code.replace(/\D/g, ""))}">Копировать код</button></div>` : ""}
    ${!m.code && canReply ? `<div class="areply"><button class="sm go" data-reply="${m.id}">↩ Ответить</button>
      ${(ACC.replies || []).map((r, i) => `<button class="sm qr" data-qr="${i}" data-for="${m.id}" title="Скопировать и открыть переписку">${esc(r.length > 34 ? r.slice(0, 32) + "…" : r)}</button>`).join("")}</div>` : ""}
  </div></div>`;
}
function accFeed(ms, showAcct){
  let day = "", out = "";
  ms.forEach(m => { const w = accWhen(m.ts); if(w.day !== day){ out += `<div class="aday">${w.day}</div>`; day = w.day; } out += accMsg(m, showAcct); });
  return out;
}
function accFilterBar(extra=""){
  return `<div class="seg">${[["all", "Все"], ["new", "Новые"], ["codes", "Коды"]].map(([k, l]) => `<button class="${ACC_CUR.filter === k ? "on" : ""}" data-f="${k}">${l}</button>`).join("")}</div>${extra}`;
}
function accFiltered(ms){
  if(ACC_CUR.filter === "new") ms = ms.filter(m => m.new);
  if(ACC_CUR.filter === "codes") ms = ms.filter(m => m.code);
  return ms;
}

// «Все входящие»: одна лента со всех сайтов и аккаунтов
// группировка «По почтам»: на какую почту пришло → внутри письма с отметкой сайта и аккаунта
let ACC_GROUP = store("acc_group") || "mail";
const ACC_OPEN = new Set();
function accByMail(ms){
  const groups = new Map();
  ms.forEach(m => {
    const a = accById(m.acct), key = a && a.login ? a.login.toLowerCase() : "—";
    const g = groups.get(key) || {login: a && a.login ? a.login : "Почта не определена", msgs: [], sites: new Set()};
    g.msgs.push(m); g.sites.add(m.site); groups.set(key, g);
  });
  return [...groups.entries()].map(([k, g]) => ({key: k, ...g, unread: g.msgs.filter(m => m.new).length, last: Math.max(...g.msgs.map(m => m.ts))}))
    .sort((x, y) => (y.unread > 0) - (x.unread > 0) || y.last - x.last);
}
function accDrawAll(){
  $("#accList").innerHTML = "";
  const ms = accFiltered(ACC.messages), u = accUnread(() => true);
  const conn = ACC.accounts.filter(a => a.has_app_pass || a.fwd).length;
  let body;
  if(!ms.length) body = `<div class="aempty">${conn ? "Сообщений пока нет. Новые появятся здесь сами." : "Подключите почты кнопкой «📬 Подключить все почты» — тогда здесь появятся письма, коды и сообщения клиентов."}</div>`;
  else if(ACC_GROUP === "mail") body = accByMail(ms).map(g => {
    if(g.unread) ACC_OPEN.add(g.key);  // открыта, пока вы её не свернёте — даже после прочтения
    const open = ACC_OPEN.has(g.key);
    return `<details class="agroup ${g.unread ? "unread" : ""}" data-gkey="${esc(g.key)}" ${open ? "open" : ""}><summary>
        ${g.unread ? `<i class="rdot"></i>` : `<i class="gdot"></i>`}<b class="gmail">${esc(g.login)}</b>
        <span class="gsites">${[...g.sites].map(s => accFav(accSite(s), 20)).join("")}</span>
        <span class="spacer"></span>${g.unread ? `<span class="acnt">${g.unread} нов.</span>` : ""}<span class="muted small">${g.msgs.length} · ${accAgo(g.last)}</span></summary>
      <div class="gbody">${accFeed(g.msgs, "mail")}</div></details>`; }).join("");
  else body = accFeed(ms, true);
  $("#accDetail").innerHTML = `
    <div class="aback-row"><button class="sm ghost aback" data-view="sites">‹ Сайты</button></div>
    <div class="afeedbar top"><h1>Все входящие</h1><span class="muted small">${ACC.accounts.length} аккаунтов · ${conn} почт подключено</span><span class="spacer"></span>
      <button class="sm primary" data-wizard>📬 Подключить все почты</button><button class="sm" data-bulk>⇪ Добавить много аккаунтов</button></div>
    <div class="afeedbar" style="padding-top:0">
      <div class="seg"><button class="${ACC_GROUP === "mail" ? "on" : ""}" data-group="mail">По почтам</button><button class="${ACC_GROUP === "feed" ? "on" : ""}" data-group="feed">Лентой</button></div>
      ${accFilterBar(`<span class="spacer"></span>${u ? `<button class="sm" data-readall="all">Прочитать все</button>` : ""}<button class="sm" data-check="all">Проверить сейчас</button><button class="sm ghost" data-replies>✎ Ответы</button>`)}</div>
    <div class="afeed">${body}</div>`;
  $$("#accDetail details.agroup").forEach(d => d.addEventListener("toggle", () => { d.open ? ACC_OPEN.add(d.dataset.gkey) : ACC_OPEN.delete(d.dataset.gkey); }));
}

function accDrawDetail(){
  const box = $("#accDetail"), a = accById(ACC_CUR.acct);
  if(!a){ box.innerHTML = `<div class="aempty" style="margin:auto">Выберите аккаунт или добавьте новый.</div>`; return; }
  const s = accSite(a.site), [c, t] = ACC_ST[a.status] || ACC_ST.off, st = (ACC.stats || {})[a.id] || {};
  const ms = accFiltered(ACC.messages.filter(m => m.acct === a.id));
  const qn = (a.queues || []).map(id => (ACC.queues.find(x => x.id === id) || {}).name).filter(Boolean);
  const cred = (k, v, copy, extra="") => `<div class="acred"><div><small>${k}</small><span>${v ? esc(v) : `<i class="muted">не указан</i>`}</span></div>${extra}${copy && v ? `<button class="sm ghost" data-copy="${esc(copy)}">Копировать</button>` : ""}</div>`;
  const mailOk = a.has_app_pass || a.fwd;
  const setup = !mailOk ? `<div class="asetup"><b>Сообщения сюда пока не приходят.</b>
      <span>Подключите почту этого аккаунта — тогда здесь появятся письма, коды и сообщения клиентов (${esc(s.name)} присылает их на почту).</span>
      <button class="primary sm" data-mail>Подключить почту</button></div>` : "";
  box.innerHTML = `
    <div class="aback-row"><button class="sm ghost aback" data-view="accts">‹ ${esc(s.name)}</button></div>
    <div class="aid">
      <div class="row">${accFav(s, 42)}<div style="min-width:0"><h1>${esc(a.name || "Без названия")}</h1><div class="muted small">${esc(s.name)}${a.via ? " · вход через " + esc(a.via) : ""}</div></div>
        <span class="spacer"></span><span class="ast ${c}">${t}</span></div>
      ${a.last_error ? `<div class="aerr">${esc(a.last_error)}</div>` : ""}
      <div class="astats">
        <div><b>${st.posted_today || 0}</b><span>выставлено сегодня</span></div>
        <div><b>${st.posted_7d || 0}</b><span>за 7 дней</span></div>
        <div><b>${st.posted_total || 0}</b><span>всего</span></div>
        <div><b>${st.msgs_7d || 0}</b><span>сообщений за 7 дней</span></div>
        <div><b class="sm">${accAgo(st.last_msg)}</b><span>последнее сообщение</span></div>
      </div>
      <div class="acreds">
        ${cred("Логин / почта", a.login, a.login)}
        ${accIsMailLogin(a) && !a.has_pass ? cred("Вход", "без пароля — код придёт на почту", "") : cred("Пароль", a.has_pass ? "••••••••" : "", "", a.has_pass ? `<button class="sm ghost" data-secret>Копировать</button>` : "")}
        ${cred("Телефон", a.phone, a.phone)}
        ${cred("Очереди", qn.join(", "), "", `<button class="sm ghost" data-edit>Выбрать</button>`)}
      </div>
      <div class="row" style="margin-top:12px">
        <button class="go" data-open>${a.logged ? "🌐 Открыть " + esc(s.name) + " (вход выполнен)" : "🔑 Войти на " + esc(s.name) + " один раз"}</button>
        ${a.logged ? `<button class="ghost sm" data-logged="0" title="Если сайт попросил войти заново">Выкинуло из аккаунта?</button>` : ""}
        <button data-mail>${a.fwd ? "✉ Почта: пересылка работает" : a.has_app_pass ? "✉ Почта подключена" : a.fwd_set ? "✉ Пересылка: ждём первое письмо" : "✉ Подключить почту"}</button>
        <span class="spacer"></span><button class="ghost" data-edit>Изменить</button><button class="ghost danger" data-del>Удалить</button>
      </div>
    </div>
    ${setup}
    <div class="afeedbar"><b>Входящие</b><span class="muted small">${a.last_check ? "проверено " + accAgo(a.last_check) : ""}</span><span class="spacer"></span>
      ${accFilterBar(`${accUnread(m => m.acct === a.id) ? `<button class="sm" data-readall>Прочитать все</button>` : ""}${a.has_app_pass ? `<button class="sm" data-check>Проверить сейчас</button>` : mailOk || a.fwd_set ? `<button class="sm" data-check="all">Проверить сейчас</button>` : ""}`)}</div>
    <div class="afeed">${ms.length ? accFeed(ms, false) : `<div class="aempty">${ACC_CUR.filter === "all" ? "Сообщений пока нет. Новые появятся здесь сами." : "Здесь пусто."}</div>`}</div>`;
}

// ---------- действия ----------
document.addEventListener("click", async e => {
  const root = $("#page-acc"); if(!root || !root.contains(e.target)) return;
  const t = e.target.closest("[data-group],[data-wizard],[data-quick],[data-logged],[data-goto],[data-reply],[data-qr],[data-site],[data-acct],[data-view],[data-f],[data-copy],[data-secret],[data-open],[data-mail],[data-edit],[data-del],[data-check],[data-readall],[data-add],[data-bulk],[data-replies],[data-msg],#accAddSite,#accEditSite,#accAdd,#accBulk,#accPhone");
  if(!t) return;
  const a = accById(ACC_CUR.acct);
  if(t.dataset.group){ ACC_GROUP = t.dataset.group; store("acc_group", ACC_GROUP); accDrawAll(); }
  else if(t.dataset.wizard !== undefined){ accWizard(); }
  else if(t.dataset.quick){ e.stopPropagation(); accOpen(accById(+t.dataset.quick)); }
  else if(t.dataset.logged !== undefined){ await act(() => post("/api/accounts/save", {id: a.id, logged: t.dataset.logged === "1"}), t.dataset.logged === "1" ? "Готово — дальше этот аккаунт будет открываться уже со входом" : "Отмечено: нужен вход"); accLoad(); }
  else if(t.dataset.goto){ const g = accById(+t.dataset.goto); ACC_CUR.site = g.site; ACC_CUR.acct = g.id; ACC_CUR.view = "detail"; accDraw(); }
  else if(t.dataset.reply){ accReply(+t.dataset.reply); }
  else if(t.dataset.qr !== undefined){ const txt = ACC.replies[+t.dataset.qr]; accCopy(t, txt, true); toast("Ответ скопирован — вставьте его в переписке (Ctrl+V)"); accReply(+t.dataset.for); }
  else if(t.dataset.site){ ACC_CUR.site = t.dataset.site; ACC_CUR.acct = null; ACC_CUR.view = t.dataset.site === ACC_ALL ? "detail" : "accts"; ACC_CUR.filter = "all"; accDraw(); }
  else if(t.dataset.acct){ ACC_CUR.acct = +t.dataset.acct; ACC_CUR.view = "detail"; ACC_CUR.filter = "all"; accDraw(); }
  else if(t.dataset.view){ ACC_CUR.view = t.dataset.view; root.dataset.view = t.dataset.view; scrollTo(0, 0); }
  else if(t.dataset.f){ ACC_CUR.filter = t.dataset.f; ACC_CUR.site === ACC_ALL ? accDrawAll() : accDrawDetail(); }
  else if(t.dataset.copy !== undefined){ accCopy(t, t.dataset.copy); }
  else if(t.dataset.secret !== undefined){ const r = await act(() => post("/api/accounts/secret", {id: a.id})); if(r) accCopy(t, r.value); }
  else if(t.dataset.open !== undefined){ accOpen(a); }
  else if(t.dataset.mail !== undefined){ /@(gmail|googlemail)\.com$/i.test(a.login || "") && !a.has_app_pass ? accWizard(a.login) : accMailDialog(a); }
  else if(t.dataset.edit !== undefined){ accDialog(a); }
  else if(t.dataset.add !== undefined || t.id === "accAdd"){ accDialog(null); }
  else if(t.dataset.bulk !== undefined || t.id === "accBulk"){ accBulkDialog(); }
  else if(t.dataset.replies !== undefined){ accRepliesDialog(); }
  else if(t.dataset.del !== undefined){
    if(await choose("Удалить аккаунт?", `«${a.name}» и все его сообщения будут удалены из программы. На самом сайте аккаунт останется.`, [["del", "Удалить", "danger"], ["", "Отмена"]]) !== "del") return;
    await act(() => post("/api/accounts/delete", {id: a.id}), "Аккаунт удалён"); ACC_CUR.acct = null; ACC_CUR.view = "accts"; accLoad();
  }
  else if(t.dataset.check !== undefined){ t.disabled = true; t.textContent = "Проверяю…";
    const r = await act(() => post("/api/accounts/check", {id: t.dataset.check === "all" ? null : a.id}));
    if(r) toast(r.new ? `Новых сообщений: ${r.new}` : "Новых сообщений нет"); accLoad(); }
  else if(t.dataset.readall !== undefined){ await act(() => post("/api/accounts/read", t.dataset.readall === "all" ? {all: true} : {acct: a.id})); accLoad(); }
  else if(t.dataset.msg){ const m = ACC.messages.find(x => x.id === +t.dataset.msg); if(m && m.new){ m.new = false; post("/api/accounts/read", {ids: [m.id]}).catch(() => {}); accDraw(); accBadge(); } }
  else if(t.id === "accAddSite"){ accSiteDialog(null); }
  else if(t.id === "accEditSite"){ accSiteDialog(accSite(ACC_CUR.site)); }
  else if(t.id === "accPhone"){ accPhoneDialog(); }
});

function accCopy(btn, v, quiet){
  const done = () => { if(quiet) return; const o = btn.textContent; btn.textContent = "Скопировано"; btn.classList.add("copied"); setTimeout(() => { btn.textContent = o; btn.classList.remove("copied"); }, 1400); };
  (navigator.clipboard ? navigator.clipboard.writeText(v) : Promise.reject()).then(done).catch(() => {
    const ta = document.createElement("textarea"); ta.value = v; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); done(); });
}
async function accOpen(a, url){
  if(accMobile()){ openUrl(url || accSite(a.site).url || "about:blank"); return; }
  const r = await act(() => post("/api/accounts/open", {id: a.id, url: url || ""}), a.logged ? `Открываю ${accSite(a.site).name} — «${a.name}»` : "");
  if(r && !a.logged) accFirstLogin(a);
  accLoad(true);
}
// первый вход: у каждого аккаунта свой профиль браузера — после входа сайт запоминает его, и дальше открывается уже со входом
function accFirstLogin(a){
  const s = accSite(a.site);
  if(accIsMailLogin(a)) return accMailLogin(a);
  if(a.login) accCopy(document.createElement("b"), a.login, true);
  const ov = modal(`<div class="mh"><h3>🔑 Войдите в «${esc(a.name)}» один раз</h3>${closeX}</div>
    <div class="small" style="line-height:1.7">Открылось отдельное окно браузера только для этого аккаунта. Войдите в нём на ${esc(s.name)}${a.via ? " (" + esc(a.via) + ")" : ""}.
      Окно запомнит вход — в следующий раз кнопка «🌐 Открыть» сразу откроет сайт уже со входом. Другие аккаунты не смешиваются.</div>
    <div class="acreds" style="margin-top:0">
      <div class="acred"><div><small>Логин / почта (уже скопирован)</small><span>${esc(a.login || "—")}</span></div>${a.login ? `<button class="sm ghost" data-c="login">Копировать</button>` : ""}</div>
      <div class="acred"><div><small>Пароль</small><span>${a.has_pass ? "••••••••" : "не сохранён"}</span></div>${a.has_pass ? `<button class="sm ghost" data-c="pass">Копировать</button>` : ""}</div>
    </div>
    ${a.has_app_pass ? `<div class="small muted">Если сайт пришлёт код — он появится в «Все входящие» через 1–2 минуты (или нажмите там «Проверить сейчас»).</div>` : ""}
    <div class="row"><button class="ghost" data-x>Позже</button><span class="spacer"></span><button class="primary" id="flDone">✓ Я вошёл</button></div>`);
  ov.addEventListener("click", async e => {
    const b = e.target.closest("[data-c]"); if(!b) return;
    if(b.dataset.c === "login") accCopy(b, a.login);
    else { const r = await act(() => post("/api/accounts/secret", {id: a.id})); if(r) accCopy(b, r.value); }
  });
  $("#flDone", ov).onclick = async () => { await act(() => post("/api/accounts/save", {id: a.id, logged: true}), "Готово — дальше этот аккаунт будет открываться уже со входом"); ov.remove(); accLoad(); };
}
// вход через почту: вписываем почту на сайте, программа сама ждёт письмо и показывает код (или открывает ссылку входа в окне аккаунта)
function accMailLogin(a){
  const s = accSite(a.site), since = Date.now() / 1000;
  if(a.login) accCopy(document.createElement("b"), a.login, true);
  const ov = modal(`<div class="mh"><h3>✉ Вход в «${esc(a.name)}» через почту</h3>${closeX}</div>
    <div class="small" style="line-height:1.7">Открылось окно браузера этого аккаунта. На ${esc(s.name)} выберите вход по почте и вставьте адрес (уже скопирован, Ctrl+V).
      Пароль не нужен — ${esc(s.name)} пришлёт письмо с кодом или ссылкой. Программа сама найдёт это письмо.</div>
    <div class="acreds" style="margin-top:0">
      <div class="acred"><div><small>Почта (уже скопирована)</small><span>${esc(a.login || "—")}</span></div>${a.login ? `<button class="sm ghost" data-c="login">Копировать</button>` : ""}</div>
      <div class="acred"><div><small>Код из письма</small><span id="mlCode" style="font-size:20px;letter-spacing:2px">ждём письмо…</span></div><button class="sm ghost" id="mlCopy" disabled>Копировать</button></div>
    </div>
    <div class="small muted" id="mlState">Проверяю почту каждые 15 секунд…</div>
    <div class="row"><button class="ghost" data-x>Позже</button><button class="ghost" id="mlNow">Проверить сейчас</button><span class="spacer"></span><button class="primary" id="flDone">✓ Я вошёл</button></div>`);
  let code = "", link = "", busy = false, stop = false, tries = 0;
  const check = async () => {
    if(stop || busy || !document.body.contains(ov)) { stop = true; return; }
    busy = true; tries++;
    try{
      const r = await post("/api/accounts/login_code", {id: a.id, since});
      if(!r.mail_ok) $("#mlState", ov).innerHTML = `Почта этого аккаунта не подключена — программа не видит письма. Откройте письмо от ${esc(s.name)} сами, или нажмите «Позже» и подключите почту (✉ Подключить почту).`;
      else if(r.found){
        if(r.code && r.code !== code){ code = r.code; $("#mlCode", ov).textContent = code; $("#mlCopy", ov).disabled = false; accCopy(document.createElement("b"), code.replace(/\D/g, ""), true);
          $("#mlState", ov).textContent = `Пришёл код (${r.subject || s.name}) — уже скопирован, вставьте его на сайте (Ctrl+V).`; }
        if(r.link && r.link !== link){ link = r.link;
          await act(() => post("/api/accounts/open", {id: a.id, url: link}));
          $("#mlState", ov).textContent = "Пришла ссылка для входа — открыл её в окне этого аккаунта. Если вошли — нажмите «Я вошёл»."; }
        if(!r.code && !r.link) $("#mlState", ov).textContent = "Письмо есть, но кода в нём не нашёл — откройте его во «Все входящие».";
      } else $("#mlState", ov).textContent = `Письма пока нет (проверок: ${tries}). Проверяю каждые 15 секунд…`;
    }catch(e){ $("#mlState", ov).textContent = "Не удалось проверить почту: " + e.message; }
    busy = false;
    if(tries >= 40) { stop = true; $("#mlState", ov).textContent += " Перестал ждать — нажмите «Проверить сейчас»."; }
  };
  const timer = setInterval(() => { if(stop) clearInterval(timer); else check(); }, 15000);
  setTimeout(check, 8000);
  $("#mlNow", ov).onclick = () => { stop = false; tries = 0; check(); };
  $("#mlCopy", ov).onclick = (e) => accCopy(e.target, code.replace(/\D/g, ""));
  ov.addEventListener("click", e => { const b = e.target.closest("[data-c]"); if(b) accCopy(b, a.login); });
  $("#flDone", ov).onclick = async () => { stop = true; await act(() => post("/api/accounts/save", {id: a.id, logged: true}), "Готово — дальше этот аккаунт будет открываться уже со входом"); ov.remove(); accLoad(); };
}
// «Ответить»: открыть переписку из письма (или страницу сообщений сайта) в профиле этого аккаунта
function accReply(mid){
  const m = ACC.messages.find(x => x.id === mid); if(!m) return;
  const a = accById(m.acct); if(!a) return;
  if(m.new){ m.new = false; post("/api/accounts/read", {ids: [m.id]}).catch(() => {}); }
  accOpen(a, m.link || accSite(a.site).url);
}

// ---------- окна ----------
function accQueuesPick(sel){
  if(!ACC.queues.length) return `<div class="small muted">Очередей пока нет.</div>`;
  return `<div class="checks">${ACC.queues.map(q => `<label><input type="checkbox" class="fQ" value="${esc(q.id)}" ${(sel || []).includes(q.id) ? "checked" : ""}> ${esc(q.name)}</label>`).join("")}</div>`;
}
const accQueuesGet = (ov) => $$(".fQ", ov).filter(x => x.checked).map(x => x.value);

function accDialog(a){
  const s = accSite(a ? a.site : ACC_CUR.site);
  const ov = modal(`<div class="mh"><h3>${a ? "Изменить аккаунт" : "Новый аккаунт на " + esc(s.name)}</h3>${closeX}</div>
    <label class="field">Название — чтобы отличать аккаунты<input id="fName" value="${esc(a ? a.name : "")}" placeholder="Например: Donini — главный"></label>
    <div class="grid2" style="gap:10px">
      <label class="field">Логин или почта<input id="fLogin" value="${esc(a ? a.login : "")}" placeholder="donini.pl@gmail.com"></label>
      <label class="field">Как входите на сайт<select id="fVia">${ACC_VIA.map(v => `<option ${(a ? a.via || accDefVia(s) : accDefVia(s)) === v ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label class="field">Пароль ${a && a.has_pass ? "(пусто — не менять)" : ""}<input id="fPass" type="password" autocomplete="new-password" placeholder="хранится зашифрованным"></label>
      <label class="field">Телефон<input id="fPhone" value="${esc(a ? a.phone : "")}" placeholder="+48 …"></label>
    </div>
    <label class="field">Прокси (необязательно)<input id="fProxy" value="${esc(a ? a.proxy : "")}" placeholder="ip:port"></label>
    <label class="field">Заметка<input id="fNote" value="${esc(a ? a.note : "")}" placeholder="Для чего этот аккаунт"></label>
    <div class="field">С каких очередей выставлять на этом аккаунте${accQueuesPick(a ? a.queues : [])}</div>
    ${!a ? `<label class="check small"><input type="checkbox" id="fMail" checked> После сохранения подключить почту, чтобы видеть сообщения</label>` : ""}
    <div class="row"><span class="spacer"></span><button data-x>Отмена</button><button class="primary" id="fSave">${a ? "Сохранить" : "Добавить аккаунт"}</button></div>`);
  $("#fName", ov).focus();
  const viaSync = () => { const m = $("#fVia", ov).value === ACC_VIA_MAIL; $("#fPass", ov).placeholder = m ? "не нужен — код придёт на почту" : "хранится зашифрованным"; };
  $("#fVia", ov).onchange = viaSync; viaSync();
  $("#fSave", ov).onclick = async () => {
    const body = {id: a ? a.id : null, site: s.id, name: $("#fName", ov).value || $("#fLogin", ov).value, login: $("#fLogin", ov).value,
      via: $("#fVia", ov).value, phone: $("#fPhone", ov).value, proxy: $("#fProxy", ov).value, note: $("#fNote", ov).value, queues: accQueuesGet(ov)};
    if($("#fPass", ov).value) body.pass = $("#fPass", ov).value;
    const r = await act(() => post("/api/accounts/save", body), a ? "Сохранено" : "Аккаунт добавлен"); if(!r) return;
    const wantMail = !a && $("#fMail", ov) && $("#fMail", ov).checked && body.login.includes("@");
    ov.remove(); ACC_CUR.acct = r.id; ACC_CUR.view = "detail"; await accLoad();
    if(wantMail) accMailDialog(accById(r.id));
  };
}

function accBulkDialog(){
  const cur = ACC_CUR.site !== ACC_ALL ? ACC_CUR.site : (ACC.sites[0] || {}).id;
  const ov = modal(`<div class="mh"><h3>Добавить много аккаунтов сразу</h3>${closeX}</div>
    <label class="field">На какой сайт<select id="bSite">${ACC.sites.map(x => `<option value="${esc(x.id)}" ${x.id === cur ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select></label>
    <div class="small muted" style="line-height:1.6">Каждый аккаунт — с новой строки, порядок колонок:<br>
      <b>почта ; пароль ; телефон ; прокси ; название ; пароль приложения</b><br>
      Обязательна только почта, остальное можно пропустить (оставьте пустым между «;»). Можно вставить прямо из Excel / Google Таблиц — колонки в том же порядке.
      Если указать <b>пароль приложения</b> Gmail — почта подключится сразу, и сообщения начнут приходить.</div>
    <textarea id="bText" rows="9" placeholder="donini1@gmail.com;Haslo123;+48 512 000 001;;Donini 1;abcdefghijklmnop&#10;donini2@gmail.com;Haslo456&#10;donini3@gmail.com:Haslo789"></textarea>
    <div class="bprev" id="bPrev"></div>
    <div class="grid2" style="gap:10px">
      <label class="field">Как входите на сайт<select id="bVia">${ACC_VIA.map(v => `<option ${v === (accSiteMailLogin(accSite(cur)) ? ACC_VIA_MAIL : "Почта и пароль") ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label class="field">Заметка для всех<input id="bNote" placeholder="например: Резерв"></label>
    </div>
    <div class="field">Очереди для всех${accQueuesPick([])}</div>
    <div class="row"><span class="spacer"></span><button data-x>Отмена</button><button class="primary" id="bSave">Добавить</button></div>`, "wide");
  // предпросмотр: как программа поняла строки (то же правило, что на сервере)
  const parse = (txt) => txt.split(/\n/).map(x => x.trim()).filter(x => x && !x.startsWith("#")).map(l => {
    let p = l.split(/\s*[;|\t]\s*/); if(p.length === 1 && (l.match(/:/g) || []).length === 1) p = l.split(":");
    return {login: p[0] || "", pass: !!p[1], phone: p[2] || "", name: p[4] || (p[0] || "").split("@")[0], app: !!p[5]};
  });
  const prev = () => {
    const rows = parse($("#bText", ov).value), site = $("#bSite", ov).value;
    const dup = (r) => ACC.accounts.some(a => a.site === site && a.login.toLowerCase() === r.login.toLowerCase());
    $("#bPrev", ov).innerHTML = rows.length ? `<table><tr><th>Название</th><th>Почта / логин</th><th>Пароль</th><th>Телефон</th><th>Почта подкл.</th><th></th></tr>
      ${rows.slice(0, 60).map(r => `<tr class="${dup(r) ? "dup" : ""}"><td>${esc(r.name)}</td><td>${esc(r.login)}</td><td>${r.pass ? "✓" : "—"}</td><td>${esc(r.phone) || "—"}</td><td>${r.app ? "✓" : "—"}</td>
        <td class="small">${dup(r) ? "уже есть" : !r.login.includes("@") && r.login.length < 3 ? "странная строка" : ""}</td></tr>`).join("")}</table>
      <div class="small" style="margin-top:6px">Будет добавлено: <b>${rows.filter(r => !dup(r)).length}</b>${rows.some(dup) ? ` · пропущу (уже есть): ${rows.filter(dup).length}` : ""}</div>` : "";
    $("#bSave", ov).textContent = rows.length ? `Добавить ${rows.filter(r => !dup(r)).length}` : "Добавить";
  };
  $("#bText", ov).oninput = prev;
  $("#bSite", ov).onchange = () => { $("#bVia", ov).value = accSiteMailLogin(accSite($("#bSite", ov).value)) ? ACC_VIA_MAIL : "Почта и пароль"; prev(); }; $("#bText", ov).focus();
  $("#bSave", ov).onclick = async () => {
    const site = $("#bSite", ov).value;
    const r = await act(() => post("/api/accounts/bulk", {site, text: $("#bText", ov).value, via: $("#bVia", ov).value, note: $("#bNote", ov).value, queues: accQueuesGet(ov)}));
    if(!r) return;
    toast(`Добавлено аккаунтов: ${r.added}` + (r.mail ? ` · почт подключено: ${r.mail}` : "") + (r.skipped ? ` · уже были: ${r.skipped}` : ""));
    ov.remove(); ACC_CUR.site = site; ACC_CUR.acct = null; ACC_CUR.view = "accts"; accLoad(); if(r.mail) setTimeout(() => accLoad(true), 10000);
  };
}

// ---------- «Подключить все почты»: все Gmail пересылают письма в одну главную почту (без двухэтапной проверки) ----------
const accIsGmail = (l) => /@(gmail|googlemail)\.com$/i.test(l || "");
const accNorm = (l) => { let [u, d] = String(l || "").toLowerCase().split("@"); u = (u || "").split("+")[0]; if(/^(gmail|googlemail)\.com$/.test(d)){ u = u.replace(/\./g, ""); d = "gmail.com"; } return u + "@" + d; };
function accGmails(){
  const main = ACC.main_box ? accNorm(ACC.main_box.login) : "";
  const map = new Map();
  ACC.accounts.filter(a => accIsGmail(a.login)).forEach(a => {
    const n = accNorm(a.login); if(n === main) return;
    const g = map.get(n) || {login: a.login, n, accts: [], fwd: false, set: false, app: false};
    g.accts.push(a); g.fwd = g.fwd || a.fwd; g.set = g.set || a.fwd_set; g.app = g.app || a.has_app_pass; map.set(n, g);
  });
  return [...map.values()].sort((x, y) => (x.fwd || x.app) - (y.fwd || y.app) || x.login.localeCompare(y.login));
}
function accWizard(focus){
  const ov = modal(`<div id="wzBody"></div>`, "wide");
  const draw = () => {
    if(!document.body.contains(ov)){ clearInterval(timer); return; }
    const main = ACC.main_box, mainAcc = main && accById(main.id), mainOk = mainAcc && mainAcc.has_app_pass && mainAcc.status !== "bad";
    const list = accGmails(), done = list.filter(g => g.fwd || g.app).length;
    const codeFor = (g) => ACC.messages.find(m => m.fwd && m.code && g.accts.some(a => a.id === m.acct));
    $("#wzBody", ov).innerHTML = `<div class="mh"><h3>📬 Подключить все почты</h3>${closeX}</div>
      <div class="small" style="line-height:1.6">Все Gmail пересылают письма в <b>одну главную почту</b>. Программа читает только её и сама раскладывает письма:
        по каждой почте и по каждому сайту. Двухэтапная проверка нужна только у главной почты (если это Gmail) — у остальных не нужна.</div>

      <div class="wzstep ${mainOk ? "ok" : ""}"><div class="wzn">1</div><div style="flex:1;min-width:0">
        <b>Главная почта</b> ${mainOk ? `<span class="ok">✓ ${esc(main.login)} — подключена</span> <button class="sm ghost" id="wzMainChange">Сменить</button>` : ""}
        <div id="wzMainForm" class="${mainOk ? "hidden" : ""}">
          <div class="small muted" style="margin:4px 0 8px;line-height:1.7">
            <b>Gmail (советую):</b> заведите одну главную Gmail → включите в ней <a href="#" data-url="https://myaccount.google.com/signinoptions/twosv">двухэтапную проверку</a>
            → создайте <a href="#" data-url="https://myaccount.google.com/apppasswords">пароль приложения</a> (название «Donini») → впишите ниже адрес и эти 16 букв.<br>
            <b>Или без двухэтапной:</b> ящик на wp.pl / GMX с включённым IMAP и обычным паролем.</div>
          <div class="row"><input id="wzLogin" placeholder="donini.inbox@gmail.com" value="${esc(main ? main.login : "")}" style="flex:1;min-width:200px">
            <input id="wzPass" type="password" placeholder="пароль приложения (16 букв) или пароль почты" style="flex:1;min-width:160px" autocomplete="new-password">
            <button class="primary" id="wzMainSave">Подключить</button></div>
          ${mainAcc && mainAcc.last_error ? `<div class="aerr">${esc(mainAcc.last_error)}</div>` : ""}
        </div></div></div>

      <div class="wzstep ${list.length && done === list.length ? "ok" : ""} ${mainOk ? "" : "dim"}"><div class="wzn">2</div><div style="flex:1;min-width:0">
        <div class="row"><b>Включить пересылку в каждой Gmail</b><span class="spacer"></span><span class="wzprog">${done} из ${list.length}</span></div>
        <div class="pbar"><i style="width:${list.length ? Math.round(done / list.length * 100) : 0}%"></i></div>
        <details class="small wzhow" ${done ? "" : "open"}><summary>Что нажимать в Gmail (1 минута на почту)</summary><ol class="steps">
          <li>Нажмите «Открыть пересылку» — откроется окно этой почты сразу на нужной странице (адрес главной почты уже скопирован).</li>
          <li>«Добавить адрес пересылки» → вставьте (Ctrl+V) → «Далее» → «Продолжить».</li>
          <li>Google пришлёт код на главную почту — он появится <b>здесь, в строке этой почты</b>. Скопируйте и вставьте в Gmail → «Подтвердить».</li>
          <li>Выберите «Пересылать копии входящих сообщений на …» → внизу «Сохранить изменения». Нажмите здесь «✓ Готово».</li></ol></details>
        <div class="wzlist">${list.length ? list.map(g => { const c = codeFor(g), st = g.fwd ? ["ok", "✓ письма приходят"] : g.app ? ["ok", "✓ подключена напрямую"] : g.set ? ["wait", "ждём первое письмо"] : ["", "не настроена"];
          return `<div class="wzrow ${g.n === (focus && accNorm(focus)) ? "focus" : ""}"><div style="min-width:0;flex:1"><b>${esc(g.login)}</b>
              <div class="small muted">${esc(g.accts.map(a => a.name).join(", "))}</div></div>
            ${c && !g.fwd ? `<span class="wzcode" title="Код подтверждения пересылки">${esc(c.code)}</span><button class="sm" data-wc="${esc(c.code.replace(/\D/g, ""))}">Копировать код</button>` : ""}
            <span class="wzst ${st[0]}">${st[1]}</span>
            ${g.fwd || g.app ? "" : `<button class="sm go" data-wopen="${g.accts[0].id}" ${mainOk ? "" : "disabled"}>Открыть пересылку</button>
              <button class="sm" data-wdone="${esc(g.login)}" data-on="${g.set ? 0 : 1}">${g.set ? "Отменить" : "✓ Готово"}</button>`}</div>`; }).join("")
          : `<div class="aempty">Аккаунтов с Gmail пока нет — добавьте их кнопкой «⇪ Добавить много аккаунтов».</div>`}</div>
      </div></div>
      <div class="row"><span class="small muted">Окно обновляется само каждые 15 с.</span><span class="spacer"></span><button data-x>Закрыть</button></div>`;
    if($("#wzMainSave", ov)) $("#wzMainSave", ov).onclick = async () => {
      const b = $("#wzMainSave", ov); b.disabled = true; b.textContent = "Проверяю вход…";
      const r = await act(() => post("/api/accounts/main_box", {login: $("#wzLogin", ov).value, password: $("#wzPass", ov).value}), "Главная почта подключена");
      await accLoad(true); draw(); if(!r){ b.disabled = false; b.textContent = "Подключить"; }
    };
    if($("#wzMainChange", ov)) $("#wzMainChange", ov).onclick = () => $("#wzMainForm", ov).classList.toggle("hidden");
  };
  ov.addEventListener("click", async e => {
    const u = e.target.closest("[data-url]"); if(u){ e.preventDefault(); openUrl(u.dataset.url); return; }
    const o = e.target.closest("[data-wopen]");
    if(o){ accCopy(document.createElement("b"), ACC.main_box.login, true);
      await act(() => post("/api/accounts/open", {id: +o.dataset.wopen, url: "https://mail.google.com/mail/u/0/#settings/fwdandpop"}), `Адрес ${ACC.main_box.login} скопирован — вставьте его в «Добавить адрес пересылки»`); return; }
    const w = e.target.closest("[data-wdone]");
    if(w){ await act(() => post("/api/accounts/fwd_mark", {login: w.dataset.wdone, on: w.dataset.on === "1"})); await accLoad(true); draw(); return; }
    const c = e.target.closest("[data-wc]"); if(c) accCopy(c, c.dataset.wc);
  });
  const timer = setInterval(async () => { if(!document.body.contains(ov)){ clearInterval(timer); return; }
    if(editing(ov)) return; await post("/api/accounts/check", {id: (ACC.main_box || {}).id || null}).catch(() => {}); await accLoad(true); draw(); }, 15000);
  draw();
}

function accRepliesDialog(){
  const ov = modal(`<div class="mh"><h3>Быстрые ответы</h3>${closeX}</div>
    <div class="small muted">Кнопки под сообщениями клиентов: нажали — текст скопирован и открылась переписка, остаётся вставить (Ctrl+V). Один ответ — одна строка.</div>
    <textarea id="rText" rows="7">${esc((ACC.replies || []).join("\n"))}</textarea>
    <div class="row"><span class="spacer"></span><button data-x>Отмена</button><button class="primary" id="rSave">Сохранить</button></div>`);
  $("#rSave", ov).onclick = async () => {
    if(await act(() => post("/api/accounts/replies", {replies: $("#rText", ov).value.split("\n")}), "Ответы сохранены")){ ov.remove(); accLoad(); }
  };
}

function accMailDialog(a){
  const gmail = /@(gmail|googlemail)\.com$/i.test(a.login || "");
  const ov = modal(`<div class="mh"><h3>Подключить почту ${esc(a.login || "")}</h3>${closeX}</div>
    ${!(a.login || "").includes("@") ? `<div class="aerr">У аккаунта в поле «Логин» не почта. Сначала впишите почту в «Изменить».</div>` : ""}
    <div class="small" style="line-height:1.6">Программа будет сама читать новые письма каждые 2 минуты: коды подтверждения, ответы клиентов, уведомления сайта.
      Письма в почте остаются непрочитанными — программа ничего не удаляет.</div>
    ${gmail ? `<ol class="steps small">
      <li>Откройте <a href="#" data-url="https://myaccount.google.com/apppasswords">«Пароли приложений» Google</a> под этим аккаунтом (нужна включённая двухэтапная проверка).</li>
      <li>Название — «Donini», нажмите «Создать».</li>
      <li>Скопируйте 16 букв и вставьте ниже.</li></ol>`
      : `<div class="small muted">Нужен пароль для почтовых программ (IMAP). В большинстве почт его создают в настройках безопасности.</div>`}
    <label class="field">Пароль приложения<input id="mPass" placeholder="${a.has_app_pass ? "уже подключено — вставьте новый, чтобы заменить" : "abcd efgh ijkl mnop"}" autocomplete="off"></label>
    <div class="row">${a.has_app_pass ? `<button class="ghost danger" id="mOff">Отключить почту</button>` : ""}<span class="spacer"></span><button data-x>Отмена</button><button class="primary" id="mSave">Подключить</button></div>`);
  ov.addEventListener("click", e => { const u = e.target.closest("[data-url]"); if(u){ e.preventDefault(); openUrl(u.dataset.url); } });
  $("#mPass", ov).focus();
  $("#mSave", ov).onclick = async () => {
    const v = $("#mPass", ov).value.trim(); if(!v){ toast("Вставьте пароль приложения", true); return; }
    if(await act(() => post("/api/accounts/save", {id: a.id, app_pass: v}), "Почта подключена — проверяю письма…")){ ov.remove(); accLoad(); setTimeout(() => accLoad(true), 8000); }
  };
  if($("#mOff", ov)) $("#mOff", ov).onclick = async () => { await act(() => post("/api/accounts/save", {id: a.id, clear_app_pass: true}), "Почта отключена"); ov.remove(); accLoad(); };
}

function accSiteDialog(s){
  const ps = ACC.poster_sites || [];
  const ov = modal(`<div class="mh"><h3>${s ? "Сайт " + esc(s.name) : "Новый сайт"}</h3>${closeX}</div>
    <label class="field">Название или адрес<input id="sName" value="${esc(s ? s.name : "")}" placeholder="например, otomoto.pl"></label>
    <label class="field">Какую страницу открывать по кнопке «Открыть»<input id="sUrl" value="${esc(s ? s.url : "")}" placeholder="https://www.otomoto.pl/"></label>
    <label class="field">Слово, по которому узнавать письма этого сайта<input id="sMatch" value="${esc(s ? s.match || "" : "")}" placeholder="otomoto"></label>
    ${ps.length ? `<label class="field">Этот же сайт в очередях DoniniPoster (для статистики «выставлено»)<select id="sPoster"><option value="">— определить само —</option>
      ${ps.map(p => `<option value="${esc(p.id)}" ${s && s.poster === p.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select></label>` : ""}
    <div class="row">${s && !s.mail ? `<button class="ghost danger" id="sDel">Удалить сайт</button>` : ""}<span class="spacer"></span><button data-x>Отмена</button><button class="primary" id="sSave">${s ? "Сохранить" : "Добавить сайт"}</button></div>`);
  $("#sName", ov).focus();
  $("#sSave", ov).onclick = async () => {
    const body = {id: s ? s.id : null, name: $("#sName", ov).value, url: $("#sUrl", ov).value, match: $("#sMatch", ov).value};
    if($("#sPoster", ov)) body.poster = $("#sPoster", ov).value;
    const r = await act(() => post("/api/accounts/site", body), s ? "Сохранено" : "Сайт добавлен");
    if(r){ ov.remove(); ACC_CUR.site = r.id; ACC_CUR.view = "accts"; accLoad(); }
  };
  if($("#sDel", ov)) $("#sDel", ov).onclick = async () => { if(await act(() => post("/api/accounts/site/delete", {id: s.id}), "Сайт удалён")){ ov.remove(); ACC_CUR.site = ACC_ALL; ACC_CUR.view = "sites"; accLoad(); } };
}

async function accPhoneDialog(){
  const p = await act(() => api("/api/accounts/phone")); if(!p) return;
  const ov = modal(`<div class="mh"><h3>📱 Аккаунты на телефоне</h3>${closeX}</div>
    <div class="small" style="line-height:1.6">Телефон открывает только вкладку «Аккаунты» этой программы — через домашний Wi-Fi, по секретной ссылке.
      Компьютер с DoniniPoster должен быть включён.</div>
    <label class="check"><input type="checkbox" id="phOn" ${p.on ? "checked" : ""}> Разрешить открывать аккаунты с телефона</label>
    <div id="phBody" class="${p.on ? "" : "hidden"}">
      ${p.needs_restart ? `<div class="aerr">Перезапустите программу, чтобы телефон смог подключиться.</div>` : ""}
      <div class="phqr"><div id="phQr"></div><div class="small" style="line-height:1.7">
        <b>Как поставить:</b><ol class="steps"><li>Телефон в том же Wi-Fi, что и компьютер.</li><li>Наведите камеру на QR-код и откройте ссылку.</li>
        <li><b>Android:</b> на открывшейся странице «1. Скачать» → установить → «2. Подключить приложение». Дальше приложение открывает каждый аккаунт одним нажатием, без пароля и через любой интернет; Wi-Fi нужен только чтобы обновить список (кнопка ⟳).</li>
        <li>iPhone: «Поделиться» → «На экран Домой» (работает только в домашнем Wi-Fi).</li></ol>
        Если Windows спросит про доступ к сети для Python — нажмите «Разрешить» (частные сети).</div></div>
      <div class="row" style="margin-top:8px"><input id="phUrl" value="${esc(p.url)}" readonly style="flex:1"><button class="sm" id="phCopy">Копировать</button></div>
      <button class="ghost sm danger" id="phNew" style="margin-top:6px">Сменить ссылку (старая перестанет работать)</button>
    </div>
    <div class="row"><span class="spacer"></span><button data-x>Готово</button></div>`);
  const qr = () => { const box = $("#phQr", ov); box.innerHTML = "";
    if(window.QRCode) new QRCode(box, {text: p.url, width: 168, height: 168, colorDark: "#121014", colorLight: "#ffffff"}); else box.textContent = "QR-код не загрузился — скопируйте ссылку"; };
  if(!window.QRCode){ const sc = document.createElement("script"); sc.src = "https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"; sc.onload = qr; sc.onerror = qr; document.head.appendChild(sc); } else qr();
  $("#phOn", ov).onchange = async e => {
    await act(() => post("/api/accounts/phone", {on: e.target.checked}), e.target.checked ? "Включено — перезапустите программу" : "Доступ с телефона выключен");
    ov.remove(); accPhoneDialog();
  };
  $("#phCopy", ov).onclick = e => accCopy(e.target, p.url);
  $("#phNew", ov).onclick = async () => { await act(() => post("/api/accounts/phone", {on: true, new_key: true}), "Ссылка изменена"); ov.remove(); accPhoneDialog(); };
}

// счётчик непрочитанных в меню обновляется и когда открыта другая вкладка
setInterval(() => accLoad(true), accMobile() ? 20000 : 30000);
setTimeout(() => accLoad(true), 1500);
