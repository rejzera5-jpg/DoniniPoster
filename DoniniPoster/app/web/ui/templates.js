// «Шаблоны Donini»: Donini Manager — тексты объявлений для всех стран.
// ---------- шаблоны Donini Manager ----------
let MGR_TPL = null;
PAGES.tpl = { show(){ drawTpl(); }, refresh(){} };
// Выбор — по очереди: «Ручки → шаблон «Ручки»». Так сразу видно, из какого шаблона берётся текст каждой очереди.
function drawTpl(){
  const types = META.types.slice(), tById = id => types.find(t => t.id === id);
  const queues = Q.queues.filter(q => q.template && tById(q.template));
  const used = id => queues.filter(q => q.template === id).map(q => q.name);
  const free = types.filter(t => !used(t.id).length);
  let cur = MGR_TPL || store("plt_productType") || (queues[0] || {}).template || (types[0] || {}).id;
  if(!tById(cur)) cur = (types[0] || {}).id;
  let curQ = store("plt_tplQueue");
  if(MGR_TPL || !queues.some(q => q.id === curQ && q.template === cur)) curQ = (queues.find(q => q.template === cur) || {}).id || "";
  store("plt_productType", cur); store("plt_tplQueue", curQ); MGR_TPL = null;
  const opt = (val, q, label, sel) => `<option value="${esc(val)}" data-q="${esc(q)}" ${sel ? "selected" : ""}>${esc(label)}</option>`;
  const users = used(cur);
  $("#page-tpl").innerHTML = `<h1>Шаблоны Donini</h1><div class="row" style="margin-bottom:6px"><label class="field" style="min-width:360px">Текст для очереди
      <select id="mgrSel"><optgroup label="Очереди — из какого шаблона берётся текст">${queues.map(q => opt(q.template, q.id, `${q.name}  →  шаблон «${tById(q.template).label}»`, q.id === curQ)).join("")}</optgroup>
        ${free.length ? `<optgroup label="Шаблоны, которые не стоят ни у одной очереди">${free.map(t => opt(t.id, "", t.label, !curQ && t.id === cur)).join("")}</optgroup>` : ""}</select></label>
    <div class="small muted" style="flex:1;min-width:260px">Правки сразу сохраняются и применяются ко всем товарам с этим шаблоном (кроме товаров со своим текстом ✏️). Поменять шаблон очереди — «⚙️ Настройки очереди».</div>
    <button id="tplImp">⤵ Импорт кода шаблонов</button></div>
    <div class="banner info" style="margin-bottom:10px"><div class="t">Сейчас открыт шаблон <b>«${esc((tById(cur) || {}).label || cur)}»</b>.
      ${users.length ? `Из него берут текст очереди: <b>${users.map(esc).join(", ")}</b>${users.length > 1 ? " — правка поменяет текст у всех этих очередей" : ""}.` : "Ни одна очередь его не использует."}</div></div>
    <iframe class="mgr" id="mgrFrame" src="/manager"></iframe>`;
  $("#mgrSel").onchange = e => { const o = e.target.selectedOptions[0]; store("plt_productType", e.target.value); store("plt_tplQueue", o.dataset.q || ""); drawTpl(); };
  $("#tplImp").onclick = () => {
    const ov = modal(`<div class="mh"><h3>Импорт шаблонов из Donini Manager</h3>${closeX}</div>
      <div class="small muted">В Donini нажмите «Скопировать мои шаблоны текста» и вставьте код сюда. В тексте можно писать <b>{size}</b>.</div>
      <textarea id="tplCode" rows="4" placeholder="PLT-ШАБЛОНЫ-1:..."></textarea><div class="row"><button class="primary" id="tplGo">Импортировать</button><button data-x>Отмена</button></div>`);
    $("#tplGo", ov).onclick = async () => { const r = await act(() => post("/api/templates/import", {code: $("#tplCode", ov).value})); if(r){ META = await api("/api/meta"); ov.remove(); toast(`Импортировано шаблонов: ${r.count}`); drawTpl(); } };
  };
}

