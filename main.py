import os, logging
import numpy as np
import dearpygui.dearpygui as dpg
from PIL import Image

# ---------------- ПАРАМЕТРЫ / КОНСТАНТЫ ----------------
IMG_SIZE = int(512*1.5)
INITIAL_WAVELENGTH_NM = 632.0      # нм
INITIAL_R_M = 20.0                 # В МЕТРАХ (внутренний параметр)
SCALE_M = 0.013                    # половина изображения = 13 мм
DIVISION_VAL_M = 4e-4              # 0.00004

# ------------------ ПАРАМЕТРЫ МЕТОДИЧКИ ----------------
MANUAL_COUNT = 7
MANUAL_BASENAME = "manual"
MANUAL_WIN_W = 520
MANUAL_WIN_H = 690

# ------------------ ПРЕДОПРЕДЕЛЁННЫЕ УСТАНОВКИ ----------------
INSTALLATIONS = [
    ("Установка 1", 550.0, INITIAL_R_M),
    ("Установка 2", 632.8, INITIAL_R_M + 10),
    ("Установка 3", 488.0, INITIAL_R_M + 15),
    ("Установка 4", 532.0, INITIAL_R_M + 25),
    ("Установка 5", 405.0, INITIAL_R_M + 30),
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
def complementary_rgb(rgb_tuple):
    if not isinstance(rgb_tuple, tuple) or len(rgb_tuple) != 3:
        raise ValueError("Входные данные должны быть кортежем из 3 чисел (R, G, B).")
    
    R, G, B = rgb_tuple
    
    # Комплементарный цвет находится путем вычитания каждого компонента из 1.0
    R_comp = 1.0 - R
    G_comp = 1.0 - G
    B_comp = 1.0 - B
    
    return R_comp, G_comp, B_comp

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
    center_offset_m=(0, 0),  # (x_offset, y_offset) в метрах
    squash_factors=(1, 1),   # (u_squash, v_squash)
    rotation_deg=0.0,             # Угол поворота осей сжатия
    tilt_deg=0.0,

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


    tilt_rad = np.deg2rad(tilt_deg)
    height_variation = v_squashed * np.tan(tilt_rad)

    egg_factor = 10 # формы яйца

    u_asymmetric = (1.1 + egg_factor * np.tanh(u_squashed*2)) * u_squashed

    # 6. Рассчитываем эффективный квадрат радиуса в этой искаженной системе
    # r_eff^2 = u_squashed^2 + v_squashed^2

    r_sq_effective = (u_asymmetric)**2 + (v_squashed)**2 + height_variation**2

    # 7. Расчет фазы теперь использует r_sq_effective вместо (r*r)
    phase = (np.pi * r_sq_effective) / (wavelength_m * R_m)
    intensity = np.sin(phase) ** 2

    min_brightness = 0.5
    intensity = min_brightness + (1 - min_brightness) * (intensity)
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
    rgba[..., 3] = alpha * (0.3 + 0.7 * intensity)
    
    return rgba

# def draw_cross_on_rgba(rgba, color=(1, 0, 0), thickness_px=3):
#     """
#     Рисует крест (центральные оси) на RGBA float32-массиве (0..1).
#     Цвет непрозрачный, альфа не трогается.
#     """
#     h, w, _ = rgba.shape
#     cx = w // 2
#     cy = h // 2
#     cr, cg, cb = color
#     half = thickness_px // 2

#     # Горизонтальная линия
#     rgba[cy - half:cy - half + thickness_px, :, 0] = cr
#     rgba[cy - half:cy - half + thickness_px, :, 1] = cg
#     rgba[cy - half:cy - half + thickness_px, :, 2] = cb

#     # Вертикальная линия
#     rgba[:, cx - half:cx - half + thickness_px, 0] = cr
#     rgba[:, cx - half:cx - half + thickness_px, 1] = cg
#     rgba[:, cx - half:cx - half + thickness_px, 2] = cb

#     return rgba

def draw_cross_on_rgba(rgba, color=(1, 0, 0), thickness_px=3, tick_step_m=0.00009, scale_m=SCALE_M, tick_size_px=8):
    """
    Рисует крест (центральные оси) и отметки (тики) на RGBA float32-массиве (0..1).
    Цена деления определяется параметром tick_step_m.
    """
    h, w, _ = rgba.shape
    cx = w // 2
    cy = h // 2
    cr, cg, cb = color
    half_thickness = thickness_px // 2

    # --- 1. Отрисовка Центральных Осей (как было) ---

    # Горизонтальная линия
    rgba[cy - half_thickness:cy - half_thickness + thickness_px, :, 0] = cr
    rgba[cy - half_thickness:cy - half_thickness + thickness_px, :, 1] = cg
    rgba[cy - half_thickness:cy - half_thickness + thickness_px, :, 2] = cb

    # Вертикальная линия
    rgba[:, cx - half_thickness:cx - half_thickness + thickness_px, 0] = cr
    rgba[:, cx - half_thickness:cx - half_thickness + thickness_px, 1] = cg
    rgba[:, cx - half_thickness:cx - half_thickness + thickness_px, 2] = cb

    # --- 2. Отрисовка Отметок (Тиков) ---

    # Расчет пикселей на метр для половины изображения:
    # Scale_m метров (половина) = cx (половина) пикселей
    # pix_per_m = cx / scale_m
    pix_per_m = cx / scale_m
    
    # Расстояние между тиками в пикселях
    tick_step_px = int(tick_step_m * pix_per_m)
    
    # Чтобы отметки были хорошо видны, убедимся, что шаг в пикселях достаточно большой
    if tick_step_px < 10:
        # Можно вывести предупреждение или увеличить шаг программно
        logging.warning("Tick step is too small for the scale, ticks might overlap.")
        
    # Рассчитываем количество тиков от центра до края
    num_ticks = cx // tick_step_px

    # Расчет полудлины тика
    tick_half = tick_size_px // 2

    for i in range(1, num_ticks + 1):
        # Позиции тиков относительно центра
        pos_px = i * tick_step_px

        # --- Тики на горизонтальной оси (X) ---
        
        # Левый тик
        x_left = cx - pos_px
        if 0 <= x_left < w:
            # Отрисовываем вертикальную линию
            rgba[cy - tick_half:cy + tick_half + 1, x_left - half_thickness:x_left - half_thickness + thickness_px, :3] = color

        # Правый тик
        x_right = cx + pos_px
        if 0 <= x_right < w:
            # Отрисовываем вертикальную линию
            rgba[cy - tick_half:cy + tick_half + 1, x_right - half_thickness:x_right - half_thickness + thickness_px, :3] = color

        # --- Тики на вертикальной оси (Y) ---
        
        # Верхний тик
        y_top = cy - pos_px
        if 0 <= y_top < h:
            # Отрисовываем горизонтальную линию
            rgba[y_top - half_thickness:y_top - half_thickness + thickness_px, cx - tick_half:cx + tick_half + 1, :3] = color

        # Нижний тик
        y_bottom = cy + pos_px
        if 0 <= y_bottom < h:
            # Отрисовываем горизонтальную линию
            rgba[y_bottom - half_thickness:y_bottom - half_thickness + thickness_px, cx - tick_half:cx + tick_half + 1, :3] = color

    return rgba



def on_resize():
    try:
        match RESIZE_WINDOW_LABEL.state:
            case "simulation_window":
                h = w = dpg.get_viewport_height()//1.5
                dpg.configure_item("rings_image", height=h, width=w)
            case _:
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
def update_texture():
    # wavelength_nm = dpg.get_value("slider_wavelength")
    wavelength_nm = state["current_wavelength"]

    # Радиус берём из СОСТОЯНИЯ, не из GUI!
    R_m = state["current_radius_cm"]
    wavelength_m = wavelength_nm * 1e-9
    # R_m = R_cm / 100.0

    rgba = generate_newton_rings_rgba(IMG_SIZE, wavelength_m, R_m, SCALE_M, wavelength_nm)

    color = complementary_rgb(wavelength_to_rgb(wavelength_nm))

    rgba = draw_cross_on_rgba(rgba=rgba, color=color, tick_step_m=DIVISION_VAL_M, thickness_px=3, tick_size_px=8)
    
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
    # dpg.set_value("slider_wavelength", wl)
    dpg.set_value("wavelen_label", f"Длина волны: {int(wl)} нм")
    dpg.set_value("inst_name", name)
    update_texture()
    state["page_index"] = 0
    show_manual_page()
    # Переключаем окно
    dpg.hide_item("main_menu_window")
    dpg.hide_item("installation_selection_window")
    dpg.show_item("simulation_window")
    RESIZE_WINDOW_LABEL.state = "simulation_window"
    on_resize()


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
    with dpg.child_window(label="Симуляция колец Ньютона", tag="simulation_window", show=False):
        if default_font:
            dpg.bind_font(default_font)

        with dpg.group(horizontal=True):
            # Левая панель
            with dpg.group():
                with dpg.group(horizontal=True):
                    dpg.add_text("Параметры:")
                    dpg.add_text(INSTALLATIONS[0][0], tag="inst_name")
                dpg.add_text(f"Длина волны: {int(state['current_wavelength'])} нм", tag="wavelen_label")
                dpg.add_text(f"Цена деления: {DIVISION_VAL_M * 1000:.1f} мм")
                dpg.add_separator()
                dpg.add_spacer(height=10)
                
                dpg.add_image("rings_texture", tag="rings_image")

                dpg.add_spacer(height=10)
                
                dpg.add_button(label="Назад к выбору", width=200, callback=show_installation_selection)

            # Правая панель — методичка
            with dpg.child_window(tag="manual_child", width=MANUAL_WIN_W, height=MANUAL_WIN_H, show=False):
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

dpg.create_viewport(title="Newton Rings Lab", width = 1920, min_width=700, height=1080, min_height=800)
dpg.setup_dearpygui()

dpg.set_viewport_resize_callback(on_resize)
dpg.set_frame_callback(3, on_resize)


dpg.show_viewport()
dpg.set_primary_window("primary_window", True)
dpg.start_dearpygui()
dpg.destroy_context()