"""Проверка фото на своём сайте (WooCommerce): находит битые, недокачанные, замыленные фото и повторы в товарах сайта
и по вашей кнопке убирает их из товара. Проверка — та же, что у очереди (photo_qc). Файлы в медиатеке WordPress
не удаляются: фото только снимается с товара, у товара всегда остаётся хотя бы одно фото."""
import json
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config as C
from . import photo_qc

RESULT_FILE = C.DATA / "site_photo_check.json"
TMP = C.DATA / "_site_photo_check"
STATE = {"running": False, "stop": False, "done": 0, "total": 0, "checked_photos": 0, "msg": "", "started": 0}
_lock = threading.Lock()


def load_result():
    try:
        return json.loads(RESULT_FILE.read_text("utf-8"))
    except Exception:
        return {"at": "", "products": [], "checked": 0}


def _save(res):
    C._atomic_write(RESULT_FILE, json.dumps(res, ensure_ascii=False, indent=1))


def _check(woo, p, level):
    from .sources import _fetch
    imgs = [i for i in (p.get("images") or []) if i.get("src")]
    if not imgs:
        return None
    d = TMP / str(p["id"])
    d.mkdir(parents=True, exist_ok=True)
    paths, by_path = [], {}
    for k, im in enumerate(imgs):
        f = d / f"{k:02d}.jpg"
        try:
            _fetch(im["src"], f)
        except Exception as e:
            by_path[str(f)] = (im, f"не скачивается с сайта ({str(e)[:60]})")
            continue
        paths.append(str(f))
        by_path[str(f)] = (im, None)
    bad = photo_qc.check_product(paths, level) if paths else {}
    out = []
    for path, (im, err) in by_path.items():
        reason = err or bad.get(path)
        if reason:
            out.append({"id": im.get("id"), "src": im.get("src"), "reason": reason})
    shutil.rmtree(d, ignore_errors=True)
    STATE["checked_photos"] += len(imgs)
    if not out:
        return None
    if len(out) >= len(imgs):
        # все фото плохие — товар без фото оставлять нельзя: показываем, но убрать не предлагаем
        for x in out:
            x["keep"] = True
    return {"id": p["id"], "name": p.get("name", ""), "sku": p.get("sku", ""), "link": p.get("permalink", ""),
            "thumb": (imgs[0].get("src") or ""), "photos": len(imgs), "bad": out}


def scan(engine, filters=None, level=None, log=print, refs=None, what=""):
    """Проверяет фото товаров сайта — только тех, что выбрали: категория, бренд, поиск, «добавлены после даты»
    (filters — параметры WooCommerce) или список товаров (refs: ссылки, ID, артикулы). Идёт в фоне, только по кнопке."""
    with _lock:
        if STATE["running"]:
            return False
        STATE.update(running=True, stop=False, done=0, total=0, checked_photos=0, msg="Беру список товаров с сайта…", started=time.time())

    def run():
        res = {"at": time.strftime("%Y-%m-%d %H:%M"), "what": what, "products": [], "checked": 0}
        try:
            from .engine import load_plugin
            woo = load_plugin("woocommerce").Woo(engine.cfg)
            params = {"status": "publish", "_fields": "id,name,sku,permalink,images", **(filters or {})}
            if refs:
                ids, miss = [], []
                for r in refs:
                    try:
                        ids.append(str(woo.find_product(r)["id"]))
                    except Exception:
                        miss.append(r)
                if miss:
                    log(f"⚠️ Проверка фото на сайте: не нашёл товары: {', '.join(miss[:5])}{' …' if len(miss) > 5 else ''}")
                if not ids:
                    raise RuntimeError("ни один товар из списка не найден на сайте")
                params["include"] = ",".join(ids)
            prods = woo.wc_all("products", params=params)
            STATE["total"] = len(prods)
            STATE["msg"] = ""
            lvl = level or engine.cfg.get("photo_qc") or "normal"
            if lvl == "off":
                lvl = "normal"
            with ThreadPoolExecutor(4) as ex:
                futs = [ex.submit(_check, woo, p, lvl) for p in prods]
                for f in futs:
                    if STATE["stop"]:
                        break
                    try:
                        r = f.result()
                        if r:
                            res["products"].append(r)
                    except Exception as e:
                        log(f"⚠️ Проверка фото на сайте: {e}")
                    STATE["done"] += 1
                if STATE["stop"]:
                    ex.shutdown(cancel_futures=True)
            res["checked"] = STATE["done"]
            _save(res)
            n = sum(len([b for b in p["bad"] if not b.get("keep")]) for p in res["products"])
            STATE["msg"] = (f"Проверено товаров: {STATE['done']}{' (остановлено)' if STATE['stop'] else ''}. "
                            f"Плохих фото: {n} в {len(res['products'])} товарах.")
            log(f"🧹 Фото на сайте: {STATE['msg']}")
        except Exception as e:
            STATE["msg"] = f"Не получилось: {e}"
            log(f"⚠️ Проверка фото на сайте: {e}")
        finally:
            shutil.rmtree(TMP, ignore_errors=True)
            STATE["running"] = False

    threading.Thread(target=run, daemon=True, name="site_photo_check").start()
    return True


def fix(engine, items, log=print):
    """Убирает выбранные фото из товаров сайта. items: [{id: товар, image_ids: [...]}]."""
    from .engine import load_plugin
    woo = load_plugin("woocommerce").Woo(engine.cfg)
    res = load_result()
    done, removed, errors = 0, 0, []
    for it in items:
        pid, drop = int(it["id"]), {int(x) for x in it.get("image_ids") or [] if x is not None}
        if not drop:
            continue
        try:
            cur = woo.wc(f"products/{pid}", params={"_fields": "id,images"})
            imgs = [i for i in cur.get("images") or []]
            keep = [{"id": i["id"]} for i in imgs if i.get("id") not in drop]
            if not keep:
                errors.append(f"{pid}: все фото плохие — товар без фото оставлять нельзя, исправьте вручную")
                continue
            woo.wc(f"products/{pid}", method="PUT", payload={"images": keep})
            removed += len(imgs) - len(keep)
            done += 1
            for p in res["products"]:
                if p["id"] == pid:
                    p["bad"] = [b for b in p["bad"] if b.get("id") not in drop]
                    p["fixed"] = True
        except Exception as e:
            errors.append(f"{pid}: {str(e)[:120]}")
    res["products"] = [p for p in res["products"] if p["bad"]]
    _save(res)
    log(f"🧹 Фото на сайте: убрано {removed} фото из {done} товаров" + (f", не получилось: {len(errors)}" if errors else ""))
    return {"ok": True, "products": done, "removed": removed, "errors": errors}
