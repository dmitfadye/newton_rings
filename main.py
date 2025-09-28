import numpy as np
import dearpygui.dearpygui as dpg

# Параметры изображения
IMG_SIZE = 512
INITIAL_WAVELENGTH_NM = 550.0
INITIAL_R_CM = 38.0
SCALE_M = 0.0015  # половина изображения = 1 см

def wavelength_to_rgb(wavelength, gamma=0.8):
    """
    Конвертирует длину волны (в нм) в RGB кортеж (0.0-1.0).
    Диапазон: 380nm - 780nm
    """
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

    # Интенсивность для краёв спектра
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

def update_texture():
    wavelength_nm = dpg.get_value("slider_wavelength")
    R_cm = dpg.get_value("slider_radius")
    wavelength_m = wavelength_nm * 1e-9
    R_m = R_cm / 100.0
    rgba = generate_newton_rings_rgba(IMG_SIZE, wavelength_m, R_m, SCALE_M, wavelength_nm)
    dpg.set_value("rings_texture", rgba.ravel())

dpg.create_context()

# ✅ Подключаем Arial с кириллицей
with dpg.font_registry():
    with dpg.font(r"C:\Windows\Fonts\Arial.ttf", 18, default_font=True) as default_font:
        dpg.add_font_range_hint(dpg.mvFontRangeHint_Cyrillic)

# ✅ Инициализируем текстуру, используя ГЛОБАЛЬНЫЕ переменные (до создания слайдеров!)
with dpg.texture_registry():
    wavelength_m = INITIAL_WAVELENGTH_NM * 1e-9
    R_m = INITIAL_R_CM / 100.0
    initial_rgba = generate_newton_rings_rgba(IMG_SIZE, wavelength_m, R_m, SCALE_M, INITIAL_WAVELENGTH_NM)
    dpg.add_dynamic_texture(IMG_SIZE, IMG_SIZE, initial_rgba.ravel(), tag="rings_texture")


# ✅ Создаём UI — теперь слайдеры существуют, и update_texture() может их читать
with dpg.window(label="Симуляция колец Ньютона", tag="Window", width=700, height=800):
    dpg.bind_font(default_font)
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

dpg.create_viewport(title="Python", width=640, height=760)
dpg.setup_dearpygui()
dpg.show_viewport()
dpg.set_primary_window("Window", True)
dpg.start_dearpygui()
dpg.destroy_context()
