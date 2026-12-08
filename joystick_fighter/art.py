# -*- coding: utf-8 -*-
"""
art.py — 所有"画出来"的东西
=========================================================
这个项目**不需要任何图片素材**：角色、地面、弹道、特效全部用 pygame 的形状画出来。
好处是拷到任何电脑都能直接跑（U 盘、机房电脑都行）。

想改外形的学生看这里：
    get_font()        换字体
    _build_backdrop() 换背景（颜色在 config.py 里）
    draw_fighter()    改角色造型、配色、武器
    draw_projectile() 改火球/箭的样子
"""

from __future__ import annotations

import math
import os
import random

import pygame

import config
import entities
from characters import Character


# =========================================================
# 字体（中文必须用系统字体，pygame 自带字体没有汉字）
# =========================================================
_FONT_CACHE = {}
_WIN_FONTS = ["msyhbd.ttc", "msyh.ttc", "simhei.ttf", "Deng.ttf", "simsun.ttc"]
_MAC_FONTS = ["PingFang.ttc", "Hiragino Sans GB.ttc", "STHeiti Light.ttc"]
_LINUX_FONTS = ["NotoSansCJK-Regular.ttc", "wqy-zenhei.ttc", "DroidSansFallbackFull.ttf"]

# 想固定用某个字体文件，可以直接填绝对路径，例如 r"C:\Windows\Fonts\msyh.ttc"
CUSTOM_FONT_PATH = ""


def _candidate_font_files():
    if CUSTOM_FONT_PATH and os.path.exists(CUSTOM_FONT_PATH):
        yield CUSTOM_FONT_PATH
        return
    win_dir = os.environ.get("WINDIR", r"C:\Windows")
    for name in _WIN_FONTS:
        yield os.path.join(win_dir, "Fonts", name)
    for name in _MAC_FONTS:
        yield os.path.join("/System/Library/Fonts", name)
        yield os.path.join("/System/Library/Fonts/Supplemental", name)
    for name in _LINUX_FONTS:
        yield os.path.join("/usr/share/fonts/truetype", name)


def _load_font(size, bold):
    path = None
    for p in _candidate_font_files():
        if os.path.exists(p):
            path = p
            break
    if path:
        try:
            font = pygame.font.Font(path, size)
            if bold and "bd" not in os.path.basename(path).lower():
                font.set_bold(True)
            return font
        except Exception:
            pass
    # 兜底：系统字体名（有的机器 Font 文件不在标准位置）
    for name in ("microsoftyahei", "microsoftyaheiuibold", "simhei", "notosanscjk"):
        try:
            font = pygame.font.SysFont(name, size, bold=bold)
            if font:
                return font
        except Exception:
            continue
    return pygame.font.Font(None, size)


def get_font(size: int, bold: bool = False):
    key = (int(size), bool(bold))
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = _load_font(int(size), bool(bold))
    return _FONT_CACHE[key]


_TEXT_CACHE = {}


def text_surface(txt: str, size: int, color, bold: bool = False):
    key = (txt, int(size), tuple(color), bool(bold))
    surf = _TEXT_CACHE.get(key)
    if surf is None:
        if len(_TEXT_CACHE) > 600:
            _TEXT_CACHE.clear()
        surf = get_font(size, bold).render(txt, True, tuple(color))
        _TEXT_CACHE[key] = surf
    return surf


def draw_text(surface, txt, size, color, pos, anchor="topleft", bold=False,
              shadow=False, shadow_color=(0, 0, 0), alpha=255):
    if not txt:
        return pygame.Rect(pos, (0, 0))
    surf = text_surface(txt, size, color, bold)
    rect = surf.get_rect(**{anchor: pos})
    if alpha < 255:
        surf = surf.copy()
        surf.set_alpha(alpha)
    if shadow:
        sh = text_surface(txt, size, shadow_color, bold)
        if alpha < 255:
            sh = sh.copy()
            sh.set_alpha(alpha // 2)
        surface.blit(sh, rect.move(2, 2))
    surface.blit(surf, rect)
    return rect


def measure(txt, size, bold=False):
    return text_surface(txt, size, (255, 255, 255), bold).get_size()


# =========================================================
# 小工具
# =========================================================
def lerp(a, b, t):
    return a + (b - a) * t


def lerp_color(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return (int(lerp(c1[0], c2[0], t)),
            int(lerp(c1[1], c2[1], t)),
            int(lerp(c1[2], c2[2], t)))


def shade(color, k):
    """k<1 变暗，k>1 变亮（自动裁到 0..255）"""
    return tuple(max(0, min(255, int(c * k))) for c in color)


def rrect(surface, rect, color, radius=8, width=0):
    pygame.draw.rect(surface, color, rect, width, border_radius=radius)


def glow(color, radius):
    """预渲染一张径向渐变光晕，弹道/技能用，避免每帧算"""
    key = (tuple(color), int(radius))
    cached = _GLOW_CACHE.get(key)
    if cached is not None:
        return cached
    r = max(2, int(radius))
    surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    for i in range(r, 0, -2):
        a = int(120 * (i / r) ** 2)
        pygame.draw.circle(surf, (*color, a), (r, r), i)
    _GLOW_CACHE[key] = surf
    return surf


_GLOW_CACHE = {}


# =========================================================
# 背景
# =========================================================
_BACKDROP = None


def get_backdrop():
    global _BACKDROP
    if _BACKDROP is None:
        _BACKDROP = _build_backdrop(config.SCREEN_W, config.SCREEN_H)
    return _BACKDROP


def _build_backdrop(w: int, h: int):
    surf = pygame.Surface((w, h)).convert()

    # 天空渐变
    top, bottom = config.COLOR_BG_TOP, config.COLOR_BG_BOTTOM
    for y in range(h):
        surf.fill(lerp_color(top, bottom, y / h), (0, y, w, 1))

    rnd = random.Random(7)

    # 星星
    for _ in range(90):
        x = rnd.randrange(0, w)
        y = rnd.randrange(0, int(h * 0.62))
        r = rnd.choice((1, 1, 1, 2))
        c = rnd.choice(((255, 255, 255), (210, 220, 255), (255, 240, 210)))
        pygame.draw.circle(surf, c, (x, y), r)

    # 月亮 + 光晕
    moon_pos = (int(w * 0.80), int(h * 0.19))
    for i in range(140, 0, -6):
        a = int(26 * (1 - i / 140) ** 2)
        if a <= 0:
            continue
        s = pygame.Surface((i * 2, i * 2), pygame.SRCALPHA)
        pygame.draw.circle(s, (255, 240, 205, a), (i, i), i)
        surf.blit(s, (moon_pos[0] - i, moon_pos[1] - i))
    pygame.draw.circle(surf, (255, 246, 220), moon_pos, 58)
    pygame.draw.circle(surf, (246, 232, 200), moon_pos, 58, 3)

    # 远处山
    def hills(base_y, height, color, seed):
        rr = random.Random(seed)
        pts = [(0, h)]
        x = 0
        while x < w + 80:
            pts.append((x, base_y - rr.uniform(0, height)))
            x += rr.randrange(90, 170)
        pts.append((w, base_y - height * 0.3))
        pts.append((w, h))
        pygame.draw.polygon(surf, color, pts)

    hills(int(h * 0.63), 130, (46, 36, 74), 11)
    hills(int(h * 0.71), 90, (34, 26, 58), 23)

    # 楼群剪影
    rr = random.Random(5)
    x = -20
    bx_top = int(h * 0.63)
    while x < w + 20:
        bw = rr.randrange(40, 90)
        bh = rr.randrange(40, 150)
        rect = pygame.Rect(x, bx_top - bh, bw, bh + 8)
        pygame.draw.rect(surf, (26, 20, 46), rect)
        for wy in range(rect.top + 10, rect.bottom - 8, 18):
            for wx in range(rect.left + 8, rect.right - 8, 16):
                if rr.random() < 0.34:
                    c = rr.choice(((255, 216, 130), (150, 200, 255), (255, 170, 120)))
                    surf.fill(shade(c, 0.55), (wx, wy, 5, 7))
        x += bw + rr.randrange(6, 20)

    # 地面
    ground_top = config.GROUND_Y
    for y in range(ground_top, h):
        t = (y - ground_top) / max(1, (h - ground_top))
        surf.fill(lerp_color(shade(config.COLOR_GROUND, 1.5), config.COLOR_GROUND, t),
                  (0, y, w, 1))
    pygame.draw.line(surf, (120, 110, 190), (0, ground_top), (w, ground_top), 2)

    # 地面透视线
    vp = (w // 2, ground_top - 150)
    for i in range(-8, 9):
        x_bottom = w // 2 + i * 150
        pygame.draw.line(surf, shade(config.COLOR_GROUND, 2.1),
                         (x_bottom, h), vp, 1)
    for k, y in enumerate(range(ground_top + 12, h, 26)):
        pygame.draw.line(surf, shade(config.COLOR_GROUND, 1.7), (0, y), (w, y), 1)

    # 左右两道擂台光
    for side_x, seed in ((int(w * 0.06), 3), (int(w * 0.94), 4)):
        s = pygame.Surface((220, 400), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (120, 90, 220, 26), s.get_rect())
        surf.blit(s, (side_x - 110, ground_top - 330))

    return surf


# 漂浮的尘埃（让静止画面有一点空气感）
_DUST = None


def _dust():
    global _DUST
    if _DUST is None:
        rr = random.Random(42)
        _DUST = [(rr.uniform(0, config.SCREEN_W), rr.uniform(100, config.GROUND_Y),
                  rr.uniform(0.3, 1.3), rr.uniform(0, math.tau), rr.uniform(8, 26))
                 for _ in range(46)]
    return _DUST


def draw_backdrop(surface, t: float):
    surface.blit(get_backdrop(), (0, 0))
    for x, y, speed, phase, amp in _dust():
        px = x + math.sin(t * speed + phase) * amp
        py = (y - t * 12 * speed) % (config.GROUND_Y - 60) + 60
        a = int(40 + 40 * (0.5 + 0.5 * math.sin(t * 2 + phase)))
        c = (200, 200, 255)
        surf = pygame.Surface((5, 5), pygame.SRCALPHA)
        pygame.draw.circle(surf, (*c, a), (2, 2), 2)
        surface.blit(surf, (px, py))


# =========================================================
# 角色
# =========================================================
def _player_color(index: int):
    return config.COLOR_P1 if index == 0 else config.COLOR_P2


def draw_fighter(surface, f, t: float, decor: bool = True):
    """画一个角色。所有局部坐标都以"脚底"为原点、y 轴向下。
    decor=False 用于选人界面的立绘（不画脚下的圈和头顶的标志）。"""
    char = f.char
    sx = 1 if f.facing >= 0 else -1
    x, y = f.pos.x, f.pos.y
    H, W = char.height, char.width
    pcol = _player_color(f.index)

    # ---- 影子 ----
    air = max(0.0, (config.GROUND_Y - y) / 220.0)
    sh_w = int(W * (0.95 - 0.35 * air))
    sh_h = int(11 * (1.0 - 0.4 * air))
    shadow = pygame.Surface((sh_w * 2, sh_h * 2), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, int(110 * (1 - 0.5 * air))),
                        (0, 0, sh_w * 2, sh_h * 2))
    surface.blit(shadow, (x - sh_w, config.GROUND_Y - sh_h))

    # ---- 玩家标记（脚下的圈）----
    if decor:
        ring = pygame.Surface((W + 26, 16), pygame.SRCALPHA)
        pygame.draw.ellipse(ring, (*pcol, 70), (0, 0, W + 26, 16), 2)
        surface.blit(ring, (x - (W + 26) / 2, config.GROUND_Y - 6))

    if f.dead:
        _draw_ko(surface, f, char, x, y, sx, pcol)
        return

    # 闪白（刚被打中）
    flashing = f.flash > 0
    if f.invuln > 0 and int(t * 30) % 2 == 0 and not flashing:
        return  # 无敌时闪烁

    body = shade(char.color, 1.28 if flashing else 1.0)
    dark = shade(char.color, 0.62)
    accent = char.accent
    if flashing:
        body = dark = accent = (255, 255, 255)

    lean = -sx * 3 + f.vel.x * 0.004
    if f.hitstun > 0:
        lean -= sx * 8
    if f.blocking:
        lean -= sx * 4

    hip_y = -H * 0.44
    shoulder_y = -H * 0.79
    head_y = -H * 0.91
    head_r = W * 0.27

    def P(dx, dy):
        return (x + sx * dx + lean, y + dy)

    # ---- 腿 ----
    if not f.on_ground:
        leg_a, leg_b = (W * 0.16, -H * 0.11), (-W * 0.20, -H * 0.06)
    else:
        sw = math.sin(f.walk_phase) * W * 0.24
        leg_a = (W * 0.15 + sw, 0)
        leg_b = (-W * 0.15 - sw, 0)
    for foot in (leg_b, leg_a):
        pygame.draw.line(surface, dark, P(-W * 0.06, hip_y), P(*foot), 9)
        pygame.draw.circle(surface, dark, P(*foot), 5)

    # ---- 围巾 / 披风（在身体后面）----
    flutter = math.sin(t * 5 + f.index) * 3
    cape_pts = [P(-W * 0.10, shoulder_y - 2),
                P(-W * 0.62 - abs(f.vel.x) * 0.02, shoulder_y + 16 + flutter),
                P(-W * 0.30, hip_y + 4)]
    pygame.draw.polygon(surface, shade(char.color, 0.5), cape_pts)

    # ---- 身体 ----
    torso = [P(W * 0.34, shoulder_y),
             P(-W * 0.30, shoulder_y),
             P(-W * 0.26, hip_y + 2),
             P(W * 0.30, hip_y + 2)]
    pygame.draw.polygon(surface, body, torso)
    pygame.draw.polygon(surface, shade(char.color, 0.45), torso, 2)

    # 腰带
    pygame.draw.line(surface, accent, P(W * 0.30, hip_y + 4), P(-W * 0.26, hip_y + 4), 3)

    # ---- 头 ----
    head_c = P(0, head_y)
    pygame.draw.circle(surface, body, head_c, head_r)
    pygame.draw.circle(surface, shade(char.color, 0.45), head_c, head_r, 2)
    _draw_head_gear(surface, char, head_c, head_r, sx, accent, dark, t)

    # 眼睛
    eye_col = (250, 250, 255) if not flashing else (60, 60, 60)
    if f.hitstun > 0:
        for ex in (0.0, 0.55):
            pygame.draw.line(surface, eye_col,
                             (head_c[0] + sx * head_r * (0.05 + ex * 0.5) - 3,
                              head_c[1] - 2),
                             (head_c[0] + sx * head_r * (0.05 + ex * 0.5) + 3,
                              head_c[1] + 3), 2)
    else:
        pygame.draw.circle(surface, eye_col,
                           (int(head_c[0] + sx * head_r * 0.42), int(head_c[1] - 2)), 3)

    # ---- 武器手臂 ----
    swing = _attack_swing(f)
    _draw_weapon_arm(surface, f, char, P, shoulder_y, swing, sx, accent, dark, body, t)

    # ---- 防御盾（身前一道半透明的竖盾）----
    if f.blocking:
        sw = max(10, int(W * 0.2))
        sh_h = int(H * 0.66)
        pad = 12
        sh = pygame.Surface((sw + pad * 2, sh_h + pad * 2), pygame.SRCALPHA)
        rect = pygame.Rect(pad, pad, sw, sh_h)
        pygame.draw.ellipse(sh, (*accent, 55), rect.inflate(10, 4))
        pygame.draw.ellipse(sh, (*accent, 210), rect, 2)
        pygame.draw.ellipse(sh, (255, 255, 255, 90), rect.inflate(-4, -10), 1)
        surface.blit(sh, (x + sx * W * 0.62 - (sw + pad * 2) / 2,
                          y - H * 0.55 - (sh_h + pad * 2) / 2))

    # ---- 头顶玩家标志 ----
    if decor:
        tri = [(x - 9, y - H - 22), (x + 9, y - H - 22), (x, y - H - 10)]
        pygame.draw.polygon(surface, pcol, tri)
        pygame.draw.polygon(surface, shade(pcol, 0.5), tri, 2)

    # ---- 出招轨迹（近战才有，远战靠弹道表现）----
    if f.action and f.action.attack.projectile is None and f.action.attack.damage > 0:
        _draw_slash(surface, f, x, y, sx, accent)


def _attack_swing(f):
    """返回 -0.4 ~ 1.0：负数=预备（往后拉），1=完全挥出"""
    a = f.action
    if not a:
        return 0.0
    atk = a.attack
    if a.t < atk.startup:
        k = a.t / max(0.001, atk.startup)
        return -0.45 * k
    if a.t < atk.startup + atk.active:
        return 1.0
    k = (a.t - atk.startup - atk.active) / max(0.001, atk.recovery)
    return max(0.0, 1.0 - k)


def _draw_slash(surface, f, x, y, sx, accent):
    a = f.action
    if not a.is_active:
        return
    atk = a.attack
    reach = max(atk.box[2], 40) * 0.95
    r = int(reach)
    arc_surf = pygame.Surface((r * 2 + 20, r * 2 + 20), pygame.SRCALPHA)
    c = (r + 10, r + 10)
    col = (*accent, 190)
    rect = pygame.Rect(c[0] - r, c[1] - r, r * 2, r * 2)
    if sx > 0:
        start, stop = math.radians(-70), math.radians(40)
    else:
        start, stop = math.radians(140), math.radians(250)
    pygame.draw.arc(arc_surf, col, rect, start, stop, 7)
    surface.blit(arc_surf, (x - c[0], y - f.char.height * 0.72 - c[1]))


def _draw_head_gear(surface, char, head_c, head_r, sx, accent, dark, t):
    """每个职业的头饰"""
    key = char.key
    hx, hy = head_c
    if key == "mage":
        hat = [(hx - head_r * 1.05, hy - head_r * 0.55),
               (hx + head_r * 1.05, hy - head_r * 0.55),
               (hx + sx * head_r * 0.9, hy - head_r * 2.5)]
        pygame.draw.polygon(surface, dark, hat)
        pygame.draw.polygon(surface, shade(dark, 1.4), hat, 2)
        pygame.draw.circle(surface, accent, (int(hx + sx * head_r * 0.1), int(hy - head_r * 2.45)), 3)
    elif key == "warrior":
        # 头盔 + 顶上羽饰
        pygame.draw.arc(surface, shade(dark, 1.3),
                        pygame.Rect(int(hx - head_r - 2), int(hy - head_r - 3),
                                    (head_r + 2) * 2, (head_r + 2) * 2),
                        math.radians(5), math.radians(175), 5)
        pygame.draw.line(surface, accent, (hx, hy - head_r - 1),
                         (hx - sx * head_r * 1.1, hy - head_r * 2.1), 4)
    elif key == "archer":
        # 兜帽
        hood = [(hx - head_r * 1.1, hy + head_r * 0.2),
                (hx, hy - head_r * 1.65),
                (hx + head_r * 1.1, hy + head_r * 0.2)]
        pygame.draw.polygon(surface, dark, hood)
        pygame.draw.polygon(surface, shade(dark, 1.35), hood, 2)
    elif key == "assassin":
        # 面罩 + 发带
        pygame.draw.polygon(surface, dark,
                            [(hx - head_r, hy + head_r * 0.15),
                             (hx + head_r, hy + head_r * 0.15),
                             (hx + head_r * 0.7, hy + head_r * 0.95),
                             (hx - head_r * 0.7, hy + head_r * 0.95)])
        pygame.draw.line(surface, accent, (hx - head_r, hy - head_r * 0.3),
                         (hx + head_r, hy - head_r * 0.3), 3)
        pygame.draw.line(surface, accent, (hx - sx * head_r, hy - head_r * 0.2),
                         (hx - sx * head_r * 1.9, hy + head_r * 0.8 + math.sin(t * 6) * 3), 3)
    elif key == "ninja":
        # 头巾 + 脑后两条飘带 + 面罩
        pygame.draw.polygon(surface, dark,
                            [(hx - head_r, hy + head_r * 0.2),
                             (hx + head_r, hy + head_r * 0.2),
                             (hx + head_r * 0.7, hy + head_r * 0.95),
                             (hx - head_r * 0.7, hy + head_r * 0.95)])
        pygame.draw.rect(surface, accent,
                         pygame.Rect(int(hx - head_r * 1.05), int(hy - head_r * 0.55),
                                     int(head_r * 2.1), int(head_r * 0.44)),
                         border_radius=3)
        for k in (0.0, 1.0):
            tail = (hx - sx * head_r * (1.8 + k * 0.45),
                    hy - head_r * (0.25 - k * 0.75) + math.sin(t * 7 + k * 1.4) * 4)
            pygame.draw.line(surface, accent,
                             (hx - sx * head_r * 1.0, hy - head_r * 0.35), tail, 3)


def _draw_weapon_arm(surface, f, char, P, shoulder_y, swing, sx, accent, dark, body, t):
    """持武器的那条手臂 + 武器本体"""
    key = char.key
    sh = P(0, shoulder_y + 4)

    # 挥动角度：0 = 水平朝前，正 = 朝下
    if swing < 0:
        ang = 1.05 - swing * 0.9          # 往后拉
    else:
        ang = 1.05 - swing * 1.15         # 挥出
    reach = char.width * 0.85
    hand = (sh[0] + sx * math.cos(ang) * reach,
            sh[1] + math.sin(ang) * reach)

    # 手臂
    pygame.draw.line(surface, shade(char.color, 0.9), sh, hand, 9)
    pygame.draw.circle(surface, shade(char.color, 0.9), hand, 5)

    # 另一只手（平衡用）
    other = P(-char.width * 0.30, shoulder_y + char.height * 0.20 - swing * 6)
    pygame.draw.line(surface, shade(char.color, 0.75), sh, other, 7)
    pygame.draw.circle(surface, shade(char.color, 0.75), other, 4)

    if key == "warrior":
        # 待机时剑斜举在身前；挥出时变成向前平斩
        k = max(0.0, min(1.0, swing))
        tip_x = hand[0] + sx * (30 + 30 * k)
        tip_y = hand[1] - 44 + 56 * k
        tip = (tip_x, tip_y)
        pygame.draw.line(surface, (226, 232, 245), hand, tip, 7)
        pygame.draw.line(surface, (255, 255, 255), hand, tip, 2)
        # 护手
        gx = hand[0] + sx * (6 + 6 * k)
        gy = hand[1] - 10 + 12 * k
        pygame.draw.line(surface, accent, (gx - sx * 9, gy + 9), (gx + sx * 9, gy - 9), 4)
    elif key == "mage":
        # 法杖竖直握着，杖头在上面
        tip = (hand[0] + sx * 8, hand[1] - 58)
        pygame.draw.line(surface, (168, 138, 96), hand, tip, 5)
        gl = glow(accent, 26)
        surface.blit(gl, (tip[0] - 26, tip[1] - 26))
        pygame.draw.circle(surface, accent, (int(tip[0]), int(tip[1])), 7)
        pygame.draw.circle(surface, (255, 255, 255), (int(tip[0]), int(tip[1])), 3)
    elif key == "archer":
        # 弓：以 hand 为圆心画弧
        r = 34
        bx = hand[0] + sx * 6
        rect = pygame.Rect(int(bx - r), int(hand[1] - r), r * 2, r * 2)
        if sx > 0:
            pygame.draw.arc(surface, (196, 156, 96), rect, math.radians(-70),
                            math.radians(70), 5)
        else:
            pygame.draw.arc(surface, (196, 156, 96), rect, math.radians(110),
                            math.radians(250), 5)
        pygame.draw.line(surface, (230, 230, 230),
                         (bx, hand[1] - r * 0.94), (bx, hand[1] + r * 0.94), 1)
        # 箭袋
        q = P(-char.width * 0.34, shoulder_y + char.height * 0.05)
        pygame.draw.line(surface, (120, 90, 60), q, (q[0] - sx * 6, q[1] - 22), 8)
    elif key == "assassin":
        for sign in (-1, 1):
            tip = (hand[0] + sx * math.cos(ang + sign * 0.5) * 30,
                   hand[1] + math.sin(ang + sign * 0.5) * 30)
            pygame.draw.line(surface, accent, hand, tip, 4)
            pygame.draw.circle(surface, (255, 255, 255), (int(tip[0]), int(tip[1])), 2)
    elif key == "ninja":
        # 手里剑（四角星）：待机时在手上转，出招时往前甩
        k = max(0.0, swing)
        cx = hand[0] + sx * (8 + 22 * k)
        cy = hand[1] - 4 - 8 * k
        r_out, r_in = 13, 5
        pts = []
        for i in range(8):
            a = -math.pi / 2 + i * math.pi / 4 + t * 5.0 * (0.35 + k)
            rr = r_out if i % 2 == 0 else r_in
            pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
        pygame.draw.polygon(surface, accent, pts)
        pygame.draw.polygon(surface, (250, 252, 255), pts, 2)
        # 后腰的短刀
        knife = P(-char.width * 0.26, shoulder_y + char.height * 0.34)
        pygame.draw.line(surface, (226, 232, 245), knife,
                         (knife[0] - sx * 9, knife[1] + 18), 4)


def _draw_ko(surface, f, char, x, y, sx, pcol):
    """倒地"""
    W, H = char.width, char.height
    body = shade(char.color, 0.8)
    pygame.draw.ellipse(surface, body,
                        pygame.Rect(int(x - H * 0.42), int(y - W * 0.5), int(H * 0.84), int(W * 0.62)))
    head_c = (int(x - sx * H * 0.40), int(y - W * 0.22))
    pygame.draw.circle(surface, body, head_c, int(W * 0.26))
    pygame.draw.circle(surface, shade(char.color, 0.45), head_c, int(W * 0.26), 2)
    for dx in (-4, 4):
        pygame.draw.line(surface, (60, 60, 70), (head_c[0] + dx - 2, head_c[1] - 3),
                         (head_c[0] + dx + 2, head_c[1] + 3), 2)
    pygame.draw.line(surface, char.accent, (int(x + sx * H * 0.3), int(y - 6)),
                     (int(x + sx * H * 0.46), int(y - 2)), 5)


# =========================================================
# 弹道
# =========================================================
def draw_projectile(surface, p):
    spec = p.spec
    col = p.owner.char.accent
    x, y = p.pos.x, p.pos.y
    r = max(3, int(spec.radius * spec.scale))

    # 拖尾
    for i, tp in enumerate(p.trail[:-1]):
        k = (i + 1) / max(1, len(p.trail))
        rr = max(1, int(r * k * 0.85))
        c = shade(col, 0.5 + 0.5 * k)
        pygame.draw.circle(surface, c, (int(tp.x), int(tp.y)), rr)

    kind = spec.kind
    if kind == "arrow":
        ang = math.atan2(p.vel.y, p.vel.x)
        tip = (x + math.cos(ang) * 22, y + math.sin(ang) * 22)
        tail = (x - math.cos(ang) * 22, y - math.sin(ang) * 22)
        pygame.draw.line(surface, (222, 208, 170), tail, tip, 3)
        pygame.draw.polygon(surface, col, [
            tip,
            (x + math.cos(ang + 2.5) * 9, y + math.sin(ang + 2.5) * 9),
            (x + math.cos(ang - 2.5) * 9, y + math.sin(ang - 2.5) * 9)])
    elif kind == "wave":
        # 月牙剑气
        w, h = r * 1.5, r * 2.6
        pts = []
        for i in range(12):
            a = -1.15 + 2.3 * i / 11
            pts.append((x + math.cos(a) * w * 0.55, y + math.sin(a) * h))
        pygame.draw.lines(surface, col, False, pts, 6)
        pygame.draw.lines(surface, (255, 255, 255), False,
                          [(px + 2, py) for px, py in pts], 2)
    elif kind == "spike":
        ang = math.atan2(p.vel.y, p.vel.x)
        tip = (x + math.cos(ang) * r * 1.8, y + math.sin(ang) * r * 1.8)
        l = (x + math.cos(ang + 2.2) * r, y + math.sin(ang + 2.2) * r)
        rr = (x + math.cos(ang - 2.2) * r, y + math.sin(ang - 2.2) * r)
        pygame.draw.polygon(surface, (200, 240, 255), [tip, l, rr])
        pygame.draw.polygon(surface, (120, 190, 230), [tip, l, rr], 2)
    elif kind == "shuriken":
        pts = []
        for i in range(4):
            a = p.rot + i * math.pi / 2
            pts.append((x + math.cos(a) * r * 1.4, y + math.sin(a) * r * 1.4))
            a2 = a + math.pi / 4
            pts.append((x + math.cos(a2) * r * 0.5, y + math.sin(a2) * r * 0.5))
        pygame.draw.polygon(surface, col, pts)
    else:  # orb
        gl = glow(col, r * 2.2)
        surface.blit(gl, (x - r * 2.2, y - r * 2.2))
        pygame.draw.circle(surface, col, (int(x), int(y)), r)
        pygame.draw.circle(surface, (255, 255, 255), (int(x - r * 0.25), int(y - r * 0.25)),
                           max(2, r // 3))


# =========================================================
# 特效
# =========================================================
def draw_effects(surface, fx):
    for it in fx.items:
        if isinstance(it, entities.Particle):
            k = max(0.0, it.life / it.max_life)
            c = shade(it.color, 0.35 + 0.75 * k)
            pygame.draw.circle(surface, c, (int(it.pos.x), int(it.pos.y)),
                               max(1, int(it.size * (0.4 + 0.6 * k))))
        elif isinstance(it, entities.Ring):
            k = max(0.0, it.life / it.max_life)
            r = max(1, int(it.radius))
            col = shade(it.color, 0.5 + 0.9 * k)
            surf = pygame.Surface((r * 2 + 6, r * 2 + 6), pygame.SRCALPHA)
            pygame.draw.circle(surf, (*col, int(200 * k)), (r + 3, r + 3), r,
                               max(1, int(it.width * k + 0.5)))
            surface.blit(surf, (it.pos.x - r - 3, it.pos.y - r - 3))
        elif isinstance(it, entities.FloatText):
            k = max(0.0, it.life / it.max_life)
            draw_text(surface, it.text, it.size, it.color, (int(it.pos.x), int(it.pos.y)),
                      anchor="center", bold=True, shadow=True, alpha=int(255 * min(1.0, k * 1.6)))
        elif isinstance(it, entities.Smoke):
            k = max(0.0, it.life / it.max_life)
            r = max(2, int(it.radius))
            surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(surf, (*it.color, int(110 * k)), (r, r), r)
            surface.blit(surf, (it.pos.x - r, it.pos.y - r))
        else:  # _MuzzleFlash 之类
            k = max(0.0, getattr(it, "life", 0.0) / 0.12)
            r = max(2, int(getattr(it, "radius", 10)))
            surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(surf, (*getattr(it, "color", (255, 255, 255)), int(150 * k)),
                               (r, r), r)
            surface.blit(surf, (it.pos.x - r, it.pos.y - r))


def draw_hitbox_debug(surface, f):
    """调试用：画出攻击判定框和身体框（config.SHOW_HITBOX = True 时）"""
    pygame.draw.rect(surface, (80, 255, 120), f.rect, 1)
    box = f.hitbox_rect()
    if box:
        pygame.draw.rect(surface, (255, 80, 80), box, 2)
