"""Замыливание бренда на фото: находит надписи с названием бренда (коробки, пакеты, бирки, пыльники)
и размывает только эти места — сам товар остаётся чётким.

Работает на этом компьютере, без интернета и без оплаты (то же распознавание надписей, что и для китайского текста).
Оригиналы сохраняются в data/blur_originals/<товар>/ — любое фото можно вернуть.
Пока товар ждёт замыливания, на доски и сайт он не выставляется.
"""
import difflib
import re
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

from . import config as C

BACKUP = C.DATA / "blur_originals"
OCR_SIDE = 1600
MIN_SCORE = 0.55
BEAT = ""
_TL = threading.local()
PARALLEL = 3  # сколько товаров замыливается одновременно

# слова, по которым узнаём бренд в надписи (без пробелов, строчными)
_EXTRA = ["ralphlauren", "polo ralph lauren", "tommy hilfiger", "hilfiger", "zegna", "ermenegildo", "emporio armani",
          "giorgio armani", "stone island", "lacoste", "moncler", "canada goose", "the north face", "northface",
          "louis vuitton", "vuitton", "christian dior", "hermes", "hermès", "balenciaga", "bottega veneta", "bottega",
          "saint laurent", "yves saint laurent", "givenchy", "valentino", "garavani", "burberry", "versace", "fendi",
          "chanel", "gucci", "prada", "celine", "loewe", "goyard", "montblanc", "mont blanc", "longchamp", "coach",
          "michael kors", "miu miu", "miumiu", "alexander mcqueen", "mcqueen", "philipp plein", "dolce gabbana",
          "dolce&gabbana", "off-white", "supreme", "tory burch", "calvin klein", "hugo boss", "bvlgari", "bulgari",
          "cartier", "van cleef", "arpels", "tiffany", "chaumet", "chopard", "boucheron", "messika", "piaget",
          "qeelin", "chrome hearts", "swarovski", "vivienne westwood", "tumi", "rimowa", "golden goose", "dsquared",
          "kenzo", "jacquemus", "the row", "maxmara", "max mara", "brunello cucinelli", "loro piana", "malletier",
          "maison margiela", "margiela", "salvatore ferragamo", "ferragamo", "jimmy choo", "christian louboutin",
          "louboutin", "balmain", "moschino", "marc jacobs", "furla", "mulberry", "delvaux", "alaia", "chloe"]
# короткие — только если надпись целиком равна им
_SHORT = {"lv", "ysl", "d&g", "dg", "cd", "dior", "boss", "ea7", "tnf", "bv", "mk", "ck", "fendi", "tumi", "polo",
          "coach", "rl", "gg", "cc"}
# слова, которые сами по себе не бренд (чтобы не мылить «PARIS», «MADE IN ITALY»…)
_STOP = {"paris", "italy", "milano", "london", "made", "france", "canada", "north", "face", "the", "goose", "west",
         "blanc", "mont", "saint", "laurent", "christian", "veneta", "miu", "van", "golden", "stone", "island",
         "michael", "kors", "calvin", "klein", "hugo", "tory", "burch", "loro", "piana", "max", "mara", "row",
         "clash", "liens", "josephine", "diamonds", "happyhearts", "happyheart", "happydiamonds", "beemylove"}


_LAT = str.maketrans("АВСЕНКМОРТХУаеорсухкмтвнЦцЧч0", "ABCEHKMOPTXYaeopcyxkmTBHUuYy0")


def _norm(s):
    s = (s or "").translate(_LAT)
    return re.sub(r"[^a-z0-9&]", "", s.lower().replace("è", "e").replace("é", "e").replace("4", "a").replace("1", "l"))


def matches_brand(text, brand):
    """Надпись похожа на бренд этого товара (даже если распознана с ошибками: «CH4NEL», «*HANEL», «СНАНЕЦ»)."""
    if not brand:
        return False
    t = _norm(text)
    if len(t) < 4:
        return False
    for w in [_norm(brand)] + [_norm(x) for x in re.split(r"[\s\-&]+", brand) if len(_norm(x)) >= 4]:
        if not w or w in _STOP:
            continue
        if w in t:
            return True
        # кусок бренда из 4+ букв (надпись частично закрыта или обрезана)
        if len(t) >= 4 and len(t) <= len(w) + 2 and (t in w or w[:len(t)] == t or w[-len(t):] == t):
            return True
        for i in range(0, max(1, len(t) - len(w) + 1)):
            if difflib.SequenceMatcher(None, t[i:i + len(w)], w).ratio() >= 0.66:
                return True
    return False


def _keys():
    from .brands import BRANDS
    keys = set()
    for canon, aliases in BRANDS:
        for a in [canon] + list(aliases):
            if any("一" <= ch <= "鿿" for ch in a):
                continue
            n = _norm(a)
            if len(n) >= 5 and n not in _STOP:
                keys.add(n)
    for a in _EXTRA:
        n = _norm(a)
        if len(n) >= 5:
            keys.add(n)
    # отдельные слова длинных брендов (VUITTON, MONCLER, BALENCIAGA…)
    for a in list(_EXTRA):
        for w in re.split(r"[\s\-&]+", a.lower()):
            n = _norm(w)
            if len(n) >= 5 and n not in _STOP:
                keys.add(n)
    return keys


KEYS = _keys()
WORDS = sorted(k for k in KEYS if len(k) <= 12)
LONG_KEYS = sorted(k for k in KEYS if len(k) >= 6)

# обычные слова, которые сами по себе не повод мылить (даже если это кусок бренда)
_COMMON = {"the", "and", "for", "made", "size", "with", "new", "top", "real", "line", "one", "all", "art", "cal",
           "lab", "ion", "ent", "per", "pro", "car", "con", "com", "www", "http", "https", "cm", "mm", "kg"}


# монограммы брендов (как их читает распознавание)
_MONO = {"gucci": ["gg"], "chanel": ["cc"], "louisvuitton": ["lv"], "dior": ["cd"], "christiandior": ["cd"],
         "saintlaurent": ["ysl"], "yvessaintlaurent": ["ysl"], "dolcegabbana": ["dg", "d&g"], "fendi": ["ff"],
         "bottegaveneta": ["bv"], "michaelkors": ["mk"], "calvinklein": ["ck"], "ralphlauren": ["rl"],
         "polo": ["rl"], "tommyhilfiger": ["th"], "thenorthface": ["tnf"], "emporioarmani": ["ea", "ea7"],
         "armani": ["ea", "ga"], "givenchy": ["4g"], "hugoboss": ["boss"], "celine": ["cl"]}


def _brand_parts(brand):
    """Бренд товара → (слова целиком, инициалы). «Louis Vuitton» → ({louisvuitton, louis, vuitton}, {lv})."""
    words = [_norm(x) for x in re.split(r"[\s\-&]+", brand or "") if _norm(x)]
    full = _norm(brand)
    parts = {full} | {w for w in words if len(w) >= 3}
    ini = set()
    if len(words) >= 2:
        ini.add("".join(w[0] for w in words))
    ini |= {_norm(x) for x in _MONO.get(full, ())}
    try:
        from .brands import BRANDS
        for canon, aliases in BRANDS:
            if _norm(canon) == full:
                for a in aliases:
                    n = _norm(a)
                    if n and not any("一" <= ch <= "鿿" for ch in a):
                        (ini if len(n) <= 3 else parts).add(n)
    except Exception:
        pass
    return {p for p in parts if p}, ini


def _fuzzy_in(tok, word, cut):
    """Токен похож на какой-нибудь кусок слова той же длины (опечатки распознавания: «VUlTT», «CHAN3L»)."""
    L = len(tok)
    if L > len(word) + 1:
        return difflib.SequenceMatcher(None, tok, word).ratio() >= cut
    for i in range(0, len(word) - L + 1):
        if difflib.SequenceMatcher(None, tok, word[i:i + L]).ratio() >= cut:
            return True
    return False


def brand_hit(text, brand=""):
    """Надпись надо замазать: в ней бренд — целиком, с ошибками распознавания или хотя бы кусок из пары букв."""
    if _norm(text) in _SHORT and brand:
        return _norm(text) in _brand_parts(brand)[1] or _norm(text) in _norm(brand)
    if is_brand_text(text) or matches_brand(text, brand):
        return True
    raw = (text or "").translate(_LAT).lower()
    toks = [_norm(t) for t in re.split(r"[^a-z0-9&èé]+", raw)]
    toks = [t for t in toks if t]
    if not toks:
        return False
    whole = "".join(toks)
    if brand:
        parts, ini = _brand_parts(brand)
        # монограммы и сокращения ЭТОГО бренда (LV, GG, YSL…) — где угодно в надписи;
        # чужие («CC» на плетении Bottega) не считаем — это узор, а не надпись
        if any(t in ini for t in toks) or whole in ini:
            return True
    elif any(t in _SHORT for t in toks):
        return True
    if brand:
        for t in toks + ([whole] if len(toks) > 1 else []):
            if t in _COMMON:
                continue
            for w in parts:
                # кусок бренда: «CHA», «NEL», «VUIT», «UCCI»; пара букв — только если это вся надпись («CH», «EL»)
                if (len(t) >= 3 or len(whole) <= 3) and len(t) >= 2 and t in w:
                    return True
                if len(t) >= 4 and _fuzzy_in(t, w, 0.72):
                    return True
    # бренд не указан или другой: начало/конец любого известного бренда из 5+ букв («VUITT», «ENCIAGA»)
    for t in toks:
        if len(t) < 5 or t in _STOP or t in _COMMON:
            continue
        for k in LONG_KEYS:
            if k.startswith(t) or k.endswith(t) or (len(t) >= 6 and t in k):
                return True
        if difflib.get_close_matches(t, WORDS, n=1, cutoff=0.75):
            return True
    return False


def is_brand_text(text):
    n = _norm(text)
    if not n:
        return ""
    if n in _SHORT:
        return text
    for k in KEYS:
        if k in n:
            return text
    # опечатки распознавания: «MONCLEP», «VUlTTON»
    for tok in re.split(r"[^a-z0-9&]+", (text or "").lower()):
        if len(tok) >= 5:
            m = difflib.get_close_matches(tok, WORDS, n=1, cutoff=0.8)
            if m:
                return text
    return ""


_PS = r"""
param([string]$In)
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$g = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $typ) { $x = $g.MakeGenericMethod($typ).Invoke($null, @($op)); $x.Wait(-1) | Out-Null; $x.Result }
$eng = $null
try { $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('en-US')) } catch {}
if ($eng -eq $null) { $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
$out = @()
foreach ($path in (Get-Content -LiteralPath $In -Encoding UTF8)) {
  if (-not $path) { continue }
  try {
    $f = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
    $s = Await ($f.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $d = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $b = Await ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $r = Await ($eng.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult])
    foreach ($ln in $r.Lines) {
      $x0 = 1e9; $y0 = 1e9; $x1 = 0; $y1 = 0
      foreach ($w in $ln.Words) { $q = $w.BoundingRect; $x0 = [Math]::Min($x0, $q.X); $y0 = [Math]::Min($y0, $q.Y); $x1 = [Math]::Max($x1, $q.X + $q.Width); $y1 = [Math]::Max($y1, $q.Y + $q.Height) }
      $out += [pscustomobject]@{ f = [string]$path; t = [string]$ln.Text; x0 = $x0; y0 = $y0; x1 = $x1; y1 = $y1 }
    }
    $s.Dispose()
  } catch { $out += [pscustomobject]@{ f = [string]$path; err = [string]$_.Exception.Message } }
}
ConvertTo-Json -InputObject @($out) -Compress -Depth 3
"""


FAST = True  # быстрый режим: целое фото + повороты на 90° (без увеличенных четвертей) — в ~2,5 раза быстрее


def _variants(img, fast=None, one_rot=False, recheck=False):
    """Целое фото + 4 увеличенные четверти + повороты на 90° (Windows читает только крупный горизонтальный текст).
    fast — без четвертей: целое фото и поворот (бока коробок).
    one_rot — один поворот на 90°: RapidOCR сам переворачивает текст «вверх ногами», второй поворот не нужен.
    recheck — перепроверка замазанного: только целое фото поменьше."""
    fast = FAST if fast is None else fast
    W, H = img.size
    out = []
    if recheck:
        k = min(1.0, 1280 / max(W, H))
        return [(img if k == 1.0 else img.resize((round(W * k), round(H * k))), lambda u, v, k=k: (u / k, v / k))]
    k1 = min(1.0, (1600 if fast else 2000) / max(W, H))
    out.append((img if k1 == 1.0 else img.resize((round(W * k1), round(H * k1))), lambda u, v, k=k1: (u / k, v / k)))
    if fast:
        # поворот — на фото поменьше: текст на боку коробки обычно крупный
        kr = min(1.0, 1280 / max(W, H))
        small = img if kr == 1.0 else img.resize((round(W * kr), round(H * kr)))
        sw, sh = small.size
        out.append((small.rotate(90, expand=True), lambda u, v, k=kr, sw=sw: ((sw - v) / k, u / k)))
        if not one_rot:
            out.append((small.rotate(-90, expand=True), lambda u, v, k=kr, sh=sh: (v / k, (sh - u) / k)))
        return out
    tw, th = int(W * 0.6), int(H * 0.6)
    for ox in (0, W - tw):
        for oy in (0, H - th):
            kt = min(2.5, 1800 / max(tw, th))
            crop = img.crop((ox, oy, ox + tw, oy + th)).resize((round(tw * kt), round(th * kt)))
            out.append((crop, lambda u, v, k=kt, ox=ox, oy=oy: (ox + u / k, oy + v / k)))
    small = out[0][0]
    kr, sw, sh = k1, small.size[0], small.size[1]
    out.append((small.rotate(90, expand=True), lambda u, v, k=kr, sw=sw: ((sw - v) / k, u / k)))
    out.append((small.rotate(-90, expand=True), lambda u, v, k=kr, sh=sh: (v / k, (sh - u) / k)))
    return out


def _win_ocr_many(imgs):
    """Встроенное распознавание текста Windows для нескольких фото за один запуск. → [[(x0,y0,x1,y1,текст)], …]."""
    import json
    import subprocess
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    tmpd = Path(tempfile.mkdtemp(prefix="dn_ocr_"))
    try:
        ps = C.DATA / "blur_ocr.ps1"
        if not ps.exists() or ps.read_text("utf-8-sig") != _PS:
            ps.write_text(_PS, "utf-8-sig")
        jobs = []  # (файл, номер фото, функция пересчёта)
        for n, img in enumerate(imgs):
            for i, (v, m) in enumerate(_variants(img)):
                jobs.append((tmpd / f"p{n}_v{i}.jpg", n, m, v))
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(lambda j: j[3].save(j[0], "JPEG", quality=92), jobs))
        lst = tmpd / "list.txt"
        lst.write_text("\n".join(str(j[0]) for j in jobs), "utf-8")
        kw = {"creationflags": 0x08000000} if hasattr(subprocess, "CREATE_NO_WINDOW") else {}
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps), "-In", str(lst)],
                           capture_output=True, timeout=600, **kw)
        txt = (r.stdout or b"").decode("utf-8", errors="ignore").strip().lstrip("\ufeff")
        if not txt:
            raise RuntimeError("распознавание Windows не ответило: " + (r.stderr or b"").decode("utf-8", "ignore")[:200])
        kk = {str(j[0]): (j[1], j[2]) for j in jobs}
        data = json.loads(txt) or []
        if isinstance(data, dict):
            data = [data]
        res = [[] for _ in imgs]
        for o in data:
            if not o or o.get("err") or not o.get("t"):
                continue
            hit = kk.get(str(o["f"]))
            if not hit:
                continue
            n, m = hit
            W, H = imgs[n].size
            pts = [m(o["x0"], o["y0"]), m(o["x1"], o["y0"]), m(o["x0"], o["y1"]), m(o["x1"], o["y1"])]
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            res[n].append((max(0, min(xs)), max(0, min(ys)), min(W, max(xs)), min(H, max(ys)), o["t"]))
        return res
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


def _win_ocr(img):
    return _win_ocr_many([img])[0]


def _merge(boxes):
    """Одна и та же надпись из разных вариантов распознавания — одна рамка, охватывающая обе (чтобы ничего не торчало)."""
    out = []
    for b in sorted(boxes, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1])):
        for n, o in enumerate(out):
            ix = max(0, min(b[2], o[2]) - max(b[0], o[0]))
            iy = max(0, min(b[3], o[3]) - max(b[1], o[1]))
            if ix * iy > 0.3 * max(1, min((b[2] - b[0]) * (b[3] - b[1]), (o[2] - o[0]) * (o[3] - o[1]))):
                t = o[4] if b[4] in o[4] else (o[4] + " " + b[4]).strip()
                out[n] = (min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3]), t)
                break
        else:
            out.append(tuple(b[:5]))
    return out


def _rapid_engine():
    """У каждого потока свой распознаватель (несколько товаров идут одновременно). None — общий из cn_text."""
    if not hasattr(_TL, "eng"):
        try:
            from rapidocr_onnxruntime import RapidOCR
            _TL.eng = RapidOCR()
        except Exception:
            _TL.eng = None
    return _TL.eng


def _rapid_many(imgs, log=print, recheck=False):
    """RapidOCR по всем вариантам фото (целое, увеличенные четверти, повороты) → [[(x0,y0,x1,y1,текст,уверенность)], …]."""
    from . import cn_text
    import numpy as np
    own = _rapid_engine()
    res_all = []
    for img in imgs:
        W, H = img.size
        lines = []
        for v, m in _variants(img, one_rot=True, recheck=recheck):
            arr = np.asarray(v)[:, :, ::-1].copy()
            if own is not None:
                # ниже пороги — бледные, мелкие и вычурные надписи логотипов тоже доходят до проверки
                res, _ = own(arr, text_score=0.3, box_thresh=0.4, unclip_ratio=1.8)
            else:
                with cn_text._lock:
                    res, _ = cn_text.engine(log)(arr)
            for box, text, score in res or []:
                try:
                    sc = float(score)
                except (TypeError, ValueError):
                    sc = 1.0
                pts = [m(pt[0], pt[1]) for pt in box]
                xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                lines.append((max(0, min(xs)), max(0, min(ys)), min(W, max(xs)), min(H, max(ys)), str(text).strip(), sc))
        res_all.append(lines)
    return res_all


def _ocr_many(imgs, log=print, recheck=False):
    """Все надписи на фото: своё распознавание, а если оно не запустилось — встроенное в Windows."""
    from . import cn_text
    if not imgs:
        return []
    if cn_text.engine(log) is None:
        return [[b + (1.0,) for b in ls] for ls in _win_ocr_many(imgs)]
    return _rapid_many(imgs, log, recheck=recheck)


PROTECT_BAG = True  # сам товар (сумку) не мылим — только то, что вокруг: коробки, карточки, ленты, пыльники


def bag_mask(im):
    """Где на фото сам товар: маска «L» размера фото (255 — товар) или None, если найти не удалось.
    GrabCut от OpenCV: товар — то, что связано с центром кадра и отличается по цвету от краёв фото."""
    try:
        import cv2
        import numpy as np
        from PIL import Image
        W, H = im.size
        k = 260 / max(W, H)
        w, h = max(8, round(W * k)), max(8, round(H * k))
        sm = np.asarray(im.resize((w, h)))[:, :, ::-1].copy()
        m = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
        b = max(2, int(min(w, h) * 0.03))
        m[:b, :] = m[-b:, :] = cv2.GC_BGD
        m[:, :b] = m[:, -b:] = cv2.GC_BGD
        cx, cy, rx, ry = w // 2, h // 2, int(w * 0.2), int(h * 0.2)
        m[cy - ry:cy + ry, cx - rx:cx + rx] = cv2.GC_PR_FGD
        bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(sm, m, None, bg, fg, 3, cv2.GC_INIT_WITH_MASK)
        f = np.where((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        f = cv2.morphologyEx(f, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        # только куски, задевающие центр кадра (сумка), остальное — фон/коробки
        n, lab, stats, _ = cv2.connectedComponentsWithStats(f)
        keep = np.zeros_like(f)
        cen = lab[cy - ry // 2:cy + ry // 2, cx - rx // 2:cx + rx // 2]
        for i in set(np.unique(cen)) - {0}:
            if stats[i, cv2.CC_STAT_AREA] > 0.02 * w * h:
                keep[lab == i] = 255
        # дыры внутри сумки (ручки, блики) — тоже сумка
        cnts, _ = cv2.findContours(keep, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(keep, cnts, -1, 255, -1)
        share = keep.mean() / 255
        if share < 0.04 or share > 0.8:
            return None
        return Image.fromarray(keep).resize((W, H))
    except Exception:
        return None


def _inside(box, mask):
    """Какая доля рамки надписи лежит на товаре (0…1)."""
    if mask is None:
        return 0.0
    import numpy as np
    a, b, c, d = (int(v) for v in box[:4])
    if c - a < 1 or d - b < 1:
        return 0.0
    return float(np.asarray(mask.crop((a, b, c, d))).mean()) / 255


def _near(a, z):
    """Надпись a стоит вплотную к надписи z (продолжение той же строки или соседняя строка того же логотипа)."""
    sa, sz = min(a[2] - a[0], a[3] - a[1]), min(z[2] - z[0], z[3] - z[1])
    if sa <= 0 or sz <= 0 or not (0.5 <= sa / sz <= 2.0):
        return False

    def ov(p0, p1, q0, q1):  # доля перекрытия отрезков от меньшего
        return max(0, min(p1, q1) - max(p0, q0)) / max(1e-6, min(p1 - p0, q1 - q0))

    def gap(p0, p1, q0, q1):
        return max(0, max(p0, q0) - min(p1, q1))
    s = max(sa, sz)
    horiz = (z[2] - z[0]) >= (z[3] - z[1])
    if horiz:
        same_line = ov(a[1], a[3], z[1], z[3]) >= 0.5 and gap(a[0], a[2], z[0], z[2]) <= 1.0 * s
        stacked = ov(a[0], a[2], z[0], z[2]) >= 0.3 and gap(a[1], a[3], z[1], z[3]) <= 0.8 * s
    else:  # вертикальная надпись (бок коробки)
        same_line = ov(a[0], a[2], z[0], z[2]) >= 0.5 and gap(a[1], a[3], z[1], z[3]) <= 1.0 * s
        stacked = ov(a[1], a[3], z[1], z[3]) >= 0.3 and gap(a[0], a[2], z[0], z[2]) <= 0.8 * s
    return same_line or stacked


def _brand_boxes(lines, brand, size, near=(), protect=None):
    """То же, что _find_brand_boxes, но без надписей на самом товаре (protect — маска товара).
    Маска бывает неточной (чёрная коробка за чёрной сумкой сливается с ней), поэтому на «товаре» пропускаем
    только обрывки и монограммы, а явное название бренда (как на коробке/карточке) мылим всё равно."""
    out = _find_brand_boxes(lines, brand, size, near)
    if protect is not None:
        out = [b for b in out if _inside(b, protect) < 0.5 or _clear_brand(b[4], brand)]
    return out


def _clear_brand(text, brand):
    """Явное название бренда (5+ букв, распознано почти без ошибок) — такое печатают на коробках, карточках, лентах."""
    for part in re.split(r"\s+", text or ""):
        if len(_norm(part)) >= 5 and (is_brand_text(part) or matches_brand(part, brand)):
            return True
    return False


def _find_brand_boxes(lines, brand, size, near=()):
    """Из всех надписей — те, где есть бренд (или его кусок), плюс обрывки букв вплотную к ним.
    near — уже замазанные места: любые буквы рядом с ними тоже мажем (хвосты надписи, вылезшие из-под размытия)."""
    W, H = size
    b = _norm(brand)
    out, rest = [], []
    for ln in lines:
        x0, y0, x1, y1, text, sc = ln
        t = _norm(text)
        if not t:
            continue
        hit = sc >= 0.3 and brand_hit(text, brand)
        # совсем короткий кусок (2–3 буквы) — только если распознан уверенно, иначе это шум узора
        if hit and len(t) <= 3 and sc < 0.5 and t not in _SHORT:
            hit = False
        if not hit and b and len(t) >= 2:
            # кусок бренда у края кадра (коробка обрезана: «NEL», «CH») — тоже бренд
            edge = x0 < W * 0.05 or x1 > W * 0.95 or y0 < H * 0.05 or y1 > H * 0.95
            hit = edge and sc >= 0.5 and (b.startswith(t) or b.endswith(t))
        if hit:
            out.append((x0, y0, x1, y1, text))
        elif sc >= 0.5 and re.search(r"[A-Za-z]", text or "") and len(t) <= 8:
            rest.append((x0, y0, x1, y1, text))
    # монограмма по всей сумке (LV, GG, FF, CC много раз одинаково) — это узор самого товара, не мылим
    from collections import Counter
    spots = {(_norm(o[4]), round((o[0] + o[2]) / 80), round((o[1] + o[3]) / 80)) for o in out if len(_norm(o[4])) <= 4}
    cnt = Counter(s[0] for s in spots)  # одно место из разных проходов распознавания считаем один раз
    out = [o for o in out if cnt.get(_norm(o[4]), 0) < 4]
    # обрывки рядом с брендом в той же строке или соседней строке логотипа: «E», «SA», «NI» у края коробки
    # (только прямые соседи настоящей надписи — без цепочек, чтобы узор сумки не «заразился»)
    anchors = list(out) + [tuple(z[:4]) + ("",) for z in near]
    out += [r for r in rest if any(_near(r, z) for z in anchors)]
    return _merge(out)


def find_boxes(path, log=print, brand=""):
    """Прямоугольники надписей с брендом на фото: [(x0, y0, x1, y1, текст)] в пикселях исходного фото."""
    im = _open_rgb(path)
    lines = _ocr_many([im], log)[0]
    return _brand_boxes(lines, brand, im.size), im


def all_lines(path, log=print):
    """Для проверки: все распознанные надписи [(x0,y0,x1,y1,текст,уверенность)]."""
    im = _open_rgb(path)
    return _ocr_many([im], log)[0]


def blur_image(im, boxes, strong=False, protect=None):
    """protect — маска товара: эти пиксели размытие не трогает, даже если рамка надписи заходит на сумку."""
    from PIL import ImageChops, ImageFilter
    W, H = im.size
    for x0, y0, x1, y1, _ in boxes:
        h = max(1.0, y1 - y0)
        w = max(1.0, x1 - x0)
        s = min(w, h)  # толщина надписи (для вертикальной — ширина)
        k = 1.6 if strong else 1.0
        # запас вокруг надписи: буквы распознаются по центру, а края букв и соседние буквы торчат за рамкой
        px = max(10, (w * 0.12 + s * 0.6) * k)
        py = max(10, (h * 0.12 + s * 0.6) * k)
        a, b, c, d = int(max(0, x0 - px)), int(max(0, y0 - py)), int(min(W, x1 + px)), int(min(H, y1 + py))
        if c - a < 4 or d - b < 4:
            continue
        reg = im.crop((a, b, c, d))
        # сначала «пиксели», потом размытие — надпись не прочитать, края мягкие
        f = max(5, int(min(c - a, d - b) / (4 if strong else 5)))
        reg = reg.resize((max(1, (c - a) // f), max(1, (d - b) // f)), 2).resize((c - a, d - b), 2)
        reg = reg.filter(ImageFilter.GaussianBlur(max(6, s * (0.6 if strong else 0.4))))
        # мягкая маска по краям — без резкой «заплатки»
        from PIL import Image
        # у края кадра кромку не смягчаем — иначе обрезанные буквы у самого края остаются читаемыми
        rw, rh = c - a, d - b
        e = max(2, int(min(rw, rh) * 0.12))
        el, et = (0 if a == 0 else e), (0 if b == 0 else e)
        er, eb = (0 if c >= W else e), (0 if d >= H else e)
        mask = Image.new("L", (rw, rh), 0)
        mask.paste(255, (el, et, max(el + 1, rw - er), max(et + 1, rh - eb)))
        mask = mask.filter(ImageFilter.GaussianBlur(e / 2))
        # размытие маски ослабило и стороны у края кадра — возвращаем там полную силу
        if a == 0:
            mask.paste(255, (0, et, e * 2, max(et + 1, rh - eb)))
        if b == 0:
            mask.paste(255, (el, 0, max(el + 1, rw - er), e * 2))
        if c >= W:
            mask.paste(255, (max(0, rw - e * 2), et, rw, max(et + 1, rh - eb)))
        if d >= H:
            mask.paste(255, (el, max(0, rh - e * 2), max(el + 1, rw - er), rh))
        if protect is not None:
            from PIL import ImageOps
            mask = ImageChops.multiply(mask, ImageOps.invert(protect.crop((a, b, c, d))))
        im.paste(reg, (a, b), mask)
    return im


def _backup_path(p, src):
    return BACKUP / str(p.get("id") or p.get("code")) / Path(src).name


def _open_rgb(path):
    from PIL import Image, ImageFile, ImageOps
    ImageFile.LOAD_TRUNCATED_IMAGES = True  # недокачанное фото поставщика всё равно замыливаем
    with Image.open(path) as im0:
        return ImageOps.exif_transpose(im0).convert("RGB")


def _blur_around(im, boxes, mask, strong=False):
    """Мылим надписи, не задевая сумку: размытие у надписи рядом с сумкой не заходит на неё.
    Надпись, оставленная на «сумке» (явный бренд — значит, маска захватила коробку), мылится целиком."""
    on = [b for b in boxes if mask is not None and _inside(b, mask) >= 0.5]
    off = [b for b in boxes if b not in on]
    blur_image(im, off, strong, protect=mask)
    blur_image(im, on, strong)
    return im


RECHECK = 1  # сколько раз перепроверять уже замыленное фото (вдруг бренд всё ещё читается)


def process_product(p, log=print):
    """Замыливает все фото товара. Возвращает {"photos": n_всего, "blurred": n_изменённых, "found": [надписи]}."""
    from . import images
    from .queue_store import list_photos
    folder = Path(p.get("folder") or "")
    photos = [x for x in (p.get("photos") or []) if Path(x).exists()] or (list_photos(folder) if folder.exists() else [])
    info = p.setdefault("blur", {})
    info["files"] = info.get("files") or {}
    try:
        from .brands import brand_of_product
        brand = brand_of_product(p)
    except Exception:
        brand = ""
    todo = [src for src in photos if Path(src).name not in info["files"]]
    imgs = {}
    for src in todo:
        try:
            imgs[src] = _open_rgb(src)
        except Exception as e:
            info["files"][Path(src).name] = {"err": str(e)[:200]}
    ok = list(imgs)
    found_by = {}
    try:
        lines = _ocr_many([imgs[s] for s in ok], log)
    except Exception as e:
        for s in ok:
            info["files"][Path(s).name] = {"err": str(e)[:200]}
        lines, ok = [], []
    masks = {}
    for src, ls in zip(ok, lines):
        # где на фото сама сумка — её не трогаем, мылим только вокруг
        # (ищем её только если на фото вообще есть бренд — иначе незачем)
        masks[src] = bag_mask(imgs[src]) if PROTECT_BAG and _find_brand_boxes(ls, brand, imgs[src].size) else None
        found_by[src] = _brand_boxes(ls, brand, imgs[src].size, protect=masks[src])
    # замазываем и перепроверяем замазанное: если бренд всё ещё читается — мажем сильнее
    hit = {s: list(b) for s, b in found_by.items() if b}
    cur = {s: _blur_around(imgs[s], b, masks[s]) for s, b in hit.items()}
    for _ in range(RECHECK):
        if not cur:
            break
        srcs = list(cur)
        try:
            again = _ocr_many([cur[s] for s in srcs], log, recheck=True)
        except Exception:
            break
        nxt = {}
        for s, ls in zip(srcs, again):
            more = _brand_boxes(ls, brand, cur[s].size, near=hit[s], protect=masks.get(s))
            if more:
                hit[s] += more
                nxt[s] = _blur_around(cur[s], more, masks.get(s), strong=True)
        cur = nxt
    blurred, found = 0, []
    for src in ok:
        boxes = hit.get(src)
        if not boxes:
            info["files"][Path(src).name] = {"n": 0}
            continue
        bk = _backup_path(p, src)
        bk.parent.mkdir(parents=True, exist_ok=True)
        if not bk.exists():
            shutil.copy2(src, bk)
        imgs[src].save(src, "JPEG", quality=92)
        images._THUMBS.pop((str(src), 160), None)
        images._THUMBS.pop((str(src), 900), None)
        info["files"][Path(src).name] = {"n": len(boxes), "path": str(src), "orig": str(bk),
                                         "text": ", ".join(dict.fromkeys(b[4] for b in boxes))[:120]}
        blurred += 1
        found += [b[4] for b in boxes]
    return {"photos": len(photos), "blurred": blurred, "found": found}


def restore(p, name=None):
    """Вернуть оригинал одного фото (name) или всех."""
    from . import images
    info = p.get("blur") or {}
    files = info.get("files") or {}
    n = 0
    for fn, r in list(files.items()):
        if name and fn != name:
            continue
        if r.get("orig") and Path(r["orig"]).exists() and r.get("path"):
            shutil.copy2(r["orig"], r["path"])
            images._THUMBS.pop((str(r["path"]), 160), None)
            images._THUMBS.pop((str(r["path"]), 900), None)
            n += 1
            files[fn] = {"n": 0, "restored": True}
    return n


def move_done(engine, p):
    """Готовый (замыленный) товар — в очередь из «Замыливание → класть готовые в очередь», если она выбрана."""
    to = engine.cfg.get("blur_to_line") or ""
    if not to or p.get("line") == to or (p.get("blur") or {}).get("status") != "done":
        return False
    ln = next((l for l in engine.cfg.get("lines", []) if l["id"] == to), None)
    if not ln:
        return False
    from .queue_store import set_line
    set_line(p, ln)
    engine.log(f"🫥➡ Товар {p.get('code')} замылен — переложен в очередь «{ln['name']}»")
    return True


def waiting(p):
    return (p.get("blur") or {}).get("status") in ("wait", "work")


def loop(engine):
    """Фоновая очередь замыливания: по одному товару; новые товары очередей с галочкой «замыливать бренд» — сами."""
    global BEAT
    time.sleep(10)
    while True:
        BEAT = datetime.now().strftime("%H:%M:%S")
        try:
            if not engine.cfg.get("blur_paused"):
                auto = {l["id"] for l in engine.cfg.get("lines", []) if l.get("blur_brand")}
                changed = False
                for p in list(engine.state["products"].values()):
                    if p.get("line") in auto and not p.get("blur") and p.get("status") != "archived":
                        p["blur"] = {"status": "wait", "at": datetime.now().isoformat(timespec="seconds"), "auto": True}
                        changed = True
                todo = sorted([p for p in engine.state["products"].values() if (p.get("blur") or {}).get("status") in ("wait", "work")],
                              key=lambda p: p["blur"].get("at") or "")
                if todo:
                    from concurrent.futures import ThreadPoolExecutor

                    def one(p):
                        p["blur"]["status"] = "work"
                        try:
                            r = process_product(p, engine.log)
                            p["blur"].update(status="done", done_at=datetime.now().isoformat(timespec="seconds"),
                                             blurred=sum(1 for f in p["blur"]["files"].values() if f.get("n")),
                                             total=r["photos"])
                            engine.log(f"🫥 Товар {p.get('code')}: бренд замылен на {r['blurred']} фото из {r['photos']}"
                                       + (f" ({', '.join(sorted(set(r['found'])))[:80]})" if r["found"] else ""))
                            move_done(engine, p)
                        except Exception as e:
                            p["blur"].update(status="error", error=str(e)[:200])
                            engine.log(f"⚠️ Замыливание {p.get('code')}: {e}")
                    # несколько товаров одновременно — так много товаров замыливается в разы быстрее
                    with ThreadPoolExecutor(PARALLEL) as ex:
                        list(ex.map(one, todo[:PARALLEL]))
                    changed = True
                if changed:
                    engine.save()
                if todo:
                    continue
        except Exception as e:
            try:
                engine.log(f"⚠️ Замыливание: {e}")
            except Exception:
                pass
        time.sleep(3)
