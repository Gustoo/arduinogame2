# -*- coding: utf-8 -*-
"""
render_shots.py — 开发/写文档用：把每个界面截成 PNG（不需要硬件）
=========================================================
运行：
    python render_shots.py
会在 shots/ 目录下生成 title.png / select.png / battle1.png / battle2.png /
result.png / calibrate.png，方便放进 README 或投屏讲解。
"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import art  # noqa: E402
import config  # noqa: E402
import joystick  # noqa: E402
from characters import CHARACTERS  # noqa: E402
from main import App  # noqa: E402
from scenes import (BattleScene, CalibrateScene, ResultScene, SelectScene,  # noqa: E402
                    TitleScene)
from sim import SimBoard  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")


def fake_input(x=0.0, y=0.0, button=False, button2=False, extra=True):
    inp = joystick.PlayerInput()
    inp.connected = True
    inp.x, inp.y = x, y
    inp.button, inp.button2 = button, button2
    inp.tag = "D" if y < -0.5 else ("U" if y > 0.5 else None)
    inp.raw = (int(512 + x * 470), int(512 - y * 470), 0 if button else 1,
               (0 if button2 else 1) if extra else 0)
    return inp


def save(app, name):
    app._present()
    path = os.path.join(OUT, name)
    pygame.image.save(app.canvas, path)
    print("saved", path)


def settle(scene, board, app, max_frames=80):
    """截图前再跑几帧，等白闪和大字消失，画面干净一点"""
    for _ in range(max_frames):
        b = getattr(scene, "battle", None)
        if b is not None and b.announce_t <= 0 and not any(f.flash > 0 for f in b.fighters):
            return
        board.context = [(f.pos.x, f.pos.y) for f in scene.battle.fighters]
        inputs = board.poll(app.facings)
        scene.handle_inputs(inputs)
        scene.update(1.0 / 60.0)


def main():
    os.makedirs(OUT, exist_ok=True)
    board = SimBoard(demo=True)
    board.start()
    app = App(board)

    # ---- 标题 ----
    scene = TitleScene(app)
    app.set_scene(scene)
    scene.handle_inputs([fake_input(0.42, -0.1), fake_input(-0.73, 0.22, button=True)])
    scene.update(0.4)
    scene.draw(app.canvas)
    save(app, "title.png")

    # ---- 选人 ----
    sel = SelectScene(app)
    app.set_scene(sel)
    sel.sel = [0, 4]
    sel.locked = [True, False]
    sel.handle_inputs([fake_input(), fake_input()])
    sel.update(0.3)
    sel.draw(app.canvas)
    save(app, "select.png")

    # ---- 战斗（跑 220 帧让 AI 打起来，等白闪/大字消失再截）----
    bs = BattleScene(app, CHARACTERS[0], CHARACTERS[3])
    app.set_scene(bs)
    for i in range(220):
        board.context = [(f.pos.x, f.pos.y) for f in bs.battle.fighters]
        inputs = board.poll(app.facings)
        bs.handle_inputs(inputs)
        bs.update(1 / 60.0)
    settle(bs, board, app)
    bs.draw(app.canvas)
    save(app, "battle1.png")

    for i in range(90):
        board.context = [(f.pos.x, f.pos.y) for f in bs.battle.fighters]
        inputs = board.poll(app.facings)
        bs.handle_inputs(inputs)
        bs.update(1 / 60.0)
    settle(bs, board, app)
    bs.draw(app.canvas)
    save(app, "battle2.png")

    # ---- 换个组合再截一张（弓箭手 vs 忍者，看手里剑）----
    bs2 = BattleScene(app, CHARACTERS[2], CHARACTERS[4])
    app.set_scene(bs2)
    for i in range(150):
        board.context = [(f.pos.x, f.pos.y) for f in bs2.battle.fighters]
        inputs = board.poll(app.facings)
        bs2.handle_inputs(inputs)
        bs2.update(1 / 60.0)
    settle(bs2, board, app)
    bs2.draw(app.canvas)
    save(app, "battle3.png")

    # ---- 训练场（不掉血 + 最近出招提示）----
    ts = BattleScene(app, CHARACTERS[0], CHARACTERS[1], training=True)
    app.set_scene(ts)
    ts.battle.last_move = ["剑气斩", "陨石火球"]
    ts.battle.hits = [7, 4]
    for i in range(120):
        board.context = [(f.pos.x, f.pos.y) for f in ts.battle.fighters]
        inputs = board.poll(app.facings)
        ts.handle_inputs(inputs)
        ts.update(1 / 60.0)
    ts.draw(app.canvas)
    save(app, "training.png")

    # ---- 出招表 ----
    app.show_move_list = True
    ts.draw(app.canvas)
    save(app, "movelist.png")
    app.show_move_list = False

    # ---- 结算 ----
    bs.battle.fighters[0].wins = 2
    bs.battle.winner = bs.battle.fighters[0]
    res = ResultScene(app, bs.battle)
    app.set_scene(res)
    res.wait = 1.2
    res.update(0.4)
    res.draw(app.canvas)
    save(app, "result.png")

    # ---- 校准 ----
    cal = CalibrateScene(app)
    app.set_scene(cal)
    cal.handle_inputs([fake_input(0.6, 0.5), fake_input(-0.2, -0.9, button2=True)])
    cal.update(0.2)
    cal.draw(app.canvas)
    save(app, "calibrate.png")

    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
