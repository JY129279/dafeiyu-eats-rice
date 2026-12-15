# 大肥鱼爱吃米饭 · 开放接口（API 文档）

本项目除 PyQt5 图形界面外，**逻辑引擎是纯 Python、不依赖 Qt**，可以直接 import 当库用：
自己写求解器、改关卡、做 AI 自动玩、或者只跑一个终端版。

- 入口模块：`platform_engine.py`（引擎）、`levels.py`（关卡数据）、`ui.py`（图形界面）
- Python 3.8+；只运行引擎不需要任何第三方库（图形界面需要 PyQt5）
- 授权：MIT（见 [LICENSE](../LICENSE)）

---

## 1. 关卡数据 `levels.LEVELS`

```python
from levels import LEVELS

lv = LEVELS[0]
lv["name"]      # str   关卡名
lv["rows"]      # list[str] 字符网格（每行等长；建议 20 列宽）
lv["limit"]     # int   规划步数上限（到 0 时 Claude 娘在起点出现）
lv["hint"]      # str   底部提示文案
lv["solution"]  # list[str] 一串 "left/right/up/down"，已验证可通关
```

### 地形字符

| 字符 | 含义 | 行为 |
|---|---|---|
| `#` | 墙 / 平台 | 实心 |
| `.` | 空 | 空气 |
| `S` | 起点 | 大肥鱼出生；也是 Claude 娘出现位置 |
| `E` | 白米饭 | 玩家到达即胜 |
| `B` | 黄踏板（按钮） | 踩上→开关 True，离开→False；**所有 `D` 光桥一起亮/灭** |
| `D` | 金色光桥（门） | 开关开时是可站立的桥；关时是缺口（踩上去会掉） |
| `H` | 梯子 | ↑ 一次滑到顶并踏上平台；↓ 一次滑到底 |
| `L` | 拉杆 | 踩到就切换开/关（保持） |
| `T` / `^` | 尖刺 | 踩到即死 |

**加一关**：直接往 `LEVELS` 里 `append` 一个同结构的 dict 即可。
`ui.MainWindow` 的“共 N 关”“N 下一关”会自动跟着 `len(LEVELS)` 走。

---

## 2. 引擎 `platform_engine.Game`

### 构造

```python
from platform_engine import Game
g = Game(rows, limit)
```

| 属性 | 类型 | 说明 |
|---|---|---|
| `g.width` / `g.height` | int | 地图列/行数 |
| `g.tiles` | dict[(r,c) → Tile] | 地形实例（`Wall/Floor/Ladder/Goal/Spike/Lever/Button/Door`） |
| `g.player` / `g.monster` | Actor / Actor或None | `r, c, alive, facing, is_player` |
| `g.start_pos` | (r,c) | 起点；Claude 娘在这里出现 |
| `g.used` / `g.limit` | int | 已走步数 / 规划步数 |
| `g.trajectory` | list[str] | 前 `limit` 步的操作记录（供怪物重放） |
| `g.monster_step` | int | Claude 已重放了几步（`len(trajectory)` 时走完） |
| `g.monster_done` | bool | Claude 是否已走完停住 |
| `g.switches` | dict[str, bool] | 开关状态字典（key 形如 `"7_8"` = 行_列） |
| `g.switch_keys` | set[str] | 所有开关键 |
| `g.pos` | dict | `{"player":[r,c], "monster":[r,c]}` 位置字典 |
| `g.result` | None / `"win"` / `"dead"` | 当前结果 |
| `g.log` | list[str] | 事件日志（踩踏板、撞怪、掉出地图……） |

### 方法

| 方法 | 返回 | 说明 |
|---|---|---|
| `g.step(direction)` | None | 走**一回合**。direction ∈ `{"left","right","up","down"}`。结果已定时无效（`result is not None` 直接 return） |
| `g.remaining()` | int | 剩余规划步数（range 倒计数） |
| `g.can_stand(r,c)` | bool | 该格是否能站/能进 |
| `g.reachable(sr,sc)` | set[(r,c)] | 递归 DFS 可达格集合 |
| `g.adjacent_hazards(r,c)` | set[(r,c)] | 上下左右相邻的危险格 |
| `g.generator_replay()` | iterator[str] | yield 怪物剩下要重放的方向 |
| `g.alive_switch_keys()` | list[str] | 当前为开的开关 key（sorted，lambda 排序） |
| `g.render()` | str | ASCII 渲染当前盘面（调试） |

### 一回合的执行顺序（重要）

`g.step(direction)` 里：

1. 记录双方移动前的位置 `p_before / m_before`；
2. **Claude 娘先行动**（若她存在、还活着、还有回放步数），并**先结算她触发的机关**
   （踩上/离开黄踏板 → 光桥先亮/先灭）；
3. 大肥鱼按 `direction` 走（用 Claude 走完后的最新开关状态）；
4. 对双方重新结算重力/支撑（光桥灭了 → 桥上的人会掉下去）；
5. `judge(p_before, m_before)`：同格/一步内交换位置 → dead；踩尖刺/掉出地图 → dead；到达 `E` → win。

`g.step` 不会抛异常；非法方向（撞墙、无梯子按上下）等于“这回合玩家没动”，但 Claude 仍会重放下一步，且**不计步数**（`used` 不变）。

### 例：用引擎跑关卡给出的解

```python
from platform_engine import Game
from levels import LEVELS

lv = LEVELS[0]
g = Game(lv["rows"], lv["limit"])
for d in lv["solution"]:
    g.step(d)

print(g.result, g.used)   # win 14
print(g.render())          # ASCII 盘面
```

### 例：自己写一个 BFS 求解｜改一个新机关

```python
from platform_engine import Game, Tile

class Spring(Tile):            # 新机关：踩上去直接弹到上一行
    kind = "spring"
    def on_enter(self, game, actor):
        actor.r -= 1
```

- Tile 子类只要定义 `on_enter(game, actor)` / `on_leave(game, actor)`；
- `solid / climbable / hazard` 是类的 bool 属性；
- 继承 + 多态：`Game` 只调用 `tile.on_enter(...)`，不认识具体子类。

---

## 3. 图形界面 `ui`

```python
import ui
win = ui.MainWindow(level_index=0)   # QMainWindow，已 resize 到 1560x860
win.show()
```

- `MainWindow(level_index=0)`：0 基关卡下标
- `MainWindow.do_move("left"|"right"|"up"|"down")`：同键盘移动
- `MainWindow.restart()` / `next_level()` / `undo()`：重开 / 下一关 / 撤回一步
- `ui.main(argv)`：命令行入口，`python ui.py --level 2` 直接开第 3 关（0 基）
- `BoardWidget(game)`：QWidget 画布，`set_game(game)` 换局；`ui.py` 只负责画，不改规则

**键位**：WASD / 方向键 移动　Z 撤回　H 参考解　R 重开　N 下一关　Q 退出

---

## 4. 出处、声明

- 玩法灵感：**《崩坏：星穹铁道》「黄金替罪羊」**。本项目是学习性仿作：用了这个玩法，代码与美术为原创，
  **没有使用原游戏的图片/音频等素材文件**。
- 关卡布局参考官方谜题攻略：
  - 3DM：《崩坏星穹铁道无晖祈堂黎明云崖黄金替罪羊解密攻略》<https://ol.3dmgame.com/gl/306220.html>（原图：米游社 @米茄全家桶）
  - Bilibili：BV19jJHzSEAH（3 个常规关）、BV17ijbzuE1p（若虫关）
- 角色贴图来源见 README「素材来源」。
- **AI 辅助声明**：本项目的代码、关卡重建、素材整理与文档在 AI 编程助手辅助下完成；作者负责提出设定、试玩与确认。
- 授权 MIT。
