# -*- coding: utf-8 -*-
"""
main.py — 启动入口
=========================================================
在 PyCharm 里直接右键 Run main.py 就行（工作目录会自动设成本文件夹）。

命令行参数（在 PyCharm 里可以写进 Run → Edit Configurations → Parameters）：
    --port COM4     指定串口（默认自动搜索）
    --calibrate     启动就进入"摇杆校准"界面，排查接线用
    --training      启动直接进训练场（不掉血、可以放心练搓招）
    --fullscreen    全屏
    --hitbox        显示攻击判定框（上课讲"判定范围"很好用）
    --fps           右上角显示帧率
    --demo          没接硬件也能看：电脑自动演示（AI 互打）

键盘：只用于退出和调试，游戏本身不需要键盘。
    ESC  返回 / 退出        P  暂停        F11  全屏
    F1   判定框             F3 出招表     F2   帧率
"""

from __future__ import annotations

import argparse
import sys

import pygame

import art
import config
import joystick
from scenes import (BattleScene, CalibrateScene, ResultScene, SelectScene,
                    TitleScene)


class App:
    def __init__(self, board, fullscreen: bool = False):
        pygame.init()
        pygame.display.set_caption("双摇杆格斗 · Joystick Arena")
        self.window = None
        self.fullscreen = fullscreen
        self._make_window(fullscreen)          # 先建窗口，convert() 才不会报错
        self.canvas = pygame.Surface((config.SCREEN_W, config.SCREEN_H)).convert()

        self.clock = pygame.time.Clock()
        self.board = board
        self.dt = 1.0 / config.FPS
        self.facings = (1, -1)
        self.running = True
        self.scene = None
        self.visited = []
        self.fps_shown = 0.0
        self.show_fps = config.SHOW_FPS
        self.frames = 0
        self.training = False        # 训练场模式（不掉血）
        self.show_move_list = False  # F3 出招表
        self._scaled = None          # 缩放缓存（窗口不是 1280x720 时用）
        self._scaled_size = None

    # -----------------------------------------------------
    def _make_window(self, fullscreen: bool):
        if fullscreen:
            self.window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.window = pygame.display.set_mode((config.SCREEN_W, config.SCREEN_H),
                                                  pygame.RESIZABLE)

    def set_scene(self, scene):
        self.scene = scene
        self.visited.append(type(scene).__name__)
        scene.enter()

    def start_battle(self, c1, c2, training: bool = False):
        self.set_scene(BattleScene(self, c1, c2, training=training))

    # -----------------------------------------------------
    def _handle_events(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                self.running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    if isinstance(self.scene, TitleScene) or self.scene is None:
                        self.running = False
                    else:
                        self.training = False
                        self.set_scene(TitleScene(self))
                elif ev.key in (pygame.K_F11, pygame.K_f):
                    self.fullscreen = not self.fullscreen
                    self._make_window(self.fullscreen)
                elif ev.key == pygame.K_F1:
                    config.SHOW_HITBOX = not config.SHOW_HITBOX
                elif ev.key == pygame.K_F2:
                    self.show_fps = not self.show_fps
                elif ev.key == pygame.K_F3:
                    self.show_move_list = not self.show_move_list
                elif ev.key == pygame.K_p:
                    toggle = getattr(self.scene, "toggle_pause", None)
                    if callable(toggle):
                        toggle()

    def _present(self):
        ww, wh = self.window.get_size()
        if ww == config.SCREEN_W and wh == config.SCREEN_H:
            self.window.blit(self.canvas, (0, 0))
        else:
            scale = min(ww / config.SCREEN_W, wh / config.SCREEN_H)
            nw = max(1, int(config.SCREEN_W * scale))
            nh = max(1, int(config.SCREEN_H * scale))
            if self._scaled is None or self._scaled_size != (nw, nh):
                self._scaled = pygame.Surface((nw, nh)).convert()
                self._scaled_size = (nw, nh)
            pygame.transform.smoothscale(self.canvas, (nw, nh), self._scaled)
            self.window.fill((0, 0, 0))
            self.window.blit(self._scaled, ((ww - nw) // 2, (wh - nh) // 2))
        pygame.display.flip()

    def _draw_fps(self):
        if not self.show_fps:
            return
        art.draw_text(self.canvas, f"{self.fps_shown:5.1f} FPS", 16, (180, 255, 190),
                      (config.SCREEN_W - 12, 12), anchor="topright", bold=True)

    # -----------------------------------------------------
    def run(self, max_frames: int | None = None, fixed_dt: float | None = None):
        try:
            while self.running:
                if fixed_dt is None:
                    dt = self.clock.tick(config.FPS) / 1000.0
                    self.fps_shown = self.clock.get_fps()
                else:
                    dt = fixed_dt
                dt = min(dt, 0.05)
                self.dt = dt

                self._handle_events()

                if hasattr(self.board, "context"):
                    self.board.context = None

                inputs = self.board.poll(self.facings)
                self.scene.handle_inputs(inputs)
                self.scene.update(dt)
                self.scene.draw(self.canvas)
                self._draw_fps()
                self._present()

                self.frames += 1
                if max_frames is not None and self.frames >= max_frames:
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        try:
            self.board.stop()
        except Exception:
            pass
        pygame.quit()


# =========================================================
# 命令行
# =========================================================
def parse_args(argv=None):
    p = argparse.ArgumentParser(description="双摇杆格斗（Arduino + pygame）")
    p.add_argument("--port", default=None, help="串口，例如 COM4；不写就自动搜索")
    p.add_argument("--fullscreen", action="store_true", help="全屏启动")
    p.add_argument("--calibrate", action="store_true", help="启动即进入摇杆校准界面")
    p.add_argument("--hitbox", action="store_true", help="显示攻击判定框")
    p.add_argument("--fps", action="store_true", help="显示帧率")
    p.add_argument("--demo", action="store_true", help="模拟模式：AI 自动演示，无需硬件")
    p.add_argument("--training", action="store_true", help="直接进训练场（不掉血，练搓招）")
    return p.parse_args(argv)


def build_board(args):
    if args.demo:
        from sim import SimBoard
        board = SimBoard(demo=True)
        board.start()
        return board
    board = joystick.Board()
    board.start()
    return board


def main(argv=None):
    args = parse_args(argv)
    if args.port:
        config.SERIAL_PORT = args.port
    if args.fullscreen:
        config.FULLSCREEN = True
    if args.hitbox:
        config.SHOW_HITBOX = True

    board = build_board(args)
    app = App(board, fullscreen=config.FULLSCREEN)
    app.show_fps = args.fps or config.SHOW_FPS
    if args.training:
        app.training = True
        app.set_scene(SelectScene(app))
    elif args.calibrate:
        app.set_scene(CalibrateScene(app))
    else:
        app.set_scene(TitleScene(app))
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
