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
          "kenzo", "jacquemus", "the row", "maxmara", "max mara", "brunello cucinelli", "loro piana"]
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


def _variants(img):
    """Целое фото + 4 увеличенные четверти + повороты на 90° (Windows читает только крупный горизонтальный текст)."""
    W, H = img.size
    out = []
    k1 = min(1.0, 2000 / max(W, H))
    out.append((img if k1 == 1.0 else img.resize((round(W * k1), round(H * k1))), lambda u, v, k=k1: (u / k, v / k)))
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
    """Одна и та же надпись из двух вариантов распознавания — оставляем одну рамку."""
    out = []
    for b in boxes:
        dup = False
        for o in out:
            ix = max(0, min(b[2], o[2]) - max(b[0], o[0]))
            iy = max(0, min(b[3], o[3]) - max(b[1], o[1]))
            if ix * iy > 0.5 * min((b[2] - b[0]) * (b[3] - b[1]), (o[2] - o[0]) * (o[3] - o[1])):
                dup = True
                break
        if not dup:
            out.append(b)
    return out


def find_boxes(path, log=print, brand=""):
    """Прямоугольники надписей с брендом на фото: [(x0, y0, x1, y1, текст)] в пикселях исходного фото."""
    from . import cn_text
    from PIL import Image, ImageOps
    with Image.open(path) as im0:
        im = ImageOps.exif_transpose(im0).convert("RGB")
    eng = cn_text.engine(log)
    if eng is None:
        # своё распознавание не запустилось на этом компьютере — берём встроенное в Windows
        boxes = [b for b in _win_ocr(im) if is_brand_text(b[4]) or matches_brand(b[4], brand)]
        return _merge(boxes), im
    import numpy as np
    W, H = im.size
    k = 1.0
    small = im
    if max(W, H) > OCR_SIDE:
        k = max(W, H) / OCR_SIDE
        small = im.resize((round(W / k), round(H / k)))
    arr = np.asarray(small)[:, :, ::-1].copy()
    # у каждого потока свой распознаватель — несколько товаров идут одновременно, без очереди друг за другом
    if not hasattr(_TL, "eng"):
        try:
            from rapidocr_onnxruntime import RapidOCR
            _TL.eng = RapidOCR()
        except Exception:
            _TL.eng = None
    if _TL.eng is not None:
        res, _ = _TL.eng(arr)
    else:
        with cn_text._lock:
            res, _ = eng(arr)
    out = []
    for box, text, score in res or []:
        try:
            if float(score) < MIN_SCORE:
                continue
        except (TypeError, ValueError):
            pass
        xs = [pt[0] * k for pt in box]
        ys = [pt[1] * k for pt in box]
        if not (is_brand_text(text) or matches_brand(text, brand)):
            # кусок бренда у края кадра (коробка обрезана: «NEL», «CHA») — тоже бренд
            t = _norm(text)
            b = _norm(brand)
            edge = min(xs) < W * 0.04 or max(xs) > W * 0.96 or min(ys) < H * 0.04 or max(ys) > H * 0.96
            if not (b and edge and len(t) >= 3 and (b.startswith(t) or b.endswith(t))):
                continue
        out.append((min(xs), min(ys), max(xs), max(ys), str(text).strip()))
    return out, im


def blur_image(im, boxes):
    from PIL import ImageFilter
    W, H = im.size
    for x0, y0, x1, y1, _ in boxes:
        h = y1 - y0
        w = x1 - x0
        px, py = max(6, w * 0.08 + h * 0.3), max(6, h * 0.35)
        a, b, c, d = int(max(0, x0 - px)), int(max(0, y0 - py)), int(min(W, x1 + px)), int(min(H, y1 + py))
        if c - a < 4 or d - b < 4:
            continue
        reg = im.crop((a, b, c, d))
        # сначала «пиксели», потом размытие — надпись не прочитать, края мягкие
        f = max(4, int(min(c - a, d - b) / 6))
        reg = reg.resize((max(1, (c - a) // f), max(1, (d - b) // f))).resize((c - a, d - b))
        reg = reg.filter(ImageFilter.GaussianBlur(max(4, h * 0.25)))
        im.paste(reg, (a, b))
    return im


def _backup_path(p, src):
    return BACKUP / str(p.get("id") or p.get("code")) / Path(src).name


def _open_rgb(path):
    from PIL import Image, ImageOps
    with Image.open(path) as im0:
        return ImageOps.exif_transpose(im0).convert("RGB")


def process_product(p, log=print):
    """Замыливает все фото товара. Возвращает {"photos": n_всего, "blurred": n_изменённых, "found": [надписи]}."""
    from . import images, cn_text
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
    found_by = {}
    imgs = {}
    if cn_text.engine(log) is None:
        # встроенное распознавание Windows: все фото товара за один запуск
        ok = []
        for src in todo:
            try:
                imgs[src] = _open_rgb(src)
                ok.append(src)
            except Exception as e:
                info["files"][Path(src).name] = {"err": str(e)[:200]}
        lines = _win_ocr_many([imgs[s] for s in ok]) if ok else []
        for src, ls in zip(ok, lines):
            found_by[src] = _merge([b for b in ls if is_brand_text(b[4]) or matches_brand(b[4], brand)])
    else:
        for src in todo:
            try:
                found_by[src], imgs[src] = find_boxes(src, log, brand)
            except Exception as e:
                info["files"][Path(src).name] = {"err": str(e)[:200]}
    blurred, found = 0, []
    for src, boxes in found_by.items():
        if not boxes:
            info["files"][Path(src).name] = {"n": 0}
            continue
        bk = _backup_path(p, src)
        bk.parent.mkdir(parents=True, exist_ok=True)
        if not bk.exists():
            shutil.copy2(src, bk)
        im = blur_image(imgs[src], boxes)
        im.save(src, "JPEG", quality=92)
        images._THUMBS.pop((str(src), 160), None)
        images._THUMBS.pop((str(src), 900), None)
        info["files"][Path(src).name] = {"n": len(boxes), "path": str(src), "orig": str(bk),
                                         "text": ", ".join(b[4] for b in boxes)[:120]}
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
