"""Instagram: своя очередь «Instagram», два «сайта» для расширения — «Instagram (пост)» и «Instagram (сторис)».

Публикует расширение в вашем браузере (личный профиль, instagram.com) по записанным шагам — как на досках.
Программа следит за темпом: не больше N постов и N сторис в день, с паузой между ними и только в рабочие часы.
Сторис делаются из товаров, которые уже опубликованы постом: картинка 1080×1920 (фото товара + «Пишите в Директ»
на выбранном языке), без цены."""
import hashlib
import random
from datetime import datetime, date
from pathlib import Path

from . import config as C

POST, STORY = "instagram", "instagram_story"
LANGS = {"PL": "Польский", "RO": "Румынский", "ES": "Испанский", "DE": "Немецкий"}

# подпись поста: {brand} — бренд товара, {size} — размер; код товара добавляется к первой строке сам
DEFAULT_TEXTS = {
    "PL": {"title": "{brand} — nowość w DONINI",
           "body": "Elegancki dodatek, który podkreśli Twój styl ✨\n\nZdjęcia prawdziwego produktu.\nWysyłka do wielu krajów.\n\n📩 Napisz w Direct — odpowiemy na wszystkie pytania!\n\n#donini #torebka #moda #dodatki #stylizacja #luksus #prezent"},
    "RO": {"title": "{brand} — noutate la DONINI",
           "body": "Un accesoriu elegant care îți pune în valoare stilul ✨\n\nFotografii reale ale produsului.\nLivrare în multe țări.\n\n📩 Scrie-ne în Direct — răspundem la toate întrebările!\n\n#donini #geanta #moda #accesorii #stil #lux #cadou"},
    "ES": {"title": "{brand} — novedad en DONINI",
           "body": "Un accesorio elegante que realza tu estilo ✨\n\nFotos reales del producto.\nEnvío a muchos países.\n\n📩 Escríbenos por Direct — ¡respondemos a todas tus preguntas!\n\n#donini #bolso #moda #accesorios #estilo #lujo #regalo"},
    "DE": {"title": "{brand} — neu bei DONINI",
           "body": "Ein elegantes Accessoire, das deinen Stil unterstreicht ✨\n\nEchte Produktfotos.\nVersand in viele Länder.\n\n📩 Schreib uns per Direct — wir beantworten alle Fragen!\n\n#donini #handtasche #mode #accessoires #style #luxus #geschenk"},
}
STORY_TEXT = {"PL": "Napisz w Direct", "RO": "Scrie-ne în Direct", "ES": "Escríbenos por Direct", "DE": "Schreib uns per Direct"}

DEFAULT_CFG = {"lang": "PL", "posts_per_day": 10, "stories_per_day": 10, "hours": [9, 22], "story_text": ""}

SITES = {
    POST: {"id": POST, "name": "Instagram (пост)", "lang": "PL", "start_url": "https://www.instagram.com/", "type": "ext",
           "enabled": True, "daily_limit": 10, "max_photos": 10, "title_brand": False, "insta": True, "min_interval_min": 0,
           "jitter_pct": 25, "scenarios": {}},
    STORY: {"id": STORY, "name": "Instagram (сторис)", "lang": "PL", "start_url": "https://www.instagram.com/", "type": "ext",
            "enabled": True, "daily_limit": 10, "max_photos": 1, "title_brand": False, "insta": True, "story": True, "mobile": True,
            "min_interval_min": 0, "jitter_pct": 25, "scenarios": {}},
}


def icfg(cfg):
    return {**DEFAULT_CFG, **(cfg.get("insta") or {})}


def ensure(cfg):
    """Один раз: очередь «Instagram», шаблон текста «Instagram», два сайта. Возвращает True, если что-то добавили."""
    changed = False
    if not any(l.get("id") == "insta" for l in cfg["lines"]):
        cfg["lines"].append({"id": "insta", "name": "Instagram", "folder": "Instagram", "template": "insta",
                             "default_size": "", "default_price": 0, "sites": [POST, STORY], "counter": 0,
                             "run": "stop", "group": "insta", "no_price": True})
        changed = True
    if not any(t.get("id") == "insta" for t in cfg.get("custom_templates") or []):
        cfg.setdefault("custom_templates", []).append({"id": "insta", "label": "Instagram", "langs": {k: dict(v) for k, v in DEFAULT_TEXTS.items()}})
        changed = True
    if "insta" not in cfg:
        cfg["insta"] = dict(DEFAULT_CFG)
        changed = True
    for sid, s in SITES.items():
        if not C.get_site(sid):
            C.save_site({**C.SITE_DEFAULTS, **s, "lang": icfg(cfg)["lang"]})
    return changed


def _times_today(state, sid):
    today = str(date.today())
    out = []
    for p in state["products"].values():
        st = (p.get("sites") or {}).get(sid) or {}
        if st.get("status") == "done" and str(st.get("at") or "").startswith(today):
            out.append(str(st["at"]))
    return sorted(out)


def gate(cfg, state, sid):
    """Можно ли сейчас выставлять на этот «сайт» Instagram: (да/нет, причина)."""
    ic = icfg(cfg)
    per_day = int(ic["posts_per_day"] if sid == POST else ic["stories_per_day"]) or 0
    a, b = (ic.get("hours") or [9, 22])[:2]
    now = datetime.now()
    if not (int(a) <= now.hour < int(b)):
        return False, f"вне часов публикации ({a}:00–{b}:00)"
    done = _times_today(state, sid)
    if per_day <= 0 or len(done) >= per_day:
        return False, f"на сегодня всё: {len(done)} из {per_day}"
    if done:
        # равномерно по дню: оставшееся время делим на оставшиеся публикации, ±25% (стабильно для одного «последнего»)
        last = datetime.fromisoformat(done[-1])
        from datetime import timedelta
        end = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=int(b))
        left = max(1, per_day - len(done))
        gap = max(15 * 60, (end - last).total_seconds() / (left + 0.5))
        rnd = random.Random(hashlib.md5((sid + done[-1]).encode()).hexdigest())
        gap *= 1 + rnd.uniform(-0.25, 0.25)
        wait = (last.timestamp() + gap) - now.timestamp()
        if wait > 0:
            return False, f"следующий через {int(wait // 60)} мин"
    return True, ""


def status(cfg, state):
    ic = icfg(cfg)
    res = {}
    for sid, key in ((POST, "posts_per_day"), (STORY, "stories_per_day")):
        ok, why = gate(cfg, state, sid)
        res[sid] = {"today": len(_times_today(state, sid)), "per_day": int(ic[key]), "ready": ok, "why": why}
    return res


def story_image(p, photo, lang, text=""):
    """Картинка для сторис 1080×1920: размытый фон из фото, фото товара по центру, внизу «Пишите в Директ»."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    out = C.PREPARED_DIR / p["id"] / f"story_{lang}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    W, H = 1080, 1920
    with Image.open(photo) as im:
        im = im.convert("RGB")
        bg = im.copy()
        s = max(W / bg.width, H / bg.height)
        bg = bg.resize((int(bg.width * s) + 1, int(bg.height * s) + 1))
        bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
        bg = bg.filter(ImageFilter.GaussianBlur(40))
        bg = Image.blend(bg, Image.new("RGB", (W, H), (18, 16, 20)), 0.35)
        fg = im.copy()
        fg.thumbnail((W - 80, int(H * 0.68)))
        top, bottom = 210, H - 420  # между «DONINI» и надписью — по центру
        bg.paste(fg, ((W - fg.width) // 2, top + max(0, (bottom - top - fg.height) // 2)))
    d = ImageDraw.Draw(bg)

    def font(size, bold=True):
        for f in (["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]):
            try:
                return ImageFont.truetype(str(Path("C:/Windows/Fonts") / f), size)
            except OSError:
                continue
        return ImageFont.load_default()
    msg = (text or STORY_TEXT.get(lang) or STORY_TEXT["PL"]).strip()
    f1 = font(76)
    tw = d.textlength(msg, font=f1)
    y = H - 360
    d.rounded_rectangle([(W - tw) / 2 - 50, y - 30, (W + tw) / 2 + 50, y + 110], radius=60, fill=(255, 255, 255))
    d.text(((W - tw) / 2, y), msg, font=f1, fill=(20, 16, 22))
    brand = (p.get("brand") or "").strip()
    if not brand:
        try:
            from .brands import brand_of_product
            brand = brand_of_product(p)
        except Exception:
            brand = ""
    sub = " · ".join(x for x in (brand, f"#{p.get('code')}") if x)
    f2 = font(46, bold=False)
    sw = d.textlength(sub, font=f2)
    d.text(((W - sw) / 2, y + 150), sub, font=f2, fill=(255, 255, 255))
    f3 = font(54)
    d.text(((W - d.textlength("DONINI", font=f3)) / 2, 110), "DONINI", font=f3, fill=(255, 255, 255))
    bg.save(out, "JPEG", quality=92)
    return str(out)
