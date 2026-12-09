#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_common.py — scripts/ 公共工具 SSOT（B4/B5，2026-11-16；F3 读端 2026-11-30）

统一此前三份逐字相同的 `log()`（build_manuscript / assemble_sections /
merge_sections）——它们是同一个「统一日志通道」的三次手写副本，输出格式
完全一致 `[LEVEL] msg → stderr`。抽取为共享模块后，三处改为 import，
避免将来改格式时三处漂移。

F3（2026-11-30）：四个门禁脚本（check_skill_frontmatter / check_test_prompts /
check_doc_consistency / check_redlane_registry）各自手抄的 `_read()` 会把
**读取失败**与**文件不存在**一起压成空串。空串在下游等价于「这个文件里
没有任何可判定内容」⇒ 判据零命中 ⇒ 门禁绿灯。这是本仓最危险的一类假绿：
编码错了、权限缺了、文件在扫描后被删了，门禁都照样 PASS。故把读端收拢为
`read_text()` 三态契约（str / None / 抛 ReadError），单点实现、单点修。

注意：本模块刻意保持零依赖（仅 stdlib）、零学科常量词，以通过
check_domain_neutral 的通用层扫描。

R-01/R-02（2026-12-09）：运行态状态文件（熔断窗口 e3-window.json /
任务句柄 task-handles.json）此前在 e3_window.py / watchdog.py 里各手抄
一份读端，且只 catch `OSError` —— 漏 `UnicodeDecodeError`（裸栈），
更漏「JSON 合法但顶层形状不对」（`.get` 抛 AttributeError）。两种都在
**安全闸**上出事：熔断计数被清零 ⇒ 安全闸静默失效；句柄取不到 pid ⇒
僵死进程漏杀且零留痕。故补 `read_json()`：把「读不出」「JSON 非法」
「顶层形状不符」统一升级为 ReadError，由调用点转成显式退出码。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


# ── 读端 SSOT（F3，2026-11-30）──────────────────────────────────────────
class ReadError(Exception):
    """路径存在，但读不出来（权限 / 非 UTF-8 / 竞态删除 / 误传目录）。

    刻意与「路径不存在」分开：
      · 不存在 = 合法缺席，调用点按缺席语义处理（返回 None）
      · 读不出 = 环境故障，必须显式暴露（抛本异常），由调用点升级为
        「判据没跑」（exit 2）或对应判据 FAIL——**绝不允许降级为空串放行**。
    两者混同是假绿的总根源：空串 → 判据零命中 → 门禁绿灯。
    """


def read_text(path: str | Path) -> str | None:
    """按 UTF-8 读取文本，三态契约（F3 读端 SSOT）。

    返回：
        str   —— 读取成功
        None  —— 路径不存在（FileNotFoundError）
    抛出：
        ReadError —— 路径存在但读不出来（PermissionError / IsADirectoryError /
                     UnicodeDecodeError / 其它 OSError）

    ★为什么不用 `errors="ignore"` 兜底：忽略非法字节会把「文件编码错了」
      伪装成「内容正常但少了几个字符」，判据照样在残缺文本上跑完并给绿灯——
      换了个姿势的假绿。宁可红，不可错绿。
    """
    p = Path(path)
    try:
        return p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as e:
        raise ReadError(f"{p}：{type(e).__name__}: {e}") from e


def read_json(path: str | Path, expect: type = dict) -> dict | None:
    """按 UTF-8 读取 JSON 对象，失败一律升级为 ReadError（R-01/R-02，2026-12-09）。

    返回：
        dict  —— 读取成功且顶层是 dict
        None  —— 路径不存在（FileNotFoundError）＝合法缺席
    抛出：
        ReadError —— 存在但读不出（非 UTF-8 / 权限 / 竞态删除 / 误传目录），
                     **或**内容不是合法 JSON，**或**顶层类型不符 `expect`。

    ★为什么把「JSON 非法」和「JSON 合法但顶层形状不对」也归入 ReadError：
      状态文件（熔断窗口 / 任务句柄）的下游一律按 dict 取键（`.get(...)`）。
      顶层若是 list，`.get` 会抛 AttributeError —— 裸栈 + rc=1，而在熔断器
      里 rc=1 的语义是「OPEN（熔断生效）」⇒ **「文件形状坏了」被误读成
      「熔断了」**，与 exit 3 档的「判据未执行」撞车。故形状不符与编码坏
      字节同档处理：都判「状态不可信」，绝不降级成空对象。

    ★为什么用 `expect` 参数而不是无条件 dict：不同状态文件语义不同，
      但本仓当前的读端（熔断窗口 / 任务句柄）都要求顶层是对象。保留参数
      是为了将来有 list 型状态文件时不必再改签名。
    """
    p = Path(path)
    text = read_text(p)          # None=不存在 / 抛 ReadError（读不出）
    if text is None:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ReadError(f"{p}：JSONDecodeError: {e}") from e
    if not isinstance(data, expect):
        raise ReadError(
            f"{p}：JSON 顶层类型不符：期望 {expect.__name__}，"
            f"实得 {type(data).__name__}")
    return data


def log(msg: str, level: str = "INFO") -> None:
    """统一日志输出：所有诊断/进度信息走 stderr，格式 `[LEVEL] msg`。

    B5（2026-11-16）：此前 stderr/stdout 混用（部分错误打到 stdout），
    CI/运维无法按级别过滤。公共通道统一为 stderr。
    """
    print(f"[{level}] {msg}", file=sys.stderr)


# ── CLI 兜底（R-B4 2026-11-23 复测）──────────────────────────────────────
# 只读目录 / 依赖缺失是长期运行态最高频故障；此前这些场景抛裸 Python 栈，
# 违反「失败也要留痕 + 可读诊断」。装饰器统一兜底：OSError → 中文诊断 + 退出 2，
# ModuleNotFoundError → 提示重装 + 退出 3。按需包在 CLI 入口函数上，不全局 try。
def guard_cli(fn):
    """CLI 入口兜底装饰器：环境类异常转可读诊断，业务异常照常透出。"""
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ModuleNotFoundError as e:
            print(f"[ERROR] 包内模块缺失: {e.name}——安装态不完整，"
                  f"请重新安装或校验安装态（install_state_check.py）", file=sys.stderr)
            return 3
        except PermissionError as e:
            print(f"[ERROR] 无写权限（目录只读或属主不符）: {e.filename or e}——"
                  f"请检查 WORK_ROOT 权限后重试", file=sys.stderr)
            return 2
        except OSError as e:
            print(f"[ERROR] 系统级 I/O 错误: {e}——请检查磁盘/路径后重试",
                  file=sys.stderr)
            return 2
    return wrapper


__all__ = ["log", "guard_cli", "read_text", "read_json", "ReadError"]

