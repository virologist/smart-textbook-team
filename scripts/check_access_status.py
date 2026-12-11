#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_access_status.py — 引用访问状态门禁（P0-2）

SSOT：references/access-status.md（A1–A5 五级、受限原因表、C-2「全部受限」默认）。

只做确定性结构校验：读 draft.md 的 A 级标注、溯源表与书末「受限文献清单」，
核「声明与证据是否一致 + A4 是否履行登记义务 + A4/A5 是否机械可分」。
引用语义真实性由 citation-verify 三要素 + 人工裁决兜底，本脚本不代判。

用法：
  python3 scripts/check_access_status.py --draft <draft.md> \\
      [--restricted-list <清单.md>] [--json]

判据 id（报告标记 [PASS]/[FAIL]）：
  AS-0 可判定性：draft 至少含一条 A 级标注（0 条 ⇒ FAIL，防 0/0 恒真假绿）
  AS-1 声明一致性：正文标注级别 == 溯源表登记级别（V-6，A4 升报 A1 立红）
  AS-2 A4 强制登记：受限文献清单字段齐全（V-7）
  AS-3 A4/A5 机械可分：工具未配置 ⇒ A5 阻塞；枚举内受限 ⇒ A4 不阻塞（V-8）
  AS-4 数值禁用：A4 承载数据断言 ⇒ FAIL；背景/结论引用 ⇒ PASS（V-9）

退出码：0 全部 PASS / 1 任一判据 FAIL / 2 输入或依赖不可用（fail-closed）。
读端走 _common.read_text 三态契约：读不出 ⇒ ReadError ⇒ exit 2，绝不降级为空串放行。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ReadError, read_text  # noqa: E402

# 正文 A 级标注：`[实·A1]` / `[引·A4]` / `[待核实·A5]` ...
# ★P0-1（2026-12-11）：A 级标记是**标签语法的一个子方言**（分隔符 + A1–A5），
#   不另立正则——由 SSOT 提供「标签类型 + 载荷」解析，此处只取 A 级载荷。
#   旧正则 `\[(实|估|引|待核实)·A([1-5])\]` 只认 `·` 分隔 + 精确 A 级格式，
#   真实稿若写 `[实：A1]`（冒号变体）会被漏掉 ⇒ A 级标注形同虚设。
from _label_syntax import LABEL_RE as _LABEL_RE  # noqa: E402 — scripts 同目录
RE_A_TAG = re.compile(r"\[(实|估|引|待核实)·A([1-5])\]")   # 兼容保留（旧调用点）


def iter_a_tags(text: str):
    """产出 (标签类型, A 级, 起始位置, 结束位置)——覆盖全部分隔符变体。"""
    for m in _LABEL_RE.finditer(text or ''):
        payload = m.group('payload') or ''
        mm = re.match(r'^A([1-5])$', payload.strip())
        if mm:
            yield m.group('type'), mm.group(1), m.start(), m.end()
# 标识符 token——与溯源表、受限文献清单同源
RE_ID = re.compile(r"((?:PMID|DOI|CNKI|ISBN)[:：][A-Za-z0-9./\-]+)")
RE_TABLE_ROW = re.compile(r"^\s*\|(.+)\|\s*$")
RE_HEADING = re.compile(r"^#{1,6}\s*(.*?)\s*$")

# SSOT §3 受限原因枚举；不入表者一律 A5（阻塞）
RESTRICTED_REASONS = {"付费墙", "机构订阅", "GISAID 条款", "中文库无全文", "版权限制"}
TOOL_UNAVAILABLE = {"工具不可用", "源不可达", "检索失败", "工具未配置", "未配置"}
REQUIRED_REGISTRY_FIELDS = ("受限原因", "可获取途径", "签字")
EMPTY_MARKS = {"", "—", "-", "N/A", "n/a"}


def section_lines(text: str, keyword: str) -> list[str] | None:
    """取首个标题含 keyword 的小节正文行；无此小节返回 None（≠ 空列表）。"""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        m = RE_HEADING.match(line)
        if m and keyword in m.group(1):
            start = i + 1
            break
    if start is None:
        return None
    out: list[str] = []
    for line in lines[start:]:
        if RE_HEADING.match(line):
            break
        out.append(line)
    return out


def parse_table(lines: list[str]) -> list[dict[str, str]]:
    """解析 markdown 表格 → 行字典；无表头/无数据行返回空列表。"""
    rows: list[dict[str, str]] = []
    header: list[str] | None = None
    for line in lines:
        m = RE_TABLE_ROW.match(line)
        if not m:
            continue
        cells = [c.strip() for c in m.group(1).split("|")]
        if header is None:
            header = cells
            continue
        if all(set(c) <= {"-", ":", " "} for c in cells):
            continue
        if len(cells) < len(header):
            cells += [""] * (len(header) - len(cells))
        rows.append(dict(zip(header, cells[:len(header)])))
    return rows


def _collect_declarations(text: str) -> list[dict]:
    """逐行抽 A 级标注 + 同行标识符（数据标签、级别、行号）。"""
    decls: list[dict] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        idm = RE_ID.search(line)
        rid = idm.group(1) if idm else ""
        # ★P0-1：改走 SSOT 解析（覆盖 `[实：A1]` / `[实·A1]` 等全部分隔符变体）
        for (tag, level, _st, _en) in iter_a_tags(line):
            decls.append({"line": lineno, "tag": tag,
                          "level": "A" + level, "id": rid})
    return decls


def _index_by_id(rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for row in rows:
        rid = (row.get("标识符") or "").strip()
        if rid:
            out[rid] = row
    return out


def check(draft_path: str, restricted_path: str | None = None) -> dict:
    """返回 {ok, exit, criteria}；输入/依赖不可用返回 {ok:False, exit:2, error}。"""
    text = read_text(draft_path)
    if text is None:
        return {"ok": False, "exit": 2, "error": f"draft 不存在：{draft_path}"}

    trace_lines = section_lines(text, "溯源表")
    if trace_lines is None:
        return {"ok": False, "exit": 2, "error": "draft 缺「溯源表」小节——判据未执行"}
    trace_rows = parse_table(trace_lines)
    if not trace_rows:
        return {"ok": False, "exit": 2, "error": "「溯源表」无数据行——判据未执行"}
    trace = _index_by_id(trace_rows)

    if restricted_path:
        rtext = read_text(restricted_path)
        if rtext is None:
            return {"ok": False, "exit": 2,
                    "error": f"受限文献清单不存在：{restricted_path}"}
        rlines = rtext.splitlines()
    else:
        rlines = section_lines(text, "受限文献清单") or []
    restricted = _index_by_id(parse_table(rlines))

    decls = _collect_declarations(text)

    # AS-0：可判定性（0 标注不作 100% 合格）
    as0 = bool(decls)
    detail0 = (f"检出 {len(decls)} 条 A 级标注" if as0
               else "draft 无任何 A 级标注——判据不成立（不是 100% 合格）")

    # AS-1：声明级别 vs 溯源表登记级别（V-6 升报立红）
    mismatch: list[str] = []
    for d in decls:
        rid = d["id"]
        if not rid:
            mismatch.append(f"行{d['line']} 标注无标识符，无法反查溯源表")
            continue
        row = trace.get(rid)
        if row is None:
            mismatch.append(f"行{d['line']} {rid} 未登记溯源表")
            continue
        recorded = (row.get("访问状态") or "").strip()
        if recorded != d["level"]:
            tag = "（A4 升报 A1，立红）" if d["level"] == "A1" and recorded == "A4" else ""
            mismatch.append(f"行{d['line']} {rid} 声明 {d['level']} ≠ 溯源 {recorded}{tag}")
    as1 = not mismatch
    detail1 = "正文标注与溯源表逐条一致" if as1 else "；".join(mismatch)

    # AS-2：A4 强制登记，五字段齐全（V-7）
    unregistered: list[str] = []
    for d in decls:
        if d["level"] != "A4":
            continue
        rid = d["id"]
        row = restricted.get(rid)
        if row is None:
            unregistered.append(f"{rid} 未进受限文献清单")
            continue
        for field in REQUIRED_REGISTRY_FIELDS:
            if (row.get(field) or "").strip() in EMPTY_MARKS:
                unregistered.append(f"{rid} 缺字段「{field}」")
    as2 = not unregistered
    detail2 = "A4 引用均已完整登记" if as2 else "；".join(unregistered)

    # AS-3：A4/A5 机械可分（V-8）——工具未配置禁降级 A4；A5 阻塞
    class_problems: list[str] = []
    blocking: list[str] = []
    for rid, row in trace.items():
        reason = (row.get("受限原因") or "").strip()
        level = (row.get("访问状态") or "").strip()
        if reason in TOOL_UNAVAILABLE:
            if level != "A5":
                class_problems.append(f"{rid} 原因「{reason}」须判 A5，实为 {level}")
            blocking.append(f"{rid}（A5 阻塞）")
        elif reason in RESTRICTED_REASONS:
            if level != "A4":
                class_problems.append(f"{rid} 原因「{reason}」须判 A4，实为 {level}")
        elif reason and level in ("A4", "A5"):
            class_problems.append(f"{rid} 受限原因「{reason}」不在 SSOT 枚举表")
    as3 = not class_problems and not blocking
    if blocking:
        detail3 = "阻塞：" + "；".join(blocking) + (
            (" 分类错误：" + "；".join(class_problems)) if class_problems else "")
    elif class_problems:
        detail3 = "；".join(class_problems)
    else:
        detail3 = "付费墙等枚举内受限判 A4 不阻塞；工具未配置一律 A5（本稿无 A5）"

    # AS-4：A4 不得承载数据断言（V-9）
    numeric_on_a4: list[str] = []
    for d in decls:
        if d["level"] == "A4" and d["tag"] in ("实", "估"):
            numeric_on_a4.append(
                f"行{d['line']} {d['id']} 用 [{d['tag']}·A4] 承载数据断言——数值未核")
    as4 = not numeric_on_a4
    detail4 = ("A4 引用仅作背景/结论引用" if as4 else "；".join(numeric_on_a4))

    criteria = [
        {"id": "AS-0", "name": "可判定性（至少一条 A 级标注）", "pass": as0,
         "level": "FAIL", "detail": detail0},
        {"id": "AS-1", "name": "声明级别 == 溯源表级别", "pass": as1,
         "level": "FAIL", "detail": detail1},
        {"id": "AS-2", "name": "A4 强制登记（清单字段齐全）", "pass": as2,
         "level": "FAIL", "detail": detail2},
        {"id": "AS-3", "name": "A4/A5 机械可分（A5 阻塞）", "pass": as3,
         "level": "FAIL", "detail": detail3},
        {"id": "AS-4", "name": "A4 不承载数据断言", "pass": as4,
         "level": "FAIL", "detail": detail4},
    ]
    failed = [c for c in criteria if not c["pass"]]
    return {"ok": not failed, "exit": 1 if failed else 0, "criteria": criteria}


def main() -> int:
    ap = argparse.ArgumentParser(description="引用访问状态门禁（A1–A5）")
    ap.add_argument("--draft", required=True, help="draft.md 路径")
    ap.add_argument("--restricted-list", default=None,
                    help="书末受限文献清单路径（缺省读 draft 内同名小节）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    try:
        rep = check(args.draft, args.restricted_list)
    except ReadError as e:
        sys.stderr.write(f"[check_access_status] 输入读取失败（判据未执行）: {e}\n")
        return 2
    if "error" in rep:
        sys.stderr.write(f"[check_access_status] {rep['error']}\n")
        return int(rep.get("exit", 2))

    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"引用访问状态检查：{args.draft}")
        for c in rep["criteria"]:
            mark = "PASS" if c["pass"] else "FAIL"
            print(f"  [{mark}] {c['id']} {c['name']} — {c['detail']}")
        print(f"结论：{'全部通过' if rep['ok'] else '存在 FAIL 判据'}")
    return int(rep.get("exit", 2))


if __name__ == "__main__":
    sys.exit(main())
