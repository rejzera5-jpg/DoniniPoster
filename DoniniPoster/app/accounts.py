"""Аккаунты: сайты, аккаунты с данными для входа и общая лента входящих (почта по IMAP).

Сообщения клиентов с OLX и других досок тоже приходят сюда: сайты присылают письмо
«Masz nową wiadomość…» на почту аккаунта, программа читает его по IMAP.
Пароли хранятся зашифрованными средствами Windows (DPAPI) — расшифровать их можно
только под вашей учётной записью Windows на этом компьютере.
"""
import base64
import ctypes
import email
import imaplib
import json
import re
import subprocess
import threading
import time
from ctypes import wintypes
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime

from . import config as C

FILE = C.DATA / "accounts.json"
PROFILES = C.DATA / "account-profiles"
_lock = threading.RLock()

DEFAULT_SITES = [
    {"id": "olx", "name": "olx.pl", "url": "https://www.olx.pl/myaccount/answers/", "color": "#23e5db", "ink": "#002f34", "letter": "OLX", "match": "olx"},
    {"id": "vinted", "name": "vinted.pl", "url": "https://www.vinted.pl/inbox", "color": "#09b1ba", "ink": "#ffffff", "letter": "V", "match": "vinted"},
    {"id": "allegro", "name": "allegro.pl", "url": "https://allegro.pl/moje-allegro", "color": "#ff5a00", "ink": "#ffffff", "letter": "A", "match": "allegro"},
    {"id": "gmail", "name": "Почта Gmail", "url": "https://mail.google.com/", "color": "#ea4335", "ink": "#ffffff", "letter": "G", "match": "", "mail": True},
]

IMAP_HOSTS = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com", "wp.pl": "imap.wp.pl", "o2.pl": "poczta.o2.pl",
              "interia.pl": "poczta.interia.pl", "onet.pl": "imap.poczta.onet.pl", "outlook.com": "outlook.office365.com",
              "hotmail.com": "outlook.office365.com", "yandex.ru": "imap.yandex.ru", "mail.ru": "imap.mail.ru", "ukr.net": "imap.ukr.net",
              "gmx.com": "imap.gmx.com", "gmx.net": "imap.gmx.net", "gmx.de": "imap.gmx.net", "gmx.pl": "imap.gmx.com",
              "op.pl": "imap.poczta.onet.pl", "poczta.onet.pl": "imap.poczta.onet.pl", "tlen.pl": "poczta.o2.pl", "go2.pl": "poczta.o2.pl"}


# ---------- шифрование паролей (Windows DPAPI) ----------
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    src = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("Windows не смог зашифровать/расшифровать пароль")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def enc(s: str) -> str:
    return base64.b64encode(_dpapi(s.encode("utf-8"), True)).decode() if s else ""


def dec(s: str) -> str:
    try:
        return _dpapi(base64.b64decode(s), False).decode("utf-8") if s else ""
    except Exception:
        return ""


# ---------- хранение ----------
def load():
    with _lock:
        try:
            d = json.loads(FILE.read_text("utf-8"))
        except Exception:
            d = {}
        d.setdefault("sites", [dict(s) for s in DEFAULT_SITES])
        d.setdefault("accounts", [])
        d.setdefault("messages", [])
        d.setdefault("seq", 1)
        d.setdefault("replies", list(DEFAULT_REPLIES))
        if not d.get("phone_key"):
            import secrets
            d["phone_key"] = secrets.token_urlsafe(18)
        return d


def save(d):
    with _lock:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        d["messages"] = sorted(d["messages"], key=lambda m: m.get("ts", 0), reverse=True)[:3000]
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(FILE)


def next_id(d):
    d["seq"] += 1
    return d["seq"]


def public(d):
    """То, что видит окно программы: без паролей, но с отметкой, что пароль есть."""
    accts = []
    for a in d["accounts"]:
        v = {k: a.get(k, "") for k in ("id", "site", "name", "login", "via", "phone", "proxy", "note", "status", "mailbox", "last_check", "last_error")}
        v["queues"] = a.get("queues") or []
        v["logged"] = bool(a.get("logged"))
        n = _norm(a.get("login", "")) if "@" in a.get("login", "") else ""
        v["fwd"] = bool(n and n in d.get("forwards", {}))           # письма уже приходят пересылкой
        v["fwd_set"] = bool(n and n in d.get("fwd_marked", {}))     # вы отметили «пересылку включил»
        v["last_open"] = a.get("last_open")
        v["has_pass"] = bool(a.get("pass"))
        v["has_app_pass"] = bool(a.get("app_pass"))
        accts.append(v)
    return {"sites": d["sites"], "accounts": accts, "messages": d["messages"][:800], "replies": d["replies"],
            "main_box": d.get("main_box")}


def poster_id(s):
    """Этот же сайт в DoniniPoster: выбранный вручную или найденный по названию (olx.pl → OLX.pl / olx_pl)."""
    if s.get("poster"):
        return s["poster"]
    name = (s.get("name") or "").lower()
    try:
        for p in C.load_sites():
            if p["id"] == s.get("id") or p["name"].lower() == name or p["id"] == name.replace(".", "_"):
                return p["id"]
    except Exception:
        pass
    return s.get("id")


def account_for(queue_id, poster_site_id):
    """Какой аккаунт закреплён за очередью на этом сайте (для отметки «выставлено с аккаунта …»)."""
    try:
        d = load()
        for a in d["accounts"]:
            s = next((x for x in d["sites"] if x["id"] == a["site"]), {})
            if queue_id in (a.get("queues") or []) and poster_id(s) == poster_site_id:
                return a["id"]
    except Exception:
        pass
    return None


# ---------- коды подтверждения ----------
_CODE_WORDS = re.compile(r"(kod|code|код|weryfik|verif|potwierdz|подтвержд|confirm|jednorazow|one-time|otp|pin|c[oó]digo|verifizierung|bestätig)", re.I)
_CODE = re.compile(r"(?<![\d\-/.:,])(\d{3}[ \-]?\d{3}|\d{4,9})(?![\d\-/.:,])")


def find_code(subject, text):
    blob = f"{subject}\n{text}"
    if not _CODE_WORDS.search(blob):
        return ""
    for m in _CODE.finditer(blob):
        c = m.group(1)
        digits = re.sub(r"\D", "", c)
        if 4 <= len(digits) <= 9 and not re.fullmatch(r"(19|20)\d\d", digits):
            return c
    return ""


def _dh(v):
    try:
        return str(make_header(decode_header(v or "")))
    except Exception:
        return v or ""


def _text_of(msg):
    plain, html = "", ""
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ct = part.get_content_type()
        if part.get_content_disposition() == "attachment":
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            s = payload.decode(part.get_content_charset() or "utf-8", "replace")
        except Exception:
            continue
        if ct == "text/plain" and not plain:
            plain = s
        elif ct == "text/html" and not html:
            html = s
    if not plain and html:
        plain = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
        plain = re.sub(r"(?s)<[^>]+>", " ", plain)
        plain = re.sub(r"&nbsp;", " ", plain)
        plain = re.sub(r"&[a-z]+;", "", plain)
    return re.sub(r"\s+", " ", plain).strip(), html


_CHAT_HINT = re.compile(r"(answer|wiadomo|message|conversation|chat|inbox|odpowied|reply|messages)", re.I)


def find_link(html, text, match):
    """Ссылка из письма, которая ведёт в переписку на сайте (для кнопки «Ответить»)."""
    if not match:
        return ""
    links = re.findall(r'href=["\'](https?://[^"\']+)', html or "", re.I) or re.findall(r"https?://\S+", text or "")
    links = [l.replace("&amp;", "&") for l in links if match in l.lower() and not re.search(r"(unsubscribe|wypisz|settings|ustawienia|privacy|help|pomoc)", l, re.I)]
    for l in links:
        if _CHAT_HINT.search(l):
            return l
    return ""


# ---------- вход через почту (Wallapop и др.: сайт присылает код или ссылку на почту вместо пароля) ----------
VIA_MAIL = "Через почту (код из письма)"
_LOGIN_HINT = re.compile(r"(login|log-in|signin|sign-in|auth|magic|verif|token|session|acceso|acced|iniciar|inicio|confirm|validat|otp|passwordless|logowan|anmeld)", re.I)
_LINK_BAD = re.compile(r"(unsubscribe|wypisz|baja|darse|privacy|privacidad|help|ayuda|pomoc|\.png|\.jpg|\.gif|/app/item|/item/|cookies|legal|terms|condiciones)", re.I)


def mail_login(a, s=None):
    """Аккаунт входит без пароля — по коду/ссылке из письма."""
    return (a.get("via") or "") == VIA_MAIL


def find_login_link(html, text, match):
    """Ссылка «войти» из письма сайта (вход без пароля)."""
    if not match:
        return ""
    links = re.findall(r'href=["\'](https?://[^"\']+)', html or "", re.I) or re.findall(r"https?://\S+", text or "")
    for l in links:
        l = l.replace("&amp;", "&")
        if match in l.lower() and _LOGIN_HINT.search(l) and not _LINK_BAD.search(l):
            return l
    return ""


DEFAULT_REPLIES = ["Dzień dobry! Tak, przedmiot jest dostępny.", "Mogę wysłać przez Przesyłkę OLX.",
                   "Cena jest ostateczna, ale wysyłka gratis.", "Dziękuję, już nieaktualne."]


def parse_bulk(text):
    """Строки «почта;пароль;телефон;прокси;название» (разделитель ; | или Tab, для «почта:пароль» — двоеточие)."""
    out = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = re.split(r"\s*[;|\t]\s*", line)
        if len(parts) == 1 and line.count(":") == 1:
            parts = line.split(":")
        parts += [""] * 6
        login, pw, phone, proxy, name, app_pw = [p.strip() for p in parts[:6]]
        if login:
            out.append({"login": login, "pass": pw, "phone": phone, "proxy": proxy, "name": name or login.split("@")[0],
                        "app_pass": app_pw.replace(" ", "")})
    return out


def imap_host(login):
    dom = login.split("@")[-1].lower()
    return IMAP_HOSTS.get(dom, "imap." + dom)


_ADDR = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
FWD_SUBJ = re.compile(r"(forwarding confirmation|потвержд\w* пересылк|подтвержд\w* пересылк|potwierdzenie przekazywania|weiterleitungsbest)", re.I)


def _fwd_link(subject, html, text):
    """Ссылка «подтвердить пересылку» из письма Google."""
    if not FWD_SUBJ.search(subject or ""):
        return ""
    for l in re.findall(r'href=["\'](https?://[^"\']+)', html or "", re.I) + re.findall(r"https?://\S+", text or ""):
        l = l.replace("&amp;", "&")
        if "google.com" in l and ("/vf" in l or "vf-" in l):
            return l
    return ""


def recipients(msg):
    """Кому письмо было адресовано изначально (для писем, пересланных из других Gmail)."""
    out = []
    for h in ("X-Forwarded-For", "Delivered-To", "X-Original-To", "To", "Cc"):
        for v in msg.get_all(h) or []:
            out += [x.lower() for x in _ADDR.findall(_dh(v))]
    return out


def _norm(addr):
    """Gmail не различает точки и «+метки»: d.o.n.i.n.i+olx@gmail.com == donini@gmail.com."""
    user, _, dom = addr.lower().partition("@")
    user = user.split("+")[0]
    if dom in ("gmail.com", "googlemail.com"):
        user, dom = user.replace(".", ""), "gmail.com"
    return f"{user}@{dom}"


def _route(d, mailbox, sender, subject, rcpts=(), text=""):
    """Кому показать письмо.
    1) Определяем почту-получателя: если письмо переслано из другого Gmail — это его исходный адрес, иначе — сам ящик.
       Письмо «подтвердите пересылку» Google относим к той почте, что упомянута в тексте.
    2) Среди аккаунтов с этой почтой выбираем аккаунт сайта, от которого письмо (olx, vinted…), иначе аккаунт почты."""
    box = _norm(mailbox["login"])
    known = {_norm(a.get("login", "")) for a in d["accounts"] if "@" in a.get("login", "")}
    owner = box
    pool = list(rcpts)
    if FWD_SUBJ.search(subject or ""):
        pool = [x.lower() for x in _ADDR.findall(text or "")] + pool
    for r in pool:
        n = _norm(r)
        if n != box and n in known:
            owner = n
            break
    blob = (sender + " " + subject).lower()
    mine = [a for a in d["accounts"] if _norm(a.get("login", "")) == owner]
    for a in mine:
        s = next((x for x in d["sites"] if x["id"] == a["site"]), None)
        if s and not s.get("mail") and s.get("match") and s["match"] in blob:
            return a["id"], s["id"], owner
    mail_acc = next((a for a in mine if (next((x for x in d["sites"] if x["id"] == a["site"]), {}) or {}).get("mail")), None)
    if owner != box and (mail_acc or mine):
        a = mail_acc or mine[0]
        return a["id"], a["site"], owner
    return mailbox["id"], mailbox["site"], owner


def check_mailbox(acct_id, log=print, limit=40):
    """Забрать новые письма одного ящика. Возвращает список новых сообщений."""
    d = load()
    a = next((x for x in d["accounts"] if x["id"] == acct_id), None)
    if not a:
        return []
    pw = dec(a.get("app_pass", ""))
    if not pw:
        return []
    new = []
    fwd_seen = {}
    try:
        M = imaplib.IMAP4_SSL(imap_host(a["login"]), timeout=25)
        M.login(a["login"], pw.replace(" ", ""))
        M.select("INBOX", readonly=True)
        since = time.strftime("%d-%b-%Y", time.gmtime(time.time() - 3 * 86400))
        typ, data = M.uid("search", None, f"(SINCE {since})")
        uids = (data[0] or b"").split()[-limit:]
        known = {m.get("uid") for m in d["messages"] if m.get("box") == a["id"]}
        for uid in uids:
            u = uid.decode()
            if u in known:
                continue
            typ, raw = M.uid("fetch", uid, "(BODY.PEEK[])")
            if not raw or not raw[0]:
                continue
            msg = email.message_from_bytes(raw[0][1])
            name, addr = parseaddr(_dh(msg.get("From")))
            subject = _dh(msg.get("Subject"))
            text, html = _text_of(msg)
            try:
                ts = parsedate_to_datetime(msg.get("Date")).timestamp()
            except Exception:
                ts = time.time()
            acct, site, owner = _route(d, a, f"{name} {addr}", subject, recipients(msg), text[:3000])
            if owner != _norm(a["login"]):
                fwd_seen[owner] = max(fwd_seen.get(owner, 0), ts)
            match = (next((x for x in d["sites"] if x["id"] == site), {}) or {}).get("match", "")
            new.append({"id": next_id(d), "box": a["id"], "uid": u, "acct": acct, "site": site, "kind": "mail",
                        "from": name or addr, "addr": addr, "subject": subject, "text": text[:600],
                        "link": find_link(html, text, match) or _fwd_link(subject, html, text),
                        "fwd": bool(FWD_SUBJ.search(subject or "")),
                        "login_link": find_login_link(html, text, match),
                        "code": find_code(subject, text[:2000]), "ts": ts, "new": True})
        M.logout()
        a["status"], a["last_error"] = "ok", ""
    except imaplib.IMAP4.error as e:
        hint = "«пароль приложения»" if "gmail" in a["login"].lower() else "пароль и что в настройках этой почты включён доступ IMAP"
        a["status"], a["last_error"] = "bad", f"Почта не пустила: проверьте {hint} (" + str(e)[:80] + ")"
    except Exception as e:
        a["status"], a["last_error"] = "bad", "Нет связи с почтой: " + str(e)[:100]
    a["last_check"] = time.time()
    # свежие данные могли поменяться, пока ждали почту — дописываем к ним
    with _lock:
        cur = load()
        for x in cur["accounts"]:
            if x["id"] == a["id"]:
                x.update(status=a["status"], last_error=a["last_error"], last_check=a["last_check"])
        cur["seq"] = max(cur["seq"], d["seq"])
        cur["messages"].extend(new)
        # почты, чьи письма уже приходят сюда пересылкой, — считаем подключёнными
        fw = cur.setdefault("forwards", {})
        for owner, t in fwd_seen.items():
            fw[owner] = {"box": a["id"], "seen": max(t, (fw.get(owner) or {}).get("seen", 0))}
        save(cur)
    if a["last_error"]:
        log(f"⚠️ Аккаунты: {a['login']} — {a['last_error']}")
    return new


def check_all(log=print):
    d = load()
    new = []
    for a in d["accounts"]:
        if a.get("app_pass"):
            new += check_mailbox(a["id"], log)
    return new


# ---------- открыть аккаунт в отдельном профиле браузера ----------
def open_in_browser(acct_id, browser_exe, url=""):
    d = load()
    a = next((x for x in d["accounts"] if x["id"] == acct_id), None)
    if not a:
        raise ValueError("Аккаунт не найден")
    s = next((x for x in d["sites"] if x["id"] == a["site"]), {})
    if not browser_exe:
        raise ValueError("Не нашёл браузер на компьютере")
    prof = PROFILES / f"acc-{a['id']}"
    prof.mkdir(parents=True, exist_ok=True)
    args = [browser_exe, f"--user-data-dir={prof}", "--no-first-run", "--no-default-browser-check", "--new-window"]
    px = (a.get("proxy") or "").strip()
    if px and px not in ("без прокси", "-", "—"):
        parts = px.replace("http://", "").split(":")
        if len(parts) >= 2:
            args.append(f"--proxy-server=http://{parts[0]}:{parts[1]}")
    args.append(url if (url or "").startswith("http") else (s.get("url") or "about:blank"))
    subprocess.Popen(args, close_fds=True)
    with _lock:
        cur = load()
        for x in cur["accounts"]:
            if x["id"] == a["id"]:
                x["last_open"] = time.time()
                if x.get("status") in ("", None, "off"):
                    x["status"] = "open"
        save(cur)
    return str(prof)
