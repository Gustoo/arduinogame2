# -*- coding: utf-8 -*-
"""
characters.py — 角色数据表
=========================================================
这里只用"数字和名字"描述 4 个角色：血量、走多快、每种攻击的伤害/范围/冷却。

想加第 5 个角色？复制下面任何一个角色那一段，改个 key 和数字，
然后把它加到文件最后的 CHARACTERS 列表里 —— 选人界面会自动多出一格。
（角色外形在 art.py 里用 pygame 图形画出来，加毛色/武器可以在那里改。）

Attack 字段速查（时间单位都是"秒"）：
    startup    出招准备时间（越大越慢、越好防）
    active     攻击判定存在的时间
    recovery   收招硬直（这段时间不能动，会被惩罚）
    damage     伤害
    box        (前方偏移, 相对脚底的高度偏移, 宽, 高)  ← 负高度值表示往上
    knockback  击退速度（像素/秒）
    lift       击飞（负值 = 往上飞）
    hitstun    对方硬直时间
    energy     消耗多少能量（技能才要）
    cooldown   冷却秒数（技能才要）
    advance    出招瞬间的前冲速度（像素/秒）
    teleport   出招瞬间瞬移距离（正 = 向前，负 = 向后）
    invuln     起手无敌时间（秒）
    projectile 发射的飞行道具（见 ProjectileSpec）
    shots      同一次发几个
    spread     多个之间的夹角（度）
    next_index 连段：这一段打完后按攻击键会接 attacks 里的第几段
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Tuple

import config


# ---------------------------------------------------------
# 飞行道具
# ---------------------------------------------------------
@dataclass
class ProjectileSpec:
    kind: str = "orb"          # 外形：orb / arrow / wave / shuriken / spike
    speed: float = 520.0       # 水平速度（像素/秒，负数由程序按朝向自动处理）
    damage: float = 8.0
    life: float = 1.5          # 存活秒数
    radius: int = 10
    vy: float = 0.0            # 额外的竖直速度（正 = 往下掉）
    gravity: float = 0.0
    pierce: int = 1            # 能打穿几个人
    scale: float = 1.0         # 外形缩放


# ---------------------------------------------------------
# 一次攻击 / 一个技能
# ---------------------------------------------------------
@dataclass
class Attack:
    name: str
    startup: float = 0.09
    active: float = 0.09
    recovery: float = 0.18
    damage: float = 8.0
    box: Tuple[float, float, float, float] = (12, -92, 58, 56)
    knockback: float = 240.0
    lift: float = -140.0
    hitstun: float = 0.22
    energy: float = 0.0
    cooldown: float = 0.0
    advance: float = 0.0
    teleport: float = 0.0
    invuln: float = 0.0
    projectile: Optional[ProjectileSpec] = None
    shots: int = 1
    spread: float = 0.0
    air_only: bool = False
    ground_only: bool = False
    unblockable: bool = False
    next_index: Optional[int] = None
    hint: str = ""             # 选人界面 / 提示条上显示的说明

    @property
    def total(self) -> float:
        return self.startup + self.active + self.recovery


# ---------------------------------------------------------
# 角色
# ---------------------------------------------------------
@dataclass
class Character:
    key: str                   # 内部标识，不要重复
    name: str                  # 显示名
    role: str                  # 一句话定位
    max_hp: float
    speed: float               # 移动速度（像素/秒）
    jump_speed: float          # 起跳速度（像素/秒）
    max_jumps: int             # 能跳几次（刺客 2 = 二段跳）
    weight: float              # 体重：越大被击退越少
    color: Tuple[int, int, int]     # 主色（衣服）
    accent: Tuple[int, int, int]    # 点缀色（武器/特效）
    attacks: list              # 普通攻击连段
    skill1: Attack             # ↓→ + 攻击键
    skill2: Attack             # ↓← + 攻击键
    air_attack: Attack         # 空中按攻击键
    width: int = 54
    height: int = 112
    tips: list = field(default_factory=list)

    # ---- 下面是给界面用的小工具 ----
    @property
    def power(self) -> float:
        """粗略的"攻击力"评分，选人界面画小条用"""
        dmg = sum(a.damage for a in self.attacks) / max(1, len(self.attacks))
        return dmg + self.skill1.damage * 0.5 + self.skill2.damage * 0.4

    @property
    def defense(self) -> float:
        return self.max_hp

    @property
    def mobility(self) -> float:
        return self.speed * 0.6 + self.jump_speed * 0.1 + (self.max_jumps - 1) * 40


# =========================================================
# 1) 战士 —— 血厚、拳拳到肉、三段连招
# =========================================================
_WARRIOR = Character(
    key="warrior",
    name="战士",
    role="高血量近战 · 三段连斩",
    max_hp=122,
    speed=214,
    jump_speed=760,
    max_jumps=1,
    weight=1.25,
    color=(196, 96, 82),
    accent=(255, 196, 120),
    width=58,
    height=114,
    attacks=[
        Attack(name="横斩", startup=0.09, active=0.09, recovery=0.19, damage=10,
               box=(10, -96, 68, 62), knockback=230, lift=-70, hitstun=0.24,
               advance=70, next_index=1),
        Attack(name="重斩", startup=0.10, active=0.10, recovery=0.22, damage=12,
               box=(10, -102, 74, 72), knockback=290, lift=-100, hitstun=0.26,
               advance=80, next_index=2),
        Attack(name="上挑", startup=0.12, active=0.12, recovery=0.34, damage=18,
               box=(6, -112, 82, 100), knockback=430, lift=-400, hitstun=0.42,
               advance=90),
    ],
    skill1=Attack(
        name="剑气斩", startup=0.20, active=0.04, recovery=0.30, damage=16,
        box=(16, -96, 40, 80), knockback=380, lift=-140, hitstun=0.34,
        energy=25, cooldown=1.1,
        projectile=ProjectileSpec(kind="wave", speed=720, damage=16, life=1.05,
                                  radius=26, scale=1.15),
        hint="↓→ + 攻击键：远距离月牙剑气",
    ),
    skill2=Attack(
        name="破阵冲锋", startup=0.14, active=0.36, recovery=0.34, damage=24,
        box=(4, -104, 88, 88), knockback=540, lift=-280, hitstun=0.45,
        energy=35, cooldown=3.2, advance=560, invuln=0.16,
        hint="↓← + 攻击键：顶着盾冲锋，撞飞对手",
    ),
    air_attack=Attack(
        name="坠星斩", startup=0.09, active=0.18, recovery=0.26, damage=15,
        box=(0, -104, 88, 104), knockback=320, lift=280, hitstun=0.30,
        air_only=True, hint="空中 + 攻击键：落下劈砍",
    ),
    tips=["近身压制，靠三段连招攒能量", "剑气斩可以远距离消耗", "冲锋有无敌帧，能穿过弹幕"],
)

# =========================================================
# 2) 法师 —— 血少、远程、会瞬移
# =========================================================
_MAGE = Character(
    key="mage",
    name="法师",
    role="低血量远程 · 瞬移保命",
    max_hp=100,
    speed=236,
    jump_speed=730,
    max_jumps=1,
    weight=0.85,
    color=(118, 110, 214),
    accent=(140, 232, 255),
    width=52,
    height=110,
    attacks=[
        Attack(name="奥术飞弹", startup=0.13, active=0.03, recovery=0.22, damage=11,
               box=(14, -88, 20, 20), knockback=140, lift=-40, hitstun=0.16,
               projectile=ProjectileSpec(kind="orb", speed=640, damage=11, life=1.6,
                                         radius=11)),
    ],
    skill1=Attack(
        name="陨石火球", startup=0.32, active=0.05, recovery=0.34, damage=22,
        box=(14, -90, 24, 24), knockback=360, lift=-160, hitstun=0.38,
        energy=30, cooldown=1.6, advance=-40,
        projectile=ProjectileSpec(kind="orb", speed=380, damage=22, life=1.9,
                                  radius=21, scale=1.6),
        hint="↓→ + 攻击键：又大又慢的爆炸火球",
    ),
    skill2=Attack(
        name="幻影闪现", startup=0.06, active=0.02, recovery=0.22, damage=0.0,
        box=(0, 0, 0, 0), energy=22, cooldown=2.4,
        teleport=-210, invuln=0.40,
        hint="↓← + 攻击键：向后瞬移并短暂无敌",
    ),
    air_attack=Attack(
        name="冰锥下落", startup=0.10, active=0.05, recovery=0.24, damage=12,
        box=(10, -80, 22, 22), knockback=200, lift=120, hitstun=0.24,
        air_only=True, advance=120,
        projectile=ProjectileSpec(kind="spike", speed=520, damage=12, life=1.0,
                                  radius=12, vy=420),
        hint="空中 + 攻击键：斜下方的冰锥",
    ),
    tips=["保持距离，用飞弹磨血", "闪现是保命技，被近身就按", "火球可以逼对手跳起来"],
)

# =========================================================
# 3) 弓箭手 —— 中距离、快箭、后跳射击
# =========================================================
_ARCHER = Character(
    key="archer",
    name="弓箭手",
    role="中距离压制 · 三连箭",
    max_hp=104,
    speed=268,
    jump_speed=780,
    max_jumps=1,
    weight=1.0,
    color=(96, 168, 108),
    accent=(220, 240, 140),
    width=52,
    height=112,
    attacks=[
        Attack(name="速射", startup=0.10, active=0.03, recovery=0.28, damage=8,
               box=(14, -92, 18, 18), knockback=150, lift=-30, hitstun=0.15,
               projectile=ProjectileSpec(kind="arrow", speed=880, damage=8, life=1.3,
                                         radius=8)),
    ],
    skill1=Attack(
        name="三连箭", startup=0.16, active=0.05, recovery=0.34, damage=9,
        box=(14, -92, 18, 18), knockback=200, lift=-60, hitstun=0.2,
        energy=26, cooldown=1.4, shots=3, spread=11.0,
        projectile=ProjectileSpec(kind="arrow", speed=940, damage=9, life=1.3,
                                  radius=8),
        hint="↓→ + 攻击键：扇形三支箭",
    ),
    skill2=Attack(
        name="后跃散射", startup=0.10, active=0.06, recovery=0.30, damage=16,
        box=(14, -92, 20, 20), knockback=300, lift=-140, hitstun=0.30,
        energy=24, cooldown=2.0, advance=-330, invuln=0.18, shots=2, spread=16.0,
        projectile=ProjectileSpec(kind="arrow", speed=1050, damage=16, life=1.2,
                                  radius=10, scale=1.3),
        hint="↓← + 攻击键：向后跳开同时射强箭",
    ),
    air_attack=Attack(
        name="空中散射", startup=0.09, active=0.04, recovery=0.26, damage=7,
        box=(12, -86, 18, 18), knockback=160, lift=-60, hitstun=0.18,
        air_only=True, shots=3, spread=18.0,
        projectile=ProjectileSpec(kind="arrow", speed=900, damage=7, life=1.0,
                                  radius=7, vy=140),
        hint="空中 + 攻击键：向下扇形散射",
    ),
    tips=["速射很快，注意节奏", "三连箭封住对手的跳跃", "后跃散射既是位移也是输出"],
)

# =========================================================
# 4) 刺客 —— 最快、二段跳、突进斩
# =========================================================
_ASSASSIN = Character(
    key="assassin",
    name="刺客",
    role="高速近战 · 二段跳突进",
    max_hp=106,
    speed=302,
    jump_speed=800,
    max_jumps=2,
    weight=0.9,
    color=(126, 96, 178),
    accent=(255, 120, 196),
    width=48,
    height=108,
    attacks=[
        Attack(name="匕首一", startup=0.06, active=0.06, recovery=0.10, damage=10,
               box=(10, -92, 64, 52), knockback=150, lift=-40, hitstun=0.20,
               advance=110, next_index=1),
        Attack(name="匕首二", startup=0.06, active=0.06, recovery=0.10, damage=10,
               box=(10, -94, 66, 54), knockback=170, lift=-50, hitstun=0.20,
               advance=120, next_index=2),
        Attack(name="回旋踢", startup=0.08, active=0.08, recovery=0.26, damage=16,
               box=(8, -100, 76, 72), knockback=400, lift=-320, hitstun=0.34,
               advance=150),
    ],
    skill1=Attack(
        name="影袭", startup=0.08, active=0.14, recovery=0.26, damage=18,
        box=(-6, -100, 96, 88), knockback=360, lift=-180, hitstun=0.36,
        energy=25, cooldown=2.0, teleport=210, invuln=0.22,
        hint="↓→ + 攻击键：瞬间穿到对手身上",
    ),
    skill2=Attack(
        name="烟雾弹", startup=0.08, active=0.05, recovery=0.24, damage=0.0,
        box=(0, 0, 0, 0), energy=28, cooldown=3.6,
        invuln=1.05, advance=-40,
        hint="↓← + 攻击键：1 秒隐身无敌",
    ),
    air_attack=Attack(
        name="落刃", startup=0.07, active=0.16, recovery=0.24, damage=14,
        box=(0, -100, 80, 96), knockback=300, lift=240, hitstun=0.30,
        air_only=True, advance=160,
        hint="空中 + 攻击键：向下突刺",
    ),
    tips=["二段跳 + 冲刺，最难被抓住", "影袭可以直接贴脸", "烟雾弹用来躲大招"],
)


# =========================================================
# 5) 忍者 —— 三段跳 + 手里剑（"学生加角色"的参考答案就是这一段）
# =========================================================
_NINJA = Character(
    key="ninja",
    name="忍者",
    role="三段跳远程 · 手里剑压制",
    max_hp=102,
    speed=286,
    jump_speed=770,
    max_jumps=3,          # ← 三段跳：空中还能再跳两次
    weight=0.9,
    color=(62, 104, 132),
    accent=(120, 240, 200),
    width=50,
    height=110,
    attacks=[
        Attack(name="手里剑", startup=0.09, active=0.03, recovery=0.22, damage=9,
               box=(14, -92, 18, 18), knockback=140, lift=-30, hitstun=0.15,
               projectile=ProjectileSpec(kind="shuriken", speed=830, damage=9,
                                         life=1.2, radius=9)),
    ],
    skill1=Attack(
        name="千本乱射", startup=0.14, active=0.05, recovery=0.30, damage=6,
        box=(14, -92, 18, 18), knockback=150, lift=-40, hitstun=0.16,
        energy=28, cooldown=2.0, shots=5, spread=15.0,
        projectile=ProjectileSpec(kind="shuriken", speed=850, damage=6, life=1.1,
                                  radius=8),
        hint="↓→ + 攻击键：五枚手里剑扇形齐射",
    ),
    skill2=Attack(
        name="瞬身斩", startup=0.08, active=0.12, recovery=0.24, damage=18,
        box=(-4, -100, 92, 84), knockback=340, lift=-170, hitstun=0.32,
        energy=24, cooldown=1.9, teleport=190, invuln=0.20,
        hint="↓← + 攻击键：瞬移到对手身前并斩击",
    ),
    air_attack=Attack(
        name="空蝉", startup=0.08, active=0.04, recovery=0.24, damage=7,
        box=(12, -86, 18, 18), knockback=160, lift=-50, hitstun=0.16,
        air_only=True, shots=2, spread=14.0,
        projectile=ProjectileSpec(kind="shuriken", speed=790, damage=7, life=1.0,
                                  radius=8, vy=220),
        hint="空中 + 攻击键：向下撒两枚手里剑",
    ),
    tips=["三段跳，最难被抓住", "手里剑压住距离，近了用瞬身斩", "千本乱射可以封住对手起跳"],
)


CHARACTERS = [_WARRIOR, _MAGE, _ARCHER, _ASSASSIN, _NINJA]


# =========================================================
# 统一缩放：config.CHAR_SCALE 一改，所有角色一起变大变小
# =========================================================
def _apply_scale(char: Character, k: float):
    if abs(k - 1.0) < 1e-6:
        return
    char.width = int(char.width * k)
    char.height = int(char.height * k)
    for atk in list(char.attacks) + [char.skill1, char.skill2, char.air_attack]:
        dx, dy, w, h = atk.box
        atk.box = (dx * k, dy * k, w * k, h * k)
        atk.knockback *= k
        atk.lift *= k
        atk.advance *= k
        atk.teleport *= k
        if atk.projectile is not None:
            atk.projectile.radius = int(atk.projectile.radius * max(1.0, k * 0.85))


for _c in CHARACTERS:
    _apply_scale(_c, config.CHAR_SCALE)


def by_key(key: str) -> Character:
    for c in CHARACTERS:
        if c.key == key:
            return c
    raise KeyError(f"没有这个角色: {key}")


def skill_hints(char: Character) -> list:
    """给 HUD 底部提示条用的文字"""
    out = []
    for a in (char.skill1, char.skill2, char.air_attack):
        if a.hint:
            out.append(a.hint)
    return out
