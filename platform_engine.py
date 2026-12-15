# -*- coding: utf-8 -*-
"""大肥鱼爱吃米饭 · 横版平台引擎（按原作视频还原 + 按你的技术指示写）。

本文件刻意把课堂知识点直接落到代码里：
  · if / elif 判定死亡与胜负（在 judge() 里）
  · 字典 记录「开关状态」和「角色位置」
  · range() 做倒计时（剩余步数）并记入步数
  · 最外层的 if 做「开关复位 / 重新开始」
  · 列表切片读取操作记录（trajectory[monster_step:]）
  · 爬上/爬下（梯子）同样消耗步数
"""
from __future__ import annotations


class Tile:
    kind = "air"
    solid = False
    climbable = False
    hazard = False
    text = " "

    def on_enter(self, game, actor):
        pass

    def on_leave(self, game, actor):
        pass


class Wall(Tile):
    kind = "wall"
    solid = True
    text = "#"


class Floor(Tile):
    kind = "floor"
    text = "."


class Ladder(Tile):
    kind = "ladder"
    climbable = True
    text = "H"


class Goal(Tile):
    kind = "goal"
    text = "E"


class Spike(Tile):
    kind = "spike"
    hazard = True
    text = "^"


class Lever(Tile):
    kind = "lever"
    text = "L"

    def __init__(self, key):
        self.key = key

    def on_enter(self, game, actor):
        # 【if 触发开关】+【字典记录开关状态】
        if game.switches.get(self.key, False):
            game.switches[self.key] = False
            who = "玩家" if actor.is_player else "怪物"
            game.log.append("%s 扳动拉杆 → 关" % who)
        else:
            game.switches[self.key] = True
            who = "玩家" if actor.is_player else "怪物"
            game.log.append("%s 扳动拉杆 → 开" % who)


class Button(Tile):
    kind = "button"
    text = "B"

    def __init__(self, key):
        self.key = key

    def on_enter(self, game, actor):
        # 踩上按钮 → 字典里记为开
        game.switches[self.key] = True
        who = "玩家" if actor.is_player else "怪物"
        game.log.append("%s 踩下按钮" % who)

    def on_leave(self, game, actor):
        # 离开 → 恢复为关
        game.switches[self.key] = False


class Door(Tile):
    kind = "door"
    text = "D"

    def __init__(self, key):
        self.key = key

    def is_open(self, game):
        # 任何开关处于开 → 门开（字典查询）
        return any(game.switches.get(k, False) for k in game.switch_keys)


class Actor:
    def __init__(self, r, c, is_player):
        self.r = r
        self.c = c
        self.is_player = is_player
        self.alive = True
        self.facing = "right"

    def __repr__(self):
        return ("Player" if self.is_player else "Monster") + "@(%d,%d)" % (self.r, self.c)


CHAR_TO_CLASS = {
    "#": Wall, ".": Floor, "S": Floor, "E": Goal, "^": Spike, "T": Spike,
    "L": Lever, "B": Button, "H": Ladder, "D": Door,
}


class Game:
    """一盘游戏的全部状态。"""

    def __init__(self, rows, limit):
        self.rows = rows
        self.limit = limit
        self.used = 0

        # 【字典记录位置】：玩家与怪物的位置
        self.pos = {"player": [0, 0], "monster": [0, 0]}
        # 【字典记录开关状态】：key -> bool
        self.switches = {}
        self.switch_keys = set()

        self.trajectory = []          # 玩家在限定步内的操作记录
        self.monster_step = 0
        self.monster_done = False
        self.result = None
        self.log = []

        self.tiles = {}
        self.height = len(rows)
        self.width = max(len(r) for r in rows) if rows else 0
        self.player = None
        self.monster = None
        self.start_pos = None

        # range 遍历地图行号，建地形
        for r in range(self.height):
            row = rows[r]
            for c in range(self.width):
                ch = row[c] if c < len(row) else "."
                cls = CHAR_TO_CLASS.get(ch, Floor)
                if cls in (Lever, Button, Door):
                    tile = cls("%d_%d" % (r, c))
                else:
                    tile = cls()
                self.tiles[(r, c)] = tile
                if isinstance(tile, (Lever, Button)):
                    self.switches[tile.key] = False
                    self.switch_keys.add(tile.key)
                if ch == "S":
                    self.player = Actor(r, c, True)
                    self.pos["player"] = [r, c]
                    self.start_pos = (r, c)

    # ------------------------------------------------------------ 查询
    def can_stand(self, r, c):
        if not (0 <= r < self.height and 0 <= c < self.width):
            return False
        t = self.tiles.get((r, c))
        if t is None or t.solid:
            return False
        if t.kind == "door" and not t.is_open(self):
            return False
        if t.hazard:
            return False
        return True

    # ------------------------------------------------------------ 重力
    def _gravity(self, actor):
        while True:
            below = (actor.r + 1, actor.c)
            if not (0 <= below[0] < self.height and 0 <= below[1] < self.width):
                actor.alive = False
                self.result = "dead"
                self.log.append("%s 掉出了地图。" % ("玩家" if actor.is_player else "怪物"))
                return
            t = self.tiles[below]
            if t.solid or t.climbable:
                return
            # 光桥（Door）：开关开着才托得住人；关着时是缺口，会掉下去。
            if t.kind == "door":
                if t.is_open(self):
                    return
            self._leave(actor)
            self._enter(actor, below[0], below[1])
            if not actor.alive:
                return

    def _leave(self, actor):
        t = self.tiles.get((actor.r, actor.c))
        if t is not None:
            t.on_leave(self, actor)

    def _enter(self, actor, r, c):
        tile = self.tiles[(r, c)]
        actor.r, actor.c = r, c
        if actor.is_player:
            self.pos["player"] = [r, c]
        else:
            self.pos["monster"] = [r, c]
        tile.on_enter(self, actor)

    # ------------------------------------------------------------ 死亡与胜负判定
    def judge(self, p_before=None, m_before=None):
        """用 if / elif 做判定：死亡 -> 复活/重开，到达终点 -> 胜利。

        p_before / m_before 是这一步移动之前的位置（用于检测「交错换位」）。
        """
        p = self.player
        m = self.monster
        if p is None:
            return
        # 同格算碰撞；一帧内互换了位置（擦身而过）也算撞上，不能穿越
        swapped = (p_before is not None and m_before is not None
                   and (p.r, p.c) == m_before and (m.r, m.c) == p_before)
        if m is not None and m.alive and p.alive and ((p.r, p.c) == (m.r, m.c) or swapped):
            self.result = "dead"
            self.log.append("玩家与怪物交错相遇，死亡。" if swapped else "玩家碰到怪物，死亡。")
        # 玩家踩尖刺
        elif p.alive and self.tiles[(p.r, p.c)].hazard:
            self.result = "dead"
        # 怪物踩尖刺 / 掉出地图
        elif m is not None and not m.alive:
            self.result = "dead"
        # 玩家偷吃到白米饭 → 胜利
        elif p.alive and self.tiles[(p.r, p.c)].kind == "goal":
            self.result = "win"
            self.log.append("偷吃到白米饭了！胜利。")

    # ------------------------------------------------------------ 单步
    def step(self, direction):
        """玩家按一次方向键。"""
        # 【最外层的 if 开关】：结果已定 → 不再响应（复位用 restart）
        if self.result is not None:
            return

        monster_existed = self.monster is not None
        # 记录移动前的位置：用于判定「同一步里玩家和怪物互换了位置」（交错碰撞）
        p_before = (self.player.r, self.player.c)
        m_before = ((self.monster.r, self.monster.c)
                    if self.monster is not None and self.monster.alive else None)

        # 【第一优先级：Claude 娘先行动】她这回合踩上/离开黄踏板触发的机关先结算，
        # 然后才轮到大肥鱼走 —— 同一回合里 Claude 的交互效果优先给玩家用。
        # 【切片读取操作】：monster_step 之后的轨迹切片
        if (monster_existed and self.monster is not None and self.monster.alive
                and not self.monster_done):
            remaining = self.trajectory[self.monster_step:]
            if remaining:
                md = remaining[0]
                self.monster_step += 1
                self._move_monster(md)
                if self.monster_step >= len(self.trajectory):
                    self.monster_done = True
                    self.log.append("怪物走完了限定路程，停住不动。")

        if self.result is None:
            self._move_player(direction)

        # 光桥可能因另一方离开踏板而熄灭：脚下的支撑没了，就该掉下去。
        # （重力不能只在「自己移动」后结算——别人松开按钮也要重新检查）
        if self.player is not None and self.player.alive:
            self._gravity(self.player)
        if self.monster is not None and self.monster.alive:
            self._gravity(self.monster)
        self.judge(p_before, m_before)

    def _move_player(self, direction):
        dr, dc = {"up": (-1, 0), "down": (1, 0),
                  "left": (0, -1), "right": (0, 1)}[direction]
        p = self.player
        nr, nc = p.r + dr, p.c + dc
        if not self.can_stand(nr, nc):
            return
        # 上下只能走梯子
        if dr != 0:
            here = self.tiles[(p.r, p.c)]
            target = self.tiles[(nr, nc)]
            if not (target.climbable or here.climbable):
                return
        self._leave(p)
        if direction == "left":
            p.facing = "left"
        elif direction == "right":
            p.facing = "right"
        self._enter(p, nr, nc)
        # 官方：按 ↓ 沿梯子一路滑到梯子底部；按 ↑ 一路爬到梯顶并踏上平台
        if direction == "down":
            self._slide_down(p)
        elif direction == "up":
            self._slide_up(p)
        # 爬上/爬下也消耗步数
        self.used += 1
        if self.used <= self.limit:
            self.trajectory.append(direction)
            if self.used == self.limit:
                self._spawn_monster()
        self._gravity(p)

    def _slide_down(self, actor):
        """沿梯子滑到最底下（官方按 ↓ 会一路滑下去）。"""
        while True:
            nr = actor.r + 1
            if not (0 <= nr < self.height):
                return
            if self.tiles.get((nr, actor.c)) is None:
                return
            if self.tiles[(nr, actor.c)].kind != "ladder":
                return
            self._leave(actor)
            self._enter(actor, nr, actor.c)

    def _slide_up(self, actor):
        """沿梯子一路爬到顶，然后踏上平台（官方按 ↑ 一下就上去）。"""
        while True:
            nr = actor.r - 1
            if not (0 <= nr < self.height):
                break
            if self.tiles.get((nr, actor.c)) is None:
                break
            if self.tiles[(nr, actor.c)].kind != "ladder":
                break
            self._leave(actor)
            self._enter(actor, nr, actor.c)
        # 梯顶上面如果是可站的平台（空气/地面），踏出去
        nr = actor.r - 1
        if 0 <= nr < self.height and self.can_stand(nr, actor.c):
            self._leave(actor)
            self._enter(actor, nr, actor.c)

    def _move_monster(self, direction):
        dr, dc = {"up": (-1, 0), "down": (1, 0),
                  "left": (0, -1), "right": (0, 1)}[direction]
        m = self.monster
        nr, nc = m.r + dr, m.c + dc
        if not self.can_stand(nr, nc):
            return
        if dr != 0:
            here = self.tiles[(m.r, m.c)]
            target = self.tiles[(nr, nc)]
            if not (target.climbable or here.climbable):
                return
        self._leave(m)
        self._enter(m, nr, nc)
        if direction == "down":
            self._slide_down(m)
        elif direction == "up":
            self._slide_up(m)
        self._gravity(m)

    def _spawn_monster(self):
        if self.monster is None and self.start_pos:
            self.monster = Actor(self.start_pos[0], self.start_pos[1], False)
            self.pos["monster"] = [self.start_pos[0], self.start_pos[1]]
            self.log.append("步数用完，怪物在起点出现。")


    # ------------------------------------------------------------ 知识点补强
    def generator_replay(self):
        """【生成器 yield】逐条吐出怪物要重放的方向。"""
        remaining = self.trajectory[self.monster_step:]
        for d in remaining:
            yield d

    def alive_switch_keys(self):
        """【lambda 排序】返回处于"开"状态的开关键（排序后）。"""
        on_keys = [k for k, v in self.switches.items() if v]
        return sorted(on_keys, key=lambda k: k)

    def reachable(self, sr, sc):
        """【递归 DFS】从 (sr,sc) 出发能走到的所有格子（用集合去重）。"""
        seen = set()

        def dfs(r, c):
            if (r, c) in seen:
                return
            if not self.can_stand(r, c):
                return
            seen.add((r, c))
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                dfs(r + dr, c + dc)

        dfs(sr, sc)
        return seen

    def adjacent_hazards(self, r, c):
        """【集合】返回 (r,c) 上下左右紧邻的危险格集合。"""
        return {
            (r + dr, c + dc)
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
            if (r + dr, c + dc) in self.tiles
            and self.tiles[(r + dr, c + dc)].hazard
        }

    # ------------------------------------------------------------ 倒计时
    def remaining(self):
        """【range 倒计时】：从 limit 倒着数，数到 used 为止 → 剩余步数。"""
        left = 0
        for i in range(self.limit, 0, -1):
            if i > self.used:
                left += 1
        return left

    # ------------------------------------------------------------ 渲染
    def render(self):
        lines = []
        for r in range(self.height):
            row = []
            for c in range(self.width):
                t = self.tiles.get((r, c))
                ch = t.text if t else " "
                if t and t.kind == "lever":
                    ch = "L" if self.switches.get(t.key, False) else "l"
                if t and t.kind == "button":
                    ch = "B" if self.switches.get(t.key, False) else "b"
                if t and t.kind == "door":
                    ch = "D" if t.is_open(self) else "d"
                if self.monster and self.monster.alive and (self.monster.r, self.monster.c) == (r, c):
                    ch = "X"
                if self.player and self.player.alive and (self.player.r, self.player.c) == (r, c):
                    ch = "@"
                row.append(ch)
            lines.append("".join(row))
        return "\n".join(lines)
