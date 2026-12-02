// Instagram и Журнал в окне 6.0. Команды те же, что в окне 5.0: /api/insta*, /api/logs.

// ---------- Instagram ----------
const IGS = {d: null, lang: null, up: null};
const igQ = () => App.Q.queues.find(q => q.id === "insta");
async function drawInsta(el){
  try{ IGS.d = await api("/api/insta"); }catch(e){ IGS.d = null; }
  const IG = IGS.d, q = igQ();
  if(!IG || !q){ el.innerHTML = `<h1>Instagram</h1><div class="panel pad" style="margin-top:12px">Перезапустите программу, чтобы появилась очередь Instagram.</div>`; return; }
  const c = IG.cfg; IGS.lang = IGS.lang || c.lang;
  const sp = App.site("instagram") || {scenarios: {}}, ss = App.site("instagram_story") || {scenarios: {}};
  const hasPost = sp.scenarios && (sp.scenarios.insta || sp.scenarios.default), hasStory = ss.scenarios && (ss.scenarios.insta || ss.scenarios.default);
  const langOpts = sel => Object.entries(IG.langs).map(([k, v]) => `<option value="${k}" ${k === sel ? "selected" : ""}>${esc(v)}</option>`).join("");
  el.innerHTML = `<div class="row"><h1>Instagram</h1><span id="igState"></span><span class="spacer"></span><span id="igRun" class="row" style="gap:6px"></span></div>
    <div class="small muted" id="igNext" style="margin-top:4px"></div>
    <div class="qcounts" style="margin-top:12px">
      <div><b id="igPosts">0</b><span>постов сегодня</span></div><div><b id="igStories">0</b><span>сторис сегодня</span></div>
      <a href="#" data-go="queue" data-p="insta"><b id="igWait">${q.waiting}</b><span>ждут в очереди →</span></a>
      <div><b style="font-size:16px">${esc(IG.langs[c.lang] || c.lang)}</b><span>язык подписей</span></div></div>
    ${!hasPost || !hasStory ? `<div class="banner" style="margin-top:12px;display:block"><b>Один раз запишите шаги в Instagram</b>, как на досках: программа запомнит, куда нажимать.
      ${hasPost ? "" : `<div class="small" style="margin-top:4px">Пост: «Создать» → «Публикация» → фото с компьютера → «Далее» → «Далее» → клик в подпись и «Описание» на панели → «Следующий клик = Опубликовать» → «Поделиться» → «Готово».</div>`}
      ${hasStory ? "" : `<div class="small" style="margin-top:4px">Сторис: окно как на телефоне → «Ваша история» → фото → «Следующий клик = Опубликовать» → «Поделиться» → «Готово».</div>`}
      <div class="row" style="margin-top:8px"><button class="btn sm" data-ig="login">Войти в Instagram</button>${hasPost ? "" : `<button class="btn sm go" data-ig="recpost">Записать пост</button>`}${hasStory ? "" : `<button class="btn sm go" data-ig="recstory">Записать сторис</button>`}</div></div>` : ""}
    <div class="drop" id="igDrop" style="margin-top:12px"><b>Перетащите сюда папки с товарами для Instagram</b> или нажмите, чтобы выбрать.
      <span class="small muted">Цена не нужна. Посты выходят по ${c.posts_per_day} в день, сторис — из уже опубликованных постов.</span><div id="igUp"></div></div>
    <div class="ed" style="margin-top:12px">
      <div class="panel pad"><div class="stp"><b>1</b>Темп и язык</div>
        <div class="g3" style="grid-template-columns:1fr 1fr">
          <label class="field">Язык подписей<select id="igLang">${langOpts(c.lang)}</select></label>
          <label class="field">Часы публикации<span class="row" style="gap:6px"><input id="igH1" type="number" min="0" max="23" value="${esc(c.hours[0])}" style="width:70px"> — <input id="igH2" type="number" min="1" max="24" value="${esc(c.hours[1])}" style="width:70px"></span></label>
          <label class="field">Постов в день<input id="igPpd" type="number" min="0" max="50" value="${esc(c.posts_per_day)}"></label>
          <label class="field">Сторис в день<input id="igSpd" type="number" min="0" max="50" value="${esc(c.stories_per_day)}"></label></div>
        <div class="small muted">Публикации разносятся по часам со случайным разбросом ±25%, чтобы профиль выглядел живым.</div>
        <div class="row" style="margin-top:10px"><button class="btn go" id="igSave1">Сохранить</button><button class="btn" data-ig="login">Войти в Instagram</button>
          ${hasPost ? `<button class="btn" data-ig="recpost">Перезаписать пост</button>` : ""}${hasStory ? `<button class="btn" data-ig="recstory">Перезаписать сторис</button>` : ""}</div></div>
      <div class="panel pad"><div class="stp"><b>2</b>Сторис</div>
        <div class="row" style="align-items:flex-start;gap:14px"><img id="igPrev" style="width:140px;aspect-ratio:9/16;object-fit:cover;border-radius:10px;border:1px solid var(--line);background:var(--panel2)">
          <div style="flex:1;min-width:180px"><label class="field">Надпись на сторис<input id="igStoryText" value="${esc(c.story_text || "")}" placeholder="${esc(IG.story_default[c.lang] || "")}"></label>
            <div class="small muted">Пусто — «${esc(IG.story_default[c.lang] || "")}» на языке подписей. Без цены, внизу бренд и код.</div>
            <div class="row" style="margin-top:10px"><button class="btn" id="igPrevBtn">Обновить пример</button><button class="btn go" id="igSave2">Сохранить</button></div></div></div></div>
    </div>
    <div class="panel pad" style="margin-top:12px"><div class="stp"><b>3</b>Подпись поста</div>
      <div class="ltabs" style="margin-top:0">${Object.entries(IG.langs).map(([k, v]) => `<button data-igl="${k}" class="${k === IGS.lang ? "on" : ""}">${esc(v)}</button>`).join("")}</div>
      <label class="field">Первая строка (код товара добавится сам; {brand} — бренд)<input id="igTitle"></label>
      <label class="field">Текст и хэштеги ({brand} — бренд, {size} — размер)<textarea id="igBody" rows="8" style="height:auto;padding:8px 10px"></textarea></label>
      <div class="row"><button class="btn go" id="igSave3">Сохранить подпись</button><span class="small muted">Для каждого языка свой текст. Публикуется текст языка подписей.</span></div></div>
    <div class="small muted" style="margin-top:10px">Подписки на чужие аккаунты бот не делает: массовая автоподписка нарушает правила Instagram и быстро ведёт к блокировке.</div>`;
  const fillT = () => { const t = IG.texts[IGS.lang] || {}; $("#igTitle").value = t.title || ""; $("#igBody").value = t.body || ""; };
  const keepT = () => { IG.texts[IGS.lang] = {title: $("#igTitle").value, body: $("#igBody").value}; };
  const prev = () => { $("#igPrev").src = `/api/insta/story_preview?lang=${$("#igLang").value}&text=${enc($("#igStoryText").value)}&t=${Date.now()}`; };
  fillT(); prev();
  const save = async (body, msg) => { if(await act(() => post("/api/insta", body), msg || "Сохранено")){ await refresh(); drawInsta(el); } };
  el.onchange = e => { if(e.target.id === "igLang") prev(); };
  el.onclick = async e => {
    const id = (e.target.closest("button[id]") || {}).id;
    if(id === "igPrevBtn") return prev();
    if(id === "igSave1") return save({lang: $("#igLang").value, posts_per_day: +$("#igPpd").value, stories_per_day: +$("#igSpd").value, hours: [+$("#igH1").value, +$("#igH2").value]});
    if(id === "igSave2") return save({story_text: $("#igStoryText").value});
    if(id === "igSave3"){ keepT(); return save({texts: IG.texts}, "Подпись сохранена"); }
    const l = e.target.closest("[data-igl]"); if(l){ keepT(); IGS.lang = l.dataset.igl; $$("[data-igl]", el).forEach(x => x.classList.toggle("on", x === l)); return fillT(); }
    const r = e.target.closest("[data-h=run]"); if(r) return runQueue("insta", r.dataset.s).then(igStatus);
    const a = e.target.closest("[data-ig]"); if(a){
      if(a.dataset.ig === "login"){ if(!App.Q.ext_online) return toast("Расширение не отвечает", true); await ext({type: "openTab", url: "https://www.instagram.com/"}); return toast("Instagram открыт в браузере, войдите в свой профиль"); }
      return startRecord(App.site(a.dataset.ig === "recpost" ? "instagram" : "instagram_story"), "insta"); }
    if(e.target.closest("#igDrop")) pickFolder("insta", igUpload);
  };
  const drop = $("#igDrop");
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); }; drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = async e => { e.preventDefault(); drop.classList.remove("over"); igUpload("insta", await collectDropped(e.dataTransfer)); };
  igStatus();
}
async function igUpload(line, items){
  const u = IGS.up = {}, draw = () => { const b = $("#igUp"); if(b) b.innerHTML = u.total ? `<div class="small" style="margin-top:6px;${u.err ? "color:var(--err)" : ""}">${u.msg || `Загружаю ${u.done} из ${u.total}…`}</div>` : (u.msg ? `<div class="small" style="color:var(--err)">${esc(u.msg)}</div>` : ""); };
  await sendFiles(line, items, u, draw);
  setTimeout(() => refresh().then(igStatus), 2500);
}
async function igStatus(){
  if(App.cur.id !== "insta" || !$("#igState")) return;
  const q = igQ(); if(!q) return;
  try{ IGS.d = await api("/api/insta"); }catch(e){ return; }
  const st = IGS.d.status, ps = st.instagram || {}, ss = st.instagram_story || {};
  $("#igState").innerHTML = `<span class="tag ${q.run === "run" ? "ok" : q.run === "pause" ? "warn" : ""}">${{run: "работает", pause: "пауза", stop: "остановлена"}[q.run] || q.run}</span>`;
  $("#igRun").innerHTML = runBtns(q);
  $("#igPosts").textContent = `${ps.today || 0} / ${ps.per_day || 0}`; $("#igStories").textContent = `${ss.today || 0} / ${ss.per_day || 0}`;
  $("#igWait").textContent = q.waiting;
  $("#igNext").textContent = q.run === "run" ? `Пост: ${ps.ready ? "можно сейчас" : ps.why}. Сторис: ${ss.ready ? "можно сейчас" : ss.why}.` : "";
}

// ---------- Журнал ----------
const LG = {h: ""};
function drawLog(el){
  el.innerHTML = `<div class="row"><h1>Журнал</h1><span class="spacer"></span>
      <input id="lgQ" class="search" placeholder="Найти: код, сайт, слово" value="${esc(store("v6logQ") || "")}" style="width:260px">
      <label class="small" style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="lgErr" ${store("v6logErr") === "1" ? "checked" : ""}>только ошибки</label>
      <select id="lgN" class="btn sm">${[200, 400, 1000].map(n => `<option ${String(n) === (store("v6logN") || "400") ? "selected" : ""}>${n}</option>`).join("")}</select></div>
    <div class="small muted" style="margin-top:4px">Что делала программа, новые записи сверху. Красные — ошибки, жёлтые — предупреждения.</div>
    <div class="panel lglist" id="lgList"><div class="empty">Загружаю…</div></div>`;
  LG.h = "";
  el.oninput = e => { if(e.target.id === "lgQ"){ store("v6logQ", e.target.value); loadLog(); } };
  el.onchange = e => { if(e.target.id === "lgErr") store("v6logErr", e.target.checked ? "1" : ""); if(e.target.id === "lgN") store("v6logN", e.target.value); LG.h = ""; loadLog(); };
  loadLog();
}
async function loadLog(){
  if(!$("#lgList")) return;
  let d; try{ d = await api(`/api/logs?n=${store("v6logN") || 400}`); }catch(e){ return; }
  const q = $("#lgQ").value.trim().toLowerCase(), eo = $("#lgErr").checked;
  const lines = d.logs.slice().reverse().filter(l => (!q || l.toLowerCase().includes(q)) && (!eo || /❌|⚠️|Ошибка/.test(l)));
  const cls = l => /❌|ошибк|не удалось/i.test(l) ? "e" : /⚠️/.test(l) ? "w" : /✅/.test(l) ? "ok" : "";
  const html = lines.map(l => `<div class="${cls(l)}">${esc(l)}</div>`).join("") || `<div class="empty">Пусто</div>`;
  if(html !== LG.h){ $("#lgList").innerHTML = html; LG.h = html; }
}

App.page({id: "insta", title: "Instagram", icon: "cam", order: 6, render: drawInsta, refresh: igStatus,
  badge: Q => { const q = Q.queues.find(x => x.group === "insta"); return q && q.waiting ? {n: q.waiting} : null; }});
App.page({id: "log", title: "Журнал", icon: "list", order: 7, render: drawLog, refresh: loadLog});
