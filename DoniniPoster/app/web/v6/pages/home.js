// Главная «Рабочий день»: что сейчас работает, что нужно сделать, все очереди с кнопками, добавить товары, события.
const Home = {log: [], blurLeft: 0, blurAt: 0};

async function homeData(){
  try{ Home.log = (await api("/api/logs?n=60")).logs.slice(-10).reverse(); }catch(e){}
  if(Date.now() - Home.blurAt > 15000){ Home.blurAt = Date.now(); try{ Home.blurLeft = (await api("/api/blur/list")).left || 0; }catch(e){} }
}
const logCls = (l) => /ошибк|не удалось|✗|❌/i.test(l) ? "e" : /✅|выставлен/i.test(l) ? "ok" : "";

function homeIssues(Q){
  const out = [], b = (t, attrs, cls = "") => `<button class="btn sm ${cls}" ${attrs}>${t}</button>`;
  if(!Q.ext_online) out.push({e: 1, t: "Расширение в браузере не отвечает", s: "Доски сейчас не выставляются", btn: b("Перезапустить браузер", 'data-h="brRestart"', "go")});
  if(Q.manual_auto) out.push({t: "Выставление запущено кнопкой расширения", s: (Q.auto && Q.auto.lineName) || "в браузере", btn: b("Остановить его", 'data-h="stopManual"')});
  for(const q of App.boards()){
    if(q.errors) out.push({e: 1, t: `${q.name}: ошибка у ${q.errors} товаров`, s: "Можно отправить их снова", btn: b("Повторить ошибки", `data-h="retry" data-id="${q.id}"`, "go") + b("Посмотреть", `data-go="queue" data-p="${q.id}"`)});
    if(q.noprice) out.push({e: 1, t: `${q.name}: ${q.noprice} товаров без цены`, s: "На доски не пойдут — впишите «Цену по умолчанию» в настройках очереди", btn: b("Указать цену", `data-go="queue" data-p="${q.id}"`, "go")});
    if(q.waiting && !q.sites.length) out.push({t: `${q.name}: не выбраны сайты`, s: `${q.waiting} товаров ждут`, btn: b("Выбрать сайты", `data-go="queue" data-p="${q.id}"`)});
    const miss = q.sites.map(id => App.site(id)).filter(s => s && s.type !== "plugin" && !s.scenarios[q.id] && !s.scenarios.default);
    if(miss.length && q.waiting) out.push({t: `${q.name}: нет сценария для ${miss.map(s => s.name).join(", ")}`, s: "Туда товары не пойдут, пока не записать", btn: miss.map(s => b(miss.length > 1 ? `Записать: ${esc(s.name)}` : "Записать сценарий", `data-h="rec" data-id="${q.id}" data-s="${s.id}"`)).join("")});
    const off = q.sites.map(id => App.site(id)).filter(s => s && !s.enabled);
    if(q.waiting && off.length) out.push({t: `${q.name}: выключен ${off.map(s => s.name).join(", ")}`, s: "Включите сайт, чтобы туда выставлялось", btn: b("Открыть сайты", 'data-go="sites"')});
  }
  if(Home.blurLeft) out.push({t: `Замыливается бренд: ${Home.blurLeft} товаров`, s: "Идёт в фоне", btn: b("Открыть", 'data-go="texts" data-t="blur"')});
  if(!Q.telegram_ok) out.push({t: "Telegram не подключён", s: "Уведомления об ошибках и капчах не приходят", btn: b("Подключить", 'data-go="settings"')});
  return out;
}

function runBtns(q){
  const main = q.run === "run"
    ? `<button class="btn sm paus" data-h="run" data-s="pause" data-id="${q.id}">${ic("pause")}Пауза</button>`
    : `<button class="btn sm run" data-h="run" data-s="run" data-id="${q.id}">${ic("play")}${q.run === "pause" ? "Продолжить" : "Старт"}</button>`;
  return main + `<button class="btn sm stp" data-h="run" data-s="stop" data-id="${q.id}" ${q.run === "stop" ? "disabled" : ""}>${ic("stop")}Стоп</button>`;
}

// все очереди строками с кнопками (на главной и в разделе «Очереди»)
function queuesPanel(){
  const chips = (q) => `<span class="chips">${q.sites.map(id => { const s = App.site(id) || {}; return `<span class="chip ${s.enabled === false ? "off" : s.today ? "ok" : ""}" title="${s.enabled === false ? "сайт выключен" : "сегодня: " + (s.today || 0)}">${esc(s.name || id)}${s.today ? " " + s.today : ""}</span>`; }).join("") || `<span class="small muted">сайты не выбраны</span>`}</span>`;
  return `<section class="panel q5"><div class="row pad" style="padding-bottom:6px"><h2 style="margin:0">Очереди</h2><span class="spacer"></span><button class="btn sm ghost" data-h="newQueue">${ic("plus")}Новая очередь</button></div>
    ${App.Q.queues.filter(q => q.group !== "insta").map(q => `<div class="r5">
      <i class="dot ${q.run}"></i><a href="#" data-go="queue" data-p="${q.id}"><b>${esc(q.name)}</b></a><span class="muted small">${RUNL[q.run]}</span>${chips(q)}
      <span class="n">${q.waiting} ждут${q.errors ? ` · <em>${q.errors} ош.</em>` : ""}${q.done_today ? ` · ${q.done_today} сегодня` : ""}</span>
      <span class="a">${runBtns(q)}${q.id !== "site" ? `<button class="btn sm blur" data-h="blur" data-id="${q.id}" ${q.waiting ? "" : "disabled"}>Замылить</button>` : ""}<button class="btn sm ghost" data-go="queue" data-p="${q.id}">Открыть</button></span></div>`).join("")}
  </section>`;
}

function homeHtml(){
  const Q = App.Q, boards = App.boards();
  const running = Q.queues.filter(q => q.run === "run" && q.id !== "site" && q.group !== "insta");
  const woo = App.site("doninisklep"), insta = Q.queues.find(q => q.group === "insta");
  const issues = homeIssues(Q);
  const waitAll = boards.reduce((a, q) => a + q.waiting, 0), today = Q.queues.reduce((a, q) => a + q.done_today, 0);
  return `<div class="row"><h1>Главная</h1><span class="muted small">${today} выставлено сегодня · ${waitAll} ждут</span></div>
    <div class="gbar"><span class="lbl">Все очереди:</span>
      <button class="btn lg run" data-h="all" data-s="run">${ic("play")}Запустить все</button>
      <button class="btn lg" data-h="all" data-s="pause">${ic("pause")}Пауза всем</button>
      <button class="btn lg stp" data-h="all" data-s="stop">${ic("stop")}Остановить все</button>
      <button class="btn lg blur" data-h="blurAll" ${waitAll ? "" : "disabled"}>Замылить бренд везде</button>
      <span class="spacer"></span>
      <button class="btn lg" data-go="add">${ic("plus")}Добавить товары</button></div>
    <div class="v5">
      <section class="panel pad"><h2>Сейчас работает</h2><div class="live">
        ${running.map(q => `<div><i class="dot run"></i><b>${esc(q.name)}</b><span>${q.working ? esc(q.status || "выставляет товары") : "запущена, ждёт браузер с расширением"}</span><span class="spacer"></span>${runBtns(q)}</div>`).join("") ||
          `<div><i class="dot"></i><span>Сейчас ничего не выставляется. Нажмите «Старт» у очереди ниже.</span></div>`}
        ${woo ? `<div><i class="dot ${woo.enabled ? "run" : ""}"></i><b>Мой сайт</b><span>${woo.enabled ? `выгрузка включена, сегодня ${woo.today || 0}` : "выгрузка выключена"}</span><span class="spacer"></span><button class="btn sm ${woo.enabled ? "stp" : "run"}" data-h="woo" data-s="${woo.enabled ? "" : "1"}">${woo.enabled ? "Выключить" : "Включить"}</button></div>` : ""}
        ${insta ? `<div><i class="dot ${insta.run}"></i><b>${esc(insta.name)}</b><span>${RUNL[insta.run]}, ждут ${insta.waiting}</span><span class="spacer"></span>${runBtns(insta)}<button class="btn sm ghost" data-go="insta">Открыть</button></div>` : ""}
      </div></section>
      <section class="panel pad"><h2>Нужно сделать</h2><div class="fixes">
        ${issues.map(i => `<div class="fix"><span class="b ${i.e ? "e" : ""}"></span><div><b>${esc(i.t)}</b><span>${esc(i.s || "")}</span></div><div class="row" style="gap:4px;flex-wrap:nowrap">${i.btn}</div></div>`).join("") ||
          `<div class="fix"><span class="b ok"></span><div><b>Всё в порядке</b><span>Расширение на связи, у очередей есть сайты и сценарии</span></div></div>`}
      </div></section>
      ${queuesPanel()}
      <section class="panel pad"><h2>Добавить товары</h2><div class="quick">
          <button class="btn" data-go="add">${ic("folder")}С компьютера: папки и ZIP</button>
          <button class="btn" data-go="add">Из WeChat (微商相册)</button>
          <button class="btn" data-go="add">Из каталога моего сайта</button>
          <button class="btn" data-h="newQueue">${ic("plus")}Новая очередь</button></div>
        <div class="row" style="margin-top:16px"><h2 style="margin:0">Последние события</h2><span class="spacer"></span><button class="btn sm ghost" data-go="log">Журнал</button></div>
        <div class="ev" style="margin-top:8px">${Home.log.map(l => { const m = l.match(/^(\d\d:\d\d):\d\d\s+(.*)$/); return `<div class="${logCls(l)}"><time>${m ? m[1] : ""}</time><span>${esc(m ? m[2] : l)}</span></div>`; }).join("") || `<span class="muted">пока пусто</span>`}</div>
      </section>
    </div>`;
}

async function homeAction(b){
  const h = b.dataset.h, id = b.dataset.id, s = b.dataset.s;
  if(h === "run") return runQueue(id, s);
  if(h === "blur") return blurQueue(id);
  if(h === "all"){
    const qs = App.boards().filter(q => s === "run" ? q.run !== "run" && q.sites.length : q.run === "run" || (s === "stop" && q.run === "pause"));
    if(!qs.length) return toast(s === "run" ? "Запускать нечего: все очереди уже работают или у них нет сайтов" : "Нет работающих очередей");
    const word = {run: "Запустить", pause: "Поставить на паузу", stop: "Остановить"}[s];
    if(!(await confirmBox(`${word} ${qs.length} очередей?`, qs.map(q => q.name).join(", "), word, s === "stop"))) return;
    for(const q of qs) await act(() => post(`/api/queue/${q.id}/run`, {state: s, together: true}));
    toast(`${word}: ${qs.length} очередей`); return refresh();
  }
  if(h === "blurAll"){
    const qs = App.boards().filter(q => q.waiting);
    if(!(await confirmBox("Замылить бренд во всех очередях?", `${qs.map(q => `${q.name} (${q.waiting})`).join(", ")}. Оригиналы фото сохраняются.`, "Замылить"))) return;
    let n = 0; for(const q of qs){ const r = await act(() => post("/api/blur/add", {line: q.id})); if(r) n += r.count; }
    Home.blurAt = 0; return toast(`На замыливание: ${n} товаров`);
  }
  if(h === "woo") return act(() => post("/api/woo/run", {on: !!s}), s ? "Мой сайт: выгрузка включена" : "Мой сайт: выгрузка выключена").then(refresh);
  if(h === "brRestart") return act(() => post("/api/browser/restart"), "Перезапускаю браузер с расширением, до 30 секунд");
  if(h === "stopManual") return act(() => post("/api/bridge/cmd", {msg: {type: "autoStop"}, timeout: 10}), "Остановлено");
  if(h === "retry"){
    const r = await act(() => api(`/api/queue/${id}/products?tab=err&limit=2000`)); if(!r) return;
    const ids = (r.items || r.products || []).map(p => p.id);
    if(!ids.length) return toast("Ошибок уже нет");
    return act(() => post("/api/products/bulk", {ids, action: "retry"}), `Снова в очереди: ${ids.length}`).then(refresh);
  }
  if(h === "newQueue") return newQueueForm();
  if(h === "rec") return recordModal(App.site(s), id);
}

App.page({
  id: "home", title: "Главная", icon: "home", order: 1,
  render(el){ el.innerHTML = homeHtml(); el.__h = ""; el.onclick = e => { const b = e.target.closest("[data-h]"); if(b) homeAction(b); }; homeData().then(() => this.refresh(el)); },
  refresh(el){ const h = homeHtml(); if(el.__h !== h){ el.innerHTML = h; el.__h = h; } },
});
setInterval(() => { if(App.cur.id === "home") homeData(); }, 5000);
