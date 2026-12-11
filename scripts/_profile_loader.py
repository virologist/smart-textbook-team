#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_profile_loader.py — profile §7 判据执行体共享加载器（B3，ADR-02）

三脚本共用（assemble_sections / check_cross_chapter / compute_metrics），
消灭「同一概念多处定义」的 C-05 病灶。三级查找：
  ① {WORK_ROOT}/学科标准/profile-overrides.md（每本书的覆盖，首选）
  ② references/profiles/{discipline}.md §7（学科默认）
  ③ 无 → 返回空列表（调用方各自兜底：触发词兜底通用百分比，矛盾指标兜底 N/A）

★读端契约（P0-4，2026-12-04）：本模块的读端统一走 `_common.read_text()` 三态契约
  （str / None=不存在 / 抛 ReadError=读不出）。
  旧实现用 `Path.read_text()`：**读不出（权限 / 非 UTF-8）会抛裸异常**，而
  「profile 读不出」在本模块的语义是「触发词为空」——调用方拿到空触发词列表
  却无法区分「profile 真的没有触发词」与「profile 读不出来」⇒ 判据零命中照样绿灯
  （假绿）。现在：路径存在但读不出 ⇒ 抛 ReadError，由调用点升级为「判据未执行」。
"""
from __future__ import annotations

import re
from pathlib import Path

__all__ = ['read_discipline', 'load_section7', 'load_term_table', 'ReadError']

# ReadError 随模块重导出：调用方按 `except ReadError` 捕获后升级为「判据未执行」。
from _common import ReadError, read_text


def read_discipline(work_root: Path, chapter: str | None = None) -> str:
    """从 draft frontmatter 读「学科profile」，缺省回落 veterinary（默认 profile）。

    chapter 给定时只读该章 draft；为空时扫各章取首个命中（跨章场景学科应一致）。
    """
    drafts: list[Path] = []
    if chapter:
        d = work_root / "章节" / chapter / "draft.md"
        if d.is_file():
            drafts = [d]
    else:
        ch_dir = work_root / "章节"
        if ch_dir.is_dir():
            drafts = [c / "draft.md" for c in sorted(ch_dir.glob("ch*"))
                      if (c / "draft.md").is_file()]
    for d in drafts:
        # 读端三态：None=文件已不在（竞态）⇒ 跳过；ReadError=读不出 ⇒ 上抛
        # （不得降级为「无学科声明」——那会让触发词为空 ⇒ 判据零命中 ⇒ 假绿）
        text = read_text(d)
        if text is None:
            continue
        m = re.search(r"^学科profile\s*:\s*(\S+)\s*$", text, re.M)
        if m:
            return m.group(1).strip()
    return "veterinary"


def load_section7(work_root: Path, discipline: str, key: str) -> list[str]:
    """读 profile §7 的 key（number_triggers / conflict_metrics）→ 词列表。

    三级查找：WORK_ROOT 学科标准覆盖 > profile §7；两者皆无返回 []（调用方兜底）。

    ★读端三态：读不出（权限 / 非 UTF-8）抛 ReadError ⇒ 调用点判「判据未执行」，
    不得降级成「该 profile 没有触发词」（空触发词 ⇒ 标签完整率判据零命中 ⇒ 假绿）。
    """
    text = ""
    local = work_root / "学科标准" / "profile-overrides.md"
    local_text = read_text(local)
    if local_text is not None:
        text = local_text
    else:
        expert_dir = Path(__file__).resolve().parent.parent
        profile = expert_dir / "references" / "profiles" / f"{discipline}.md"
        profile_text = read_text(profile)
        if profile_text is not None:
            text = profile_text
    m = re.search(rf"{re.escape(key)}\s*[:：]\s*(.+)", text)
    if not m:
        return []
    return [w.strip() for w in re.split(r"[、，,]", m.group(1)) if w.strip()]


def load_section7_whitelist(work_root: Path, discipline: str) -> list[str]:
    """读 profile §7 的 **触发词白名单**（`trigger_whitelist`）→ 词列表。

    ★P0-5（2026-12-11）：白名单语义 = **「这些词出现在触发词命中处时，
    不算数值陈述」**——典型用途是「表格元数据列名」
    （`影响位置` / `缺口项` / `数据需求` 等**列标题**）：
    它们含「死亡率/剂量」等指标词，但本身是**待填的清单条目名**，
    不是对某个数值的断言 ⇒ 不该要求带 `[实]/[估]` 标签。

    读不到该键 ⇒ 返回 []（不白名单任何词）——**不得**因缺配置而放宽判据。
    """
    text = ""
    local = work_root / "学科标准" / "profile-overrides.md"
    local_text = read_text(local)
    if local_text is not None:
        text = local_text
    else:
        expert_dir = Path(__file__).resolve().parent.parent
        profile = expert_dir / "references" / "profiles" / f"{discipline}.md"
        profile_text = read_text(profile)
        if profile_text is not None:
            text = profile_text
    m = re.search(r"trigger_whitelist\s*[:：]\s*(.+)", text)
    if not m:
        return []
    return [w.strip() for w in re.split(r"[、，,]", m.group(1)) if w.strip()]


def load_term_table(work_root: Path, discipline: str) -> list[dict]:
    """读 profile §5.1 术语表五列表 → [{std, aliases[], forbidden[]}]。

    三级查找：{WORK_ROOT}/学科标准/术语表.md > profile §5.1；两者皆无返回 []。
    精确锚定「标准写法」表头，避免误消费 profile §5.2 章节结构表。

    ★读端三态：读不出抛 ReadError（不得降级为空表 ⇒ 术语判据零命中 ⇒ 假绿）。
    """
    text = ""
    local = work_root / "学科标准" / "术语表.md"
    local_text = read_text(local)
    if local_text is not None:
        text = local_text
    else:
        expert_dir = Path(__file__).resolve().parent.parent
        profile = expert_dir / "references" / "profiles" / f"{discipline}.md"
        profile_text = read_text(profile)
        if profile_text is not None:
            text = profile_text
    if not text:
        return []
    m = re.search(r'\|[^\n]*标准写法[^\n]*\|\s*\n\|[^\n]*---[^\n]*\|\s*\n((?:\|[^\n]*\|\s*\n)+)', text)
    if not m:
        return []
    rows = []
    for line in m.group(1).splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3 or not cells[0]:
            continue
        rows.append({
            "std": cells[0],
            "aliases": [a.strip() for a in re.split(r"[、，,]", cells[1])
                        if a.strip() and a.strip() not in ("—", "-", "")],
            "forbidden": [a.strip() for a in re.split(r"[、，,]", cells[2])
                          if a.strip() and a.strip() not in ("—", "-", "")],
        })
    return rows
