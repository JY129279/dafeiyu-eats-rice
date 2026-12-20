# -*- coding: utf-8 -*-
"""大肥鱼爱吃米饭 · Windows 无控制台启动入口。

用 pythonw.exe 运行本文件（或双击），不会弹出黑色命令行窗口。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 便携版（随包自带 runtime/ 嵌入式 Python + PyQt5）：Qt 的插件（platforms\qwindows.dll）
# 在嵌入式环境不会自动定位，这里手动指向随包的 PyQt5\Qt5\plugins。
_plugins = os.path.join(HERE, "runtime", "Lib", "site-packages", "PyQt5", "Qt5", "plugins")
if os.path.isdir(_plugins):
    os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", os.path.join(_plugins, "platforms"))
    os.environ.setdefault("QT_PLUGIN_PATH", _plugins)

import ui

ui.main()
