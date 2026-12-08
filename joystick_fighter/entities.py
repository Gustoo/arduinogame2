# -*- coding: utf-8 -*-
"""
entities.py — 会动的东西：角色本体、攻击动作、飞行道具、打击特效
=========================================================
坐标约定：
    pos = (x, y) 里 y 是"脚底"的屏幕坐标，往下为正（和 pygame 一样）。
    所以角色头在 pos.y - height 的位置。
    vel 单位：像素/秒。
"""

from __future__ import annotations

import math
import random

import pygame

import config
from characters import Attack, Character, ProjectileSpec


# =========================================================
# 一次出招的运行时状态
# =========================================================
class Action:
    def __init__(self, attack: Attack):
        self.attack = attack
        self.t = 0.0
        self.hit_targets = set()     # 这次攻击已经打到过谁（防止一次攻击打十几下）
        self.fired = False           # 弹道是否已经发出

    @property
    def phase(self) -> str:
        a = self.attack
        if self.t < a.startup:
            return "startup"
        if self.t < a.startup + a.active:
            return "active"
        return "recovery"

    @property
    def progress(self) -> float:
        """0..1 整个动作的进度，给动画用"""
        total = max(0.01, self.attack.total)
        return min(1.0, self.t / total)

    @property
    def is_active(self) -> bool:
        a = self.attack
        return a.startup <= self.t < a.startup + a.active


# =========================================================
# 角色
# =========================================================
class Fighter:
    def __init__(self, index: int, char: Character, x: float, facing: int):
        self.index = index               # 0 = 玩家1, 1 = 玩家2
        self.char = char
        self.pos = pygame.Vector2(x, config.GROUND_Y)
        self.vel = pygame.Vector2(0, 0)
        self.facing = facing
        self.buffer = {}          # 输入缓冲：动作名 -> 过期时间（anim_t 秒）
        self.reset(x, facing)

    # -----------------------------------------------------
    def reset(self, x: float, facing: int):
        self.pos.update(x, config.GROUND_Y)
        self.vel.update(0, 0)
        self.facing = facing
        self.hp = float(self.char.max_hp)
        self.energy = float(config.START_ENERGY)
        self.on_ground = True
        self.jumps_left = self.char.max_jumps
        self.action = None
        self.hitstun = 0.0
        self.invuln = 0.0
        self.flash = 0.0
        self.blocking = False
        self.dead = False
        self.cooldowns = {}
        self.anim_t = 0.0
        self.walk_phase = 0.0
        self.dash_t = 0.0
        self.dash_cd = 0.0
        self.combo_hits = 0
        self.combo_timer = 0.0
        self.last_attack_name = ""
        self.land_t = 0.0
        self.block_age = 0.0      # 已经按住防御多久（弹反判定用）
        self.buffer.clear()
        self.wins = getattr(self, "wins", 0)

    # -----------------------------------------------------
    @property
    def rect(self) -> pygame.Rect:
        w, h = self.char.width, self.char.height
        return pygame.Rect(int(self.pos.x - w / 2), int(self.pos.y - h), int(w), int(h))

    def hitbox_rect(self) -> pygame.Rect | None:
        if not self.action or not self.action.is_active:
            return None
        dx, dy, w, h = self.action.attack.box
        if w <= 0 or h <= 0:
            return None
        left = self.pos.x + self.facing * dx - w / 2
        top = self.pos.y + dy
        return pygame.Rect(int(left), int(top), int(w), int(h))

    @property
    def busy(self) -> bool:
        return self.action is not None

    # -----------------------------------------------------
    # 技能可用性检查
    # -----------------------------------------------------
    def can_use(self, attack: Attack):
        if self.dead or self.hitstun > 0:
            return False, "硬直中"
        if attack.air_only and self.on_ground:
            return False, "只能在空中"
        if attack.ground_only and not self.on_ground:
            return False, "只能在地面"
        if attack.cooldown > 0 and self.cooldowns.get(attack.name, 0.0) > 0.01:
            return False, "冷却中"
        if attack.energy > 0 and self.energy < attack.energy:
            return False, "能量不足"
        return True, ""

    def start_attack(self, attack: Attack, battle) -> bool:
        ok, reason = self.can_use(attack)
        if not ok:
            if reason:
                battle.toast(self, reason)
            return False
        if attack.energy > 0:
            self.energy -= attack.energy
        if attack.cooldown > 0:
            self.cooldowns[attack.name] = attack.cooldown
        self.action = Action(attack)
        self.last_attack_name = attack.name
        if attack.teleport:
            tx = attack.teleport
            if tx > 0:
                # 向前瞬移时不要穿到对手背后（否则会瞬移到人家身后打空）
                opp = battle.fighters[1 - self.index]
                gap = (opp.pos.x - self.pos.x) * self.facing
                stop = (self.char.width + opp.char.width) * 0.5 + config.CHAR_GAP
                tx = min(tx, max(0.0, gap - stop))
            self.pos.x += self.facing * tx
        if attack.advance:
            self.vel.x = self.facing * attack.advance
        if attack.invuln > 0:
            self.invuln = max(self.invuln, attack.invuln)
        battle.on_attack_start(self, attack)
        return True

    # -----------------------------------------------------
    # 每帧更新
    # -----------------------------------------------------
    def update(self, dt: float, inp, opponent: "Fighter", battle):
        self.anim_t += dt
        self.flash = max(0.0, self.flash - dt)
        self.invuln = max(0.0, self.invuln - dt)
        self.hitstun = max(0.0, self.hitstun - dt)
        self.dash_t = max(0.0, self.dash_t - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)
        self.land_t = max(0.0, self.land_t - dt)

        # ---- 输入缓冲：这一帧按下的动作先记下来，等能行动时再执行 ----
        if inp is not None and not self.dead and inp.triggers:
            expire = self.anim_t + config.INPUT_BUFFER
            for name in inp.triggers:
                if name in ("attack", "skill1", "skill2", "dash", "jump"):
                    self.buffer[name] = expire

        for name in list(self.cooldowns):
            self.cooldowns[name] = max(0.0, self.cooldowns[name] - dt)
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo_hits = 0
        if not self.dead:
            self.energy = min(config.ENERGY_MAX, self.energy + config.ENERGY_REGEN * dt)

        # ---- 朝向：自动面向对手 ----
        if opponent and not self.dead and self.hitstun <= 0:
            dx = opponent.pos.x - self.pos.x
            if abs(dx) > 24 and (self.action is None or self.action.t < self.action.attack.total):
                if self.action is None:
                    self.facing = 1 if dx > 0 else -1

        # ---- 推进当前招式 ----
        if self.action:
            self._advance_action(dt, opponent, battle)

        # ---- 防御判定：按住"下"（先算，下面输入处理要用到）----
        self.blocking = bool(
            inp is not None and not self.dead and self.hitstun <= 0 and self.on_ground
            and (inp.y < -config.DIR_THRESHOLD) and self.action is None
        )
        if self.blocking:
            self.block_age += dt
        else:
            self.block_age = 0.0

        # ---- 读输入 ----
        if inp is not None and not self.dead and self.hitstun <= 0:
            self._handle_input(dt, inp, opponent, battle)

        # ---- 物理 ----
        self._physics(dt, battle)

    # -----------------------------------------------------
    def _take(self, name: str) -> bool:
        """从输入缓冲里取出一个动作（取出即消费，不会重复触发）"""
        expire = self.buffer.pop(name, None)
        return expire is not None and expire >= self.anim_t

    def _handle_input(self, dt, inp, opponent, battle):
        # 连段：出招后半段再按攻击键 → 接下一段
        if self.action and self.action.attack.next_index is not None:
            a = self.action.attack
            if self.action.t >= a.startup * 0.6 and self._take("attack"):
                nxt = self.char.attacks[a.next_index]
                self.start_attack(nxt, battle)
                return

        if self.action is not None:
            return      # 这一招还没收完，缓冲里的动作继续等着

        # 冲刺
        if self.dash_cd <= 0 and self._take("dash"):
            self.dash_t = config.DASH_TIME
            self.dash_cd = config.DASH_COOLDOWN
            self.invuln = max(self.invuln, config.DASH_INVULN)
            self.vel.x = self.facing * config.DASH_SPEED
            battle.fx.dash_dust(self)
            return

        # 技能（放不出来就退化成普攻，保证按下去总有反馈）
        if self._take("skill1"):
            if not self.start_attack(self.char.skill1, battle):
                self.start_attack(self.char.attacks[0], battle)
            return
        if self._take("skill2"):
            if not self.start_attack(self.char.skill2, battle):
                self.start_attack(self.char.attacks[0], battle)
            return

        # 跳跃（空中没次数就先存在缓冲里，落地立刻生效）
        if "jump" in self.buffer and self.jumps_left > 0 and self._take("jump"):
            self.vel.y = -self.char.jump_speed
            self.on_ground = False
            self.jumps_left -= 1
            battle.fx.jump_ring(self)
            return

        # 普通攻击
        if self._take("attack"):
            if not self.on_ground:
                self.start_attack(self.char.air_attack, battle)
            else:
                self.start_attack(self.char.attacks[0], battle)
            return

        # 移动：地面上直接跟随摇杆；空中可以小幅转向
        if self.blocking:
            return
        if self.on_ground:
            self.vel.x = inp.x * self.char.speed
            if abs(inp.x) > 0.14:
                self.walk_phase += dt * (6.0 + 4.0 * abs(inp.x))
        else:
            self.vel.x += (inp.x * self.char.speed - self.vel.x) * min(1.0, dt * 6.0)

    # -----------------------------------------------------
    def _advance_action(self, dt, opponent, battle):
        act = self.action
        act.t += dt
        atk = act.attack

        if not act.fired and act.t >= atk.startup:
            act.fired = True
            if atk.projectile is not None:
                battle.spawn_projectiles(self, atk)
            battle.on_attack_release(self, atk)

        if act.is_active and opponent is not None:
            box = self.hitbox_rect()
            if box is not None and opponent.index not in act.hit_targets:
                if box.colliderect(opponent.rect):
                    act.hit_targets.add(opponent.index)
                    battle.apply_hit(self, opponent, atk)

        if act.t >= atk.total:
            self.action = None
            # 收招后如果还按着左右，立刻恢复走动的速度
            if self.on_ground:
                self.vel.x = 0.0

    # -----------------------------------------------------
    def _physics(self, dt, battle):
        # 不能自由移动的时候（防御 / 硬直 / 出招 / 冲刺）水平速度自然衰减
        if self.on_ground and self.dash_t <= 0:
            if self.blocking or self.hitstun > 0 or self.action is not None:
                self.vel.x *= (1.0 - min(1.0, dt * 12.0))

        self.vel.y += config.GRAVITY * dt
        self.pos += self.vel * dt

        was_air = not self.on_ground
        if self.pos.y >= config.GROUND_Y:
            self.pos.y = config.GROUND_Y
            if was_air:
                self.land_t = 0.16
                battle.fx.land_dust(self)
            self.vel.y = 0.0
            self.on_ground = True
            self.jumps_left = self.char.max_jumps
        else:
            self.on_ground = False

        self.pos.x = max(config.STAGE_LEFT, min(config.STAGE_RIGHT, self.pos.x))

        # 空中不攻击时的空气阻力（轻微）
        if not self.on_ground:
            self.vel.x *= (1.0 - min(1.0, dt * 0.7))

    # -----------------------------------------------------
    def take_hit(self, attacker: "Fighter", atk: Attack, battle, blocked: bool,
                 damage: float = None, stun_scale: float = 1.0):
        """damage 用外面算好的数值（连击递减已经在 battle 里乘过了）"""
        dmg = atk.damage if damage is None else damage
        if blocked:
            hp_before = self.hp
            self.hp = max(0.0, self.hp - dmg)
            if config.CHIP_FLOOR_HP > 0 and self.hp < config.CHIP_FLOOR_HP:
                self.hp = min(hp_before, config.CHIP_FLOOR_HP)
        else:
            self.hp = max(0.0, self.hp - dmg)
            self.hitstun = (max(config.HITSTUN_MIN, atk.hitstun * stun_scale)
                            * (1.15 - self.char.weight * 0.15))
            self.action = None
            self.flash = config.HIT_FLASH_TIME
            knock = atk.knockback / max(0.55, self.char.weight)
            self.vel.x = attacker.facing * knock
            self.vel.y = min(self.vel.y, 0.0) + atk.lift / max(0.7, self.char.weight)
            if self.vel.y < -1500:
                self.vel.y = -1500
            self.on_ground = False
            self.invuln = max(self.invuln, config.INVULN_AFTER_HIT)

        if self.hp <= 0:
            self.hp = 0.0
            self.dead = True
            self.action = None
            self.blocking = False
            battle.on_ko(attacker, self)

    # -----------------------------------------------------
    def release_round(self):
        """回合结束后的收尾（保留血量由 battle 决定）"""
        self.action = None
        self.hitstun = 0.0
        self.blocking = False


# =========================================================
# 飞行道具
# =========================================================
class Projectile:
    def __init__(self, owner: Fighter, spec: ProjectileSpec, x: float, y: float,
                 facing: int, index: int = 0):
        self.owner = owner
        self.spec = spec
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(facing * abs(spec.speed), spec.vy)
        self.life = spec.life
        self.pierce = spec.pierce
        self.dead = False
        self.t = 0.0
        self.trail = []
        self.rot = 0.0
        self.hit_targets = set()
        self._cached_atk = None

    @property
    def rect(self) -> pygame.Rect:
        r = max(4, int(self.spec.radius * self.spec.scale))
        return pygame.Rect(int(self.pos.x - r), int(self.pos.y - r), r * 2, r * 2)

    def update(self, dt: float, battle):
        self.t += dt
        self.life -= dt
        self.vel.y += self.spec.gravity * dt
        self.pos += self.vel * dt
        self.trail.append(self.pos.copy())
        if len(self.trail) > 9:
            self.trail.pop(0)

        if self.spec.kind == "shuriken":
            self.rot += dt * 900

        # 出界 / 落地 / 寿命
        if (self.life <= 0 or self.pos.x < -60 or self.pos.x > config.SCREEN_W + 60
                or self.pos.y < -80 or self.pos.y > config.GROUND_Y + 10):
            self.explode(battle)
            return

        # 打人
        for f in battle.fighters:
            if f is self.owner or f.dead or f.index in self.hit_targets:
                continue
            if self.rect.colliderect(f.rect):
                battle.apply_hit(self.owner, f, self._as_attack(), projectile=self)
                self.hit_targets.add(f.index)
                self.pierce -= 1
                if self.pierce <= 0:
                    self.explode(battle)
                    return

    def _as_attack(self) -> Attack:
        """把弹道伪装成一次攻击，方便复用伤害逻辑（结果缓存，别每帧新建）"""
        if self._cached_atk is None:
            self._cached_atk = Attack(
                name=self.spec.kind,
                damage=self.spec.damage,
                knockback=210.0,
                lift=-120.0,
                hitstun=0.24,
            )
        return self._cached_atk

    def explode(self, battle):
        if self.dead:
            return
        self.dead = True
        battle.fx.projectile_burst(self)


# =========================================================
# 特效（粒子 / 冲击环 / 飘字 / 烟）
# =========================================================
class Particle:
    __slots__ = ("pos", "vel", "life", "max_life", "color", "size", "grav", "fade")

    def __init__(self, pos, vel, life, color, size, grav=0.0):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.life = life
        self.max_life = life
        self.color = color
        self.size = size
        self.grav = grav

    def update(self, dt):
        self.life -= dt
        self.vel.y += self.grav * dt
        self.pos += self.vel * dt


class Ring:
    __slots__ = ("pos", "life", "max_life", "radius", "color", "width", "grow")

    def __init__(self, pos, life, radius, color, width=3, grow=260.0):
        self.pos = pygame.Vector2(pos)
        self.life = life
        self.max_life = life
        self.radius = radius
        self.color = color
        self.width = width
        self.grow = grow

    def update(self, dt):
        self.life -= dt
        self.radius += self.grow * dt


class FloatText:
    __slots__ = ("pos", "text", "life", "max_life", "color", "size", "vel")

    def __init__(self, pos, text, color, size=26, life=0.9):
        self.pos = pygame.Vector2(pos)
        self.text = text
        self.life = life
        self.max_life = life
        self.color = color
        self.size = size
        self.vel = pygame.Vector2(0, -70)

    def update(self, dt):
        self.life -= dt
        self.pos += self.vel * dt
        self.vel.y += 90 * dt


class Smoke:
    __slots__ = ("pos", "life", "max_life", "radius", "color")

    def __init__(self, pos, life, radius, color):
        self.pos = pygame.Vector2(pos)
        self.life = life
        self.max_life = life
        self.radius = radius
        self.color = color

    def update(self, dt):
        self.life -= dt
        self.radius += 40 * dt


class Effects:
    """所有特效的容器，battle 里有一个实例。"""

    def __init__(self):
        self.items = []

    def clear(self):
        self.items.clear()

    def update(self, dt):
        for it in self.items:
            it.update(dt)
        self.items = [it for it in self.items if it.life > 0]

    # ---- 各种特效 ----
    def hit_spark(self, pos, color, big=False):
        n = 16 if big else 9
        for _ in range(n):
            ang = random.uniform(0, math.tau)
            spd = random.uniform(120, 420 if big else 300)
            self.items.append(Particle(pos, (math.cos(ang) * spd, math.sin(ang) * spd),
                                       random.uniform(0.18, 0.42), color,
                                       random.randint(2, 4 if not big else 6), grav=520))
        self.items.append(Ring(pos, 0.22, 8 if not big else 14, color, 3, 420))

    def block_spark(self, pos, color=(150, 210, 255)):
        for _ in range(7):
            ang = random.uniform(-1.2, 1.2)
            spd = random.uniform(90, 240)
            self.items.append(Particle(pos, (math.cos(ang) * spd, math.sin(ang) * spd),
                                       0.22, color, 2, grav=380))
        self.items.append(Ring(pos, 0.18, 10, color, 2, 300))

    def dash_dust(self, fighter):
        y = fighter.pos.y - 4
        for _ in range(6):
            self.items.append(Particle((fighter.pos.x, y),
                                       (-fighter.facing * random.uniform(60, 200), -random.uniform(10, 70)),
                                       0.35, (200, 200, 220), random.randint(2, 4), grav=90))

    def jump_ring(self, fighter):
        self.items.append(Ring((fighter.pos.x, fighter.pos.y), 0.25, 12,
                              (220, 225, 245), 2, 160))

    def land_dust(self, fighter):
        for s in (-1, 1):
            for _ in range(5):
                self.items.append(Particle((fighter.pos.x + s * 10, fighter.pos.y - 2),
                                           (s * random.uniform(60, 190), -random.uniform(20, 90)),
                                           0.3, (190, 190, 205), random.randint(2, 4), grav=420))

    def projectile_burst(self, proj):
        color = (255, 230, 180)
        for _ in range(10):
            ang = random.uniform(0, math.tau)
            spd = random.uniform(60, 300)
            self.items.append(Particle(proj.pos, (math.cos(ang) * spd, math.sin(ang) * spd),
                                       0.28, color, random.randint(2, 5), grav=260))
        self.items.append(Ring(proj.pos, 0.2, 8, color, 2, 300))

    def skill_flash(self, fighter, color):
        self.items.append(Ring((fighter.pos.x, fighter.pos.y - fighter.char.height * 0.5),
                              0.3, 18, color, 3, 420))

    def smoke_bomb(self, fighter):
        for _ in range(14):
            self.items.append(Smoke((fighter.pos.x + random.uniform(-26, 26),
                                     fighter.pos.y - random.uniform(10, 90)),
                                    random.uniform(0.5, 0.9), random.uniform(10, 22),
                                    (150, 140, 175)))

    def text(self, pos, text, color, size=26, life=0.9):
        self.items.append(FloatText(pos, text, color, size, life))
