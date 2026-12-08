# -*- coding: utf-8 -*-
"""
battle.py — 一局对战的全部规则
=========================================================
负责：两个角色互殴、伤害计算、防御、连段、飞行道具、回合与胜负。
界面的绘制在 scenes.py / hud.py，这里只管"逻辑"。

状态机：
    intro  → 开场显示 ROUND n / FIGHT!
    fight  → 正常打
    ko     → 有人倒下，慢动作停留一会儿
    over   → 整场比赛结束（三局两胜）
"""

from __future__ import annotations

import math

import pygame

import config
from characters import Attack, Character
from entities import Effects, Fighter, Projectile, Ring


class Battle:
    def __init__(self, char1: Character, char2: Character):
        self.fighters = [
            Fighter(0, char1, 400, 1),
            Fighter(1, char2, 880, -1),
        ]
        self.projectiles = []
        self.fx = Effects()

        self.state = "intro"
        self.round_no = 1
        self.intro_t = config.ROUND_INTRO_TIME
        self.ko_t = 0.0
        self.hitstop = 0.0
        self.shake = 0.0
        self.elapsed = 0.0

        self.announce_text = ""
        self.announce_t = 0.0
        self.announce_color = config.COLOR_GOLD

        self.winner = None            # Fighter 或 None
        self.match_over = False
        self.extra_buttons = False    # 是否接上了"外接大按键"（由主程序告诉它）
        self.connected = [True, True]  # 两个摇杆是否都还在线（断线时 HUD 会提示）

        self.training = False          # 训练场：不掉血、不计回合、不限时
        self.infinite_hp = False
        self.time_left = float(config.ROUND_TIME)
        self.time_up = False
        self.hits = [0, 0]             # 每人打中多少次
        self.last_move = [None, None]  # 每人最近放出的招（训练场显示）
        self.last_move_t = [0.0, 0.0]
        self.on_match_end = None      # 回调：def f(winner_fighter)
        self.announce_dur = 0.001
        self.last_hit = None

        self._toast_time = {0: 0.0, 1: 0.0}

        self.announce(f"ROUND {self.round_no}", config.COLOR_GOLD, 1.2)

    # =====================================================
    # 每帧
    # =====================================================
    def update(self, dt: float, inputs):
        self.elapsed += dt
        if self.announce_t > 0:
            self.announce_t = max(0.0, self.announce_t - dt)
        self.shake = max(0.0, self.shake - dt * 34.0)

        # ---- 回合倒计时：到点没死人，血多的赢 ----
        if self.state == "fight" and not self.training and config.ROUND_TIME > 0:
            self.time_left -= dt
            if self.time_left <= 0:
                self.time_left = 0.0
                self._time_up()

        # 命中顿帧：画面几乎停住，打击感来源
        if self.hitstop > 0:
            self.hitstop = max(0.0, self.hitstop - dt)
            self.fx.update(dt * 0.35)
            return

        if self.state == "intro":
            self.intro_t -= dt
            self._step(dt, None)
            if self.intro_t <= 0:
                self.state = "fight"
                self.announce("FIGHT!", (255, 240, 180), 0.7)
            return

        if self.state == "ko":
            self.ko_t -= dt
            self._step(dt * 0.45, None)          # 慢动作
            if self.ko_t <= 0:
                self._finish_round()
            return

        if self.state == "over":
            self._step(dt * 0.6, None)
            return

        # fight
        self._step(dt, inputs)

    # -----------------------------------------------------
    def _step(self, dt: float, inputs):
        for i, f in enumerate(self.fighters):
            inp = inputs[i] if inputs and i < len(inputs) else None
            opp = self.fighters[1 - i]
            f.update(dt, inp, opp, self)

        self._resolve_push()

        for p in self.projectiles:
            p.update(dt, self)
        if self.projectiles:
            self.projectiles = [p for p in self.projectiles if not p.dead]

        self.fx.update(dt)

        # 训练场：血永远满着，练招不会被 KO 打断
        if self.infinite_hp:
            for f in self.fighters:
                f.hp = f.char.max_hp
                f.dead = False

    def _resolve_push(self):
        """两个人不能重叠，互相把对方顶开"""
        a, b = self.fighters
        dx = b.pos.x - a.pos.x
        dist = abs(dx)
        sep = (a.char.width + b.char.width) * 0.5 + config.CHAR_GAP
        if dist < sep:
            sign = 1.0 if dx >= 0 else -1.0
            push = (sep - dist) * 0.5
            a.pos.x -= sign * push
            b.pos.x += sign * push
            for f in (a, b):
                f.pos.x = max(config.STAGE_LEFT, min(config.STAGE_RIGHT, f.pos.x))

    # =====================================================
    # 出招 / 发弹道
    # =====================================================
    def on_attack_start(self, fighter: Fighter, atk: Attack):
        self.last_move[fighter.index] = atk.name
        self.last_move_t[fighter.index] = self.elapsed
        if atk.energy > 0:                                   # 是技能，报个名字
            top = fighter.pos.y - fighter.char.height - 18
            self.fx.text((fighter.pos.x, top), atk.name, fighter.char.accent, 22, 0.8)
            self.fx.skill_flash(fighter, fighter.char.accent)
        if atk.name == "烟雾弹":
            self.fx.smoke_bomb(fighter)

    def on_attack_release(self, fighter: Fighter, atk: Attack):
        pass

    def spawn_projectiles(self, fighter: Fighter, atk: Attack):
        spec = atk.projectile
        n = max(1, atk.shots)
        base_x = fighter.pos.x + fighter.facing * (fighter.char.width * 0.5 + 14)
        base_y = fighter.pos.y - fighter.char.height * 0.62
        for i in range(n):
            p = Projectile(fighter, spec, base_x, base_y - i * 6, fighter.facing, i)
            if n > 1 and atk.spread:
                a = math.radians((i - (n - 1) / 2.0) * atk.spread)
                p.vel.x = fighter.facing * spec.speed * math.cos(a)
                p.vel.y = spec.vy - spec.speed * math.sin(a)
            self.projectiles.append(p)
        self.fx.items.append(_MuzzleFlash(base_x, base_y, fighter.char.accent))

    # =====================================================
    # 伤害
    # =====================================================
    def apply_hit(self, attacker: Fighter, defender: Fighter, atk: Attack,
                  projectile=None) -> bool:
        if defender.dead or defender.invuln > 0 or atk.damage <= 0:
            return False

        blocked = defender.blocking and not atk.unblockable
        if projectile is not None:
            hit_pos = projectile.pos.copy()
        else:
            hit_pos = pygame.Vector2((attacker.pos.x + defender.pos.x) * 0.5,
                                     defender.pos.y - defender.char.height * 0.55)

        # ---- 弹反：刚开始防御的一瞬间被打中 ----
        if blocked and config.ENABLE_PARRY and defender.block_age <= config.PARRY_WINDOW:
            defender.energy = min(config.ENERGY_MAX,
                                  defender.energy + config.PARRY_ENERGY)
            attacker.hitstun = max(attacker.hitstun, config.PARRY_STUN)
            attacker.action = None
            attacker.vel.x = -attacker.facing * 180.0
            self.hitstop = config.GLOBAL_HITSTOP * 2.4
            self.shake = max(self.shake, config.SHAKE_ON_HEAVY)
            self.fx.block_spark(hit_pos, (255, 255, 255))
            self.fx.items.append(Ring(hit_pos, 0.32, 14, (255, 255, 255), 4, 560))
            self.fx.text((hit_pos.x, hit_pos.y - 34), "弹反!", (255, 246, 190), 27, 0.9)
            self.fx.text((defender.pos.x, defender.pos.y - defender.char.height - 22),
                         "+能量", (140, 210, 255), 18, 0.6)
            self.last_hit = (attacker.index, False, 0.0)
            return True

        damage = atk.damage * (config.BLOCK_DAMAGE_RATIO if blocked else 1.0)

        # 连击递减：只有在"对方还处在硬直里"时才算真连击，
        # 否则攻速快的角色会被莫名其妙地惩罚（分开打的每一拳都该是满伤害）
        true_combo = defender.hitstun > 0.02
        combo = attacker.combo_hits if true_combo else 0
        dmg_scale = max(config.COMBO_DAMAGE_FLOOR, config.COMBO_DAMAGE_SCALE ** combo)
        stun_scale = max(config.COMBO_STUN_FLOOR, config.COMBO_STUN_SCALE ** combo)
        damage *= dmg_scale

        if self.infinite_hp:                    # 训练场：先补满，保证打不死
            defender.hp = defender.char.max_hp
        defender.take_hit(attacker, atk, self, blocked, damage=damage,
                          stun_scale=stun_scale)
        if self.infinite_hp:
            defender.hp = defender.char.max_hp
            defender.dead = False

        if not blocked:
            self.hits[attacker.index] += 1

        # ---- 打击感 ----
        heavy = atk.damage >= 16
        self.shake = max(self.shake, config.SHAKE_ON_HEAVY if heavy else config.SHAKE_ON_HIT)
        self.hitstop = max(self.hitstop, config.GLOBAL_HITSTOP * (1.6 if heavy else 1.0))
        if blocked:
            self.fx.block_spark(hit_pos)
            self.fx.text((hit_pos.x, hit_pos.y - 26), "防御", (160, 215, 255), 20, 0.5)
        else:
            self.fx.hit_spark(hit_pos, attacker.char.accent, heavy)
            self.fx.text((hit_pos.x + 6, hit_pos.y - 30), f"-{int(round(damage))}",
                         (255, 232, 190), 26 if heavy else 22, 0.7)

        # ---- 连段统计 / 回能量 ----
        if not blocked and not defender.dead:
            attacker.combo_hits += 1
            attacker.combo_timer = 1.15
            attacker.energy = min(config.ENERGY_MAX,
                                  attacker.energy + config.ENERGY_ON_HIT)

        self.last_hit = (attacker.index, blocked, damage)
        return True

    # =====================================================
    # KO / 回合
    # =====================================================
    def on_ko(self, attacker: Fighter, defender: Fighter):
        if self.state != "fight":
            return
        other = self.fighters[1 - defender.index]
        self.winner = None if other.dead else other
        self.state = "ko"
        self.ko_t = config.KO_LINGER
        self.announce("K.O.", (255, 120, 110), config.KO_LINGER)
        self.shake = max(self.shake, 18.0)
        self.fx.text((defender.pos.x, defender.pos.y - defender.char.height - 10),
                     "K.O.", (255, 150, 140), 34, 1.2)

    def _time_up(self):
        """回合时间到：按剩余血量百分比判胜负，一样多就是平局"""
        a, b = self.fighters
        ra = a.hp / max(1.0, a.char.max_hp)
        rb = b.hp / max(1.0, b.char.max_hp)
        if abs(ra - rb) < 1e-6:
            self.winner = None
        else:
            self.winner = a if ra > rb else b
        self.state = "ko"
        self.ko_t = config.KO_LINGER
        self.time_up = True
        self.announce("TIME UP", (255, 210, 120), config.KO_LINGER)
        self.fx.text((config.SCREEN_W // 2, config.GROUND_Y - 220),
                     "时间到：血多的一方获胜", (235, 230, 245), 20, 1.6)

    def _finish_round(self):
        if self.winner is not None:
            self.winner.wins += 1
        if self.winner is not None and self.winner.wins >= config.ROUNDS_TO_WIN:
            self.match_over = True
            self.state = "over"
            self.ko_t = 1.2
            if self.on_match_end:
                self.on_match_end(self.winner)
            return
        # 还有下一回合
        self.round_no += 1
        self.reset_round()

    def reset_round(self):
        self.fighters[0].reset(400, 1)
        self.fighters[1].reset(880, -1)
        self.projectiles.clear()
        self.fx.clear()
        self.state = "intro"
        self.intro_t = config.ROUND_INTRO_TIME
        self.hitstop = 0.0
        self.shake = 0.0
        self.winner = None
        self.time_left = float(config.ROUND_TIME)
        self.time_up = False
        self.hits = [0, 0]
        self.last_move = [None, None]
        self.announce(f"ROUND {self.round_no}", config.COLOR_GOLD, 1.2)

    # =====================================================
    # 小工具
    # =====================================================
    def announce(self, text: str, color=(255, 255, 255), dur: float = 1.0):
        self.announce_text = text
        self.announce_color = color
        self.announce_t = dur
        self.announce_dur = max(0.001, dur)
        self.last_hit = None

    def toast(self, fighter: Fighter, text: str):
        """技能放不出来时的提示（带节流，别刷屏）"""
        now = self.elapsed
        if now - self._toast_time.get(fighter.index, -9.0) < 0.7:
            return
        self._toast_time[fighter.index] = now
        self.fx.text((fighter.pos.x, fighter.pos.y - fighter.char.height - 26),
                     text, (255, 180, 140), 20, 0.7)

    # -----------------------------------------------------
    # 给界面用的只读信息
    # -----------------------------------------------------
    @property
    def winner_index(self):
        return None if self.winner is None else self.winner.index


class _MuzzleFlash:
    """发射瞬间的一小团光（放在 fx.items 里，所以要有 update 和 life）"""

    __slots__ = ("pos", "life", "color", "radius")

    def __init__(self, x, y, color):
        self.pos = pygame.Vector2(x, y)
        self.life = 0.12
        self.color = color
        self.radius = 14.0

    def update(self, dt):
        self.life -= dt
        self.radius += 90 * dt
