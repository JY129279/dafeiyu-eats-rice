# -*- coding: utf-8 -*-
"""《大肥鱼爱吃米饭》PyQt5 界面 —— 深夜食堂 · 偷饭大作战。

画面全部由 QPainter 矢量绘制（只有两张角色立绘是位图）：
  · 背景：暖色深夜食堂 —— 木格窗、月亮、纸灯笼、置物架、木纹墙、暖光、浮尘
  · 平台：蜂蜜色木架（奶油色高光 + 木纹 + 端头铆钉 + 投影）
  · 梯子：粗木梯（立柱 + 横档）
  · 按钮：嵌在台面上的青色圆形踏板（踩下后发光 / 亮起）
  · 门：金色门框 + 青色光栅（开启后变成亮光门）
  · 终点：一碗冒热气的白米饭（大肥鱼偷吃的目标）
  · HUD：关卡名、步数记录条、状态胶囊、底部提示、通关/被抓卡片
规则全在 platform_engine.py，界面不保存任何进度。
"""
from __future__ import annotations

import copy
import math
import os
import random
import sys

from PyQt5.QtCore import Qt, QTimer, QPointF, QRectF
from PyQt5.QtGui import (QFont, QColor, QPainter, QPen, QPixmap, QBrush,
                         QLinearGradient, QPolygonF, QRadialGradient,
                         QTransform, QPainterPath, QFontMetrics)
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QSizePolicy,
)

from platform_engine import Game
from levels import LEVELS

ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "__assets")
VIEW_W = 900
VIEW_H = 560
DIR_ARROW = {"left": "←", "right": "→", "up": "↑", "down": "↓"}

# 调色板：深夜食堂
C_CREAM = (255, 241, 211)
C_GOLD = (233, 186, 106)
C_GOLD_HI = (255, 231, 168)


def cell_size(game, w=None, h=None):
    """按可用视野算格子大小：整张地图都能看见，格子随窗口放大而放大。"""
    w = VIEW_W if not w else w
    h = VIEW_H if not h else h
    cell = min(w // max(1, game.width), h // max(1, game.height))
    return max(22, cell)


def font_px(cell, base=15):
    """字号随格子大小等比缩放（保留给外部调用）。"""
    return max(11, int(base * cell / 72.0))


def load_pixmaps():
    pix = {}
    for key, fname in (("player", "player_fish_maid"), ("monster", "monster_claude")):
        path = os.path.join(ASSET_DIR, fname + ".png")
        if os.path.exists(path):
            pm = QPixmap(path)
            if not pm.isNull():
                pix[key] = pm
    return pix


def _qfont(px, bold=False, family="Microsoft YaHei"):
    f = QFont(family)
    f.setPixelSize(max(8, int(px)))
    f.setBold(bold)
    return f


class BoardWidget(QWidget):
    """横版画面绘制。"""

    def __init__(self, game: Game, parent=None):
        super().__init__(parent)
        self.game = game
        self.pix = load_pixmaps()
        self.cell = cell_size(game)
        self.t = 0
        # —— 特效/动画状态 ——
        self._last_used = 0
        self._move_t = -100
        self._spawn_t = -100
        self._had_monster = False
        self._win_t = None
        # HUD 文字（由 MainWindow.refresh 写入）
        self.hud_title = ""
        self.hud_status = ""
        self.hud_hint = ""
        self.hud_solution = ""
        self.level_index = 0
        self._dust = [(random.Random(i).randint(0, 900),
                       random.Random(i * 7 + 1).randint(0, 560),
                       random.Random(i * 13 + 2).randint(1, 3),
                       random.Random(i * 17 + 3).randint(20, 70)) for i in range(50)]
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(60)
        self.setMinimumSize(240, 160)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)

    def resizeEvent(self, event):  # noqa: N802
        self.cell = cell_size(self.game, event.size().width(), event.size().height())
        super().resizeEvent(event)

    def _tick(self):
        if not self.isVisible():
            return
        self.t += 1
        g = self.game
        if g.used != self._last_used:
            self._last_used = g.used
            self._move_t = self.t
        if g.monster is not None and not self._had_monster:
            self._spawn_t = self.t
        self._had_monster = g.monster is not None
        if g.result == "win" and self._win_t is None:
            self._win_t = self.t
        self.update()

    def closeEvent(self, event):  # noqa: N802
        self.timer.stop()
        super().closeEvent(event)

    def set_game(self, game: Game):
        self.game = game
        self.cell = cell_size(game, self.width(), self.height())
        self._last_used = 0
        self._move_t = -100
        self._spawn_t = -100
        self._had_monster = False
        self._win_t = None
        self.update()

    def _scaled(self, pm, cell, ratio=1.9):
        """角色按格子放大，脚底踩在平台表面。"""
        return pm.scaledToHeight(int(cell * ratio), Qt.SmoothTransformation)

    # ============================================================ 背景
    def _draw_lantern(self, p, cx, top, r):
        """纸灯笼：吊绳 + 暖光晕 + 椭圆形灯身 + 竹骨 + 上下盖。"""
        p.setPen(QPen(QColor(28, 18, 11), max(1, int(r * .10))))
        p.drawLine(QPointF(cx, 0), QPointF(cx, top))
        cy = top + r * 1.05
        gl = QRadialGradient(QPointF(cx, cy), r * 5.2)
        gl.setColorAt(0.0, QColor(255, 183, 96, 92))
        gl.setColorAt(0.45, QColor(255, 160, 70, 32))
        gl.setColorAt(1.0, QColor(255, 150, 70, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(gl))
        p.drawEllipse(QPointF(cx, cy), r * 5.2, r * 5.2)

        body = QRectF(cx - r * .78, top, r * 1.56, r * 2.0)
        bg = QLinearGradient(0, top, 0, top + r * 2)
        bg.setColorAt(0.0, QColor(255, 236, 176))
        bg.setColorAt(0.45, QColor(255, 196, 104))
        bg.setColorAt(1.0, QColor(198, 112, 44))
        p.setBrush(QBrush(bg))
        p.setPen(QPen(QColor(84, 46, 20), max(1, int(r * .10))))
        p.drawEllipse(body)
        # 竹骨
        p.setBrush(Qt.NoBrush)
        rb = max(1, int(r * .07))
        for fy, hw in ((.28, .56), (.5, .67), (.72, .56)):
            yy = top + r * 2 * fy
            p.setPen(QPen(QColor(140, 78, 30, 110), rb))
            p.drawLine(QPointF(cx - r * hw, yy), QPointF(cx + r * hw, yy))
        # 上下盖 + 流苏
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(52, 30, 14))
        p.drawRoundedRect(QRectF(cx - r * .32, top - r * .12, r * .64, r * .18), r * .06, r * .06)
        p.drawRoundedRect(QRectF(cx - r * .26, top + r * 1.95, r * .52, r * .16), r * .05, r * .05)
        p.setPen(QPen(QColor(200, 140, 68, 190), max(1, int(r * .05))))
        p.drawLine(QPointF(cx, top + r * 2.1), QPointF(cx, top + r * 2.6))

    def _draw_menu(self, p, w, h):
        """挂在墙上的小黑板：今日特供 · 白米饭（给目标一点故事感）。"""
        x0, x1 = w * .045, w * .185
        y0, y1 = h * .355, h * .545
        # 挂绳
        p.setPen(QPen(QColor(44, 28, 16), max(1, int(w * .002))))
        p.drawLine(QPointF(w * .085, h * .275), QPointF(x0 + w * .012, y0))
        p.drawLine(QPointF(w * .145, h * .275), QPointF(x1 - w * .012, y0))
        # 木框黑板
        p.setPen(QPen(QColor(96, 58, 30), max(3, int(w * .004))))
        p.setBrush(QColor(35, 24, 16, 235))
        p.drawRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), 6, 6)
        p.setPen(QPen(QColor(199, 143, 84, 90), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(x0 + 5, y0 + 5, x1 - x0 - 10, y1 - y0 - 10), 4, 4)
        cx = (x0 + x1) / 2
        f1 = max(11, int(h * .022))
        f2 = max(14, int(h * .033))
        f3 = max(10, int(h * .016))
        p.setFont(_qfont(f1, True))
        p.setPen(QColor(224, 178, 105, 205))
        p.drawText(QRectF(x0, y0 + (y1 - y0) * .08, x1 - x0, f1 + 6), Qt.AlignCenter, "今 日 特 供")
        p.setFont(_qfont(f2, True))
        p.setPen(QColor(255, 236, 200, 230))
        p.drawText(QRectF(x0, y0 + (y1 - y0) * .34, x1 - x0, f2 + 8), Qt.AlignCenter, "白 米 饭")
        p.setFont(_qfont(f3))
        p.setPen(QColor(215, 190, 150, 170))
        p.drawText(QRectF(x0, y0 + (y1 - y0) * .70, x1 - x0, f3 + 8), Qt.AlignCenter, "偷吃不花钱")

    def _draw_scene(self, p, w, h):
        """整幅暖色深夜食堂背景（纯矢量，随窗口尺寸等比缩放）。"""
        # 1) 底色
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor(30, 18, 12))
        bg.setColorAt(0.45, QColor(41, 25, 16))
        bg.setColorAt(1.0, QColor(19, 12, 8))
        p.fillRect(0, 0, w, h, QBrush(bg))

        # 2) 暖光池
        glow = QRadialGradient(QPointF(w * .5, h * .46), w * .60)
        glow.setColorAt(0.0, QColor(255, 172, 84, 46))
        glow.setColorAt(0.55, QColor(255, 150, 70, 16))
        glow.setColorAt(1.0, QColor(255, 150, 70, 0))
        p.fillRect(0, 0, w, h, QBrush(glow))

        # 3) 木板墙：横向板缝 + 错开的竖缝
        n_plank = 9
        for i in range(1, n_plank):
            yy = int(h * i / n_plank)
            p.setPen(QPen(QColor(0, 0, 0, 36), 1))
            p.drawLine(0, yy, w, yy)
            p.setPen(QPen(QColor(130, 86, 52, 20), 1))
            p.drawLine(0, yy + 1, w, yy + 1)
        rnd = random.Random(5)
        for i in range(n_plank):
            yy0 = int(h * i / n_plank)
            yy1 = int(h * (i + 1) / n_plank)
            for _ in range(3):
                xx = int(rnd.uniform(.02, .98) * w)
                p.setPen(QPen(QColor(0, 0, 0, 26), 1))
                p.drawLine(xx, yy0, xx, yy1)

        # 4) 木格窗 + 夜空
        x0, x1 = w * .60, w * .905
        y0, y1 = h * .055, h * .415
        ww, wh = x1 - x0, y1 - y0
        rr = ww / 2
        win = QPainterPath()
        win.addRoundedRect(QRectF(x0, y0, ww, wh), rr, rr)
        win.addRect(QRectF(x0, y0 + rr, ww, wh - rr))
        win.setFillRule(Qt.WindingFill)
        sky = QLinearGradient(0, y0, 0, y1)
        sky.setColorAt(0, QColor(12, 24, 44))
        sky.setColorAt(0.55, QColor(24, 44, 72))
        sky.setColorAt(1, QColor(46, 62, 84))
        p.save()
        p.setClipPath(win)
        p.fillRect(QRectF(x0, y0, ww, wh), QBrush(sky))
        rnd = random.Random(20261216)
        p.setPen(Qt.NoPen)
        for i in range(42):
            sx = x0 + rnd.random() * ww
            sy = y0 + rnd.random() * wh * .8
            tw = .4 + .6 * abs(math.sin(self.t * .05 + i * 1.3))
            p.setBrush(QColor(255, 236, 190, int(60 + 150 * tw)))
            sr = max(.8, ww * .004 * rnd.uniform(.5, 1.6))
            p.drawEllipse(QPointF(sx, sy), sr, sr)
        # 月亮
        mx, my, mr = x0 + ww * .67, y0 + wh * .36, ww * .115
        mg = QRadialGradient(QPointF(mx, my), mr * 3.2)
        mg.setColorAt(0, QColor(255, 235, 180, 110))
        mg.setColorAt(1, QColor(255, 235, 180, 0))
        p.setBrush(QBrush(mg))
        p.drawEllipse(QPointF(mx, my), mr * 3.2, mr * 3.2)
        p.setBrush(QColor(250, 236, 194))
        p.drawEllipse(QPointF(mx, my), mr, mr)
        p.setBrush(QColor(224, 205, 158, 120))
        p.drawEllipse(QPointF(mx - mr * .28, my - mr * .22), mr * .22, mr * .22)
        p.drawEllipse(QPointF(mx + mr * .26, my + mr * .28), mr * .16, mr * .16)
        # 远处屋顶剪影
        p.setBrush(QColor(12, 20, 32))
        for (fx, fw, fh) in ((.02, .18, .13), (.20, .12, .20), (.32, .20, .10),
                             (.54, .10, .22), (.66, .18, .14), (.86, .16, .19)):
            p.drawRect(QRectF(x0 + ww * fx, y1 - wh * fh, ww * fw, wh * fh))
        # 窗棂
        fw = max(4, int(ww * .032))
        p.setPen(QPen(QColor(64, 38, 21), fw))
        p.drawLine(QPointF(x0 + ww * .5, y0), QPointF(x0 + ww * .5, y1))
        p.drawLine(QPointF(x0, y0 + wh * .50), QPointF(x1, y0 + wh * .50))
        p.restore()
        # 窗框
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(86, 52, 28), max(5, int(ww * .045))))
        p.drawPath(win)
        p.setPen(QPen(QColor(178, 122, 68), max(1, int(ww * .008))))
        p.drawPath(win)
        # 窗台
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(66, 40, 23))
        p.drawRoundedRect(QRectF(x0 - ww * .05, y1 - 2, ww * 1.1, max(5, h * .012)), 2, 2)
        p.setBrush(QColor(150, 98, 54, 160))
        p.drawRect(QRectF(x0 - ww * .05, y1 - 2, ww * 1.1, max(1, h * .002)))

        # 5) 左侧置物架：碗碟与酒瓶的剪影
        sy = h * .275
        sx0, sx1 = w * .035, w * .215
        sw = sx1 - sx0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(58, 35, 20, 235))
        p.drawRoundedRect(QRectF(sx0, sy, sw, max(5, h * .011)), 2, 2)
        p.setBrush(QColor(173, 112, 62, 130))
        p.drawRect(QRectF(sx0, sy, sw, max(1, h * .002)))
        iw = sw * .19
        p.setPen(QPen(QColor(232, 168, 100, 70), 1))
        for fx in (.17, .43, .80):
            bxr = sx0 + sw * fx
            p.setBrush(QColor(30, 19, 12, 205))
            p.drawChord(QRectF(bxr - iw / 2, sy - iw * .9, iw, iw * .9), 180 * 16, 180 * 16)
        # 酒瓶
        bx = sx0 + sw * .62
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(30, 19, 12, 205))
        p.drawRoundedRect(QRectF(bx - iw * .15, sy - iw * .95, iw * .30, iw * .95), 3, 3)
        p.drawRoundedRect(QRectF(bx - iw * .06, sy - iw * 1.22, iw * .12, iw * .32), 2, 2)

        # 5b) 墙上的小黑板：今日特供
        self._draw_menu(p, w, h)

        # 6) 纸灯笼（吊在画面顶端）
        for lx, ly, lr in ((w * .075, h * .12, w * .021), (w * .335, h * .085, w * .015),
                           (w * .952, h * .10, w * .019)):
            self._draw_lantern(p, lx, ly, lr)

        # 7) 暗角
        top = QLinearGradient(0, 0, 0, h * .20)
        top.setColorAt(0, QColor(0, 0, 0, 130))
        top.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(0, 0, w, int(h * .20), QBrush(top))
        bot = QLinearGradient(0, h * .78, 0, h)
        bot.setColorAt(0, QColor(0, 0, 0, 0))
        bot.setColorAt(1, QColor(0, 0, 0, 140))
        p.fillRect(0, int(h * .78), w, int(h * .22), QBrush(bot))
        left = QLinearGradient(0, 0, w * .07, 0)
        left.setColorAt(0, QColor(0, 0, 0, 70))
        left.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(0, 0, int(w * .07), h, QBrush(left))
        right = QLinearGradient(w, 0, w * .93, 0)
        right.setColorAt(0, QColor(0, 0, 0, 70))
        right.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(int(w * .93), 0, int(w * .07), h, QBrush(right))

        # 8) 浮尘（暖色光点）
        for (dx, dy, r, a) in self._dust:
            x = dx / 900.0 * w
            y = ((dy + self.t * .4) % 560) / 560.0 * h
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 214, 150, min(70, a)))
            p.drawEllipse(QPointF(x, y), r * .7, r * .7)

    # ============================================================ 主绘制
    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        g = self.game
        if self.size().width() > 10 and self.size().height() > 10:
            self.cell = cell_size(g, self.size().width(), self.size().height())
        cell = self.cell
        w, h = self.width(), self.height()

        self._draw_scene(p, w, h)

        ox = (w - g.width * cell) // 2
        oy = (h - g.height * cell) // 2
        p.save()
        p.translate(ox, oy)

        self._draw_terrain(p, g, cell)

        # 怪物（Claude 娘）
        m = g.monster
        if m is not None and m.alive:
            self._draw_actor(p, m.r, m.c, "monster", cell, QColor(255, 110, 100))
        # 玩家（大肥鱼）
        pl = g.player
        if pl is not None and pl.alive:
            self._draw_actor(p, pl.r, pl.c, "player", cell, QColor(255, 216, 120),
                             flip=(pl.facing == "left"))
        self._draw_fx(p, cell)
        p.restore()

        self._draw_hud(p, w, h, cell)
        self._draw_result(p, w, h, cell)
        p.end()

    # ============================================================ 地形
    def _draw_platform(self, p, x, top, width, cell, bh):
        # 投影
        sh = QLinearGradient(0, top + bh, 0, top + bh + cell * .34)
        sh.setColorAt(0, QColor(0, 0, 0, 120))
        sh.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(sh))
        p.drawRoundedRect(QRectF(x + cell * .04, top + bh * .85,
                                 width - cell * .08, cell * .34), bh * .6, bh * .6)
        # 主体
        grad = QLinearGradient(0, top, 0, top + bh)
        grad.setColorAt(0.0, QColor(255, 229, 164))
        grad.setColorAt(0.25, QColor(238, 184, 105))
        grad.setColorAt(0.62, QColor(170, 108, 54))
        grad.setColorAt(1.0, QColor(91, 55, 26))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor(42, 24, 10), max(1, int(cell * .02))))
        p.drawRoundedRect(QRectF(x + .5, top, width - 1, bh), bh * .42, bh * .42)
        # 顶部奶油高光
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 246, 219, 205))
        p.drawRoundedRect(QRectF(x + bh * .45, top + max(1, int(bh * .10)),
                                 max(2.0, width - bh * .9), max(1, int(bh * .15))), 2, 2)
        # 底边暗线
        p.setBrush(QColor(38, 20, 8, 200))
        p.drawRect(QRectF(x + bh * .35, top + bh - max(1, int(bh * .09)),
                          max(1.0, width - bh * .7), max(1, int(bh * .09))))
        # 木纹
        rnd = random.Random(int(x * 13 + top))
        p.setPen(QPen(QColor(70, 38, 14, 56), 1))
        for _ in range(max(1, int(width / (cell * .9)))):
            lx = rnd.uniform(x + bh * 1.2, max(x + bh * 1.3, x + width - bh * 1.2))
            ln = rnd.uniform(cell * .22, cell * .7)
            yy = top + bh * .46 + rnd.uniform(-bh * .14, bh * .14)
            p.drawLine(QPointF(lx, yy), QPointF(min(x + width - bh * .5, lx + ln), yy))
        # 端头铆钉
        p.setPen(Qt.NoPen)
        for ex in (x + bh * .62, x + width - bh * .62):
            p.setBrush(QColor(255, 240, 196, 230))
            p.drawEllipse(QPointF(ex, top + bh * .43), max(1.4, bh * .15), max(1.4, bh * .15))

    def _draw_terrain(self, p, g, cell):
        walls = {(r, c) for (r, c), t in g.tiles.items() if t.kind == "wall"}
        # 实心内墙（很少出现）
        for (r, c) in walls:
            if (r - 1, c) in walls:
                p.fillRect(int(c * cell), int(r * cell), int(cell) + 1, int(cell) + 1,
                           QColor(32, 20, 13))

        # ---- 平台：按「顶面连续段」合并成整块木架 ----
        bh = max(7, int(cell * 0.34))
        for r in range(g.height):
            runs = []
            for c in range(g.width):
                if (r, c) in walls and (r - 1, c) not in walls:
                    if runs and runs[-1][1] == c - 1:
                        runs[-1][1] = c
                    else:
                        runs.append([c, c])
            for c0, c1 in runs:
                self._draw_platform(p, c0 * cell, r * cell, (c1 - c0 + 1) * cell, cell, bh)

        # ---- 其他地形部件 ----
        for (r, c), tile in g.tiles.items():
            k = tile.kind
            x, y = c * cell, r * cell
            if k == "ladder":
                inset = cell * .20
                rw = max(4, int(cell * .10))
                # 背光
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 24))
                p.drawRect(QRectF(x + inset, y, cell - 2 * inset, cell + 1))
                # 两侧立柱
                for lx in (x + inset, x + cell - inset - rw):
                    gg = QLinearGradient(lx, 0, lx + rw, 0)
                    gg.setColorAt(0, QColor(228, 176, 104))
                    gg.setColorAt(.45, QColor(174, 117, 60))
                    gg.setColorAt(1, QColor(84, 49, 22))
                    p.setBrush(QBrush(gg))
                    p.setPen(Qt.NoPen)
                    p.drawRect(QRectF(lx, y, rw, cell + 1))
                # 横档
                rh = max(3, int(cell * .075))
                for i in range(2):
                    yy = y + cell * (.25 + .5 * i) - rh / 2
                    p.setBrush(QColor(192, 134, 72))
                    p.drawRoundedRect(QRectF(x + inset - rw * .3, yy,
                                             cell - 2 * inset + rw * .6, rh), rh * .4, rh * .4)
                    p.setBrush(QColor(247, 208, 143))
                    p.drawRoundedRect(QRectF(x + inset - rw * .3, yy,
                                             cell - 2 * inset + rw * .6, max(1, rh * .3)),
                                      rh * .2, rh * .2)
            elif k == "goal":
                self._draw_goal(p, x, y, cell, g.result == "win")
            elif k == "button":
                on = g.switches.get(tile.key, False)
                self._draw_button(p, x, y, cell, on)
            elif k == "door":
                on = tile.is_open(g)
                self._draw_door(p, x, y, cell, on)
            elif k == "lever":
                on = g.switches.get(tile.key, False)
                cx, cy = x + cell * .5, y + cell * .8
                p.setPen(QPen(QColor(180, 140, 70), max(2, cell * .06)))
                off = (cell * .18 if on else -cell * .18)
                p.drawLine(QPointF(cx, cy), QPointF(cx + off, cy - cell * .38))
                p.setBrush(QColor(240, 200, 90) if on else QColor(150, 118, 76))
                p.setPen(Qt.NoPen)
                p.drawEllipse(QPointF(cx + off, cy - cell * .38), cell * .11, cell * .11)
            elif k == "spike":
                p.setBrush(QColor(186, 190, 205))
                p.setPen(Qt.NoPen)
                for j in range(3):
                    sx = x + cell * (0.14 + j * 0.28)
                    p.drawPolygon(QPolygonF([
                        QPointF(sx, y + cell), QPointF(sx + cell * .14, y + cell * .6),
                        QPointF(sx + cell * .28, y + cell)]))

    # ------------------------------------------------------------ 终点：白米饭
    def _draw_goal(self, p, x, y, cell, lit):
        cx = x + cell * .5
        floor = y + cell
        # 光晕
        rg = QRadialGradient(QPointF(cx, floor - cell * .42), cell * 1.15)
        if lit:
            rg.setColorAt(0, QColor(255, 246, 196, 230))
            rg.setColorAt(.45, QColor(255, 215, 120, 120))
            rg.setColorAt(1, QColor(255, 200, 90, 0))
        else:
            rg.setColorAt(0, QColor(255, 225, 150, 100))
            rg.setColorAt(.55, QColor(255, 190, 100, 40))
            rg.setColorAt(1, QColor(255, 170, 80, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(rg))
        p.drawEllipse(QPointF(cx, floor - cell * .42), cell * 1.1, cell * .95)

        # 盘子
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(30, 19, 11, 150))
        p.drawEllipse(QPointF(cx, floor + cell * .03), cell * .47, cell * .09)
        p.setBrush(QColor(230, 214, 190))
        p.drawEllipse(QPointF(cx, floor - cell * .03), cell * .46, cell * .075)
        p.setBrush(QColor(250, 240, 222))
        p.drawEllipse(QPointF(cx, floor - cell * .045), cell * .39, cell * .06)

        bw = cell * .84
        bh = cell * .42
        rim = floor - cell * .30

        # 碗身（上宽下窄）
        body = QPainterPath()
        body.moveTo(cx - bw * .5, rim)
        body.quadTo(cx - bw * .46, rim + bh * .72, cx, rim + bh)
        body.quadTo(cx + bw * .46, rim + bh * .72, cx + bw * .5, rim)
        body.closeSubpath()
        gb = QLinearGradient(cx - bw * .5, rim, cx + bw * .5, rim + bh)
        gb.setColorAt(0, QColor(246, 249, 255))
        gb.setColorAt(.45, QColor(255, 255, 255))
        gb.setColorAt(1, QColor(178, 194, 222))
        p.setPen(QPen(QColor(108, 130, 168), max(1, cell * .022)))
        p.setBrush(QBrush(gb))
        p.drawPath(body)
        # 碗上的青花纹
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(70, 110, 196, 160), max(1, cell * .020)))
        p.drawArc(QRectF(cx - bw * .40, rim + bh * .22, bw * .80, bh * .62), 200 * 16, 140 * 16)
        p.setPen(QPen(QColor(70, 110, 196, 110), max(1, cell * .014)))
        p.drawArc(QRectF(cx - bw * .44, rim + bh * .34, bw * .88, bh * .58), 200 * 16, 140 * 16)

        # 米饭（上半椭圆）
        rw = bw * .84
        rice_rect = QRectF(cx - rw * .5, rim - bh * .68, rw, bh * 1.36)
        gr = QLinearGradient(0, rim - bh * .68, 0, rim)
        gr.setColorAt(0, QColor(255, 255, 249))
        gr.setColorAt(1, QColor(240, 232, 212))
        p.setPen(QPen(QColor(205, 202, 185, 130), max(1, cell * .018)))
        p.setBrush(QBrush(gr))
        p.drawChord(rice_rect, 0, 180 * 16)
        # 米粒纹理
        rnd = random.Random(5)
        p.setPen(Qt.NoPen)
        for _ in range(10):
            gx = cx + rnd.uniform(-rw * .30, rw * .30)
            gy = rim - rnd.uniform(bh * .08, bh * .50)
            p.setBrush(QColor(225, 216, 192, 160))
            p.drawEllipse(QPointF(gx, gy), max(1, cell * .032), max(1, cell * .016))

        # 碗口椭圆（盖住米饭下沿）
        p.setBrush(QColor(251, 252, 255))
        p.setPen(QPen(QColor(150, 163, 188), max(1, cell * .018)))
        p.drawEllipse(QRectF(cx - bw * .5, rim - bh * .055, bw, bh * .26))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(190, 200, 220, 110))
        p.drawEllipse(QRectF(cx - bw * .44, rim - bh * .02, bw * .88, bh * .17))

        # 热气
        if not lit:
            p.setBrush(Qt.NoBrush)
            for j, sx in enumerate((-.13, .06, .23)):
                col = QColor(255, 246, 224, 110 if j == 1 else 80)
                p.setPen(QPen(col, max(1.6, cell * .034), Qt.SolidLine, Qt.RoundCap))
                pts = []
                for i in range(8):
                    yy = rim - bh * .72 - i * cell * .045
                    xx = cx + cell * sx + math.sin(i * .8 + self.t * .10 + j * 1.7) * cell * .045
                    pts.append(QPointF(xx, yy))
                for a, b in zip(pts, pts[1:]):
                    p.drawLine(a, b)

        # 被吃到了：金色闪光
        if lit:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 232, 150))
            for i in range(6):
                ang = i * math.pi / 3 + self.t * .13
                rr = cell * (.42 + .1 * math.sin(self.t * .2 + i))
                px = cx + math.cos(ang) * rr
                py = floor - cell * .38 + math.sin(ang) * rr * .72
                p.drawEllipse(QPointF(px, py), max(1.5, cell * .045), max(1.5, cell * .045))

        # 标签「白米饭」
        fs = max(10, int(cell * .235))
        p.setFont(_qfont(fs, True))
        label = "白米饭" if not lit else "偷饭成功"
        fm = QFontMetrics(p.font())
        tw = fm.horizontalAdvance(label)
        chip_w, chip_h = tw + 16, fs + 10
        chip_y = rim - bh * .68 - chip_h - 2
        p.setPen(QPen(QColor(233, 186, 106, 160), 1))
        p.setBrush(QColor(22, 14, 10, 205))
        p.drawRoundedRect(QRectF(cx - chip_w / 2, chip_y, chip_w, chip_h), chip_h / 2, chip_h / 2)
        p.setPen(QColor(255, 231, 168))
        p.drawText(QRectF(cx - chip_w / 2, chip_y, chip_w, chip_h), Qt.AlignCenter, label)

    # ------------------------------------------------------------ 按钮
    def _draw_button(self, p, x, y, cell, on):
        """青色圆形踏板：外圈底座 + 凸起的按钮盘，发光脉动。"""
        cx = x + cell * .5
        by = y + cell - cell * .035
        ww = cell * .70
        hh = cell * .24
        pulse = .5 + .5 * math.sin(self.t * .18)

        a0 = 185 if on else int(48 + 34 * pulse)
        rg = QRadialGradient(QPointF(cx, by - cell * .06), cell * .78)
        rg.setColorAt(0, QColor(255, 224, 120, a0))
        rg.setColorAt(1, QColor(255, 224, 120, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(rg))
        p.drawEllipse(QPointF(cx, by - cell * .06), cell * .78, cell * .46)

        # 底座
        p.setBrush(QColor(14, 36, 48, 240))
        p.setPen(QPen(QColor(96, 200, 220, 190), max(1, cell * .028)))
        p.drawEllipse(QRectF(cx - ww * .5, by - hh * .5, ww, hh))

        # 按钮盘
        if on:
            gg = QRadialGradient(QPointF(cx, by - hh * .55), ww * .42)
            gg.setColorAt(0, QColor(255, 252, 225))
            gg.setColorAt(.6, QColor(255, 220, 110))
            gg.setColorAt(1, QColor(190, 130, 40))
            dy = hh * .24
        else:
            gg = QLinearGradient(0, by - hh * .66, 0, by + hh * .18)
            gg.setColorAt(0, QColor(255, 232, 150))
            gg.setColorAt(1, QColor(160, 110, 40))
            dy = 0
        p.setBrush(QBrush(gg))
        p.setPen(QPen(QColor(255, 240, 180, 210), max(1, cell * .026)))
        p.drawEllipse(QRectF(cx - ww * .39, by - hh * .46 - dy, ww * .78, hh * .70))
        # 顶面高光
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 120 if not on else 200))
        p.drawEllipse(QRectF(cx - ww * .27, by - hh * .42 - dy, ww * .42, hh * .20))

        # 标签 + 小箭头
        fs = max(10, int(cell * .235))
        p.setFont(_qfont(fs, True))
        label = "踩下了" if on else "黄踏板"
        fm = QFontMetrics(p.font())
        tw = fm.horizontalAdvance(label)
        chip_w, chip_h = tw + 16, fs + 10
        chip_y = y + cell * .10
        p.setPen(QPen(QColor(240, 200, 110, 140), 1))
        p.setBrush(QColor(28, 20, 12, 210))
        p.drawRoundedRect(QRectF(cx - chip_w / 2, chip_y, chip_w, chip_h), chip_h / 2, chip_h / 2)
        p.setPen(QColor(255, 235, 170))
        p.drawText(QRectF(cx - chip_w / 2, chip_y, chip_w, chip_h), Qt.AlignCenter, label)
        if not on:
            bob = math.sin(self.t * .18) * cell * .03
            p.setPen(QPen(QColor(255, 230, 150, 190), max(1, cell * .03)))
            ay = chip_y + chip_h + cell * .09 + bob
            p.drawLine(QPointF(cx, ay), QPointF(cx - cell * .07, ay + cell * .08))
            p.drawLine(QPointF(cx, ay), QPointF(cx + cell * .07, ay + cell * .08))

    # ------------------------------------------------------------ 门
    def _draw_door(self, p, x, y, cell, on):
        """光桥：官方那款的黄色横向光桥（铺在平台缺口上）。开=可站；关=缺口。"""
        th = max(5, int(cell * .16))
        if on:
            rg = QRadialGradient(QPointF(x + cell * .5, y + th * .4), cell * .8)
            rg.setColorAt(0, QColor(255, 238, 150, 120))
            rg.setColorAt(1, QColor(255, 220, 100, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(rg))
            p.drawEllipse(QPointF(x + cell * .5, y + th * .4), cell * .8, cell * .5)
            gg = QLinearGradient(0, y, 0, y + th)
            gg.setColorAt(0, QColor(255, 250, 208))
            gg.setColorAt(.5, QColor(255, 220, 104))
            gg.setColorAt(1, QColor(207, 148, 42))
            p.setPen(QPen(QColor(255, 246, 190, 220), max(1, cell * .022)))
            p.setBrush(QBrush(gg))
            p.drawRoundedRect(QRectF(x + cell * .02, y, cell * .96, th), th * .45, th * .45)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 252, 230, 220))
            for fx in (.06, .94):
                p.drawEllipse(QPointF(x + cell * fx, y + th * .5), th * .28, th * .28)
        else:
            # 缺口：只画一条很淡的虚线提示这里有一条光桥
            p.setPen(QPen(QColor(232, 196, 120, 74), max(1, cell * .025), Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(x + cell * .06, y + th * .5), QPointF(x + cell * .94, y + th * .5))

    # ------------------------------------------------------------ 步数记录条
    def _draw_stepbar(self, p, w, cell):
        g = self.game
        bh = max(24, int(cell * .54))
        d = bh * .70
        gap = max(3, int(cell * .09))
        slot = d + gap
        bw = 22 + g.limit * slot + 12
        hdr = max(44, int(cell * .95))
        bx = (w - bw) / 2
        by = max(3, (hdr - bh) / 2)
        p.setPen(QPen(QColor(214, 170, 98, 185), 1))
        p.setBrush(QColor(20, 14, 10, 225))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), bh / 2, bh / 2)

        used = g.trajectory[:g.used]
        cy = by + bh / 2
        for i in range(g.limit):
            cx = bx + 22 + i * slot + d / 2
            if i < len(used):
                p.setPen(QPen(QColor(255, 235, 170, 200), 1))
                p.setBrush(QColor(244, 196, 110))
                p.drawEllipse(QPointF(cx, cy), d / 2, d / 2)
                p.setPen(QColor(44, 28, 10))
                p.setFont(_qfont(d * .78, True))
                p.drawText(QRectF(cx - d / 2, cy - d / 2, d, d), Qt.AlignCenter,
                           DIR_ARROW.get(used[i], "?"))
            else:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(190, 160, 120, 110), max(1, d * .08)))
                p.drawEllipse(QPointF(cx, cy), d * .41, d * .41)

    # ------------------------------------------------------------ HUD
    def _draw_hud(self, p, w, h, cell):
        g = self.game
        hdr = max(44, int(cell * .95))
        # 顶部渐暗
        gt = QLinearGradient(0, 0, 0, hdr * 1.5)
        gt.setColorAt(0, QColor(12, 8, 6, 228))
        gt.setColorAt(.62, QColor(12, 8, 6, 150))
        gt.setColorAt(1, QColor(12, 8, 6, 0))
        p.fillRect(0, 0, w, int(hdr * 1.5), QBrush(gt))

        meta_px = max(11, int(cell * .235))
        title_px = max(14, int(cell * .40))
        p.setFont(_qfont(meta_px, True))
        p.setPen(QColor(224, 178, 105, 235))
        y1 = 8 + meta_px
        p.drawText(20, y1, "第 %d 关 / 共 %d 关" % (self.level_index + 1, len(LEVELS)))
        p.setFont(_qfont(title_px, True))
        p.setPen(QColor(255, 241, 211))
        p.drawText(20, y1 + 8 + title_px, self.hud_title)

        # 右侧状态胶囊
        if g.monster is None:
            phase = "设置阶段"
        elif g.monster_done:
            phase = "追逐阶段 · Claude 已停步"
        else:
            phase = "追逐阶段 · Claude 还差 %d 步" % max(0, len(g.trajectory) - g.monster_step)
        if g.result == "win":
            phase = "偷饭成功"
        elif g.result == "dead":
            phase = "被抓到了"
        if g.monster is None and g.result is None:
            status = "步数 %d / %d  ·  %s" % (g.used, g.limit, phase)
        else:
            status = "已走 %d 步  ·  %s" % (g.used, phase)
        spx = max(12, int(cell * .27))
        p.setFont(_qfont(spx, True))
        fm = QFontMetrics(p.font())
        tw = fm.horizontalAdvance(status)
        rw, rh = tw + 24, spx + 16
        rx, ry = w - rw - 20, max(3, (hdr - rh) // 2)
        if g.result == "win":
            accent = QColor(255, 225, 130)
        elif g.result == "dead" or g.monster is not None:
            accent = QColor(242, 116, 100)
        else:
            accent = QColor(236, 178, 90)
        p.setPen(QPen(accent, 1.4))
        p.setBrush(QColor(22, 14, 10, 205))
        p.drawRoundedRect(QRectF(rx, ry, rw, rh), rh / 2, rh / 2)
        p.setPen(QColor(255, 238, 205))
        p.drawText(QRectF(rx, ry, rw, rh), Qt.AlignCenter, status)

        self._draw_stepbar(p, w, cell)

        # 按 H 显示的参考解
        if getattr(self, "hud_solution", ""):
            sf = max(12, int(cell * .26))
            p.setFont(_qfont(sf, True))
            fm3 = QFontMetrics(p.font())
            tw3 = fm3.horizontalAdvance(self.hud_solution)
            box_w = tw3 + 40
            bx = (w - box_w) / 2
            by = max(4, hdr * 1.5 + 6)
            p.setPen(QPen(QColor(233, 186, 106, 150), 1))
            p.setBrush(QColor(22, 14, 10, 220))
            p.drawRoundedRect(QRectF(bx, by, box_w, sf + 20), 10, 10)
            p.setPen(QColor(255, 236, 190))
            p.drawText(QRectF(bx, by, box_w, sf + 20), Qt.AlignCenter, self.hud_solution)

        # 底部渐变 + 提示 + 按键
        fs = max(11, int(cell * .235))
        bl = max(32, int(cell * .92))
        gb = QLinearGradient(0, h - bl, 0, h)
        gb.setColorAt(0, QColor(10, 7, 5, 0))
        gb.setColorAt(.45, QColor(10, 7, 5, 150))
        gb.setColorAt(1, QColor(10, 7, 5, 228))
        p.fillRect(0, int(h - bl), w, bl, QBrush(gb))
        p.setFont(_qfont(fs))
        pfm = QFontMetrics(p.font())
        ctrl = "WASD/方向键 移动   Z 撤回   H 参考解   R 重开   N 下一关   Q 退出"
        cw = pfm.horizontalAdvance(ctrl)
        p.setPen(QColor(230, 214, 188, 200))
        p.drawText(QRectF(w - 20 - cw - 4, h - 14 - fs - 6, cw + 8, fs + 10),
                   Qt.AlignRight | Qt.AlignVCenter, ctrl)
        hint = "提示：" + self.hud_hint
        avail = w - 20 - cw - 24 - 28
        if avail > 60:
            hint = pfm.elidedText(hint, Qt.ElideRight, int(avail))
            p.setPen(QColor(238, 221, 186, 225))
            p.drawText(QRectF(20, h - 14 - fs - 6, avail, fs + 10),
                       Qt.AlignLeft | Qt.AlignVCenter, hint)

        # 黑影登场字幕
        age = self.t - self._spawn_t
        if 0 <= age < 100 and g.monster is not None and g.result is None:
            a = 255 if age < 60 else max(0, int(255 * (100 - age) / 40))
            text = "过去的自己，化作黑暗的化身出现了…"
            px = max(15, int(cell * .36))
            p.setFont(_qfont(px, True))
            fm2 = QFontMetrics(p.font())
            tw = fm2.horizontalAdvance(text)
            bw, bh = tw + 56, px + 24
            bx, by = (w - bw) / 2, h * .19
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 10, 8, int(a * .82)))
            p.drawRoundedRect(QRectF(bx, by, bw, bh), bh / 2, bh / 2)
            p.setPen(QPen(QColor(255, 215, 130, a), 1.5))
            p.drawRoundedRect(QRectF(bx, by, bw, bh), bh / 2, bh / 2)
            p.setPen(QColor(255, 240, 205, a))
            p.drawText(QRectF(bx, by, bw, bh), Qt.AlignCenter, text)

    def _draw_result(self, p, w, h, cell):
        g = self.game
        if g.result is None:
            return
        win = g.result == "win"
        p.fillRect(0, 0, w, h, QColor(6, 4, 3, 80))
        tpx = max(20, int(cell * .52))
        spx = max(12, int(cell * .26))
        player_fell = any("玩家" in s and "掉出了地图" in s for s in g.log)
        last_level = self.level_index >= len(LEVELS) - 1
        if win and last_level:
            title = "游戏结束 · 恭喜通关！"
            sub = "四关全部通关 —— 大肥鱼吃到了四碗白米饭！"
            tip = "R 重玩本关    N 回到第一关"
        elif win:
            title = "偷饭成功！"
            sub = "大肥鱼吃到了那碗白米饭 —— 共走了 %d 步。" % g.used
            tip = "N 下一关    R 重玩本关"
        elif player_fell:
            title = "游戏结束"
            sub = "大肥鱼掉进了黑暗里…（脚下踩空，光桥熄灭就会掉下去）"
            tip = "R 重新开始    Z 撤回一步"
        else:
            title = "游戏结束"
            sub = "被 Claude 娘抓到了…（再规划一条路线，让她替你踩住踏板）"
            tip = "R 重新开始    Z 撤回一步"
        cw = max(360, min(w * .58, 620))
        ch = tpx + spx * 2 + 66
        cx = w * .5
        top = h * .50
        p.setPen(QPen(QColor(233, 186, 106, 200), 1.6))
        p.setBrush(QColor(24, 15, 10, 235))
        p.drawRoundedRect(QRectF(cx - cw / 2, top, cw, ch), 16, 16)
        p.setFont(_qfont(tpx, True))
        p.setPen(QColor(255, 225, 140) if win else QColor(255, 190, 170))
        p.drawText(QRectF(cx - cw / 2, top + 10, cw, tpx + 10), Qt.AlignCenter, title)
        p.setFont(_qfont(spx))
        p.setPen(QColor(240, 232, 215))
        p.drawText(QRectF(cx - cw / 2, top + tpx + 24, cw, spx + 10), Qt.AlignCenter, sub)
        p.setPen(QColor(200, 185, 158))
        p.drawText(QRectF(cx - cw / 2, top + ch - spx - 20, cw, spx + 10), Qt.AlignCenter, tip)

    # ------------------------------------------------------------ 特效
    def _draw_fx(self, p, cell):
        g = self.game
        m = g.monster
        if m is not None:
            age = self.t - self._spawn_t
            if 0 <= age < 26:
                cx, cy = (m.c + .5) * cell, (m.r + .5) * cell
                rr = cell * (0.35 + age * .07)
                alpha = max(0, 235 - age * 9)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(255, 235, 160, alpha), max(2, cell * .08)))
                p.drawEllipse(QPointF(cx, cy), rr, rr)
        if g.result == "win" and self._win_t is not None and g.player is not None:
            age = self.t - self._win_t
            gx, gy = (g.player.c + .5) * cell, (g.player.r + .5) * cell
            if age < 70:
                for k in range(3):
                    phase = (age + k * 8) % 26
                    rr = cell * (0.3 + phase * .085)
                    a = max(0, 230 - phase * 8)
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(QColor(255, 220, 110, a), max(2, cell * .06)))
                    p.drawEllipse(QPointF(gx, gy), rr, rr)
                rnd = random.Random(7)
                p.setPen(Qt.NoPen)
                for i in range(26):
                    ang = rnd.random() * 6.283
                    spd = (0.4 + rnd.random()) * cell * .10
                    px = gx + math.cos(ang) * spd * age
                    py = gy + math.sin(ang) * spd * age + .025 * age * age
                    p.setBrush(QColor(255, 225, 120, max(0, 240 - age * 3)))
                    p.drawEllipse(QPointF(px, py), max(2, cell * .06), max(2, cell * .06))

    # ------------------------------------------------------------ 角色
    def _draw_actor(self, p, r, c, key, cell, ring, flip=False):
        x, y = c * cell, r * cell
        pm = self.pix.get(key)
        cx = x + cell * .5
        fy = y + cell

        # 脚底投影
        p.setPen(Qt.NoPen)
        for rw, al in ((cell * .36, 55), (cell * .25, 70), (cell * .15, 90)):
            p.setBrush(QColor(0, 0, 0, al))
            p.drawEllipse(QPointF(cx, fy), rw, cell * .06)
        # 脚底光晕
        gg = QRadialGradient(QPointF(cx, fy - cell * .04), cell * .56)
        gg.setColorAt(0, QColor(ring.red(), ring.green(), ring.blue(), 70))
        gg.setColorAt(1, QColor(ring.red(), ring.green(), ring.blue(), 0))
        p.setBrush(QBrush(gg))
        p.drawEllipse(QPointF(cx, fy - cell * .04), cell * .56, cell * .2)

        if pm is not None:
            sc = self._scaled(pm, cell)
            if flip:
                sc = sc.transformed(QTransform().scale(-1, 1))
            px = int(x + (cell - sc.width()) // 2)
            py = int(y + cell - sc.height())   # 脚底 = 平台表面
            age = self.t - self._move_t
            if key == "player" and 0 <= age <= 3:
                py += (-5, -3, -1, 0)[age] * max(1, cell // 40)
            p.drawPixmap(px, py, sc)

            # 名牌
            fs = max(10, int(cell * .235))
            label = "大肥鱼" if key == "player" else "Claude 娘"
            p.setFont(_qfont(fs, True))
            fm = QFontMetrics(p.font())
            tw = fm.horizontalAdvance(label)
            bw, bh = tw + 16, fs + 10
            bx = cx - bw / 2
            byy = py - bh - 4
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(18, 12, 9, 195))
            p.drawRoundedRect(QRectF(bx, byy, bw, bh), bh / 2, bh / 2)
            p.setPen(QColor(ring.red(), ring.green(), ring.blue(), 235))
            p.drawText(QRectF(bx, byy, bw, bh), Qt.AlignCenter, label)


class MainWindow(QMainWindow):
    def __init__(self, level_index=0):
        super().__init__()
        self.level_index = level_index
        self.level = LEVELS[level_index]
        self.game = Game(self.level["rows"], limit=self.level["limit"])
        self._history = []            # 撤回栈：每次操作前的 Game 快照
        self._show_solution = False   # 是否显示参考解（H 键切换）
        self._log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_play_log.txt")
        self._log("start level %d" % (level_index + 1))
        self._build()
        self.board.setFocus()

    def _build(self):
        self.setWindowTitle("大肥鱼爱吃米饭 · " + self.level["name"])
        central = QWidget()
        self.setCentralWidget(central)
        central.setStyleSheet("background:#1a120e;")
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)

        # 棋盘铺满整个窗口（像官方那样占满画面），文字用 HUD 叠加
        self.board = BoardWidget(self.game)
        root.addWidget(self.board, 1)
        self.board.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self.resize(1560, 860)
        self.setMinimumSize(900, 520)
        self.refresh()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        key = event.key()
        kmap = {Qt.Key_W: "up", Qt.Key_S: "down",
                Qt.Key_A: "left", Qt.Key_D: "right",
                Qt.Key_Up: "up", Qt.Key_Down: "down",
                Qt.Key_Left: "left", Qt.Key_Right: "right"}
        if key in kmap:
            self.do_move(kmap[key])
        elif key == Qt.Key_R:
            self.restart()
        elif key == Qt.Key_N:
            self.next_level()
        elif key == Qt.Key_Z:
            self.undo()
        elif key == Qt.Key_H:
            self._show_solution = not self._show_solution
            self.refresh()
        elif key == Qt.Key_Q:
            self.close()

    def _log(self, msg):
        try:
            with open(self._log_path, "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except Exception:
            pass

    def do_move(self, direction):
        if self.game.result is not None:
            return
        pre = (self.game.player.r, self.game.player.c)
        self._history.append(copy.deepcopy(self.game))
        self.game.step(direction)
        g = self.game
        m = g.monster
        self._log("L%d %s  P%s->(%d,%d)  M%s ms=%d/%d done=%s  sw=%s  used=%d  res=%s" % (
            self.level_index + 1, direction, pre, g.player.r, g.player.c,
            ("(%d,%d)" % (m.r, m.c)) if m else "-", g.monster_step,
            len(g.trajectory), g.monster_done, g.alive_switch_keys(), g.used, g.result))
        self.refresh()

    def undo(self):
        """Z：撤回上一步（连 Claude 娘的位置、步数、开关一起回到上一步之前）。"""
        if not self._history:
            return
        self.game = self._history.pop()
        self.board.set_game(self.game)
        self._log("L%d undo -> P(%d,%d) used=%d res=%s" % (
            self.level_index + 1, self.game.player.r, self.game.player.c,
            self.game.used, self.game.result))
        self.refresh()

    def restart(self):
        self._history.clear()
        self.game = Game(self.level["rows"], limit=self.level["limit"])
        self.board.set_game(self.game)
        self._log("L%d restart" % (self.level_index + 1))
        self.refresh()

    def next_level(self):
        self.level_index = (self.level_index + 1) % len(LEVELS)
        self.level = LEVELS[self.level_index]
        self._history.clear()
        self.game = Game(self.level["rows"], limit=self.level["limit"])
        self.setWindowTitle("大肥鱼爱吃米饭 · " + self.level["name"])
        self.board.set_game(self.game)
        self._log("L%d next_level" % (self.level_index + 1))
        self.refresh()

    def refresh(self):
        g = self.game
        phase = "设置阶段" if g.monster is None else (
            "怪物已停住" if g.monster_done else "追逐阶段")
        self.board.level_index = self.level_index
        self.board.hud_title = self.level["name"]
        self.board.hud_status = "步数 %d/%d    %s" % (g.used, g.limit, phase)
        self.board.hud_hint = self.level.get("hint", "")
        if self._show_solution:
            arrow = {"left": "←", "right": "→", "up": "↑", "down": "↓"}
            self.board.hud_solution = "参考解：" + " ".join(arrow[d] for d in self.level["solution"]) + "   （H 收起）"
        else:
            self.board.hud_solution = ""
        if g.result == "win":
            self.board.hud_status += "   通关！"
        elif g.result == "dead":
            self.board.hud_status += "   被 Claude 娘抓到了"
        self.board.update()

    def closeEvent(self, event):  # noqa: N802
        self.board.timer.stop()
        super().closeEvent(event)


def main(argv=None):
    argv = argv or sys.argv
    idx = 0
    if "--level" in argv:
        i = argv.index("--level")
        if i + 1 < len(argv):
            idx = int(argv[i + 1])
    app = QApplication(argv)
    app.setStyle("Fusion")
    w = MainWindow(idx)
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
