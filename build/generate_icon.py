"""One-off script: draws the app icon and saves it as app/assets/icon.ico
(multi-resolution) for use as the window/taskbar/tray icon.
"""
import os
from PIL import Image, ImageDraw

SIZES = [16, 24, 32, 48, 64, 128, 256]
OUT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "app", "assets", "icon.ico",
)

RED = (224, 40, 40, 255)
RED_DARK = (176, 20, 20, 255)
WHITE = (255, 255, 255, 255)


def draw_at(size: int) -> Image.Image:
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    margin = int(s * 0.04)
    d.ellipse([margin, margin, s - margin, s - margin], fill=RED, outline=RED_DARK,
              width=max(1, s // 40))

    cx = s / 2
    arrow_w = s * 0.30
    arrow_top = s * 0.24
    arrow_mid = s * 0.52
    shaft_w = s * 0.14
    d.rectangle(
        [cx - shaft_w / 2, arrow_top, cx + shaft_w / 2, arrow_mid],
        fill=WHITE,
    )
    head_w = arrow_w
    d.polygon(
        [
            (cx - head_w / 2, arrow_mid),
            (cx + head_w / 2, arrow_mid),
            (cx, arrow_mid + head_w * 0.62),
        ],
        fill=WHITE,
    )

    bar_y = s * 0.72
    bar_h = s * 0.07
    bar_w = s * 0.46
    d.rounded_rectangle(
        [cx - bar_w / 2, bar_y, cx + bar_w / 2, bar_y + bar_h],
        radius=bar_h / 2, fill=WHITE,
    )

    return img.resize((size, size), Image.LANCZOS)


def main():
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    images = [draw_at(sz) for sz in SIZES]
    images[-1].save(
        OUT_PATH,
        format="ICO",
        sizes=[(sz, sz) for sz in SIZES],
        append_images=images[:-1],
    )
    print(f"Icon written to {OUT_PATH}")


if __name__ == "__main__":
    main()
