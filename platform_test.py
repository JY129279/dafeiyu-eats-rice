# -*- coding: utf-8 -*-
"""横版平台引擎测试。"""
from platform_engine import Game


def test_basic_walk():
    # 一行地板 + 玩家 + 祭坛
    g = Game(["#########", ".S......E", "#########"], limit=3)
    print(g.render())
    g.step("right")
    print(g.render(), g.result, g.used)
    assert g.player.c == 2


def test_ladder():
    # 平台 + 梯子（H）可上下
    rows = [
        "#######",
        "#..E..#",
        "#.HHH.#",
        "#.HHH.#",
        "#S....#",
        "#######",
    ]
    g = Game(rows, limit=3)
    print(g.render())
    # 往右走两步到梯子下，然后上？
    g.step("right"); g.step("right")
    print(g.render())
    g.step("up")   # 按一次 ↑：沿着梯子一路爬到顶，再踏上平台
    print(g.render())
    assert g.player.r == 1 and g.player.c == 3


def test_swap_collision():
    """回归：玩家与怪物同一步互换位置（互相穿过）也必须判死。"""
    from levels import LEVELS
    g = Game(LEVELS[0]['rows'], limit=LEVELS[0]['limit'])
    for d in ('right', 'right', 'left', 'left', 'left', 'right', 'right', 'right'):
        g.step(d)
    assert g.result == 'dead', g.result
    print('swap collision ok')


def test_bridge_support_recheck():
    """回归：踏板被松开、光桥熄灭后，站在桥上的人必须同一步掉下去，不能悬空。"""
    from levels import LEVELS
    rows = list(LEVELS[0]['rows'])
    r5 = list(rows[5])
    r5[r5.index('B')] = '.'
    r5[8] = 'B'
    rows[5] = ''.join(r5)
    g = Game(rows, 5)
    for d in ('right',) * 7 + ('up', 'right', 'right'):
        g.step(d)
    assert (g.player.r, g.player.c) == (5, 13), (g.player.r, g.player.c)
    print('bridge support recheck ok')


if __name__ == "__main__":
    test_basic_walk()
    print("---")
    test_ladder()
    test_swap_collision()
    test_bridge_support_recheck()
    print("ok")
