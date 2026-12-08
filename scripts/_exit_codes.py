#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_exit_codes.py — 退出码语义 SSOT（B2，2026-11-16）

背景（11-15b B2）：退出码 2 在不同脚本承担两种语义——
  · 「输入错误/用法错误」：build_manuscript.py、metrics_baseline.py(EXIT_INPUT_ERROR)
  · 「检查失败」：check_test_prompts.py
而 1 又表「发现问题」；3 在 assemble_spawn_prompt.py 表「缺失 core」、
在 metrics_baseline.py 表「基线损坏」。

实证更正（2026-11-16；NEW-03 2026-12-04 修订）：报告称「stt.py 以 return 2 判定
子命令失败，若子脚本用 1 表失败会误判为成功」——**不成立**。stt.py 的 `_run()`
原样透传子进程 returncode；cmd_gate 的 `return 2` 仅用于「本 CLI 自身的参数错误」，
不参与子命令判定。NEW-03（2026-12-04）起收敛为 `stt.py:_merge_rc()` 取数值最大者
（2 优先于 1），`or` 短路语义已废止——旧式 `rc = rc or c` 保留首个非零码，会把
「判据未执行(2)」掩盖成「内容失败(1)」。故不存在「误判成功」的实际 bug。

本模块因此定位为**约定 SSOT + 自文档**：新脚本应 import 这些常量，
已有脚本保持现状（强行全仓替换会改变各脚本既有契约，属高风险行为变更）。
统一为单一命名常量是渐进收敛方向，不强制回溯。

补录（R4，2026-11-30）：原仅定义 0–3，但全仓实际还在用——
  · 4：外部工具失败（pandoc / npx 等）—— build_manuscript.py、build_book.py
  · 5：波次状态落盘失败 —— scheduler.py
两者此前只在各自脚本内以字面量 + 注释表达，本模块未收录 ⇒ 自称「SSOT」却
覆盖不全。现补入下方常量，使 0–5 全覆盖（各脚本仍用字面量，常量供新代码 import）。
"""
from __future__ import annotations

EXIT_OK = 0            # 成功（含带降级告警的成功）
EXIT_CHECK_FAIL = 1    # 检查/门禁发现问题（含严格模式下的 WARN）
EXIT_INPUT_ERROR = 2   # 输入/用法/参数错误
EXIT_PREREQUISITE = 3  # 前置条件不满足（缺失 core / 基线损坏 / 需恢复）
EXIT_EXTERNAL_TOOL = 4  # 外部工具失败（pandoc / npx 等）——build_manuscript / build_book
EXIT_STATE_WRITE = 5    # 波次状态落盘失败——scheduler

__all__ = [
    "EXIT_OK",
    "EXIT_CHECK_FAIL",
    "EXIT_INPUT_ERROR",
    "EXIT_PREREQUISITE",
    "EXIT_EXTERNAL_TOOL",
    "EXIT_STATE_WRITE",
]
