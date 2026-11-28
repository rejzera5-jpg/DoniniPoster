"""Загрузка товаров на сайт Donini Tools (папка сайта на компьютере).

Товар записывается в файл products.js в папке сайта, фото копируются в папку photos/.
Сайт сразу показывает эти товары. Для публикации загрузите всю папку сайта на хостинг.

Настройки в data/sites/donini_tools.json:
  site_dir     — папка сайта (по умолчанию Рабочий стол\\Donini Tools)
  category     — категория для товаров, например "Товары для дома"
  subcategory  — подкатегория (можно пусто)
"""
import json
import os
import shutil
import threading
import time
from pathlib import Path

_LOCK = threading.Lock()
PREFIX = "window.DT_PRODUCTS = "


def _site_dir(site):
    d = (site.get("site_dir") or "").strip()
    if d:
        return Path(d)
    return Path(os.path.expanduser("~")) / "Desktop" / "Donini Tools"


def _load(path):
    if not path.exists():
        return []
    txt = path.read_text("utf-8").strip()
    if txt.startswith(PREFIX):
        txt = txt[len(PREFIX):]
    txt = txt.rstrip(";").strip()
    return json.loads(txt) if txt else []


def _save(path, items):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(PREFIX + json.dumps(items, ensure_ascii=False, indent=0) + ";\n", "utf-8")
    os.replace(tmp, path)


async def post(page, ad, site, engine, dry_run=False):
    root = _site_dir(site)
    if not (root / "index.html").exists():
        raise RuntimeError(f"не найдена папка сайта Donini Tools: {root} (укажите site_dir в настройках сайта)")
    code = str(ad["code"])
    cat = (ad.get("category") or site.get("category") or "Новинки").strip()
    sub = (ad.get("subcategory") or site.get("subcategory") or "").strip()
    if dry_run:
        engine.log(f"Donini Tools (проверка): {ad['title']} → {cat}/{sub}")
        return str(root / "index.html")

    photo_dir = root / "photos"
    photo_dir.mkdir(exist_ok=True)
    imgs = []
    for i, ph in enumerate((ad.get("photos") or [])[: int(site.get("max_photos") or 10)]):
        src = Path(ph)
        if not src.exists():
            continue
        name = f"{code}_{i + 1}{src.suffix.lower() or '.jpg'}"
        shutil.copyfile(src, photo_dir / name)
        imgs.append("photos/" + name)

    item = {
        "code": code,
        "name": ad["title"].strip(),
        "price": float(ad.get("price") or 0),
        "desc": ad.get("body") or "",
        "size": ad.get("size") or "",
        "cat": cat,
        "sub": sub,
        "img": imgs[0] if imgs else "",
        "imgs": imgs,
        "added": int(time.time()),
    }
    with _LOCK:
        path = root / "products.js"
        items = [x for x in _load(path) if str(x.get("code")) != code]
        items.insert(0, item)
        _save(path, items)
    engine.log(f"Donini Tools: добавлен {code} — {item['name']} ({cat}{' / ' + sub if sub else ''}), всего {len(items)}")
    return f"{root / 'index.html'}#{code}"
