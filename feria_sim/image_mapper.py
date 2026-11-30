# -*- coding: utf-8 -*-
"""Генерація карти, рельєфу й держав зі скріншота або зображення карти.

Використовує OpenCV + NumPy + Pillow для сегментації океану, суходолу, озер,
річок та кольорових територій держав, а також Tesseract OCR (`ukr+eng`) для
автоматичного зчитування назв країн і міст із подальшою перевіркою перед
створенням світу.
"""
import collections
import copy
import datetime
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import urllib.request

from . import engine as E
from . import importer as IM
from . import lore_data as LD
from . import map_builder as MB
from . import politics as PO
from . import worldgen as WG

DEFAULT_TESSDATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "save", "tessdata"
)
TESSDATA_UKR_URL = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/ukr.traineddata"

TESSERACT_INSTALL_HINT = (
    "Tesseract OCR не знайдено у системі. Натисніть «⚙ Авто-налаштування OCR» у конструкторі, "
    "або запустіть у терміналі:\n"
    "  python -m feria_sim setup\n"
    "Або вкажіть шлях до tesseract.exe у змінній середовища TESSERACT_CMD."
)


def _find_winget():
    w = shutil.which("winget")
    if w and os.path.isfile(w):
        return w
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        cand = os.path.join(local_app, "Microsoft", "WindowsApps", "winget.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _copy_base_traineddata(sys_td, loc_td):
    """Копіює eng/osd/ukr traineddata із системної папки в локальну користувацьку без прав адміна."""
    if not sys_td or not loc_td or not os.path.isdir(sys_td):
        return
    try:
        os.makedirs(loc_td, exist_ok=True)
    except OSError:
        return
    for fn in ("eng.traineddata", "osd.traineddata", "ukr.traineddata"):
        src = os.path.join(sys_td, fn)
        dst = os.path.join(loc_td, fn)
        if os.path.isfile(src) and not os.path.isfile(dst):
            try:
                shutil.copy2(src, dst)
            except OSError:
                pass


def resolve_tessdata_dir(cmd=None, local_dir=None):
    """Обирає tessdata з підтримкою користувацької папки (ukr.traineddata без прав адміністратора)."""
    cmd = cmd or find_tesseract()
    sys_td = os.path.join(os.path.dirname(cmd), "tessdata") if cmd else ""
    if sys_td and os.path.isfile(os.path.join(sys_td, "ukr.traineddata")) and os.path.isfile(os.path.join(sys_td, "eng.traineddata")):
        return sys_td
    loc_td = local_dir or DEFAULT_TESSDATA_DIR
    if loc_td and os.path.isdir(loc_td):
        has_local_td = any(fn.lower().endswith(".traineddata") for fn in os.listdir(loc_td))
        if has_local_td:
            _copy_base_traineddata(sys_td, loc_td)
            return loc_td
    if sys_td and os.path.isdir(sys_td):
        return sys_td
    return None


def list_tesseract_langs(cmd=None, tessdata_dir=None):
    """Повертає відсортований список доступних мовних пакетів Tesseract."""
    cmd = cmd or find_tesseract()
    td_dir = tessdata_dir or resolve_tessdata_dir(cmd)
    langs = set()
    for d in (td_dir, os.path.join(os.path.dirname(cmd), "tessdata") if cmd else None):
        if d and os.path.isdir(d):
            try:
                for fn in os.listdir(d):
                    if fn.lower().endswith(".traineddata"):
                        langs.add(fn[:-12])
            except OSError:
                pass
    if not langs and cmd:
        args = [cmd]
        if td_dir:
            args.extend(["--tessdata-dir", td_dir])
        args.append("--list-langs")
        try:
            res = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
            for ln in (res.stdout or "").splitlines():
                t = ln.strip()
                if t and not t.startswith("List of available"):
                    langs.add(t)
        except Exception:
            pass
    return sorted(langs)


def ocr_status(local_dir=None):
    """Повертає діагностику стану Tesseract OCR і мовних пакетів ukr/eng."""
    cmd = find_tesseract()
    if not cmd:
        loc_td = local_dir or DEFAULT_TESSDATA_DIR
        return dict(
            available=False,
            path="",
            langs=[],
            has_ukr=False,
            has_eng=False,
            tessdata_dir=loc_td if os.path.isdir(loc_td) else "",
        )
    td_dir = resolve_tessdata_dir(cmd, local_dir=local_dir)
    langs = list_tesseract_langs(cmd, tessdata_dir=td_dir)
    return dict(
        available=True,
        path=cmd,
        langs=langs,
        has_ukr=("ukr" in langs),
        has_eng=("eng" in langs),
        tessdata_dir=td_dir or "",
    )


def setup_ocr_environment(install_tesseract=True, download_ukr=True, local_dir=None):
    """Автоматично налаштовує Tesseract OCR і завантажує ukr.traineddata без прав адміністратора."""
    cmd = find_tesseract()
    if not cmd and install_tesseract and os.name == "nt":
        winget = _find_winget()
        if winget:
            try:
                subprocess.run(
                    [
                        winget,
                        "install",
                        "--id",
                        "UB-Mannheim.TesseractOCR",
                        "-e",
                        "--accept-package-agreements",
                        "--accept-source-agreements",
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=300,
                )
            except Exception:
                pass
            cmd = find_tesseract()

    if not cmd:
        return dict(ok=False, error=TESSERACT_INSTALL_HINT, status=ocr_status(local_dir))

    loc_td = local_dir or DEFAULT_TESSDATA_DIR
    os.makedirs(loc_td, exist_ok=True)
    sys_td = os.path.join(os.path.dirname(cmd), "tessdata")
    _copy_base_traineddata(sys_td, loc_td)

    ukr_sys = os.path.join(sys_td, "ukr.traineddata")
    ukr_loc = os.path.join(loc_td, "ukr.traineddata")
    if download_ukr and not os.path.isfile(ukr_sys) and not os.path.isfile(ukr_loc):
        tmp_path = ukr_loc + ".tmp"
        try:
            with urllib.request.urlopen(TESSDATA_UKR_URL, timeout=30) as resp:
                data = resp.read()
            if not data or len(data) < 10000:
                raise ValueError("Отримано неповний файл ukr.traineddata")
            with open(tmp_path, "wb") as f:
                f.write(data)
            os.replace(tmp_path, ukr_loc)
        except Exception as ex:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            st = ocr_status(loc_td)
            return dict(
                ok=False,
                error=f"Tesseract знайдено, але не вдалося завантажити ukr.traineddata: {ex}",
                status=st,
            )

    st = ocr_status(loc_td)
    langs_str = ", ".join(st["langs"]) or "немає"
    return dict(
        ok=True,
        message=f"OCR готовий ({st['path']}). Мови: {langs_str}. Каталог: {st['tessdata_dir']}",
        status=st,
    )


def find_tesseract():
    """Повертає шлях до виконуваного файлу tesseract або None."""
    cands = []
    env_cmd = os.environ.get("TESSERACT_CMD", "").strip()
    if env_cmd:
        cands.append(env_cmd)
    which_cmd = shutil.which("tesseract")
    if which_cmd:
        cands.append(which_cmd)
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        cands.extend([
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.join(local_app, "Programs", "Tesseract-OCR", "tesseract.exe") if local_app else "",
        ])
    for path in cands:
        if path and os.path.isfile(path):
            return path
    return None


def require_tesseract():
    """Повертає шлях до tesseract або кидає ValueError з інструкцією встановлення."""
    cmd = find_tesseract()
    if not cmd:
        raise ValueError(TESSERACT_INSTALL_HINT)
    return cmd


def _import_cv_stack():
    try:
        import cv2
        import numpy as np
        from PIL import Image
    except ImportError as ex:
        raise ValueError(
            f"Для обробки скрінів потрібні бібліотеки Pillow, numpy та opencv-python: {ex}"
        ) from ex
    return cv2, np, Image


def _clean_ocr_text(text):
    s = re.sub(r"[^0-9A-Za-zА-Яа-яІіЇїЄєҐґ'\-\s]", " ", str(text or ""))
    s = re.sub(r"\s+", " ", s).strip(" -'")
    return s


def run_tesseract_tsv(img_rgb, lang="ukr+eng"):
    """Запускає Tesseract OCR у режимі TSV та повертає згруповані рядки-написи."""
    cmd = require_tesseract()
    cv2, np, _ = _import_cv_stack()

    h, w = img_rgb.shape[:2]
    scale = 1.0
    proc = img_rgb
    if w < 1400:
        scale = min(2.0, 1600.0 / max(w, 1))
        proc = cv2.resize(img_rgb, (int(round(w * scale)), int(round(h * scale))), interpolation=cv2.INTER_CUBIC)

    gray = cv2.cvtColor(proc, cv2.COLOR_RGB2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)

    fd, tmp_png = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        cv2.imwrite(tmp_png, enhanced)
        td_dir = resolve_tessdata_dir(cmd)
        langs_to_try = [lang] if "+" not in lang else [lang, "eng"]
        tsv_text = ""
        for use_lang in langs_to_try:
            args = [cmd, tmp_png, "stdout"]
            if td_dir:
                args.extend(["--tessdata-dir", td_dir])
            args.extend(["-l", use_lang, "--psm", "11", "tsv"])
            res = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=45,
            )
            if res.returncode == 0 and res.stdout.strip():
                tsv_text = res.stdout
                break
        if not tsv_text:
            return []
    finally:
        try:
            os.remove(tmp_png)
        except OSError:
            pass

    groups = collections.defaultdict(list)
    lines = tsv_text.splitlines()
    for row in lines[1:]:
        cols = row.split("\t")
        if len(cols) < 12:
            continue
        word = _clean_ocr_text(cols[11])
        if not word or sum(ch.isalpha() for ch in word) < 1:
            continue
        try:
            conf = float(cols[10])
            x = float(cols[6]) / scale
            y = float(cols[7]) / scale
            bw = float(cols[8]) / scale
            bh = float(cols[9]) / scale
            key = (cols[2], cols[3], cols[4])
        except (TypeError, ValueError):
            continue
        if conf < 20 or bh <= 2 or bw <= 2:
            continue
        groups[key].append((x, y, bw, bh, conf, word))

    phrases = []
    for items in groups.values():
        items.sort(key=lambda t: t[0])
        text = _clean_ocr_text(" ".join(t[5] for t in items))
        if len(text) < 2 or sum(ch.isalpha() for ch in text) < 2:
            continue
        x0 = min(t[0] for t in items)
        y0 = min(t[1] for t in items)
        x1 = max(t[0] + t[2] for t in items)
        y1 = max(t[1] + t[3] for t in items)
        avg_conf = sum(t[4] for t in items) / len(items)
        phrases.append(dict(
            text=text,
            x=round(x0, 1),
            y=round(y0, 1),
            w=round(max(1.0, x1 - x0), 1),
            h=round(max(1.0, y1 - y0), 1),
            cx=round((x0 + x1) * 0.5, 1),
            cy=round((y0 + y1) * 0.5, 1),
            conf=round(avg_conf, 1),
        ))
    return phrases


def _contour_to_poly(cnt, sx, sy, eps_frac=0.0045):
    cv2, _, _ = _import_cv_stack()
    peri = cv2.arcLength(cnt, True)
    approx = cv2.approxPolyDP(cnt, max(1.2, eps_frac * peri), True)
    pts = [[round(float(p[0][0]) * sx, 1), round(float(p[0][1]) * sy, 1)] for p in approx]
    if len(pts) < 3:
        return []
    return pts


def _segment_ocean_and_land(img_rgb):
    """Відокремлює воду/океан від суходолу за краями зображення та кольором води у HSV/LAB."""
    cv2, np, _ = _import_cv_stack()
    h, w = img_rgb.shape[:2]
    lab = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    hsv = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2HSV)

    # Пікселі рамки зображення зазвичай показують колір океану
    strip = max(2, min(h, w) // 40)
    border_pts = np.concatenate([
        lab[:strip, :, :].reshape(-1, 3),
        lab[-strip:, :, :].reshape(-1, 3),
        lab[:, :strip, :].reshape(-1, 3),
        lab[:, -strip:, :].reshape(-1, 3),
    ], axis=0)

    # Фільтруємо пікселі країв у синьо-блакитному або темно-сірому діапазоні води
    border_hsv = np.concatenate([
        hsv[:strip, :, :].reshape(-1, 3),
        hsv[-strip:, :, :].reshape(-1, 3),
        hsv[:, :strip, :].reshape(-1, 3),
        hsv[:, -strip:, :].reshape(-1, 3),
    ], axis=0)
    blue_border = (border_hsv[:, 0] >= 80) & (border_hsv[:, 0] <= 135) & (border_hsv[:, 1] >= 18)
    if np.count_nonzero(blue_border) >= max(20, len(border_pts) // 8):
        ocean_lab = np.median(border_pts[blue_border], axis=0)
    else:
        ocean_lab = np.median(border_pts, axis=0)

    dist_ocean = np.linalg.norm(lab - ocean_lab.reshape(1, 1, 3), axis=2)
    hsv_water = (hsv[:, :, 0] >= 96) & (hsv[:, :, 0] <= 130) & (hsv[:, :, 1] >= 35) & (hsv[:, :, 2] >= 35)
    # Додатково: темно-синій / морський океан на темній темі (Fantasy Map Simulator)
    dark_sea = (hsv[:, :, 0] >= 96) & (hsv[:, :, 0] <= 132) & (hsv[:, :, 1] >= 25) & (hsv[:, :, 2] <= 110)

    water_mask = ((dist_ocean <= 22.0) | hsv_water | dark_sea).astype(np.uint8) * 255

    # Якщо рамка не водна (наприклад, карта обрізана всередині материка) — покладаємося лише на HSV-воду
    if np.mean(water_mask > 0) > 0.96:
        water_mask = (hsv_water | dark_sea).astype(np.uint8) * 255

    land_mask = cv2.bitwise_not(water_mask)
    k3 = np.ones((3, 3), np.uint8)
    k5 = np.ones((5, 5), np.uint8)
    land_mask = cv2.morphologyEx(land_mask, cv2.MORPH_CLOSE, k5)
    land_mask = cv2.morphologyEx(land_mask, cv2.MORPH_OPEN, k3)
    return land_mask, water_mask, lab


def _extract_relief(land_mask, sx, sy):
    """Витягує контури суходолу, озер та річок із бінарної маски суходолу."""
    cv2, np, _ = _import_cv_stack()
    h, w = land_mask.shape[:2]
    total_area = float(h * w)
    contours, hierarchy = cv2.findContours(land_mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    land_polys = []
    lake_polys = []
    river_lines = []
    if hierarchy is None or len(contours) == 0:
        return land_polys, lake_polys, river_lines

    hier = hierarchy[0]
    for i, cnt in enumerate(contours):
        area = cv2.contourArea(cnt)
        parent = hier[i][3]
        if parent == -1:
            if area >= max(160.0, total_area * 0.002):
                poly = _contour_to_poly(cnt, sx, sy, eps_frac=0.0035)
                if poly:
                    land_polys.append(poly)
        else:
            if area < max(35.0, total_area * 0.00018):
                continue
            rect = cv2.minAreaRect(cnt)
            rw, rh = max(rect[1][0], 1.0), max(rect[1][1], 1.0)
            aspect = max(rw, rh) / min(rw, rh)
            if aspect >= 4.2 and area < total_area * 0.008:
                # Витягнуте водне русло -> річка (ламана вздовж центральної осі)
                poly = _contour_to_poly(cnt, sx, sy, eps_frac=0.01)
                if len(poly) >= 2:
                    half = max(2, len(poly) // 2 + 1)
                    river_lines.append(poly[:half])
            elif area >= max(70.0, total_area * 0.00055):
                poly = _contour_to_poly(cnt, sx, sy, eps_frac=0.006)
                if poly:
                    lake_polys.append(poly)

    return land_polys, lake_polys, river_lines


def _rgb_to_hex(rgb):
    r, g, b = [max(0, min(255, int(round(v)))) for v in rgb]
    return f"#{r:02x}{g:02x}{b:02x}"


def _extract_state_regions(img_rgb, land_mask, lab, max_states, sx, sy, seed=42):
    """Кластеризує кольорові області на суходолі й повертає знайдені держави з полігонами."""
    cv2, np, _ = _import_cv_stack()
    h, w = img_rgb.shape[:2]

    # Зменшуємо для стабільного та швидкого kmeans
    work_scale = min(1.0, 900.0 / max(w, 1))
    ww = max(64, int(round(w * work_scale)))
    wh = max(64, int(round(h * work_scale)))
    small_rgb = cv2.resize(img_rgb, (ww, wh), interpolation=cv2.INTER_AREA)
    small_rgb = cv2.bilateralFilter(small_rgb, 7, 38, 38)
    small_lab = cv2.cvtColor(small_rgb, cv2.COLOR_RGB2LAB)
    small_land = cv2.resize(land_mask, (ww, wh), interpolation=cv2.INTER_NEAREST)

    # Виключаємо дуже темні контури меж/тексту (L < 45) та яскраві білі написи без кольору
    l_ch = small_lab[:, :, 0]
    a_ch = small_lab[:, :, 1].astype(np.float32) - 128.0
    b_ch = small_lab[:, :, 2].astype(np.float32) - 128.0
    chroma = np.hypot(a_ch, b_ch)
    fill_mask = (small_land > 0) & (l_ch >= 42) & ~((l_ch > 238) & (chroma < 12))
    if np.count_nonzero(fill_mask) < 60:
        fill_mask = small_land > 0

    pts_lab = small_lab[fill_mask].astype(np.float32)
    land_pixels = int(np.count_nonzero(small_land > 0))
    if len(pts_lab) < 20 or land_pixels < 20:
        return []

    k_clusters = max(2, min(int(max_states), len(pts_lab) // 15, 24))
    cv2.setRNGSeed(int(seed))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, labels_1d, _centers = cv2.kmeans(
        pts_lab, k_clusters, None, criteria, 4, cv2.KMEANS_PP_CENTERS
    )

    label_img = np.full((wh, ww), -1, dtype=np.int32)
    label_img[fill_mask] = labels_1d.reshape(-1)

    # Прив'язуємо лінії меж і текст усередині суходолу до найближчого кольорового кластера
    gap_mask = (small_land > 0) & (label_img < 0)
    if np.any(gap_mask):
        # 2 ітерації морфологічного заповнення за вікном 5x5
        for _ in range(3):
            filled = label_img.copy()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-2, 0), (2, 0), (0, -2), (0, 2)):
                shifted = np.roll(np.roll(label_img, dy, axis=0), dx, axis=1)
                upd = (filled < 0) & (shifted >= 0) & (small_land > 0)
                filled[upd] = shifted[upd]
            label_img = filled

    water_edge = cv2.dilate((small_land == 0).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0

    min_region_px = max(35, int(land_pixels * 0.008))
    regions = []
    for cid in range(k_clusters):
        cmask = (label_img == cid).astype(np.uint8)
        if np.count_nonzero(cmask) < min_region_px:
            continue
        n_cc, cc_map, stats, _ = cv2.connectedComponentsWithStats(cmask, connectivity=8)
        for comp in range(1, n_cc):
            area_px = int(stats[comp, cv2.CC_STAT_AREA])
            if area_px < min_region_px:
                continue
            comp_mask = (cc_map == comp).astype(np.uint8)
            cnts, _ = cv2.findContours(comp_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not cnts:
                continue
            main_cnt = max(cnts, key=cv2.contourArea)
            poly = _contour_to_poly(
                main_cnt,
                (w / ww) * sx,
                (h / wh) * sy,
                eps_frac=0.006,
            )
            if len(poly) < 3:
                continue
            dist_map = cv2.distanceTransform(comp_mask, cv2.DIST_L2, 3)
            _, _, _, max_loc = cv2.minMaxLoc(dist_map)
            cx = round(float(max_loc[0]) * (w / ww) * sx, 1)
            cy = round(float(max_loc[1]) * (h / wh) * sy, 1)
            med_rgb = np.median(small_rgb[comp_mask > 0], axis=0)
            is_coast = bool(np.any((comp_mask > 0) & water_edge))
            regions.append(dict(
                area_px=area_px,
                area_pct=round(area_px / max(land_pixels, 1) * 100.0, 2),
                color=_rgb_to_hex(med_rgb),
                cx=cx,
                cy=cy,
                coast=is_coast,
                polygon=poly,
            ))

    regions.sort(key=lambda r: -r["area_px"])
    regions = regions[:max_states]
    for idx, reg in enumerate(regions, 1):
        reg["id"] = idx
    return regions


def _detect_city_dots(img_rgb, land_mask, sx, sy):
    """Знаходить дрібні контрастні точки-маркери міст на суходолі."""
    cv2, np, _ = _import_cv_stack()
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    diff = cv2.absdiff(gray, blur)
    dots_mask = ((diff > 28) & (land_mask > 0)).astype(np.uint8) * 255
    n_cc, _, stats, centroids = cv2.connectedComponentsWithStats(dots_mask, connectivity=8)
    out = []
    for comp in range(1, n_cc):
        area = int(stats[comp, cv2.CC_STAT_AREA])
        bw = int(stats[comp, cv2.CC_STAT_WIDTH])
        bh = int(stats[comp, cv2.CC_STAT_HEIGHT])
        if 6 <= area <= 110 and max(bw, bh) <= 18 and max(bw, bh) / max(min(bw, bh), 1) <= 2.2:
            out.append((round(float(centroids[comp][0]) * sx, 1), round(float(centroids[comp][1]) * sy, 1)))
    return out


def analyze_map_image(image_bytes, filename="map.png", params=None, bg_filename=""):
    """Аналізує скрін карти світу та формує чернетку `draft` для перевірки перед створенням."""
    p = params if isinstance(params, dict) else {}
    cv2, np, Image = _import_cv_stack()
    require_tesseract()

    try:
        pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as ex:
        raise ValueError(f"Не вдалося прочитати зображення: {ex}") from ex

    orig_w, orig_h = pil_img.size
    if orig_w < 64 or orig_h < 64:
        raise ValueError("Зображення занадто мале (мінімум 64×64 пікселів)")

    target_w = 1652
    target_h = max(600, min(2200, int(round(target_w * orig_h / orig_w))))
    sx = target_w / float(orig_w)
    sy = target_h / float(orig_h)
    seed = MB._safe_int(p.get("seed"), 42, -999999, 999999)
    max_states = MB._safe_int(p.get("max_states") or p.get("states_count"), 12, 2, 24)
    world_name = str(p.get("world_name") or p.get("name") or os.path.splitext(os.path.basename(filename))[0] or "Новий Світ").strip()
    year = MB._safe_int(p.get("year"), 1000, -50000, 50000)
    era = str(p.get("era") or LD.ERA_SHORT).strip() or LD.ERA_SHORT

    img_rgb = np.array(pil_img)
    land_mask, _water_mask, lab = _segment_ocean_and_land(img_rgb)
    land_polys, lake_polys, river_lines = _extract_relief(land_mask, sx, sy)
    regions = _extract_state_regions(img_rgb, land_mask, lab, max_states=max_states, sx=sx, sy=sy, seed=seed)

    # Якщо кластеризація не знайшла окремих держав — створюємо 1 стартову державу з контуру суходолу
    if not regions and land_polys:
        lp0 = land_polys[0]
        cx = round(sum(pt[0] for pt in lp0) / len(lp0), 1)
        cy = round(sum(pt[1] for pt in lp0) / len(lp0), 1)
        regions = [dict(
            id=1, area_px=100, area_pct=100.0, color=MB.STATE_COLORS[0],
            cx=cx, cy=cy, coast=True, polygon=lp0,
        )]
    elif not regions:
        raise ValueError("На зображенні не вдалося виявити суходіл або кольорові території держав")

    # Запуск Tesseract OCR
    ocr_raw = run_tesseract_tsv(img_rgb, lang="ukr+eng")
    ocr_items = [
        dict(
            text=it["text"],
            x=round(it["cx"] * sx, 1),
            y=round(it["cy"] * sy, 1),
            h=round(it["h"] * sy, 1),
            conf=it["conf"],
        )
        for it in ocr_raw
    ]
    heights = sorted(it["h"] for it in ocr_items)
    med_h = heights[len(heights) // 2] if heights else 14.0

    # Прив'язка кожного OCR-напису до полігона держави
    labels_by_state = collections.defaultdict(list)
    for it in ocr_items:
        owner = None
        for reg in regions:
            if MB._point_in_poly(it["x"], it["y"], reg["polygon"]):
                owner = reg["id"]
                break
        if owner is None:
            owner = min(regions, key=lambda r: math.hypot(it["x"] - r["cx"], it["y"] - r["cy"]))["id"]
        labels_by_state[owner].append(it)

    rng = random.Random(seed)
    used_state_names = set()
    states_out = []
    burgs_out = []
    city_dots = _detect_city_dots(img_rgb, land_mask, sx, sy)

    for reg in regions:
        sid = reg["id"]
        cands = labels_by_state.get(sid, [])
        # Великі або найближчі до центру території написи — кандидати на назву держави
        state_label = None
        if cands:
            cands_sorted = sorted(
                cands,
                key=lambda it: (
                    -(it["h"] >= med_h * 0.95),
                    math.hypot(it["x"] - reg["cx"], it["y"] - reg["cy"]) / max(it["h"], 8.0),
                ),
            )
            state_label = cands_sorted[0]

        if state_label:
            raw_name = state_label["text"][:48]
            ocr_matched = True
            city_cands = [x for x in cands if x is not state_label]
        else:
            raw_name = f"Земля {MB._random_city_name(rng)}"
            while raw_name in used_state_names:
                raw_name = f"Земля {MB._random_city_name(rng)}"
            ocr_matched = False
            city_cands = list(cands)

        if raw_name in used_state_names:
            raw_name = f"{raw_name} {sid}"
        used_state_names.add(raw_name)

        en_form, uk_form = MB.GOV_FORMS[(sid - 1) % len(MB.GOV_FORMS)]
        uk_full = raw_name if any(raw_name.lower().startswith(p.lower()) for _, p in MB.GOV_FORMS) else f"{uk_form} {raw_name}"

        states_out.append(dict(
            id=sid,
            uk=uk_full,
            name=raw_name,
            gov_text=uk_form,
            form=en_form,
            color=reg["color"],
            cx=reg["cx"],
            cy=reg["cy"],
            area_pct=reg["area_pct"],
            coast=reg["coast"],
            ocr_matched=ocr_matched,
            merge_into=None,
            polygon=reg["polygon"],
        ))

        # Міста: спершу з OCR-написів усередині держави
        state_burgs = []
        for c_it in city_cands[:12]:
            # Перевіряємо близькість до краю суходолу (порт)
            edge_d = MB._dist_to_poly_edge(c_it["x"], c_it["y"], reg["polygon"])
            is_port = bool(reg["coast"] and edge_d <= 24.0)
            state_burgs.append(dict(
                id=len(burgs_out) + len(state_burgs) + 1,
                uk=c_it["text"][:42],
                state=sid,
                x=c_it["x"],
                y=c_it["y"],
                pop=round(rng.uniform(8.0, 26.0), 1),
                capital=False,
                port=is_port,
                ocr_matched=True,
            ))

        # Столиця держави: перше OCR-місто або центр території
        if state_burgs:
            state_burgs[0]["capital"] = True
            state_burgs[0]["pop"] = round(max(state_burgs[0]["pop"], 22.0), 1)
        else:
            cap_port = bool(reg["coast"] and MB._dist_to_poly_edge(reg["cx"], reg["cy"], reg["polygon"]) <= 28.0)
            state_burgs.append(dict(
                id=len(burgs_out) + len(state_burgs) + 1,
                uk=MB._random_city_name(rng),
                state=sid,
                x=reg["cx"],
                y=reg["cy"],
                pop=round(rng.uniform(18.0, 38.0), 1),
                capital=True,
                port=cap_port,
                ocr_matched=False,
            ))

        # Автоматичні додаткові міста пропорційно площі (використовуємо знайдені крапки або внутрішні точки)
        target_burgs = max(1, min(6, int(round(max(reg["area_pct"], 2.0) / 5.0))))
        poly_pts = reg["polygon"]
        xs = [pt[0] for pt in poly_pts]
        ys = [pt[1] for pt in poly_pts]
        state_dots = [d for d in city_dots if MB._point_in_poly(d[0], d[1], poly_pts)]
        while len(state_burgs) < target_burgs:
            bx = by = None
            while state_dots:
                cand_x, cand_y = state_dots.pop(0)
                if all(math.hypot(cand_x - sb["x"], cand_y - sb["y"]) >= 36.0 for sb in state_burgs):
                    bx, by = cand_x, cand_y
                    break
            if bx is None:
                for _ in range(40):
                    tx = rng.uniform(min(xs) + 6, max(xs) - 6)
                    ty = rng.uniform(min(ys) + 6, max(ys) - 6)
                    if MB._point_in_poly(tx, ty, poly_pts) and all(
                        math.hypot(tx - sb["x"], ty - sb["y"]) >= 36.0 for sb in state_burgs
                    ):
                        bx, by = round(tx, 1), round(ty, 1)
                        break
            if bx is None:
                break
            edge_d = MB._dist_to_poly_edge(bx, by, poly_pts)
            is_port = bool(reg["coast"] and edge_d <= 26.0)
            state_burgs.append(dict(
                id=len(burgs_out) + len(state_burgs) + 1,
                uk=MB._random_city_name(rng),
                state=sid,
                x=bx,
                y=by,
                pop=round(rng.uniform(4.0, 15.0), 1),
                capital=False,
                port=is_port,
                ocr_matched=False,
            ))

        burgs_out.extend(state_burgs)

    return dict(
        world_name=world_name,
        width=target_w,
        height=target_h,
        year=year,
        era=era,
        seed=seed,
        bg_image=bg_filename,
        states=states_out,
        burgs=burgs_out,
        custom_geo=dict(
            land=land_polys,
            lakes=lake_polys,
            rivers=river_lines,
        ),
        stats=dict(
            ocr_words=len(ocr_items),
            states_count=len(states_out),
            burgs_count=len(burgs_out),
            land_polys=len(land_polys),
            lakes_count=len(lake_polys),
            rivers_count=len(river_lines),
        ),
    )


def finalize_image_world(draft, maps_dir=None):
    """Перетворює перевірену чернетку зі скріна на повноцінний відкалібрований світ."""
    if not isinstance(draft, dict):
        raise ValueError("Чернетка карти має бути JSON-об'єктом")

    world_name = str(draft.get("world_name") or "Світ зі скріна").strip() or "Світ зі скріна"
    width = MB._safe_int(draft.get("width"), 1652, 400, 4000)
    height = MB._safe_int(draft.get("height"), 924, 300, 3000)
    seed = MB._safe_int(draft.get("seed"), 42, -999999, 999999)
    year = MB._safe_int(draft.get("year"), 1000, -50000, 50000)
    era = str(draft.get("era") or LD.ERA_SHORT).strip() or LD.ERA_SHORT
    bg_image = str(draft.get("bg_image") or "").strip()

    raw_states = [s for s in (draft.get("states") or []) if isinstance(s, dict)]
    if not raw_states:
        raise ValueError("У чернетці має бути хоча б одна держава")

    # Обробка merge_into (об'єднання уламків країн)
    merge_map = {}
    by_id = {MB._safe_int(s.get("id"), -1): s for s in raw_states}
    for sid, s in by_id.items():
        tgt = MB._safe_int(s.get("merge_into"), -1)
        if tgt in by_id and tgt != sid:
            merge_map[sid] = tgt

    def resolve_sid(sid):
        seen = set()
        cur = sid
        while cur in merge_map and cur not in seen:
            seen.add(cur)
            cur = merge_map[cur]
        return cur

    kept_states = [s for sid, s in by_id.items() if sid > 0 and sid not in merge_map]
    if not kept_states:
        raise ValueError("Після об'єднання не залишилося жодної активної держави")

    sid_remap = {}
    state_polys = collections.defaultdict(list)
    states_fmg = [{"i": 0, "name": "Neutrals", "fullName": "Neutrals", "form": "Lands", "color": "#808080"}]
    cultures = [{"i": 0, "name": "Wildlands", "type": "Generic"}, {"i": 1, "name": "Wildlands", "type": "Generic"}]
    rng = random.Random(seed)

    state_meta_uk = {}
    for new_sid, st in enumerate(kept_states, 1):
        old_sid = MB._safe_int(st.get("id"), new_sid)
        sid_remap[old_sid] = new_sid
        uk_name = str(st.get("uk") or st.get("name") or f"Держава #{new_sid}").strip()
        gov_text = str(st.get("gov_text") or "Королівство").strip()
        color = str(st.get("color") or MB.STATE_COLORS[(new_sid - 1) % len(MB.STATE_COLORS)]).strip()
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            color = MB.STATE_COLORS[(new_sid - 1) % len(MB.STATE_COLORS)]
        state_meta_uk[new_sid] = dict(uk=uk_name, gov=gov_text)
        states_fmg.append({
            "i": new_sid,
            "name": uk_name,
            "fullName": uk_name,
            "form": str(st.get("form") or "Kingdom"),
            "color": color,
            "culture": 1,
            "capital": 0,
            "neighbors": [],
            "diplomacy": ["x"] * (len(kept_states) + 1),
            "rural": round(max(20.0, MB._safe_float(st.get("area_pct"), 10.0) * 6.0), 1),
            "urban": round(max(10.0, MB._safe_float(st.get("area_pct"), 10.0) * 2.5), 1),
            "treasury": round(rng.uniform(300, 800), 1),
        })

    for old_sid, st in by_id.items():
        final_old = resolve_sid(old_sid)
        if final_old in sid_remap:
            new_sid = sid_remap[final_old]
            poly = MB._normalize_poly_item(st.get("polygon"), True)
            if poly:
                state_polys[str(new_sid)].append(poly)

    # Міста та провінції
    raw_burgs = [b for b in (draft.get("burgs") or []) if isinstance(b, dict)]
    burgs_fmg = [{}]
    provs_fmg = [0]
    burg_uk_map = {}

    by_new_state = collections.defaultdict(list)
    for b in raw_burgs:
        orig_sid = resolve_sid(MB._safe_int(b.get("state"), -1))
        if orig_sid not in sid_remap:
            continue
        by_new_state[sid_remap[orig_sid]].append(b)

    for new_sid in range(1, len(kept_states) + 1):
        s_burgs = by_new_state.get(new_sid) or []
        if not s_burgs:
            st_src = kept_states[new_sid - 1]
            s_burgs = [dict(
                uk=MB._random_city_name(rng),
                x=MB._safe_float(st_src.get("cx"), width * 0.5),
                y=MB._safe_float(st_src.get("cy"), height * 0.5),
                pop=20.0,
                capital=True,
                port=bool(st_src.get("coast")),
            )]
        if not any(bool(x.get("capital")) for x in s_burgs):
            s_burgs[0]["capital"] = True

        pid = len(provs_fmg)
        st_color = states_fmg[new_sid]["color"]
        prov_burgs = []
        cap_bid = None
        for b in s_burgs:
            bid = len(burgs_fmg)
            bx = round(MB._safe_float(b.get("x"), width * 0.5, 5.0, width - 5.0), 1)
            by = round(MB._safe_float(b.get("y"), height * 0.5, 5.0, height - 5.0), 1)
            pop_k = round(MB._safe_float(b.get("pop"), 10.0, 0.5, 5000.0), 2)
            is_cap = bool(b.get("capital")) and cap_bid is None
            if is_cap:
                cap_bid = bid
            uk_b = str(b.get("uk") or MB._random_city_name(rng)).strip()
            burg_uk_map[bid] = uk_b
            prov_burgs.append(bid)
            burgs_fmg.append({
                "i": bid, "name": uk_b, "state": new_sid, "province": pid,
                "culture": 1, "feature": 1, "x": bx, "y": by,
                "capital": 1 if is_cap else 0, "port": 1 if b.get("port") else 0,
                "population": pop_k, "walls": 1 if (is_cap or pop_k >= 10.0) else 0,
                "citadel": 1 if is_cap else 0, "temple": 1, "plaza": 1,
            })
        states_fmg[new_sid]["capital"] = cap_bid or prov_burgs[0]
        cap_name = burg_uk_map.get(states_fmg[new_sid]["capital"], states_fmg[new_sid]["name"])
        provs_fmg.append({
            "i": pid, "name": f"Столична земля {cap_name}", "fullName": f"Провінція {cap_name}",
            "form": "Столичний округ", "state": new_sid,
            "center": states_fmg[new_sid]["capital"], "burg": states_fmg[new_sid]["capital"],
            "color": st_color, "burgs": prov_burgs,
        })

    # Синтетичні клітинки для біомів по широті (як у процедурних картах)
    c_biome, c_state, c_culture, c_burg, c_prov = [], [], [], [], []
    lat_n, lat_s = 55.0, -25.0
    for b in burgs_fmg[1:]:
        norm_y = b["y"] / max(height, 1)
        abs_lat = abs(lat_n - (lat_n - lat_s) * norm_y)
        bi = 8 if abs_lat > 52 else (7 if abs_lat < 18 else rng.choice([4, 5, 6]))
        for _ in range(4):
            c_biome.append(bi)
            c_state.append(b["state"])
            c_culture.append(1)
            c_burg.append(b["i"])
            c_prov.append(b["province"])

    cgeo_in = draft.get("custom_geo") if isinstance(draft.get("custom_geo"), dict) else {}
    custom_geo = {
        "land": [p for p in (MB._normalize_poly_item(x, True) for x in (cgeo_in.get("land") or [])) if p],
        "lakes": [p for p in (MB._normalize_poly_item(x, True) for x in (cgeo_in.get("lakes") or [])) if p],
        "rivers": [p for p in (MB._normalize_poly_item(x, False) for x in (cgeo_in.get("rivers") or [])) if p],
        "state_polys": dict(state_polys),
    }

    fmg_doc = {
        "info": {
            "version": "feria-image-1.0",
            "mapName": world_name,
            "width": width,
            "height": height,
            "seed": str(seed),
            "exportedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        },
        "settings": {
            "mapName": world_name, "width": width, "height": height,
            "distanceUnit": "km", "distanceScale": 3.0,
            "mapCoordinates": {"latN": lat_n, "latS": lat_s},
        },
        "mapCoordinates": {"latN": lat_n, "latS": lat_s},
        "pack": {
            "features": [{"i": 0}, {"i": 1, "land": True, "type": "continent", "name": "Материк"}],
            "cultures": cultures,
            "states": states_fmg,
            "burgs": burgs_fmg,
            "religions": [{"i": 0, "name": "No religion"}],
            "provinces": provs_fmg,
            "markers": [],
            "routes": [],
            "cells": {"biome": c_biome, "state": c_state, "culture": c_culture, "burg": c_burg, "province": c_prov},
        },
        "feria_custom_geo": custom_geo,
        "feria_overrides": {
            "states": {str(sid): v for sid, v in state_meta_uk.items()},
            "burgs": {str(bid): {"uk": v} for bid, v in burg_uk_map.items()},
        },
    }

    slug = MB._slugify(world_name)
    saved_path = None
    tmp_path = None
    if maps_dir:
        os.makedirs(maps_dir, exist_ok=True)
        target_path = os.path.join(maps_dir, f"{slug}.json")
        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(fmg_doc, f, ensure_ascii=False, indent=2)
        saved_path = target_path
        imp_path = target_path
    else:
        fd, tmp_path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(fmg_doc, f, ensure_ascii=False)
        imp_path = tmp_path

    try:
        imp = IM.import_map(imp_path)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    world = WG.build_world(imp, seed=seed, overrides=fmg_doc["feria_overrides"], start_year=year, era=era)
    world["custom_geo"] = copy.deepcopy(custom_geo)
    meta = world.setdefault("meta", {})
    meta["source_file"] = os.path.basename(saved_path) if saved_path else f"{slug}.json"
    meta["world_name"] = world_name
    meta["is_custom_world"] = True
    meta["template"] = "image"
    meta["map_rev"] = 1
    if bg_image:
        meta["bg_image"] = bg_image

    for sid, st in world["states"].items():
        if sid in state_meta_uk:
            st["uk"] = state_meta_uk[sid]["uk"]
            st["gov_text"] = state_meta_uk[sid]["gov"]

    sim = E.Sim(world, seed=seed)
    WG.calibrate(sim, log=lambda *a, **k: None, warm_iters=10, months_per=2)
    sim.build_runtime()
    sim.refresh_ownership()
    PO._ensure_valid_capitals(sim)
    PO.refresh_neighbors(sim)
    return sim, saved_path
