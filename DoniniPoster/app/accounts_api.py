"""Аккаунты: адреса /api/accounts/* и мобильная версия /m.

Подключается одной строкой в server.py: `accounts_api.register(app, engine)`.
Отдельный файл — чтобы правки основного server.py не задевали аккаунты.
"""
import asyncio
import socket
import time
from datetime import datetime

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from . import accounts as ACC
from . import config as C

FIELDS = ("site", "name", "login", "via", "phone", "proxy", "note")
# что разрешено открывать с телефона (с другого устройства в сети) — только аккаунты
PHONE_PATHS = ("/m", "/m.webmanifest", "/m-sw.js", "/icon.png", "/ui/style.css", "/ui/accounts.js", "/api/accounts")


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def register(app, engine):
    WEB = C.ROOT / "app" / "web"

    # ---------- защита: с других устройств — только страницы аккаунтов и только с ключом ----------
    @app.middleware("http")
    async def phone_guard(request: Request, call_next):
        host = request.client.host if request.client else ""
        if host in ("127.0.0.1", "::1", "localhost", "testclient"):
            return await call_next(request)
        path = request.url.path
        if path in ("/m/app.apk", "/m/app.json"):  # приложение и номер версии — без секретов, скачиваются без ключа
            return await call_next(request)
        if not any(path == p or path.startswith(p + "/") for p in PHONE_PATHS):
            return JSONResponse({"detail": "С телефона доступна только вкладка «Аккаунты»"}, 403)
        key = ACC.load()["phone_key"]
        got = request.query_params.get("k") or request.cookies.get("dp_k") or ""
        if got != key:
            return HTMLResponse("<h3 style='font-family:sans-serif'>Нет доступа. Откройте ссылку из программы (Аккаунты → 📱 Телефон).</h3>", 403)
        resp = await call_next(request)
        if request.query_params.get("k"):
            resp.set_cookie("dp_k", key, max_age=3600 * 24 * 365, httponly=True, samesite="lax")
        return resp

    # ---------- статистика ----------
    def stats():
        d = ACC.load()
        now = time.time()
        day0 = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        prods = list((getattr(engine, "state", None) or {}).get("products", {}).values()) if isinstance(getattr(engine, "state", None), dict) else []
        out = {}
        for a in d["accounts"]:
            s = next((x for x in d["sites"] if x["id"] == a["site"]), {})
            psite = ACC.poster_id(s)
            qs = set(a.get("queues") or [])
            posted = []
            for p in prods:
                st = (p.get("sites") or {}).get(psite) or {}
                if st.get("status") != "done" or not st.get("at"):
                    continue
                if st.get("account") == a["id"] or (st.get("account") is None and p.get("line") in qs):
                    try:
                        posted.append(datetime.fromisoformat(st["at"]).timestamp())
                    except Exception:
                        pass
            ms = [m["ts"] for m in d["messages"] if m.get("acct") == a["id"]]
            out[a["id"]] = {"posted_today": sum(t >= day0 for t in posted), "posted_7d": sum(t >= now - 7 * 86400 for t in posted),
                            "posted_total": len(posted), "last_posted": max(posted) if posted else None,
                            "msgs_today": sum(t >= day0 for t in ms), "msgs_7d": sum(t >= now - 7 * 86400 for t in ms),
                            "last_msg": max(ms) if ms else None}
        return out

    # ---------- фоновая проверка почты ----------
    async def poll_loop():
        await asyncio.sleep(20)
        while True:
            try:
                new = await asyncio.to_thread(ACC.check_all, engine.log)
                if new:
                    engine.log(f"📬 Аккаунты: новых сообщений — {len(new)}")
            except Exception as e:
                engine.log(f"⚠️ Аккаунты: ошибка проверки почты — {e}")
            mins = max(1, int(engine.cfg.get("accounts_check_min", 2) or 2))
            await asyncio.sleep(mins * 60)

    @app.on_event("startup")
    async def _start_poll():
        asyncio.create_task(poll_loop())

    # ---------- данные ----------
    @app.get("/api/accounts")
    async def acc_list(request: Request):
        r = ACC.public(ACC.load())
        try:
            r["stats"] = stats()
        except Exception as e:
            r["stats"] = {}
            engine.log(f"⚠️ Аккаунты: статистика не посчиталась — {e}")
        try:
            r["queues"] = [{"id": q["id"], "name": q.get("name", q["id"])} for q in engine.cfg.get("lines", []) if q.get("id") != "site"]
            r["poster_sites"] = [{"id": s["id"], "name": s["name"]} for s in C.load_sites()]
        except Exception:
            r["queues"], r["poster_sites"] = [], []
        return r

    @app.post("/api/accounts/site")
    async def site_save(data: dict):
        import re
        name = (data.get("name") or "").strip()
        if not name:
            raise HTTPException(400, "Впишите название сайта")
        with ACC._lock:
            d = ACC.load()
            s = next((x for x in d["sites"] if x["id"] == data.get("id")), None)
            if not s:
                base = re.sub(r"[^a-z0-9]+", "", name.lower().split(".")[0]) or "site"
                sid = base
                while any(x["id"] == sid for x in d["sites"]):
                    sid = f"{base}{ACC.next_id(d)}"
                s = {"id": sid, "color": "#3a3441", "ink": "#efe9e2", "letter": name[:1].upper()}
                d["sites"].append(s)
            url = (data.get("url") or "").strip()
            if url and not url.startswith("http"):
                url = "https://" + url
            s.update(name=name, url=url or ("https://" + name if "." in name else ""),
                     match=(data.get("match") or name.split(".")[0]).strip().lower())
            if "poster" in data:
                s["poster"] = data.get("poster") or ""
            ACC.save(d)
        return {"ok": True, "id": s["id"]}

    @app.post("/api/accounts/site/delete")
    async def site_delete(data: dict):
        with ACC._lock:
            d = ACC.load()
            if any(a["site"] == data.get("id") for a in d["accounts"]):
                raise HTTPException(400, "Сначала удалите или перенесите аккаунты этого сайта")
            d["sites"] = [s for s in d["sites"] if s["id"] != data.get("id")]
            ACC.save(d)
        return {"ok": True}

    @app.post("/api/accounts/save")
    async def acc_save(data: dict):
        with ACC._lock:
            d = ACC.load()
            a = next((x for x in d["accounts"] if x["id"] == data.get("id")), None)
            if not a:
                a = {"id": ACC.next_id(d), "status": "off", "created": time.time()}
                d["accounts"].append(a)
            for k in FIELDS:
                if k in data:
                    a[k] = str(data[k] or "").strip()
            if isinstance(data.get("queues"), list):
                a["queues"] = [str(q) for q in data["queues"]]
            if "logged" in data:  # «Я вошёл» — дальше профиль браузера открывается уже со входом
                a["logged"] = bool(data["logged"])
            if data.get("pass"):
                a["pass"] = ACC.enc(data["pass"])
            if data.get("app_pass"):
                a["app_pass"] = ACC.enc(data["app_pass"].replace(" ", ""))
                a["status"] = "off"
            if data.get("clear_app_pass"):
                a.pop("app_pass", None)
            ACC.save(d)
        if data.get("app_pass"):
            asyncio.create_task(asyncio.to_thread(ACC.check_mailbox, a["id"], engine.log))
        return {"ok": True, "id": a["id"]}

    @app.post("/api/accounts/bulk")
    async def acc_bulk(data: dict):
        rows = ACC.parse_bulk(data.get("text", ""))
        if not rows:
            raise HTTPException(400, "Не нашёл ни одной строки с логином")
        with ACC._lock:
            d = ACC.load()
            if not any(s["id"] == data.get("site") for s in d["sites"]):
                raise HTTPException(400, "Выберите сайт")
            have = {(a["site"], a.get("login", "").lower()) for a in d["accounts"]}
            added = skipped = 0
            mail = []
            for r in rows:
                if (data.get("site"), r["login"].lower()) in have:
                    skipped += 1
                    continue
                a = {"id": ACC.next_id(d), "site": data.get("site"), "name": r["name"], "login": r["login"],
                     "via": data.get("via") or "Почта и пароль", "phone": r["phone"], "proxy": r["proxy"],
                     "note": data.get("note", ""), "queues": data.get("queues") or [], "status": "off", "created": time.time()}
                if r["pass"]:
                    a["pass"] = ACC.enc(r["pass"])
                if r.get("app_pass"):
                    a["app_pass"] = ACC.enc(r["app_pass"])
                    mail.append(a["id"])
                d["accounts"].append(a)
                have.add((a["site"], a["login"].lower()))
                added += 1
            ACC.save(d)

        async def check_new():
            for i in mail:
                await asyncio.to_thread(ACC.check_mailbox, i, engine.log)
        if mail:
            asyncio.create_task(check_new())
        return {"ok": True, "added": added, "skipped": skipped, "mail": len(mail)}

    @app.post("/api/accounts/delete")
    async def acc_delete(data: dict):
        with ACC._lock:
            d = ACC.load()
            d["accounts"] = [a for a in d["accounts"] if a["id"] != data.get("id")]
            d["messages"] = [m for m in d["messages"] if m.get("acct") != data.get("id") and m.get("box") != data.get("id")]
            ACC.save(d)
        return {"ok": True}

    @app.post("/api/accounts/secret")
    async def acc_secret(data: dict):
        a = next((x for x in ACC.load()["accounts"] if x["id"] == data.get("id")), None)
        if not a:
            raise HTTPException(404, "Аккаунт не найден")
        return {"value": ACC.dec(a.get("pass", ""))}

    @app.post("/api/accounts/read")
    async def acc_read(data: dict):
        ids = set(data.get("ids") or [])
        acct = data.get("acct")
        with ACC._lock:
            d = ACC.load()
            for m in d["messages"]:
                if m["id"] in ids or (acct is not None and m.get("acct") == acct) or data.get("all"):
                    m["new"] = False
            ACC.save(d)
        return {"ok": True}

    @app.post("/api/accounts/main_box")
    async def acc_main_box(data: dict):
        """Главный ящик (не Gmail, обычный пароль), куда все Gmail пересылают письма."""
        login = (data.get("login") or "").strip()
        pw = (data.get("password") or "").strip()
        if "@" not in login:
            raise HTTPException(400, "Впишите адрес главной почты")
        with ACC._lock:
            d = ACC.load()
            gm = next((s for s in d["sites"] if s.get("mail")), None)
            a = next((x for x in d["accounts"] if x.get("login", "").lower() == login.lower() and gm and x["site"] == gm["id"]), None)
            if not a:
                a = {"id": ACC.next_id(d), "site": gm["id"] if gm else "gmail", "name": "Главная почта", "login": login,
                     "via": "Почта и пароль", "phone": "", "proxy": "", "note": "сюда пересылаются все Gmail", "queues": [], "status": "off", "created": time.time()}
                d["accounts"].append(a)
            if pw:
                a["app_pass"] = ACC.enc(pw)
                a["pass"] = a.get("pass") or ACC.enc(pw)
                a["status"] = "off"
            d["main_box"] = {"id": a["id"], "login": login}
            ACC.save(d)
        new = await asyncio.to_thread(ACC.check_mailbox, a["id"], engine.log)
        a2 = next(x for x in ACC.load()["accounts"] if x["id"] == a["id"])
        if a2.get("status") == "bad":
            raise HTTPException(400, a2.get("last_error") or "Не удалось войти в почту")
        return {"ok": True, "id": a["id"], "new": len(new)}

    @app.post("/api/accounts/fwd_mark")
    async def acc_fwd_mark(data: dict):
        with ACC._lock:
            d = ACC.load()
            m = d.setdefault("fwd_marked", {})
            n = ACC._norm(data.get("login") or "")
            if data.get("on", True):
                m[n] = time.time()
            else:
                m.pop(n, None)
            ACC.save(d)
        return {"ok": True}

    @app.post("/api/accounts/replies")
    async def acc_replies(data: dict):
        with ACC._lock:
            d = ACC.load()
            d["replies"] = [str(x).strip() for x in data.get("replies") or [] if str(x).strip()][:30]
            ACC.save(d)
        return {"ok": True}

    @app.post("/api/accounts/check")
    async def acc_check(data: dict):
        if data.get("id"):
            new = await asyncio.to_thread(ACC.check_mailbox, data["id"], engine.log)
        else:
            new = await asyncio.to_thread(ACC.check_all, engine.log)
        return {"ok": True, "new": len(new)}

    @app.post("/api/accounts/login_code")
    async def acc_login_code(data: dict):
        """Вход через почту: проверить почту и отдать свежий код / ссылку входа для этого аккаунта."""
        acct_id, since = data.get("id"), float(data.get("since") or 0) - 120
        a = next((x for x in ACC.load()["accounts"] if x["id"] == acct_id), None)
        if not a:
            raise HTTPException(404, "Аккаунт не найден")
        if a.get("app_pass"):
            await asyncio.to_thread(ACC.check_mailbox, acct_id, engine.log)
        else:  # почта аккаунта пересылается в главную — проверяем все ящики
            await asyncio.to_thread(ACC.check_all, engine.log)
        d = ACC.load()
        ms = [m for m in d["messages"] if m.get("acct") == acct_id and m.get("ts", 0) >= since
              and (m.get("code") or m.get("login_link"))]
        ms.sort(key=lambda m: m.get("ts", 0), reverse=True)
        mail_ok = bool(a.get("app_pass")) or ACC._norm(a.get("login", "")) in d.get("forwards", {}) or bool(d.get("main_box"))
        if not ms:
            return {"found": False, "mail_ok": mail_ok}
        m = ms[0]
        return {"found": True, "mail_ok": mail_ok, "code": m.get("code", ""), "link": m.get("login_link", ""),
                "subject": m.get("subject", ""), "ts": m.get("ts"), "msg": m["id"]}

    @app.post("/api/accounts/open")
    async def acc_open(data: dict):
        from .main import find_user_browser
        _, exe = find_user_browser(engine.cfg)
        try:
            prof = ACC.open_in_browser(data.get("id"), exe, data.get("url") or "")
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {"ok": True, "profile": prof}

    @app.get("/api/accounts/phone")
    async def acc_phone():
        d = ACC.load()
        port = int(engine.cfg.get("port") or 8765)
        on = bool(engine.cfg.get("phone_access"))
        return {"on": on, "url": f"http://{lan_ip()}:{port}/m?k={d['phone_key']}", "needs_restart": on and not getattr(engine, "_lan_listen", False)}

    @app.post("/api/accounts/phone")
    async def acc_phone_set(data: dict):
        cfg = C.load_config()
        cfg["phone_access"] = bool(data.get("on"))
        if data.get("new_key"):  # старая ссылка на телефоне перестанет работать
            import secrets
            with ACC._lock:
                d = ACC.load()
                d["phone_key"] = secrets.token_urlsafe(18)
                ACC.save(d)
        C.save_config(cfg)
        engine.cfg = C.load_config()
        return {"ok": True}

    # ---------- мобильная версия ----------
    @app.get("/m", response_class=HTMLResponse)
    async def mobile():
        return HTMLResponse((WEB / "m.html").read_text("utf-8"), headers={"Cache-Control": "no-store"})

    @app.get("/m.webmanifest")
    async def manifest():
        return JSONResponse({"name": "Donini — Аккаунты", "short_name": "Аккаунты", "start_url": "/m", "display": "standalone",
                             "background_color": "#121014", "theme_color": "#121014",
                             "icons": [{"src": "/icon.png", "sizes": "192x192", "type": "image/png"},
                                       {"src": "/icon.png", "sizes": "512x512", "type": "image/png"}]},
                            media_type="application/manifest+json")

    # ---------- приложение для Android ----------
    @app.get("/m/app.apk")
    async def phone_apk():
        f = WEB / "DoniniAccounts.apk"
        if not f.exists():
            raise HTTPException(404, "Приложение ещё не собрано (phone_app\\build.ps1)")
        return FileResponse(f, media_type="application/vnd.android.package-archive", filename="DoniniAccounts.apk",
                            headers={"Cache-Control": "no-store"})

    @app.get("/m/app.json")
    async def phone_apk_version():
        """Номер версии приложения — телефон сам проверяет обновления."""
        f = WEB / "DoniniAccounts.json"
        if not f.exists():
            raise HTTPException(404, "Нет версии приложения")
        return Response(f.read_bytes(), media_type="application/json; charset=utf-8", headers={"Cache-Control": "no-store"})

    @app.get("/m/pair")
    async def phone_pair(request: Request):
        """Кнопка «Подключить приложение»: открывает приложение и передаёт ему адрес ПК и ключ."""
        from urllib.parse import quote
        key = ACC.load()["phone_key"]
        base = str(request.base_url).rstrip("/")
        q = f"u={quote(base, safe='')}&k={quote(key, safe='')}"
        intent = f"intent://sync?{q}#Intent;scheme=donini;package=pl.donini.accounts;end"
        return HTMLResponse(f"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<body style="background:#121014;color:#efe9e2;font-family:sans-serif;padding:24px;line-height:1.5">
<h3>Подключение приложения…</h3><p>Если приложение не открылось само — нажмите кнопку:</p>
<p><a href="{intent}" style="display:inline-block;background:#23e5db;color:#002f34;padding:14px 20px;border-radius:12px;font-weight:bold;text-decoration:none">Открыть «Donini Аккаунты»</a></p>
<p style="color:#9a929f">Нет приложения? <a href="/m/app.apk" style="color:#23e5db">Скачать и установить</a>, потом вернитесь сюда.</p>
<script>location.href={intent!r};</script></body>""", headers={"Cache-Control": "no-store"})

    @app.get("/api/accounts/phone_app")
    async def phone_app_sync():
        """Аккаунты для приложения на телефоне (вместе с паролями — пускает только с ключом, см. phone_guard)."""
        d = ACC.load()
        sites = [{k: s.get(k, "") for k in ("id", "name", "url", "color", "ink", "letter", "match")} | {"mail": bool(s.get("mail"))} for s in d["sites"]]
        accts = [{"id": a["id"], "site": a.get("site", ""), "name": a.get("name", ""), "login": a.get("login", ""),
                  "phone": a.get("phone", ""), "note": a.get("note", ""), "via": a.get("via", ""), "pass": ACC.dec(a.get("pass", "")),
                  "mail_pass": ACC.dec(a.get("app_pass", ""))}  # пароль почты — для уведомлений о сообщениях на телефоне
                 for a in d["accounts"] if not (next((s for s in d["sites"] if s["id"] == a.get("site")), {}) or {}).get("mail")]
        main_box = None
        mb = d.get("main_box") or {}
        mba = next((a for a in d["accounts"] if a["id"] == mb.get("id")), None)
        if mba and mba.get("app_pass"):
            main_box = {"login": mba.get("login", ""), "pass": ACC.dec(mba.get("app_pass", ""))}
        engine.log(f"📱 Телефон забрал список аккаунтов ({len(accts)})")
        return JSONResponse({"sites": sites, "accounts": accts, "main_box": main_box}, headers={"Cache-Control": "no-store"})

    @app.get("/m-sw.js")
    async def sw():
        js = "self.addEventListener('install',e=>self.skipWaiting());self.addEventListener('fetch',()=>{});"
        return Response(js, media_type="text/javascript")
