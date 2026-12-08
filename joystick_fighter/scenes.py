# -*- coding: utf-8 -*-
"""
scenes.py — 每个界面
=========================================================
        TitleScene      标题界面：检查接线、显示实时摇杆值
        SelectScene     选人界面
        BattleScene     对战
        ResultScene     结算
        CalibrateScene  摇杆校准（--calibrate 进入，上课排查接线用）

每个场景都要实现：handle_inputs(inputs) / update(dt) / draw(surface)
"""

from __future__ import annotations

import math
import random

import pygame

import art
import battle as battle_mod
import config
from characters import CHARACTERS, Character
from entities import Fighter
from hud import Hud


# =========================================================
# 基类
# =========================================================
class Scene:
    def __init__(self, app):
        self.app = app
        self.t = 0.0
        self.inputs = []

    def enter(self):
        pass

    def handle_inputs(self, inputs):
        self.inputs = inputs

    def update(self, dt):
        self.t += dt

    def draw(self, surface):
        pass


def _draw_panel(surface, rect, color=(18, 18, 30, 200), border=(70, 70, 100), radius=12, width=2):
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(s, color, s.get_rect(), border_radius=radius)
    surface.blit(s, rect.topleft)
    pygame.draw.rect(surface, border, rect, width, border_radius=radius)


def _wrap(text, size, max_w, bold=False):
    """按像素宽度折行（中文按字符折）"""
    lines, cur = [], ""
    for ch in text:
        trial = cur + ch
        if art.measure(trial, size, bold)[0] > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


# =========================================================
# 标题 / 连接检查
# =========================================================
class TitleScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.join = [False, False]
        self.hint_t = 0.0
        self.hold_down = 0.0
        self.deco = [
            Fighter(0, CHARACTERS[0], 150, 1),
            Fighter(1, CHARACTERS[3], config.SCREEN_W - 150, -1),
        ]
        for f in self.deco:
            f.pos.y = config.GROUND_Y

    def enter(self):
        self.app.training = False

    def handle_inputs(self, inputs):
        super().handle_inputs(inputs)
        alive = getattr(self.app.board, "alive", True)
        for i, inp in enumerate(inputs):
            if not inp.connected:
                self.join[i] = False
                continue
            if inp.is_menu_confirm():
                self.join[i] = True
        if all(self.join) and alive:
            self.app.set_scene(SelectScene(self.app))

    def update(self, dt):
        super().update(dt)
        self.hint_t = (self.hint_t + dt) % 1.6
        for f in self.deco:
            f.anim_t += dt

        # 两人同时按住"下"1 秒 = 进训练场（练搓招，不掉血）
        held = (len(self.inputs) >= 2
                and all(i.connected and i.y < -0.7 for i in self.inputs))
        self.hold_down = self.hold_down + dt if held else 0.0
        if self.hold_down > 1.0:
            self.app.training = True
            self.app.set_scene(SelectScene(self.app))

    def draw(self, surface):
        art.draw_backdrop(surface, self.t)

        # 底部两个"看板角色"
        for f in self.deco:
            art.draw_fighter(surface, f, self.t)

        # 标题
        pop = 1.0 + 0.02 * math.sin(self.t * 2.0)
        art.draw_text(surface, "双摇杆格斗", int(86 * pop), (255, 245, 230),
                      (config.SCREEN_W // 2, 92), anchor="center", bold=True, shadow=True)
        art.draw_text(surface, "J O Y S T I C K   A R E N A", 19, (184, 178, 214),
                      (config.SCREEN_W // 2, 166), anchor="center", bold=True)

        # ---- 左：操作说明 ----
        left = pygame.Rect(302, 196, 330, 268)
        _draw_panel(surface, left, (16, 16, 28, 205), (74, 76, 110))
        art.draw_text(surface, "操作说明（摇杆专用）", 20, config.COLOR_GOLD,
                      (left.left + 16, left.top + 12), bold=True)
        rows = [
            ("摇杆 ← →", "左右移动"),
            ("摇杆 ↑", "跳跃"),
            ("按住 ↓", "防御（减伤 75%）"),
            ("摇杆自带按键", "普通攻击 / 锁定"),
            ("↓ → + 攻击键", "技能一"),
            ("↓ ← + 攻击键", "技能二"),
            ("外接大按键", "冲刺闪避"),
        ]
        y = left.top + 48
        for k, v in rows:
            art.draw_text(surface, k, 16, (200, 205, 230), (left.left + 16, y))
            art.draw_text(surface, v, 16, (255, 218, 150), (left.left + 154, y))
            y += 27

        # ---- 右：硬件状态 ----
        right = pygame.Rect(652, 196, 330, 268)
        _draw_panel(surface, right, (16, 16, 28, 205), (74, 76, 110))
        art.draw_text(surface, "硬件状态", 20, config.COLOR_GOLD,
                      (right.left + 16, right.top + 12), bold=True)

        board = self.app.board
        msg = getattr(board, "message", "")
        alive = getattr(board, "alive", True)
        status_col = (120, 230, 150) if alive else (255, 150, 120)
        art.draw_text(surface, "● 已连接" if alive else "● 未连接", 16, status_col,
                      (right.left + 16, right.top + 46), bold=True)
        y = right.top + 70
        for line in _wrap(msg, 14, right.w - 32):
            art.draw_text(surface, line, 14, config.COLOR_TEXT_DIM, (right.left + 16, y))
            y += 20

        proto = getattr(board, "protocol", 0)
        proto_txt = {8: "8 字段（含外接大按键）", 6: "6 字段（旧固件，双击冲刺）",
                     3: "3 字段（单摇杆）"}.get(proto, "等待数据…")
        art.draw_text(surface, "协议：" + proto_txt, 14, (190, 196, 220),
                      (right.left + 16, y + 6))
        if proto == 6:
            art.draw_text(surface, "没有大按键：冲刺请用“前前”双击", 14, (255, 200, 140),
                          (right.left + 16, y + 28))
        elif proto == 3:
            art.draw_text(surface, "只收到 1 个摇杆：检查玩家2 的 A2/A3/D8", 14,
                          (255, 170, 140), (right.left + 16, y + 28))

        # 实时数值
        y = right.top + 176
        for i, inp in enumerate(self.inputs):
            pcol = art._player_color(i)
            label_col = (120, 230, 150) if self.join[i] else pcol
            art.draw_text(surface, f"P{i + 1}", 17, label_col, (right.left + 16, y), bold=True)
            if inp.connected:
                txt = (f"x{inp.x:+.2f} y{inp.y:+.2f}  {inp.tag or '—':<2}  "
                       f"键{'●' if inp.button else '○'} 大{'●' if inp.button2 else '○'}")
                col = (200, 205, 230)
            else:
                txt = "无数据"
                col = (255, 140, 120)
            art.draw_text(surface, txt, 14, col, (right.left + 50, y + 2))
            if self.join[i]:
                art.draw_text(surface, "已就绪", 14, (120, 230, 150),
                              (right.right - 16, y + 1), anchor="topright", bold=True)
            y += 46

        # ---- 开始提示 ----
        blink = 0.5 + 0.5 * math.sin(self.t * 4)
        art.draw_text(surface, "两位玩家各按一下【攻击键】开始", 30,
                      art.lerp_color((150, 150, 175), (255, 236, 180), blink),
                      (config.SCREEN_W // 2, 534), anchor="center", bold=True, shadow=True)
        held = min(1.0, self.hold_down / 1.0)
        hint_col = art.lerp_color((120, 124, 150), (140, 230, 170), held)
        art.draw_text(surface, "两人同时按住【↓】1 秒 → 训练场（练搓招，不掉血）", 16,
                      hint_col, (config.SCREEN_W // 2, 572), anchor="center")
        art.draw_text(surface, "ESC 退出（键盘只用于退出/调试，游戏内不用键盘）",
                      15, (120, 120, 145), (config.SCREEN_W // 2, 602), anchor="center")

    def _stick_dot(self, surface, pos, inp, index):
        r = 16
        pygame.draw.circle(surface, (26, 26, 40), pos, r)
        pygame.draw.circle(surface, (80, 82, 110), pos, r, 1)
        dx = inp.x * r * 0.9 if inp.connected else 0
        dy = -inp.y * r * 0.9 if inp.connected else 0
        pygame.draw.circle(surface, art._player_color(index),
                           (int(pos[0] + dx), int(pos[1] + dy)), 5)


# =========================================================
# 选人
# =========================================================
class SelectScene(Scene):
    CARD_W, CARD_H = 206, 320
    GAP = 18
    TOP = 148

    def __init__(self, app):
        super().__init__(app)
        total = len(CHARACTERS) * self.CARD_W + (len(CHARACTERS) - 1) * self.GAP
        self.start_x = (config.SCREEN_W - total) // 2
        self.sel = [0, 1]
        self.locked = [False, False]
        self.move_cd = [0.0, 0.0]
        self.ready_t = 0.0
        self.dummies = []
        for c in CHARACTERS:
            f = Fighter(0, c, 0, 1)
            f.pos.update(76, 180)
            self.dummies.append(f)
        # 三条属性的最大值，用来画比例条
        self.max_hp = max(c.max_hp for c in CHARACTERS)
        self.max_pow = max(c.power for c in CHARACTERS)
        self.max_mob = max(c.mobility for c in CHARACTERS)

    def enter(self):
        self.app.facings = (1, -1)

    # -----------------------------------------------------
    def handle_inputs(self, inputs):
        super().handle_inputs(inputs)
        for i, inp in enumerate(inputs):
            if not inp.connected or self.locked[i]:
                continue
            if inp.is_menu_confirm():
                self.locked[i] = True

    def update(self, dt):
        super().update(dt)
        for i in range(2):
            self.move_cd[i] = max(0.0, self.move_cd[i] - dt)
            if self.locked[i] or i >= len(self.inputs):
                continue
            inp = self.inputs[i]
            if not inp.connected:
                continue
            if abs(inp.x) > 0.55 and self.move_cd[i] <= 0.0:
                step = 1 if inp.x > 0 else -1
                self.sel[i] = (self.sel[i] + step) % len(CHARACTERS)
                self.move_cd[i] = 0.22
        if all(self.locked):
            self.ready_t += dt
            if self.ready_t > 0.75:
                self.app.start_battle(CHARACTERS[self.sel[0]], CHARACTERS[self.sel[1]],
                                      training=getattr(self.app, "training", False))

    # -----------------------------------------------------
    def draw(self, surface):
        art.draw_backdrop(surface, self.t)
        overlay = pygame.Surface((config.SCREEN_W, config.SCREEN_H), pygame.SRCALPHA)
        overlay.fill((8, 8, 18, 165))
        surface.blit(overlay, (0, 0))

        art.draw_text(surface, "选 择 角 色", 40, (255, 244, 226),
                      (config.SCREEN_W // 2, 52), anchor="center", bold=True, shadow=True)
        if getattr(self.app, "training", False):
            art.draw_text(surface, "训练场模式 · 不掉血，放心练", 18, (140, 230, 170),
                          (config.SCREEN_W // 2, 92), anchor="center", bold=True)
            art.draw_text(surface, "摇杆左右切换 · 按攻击键锁定", 16, config.COLOR_TEXT_DIM,
                          (config.SCREEN_W // 2, 116), anchor="center")
        else:
            art.draw_text(surface, "摇杆左右切换 · 按攻击键锁定", 17, config.COLOR_TEXT_DIM,
                          (config.SCREEN_W // 2, 96), anchor="center")

        for i, char in enumerate(CHARACTERS):
            self._draw_card(surface, i, char)

        self._draw_info(surface, 0, pygame.Rect(150, 496, 430, 100))
        self._draw_info(surface, 1, pygame.Rect(700, 496, 430, 100))

        if all(self.locked):
            art.draw_text(surface, "准备开始！", 34, (255, 236, 170),
                          (config.SCREEN_W // 2, 640), anchor="center", bold=True,
                          shadow=True)

    def _card_rect(self, i):
        return pygame.Rect(self.start_x + i * (self.CARD_W + self.GAP), self.TOP,
                           self.CARD_W, self.CARD_H)

    def _draw_card(self, surface, i, char):
        rect = self._card_rect(i)
        picked_by = [p for p in range(2) if self.sel[p] == i]
        hover = bool(picked_by)

        body = pygame.Surface(rect.size, pygame.SRCALPHA)
        bg_col = (30, 28, 46, 225) if hover else (16, 16, 26, 190)
        pygame.draw.rect(body, bg_col, body.get_rect(), border_radius=14)
        surface.blit(body, rect.topleft)

        # 选择者颜色的边框（两人选同一个角色时画两层）
        for p in picked_by:
            inset = 0 if p == 0 else 3
            pygame.draw.rect(surface, art._player_color(p), rect.inflate(-inset * 2, -inset * 2),
                             3 if p == 0 else 2, border_radius=14 - inset)
        if not picked_by:
            pygame.draw.rect(surface, (60, 62, 86), rect, 1, border_radius=14)

        # 角色立绘
        f = self.dummies[i]
        f.pos.update(rect.centerx, rect.top + 236)
        f.anim_t = self.t + i
        f.walk_phase = math.sin(self.t * 1.6 + i) * 0.25
        f.facing = 1
        art.draw_fighter(surface, f, self.t, decor=False)

        # 名字 / 定位
        art.draw_text(surface, char.name, 25, char.accent, (rect.centerx, rect.top + 8),
                      anchor="midtop", bold=True, shadow=True)
        for line_i, line in enumerate(_wrap(char.role, 12, rect.w - 20)):
            art.draw_text(surface, line, 12, config.COLOR_TEXT_DIM,
                          (rect.centerx, rect.top + 40 + line_i * 15), anchor="midtop")

        # 属性条
        y = rect.bottom - 68
        stats = (("生命", char.max_hp / self.max_hp, config.COLOR_HP),
                 ("攻击", char.power / self.max_pow, (255, 180, 110)),
                 ("速度", char.mobility / self.max_mob, config.COLOR_ENERGY))
        for label, ratio, col in stats:
            art.draw_text(surface, label, 12, (170, 172, 196), (rect.left + 12, y))
            bar = pygame.Rect(rect.left + 44, y + 3, rect.w - 58, 8)
            art.rrect(surface, bar, (40, 40, 54), radius=4)
            w = max(2, int(bar.w * max(0.05, min(1.0, ratio))))
            art.rrect(surface, pygame.Rect(bar.left, bar.top, w, bar.h), col, radius=4)
            y += 19

        # 锁定标记
        for p in range(2):
            if self.locked[p] and self.sel[p] == i:
                tag = pygame.Rect(0, 0, 62, 22)
                tag.midtop = (rect.centerx + (-40 if p == 0 else 40), rect.bottom + 6)
                art.rrect(surface, tag, art.shade(art._player_color(p), 0.5), radius=6)
                art.draw_text(surface, f"P{p + 1} 锁定", 13, (255, 255, 255),
                              tag.center, anchor="center", bold=True)
            elif self.sel[p] == i:
                # 光标三角
                cx = rect.centerx + (-26 if p == 0 else 26)
                cy = rect.top - 8 + math.sin(self.t * 6 + p) * 3
                pts = [(cx - 9, cy - 14), (cx + 9, cy - 14), (cx, cy)]
                pygame.draw.polygon(surface, art._player_color(p), pts)

    def _draw_info(self, surface, p, rect):
        _draw_panel(surface, rect, (14, 14, 24, 210), art.shade(art._player_color(p), 0.8))
        char = CHARACTERS[self.sel[p]]
        art.draw_text(surface, f"P{p + 1}", 16, art._player_color(p),
                      (rect.left + 14, rect.top + 10), bold=True)
        art.draw_text(surface, char.name, 20, config.COLOR_TEXT,
                      (rect.left + 48, rect.top + 7), bold=True)
        state = "已锁定" if self.locked[p] else "选择中…"
        art.draw_text(surface, state, 14,
                      (120, 230, 150) if self.locked[p] else config.COLOR_TEXT_DIM,
                      (rect.right - 14, rect.top + 10), anchor="topright")

        rows = [
            (f"{char.skill1.name}", f"↓→ + 攻击键   耗能 {int(char.skill1.energy)}"),
            (f"{char.skill2.name}", f"↓← + 攻击键   耗能 {int(char.skill2.energy)}"),
            (f"{char.air_attack.name}", f"空中 + 攻击键"),
        ]
        y = rect.top + 38
        for name, how in rows:
            art.draw_text(surface, name, 15, char.accent, (rect.left + 14, y))
            art.draw_text(surface, how, 14, config.COLOR_TEXT_DIM, (rect.left + 132, y + 1))
            y += 20


# =========================================================
# 对战
# =========================================================
class BattleScene(Scene):
    def __init__(self, app, char1: Character, char2: Character, training: bool = False):
        super().__init__(app)
        self.battle = battle_mod.Battle(char1, char2)
        self.battle.training = training
        self.battle.infinite_hp = training
        self.battle.extra_buttons = bool(getattr(app.board, "extra_buttons_available",
                                                 lambda: False)())
        if not training:
            self.battle.on_match_end = self._on_match_end
        self.hud = Hud()
        self.world = pygame.Surface((config.SCREEN_W, config.SCREEN_H)).convert()
        self.end_t = None
        self.rng = random.Random()
        self.meta = None
        self.paused = False

    def enter(self):
        self.app.facings = tuple(f.facing for f in self.battle.fighters)

    def handle_inputs(self, inputs):
        super().handle_inputs(inputs)

    def toggle_pause(self):
        if self.battle.state != "over" and not self.end_t:
            self.paused = not self.paused

    def _on_match_end(self, winner):
        self.end_t = 1.8
        self.meta = winner

    def update(self, dt):
        super().update(dt)
        if self.paused:
            return
        if len(self.inputs) >= 2:
            self.battle.connected = [bool(self.inputs[0].connected),
                                     bool(self.inputs[1].connected)]
        if hasattr(self.app.board, "set_chars"):
            self.app.board.set_chars([f.char for f in self.battle.fighters])
        self.battle.update(dt, self.inputs)
        self.hud.update(dt, self.battle)

        # 让模拟器/调试知道双方位置（真实硬件用不到）
        ctx = [(f.pos.x, f.pos.y) for f in self.battle.fighters]
        if hasattr(self.app.board, "context"):
            self.app.board.context = ctx
        self.app.facings = tuple(f.facing for f in self.battle.fighters)

        if self.end_t is not None:
            self.end_t -= dt
            if self.end_t <= 0:
                self.app.set_scene(ResultScene(self.app, self.battle))

    def draw(self, surface):
        world = self.world
        art.draw_backdrop(world, self.t)

        b = self.battle
        # 后面的角色先画（靠下 / 靠里的先画）
        order = sorted(b.fighters, key=lambda f: (f.pos.y, f.index))
        for f in order:
            art.draw_fighter(world, f, self.t)
        for p in b.projectiles:
            art.draw_projectile(world, p)
        art.draw_effects(world, b.fx)
        if config.SHOW_HITBOX:
            for f in b.fighters:
                art.draw_hitbox_debug(world, f)
            for p in b.projectiles:
                pygame.draw.rect(world, (255, 220, 80), p.rect, 1)

        # 震屏
        ox = oy = 0
        if b.shake > 0.2:
            ox = int(self.rng.uniform(-b.shake, b.shake) * 0.5)
            oy = int(self.rng.uniform(-b.shake, b.shake) * 0.4)
        surface.blit(world, (ox, oy))

        self.hud.draw(surface, b)

        # KO 之后压暗
        if b.state in ("ko", "over"):
            dim = pygame.Surface((config.SCREEN_W, config.SCREEN_H), pygame.SRCALPHA)
            dim.fill((10, 6, 16, 90))
            surface.blit(dim, (0, 0))

        if getattr(self.app, "show_move_list", False):
            draw_move_list(surface, b)

        if self.paused:
            dim = pygame.Surface((config.SCREEN_W, config.SCREEN_H), pygame.SRCALPHA)
            dim.fill((8, 8, 16, 190))
            surface.blit(dim, (0, 0))
            art.draw_text(surface, "暂 停", 66, (255, 244, 226),
                          (config.SCREEN_W // 2, 280), anchor="center",
                          bold=True, shadow=True)
            art.draw_text(surface, "P 继续    ESC 返回标题", 22, (200, 202, 226),
                          (config.SCREEN_W // 2, 356), anchor="center")


# =========================================================
# 出招表（F3 打开）
# =========================================================
def draw_move_list(surface, battle):
    rect = pygame.Rect((config.SCREEN_W - 980) // 2, 132, 980, 448)
    dim = pygame.Surface((config.SCREEN_W, config.SCREEN_H), pygame.SRCALPHA)
    dim.fill((6, 6, 14, 175))
    surface.blit(dim, (0, 0))
    _draw_panel(surface, rect, (14, 14, 24, 240), (92, 94, 132))
    art.draw_text(surface, "出 招 表", 28, (255, 244, 226),
                  (rect.centerx, rect.top + 12), anchor="midtop", bold=True, shadow=True)

    col_w = rect.w // 2
    for i, f in enumerate(battle.fighters):
        c = f.char
        x = rect.left + 30 + i * col_w
        art.draw_text(surface, f"P{i + 1}  {c.name}", 20, art._player_color(i),
                      (x, rect.top + 56), bold=True)
        art.draw_text(surface, c.role, 14, config.COLOR_TEXT_DIM,
                      (x + 96, rect.top + 61))
        rows = [
            ("摇杆 ← →", "移动"),
            ("摇杆 ↑", "跳跃" + ("（可二段跳）" if c.max_jumps > 1 else "")),
            ("按住 ↓", "防御（刚按下的瞬间 = 弹反）"),
            ("摇杆按键", f"普攻 {c.attacks[0].name}"),
            ("↓→ + 攻击键", f"{c.skill1.name}  能量{int(c.skill1.energy)}  冷却{c.skill1.cooldown:g}s"),
            ("↓← + 攻击键", f"{c.skill2.name}  能量{int(c.skill2.energy)}  冷却{c.skill2.cooldown:g}s"),
            ("空中 + 攻击键", c.air_attack.name),
            ("外接大按键", "冲刺 / 闪避（有无敌帧）"),
        ]
        y = rect.top + 92
        for k, v in rows:
            art.draw_text(surface, k, 15, (168, 172, 200), (x, y))
            art.draw_text(surface, v, 15, (236, 236, 248), (x + 128, y))
            y += 30
    art.draw_text(surface, "F3 关闭出招表", 14, (140, 142, 168),
                  (rect.centerx, rect.bottom - 26), anchor="center")


# =========================================================
# 结算
# =========================================================
class ResultScene(Scene):
    def __init__(self, app, battle):
        super().__init__(app)
        self.battle = battle
        self.winner = battle.winner
        self.wait = 0.0

    def enter(self):
        self.app.facings = (1, -1)

    def handle_inputs(self, inputs):
        super().handle_inputs(inputs)
        if self.wait < 0.9:
            return
        for inp in inputs:
            if inp.is_menu_confirm():
                self.app.set_scene(SelectScene(self.app))
                return

    def update(self, dt):
        super().update(dt)
        self.wait += dt

    def draw(self, surface):
        art.draw_backdrop(surface, self.t)
        overlay = pygame.Surface((config.SCREEN_W, config.SCREEN_H), pygame.SRCALPHA)
        overlay.fill((6, 6, 14, 190))
        surface.blit(overlay, (0, 0))

        if self.winner is None:
            art.draw_text(surface, "平 局", 72, (240, 240, 250),
                          (config.SCREEN_W // 2, 220), anchor="center", bold=True, shadow=True)
        else:
            pcol = art._player_color(self.winner.index)
            art.draw_text(surface, f"P{self.winner.index + 1} 获 胜",
                          72, pcol, (config.SCREEN_W // 2, 210), anchor="center",
                          bold=True, shadow=True)
            char = self.winner.char
            art.draw_text(surface, f"{char.name} · {char.role}", 24, (235, 232, 245),
                          (config.SCREEN_W // 2, 262), anchor="center")

        # 两个角色站台（P1 在左、P2 在右，中间留给文字）
        for f in self.battle.fighters:
            f.pos.y = config.GROUND_Y
            f.pos.x = 300 if f.index == 0 else config.SCREEN_W - 300
            f.facing = 1 if f.index == 0 else -1
            f.blocking = False
            f.action = None
            f.hitstun = 0.0
            f.dead = False
            art.draw_fighter(surface, f, self.t)

        # 比分
        cx = config.SCREEN_W // 2
        for i, f in enumerate(self.battle.fighters):
            for k in range(max(1, config.ROUNDS_TO_WIN)):
                filled = f.wins > k
                col = art._player_color(i) if filled else (60, 60, 80)
                bx = cx - 120 + i * 200 + k * 26
                pts = [(bx, 340), (bx + 10, 350), (bx, 360), (bx - 10, 350)]
                pygame.draw.polygon(surface, col, pts)

        # 角色信息卡
        for i, f in enumerate(self.battle.fighters):
            px = 170 if i == 0 else config.SCREEN_W - 170
            art.draw_text(surface, f"P{i + 1}  {f.char.name}", 22,
                          art._player_color(i), (px, 400), anchor="center", bold=True)
            art.draw_text(surface, f"剩余血量 {int(math.ceil(f.hp))} / {int(f.char.max_hp)}",
                          16, config.COLOR_TEXT_DIM, (px, 428), anchor="center")

        if self.wait > 0.9:
            blink = 0.5 + 0.5 * math.sin(self.t * 4)
            art.draw_text(surface, "按攻击键 → 重新选人", 26,
                          art.lerp_color((140, 140, 165), (255, 236, 180), blink),
                          (config.SCREEN_W // 2, 520), anchor="center", bold=True, shadow=True)
        art.draw_text(surface, "ESC 返回标题", 15, (120, 120, 145),
                      (config.SCREEN_W // 2, 578), anchor="center")


# =========================================================
# 摇杆校准（上课检查接线专用）
# =========================================================
class CalibrateScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.log = [[], []]
        self.prev_trig = [set(), set()]

    def handle_inputs(self, inputs):
        super().handle_inputs(inputs)
        for i, inp in enumerate(inputs):
            new = inp.triggers - self.prev_trig[i]
            for trg in new:
                self.log[i].append(trg)
                self.log[i] = self.log[i][-6:]
            self.prev_trig[i] = set(inp.triggers)

    def draw(self, surface):
        surface.fill((16, 16, 26))
        art.draw_text(surface, "摇杆校准 / 接线检查", 34, (255, 244, 226),
                      (config.SCREEN_W // 2, 30), anchor="midtop", bold=True)
        art.draw_text(surface, "① 松手时 x、y 应该接近 0.00    ② 向上推应该 y > 0（否则改 config.INVERT_Y）"
                               "    ③ 向左推应该 x < 0（否则改 config.INVERT_X）",
                      16, (190, 196, 220), (config.SCREEN_W // 2, 76), anchor="midtop")

        for i in range(2):
            self._panel(surface, i, pygame.Rect(60 + i * 600, 120, 560, 470))

        art.draw_text(surface, "按 ESC 退出校准（键盘仅用于调试）", 16, (140, 140, 165),
                      (config.SCREEN_W // 2, 630), anchor="midtop")
        art.draw_text(surface, f"串口：{getattr(self.app.board, 'message', '')}", 15,
                      (140, 140, 165), (config.SCREEN_W // 2, 658), anchor="midtop")

    def _panel(self, surface, i, rect):
        pcol = art._player_color(i)
        pygame.draw.rect(surface, (24, 24, 36), rect, border_radius=12)
        pygame.draw.rect(surface, pcol, rect, 2, border_radius=12)
        art.draw_text(surface, f"玩家 {i + 1}", 22, pcol, (rect.left + 18, rect.top + 12),
                      bold=True)

        inp = self.inputs[i] if i < len(self.inputs) else None
        if inp is None or not inp.connected:
            art.draw_text(surface, "没有收到数据 —— 检查 USB 线 / 串口是否被别的程序占用",
                          16, (255, 150, 130), (rect.centerx, rect.centery), anchor="center")
            return

        rawx, rawy, b, a = inp.raw
        rows = [
            ("原始 x", f"{rawx}   (中间约 512)"),
            ("原始 y", f"{rawy}   (中间约 512)"),
            ("归一化", f"x {inp.x:+.2f}   y {inp.y:+.2f}"),
            ("方向", f"{inp.tag or '中位'}"),
            ("摇杆按键", "按下 ●" if inp.button else "松开 ○"),
            ("外接大按键", ("按下 ●" if inp.button2 else "松开 ○") if inp.raw[3] is not None
             else "未接 / 旧固件"),
        ]
        y = rect.top + 52
        for k, v in rows:
            art.draw_text(surface, k + "：", 16, (160, 162, 186), (rect.left + 18, y))
            art.draw_text(surface, v, 17, (238, 238, 248), (rect.left + 128, y - 1),
                          bold=True)
            y += 30

        # 摇杆可视圆盘
        c = (rect.right - 120, rect.top + 150)
        r = 84
        pygame.draw.circle(surface, (18, 18, 28), c, r)
        pygame.draw.circle(surface, (76, 78, 104), c, r, 2)
        pygame.draw.line(surface, (52, 54, 76), (c[0] - r, c[1]), (c[0] + r, c[1]), 1)
        pygame.draw.line(surface, (52, 54, 76), (c[0], c[1] - r), (c[0], c[1] + r), 1)
        dz = int(config.DEADZONE * r)
        pygame.draw.circle(surface, (60, 62, 88), c, dz, 1)
        dot = (int(c[0] + inp.x * r * 0.95), int(c[1] - inp.y * r * 0.95))
        pygame.draw.circle(surface, pcol, dot, 9)
        pygame.draw.circle(surface, (255, 255, 255), dot, 9, 1)

        # 四个方向的指示灯
        th = config.DIR_THRESHOLD
        lamps = [("上", inp.y > th), ("下", inp.y < -th),
                 ("左", inp.x < -th), ("右", inp.x > th)]
        bx, by = rect.left + 18, rect.bottom - 168
        for k, (name, on) in enumerate(lamps):
            box = pygame.Rect(bx + k * 54, by, 46, 28)
            pygame.draw.rect(surface, (52, 150, 110) if on else (34, 34, 48), box,
                             border_radius=6)
            pygame.draw.rect(surface, (90, 90, 116), box, 1, border_radius=6)
            art.draw_text(surface, name, 15, (255, 255, 255) if on else (120, 122, 146),
                          box.center, anchor="center", bold=on)
        art.draw_text(surface, "↑ 推上去这里会亮", 13, (120, 122, 146),
                      (bx + 4 * 54, by + 6))

        # 最近触发的动作
        art.draw_text(surface, "最近识别到的动作：", 15, (160, 162, 186),
                      (rect.left + 18, rect.bottom - 118))
        txt = " · ".join(self.log[i][-6:]) or "（试着搓一下 ↓ → 再按攻击键）"
        art.draw_text(surface, txt, 18, (255, 220, 150), (rect.left + 18, rect.bottom - 92),
                      bold=True)

        # 搓招历史
        art.draw_text(surface, "方向记录：", 15, (160, 162, 186),
                      (rect.left + 18, rect.bottom - 58))
        hist = []
        try:
            hist = [tag for _t, tag in list(self.app.board.sticks[i].history)[-8:]]
        except Exception:
            hist = []
        art.draw_text(surface, " → ".join(t for t in hist if t) or "—", 18,
                      (200, 230, 255), (rect.left + 110, rect.bottom - 60))
