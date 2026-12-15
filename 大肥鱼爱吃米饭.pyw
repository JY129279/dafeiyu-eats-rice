# -*- coding: utf-8 -*-
"""大肥鱼爱吃米饭 · Windows 无控制台启动入口。

用 pythonw.exe 运行本文件（或双击），不会弹出黑色命令行窗口。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ui

ui.main()
