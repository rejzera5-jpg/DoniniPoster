// «Instagram»: своя очередь, посты и сторис через расширение в вашем браузере (личный профиль), темп N в день.
let IG = null, IG_LANG = null;
PAGES.insta = { show(){ drawInsta(); }, refresh(){ igStatus(); } };
async function igLoad(){ try{ IG = await api("/api/insta"); }catch(e){ IG = null; } return IG; }
function igQ(){ return Q.queues.find(q => q.id === "insta"); }
async function drawInsta(){
  const box = $("#page-insta");
  await igLoad();
  if(!IG || !igQ()){ box.innerHTML = `<h1>📸 Instagram</h1><div class="card">Перезапустите программу («Применить изменения» вверху), чтобы появилась очередь Instagram.</div>`; return; }
  const c = IG.cfg, q = igQ();
  IG_LANG = IG_LANG || c.lang;
  const post = siteById("instagram") || {scenarios: {}}, story = siteById("instagram_story") || {scenarios: {}};
  const hasPost = post.scenarios.insta || post.scenarios.default, hasStory = story.scenarios.insta || story.scenarios.default;
  box.innerHTML = `<div class="qhead"><h1>📸 Instagram</h1><span id="igPill" class="pill"></span><span class="spacer"></span><span id="igNext" class="small muted"></span></div>
    <div class="big3">
      <button class="big go" data-igr="run">▶ Старт</button><button class="big pa" data-igr="pause">⏸ Пауза</button><button class="big st" data-igr="stop">■ Стоп</button>
    </div>
    <div class="tiles">
      <div class="tile"><b id="igPosts">0</b><span>постов сегодня</span></div>
      <div class="tile"><b id="igStories">0</b><span>сторис сегодня</span></div>
      <div class="tile click" id="igWaitT"><b id="igWait">0</b><span>товаров в очереди Instagram</span></div>
      <div class="tile"><b>${esc(IG.langs[c.lang] || c.lang)}</b><span>язык подписей</span></div>
    </div>
    ${!hasPost || !hasStory ? `<div class="banner warn"><div class="t"><b>Один раз запишите шаги в Instagram</b> — как на досках: программа запомнит, куда нажимать.
      ${hasPost ? "" : "<br>• <b>Пост</b>: «＋ Создать» → «Публикация» → выбрать фото с компьютера → «Далее» → «Далее» → кликнуть в подпись и на панели «Описание» → перед «Поделиться» на панели «Следующий клик = Опубликовать» → «Поделиться» → «Готово»."}
      ${hasStory ? "" : "<br>• <b>Сторис</b>: откроется окно как на телефоне → «Ваша история» / «＋» → выбрать фото → «Следующий клик = Опубликовать» → «Ваша история / Поделиться» → «Готово»."}</div>
      <button data-iga="login">🔑 Войти в Instagram</button>${hasPost ? "" : `<button class="primary" data-iga="recpost">● Записать пост</button>`}${hasStory ? "" : `<button class="primary" data-iga="recstory">● Записать сторис</button>`}</div>` : ""}
    <div class="drop" id="igDrop"><b>📥 Перетащите сюда папки с товарами для Instagram</b> — или нажмите, чтобы выбрать. Очередь «Instagram» отдельная, её вы заполняете сами.
      <span class="small">Цена не нужна. Посты выходят по ${c.posts_per_day} в день, сторис — из уже опубликованных постов.</span></div>
    <div class="grid2">
      <div class="card"><h3>Темп и язык</h3>
        <div class="grid2">
          <label class="field">Язык подписей<select id="igLang">${Object.entries(IG.langs).map(([k, v]) => `<option value="${k}" ${k === c.lang ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
          <label class="field">Часы публикации<div class="row"><input id="igH1" type="number" min="0" max="23" value="${esc(c.hours[0])}" style="width:70px"> — <input id="igH2" type="number" min="1" max="24" value="${esc(c.hours[1])}" style="width:70px"></div></label>
          <label class="field">Постов в день<input id="igPpd" type="number" min="0" max="50" value="${esc(c.posts_per_day)}"></label>
          <label class="field">Сторис в день<input id="igSpd" type="number" min="0" max="50" value="${esc(c.stories_per_day)}"></label>
        </div>
        <div class="small muted" style="margin-top:8px">Публикации разносятся равномерно по часам, со случайным разбросом ±25% — так профиль выглядит живым, а не роботом.</div>
        <div class="row" style="margin-top:10px"><button class="primary" id="igSave1">Сохранить</button><button data-iga="login">🔑 Войти в Instagram</button>
          ${hasPost ? `<button data-iga="recpost">● Перезаписать пост</button>` : ""}${hasStory ? `<button data-iga="recstory">● Перезаписать сторис</button>` : ""}</div></div>
      <div class="card"><h3>Сторис</h3>
        <div class="row" style="align-items:flex-start;gap:14px"><img id="igPrev" style="width:150px;aspect-ratio:9/16;object-fit:cover;border-radius:12px;border:1px solid var(--border);background:var(--surface-2)">
          <div style="flex:1;min-width:200px"><label class="field">Надпись на сторис<input id="igStoryText" value="${esc(c.story_text || "")}" placeholder="${esc(IG.story_default[c.lang] || "")}"></label>
            <div class="small muted" style="margin-top:6px">Пусто — «${esc(IG.story_default[c.lang] || "")}» на выбранном языке. Без цены. Внизу — бренд и код товара.</div>
            <div class="row" style="margin-top:10px"><button id="igPrevBtn">👁 Обновить пример</button><button class="primary" id="igSave2">Сохранить</button></div></div></div></div>
    </div>
    <div class="card"><div class="row" style="margin-bottom:8px"><h3 style="margin:0;flex:1">Шаблон подписи поста</h3>
      <div class="seg" id="igTL">${Object.entries(IG.langs).map(([k, v]) => `<button data-l="${k}" class="${k === IG_LANG ? "on" : ""}">${esc(v)}</button>`).join("")}</div></div>
      <label class="field">Первая строка (к ней сам добавится код товара; {brand} — бренд)<input id="igTitle"></label>
      <label class="field" style="margin-top:8px">Текст и хэштеги ({brand} — бренд, {size} — размер)<textarea id="igBody" rows="8"></textarea></label>
      <div class="row" style="margin-top:10px"><button class="primary" id="igSave3">Сохранить шаблон</button><span class="small muted">Для каждого языка — свой текст. Публикуется текст выбранного языка подписей.</span></div></div>
    <div class="banner info"><div class="t">Подписки на чужие аккаунты бот не делает: массовая автоподписка нарушает правила Instagram и быстрее всего приводит к блокировке профиля.</div></div>`;
  const fillT = () => { const t = IG.texts[IG_LANG] || {}; $("#igTitle").value = t.title || ""; $("#igBody").value = t.body || ""; };
  fillT();
  $$("#igTL [data-l]").forEach(b => b.onclick = () => { IG.texts[IG_LANG] = {title: $("#igTitle").value, body: $("#igBody").value}; IG_LANG = b.dataset.l;
    $$("#igTL [data-l]").forEach(x => x.classList.toggle("on", x === b)); fillT(); });
  const prev = () => { $("#igPrev").src = `/api/insta/story_preview?lang=${$("#igLang").value}&text=${enc($("#igStoryText").value)}&t=${Date.now()}`; };
  prev();
  $("#igPrevBtn").onclick = prev; $("#igLang").onchange = prev;
  const save = async (body, msg) => { if(await act(() => post("/api/insta", body), msg || "Сохранено")){ await refresh(); drawInsta(); } };
  $("#igSave1").onclick = () => save({lang: $("#igLang").value, posts_per_day: +$("#igPpd").value, stories_per_day: +$("#igSpd").value, hours: [+$("#igH1").value, +$("#igH2").value]});
  $("#igSave2").onclick = () => save({story_text: $("#igStoryText").value});
  $("#igSave3").onclick = () => { IG.texts[IG_LANG] = {title: $("#igTitle").value, body: $("#igBody").value}; save({texts: IG.texts}, "Шаблон сохранён"); };
  $$("[data-igr]").forEach(b => b.onclick = () => runQueue(b.dataset.igr, "insta"));
  $("#igWaitT").onclick = () => go("q:insta");
  box.onclick = async e => { const a = e.target.closest("[data-iga]"); if(!a) return;
    if(a.dataset.iga === "login"){ if(!Q.ext_online) return toast("Расширение не отвечает", true); await ext({type: "openTab", url: "https://www.instagram.com/"}); toast("Instagram открыт в браузере — войдите в свой профиль"); }
    if(a.dataset.iga === "recpost") startRecord(siteById("instagram"), "insta");
    if(a.dataset.iga === "recstory") startRecord(siteById("instagram_story"), "insta"); };
  const drop = $("#igDrop");
  drop.onclick = () => pickFolder("insta");
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); }; drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = async e => { e.preventDefault(); drop.classList.remove("over"); uploadTo("insta", await collectDropped(e.dataTransfer)); };
  igStatus();
}
async function igStatus(){
  if(page !== "insta" || !$("#igPill")) return;
  const q = igQ(); if(!q) return;
  await igLoad(); if(!IG) return;
  const st = IG.status, ps = st.instagram || {}, ss = st.instagram_story || {};
  $("#igPill").className = "pill " + (q.run === "run" ? "run" : q.run === "pause" ? "pause" : ""); $("#igPill").textContent = STATE[q.run];
  $$("[data-igr]").forEach(b => b.classList.toggle("cur", b.dataset.igr === q.run));
  $("#igPosts").textContent = `${ps.today || 0} / ${ps.per_day || 0}`; $("#igStories").textContent = `${ss.today || 0} / ${ss.per_day || 0}`;
  $("#igWait").textContent = q.waiting;
  $("#igNext").textContent = q.run === "run" ? `Пост: ${ps.ready ? "можно сейчас" : ps.why}. Сторис: ${ss.ready ? "можно сейчас" : ss.why}.` : "";
}
setInterval(igStatus, 15000);
