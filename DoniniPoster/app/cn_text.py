"""Фото с китайскими надписями (подписи поставщика вроде «Ysl niki 邮差包金扣 牛皮»).

Распознавание текста — RapidOCR (работает на этом компьютере, без интернета и без оплаты).
При первом использовании программа сама докачивает его (~70 МБ) через pip.
Надпись считается китайской, если в найденном тексте есть хотя бы 2 иероглифа.
Латиница (логотипы CHANEL, LOUIS VUITTON на сумке и коробке) фото не выкидывает.
"""
import re
import subprocess
import sys
import threading
from pathlib import Path

CJK = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
MIN_CJK = 2
MIN_SCORE = 0.7
MAX_SIDE = 1280

_lock = threading.Lock()
_run = threading.Semaphore(2)  # 2 фото проверяются одновременно: вдвое быстрее, больше — почти без выигрыша (замер 2026-12-02)
_engine = None
# все надписи с последних проверенных фото (путь → текст): по ним же ищем бренд, второй раз фото не распознаём
seen_text = {}
_failed = False


def _python():
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def _install(log):
    log("🔤 Устанавливаю распознавание надписей на фото (один раз, ~70 МБ)…")
    kw = {}
    if sys.platform == "win32":
        kw["creationflags"] = 0x08000000  # без чёрного окна
    r = subprocess.run([_python(), "-m", "pip", "install", "--disable-pip-version-check", "rapidocr_onnxruntime"],
                       capture_output=True, text=True, timeout=1800, **kw)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "pip не сработал").strip().splitlines()[-1][:300])
    log("🔤 Распознавание надписей установлено")


def engine(log=print):
    """Распознаватель или None, если его не удалось установить (тогда фото не проверяются)."""
    global _engine, _failed
    with _lock:
        if _engine is not None or _failed:
            return _engine
        try:
            try:
                from rapidocr_onnxruntime import RapidOCR
            except ImportError:
                _install(log)
                import importlib
                importlib.invalidate_caches()
                from rapidocr_onnxruntime import RapidOCR
            _engine = RapidOCR()
        except Exception as e:
            # «DLL load failed» у свежей onnxruntime на части компьютеров — ставим проверенную версию и пробуем ещё раз
            mark = Path(__file__).resolve().parent.parent / "data" / ".ort_fix"
            if "DLL load failed" in str(e) and not mark.exists():
                try:
                    mark.write_text("1")
                    log("🔤 Распознавание надписей не запустилось — ставлю совместимую версию (один раз)…")
                    kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
                    subprocess.run([_python(), "-m", "pip", "install", "--disable-pip-version-check", "--force-reinstall",
                                    "--no-deps", "onnxruntime==1.19.2"], capture_output=True, text=True, timeout=1800, **kw)
                    log("🔤 Готово. Перезапустите программу, чтобы распознавание заработало.")
                except Exception:
                    pass
            _failed = True
            log(f"⚠️ Не получилось включить проверку надписей на фото: {e} — фото идут без проверки")
        return _engine


def chinese_text(path, log=print):
    """Китайский текст на фото ('' — нет)."""
    eng = engine(log)
    if eng is None:
        return ""
    from PIL import Image
    import numpy as np
    with Image.open(path) as im:
        im = im.convert("RGB")
        if max(im.size) > MAX_SIDE:
            im.thumbnail((MAX_SIDE, MAX_SIDE))
        arr = np.asarray(im)[:, :, ::-1].copy()  # RGB → BGR, как ждёт OpenCV
    with _run:
        res, _ = eng(arr)
    found = []
    if len(seen_text) > 500:
        seen_text.clear()
    seen_text[str(path)] = " ".join(str(t) for _, t, _ in res or [])
    for box, text, score in res or []:
        try:
            if float(score) < MIN_SCORE:
                continue
        except (TypeError, ValueError):
            pass
        # настоящая надпись — в одной строке хотя бы 2 РАЗНЫХ иероглифа; узор монограммы/стёжки
        # распознаётся как «区 区», «十 十», «福 福» — такое не считаем
        if len(set(CJK.findall(text or ""))) >= MIN_CJK:
            found.append(text.strip())
    return " ".join(found)


def first_chinese(folder, log=print):
    """Первая найденная китайская надпись на фото товара ('' — на всех фото чисто)."""
    for p in sorted(Path(folder).glob("*.jpg")):
        try:
            t = chinese_text(p, log)
        except Exception:
            t = ""
        if t:
            return t
    return ""


def drop_photos(folder, log=print):
    """Удаляет из папки фото с китайскими надписями. Возвращает (удалено, осталось, пример надписи)."""
    photos = sorted(Path(folder).glob("*.jpg"))
    removed, sample = 0, ""

    def check(p):
        try:
            return chinese_text(p, log)
        except Exception:
            return ""

    engine(log)  # установка/запуск распознавателя — один раз, до потоков
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as ex:
        texts = list(ex.map(check, photos))
    for p, t in zip(photos, texts):
        if t:
            removed += 1
            sample = sample or t
            try:
                p.unlink()
            except OSError:
                pass
    return removed, len(photos) - removed, sample
