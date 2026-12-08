"""Веб-интерфейс программы (открывается в браузере: http://127.0.0.1:8765)."""
import asyncio
import shutil
import os
import subprocess
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse

from . import config as C
from . import images, telegram
from .templates import (ALL_LANGS, LANG_NAMES, build_texts, convert_price, decode_donini_code, list_types)

WEB = Path(__file__).parent / "web"


ALL_BAD = "Все фото недокачанные (файлы обрезаны — размытые/пустые). Скачайте фото этого товара заново или выберите фото в карточке 🗂"
NO_PRICE = "Нет цены — впишите цену в очереди (без цены OLX и другие доски не дают выставить)"
_noprice_logged = set()  # товары без цены, о которых уже написали в журнал (чтобы не писать каждые несколько секунд)


def create_app(engine):
    app = FastAPI(title="Donini Poster")
    # помощник в вашем браузере (olx.pl и т.д.) обращается к программе на этом компьютере
    app.add_middleware(CORSMiddleware, allow_origin_regex=r"https://([a-z0-9-]+\.)*(olx\.(pl|ro|pt|bg|ua|kz|uz)|sbazar\.cz|jofogas\.hu|vatera\.hu|kleinanzeigen\.de|marktplaats\.nl|milanuncios\.com|wallapop\.com)",
                       allow_methods=["*"], allow_headers=["*"])

    _ext_seen = {}
    _ext_copies = {}  # id расширения → браузер, когда было, отвечает ли через «мост» (новая версия)

    @app.middleware("http")
    async def private_network(request, call_next):
        # запросы от расширения Donini (любой версии) — запоминаем, в каком браузере оно живёт и какая это копия.
        # Окно программы (WebView2/Edge) сюда не попадает: у расширения адрес «chrome-extension://…»
        origin = request.headers.get("origin", "")
        path = request.url.path
        if origin.startswith(("chrome-extension://", "extension://")) or path.startswith("/api/bridge/poll"):
            import time as _t
            ua = request.headers.get("user-agent", "")
            key = request.query_params.get("b") or (
                "yandex" if "YaBrowser" in ua else "edge" if "Edg/" in ua else "opera" if "OPR/" in ua
                else "vivaldi" if "Vivaldi" in ua else "chrome" if "Chrome/" in ua else None)
            ext_id = origin.split("://", 1)[1].strip("/") if "://" in origin else "?"
            if key:
                info = _ext_copies.setdefault(ext_id, {"browser": key, "first": _t.time()})
                info.update(browser=key, last=_t.time())
                if path.startswith("/api/bridge/poll"):
                    info["poll"] = _t.time()
                    info["version"] = request.query_params.get("v")
                _ext_seen[key] = _t.time()
                if engine.cfg.get("_ext_browser") != key and not any(
                        k != key and _t.time() - t < 60 for k, t in _ext_seen.items()):
                    cfg = C.load_config()
                    cfg["_ext_browser"] = key
                    C.save_config(cfg)
                    engine.cfg = C.load_config()
                    engine.log(f"🧩 Расширение Donini работает в браузере: {key}")
        resp = await call_next(request)
        resp.headers["Access-Control-Allow-Private-Network"] = "true"
        return resp

    def site_view(s):
        sc = s.get("scenarios") or {}
        return {
            "id": s["id"], "name": s["name"], "lang": s["lang"], "start_url": s["start_url"],
            "enabled": s.get("enabled", True), "type": s.get("type", "scenario"), "plugin": s.get("plugin", ""),
            "min_interval_min": s.get("min_interval_min"), "jitter_pct": s.get("jitter_pct"),
            "daily_limit": s.get("daily_limit"), "max_photos": s.get("max_photos"), "title_spaces": s.get("title_spaces", 0),
            "confirm_before_publish": s.get("confirm_before_publish", False),
            "currency": s.get("currency", ""), "title_brand": bool(s.get("title_brand", s["id"] in ("vatera", "njukalo", "njuskalo"))),
            "no_browser": bool(s.get("no_browser")),
            "scenarios": {k: len(v) for k, v in sc.items()},
            "has_publish": {k: any(st["action"] == "publish" for st in v) for k, v in sc.items()},
            "status": engine.site_status.get(s["id"], "—"),
            "today": engine.today_count(s["id"]),
        }

    # с версии 6.0 главное окно — новое (app/web/v6), прежнее окно 5.0 — по «/v5» (оно же открыто внутри 6.0 для Аккаунтов и Настроек)
    @app.get("/", response_class=HTMLResponse)
    async def index():
        return HTMLResponse((WEB / "v6" / "index.html").read_text("utf-8"), headers={"Cache-Control": "no-store"})

    @app.get("/v5", response_class=HTMLResponse)
    async def index_v5():
        return HTMLResponse((WEB / "index.html").read_text("utf-8"), headers={"Cache-Control": "no-store"})

    @app.get("/ui/{name}")
    async def ui_file(name: str):
        f = WEB / "ui" / name
        if "/" in name or "\\" in name or ".." in name or not f.is_file():
            raise HTTPException(404)
        mt = {".js": "text/javascript", ".css": "text/css"}.get(f.suffix, "application/octet-stream")
        return FileResponse(f, media_type=mt + ("; charset=utf-8" if f.suffix in (".js", ".css") else ""), headers={"Cache-Control": "no-store"})

    # окно 6.0 (то же самое, что «/»)
    V6 = WEB / "v6"

    @app.get("/v6", response_class=HTMLResponse)
    async def v6_index():
        return HTMLResponse((V6 / "index.html").read_text("utf-8"), headers={"Cache-Control": "no-store"})

    @app.get("/v6/{path:path}")
    async def v6_file(path: str):
        f = (V6 / path).resolve()
        if not f.is_file() or V6.resolve() not in f.parents:
            raise HTTPException(404)
        mt = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8"}.get(f.suffix, None)
        return FileResponse(f, media_type=mt, headers={"Cache-Control": "no-store"})

    @app.get("/old", response_class=HTMLResponse)
    async def classic():
        """Прежнее окно программы — запасное; новое окно открывает из него отдельные страницы (Инструменты)."""
        return HTMLResponse((WEB / "classic.html").read_text("utf-8"), headers={"Cache-Control": "no-store"})

    @app.get("/api/logs")
    async def logs(n: int = 300):
        return {"logs": list(engine.logs)[-max(1, min(n, 400)):]}

    @app.get("/api/state")
    async def state(history: int = 0):
        prods = list(engine.state["products"].values())
        active = [p for p in prods if p["status"] != "archived"]
        archived = sorted([p for p in prods if p["status"] == "archived"], key=lambda p: p.get("archived_at", ""), reverse=True)
        active.sort(key=lambda p: p["added"])
        return {
            "paused": engine.paused,
            "version": getattr(engine, "version", "?"),
            "browser": engine.cfg.get("browser_channel") or "встроенный",
            "recording": engine.recording and {"site": engine.recording["site"], "line": engine.recording["line"]},
            "pinned": engine.browser.pinned,
            "work_hours_now": engine.in_work_hours(),
            "work_hours": engine.cfg.get("work_hours", [0, 24]),
            "sites": [site_view(s) for s in C.load_sites()],
            "lines": engine.cfg["lines"],
            "photo_qc": engine.cfg.get("photo_qc") or "normal",
            "products": active + archived[: (200 if history else 20)],
            "counter": engine.cfg.get("code_counter"),
            "logs": list(engine.logs)[-150:],
            "queue_root": engine.cfg["queue_root"],
            "telegram_ok": bool(engine.cfg["telegram"].get("token") and engine.cfg["telegram"].get("chat_id")),
        }

    @app.get("/favicon.ico")
    async def favicon():
        return FileResponse(WEB / "icon.ico", media_type="image/x-icon")

    @app.get("/icon.png")
    async def icon_png():
        return FileResponse(WEB / "icon.png", media_type="image/png")

    @app.get("/logo.png")
    async def logo_png():
        f = WEB / "store_logo.png"
        if not f.exists():
            raise HTTPException(404)
        return FileResponse(f, media_type="image/png")

    # ---------- Donini Manager внутри программы ----------
    @app.get("/manager", response_class=HTMLResponse)
    async def manager_page():
        f = WEB / "manager.html"
        if not f.exists():
            raise HTTPException(404, "Donini Manager не найден")
        return HTMLResponse(f.read_text("utf-8"), headers={"Cache-Control": "no-store"})

    @app.get("/api/manager/data")
    async def manager_data():
        import json as _json
        f = C.DATA / "manager_overrides.json"
        raw = f.read_text("utf-8") if f.exists() else ""
        try:
            ov = _json.loads(raw) if raw else {}
        except Exception:
            ov = {}
        import hashlib as _h
        return {"customTypes": engine.cfg.get("custom_templates", []), "overrides": ov,
                "rev": _h.md5(raw.encode("utf-8")).hexdigest()[:12]}

    # ---------- источники фото: альбомы 微商相册 и свой сайт ----------
    SHOPS = C.DATA / "szwego_shops.json"

    def _shops():
        import json as _json
        try:
            return _json.loads(SHOPS.read_text("utf-8"))
        except Exception:
            return {}

    @app.post("/api/szwego/shop")
    async def szwego_shop(req: Request):
        import json as _json
        import time as _t
        d = await req.json()
        sid = str(d.get("id") or "").strip()
        if not sid:
            return {"ok": False}
        shops = _shops()
        old = shops.get(sid) or {}
        shops[sid] = {"id": sid, "name": old.get("alias") or d.get("name") or old.get("name") or sid, "alias": old.get("alias", ""),
                      "url": d.get("url") or old.get("url"), "tags": d.get("tags") or old.get("tags") or [], "seen": _t.time()}
        SHOPS.write_text(_json.dumps(shops, ensure_ascii=False, indent=1), "utf-8")
        if d.get("sample"):  # образец альбома — чтобы подстроить скачивание под то, как у поставщика лежат товары
            import re as _re
            (C.DATA / f"szwego_sample_{_re.sub(r'[^A-Za-z0-9_-]', '', sid)[:40]}.json").write_text(
                _json.dumps(d["sample"], ensure_ascii=False, indent=1)[:3_000_000], "utf-8")
        return {"ok": True}

    @app.get("/api/szwego/shops")
    async def szwego_shops():
        return {"shops": sorted(_shops().values(), key=lambda x: -(x.get("seen") or 0))}

    @app.post("/api/szwego/shop/rename")
    async def szwego_rename(req: Request):
        import json as _json
        d = await req.json()
        shops = _shops()
        sh = shops.get(str(d.get("id")))
        if sh is None:
            raise HTTPException(404)
        if d.get("delete"):
            shops.pop(str(d.get("id")))
        else:
            sh["alias"] = sh["name"] = (d.get("name") or "").strip() or sh["name"]
        SHOPS.write_text(_json.dumps(shops, ensure_ascii=False, indent=1), "utf-8")
        if d.get("sample"):  # образец альбома — чтобы подстроить скачивание под то, как у поставщика лежат товары
            import re as _re
            (C.DATA / f"szwego_sample_{_re.sub(r'[^A-Za-z0-9_-]', '', sid)[:40]}.json").write_text(
                _json.dumps(d["sample"], ensure_ascii=False, indent=1)[:3_000_000], "utf-8")
        return {"ok": True}

    @app.get("/api/woo/lists")
    async def woo_lists():
        try:
            woo = _woo_mod().Woo(engine.cfg)
            return await asyncio.to_thread(woo.lists)
        except Exception as e:
            raise HTTPException(400, f"Сайт не подключён: {e}")

    @app.post("/api/woo/pull")
    async def woo_pull(req: Request):
        from . import sources
        d = await req.json()
        if sources.STATE["running"]:
            return {"ok": False, "error": "Уже скачиваю — подождите"}
        line = next((l for l in engine.cfg["lines"] if l["id"] == d.get("line")), None)
        if not line or line["id"] == "site":
            raise HTTPException(400, "Выберите вид товара для досок")
        try:
            woo = _woo_mod().Woo(engine.cfg)
        except Exception as e:
            raise HTTPException(400, f"Сайт не подключён: {e}")
        import threading
        threading.Thread(target=sources.pull_from_woo, daemon=True,
                         args=(woo, engine.cfg, line, d.get("category") or "", (d.get("search") or "").strip(),
                               max(1, min(1000, int(d.get("limit") or 50))), d.get("only_new", True) is not False, engine.log)).start()
        return {"ok": True}

    # ---------- каталог своего сайта: товары с фото, клик — в очередь ----------
    _cat_cache = {}

    def _brand_attr(woo):
        w = engine.cfg.get("woo") or {}
        aid = w.get("brand_attr")
        if "attrs" not in _cat_cache:
            _cat_cache["attrs"] = woo.wc("products/attributes") or []
        attrs = _cat_cache["attrs"]
        a = next((x for x in attrs if str(x.get("id")) == str(aid)), None) if aid else None
        if not a:
            a = next((x for x in attrs if any(n in (x.get("name") or "").lower() for n in ("marka", "brand", "бренд"))), None)
        return a

    @app.get("/api/woo/brands")
    async def woo_brands():
        try:
            woo = _woo_mod().Woo(engine.cfg)
            def get():
                a = _brand_attr(woo)
                if not a:
                    return []
                terms = woo.wc_all(f"products/attributes/{a['id']}/terms", {"orderby": "name", "hide_empty": "true"})
                return [{"id": t["id"], "name": t["name"], "count": t.get("count", 0)} for t in terms]
            return {"brands": await asyncio.to_thread(get)}
        except Exception as e:
            raise HTTPException(400, f"Сайт не подключён: {e}")

    def _in_queue_woo():
        """Товары сайта, которые СЕЙЧАС лежат в очереди (не «когда-то скачивали»): по папке скачивания и по коду."""
        from . import sources
        queued = [p for p in engine.state["products"].values() if p.get("status") != "archived"]
        folders = {Path(p.get("folder") or "").name for p in queued}
        codes = {str(p.get("code")) for p in queued}
        ids = {wid for wid, folder in sources._seen().items() if folder in folders}
        return ids, codes

    @app.get("/api/woo/catalog_ids")
    async def woo_catalog_ids(category: str = "", brand: str = "", search: str = "", no_men: int = 0):
        """Все товары сайта по фильтру (категория + бренд + поиск) — для кнопки «Скачать все»."""
        from . import sources
        try:
            woo = _woo_mod().Woo(engine.cfg)
        except Exception as e:
            raise HTTPException(400, f"Сайт не подключён: {e}")

        def get():
            params = {"status": "publish", "orderby": "date", "order": "desc", "per_page": 100, "_fields": "id,images,sku,name"}
            if category:
                params["category"] = category
            if search:
                params["search"] = search
            if brand:
                a = _brand_attr(woo)
                if a:
                    params["attribute"] = a.get("slug") or f"pa_{a['id']}"
                    params["attribute_term"] = brand
            out = []
            for page in range(1, 31):  # до 3000 товаров
                chunk = woo.wc("products", params={**params, "page": page}) or []
                out += chunk
                if len(chunk) < 100:
                    break
            return out
        try:
            prods = await asyncio.to_thread(get)
        except Exception as e:
            raise HTTPException(400, f"Сайт doninisklep.com сейчас не отвечает — подождите минуту ({str(e)[:80]})")
        inq, codes = _in_queue_woo()
        prods = [p for p in prods if p.get("images")]
        if no_men:  # «без Męska…»: унисекс-товары «Męska damska …» не берём
            import re as _re
            prods = [p for p in prods if not _re.search(r"m[eę]sk|męż|\bmen\b|\bmens\b", p.get("name") or "", _re.I)]
        ids = [p["id"] for p in prods]
        new = [p["id"] for p in prods if str(p["id"]) not in inq and str(p.get("sku") or "-") not in codes]
        return {"total": len(ids), "ids": ids, "new": new}

    @app.get("/api/woo/catalog")
    async def woo_catalog(category: str = "", brand: str = "", search: str = "", page: int = 1):
        from . import sources
        try:
            woo = _woo_mod().Woo(engine.cfg)
        except Exception as e:
            raise HTTPException(400, f"Сайт не подключён: {e}")
        w = engine.cfg.get("woo") or {}

        def get():
            params = {"status": "publish", "orderby": "date", "order": "desc", "per_page": 40, "page": max(1, page),
                      "_fields": "id,name,images,attributes,dimensions,price,regular_price,sku,permalink"}
            if category:
                params["category"] = category
            if search:
                params["search"] = search
            if brand:
                a = _brand_attr(woo)
                if a:
                    params["attribute"] = a.get("slug") or f"pa_{a['id']}"
                    params["attribute_term"] = brand
            res = woo.wc("products", params=params) or []
            total = None
            if page <= 1:  # сколько всего товаров по фильтру — из заголовка X-WP-Total (одним лёгким запросом)
                try:
                    import urllib.request as _ur, urllib.parse as _up
                    q = {k: v for k, v in params.items() if k not in ("page", "_fields")}
                    q.update(per_page=1, _fields="id", consumer_key=woo.w["ck"], consumer_secret=woo.w["cs"])
                    req = _ur.Request(f"{woo.base}/wp-json/wc/v3/products?{_up.urlencode(q)}", headers=woo._wc_headers())
                    with _ur.urlopen(req, timeout=30) as r:
                        total = int(r.headers.get("X-WP-Total") or 0) or None
                except Exception:
                    total = None
            return res, total
        try:
            prods, total = await asyncio.to_thread(get)
        except Exception as e:
            raise HTTPException(400, f"Сайт doninisklep.com сейчас не отвечает — подождите минуту и обновите ({str(e)[:80]})")
        inq, in_queue = _in_queue_woo()  # что СЕЙЧАС лежит в очереди (по папке скачивания и по коду = артикулу)
        # что добавляли в очередь КОГДА-ЛИБО (уже выставленные / убранные тоже) — и когда
        seen = sources._seen()
        by_folder, by_code = {}, {}
        for q in engine.state["products"].values():
            d = str(q.get("added") or "")[:10]
            by_folder[Path(q.get("folder") or "").name] = d
            by_code[str(q.get("code"))] = d
        out = []
        for p in prods:
            wid, sku = str(p["id"]), str(p.get("sku") or "-")
            was = None
            if wid in seen:
                was = by_folder.get(seen[wid]) or "давно"
            elif sku in by_code:
                was = by_code[sku] or "давно"
            b, size = sources.product_info(p, w)
            imgs = p.get("images") or []
            out.append({"id": p["id"], "name": p.get("name"), "brand": b, "size": size, "sku": p.get("sku") or "",
                        "price": p.get("regular_price") or p.get("price") or "", "photos": len(imgs),
                        "img": imgs[0].get("src") if imgs else "", "url": p.get("permalink"),
                        "pulled": str(p["id"]) in inq or str(p.get("sku") or "-") in in_queue,
                        "in_queue": str(p["id"]) in inq or str(p.get("sku") or "-") in in_queue,
                        "was_added": was})
        return {"products": out, "more": len(prods) >= 40, "total": total}

    # категория товара на сайте → вид товара в программе (с нужным шаблоном текста); нет такого — создаём
    AUTO_KINDS = [
        (r"чехл|etui|\bcase|obudow", "phonecases", "Чехлы"),
        (r"ручк|długopis|piór|\bpen\b|stylo", "pens", "Ручки"),
        (r"костюм|komplet|dres(?!s)|tracksuit", "suits", "Костюмы"),
        (r"кеп|czapk\w* z daszk|daszk|\bcap", "caps", "Кепки"),
        (r"галст|krawat|\btie", "ties", "Галстуки"),
        (r"кошел|portfel|portmon|wallet", "wallets", "Кошельки"),
        (r"рем[ен]|pas(ek|ki)\b|belt", "belts", "Ремни"),
        (r"пухов|куртк|kurtk|puch|jacket", "downjackets", "Пуховики"),
        (r"шарф|платок|szal|apaszk|scarf", "scarves", "Шарфы"),
        (r"шапк|czapk|beanie|hat\b", "hats", "Шапки"),
        (r"обув|buty|but\b|sneak|shoe", "shoes", "Обувь"),
        (r"купальн|strój|kostium|swim", "swimsuits", "Купальники"),
        (r"спорт.*сумк|torb\w* sport|sport", "sportbags", "Спортивные сумки"),
        (r"сумк|рюкзак|torb|torebk|plecak|bag", "bags", "Сумки"),
    ]
    import threading as _th
    _auto_lock = _th.Lock()

    def _auto_line(p):
        import re as _re
        text = " ".join(f"{c.get('name', '')} {c.get('slug', '')}" for c in p.get("categories") or []).lower()
        tpl = name = None
        for pat, t, nm in AUTO_KINDS:
            if _re.search(pat, text):
                tpl, name = t, nm
                break
        if not tpl:  # по категории не понять — по названию товара
            nm_text = (p.get("name") or "").lower()
            for pat, t, nm in AUTO_KINDS:
                if _re.search(pat, nm_text):
                    tpl, name = t, nm
                    break
        with _auto_lock:
            lines = [l for l in engine.cfg["lines"] if l["id"] != "site"]
            if not tpl:
                return lines[0]
            for l in lines:
                if l.get("template") == tpl or l["name"].strip().lower() == name.lower():
                    return l
            base = next((l for l in lines if l["name"].lower().startswith("сумк")), lines[0] if lines else {"sites": []})
            new = {"id": f"auto_{tpl}", "name": name, "folder": name, "template": tpl, "default_size": "",
                   "default_price": 0, "sites": list(base.get("sites") or []), "counter": 0}
            cfg = C.load_config()
            cfg["lines"].append(new)
            C.save_config(cfg)
            engine.cfg = C.load_config()
            engine.log(f"🆕 Создан вид товара «{name}» (шаблон текста: {name}, сайты как у «{base.get('name', '')}»). "
                       f"Проверьте сайты в «Виды товара» и запишите сценарии с нужной категорией")
            return next(l for l in engine.cfg["lines"] if l["id"] == new["id"])

    @app.post("/api/woo/pull_ids")
    async def woo_pull_ids(req: Request):
        from . import sources
        d = await req.json()
        resolve = None
        if d.get("line") == "__auto":
            resolve = _auto_line
            line = next((l for l in engine.cfg["lines"] if l["id"] != "site"), None)
        else:
            line = next((l for l in engine.cfg["lines"] if l["id"] == d.get("line")), None)
        if not line or line["id"] == "site":
            raise HTTPException(400, "Выберите вид товара для досок")
        ids = [int(x) for x in d.get("ids") or [] if str(x).isdigit()][:500]
        if not ids:
            return {"ok": False, "error": "Ничего не выбрано"}
        woo = _woo_mod().Woo(engine.cfg)
        import threading
        threading.Thread(target=sources.pull_ids, args=(woo, engine.cfg, line, ids, engine.log, resolve), daemon=True).start()
        return {"ok": True}

    @app.get("/api/woo/pull/status")
    async def woo_pull_status():
        from . import sources
        return {k: v for k, v in sources.STATE.items() if k != "stop"}

    @app.post("/api/woo/pull/stop")
    async def woo_pull_stop():
        from . import sources
        sources.STATE["stop"] = True
        return {"ok": True}

    # ---------- мост окна программы с расширением Donini в Chrome ----------
    # Окно программы — отдельное приложение, расширение живёт в Chrome. Расширение постоянно спрашивает
    # программу «есть команда?» (/api/bridge/poll), выполняет и присылает результат (/api/bridge/result).
    import itertools
    import time as _time
    bridge = {"q": asyncio.Queue(), "wait": {}, "seen": 0.0, "version": None, "ids": itertools.count(1), "by": {}}

    def _preferred_browser():
        fn = getattr(engine, "pick_browser", None)
        try:
            return fn() if fn else None
        except Exception:
            return None

    @app.get("/api/bridge/poll")
    async def bridge_poll(v: str = "", b: str = ""):
        now = _time.time()
        if b:
            bridge["by"][b] = now
            if engine.cfg.get("_ext_browser") != b and not any(k != b and now - t < 45 for k, t in bridge["by"].items()):
                cfg = C.load_config()
                cfg["_ext_browser"] = b
                C.save_config(cfg)
                engine.cfg = C.load_config()
        bridge["seen"] = now
        bridge["version"] = v or bridge["version"]
        # программа обновилась, а расширение в браузере ещё старое — просим его перезагрузиться само
        try:
            import json as _json
            disk = _json.loads((C.ROOT / "extension" / "manifest.json").read_text("utf-8")).get("version", "")
            vt = lambda x: tuple(int(n) for n in str(x).split(".") if n.isdigit())
            if v and disk and vt(disk) > vt(v) and now - bridge.get("reload_at", 0) > 600:
                bridge["reload_at"] = now
                engine.log(f"🧩 Обновляю расширение в браузере: {v} → {disk}")
                return {"cmd": None, "reload": True}
        except Exception:
            pass
        end = _time.time() + 20
        while _time.time() < end:
            try:
                cmd = await asyncio.wait_for(bridge["q"].get(), timeout=max(0.1, end - _time.time()))
            except asyncio.TimeoutError:
                break
            fut = bridge["wait"].get(cmd["id"])
            if fut and not fut.done():
                bridge["seen"] = _time.time()
                return {"cmd": cmd}
        bridge["seen"] = _time.time()
        return {"cmd": None}

    @app.post("/api/bridge/result")
    async def bridge_result(req: Request):
        data = await req.json()
        fut = bridge["wait"].get(data.get("id"))
        if fut and not fut.done():
            fut.set_result(data.get("result"))
        return {"ok": True}

    def bridge_online():
        return _time.time() - bridge["seen"] < 45

    @app.get("/api/bridge/status")
    async def bridge_status():
        return {"online": bridge_online(), "version": bridge["version"]}

    async def bridge_send(msg, timeout=20):
        if not bridge_online():
            return {"ok": False, "offline": True, "error": "Расширение Donini в Chrome не отвечает"}
        cid = next(bridge["ids"])
        fut = asyncio.get_event_loop().create_future()
        bridge["wait"][cid] = fut
        await bridge["q"].put({"id": cid, "msg": msg})
        try:
            res = await asyncio.wait_for(fut, timeout=float(timeout or 20))
            return {"ok": True, "result": res}
        except asyncio.TimeoutError:
            return {"ok": False, "error": "Расширение не ответило вовремя"}
        finally:
            bridge["wait"].pop(cid, None)

    @app.post("/api/bridge/cmd")
    async def bridge_cmd(req: Request):
        data = await req.json()
        return await bridge_send(data.get("msg") or {}, data.get("timeout") or 20)

    # ---------- очереди: Старт / Пауза / Стоп (новое окно программы) ----------
    # Программа сама держит авто-режим расширения: есть запущенные очереди и товары — включает его,
    # нет — выключает. Так выставление продолжается и после перезагрузки компьютера, без кнопок в браузере.
    sup = {"known": set(), "last_start": 0.0, "offline_since": None, "warned": False, "resumed": False, "auto": None}

    def board_lines(state=None):
        return [l for l in engine.cfg["lines"] if l["id"] != "site" and (state is None or C.line_run(l) == state)]

    def ext_site_ids():
        return {s["id"] for s in ext_sites()}

    def running_sites(lines):
        ids = ext_site_ids()
        return sorted({sid for l in lines for sid in l.get("sites", []) if sid in ids})

    def sync_site_line():
        """Очередь «Мой сайт» = загрузка на doninisklep.com (работает в программе, без браузера)."""
        line = engine.line("site")
        site = C.get_site("doninisklep")
        if not line or not site:
            return
        # загрузка на свой сайт работает, пока запущена хоть одна очередь, у которой выбран этот сайт
        # («Мой сайт», «Бижутерия»…); какие именно товары грузить — смотрит сам загрузчик (только из запущенных очередей)
        # кнопки «Мой сайт» — главный выключатель загрузки на сайт: Стоп/Пауза там останавливает загрузку
        # из всех очередей («Бижутерия» и др.); Старт очереди с галочкой «мой сайт» сам включает «Мой сайт»
        want = C.line_run(line) == "run"
        if bool(site.get("enabled")) != want:
            w = engine.cfg.get("woo") or {}
            if want and not (w.get("url") and w.get("ck") and w.get("cs") and w.get("wp_user") and w.get("wp_pass")):
                return
            site["enabled"] = want
            C.save_site(site)
            engine.ensure_workers()

    async def supervise_once():
        sync_site_line()
        running = board_lines("run")
        now = _time.time()
        if not bridge_online():
            sup["auto"] = None
            if running and engine.cfg.get("_ext_browser"):
                sup["offline_since"] = sup["offline_since"] or now
                if not sup["warned"] and now - sup["offline_since"] > 240:
                    sup["warned"] = True
                    engine.log("⚠️ Расширение Donini в браузере не отвечает уже 4 минуты — выставление на доски стоит. "
                               "Откройте окно программы: там видно, что сделать")
            return
        if sup["warned"]:
            engine.log("✅ Расширение Donini снова на связи — продолжаю выставление")
        sup["offline_since"], sup["warned"] = None, False
        r = await bridge_send({"type": "status"}, 8)
        if not r.get("ok") or not isinstance(r.get("result"), dict):
            return
        a = r["result"].get("auto")
        sup["auto"] = a
        if getattr(engine, "edit_run", 0) and not (a and a.get("on")) and now - engine.edit_run > 60:
            engine.edit_run = 0
            engine.log("✏️ «Только исправить» закончено — очереди снова выставляют как обычно")
        mine = bool(a and a.get("owner") == "program")
        if not running:
            if mine:
                await bridge_send({"type": "autoStop"}, 10)
            return
        if a and not mine:
            return  # авто-режим запустили вручную в браузере (кнопкой расширения) — не мешаем
        sites = running_sites(running)
        names = ", ".join(l["name"] for l in running)
        if mine:
            if set(a.get("sites") or []) != set(sites) or a.get("lineName") != names:
                await bridge_send({"type": "autoSetLine", "line": "", "lineName": names, "sites": sites}, 10)
            return
        prods = [p for p in ext_state_data(run=1)["products"] if not p.get("edit")]
        if not prods or not sites:
            return
        pend = {p["id"] for p in prods}
        # товары, которые уже пробовали в этом заходе и не вышли (ошибка), не гоняем по кругу: снова — только
        # если появились новые товары или прошло 30 минут
        if not (pend - sup["known"]) and now - sup["last_start"] < 1800:
            return
        p = prods[0]
        sup["known"], sup["last_start"] = pend, now
        res = await bridge_send({"type": "autoStart", "pid": p["id"], "sites": [s["id"] for s in p["sites"]],
                                 "allSites": sites, "line": "", "lineName": names, "owner": "program", "mix": True}, 30)
        if res.get("ok") and (res.get("result") or {}).get("ok") is not False:
            if not sup["resumed"] and engine.__dict__.get("boot_resume"):
                engine.log(f"▶ Программа запущена — продолжаю выставление: {names} (ждут {len(prods)})")
                await engine.notify(f"▶ Donini Poster запущен, продолжаю: {names} (ждут {len(prods)})")
            sup["resumed"] = True

    async def supervisor_loop():
        engine.boot_resume = bool(board_lines("run"))
        await asyncio.sleep(5)
        while True:
            try:
                await supervise_once()
            except Exception as e:
                engine.log(f"Ошибка управления очередями: {e}")
            await asyncio.sleep(6)

    @app.on_event("startup")
    async def _start_supervisor():
        asyncio.create_task(supervisor_loop())
        asyncio.create_task(szwego_site_watch())
        engine._sz_sizes_fixed = True  # размер «25cm» у товаров из WeChat — сразу при запуске программы
        asyncio.create_task(asyncio.to_thread(_szwego_fix_sizes))
        if engine.cfg.get("szwego_drop_cn_photos", True):  # распознавание надписей ставим заранее, в фоне
            from . import cn_text
            asyncio.create_task(asyncio.to_thread(cn_text.engine, engine.log))

    def queue_view(l):
        site_q = l["id"] == "site"
        # «Мой сайт» считает все товары, которые идут на doninisklep.com (и из других очередей — галочка
        # «загружать и на мой сайт»); очереди досок — только свои сайты-доски
        if site_q:
            prods = [p for p in engine.state["products"].values() if "doninisklep" in (p.get("sites") or {}) or p.get("line") == "site"]
            sts = lambda p: [st for sid, st in p["sites"].items() if sid == "doninisklep"]
        else:
            prods = [p for p in engine.state["products"].values() if p.get("line") == l["id"]]
            # очередь только для своего сайта (например «Футболки») — считаем по нему, иначе всегда 0
            own = l.get("sites", []) == ["doninisklep"]
            sts = lambda p: [st for sid, st in p["sites"].items() if (sid == "doninisklep") == own]
        active = [p for p in prods if p["status"] != "archived"]
        today = str(__import__("datetime").date.today())
        waiting = sum(1 for p in active if not p["sites"] or any(st.get("status") in ("pending", "running") for st in sts(p)))
        errors = sum(1 for p in active if any(st.get("status") == "error" for st in sts(p)))
        noprice = 0 if (site_q or l.get("no_price")) else sum(1 for p in active if not float(p.get("price") or 0) > 0)
        done_today = sum(1 for p in prods for st in sts(p)
                         if st.get("status") == "done" and str(st.get("at") or "").startswith(today))
        run = C.line_run(l)
        if l["id"] == "site":
            site = C.get_site("doninisklep") or {}
            working = run == "run" and bool(site.get("enabled"))
            status = engine.site_status.get("doninisklep", "") if working else ""
        else:
            a = sup.get("auto")
            working = run == "run" and bool(a and a.get("owner") == "program")
            status = ""
        return {"id": l["id"], "name": l["name"], "group": l.get("group") or ("main" if l["name"] in C.MAIN_QUEUES else "more"), "no_price": bool(l.get("no_price")),
                "run": run, "working": working, "status": status, "waiting": waiting, "errors": errors, "noprice": noprice,
                "done_today": done_today, "total": len(active), "all": len(prods), "sites": l.get("sites", []), "folder": l.get("folder", ""),
                "template": l.get("template", ""), "default_price": l.get("default_price", 0),
                "default_size": l.get("default_size", ""), "woo_template": l.get("woo_template", ""),
                "woo_price_tpl": bool(l.get("woo_price_tpl")),
                "blur_brand": bool(l.get("blur_brand")),
                "to_site": not site_q and "doninisklep" in l.get("sites", []),
                "also": [x["name"] for x in engine.cfg["lines"] if x["id"] != "site" and "doninisklep" in x.get("sites", [])] if site_q else []}

    @app.get("/api/queues")
    async def queues():
        a = sup.get("auto")
        return {"queues": [queue_view(l) for l in engine.cfg["lines"]], "ext_online": bridge_online(),
                "ext_version": bridge["version"], "ext_browser": engine.cfg.get("_ext_browser"),
                "manual_auto": bool(a and a.get("owner") != "program"), "auto": a,
                "sites": [site_view(s) for s in C.load_sites()],
                "telegram_ok": bool(engine.cfg["telegram"].get("token") and engine.cfg["telegram"].get("chat_id")),
                "version": getattr(engine, "version", "?"), "counter": engine.cfg.get("code_counter"),
                "queue_root": engine.cfg["queue_root"]}

    @app.post("/api/queue/{lid}/run")
    async def queue_run(lid: str, req: Request):
        """state: run | pause | stop. together=False — при старте остальные очереди досок встают на паузу."""
        d = await req.json()
        state = d.get("state")
        if state not in C.RUN_STATES:
            raise HTTPException(400, "неизвестное действие")
        cfg = C.load_config()
        ln = next((l for l in cfg["lines"] if l["id"] == lid), None)
        if not ln:
            raise HTTPException(404, "Нет такой очереди")
        if lid == "site" and state == "run":
            w = cfg.get("woo") or {}
            if not (w.get("url") and w.get("ck") and w.get("cs") and w.get("wp_user") and w.get("wp_pass")):
                raise HTTPException(400, "Сначала подключите сайт: Настройки → Мой сайт")
        if lid != "site" and state == "run" and not ln.get("sites"):
            raise HTTPException(400, f"У очереди «{ln['name']}» не выбраны сайты — выберите их во вкладке «Сайты» этой очереди")
        paused_others = []
        if state == "run" and lid != "site" and not d.get("together"):
            for o in cfg["lines"]:
                if o["id"] not in ("site", lid) and C.line_run(o) == "run":
                    o["run"] = "pause"
                    paused_others.append(o["name"])
        ln["run"] = state
        ln["paused"] = state != "run"  # старое поле — для кнопки расширения в браузере
        C.save_config(cfg)
        engine.cfg = C.load_config()
        if lid == "site" and state == "run":
            n = 0
            for p in engine.state.get("products", {}).values():
                st = (p.get("sites") or {}).get("doninisklep")
                if st and st.get("status") == "error":
                    st.update(status="pending", error=None)
                    n += 1
            if n:
                engine.save()
        if state == "run" and lid != "site" and "doninisklep" in (ln.get("sites") or []):
            sl = next((l for l in cfg["lines"] if l["id"] == "site"), None)
            if sl and C.line_run(sl) != "run":
                sl["run"], sl["paused"] = "run", False
                C.save_config(cfg)
                engine.cfg = C.load_config()
                engine.log(f"Очередь «{sl['name']}»: ▶ запущена (её товары идут и на мой сайт)")
        if state == "run":
            sup["known"], sup["last_start"] = set(), 0.0  # запустить сразу, не ждать
        if state != "run" and lid != "site" and not board_lines("run"):
            # все очереди досок стоят — останавливаем авто-режим расширения, даже если его запускали в браузере
            await bridge_send({"type": "autoStop", "reason": "остановлено в программе"}, 10)
        if state == "stop" and lid != "site":
            pids = [p["id"] for p in engine.state["products"].values() if p.get("line") == lid]
            await bridge_send({"type": "closeJobs", "pids": pids}, 15)
        words = {"run": "▶ запущена", "pause": "⏸ пауза (текущий товар доделается)", "stop": "■ остановлена"}
        if lid == "site" and state != "run":
            words[state] += " — загрузка на сайт из всех очередей стоит"
        engine.log(f"Очередь «{ln['name']}»: {words[state]}" + (f"; на паузу: {', '.join(paused_others)}" if paused_others else ""))
        try:
            await supervise_once()
        except Exception:
            pass
        return {"ok": True, "paused_others": paused_others}

    @app.get("/api/queue/{lid}/products")
    async def queue_products(lid: str, tab: str = "wait", limit: int = 300):
        """Товары очереди для списка: wait — ждут, done — опубликованы, err — с ошибкой."""
        from urllib.parse import quote
        names = {s["id"]: s["name"] for s in C.load_sites()}
        out = []
        if lid == "site":
            prods = [p for p in engine.state["products"].values() if p.get("line") == "site" or "doninisklep" in (p.get("sites") or {})]
        else:
            prods = [p for p in engine.state["products"].values() if p.get("line") == lid]
        if tab == "done":
            prods = [p for p in prods if any(st.get("status") == "done" for st in p["sites"].values())]
            prods.sort(key=lambda p: max((str(st.get("at") or "") for st in p["sites"].values()), default=""), reverse=True)
        elif tab == "err":
            prods = [p for p in prods if p["status"] != "archived" and any(st.get("status") == "error" for st in p["sites"].values())]
            prods.sort(key=lambda p: p["added"])
        else:
            prods = [p for p in prods if p["status"] != "archived"
                     and (not p["sites"] or any(st.get("status") in ("pending", "running", "error") for st in p["sites"].values()))]
            prods.sort(key=lambda p: p["added"])
        from .brands import brand_of_product
        for p in prods[:max(1, min(limit, 2000))]:
            ph = p.get("photos") or []
            out.append({"id": p["id"], "code": p["code"], "name": p["name"], "price": p.get("price"), "size": p.get("size", ""),
                        "added": p.get("added"), "photos": len(ph), "archived": p["status"] == "archived",
                        "thumb": "/api/thumb?path=" + quote(ph[0]) if ph else "",
                        "template": p.get("template") or "", "own_text": bool(p.get("texts")), "no_brand": bool(p.get("no_brand")),
                        "brand": brand_of_product(p), "qc_bad": len(p.get("qc_bad") or {}), "photos_manual": bool(p.get("photos_manual")),
                        "folder": p.get("folder") or "", "archived_at": p.get("archived_at") or "",
                        "sites": [{"id": sid, "name": names.get(sid, sid), "status": st.get("status"), "url": st.get("url") or "",
                                   "at": st.get("at") or "", "error": st.get("error") or "",
                                   "shot": "/api/shot?path=" + quote(st["shot"]) if st.get("shot") else ""}
                                  for sid, st in p["sites"].items()]})
        return {"products": out, "total": len(prods)}

    @app.get("/api/insta")
    async def insta_get():
        from . import insta
        ct = next((t for t in engine.cfg.get("custom_templates") or [] if t.get("id") == "insta"), {"langs": {}})
        return {"cfg": insta.icfg(engine.cfg), "langs": insta.LANGS, "texts": ct.get("langs") or {}, "story_default": insta.STORY_TEXT,
                "status": insta.status(engine.cfg, engine.state)}

    @app.get("/api/insta/story_preview")
    async def insta_story_preview(lang: str = "PL", text: str = ""):
        from . import insta
        p = next((x for x in engine.state["products"].values() if x.get("line") == "insta" and x.get("photos")), None) or             next((x for x in engine.state["products"].values() if x.get("photos") and Path(x["photos"][0]).exists()), None)
        if not p:
            raise HTTPException(404, "нет товара с фото для примера")
        src = next((x for x in p["photos"] if Path(x).exists()), None)
        if not src:
            raise HTTPException(404, "фото не найдено")
        fake = {"id": "_story_preview", "code": p.get("code"), "brand": p.get("brand", ""), "name": p.get("name", ""), "folder": p.get("folder", "")}
        f = await asyncio.to_thread(insta.story_image, fake, src, lang, text or insta.icfg(engine.cfg).get("story_text"))
        return FileResponse(f, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/insta")
    async def insta_set(req: Request):
        from . import insta
        d = await req.json()
        cfg = C.load_config()
        ic = insta.icfg(cfg)
        if d.get("lang") in insta.LANGS:
            ic["lang"] = d["lang"]
            for sid in (insta.POST, insta.STORY):
                s = C.get_site(sid)
                if s:
                    s["lang"] = d["lang"]
                    C.save_site(s)
        for k in ("posts_per_day", "stories_per_day"):
            if k in d:
                ic[k] = max(0, min(50, int(d[k] or 0)))
        if isinstance(d.get("hours"), list) and len(d["hours"]) == 2:
            ic["hours"] = [max(0, min(23, int(d["hours"][0]))), max(1, min(24, int(d["hours"][1])))]
        if "story_text" in d:
            ic["story_text"] = str(d["story_text"] or "").strip()[:40]
        cfg["insta"] = ic
        if isinstance(d.get("texts"), dict):
            ct = next((t for t in cfg.get("custom_templates") or [] if t.get("id") == "insta"), None)
            if ct is not None:
                for lang, tx in d["texts"].items():
                    if lang in insta.LANGS and isinstance(tx, dict):
                        ct["langs"][lang] = {"title": str(tx.get("title") or ""), "body": str(tx.get("body") or "")}
        C.save_config(cfg)
        engine.cfg = C.load_config()
        return {"ok": True}

    @app.post("/api/queue_new")
    async def queue_new(req: Request):
        d = await req.json()
        cfg = C.load_config()
        try:
            line = C.new_line(cfg, d.get("name"), template=d.get("template") or None, sites=d.get("sites") or [],
                              group=d.get("group") or "more")
        except ValueError as e:
            raise HTTPException(400, f"Не получилось: {e}")
        C.save_config(cfg)
        engine.cfg = C.load_config()
        engine.log(f"🗂 Новая очередь «{line['name']}» — папка «Очередь\\{line['folder']}»")
        return {"ok": True, "line": line}

    @app.post("/api/queue/{lid}/edit")
    async def queue_edit(lid: str, req: Request):
        """Название, шаблон, цена/размер по умолчанию, сайты, место (вкладки сверху или «Ещё»)."""
        d = await req.json()
        cfg = C.load_config()
        ln = next((l for l in cfg["lines"] if l["id"] == lid), None)
        if not ln:
            raise HTTPException(404, "Нет такой очереди")
        if "name" in d and str(d["name"]).strip():
            ln["name"] = str(d["name"]).strip()[:60]
        for k in ("template", "default_size"):
            if k in d:
                ln[k] = str(d[k] or "")
        if "default_price" in d:
            try:
                ln["default_price"] = float(str(d["default_price"] or 0).replace(",", "."))
            except ValueError:
                raise HTTPException(400, "Цена — это число")
            if ln["default_price"] > 0:  # товарам очереди без цены — эта цена, и они сразу идут дальше
                for p in engine.state["products"].values():
                    if p.get("line") == lid and p["status"] != "archived" and not float(p.get("price") or 0) > 0:
                        p["price"] = ln["default_price"]
                        _price_ok(p)
                engine.save()
        if "sites" in d and lid != "site":
            known = {s["id"] for s in C.load_sites()}
            keep_site = "doninisklep" in ln.get("sites", [])
            ln["sites"] = [s for s in d["sites"] if s in known and s != "doninisklep"] + (["doninisklep"] if keep_site else [])
        if "to_site" in d and lid != "site":
            ln["sites"] = [s for s in ln.get("sites", []) if s != "doninisklep"] + (["doninisklep"] if d["to_site"] else [])
        if "woo_template" in d:
            ln["woo_template"] = str(d["woo_template"] or "").strip()
        if "woo_price_tpl" in d:
            ln["woo_price_tpl"] = bool(d["woo_price_tpl"])
        if "blur_brand" in d:
            ln["blur_brand"] = bool(d["blur_brand"])
        if d.get("group") in ("main", "more"):
            ln["group"] = d["group"]
        C.save_config(cfg)
        engine.cfg = C.load_config()
        return {"ok": True}

    # ---------- товары перетаскиванием в окно программы (без проводника) ----------
    uploads = {}
    UP_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".bmp", ".gif", ".zip", ".txt"}

    def _line_dir(line_id):
        cfg = engine.cfg
        line = next((l for l in cfg["lines"] if l["id"] == line_id), None)
        if not line:
            raise HTTPException(404, "Нет такого вида товара")
        return Path(cfg["queue_root"]) / line["folder"]

    def _safe_rel(rel):
        parts = [x for x in str(rel).replace("\\", "/").split("/") if x not in ("", ".", "..")]
        parts = ["".join(ch for ch in x if ch not in '<>:"|?*').strip() for x in parts]
        parts = [x for x in parts if x]
        if not parts:
            raise HTTPException(400, "Плохое имя файла")
        return Path(*parts)

    @app.post("/api/upload/begin")
    async def upload_begin(req: Request):
        data = await req.json()
        d = _line_dir(data.get("line"))
        import uuid
        tok = uuid.uuid4().hex[:12]
        tmp = d / f"_загрузка_{tok}"
        tmp.mkdir(parents=True, exist_ok=True)
        uploads[tok] = {"line": data.get("line"), "dir": d, "tmp": tmp}
        return {"ok": True, "token": tok}

    @app.post("/api/upload/file")
    async def upload_file(token: str, rel: str, req: Request):
        u = uploads.get(token)
        if not u:
            raise HTTPException(404, "Загрузка не найдена")
        r = _safe_rel(rel)
        if r.suffix.lower() not in UP_EXT:
            return {"ok": True, "skipped": True}
        dst = u["tmp"] / r
        dst.parent.mkdir(parents=True, exist_ok=True)
        body = await req.body()
        await asyncio.get_event_loop().run_in_executor(None, dst.write_bytes, body)
        return {"ok": True}

    @app.post("/api/upload/end")
    async def upload_end(req: Request):
        import shutil
        data = await req.json()
        u = uploads.pop(data.get("token"), None)
        if not u:
            raise HTTPException(404, "Загрузка не найдена")
        tmp, dest = u["tmp"], u["dir"]
        imgs = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".bmp", ".gif"}

        def has_imgs(p):
            return any(f.is_file() and f.suffix.lower() in imgs for f in p.iterdir())

        def unique(p):
            if not p.exists():
                return p
            i = 2
            while True:
                q = p.with_name(f"{p.name} ({i})")
                if not q.exists():
                    return q
                i += 1

        def finish():
            folders = loose = 0
            # перетащили папку-сборник (например «рюкзаки» со 100 товарами внутри) — берём товары из неё
            items = []
            for e in sorted(tmp.iterdir()):
                if e.is_dir() and not has_imgs(e) and any(x.is_dir() for x in e.iterdir()):
                    items += sorted(x for x in e.iterdir())
                else:
                    items.append(e)
            for e in items:
                if e.is_dir():
                    shutil.move(str(e), str(unique(dest / e.name)))
                    folders += 1
                elif e.is_file():
                    shutil.move(str(e), str(unique(dest / e.name)))
                    loose += 1
            shutil.rmtree(tmp, ignore_errors=True)
            return folders, loose
        folders, loose = await asyncio.get_event_loop().run_in_executor(None, finish)
        line = next((l for l in engine.cfg["lines"] if l["id"] == u["line"]), {})
        engine.log(f"📥 Добавлено перетаскиванием в «{line.get('name', u['line'])}»: товаров {folders}"
                   + (f", отдельных файлов {loose}" if loose else ""))
        return {"ok": True, "folders": folders, "files": loose}

    # автозапуск вместе с Windows (ярлык в папке «Автозагрузка»)
    @app.get("/api/app/autostart")
    async def autostart_get():
        fn = getattr(engine, "autostart_state", None)
        return {"on": bool(fn and await asyncio.get_event_loop().run_in_executor(None, fn)), "available": bool(fn)}

    @app.post("/api/app/autostart")
    async def autostart_set(req: Request):
        data = await req.json()
        fn = getattr(engine, "set_autostart", None)
        if not fn:
            return {"ok": False, "error": "Автозапуск доступен только в Windows"}
        on = bool(data.get("on"))
        cfg = C.load_config()
        cfg["autostart"] = on
        C.save_config(cfg)
        engine.cfg = C.load_config()
        await asyncio.get_event_loop().run_in_executor(None, lambda: fn(on))
        engine.log("🚀 Автозапуск с Windows включён" if on else "Автозапуск с Windows выключен")
        return {"ok": True, "on": on}

    @app.get("/api/app/browser")
    async def app_browser():
        info = getattr(engine, "browser_info", None)
        d = await asyncio.to_thread(info) if info else {"installed": [], "names": {}}
        now = _time.time()
        d["ext_seen"] = sorted({k for k, t in list(bridge["by"].items()) + list(_ext_seen.items()) if now - t < 600})
        d["bridge_online"] = bridge_online()
        d["choice"] = engine.cfg.get("user_browser") or "auto"
        d["declined"] = engine.cfg.get("_browser_declined") or ""
        d["ext_browser"] = engine.cfg.get("_ext_browser") or ""
        return d

    # восстановление из резервной копии: файлы кладём в data/_restore, программа перезапускается и подхватывает их
    @app.post("/api/app/restore")
    async def app_restore(req: Request):
        import io
        import zipfile
        body = await req.body()
        try:
            z = zipfile.ZipFile(io.BytesIO(body))
        except Exception:
            raise HTTPException(400, "Это не архив резервной копии (.zip)")
        names = [n for n in z.namelist() if "/data/" in n.replace("\\", "/") and not n.endswith("/")]
        if not any(n.endswith("data/config.json") for n in names):
            raise HTTPException(400, "В архиве нет настроек — нужен архив «DoniniPoster резервная копия …zip»")
        dst = C.DATA / "_restore"
        import shutil
        shutil.rmtree(dst, ignore_errors=True)
        n = 0
        for name in names:
            rel = name.replace("\\", "/").split("/data/", 1)[1]
            if not rel or ".." in rel or rel in ("log.txt", "window_log.txt"):
                continue
            t = dst / rel
            t.parent.mkdir(parents=True, exist_ok=True)
            raw = z.read(name)
            if rel == "config.json":
                # файл переноса без паролей: пароли и ключи, уже настроенные на этом компьютере, не затираем
                import json as _json
                try:
                    new, cur = _json.loads(raw.decode("utf-8")), _json.loads(C.CONFIG_FILE.read_text("utf-8"))
                    tg_new, tg_cur = new.get("telegram") or {}, cur.get("telegram") or {}
                    for k in ("token", "chat_id"):
                        if not tg_new.get(k) and tg_cur.get(k):
                            tg_new[k] = tg_cur[k]
                    new["telegram"] = tg_new
                    if isinstance(new.get("woo"), dict) and isinstance(cur.get("woo"), dict):
                        for k in ("ck", "cs", "wp_pass"):
                            if not new["woo"].get(k) and cur["woo"].get(k):
                                new["woo"][k] = cur["woo"][k]
                    if not new.get("ai_key") and cur.get("ai_key"):
                        new["ai_key"] = cur["ai_key"]
                    raw = _json.dumps(new, ensure_ascii=False, indent=2).encode("utf-8")
                except Exception:
                    pass
            t.write_bytes(raw)
            n += 1
        engine.log(f"♻️ Восстановление из резервной копии: файлов {n} — перезапускаю программу")
        fn = getattr(engine, "restart_self", None)
        if fn:
            asyncio.get_event_loop().call_later(1.0, fn)
        return {"ok": True, "files": n}

    # ---------- обновления программы (GitHub) ----------
    @app.get("/api/update/status")
    async def update_status(force: int = 0):
        from . import updater
        info = getattr(engine, "update_info", None)
        if force or not info:
            info = await asyncio.to_thread(updater.check, engine.cfg)
            engine.update_info = info
        return {**info, "repo_cfg": engine.cfg.get("update_repo") or "", "source": updater.source(engine.cfg)}

    @app.post("/api/update/source")
    async def update_source(req: Request):
        d = await req.json()
        cfg = C.load_config()
        cfg["update_repo"] = (d.get("repo") or "").strip()
        C.save_config(cfg)
        engine.cfg = C.load_config()
        engine.update_info = None
        return {"ok": True}

    @app.post("/api/update/install")
    async def update_install():
        from . import updater
        info = await asyncio.to_thread(updater.check, engine.cfg)
        if not info.get("available"):
            return {"ok": False, "error": info.get("error") or "У вас последняя версия"}
        try:
            await asyncio.to_thread(updater.download, info, engine.log)
        except Exception as e:
            raise HTTPException(400, f"Не получилось скачать обновление: {e}")
        fn = getattr(engine, "restart_self", None)
        if fn:
            asyncio.get_event_loop().call_later(1.0, fn)
        return {"ok": True, "version": info["latest"]}

    @app.get("/api/ext/diag")
    async def ext_diag():
        """Почему окно программы не видит расширение: какие копии расширения стучатся и отвечают ли они."""
        import time as _t
        now = _t.time()
        names = {"yandex": "Яндекс Браузер", "chrome": "Google Chrome", "edge": "Microsoft Edge", "brave": "Brave",
                 "opera": "Opera", "vivaldi": "Vivaldi"}
        copies = []
        for i, c in _ext_copies.items():
            if now - c.get("last", 0) > 1800:
                continue
            copies.append({"id": i, "browser": names.get(c["browser"], c["browser"]), "ago": int(now - c["last"]),
                           "bridge": bool(c.get("poll") and now - c["poll"] < 60), "version": c.get("version")})
        return {"online": bridge_online(), "copies": copies}

    @app.post("/api/app/browser")
    async def app_browser_set(req: Request):
        d = await req.json()
        cfg = C.load_config()
        if d.get("decline"):
            # «нет, остаюсь на прежнем браузере» — про этот браузер по умолчанию больше не спрашиваем
            cfg["_browser_declined"] = str(d["decline"])
            C.save_config(cfg)
            engine.cfg = C.load_config()
            return {"ok": True}
        cfg["user_browser"] = d.get("choice") or "auto"
        if cfg["user_browser"] != "auto" and cfg.get("_ext_browser") != cfg["user_browser"]:
            cfg.pop("_ext_browser", None)  # расширение в новом браузере программа найдёт сама, когда оно отзовётся
        cfg.pop("_browser_declined", None)
        C.save_config(cfg)
        engine.cfg = C.load_config()
        engine.log(f"🌐 Браузер для досок: {cfg['user_browser']}")
        return {"ok": True}

    @app.post("/api/browser/open_extensions")
    async def browser_open_extensions():
        """Установка расширения в новый браузер: открыть его страницу расширений и папку расширения."""
        from . import main as M
        key = M.pick_browser_key(engine.cfg)
        path = M.browser_path(key) if key else None
        page = "browser://extensions" if key == "yandex" else "edge://extensions" if key == "edge" else \
            "opera://extensions" if key == "opera" else "chrome://extensions"
        if path:
            try:
                subprocess.Popen([path] + M.browser_args() + [page], creationflags=0x08000000)
            except Exception:
                pass
        ext = C.ROOT / "extension"
        if sys.platform.startswith("win"):
            os.startfile(str(ext))  # noqa
        return {"ok": True, "browser": M.BROWSERS[key]["name"] if key else "", "page": page, "folder": str(ext)}

    # копия программы для другого человека: без ваших ключей, очереди, журнала и входов на сайты
    @app.get("/api/app/paths")
    async def app_paths():
        return {"root": str(C.ROOT), "extension": str(C.ROOT / "extension")}

    @app.post("/api/app/export")
    async def app_export(req: Request):
        import zipfile
        from datetime import date as _date
        try:
            d = await req.json()
        except Exception:
            d = {}
        full = bool(d.get("full"))
        # move — перенос на другой компьютер: сценарии, шаблоны, настройки и очереди (без товаров);
        # пароли, ключи и токен Telegram — только если отмечено secrets
        move, secrets = bool(d.get("move")), bool(d.get("secrets"))

        def make():
            root = C.ROOT
            desk = Path(os.path.expanduser("~")) / "Desktop"
            if not desk.exists():
                desk = root.parent
            dst = desk / (f"DoniniPoster резервная копия {_date.today():%Y-%m-%d}.zip" if full else
                          f"DoniniPoster перенос {_date.today():%Y-%m-%d}.zip" if move else "DoniniPoster для передачи.zip")
            skip_dirs = {"__pycache__", "python", "Очередь", "Очередь сайта", "Выставлено", "Скачано WeChat", "_старая_версия", "data"}
            n = 0
            with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
                for p in root.rglob("*"):
                    rel = p.relative_to(root)
                    if not p.is_file() or any(part in skip_dirs for part in rel.parts[:-1]) or rel.parts[0] in skip_dirs:
                        continue
                    if rel.parts[0].startswith("_до_переделки") or rel.parts[0] == "Для GitHub" or rel.suffix == ".zip":
                        continue  # резервная копия старой версии и файлы для GitHub в перенос не нужны
                    if p.name in ("store_icon.done",):
                        continue
                    z.write(p, Path("DoniniPoster") / rel); n += 1
                for p in (root / "data" / "sites").glob("*.json"):  # записанные сценарии сайтов
                    z.write(p, Path("DoniniPoster") / "data" / "sites" / p.name); n += 1
                if move and not full:
                    import json as _json
                    cfg = _json.loads(C.CONFIG_FILE.read_text("utf-8"))
                    if not secrets:
                        cfg["telegram"] = {"token": "", "chat_id": ""}
                        cfg.pop("ai_key", None)
                        if isinstance(cfg.get("woo"), dict):
                            for k in ("ck", "cs", "wp_pass"):
                                cfg["woo"][k] = ""
                    for k in ("_root", "_ext_browser", "_autostart_set"):
                        cfg.pop(k, None)  # новый компьютер определит это сам
                    for l in cfg.get("lines", []):
                        l["run"] = "stop" if l.get("id") != "site" else l.get("run", "stop")
                    z.writestr(str(Path("DoniniPoster") / "data" / "config.json"), _json.dumps(cfg, ensure_ascii=False, indent=2)); n += 1
                    for name in ("manager_overrides.json", "szwego_shops.json"):
                        f = root / "data" / name
                        if f.exists():
                            z.write(f, Path("DoniniPoster") / "data" / name); n += 1
                    for p in (root / "data" / "sites").glob(".*"):
                        z.write(p, Path("DoniniPoster") / "data" / "sites" / p.name); n += 1
                if full:
                    # резервная копия для себя (переустановка Windows): + настройки, ключи, очередь, шаблоны
                    for p in (root / "data").glob("*"):
                        if p.is_file() and p.name not in ("log.txt", "window_log.txt"):
                            z.write(p, Path("DoniniPoster") / "data" / p.name); n += 1
                    for p in (root / "data" / "sites").glob(".*"):
                        z.write(p, Path("DoniniPoster") / "data" / "sites" / p.name); n += 1
            return str(dst), n
        path, n = await asyncio.to_thread(make)
        engine.log(f"💾 Резервная копия: {path} (файлов {n})" if full else
                   f"📦 Файл переноса на другой компьютер: {path} (файлов {n}{', с паролями и ключами' if secrets else ', без паролей и ключей'})" if move
                   else f"📦 Копия программы для передачи: {path} (файлов {n})")
        return {"ok": True, "path": path, "files": n}

    @app.get("/api/version")
    async def version():
        return {"version": getattr(engine, "version", "?")}

    # ---------- применить изменения файлов программы без Запуск.bat ----------
    def _disk_state():
        import hashlib
        h = hashlib.sha1()
        for f in sorted(Path(__file__).parent.glob("*.py")):
            try:
                h.update(f.name.encode()); h.update(f.read_bytes())
            except OSError:
                pass
        try:
            base = (Path(__file__).parent / "VERSION").read_text("utf-8").strip() or "4.2"
        except OSError:
            base = "4.2"
        # окно программы: окно 6.0 (web/v6), окно 5.0 (index.html, web/ui) и Donini Manager — поменялся любой файл, окно предложит обновиться
        hw = hashlib.sha1()
        web_dir = Path(__file__).parent / "web"
        for f in [web_dir / "index.html", web_dir / "manager.html", *sorted((web_dir / "ui").glob("*")),
                  *sorted(p for p in (web_dir / "v6").rglob("*") if p.is_file())]:
            try:
                hw.update(f.name.encode()); hw.update(f.read_bytes())
            except OSError:
                pass
        web = hw.hexdigest()[:8]
        return f"{base}-{h.hexdigest()[:8]}", web

    @app.get("/api/app/pending")
    async def app_pending():
        disk, web = await asyncio.to_thread(_disk_state)
        run = getattr(engine, "version", "?")
        return {"running": run, "disk": disk, "web": web, "restart": disk != run}

    @app.post("/api/app/restart")
    async def app_restart():
        fn = getattr(engine, "restart_self", None)
        if not fn:
            raise HTTPException(400, "Перезапуск недоступен — запустите программу заново ярлыком")
        engine.log("🔄 Перезапуск программы, чтобы применить изменения…")
        asyncio.get_event_loop().call_later(0.7, fn)
        return {"ok": True}

    # браузер пользователя: запущен ли с настройкой фоновой работы (для OLX / Njuškalo в фоновом окне)
    @app.get("/api/browser/status")
    async def browser_status():
        fn = getattr(engine, "browser_status", None)
        if not fn:
            return {"running": False, "ok": True}
        return await asyncio.get_event_loop().run_in_executor(None, fn)

    @app.post("/api/browser/restart")
    async def browser_restart():
        fn = getattr(engine, "restart_browser", None)
        if not fn:
            return {"ok": False, "error": "недоступно"}
        engine.log("🔄 Перезапускаю браузер с настройкой фоновой работы…")
        # отвечаем сразу: страница программы сама закроется вместе с браузером и откроется снова
        asyncio.get_event_loop().call_later(0.8, lambda: asyncio.get_event_loop().run_in_executor(None, fn))
        return {"ok": True}

    @app.get("/api/meta")
    async def meta():
        return {"langs": [{"code": c, "name": LANG_NAMES[c]} for c in ALL_LANGS],
                "types": list_types(engine.cfg.get("custom_templates", []))}

    @app.get("/api/config")
    async def get_config():
        cfg = dict(engine.cfg)
        cfg["ai_key_set"] = bool(cfg.pop("ai_key", ""))  # сам ключ в окно не отдаём
        return cfg

    @app.post("/api/config")
    async def set_config(req: Request):
        data = await req.json()
        cfg = C.load_config()
        # счётчик меняем, только если вы его правда изменили (иначе не откатываем выданные коды)
        if "code_counter" in data and data.get("code_counter_was") == data["code_counter"]:
            data.pop("code_counter")
        if (data.get("ai_key") or "").strip():
            cfg["ai_key"] = data["ai_key"].strip()
        if data.get("ai_key_clear"):
            cfg.pop("ai_key", None)
        if "ai_brand" in data:
            cfg["ai_brand"] = bool(data["ai_brand"])
        for k in ("code_counter", "shared_counter", "queue_root", "done_root", "delete_done_after_days",
                  "work_hours", "rates", "photo_max_side", "telegram", "browser_channel", "proxy", "lines", "photo_qc"):
            if k in data:
                cfg[k] = data[k]
        old_channel = (engine.cfg.get("browser_channel"), engine.cfg.get("proxy", ""))
        C.save_config(cfg)
        engine.cfg = C.load_config()
        engine.log("Настройки сохранены")
        engine.browser.proxy = engine.cfg.get("proxy", "")
        if (engine.cfg.get("browser_channel"), engine.cfg.get("proxy", "")) != old_channel:
            # браузер поменяли — закрываем старый, при следующем действии откроется новый
            await engine.browser.close()
            engine.pages = {}
            engine.log("Браузер изменён. Зайдите заново на сайты кнопкой «Войти» — у нового браузера свои входы.")
        return {"ok": True}

    @app.post("/api/pause")
    async def pause(req: Request):
        data = await req.json()
        engine.set_paused(bool(data.get("paused")))
        if not engine.paused:
            # Старт: сворачиваем окно браузера (если оно было открыто для записи/теста) и начинаем
            await engine.browser.hide_all()
            engine.ensure_workers()
            if not engine.in_work_hours():
                a, b = engine.cfg.get("work_hours", [0, 24])
                engine.log(f"⏰ Сейчас вне рабочих часов ({a}:00–{b}:00) — выставление начнётся в {a}:00. Изменить: Настройки → «Выставлять с/до».")
        return {"ok": True}

    # ---------- сайты ----------
    @app.get("/api/site/{site_id}")
    async def get_site(site_id: str):
        s = C.get_site(site_id)
        if not s:
            raise HTTPException(404)
        return s

    @app.post("/api/site/{site_id}")
    async def save_site(site_id: str, req: Request):
        data = await req.json()
        s = C.get_site(site_id)
        if not s:
            raise HTTPException(404)
        for k in ("name", "lang", "start_url", "enabled", "type", "plugin", "min_interval_min", "jitter_pct",
                  "daily_limit", "max_photos", "confirm_before_publish", "scenarios", "title_spaces", "title_brand", "currency", "title_max"):
            if k in data:
                s[k] = data[k]
        C.save_site(s)
        engine.ensure_workers()
        return {"ok": True}

    @app.post("/api/site_new")
    async def new_site(req: Request):
        data = await req.json()
        name = (data.get("name") or "").strip()
        url = (data.get("start_url") or "").strip()
        if not name or not url:
            raise HTTPException(400, "Нужно название и адрес сайта")
        if not url.startswith("http"):
            url = "https://" + url
        sid = C.slug(name)
        base, i = sid, 2
        while C.get_site(sid):
            sid = f"{base}_{i}"
            i += 1
        s = {**C.SITE_DEFAULTS, "id": sid, "name": name, "lang": data.get("lang", "PL"), "start_url": url,
             "scenarios": {}, "type": data.get("type") or "ext"}
        C.save_site(s)
        engine.log(f"Добавлен сайт {name}")
        return {"ok": True, "id": sid}

    @app.delete("/api/site/{site_id}")
    async def del_site(site_id: str):
        C.delete_site(site_id)
        t = engine.workers.pop(site_id, None)
        if t:
            t.cancel()
        return {"ok": True}

    @app.post("/api/site/{site_id}/record")
    async def record(site_id: str, req: Request):
        data = await req.json()

        async def run():
            try:
                await engine.start_recording(site_id, data.get("line") or "default")
            except Exception as e:
                engine.recording = None
                engine.browser.pinned = False
                engine.log(f"🎥 Не удалось начать запись: {e.__class__.__name__}: {e}")
        asyncio.create_task(run())
        return {"ok": True}

    @app.post("/api/site/{site_id}/test")
    async def test(site_id: str, req: Request):
        data = await req.json()
        asyncio.create_task(engine.test_site(site_id, data.get("line") or "default"))
        return {"ok": True}

    @app.post("/api/site/{site_id}/open")
    async def open_site(site_id: str):
        asyncio.create_task(engine.open_site(site_id))
        return {"ok": True}

    @app.post("/api/browser/open")
    async def open_browser():
        asyncio.create_task(engine.open_browser())
        return {"ok": True}

    @app.post("/api/browser/hide")
    async def hide_browser():
        await engine.browser.hide_all()
        return {"ok": True}

    # ---------- товары ----------
    def prod(pid):
        p = engine.state["products"].get(pid)
        if not p:
            raise HTTPException(404)
        return p

    @app.post("/api/product/{pid}")
    async def edit_product(pid: str, req: Request):
        p = prod(pid)
        data = await req.json()
        for k in ("size", "code", "brand"):
            if k in data and data[k] is not None:
                p[k] = str(data[k]).strip()
        if "template" in data:  # свой шаблон текста для товара; пусто — как у вида товара
            _set_tpl(p, data.get("template"))
        if "no_brand" in data:
            if data["no_brand"]:
                p["no_brand"] = True
            else:
                p.pop("no_brand", None)
        if "price" in data:
            try:
                p["price"] = float(str(data["price"]).replace(",", "."))
            except ValueError:
                pass
            _price_ok(p)
        if data.get("line") and data["line"] != p.get("line"):
            from .queue_store import set_line
            ln = next((l for l in engine.cfg["lines"] if l["id"] == data["line"]), None)
            if not ln:
                raise HTTPException(400, "Нет такого вида товара")
            set_line(p, ln)
            engine.log(f"➡ Товар {p.get('code')} перенесён в «{ln['name']}»")
        if isinstance(data.get("photos"), list):
            # порядок и выбор фото из карточки товара (первое — главное)
            allowed = set(p.get("photos") or []) | set(_card_photos(p))
            sel = [x for x in data["photos"] if x in allowed]
            if sel:
                p["photos"] = sel
                p["photos_locked"] = True
                p["photos_manual"] = True  # проверено вручную — автопроверка этот товар больше не трогает
                p.pop("qc_allbad", None)
                for st in (p.get("sites") or {}).values():
                    if st.get("status") == "error" and st.get("error") == ALL_BAD:
                        st.update(status="pending", error=None)
                if p.get("qc_bad"):  # вернули фото, убранное проверкой, — больше не считаем его плохим
                    p["qc_bad"] = {k: v for k, v in p["qc_bad"].items() if k not in sel}
                shutil.rmtree(C.PREPARED_DIR / pid, ignore_errors=True)
        if data.get("photos_reset"):
            p.pop("photos_locked", None)
            p.pop("photos_manual", None)
            p["photos"] = _card_photos(p) or p.get("photos") or []
        if "skip_sites" in data:  # галочки сайтов в карточке: снятый сайт — «пропуск» для этого товара
            for sid, on in (data.get("skip_sites") or {}).items():
                st = p.get("sites", {}).get(sid)
                if not st or st.get("status") == "done":
                    continue
                if not on and st.get("status") != "skipped":
                    st["status"] = "skipped"
                elif on and st.get("status") == "skipped":
                    st["status"] = "pending"
        engine.save()
        return {"ok": True}

    def _price_ok(p):
        if float(p.get("price") or 0) > 0:
            for st in (p.get("sites") or {}).values():
                if st.get("status") == "error" and st.get("error") == NO_PRICE:
                    st.update(status="pending", error=None)

    def _set_tpl(p, tpl):
        from .templates import list_types
        tpl = (tpl or "").strip()
        line = next((l for l in engine.cfg["lines"] if l["id"] == p.get("line")), {})
        if not tpl or tpl == line.get("template"):
            p.pop("template", None)
            return
        if tpl not in {t["id"] for t in list_types(engine.cfg.get("custom_templates", []))}:
            raise HTTPException(400, "Нет такого шаблона — откройте Donini Manager, он сохранит шаблоны в программу")
        p["template"] = tpl

    def _card_photos(p):
        from .queue_store import list_photos
        f = Path(p.get("folder") or "")
        if f.is_dir():
            return list_photos(f)
        return [x for x in p.get("kept") or [] if Path(x).exists()]

    @app.get("/api/photo")
    async def photo_full(path: str):
        """Фото товара в полном размере (просмотр в карточке товара)."""
        f = Path(path)
        if f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif") or not f.is_file():
            raise HTTPException(404)
        mt = {".png": "image/png", ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp"}.get(f.suffix.lower(), "image/jpeg")
        return FileResponse(f, media_type=mt, headers={"Cache-Control": "max-age=3600"})

    @app.get("/api/product/{pid}/card")
    async def product_card(pid: str):
        """Карточка товара: все фото (выбранные — по порядку), бренд, вид товара и его шаблон, сайты."""
        from .brands import brand_of_product
        from .templates import list_types
        p = prod(pid)
        allp = _card_photos(p)
        sel = [x for x in p.get("photos") or [] if Path(x).exists()] if p.get("photos_locked") else allp
        rest = [x for x in allp if x not in sel]
        line = next((l for l in engine.cfg["lines"] if l["id"] == p.get("line")), {})
        types = {t["id"]: t["label"] for t in list_types(engine.cfg.get("custom_templates", []))}
        names = {s["id"]: s["name"] for s in C.load_sites()}
        return {"id": p["id"], "code": p.get("code"), "name": p.get("name"), "size": p.get("size", ""), "price": p.get("price"),
                "brand": brand_of_product(p), "brand_manual": bool((p.get("brand") or "").strip()), "no_brand": bool(p.get("no_brand")),
                "line": p.get("line"), "line_name": line.get("name", ""), "template": p.get("template") or line.get("template", ""),
                "template_own": p.get("template") or "", "line_template": line.get("template", ""),
                "template_label": types.get(p.get("template") or line.get("template", ""), line.get("template", "")),
                "types": [{"id": k, "label": v} for k, v in types.items()],
                "lines": [{"id": l["id"], "name": l["name"], "template": l.get("template", ""), "template_label": types.get(l.get("template", ""), "")}
                          for l in engine.cfg["lines"] if (l["id"] == "site") == (p.get("line") == "site")],
                "photos": sel, "others": rest, "locked": bool(p.get("photos_locked")), "qc_bad": p.get("qc_bad") or {},
                "folder": p.get("folder"), "folder_exists": Path(p.get("folder") or "").is_dir(), "status": p.get("status"),
                "sites": [{"id": k, "name": names.get(k, k), **v} for k, v in (p.get("sites") or {}).items()]}

    # ---------- действия с несколькими товарами (галочки в очереди) ----------
    @app.post("/api/products/bulk")
    async def products_bulk(req: Request):
        from .queue_store import set_line
        d = await req.json()
        ids = [i for i in d.get("ids") or [] if i in engine.state["products"]]
        act, val = d.get("action"), d.get("value")
        n = 0
        if act == "remove":
            for i in ids:
                try:
                    await remove_product(i); n += 1
                except HTTPException:
                    pass
            return {"ok": True, "done": n}
        for i in ids:
            p = engine.state["products"][i]
            if act == "retry":
                for st in p["sites"].values():
                    if st.get("status") == "error":
                        st.update(status="pending", error=None)
            elif act == "line":
                ln = next((l for l in engine.cfg["lines"] if l["id"] == val), None)
                if not ln:
                    raise HTTPException(400, "Нет такого вида товара")
                set_line(p, ln)
            elif act == "price":
                try:
                    p["price"] = float(str(val).replace(",", "."))
                except ValueError:
                    raise HTTPException(400, "Цена — число")
                _price_ok(p)
            elif act == "size":
                p["size"] = str(val or "").strip()
            elif act == "template":
                _set_tpl(p, val)
            elif act == "texts_reset":  # свой текст убрать — снова по шаблону (Donini Manager)
                p.pop("texts", None)
            elif act == "brand_on":
                p.pop("no_brand", None)
            elif act == "brand_off":
                p["no_brand"] = True
            elif act == "resite":  # выставить на этот сайт ещё раз (например, обновить товар на своём сайте)
                st = (p.get("sites") or {}).get(str(val))
                if st:
                    st.update(status="pending", error=None)
                    if p.get("status") == "archived":
                        p["status"] = "queued"
                        p.pop("archived_at", None)
            elif act == "top":  # выставить первыми
                p["added"] = f"2000-01-01T00:00:{n:02d}"
            else:
                raise HTTPException(400, "Неизвестное действие")
            n += 1
        engine.save()
        engine.log(f"✔ Выбранные товары ({n}): {({'retry': 'повтор ошибок', 'line': 'перенесены в другой вид', 'price': 'новая цена', 'size': 'новый размер', 'top': 'выставляются первыми', 'template': 'новый шаблон текста', 'texts_reset': 'тексты снова по шаблону', 'brand_on': 'с брендом', 'brand_off': 'без бренда'}).get(act, act)}")
        return {"ok": True, "done": n}

    # ---------- свой текст товара (перед выгрузкой) ----------
    # ---------- поиск товара по коду / названию по всей программе ----------
    @app.get("/api/search")
    async def search(q: str = ""):
        q = q.strip().lower()
        if len(q) < 2:
            return {"items": []}
        names = {s["id"]: s["name"] for s in C.load_sites()}
        lines = {l["id"]: l["name"] for l in engine.cfg["lines"]}
        hits = []
        for p in engine.state["products"].values():
            code = str(p.get("code") or "")
            hay = f"{code} {p.get('name', '')}".lower()
            if q not in hay:
                continue
            exact = code.lower() == q
            photos = [x for x in (p.get("photos") or []) if Path(x).exists()] or \
                     [x for x in (p.get("kept") or []) if Path(x).exists()]
            sites = [{"id": sid, "name": names.get(sid, sid), "status": st.get("status"), "url": st.get("url"),
                      "error": st.get("error"), "at": st.get("at")} for sid, st in (p.get("sites") or {}).items()]
            hits.append({"id": p["id"], "code": code, "name": p.get("name"), "line": lines.get(p.get("line"), p.get("line")),
                         "size": p.get("size"), "price": p.get("price"), "status": p.get("status"),
                         "added": p.get("added"), "archived_at": p.get("archived_at"), "folder": p.get("folder"),
                         "folder_exists": Path(p.get("folder") or "").is_dir(), "photos": photos[:8], "n_photos": len(photos),
                         "sites": sites, "_exact": exact})
        hits.sort(key=lambda h: (not h["_exact"], h["added"] or ""), reverse=False)
        exact_first = [h for h in hits if h["_exact"]] + sorted([h for h in hits if not h["_exact"]], key=lambda h: h["added"] or "", reverse=True)
        return {"items": exact_first[:30], "total": len(hits)}

    @app.post("/api/line/{lid}/pause")
    async def line_pause(lid: str, req: Request):
        """Включить / выключить очередь (вид товара) для выгрузки на доски."""
        d = await req.json()
        cfg = C.load_config()
        ln = next((l for l in cfg["lines"] if l["id"] == lid), None)
        if not ln:
            raise HTTPException(404, "Нет такого вида товара")
        ln["paused"] = bool(d.get("paused"))
        C.save_config(cfg)
        engine.cfg = C.load_config()
        engine.log(f"{'⏸' if ln['paused'] else '▶'} Очередь «{ln['name']}»: {'выключена — не выставляется' if ln['paused'] else 'включена для выставления'}")
        return {"ok": True, "paused": ln["paused"]}

    @app.post("/api/line/{lid}/template")
    async def line_template(lid: str, req: Request):
        from .templates import list_types
        tpl = ((await req.json()).get("template") or "").strip()
        if tpl not in {t["id"] for t in list_types(engine.cfg.get("custom_templates", []))}:
            raise HTTPException(400, "Нет такого шаблона")
        cfg = C.load_config()
        ln = next((l for l in cfg["lines"] if l["id"] == lid), None)
        if not ln:
            raise HTTPException(404, "Нет такого вида товара")
        ln["template"] = tpl
        C.save_config(cfg)
        engine.cfg = C.load_config()
        engine.log(f"🧾 «{ln['name']}»: шаблон текста — {tpl}")
        return {"ok": True}

    @app.post("/api/queue/qc_recheck")
    async def qc_recheck(req: Request):
        """«🧹 Проверить фото»: заново проверить фото товаров (выбранных или всех в очереди)."""
        d = await req.json()
        ids = set(d.get("ids") or [])
        n = 0
        for p in engine.state["products"].values():
            if p["status"] == "archived" or (ids and p["id"] not in ids):
                continue
            if (p.get("photos_manual") or (p.get("photos_locked") and not p.get("qc_bad"))) and not ids:
                continue  # фото выбраны вручную — без явного выбора не трогаем
            allp = _card_photos(p)
            if allp:
                p["photos"] = allp
            p.pop("photos_locked", None)
            p.pop("photos_manual", None)
            p.pop("qc_done", None)
            p.pop("qc_bad", None)
            p.pop("qc_allbad", None)
            for st in (p.get("sites") or {}).values():
                if st.get("status") == "error" and st.get("error") == ALL_BAD:
                    st.update(status="pending", error=None)
            shutil.rmtree(C.PREPARED_DIR / p["id"], ignore_errors=True)
            n += 1
        engine.save()
        engine.log(f"🧹 Проверяю фото заново: товаров {n}")
        return {"ok": True, "count": n}

    @app.post("/api/queue/sizes_from_site")
    async def sizes_from_site(req: Request):
        """Товары, скачанные с моего сайта, без размера в очереди: берём размер с сайта заново (описание, «Wymiary», атрибуты)."""
        from . import sources
        d = await req.json()
        ids = set(d.get("ids") or [])
        try:
            woo = _woo_mod().Woo(engine.cfg)
        except Exception as e:
            raise HTTPException(400, f"Сайт не подключён: {e}")
        by_folder = {}
        for wid, folder in sources._seen().items():
            by_folder.setdefault(folder, wid)
        todo = []
        for p in engine.state["products"].values():
            if p["status"] == "archived" or (ids and p["id"] not in ids) or (not ids and (p.get("size") or "").strip()):
                continue
            wid = by_folder.get(Path(p.get("folder") or "").name)
            if wid:
                todo.append((p, wid))
        w = engine.cfg.get("woo") or {}

        def run():
            ok = miss = 0
            for p, wid in todo:
                try:
                    wp = woo.wc(f"products/{int(wid)}")
                    size = sources.product_info(wp, w)[1]
                except Exception as e:
                    engine.log(f"⚠️ Размер с сайта для {p.get('code')}: {e}")
                    miss += 1
                    continue
                if not size:
                    miss += 1
                    continue
                p["size"] = size if "cm" in size.lower() else size + " cm"
                try:  # и в info.txt папки — чтобы размер не потерялся
                    f = Path(p["folder"]) / "info.txt"
                    lines = [x for x in (f.read_text("utf-8").splitlines() if f.exists() else []) if not x.lower().startswith("размер")]
                    f.write_text("\n".join([f"размер: {p['size']}"] + lines) + "\n", "utf-8")
                except OSError:
                    pass
                ok += 1
            return ok, miss
        ok, miss = await asyncio.to_thread(run)
        engine.save()
        engine.log(f"📏 Размер с сайта: подставлен у {ok} товаров" + (f", не найден у {miss}" if miss else ""))
        return {"ok": True, "done": ok, "missing": miss, "candidates": len(todo)}

    @app.post("/api/queue/texts_reset")
    async def queue_texts_reset(req: Request):
        """Кнопка «Тексты по шаблону»: у товаров в очереди убираются свои тексты — всё берётся из шаблона заново."""
        d = await req.json()
        site_mode = d.get("only") == "site"
        line = d.get("line") or ""
        n = 0
        for p in engine.state["products"].values():
            if p["status"] == "archived" or (p.get("line") == "site") != site_mode or (line and p.get("line") != line):
                continue
            if p.pop("texts", None):
                n += 1
        engine.save()
        engine.log(f"🧾 Тексты по шаблону: обновлено товаров с своим текстом — {n}, остальные и так берутся из шаблона")
        return {"ok": True, "reset": n}

    @app.get("/api/product/{pid}/texts")
    async def product_texts(pid: str):
        p = prod(pid)
        line = engine.line(p["line"]) or {}
        own = p.get("texts") or {}
        langs = []
        for sid in p["sites"]:
            s = C.get_site(sid)
            if s and s.get("lang") and s["lang"] not in [x["lang"] for x in langs]:
                langs.append({"lang": s["lang"], "sites": []})
            if s and s.get("lang"):
                next(x for x in langs if x["lang"] == s["lang"])["sites"].append(s["name"])
        out = []
        for x in langs:
            try:
                t, b = build_texts(p.get("template") or line.get("template", "bags"), x["lang"], p.get("size", ""), p["code"],
                                   custom=engine.cfg.get("custom_templates"))
            except Exception as e:
                t, b = "", f"(шаблон не найден: {e})"
            o = own.get(x["lang"]) or {}
            out.append({"lang": x["lang"], "country": LANG_NAMES.get(x["lang"], x["lang"]), "sites": x["sites"],
                        "auto_title": t, "auto_body": b, "title": o.get("title") or t, "body": o.get("body") or b,
                        "edited": bool(o.get("title") or o.get("body"))})
        return {"code": p["code"], "name": p["name"], "langs": out}

    @app.post("/api/product/{pid}/texts")
    async def save_product_texts(pid: str, req: Request):
        p = prod(pid)
        data = await req.json()  # {lang: {title, body}} — пусто/как в шаблоне = вернуть шаблон
        line = engine.line(p["line"]) or {}
        texts = dict(p.get("texts") or {})
        for lang, v in (data or {}).items():
            try:
                t, b = build_texts(p.get("template") or line.get("template", "bags"), lang, p.get("size", ""), p["code"],
                                   custom=engine.cfg.get("custom_templates"))
            except Exception:
                t, b = "", ""
            title = (v.get("title") or "").strip()
            body = (v.get("body") or "").rstrip()
            item = {}
            if title and title != t:
                item["title"] = title
            if body and body != b.rstrip():
                item["body"] = body
            if item:
                texts[lang] = item
            else:
                texts.pop(lang, None)
        p["texts"] = texts
        engine.save()
        engine.log(f"✏️ Товар {p['code']}: свой текст для {', '.join(sorted(texts)) or 'нет (снова по шаблону)'}")
        return {"ok": True, "edited": sorted(texts)}

    @app.post("/api/product/{pid}/retry")
    async def retry(pid: str, req: Request):
        p = prod(pid)
        data = await req.json()
        for sid, st in p["sites"].items():
            if data.get("site") in (None, sid) and st["status"] in ("error", "skipped"):
                st["status"] = "pending"
                st.pop("error", None)
        engine.save()
        return {"ok": True}

    @app.post("/api/product/{pid}/skip")
    async def skip(pid: str, req: Request):
        p = prod(pid)
        data = await req.json()
        for sid, st in p["sites"].items():
            if data.get("site") in (None, sid) and st["status"] in ("pending", "error"):
                st["status"] = "skipped"
        engine.save()
        return {"ok": True}

    @app.post("/api/product/{pid}/mark_done")
    async def mark_done(pid: str, req: Request):
        p = prod(pid)
        data = await req.json()
        st = p["sites"].get(data.get("site"))
        if st:
            st["status"] = "done"
        engine.save()
        return {"ok": True}

    @app.delete("/api/product/{pid}")
    async def remove_product(pid: str):
        # Раньше товар убирался только из списка, а папка оставалась в «Очереди» —
        # через несколько секунд программа находила её снова и товар возвращался.
        # Теперь папка переносится в «_удалено» (как у «Очистить очередь»), и товар больше не появляется.
        import shutil
        p = engine.state["products"].get(pid)
        if p and p.get("status") != "archived" and p.get("folder"):
            src = Path(p["folder"])
            if src.exists():
                trash = src.parent / "_удалено"
                try:
                    trash.mkdir(exist_ok=True)
                    dst = trash / src.name
                    i = 2
                    while dst.exists():
                        dst = trash / f"{src.name} ({i})"
                        i += 1
                    shutil.move(str(src), str(dst))
                except Exception as e:
                    engine.log(f"Не удалось убрать папку {src}: {e}")
                    raise HTTPException(409, f"Не удалось перенести папку товара (возможно, она открыта в другой программе): {e}")
        engine.state["products"].pop(pid, None)
        shutil.rmtree(C.PREPARED_DIR / pid, ignore_errors=True)
        engine.save()
        if p:
            engine.log(f"🗑 Товар {p.get('code', '')} убран из очереди (папка в «_удалено»)")
        return {"ok": True}

    @app.post("/api/queue/clear")
    async def clear_queue(req: Request):
        """Очистить очередь одной кнопкой: все невыставленные товары убираются из очереди,
        их папки переносятся в «_удалено» внутри папки линии (программа такие папки не читает,
        поэтому товары не появятся снова; при необходимости папку можно вернуть руками)."""
        import shutil
        removed, failed = 0, 0
        try:
            d = await req.json()
        except Exception:
            d = {}
        only, only_line = d.get("only"), d.get("line")
        for pid, p in list(engine.state["products"].items()):
            if p.get("status") == "archived":
                continue  # уже выставленные (история) не трогаем
            if only_line and p.get("line") != only_line:
                continue  # новое окно: очищается одна очередь
            # «Очередь» и «Очередь сайта» чистятся отдельно
            if only == "site" and p.get("line") != "site":
                continue
            if only == "boards" and p.get("line") == "site":
                continue
            src = Path(p.get("folder") or "")
            if p.get("folder") and src.exists():
                trash = src.parent / "_удалено"
                try:
                    trash.mkdir(exist_ok=True)
                    dst = trash / src.name
                    i = 2
                    while dst.exists():
                        dst = trash / f"{src.name} ({i})"
                        i += 1
                    shutil.move(str(src), str(dst))
                except Exception as e:
                    engine.log(f"Не удалось убрать папку {src}: {e}")
                    failed += 1
                    continue
            engine.state["products"].pop(pid, None)
            shutil.rmtree(C.PREPARED_DIR / pid, ignore_errors=True)
            removed += 1
        engine.save()
        engine.log(f"🗑 Очередь очищена: убрано товаров — {removed}" + (f", не удалось — {failed}" if failed else "") +
                   " (папки перенесены в «_удалено»)")
        return {"ok": True, "removed": removed, "failed": failed}

    @app.get("/api/preview")
    async def preview(line: str, lang: str, size: str = "", code: str = "", price: float = 0):
        ln = engine.line(line) or engine.cfg["lines"][0]
        title, body = build_texts(ln["template"], lang, size or ln.get("default_size", ""), code,
                                  custom=engine.cfg.get("custom_templates"))
        conv = convert_price(price, lang, engine.cfg.get("rates"))
        return {"title": title, "body": body, "price": conv[0] if conv else "", "currency": conv[1] if conv else ""}

    # ---------- шаблоны ----------
    @app.post("/api/templates/sync")
    async def sync_templates(req: Request):
        """Автосинхронизация с Donini Manager: расширение присылает шаблоны и правки карточек,
        как только Manager открыт в Chrome или в нём что-то поменяли."""
        import json as _json
        data = await req.json()
        items = [ct for ct in (data.get("customTypes") or [])
                 if isinstance(ct, dict) and ct.get("id") and ct.get("label") and isinstance(ct.get("langs"), dict)]
        cfg = C.load_config()
        before = _json.dumps(cfg.get("custom_templates", []), sort_keys=True, ensure_ascii=False)
        existing = {c["id"]: c for c in cfg.get("custom_templates", [])}
        for ct in items:
            existing[ct["id"]] = {"id": ct["id"], "label": ct["label"], "langs": ct["langs"]}
        cfg["custom_templates"] = list(existing.values())
        changed = _json.dumps(cfg["custom_templates"], sort_keys=True, ensure_ascii=False) != before
        if changed:
            C.save_config(cfg)
            engine.cfg = C.load_config()
        ov = {"titleOverrides": data.get("titleOverrides") or {}, "bodyOverrides": data.get("bodyOverrides") or {}}
        f = C.DATA / "manager_overrides.json"
        old = f.read_text(encoding="utf-8") if f.exists() else ""
        new = _json.dumps(ov, ensure_ascii=False, sort_keys=True)
        import hashlib as _h
        rev_old = _h.md5(old.encode("utf-8")).hexdigest()[:12]
        base = data.get("base")
        if new != old and base and base != rev_old and not data.get("force"):
            # Manager был открыт со СТАРЫМИ правками (до чужих изменений) — не затираем ими свежие
            engine.log("⚠️ Donini Manager прислал устаревшие правки (открыт давно) — не принял. Обновите страницу Manager (F5)")
            return {"ok": False, "stale": True, "rev": rev_old}
        if new != old:
            f.write_text(new, encoding="utf-8")
            changed = True
        if changed:
            engine.log(f"🔄 Синхронизировано с Donini Manager: шаблонов {len(items)}, правок названий "
                       f"{len(ov['titleOverrides'])}, описаний {len(ov['bodyOverrides'])}")
            own = sum(1 for p in engine.state["products"].values() if p["status"] != "archived" and p.get("texts"))
            if own:
                engine.log(f"ℹ️ У {own} товаров в очереди свой текст (✏️) — он важнее шаблона. Чтобы взять новый шаблон: «🧾 Тексты по шаблону»")
        return {"ok": True, "changed": changed, "rev": _h.md5(new.encode("utf-8")).hexdigest()[:12]}

    # ---------- текст шаблона прямо из окна 6.0 (из очереди или со страницы «Тексты») ----------
    # Правка пишется туда же и в том же виде, что и правка карточки в Donini Manager (data/manager_overrides.json).
    def _tpl_sample_size(ln):
        return "" if ln.get("template") == "phonecases" else (ln.get("default_size") or "26*16 cm")

    def _tpl_ov():
        import json as _json
        f = C.DATA / "manager_overrides.json"
        try:
            return _json.loads(f.read_text("utf-8")) if f.exists() else {}
        except Exception:
            return {}

    def _tpl_label(tpl):
        return next((t["label"] for t in list_types(engine.cfg.get("custom_templates", [])) if t["id"] == tpl), None)

    def _tpl_text(tpl, size, lines):
        """Тексты шаблона по всем языкам; сначала языки сайтов этих очередей."""
        ov = _tpl_ov()
        langs = []
        for ln in lines:
            for sid in ln.get("sites") or []:
                s = C.get_site(sid)
                if not s or not s.get("lang"):
                    continue
                x = next((y for y in langs if y["lang"] == s["lang"]), None)
                if not x:
                    x = {"lang": s["lang"], "sites": []}
                    langs.append(x)
                if s["name"] not in x["sites"]:
                    x["sites"].append(s["name"])
        langs += [{"lang": c, "sites": []} for c in ALL_LANGS if c not in [y["lang"] for y in langs]]
        out = []
        for x in langs:
            key = f"{tpl}:{x['lang']}"
            try:
                t, b = build_texts(tpl, x["lang"], size, "", custom=engine.cfg.get("custom_templates"))
            except Exception as e:
                t, b = "", f"(шаблон не найден: {e})"
            out.append({"lang": x["lang"], "country": LANG_NAMES.get(x["lang"], x["lang"]), "sites": x["sites"], "title": t, "body": b,
                        "edited": key in (ov.get("titleOverrides") or {}) or key in (ov.get("bodyOverrides") or {})})
        ids = {ln["id"] for ln in lines}
        n_own = sum(1 for p in engine.state["products"].values()
                    if p.get("line") in ids and p["status"] != "archived" and (p.get("texts") or p.get("template")))
        return {"template": tpl, "label": _tpl_label(tpl) or tpl, "size": size,
                "used_by": [l["name"] for l in engine.cfg["lines"] if l.get("template") == tpl], "own": n_own, "langs": out}

    def _tpl_save(tpl, size, d, where, lines):
        """{langs: {DE: {title, body} | {reset: true}}, apply: bool} — apply: у товаров этих очередей убрать свой текст и свой шаблон."""
        import json as _json
        ov = _tpl_ov()
        to, bo = dict(ov.get("titleOverrides") or {}), dict(ov.get("bodyOverrides") or {})
        changed = 0
        for lang, v in (d.get("langs") or {}).items():
            if lang not in ALL_LANGS or not isinstance(v, dict):
                continue
            key = f"{tpl}:{lang}"
            if v.get("reset"):
                changed += bool(to.pop(key, None) is not None) + bool(bo.pop(key, None) is not None)
                continue
            try:
                t, b = build_texts(tpl, lang, size, "", custom=engine.cfg.get("custom_templates"))
            except Exception:
                t, b = "", ""
            title, body = " ".join((v.get("title") or "").split()), (v.get("body") or "").replace("\r\n", "\n").rstrip()
            if title and title != " ".join(t.split()):
                to[key] = {"base": title, "brand": ""}; changed += 1
            if body and body != b.replace("\r\n", "\n").rstrip():
                bo[key] = {"text": body, "size": size}; changed += 1
        if changed:
            (C.DATA / "manager_overrides.json").write_text(_json.dumps({"titleOverrides": to, "bodyOverrides": bo}, ensure_ascii=False, sort_keys=True), encoding="utf-8")
            engine.log(f"🧾 Текст шаблона «{tpl}» поправлен {where}")
        applied = 0
        if d.get("apply"):
            ids = {ln["id"] for ln in lines}
            for p in engine.state["products"].values():
                if p.get("line") in ids and p["status"] != "archived" and (p.get("texts") or p.get("template")):
                    p.pop("texts", None); p.pop("template", None); applied += 1
            engine.save()
            if applied:
                engine.log(f"🧾 {applied} товаров снова берут текст из шаблона «{tpl}»")
        return {"ok": True, "changed": changed, "applied": applied}

    @app.get("/api/queue/{lid}/template_text")
    async def queue_template_text(lid: str):
        ln = engine.line(lid)
        if not ln:
            raise HTTPException(404, "Нет такой очереди")
        tpl = ln.get("template") or "bags"
        r = _tpl_text(tpl, _tpl_sample_size(ln), [ln])
        r["used_by"] = [l["name"] for l in engine.cfg["lines"] if l.get("template") == tpl]
        return r

    @app.post("/api/queue/{lid}/template_text")
    async def save_queue_template_text(lid: str, req: Request):
        ln = engine.line(lid)
        if not ln:
            raise HTTPException(404, "Нет такой очереди")
        return _tpl_save(ln.get("template") or "bags", _tpl_sample_size(ln), await req.json(), f"из очереди «{ln['name']}»", [ln])

    def _tpl_lines(tpl):
        if not _tpl_label(tpl):
            raise HTTPException(404, "Нет такого шаблона")
        lines = [l for l in engine.cfg["lines"] if l.get("template") == tpl]
        return lines, (_tpl_sample_size(lines[0]) if lines else ("" if tpl == "phonecases" else "26*16 cm"))

    @app.get("/api/template/{tpl}/text")
    async def template_text(tpl: str):
        lines, size = _tpl_lines(tpl)
        return _tpl_text(tpl, size, lines)

    @app.post("/api/template/{tpl}/text")
    async def save_template_text(tpl: str, req: Request):
        lines, size = _tpl_lines(tpl)
        return _tpl_save(tpl, size, await req.json(), "на странице «Тексты»", lines)

    @app.post("/api/templates/import")
    async def import_templates(req: Request):
        data = await req.json()
        try:
            items = decode_donini_code(data.get("code", ""))
        except Exception as e:
            raise HTTPException(400, f"Не получилось прочитать код: {e}")
        cfg = C.load_config()
        existing = {c["id"]: c for c in cfg.get("custom_templates", [])}
        for ct in items:
            existing[ct["id"]] = ct
        cfg["custom_templates"] = list(existing.values())
        C.save_config(cfg)
        engine.cfg = C.load_config()
        engine.log(f"Импортировано шаблонов из Donini: {len(items)}")
        return {"ok": True, "count": len(items)}

    # ---------- telegram ----------
    def _tg_save(token=None, chat_id=None):
        cfg = C.load_config()
        tg = dict(cfg.get("telegram") or {})
        if token is not None:
            tg["token"] = token
        if chat_id is not None:
            tg["chat_id"] = chat_id
        cfg["telegram"] = tg
        C.save_config(cfg)
        engine.cfg = C.load_config()

    # ---------- свой сайт WooCommerce ----------
    def _woo_mod():
        from .engine import load_plugin
        return load_plugin("woocommerce")

    def _woo_save(data):
        cfg = C.load_config()
        w = dict(cfg.get("woo") or {})
        for k in ("url", "ck", "cs", "wp_user", "wp_pass", "status", "category", "brand_attr", "size_attr", "pause_sec", "template"):
            if k in data and data[k] is not None:
                v = data[k]
                if k in ("ck", "cs", "wp_pass") and isinstance(v, str) and v.startswith("••"):
                    continue  # поле не меняли (показывали скрытым)
                w[k] = v.strip() if isinstance(v, str) else v
        cfg["woo"] = w
        C.save_config(cfg)
        engine.cfg = C.load_config()
        site = C.get_site("doninisklep")
        if site and w.get("pause_sec") not in (None, ""):
            try:
                site["min_interval_min"] = max(0.0, float(w["pause_sec"]) / 60)
                C.save_site(site)
            except ValueError:
                pass
        return w

    @app.get("/api/woo/config")
    async def woo_get():
        w = dict(engine.cfg.get("woo") or {})
        w.pop("_terms", None)
        for k in ("ck", "cs", "wp_pass"):
            if w.get(k):
                w[k] = "••••" + w[k][-4:]
        site = C.get_site("doninisklep") or {}
        st = engine.state.get("products", {})
        left = sum(1 for p in st.values() if p.get("status") != "archived" and (p.get("sites", {}).get("doninisklep") or {}).get("status") == "pending")
        done = sum(1 for p in st.values() if (p.get("sites", {}).get("doninisklep") or {}).get("status") == "done")
        err = sum(1 for p in st.values() if (p.get("sites", {}).get("doninisklep") or {}).get("status") == "error")
        return {"woo": w, "running": bool(site.get("enabled")), "left": left, "done": done, "errors": err,
                "status": engine.site_status.get("doninisklep", "")}

    @app.post("/api/woo/config")
    async def woo_set(req: Request):
        _woo_save(await req.json())
        return {"ok": True}

    @app.post("/api/woo/check")
    async def woo_check(req: Request):
        _woo_save(await req.json())
        try:
            mod = _woo_mod()
            woo = mod.Woo(engine.cfg)
            lists = await asyncio.to_thread(woo.lists)
        except Exception as e:
            raise HTTPException(400, f"Не получилось подключиться: {e}")
        auth_err = await asyncio.to_thread(woo.check_wp_auth)
        if auth_err:
            raise HTTPException(400, f"Ключ WooCommerce работает, но фото загрузить не получится: {auth_err}")
        tpl = (engine.cfg.get("woo") or {}).get("template")
        if tpl:
            try:
                t = await asyncio.to_thread(woo.find_product, tpl)
                lists["template"] = {"id": t.get("id"), "name": t.get("name"), "sku": t.get("sku"), "price": t.get("regular_price"),
                                     "attrs": [f"{a.get('name')}: {', '.join(a.get('options') or [])}" for a in t.get("attributes") or []]}
            except Exception as e:
                raise HTTPException(400, f"Сайт подключён, но товар-образец не найден: {e}")
        engine.log(f"🌐 Сайт подключён: категорий {len(lists['categories'])}, атрибутов {len(lists['attributes'])}")
        return lists

    @app.post("/api/woo/template_check")
    async def woo_template_check(req: Request):
        ref = str((await req.json()).get("ref") or "").strip()
        if not ref:
            raise HTTPException(400, "Вставьте ссылку на товар-образец, его ID или артикул")
        try:
            t = await asyncio.to_thread(_woo_mod().Woo(engine.cfg).find_product, ref)
        except Exception as e:
            raise HTTPException(400, f"Товар-образец не найден: {e}")
        return {"ok": True, "id": t.get("id"), "name": t.get("name"), "sku": t.get("sku"), "price": t.get("regular_price"),
                "categories": [c.get("name") for c in t.get("categories") or []]}

    @app.post("/api/woo/photo_scan")
    async def woo_photo_scan(req: Request):
        from . import site_photos
        d = await req.json()
        if not (engine.cfg.get("woo") or {}).get("ck"):
            raise HTTPException(400, "Сначала подключите сайт: очередь «Мой сайт» → «⚙️ Настройки очереди»")
        f = {}
        if d.get("category"):
            f["category"] = str(d["category"])
        if (d.get("search") or "").strip():
            f["search"] = d["search"].strip()
        if d.get("after"):
            f["after"] = str(d["after"])[:10] + "T00:00:00"
        if d.get("brand"):
            try:
                a = await asyncio.to_thread(_brand_attr, _woo_mod().Woo(engine.cfg))
            except Exception:
                a = None
            if a:
                f["attribute"] = a.get("slug") or f"pa_{a['id']}"
                f["attribute_term"] = str(d["brand"])
        import re as _re
        refs = [x.strip() for x in _re.split(r"[,;\s]+", str(d.get("refs") or "")) if x.strip()]
        if not f and not refs and not d.get("all"):
            raise HTTPException(400, "Выберите, что проверить: категорию, бренд, поиск, дату или список товаров")
        if not site_photos.scan(engine, f, d.get("level") or None, engine.log, refs=refs, what=d.get("what") or ""):
            raise HTTPException(400, "Проверка уже идёт")
        return {"ok": True}

    @app.get("/api/woo/photo_scan/status")
    async def woo_photo_scan_status():
        from . import site_photos
        return {**site_photos.STATE, "result": site_photos.load_result()}

    @app.post("/api/woo/photo_scan/stop")
    async def woo_photo_scan_stop():
        from . import site_photos
        site_photos.STATE["stop"] = True
        return {"ok": True}

    # ---------- разовая правка товаров на сайте: убрать категорию и дописать бренд в название бижутерии ----------
    JWFIX = {"state": "idle"}

    def _jw_fix_plan(woo, cat_slug, overrides=None, only_ours=True):
        import re as _re
        from .brands import brand_of_product
        w = engine.cfg.get("woo") or {}
        cats = woo.wc("products/categories", params={"slug": cat_slug}) or []
        if not cats:
            raise RuntimeError(f"на сайте нет категории «{cat_slug}»")
        cat = cats[0]
        prods = woo.wc_all("products", params={"category": cat["id"], "status": "any",
                                               "_fields": "id,name,sku,categories,attributes,permalink"})
        ours = {str(p.get("code")): p for p in engine.state["products"].values() if p.get("line") == "jewelry"}
        norm = lambda x: "".join(ch for ch in str(x).lower() if ch.isalnum())
        plan, jw, other = [], 0, 0
        nob = []
        for wp in prods:
            upd = {"id": wp["id"], "categories": [{"id": c["id"]} for c in wp.get("categories", []) if c["id"] != cat["id"]]}
            name = wp.get("name") or ""
            mine = ours.get(str(wp.get("sku") or ""))
            new_name, brand = name, ""
            if mine:
                jw += 1
                attrs = wp.get("attributes") or []
                cur = ""
                for at in attrs:
                    if (w.get("brand_attr") and str(at.get("id")) == str(w["brand_attr"])) or norm(at.get("name")) in ("marka", "brand"):
                        cur = (at.get("options") or [""])[0]
                try:
                    found = brand_of_product(mine)
                except Exception:
                    found = ""
                brand = cur or (_woo_mod()._brand_term(woo, w["brand_attr"], found) if (found and w.get("brand_attr")) else found)
                from .brands import detect_brand as _db
                if _db(name):
                    brand = brand if norm(brand) in norm(name) else ""  # в названии уже есть бренд — не трогаем
                if not brand and not _db(name):
                    ob = (overrides or {}).get(str(wp.get("sku") or ""))
                    if ob:
                        brand = _woo_mod()._brand_term(woo, w["brand_attr"], ob) if w.get("brand_attr") else ob
                    else:
                        nob.append([wp.get("sku"), name, mine.get("name"),
                                    (mine.get("kept") or mine.get("photos") or [])[:4]])
                if brand and norm(brand) not in norm(name):
                    if _re.match(r"(?i)zawieszka", name):
                        new_name = f"{brand} {name}"
                    elif "," in name:
                        i = name.index(",")
                        new_name = f"{name[:i]} {brand}{name[i:]}"
                    else:
                        new_name = f"{name} {brand}"
                    upd["name"] = new_name
                if brand and not cur and w.get("brand_attr"):
                    keep = [{"id": a2["id"], "options": a2.get("options") or [], "visible": a2.get("visible", True)}
                            for a2 in attrs if a2.get("id")]
                    keep.append({"id": int(w["brand_attr"]), "options": [brand], "visible": True})
                    upd["attributes"] = keep
            else:
                other += 1
                if only_ours:
                    continue  # чужие товары не трогаем
            plan.append((upd, name, new_name))
        JWFIX["nobrand"] = len(nob)
        JWFIX["nobrand_samples"] = nob[:40]
        JWFIX["nobrand_all"] = nob
        return cat, plan, jw, other

    @app.post("/api/woo/jewelry_fix")
    async def woo_jewelry_fix(req: Request):
        """apply=false — только посчитать и показать примеры; apply=true — применить (пачками по 50)."""
        d = await req.json()
        apply = bool(d.get("apply"))
        if JWFIX.get("state") == "running":
            return JWFIX

        def run():
            woo = _woo_mod().Woo(engine.cfg)
            cat, plan, jw, other = _jw_fix_plan(woo, d.get("category") or "rozne-towary-na-zywo",
                                                   d.get("brands") or {}, not d.get("all"))
            renamed = [(a, b) for _, a, b in plan if a != b]
            JWFIX.update(state="planned", category=cat.get("name"), total=len(plan), jewelry=jw, other=other,
                         renamed=len(renamed), samples=renamed[:15], done=0, errors=[])
            if not apply:
                return
            JWFIX["state"] = "running"
            engine.log(f"🛠 Сайт: убираю категорию «{cat.get('name')}» у {len(plan)} товаров, бренд в название — {len(renamed)}")
            for i in range(0, len(plan), 50):
                part = [u for u, _, _ in plan[i:i + 50]]
                try:
                    woo.wc("products/batch", "POST", {"update": part})
                except Exception as e:
                    JWFIX["errors"].append(str(e)[:200])
                JWFIX["done"] = min(len(plan), i + 50)
            JWFIX["state"] = "finished"
            engine.log(f"✅ Сайт: готово — {JWFIX['done']} товаров, ошибок {len(JWFIX['errors'])}")

        async def bg():
            try:
                await asyncio.to_thread(run)
            except Exception as e:
                JWFIX.update(state="error", error=str(e)[:300])
        if apply:
            asyncio.create_task(bg())
            await asyncio.sleep(0.5)
            return {"ok": True, "started": True}
        await bg()
        return JWFIX

    SZEXP = {"state": "idle"}

    def _sz_folders(root):
        """Папки товаров, скачанных из WeChat (szwego): в них есть «описание.txt»."""
        out = []
        for line_dir in sorted(Path(root).iterdir()):
            if not line_dir.is_dir() or line_dir.name.startswith("_"):
                continue
            for d in line_dir.iterdir():
                if d.is_dir() and not d.name.startswith("_") and (d / "описание.txt").exists():
                    out.append(d)
        return out

    @app.get("/api/szwego/stock")
    async def szwego_stock():
        """Сколько товаров из WeChat лежит в «Очереди» (по папкам очередей), фото и объём."""
        def run():
            res = {}
            for d in _sz_folders(engine.cfg["queue_root"]):
                r = res.setdefault(d.parent.name, {"items": 0, "photos": 0, "mb": 0.0})
                r["items"] += 1
                for f in d.iterdir():
                    if f.is_file():
                        if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                            r["photos"] += 1
                        r["mb"] += f.stat().st_size / 1048576
            for r in res.values():
                r["mb"] = round(r["mb"], 1)
            return {"lines": res, "total": sum(r["items"] for r in res.values())}
        return await asyncio.to_thread(run)

    @app.post("/api/szwego/export")
    async def szwego_export(req: Request):
        """Копирует папки товаров из WeChat в другую папку (оригиналы остаются на месте)."""
        d = await req.json()
        dest = Path(d.get("dest") or "")
        only = set(d.get("lines") or [])
        if not str(dest) or not dest.is_absolute():
            raise HTTPException(400, "укажите полный путь папки назначения")
        if SZEXP.get("state") == "running":
            return SZEXP

        def run():
            items = [x for x in _sz_folders(engine.cfg["queue_root"]) if not only or x.parent.name in only]
            SZEXP.update(state="running", total=len(items), done=0, errors=[], dest=str(dest))
            for x in items:
                tgt = (dest / x.name) if d.get("flat") else (dest / x.parent.name / x.name)
                try:
                    if not tgt.exists():
                        shutil.copytree(x, tgt)
                    SZEXP["done"] += 1
                except Exception as e:
                    SZEXP["errors"].append(f"{x.name}: {e}")
            SZEXP["state"] = "finished"
            engine.log(f"📦 Товары из WeChat скопированы в «{dest}»: {SZEXP['done']} из {SZEXP['total']}")
        import threading
        threading.Thread(target=run, daemon=True).start()
        await asyncio.sleep(0.5)
        return SZEXP

    @app.post("/api/szwego/to_site")
    async def szwego_to_site(req: Request):
        """Товары из WeChat в папке очереди -> ждут выгрузки на ещё один сайт (остальные сайты не трогаем)."""
        d = await req.json()
        lid, site, apply = d.get("line") or "bags", str(d.get("site") or ""), bool(d.get("apply"))
        cfg = C.load_config()
        ln = next((l for l in cfg["lines"] if l["id"] == lid), None)
        if not ln or site not in {x["id"] for x in C.load_sites()}:
            raise HTTPException(400, "нет такой очереди или сайта")
        line_dir = Path(cfg["queue_root"]) / ln["folder"]

        def run():
            sz = {str(x) for x in _sz_folders(cfg["queue_root"]) if x.parent == line_dir}
            by_folder = {}
            for p in engine.state["products"].values():
                if p.get("line") == lid and p.get("folder") in sz:
                    by_folder[p["folder"]] = p
            stats = {"wechat_folders": len(sz), "in_queue": len(by_folder), "not_in_queue": len(sz - set(by_folder)),
                     "already_done": 0, "set_pending": 0}
            for p in by_folder.values():
                st = (p.setdefault("sites", {})).get(site)
                if st and st.get("status") == "done":
                    stats["already_done"] += 1
                    continue
                stats["set_pending"] += 1
                if apply:
                    p["sites"][site] = {"status": "pending", "error": None}
                    if p.get("status") == "archived":
                        p["status"] = "queued"
                        p.pop("archived_at", None)
            return stats
        stats = await asyncio.to_thread(run)
        if apply:
            if site not in ln.get("sites", []):
                ln["sites"] = list(ln.get("sites", [])) + [site]
                C.save_config(cfg)
                engine.cfg = C.load_config()
            engine.save()
            engine.log(f"🧳 Очередь «{ln['name']}»: {stats['set_pending']} товаров из WeChat ждут выгрузки на {site} "
                       f"(очередь не запускаю)")
        return stats

    @app.get("/api/szwego/export")
    async def szwego_export_status():
        return SZEXP

    @app.get("/api/woo/jewelry_fix")
    async def woo_jewelry_fix_status():
        return JWFIX

    @app.post("/api/woo/photo_fix")
    async def woo_photo_fix(req: Request):
        from . import site_photos
        items = (await req.json()).get("items") or []
        return await asyncio.to_thread(site_photos.fix, engine, items, engine.log)

    @app.post("/api/woo/run")
    async def woo_run(req: Request):
        data = await req.json()
        return await _woo_set(bool(data.get("on")))

    async def _woo_set(on):
        site = C.get_site("doninisklep")
        if not site:
            raise HTTPException(404, "нет сайта doninisklep")
        if on:
            w = engine.cfg.get("woo") or {}
            if not (w.get("url") and w.get("ck") and w.get("cs") and w.get("wp_user") and w.get("wp_pass")):
                raise HTTPException(400, "Сначала заполните адрес сайта и ключи и нажмите «Проверить подключение»")
        site["enabled"] = on
        C.save_site(site)
        cfg = C.load_config()  # кнопка старого окна / расширения = Старт/Стоп очереди «Мой сайт»
        for l in cfg["lines"]:
            if l["id"] == "site":
                l["run"] = "run" if on else "stop"
        C.save_config(cfg)
        engine.cfg = C.load_config()
        if on:
            # товары, которые не загрузились раньше (ошибка), пробуем снова
            n = 0
            for p in engine.state.get("products", {}).values():
                st = (p.get("sites") or {}).get("doninisklep")
                if st and st.get("status") == "error":
                    st.update(status="pending", error=None)
                    n += 1
            if n:
                engine.save()
                engine.log(f"🌐 Повторю товары с ошибкой: {n}")
        engine.ensure_workers()
        engine.log("🌐 Загрузка на свой сайт запущена" if on else "🌐 Загрузка на свой сайт остановлена")
        return {"ok": True}

    @app.post("/api/telegram/find")
    async def tg_find(req: Request):
        data = await req.json()
        token = (data.get("token") or "").strip()
        if not token:
            raise HTTPException(400, "Сначала вставьте токен бота")
        try:
            cid = await telegram.find_chat_id(token)
        except Exception as e:
            raise HTTPException(400, f"Не получилось: {e}")
        if not cid:
            raise HTTPException(400, "Бот пока не получил от вас сообщений. Откройте своего бота в Telegram, нажмите «Start» (или напишите /start) и нажмите «Найти chat id» ещё раз.")
        _tg_save(token, cid)  # сразу запоминаем — отдельно сохранять не нужно
        engine.log("📨 Telegram подключён (chat id найден и сохранён)")
        return {"chat_id": cid}

    @app.post("/api/telegram/test")
    async def tg_test(req: Request):
        try:
            data = await req.json()
        except Exception:
            data = {}
        token = (data.get("token") or engine.cfg["telegram"].get("token") or "").strip()
        chat = (data.get("chat_id") or engine.cfg["telegram"].get("chat_id") or "").strip()
        if not token or not chat:
            raise HTTPException(400, "Нужны токен и chat id: вставьте токен и нажмите «Найти chat id»")
        try:
            await asyncio.to_thread(telegram.send_raw, token, chat, "👋 Donini Poster на связи. Уведомления работают.")
        except Exception as e:
            raise HTTPException(400, f"Не отправилось: {e}")
        _tg_save(token, chat)
        return {"ok": True}

    # ---------- файлы ----------
    @app.get("/api/thumb")
    async def thumb(path: str, big: int = 0):
        from fastapi.responses import Response
        p = Path(path)
        if not p.exists():
            engine.log(f"Миниатюра: файл не найден — {path}")
            raise HTTPException(404)
        try:
            data = await asyncio.to_thread(images.thumbnail, p, 900 if big else 160)
        except Exception:
            while images.LAST_ERRORS:
                engine.log("⚠️ " + images.LAST_ERRORS.pop(0))
            raise HTTPException(415, "не удалось открыть фото")
        return Response(data, media_type="image/jpeg")

    @app.get("/api/shot")
    async def shot(path: str):
        p = Path(path).resolve()
        if C.SHOTS_DIR.resolve() not in p.parents or not p.exists():
            raise HTTPException(404)
        return FileResponse(p)

    # ---------- скачивание каталога 微商相册 (szwego.com) из расширения ----------
    def _szwego_fix_sizes():
        """Товары из WeChat без размера: размер «25cm» (одной цифрой) раньше не распознавался — берём из описание.txt."""
        from . import szwego
        n = 0
        for p in list(engine.state["products"].values()):
            if p.get("size") or p.get("status") == "archived" or not p.get("folder"):
                continue
            f = Path(p["folder"]) / "описание.txt"
            try:
                if not f.exists():
                    continue
                sizes = szwego.parse_sizes(f.read_text("utf-8", errors="ignore"))
            except OSError:
                continue
            if not sizes:
                continue
            p["size"] = "\\".join(sizes) + " cm"
            try:
                inf = Path(p["folder"]) / "info.txt"
                lines = [x for x in (inf.read_text("utf-8").splitlines() if inf.exists() else []) if not x.lower().startswith("размер")]
                inf.write_text("\n".join([f"размер: {p['size']}"] + lines) + "\n", "utf-8")
            except OSError:
                pass
            n += 1
        if n:
            engine.save()
            engine.log(f"📏 WeChat: размер из описания подставлен у {n} товаров, где его не было")

    @app.post("/api/szwego/item")
    async def szwego_item(req: Request):
        from . import szwego
        d = await req.json()
        if not getattr(engine, "_sz_sizes_fixed", False):
            engine._sz_sizes_fixed = True
            await asyncio.to_thread(_szwego_fix_sizes)
        ln = engine.line(d.get("line") or "") or engine.cfg["lines"][0]
        res = await asyncio.to_thread(szwego.download_item, engine.cfg, ln, d.get("dest") or "downloads",
                                      d.get("shop") or "", d.get("item") or {}, bool(d.get("only_new", True)),
                                      bool(d.get("need_size", True)) and bool(engine.cfg.get("szwego_need_size", False)), engine.log)
        if "doninisklep" in (ln.get("sites") or []):  # для автозапуска «Мой сайт», когда скачивание закончится
            import time as _t
            engine._sz_site_last = _t.time()
            if isinstance(res, dict) and res.get("folder"):
                engine._sz_site_armed = ln.get("name") or ln["id"]
        return res

    async def szwego_site_watch():
        """Скачали из WeChat товары очереди, у которой выбран свой сайт, и 5 минут новых не приходит —
        скачивание закончилось: один раз включаем «Мой сайт» (загрузка на doninisklep.com из всех очередей)."""
        import time as _t
        while True:
            await asyncio.sleep(30)
            try:
                armed = getattr(engine, "_sz_site_armed", None)
                if not armed or _t.time() - getattr(engine, "_sz_site_last", 0) < 300:
                    continue
                engine._sz_site_armed = None
                site = C.get_site("doninisklep") or {}
                if site.get("enabled"):
                    continue  # «Мой сайт» уже работает
                left = sum(1 for p in engine.state["products"].values() if p.get("status") != "archived"
                           and (p.get("sites") or {}).get("doninisklep", {}).get("status") == "pending")
                if not left:
                    continue
                engine.log(f"🌐 Скачивание из WeChat («{armed}») закончилось — запускаю «Мой сайт»: на сайт {left} товаров")
                await _woo_set(True)
            except Exception as e:
                engine.log(f"⚠️ Автозапуск «Мой сайт»: {e}")

    @app.post("/api/szwego/open")
    async def szwego_open(req: Request):
        from . import szwego
        d = await req.json()
        ln = engine.line(d.get("line") or "") or engine.cfg["lines"][0]
        path = szwego.target_dir(engine.cfg, ln, d.get("dest") or "downloads")
        path.mkdir(parents=True, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # noqa
        return {"ok": True, "path": str(path)}

    @app.post("/api/open_folder")
    async def open_folder(req: Request):
        data = await req.json()
        path = data.get("path") or engine.cfg["queue_root"]
        if path == "__EXT__":
            path = str(C.ROOT / "extension")
        Path(path).mkdir(parents=True, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa
        else:
            subprocess.Popen(["xdg-open", path])
        return {"ok": True}

    # ---------- помощник для ручной/полуавтоматической публикации ----------
    @app.get("/api/helper/next")
    async def helper_next(site: str, skip: str = ""):
        s, p = engine.manual_next(site, set(x for x in skip.split(",") if x))
        if not s:
            raise HTTPException(404, f"Сайт {site} не найден в программе")
        left = sum(1 for x in engine.state["products"].values() if x["status"] != "archived"
                   and x["sites"].get(site, {}).get("status") in ("pending", "error"))
        if not p:
            return {"product": None, "left": 0, "site": s["name"]}
        photos = await asyncio.to_thread(images.prepare, p, engine.cfg.get("photo_max_side", 1600), s.get("max_photos") or None)
        ad = engine.build_ad(p, s, photos)
        return {"site": s["name"], "left": left,
                "product": {"id": p["id"], "code": p["code"], "name": p["name"], "size": p.get("size", "")},
                "ad": {"title": ad["title"], "body": ad["body"], "price": ad["price"], "currency": ad["currency"]},
                "photos": [f"/api/helper/photo/{p['id']}/{i}?site={site}" for i in range(len(photos))]}

    @app.get("/api/helper/photo/{pid}/{n}")
    async def helper_photo(pid: str, n: int, site: str):
        p = prod(pid)
        s = C.get_site(site) or {}
        photos = await asyncio.to_thread(images.prepare, p, engine.cfg.get("photo_max_side", 1600), s.get("max_photos") or None)
        if n >= len(photos):
            raise HTTPException(404)
        return FileResponse(photos[n], media_type="image/jpeg")

    @app.post("/api/helper/done")
    async def helper_done(req: Request):
        d = await req.json()
        if not engine.manual_done(d.get("pid"), d.get("site"), d.get("url", "")):
            raise HTTPException(404, "товар не найден")
        return {"ok": True}

    @app.post("/api/ext/diag_dump")
    async def ext_diag_dump(req: Request):
        """Снимок страницы в момент ошибки (кнопки и поля) — чтобы починить сценарий без перезаписи."""
        import json as _json, re as _re
        d = await req.json()
        sid = _re.sub(r"[^a-z0-9_]", "", str(d.get("site") or "site"))[:40]
        out = C.DATA / "diag"
        out.mkdir(exist_ok=True)
        (out / f"{sid}.json").write_text(_json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
        return {"ok": True}

    @app.post("/api/helper/fail")
    async def helper_fail(req: Request):
        """Расширение не смогло выставить на сайт (режим «без меня») — сайт у товара помечается ошибкой с причиной."""
        from datetime import datetime as _dt
        d = await req.json()
        p = prod(d.get("pid"))
        st = p["sites"].get(d.get("site"))
        if st and st.get("status") != "done":
            st.update(status="error", error=(str(d.get("error") or "не получилось выставить")[:300]), at=_dt.now().isoformat(timespec="seconds"))
            engine.save()
        return {"ok": True}

    @app.post("/api/helper/skip")
    async def helper_skip(req: Request):
        d = await req.json()
        p = prod(d.get("pid"))
        st = p["sites"].get(d.get("site"))
        if st:
            st["status"] = "skipped"
            engine.save()
        return {"ok": True}

    @app.get("/donini-helper.user.js", response_class=PlainTextResponse)
    async def helper_script():
        js = (WEB / "helper.user.js").read_text("utf-8").replace("__PORT__", str(engine.cfg.get("port", 8765)))
        return PlainTextResponse(js, media_type="text/javascript; charset=utf-8")

    # ---------- расширение Donini в браузере пользователя ----------
    def ext_sites():
        return [s for s in C.load_sites() if s.get("type") in ("ext", "manual") and s.get("enabled")]

    def file_url(path):
        from urllib.parse import quote
        return "/api/ext/file?path=" + quote(str(path))

    def public_ad(ad):
        return {k: ad.get(k, "") for k in ("title", "body", "price", "currency", "size", "code", "brand")}

    @app.get("/api/ext/state")
    async def ext_state(all: int = 0, run: int = 0):
        return ext_state_data(all, run)

    def ext_state_data(all=0, run=0):
        sites = ext_sites()
        ids = {s["id"]: s for s in sites}
        all_ids = {s["id"]: s for s in C.load_sites() if s.get("type") in ("ext", "manual")}
        # очереди, выключенные для выгрузки (кнопка на плитке очереди) — авто-режим их не берёт; пачка (all=1) — берёт.
        # run=1 — авто-режим, который запустила сама программа (кнопки «Старт»): только очереди в состоянии «работает»
        if all:
            off_lines = set()
        elif run:
            off_lines = {l["id"] for l in engine.cfg["lines"] if C.line_run(l) != "run"}
        else:
            off_lines = {l["id"] for l in engine.cfg["lines"] if l.get("paused")}
        prods, noprice = [], []
        # Instagram: темп (N в день, пауза, часы) — сайт «закрыт», пока не подошло время; сторис — только после поста
        from . import insta
        closed = {sid for sid in ids if (ids[sid].get("insta") and not insta.gate(engine.cfg, engine.state, sid)[0])}
        no_price_lines = {l["id"] for l in engine.cfg["lines"] if l.get("no_price")}
        for p in sorted(engine.state["products"].values(), key=lambda x: x["added"]):
            if p.get("line") in off_lines and p["status"] != "archived":
                continue
            edit_only = p["status"] == "archived"
            ed_run = bool(getattr(engine, "edit_run", 0))  # «Только исправить»: новые объявления не выставляем
            if ed_run and not any(st.get("edit") for st in p["sites"].values()):
                continue
            if edit_only and (engine.cfg.get("edit_paused") or not any(st.get("edit") for st in p["sites"].values())):
                continue
            for sid, st in p["sites"].items():
                # нет номера объявления — бот не сможет его открыть; не тратим попытки, оставляем на ручное исправление
                if st.get("edit") and sid in all_ids and "{ad_id}" in (all_ids[sid].get("edit_url") or "") and not _ad_id(st):
                    st.pop("edit", None)
                    st["status"] = "done"
                    st["edit_manual"] = True
                    engine.log(f"✏️ {all_ids[sid]['name']}: {p.get('code')} — нет номера объявления, исправьте название вручную на сайте")
                    noprice.append(None)
            pend = [sid for sid, st in p["sites"].items() if st.get("status") in ("pending", "error")
                    and ((st.get("edit") and sid in all_ids and not engine.cfg.get("edit_paused"))  # исправления — и на выключенном сайте
                         or (not st.get("edit") and not edit_only and not ed_run and sid in ids and sid not in closed
                             and not (ids[sid].get("story") and (p["sites"].get(insta.POST) or {}).get("status") != "done")))]
            if not pend:
                continue
            from . import photo_qc
            if not edit_only and photo_qc.pending(p, engine.cfg):  # фото ещё проверяются — через пару секунд
                continue
            if not edit_only and p.get("qc_allbad") and (engine.cfg.get("photo_qc") or "normal") != "off":
                for sid in pend:
                    st = p["sites"][sid]
                    if st.get("error") != ALL_BAD:
                        st.update(status="error", error=ALL_BAD)
                        noprice.append(p.get("code"))
                continue
            if not edit_only and not float(p.get("price") or 0) > 0 and p.get("line") not in no_price_lines:
                # без цены доски не дают выставить (OLX прячет доставку) — не открываем. Ошибку НЕ ставим:
                # товар остаётся в «Ждут» своей очереди (раньше уходил в «Ошибки» и казалось, что переехал в «Мой сайт»),
                # а на главной — «впишите цену»
                for sid in pend:
                    st = p["sites"][sid]
                    if st.get("error") == NO_PRICE:
                        st.update(status="pending", error=None)
                        noprice.append(None)
                if p["id"] not in _noprice_logged:
                    _noprice_logged.add(p["id"])
                    noprice.append(p.get("code"))
                continue
            line = p["line"]
            prods.append({"id": p["id"], "code": p["code"], "name": p["name"], "size": p.get("size", ""), "line": line,
                          "price": p.get("price"), "photos": len(p["photos"]),
                          "thumb": "/api/thumb?path=" + __import__("urllib.parse").parse.quote(p["photos"][0]) if p["photos"] else "",
                          "sites": [{"id": sid, "name": all_ids[sid]["name"], "has_steps": bool(engine.scenario_for(all_ids[sid], line))} for sid in pend],
                          "edit": edit_only})
        # исправления идут вперемешку с очередью (1 товар из очереди, 1 исправление) — очередь не стоит
        q = [x for x in prods if not x.get("edit")]
        e = [x for x in prods if x.get("edit")]
        if run:
            # несколько запущенных очередей идут вперемешку: товар из одной, потом из другой…
            # внутри очереди сначала товары, которые ждут все её сайты; недоделанные — в конце
            lsites = {l["id"]: {x for x in l.get("sites", []) if x in ids} for l in engine.cfg["lines"]}
            by = {}
            for x in q:
                # «⏫ Первыми» (дата добавления 2000-01-01) — вперёд, даже если товар уже выставлен на часть сайтов
                top = str((engine.state["products"].get(x["id"]) or {}).get("added", "")).startswith("2000-")
                full = top or {s["id"] for s in x["sites"]} >= lsites.get(x["line"], set())
                by.setdefault(x["line"], ([], []))[0 if full else 1].append(x)
            groups = [a + b for a, b in by.values()]
            q = []
            while any(groups):
                for g in groups:
                    if g:
                        q.append(g.pop(0))
        _at = {p["id"]: min((str(st.get("at") or "") for st in p["sites"].values() if st.get("edit")), default="")
               for p in engine.state["products"].values()}
        e.sort(key=lambda x: _at.get(x["id"], ""))
        # проверка на одном — первой, без ожидания очереди
        first = [x for x in e if any(((engine.state["products"].get(x["id"]) or {}).get("sites", {}).get(si["id"]) or {}).get("edit", {}).get("confirm") for si in x["sites"])]
        e = [x for x in e if x not in first]
        prods = list(first)
        while q or e:
            if q:
                prods.append(q.pop(0))
            if e:
                prods.append(e.pop(0))
        if noprice:
            engine.save()
            noprice = [x for x in noprice if x]
        if noprice:
            codes = sorted(set(noprice))
            engine.log(f"⚠️ Не выставляются (нет цены — впишите цену в очереди — или все фото недокачанные): {', '.join(codes[:10])}{' …' if len(codes) > 10 else ''}")
        in_lines = {sid for l in engine.cfg["lines"] for sid in l.get("sites", [])}
        missing = [s["name"] for s in sites if s["id"] not in in_lines]
        disabled = [s["name"] for s in C.load_sites() if s.get("type") in ("ext", "manual") and not s.get("enabled")]
        return {"ok": True, "base": f"http://127.0.0.1:{engine.cfg.get('port', 8765)}", "products": prods,
                "missing": missing, "disabled": disabled,
                "lines": [{"id": l["id"], "name": l["name"], "template": l.get("template", ""), "sites": [x for x in l.get("sites", []) if x in ids]} for l in engine.cfg["lines"]],
                "sites": [{"id": s["id"], "name": s["name"], "steps": len((s.get("scenarios") or {}).get("default") or []),
                           "by_line": {k: len(v or []) for k, v in (s.get("scenarios") or {}).items()}} for s in sites]}

    @app.get("/api/ext/job")
    async def ext_job(pid: str, sites: str):
        from .scenario import ensure_publish
        p = prod(pid)
        out = []
        for sid in [x for x in sites.split(",") if x]:
            s = C.get_site(sid)
            if not s or sid not in p["sites"]:
                continue
            ed = (p["sites"].get(sid) or {}).get("edit")
            if ed:
                steps = (s.get("scenarios") or {}).get("__edit") or []
                if not steps:
                    raise HTTPException(400, f"{s['name']}: не записан сценарий исправления (кнопка «✏️ Исправить объявления» → «Записать»)")
                ad = engine.build_ad(p, s, [])
                ad["title"] = ed["title"]
                ad_id = _ad_id(p["sites"][sid])
                start = _edit_url(s, p, ad_id)
                import copy
                steps = copy.deepcopy(steps)
                for x in steps:
                    if x.get("action") == "goto" and x.get("url"):
                        x["url"] = _fill_url(x["url"], p, ad_id)
                out.append({"site": {"id": sid, "name": s["name"], "start_url": start or s["start_url"], "edit": True,
                                     "confirm": bool(ed.get("confirm"))},
                            "steps": ensure_publish(steps), "ad": {**public_ad(ad), **({"remove": ed["remove"]} if ed.get("remove") else {})}, "photos": []})
                out[-1]["site"]["steps"] = out[-1].pop("steps")
                continue
            photos = await asyncio.to_thread(images.prepare, p, engine.cfg.get("photo_max_side", 1600), s.get("max_photos") or None)
            while images.LAST_ERRORS:
                engine.log("⚠️ " + images.LAST_ERRORS.pop(0))
            if s.get("story") and photos:
                from . import insta
                photos = [await asyncio.to_thread(insta.story_image, p, photos[0], s.get("lang", "PL"), insta.icfg(engine.cfg).get("story_text"))]
            ad = engine.build_ad(p, s, photos)
            out.append({"site": {"id": sid, "name": s["name"], "start_url": s["start_url"], "mobile": bool(s.get("mobile")),
                                 "steps": ensure_publish(engine.scenario_for(s, p["line"]))},
                        "ad": public_ad(ad), "photos": [file_url(x) for x in photos]})
        if not out:
            raise HTTPException(400, "нет выбранных сайтов для этого товара")
        return {"product": {"id": p["id"], "code": p["code"]}, "sites": out}

    # ---------- исправление уже выставленных объявлений (например, название не по тому шаблону) ----------
    def _ad_id(st):
        import re as _re
        if st.get("ad_id"):  # номер объявления, привязанный вручную (со страницы «Мои объявления» сайта)
            return str(st["ad_id"])
        u = st.get("url") or ""
        m = _re.search(r"product_id=(\d+)", u) or _re.search(r"[?&]id=(\d+)", u) or _re.search(r"(\d{6,})", u)
        return m.group(1) if m else ""

    def _fill_url(u, p, ad_id):
        return (u or "").replace("{ad_id}", ad_id).replace("{code}", str(p.get("code") or ""))

    def _edit_url(s, p, ad_id):
        u = (s.get("edit_url") or "").strip()
        return _fill_url(u, p, ad_id) if u else ""

    def _word_rx(find):
        # слово без учёта регистра и акцентов: Hermes = Hermès = HERMES
        import re as _re
        pat = "".join("[eèéêë]" if ch.lower() in "eèéêë" else _re.escape(ch) for ch in find)
        return _re.compile(r"(?<![\w])" + pat + r"(?![\w])", _re.I)

    def _remove_word(t, find):
        import re as _re
        return _re.sub(r"\s{2,}", " ", _re.sub(r"\s+,", ",", _word_rx(find).sub(" ", t or ""))).strip(" ,-")

    def _edit_candidates(d):
        sites = set(d.get("sites") or [])
        day = (d.get("date") or "").strip()
        day_to = (d.get("date_to") or "").strip() or day
        find = (d.get("find") or "").strip()
        remove = bool(find and not (d.get("replace") or "").strip())  # новое название пустое — слово просто убираем
        rx = _word_rx(find) if remove else None
        only_ids = {str(x) for x in (d.get("ad_ids") or [])}
        only_lines = set(d.get("lines") or [])
        only_codes = {str(x) for x in (d.get("codes") or [])}  # только товары с этими кодами  # только товары этих очередей (например, «Сумки»)
        out = []
        for p in engine.state["products"].values():
            if only_codes and str(p.get("code")) not in only_codes:
                continue
            if only_lines and p.get("line") not in only_lines:
                continue
            for sid, st in (p.get("sites") or {}).items():
                # уже поставленные в работу тоже берём — повторный запуск обновляет им новое название
                if sid not in sites or not (st.get("status") == "done" or st.get("edit")):
                    continue
                at = str((st.get("edit") or {}).get("prev_at") or st.get("at") or "")[:10]
                if day and not (min(day, day_to) <= at <= max(day, day_to)):
                    continue
                if only_ids and str(_ad_id(st) or "") not in only_ids:
                    continue  # только эти объявления (номера на сайте)
                if rx and not rx.search(" ".join(str(p.get(k) or "") for k in ("name", "brand", "folder")) + " " + str(st.get("title") or "")):
                    continue  # убираем слово — берём только товары, где оно есть (например, бренд Hermes)
                out.append((p, sid, st))
        out.sort(key=lambda x: str(x[2].get("at") or ""))
        return out, find

    def st_title(p, s):
        return str(((p.get("sites") or {}).get(s.get("id")) or {}).get("title") or "")

    def _new_title(p, s, find, repl):
        ad = engine.build_ad(p, s, [])
        t = ad["title"]
        if find and not repl:
            return _remove_word(st_title(p, s) or t, find)
        if find and find.lower() in t.lower():
            import re as _re
            return _re.sub(_re.escape(find), repl, t, flags=_re.I).strip()
        # бренд остаётся в названии (как было в выставленном объявлении), если у товара он не выключен
        brand = "" if p.get("no_brand") else (ad.get("brand") or p.get("brand") or "")
        if brand and brand.lower() not in t.lower():
            brand = ""  # выгрузка без бренда (в обычном названии его нет) — и в исправленном не ставим
        if brand and brand.lower() in repl.lower():
            brand = ""
        return " ".join(x for x in (repl, brand, str(p.get("code") or "")) if x).strip()

    @app.post("/api/queue/ai_brand")
    async def queue_ai_brand(req: Request):
        """Бренд по фото (ИИ) для выбранных товаров — пишется в поле «Бренд» карточки."""
        from .ai_brand import brand_from_photos
        d = await req.json()
        found = miss = 0  # без ключа Claude — бесплатно по надписям на фото
        for pid in d.get("ids") or []:
            p = engine.state["products"].get(pid)
            if not p:
                continue
            b = await asyncio.to_thread(brand_from_photos, engine.cfg, [x for x in p.get("photos") or [] if Path(x).exists()], engine.log)
            if b:
                p["brand"] = b
                found += 1
            else:
                miss += 1
        engine.save()
        engine.log(f"🤖 Бренд по фото: найден у {found}, не понял у {miss}")
        return {"ok": True, "found": found, "miss": miss}

    @app.post("/api/edit/preview")
    async def edit_preview(req: Request):
        d = await req.json()
        if d.get("keep_title"):
            d["find"] = d["replace"] = ""
        cands, find = _edit_candidates(d)
        repl = (d.get("replace") or "").strip()
        by = {}
        sites = {s["id"]: s for s in C.load_sites()}
        for p, sid, st in cands:
            by.setdefault(sid, []).append((p, st))
        res = []
        for sid, items in by.items():
            s = sites.get(sid) or {"id": sid, "name": sid}
            samples = [{"code": p.get("code"), "ad_id": _ad_id(st), "title": _new_title(p, s, find, repl) if (repl or find) else ""} for p, st in items[:6]]
            res.append({"site": sid, "name": s.get("name", sid), "count": len(items), "samples": samples,
                        "no_id": sum(1 for p, st in items if not _ad_id(st)),
                        "edit_url": s.get("edit_url", ""), "edit_steps": len((s.get("scenarios") or {}).get("__edit") or [])})
        return {"sites": res}

    @app.post("/api/edit/start")
    async def edit_start(req: Request):
        d = await req.json()
        repl = (d.get("replace") or "").strip()
        keep = bool(d.get("keep_title"))  # название не меняем — только шаги записи исправления (например, «Płeć» на OLX)
        if keep:
            d["find"] = d["replace"] = ""
            repl = ""
        if not keep and not repl and not (d.get("find") or "").strip():
            raise HTTPException(400, "Впишите новое название (или только «Было в названии» — тогда это слово просто уберётся)")
        cands, find = _edit_candidates(d)
        sites = {s["id"]: s for s in C.load_sites()}
        for sid in {sid for _, sid, _ in cands}:
            if not (sites.get(sid, {}).get("scenarios") or {}).get("__edit"):
                raise HTTPException(400, f"{sites.get(sid, {}).get('name', sid)}: сначала запишите, как исправлять название (кнопка «● Записать исправление»)")
        test = bool(d.get("test"))
        if test:  # повторное нажатие «Проверить на одном» — старая проверка снимается, не копится
            for p in engine.state["products"].values():
                for st in (p.get("sites") or {}).values():
                    if (st.get("edit") or {}).get("confirm"):
                        st.pop("edit", None)
                        st["status"] = "done"
            cands, find = _edit_candidates(d)
        if engine.cfg.get("edit_paused"):
            cfg = C.load_config(); cfg["edit_paused"] = False; C.save_config(cfg); engine.cfg = C.load_config()
        n, seen = 0, set()
        for p, sid, st in cands:
            if test and sid in seen:
                continue  # проверка: только первое объявление на каждом сайте
            t = engine.build_ad(p, sites[sid], [])["title"] if keep else _new_title(p, sites[sid], find, repl)
            if not keep and st.get("title") == t and not (find and not repl):
                continue  # уже исправлено на это название
            st["edit"] = {"title": t, "prev_at": st.get("at"), **({"remove": find} if (find and not repl) else {}), **({"confirm": True} if test else {})}
            st["status"] = "pending"
            seen.add(sid)
            n += 1
        engine.save()
        engine.log(f"✏️ Исправление объявлений: поставлено в работу {n} (сайты: {', '.join(sorted({sites[s]['name'] for _, s, _ in cands}))}). Запустите «▶ Авто» или «Пачкой».")
        return {"ok": True, "count": n}

    @app.post("/api/edit/run")
    async def edit_run():
        """Только исправления: авто-режим берёт одни исправления, новые товары очереди не выставляет."""
        engine.edit_run = _time.time()
        prods = [p for p in ext_state_data()["products"] if p.get("edit")]
        if not prods:
            engine.edit_run = 0
            return {"ok": False, "error": "Нет объявлений в работе — сначала нажмите «▶ Исправить все»"}
        a = sup.get("auto")
        if a and a.get("on"):
            await bridge_send({"type": "autoStop", "reason": "переключаю на исправления"}, 10)
            await asyncio.sleep(1)
        p = prods[0]
        res = await bridge_send({"type": "autoStart", "pid": p["id"], "sites": [s["id"] for s in p["sites"]],
                                 "allSites": [s["id"] for s in p["sites"]], "line": "", "lineName": "исправления", "owner": ""}, 30)
        rr = res.get("result") or {}
        if not res.get("ok") or rr.get("ok") is False:
            engine.edit_run = 0
            return {"ok": False, "error": rr.get("error") or res.get("error") or "Расширение не ответило"}
        engine.log(f"✏️ Только исправить: запущено, объявлений {len(prods)} — новые товары не выставляются")
        return {"ok": True, "count": len(prods)}

    @app.get("/api/edit/status")
    async def edit_status():
        left = err = 0
        manual = []
        for p in engine.state["products"].values():
            for sid, st in (p.get("sites") or {}).items():
                if st.get("edit_manual"):
                    manual.append(f"{p.get('code')} ({sid})")
                if st.get("edit"):
                    left += 1
                    err += st.get("status") == "error"
        return {"left": left, "errors": err, "run": bool(getattr(engine, "edit_run", 0)), "done": getattr(engine, "edit_done", 0), "paused": bool(engine.cfg.get("edit_paused")), "manual": manual}

    @app.post("/api/edit/pause")
    async def edit_pause(req: Request):
        d = await req.json()
        cfg = C.load_config()
        cfg["edit_paused"] = bool(d.get("paused"))
        C.save_config(cfg)
        engine.cfg = C.load_config()
        engine.log("✏️ Исправление объявлений: " + ("пауза" if cfg["edit_paused"] else "продолжаю (вперемешку с очередью)"))
        return {"ok": True, "paused": cfg["edit_paused"]}

    @app.post("/api/edit/cancel")
    async def edit_cancel():
        n = 0
        for p in engine.state["products"].values():
            for st in (p.get("sites") or {}).values():
                if st.pop("edit", None) is not None:
                    st["status"] = "done"
                    st.pop("error", None)
                    n += 1
        engine.save()
        engine.log(f"✏️ Исправление объявлений отменено: {n} шт. остались как были")
        return {"ok": True, "count": n}

    # ---------- замыливание бренда на фото ----------
    def _blur_row(p):
        b = p.get("blur") or {}
        files = []
        for fn, r in (b.get("files") or {}).items():
            if r.get("n"):
                files.append({"name": fn, "path": r.get("path"), "orig": r.get("orig"), "text": r.get("text", ""), "n": r["n"]})
        ln = engine.line(p.get("line")) or {}
        return {"id": p["id"], "code": p.get("code"), "name": p.get("name"), "line": ln.get("name", p.get("line")),
                "status": b.get("status", ""), "at": b.get("at", ""), "blurred": len(files), "total": b.get("total", 0),
                "error": b.get("error", "") or next((r.get("err") for r in (b.get("files") or {}).values() if r.get("err")), ""), "files": files, "archived": p.get("status") == "archived",
                "thumb": next((x for x in (p.get("photos") or []) if Path(x).exists()), "")}

    @app.get("/api/blur/list")
    async def blur_list():
        rows = [_blur_row(p) for p in engine.state["products"].values() if p.get("blur")]
        rows.sort(key=lambda r: (r["status"] not in ("work", "wait"), r["status"] != "error", r["at"]), reverse=False)
        order = {"work": 0, "wait": 1, "error": 2, "done": 3}
        rows.sort(key=lambda r: (order.get(r["status"], 4), "" if r["status"] in ("work", "wait") else "~" + r["at"]))
        done = [r for r in rows if r["status"] == "done"]
        done.sort(key=lambda r: r["at"], reverse=True)
        rows = [r for r in rows if r["status"] != "done"] + done
        import threading as _th
        from . import brand_blur as _bb
        return {"rows": rows[:400], "paused": bool(engine.cfg.get("blur_paused")),
                "loop": any(t.name == "brand_blur" and t.is_alive() for t in _th.enumerate()), "beat": getattr(_bb, "BEAT", ""),
                "left": sum(1 for r in rows if r["status"] in ("wait", "work")),
                "auto": [l["id"] for l in engine.cfg.get("lines", []) if l.get("blur_brand")],
                "to_line": engine.cfg.get("blur_to_line") or ""}

    @app.post("/api/blur/to_line")
    async def blur_to_line(req: Request):
        """Куда класть замыленные товары: {line: id или ""} ; {now: true} — переложить и уже готовые."""
        from . import brand_blur
        d = await req.json()
        if "line" in d:
            lid = str(d.get("line") or "")
            if lid and not any(l["id"] == lid for l in engine.cfg["lines"]):
                raise HTTPException(400, "Нет такой очереди")
            cfg = C.load_config()
            cfg["blur_to_line"] = lid
            C.save_config(cfg)
            engine.cfg = C.load_config()
        n = 0
        if d.get("now"):
            for p in list(engine.state["products"].values()):
                if brand_blur.move_done(engine, p):
                    n += 1
            engine.save()
        return {"ok": True, "moved": n}

    @app.post("/api/blur/add")
    async def blur_add(req: Request):
        """Поставить товары на замыливание: {ids} или {codes} или {line} (все невыставленные товары очереди)."""
        d = await req.json()
        ids = set(d.get("ids") or [])
        codes = {str(c).strip() for c in (d.get("codes") or []) if str(c).strip()}
        line = d.get("line")
        n = 0
        from datetime import datetime
        now = datetime.now().isoformat(timespec="seconds")
        for p in engine.state["products"].values():
            hit = p["id"] in ids or (codes and str(p.get("code")) in codes) or (line and p.get("line") == line and p.get("status") != "archived")
            if not hit or (p.get("blur") or {}).get("status") in ("wait", "work"):
                continue
            files = (p.get("blur") or {}).get("files") or {}
            p["blur"] = {"status": "wait", "at": now, "files": files if d.get("keep") else {k: v for k, v in files.items() if v.get("n")}}
            n += 1
        engine.save()
        engine.log(f"🫥 На замыливание бренда: {n} товаров")
        return {"ok": True, "count": n}

    @app.post("/api/blur/restore")
    async def blur_restore(req: Request):
        """Вернуть оригинал: {id, name} — одно фото, {id} — все фото товара."""
        from . import brand_blur
        d = await req.json()
        p = engine.state["products"].get(d.get("id"))
        if not p:
            raise HTTPException(404, "Нет такого товара")
        n = brand_blur.restore(p, d.get("name"))
        engine.save()
        return {"ok": True, "count": n}

    @app.post("/api/blur/forget")
    async def blur_forget(req: Request):
        """Убрать товары из списка замыливания (фото остаются как есть). {ids} или {all_done: true}."""
        d = await req.json()
        ids = set(d.get("ids") or [])
        n = 0
        for p in engine.state["products"].values():
            b = p.get("blur")
            if b and (p["id"] in ids or (d.get("all_done") and b.get("status") == "done")):
                if b.get("status") == "work":
                    continue
                p.pop("blur", None)
                n += 1
        engine.save()
        return {"ok": True, "count": n}

    @app.get("/api/blur/debug")
    async def blur_debug(path: str, brand: str = ""):
        """Что распознано на фото (для проверки): все надписи, какие из них замажутся (brand) и рамки замыливания."""
        from . import brand_blur, cn_text
        import time as _t
        t0 = _t.time()
        def run():
            mode = "windows" if cn_text.engine(engine.log) is None else "rapidocr"
            lines = brand_blur.all_lines(path, engine.log)
            from PIL import Image
            with Image.open(path) as im:
                size = im.size
            return mode, lines, brand_blur._brand_boxes(lines, brand, size)
        try:
            mode, lines, boxes = await asyncio.to_thread(run)
        except Exception as e:
            import traceback
            return {"error": f"{e.__class__.__name__}: {e}", "tb": traceback.format_exc()[-1500:]}
        return {"mode": mode, "sec": round(_t.time() - t0, 1),
                "lines": [{"t": l[4], "score": round(l[5], 2), "brand": brand_blur.brand_hit(l[4], brand),
                           "box": [round(v) for v in l[:4]]} for l in lines],
                "blur": [{"t": b[4], "box": [round(v) for v in b[:4]]} for b in boxes]}

    @app.post("/api/blur/pause")
    async def blur_pause(req: Request):
        d = await req.json()
        cfg = C.load_config()
        cfg["blur_paused"] = bool(d.get("on"))
        C.save_config(cfg)
        engine.cfg = C.load_config()
        return {"ok": True}

    @app.post("/api/edit/ad_ids")
    async def edit_ad_ids(req: Request):
        """Привязать номера объявлений к кодам товаров: {site, ids: {код: номер}} — для ссылки исправления с {ad_id}."""
        d = await req.json()
        sid = d.get("site")
        ids = {str(k): str(v) for k, v in (d.get("ids") or {}).items()}
        n, miss = 0, []
        by = {}
        for p in engine.state["products"].values():
            by.setdefault(str(p.get("code")), []).append(p)
        for code, aid in ids.items():
            hit = False
            for p in by.get(code, []):
                st = (p.get("sites") or {}).get(sid)
                if st is not None:
                    st["ad_id"] = aid
                    hit = True
            n += hit
            if not hit:
                miss.append(code)
        engine.save()
        engine.log(f"✏️ {sid}: привязано номеров объявлений {n}" + (f", нет в программе: {', '.join(miss[:15])}" if miss else ""))
        return {"ok": True, "count": n, "missing": miss}

    @app.post("/api/edit/site")
    async def edit_site(req: Request):
        d = await req.json()
        s = C.get_site(d.get("site"))
        if not s:
            raise HTTPException(404)
        s["edit_url"] = (d.get("edit_url") or "").strip()
        C.save_site(s)
        return {"ok": True}

    @app.get("/api/ext/sample")
    async def ext_sample(site: str, line: str = "default"):
        s = C.get_site(site)
        if not s:
            raise HTTPException(404, "сайт не найден")
        if line == "__edit":  # запись исправления: открываем настоящее выставленное объявление
            last = None
            for p in engine.state["products"].values():
                st = (p.get("sites") or {}).get(site) or {}
                if (st.get("status") == "done" or st.get("edit")) and (not last or str(st.get("at")) > str(last[1].get("at"))):
                    last = (p, st)
            ad = await asyncio.to_thread(engine.sample_ad, s, "default")
            start = s["start_url"]
            if last:
                ad = engine.build_ad(last[0], s, [])
                ad["photos"] = []
                start = _edit_url(s, last[0], _ad_id(last[1])) or start
            ad["title"] = "НОВОЕ НАЗВАНИЕ " + str(ad.get("code") or "")
            return {"site": {"id": s["id"], "name": s["name"], "start_url": start}, "line_name": "✏️ исправление",
                    "ad": public_ad(ad), "photos": []}
        ad = await asyncio.to_thread(engine.sample_ad, s, line)
        if s.get("story") and ad.get("photos"):
            from . import insta
            fake = {"id": "_story_sample", "code": ad.get("code"), "brand": ad.get("brand", "")}
            ad["photos"] = [await asyncio.to_thread(insta.story_image, fake, ad["photos"][0], s.get("lang", "PL"), insta.icfg(engine.cfg).get("story_text"))]
        ln = engine.line(line)
        return {"site": {"id": s["id"], "name": s["name"], "start_url": s["start_url"], "mobile": bool(s.get("mobile"))},
                "line_name": ln["name"] if ln else "",
                "ad": public_ad(ad), "photos": [file_url(x) for x in ad["photos"]]}

    @app.post("/api/ext/scenario")
    async def ext_scenario(req: Request):
        from .scenario import ensure_publish
        d = await req.json()
        s = C.get_site(d.get("site"))
        if not s:
            raise HTTPException(404, "сайт не найден")
        steps = ensure_publish(d.get("steps") or [])
        s.setdefault("scenarios", {})[d.get("line") or "default"] = steps
        C.save_site(s)
        has_pub = any(x["action"] == "publish" for x in steps)
        ln = engine.line(d.get("line") or "default")
        if d.get("line") == "__edit":
            ln = {"name": "✏️ исправление названия"}
        engine.log(f"💾 Сценарий {s['name']}{' для линии «' + ln['name'] + '»' if ln else ' (общий)'} сохранён из браузера: {len(steps)} шагов" +
                   ("" if has_pub else " — ⚠️ не отмечена кнопка «Опубликовать»"))
        return {"ok": True, "steps": len(steps), "has_publish": has_pub}

    @app.post("/api/ext/log")
    async def ext_log(req: Request):
        d = await req.json()
        engine.log(str(d.get("text", ""))[:500])
        return {"ok": True}

    @app.get("/api/ext/file")
    async def ext_file(path: str):
        p = Path(path).resolve()
        if C.PREPARED_DIR.resolve() not in p.parents or not p.exists():
            raise HTTPException(404)
        return FileResponse(p, media_type="image/jpeg")

    @app.post("/api/app/show_window")
    async def show_window():
        """Кнопка «Открыть Donini Poster» в расширении: показать окно программы (или открыть его)."""
        fn = getattr(engine, "show_window", None)
        if not fn:
            raise HTTPException(404, "недоступно")
        await asyncio.get_event_loop().run_in_executor(None, fn)
        return {"ok": True}

    @app.post("/api/quit")
    async def quit_app():
        engine.log("Выключение программы…")
        asyncio.get_event_loop().call_later(0.5, lambda: engine.quit_event.set())
        return {"ok": True}

    return app
