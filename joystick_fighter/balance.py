# -*- coding: utf-8 -*-
"""
balance.py — 平衡性测量（用 AI 打一批对局，看谁太强/太弱）
=========================================================
运行：
    python balance.py            # 每组 12 局，4 个角色两两对战
    python balance.py 20         # 每组 20 局（更准，也更慢）

输出每个角色总胜率、每个对战组合的胜负、以及平均一局多久。
改完 characters.py 的数字后跑一遍，就能看到改动有没有把平衡搞崩。
"""

from __future__ import annotations

import itertools
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import pygame  # noqa: E402

import config  # noqa: E402
from battle import Battle  # noqa: E402
from characters import CHARACTERS  # noqa: E402
from sim import SimBoard  # noqa: E402

MAX_SECONDS = 95.0
DT = 1.0 / 60.0


def run_match(c1, c2, seed: int):
    battle = Battle(c1, c2)
    battle.state = "fight"
    battle.intro_t = 0.0
    battle.announce_t = 0.0

    board = SimBoard(demo=True)
    board.set_chars([c1, c2])
    board.brains[0].rng.seed(seed * 2 + 1)
    board.brains[1].rng.seed(seed * 2 + 2)
    # 让 AI 的随机数真正不同（每局不一样）
    board.brains[0].queue.clear()
    board.brains[1].queue.clear()
    board.brains[0].decide_at = 0.0
    board.brains[1].decide_at = 0.0

    facings = (1, -1)
    t = 0.0
    while t < MAX_SECONDS:
        board.context = [(f.pos.x, f.pos.y) for f in battle.fighters]
        inputs = board.poll(facings)
        battle.update(DT, inputs)
        facings = tuple(f.facing for f in battle.fighters)
        t += DT
        if battle.match_over:
            return (None if battle.winner is None else battle.winner.index), t
        if battle.state == "over":
            return (None if battle.winner is None else battle.winner.index), t
    return None, t


def main():
    pygame.init()
    pygame.display.set_mode((320, 240))
    rounds = 12
    if len(sys.argv) > 1:
        try:
            rounds = max(1, int(sys.argv[1]))
        except ValueError:
            pass

    print(f"每组 {rounds} 局，最多 {MAX_SECONDS:.0f} 秒/局\n")
    wins = {c.key: 0 for c in CHARACTERS}
    played = {c.key: 0 for c in CHARACTERS}
    durations = []

    for c1, c2 in itertools.combinations(CHARACTERS, 2):
        w1 = w2 = draw = 0
        for k in range(rounds):
            winner, dur = run_match(c1, c2, seed=k)
            durations.append(dur)
            if winner == 0:
                w1 += 1
            elif winner == 1:
                w2 += 1
            else:
                draw += 1
        played[c1.key] += w1 + w2 + draw
        played[c2.key] += w1 + w2 + draw
        wins[c1.key] += w1
        wins[c2.key] += w2
        print(f"  {c1.name:<4} vs {c2.name:<4}   {w1:2d} : {w2:2d}   平 {draw}")

    print("\n角色总胜率：")
    for c in CHARACTERS:
        n = max(1, played[c.key])
        rate = wins[c.key] / n * 100
        bar = "█" * int(rate / 3)
        print(f"  {c.name:<4} {wins[c.key]:2d}/{n:2d}  {rate:5.1f}%  {bar}")
    if durations:
        print(f"\n平均一局 {sum(durations) / len(durations):.1f} 秒"
              f"（最长 {max(durations):.1f}）")
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
