#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""门禁 3 共享判据口径 SSOT（R-11）。

目的（PK-PROP-01）：同一判定只允许有一份实现。
  · 3.1 行级数据标签完整率 + 图位编号格式合法性
      原实现：assemble_sections.self_check_section（节级子集）
  · 3.4a–d 图/表题注编号连续与一一对应
      原实现：check_manuscript.check_captions（门禁 4 的 4.2a/4.2b）
      本模块**不复制**其判定逻辑，而是直接 import 该函数并搬运结果，
      保证 check_manuscript.py 的输出/退出码语义零变化。
  · 3.5 checklist ↔ alignment_report 条目 ID 集合勾稽（纯集合运算，不判语义）

调用方：assemble_sections.py（节级）、check_gate_produce.py（整章闸口）。
"""
from __future__ import annotations

import re

__all__ = [
    "RE_DATA_TAG", "RE_PERCENT", "RE_HEADING_LINE",
    "find_untagged_data_lines", "is_valid_fig_slot_number",
    "find_invalid_fig_slot_numbers", "caption_criteria",
    "extract_item_ids", "missing_checklist_ids",
]

# ── 3.1：与 assemble_sections.py 旧实现逐字同形（行级口径）──────────────
# ★P0-1（2026-12-11）：数据标签识别改走 SSOT `_label_syntax`——
#   旧正则 `\[(?:实|估|引|待核实)` 是**第四份**私有定义，与门禁4 / R7 /
#   count_net_words / compute_metrics 各写一套，口径必然漂移。
#   SSOT 的 LABEL_RE 覆盖 `]` / `·X` / `：X` / `:X` 全部形态。
from _label_syntax import LABEL_RE as RE_DATA_TAG  # noqa: E402 — scripts 同目录
RE_PERCENT = re.compile(r"\d+(?:\.\d+)?\s*[%％]")
RE_HEADING_LINE = re.compile(r"^\s{0,3}#{1,6}\s")
RE_FIG_SLOT_LOOSE = re.compile(r"\[图\s*([^\]：:]{1,8})[：:]")
RE_FIG_NUMBER = re.compile(r"\d+-\d+")


def find_untagged_data_lines(body: str, triggers: list[str] | None = None) -> list[int]:
    """返回缺标签的**正文**行号（1-based，已剥离 frontmatter）。

    口径与 assemble_sections.self_check_section 完全一致：
      · 标题行不是陈述 → 跳过；
      · 命中 = 学科触发词任一命中 **或** 通用「数字+百分号」信号；
      · 该行无任何 `[实]/[估]/[引]/[待核实]` 标签即报。
    """
    triggers = triggers or []
    out: list[int] = []
    for i, line in enumerate(body.splitlines(), 1):
        if RE_HEADING_LINE.match(line):
            continue
        hit = any(t and t in line for t in triggers) or bool(RE_PERCENT.search(line))
        if hit and not RE_DATA_TAG.search(line):
            out.append(i)
    return out


def is_valid_fig_slot_number(raw: str) -> bool:
    """图位编号格式合法性：`章-序`（如 `1-3`），全匹配、不接受空白/其他字符。"""
    return bool(RE_FIG_NUMBER.fullmatch(raw.strip()))


def find_invalid_fig_slot_numbers(text: str) -> list[str]:
    """扫全文图位标记，返回格式非法的编号原文（可能重复，逐处定位）。"""
    out: list[str] = []
    for m in RE_FIG_SLOT_LOOSE.finditer(text):
        raw = m.group(1)
        if not is_valid_fig_slot_number(raw):
            out.append(raw)
    return out


# ── 3.4a–d：直接消费 check_manuscript 的 4.2a/4.2b 结果，不复制判定 ────
# G3.4a/b = 图位题注一一对应 / 图题注编号连续（= 4.2a-图 / 4.2b-图）
# G3.4c/d = 表位题注一一对应 / 表题注编号连续（= 4.2a-表 / 4.2b-表）
CAPTION_SOURCE_IDS = {
    "G3.4a": "4.2a-图",
    "G3.4b": "4.2b-图",
    "G3.4c": "4.2a-表",
    "G3.4d": "4.2b-表",
}


def caption_criteria(text: str) -> dict[str, dict]:
    """调用门禁 4 的唯一实现 check_captions()，搬运 4.2a/4.2b 结果。

    返回 {G3.4a..d: {"pass": bool, "detail": str}}。
    源判据缺项 = 该章无图/表位（check_manuscript 记 `4.2-图/表` N/A）→ 本层同样 N/A PASS。
    """
    from check_manuscript import Result, check_captions  # 延迟 import：避免加载门禁 4 主流程

    r = Result()
    check_captions(text, r)
    got = {i["id"]: i for i in r.items}
    out: dict[str, dict] = {}
    for gid, src in CAPTION_SOURCE_IDS.items():
        item = got.get(src)
        if item is None:
            kind = "图" if src.endswith("图") else "表"
            out[gid] = {"pass": True, "detail": f"N/A：本章无 {kind}位/{kind}题注"}
        else:
            out[gid] = {"pass": bool(item["ok"]), "detail": item["detail"]}
    return out


# ── 3.5：checklist ↔ alignment_report 条目 ID 集合勾稽 ─────────────────
# 固定列首列是「条目ID」（agents/standards-alignment.md §输出规范）；只做集合运算，
# 覆盖状态是否属实由 examiner 语义判断，机械层不代判。
RE_ITEM_ID = re.compile(r"[A-Za-z][A-Za-z0-9]*[-_][A-Za-z0-9][A-Za-z0-9._:-]*")


def extract_item_ids(text: str) -> set[str]:
    """从 markdown 表格首列抽取条目 ID（跳过表头与 --- 分隔行）。"""
    ids: set[str] = set()
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells:
            continue
        first = cells[0]
        if (RE_ITEM_ID.fullmatch(first)
                and not set(first) <= {"-", ":", " "}):
            ids.add(first)
    return ids


def missing_checklist_ids(checklist_text: str, report_text: str) -> list[str]:
    """checklist 条目 ID − alignment_report 已引用 ID，按字典序返回。"""
    return sorted(extract_item_ids(checklist_text) - extract_item_ids(report_text))
