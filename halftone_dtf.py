"""
DTF Halftone Converter
Convierte imágenes a semitonos optimizados para impresión DTF
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os
import math
import threading
from PIL import Image, ImageFilter, ImageEnhance, ImageDraw, ImageOps
import numpy as np


# ─── Paleta de colores ───────────────────────────────────────────────────────
BG        = "#0D0D0D"
PANEL     = "#141414"
CARD      = "#1A1A1A"
BORDER    = "#2A2A2A"
ACCENT    = "#FF3B00"
ACCENT2   = "#FF8C00"
TEXT      = "#F0F0F0"
MUTED     = "#666666"
SUCCESS   = "#00C853"
BTN_TEXT  = "#FFFFFF"


# ─── Lógica de semitonos ─────────────────────────────────────────────────────

def apply_halftone(image: Image.Image,
                   dot_size: int = 6,
                   angle_c: float = 15.0,
                   angle_m: float = 75.0,
                   angle_y: float = 0.0,
                   angle_k: float = 45.0,
                   ucr: float = 0.5,
                   mode: str = "CMYK",
                   contrast: float = 1.0,
                   sharpness: float = 1.0) -> Image.Image:
    """Genera una imagen de semitonos para impresión DTF."""

    img = image.convert("RGBA")

    # Ajustes de imagen
    if contrast != 1.0:
        img_rgb = img.convert("RGB")
        img_rgb = ImageEnhance.Contrast(img_rgb).enhance(contrast)
        img = img_rgb.convert("RGBA")
    if sharpness != 1.0:
        img_rgb = img.convert("RGB")
        img_rgb = ImageEnhance.Sharpness(img_rgb).enhance(sharpness)
        img = img_rgb.convert("RGBA")

    w, h = img.size
    # Lienzo de salida blanco
    result = Image.new("RGBA", (w, h), (255, 255, 255, 255))

    if mode == "CMYK":
        cmyk = _rgba_to_cmyk(img, ucr)
        channels = [
            (cmyk[0], (0, 183, 235),   angle_c),   # Cyan
            (cmyk[1], (236, 0, 140),   angle_m),   # Magenta
            (cmyk[2], (255, 212, 0),   angle_y),   # Yellow
            (cmyk[3], (0, 0, 0),       angle_k),   # Black
        ]
        for ch_data, color, angle in channels:
            layer = _render_halftone_channel(ch_data, color, w, h,
                                            dot_size, angle)
            result = Image.alpha_composite(result, layer)

    elif mode == "BN":
        gray = img.convert("L")
        inv  = ImageOps.invert(gray)
        arr  = np.array(inv, dtype=np.float32) / 255.0
        layer = _render_halftone_channel(arr, (0, 0, 0), w, h,
                                         dot_size, angle_k)
        result = Image.alpha_composite(result, layer)

    elif mode == "RGB_SPOT":
        r, g, b, _ = img.split()
        for ch, color, angle in [
            (r, (220, 0, 0),   15.0),
            (g, (0, 180, 0),   45.0),
            (b, (0, 0, 220),   75.0),
        ]:
            inv = ImageOps.invert(ch)
            arr = np.array(inv, dtype=np.float32) / 255.0
            layer = _render_halftone_channel(arr, color, w, h,
                                             dot_size, angle)
            result = Image.alpha_composite(result, layer)

    return result.convert("RGB")


def _rgba_to_cmyk(img: Image.Image, ucr: float):
    arr = np.array(img.convert("RGB"), dtype=np.float32) / 255.0
    r, g, b = arr[:,:,0], arr[:,:,1], arr[:,:,2]
    k = 1.0 - np.max(arr, axis=2)
    denom = 1.0 - k
    safe  = np.where(denom < 1e-6, 1e-6, denom)
    c = (1 - r - k) / safe
    m = (1 - g - k) / safe
    y = (1 - b - k) / safe

    # UCR (Under Color Removal)
    k_extra = np.minimum(c, np.minimum(m, y)) * ucr
    c = np.clip(c - k_extra, 0, 1)
    m = np.clip(m - k_extra, 0, 1)
    y = np.clip(y - k_extra, 0, 1)
    k = np.clip(k + k_extra, 0, 1)
    return c, m, y, k


def _render_halftone_channel(channel_arr: np.ndarray,
                              color: tuple,
                              w: int, h: int,
                              dot_size: int,
                              angle_deg: float) -> Image.Image:
    """Renderiza un canal como puntos de semitonos sobre fondo transparente."""
    # Ampliar lienzo para rotación sin cortes
    diag = int(math.ceil(math.sqrt(w*w + h*h))) + dot_size * 4
    ox, oy = (diag - w) // 2, (diag - h) // 2

    angle_rad = math.radians(angle_deg)
    cos_a, sin_a = math.cos(angle_rad), math.sin(angle_rad)

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw  = ImageDraw.Draw(layer)

    # Paso de la cuadrícula
    step = dot_size
    max_r = dot_size * 0.5 * 0.95   # radio máximo del punto

    # Recorrer puntos en la cuadrícula rotada
    cols = int(diag / step) + 2
    rows = int(diag / step) + 2

    for row in range(-1, rows + 1):
        for col in range(-1, cols + 1):
            # Centro del punto en la cuadrícula
            gx = col * step - ox
            gy = row * step - oy

            # Rotar de vuelta al espacio de la imagen
            px = gx * cos_a - gy * sin_a
            py = gx * sin_a + gy * cos_a

            # Si el centro cae fuera de la imagen, saltar
            if px < -step or px > w + step or py < -step or py > h + step:
                continue

            # Muestrear el valor del canal en ese punto
            sx = int(np.clip(round(px), 0, w - 1))
            sy = int(np.clip(round(py), 0, h - 1))
            density = float(channel_arr[sy, sx])

            if density < 0.02:
                continue

            radius = max_r * math.sqrt(density)
            if radius < 0.5:
                continue

            x0 = px - radius
            y0 = py - radius
            x1 = px + radius
            y1 = py + radius

            draw.ellipse([x0, y0, x1, y1],
                         fill=(color[0], color[1], color[2], 255))

    return layer


# ─── Interfaz gráfica ────────────────────────────────────────────────────────

class DTFApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("DTF Halftone Studio")
        self.geometry("960x700")
        self.minsize(800, 580)
        self.configure(bg=BG)
        self._set_icon()

        self.input_path  = tk.StringVar()
        self.output_path = tk.StringVar()
        self.dot_size    = tk.IntVar(value=6)
        self.angle_c     = tk.DoubleVar(value=15.0)
        self.angle_m     = tk.DoubleVar(value=75.0)
        self.angle_y     = tk.DoubleVar(value=0.0)
        self.angle_k     = tk.DoubleVar(value=45.0)
        self.ucr         = tk.DoubleVar(value=0.5)
        self.contrast    = tk.DoubleVar(value=1.0)
        self.sharpness   = tk.DoubleVar(value=1.0)
        self.mode        = tk.StringVar(value="CMYK")
        self.dpi_var     = tk.IntVar(value=300)
        self.status_var  = tk.StringVar(value="Listo")
        self.progress    = tk.DoubleVar(value=0)

        self._build_ui()
        self._apply_styles()

    def _set_icon(self):
        try:
            icon = tk.PhotoImage(data="""
R0lGODlhEAAQAIAAAAAAAP///yH5BAAAAAAALAAAAAAQABAAAAIjhI+py+0Po5y02ouz3rz7
D4biSJbmiabqyrbuC8fyTNcFADs=""")
            self.iconphoto(True, icon)
        except Exception:
            pass

    def _apply_styles(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TFrame",        background=BG)
        s.configure("Card.TFrame",   background=CARD)
        s.configure("TLabel",        background=BG,   foreground=TEXT,
                    font=("Segoe UI", 9))
        s.configure("Card.TLabel",   background=CARD, foreground=TEXT,
                    font=("Segoe UI", 9))
        s.configure("Title.TLabel",  background=BG,   foreground=TEXT,
                    font=("Segoe UI", 14, "bold"))
        s.configure("Accent.TLabel", background=BG,   foreground=ACCENT,
                    font=("Segoe UI", 9, "bold"))
        s.configure("Muted.TLabel",  background=CARD, foreground=MUTED,
                    font=("Segoe UI", 8))
        s.configure("TScale",        background=CARD, troughcolor=BORDER,
                    sliderlength=16)
        s.configure("TProgressbar",  troughcolor=BORDER, background=ACCENT,
                    thickness=6)
        s.configure("TCombobox",     fieldbackground=BORDER,
                    background=BORDER, foreground=TEXT,
                    selectbackground=ACCENT)
        s.map("TCombobox", fieldbackground=[("readonly", BORDER)])

    def _build_ui(self):
        # ── Header ──────────────────────────────────────────────────────────
        hdr = tk.Frame(self, bg=PANEL, height=56)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        tk.Label(hdr, text="◉ DTF", bg=PANEL, fg=ACCENT,
                 font=("Segoe UI", 18, "bold")).pack(side="left", padx=20, pady=10)
        tk.Label(hdr, text="HALFTONE STUDIO", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 11)).pack(side="left", pady=10)
        tk.Label(hdr, text="Optimizado para impresión DTF",
                 bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8)).pack(side="right", padx=20)

        # ── Body ─────────────────────────────────────────────────────────────
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=16, pady=12)

        left  = tk.Frame(body, bg=BG)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="y", ipadx=4)

        self._build_left(left)
        self._build_right(right)

        # ── Footer ───────────────────────────────────────────────────────────
        foot = tk.Frame(self, bg=PANEL, height=40)
        foot.pack(fill="x", side="bottom")
        foot.pack_propagate(False)
        tk.Label(foot, textvariable=self.status_var,
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack(
                     side="left", padx=16, pady=12)

    # ── Panel izquierdo ──────────────────────────────────────────────────────
    def _build_left(self, parent):
        # --- Entrada ---
        self._card(parent, "ARCHIVO DE ENTRADA", self._block_input)
        # --- Salida ---
        self._card(parent, "ARCHIVO DE SALIDA",  self._block_output)
        # --- Configuración DTF ---
        self._card(parent, "MODO & RESOLUCIÓN",  self._block_mode)
        # --- Botón convertir ---
        btn = tk.Button(parent, text="⬤  CONVERTIR A SEMITONOS",
                        bg=ACCENT, fg=BTN_TEXT,
                        font=("Segoe UI", 11, "bold"),
                        relief="flat", bd=0, cursor="hand2",
                        activebackground=ACCENT2, activeforeground=BTN_TEXT,
                        padx=20, pady=12,
                        command=self._start_conversion)
        btn.pack(fill="x", pady=(8, 0))

        # Progress bar
        pb = ttk.Progressbar(parent, variable=self.progress,
                             maximum=100, style="TProgressbar")
        pb.pack(fill="x", pady=(6, 0))

    # ── Panel derecho ────────────────────────────────────────────────────────
    def _build_right(self, parent):
        self._card(parent, "TAMAÑO DE PUNTO", self._block_dot, width=230)
        self._card(parent, "ÁNGULOS CMYK",    self._block_angles, width=230)
        self._card(parent, "AJUSTES DE IMAGEN", self._block_image, width=230)

    # ── Helpers de tarjeta ───────────────────────────────────────────────────
    def _card(self, parent, title, builder_fn, width=None):
        wrapper = tk.Frame(parent, bg=CARD, bd=0,
                           highlightthickness=1,
                           highlightbackground=BORDER)
        if width:
            wrapper.pack(fill="x", pady=(0, 10))
            wrapper.configure(width=width)
        else:
            wrapper.pack(fill="x", pady=(0, 10))

        tk.Label(wrapper, text=title, bg=CARD, fg=ACCENT,
                 font=("Segoe UI", 7, "bold")).pack(
                     anchor="w", padx=12, pady=(10, 4))
        inner = tk.Frame(wrapper, bg=CARD)
        inner.pack(fill="x", padx=12, pady=(0, 12))
        builder_fn(inner)

    # ── Bloques de contenido ─────────────────────────────────────────────────
    def _block_input(self, p):
        row = tk.Frame(p, bg=CARD)
        row.pack(fill="x")
        entry = tk.Entry(row, textvariable=self.input_path,
                         bg=BORDER, fg=TEXT, insertbackground=TEXT,
                         relief="flat", font=("Segoe UI", 9))
        entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))
        tk.Button(row, text="Explorar", bg="#222", fg=TEXT,
                  relief="flat", font=("Segoe UI", 8),
                  activebackground=ACCENT, activeforeground=BTN_TEXT,
                  cursor="hand2", padx=8, pady=6,
                  command=self._browse_input).pack(side="right")

    def _block_output(self, p):
        row = tk.Frame(p, bg=CARD)
        row.pack(fill="x")
        entry = tk.Entry(row, textvariable=self.output_path,
                         bg=BORDER, fg=TEXT, insertbackground=TEXT,
                         relief="flat", font=("Segoe UI", 9))
        entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))
        tk.Button(row, text="Guardar en", bg="#222", fg=TEXT,
                  relief="flat", font=("Segoe UI", 8),
                  activebackground=ACCENT, activeforeground=BTN_TEXT,
                  cursor="hand2", padx=8, pady=6,
                  command=self._browse_output).pack(side="right")

    def _block_mode(self, p):
        row = tk.Frame(p, bg=CARD)
        row.pack(fill="x")
        tk.Label(row, text="Modo:", bg=CARD, fg=MUTED,
                 font=("Segoe UI", 8)).pack(side="left")
        combo = ttk.Combobox(row, textvariable=self.mode, width=14,
                             state="readonly",
                             values=["CMYK", "BN", "RGB_SPOT"])
        combo.pack(side="left", padx=(6, 20))

        tk.Label(row, text="DPI:", bg=CARD, fg=MUTED,
                 font=("Segoe UI", 8)).pack(side="left")
        dpi_combo = ttk.Combobox(row, textvariable=self.dpi_var, width=6,
                                 state="readonly",
                                 values=[150, 300, 600, 1200])
        dpi_combo.pack(side="left", padx=(6, 0))

        tk.Label(p, text="CMYK: separación total  |  BN: blanco/negro  |  RGB_SPOT: tintas planas",
                 bg=CARD, fg=MUTED, font=("Segoe UI", 7)).pack(anchor="w", pady=(4,0))

    def _block_dot(self, p):
        self._slider_row(p, "Tamaño de punto (px)", self.dot_size, 2, 20, integer=True)

    def _block_angles(self, p):
        self._slider_row(p, "Cyan  (°)",    self.angle_c, 0, 90)
        self._slider_row(p, "Magenta (°)",  self.angle_m, 0, 90)
        self._slider_row(p, "Yellow (°)",   self.angle_y, 0, 90)
        self._slider_row(p, "Black (°)",    self.angle_k, 0, 90)
        self._slider_row(p, "UCR",          self.ucr,     0, 1.0, res=0.05)

    def _block_image(self, p):
        self._slider_row(p, "Contraste",   self.contrast,  0.5, 2.0, res=0.05)
        self._slider_row(p, "Nitidez",     self.sharpness, 0.5, 3.0, res=0.05)

    def _slider_row(self, parent, label, var, from_, to,
                    res=1.0, integer=False):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=label, bg=CARD, fg=TEXT,
                 font=("Segoe UI", 8), width=14, anchor="w").pack(side="left")
        sl = tk.Scale(row, variable=var, from_=from_, to=to,
                      orient="horizontal", bg=CARD, fg=TEXT,
                      troughcolor=BORDER, highlightthickness=0,
                      resolution=res if not integer else 1,
                      showvalue=True, length=110,
                      font=("Segoe UI", 7),
                      activebackground=ACCENT)
        sl.pack(side="right")

    # ── Acciones ─────────────────────────────────────────────────────────────
    def _browse_input(self):
        path = filedialog.askopenfilename(
            title="Seleccionar imagen",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp"),
                       ("Todos", "*.*")])
        if path:
            self.input_path.set(path)
            base, _ = os.path.splitext(path)
            self.output_path.set(base + "_halftone.tif")

    def _browse_output(self):
        path = filedialog.asksaveasfilename(
            title="Guardar resultado",
            defaultextension=".tif",
            filetypes=[("TIFF", "*.tif"), ("PNG", "*.png"), ("JPEG", "*.jpg")])
        if path:
            self.output_path.set(path)

    def _start_conversion(self):
        src = self.input_path.get().strip()
        dst = self.output_path.get().strip()
        if not src:
            messagebox.showerror("Error", "Selecciona una imagen de entrada.")
            return
        if not os.path.isfile(src):
            messagebox.showerror("Error", f"Archivo no encontrado:\n{src}")
            return
        if not dst:
            messagebox.showerror("Error", "Define la ruta de salida.")
            return

        self.status_var.set("Procesando…")
        self.progress.set(10)
        self.update_idletasks()
        threading.Thread(target=self._convert, daemon=True).start()

    def _convert(self):
        try:
            src = self.input_path.get().strip()
            dst = self.output_path.get().strip()

            self._set_status("Cargando imagen…", 15)
            img = Image.open(src)

            self._set_status("Generando semitonos…", 30)
            result = apply_halftone(
                img,
                dot_size  = self.dot_size.get(),
                angle_c   = self.angle_c.get(),
                angle_m   = self.angle_m.get(),
                angle_y   = self.angle_y.get(),
                angle_k   = self.angle_k.get(),
                ucr       = self.ucr.get(),
                mode      = self.mode.get(),
                contrast  = self.contrast.get(),
                sharpness = self.sharpness.get(),
            )

            self._set_status("Guardando archivo…", 85)
            ext = os.path.splitext(dst)[1].lower()
            dpi = (self.dpi_var.get(), self.dpi_var.get())
            if ext in (".tif", ".tiff"):
                result.save(dst, dpi=dpi, compression="lzw")
            elif ext in (".jpg", ".jpeg"):
                result.save(dst, quality=95, dpi=dpi)
            else:
                result.save(dst, dpi=dpi)

            self._set_status(f"✔ Guardado: {os.path.basename(dst)}", 100)
            self.after(0, lambda: messagebox.showinfo(
                "Completado",
                f"Imagen convertida exitosamente:\n{dst}"))
        except Exception as e:
            self._set_status(f"Error: {e}", 0)
            self.after(0, lambda: messagebox.showerror("Error", str(e)))

    def _set_status(self, msg: str, pct: float):
        self.after(0, lambda: self.status_var.set(msg))
        self.after(0, lambda: self.progress.set(pct))


# ─── Entrada ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = DTFApp()
    app.mainloop()
