# -*- coding: utf-8 -*-
"""
selftest.py — 自测脚本（我用来确认代码没坏，学生也可以用来验证环境）
=========================================================
运行：
    python selftest.py

它不需要接 Arduino，也不会弹窗（用的是 pygame 的 dummy 显卡驱动）。
会检查：搓招识别、伤害计算、KO 判定、以及从标题到结算的完整流程。
"""

from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

try:                              # 让 Windows 终端也能正常显示中文
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import pygame  # noqa: E402

import config  # noqa: E402
import joystick  # noqa: E402
from joystick import PlayerStick  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, info=""):
    if cond:
        PASS.append(name)
        print(f"  [OK]   {name} {info}")
    else:
        FAIL.append(name)
        print(f"  [FAIL] {name} {info}")


# =========================================================
# 1. 搓招识别
# =========================================================
def _feed(stick, x, y, btn=False, extra=None, facing=1, frames=1, step=0.022):
    for _ in range(frames):
        time.sleep(step)
        now = time.monotonic()
        ts = int(now * 1000)
        b = 0 if btn else 1
        a = None if extra is None else (0 if extra else 1)
        stick.update(int(512 + x * 470), int(512 - y * 470), b, a, ts, facing, now)


def _reset(stick):
    _feed(stick, 0, 0, frames=2)


def test_gestures():
    print("\n[1] 搓招识别")
    st = PlayerStick(0)

    # 中位直接按攻击键 → 普攻
    _reset(st)
    _feed(st, 0, 0, btn=True)
    check("中位按键 = 普攻", "attack" in st.input.triggers, f"-> {st.input.triggers}")

    # 下 → 前 → 攻击 = 技能1
    st = PlayerStick(0)
    _feed(st, 0, -1, frames=4)
    _feed(st, 1, 0, frames=3)
    _feed(st, 1, 0, btn=True)
    check("↓→ + 按键 = 技能1", "skill1" in st.input.triggers, f"-> {st.input.triggers}")

    # 下 → 后 → 攻击 = 技能2
    st = PlayerStick(0)
    _feed(st, 0, -1, frames=4)
    _feed(st, -1, 0, frames=3)
    _feed(st, -1, 0, btn=True)
    check("↓← + 按键 = 技能2", "skill2" in st.input.triggers, f"-> {st.input.triggers}")

    # 面朝左边时，搓招方向要自动镜像（玩家2 往左搓才对）
    st = PlayerStick(1)
    _feed(st, 0, -1, facing=-1, frames=4)
    _feed(st, -1, 0, facing=-1, frames=3)
    _feed(st, -1, 0, btn=True, facing=-1)
    check("玩家2 镜像搓招", "skill1" in st.input.triggers, f"-> {st.input.triggers}")

    # 一直按着下前斜向 + 攻击 → 也算技能1（对新手宽容）
    st = PlayerStick(0)
    _feed(st, 0.8, -0.8, frames=5)
    _feed(st, 0.8, -0.8, btn=True)
    check("按住下前 + 按键 = 技能1", "skill1" in st.input.triggers, f"-> {st.input.triggers}")

    # 键盘没有操作：按住前不放不属于搓招
    st = PlayerStick(0)
    _feed(st, 1, 0, frames=8)
    _feed(st, 1, 0, btn=True)
    check("只按前 = 普攻", "attack" in st.input.triggers, f"-> {st.input.triggers}")

    # 前前后 → 冲刺（6 字段固件用）
    st = PlayerStick(0)
    _feed(st, 1, 0, frames=4)
    _feed(st, 0, 0, frames=2)
    _feed(st, 1, 0, frames=4)
    check("双击前 = 冲刺", "dash" in st.input.triggers, f"-> {st.input.triggers}")

    # 外接大按键（8 字段）
    st = PlayerStick(0)
    _feed(st, 0, 0, extra=True)
    check("外接大按键 = 冲刺", "dash" in st.input.triggers, f"-> {st.input.triggers}")

    # 死区
    st = PlayerStick(0)
    _feed(st, 0.1, 0.1, frames=2)
    check("死区生效", abs(st.input.x) < 1e-6 and abs(st.input.y) < 1e-6)

    # 6 字段协议（没有外接按键）
    st = PlayerStick(1)
    _feed(st, 0, 0, extra=None)
    check("6 字段：没有第二按键", st.input.button2 is False and st.has_extra_button is False)


# =========================================================
# 2. 伤害 / 防御 / KO
# =========================================================
def test_battle():
    print("\n[2] 战斗规则")
    from battle import Battle
    from characters import CHARACTERS

    b = Battle(CHARACTERS[0], CHARACTERS[2])
    b.state = "fight"
    a, d = b.fighters
    d.pos.update(a.pos.x + 40, config.GROUND_Y)

    hp0 = d.hp
    b.apply_hit(a, d, a.char.attacks[0])
    check("普攻能造成伤害", d.hp < hp0, f"{hp0} -> {d.hp}")
    check("连击计数 +1", a.combo_hits == 1, f"combo={a.combo_hits}")

    # 无敌帧内不会被打第二次
    d.invuln = 0.2
    hp1 = d.hp
    b.apply_hit(a, d, a.char.attacks[0])
    check("无敌帧生效", d.hp == hp1)

    # 防御：伤害只剩 25%（block_age 大 = 老防御，不算弹反）
    d.invuln = 0.0
    d.hitstun = 0.0
    d.blocking = True
    d.block_age = 1.0
    hp2 = d.hp
    b.apply_hit(a, d, a.char.attacks[0])
    lost = hp2 - d.hp
    check("防御减伤", 0 < lost <= a.char.attacks[0].damage * config.BLOCK_DAMAGE_RATIO + 0.01,
          f"掉了 {lost:.1f}")

    # KO
    d.blocking = False
    d.invuln = 0.0
    d.hp = 1.0
    b.apply_hit(a, d, a.char.attacks[2])
    check("血量归零 = KO", d.dead and b.state == "ko", f"state={b.state}")

    # 回合推进：KO 之后继续 update 会进入下一回合
    for _ in range(240):
        b.update(1 / 60, None)
    check("回合会推进", b.round_no >= 2 and a.wins >= 1,
          f"round={b.round_no} wins={a.wins} state={b.state}")

    # 决胜局结束
    a.wins = config.ROUNDS_TO_WIN - 1
    b.state = "fight"
    b.fighters[1].hp = 1.0
    b.fighters[1].invuln = 0.0
    b.apply_hit(b.fighters[0], b.fighters[1], b.fighters[0].char.attacks[2])
    for _ in range(200):
        b.update(1 / 60, None)
    check("三局两胜会结束比赛", b.match_over, f"wins={a.wins}")


# =========================================================
# 3. 距离 / 弹道（确保"贴脸真的打得到"）
# =========================================================
def test_spacing():
    print("\n[3] 距离与弹道")
    from battle import Battle
    from characters import CHARACTERS

    # 近战：把两个人顶到"最近距离"，看战士能不能打到刺客
    b = Battle(CHARACTERS[0], CHARACTERS[3])
    b.state = "fight"
    a, d = b.fighters
    sep = (a.char.width + d.char.width) * 0.5 + config.CHAR_GAP
    a.pos.update(500, config.GROUND_Y)
    d.pos.update(500 + sep, config.GROUND_Y)
    a.facing, d.facing = 1, -1
    a.start_attack(a.char.attacks[0], b)
    for _ in range(40):
        b.update(1 / 60, None)
    check("贴脸时近战打得到", d.hp < d.char.max_hp,
          f"{d.hp:.0f}/{d.char.max_hp:.0f}")

    # 远程：法师的飞弹能不能命中
    b = Battle(CHARACTERS[1], CHARACTERS[2])
    b.state = "fight"
    m, t = b.fighters
    m.pos.update(420, config.GROUND_Y)
    t.pos.update(820, config.GROUND_Y)
    m.facing, t.facing = 1, -1
    m.start_attack(m.char.attacks[0], b)
    for _ in range(80):
        b.update(1 / 60, None)
    check("法师飞弹能命中", t.hp < t.char.max_hp, f"{t.hp:.0f}/{t.char.max_hp:.0f}")

    # 技能：能量/冷却检查
    b = Battle(CHARACTERS[0], CHARACTERS[2])
    b.state = "fight"
    f = b.fighters[0]
    f.energy = 5.0
    ok = f.start_attack(f.char.skill1, b)
    check("能量不够放不出技能", (not ok) and f.action is None)
    f.energy = 100.0
    ok = f.start_attack(f.char.skill1, b)
    check("能量够就能放技能", ok and f.action is not None)
    f.action = None
    f.cooldowns[f.char.skill1.name] = 5.0
    ok = f.start_attack(f.char.skill1, b)
    check("冷却中放不出技能", not ok)


# =========================================================
# 4. 输入缓冲 / 弹反 / 回合计时 / 训练场
# =========================================================
def test_feel():
    print("\n[4] 手感与进阶规则")
    from battle import Battle
    from characters import CHARACTERS
    from joystick import PlayerInput

    def fake(x=0.0, y=0.0, triggers=()):
        inp = PlayerInput()
        inp.connected = True
        inp.x, inp.y = x, y
        inp.triggers = set(triggers)
        return inp

    # --- 连段：出招中再按攻击，应该接第二段 ---
    b = Battle(CHARACTERS[0], CHARACTERS[3])
    b.state = "fight"
    a = b.fighters[0]
    b.fighters[1].pos.update(880, config.GROUND_Y)
    b.update(1 / 60, [fake(triggers=["attack"]), None])
    ok_first = a.action is not None and a.action.attack.name == a.char.attacks[0].name
    b.update(1 / 60, [fake(triggers=["attack"]), None])
    chained, chained_name = False, None
    for _ in range(12):                      # 连段窗口在起手之后才开，等几帧
        b.update(1 / 60, [fake(), None])
        if a.action is not None and a.action.attack.name == a.char.attacks[1].name:
            chained, chained_name = True, a.action.attack.name
            break
    check("连段能接第二段", ok_first and chained, f"-> {chained_name}")

    # --- 输入缓冲：收招前 0.1 秒按的键，收招后要补发 ---
    b2 = Battle(CHARACTERS[1], CHARACTERS[3])
    b2.state = "fight"
    m = b2.fighters[0]
    b2.update(1 / 60, [fake(triggers=["attack"]), None])
    for _ in range(19):
        b2.update(1 / 60, [fake(), None])          # 快到收招末尾
    old = m.action
    b2.update(1 / 60, [fake(triggers=["attack"]), None])   # 提前按
    fired = False
    for _ in range(40):
        b2.update(1 / 60, [fake(), None])
        if m.action is not None and m.action is not old:
            fired = True
            break
    check("收招前按的键会补发（输入缓冲）", fired)

    # --- 弹反 ---
    b3 = Battle(CHARACTERS[0], CHARACTERS[2])
    b3.state = "fight"
    atk_f, dfd = b3.fighters
    dfd.pos.update(atk_f.pos.x + 60, config.GROUND_Y)
    dfd.blocking = True
    dfd.block_age = 0.02                     # 刚按下防御 = 弹反窗口
    e0, hp0 = dfd.energy, dfd.hp
    b3.apply_hit(atk_f, dfd, atk_f.char.attacks[0])
    check("弹反：完全免伤", dfd.hp == hp0, f"hp={dfd.hp:.1f}")
    check("弹反：回能量 + 对方僵直", dfd.energy > e0 and atk_f.hitstun > 0)

    # --- 回合计时 ---
    b4 = Battle(CHARACTERS[0], CHARACTERS[1])
    b4.state = "fight"
    b4.time_left = 0.02
    b4.fighters[1].hp = 5.0                  # 玩家2 血少 → 时间到应该输
    for _ in range(4):
        b4.update(1 / 60, None)
    check("时间到按血量判胜负",
          b4.state == "ko" and b4.winner is b4.fighters[0], f"state={b4.state}")

    # --- 连击递减：对方还在硬直里时，第二下伤害更低；分开打则是满伤害 ---
    b6 = Battle(CHARACTERS[0], CHARACTERS[2])
    b6.state = "fight"
    a6, d6 = b6.fighters
    d6.pos.update(a6.pos.x + 60, config.GROUND_Y)
    hp0 = d6.hp
    b6.apply_hit(a6, d6, a6.char.attacks[0])
    dmg1 = hp0 - d6.hp
    d6.invuln = 0.0                          # 硬直保留 = 真连击
    hp1 = d6.hp
    b6.apply_hit(a6, d6, a6.char.attacks[0])
    dmg2 = hp1 - d6.hp
    check("连击递减（真连击第二下更轻）", dmg2 < dmg1, f"{dmg1:.1f} -> {dmg2:.1f}")

    d6.invuln = 0.0
    d6.hitstun = 0.0                         # 硬直结束 = 不是连击
    hp2 = d6.hp
    b6.apply_hit(a6, d6, a6.char.attacks[0])
    dmg3 = hp2 - d6.hp
    check("分开打的攻击不打折", dmg3 > dmg2, f"{dmg2:.1f} -> {dmg3:.1f}")

    # --- 训练场打不死 ---
    b5 = Battle(CHARACTERS[0], CHARACTERS[3])
    b5.state = "fight"
    b5.training = True
    b5.infinite_hp = True
    a5, d5 = b5.fighters
    d5.hp = 1.0
    b5.apply_hit(a5, d5, a5.char.attacks[2])
    check("训练场：打不死且血量回满",
          (not d5.dead) and d5.hp == d5.char.max_hp, f"hp={d5.hp:.0f}")


# =========================================================
# 5. 完整流程（用 AI 跑一遍：标题 → 选人 → 战斗 → 结算）
# =========================================================
def test_full_flow():
    print("\n[5] 完整流程（AI 自动打）")
    import importlib
    import main as main_mod
    import sim

    board = sim.SimBoard(demo=True)
    board.start()
    app = main_mod.App(board)
    from scenes import TitleScene
    app.set_scene(TitleScene(app))
    app.run(max_frames=3600, fixed_dt=1.0 / 60.0)
    visited = app.visited
    print(f"  经历过的界面：{visited}")
    check("能进入选人界面", "SelectScene" in visited)
    check("能进入战斗", "BattleScene" in visited)
    check("能打到结算", "ResultScene" in visited)
    check("循环没有崩", True)


# =========================================================
def main():
    print("=" * 58)
    print(" 双摇杆格斗 · 自测")
    print("=" * 58)
    test_gestures()
    test_battle()
    test_spacing()
    test_feel()
    test_full_flow()

    print("\n" + "=" * 58)
    print(f" 通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        for name in FAIL:
            print("   失败：" + name)
        return 1
    print(" 全部通过 ✔")
    return 0


if __name__ == "__main__":
    sys.exit(main())
