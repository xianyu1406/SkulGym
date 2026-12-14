"""Geometry inspector. Imported only by the optional viewer."""

import math
import os
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame as pg

from . import layout as L

SIZE = (1360, 820)
BG = "#0b1019"
PANEL = "#131c2a"
FIELD = "#111e30"
BORDER = "#28364a"
TEXT = "#eef5fe"
MUTED = "#94a8c1"
CYAN = "#60ebd6"
RED = "#ff817f"
GOLD = "#ffca71"
LILAC = "#b2a3ff"
FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"


@lru_cache(maxsize=48)
def font(px, bold=False, mono=False):
    name = (
        ("consolab.ttf" if bold else "consola.ttf")
        if mono
        else ("msyhbd.ttc" if bold else "msyh.ttc")
    )
    path = FONTS / name
    return pg.font.Font(
        str(path) if path.exists() else pg.font.match_font("microsoftyahei,simhei,arial"), px
    )


def box(surface, color, rect, r=0, border=0):
    pg.draw.rect(surface, color, rect, border, border_radius=r)


def line(surface, color, a, b, width=1):
    pg.draw.line(surface, color, a, b, width)


def label(screen, x, y, msg, px=16, color=TEXT, bold=False, mono=False, align="left"):
    image = font(px, bold, mono).render(str(msg), True, color)
    rect = image.get_rect()
    setattr(rect, align, x)
    rect.centery = y
    screen.blit(image, rect)


def poly(screen, points, color):
    pg.draw.polygon(screen, color, points)
    pg.draw.aalines(screen, color, True, points)


def shade(screen, rect, color, alpha=30, solid=True):
    rect = pg.Rect(rect).clip(screen.get_clip())
    if rect.width < 1 or rect.height < 1:
        return
    layer = pg.Surface(rect.size, pg.SRCALPHA)
    layer.fill((*pg.Color(color)[:3], alpha))
    screen.blit(layer, rect)
    if solid:
        box(screen, color, rect, 2, 2)
    else:
        for x in range(rect.left, rect.right - 3, 9):
            for y in (rect.top, rect.bottom - 1):
                line(screen, color, (x, y), (min(x + 4, rect.right - 1), y))
        for y in range(rect.top, rect.bottom - 3, 9):
            for x in (rect.left, rect.right - 1):
                line(screen, color, (x, y), (x, min(y + 4, rect.bottom - 1)))


def meter(screen, x, y, w, f, color, height=7):
    box(screen, "#2b3a50", (x, y, w, height), 3)
    box(screen, color, (x, y, round(w * max(0, min(1, f))), height), 3)


def unit(screen, x, y, w, h, face, boss, phase, t):
    """Two original training robots. The overlaid AABB is authoritative."""
    tint = RED if boss else CYAN
    light = "#ffdcaf" if boss else "#dbfffb"
    metal = "#81506c" if boss else "#327a8a"
    shadow = "#361f36" if boss else "#193747"

    def points(*ps):
        return [(round(x + face * dx * w), round(y - dy * h)) for dx, dy in ps]

    def shape(color, *ps):
        poly(screen, points(*ps), color)

    pg.draw.ellipse(screen, "#0b1524", (x - w, y - 5, 2 * w, 10))
    for j in (-1, 1):
        offset = j * (0.47 if boss else 0.43)
        shape(
            metal,
            (offset - 0.24, 0.03),
            (offset - 0.22, 0.40),
            (offset + 0.25, 0.43),
            (offset + 0.31, 0.02),
        )
        shape(
            light,
            (offset - 0.24, 0.035),
            (offset - 0.2, 0.11),
            (offset + 0.27, 0.12),
            (offset + 0.4, 0.02),
        )
    shape(shadow, (-0.84, 0.81), (0.78, 0.75), (0.55, 0.30), (-0.56, 0.23))
    shape(metal, (-0.82, 0.71), (0.10, 0.80), (0.84, 0.68), (0.45, 0.35), (-0.20, 0.29))
    if boss:
        for j in (-1, 1):
            shape(
                metal,
                (j * 0.32, 0.73),
                (j * 0.60, 1),
                (j * 0.96, 0.9),
                (j * 1.02, 0.55),
                (j * 0.81, 0.37),
            )
            shape(tint, (j * 0.46, 0.74), (j * 0.59, 0.97), (j * 1.05, 0.86), (j * 0.93, 0.69))
            shape(shadow, (j * 0.80, 0.54), (j * 1.07, 0.59), (j * 1.15, 0.30), (j * 0.86, 0.21))
            shape(light, (j * 0.81, 0.55), (j * 1.06, 0.59), (j * 1.08, 0.54), (j * 0.85, 0.50))
        shape(light, (-0.42, 0.48), (0, 0.65), (0.44, 0.48), (0, 0.34))
        shape(tint if phase != 1 else GOLD, (-0.28, 0.48), (0, 0.58), (0.28, 0.48), (0, 0.39))
        shape(shadow, (-0.40, 0.98), (0.40, 0.98), (0.34, 0.72), (0, 0.64), (-0.35, 0.71))
        shape(tint, (-0.32, 0.89), (0.42, 0.90), (0.23, 0.82), (-0.12, 0.8))
    else:
        flutter = 0.05 * math.sin(t * 0.18)
        shape(
            CYAN,
            (-0.2, 0.73),
            (-1.65, 0.83 + flutter),
            (-1.37, 0.69 + flutter),
            (-2, 0.54 + flutter),
            (-0.15, 0.60),
        )
        shape(
            shadow,
            (-0.90, 0.84),
            (-0.47, 1.02),
            (0.65, 1.02),
            (1, 0.86),
            (0.81, 0.66),
            (-0.74, 0.66),
        )
        shape(
            light,
            (-0.90, 0.84),
            (-0.47, 1.02),
            (0.65, 1.02),
            (0.95, 0.90),
            (-0.51, 0.90),
            (-0.40, 0.70),
            (-0.76, 0.69),
        )
        shape(CYAN, (-0.08, 0.85), (0.89, 0.85), (0.67, 0.77), (0.08, 0.77))
        shape(tint, (-0.74, 0.68), (0.76, 0.68), (0.42, 0.55), (-0.45, 0.55))
        shape(light, (0.11, 0.52), (0.88, 0.58), (0.95, 0.4), (0.28, 0.32))


class Canvas:
    field = pg.Rect(31, 157, 957, 506)

    def __init__(self, screen, c):
        self.screen = screen
        self.c = c
        self.sx = self.field.width / c.width
        self.sy = self.field.height / c.height
        self.back = self.background()

    def X(self, x):
        return self.field.left + round(x * self.sx)

    def Y(self, y):
        return self.field.bottom - round(y * self.sy)

    def rect(self, x0, y0, x1, y1):
        return pg.Rect(
            self.X(min(x0, x1)),
            self.Y(max(y0, y1)),
            max(1, round(abs(x1 - x0) * self.sx)),
            max(1, round(abs(y1 - y0) * self.sy)),
        )

    def background(self):
        screen = pg.Surface(SIZE)
        screen.fill(BG)
        box(screen, PANEL, (24, 82, 972, 614), 14)
        box(screen, PANEL, (1014, 82, 322, 614), 14)
        box(screen, PANEL, (24, 715, 1312, 80), 14)
        box(screen, FIELD, self.field)
        screen.set_clip(self.field)
        for y in range(self.field.height):
            u = y / self.field.height
            line(
                screen,
                (int(15 + 10 * u), int(29 + 14 * u), int(48 + 18 * u)),
                (31, 157 + y),
                (988, 157 + y),
            )
        # A recessed calibration ring and distance grid behind the combat plane.
        center = (510, 427)
        for radius in (148, 155, 202):
            pg.draw.circle(screen, "#20374c", center, radius, 1)
        for k in range(48):
            a = math.tau * k / 48

            def polar(r, angle=a):
                return (510 + int(math.sin(angle) * r), 427 + int(math.cos(angle) * r))

            line(screen, "#2b4359", polar(155), polar(168 if k % 4 == 0 else 160), 2)
        for j in range(19):
            x = self.X(self.c.width * j / 18)
            line(screen, "#20354b", (x, 157), (x, 663))
        for j in range(10):
            y = self.Y(self.c.height * j / 10)
            line(screen, "#253a50", (31, y), (988, y))
            for i in range(1, 18):
                x = self.X(self.c.width * i / 18)
                if (j + i) % 2 == 0:
                    line(screen, "#355269", (x - 2, y), (x + 2, y))
                    line(screen, "#355269", (x, y - 2), (x, y + 2))
        for k in (0, 1):
            x = 486 + k * 48
            line(screen, "#294256", (x, 427), (510, 384), 5)
            line(screen, "#294256", (x, 427), (510, 470), 5)
        pg.draw.circle(screen, "#36526a", center, 5)
        for x0, x1, y in self.c.ledges:
            if not y or self.c.flat:
                continue
            left, right, top = self.X(x0), self.X(x1), self.Y(y)
            box(screen, "#263c55", (left, top, right - left, 13), 3)
            line(screen, "#819eb9", (left, top), (right, top), 3)
            line(screen, "#465e7b", (left + 14, top + 7), (right - 14, top + 7), 2)
            for x in (left, right - 16):
                line(screen, "#c3d3e6", (x, top), (x + 16, top), 3)
            label(
                screen,
                right - 3,
                top - 17,
                f"{y / 1000:.2f} m",
                14,
                MUTED,
                mono=True,
                align="right",
            )
        screen.set_clip(None)
        line(screen, "#7392a9", (31, 663), (988, 663), 2)
        for i in range(19):
            x = self.X(self.c.width * i / 18)
            line(screen, "#6a829a", (x, 665), (x, 670))
            if i % 3 == 0:
                label(
                    screen,
                    max(44, min(972, x)),
                    680,
                    f"{self.c.width * i / 18000:g}",
                    14,
                    MUTED,
                    mono=True,
                    align="centerx",
                )
        return screen

    def arena(self, s, boxes):
        display = self.screen
        c = self.c
        x, y, bx = s[L.X], s[L.Y], s[L.BX]
        phase, pattern = s[L.PHASE], s[L.PATTERN]
        display.set_clip(self.field)
        if phase in (1, 2):
            color = GOLD if phase == 1 else RED
            if pattern == 1:
                for k in range(c.shot_count):
                    vx = s[L.DIR] * c.shot_speed
                    vy = c.shot_vy + k * c.shot_spread
                    for a in range(0, min(42, c.shot_ttl), 3):
                        line(
                            display,
                            color,
                            (self.X(bx + a * vx), self.Y(c.shot_y + a * vy)),
                            (self.X(bx + (a + 1) * vx), self.Y(c.shot_y + (a + 1) * vy)),
                        )
            else:
                area = (
                    self.rect(
                        s[L.TARGET] - c.pillar_half, 0, s[L.TARGET] + c.pillar_half, c.pillar_h
                    )
                    if pattern == 2
                    else self.rect(bx, 0, bx + s[L.DIR] * c.swipe_reach, c.swipe_h)
                )
                shade(display, area, color, 30 if phase == 1 else 72, phase == 2)
                label(
                    display,
                    area.centerx,
                    area.top - 18,
                    "预警" if phase == 1 else "伤害区",
                    14,
                    color,
                    True,
                    align="centerx",
                )
        skill = s[L.MOVE] == 2
        reach, h = (c.skill_reach, c.skill_h) if skill else (c.atk_reach, c.atk_h)
        cy = y + c.player_h / 2
        end, live = (c.skill_end, c.skill_live) if skill else (c.atk_end, c.atk_live)
        active = bool(s[L.MOVE] and end < s[L.LEFT] <= end + live)
        if c.combat:
            move = s[L.MODE]
            if 1 <= move <= 3 and (boxes or s[L.E_CAST]):
                prefix = ("a", "b", "air")[move - 1]
                back, down, front, up = [
                    getattr(c, prefix + "_" + v) for v in ("back", "down", "front", "up")
                ]
                live = s[L.E_CAST] != 0
                shade(
                    display,
                    self.rect(x - back * s[L.FACE], y - down, x + front * s[L.FACE], y + up),
                    CYAN,
                    78 if live else 17,
                    live,
                )
            if s[L.HEAD]:
                pos = self.X(s[L.HEAD_X]), self.Y(s[L.HEAD_Y])
                pg.draw.circle(display, LILAC, pos, 10, 2)
                pg.draw.circle(display, TEXT, pos, 4)
                label(display, pos[0], pos[1] - 20, "S1", 13, LILAC, True, True, "centerx")
            if s[L.ARROW_T]:
                pos = self.X(s[L.ARROW_X]), self.Y(s[L.ARROW_Y])
                line(display, RED, (pos[0] - 20 * s[L.ARROW_D], pos[1]), pos, 4)
                pg.draw.circle(display, GOLD, pos, 5)
            if c.targets == 2 and s[L.HP2] > 0:
                xx, yy = s[L.X2], s[L.Y2]
                unit(
                    display,
                    self.X(xx),
                    self.Y(yy),
                    round(self.sx * s[L.W2]),
                    round(self.sy * s[L.H2]),
                    -1,
                    True,
                    0,
                    s[L.T],
                )
                if boxes:
                    box(display, RED, self.rect(xx - s[L.W2], yy, xx + s[L.W2], yy + s[L.H2]), 0, 1)
                label(
                    display,
                    self.X(xx),
                    self.Y(yy + s[L.H2]) - 18,
                    f"T2  {s[L.HP2]}",
                    13,
                    RED,
                    True,
                    True,
                    "centerx",
                )
            for k, (xx, timer, direction) in enumerate(
                ((bx, s[L.ENEMY_T], s[L.ENEMY_D]), (s[L.X2], s[L.ENEMY2_T], s[L.SOURCE_ID]))
            ):
                count = timer - (c.enemy_period - c.enemy_wind)
                if c.combat == 3 and k < c.targets and 0 <= count < 16:
                    area = self.rect(
                        xx - direction * c.enemy_back,
                        0,
                        xx + direction * c.enemy_reach,
                        c.enemy_height,
                    )
                    shade(display, area, GOLD, 38, count == 0)
            note = (
                "闪避成功"
                if s[L.E_EVADE]
                else "受击"
                if s[L.E_HURT]
                else "命中"
                if s[L.E_HIT]
                else "判定"
                if s[L.E_CAST]
                else ""
            )
            if note:
                label(display, self.field.centerx, 238, note, 22, GOLD, True, align="centerx")
        elif (boxes or active) and not c.flat:
            shade(
                display,
                self.rect(x, cy - h / 2, x + reach * s[L.FACE], cy + h / 2),
                LILAC if skill else CYAN,
                67 if active else 13,
                active,
            )
        for enemy, xx, yy, w, height, face, color in (
            (True, bx, 0, c.boss_half, c.boss_h, s[L.DIR], RED),
            (False, x, y, c.player_half, c.player_h, s[L.FACE], CYAN),
        ):
            if enemy and (c.flat or c.combat == 1 or s[L.BHP] <= 0):
                continue
            rect = self.rect(xx - w, yy, xx + w, yy + height)
            unit(display, self.X(xx), self.Y(yy), rect.w // 2, rect.h, face, enemy, phase, s[L.T])
            if boxes:
                box(display, color, rect, 0, 1)
                vx, vy = (s[L.BVX], 0) if enemy else (s[L.VX], s[L.VY])
                if vx or vy:
                    line(
                        display,
                        "#ffffff",
                        rect.center,
                        (self.X(xx + vx * 4), self.Y(yy + height / 2 + vy * 4)),
                        2,
                    )
            if not enemy and s[L.SAFE]:
                pg.draw.ellipse(display, CYAN, rect.inflate(24, 28), 2)
            name = ("T1" if c.combat else "BOSS") if enemy else "P1"
            tag_y = rect.top - 19
            # Move the identity marker off a dense projectile fan.
            crowded = any(
                s[j + 4]
                and abs(self.X(s[j]) - rect.centerx) < 34
                and abs(self.Y(s[j + 1]) - tag_y) < 22
                for j in range(L.SHOTS, L.STATE, L.STRIDE)
            )
            if not crowded and (enemy or not s[L.SAFE]):
                box(display, "#101e30", (rect.centerx - 22, tag_y - 9, 44, 18), 4)
                label(display, rect.centerx, tag_y, name, 14, color, True, True, "centerx")
        for j in range(L.SHOTS, L.STATE, L.STRIDE):
            xx, yy, vx, vy, life = s[j : j + L.STRIDE]
            if life == 0:
                continue
            pos = (self.X(xx), self.Y(yy))
            r = max(2, round(c.shot_half * self.sx))
            line(display, "#ae5d60", (self.X(xx - 2 * vx), self.Y(yy - 2 * vy)), pos, r)
            pg.draw.circle(display, RED, pos, r)
            pg.draw.circle(display, "#fff0bd", pos, max(1, r - 3))
            if boxes:
                box(
                    display,
                    GOLD,
                    self.rect(
                        xx - c.shot_half, yy - c.shot_half, xx + c.shot_half, yy + c.shot_half
                    ),
                    0,
                    1,
                )
        display.set_clip(None)

    def paint(self, s, mask, index, count, paused, speed, mode, boxes, device, notice=""):
        screen = self.screen
        screen.blit(self.back, (0, 0))
        c = self.c
        # Navigation strip and health bars.
        poly(screen, [(26, 43), (45, 24), (65, 43), (45, 62)], CYAN)
        poly(screen, [(35, 43), (45, 33), (55, 43), (45, 53)], BG)
        label(screen, 80, 40, "SkulGym", 29, TEXT, True)
        label(screen, 232, 43, "战斗训练场", 18, MUTED)
        label(screen, 445, 45, f"ENV  {index:05d}  /  {count:,}", 20, TEXT, True, True)
        label(screen, 730, 45, f"EP  {s[L.EP] + 1:03d}    TICK  {s[L.T]:04d}", 18, MUTED, mono=True)
        label(screen, 1050, 43, device, 16, MUTED, True, True)
        box(screen, "#253548", (1196, 23, 138, 40), 9)
        status = GOLD if paused else CYAN
        pg.draw.circle(screen, status, (1214, 43), 5)
        label(screen, 1228, 42, "暂停" if paused else mode, 16, status, True)
        label(screen, 1322, 44, f"{speed:g}x", 17, TEXT, True, True, "right")
        for left, name, hp, total, color in [
            (48, "P1   训练者", s[L.HP], c.player_hp, CYAN),
            (556, "BOSS   守卫", s[L.BHP], c.boss_hp, RED),
        ]:
            if (c.flat or c.combat == 1) and left == 556:
                label(
                    screen,
                    left,
                    115,
                    "战斗校准   /   空场" if c.combat else "运动校准   /   平地",
                    19,
                    CYAN,
                    True,
                )
                label(screen, 968, 117, "BOSS OFF", 16, MUTED, True, True, "right")
                continue
            if c.combat and left == 556:
                name = ("", "", "T1   几何靶", "T1   近战", "T1   远程")[c.combat]
            label(screen, left, 109, name, 17, color, True)
            label(screen, left + 415, 110, f"{hp:3d} / {total}", 18, TEXT, True, True, "right")
            meter(screen, left, 130, 415, hp / total, color, 10)
        self.arena(s, boxes)
        if boxes:
            for j, (name, color) in enumerate(
                [("角色与攻击", CYAN), ("敌人", RED), ("预警", GOLD), ("技能", LILAC)]
            ):
                if c.flat:
                    if j > 0:
                        continue
                    name = "角色碰撞箱"
                left = (55, 180, 260, 340)[j]
                box(screen, color, (left, 179, 10, 10), 1, 2)
                label(screen, left + 17, 183, name, 14, MUTED)
        label(
            screen,
            956,
            184,
            f"{c.hz} Hz   /   " + ("BOX ON" if boxes else "BOX OFF"),
            15,
            MUTED,
            mono=True,
            align="right",
        )
        # Telemetry is the state immediately BEFORE the next physics tick.
        phase = ["追踪", "前摇", "生效", "恢复"][s[L.PHASE]]
        pattern = ["等待", "扇形弹幕", "定点冲击", "近身横扫"][s[L.PATTERN]]
        action = "待机" if not s[L.VX] else "移动"
        if s[L.GROUND] == 0:
            action = "上升" if s[L.VY] > 0 else "下落"
        if s[L.DASH]:
            action = f"冲刺   {s[L.DASH]} f"
        if c.combat and s[L.MODE]:
            name = ("", "普攻 A", "普攻 B", "空中普攻", "抛出", "回收")[s[L.MODE]]
            action = f"{name}   {s[L.AGE]} f"
        elif s[L.MOVE]:
            skill = s[L.MOVE] == 2
            end, live = (c.skill_end, c.skill_live) if skill else (c.atk_end, c.atk_live)
            part = "后摇" if s[L.LEFT] <= end else "生效" if s[L.LEFT] <= end + live else "前摇"
            action = ("技能" if skill else "普攻") + " · " + part + f"   {s[L.LEFT]} f"
        label(screen, 1039, 113, "角色状态", 20, TEXT, True)
        label(screen, 1310, 114, "PLAYER", 14, CYAN, True, True, "right")

        def row(y, key, value, tint=TEXT, fixed=False):
            label(screen, 1039, y, key, 15, MUTED)
            label(screen, 1310, y, value, 16, tint, True, fixed, "right")

        row(154, "动作", action, CYAN)
        row(187, "位置  m", f"{s[L.X] / 1000:5.2f}   {s[L.Y] / 1000:5.2f}", TEXT, True)
        row(
            220,
            "速度  m/s",
            f"{s[L.VX] * c.hz / 1000:+5.2f}  {s[L.VY] * c.hz / 1000:+5.2f}",
            TEXT,
            True,
        )
        row(253, "剩余跳跃", str(s[L.JUMPS]) + " / 2", TEXT, True)
        if c.flat:
            row(286, "伤害判定", "关闭", MUTED)
        else:
            row(286, "无敌帧", f"{s[L.SAFE]:02d} f", GOLD if s[L.SAFE] else MUTED, True)
        for k, (name, cd, total, color) in enumerate(
            [("冲刺", s[L.DCD], c.dash_cd, CYAN), ("技能", s[L.SCD], c.skill_cd, LILAC)]
        ):
            y = 324 + 38 * k
            if c.flat and k == 1:
                row(y, "战斗技能", "关闭", MUTED)
                continue
            if k == 0 and not cd and not mask[6]:
                row(y, name, "等待松键" if s[L.BUTTON] == 2 else "锁定", MUTED)
                continue
            row(y, name, f"{cd:03d} f" if cd else "就绪", color)
            meter(screen, 1095, y - 3, 136, 1 - cd / max(1, total), color)
        line(screen, BORDER, (1039, 391), (1310, 391))
        label(screen, 1039, 418, "敌人状态", 20, TEXT, True)
        label(screen, 1310, 419, "BOSS", 14, RED, True, True, "right")
        row(458, "模式", pattern, RED)
        row(491, "阶段", f"{phase}   {s[L.TIMER]} f", GOLD if s[L.PHASE] == 1 else TEXT)
        row(524, "水平速度", f"{s[L.BVX] * c.hz / 1000:+5.2f} m/s", TEXT, True)
        row(
            557,
            "在场弹体",
            f"{sum(v > 0 for v in s[L.SHOTS + 4 :: L.STRIDE])} / {L.SLOTS}",
            TEXT,
            True,
        )
        line(screen, BORDER, (1039, 584), (1310, 584))
        label(screen, 1039, 610, "合法动作", 16, TEXT, True)
        if c.flat:
            box(screen, PANEL, (1030, 406, 292, 174))
            label(screen, 1039, 418, "运动校准", 20, TEXT, True)
            row(458, "内核", "真机拟合" if c.motion_v2 else "V1", CYAN)
            row(491, "地形", "平地")
            row(524, "朝向", "向右" if s[L.FACE] > 0 else "向左")
            row(557, "连冲窗口", f"{s[L.COMBO]} f", TEXT, True)
        if c.combat:
            box(screen, PANEL, (1030, 406, 292, 174))
            label(screen, 1039, 418, "战斗时序", 20, TEXT, True)
            label(screen, 1310, 419, f"V3  /  {s[L.SERIAL]:03}", 15, LILAC, True, True, "right")
            row(458, "连段缓冲", "已接收" if s[L.QUEUE] else "空", CYAN if s[L.QUEUE] else MUTED)
            row(491, "抛出冷却", f"{s[L.SCD]} f", LILAC)
            row(
                524,
                "回收条件",
                "就绪" if mask[15] else f"{s[L.CD2]} f" if s[L.CD2] else "未满足",
                LILAC,
            )
            row(557, "目标命中位", format(s[L.E_HIT], "02b"), GOLD, True)
        label(screen, 1310, 610, f"{sum(mask):2d} / {len(mask)}", 16, CYAN, True, True, "right")
        labels = (
            ("移动", "跳跃", "冲刺", "普攻", "抛出", "回收")
            if c.combat
            else ("移动", "跳跃", "冲刺", "普攻", "技能")
        )
        spacing = 46 if c.combat else 56
        for j, key in enumerate(labels):
            for k in range(3):
                box(
                    screen,
                    CYAN if mask[3 * j + k] else "#35455a",
                    (1040 + spacing * j + 15 * k, 634, 12, 9),
                    2,
                )
            label(screen, 1061 + spacing * j, 664, key, 14, MUTED, align="centerx")
        for left, key, desc in [
            (48, "Space", "播放 / 暂停"),
            (256, ".", "单帧"),
            (370, "- +", "倍速"),
            (510, "[ ]", "切换环境"),
            (689, "B", "碰撞箱"),
            (835, "R", "回放"),
            (958, "S", "保存"),
            (1083, "Tab", "手动 / 自动"),
        ]:
            width = max(31, len(key) * 10 + 16)
            box(screen, "#293950", (left, 728, width, 29), 5)
            label(screen, left + width // 2, 743, key, 15, TEXT, True, True, "centerx")
            label(screen, left + width + 11, 742, desc, 15, TEXT)
        tip = (
            (
                "A / D   移动       W   跳跃       Shift   冲刺       J   普攻       K   抛出       L   回收"
                if c.combat
                else "A / D   移动       W   跳跃       Shift   冲刺       J   普攻       K   技能"
            )
            if mode == "手动"
            else "回放结束后按 R 重播。按 Tab 返回训练场。"
            if mode == "回放"
            else "脚本控制全部环境，按 Tab 接管当前角色。"
        )
        label(screen, 48, 775, notice or tip, 14, GOLD if notice else MUTED)
        label(screen, 1310, 775, "SKULGYM    /    ARENA  01", 14, MUTED, True, True, "right")
