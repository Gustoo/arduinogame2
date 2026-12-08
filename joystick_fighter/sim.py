# -*- coding: utf-8 -*-
"""
sim.py — 模拟摇杆（没有硬件也能看/测）
=========================================================
用途有两个：
    1. 老师先把游戏跑通、投屏演示（python main.py --demo）；
    2. 我写自测脚本时验证逻辑（selftest.py）。

它和真实板子对外接口一模一样：poll() 返回两个 PlayerInput。
所以"AI 也得走真实的搓招识别流程"—— 它输出的是一帧帧的摇杆位置，
能不能放出技能，一样要通过 joystick.py 的搓招判定。
"""

from __future__ import annotations

import random

import joystick


class DemoBrain:
    """一个很笨但看起来在认真打拳的 AI。"""

    def __init__(self, index: int, seed: int | None = None):
        self.index = index
        self.rng = random.Random((seed if seed is not None else 20240101) + index * 977)
        self.queue = []          # [{"x","y","btn","btn2","dur"}]
        self.step_end = 0.0
        self.decide_at = 0.0
        self.ranged = False      # 这个角色的普攻是不是远程（由 SimBoard.set_chars 告诉它）
        self.melee = 120.0       # 大概的普攻距离，用来判断"该不该挥"
        self.prev_bit = 0

    # --------------------------------------------------
    def _push(self, steps, now):
        qs = []
        for s in steps:
            q = {"x": 0.0, "y": 0.0, "btn": False, "btn2": False, "dur": 0.12}
            q.update(s)
            qs.append(q)
        self.queue = qs
        if qs:
            self.step_end = now + qs[0]["dur"]

    def step(self, now, ctx, facing):
        # 播放脚本
        while self.queue and now >= self.step_end:
            self.queue.pop(0)
            if self.queue:
                self.step_end = now + self.queue[0]["dur"]

        if not self.queue and now >= self.decide_at:
            if ctx is None:
                self._decide_menu(now)
            else:
                self._decide_battle(now, ctx)
            if self.queue:
                self.step_end = now + self.queue[0]["dur"]

        if self.queue:
            q = self.queue[0]
            return q["x"], q["y"], q["btn"], q["btn2"]
        return 0.0, 0.0, False, False

    # --------------------------------------------------
    def _decide_menu(self, now):
        """菜单里：随机走动 + 定时按键（这样演示会自动走完流程）"""
        move = self.rng.choice((-0.9, 0.0, 0.9, 0.0))
        self._push([
            {"x": move, "dur": 0.18},
            {"btn": True, "dur": 0.10},
            {"dur": 0.30},
        ], now)
        self.decide_at = now + self.rng.uniform(0.45, 0.9)

    def _decide_battle(self, now, ctx):
        """战斗里：看距离 + 自己是不是远程，选一个动作"""
        me = ctx[self.index]
        foe = ctx[1 - self.index]
        dist = abs(foe[0] - me[0])
        d = 1.0 if foe[0] >= me[0] else -1.0

        if dist > 330:
            options = [("approach", 5), ("skill1", 2), ("jump_attack", 2), ("dash", 2)]
            if self.ranged:
                options.append(("attack", 4))
        elif dist > self.melee:
            options = [("approach", 5), ("skill1", 2), ("skill2", 2), ("block", 1)]
            if self.ranged:
                options += [("attack", 4), ("back", 1)]
            else:
                options += [("dash", 2), ("jump_attack", 2), ("back", 1)]
        else:
            options = [("attack", 7), ("skill1", 2), ("skill2", 2),
                       ("approach", 2), ("back", 2), ("block", 2), ("dash", 1)]
            if self.ranged:
                options += [("back", 3)]

        names, weights = zip(*options)
        action = self.rng.choices(names, weights=weights, k=1)[0]
        self._play(action, now, d)

    def _play(self, action, now, d):
        if action == "approach":
            self._push([{"x": d, "dur": self.rng.uniform(0.25, 0.5)}], now)
        elif action == "back":
            self._push([{"x": -d, "dur": self.rng.uniform(0.2, 0.4)}], now)
        elif action == "block":
            self._push([{"y": -1.0, "dur": self.rng.uniform(0.3, 0.6)}], now)
        elif action == "attack":
            self._push([{"x": d, "btn": True, "dur": 0.10},
                        {"x": d, "dur": 0.16}], now)
        elif action == "jump_attack":
            self._push([{"y": 1.0, "dur": 0.10},
                        {"y": 1.0, "x": d, "dur": 0.12},
                        {"x": d, "btn": True, "dur": 0.12},
                        {"dur": 0.15}], now)
        elif action == "dash":
            self._push([{"btn2": True, "x": d, "dur": 0.09},
                        {"x": d, "dur": 0.14}], now)
        elif action == "skill1":
            # 搓 ↓ → ：先往下，再往前，然后按攻击键
            self._push([{"y": -1.0, "dur": 0.13},
                        {"x": d, "dur": 0.12},
                        {"x": d, "btn": True, "dur": 0.10},
                        {"dur": 0.15}], now)
        elif action == "skill2":
            # 搓 ↓ ←
            self._push([{"y": -1.0, "dur": 0.13},
                        {"x": -d, "dur": 0.12},
                        {"x": -d, "btn": True, "dur": 0.10},
                        {"dur": 0.15}], now)
        self.decide_at = now + self.rng.uniform(0.10, 0.35)


class SimBoard:
    """假的板子：接口和 joystick.Board 一样"""

    def __init__(self, demo: bool = True, fps: int = 60):
        self.link = None
        self.sticks = [joystick.PlayerStick(0), joystick.PlayerStick(1)]
        self.brains = [DemoBrain(0), DemoBrain(1)] if demo else [None, None]
        self.protocol = 8
        self.context = None
        self.started = False
        self.demo = demo
        # 模拟器用自己的时钟，这样"加速跑 3600 帧"时搓招判定依然准确
        self.sim_time = 0.0
        self.frame_dt = 1.0 / max(1, fps)

    # ---- 和真板子一致的接口 ----
    @property
    def status(self):
        return "ok"

    @property
    def message(self):
        return "模拟模式（AI 自动演示，没有接硬件）"

    @property
    def alive(self):
        return True

    def extra_buttons_available(self):
        return True

    def set_chars(self, chars):
        """告诉 AI 双方用什么角色（决定"该不该在这么远的地方挥空"）"""
        for i, brain in enumerate(self.brains):
            if brain is None or i >= len(chars):
                continue
            c = chars[i]
            foe = chars[1 - i] if len(chars) > 1 else c
            atk = c.attacks[0]
            brain.ranged = atk.projectile is not None
            reach = atk.box[0] + atk.box[2] * 0.5          # 判定框能伸到多远（相对自己中心）
            brain.melee = max(80.0, min(220.0, reach + foe.width * 0.5 - 6))

    def start(self):
        self.started = True

    def stop(self):
        self.started = False

    def follow(self, other: "SimBoard"):
        pass

    # ---- 每帧产生数据 ----
    def poll(self, facings=(1, -1)):
        self.sim_time += self.frame_dt
        now = self.sim_time
        ts = int(round(now * 1000))
        for i, stick in enumerate(self.sticks):
            brain = self.brains[i]
            snap = self.context
            if brain is not None:
                if snap is not None and len(snap) == 2:
                    ctx = [(float(x), float(y)) for x, y in snap]
                else:
                    ctx = None
                x, y, btn, btn2 = brain.step(now, ctx, facings[i])
            else:
                x = y = 0.0
                btn = btn2 = False

            x = max(-1.0, min(1.0, x))
            y = max(-1.0, min(1.0, y))
            rawx = int(512 + x * 470)
            rawy = int(512 - y * 470)      # 往上推 → 原始值变小 → 归一化后 y > 0
            b = 0 if btn else 1
            a = 0 if btn2 else 1
            stick.update(rawx, rawy, b, a, ts, facings[i], now)
        return [s.input for s in self.sticks]
