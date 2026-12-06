#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
term_table_diff.py — 术语表变更影响面（P0-6，黄道独立门禁）

给定旧/新术语表 + 含 章节/ch##/draft.md 的工作根，输出「受影响章列表」。
依赖图与正文出现位置**复用** check_cross_chapter.py 的
`parse_dependency_frontmatter` / `dependency_closure` / `strip_code` / `load_chapters`，
不在本脚本另造一套判据（PK-PROP-01：同源谓词单点实现）。

C-4 分道：
  · 标准写法列词形/权重变化（新增/删除/改名）⇒ 定义性红道，须人工签字（--signoff）；
  · 只改允许别名/禁用写法列 ⇒ 表述性黄道，无需签字。

红线：只做「发现与建议」，**禁止自动改写正文**——脚本零写调用，并以
TT-4 前后哈希自证 draft 未被改写（不是口头声明）。

用法：
  python3 scripts/term_table_diff.py \\
      --old <旧术语表.md> --new <新术语表.md> \\
      --work-root <WORK_ROOT> --writer <member> [--signoff <name>] [--json]

判据 id（报告标记 [PASS]/[FAIL]）：
  TT-1 术语表写者归属：writer 必须是 team-lead（V-15）
  TT-2 C-4 变更分道：定义性变更缺 --signoff ⇒ FAIL；表述性变更 PASS
  TT-3 受影响章传播：列出使用变更术语的章（V-16；无人使用 ⇒ 空集）
  TT-4 只读红线：draft 前后哈希一致（自证未改写正文）

退出码：0 全 PASS / 1 任一判据 FAIL / 2 输入或依赖不可用（fail-closed）。
读端走 _common.read_text 三态契约：读不出 ⇒ ReadError ⇒ exit 2，绝不降级为空表放行。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ReadError, read_text  # noqa: E402
import check_cross_chapter as ccc  # noqa: E402  依赖图 SSOT 复用

PKG_ROOT = Path(__file__).resolve().parent.parent
OWNERSHIP = PKG_ROOT / "references" / "path-ownership.md"
TEAM_LEAD = "smart-textbook-team-team-lead"
RE_INSTANCE_SUFFIX = re.compile(r"-\d+$")


def normalize_member(name: str) -> str:
    n = (name or "").strip()
    return RE_INSTANCE_SUFFIX.sub("", n) if n else ""


def parse_term_table_text(text: str) -> list[dict]:
    """解析术语表「标准写法/允许别名/禁用写法」三列——格式与 _profile_loader 一致。

    术语表格式 SSOT = references/terminology-table.example.md §2；
    此处只读指定路径（不是 work_root+discipline 的三级查找），故本地解析。
    """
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


def owner_of_term_table(ownership_text: str) -> str | None:
    """从 path-ownership.md 解析 学科标准/术语表.md 的唯一归属者。"""
    for line in ownership_text.splitlines():
        if "学科标准/术语表.md" not in line:
            continue
        m = re.search(r"\|\s*([^|]+?)\s*\|\s*写一次", line)
        if m:
            raw = re.sub(r"\*\*|（`.*?`）|（.*?）", "", m.group(1))
            return normalize_member(raw)
    return None


def diff_tables(old: list[dict], new: list[dict]) -> dict:
    """返回 {definitional: [...], expressive: [...], changed_terms: [...]}。"""
    old_map = {r["std"]: r for r in old}
    new_map = {r["std"]: r for r in new}
    added = sorted(set(new_map) - set(old_map))
    removed = sorted(set(old_map) - set(new_map))
    definitional = [f"新增标准写法「{s}」" for s in added] + \
                   [f"删除/改名标准写法「{s}」" for s in removed]
    expressive: list[str] = []
    for std in sorted(set(old_map) & set(new_map)):
        o, n = old_map[std], new_map[std]
        if set(o["aliases"]) != set(n["aliases"]):
            expressive.append(f"「{std}」允许别名变更")
        if set(o["forbidden"]) != set(n["forbidden"]):
            expressive.append(f"「{std}」禁用写法变更")
    changed_terms = sorted(set(added) | set(removed) | {
        s for s in set(old_map) & set(new_map)
        if set(old_map[s]["aliases"]) != set(new_map[s]["aliases"])
        or set(old_map[s]["forbidden"]) != set(new_map[s]["forbidden"])
    })
    return {"definitional": definitional, "expressive": expressive,
            "changed_terms": changed_terms}


def affected_chapters(chapters: dict[str, str], changed: list[str]) -> list[str]:
    """复用 check_cross_chapter 的正文剥离 + 依赖图，报出实际使用变更术语的章。

    「使用」定义：正文出现（strip_code 后）或该章 exports/imports 声明了该术语。
    不做传递闭包（依赖闭包用于 check_cross_chapter --affected-from，不是本脚本的
    「恰好使用」判据）——防过度传播（V-16 负控制：无人使用 ⇒ 空集）。
    """
    if not changed:
        return []
    bodies = {ch: ccc.strip_code(text) for ch, text in chapters.items()}
    deps = {ch: ccc.parse_dependency_frontmatter(text) for ch, text in chapters.items()}
    hit: set[str] = set()
    for ch, body in bodies.items():
        for term in changed:
            if term and term in body:
                hit.add(ch)
                break
    for ch, d in deps.items():
        declared = set(d["exports"]) | {i["term"] for i in d["imports"]}
        if declared & set(changed):
            hit.add(ch)
    return sorted(hit)


def _draft_hashes(work_root: Path) -> dict[str, str]:
    """记录各章 draft 的 sha256（TT-4 只读自证）。"""
    out: dict[str, str] = {}
    for ch in sorted((work_root / "章节").glob("ch*")) if (work_root / "章节").is_dir() else []:
        d = ch / "draft.md"
        if d.is_file():
            out[str(d)] = hashlib.sha256(d.read_bytes()).hexdigest()
    return out


def check(old_path: str, new_path: str, work_root: str, writer: str,
          signoff: str | None = None) -> dict:
    before = _draft_hashes(Path(work_root))
    old_text = read_text(old_path)
    if old_text is None:
        return {"ok": False, "exit": 2, "error": f"旧术语表不存在：{old_path}"}
    new_text = read_text(new_path)
    if new_text is None:
        return {"ok": False, "exit": 2, "error": f"新术语表不存在：{new_path}"}
    own_text = read_text(OWNERSHIP)
    if own_text is None:
        return {"ok": False, "exit": 2, "error": f"归属表不存在：{OWNERSHIP}"}
    old_rows, new_rows = parse_term_table_text(old_text), parse_term_table_text(new_text)
    if not old_rows or not new_rows:
        return {"ok": False, "exit": 2,
                "error": "术语表无有效「标准写法」表格（判据未执行，不得当空变更放行）"}

    chapters = ccc.load_chapters(Path(work_root))
    if len(chapters) < 2:
        return {"ok": False, "exit": 2,
                "error": f"有效章节 {len(chapters)} 章（<2）——依赖图判据未执行，不得放行"}

    d = diff_tables(old_rows, new_rows)
    affected = affected_chapters(chapters, d["changed_terms"])

    # TT-1 归属（V-15）
    owner = owner_of_term_table(own_text)
    w = normalize_member(writer)
    t1 = bool(owner) and w == owner
    d1 = (f"写者 {w} == 术语表归属者 {owner}" if t1
          else f"越界：写者 {w} ≠ 术语表归属者 {owner or '未登记'}（V-15）")

    # TT-2 C-4 分道
    if d["definitional"]:
        t2 = bool(signoff and signoff.strip())
        d2 = ("定义性红道：" + "；".join(d["definitional"]) +
              (f"——人工签字「{signoff}」" if t2 else "——缺人工签字（--signoff），不得合入"))
    elif d["expressive"]:
        t2 = True
        d2 = "表述性黄道：" + "；".join(d["expressive"])
    else:
        t2 = True
        d2 = "术语表无变更"
    lane = "红道" if d["definitional"] else ("黄道" if d["expressive"] else "无变更")

    # TT-3 受影响章（V-16）
    t3 = True
    d3 = (f"变更 {len(d['changed_terms'])} 条术语，受影响章："
          + ("、".join(affected) if affected else "（无——无人使用，防过度传播）"))

    # TT-4 只读红线自证
    after = _draft_hashes(Path(work_root))
    t4 = before == after
    d4 = "draft 前后哈希一致（脚本零写调用，只发现与建议）" if t4 else "draft 被改写——违反只读红线"

    criteria = [
        {"id": "TT-1", "name": "术语表写者归属", "pass": t1, "level": "FAIL", "detail": d1},
        {"id": "TT-2", "name": "C-4 变更分道 + 签字", "pass": t2, "level": "FAIL", "detail": d2},
        {"id": "TT-3", "name": "受影响章传播（V-16）", "pass": t3, "level": "FAIL", "detail": d3},
        {"id": "TT-4", "name": "只读红线自证", "pass": t4, "level": "FAIL", "detail": d4},
    ]
    failed = [c for c in criteria if not c["pass"]]
    return {
        "ok": not failed,
        "exit": 1 if failed else 0,
        "criteria": criteria,
        "lane": lane,
        "changed_terms": d["changed_terms"],
        "affected_chapters": affected,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="术语表变更影响面（P0-6）")
    ap.add_argument("--old", required=True, help="旧术语表路径")
    ap.add_argument("--new", required=True, help="新术语表路径")
    ap.add_argument("--work-root", required=True, help="含 章节/ch##/draft.md 的工作根")
    ap.add_argument("--writer", required=True, help="声称修改术语表的成员 ID")
    ap.add_argument("--signoff", default=None, help="人工签字（定义性红道必填）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    try:
        rep = check(args.old, args.new, args.work_root, args.writer, args.signoff)
    except ReadError as e:
        sys.stderr.write(f"[term_table_diff] 输入读取失败（判据未执行）: {e}\n")
        return 2
    if "error" in rep:
        sys.stderr.write(f"[term_table_diff] {rep['error']}\n")
        return int(rep.get("exit", 2))

    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"术语表变更影响面：{args.old} → {args.new}")
        for c in rep["criteria"]:
            mark = "PASS" if c["pass"] else "FAIL"
            print(f"  [{mark}] {c['id']} {c['name']} — {c['detail']}")
        print(f"分道：{rep['lane']} | 受影响章："
              + ("、".join(rep["affected_chapters"]) if rep["affected_chapters"] else "（无）"))
        print(f"结论：{'全部通过' if rep['ok'] else '存在 FAIL 判据'}")
    return int(rep.get("exit", 2))


if __name__ == "__main__":
    sys.exit(main())
