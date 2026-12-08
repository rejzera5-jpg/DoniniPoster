"""Скачивание товаров из каталога 微商相册 (szwego.com).

Расширение на странице альбома поставщика по очереди присылает товары (текст + ссылки на фото).
Здесь фото скачиваются в отдельную папку товара, размер берётся из описания («尺寸35*30»)
и пишется в название папки и в info.txt — программа сама подставит его в объявление.
"""
import json
import re
import shutil
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config as C

SEEN_FILE = C.DATA / "szwego_seen.json"
DOWNLOAD_DIR = "Скачано WeChat"
_lock = threading.Lock()

NUM = r"(\d{1,3}(?:[.,]\d{1,2})?)"
SEP = r"\s*(?:[*xX×✖✕]|\s(?=\d))\s*"
# «尺寸：35*30», «尺寸35*30*12cm», «size 35x30»
SIZE_AFTER_WORD = re.compile(r"(?:尺寸|尺码|规格|大小|size|Size|SIZE)\s*[:：]?\s*" + NUM + SEP + NUM + r"(?:" + SEP + NUM + r")?")
# запасной вариант: «35*30cm» где угодно в тексте
SIZE_ANY = re.compile(NUM + r"\s*[*xX×✖✕]\s*" + NUM + r"(?:\s*[*xX×✖✕]\s*" + NUM + r")?\s*(?:cm|CM|厘米|公分)?")
SIZE_ONE = re.compile(r"(?<![\d.,*xX×✖✕])(\d{1,2}(?:[.,]\d)?)\s*(?:cm|CM|Cm|厘米|公分)")
PRICE_LINE = re.compile(r"^\s*(?:大号|小号|中号)?\s*[pP]\s*\d+")


def _num(s):
    return s.replace(",", ".")


def parse_sizes(text):
    """Все размеры из описания: ['35*30', '25*19']."""
    found = []
    for m in SIZE_AFTER_WORD.finditer(text or ""):
        found.append("*".join(_num(x) for x in m.groups() if x))
    if not found:
        for m in SIZE_ANY.finditer(text or ""):
            nums = [x for x in m.groups() if x]
            # отбрасываем явно не размеры (например, 1*1)
            if all(1 <= float(_num(x)) <= 300 for x in nums) and max(float(_num(x)) for x in nums) >= 5:
                found.append("*".join(_num(x) for x in nums))
    if not found:
        # одна цифра: «25cm», «30cm双盒», «35cm26cm» (два размера), «20厘米»
        for m in SIZE_ONE.finditer(text or ""):
            v = float(_num(m.group(1)))
            if 8 <= v <= 80:
                found.append(_num(m.group(1)).rstrip("0").rstrip(".") if "." in m.group(1) else m.group(1))
    out = []
    for s in found:
        if s not in out:
            out.append(s)
    return out


EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200B-\u200D\u203C\u2049\u2122\u00AE\u00A9\uFFFC]+")
PRICE_PREFIX = re.compile(r"^\s*(?:大号|小号|中号)?\s*[pP]\s*\d+\S*")
SIZE_TAIL = re.compile(r"(?:尺寸|尺码|规格|大小|size|Size|SIZE)\s*[:：]?\s*[\d.,*xX×✖✕ ]+\s*(?:cm|CM|厘米|公分)?")


def product_name(text):
    """Короткое название для папки: модель из описания без цены, размера и смайликов."""
    for line in (text or "").splitlines():
        line = EMOJI.sub(" ", line)
        line = PRICE_PREFIX.sub(" ", line)
        line = re.sub(r"^\s*(?:批|￥|¥)?\s*\d{2,4}\s+", " ", line)  # «💰90 …», «批50 …» — цена в начале
        line = SIZE_TAIL.sub(" ", line)
        line = SIZE_ANY.sub(" ", line)
        line = re.sub(r"高端货|新款|无盒|配盒|折叠盒|飞机盒|双盒包装|[‼！!⚠“”\"'「」【】]", " ", line)
        line = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", line)
        line = re.sub(r"\s+", " ", line).strip(" .,，。:：;；-")
        if len(line) >= 2:
            return line[:40].strip()
    return "товар"


_STOP = {"logo", "size", "cm", "iphone", "pro", "max", "promax", "plus", "mini", "air", "ok", "new", "top", "pm", "p", "vip",
         "the", "and", "of", "zp", "bb", "mm", "x", "lv", "l", "g", "f", "d", "c", "h", "bbr", "bur", "cc", "dio"}


def latin_name(text):
    """Название папки без китайского: «Louis Vuitton Passy», «Fendi FF», а если латиницы нет — просто бренд.
    Бренд — по описанию поставщика (в т.ч. «Lv», «L卡包», «罗意威»)."""
    from .brands import detect_brand, BRANDS
    brand = detect_brand(text)
    aliases = set()
    for canon, al in BRANDS:
        if canon == brand:
            aliases = {a for a in al if a.isascii()} | {w.lower() for w in canon.split()}
    words = []
    for w in re.findall(r"[A-Za-z][A-Za-z0-9&'.+-]*", (text or "")[:300]):
        lw = w.lower().strip(".-'")
        if brand == "Louis Vuitton" and re.match(r"lv[a-z]{2,}", lw):
            w, lw = w[2:], lw[2:]  # «LVPassy» → «Passy»
        if len(lw) < 2 or lw in _STOP or lw in aliases or any(lw == a.replace(" ", "") for a in aliases):
            continue
        if re.fullmatch(r"[a-z]?\d+[a-z]*", lw) or re.search(r"\d", lw):  # цены, коды, размеры (p170, x36x21)
            continue
        if w not in words:
            words.append(w)
        if len(words) >= 4:
            break
    name = " ".join([brand] + words).strip()
    return name or "Товар"


# Цена поставщика в юанях → цена объявления в злотых, по каталогу (id альбома).
# Можно поменять в config.json: "szwego_price_rules": {"<id альбома>": [[от, до, злотых], ...]}
DEFAULT_PRICE_RULES = {
    "_Z8n_efzKnx1cmyVEzNI0OjNbTwDBDDJA": [[180, 250, 799], [250, 290, 899], [290, 320, 999], [320, 380, 1099], [380, 100000, 1199]],
}
CNY_RE = re.compile(r"(?:^|[^A-Za-z])[pP]\s*[:：]?\s*(\d{2,5})(?!\d)|[￥¥💰]\s*(\d{2,5})(?!\d)")


def cny_price(item, text):
    """Цена поставщика в юанях: из данных поста (itemPrice) или из текста («p355», «￥355»)."""
    try:
        v = float(item.get("price") or 0)
        if v > 0:
            return v
    except (TypeError, ValueError):
        pass
    m = CNY_RE.search(text or "")
    return float(m.group(1) or m.group(2)) if m else None


def price_rules(cfg, shop):
    rules = (cfg.get("szwego_price_rules") or {}).get(shop) if isinstance(cfg.get("szwego_price_rules"), dict) else None
    return rules or DEFAULT_PRICE_RULES.get(shop)


def map_price(rules, cny):
    # границы: 250 → первая строка (180–250), 250.5 → вторая (250–290)
    for i, (lo, hi, pl) in enumerate(rules):
        if (cny >= float(lo) if i == 0 else cny > float(lo)) and cny <= float(hi):
            return float(pl)
    return None


# ---------- повторы: поставщик выкладывает тот же товар заново (новый пост, те же фото) ----------
# 1) по имени файла фото на сервере szwego (перепост часто ссылается на те же файлы) — ещё до скачивания;
# 2) по «отпечатку» картинки (dHash, 64 бита): одинаковые фото, даже пересжатые или другого размера.
# Повтор = совпали хотя бы 2 из первых 3 фото с уже скачанным товаром (или все, если фото меньше).
DUPES_FILE = C.DATA / "szwego_dupes.json"
_dlock = threading.Lock()
_DUPES = None
HASH_PHOTOS, HASH_DIST = 3, 5
_seeding = set()


def _dupes():
    global _DUPES
    if _DUPES is None:
        try:
            _DUPES = json.loads(DUPES_FILE.read_text("utf-8"))
        except Exception:
            _DUPES = {}
        _DUPES.setdefault("keys", {})
        _DUPES.setdefault("items", [])
        _DUPES.setdefault("seeded", [])
    return _DUPES


def _save_dupes():
    DUPES_FILE.write_text(json.dumps(_DUPES, ensure_ascii=False), "utf-8")


def img_key(url):
    m = re.search(r"/([^/?#]+)\.(?:jpe?g|png|webp)", url or "", re.I)
    return m.group(1) if m else None


def dhash(path):
    from PIL import Image
    with Image.open(path) as im:
        im.draft("L", (64, 64))
        g = im.convert("L").resize((9, 8), Image.BILINEAR)
        px = list(g.getdata())
    v = 0
    for r in range(8):
        for c in range(8):
            v = (v << 1) | (px[r * 9 + c] > px[r * 9 + c + 1])
    return v


def _hashes(folder):
    out = []
    for p in sorted(Path(folder).glob("*.jpg"))[:HASH_PHOTOS]:
        try:
            out.append(dhash(p))
        except Exception:
            pass
    return out


def find_dupe(hs):
    """Папка уже скачанного товара с такими же фото, или None."""
    if not hs:
        return None
    need = min(2, len(hs))
    with _dlock:
        items = list(_dupes()["items"])
    for name, old in items:
        if len(old) < need:
            continue
        hit = sum(1 for h in hs if any(bin(h ^ o).count("1") <= HASH_DIST for o in old))
        if hit >= need:
            return name
    return None


def remember(name, hs, keys):
    with _dlock:
        d = _dupes()
        if hs:
            d["items"].append([name, hs])
        for k in keys:
            d["keys"][k] = name
        _save_dupes()


def seed_dir(base, log=print):
    """Один раз на папку очереди: «отпечатки» товаров, которые уже лежат в очереди (скачаны раньше)."""
    key = str(base)
    with _dlock:
        if key in _dupes()["seeded"] or key in _seeding:
            return
        _seeding.add(key)

    def run():
        n = 0
        known = {x[0] for x in _dupes()["items"]}
        for f in Path(base).iterdir():
            if not f.is_dir() or f.name.startswith("_") or f.name in known:
                continue
            hs = _hashes(f)
            if hs:
                with _dlock:
                    _dupes()["items"].append([f.name, hs])
                n += 1
        with _dlock:
            _dupes()["seeded"].append(key)
            _save_dupes()
            _seeding.discard(key)
        log(f"🔁 Повторы WeChat: запомнил товары, которые уже есть в «{Path(base).name}» — {n} шт.")
    threading.Thread(target=run, daemon=True).start()


# бренды, которые не нужны в очереди (можно поменять в config.json: "szwego_skip_brands": ["Coach", ...])
DEFAULT_SKIP_BRANDS = ["Coach", "Burberry"]
BRAND_ALIASES = {"coach": ["蔻驰", "寇驰"], "burberry": ["巴宝莉", "博柏利", "巴宝利", "博柏丽"]}


def skip_brand(cfg, *texts):
    """Ненужный бренд в тексте/названии или None."""
    t = " ".join(x or "" for x in texts)
    for b in cfg.get("szwego_skip_brands", DEFAULT_SKIP_BRANDS) or []:
        words = [b] + BRAND_ALIASES.get(b.lower(), [])
        for w in words:
            if re.search(r"[\u4e00-\u9fff]", w):
                if w in t:
                    return b
            elif re.search(r"(?<![A-Za-z])" + re.escape(w) + r"(?![A-Za-z])", t, re.I):
                return b
    return None


# ---------- бижутерия: что это за товар (серьги/кольцо/подвеска/браслет) — по описанию поставщика ----------
JEWELRY_RULES = [  # (шаблон, по-русски для папки, цена в злотых, слова)
    ("jewelry_earrings", "Серьги", 399, r"耳钉|耳环|耳坠|耳夹|耳扣|耳线|耳骨|耳圈|耳饰|earring|ohrring|kolczyk"),
    ("jewelry_rings", "Кольцо", 399, r"戒指|指环|对戒|尾戒|\bring\b|pierścion"),
    ("jewelry_bracelets", "Браслет", 499, r"手链|手镯|手环|手串|手腕|bracelet|bangle|bransolet"),
    ("jewelry_necklaces", "Подвеска", 499, r"项链|锁骨链|毛衣链|颈链|吊坠|挂坠|necklace|pendant|naszyjnik"),
]


def jewelry_kind(cfg, text):
    """(шаблон, слово для папки, цена) или None, если тип не понятен (брошь, заколка…).
    «吊坠耳钉» — серьги с подвеской: серьги проверяются первыми."""
    import unicodedata
    t = unicodedata.normalize("NFKC", text or "")
    prices = cfg.get("jewelry_prices") or {}
    for tpl, ru, price, rx in JEWELRY_RULES:
        if re.search(rx, t, re.I):
            return tpl, ru, float(prices.get(tpl, price))
    return None


# ---------- ручки: перьевая / роллер / шариковая — по описанию поставщика ----------
PEN_RULES = [  # (шаблон, по-русски для папки, слова)
    ("pens_fountain", "Ручка перьевая", r"钢笔|墨水笔|美工笔|fountain|füller|pióro wieczne|stylo plume"),
    ("pens_rollerball", "Ручка-роллер", r"宝珠笔|滚珠笔|签字笔|中性笔|走珠笔|roller"),
    ("pens_ballpoint", "Ручка шариковая", r"圆珠笔|原子笔|油笔|ball\s?point|ballpen|kugelschreiber|długopis"),
]
PEN_ANY = r"笔(?!记)|\bpens?\b|stylo|schreibger"
# в альбоме поставщика вперемешку бывают браслеты, часы и т.п. — это не ручки
NOT_PEN = r"手表|腕表|打火机|火机|袖扣|袖钉|皮带|腰带|钱包|卡包|眼镜|墨镜|领带|围巾|香水|耳钉|耳环|耳坠|耳夹|戒指|手链|手镯|手环|项链|吊坠|胸针|bracelet|bangle|earring|necklace|\bring\b|watch"


def pen_kind(cfg, text):
    """(шаблон, слово для папки, цена или None) или None, если это не ручка.
    В посте несколько видов («钢笔/宝珠笔/圆珠笔») — общий шаблон «Ручки».
    Цена: config.json "pen_prices": {"pens_fountain": 599, ...}, иначе — цена очереди по умолчанию."""
    import unicodedata
    t = unicodedata.normalize("NFKC", text or "")
    if re.search(r"笔包|笔袋", t):  # «LV钱包 钢笔包» — сумка для ручки, не ручка
        return None
    hits = [r for r in PEN_RULES if re.search(r[2], t, re.I)]
    # сумка/кошелёк без слов «圆珠笔/钢笔…» — не ручка (а «放公文包里不怕磨» в описании ручки — ручка)
    if not hits and re.search(r"公文包|斜挎包|手拿包|单肩包|钱包|腰带", t):
        return None
    if not hits and not re.search(PEN_ANY, t, re.I):
        if re.search(NOT_PEN, t, re.I):
            return None
        hits = []  # вид не написан («Cartier满雕花纹系列») — общий шаблон
    kind, ru = (hits[0][0], hits[0][1]) if len(hits) == 1 else ("pens", "Ручка")
    price = (cfg.get("pen_prices") or {}).get(kind)
    # шаблон текста у всех ручек один — «Ручки» (вид ручки остаётся только в названии папки)
    return "pens", ru, (float(price) if price else None)


# ---------- костюмы (комплект: верх + брюки) ----------
SUIT_RX = r"套装|套裝|两件套|二件套|三件套|tracksuit"
# летние комплекты (футболка/рубашка + шорты) — не костюмы
TSHIRT_RX = r"T恤|t恤|短袖|半袖|(?<![a-z])tee(?![a-z])|t-shirt"  # очередь «Футболки» (шаблон tshirts)
SUMMER_RX = r"短袖|短裤|短褲|T恤|t恤|(?<![a-z])tee(?![a-z])|polo|中裤|五分|七分|沙滩|夏季|夏款|夏套|夏日|马甲|背心|半袖"
SKIP_FILE = C.DATA / "szwego_skip.json"  # {"ids": [...]} — посты, которые не качать (проверено по фото)


def skip_ids():
    try:
        return set(json.loads(SKIP_FILE.read_text("utf-8")).get("ids") or [])
    except Exception:
        return set()
_CSZ = r"(?:XXXS|XXS|XS|XXXL|XXL|XL|[2-6]XL|S|M|L)"
CLOTH_RANGE = re.compile(r"(?<![A-Za-z0-9])(" + _CSZ + r")\s*[-~—–至到]\s*(" + _CSZ + r")(?![A-Za-z])")
CLOTH_NUM_RANGE = re.compile(r"(?:尺码|码数|尺寸|码)\s*[:：]?\s*(\d{2,3})\s*[-~—–至到]\s*(\d{2,3})")


def cloth_size(text):
    """Размеры одежды из описания: «M-3XL» → «M–3XL», «尺码：S M L XL» → «S–XL», «46-54» → «46–54»."""
    import unicodedata
    t = unicodedata.normalize("NFKC", text or "").upper()
    m = CLOTH_RANGE.search(t)
    if m:
        return f"{m.group(1)}–{m.group(2)}"
    for line in t.splitlines():
        if re.search(r"尺码|码数|SIZE|码", line):
            found = re.findall(r"(?<![A-Z0-9])" + _CSZ + r"(?![A-Z])", line)
            if len(found) >= 2:
                return f"{found[0]}–{found[-1]}"
    m = CLOTH_NUM_RANGE.search(t)
    if m:
        return f"{m.group(1)}–{m.group(2)}"
    m = re.search(r"码[数子]?\s*[:：]?\s*((?:\d{2,3}\s*/\s*)+\d{2,3})", t)  # «码数：46/48/50/52»
    if m:
        nums = re.findall(r"\d{2,3}", m.group(1))
        return f"{nums[0]}–{nums[-1]}"
    return ""


def _load_seen():
    try:
        return json.loads(SEEN_FILE.read_text("utf-8"))
    except Exception:
        return {}


def _save_seen(seen):
    SEEN_FILE.write_text(json.dumps(seen, ensure_ascii=False, indent=0), "utf-8")


def target_dir(cfg, line, dest, shop=""):
    if dest == "queue":
        return Path(cfg["queue_root"]) / line["folder"]
    return C.ROOT / DOWNLOAD_DIR / line["folder"]


def _fetch(url, path, tries=3):
    """Скачивает фото и проверяет, что файл целый (недокачанное фото потом выглядит размытым/пустым)."""
    import time as _t
    from .photo_qc import truncated
    err = None
    for k in range(tries):
        try:
            import urllib.parse as _up
            req = urllib.request.Request(_up.quote(url, safe=":/?&=%#+,;@!$'()*~[]"), headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129 Safari/537.36",
                "Referer": "https://www.szwego.com/",
            })
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read()
                total = int(r.headers.get("Content-Length") or 0)
            if len(data) < 500:
                raise IOError("пустой файл")
            if total and len(data) < total:
                raise IOError("связь оборвалась — фото скачалось не до конца")
            path.write_bytes(data)
            if truncated(path) and k < tries - 1 and not total:
                raise IOError("фото скачалось не до конца")
            return
        except Exception as e:
            err = e
            _t.sleep(1 + k)
    raise err


def download_item(cfg, line, dest, shop, item, only_new=True, need_size=True, log=print):
    gid = str(item.get("id") or "")
    text = item.get("title") or ""
    imgs = [u for u in (item.get("imgs") or []) if isinstance(u, str) and u.startswith("http")]
    if not gid or not imgs:
        return {"ok": True, "skipped": True, "reason": "нет фото"}
    with _lock:
        seen = _load_seen()
    if only_new and gid in seen and seen[gid] != "фото с надписями":  # пропущенные из-за надписей проверяем заново
        return {"ok": True, "skipped": True, "reason": "уже скачан"}
    is_case = (line.get("template") == "phonecases")
    is_jw = str(line.get("template") or "").startswith("jewelry")
    jw = None
    if is_jw:  # бижутерия: тип и цена — по описанию; непонятный тип в очередь не берём
        import unicodedata
        text = unicodedata.normalize("NFKC", text)  # «𝐃𝐢𝐨*» → «Dio*»
        text = re.sub(r"\bDio\*", "Dior", text)
        jw = jewelry_kind(cfg, text)
        if not jw:
            return {"ok": True, "skipped": True, "reason": "тип бижутерии не понятен"}
    is_pen = str(line.get("template") or "").startswith("pens")
    if is_pen:  # ручки: вид по описанию; браслеты, часы и пр. из того же альбома не берём
        import unicodedata
        text = unicodedata.normalize("NFKC", text)
        text = re.sub(r"mont\s*blanc", "Montblanc", text, flags=re.I)  # «Mont Blanc» → один бренд, без повтора в названии
        jw = pen_kind(cfg, text)
        if not jw:
            return {"ok": True, "skipped": True, "reason": "не ручка"}
        is_jw = True  # дальше — как бижутерия: без размера, повтор только по файлам фото, вид в info.txt
    is_suit = str(line.get("template") or "") == "suits"
    suit_size = ""
    if is_suit:  # костюмы: футболки, шорты, пуховики из того же альбома не берём; размер — буквенный
        import unicodedata
        text = unicodedata.normalize("NFKC", text)
        if not re.search(SUIT_RX, text, re.I):
            return {"ok": True, "skipped": True, "reason": "не костюм"}
        if re.search(SUMMER_RX, text, re.I) or gid in skip_ids():
            return {"ok": True, "skipped": True, "reason": "не костюм (летний комплект)"}
        suit_size = cloth_size(text)
        jw = ("suits", "Костюм", None)
        is_jw = True
    if str(line.get("template") or "") == "tshirts":  # футболки: в альбоме вперемешку свитера, куртки — берём только футболки
        import unicodedata
        text = unicodedata.normalize("NFKC", text)
        if not re.search(TSHIRT_RX, text, re.I) or gid in skip_ids():
            return {"ok": True, "skipped": True, "reason": "не футболка"}
        is_suit = True  # дальше как костюмы: буквенный размер, название папки без «ss»/«S-2XL»
        suit_size = cloth_size(text)
        jw = ("tshirts", "Футболка", None)
        is_jw = True
    bad = None if is_case else skip_brand(cfg, text)
    if bad:
        return {"ok": True, "skipped": True, "reason": "ненужный бренд", "brand": bad}
    models = []
    price_zl = None
    rules = None if (is_case or is_jw) else price_rules(cfg, shop)
    if jw:
        price_zl = jw[2]  # у ручек None, если в config.json нет "pen_prices" — тогда цена очереди
    if rules:  # у этого каталога цена считается по таблице юани → злотые
        cny = cny_price(item, text)
        price_zl = map_price(rules, cny) if cny else None
        if price_zl is None and item.get("price_strict"):
            return {"ok": True, "skipped": True, "reason": "нет цены" if not cny else "цена вне таблицы", "cny": cny}
    if is_case or is_jw:  # чехлы и бижутерия: размер не берём (у костюмов — буквенный, ниже)
        sizes, need_size = [], False
        if suit_size:
            sizes = [suit_size]
    else:
        sizes = parse_sizes(text)
    if need_size and not sizes:
        return {"ok": True, "skipped": True, "reason": "нет размера"}

    dedupe = cfg.get("szwego_dedupe", True) and not is_case and only_new
    photo_dedupe = dedupe and not is_jw  # серебро/золото одной модели похожи на фото — у бижутерии повтор только по файлам  # «скачать ещё раз» кнопкой — без проверки
    keys = [k for k in (img_key(u) for u in imgs) if k]
    if dedupe and keys:
        with _dlock:
            km = _dupes()["keys"]
            hits = [km[k] for k in keys[:HASH_PHOTOS] if k in km]
        if len(hits) >= min(2, len(keys[:HASH_PHOTOS])):
            with _lock:
                seen = _load_seen()
                seen[gid] = "повтор: " + hits[0]
                _save_seen(seen)
            return {"ok": True, "skipped": True, "reason": "повтор", "same": hits[0]}

    base = target_dir(cfg, line, dest, shop)
    base.mkdir(parents=True, exist_ok=True)
    if photo_dedupe:
        seed_dir(base, log)
    name = latin_name(text)
    if jw:
        # бижутерия: сокращения поставщика («CH», «Chane*», «VCA», «HW», «yb», «ss») в название не берём —
        # вместо них полное название бренда, дальше — модель
        from .brands import detect_brand
        full = detect_brand(text)
        rest = [w for w in (name if name != "Товар" else "").split()
                if w.lower().strip("*") not in {"ch", "chane", "nel", "cd", "vca", "hw", "apm", "yb", "ss", "cnc", "dio"}
                and not (full and w.lower() in full.lower().split())]
        if is_suit:  # «ss» (сезон 26ss), размеры «XXXL», «M-XXXL» в название папки не нужны — размер допишется сам
            rest = [w for w in rest if not re.fullmatch(r"(?i)ss|aw|fw|new|[xsml]{1,5}|\d?xl|[xsml]{1,4}-[xsml]{1,5}", w)]
        if is_pen:  # «Pen», «Ballpoint» и т.п. в название папки не нужны — вид уже в начале
            rest = [w for w in rest if not re.fullmatch(r"(?i)pens?|ball\s?point|roller(?:ball)?|fountain|ink", w)]
        name = " ".join([jw[1]] + ([full] if full else []) + rest)
    if is_case:
        from .templates import short_models, compact_models
        name = f"{name} чехол" if name != "Товар" else "Чехол"
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name)
    if sizes:
        name = f"{name} {' '.join(s.replace('*', 'x') for s in sizes)}"
    name = name[:110].strip()
    # качаем во временную папку «_…» (очередь такие не трогает), потом переименовываем
    tmp = base / f"_загрузка {re.sub(r'[^0-9A-Za-z_-]', '', gid)[-16:]}"
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    errors = []

    def one(args):
        i, url = args
        try:
            _fetch(url, tmp / f"{i:02d}.jpg")
        except Exception as e:  # одно фото не скачалось — остальные оставляем (недокачанный файл убираем)
            errors.append(f"{i}: {e}")
            try:
                (tmp / f"{i:02d}.jpg").unlink()
            except OSError:
                pass

    with ThreadPoolExecutor(max_workers=10) as ex:
        list(ex.map(one, enumerate(imgs, 1)))
    got = len(list(tmp.glob("*.jpg")))
    if not got:
        shutil.rmtree(tmp, ignore_errors=True)
        return {"ok": False, "error": "не скачалось ни одного фото" + (f" ({errors[0]})" if errors else "")}
    info = []
    if sizes:
        info.append("размер: " + "\\".join(sizes) + ("" if is_suit else " cm"))
    if price_zl:
        info.append(f"цена: {price_zl:g}")
    if jw:
        info.append(f"шаблон: {jw[0]}")
    if info:
        (tmp / "info.txt").write_text("\n".join(info) + "\n", "utf-8")
    if models:  # в объявлении будет «Model telefonu: iPhone 18 Pro Max» и модель в названии
        (tmp / "info.txt").write_text("размер: " + compact_models(models) + "\n", "utf-8")
    if cfg.get("szwego_drop_cn_photos", True) and not is_case:
        # фото с китайскими надписями («Ysl niki 邮差包金扣 牛皮») удаляем, товар идёт с чистыми фото;
        # если чистых фото меньше MIN_CLEAN — товар не берём
        from .cn_text import drop_photos
        rm, left, sample = drop_photos(tmp, log)
        min_clean = int(cfg.get("szwego_min_clean_photos", 3) or 1)
        if is_pen:  # у ручек в посте обычно 4 фото — хватит 2 чистых
            min_clean = min(min_clean, int(cfg.get("pen_min_clean_photos", 2) or 1))
        if rm and left < min_clean:
            shutil.rmtree(tmp, ignore_errors=True)
            with _lock:
                seen = _load_seen()
                seen[gid] = "все фото с надписями"
                _save_seen(seen)
            log(f"🈲 WeChat: «{name}» — надписи на {rm} фото из {rm + left}, чистых {left} — пропускаю товар")
            return {"ok": True, "skipped": True, "reason": "фото с надписями"}
        if rm:
            log(f"🈲 WeChat: «{name}» — убрал {rm} фото с надписями («{sample[:25]}»), осталось чистых {left}")
            got = left
    hs = _hashes(tmp) if photo_dedupe else []
    same = find_dupe(hs) if photo_dedupe else None
    if same:  # те же фото, что у уже скачанного товара — это перепост
        shutil.rmtree(tmp, ignore_errors=True)
        remember(same, [], keys)
        with _lock:
            seen = _load_seen()
            seen[gid] = "повтор: " + same
            _save_seen(seen)
        log(f"🔁 WeChat: повтор «{same}» — не качаю второй раз")
        return {"ok": True, "skipped": True, "reason": "повтор", "same": same}
    if is_suit and jw[0] in ("suits", "tshirts"):  # костюмы/футболки: таблица размеров на английском в каждом объявлении
        chart = C.ROOT / "assets" / f"size_chart_{jw[0]}_en.jpg"
        if chart.exists():
            shutil.copyfile(chart, tmp / "zz_size_chart.jpg")
    (tmp / "описание.txt").write_text(text, "utf-8")
    from .brands import detect_brand
    if not detect_brand(text):
        # поставщик бренд не написал — смотрит ИИ по фото (без ключа — бесплатно по надписям на фото)
        from .ai_brand import brand_from_photos
        ai = brand_from_photos(cfg, sorted(tmp.glob("*.jpg")), log)
        if ai and skip_brand(cfg, ai):
            shutil.rmtree(tmp, ignore_errors=True)
            log(f"🚫 WeChat: бренд по фото {ai} — не нужен, пропускаю")
            return {"ok": True, "skipped": True, "reason": "ненужный бренд", "brand": ai}
        if ai:
            name = re.sub(r"^(Товар|Чехол)\b", "", name).strip()
            name = f"{ai} {name}".strip()[:110]
            log(f"🤖 Бренд по фото: {ai}")
    (tmp / ".ready").write_text("", "utf-8")

    final, n = base / name, 2
    while final.exists():
        final, n = base / f"{name} ({n})", n + 1
    tmp.rename(final)
    with _lock:
        seen = _load_seen()
        seen[gid] = final.name
        _save_seen(seen)
    if dedupe:
        remember(final.name, hs, keys)
    log(f"⬇ WeChat: «{final.name}» — фото {got}" + (f", цена {price_zl:g} zł" if price_zl else "") + (f", не скачалось {len(errors)}" if errors else ""))
    return {"ok": True, "folder": final.name, "size": compact_models(models) if is_case else "\\".join(sizes),
            "model": is_case, "photos": got, "failed": len(errors)}
