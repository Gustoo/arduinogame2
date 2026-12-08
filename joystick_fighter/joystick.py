# -*- coding: utf-8 -*-
"""
joystick.py — 摇杆驱动（串口 → 方向 / 按键 / 搓招）
=========================================================
这个文件干三件事：

1. 后台线程读串口，把 Arduino 发来的一行数字切开；
2. 把 0..1023 的原始值变成 -1..1 的"人话"（含死区、方向反转）；
3. 记住最近一段时间搓过哪些方向，判断"这一下按攻击键是不是在放技能"。

串口协议（固件 joystick3.ino）：
    每 20ms 一行： x1,y1,b1,a1,x2,y2,b2,a2
    也兼容旧固件      x1,y1,b1,x2,y2,b2      （没有外接大按键）
    也兼容单摇杆固件  x1,y1,b1                （只有玩家1能玩）
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque

import config

try:
    import serial
    from serial.tools import list_ports

    HAS_SERIAL = True
except ImportError:      # 没装 pyserial 时给一句中文提示，而不是崩掉
    HAS_SERIAL = False


# =========================================================
# 找端口
# =========================================================
def find_serial_port():
    """返回一个最像 Arduino 的端口名；找不到返回 None。"""
    if config.SERIAL_PORT and str(config.SERIAL_PORT).lower() != "auto":
        return str(config.SERIAL_PORT)
    if not HAS_SERIAL:
        return None
    try:
        ports = list(list_ports.comports())
    except Exception:
        return None

    skip_words = ("蓝牙", "bluetooth", "bthenum", "bthmodem", "rfcomm")
    best, best_score = None, 0.0
    for p in ports:
        text = f"{p.device} {p.description or ''} {p.hwid or ''}".lower()
        if any(w in text for w in skip_words):
            continue
        score = 0.0
        for kw in ("ch340", "ch341", "arduino", "usb-serial", "usb serial",
                   "cp210", "ft232", "1a86", "2341", "usbmodem", "ttyacm", "wchusbserial"):
            if kw in text:
                score += 2.0
        if p.vid in (0x1A86, 0x2341, 0x2A03, 0x10C4, 0x0403):
            score += 2.0
        if score > best_score:
            best, best_score = p.device, score
    if best:
        return best

    # 实在认不出来，就按 COM 号从小到大试第一个（Windows 常见情况）
    coms = []
    for p in ports:
        d = p.device.upper()
        if d.startswith("COM") and d[3:].isdigit():
            coms.append((int(d[3:]), p.device))
    if coms:
        coms.sort()
        return coms[0][1]
    return None


# =========================================================
# 串口读取线程
# =========================================================
class SerialLink(threading.Thread):
    """后台一直读串口；断了就自动重连，并记录当前状态给界面显示。"""

    def __init__(self):
        super().__init__(daemon=True, name="serial-link")
        self.lock = threading.Lock()
        self.raw = None              # (fields_tuple, monotonic_time)
        self.status = "searching"    # searching / ok / lost / error
        self.message = "正在搜索 Arduino…"
        self.port = None
        self._stop_flag = threading.Event()

    # ---- 给界面用 ----
    def _set(self, status, message):
        with self.lock:
            self.status = status
            self.message = message

    def snapshot(self):
        with self.lock:
            return self.status, self.message, self.raw

    def stop(self):
        self._stop_flag.set()

    def run(self):
        while not self._stop_flag.is_set():
            if not HAS_SERIAL:
                self._set("error", "没有安装 pyserial：请在终端运行  pip install pyserial")
                self._stop_flag.wait(2.0)
                continue

            port = self.port or find_serial_port()
            if not port:
                self._set("searching", "没找到 Arduino，请检查 USB 线和板子上的灯")
                self._stop_flag.wait(1.0)
                continue

            try:
                ser = serial.Serial(port, config.BAUDRATE,
                                    timeout=config.SERIAL_TIMEOUT_MS / 1000.0)
            except Exception as exc:
                self.port = None
                self._set("error", f"打不开 {port}：{exc}（Arduino IDE 的串口监视器是不是还开着？）")
                self._stop_flag.wait(1.2)
                continue

            self.port = port
            self._set("ok", f"已连接 {port}")
            try:
                ser.reset_input_buffer()
            except Exception:
                pass

            while not self._stop_flag.is_set():
                try:
                    line = ser.readline()
                except Exception as exc:
                    self._set("lost", f"{port} 读取失败：{exc}")
                    break
                if not line:
                    continue                    # 只是这一次没数据，继续等
                text = line.decode("ascii", "ignore").strip()
                if not text:
                    continue
                if text.startswith("#"):
                    self._set("ok", f"已连接 {port}（握手 {text}）")
                    continue
                try:
                    fields = tuple(int(v) for v in text.split(","))
                except ValueError:
                    continue
                if len(fields) not in (3, 6, 8):
                    continue
                with self.lock:
                    self.raw = (fields, time.monotonic())

            try:
                ser.close()
            except Exception:
                pass
            with self.lock:
                self.raw = None
            if not self._stop_flag.is_set():
                self._set("lost", f"{port} 断开，正在重连…")
                self._stop_flag.wait(0.9)


# =========================================================
# 一帧的输入结果（战斗逻辑只认这个）
# =========================================================
class PlayerInput:
    __slots__ = ("x", "y", "button", "button2", "pressed", "pressed2",
                 "tag", "triggers", "raw", "connected", "fresh")

    def __init__(self):
        self.x = 0.0             # -1..1 左右（右为正）
        self.y = 0.0             # -1..1 上下（上为正）
        self.button = False      # 摇杆自带按键是否按住
        self.button2 = False     # 外接大按键是否按住
        self.pressed = False     # 这一帧刚按下（上升沿）
        self.pressed2 = False
        self.tag = None          # 当前方向，如 "D" "DF" "U" "B"
        self.triggers = set()    # 这一帧触发的动作：jump / attack / skill1 / skill2 / dash
        self.raw = (512, 512, 1, 1)
        self.connected = False
        self.fresh = False       # 是不是新的一帧数据（串口 50Hz，画面 60Hz）

    def is_menu_confirm(self):
        return self.pressed or self.pressed2


# =========================================================
# 单个玩家的摇杆：归一化 + 搓招识别
# =========================================================
def _axis(raw, invert):
    v = (raw - 512.0) / 480.0
    v = max(-1.0, min(1.0, v))
    return -v if invert else v


def _deadzone(x, y, dz):
    m = math.hypot(x, y)
    if m <= dz or m <= 1e-6:
        return 0.0, 0.0
    k = (m - dz) / (1.0 - dz)
    k /= m
    return x * k, y * k


def _raw_tag(x, y):
    t = config.DIR_THRESHOLD
    h = "R" if x > t else ("L" if x < -t else "")
    v = "U" if y > t else ("D" if y < -t else "")
    return (v + h) or None


def _to_facing(tag, facing):
    """把 左/右 换成 前/后（F/B），这样两个人搓同一招不用镜像记忆。"""
    if not tag:
        return None
    if facing >= 0:
        return tag.replace("R", "F").replace("L", "B")
    return tag.replace("R", "B").replace("L", "F")


class PlayerStick:
    def __init__(self, index: int):
        self.index = index
        self.input = PlayerInput()
        self.history = deque(maxlen=16)     # [(时间, 方向标签)]
        self.pending_tag = None
        self.pending_since = 0.0
        self.last_tag = None
        self.last_ts = None
        self.prev_button = False
        self.prev_button2 = False
        self.prev_up = False
        self.last_f_time = None
        self.pending_dash = False
        self.has_extra_button = False
        self.facing = 1 if index == 0 else -1

    # ---------- 断线 ----------
    def set_disconnected(self):
        inp = self.input
        inp.connected = False
        inp.x = inp.y = 0.0
        inp.button = inp.button2 = False
        inp.pressed = inp.pressed2 = False
        inp.triggers.clear()
        inp.tag = None
        inp.fresh = False
        self.prev_button = self.prev_button2 = False
        self.prev_up = False

    # ---------- 主更新 ----------
    def update(self, rawx, rawy, b_raw, a_raw, ts, facing, now=None):
        """ts   = 这一帧数据的时间戳（毫秒，用来判断"是不是新的一帧"）
           now  = 当前秒数（搓招判定用）。真实板子传系统时间，模拟器传自己的时钟。
        """
        if now is None:
            now = time.monotonic()
        inp = self.input
        inp.connected = True
        self.facing = facing

        fresh = ts != self.last_ts
        inp.fresh = fresh
        self.last_ts = ts

        if fresh:
            x = _axis(rawx, config.INVERT_X[self.index])
            y = -_axis(rawy, config.INVERT_Y[self.index])   # 上为正
            x, y = _deadzone(x, y, config.DEADZONE)
            inp.x, inp.y = x, y
            inp.raw = (rawx, rawy, b_raw, a_raw)

            button = (b_raw == 0) if config.BUTTON_ACTIVE_LOW else (b_raw != 0)
            if a_raw is None:
                self.has_extra_button = False
                button2 = False
            else:
                self.has_extra_button = True
                button2 = (a_raw == 0) if config.BUTTON_ACTIVE_LOW else (a_raw != 0)
            inp.button, inp.button2 = button, button2

            inp.pressed = button and not self.prev_button
            inp.pressed2 = button2 and not self.prev_button2
            self.prev_button, self.prev_button2 = button, button2

            inp.triggers.clear()

            # --- 搓招记账 ---
            self._track_direction(x, y, now)

            # --- 跳跃（往上推的一瞬间）---
            up_now = y > config.UP_TRIGGER
            if config.JUMP_TRIGGER_EDGE:
                if up_now and not self.prev_up:
                    inp.triggers.add("jump")
            elif up_now:
                inp.triggers.add("jump")
            self.prev_up = up_now

            # --- 冲刺（6 字段固件时靠"前前"双击）---
            if self.pending_dash:
                inp.triggers.add("dash")
                self.pending_dash = False

            # --- 按键：先看是不是搓出了招 ---
            if inp.pressed:
                if self._match(config.MOTION_SKILL1, now):
                    inp.triggers.add("skill1")
                    self.history.clear()
                elif self._match(config.MOTION_SKILL2, now):
                    inp.triggers.add("skill2")
                    self.history.clear()
                else:
                    inp.triggers.add("attack")
                    self.history.clear()

            if inp.pressed2:
                inp.triggers.add(config.EXTRA_BUTTON_ACTION)

            inp.tag = self.pending_tag
        else:
            # 串口这帧没给新数据：保持按住状态，但不再重复触发
            inp.pressed = False
            inp.pressed2 = False
            inp.triggers.clear()
            inp.tag = self.pending_tag

    # ---------- 方向历史 ----------
    def _track_direction(self, x, y, now):
        tag = _to_facing(_raw_tag(x, y), self.facing)
        if tag != self.pending_tag:
            self.pending_tag = tag
            self.pending_since = now
            # 回中位不需要"稳定时间"，立刻记账，这样"前前"双击更容易成功
            if tag is None and self.last_tag is not None:
                self._commit(None, now)
        elif tag != self.last_tag and tag is not None and now - self.pending_since >= config.DIR_STABLE_TIME:
            self._commit(tag, now)

    def _commit(self, tag, now):
        self.last_tag = tag
        if tag is not None:
            self.history.append((now, tag))
            while self.history and now - self.history[0][0] > 3.0:
                self.history.popleft()

        # "前前"双击 = 冲刺。必须是正前方（斜前不算，否则搓招会误触发冲刺）
        if tag == "F":
            if self.last_f_time is not None and now - self.last_f_time <= config.DASH_DOUBLE_TAP:
                self.pending_dash = True
            self.last_f_time = now
        elif tag is None:
            pass                      # 中间回中不算打断
        else:
            self.last_f_time = None

    # ---------- 搓招匹配 ----------
    def _match(self, pattern, now):
        if not pattern:
            return False

        hist = list(self.history)
        idx = 0
        while idx < len(hist) and now - hist[idx][0] > config.MOTION_WINDOW:
            idx += 1
        recent = hist[max(0, idx - 1):]          # 带上窗口前最后一个方向（按住不放的情况）

        tags = [(t, tg) for t, tg in recent if tg is not None]
        live = self.pending_tag                  # 当前还按着的方向
        if live is not None and (not tags or tags[-1][1] != live):
            tags.append((now, live))
        if not tags:
            return False
        if now - tags[-1][0] > config.MOTION_LAST_DIR_AGE:
            return False

        # 情况1：最后一个方向本身就包含了整段搓招（比如一直按住"下前"斜向）
        if all(p in tags[-1][1] for p in pattern):
            return True

        # 情况2：按时间顺序逐个匹配
        i = 0
        for _t, tg in tags:
            if pattern[i] in tg:
                i += 1
                if i == len(pattern):
                    return True
        return False


# =========================================================
# 硬件板子（两个玩家）
# =========================================================
class Board:
    """对外只暴露 poll()，返回 [玩家1输入, 玩家2输入]。"""

    def __init__(self):
        self.link = SerialLink()
        self.sticks = [PlayerStick(0), PlayerStick(1)]
        self.protocol = 0            # 3 / 6 / 8
        self.started = False

    # ---- 生命周期 ----
    def start(self):
        if not self.started:
            self.link.start()
            self.started = True

    def stop(self):
        self.link.stop()

    # ---- 状态 ----
    @property
    def status(self):
        return self.link.snapshot()[0]

    @property
    def message(self):
        return self.link.snapshot()[1]

    @property
    def alive(self):
        _st, _msg, raw = self.link.snapshot()
        if raw is None:
            return False
        return (time.monotonic() - raw[1]) <= config.STALE_SECONDS

    def extra_buttons_available(self):
        return self.protocol == 8

    # ---- 取一帧 ----
    def poll(self, facings=(1, -1)):
        _st, _msg, raw = self.link.snapshot()
        alive = raw is not None and (time.monotonic() - raw[1]) <= config.STALE_SECONDS
        fields = raw[0] if raw else None

        if fields:
            self.protocol = len(fields)

        now = raw[1] if raw else time.monotonic()
        ts = int(now * 1000)

        for i, stick in enumerate(self.sticks):
            facing = facings[i] if i < len(facings) else (1 if i == 0 else -1)
            if not alive or not fields:
                stick.set_disconnected()
                continue
            if len(fields) == 3:                 # 单摇杆固件：只能给玩家1
                if i == 0:
                    stick.update(fields[0], fields[1], fields[2], None, ts, facing, now)
                else:
                    stick.set_disconnected()
                continue
            base = i * 4
            if base + 2 >= len(fields):
                stick.set_disconnected()
                continue
            a = fields[base + 3] if len(fields) >= 8 else None
            stick.update(fields[base], fields[base + 1], fields[base + 2], a,
                         ts, facing, now)

        return [s.input for s in self.sticks]
