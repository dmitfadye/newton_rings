import os, logging
import numpy as np
import dearpygui.dearpygui as dpg
from PIL import Image

# ---------------- ПАРАМЕТРЫ / КОНСТАНТЫ ----------------
IMG_SIZE = 512
INITIAL_WAVELENGTH_NM = 632.0       # нм
INITIAL_R_CM = 20.0                 # см (внутренний параметр)
SCALE_M = 0.0013                    # половина изображения = 1.3 мм

# ------------------ ПАРАМЕТРЫ МЕТОДИЧКИ ----------------
MANUAL_COUNT = 7
MANUAL_BASENAME = "manual"
MANUAL_WIN_W = 520
MANUAL_WIN_H = 690

# ------------------ ПРЕДОПРЕДЕЛЁННЫЕ УСТАНОВКИ ----------------
INSTALLATIONS = [
    ("Установка 1", 550.0, INITIAL_R_CM),
    ("Установка 2", 632.8, INITIAL_R_CM + 10),
    ("Установка 3", 488.0, INITIAL_R_CM + 15),
    ("Установка 4", 532.0, INITIAL_R_CM + 25),
    ("Установка 5", 405.0, INITIAL_R_CM + 30),
]

# ----------------------- ГЛОБАЛЬНОЕ СОСТОЯНИЕ ----------------
state = {
    "page_index": 0,
    "current_wavelength": INSTALLATIONS[0][1],
    "current_radius_cm": INSTALLATIONS[0][2],  # скрыт от пользователя
}

class GlobalState:
    def __init__(self):
        self.state = "main_menu_window"

RESIZE_WINDOW_LABEL = GlobalState()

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


def generate_newton_rings_rgba(
    size, wavelength_m, R_m, scale_m, wavelength_nm,
    edge_width_px=1.5,
    center_offset_m=(0.0013*0.3, 0.0013*0.3),  # (x_offset, y_offset) в метрах
    squash_factors=(1.0, 1.0),   # (u_squash, v_squash)
    rotation_deg=0.0             # Угол поворота осей сжатия
):
    """
    Генерирует искаженные кольца Ньютона (эффект косого падения).
    """
    y, x = np.indices((size, size), dtype=np.float32)
    
    # Центр изображения в пикселях (для альфа-маски и масштабирования)
    cx_img = (size - 1) / 2.0
    cy_img = (size - 1) / 2.0
    
    # 1. Рассчитываем базовые физические координаты (относительно центра)
    # (x - cx) / cx * scale_m  -> дает dx в метрах
    dx_base = (x - cx_img) / cx_img * scale_m
    dy_base = (y - cy_img) / cy_img * scale_m

    # 2. Получаем параметры искажения
    offset_x_m, offset_y_m = center_offset_m
    squash_u, squash_v = squash_factors
    angle_rad = np.deg2rad(rotation_deg)
    cos_a = np.cos(angle_rad)
    sin_a = np.sin(angle_rad)

    # 3. Применяем смещение (переходим в систему координат со смещенным центром)
    dx_shifted = dx_base - offset_x_m
    dy_shifted = dy_base - offset_y_m

    # 4. Поворачиваем систему координат, чтобы оси совпали с осями сжатия
    # u - новая "x", v - новая "y"
    u = dx_shifted * cos_a + dy_shifted * sin_a
    v = -dx_shifted * sin_a + dy_shifted * cos_a

    # 5. Применяем сжатие/растяжение
    u_squashed = u * squash_u
    v_squashed = v * squash_v

    # 6. Рассчитываем эффективный квадрат радиуса в этой искаженной системе
    # r_eff^2 = u_squashed^2 + v_squashed^2
    r_sq_effective = u_squashed**2 + v_squashed**2

    # 7. Расчет фазы теперь использует r_sq_effective вместо (r*r)
    phase = (np.pi * r_sq_effective) / (wavelength_m * R_m)
    intensity = np.sin(phase) ** 2

    # --- Остальная часть функции (цвет и альфа-канал) остается без изменений ---
    
    R_color, G_color, B_color = wavelength_to_rgb(wavelength_nm)
    
    rgba = np.empty((size, size, 4), dtype=np.float32)
    rgba[..., 0] = intensity * R_color
    rgba[..., 1] = intensity * G_color
    rgba[..., 2] = intensity * B_color
    
    # Альфа-канал по-прежнему привязан к ЦЕНТРУ ИЗОБРАЖЕНИЯ (cx_img, cy_img),
    # чтобы создать круглый вырез.
    radius_px = (size - 1) / 2.0
    dist_px = np.sqrt((x - cx_img)**2 + (y - cy_img)**2)
    outer = radius_px
    inner = radius_px - edge_width_px
    
    alpha = np.ones_like(dist_px)
    mask_transition = (dist_px >= inner) & (dist_px <= outer)
    
    if edge_width_px > 0:
        alpha[mask_transition] = 1.0 - (dist_px[mask_transition] - inner) / edge_width_px
        
    alpha[dist_px > outer] = 0.0
    rgba[..., 3] = alpha
    
    return rgba

def on_resize():
    try:
        window_width = dpg.get_item_width("primary_window")
        window_height = dpg.get_item_height("primary_window")
        
        win_label = RESIZE_WINDOW_LABEL.state

        # Размеры виджета
        widget_width = dpg.get_item_width(win_label)
        widget_height = dpg.get_item_height(win_label)
        
        # Координаты для центрирования
        x = (window_width - widget_width) // 2
        y = (window_height - widget_height) // 2
        
        # Устанавливаем позицию
        dpg.set_item_pos(win_label, [x, y])
    except Exception as e:
        logging.warning(f"on_resize: ошибка центрирования - {e}", exc_info=True)


# ----------------------- МЕТОДИЧКА ----------------
manual_infos = []

def add_png_as_texture(path, tag):
    try:
        img = Image.open(path).convert("RGBA")
        w, h = img.size
        arr = np.array(img, dtype=np.uint8)
        data = (arr.astype(np.float32) / 255.0).ravel().tolist()
        dpg.add_static_texture(w, h, data, tag=tag)
        return w, h
    except Exception:
        w, h = 800, 1130
        white = [1.0] * (w * h * 4)
        dpg.add_static_texture(w, h, white, tag=tag)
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


def next_page(sender, app_data):
    if state["page_index"] < len(manual_infos) - 1:
        state["page_index"] += 1
        show_manual_page()


def prev_page(sender, app_data):
    if state["page_index"] > 0:
        state["page_index"] -= 1
        show_manual_page()


# ----------------------- ОБНОВЛЕНИЕ ТЕКСТУРЫ ----------------
def update_texture(sender=None, app_data=None):
    wavelength_nm = dpg.get_value("slider_wavelength")
    # Радиус берём из СОСТОЯНИЯ, не из GUI!
    R_cm = state["current_radius_cm"]
    wavelength_m = wavelength_nm * 1e-9
    R_m = R_cm / 100.0
    rgba = generate_newton_rings_rgba(IMG_SIZE, wavelength_m, R_m, SCALE_M, wavelength_nm)
    dpg.set_value("rings_texture", rgba.ravel())
    # Обновляем текущую длину волны в состоянии
    state["current_wavelength"] = wavelength_nm


# ----------------------- НАВИГАЦИЯ ----------------
def show_main_menu():
    dpg.hide_item("installation_selection_window")
    dpg.hide_item("simulation_window")
    RESIZE_WINDOW_LABEL.state = "main_menu_window"
    dpg.show_item("main_menu_window")
    on_resize()


def show_installation_selection():
    dpg.hide_item("main_menu_window")
    dpg.hide_item("simulation_window")
    RESIZE_WINDOW_LABEL.state = "installation_selection_window"
    dpg.show_item("installation_selection_window")
    on_resize()


def start_simulation(sender, app_data, user_data):
    inst_index = user_data
    if not (0 <= inst_index < len(INSTALLATIONS)):
        return
    name, wl, R = INSTALLATIONS[inst_index]
    state["current_wavelength"] = wl
    state["current_radius_cm"] = R
    # Обновляем GUI
    dpg.set_value("slider_wavelength", wl)
    update_texture()
    state["page_index"] = 0
    show_manual_page()
    # Переключаем окно
    dpg.hide_item("main_menu_window")
    dpg.hide_item("installation_selection_window")
    dpg.show_item("simulation_window")


# ----------------------- GUI ИНИЦИАЛИЗАЦИЯ ----------------
dpg.create_context()

# Шрифт
default_font = None
big_font = None
with dpg.font_registry():
    try:
        default_font = dpg.add_font(r".\\fonts\\arial.ttf", 18)
        big_font = dpg.add_font(r".\\fonts\\arial.ttf", 36)
        dpg.add_font_range_hint(dpg.mvFontRangeHint_Cyrillic, parent=default_font)
        dpg.add_font_range_hint(dpg.mvFontRangeHint_Cyrillic, parent=big_font)
    except Exception:
        try:
            default_font = dpg.add_font(r"C:\\Windows\\Fonts\\Arial.ttf", 18)
            big_font = dpg.add_font(r"C:\\Windows\\Fonts\\Arial.ttf", 36)
            dpg.add_font_range_hint(dpg.mvFontRangeHint_Cyrillic, parent=default_font)
            dpg.add_font_range_hint(dpg.mvFontRangeHint_Cyrillic, parent=big_font)
        except Exception:
            pass

# Текстуры
with dpg.texture_registry():
    # Начальная текстура — первая установка
    wl0, R0 = INSTALLATIONS[0][1], INSTALLATIONS[0][2]
    initial_rgba = generate_newton_rings_rgba(
        IMG_SIZE, wl0 * 1e-9, R0 / 100.0, SCALE_M, wl0
    )
    dpg.add_dynamic_texture(IMG_SIZE, IMG_SIZE, initial_rgba.ravel(), tag="rings_texture")

    # Методичка
    script_dir = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
    photo_dir = os.path.join(script_dir, "Photo")
    for i in range(1, MANUAL_COUNT + 1):
        fname = f"{MANUAL_BASENAME}_{i}.png"
        path = os.path.join(photo_dir, fname)
        tag = f"manual_tex_{i-1}"
        w, h = add_png_as_texture(path, tag)
        manual_infos.append({"tag": tag, "width": w, "height": h})

    if not manual_infos:
        w, h = 800, 1130
        white = [1.0] * (w * h * 4)
        dpg.add_static_texture(w, h, white, tag="manual_tex_0")
        manual_infos.append({"tag": "manual_tex_0", "width": w, "height": h})


# ----------------------- ОКНА ----------------

with dpg.window(label="Primary", tag="primary_window", width=700, height=800):
    # Главное меню
    with dpg.child_window(label="Кольца Ньютона", tag="main_menu_window", width=600, height=700):
        if default_font:
            dpg.bind_font(default_font)

        dpg.add_spacer(height=140)
        dpg.add_text(default_value="Лабораторная работа\n     Кольца Ньютона", tag="lab_label", indent=140)
        dpg.bind_item_font(item="lab_label", font=big_font)

        
        dpg.add_button(label="Начать", width=200, height=50, callback=show_installation_selection, pos=(200, 300))
        dpg.add_button(label="Выход", width=200, height=50, callback=lambda: dpg.stop_dearpygui(), pos=(200, 400))

    # Выбор установки
    with dpg.child_window(label="Выбор установки", tag="installation_selection_window", width=600, height=700, show=False):
        if default_font:
            dpg.bind_font(default_font)
        dpg.add_text("Выберите вариант установки:", pos=(200, 150))
        for i, (name, wl, R) in enumerate(INSTALLATIONS):
            dpg.add_button(
                label=name,
                width=200,
                height=40,
                callback=start_simulation,
                user_data=i,
                pos=(200, 220 + i * 60)
            )
        dpg.add_button(label="Назад", width=200, height=40, callback=show_main_menu, pos=(200, 600))

    # Основное окно симуляции (БЕЗ слайдера радиуса!)
    with dpg.child_window(label="Симуляция колец Ньютона", tag="simulation_window", width=1000, height=800, show=False):
        if default_font:
            dpg.bind_font(default_font)

        with dpg.group(horizontal=True):
            # Левая панель
            with dpg.group():
                dpg.add_text("Параметры:")
                dpg.add_slider_int(
                    label="Длина волны (нм)",
                    default_value=state["current_wavelength"],
                    min_value=380,
                    max_value=700,
                    tag="slider_wavelength",
                    callback=update_texture,
                    width=300
                )
                dpg.add_separator()
                dpg.add_text(f"Масштаб: половина изображения = {SCALE_M * 1000:.1f} мм")
                dpg.add_spacer(height=10)
                dpg.add_image("rings_texture")
                dpg.add_spacer(height=10)
                dpg.add_button(label="Назад к выбору", width=200, callback=show_installation_selection)

            # Правая панель — методичка
            with dpg.child_window(tag="manual_child", width=MANUAL_WIN_W, height=MANUAL_WIN_H):
                first = manual_infos[0]
                dpg.add_image(first["tag"], tag="manual_image", width=first["width"], height=first["height"])
                dpg.add_spacer(height=8)
                with dpg.group(horizontal=True):
                    dpg.add_button(label="Назад", width=100, callback=prev_page)
                    dpg.add_button(label="Вперёд", width=100, callback=next_page)
                    dpg.add_text("", tag="page_indicator")

# Обработчик масштабирования методички
with dpg.item_handler_registry(tag="manual_resize_handler"):
    dpg.add_item_resize_handler(callback=lambda: show_manual_page())
dpg.bind_item_handler_registry("manual_child", "manual_resize_handler")

# ---------------- ЗАПУСК ----------------

dpg.create_viewport(title="Newton Rings Lab", width = 720, min_width=700, height=820, min_height=800)
dpg.setup_dearpygui()

dpg.set_viewport_resize_callback(on_resize)
dpg.set_frame_callback(3, on_resize)


dpg.show_viewport()
dpg.set_primary_window("primary_window", True)
dpg.start_dearpygui()
dpg.destroy_context()