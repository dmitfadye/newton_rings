import numpy as np
import dearpygui.dearpygui as dpg

# Параметры изображения
IMG_SIZE = 512
INITIAL_WAVELENGTH_NM = 632
INITIAL_R_CM = 38.0
SCALE_M = 0.0013  # половина изображения = 13 мм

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


def generate_newton_rings_rgba(size, wavelength_m, R_m, scale_m, wavelength_nm, edge_width_px=1.5):
    y, x = np.indices((size, size), dtype=np.float32)
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    dx = (x - cx) / cx * scale_m
    dy = (y - cy) / cy * scale_m
    r = np.sqrt(dx * dx + dy * dy)
    phase = (np.pi * r * r) / (wavelength_m * R_m)
    intensity = np.sin(phase) ** 2
    R_color, G_color, B_color = wavelength_to_rgb(wavelength_nm)
    rgba = np.empty((size, size, 4), dtype=np.float32)
    rgba[..., 0] = intensity * R_color
    rgba[..., 1] = intensity * G_color
    rgba[..., 2] = intensity * B_color
    radius_px = (size - 1) / 2.0
    dist_px = np.sqrt((x - cx)**2 + (y - cy)**2)
    outer = radius_px
    inner = radius_px - edge_width_px
    alpha = np.ones_like(dist_px)
    mask_transition = (dist_px >= inner) & (dist_px <= outer)
    if edge_width_px > 0:
        alpha[mask_transition] = 1.0 - (dist_px[mask_transition] - inner) / edge_width_px
    alpha[dist_px > outer] = 0.0
    rgba[..., 3] = alpha
    return rgba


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

with dpg.font_registry():
    with dpg.font(r".\\fonts\\arial.ttf", 18, default_font=True) as default_font:
        dpg.add_font_range_hint(dpg.mvFontRangeHint_Cyrillic)

with dpg.texture_registry():
    wavelength_m = INITIAL_WAVELENGTH_NM * 1e-9
    R_m = INITIAL_R_CM / 100.0
    tex = generate_newton_rings_rgba(IMG_SIZE, wavelength_m, R_m, SCALE_M, INITIAL_WAVELENGTH_NM)
    dpg.add_dynamic_texture(IMG_SIZE, IMG_SIZE, tex.ravel().tolist(), tag="rings_texture")


with dpg.window(tag="Primary"):
    with dpg.child_window(label="Симуляция колец Ньютона", tag="experiment", width=512+15, height=690):
        dpg.bind_font(default_font)
        dpg.add_text("Параметры:")
        dpg.add_slider_int(label="Длина волны (нм)", default_value=INITIAL_WAVELENGTH_NM,
                        min_value=380, max_value=700, tag="slider_wavelength", callback=update_texture)
        dpg.add_slider_float(label="Радиус кривизны (см)", default_value=INITIAL_R_CM,
                            min_value=10.0, max_value=50.0, tag="slider_radius", callback=update_texture)
        # dpg.add_separator()
        with dpg.group(horizontal=True):
            dpg.add_button(label="Линейка", callback=toggle_ruler)
            dpg.add_text("выключена", tag="ruler_status")
        #dpg.add_text(f"Статус: {dpg.get_value("ruler_status")}", bullet=True)
        dpg.add_separator()
        dpg.add_text("", tag="ruler_result")

        with dpg.drawlist(width=IMG_SIZE, height=IMG_SIZE, tag="drawlist"):
            dpg.draw_image("rings_texture", (0, 0), (IMG_SIZE, IMG_SIZE))

        with dpg.handler_registry():
            dpg.add_mouse_click_handler(callback=on_click)


dpg.create_viewport(title="Python", width=680, height=880)
dpg.setup_dearpygui()
dpg.show_viewport()
dpg.set_primary_window("Primary", True)
dpg.start_dearpygui()
dpg.destroy_context()
