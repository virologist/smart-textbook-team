#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_patch.py — 门禁 3.6：W6 微改通道 patch 边界（P0-3）

只做确定性结构校验，判 patch 是否越出「体积 / 标签 / 编号 / 术语」四类边界，
以及 patches/** 是否由非归属者写入。patch 内容的语义真实性由 author 确认
（红道）+ review-patch examiner 微审兜底，本脚本不代判、不改正文。

SSOT：
  · 标签行级口径 / 图位编号格式 = scripts/_gate_criteria.py（与节级自查同源）
  · 路径归属 = references/path-ownership.md（patches/{patch_id}.md → subject-writer）
  · C-3 保守默认 = skills/task-router/SKILL.md §1 W6 微改通道派工纪律

用法：
  python3 scripts/check_patch.py --patch <patches/xxx.md> --writer <member> \\
      [--term-table <术语表.md>] [--max-bytes N] [--json]

判据 id（报告标记 [PASS]/[FAIL]）：
  P3.6-1 体积上限：patch 字节数 ≤ --max-bytes（默认 4096）
  P3.6-2 标签边界：含 [实]/[估]/[引]/[待核实] 标签变更 ⇒ 升级；新增无标签数值句 ⇒ FAIL
  P3.6-3 编号边界：图位编号格式非法或编号变更 ⇒ 升级
  P3.6-4 术语边界：禁用写法出现 / 标准写法变更 ⇒ 升级（给了 --term-table 才判）
  P3.6-5 越界写入：--writer 非 patches/** 归属者 ⇒ FAIL

退出码：0 全 PASS / 1 任一判据 FAIL / 2 输入或依赖不可用（fail-closed）。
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
from _gate_criteria import (  # noqa: E402
    RE_DATA_TAG, RE_FIG_SLOT_LOOSE,
    find_untagged_data_lines, find_invalid_fig_slot_numbers,
)

PKG_ROOT = Path(__file__).resolve().parent.parent
OWNERSHIP = PKG_ROOT / "references" / "path-ownership.md"
DEFAULT_MAX_BYTES = 4096
ADDED_PREFIX = "+"
REMOVED_PREFIX = "-"
RE_OWNER_ROW = re.compile(r"^\|\s*`([^`]*patches/[^`]*)`\s*\|\s*([^|]+?)\s*\|")
RE_INSTANCE_SUFFIX = re.compile(r"-\d+$")


def normalize_member(name: str) -> str:
    """实例 ID（subject-writer-1）→ 规范角色 ID（subject-writer）。"""
    n = (name or "").strip()
    return RE_INSTANCE_SUFFIX.sub("", n) if n else ""


def parse_diff_lines(text: str) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """拆 (行号, 内容) → (新增行, 删除行)。

    `+` 开头 = 新增（排除 `+++` 头）；`-` 开头 = 删除（排除 `---` 头）；
    其余非空非注释行按新增处理（支持纯提案式 patch，不强制 diff 前缀）。
    """
    added: list[tuple[int, str]] = []
    removed: list[tuple[int, str]] = []
    for i, raw in enumerate(text.splitlines(), 1):
        if raw.startswith("+++") or raw.startswith("---"):
            continue
        if raw.startswith(ADDED_PREFIX):
            added.append((i, raw[1:]))
        elif raw.startswith(REMOVED_PREFIX):
            removed.append((i, raw[1:]))
        elif raw.strip() and not raw.strip().startswith("#"):
            added.append((i, raw))
    return added, removed


def owner_for_patch(ownership_text: str) -> str | None:
    """从 path-ownership.md 解析 patches/** 的唯一归属者；无登记返回 None。"""
    for line in ownership_text.splitlines():
        m = RE_OWNER_ROW.match(line.strip())
        if m:
            return normalize_member(re.sub(r"\*\*|（`.*?`）|（.*?）", "", m.group(2)))
    return None


def parse_term_table(text: str) -> list[dict]:
    """解析术语表（标准写法 / 允许别名 / 禁用写法 三列），与 _profile_loader 同形。"""
    m = re.search(r"\|[^\n]*标准写法[^\n]*\|\s*\n\|[^\n]*---[^\n]*\|\s*\n((?:\|[^\n]*\|\s*\n)+)", text)
    if not m:
        return []
    rows: list[dict] = []
    for line in m.group(1).splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3 or not cells[0]:
            continue
        split = lambda s: [x.strip() for x in re.split(r"[、，,]", s)
                           if x.strip() and x.strip() not in ("—", "-", "")]
        rows.append({"std": cells[0], "aliases": split(cells[1]), "forbidden": split(cells[2])})
    return rows


def check(patch_path: str, writer: str, max_bytes: int = DEFAULT_MAX_BYTES,
          term_table_path: str | None = None) -> dict:
    """返回 {ok, exit, criteria}；输入/依赖不可用返回 {ok:False, exit:2, error}。"""
    text = read_text(patch_path)
    if text is None:
        return {"ok": False, "exit": 2, "error": f"patch 不存在：{patch_path}"}
    own_text = read_text(OWNERSHIP)
    if own_text is None:
        return {"ok": False, "exit": 2, "error": f"归属表不存在：{OWNERSHIP}"}

    added, removed = parse_diff_lines(text)

    # P3.6-1 体积
    size = len(text.encode("utf-8"))
    p1 = size <= max_bytes
    d1 = f"patch {size} 字节 / 上限 {max_bytes} 字节"

    # P3.6-2 标签边界：标签变更 ⇒ 升级；新增无标签数值句 ⇒ FAIL
    tag_changes: list[str] = []
    for kind, rows in (("新增", added), ("删除", removed)):
        for ln, content in rows:
            if RE_DATA_TAG.search(content):
                tag_changes.append(f"行{ln} {kind}含数据标签：{content.strip()[:40]}")
    added_body = "\n".join(c for _, c in added)
    untagged = find_untagged_data_lines(added_body, [])
    untagged_detail = [f"新增行{added[i - 1][0]} 数值陈述无标签" for i in untagged
                       if 1 <= i <= len(added)]
    p2 = not tag_changes and not untagged_detail
    if tag_changes:
        d2 = "升级（标签变更，禁微改）：" + "；".join(tag_changes)
    elif untagged_detail:
        d2 = "新增无标签数值句：" + "；".join(untagged_detail)
    else:
        d2 = "无标签变更、无新增无标签数值句"

    # P3.6-3 编号边界：格式非法 / 编号变更 ⇒ 升级
    combined = added_body + "\n" + "\n".join(c for _, c in removed)
    bad_slots = find_invalid_fig_slot_numbers(combined)
    add_slots = set(RE_FIG_SLOT_LOOSE.findall(added_body))
    rem_slots = set(RE_FIG_SLOT_LOOSE.findall("\n".join(c for _, c in removed)))
    num_changed = bool(add_slots ^ rem_slots)
    p3 = not bad_slots and not num_changed
    if num_changed or bad_slots:
        d3 = "升级（图位编号变更/格式非法）：" + (
            f"格式非法 {bad_slots}；" if bad_slots else "") + (
            f"新增={sorted(add_slots)} 删除={sorted(rem_slots)}" if num_changed else "")
    else:
        d3 = "图位编号未变更且格式合法"

    # P3.6-4 术语边界（给 --term-table 才判）：禁用写法 / 标准写法变更 ⇒ 升级
    p4, d4 = True, "未提供 --term-table，术语边界 N/A（人工核）"
    if term_table_path:
        tt_text = read_text(term_table_path)
        if tt_text is None:
            return {"ok": False, "exit": 2, "error": f"术语表不存在：{term_table_path}"}
        rows = parse_term_table(tt_text)
        problems: list[str] = []
        for row in rows:
            for fb in row["forbidden"]:
                for ln, content in added:
                    if fb in content:
                        problems.append(f"新增行{ln} 含禁用写法「{fb}」")
            rem_stds = {row["std"] for _, c in removed if row["std"] in c}
            add_stds = {row["std"] for _, c in added if row["std"] in c}
            if rem_stds - add_stds:
                problems.append(f"标准写法变更：删除 {sorted(rem_stds - add_stds)}")
        p4 = not problems
        d4 = "升级（术语边界）：" + "；".join(problems) if problems else "无禁用写法、标准写法未变"

    # P3.6-5 越界写入：writer 非 patches/** 归属者 ⇒ FAIL
    owner = owner_for_patch(own_text)
    w = normalize_member(writer)
    p5 = bool(owner) and w == owner
    d5 = (f"写者 {w} == patches 归属者 {owner}" if p5
          else f"越界：写者 {w} ≠ patches 归属者 {owner or '未登记'}")

    criteria = [
        {"id": "P3.6-1", "name": "patch 体积上限", "pass": p1, "level": "FAIL", "detail": d1},
        {"id": "P3.6-2", "name": "标签边界（变更即升级）", "pass": p2, "level": "FAIL", "detail": d2},
        {"id": "P3.6-3", "name": "编号边界（变更即升级）", "pass": p3, "level": "FAIL", "detail": d3},
        {"id": "P3.6-4", "name": "术语边界（变更即升级）", "pass": p4, "level": "FAIL", "detail": d4},
        {"id": "P3.6-5", "name": "patches/** 越界写入", "pass": p5, "level": "FAIL", "detail": d5},
    ]
    failed = [c for c in criteria if not c["pass"]]
    return {"ok": not failed, "exit": 1 if failed else 0, "criteria": criteria}


def main() -> int:
    ap = argparse.ArgumentParser(description="门禁 3.6 W6 patch 边界")
    ap.add_argument("--patch", required=True, help="patch 文件路径")
    ap.add_argument("--writer", required=True, help="patch 写者成员 ID（越界判定用）")
    ap.add_argument("--term-table", default=None, help="术语表路径（给了才判术语边界）")
    ap.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES, help="patch 体积上限")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    try:
        rep = check(args.patch, args.writer, args.max_bytes, args.term_table)
    except ReadError as e:
        sys.stderr.write(f"[check_patch] 输入读取失败（判据未执行）: {e}\n")
        return 2
    if "error" in rep:
        sys.stderr.write(f"[check_patch] {rep['error']}\n")
        return int(rep.get("exit", 2))

    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"门禁 3.6 patch 边界检查：{args.patch}")
        for c in rep["criteria"]:
            mark = "PASS" if c["pass"] else "FAIL"
            print(f"  [{mark}] {c['id']} {c['name']} — {c['detail']}")
        print(f"结论：{'全部通过' if rep['ok'] else '存在 FAIL 判据（升级重写）'}")
    return int(rep.get("exit", 2))


if __name__ == "__main__":
    sys.exit(main())
