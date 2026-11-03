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


def cut(img, x0, y0, x1, y1):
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
            fr = cut(img, x0, y0, x1, y1)
            canvas = Image.new("RGBA", (FRAME_W, FRAME_H), (0, 0, 0, 0))
            # 底部对齐、水平居中
            canvas.paste(fr, ((FRAME_W - fr.width) // 2, FRAME_H - fr.height), fr)
            canvas.save(os.path.join(OUT, f"{name}_{i}.png"))
    print("done")


if __name__ == "__main__":
    main()
