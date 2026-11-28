"""Перенос DoniniPoster на другой компьютер: аккаунты, пароли, входы на сайты (профили браузера), настройки.

Пароли и ключи профилей зашифрованы Windows (DPAPI) и привязаны к этому ПК, поэтому просто скопировать папку нельзя.
Экспорт: расшифровываем их здесь и кладём в архив, зашифрованный ВАШИМ паролем.
Импорт на новом ПК: расшифровываем вашим паролем и снова шифруем средствами Windows — уже под новый ПК.
Шифрование архива — только стандартная библиотека Python: scrypt + HMAC-SHA256 (поток) + HMAC-проверка целостности.
"""
import base64
import hashlib
import hmac
import json
import os
import shutil
import time
import zipfile
from pathlib import Path

from . import accounts as ACC
from . import config as C

MAGIC = b"DPXFER1"
SKIP_DIRS = {"Cache", "Code Cache", "GPUCache", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache", "GrShaderCache",
             "ShaderCache", "GraphiteDawnCache", "CacheStorage", "ScriptCache", "Crashpad", "BrowserMetrics",
             "component_crx_cache", "optimization_guide_model_store", "Safe Browsing", "segmentation_platform",
             "OnDeviceHeadSuggestModel", "screen_ai", "WasmTtsEngine", "hyphen-data", "extensions_crx_cache"}
SKIP_FILES = {"SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile", "LOCK"}
# данные основной программы, которые тоже переносим (кроме фото — они большие и лежат в папках очередей)
DATA_FILES = ["config.json", "state.json"]
DATA_DIRS = ["sites"]


# ---------- шифрование вашим паролем ----------
def _keys(password, salt):
    k = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=64)
    return k[:32], k[32:]


def _stream(key, nonce, n):
    out, i = bytearray(), 0
    while len(out) < n:
        out += hmac.new(key, nonce + i.to_bytes(8, "big"), hashlib.sha256).digest()
        i += 1
    return bytes(out[:n])


def seal(data: bytes, password: str) -> bytes:
    salt, nonce = os.urandom(16), os.urandom(16)
    ek, mk = _keys(password, salt)
    ct = bytes(a ^ b for a, b in zip(data, _stream(ek, nonce, len(data))))
    tag = hmac.new(mk, MAGIC + salt + nonce + ct, hashlib.sha256).digest()
    return MAGIC + salt + nonce + tag + ct


def unseal(blob: bytes, password: str) -> bytes:
    if not blob.startswith(MAGIC):
        raise ValueError("Это не файл переноса DoniniPoster")
    salt, nonce, tag, ct = blob[7:23], blob[23:39], blob[39:71], blob[71:]
    ek, mk = _keys(password, salt)
    if not hmac.compare_digest(tag, hmac.new(mk, MAGIC + salt + nonce + ct, hashlib.sha256).digest()):
        raise ValueError("Неверный пароль (или файл повреждён)")
    return bytes(a ^ b for a, b in zip(ct, _stream(ek, nonce, len(ct))))


# ---------- ключ профиля браузера (им зашифрованы куки = входы на сайты) ----------
def _profile_key(prof: Path):
    try:
        ls = json.loads((prof / "Local State").read_text("utf-8"))
        oc = ls.get("os_crypt") or {}
        raw = base64.b64decode(oc.get("encrypted_key", ""))
        if raw.startswith(b"DPAPI"):
            return base64.b64encode(ACC._dpapi(raw[5:], False)).decode(), bool(oc.get("app_bound_encrypted_key"))
    except Exception:
        pass
    return None, False


def _put_profile_key(prof: Path, key_b64: str):
    f = prof / "Local State"
    try:
        ls = json.loads(f.read_text("utf-8"))
    except Exception:
        ls = {}
    oc = ls.setdefault("os_crypt", {})
    oc["encrypted_key"] = base64.b64encode(b"DPAPI" + ACC._dpapi(base64.b64decode(key_b64), True)).decode()
    oc.pop("app_bound_encrypted_key", None)
    f.write_text(json.dumps(ls), "utf-8")


# ---------- экспорт ----------
def export(password: str, dest_dir: Path, log=print, profiles=True):
    if len(password or "") < 6:
        raise ValueError("Пароль для архива — минимум 6 символов")
    d = ACC.load()
    secrets = {"accounts": {}, "profile_keys": {}, "data": {}, "made": time.time(), "pc": os.environ.get("COMPUTERNAME", "")}
    for a in d["accounts"]:
        secrets["accounts"][str(a["id"])] = {"pass": ACC.dec(a.get("pass", "")), "app_pass": ACC.dec(a.get("app_pass", ""))}
    plain = json.loads(json.dumps(d))
    for a in plain["accounts"]:
        a.pop("pass", None)
        a.pop("app_pass", None)
    secrets["accounts_json"] = plain
    for name in DATA_FILES:  # config.json может содержать токен Telegram — тоже внутрь зашифрованной части
        f = C.DATA / name
        if f.exists():
            secrets["data"][name] = f.read_text("utf-8")
    app_bound = []
    if profiles and ACC.PROFILES.exists():
        for prof in ACC.PROFILES.iterdir():
            if prof.is_dir():
                k, ab = _profile_key(prof)
                if k:
                    secrets["profile_keys"][prof.name] = k
                if ab:
                    app_bound.append(prof.name)
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / f"DoniniPoster_перенос_{time.strftime('%Y-%m-%d_%H-%M')}.dpx"
    n_files = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        z.writestr("secrets.bin", seal(json.dumps(secrets, ensure_ascii=False).encode("utf-8"), password))
        z.writestr("README.txt", "Файл переноса DoniniPoster. Откройте на новом ПК: Аккаунты → ⇄ Перенос → «Загрузить с другого ПК».\n"
                                 "Без пароля, который вы задали при сохранении, данные из него не прочитать.\n")
        for name in DATA_DIRS:
            base = C.DATA / name
            for f in base.rglob("*") if base.exists() else []:
                if f.is_file():
                    z.write(f, f"data/{name}/{f.relative_to(base).as_posix()}")
        if profiles and ACC.PROFILES.exists():
            for root, dirs, files in os.walk(ACC.PROFILES):
                dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
                for fn in files:
                    if fn in SKIP_FILES or fn.endswith((".tmp", ".log")) and "Local Storage" not in root:
                        continue
                    p = Path(root) / fn
                    try:
                        z.write(p, "profiles/" + p.relative_to(ACC.PROFILES).as_posix())
                        n_files += 1
                    except (PermissionError, OSError):
                        pass  # файл занят открытым браузером — пропускаем
    size = out.stat().st_size / 1024 / 1024
    log(f"📦 Перенос: сохранено {len(d['accounts'])} аккаунтов, {len(secrets['profile_keys'])} профилей со входом → {out} ({size:.1f} МБ)")
    return {"path": str(out), "size_mb": round(size, 1), "accounts": len(d["accounts"]),
            "profiles": len(secrets["profile_keys"]), "files": n_files, "app_bound": app_bound}


# ---------- импорт ----------
def import_file(src: Path, password: str, log=print):
    with zipfile.ZipFile(src) as z:
        secrets = json.loads(unseal(z.read("secrets.bin"), password).decode("utf-8"))
        stamp = time.strftime("%Y-%m-%d_%H-%M")
        backup = C.DATA / f"backup_before_import_{stamp}"
        backup.mkdir(parents=True, exist_ok=True)
        for name in DATA_FILES + ["accounts.json"]:
            if (C.DATA / name).exists():
                shutil.copy2(C.DATA / name, backup / name)
        # аккаунты: пароли снова шифруем средствами Windows этого ПК
        d = secrets["accounts_json"]
        for a in d["accounts"]:
            s = secrets["accounts"].get(str(a["id"])) or {}
            if s.get("pass"):
                a["pass"] = ACC.enc(s["pass"])
            if s.get("app_pass"):
                a["app_pass"] = ACC.enc(s["app_pass"])
            if a.get("status") == "open":
                a["status"] = "off"
        ACC.save(d)
        for name, text in (secrets.get("data") or {}).items():
            (C.DATA / name).write_text(text, "utf-8")
        # сайты и профили браузера
        n = 0
        for info in z.infolist():
            name = info.filename
            if info.is_dir() or ".." in name:
                continue
            if name.startswith("data/"):
                target = C.DATA / name[5:]
            elif name.startswith("profiles/"):
                target = ACC.PROFILES / name[9:]
            else:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as fsrc, open(target, "wb") as fdst:
                shutil.copyfileobj(fsrc, fdst)
            n += 1
        for prof, key in (secrets.get("profile_keys") or {}).items():
            p = ACC.PROFILES / prof
            if p.exists():
                _put_profile_key(p, key)
    log(f"📥 Перенос: загружено {len(d['accounts'])} аккаунтов и {len(secrets.get('profile_keys') or {})} профилей со входом. "
        f"Прежние данные сохранены в {backup}")
    return {"accounts": len(d["accounts"]), "profiles": len(secrets.get("profile_keys") or {}), "files": n, "backup": str(backup)}
