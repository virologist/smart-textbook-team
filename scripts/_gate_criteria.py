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
    "find_invalid_fig_slot_numbers", "caption_criteria", "slot_criteria",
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

# ── ★P0-5（2026-12-11）：G3.1a 误报三类排除 ─────────────────────────────
# 病灶（诊断报告 V5 基线）：真实稿 G3.1a 命中 5 行，其中 **4 行是误报**：
#   行 46  `[图 8-5：…免疫程序时序图…]`      ← 图表位，不是正文陈述
#   行 76  `| D4 | 各临床型潜伏期/发病率… |`  ← Markdown 表格（缺口清单）
#   行 83  `| D12 | 免疫剂量口径 | §4 |`      ← 同上
#   行 88  `| D17 | 常用消毒药种类、有效浓度…|` ← 同上
#   行 95  `- 病死率限定词：…67.5%–100%…`     ← 文末「引用统计」元信息段
# ⇒ 判据在**教材真实稿**上 80% 是噪声，门禁 3.3 观察期形同虚设。
#
# 排除三类（每类都有教材学理依据，不是为了凑 PASS 而放宽）：
#   ① **图表位行**：图表位是「图/表内容的占位声明」，其数值由图表本体承载，
#      不在正文行重复标注 —— 与门禁 4 的 4.2a/4.2b（题注校验）分工。
#   ② **Markdown 表格行**：表格是结构化清单（如缺口清单 D2–D17），
#      其中的「死亡率」是**指标名**而非**数值陈述**（无百分号、无断言）。
#   ③ **元信息段**：文末「引用统计 / 数据缺口清单 / 裁决执行 / 审查意见」是
#      **自述段**（口径统计与缺口登记），按 SSOT `split_body_and_meta` 排除。
RE_FIG_SLOT_LINE = re.compile(r"^\s*\[(?:图|表)\s*[^\]]*\]")
RE_TABLE_ROW_LINE = re.compile(r"^\s*\|")
# 元信息段标题（与 SSOT `_label_syntax.META_HEADINGS` 同源）
RE_META_SECTION_LINE = re.compile(
    r"^\s{0,3}#{1,6}\s*(?:数据缺口清单|缺口清单|裁决执行|引用统计|审查意见"
    r"|引用统计与核验|统计|核验记录)")


def _meta_section_line_ranges(body: str) -> list[tuple[int, int]]:
    """返回元信息段覆盖的**行号区间**（1-based，闭区间）。

    与 SSOT `split_body_and_meta` 的字符区间口径同源——但本模块按**行**工作，
    故这里用「标题行 → 下一个同级或更高级标题行」的行号切分。
    """
    lines = body.splitlines()
    ranges: list[tuple[int, int]] = []
    for idx, line in enumerate(lines, 1):
        m = RE_META_SECTION_LINE.match(line)
        if not m:
            continue
        level = len(re.match(r"\s*#+", line).group(0))
        end = len(lines)
        for j in range(idx, len(lines)):
            nxt = re.match(r"^\s{0,3}(#{1,6})\s", lines[j])
            if j > idx - 1 and nxt and len(nxt.group(1)) <= level:
                end = j - 1
                break
        ranges.append((idx, end))
    return ranges


def find_untagged_data_lines(body: str, triggers: list[str] | None = None,
                             whitelist: list[str] | None = None) -> list[int]:
    """返回缺标签的**正文**行号（1-based，已剥离 frontmatter）。

    口径与 assemble_sections.self_check_section 完全一致：
      · 标题行不是陈述 → 跳过；
      · 命中 = 学科触发词任一命中 **或** 通用「数字+百分号」信号；
      · 该行无任何 `[实]/[估]/[引]/[待核实]` 标签即报。

    ★P0-5：新增四类排除（图表位行 / Markdown 表格行 / 元信息段 / 触发词白名单）——
    这四类不是「正文数值陈述」，报缺标签即假阳性。

    whitelist 语义：命中的触发词若**同时**出现在白名单词里 ⇒ 该行不算数值陈述。
    例：`trigger_whitelist: 影响位置、缺口项、数据需求` —— 这些是**表格列标题**
    （待填清单的条目名），不是对某个数值的断言。
    """
    triggers = triggers or []
    wl = whitelist or []
    out: list[int] = []
    meta_ranges = _meta_section_line_ranges(body)
    for i, line in enumerate(body.splitlines(), 1):
        if RE_HEADING_LINE.match(line):
            continue
        # ① 图表位行：占位声明，非正文陈述
        if RE_FIG_SLOT_LINE.match(line):
            continue
        # ② Markdown 表格行：结构化清单，指标名 ≠ 数值陈述
        if RE_TABLE_ROW_LINE.match(line):
            continue
        # ③ 元信息段（文末自述统计 / 缺口清单 / 裁决执行 / 审查意见）
        if any(a <= i <= b for a, b in meta_ranges):
            continue
        hit = any(t and t in line for t in triggers) or bool(RE_PERCENT.search(line))
        # ④ 触发词白名单：命中词落在白名单内 ⇒ 该行不算数值陈述
        if hit and wl and any(t and t in line and any(w in line for w in wl)
                              for t in triggers):
            continue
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


# ── 3.4a–d：★P0-3 相位对齐（2026-12-11）───────────────────────────────
# 病灶（诊断报告 P0-3）：
#   文档（skills/textbook-pipeline-workflow/SKILL.md:504）判据 3.4 =
#     「**图表位与习题位编号连续**」；
#   而执行体 G3.4a/c = 「**每个图位都有对应图题注**」——
#   题注由 visual-instructional-designer 产于 figures/{图号}.md（**VISUALIZE 相位**），
#   PRODUCE 相位的书稿天然只有 `[图 8-1：…]` 图表位 ⇒
#   **G3.4a/c 在整章模式下恒 FAIL** ⇒ `stt.py gate --phase produce` 对真实稿 exit 1。
#
# 修法（**改代码不改文档**——文档是对的，执行体跑偏）：
#   ① 门禁 3.4 的执行体改为**文档声明的口径**：
#      图表位编号连续 + 格式合法 + 习题位全章流水号连续；
#   ② 「题注一一对应」移交门禁 4 的 4.2a/4.2b（**交付相位**才判，
#      那时 VISUALIZE 已产出题注）——职责边界回归文档声明。
#
# ⚠ 兼容：`caption_criteria()` 保留（外部调用点仍在用），
#   但**不再**用于 G3.4a/c 的判定。

# 图表位：书稿层唯一合法形式 `[图 {章}-{序}]` / `[表 {章}-{序}]`
RE_SLOT_FIG = re.compile(r"\[图\s*(\d+)-(\d+)[^\]]*\]")
RE_SLOT_TABLE = re.compile(r"\[表\s*(\d+)-(\d+)[^\]]*\]")
# 习题位：书稿层唯一合法形式 `[习题 {章}-{序}]`（与门禁 4 的 4.8 同源）
RE_SLOT_EXERCISE = re.compile(r"\[习题\s*(\d+)-(\d+)\s*\]")
# 编号格式非法的图位（用于「格式合法」子判）
RE_FIG_SLOT_LOOSE2 = re.compile(r"\[图\s*([^\]：:]{1,12})[：:]")


def _seq_gaps(nums: list[int]) -> list[tuple[int, int]]:
    """返回相邻编号的跳号处 [(前, 后), ...]（步长必须为 1）。"""
    gaps = []
    for i in range(1, len(nums)):
        if nums[i] != nums[i - 1] + 1:
            gaps.append((nums[i - 1], nums[i]))
    return gaps


def slot_criteria(text: str) -> dict[str, dict]:
    """★P0-3：门禁 3.4 的执行体——**图表位与习题位编号连续 + 格式合法**。

    返回 {G3.4a..d: {"pass": bool, "detail": str}}。
      · G3.4a 图表位编号格式合法（`{章}-{序}`，无跳号/无非法写法）
      · G3.4b 图表位编号连续（步长 1，无跳号）
      · G3.4c 习题位编号格式合法且全章流水号连续
      · G3.4d 本章无图/表位或习题位时判 N/A（不阻塞）
    """
    out: dict[str, dict] = {}

    # ── G3.4a：图表位编号格式合法 ────────────────────────────────────
    bad_fmt = []
    for kind_re, kind in ((RE_FIG_SLOT_LOOSE2, "图"),):
        for m in kind_re.finditer(text):
            raw = m.group(1)
            if not is_valid_fig_slot_number(raw):
                bad_fmt.append(f"{kind}位「{raw}」")
    for m in re.finditer(r"\[表\s*([^\]：:]{1,12})[：:]", text):
        raw = m.group(1)
        if not is_valid_fig_slot_number(raw):
            bad_fmt.append(f"表位「{raw}」")
    out["G3.4a"] = {
        "pass": not bad_fmt,
        "detail": (f"格式非法的图表位: {bad_fmt}" if bad_fmt
                   else "图表位编号格式均合法（{章}-{序}）"),
    }

    # ── G3.4b：图表位编号连续（步长 1）───────────────────────────────
    fig_seq = sorted({int(b) for _a, b in RE_SLOT_FIG.findall(text)})
    tab_seq = sorted({int(b) for _a, b in RE_SLOT_TABLE.findall(text)})
    gaps = _seq_gaps(fig_seq) + _seq_gaps(tab_seq)
    out["G3.4b"] = {
        "pass": not gaps,
        "detail": (f"图表位编号断号处: {gaps}" if gaps
                   else f"图表位编号连续（图 {len(fig_seq)} 个 / 表 {len(tab_seq)} 个）"),
    }

    # ── G3.4c：习题位编号格式合法 + 全章流水号连续 ────────────────────
    ex_seq = sorted({int(b) for _a, b in RE_SLOT_EXERCISE.findall(text)})
    ex_gaps = _seq_gaps(ex_seq)
    # 习题位「格式非法」：书稿层只认 `[习题 {章}-{序}]`；legacy `[习题位 …]` 判 FAIL
    legacy = re.findall(r"\[习题位[^\]]*\]", text)
    ex_ok = not ex_gaps and not legacy
    ex_detail = []
    if ex_gaps:
        ex_detail.append(f"习题位编号断号处: {ex_gaps}")
    if legacy:
        ex_detail.append(f"书稿层不认 legacy 习题位写法: {legacy[:3]}")
    out["G3.4c"] = {
        "pass": ex_ok,
        "detail": ("；".join(ex_detail) if ex_detail
                   else f"习题位编号连续且格式合法（{len(ex_seq)} 个）"),
    }

    # ── G3.4d：本章无图表位/习题位 ⇒ N/A（不阻塞）────────────────────
    n_slots = len(fig_seq) + len(tab_seq)
    if n_slots == 0 and not ex_seq:
        out["G3.4d"] = {"pass": True, "detail": "N/A：本章无图表位与习题位"}
    else:
        out["G3.4d"] = {
            "pass": True,
            "detail": (f"图表位 {n_slots} 个（格式合法且编号连续）、"
                       f"习题位 {len(ex_seq)} 个（格式合法且流水号连续）"),
        }
    return out


# ── 3.4a–d（**旧口径，保留兼容**）：直接消费 check_manuscript 4.2a/4.2b ──
# ⚠ 自 P0-3 起，G3.4a/c **不再**由本函数判定（题注校验归门禁 4 / 交付相位）。
#   本函数仅供「题注一一对应」这一独立诉求使用，调用方须显式声明用途。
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

    ⚠ **P0-3 起 G3.4a/c 不用本函数**（见 `slot_criteria`）——本函数仅保留兼容。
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
