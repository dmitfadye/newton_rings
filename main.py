import os
import sys
import numpy as np
import dearpygui.dearpygui as dpg

try:
    from PIL import Image
except Exception:
    print("Рекомендуется установить Pillow для загрузки PNG-методички: pip install pillow")

# ---------------- ПАРАМЕТРЫ / КОНСТАНТЫ ----------------
IMG_SIZE = 512
INITIAL_WAVELENGTH_NM = 550.0
INITIAL_WAVELENGTH_NM = 632
INITIAL_R_CM = 38.0
SCALE_M = 0.0015  # половина изображения = 1 см
SCALE_M = 0.0013  # половина изображения = 13 мм

# ------------------ ПАРАМЕТРЫ МЕТОДИЧКИ ----------------
MANUAL_COUNT = 7
MANUAL_BASENAME = "manual"
MANUAL_WIN_W = 520
MANUAL_WIN_H = 690

# ----------------------- ФУНКЦИИ --------------------------------
def wavelength_to_rgb(wavelength, gamma=0.8):
    """
    Конвертирует длину волны (в нм) в RGB кортеж (0.0-1.0).
    Диапазон: 380nm - 780nm
    """
# ----------------------- ФУНКЦИИ --------------------------------
def wavelength_to_rgb(wavelength, gamma=1.5):
    wavelength = float(wavelength)
    if 380 <= wavelength <= 780:
        if wavelength < 440:
            R = -(wavelength - 440.) / (440. - 380.)
            G = 0.0
            B = 1.0
        elif wavelength < 490:
            R = 0.0
            G = (wavelength - 440.) / (490. - 440.)
            B = 1.0
        elif wavelength < 510:
            R = 0.0
            G = 1.0
            B = -(wavelength - 510.) / (510. - 490.)
        elif wavelength < 580:
            R = (wavelength - 510.) / (580. - 510.)
            G = 1.0
            B = 0.0
        elif wavelength < 645:
            R = 1.0
            G = -(wavelength - 645.) / (645. - 580.)
            B = 0.0
        else:
            R = 1.0
            G = 0.0
            B = 0.0
    else:
        R = G = B = 0.0

    if 380 <= wavelength <= 420:
        S = 0.3 + 0.7 * (wavelength - 380) / (420 - 380)
    elif 420 < wavelength <= 700:
        S = 1.0
    elif 700 < wavelength <= 780:
        S = 0.3 + 0.7 * (780 - wavelength) / (780 - 700)
    else:
        S = 0.0

    R = (R * S) ** gamma
    G = (G * S) ** gamma
    B = (B * S) ** gamma

    return R, G, B


import numpy as np

import numpy as np

def generate_newton_rings_rgba(size, wavelength_m, R_m, scale_m, wavelength_nm, edge_width_px=1.5):
    y, x = np.indices((size, size), dtype=np.float32)
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0

    # Физические координаты
    dx = (x - cx) / cx * scale_m
    dy = (y - cy) / cy * scale_m
    r = np.sqrt(dx * dx + dy * dy)

    # Интерференционная интенсивность (тёмный центр)
    phase = (np.pi * r * r) / (wavelength_m * R_m)
    intensity = np.sin(phase) ** 2

    # Цвет по длине волны
    R_color, G_color, B_color = wavelength_to_rgb(wavelength_nm)

    rgba = np.empty((size, size, 4), dtype=np.float32)
    rgba[..., 0] = intensity * R_color
    rgba[..., 1] = intensity * G_color
    rgba[..., 2] = intensity * B_color

    # --- Мягкая круглая маска ---
    radius_px = (size - 1) / 2.0
    dist_px = np.sqrt((x - cx)**2 + (y - cy)**2)

    # Плавный переход в полосе ширины edge_width_px вокруг радиуса
    # Используем smoothstep-подобную функцию
    outer = radius_px
    inner = radius_px - edge_width_px

    # За пределами outer → alpha = 0
    # Внутри inner → alpha = 1
    # Между inner и outer → плавный спад
    alpha = np.ones_like(dist_px)
    mask_transition = (dist_px >= inner) & (dist_px <= outer)
    if edge_width_px > 0:
        alpha[mask_transition] = 1.0 - (dist_px[mask_transition] - inner) / edge_width_px
    alpha[dist_px > outer] = 0.0
    alpha[dist_px < 0] = 1.0  # не нужно, но для надёжности

    rgba[..., 3] = alpha
    return rgba

# Глобальные значения (используются ТОЛЬКО для инициализации!)
wavelength_nm = INITIAL_WAVELENGTH_NM
R_cm = INITIAL_R_CM

# ----------------------- МЕТОДИЧКА: функции и состояние ----------------
manual_infos = []
state = {"page_index": 0}

def add_png_as_texture(path, tag):
    try:
        img = Image.open(path).convert("RGBA")
    except Exception:
        # если не удалось открыть — создаём белую заглушку
        w, h = 800, 1130
        white = [1.0] * (w * h * 4)
        dpg.add_static_texture(w, h, white, tag=tag)
        return w, h

    w, h = img.size
    arr = np.array(img, dtype=np.uint8)
    data = (arr.astype(np.float32) / 255.0).ravel().tolist()
    dpg.add_static_texture(w, h, data, tag=tag)
    return w, h


def show_manual_page():
    idx = state["page_index"]
    info = manual_infos[idx]
    tag = info["tag"]
    tex_w = info["width"]
    tex_h = info["height"]
    win_w = dpg.get_item_width("manual_child")
    win_h = dpg.get_item_height("manual_child")
    pad = 10
    buttons_area_h = 40
    avail_w = win_w - 2 * pad
    avail_h = win_h - 2 * pad - buttons_area_h
    scale = min(avail_w / tex_w, avail_h / tex_h, 1.0)
    display_w = int(tex_w * scale)
    display_h = int(tex_h * scale)
    try:
        dpg.configure_item("manual_image", texture_tag=tag, width=display_w, height=display_h)
    except Exception:
        pass
    dpg.set_value("page_indicator", f"Страница {idx+1} / {len(manual_infos)}")


def next_page(sender=None, app_data=None, user_data=None):
    if state["page_index"] < len(manual_infos) - 1:
        state["page_index"] += 1
        show_manual_page()


def prev_page(sender=None, app_data=None, user_data=None):
    if state["page_index"] > 0:
        state["page_index"] -= 1
        show_manual_page()


# ----------------------- Функция обновления текстуры ----------------
def update_texture():
    wavelength_nm = dpg.get_value("slider_wavelength")
    R_cm = dpg.get_value("slider_radius")
    wavelength_m = wavelength_nm * 1e-9
    R_m = R_cm / 100.0
    rgba = generate_newton_rings_rgba(IMG_SIZE, wavelength_m, R_m, SCALE_M, wavelength_nm)
    dpg.set_value("rings_texture", rgba.ravel())


# ----------------------- ИНСТРУМЕНТ ЛИНЕЙКА -----------------------
ruler_active = False
points = []

def toggle_ruler():
    global ruler_active, points
    ruler_active = not ruler_active
    points = []
    dpg.set_value("ruler_status", "включена" if ruler_active else "выключена")

def on_click(sender, app_data):
    global points
    if not ruler_active:
        return

    x, y = dpg.get_mouse_pos()  # ← безопасный способ для всех версий DPG

    # игнорировать клики вне изображения
    if not (0 <= x <= IMG_SIZE and 0 <= y <= IMG_SIZE):
        return

    points.append((x, y))
    if len(points) == 2:
        x1, y1 = points[0]
        x2, y2 = points[1]
        dx = x2 - x1
        dy = y2 - y1
        dist_px = (dx**2 + dy**2)**0.5
        radius_m = (dist_px / (IMG_SIZE / 2)) * SCALE_M
        dpg.set_value("ruler_result", f"Радиус кольца: {radius_m*10000:.6f} мм")
        points = []
        toggle_ruler()


# ----------------------- GUI --------------------------------
dpg.create_context()

# ✅ Подключаем Arial с кириллицей
with dpg.font_registry():
    try:
        with dpg.font(r".\\fonts\\arial.ttf", 18, default_font=True) as default_font:
            dpg.add_font_range_hint(dpg.mvFontRangeHint_Cyrillic)
    except Exception:
        # если не нашлось — пробуем системный путь
        try:
            with dpg.font(r"C:\\Windows\\Fonts\\Arial.ttf", 18, default_font=True) as default_font:
                dpg.add_font_range_hint(dpg.mvFontRangeHint_Cyrillic)
        except Exception:
            pass

# ✅ Инициализируем текстуру, используя ГЛОБАЛЬНЫЕ переменные (до создания слайдеров!)
with dpg.texture_registry():
    wavelength_m = INITIAL_WAVELENGTH_NM * 1e-9
    R_m = INITIAL_R_CM / 100.0
    initial_rgba = generate_newton_rings_rgba(IMG_SIZE, wavelength_m, R_m, SCALE_M, INITIAL_WAVELENGTH_NM)
    dpg.add_dynamic_texture(IMG_SIZE, IMG_SIZE, initial_rgba.ravel(), tag="rings_texture")

    # ----- Загрузка методички (перенесено из 2-го кода) -----
    script_dir = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
    photo_dir = os.path.join(script_dir, "Photo")  # Папка Photo внутри директории скрипта

    for i in range(1, MANUAL_COUNT + 1):
        fname = f"{MANUAL_BASENAME}_{i}.png"
        path = os.path.join(photo_dir, fname)  # Загружаем из папки Photo
        tag = f"manual_tex_{i-1}"
        if os.path.exists(path):
            w, h = add_png_as_texture(path, tag)
            manual_infos.append({"tag": tag, "width": w, "height": h, "path": path})
        else:
            w, h = 800, 1130
            white = [1.0] * (w * h * 4)
            dpg.add_static_texture(w, h, white, tag=tag)
            manual_infos.append({"tag": tag, "width": w, "height": h, "path": None})

if len(manual_infos) == 0:
    w, h = 800, 1130
    tag = "manual_tex_0"
    white = [1.0] * (w * h * 4)
    dpg.add_static_texture(w, h, white, tag=tag)
    manual_infos.append({"tag": tag, "width": w, "height": h, "path": None})


# ----------------------- ОКНА --------------------------------
with dpg.window(label="Симуляция колец Ньютона", tag="Window", width=700, height=800):
    try:
        dpg.bind_font(default_font)
    except Exception:
        pass
    dpg.add_text("Параметры:")
    dpg.add_slider_int(
        label="Длина волны (нм)",
        default_value=INITIAL_WAVELENGTH_NM,
        min_value=380.0, max_value=700.0,
        tag="slider_wavelength",
        callback=update_texture
    )
    dpg.add_slider_float(
        label="Радиус кривизны (м)",
        default_value=INITIAL_R_CM,
        min_value=1.0, max_value=50.0,
        tag="slider_radius",
        callback=update_texture
    )

    dpg.add_separator()
    dpg.add_text(f"Масштаб: половина изображения = {SCALE_M*1000:.1f} см")
    dpg.add_spacer()
    dpg.add_image("rings_texture")

    # ----- Окно методички -----
    with dpg.child_window(label="Методичка (A4)", tag="manual_child", width=MANUAL_WIN_W, height=MANUAL_WIN_H, no_move=False, no_resize=False):
        first = manual_infos[0]
        tex_w = first["width"]; tex_h = first["height"]
        dpg.add_image(first["tag"], tag="manual_image", width=tex_w, height=tex_h)
        dpg.add_spacer(height=8)
        with dpg.group(horizontal=True):
            dpg.add_button(label="Назад", tag="btn_prev", width=100, callback=prev_page)
            dpg.add_button(label="Вперёд", tag="btn_next", width=100, callback=next_page)
            dpg.add_spacer(width=20)
            dpg.add_text("", tag="page_indicator")

# обработчик изменения размера окна — чтобы методичка масштабировалась
with dpg.item_handler_registry(tag="manual_resize_handler") as handler:
    dpg.add_item_resize_handler(callback=lambda s, a, u: show_manual_page())
dpg.bind_item_handler_registry("manual_child", "manual_resize_handler")

show_manual_page()

# ---------------- Запуск ----------------
dpg.create_viewport(title="Python", width=680, height=760)
try:
    dpg.setup_dearpygui()
    dpg.show_viewport()
    dpg.set_primary_window("Window", True)
    dpg.start_dearpygui()
finally:
    dpg.destroy_context()
