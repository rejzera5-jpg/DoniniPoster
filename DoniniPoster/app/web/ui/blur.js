// «Замыливание бренда»: программа находит на фото надписи с брендом (коробки, пакеты, бирки) и размывает только их.
let BL = {data: null, sig: ""};
PAGES.blur = { show(){ drawBlur(); blLoad(); }, refresh(){} };
setInterval(() => { if(page === "blur") blLoad(); else blBadge(); }, 4000);
async function blBadge(){ try{ const r = await api("/api/blur/list"); const n = $("#nBlur"); if(n){ n.textContent = r.left || ""; n.classList.toggle("hidden", !r.left); } }catch(e){} }

function drawBlur(){
  const qs = Q ? Q.queues : [];
  $("#page-blur").innerHTML = `<h1>🫥 Замыливание бренда</h1>
    <div class="card"><div class="small muted">Программа находит на фото надписи с названием бренда — на коробках, пакетах, пыльниках, бирках — и размывает только эти места.
      Сам товар остаётся чётким. Оригиналы сохраняются: любое фото можно вернуть кнопкой «↩». Пока товар ждёт замыливания, он не выставляется.
      Логотипы без букв (значок, узор-монограмма) не замыливаются — только надписи.</div>
      <div class="grid3" style="margin-top:12px">
        <label class="field">Коды товаров (через пробел, запятую или с новой строки)<textarea id="blCodes" rows="3" placeholder="89783 89784 89785"></textarea></label>
        <div class="field">Вся очередь (товары, которые ещё не выставлены)
          <select id="blLine"><option value="">— выберите очередь —</option>${qs.map(q => `<option value="${esc(q.id)}">${esc(q.name)} (${q.waiting})</option>`).join("")}</select></div>
        <div class="field">&nbsp;<div class="row"><button class="primary" id="blAdd">🫥 Замылить</button><button id="blPause">⏸ Пауза</button></div></div>
      </div>
      <div class="small muted" style="margin-top:6px">Ещё способ: в очереди отметьте товары галочками → «🫥 Замылить бренд».</div>
      <div class="row" style="margin-top:12px;align-items:flex-end;gap:8px">
        <label class="field" style="margin:0">Замыленные товары класть в очередь
          <select id="blTo"><option value="">— оставлять в своей очереди —</option>${qs.map(q => `<option value="${esc(q.id)}">${esc(q.name)}</option>`).join("")}</select></label>
        <button id="blMoveNow" title="Переложить в эту очередь товары, которые уже замылены">➡ Переложить уже готовые</button></div>
      <div class="field" style="margin-top:12px">Замыливать сами все новые товары этих очередей</div>
      <div class="checks">${qs.map(q => `<label><input type="checkbox" data-blauto="${esc(q.id)}" ${q.blur_brand ? "checked" : ""}>${esc(q.name)}</label>`).join("")}</div>
    </div>
    <div class="card"><div class="row"><b id="blHead">Товары</b><span class="spacer"></span><span id="blStat" class="small muted"></span>
      <button class="sm" id="blClear">✕ Убрать готовые из списка</button></div>
      <div id="blList" style="margin-top:8px"><div class="muted small">Загружаю…</div></div></div>`;
  $("#blAdd").onclick = async () => {
    const codes = $("#blCodes").value.split(/[\s,;]+/).filter(Boolean), line = $("#blLine").value;
    if(!codes.length && !line) return toast("Впишите коды или выберите очередь", true);
    const r = await act(() => post("/api/blur/add", {codes, line}));
    if(r){ toast(`🫥 На замыливание: ${r.count}`); $("#blCodes").value = ""; $("#blLine").value = ""; BL.sig = ""; blLoad(); }
  };
  $("#blTo").onchange = async () => { const r = await act(() => post("/api/blur/to_line", {line: $("#blTo").value}));
    if(r) toast($("#blTo").value ? "Готовые после замыливания пойдут в эту очередь" : "Готовые остаются в своей очереди"); };
  $("#blMoveNow").onclick = async () => { const to = $("#blTo").value; if(!to) return toast("Сначала выберите очередь", true);
    if(!confirm("Переложить все уже замыленные товары в эту очередь? Они начнут выставляться на её сайты.")) return;
    const r = await act(() => post("/api/blur/to_line", {line: to, now: true})); if(r){ toast(`➡ Переложено: ${r.moved}`); BL.sig = ""; blLoad(); } };
  $("#blPause").onclick = async () => { await act(() => post("/api/blur/pause", {on: !(BL.data && BL.data.paused)})); BL.sig = ""; blLoad(); };
  $("#blClear").onclick = async () => { const r = await act(() => post("/api/blur/forget", {all_done: true})); if(r){ toast(`Убрано из списка: ${r.count}`); BL.sig = ""; blLoad(); } };
  $$("[data-blauto]").forEach(c => c.onchange = async () => {
    await act(() => post(`/api/queue/${c.dataset.blauto}/edit`, {blur_brand: c.checked}), c.checked ? "Новые товары очереди будут замыливаться сами" : "Автозамыливание выключено");
    refresh();
  });
  $("#blList").onclick = async e => {
    const v = e.target.closest("[data-blview]"); if(v) return blView(v.dataset.blview);
    const rs = e.target.closest("[data-blrest]"); if(rs){ if(!confirm("Вернуть оригиналы всех фото этого товара (без замыливания)?")) return;
      const r = await act(() => post("/api/blur/restore", {id: rs.dataset.blrest})); if(r){ toast(`↩ Возвращено фото: ${r.count}`); BL.sig = ""; blLoad(); } return; }
    const ag = e.target.closest("[data-blagain]"); if(ag){ const r = await act(() => post("/api/blur/add", {ids: [ag.dataset.blagain]})); if(r){ BL.sig = ""; blLoad(); } return; }
    const fg = e.target.closest("[data-blforget]"); if(fg){ await act(() => post("/api/blur/forget", {ids: [fg.dataset.blforget]})); BL.sig = ""; blLoad(); }
  };
}

async function blLoad(){
  let r; try{ r = await api("/api/blur/list"); }catch(e){ return; }
  BL.data = r;
  const n = $("#nBlur"); if(n){ n.textContent = r.left || ""; n.classList.toggle("hidden", !r.left); }
  if(!$("#blList")) return;
  if($("#blTo") && document.activeElement !== $("#blTo")) $("#blTo").value = r.to_line || "";
  $("#blPause").textContent = r.paused ? "▶ Продолжить" : "⏸ Пауза";
  $("#blPause").classList.toggle("go", r.paused);
  const done = r.rows.filter(x => x.status === "done").length, err = r.rows.filter(x => x.status === "error").length;
  $("#blStat").textContent = (r.paused ? "⏸ на паузе · " : "") + `ждут: ${r.left} · готово: ${done}` + (err ? ` · ошибок: ${err}` : "");
  const sig = JSON.stringify(r.rows.map(x => [x.id, x.status, x.blurred, x.files.length])) + r.paused;
  if(sig === BL.sig) return; BL.sig = sig;
  if(!r.rows.length){ $("#blList").innerHTML = `<div class="muted small">Пока пусто. Впишите коды или выберите очередь сверху.</div>`; return; }
  const pill = x => x.status === "work" ? `<span class="pill run">⏳ замыливаю…</span>` : x.status === "wait" ? `<span class="pill">ждёт</span>` :
    x.status === "error" ? `<span class="pill err" title="${esc(x.error)}">ошибка</span>` :
    x.blurred ? `<span class="pill run">✓ замылено фото: ${x.blurred} из ${x.total}</span>` : `<span class="pill">бренд не найден (${x.total} фото)</span>`;
  $("#blList").innerHTML = `<table><tr><th style="width:60px"></th><th>Код</th><th>Товар</th><th>Очередь</th><th>Статус</th><th></th></tr>` +
    r.rows.map(x => `<tr><td>${x.thumb ? `<img ${x.blurred ? `data-blview="${x.id}"` : ""} src="/api/thumb?path=${enc(x.thumb)}&v=${enc(x.at)}${x.blurred}" style="width:52px;height:52px;object-fit:cover;border-radius:6px;${x.blurred ? "cursor:zoom-in" : ""}">` : ""}</td>
      <td class="code">${esc(x.code)}</td><td>${esc(x.name)}${x.archived ? ` <span class="small muted">(выставлен)</span>` : ""}</td><td class="small">${esc(x.line)}</td><td>${pill(x)}</td>
      <td class="acts">${x.blurred ? `<button class="sm" data-blview="${x.id}">👁 Было / стало</button><button class="sm" data-blrest="${x.id}" title="Вернуть все оригиналы">↩</button>` : ""}
        ${["done", "error"].includes(x.status) ? `<button class="sm" data-blagain="${x.id}" title="Проверить фото ещё раз">↻</button><button class="sm ghost" data-blforget="${x.id}" title="Убрать из списка (фото останутся как есть)">✕</button>` : ""}</td></tr>`).join("") + `</table>`;
}

function blView(id){
  const x = BL.data.rows.find(r => r.id === id); if(!x) return;
  const t = Date.now();
  const src = (p) => `/api/photo?path=${enc(p)}&v=${t}`;
  const ov = modal(`<div class="mh"><h3>🫥 ${esc(x.code)} — ${esc(x.name)}</h3>${closeX}</div>
    <div class="small muted" style="margin-bottom:8px">Слева — оригинал, справа — что пойдёт в объявление. Нажмите на фото, чтобы открыть крупно.</div>
    <div style="max-height:70vh;overflow:auto">${x.files.map((f, i) => `<div class="row" style="align-items:flex-start;margin-bottom:10px">
      <img data-big="${i}" data-side="orig" src="${src(f.orig)}" style="width:300px;max-height:300px;object-fit:contain;background:#eee;cursor:zoom-in">
      <img data-big="${i}" data-side="new" src="${src(f.path)}" style="width:300px;max-height:300px;object-fit:contain;background:#eee;cursor:zoom-in">
      <div class="small" style="max-width:160px"><b>${esc(f.name)}</b><br>надпись: ${esc(f.text)}<br><br><button class="sm" data-r1="${esc(f.name)}">↩ Вернуть оригинал</button></div></div>`).join("")}</div>`, "wide");
  ov.addEventListener("click", async e => {
    const im = e.target.closest("[data-big]"); if(im) return blBig(x, +im.dataset.big, im.dataset.side, t);
    const b = e.target.closest("[data-r1]"); if(!b) return;
    const r = await act(() => post("/api/blur/restore", {id, name: b.dataset.r1})); if(r){ toast("↩ Оригинал возвращён"); b.closest(".row").style.opacity = .4; b.disabled = true; BL.sig = ""; }
  });
}

// крупный просмотр: стрелки ← → — другое фото, пробел — «было / стало», Esc — закрыть
function blBig(x, i, side, t){
  const el = document.createElement("div");
  el.style.cssText = "position:fixed;inset:0;z-index:10000;background:rgba(0,0,0,.92);display:flex;flex-direction:column;color:#fff";
  const draw = () => {
    const f = x.files[i];
    el.innerHTML = `<div style="display:flex;gap:8px;align-items:center;padding:10px 14px">
        <b>Фото ${i + 1} из ${x.files.length} — ${esc(f.name)}</b>
        <button data-s="orig" class="${side === "orig" ? "primary" : ""}">Было (оригинал)</button>
        <button data-s="new" class="${side === "new" ? "primary" : ""}">Стало (замылено)</button>
        <span style="flex:1"></span><span class="small" style="opacity:.7">← → другое фото · пробел — было/стало · Esc — закрыть</span>
        <button data-a="close">✕ Закрыть</button></div>
      <div style="flex:1;display:flex;align-items:center;justify-content:center;position:relative;min-height:0">
        <button data-a="prev" style="position:absolute;left:12px;font-size:28px">‹</button>
        <img src="/api/photo?path=${enc(side === "orig" ? f.orig : f.path)}&v=${t}" style="max-width:96%;max-height:100%;object-fit:contain">
        <button data-a="next" style="position:absolute;right:12px;font-size:28px">›</button></div>`;
  };
  const close = () => { el.remove(); removeEventListener("keydown", key, true); };
  const key = e => {
    if(e.key === "Escape"){ e.stopPropagation(); close(); }
    else if(e.key === "ArrowLeft"){ i = (i - 1 + x.files.length) % x.files.length; draw(); }
    else if(e.key === "ArrowRight"){ i = (i + 1) % x.files.length; draw(); }
    else if(e.key === " "){ e.preventDefault(); side = side === "orig" ? "new" : "orig"; draw(); }
  };
  el.addEventListener("click", e => {
    const s = e.target.closest("[data-s]"); if(s){ side = s.dataset.s; return draw(); }
    const a = e.target.closest("[data-a]"); if(!a) return;
    if(a.dataset.a === "close") close();
    if(a.dataset.a === "prev"){ i = (i - 1 + x.files.length) % x.files.length; draw(); }
    if(a.dataset.a === "next"){ i = (i + 1) % x.files.length; draw(); }
  });
  addEventListener("keydown", key, true);
  draw(); document.body.appendChild(el);
}
