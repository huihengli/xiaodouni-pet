"""把 小豆泥全视图.jpg 精灵图切成透明背景的 PNG 帧，输出到 frames/。"""
import os
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "小豆泥全视图.jpg")
OUT = os.path.join(ROOT, "frames")

CELL_W = 135
# (动画名, 行顶, 行底, 帧数)
ROWS = [
    ("groom",     5,   142, 7),
    ("walk_right", 161, 278, 8),
    ("walk_left", 307, 424, 8),
    ("wave",      444, 581, 4),
    ("drag",      590, 727, 5),
    ("sleep",     736, 873, 8),
    ("lookup",    883, 1019, 6),
    ("laptop",    1029, 1165, 6),
    ("think",     1175, 1312, 6),
    ("turn",      1321, 1458, 8),
    ("look",      1465, 1605, 8),
]
FRAME_W, FRAME_H = 136, 146
PAD = 4

# 侧脸/低头帧里，靠近轮廓边缘的黑色眼球在黑底原图上与背景融成一体，
# 无法仅靠连通域区分，用椭圆补回对应区域的蒙版：(cx, cy, rx, ry, angle_deg)
EYE_PATCHES = {
    ("turn", 5): [(116.5, 73.5, 4.5, 7.0, 10)],
    ("turn", 6): [(112.0, 80.5, 5.8, 8.0, 12)],
    ("turn", 7): [(90.5, 101.0, 9.5, 5.8, -10)],
    ("look", 1): [(30.0, 77.0, 6.8, 9.5, -10)],
    ("look", 2): [(29.2, 70.0, 6.2, 9.2, -12)],
    ("look", 3): [(28.0, 66.0, 5.2, 9.2, -8)],
    ("look", 5): [(30.5, 58.8, 5.5, 10.8, 5)],
    ("look", 7): [(47.5, 36.2, 8.6, 8.0, -32)],
}


def ellipse_mask(shape, cx, cy, rx, ry, deg=0.0):
    h, w = shape
    yy, xx = np.ogrid[:h, :w]
    rad = np.deg2rad(deg)
    dx, dy = xx - cx, yy - cy
    xr = dx * np.cos(rad) + dy * np.sin(rad)
    yr = -dx * np.sin(rad) + dy * np.cos(rad)
    return (xr / rx) ** 2 + (yr / ry) ** 2 <= 1.0


def cut(img, x0, y0, x1, y1, key=None):
    rgb = img[y0:y1, x0:x1]
    bright = rgb.max(axis=2) > 55
    # 填掉被身体包住的小洞（眼睛、瞳孔），大块背景洞保留
    holes = ndimage.binary_fill_holes(bright) & ~bright
    lab, n = ndimage.label(holes)
    sizes = ndimage.sum(holes, lab, range(1, n + 1))
    keep_holes = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s < 900])
    mask = bright | keep_holes
    # 往外扩一点，把黑色描边找回来
    mask = ndimage.binary_dilation(mask, iterations=2)
    # 补回侧脸边缘与黑底相连的眼球区域
    for cx, cy, rx, ry, deg in EYE_PATCHES.get(key, ()):
        mask |= ellipse_mask(mask.shape, cx, cy, rx, ry, deg)
    # 膨胀与补洞后闭合轮廓，再补填一次被包住的眼球和细小孔洞（如 look_0、turn_5）
    holes2 = ndimage.binary_fill_holes(mask) & ~mask
    lab2, n2 = ndimage.label(holes2)
    sizes2 = ndimage.sum(holes2, lab2, range(1, n2 + 1))
    keep_holes2 = np.isin(lab2, [i + 1 for i, s in enumerate(sizes2) if s < 500])
    mask = mask | keep_holes2
    # 去掉噪点/水印等小碎块
    lab, n = ndimage.label(mask)
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    mask = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s > 300])
    rgba = np.dstack([rgb, (mask * 255).astype(np.uint8)])
    return Image.fromarray(rgba.astype(np.uint8), "RGBA")


def main():
    img = np.array(Image.open(SRC).convert("RGB"))
    os.makedirs(OUT, exist_ok=True)
    for name, top, bottom, count in ROWS:
        for i in range(count):
            x0 = i * CELL_W
            x1 = min(x0 + CELL_W, img.shape[1])
            y0 = max(top - PAD, 0)
            y1 = min(bottom + PAD, img.shape[0])
            fr = cut(img, x0, y0, x1, y1, key=(name, i))
            canvas = Image.new("RGBA", (FRAME_W, FRAME_H), (0, 0, 0, 0))
            # 底部对齐、水平居中
            canvas.paste(fr, ((FRAME_W - fr.width) // 2, FRAME_H - fr.height), fr)
            canvas.save(os.path.join(OUT, f"{name}_{i}.png"))
    print("done")


if __name__ == "__main__":
    main()
