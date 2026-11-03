"""小豆泥桌宠 —— 一只会在桌面上走来走去的暹罗猫。

操作：
  左键拖动    把小豆泥拎起来，松手会掉下去
  左键单击    招手
  左键双击    抬头卖萌
  右键        菜单（指定动作 / 调整大小 / 退出）
  你打字时    它也跟着敲电脑（只数按键次数，不记录按了什么）
"""
import ctypes
import os
import random
import sys
import threading
import time
import tkinter as tk

from PIL import Image, ImageTk

# 打包成 exe 后素材解压在 sys._MEIPASS 里
ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
FRAMES_DIR = os.path.join(ROOT, "frames")
KEY_COLOR = "#ff00fe"  # 透明色键

FRAME_COUNTS = {
    "groom": 7, "walk_right": 8, "walk_left": 8, "wave": 4, "drag": 5,
    "sleep": 8, "lookup": 6, "laptop": 6, "think": 6, "turn": 8, "look": 8,
}
TICK_MS = 90
WALK_SPEED = 4  # 每帧像素（按缩放后计）


def set_dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def work_area(root):
    """屏幕可用区域（不含任务栏）。"""
    try:
        class RECT(ctypes.Structure):
            _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                        ("r", ctypes.c_long), ("b", ctypes.c_long)]
        rc = RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rc), 0)
        return rc.l, rc.t, rc.r, rc.b
    except Exception:
        return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


# Ctrl / Alt / Win 按着时算快捷键，不算打字
SHORTCUT_MODS = (0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C)
MODIFIERS = SHORTCUT_MODS + (0x10, 0x11, 0x12, 0xA0, 0xA1)


class KeyWatcher(threading.Thread):
    """后台轮询全局键盘，只统计“按下”的次数。"""
    KEYS = [k for k in range(0x08, 0xFF) if k not in MODIFIERS]

    def __init__(self):
        super().__init__(daemon=True)
        self.count = 0

    def run(self):
        get = ctypes.windll.user32.GetAsyncKeyState
        down = set()
        while True:
            shortcut = any(get(m) & 0x8000 for m in SHORTCUT_MODS)
            for k in self.KEYS:
                if get(k) & 0x8000:
                    if k not in down:
                        down.add(k)
                        if not shortcut:
                            self.count += 1
                else:
                    down.discard(k)
            time.sleep(0.015)


class Pet:
    def __init__(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.config(bg=KEY_COLOR)
        try:
            self.root.attributes("-transparentcolor", KEY_COLOR)
        except tk.TclError:
            pass

        self.label = tk.Label(self.root, bg=KEY_COLOR, bd=0, highlightthickness=0)
        self.label.pack()

        self.raw = {name: [Image.open(os.path.join(FRAMES_DIR, f"{name}_{i}.png"))
                           for i in range(n)]
                    for name, n in FRAME_COUNTS.items()}
        # 向右跑用向左跑的镜像，保证朝向和移动方向一致
        self.raw["walk_right"] = [im.transpose(Image.FLIP_LEFT_RIGHT) for im in self.raw["walk_left"]]
        self.dpi = self.root.winfo_fpixels("1i") / 96  # 高分屏自动放大
        self.scale = self.dpi
        self.load_frames()

        self.area = work_area(self.root)
        l, t, r, b = self.area
        self.x = random.randint(l, max(l, r - self.w))
        self.y = b - self.h

        self.queue = []      # 待播放的 (动画名, 帧序号, 停留帧数)
        self.state = "idle"
        self.dx = 0
        self.vy = 0.0
        self.dragging = False
        self.drag_offset = (0, 0)
        self.press_pos = None
        self.moved = False
        self.idle_left = 20
        self.click_job = None

        self.keys = KeyWatcher()
        self.keys.start()
        self.seen_keys = 0
        self.last_key_time = 0.0
        self.type_frame = 0
        self.follow_typing = tk.BooleanVar(value=True)
        self.allow_walk = tk.BooleanVar(value=True)

        self.build_menu()
        self.label.bind("<ButtonPress-1>", self.on_press)
        self.label.bind("<B1-Motion>", self.on_motion)
        self.label.bind("<ButtonRelease-1>", self.on_release)
        self.label.bind("<Double-Button-1>", self.on_double)
        self.label.bind("<Button-3>", self.on_menu)

        self.show("wave", 0)
        self.place()
        self.root.after(TICK_MS, self.tick)

    # ---------- 资源 ----------
    def load_frames(self):
        self.frames = {}
        for name, imgs in self.raw.items():
            out = []
            for im in imgs:
                w, h = int(im.width * self.scale), int(im.height * self.scale)
                im2 = im.resize((w, h), Image.LANCZOS)
                # 去掉缩放产生的半透明边，色键窗口只认全透明/不透明
                a = im2.getchannel("A").point(lambda v: 255 if v > 127 else 0)
                im2.putalpha(a)
                out.append(ImageTk.PhotoImage(im2))
            self.frames[name] = out
        first = self.raw["wave"][0]
        self.w, self.h = int(first.width * self.scale), int(first.height * self.scale)

    def set_scale(self, s):
        bottom = self.y + self.h
        cx = self.x + self.w // 2
        self.scale = s * self.dpi
        self.load_frames()
        self.x, self.y = cx - self.w // 2, bottom - self.h
        self.clamp()
        self.place()

    # ---------- 显示 ----------
    def show(self, name, idx):
        self.label.config(image=self.frames[name][idx])

    def place(self):
        self.root.geometry(f"{self.w}x{self.h}+{int(self.x)}+{int(self.y)}")

    def clamp(self):
        l, t, r, b = self.area
        self.x = min(max(self.x, l), r - self.w)
        self.y = min(max(self.y, t), b - self.h)

    # ---------- 动作编排 ----------
    @staticmethod
    def seq(name, order, hold=1):
        return [(name, i, hold) for i in order]

    def play(self, state, steps, dx=0):
        self.state = state
        self.queue = list(steps)
        self.dx = dx

    def act_walk(self, direction=None):
        direction = direction or random.choice(["left", "right"])
        l, t, r, b = self.area
        # 走到边上就掉头
        if direction == "left" and self.x - l < 150:
            direction = "right"
        elif direction == "right" and r - (self.x + self.w) < 150:
            direction = "left"
        name = "walk_" + direction
        loops = random.randint(3, 8)
        speed = WALK_SPEED * self.scale * (1 if direction == "right" else -1)
        self.play("walk", self.seq(name, range(8)) * loops, dx=speed)

    def act_groom(self):
        body = self.seq("groom", [0, 1, 2, 3, 2, 3, 4], 2)
        self.play("groom", body + self.seq("groom", [2, 3, 4], 2) + self.seq("groom", [5, 6], 3))

    def act_wave(self):
        self.play("wave", self.seq("wave", [0, 1, 2, 1, 2, 1, 2, 3], 2))

    def act_lookup(self):
        self.play("lookup", self.seq("lookup", [0, 1, 2, 3, 2, 3, 4, 5], 3))

    def act_sleep(self):
        down = self.seq("sleep", range(8), 3)
        hold = [("sleep", 7, random.randint(80, 200))]
        up = self.seq("sleep", reversed(range(8)), 2)
        self.play("sleep", down + hold + up)

    def act_laptop(self):
        typing = self.seq("laptop", [1, 2, 3, 4, 5, 4], 2) * random.randint(4, 8)
        self.play("laptop", [("laptop", 0, 5)] + typing + [("laptop", 0, 5)])

    def act_think(self):
        self.play("think", self.seq("think", [0, 1, 2, 3, 4, 3, 4, 5], 4))

    def act_look_around(self):
        self.play("look", self.seq("turn", range(8), 2) + [("turn", 7, 10)]
                  + self.seq("look", range(8), 2) + [("wave", 0, 4)])

    def random_action(self):
        actions = [(self.act_walk, 40), (self.act_groom, 10), (self.act_wave, 8),
                   (self.act_lookup, 6), (self.act_sleep, 8), (self.act_laptop, 8),
                   (self.act_think, 8), (self.act_look_around, 8)]
        if not self.allow_walk.get():
            actions = actions[1:]
        fn = random.choices([a for a, _ in actions], [w for _, w in actions])[0]
        fn()

    # ---------- 主循环 ----------
    def check_typing(self):
        n = self.keys.count
        new, self.seen_keys = n - self.seen_keys, n
        if not new or not self.follow_typing.get() or self.dragging or self.state == "fall":
            return
        self.last_key_time = time.time()
        if self.state != "typing":
            self.state = "typing"
            self.queue.clear()
            self.dx = 0
        # 每按一下键，爪子就换一个姿势
        self.type_frame = (self.type_frame + new) % 5
        self.show("laptop", self.type_frame + 1)

    def tick(self):
        self.check_typing()
        if self.dragging:
            self.drag_frame = (getattr(self, "drag_frame", 0) + 1) % 24
            self.show("drag", [1, 2, 3, 2][self.drag_frame // 6])
        elif self.state == "fall":
            l, t, r, b = self.area
            self.vy += 2.5 * self.scale
            self.y += self.vy
            self.show("drag", 2)
            if self.y >= b - self.h:
                self.y = b - self.h
                self.play("land", [("drag", 4, 3), ("drag", 0, 3)])
            self.place()
        elif self.state == "typing":
            # 停手一会儿就把爪子抬起来，然后回到平时状态
            if time.time() - self.last_key_time > 1.5:
                self.play("laptop", [("laptop", 0, 8)])
        elif self.queue:
            name, idx, hold = self.queue[0]
            self.show(name, idx)
            if hold > 1:
                self.queue[0] = (name, idx, hold - 1)
            else:
                self.queue.pop(0)
            if self.dx:
                self.x += self.dx
                l, t, r, b = self.area
                if self.x <= l or self.x + self.w >= r:
                    self.clamp()
                    self.queue.clear()
            self.place()
        else:
            if self.state != "idle":
                self.state = "idle"
                self.dx = 0
                self.idle_left = random.randint(20, 70)
                self.show("wave", 0)
            self.idle_left -= 1
            if self.idle_left <= 0:
                self.random_action()
        self.root.after(TICK_MS, self.tick)

    # ---------- 鼠标 ----------
    def on_press(self, e):
        self.press_pos = (e.x_root, e.y_root)
        self.drag_offset = (e.x_root - self.x, e.y_root - self.y)
        self.moved = False

    def on_motion(self, e):
        if not self.press_pos:
            return
        if not self.moved and abs(e.x_root - self.press_pos[0]) + abs(e.y_root - self.press_pos[1]) < 5:
            return
        self.moved = True
        self.dragging = True
        self.queue.clear()
        self.dx = 0
        self.x = e.x_root - self.drag_offset[0]
        self.y = e.y_root - self.drag_offset[1]
        self.place()

    def on_release(self, e):
        self.press_pos = None
        if self.dragging:
            self.dragging = False
            self.area = work_area(self.root)
            self.vy = 0.0
            self.state = "fall"
            self.queue.clear()
        elif not self.moved:
            # 延迟一下，好和双击区分
            if self.click_job:
                self.root.after_cancel(self.click_job)
            self.click_job = self.root.after(250, self.on_single)

    def on_single(self):
        self.click_job = None
        if self.state != "fall":
            self.act_wave()

    def on_double(self, e):
        if self.click_job:
            self.root.after_cancel(self.click_job)
            self.click_job = None
        self.act_lookup()

    # ---------- 右键菜单 ----------
    def build_menu(self):
        m = tk.Menu(self.root, tearoff=0)
        acts = tk.Menu(m, tearoff=0)
        for label, fn in [("向左走", lambda: self.act_walk("left")),
                          ("向右走", lambda: self.act_walk("right")),
                          ("舔毛", self.act_groom), ("招手", self.act_wave),
                          ("卖萌", self.act_lookup), ("睡觉", self.act_sleep),
                          ("敲电脑", self.act_laptop), ("思考", self.act_think),
                          ("东张西望", self.act_look_around)]:
            acts.add_command(label=label, command=fn)
        m.add_cascade(label="动作", menu=acts)
        sizes = tk.Menu(m, tearoff=0)
        self.size_var = tk.DoubleVar(value=1.0)
        for label, s in [("小", 0.7), ("中", 1.0), ("大", 1.4), ("超大", 2.0)]:
            sizes.add_radiobutton(label=label, value=s, variable=self.size_var,
                                  command=lambda s=s: self.set_scale(s))
        m.add_cascade(label="大小", menu=sizes)
        m.add_checkbutton(label="跟着我打字", variable=self.follow_typing)
        m.add_checkbutton(label="允许跑动", variable=self.allow_walk, command=self.on_toggle_walk)
        m.add_separator()
        m.add_command(label="再见啦", command=self.root.destroy)
        self.menu = m

    def on_toggle_walk(self):
        # 关掉时如果正在跑，立刻停下
        if not self.allow_walk.get() and self.state == "walk":
            self.queue.clear()
            self.dx = 0

    def on_menu(self, e):
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    set_dpi_aware()
    Pet().run()
