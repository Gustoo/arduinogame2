# -*- coding: utf-8 -*-
"""
hud.py — 血条 / 能量条 / 连击数 / 回合提示
=========================================================
所有坐标都按 1280x720 摆的。想调整界面位置，改下面这些常量就行。
"""

from __future__ import annotations

import math

import pygame

import art
import config

# ---- 布局常量（想挪位置改这里）----
BAR_MARGIN = 26          # 血条离屏幕边缘的距离
BAR_W = 470
BAR_H = 26
PORTRAIT_R = 33
ENERGY_H = 9
TOP_Y = 30

_VIGNETTES = {}


def _vignette(color):
    """屏幕边缘的红色/蓝色光晕（残血提醒），只生成一次"""
    key = tuple(color)
    v = _VIGNETTES.get(key)
    if v is None:
        w, h = config.SCREEN_W, config.SCREEN_H
        v = pygame.Surface((w, h), pygame.SRCALPHA)
        for i in range(46):
            a = int(72 * (i / 46.0) ** 2)
            if a <= 0:
                continue
            pygame.draw.rect(v, (*key, a), (i, i, w - 2 * i, h - 2 * i), 3)
        _VIGNETTES[key] = v
    return v


class Hud:
    def __init__(self):
        self.lag = [1.0, 1.0]          # 血条残影
        self.combo_prev = [0, 0]
        self.combo_pop = [0.0, 0.0]
        self.t = 0.0

    def reset(self):
        self.lag = [1.0, 1.0]
        self.combo_prev = [0, 0]
        self.combo_pop = [0.0, 0.0]
        self.t = 0.0

    # -----------------------------------------------------
    def update(self, dt, battle):
        self.t += dt
        for i, f in enumerate(battle.fighters):
            ratio = max(0.0, f.hp / f.char.max_hp)
            if ratio >= self.lag[i]:
                self.lag[i] = ratio                    # 回血/新回合：直接对齐
            else:
                self.lag[i] = max(ratio, self.lag[i] - dt * 0.42)
            if f.combo_hits != self.combo_prev[i]:
                if f.combo_hits > self.combo_prev[i]:
                    self.combo_pop[i] = 1.0
                self.combo_prev[i] = f.combo_hits
            self.combo_pop[i] = max(0.0, self.combo_pop[i] - dt * 4.0)

    # -----------------------------------------------------
    def draw(self, surface, battle):
        for i, f in enumerate(battle.fighters):
            self._draw_side(surface, battle, f, i)
        self._draw_round_pips(surface, battle)
        self._draw_timer(surface, battle)
        self._draw_announce(surface, battle)
        self._draw_combos(surface, battle)
        if battle.state == "intro":
            self._draw_vs(surface, battle)
        if getattr(battle, "training", False):
            self._draw_training(surface, battle)
        elif config.SKILL_HINT:
            self._draw_hints(surface, battle)
        if config.LOW_HP_PULSE:
            self._draw_low_hp(surface, battle)

    # -----------------------------------------------------
    def _draw_timer(self, surface, battle):
        if config.ROUND_TIME <= 0 or getattr(battle, "training", False):
            return
        t = max(0, int(math.ceil(battle.time_left)))
        col = (255, 118, 108) if t <= 10 else (240, 240, 250)
        art.draw_text(surface, f"{t}", 30 if t > 10 else 34, col,
                      (config.SCREEN_W // 2, 48), anchor="midtop",
                      bold=True, shadow=True)

    def _draw_vs(self, surface, battle):
        a, b = battle.fighters
        cx = config.SCREEN_W // 2
        art.draw_text(surface, a.char.name, 30, art._player_color(0),
                      (cx - 74, 250), anchor="center", bold=True, shadow=True)
        art.draw_text(surface, "VS", 24, config.COLOR_GOLD, (cx, 250),
                      anchor="center", bold=True, shadow=True)
        art.draw_text(surface, b.char.name, 30, art._player_color(1),
                      (cx + 74, 250), anchor="center", bold=True, shadow=True)

    def _draw_training(self, surface, battle):
        y = config.SCREEN_H - 56
        for i in range(2):
            left = i == 0
            name = battle.last_move[i] or "—"
            txt = f"最近出招：{name}      命中 {battle.hits[i]} 次"
            art.draw_text(surface, txt, 16, (205, 214, 238),
                          (28, y) if left else (config.SCREEN_W - 28, y),
                          "topleft" if left else "topright")
        art.draw_text(surface, "训练场：不掉血 · 不计回合 · ESC 返回标题", 15,
                      (150, 152, 176), (config.SCREEN_W // 2, config.SCREEN_H - 26),
                      "center")

    def _draw_low_hp(self, surface, battle):
        pulse = 0.5 + 0.5 * math.sin(self.t * 7.0)
        for f in battle.fighters:
            if f.dead or f.hp / max(1.0, f.char.max_hp) > 0.25:
                continue
            v = _vignette(art._player_color(f.index))
            v.set_alpha(int(70 + 95 * pulse))
            surface.blit(v, (0, 0))

    # -----------------------------------------------------
    def _bar_rect(self, index):
        if index == 0:
            return pygame.Rect(BAR_MARGIN + 96, TOP_Y, BAR_W, BAR_H)
        return pygame.Rect(config.SCREEN_W - BAR_MARGIN - 96 - BAR_W, TOP_Y, BAR_W, BAR_H)

    def _draw_side(self, surface, battle, f, i):
        left = i == 0
        bar = self._bar_rect(i)
        ratio = max(0.0, f.hp / f.char.max_hp)
        pcol = art._player_color(i)
        char = f.char

        # ---- 名字 ----
        anchor = "topleft" if left else "topright"
        name_pos = (bar.left, 4) if left else (bar.right, 4)
        art.draw_text(surface, f"P{i + 1}", 15, pcol, name_pos, anchor, bold=True)
        off = 32 if left else -32
        art.draw_text(surface, char.name, 21, config.COLOR_TEXT,
                      (name_pos[0] + off, 1), anchor, bold=True)
        if not getattr(battle, "connected", [True, True])[i]:
            art.draw_text(surface, "断线", 16, (255, 130, 110),
                          (name_pos[0] + (off + 62 if left else -(off + 62)), 2),
                          anchor, bold=True)

        # ---- 头像 ----
        cx = bar.left - 46 if left else bar.right + 46
        cy = bar.centery
        pygame.draw.circle(surface, art.shade(char.color, 0.45), (cx, cy), PORTRAIT_R + 3)
        pygame.draw.circle(surface, char.color, (cx, cy), PORTRAIT_R)
        pygame.draw.circle(surface, pcol, (cx, cy), PORTRAIT_R + 4, 3)
        art.draw_text(surface, char.name[0], 30, (250, 250, 255), (cx, cy),
                      anchor="center", bold=True, shadow=True)

        # ---- 血条底 ----
        art.rrect(surface, bar.inflate(6, 6), (12, 12, 20), radius=BAR_H)
        art.rrect(surface, bar, (40, 34, 52), radius=BAR_H // 2)

        # 残影（最近掉的血，白色缓慢收缩）
        lag = self.lag[i]
        if lag > ratio:
            w = int(bar.w * lag)
            r = pygame.Rect(bar.left, bar.top, max(2, w), bar.h) if left else \
                pygame.Rect(bar.right - max(2, w), bar.top, max(2, w), bar.h)
            art.rrect(surface, r, (246, 226, 210), radius=BAR_H // 2)

        # 血条本体
        if ratio > 0:
            w = int(bar.w * ratio)
            if ratio > 0.55:
                col = config.COLOR_HP
            elif ratio > 0.28:
                col = (240, 210, 110)
            else:
                col = config.COLOR_HP_LOW
            r = pygame.Rect(bar.left, bar.top, max(2, w), bar.h) if left else \
                pygame.Rect(bar.right - max(2, w), bar.top, max(2, w), bar.h)
            art.rrect(surface, r, col, radius=BAR_H // 2)
            # 高光
            hl = pygame.Rect(r.left + 3, r.top + 3, max(0, r.w - 6), max(1, r.h // 3))
            s = pygame.Surface((max(1, hl.w), max(1, hl.h)), pygame.SRCALPHA)
            s.fill((255, 255, 255, 46))
            surface.blit(s, hl)
        pygame.draw.rect(surface, art.shade(pcol, 0.9), bar.inflate(6, 6), 2,
                         border_radius=BAR_H)

        # 血量数字
        hp_txt = f"{int(math.ceil(f.hp))}/{int(char.max_hp)}"
        art.draw_text(surface, hp_txt, 15, (250, 250, 250),
                      (bar.centerx, bar.centery + 1), anchor="center", shadow=True)

        # ---- 能量条 ----
        ebar = pygame.Rect(bar.left, bar.bottom + 7, bar.w, ENERGY_H)
        art.rrect(surface, ebar, (34, 32, 46), radius=ENERGY_H)
        er = max(0.0, min(1.0, f.energy / config.ENERGY_MAX))
        if er > 0:
            w = int(ebar.w * er)
            r = pygame.Rect(ebar.left, ebar.top, max(2, w), ebar.h) if left else \
                pygame.Rect(ebar.right - max(2, w), ebar.top, max(2, w), ebar.h)
            art.rrect(surface, r, config.COLOR_ENERGY, radius=ENERGY_H)
        pygame.draw.rect(surface, (70, 70, 96), ebar, 1, border_radius=ENERGY_H)

        # ---- 技能冷却小方块 ----
        self._draw_skill_pips(surface, f, ebar, left)

    def _draw_skill_pips(self, surface, f, ebar, left):
        y = ebar.bottom + 6
        x = ebar.left if left else ebar.right
        labels = ("技1", "技2")
        for idx, atk in enumerate((f.char.skill1, f.char.skill2)):
            text = labels[idx]
            w, h = 58, 18
            if left:
                box = pygame.Rect(x + idx * (w + 6), y, w, h)
            else:
                box = pygame.Rect(x - (idx + 1) * (w + 6) + 6, y, w, h)
            cd = f.cooldowns.get(atk.name, 0.0)
            ready = cd <= 0.01 and f.energy >= atk.energy
            art.rrect(surface, box, (24, 26, 40), radius=5)
            pygame.draw.rect(surface, f.char.accent if ready else (62, 64, 84), box,
                             1, border_radius=5)
            col = (245, 246, 255) if ready else (112, 114, 136)
            art.draw_text(surface, text, 12, col, box.center, anchor="center",
                          bold=ready)
            if ready:
                art.rrect(surface, pygame.Rect(box.left + 6, box.bottom - 3,
                                               box.w - 12, 2), f.char.accent, radius=1)
            elif cd > 0.01:
                k = min(1.0, cd / max(0.01, atk.cooldown))
                art.rrect(surface, pygame.Rect(box.left, box.bottom - 2,
                                               int(box.w * k), 2), (255, 170, 120), radius=1)

    # -----------------------------------------------------
    def _draw_round_pips(self, surface, battle):
        cx, cy = config.SCREEN_W // 2, 42
        art.draw_text(surface, f"ROUND {battle.round_no}", 18, config.COLOR_TEXT_DIM,
                      (cx, cy - 22), anchor="center", bold=True)
        for i, f in enumerate(battle.fighters):
            for k in range(max(1, config.ROUNDS_TO_WIN)):
                dx = -(18 + k * 16) if i == 0 else (18 + k * 16)
                cx_k = cx + dx
                filled = f.wins > k
                col = art._player_color(i) if filled else (62, 62, 82)
                pts = [(cx_k, cy - 6), (cx_k + 6, cy), (cx_k, cy + 6), (cx_k - 6, cy)]
                pygame.draw.polygon(surface, col, pts)
                pygame.draw.polygon(surface, (16, 16, 24), pts, 1)

    # -----------------------------------------------------
    def _draw_announce(self, surface, battle):
        if battle.announce_t <= 0 or not battle.announce_text:
            return
        k = battle.announce_t / max(0.001, getattr(battle, "announce_dur", 1.0))
        pop = 1.0 + 0.22 * max(0.0, k - 0.82) / 0.18 if k > 0.82 else 1.0
        size = int(84 * pop)
        alpha = 255 if k > 0.35 else int(255 * k / 0.35)
        art.draw_text(surface, battle.announce_text, size, battle.announce_color,
                      (config.SCREEN_W // 2, 300), anchor="center", bold=True,
                      shadow=True, alpha=alpha)
        if k < 0.5:
            pygame.draw.line(surface, art.shade(battle.announce_color, 0.6),
                             (config.SCREEN_W // 2 - 180, 348), (config.SCREEN_W // 2 + 180, 348), 2)

    # -----------------------------------------------------
    def _draw_combos(self, surface, battle):
        for i, f in enumerate(battle.fighters):
            if f.combo_hits < 2:
                continue
            left = i == 0
            x = self._bar_rect(i).left if left else self._bar_rect(i).right
            anchor = "topleft" if left else "topright"
            pop = 1.0 + 0.5 * self.combo_pop[i]
            size = int(30 * pop)
            art.draw_text(surface, f"{f.combo_hits}", size, config.COLOR_GOLD,
                          (x, 128), anchor, bold=True, shadow=True)
            art.draw_text(surface, "连击", 16, config.COLOR_GOLD,
                          (x + (34 if left else -34), 136), anchor, bold=True, shadow=True)

    # -----------------------------------------------------
    def _draw_hints(self, surface, battle):
        y = config.SCREEN_H - 26
        tail = "大按键=冲刺" if getattr(battle, "extra_buttons", False) else "双击前=冲刺"
        line = f"摇杆移动 · ↑跳 · ↓防御 · SW攻击 · ↓→ / ↓← 放技能 · {tail}"
        art.draw_text(surface, "P1：" + line, 15, (150, 152, 176), (28, y), "topleft")
        art.draw_text(surface, "P2：" + line, 15, (150, 152, 176),
                      (config.SCREEN_W - 28, y), "topright")
