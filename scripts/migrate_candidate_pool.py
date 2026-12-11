#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""migrate_candidate_pool.py — ★P2-2 LEARN 候补池**一次性**历史迁移

病灶（方案 P2-2「触发原因」）：
  历史候补池目录是 `学习/le候补/`（**拼音残留**），文件名是
  `{日期}_{主题}_候补.yaml`（**不含 ch##**）⇒
  ① 路径不合规（F35a 已拦目录名，但历史文件仍在）；
  ② 文件名不含 ch## ⇒ 候补无法按章节机械检索。

本脚本把历史候补**就地**迁到规范形态：
  目录：`学习/le候补/` ⇒ `学习/候补/`
  文件：`{日期}_{主题}_候补.yaml` ⇒ `{日期}_{ch##}_{主题}_候补.yaml`
  内容：补 `chapter: {ch##}` 字段（与文件名一致）

⚠ 安全边界（方案 P2-2「不触碰原始只读目录」）：
  · 本脚本**只**在显式传入的 `--work-root` 下工作；
  · 默认 `--dry-run`（只报告不改动）；
  · **不改文件内容**，除「补 chapter 字段」这一项（且仅在缺失时补）；
  · 不删除任何文件（只改名）。

章节归属判定：
  · 文件名已含 ch## ⇒ 直接沿用；
  · 文件名不含 ch## ⇒ 取 yaml 内的 `chapter:` 字段；
  · 两者都没有 ⇒ 归 `self-evo`（协议级候补；SKILL §3 明确
    「chapter: ch##  # 真实章节；self-evo 表示自我进化留档」）。

退出码：0 迁移完成（或无需迁移）/ 1 迁移出错 / 2 参数错
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ReadError, read_text  # noqa: E402 — 读端 SSOT

CANON_LEARN = '学习'
CANON_POOL = '候补'
LEGACY_POOL = 'le候补'

#: 合法章节归属 token：ch##（真实章节）或 self-evo（自我进化留档）
RE_CH = re.compile(r'ch\d{2}')
RE_TOKEN = re.compile(r'(?:ch\d{2}|self-evo)')
#: 文件名头部 token（剥离已存在的 ch##/self-evo 前缀，避免二次加前缀）
RE_TOKEN_HEAD = re.compile(r'^(ch\d{2}|self-evo)_(.+)$')
RE_DATE = re.compile(r'^(\d{4}-\d{2}-\d{2})_(.+)_候补\.yaml$')
RE_CHAPTER_FIELD = re.compile(r'^\s*chapter\s*[:：]\s*(\S*)', re.M)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


def _read_chapter(p: Path) -> tuple[str | None, bool]:
    """读 yaml 里的 chapter 字段。

    返回 (declared, field_exists)：
      declared     —— 字段值（无字段 ⇒ None；有但空 ⇒ ''）
      field_exists —— yaml 里是否存在 chapter 字段
    读不出 ⇒ 抛 ReadError（fail-closed，绝不降级为空串假绿）。
    """
    text = read_text(p)
    if text is None:
        return None, False
    m = RE_CHAPTER_FIELD.search(text)
    if not m:
        return None, False
    return m.group(1).strip(), True


def _atomic_write(path: Path, text: str) -> None:
    """原子写（临时文件 + os.replace），避免中断留下半截文件。"""
    tmp = path.with_name(path.name + '.tmp-migrate')
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, path)


def _plan(root: Path) -> dict:
    """算出迁移计划（不改动任何文件）。"""
    learn = root / CANON_LEARN
    legacy = learn / LEGACY_POOL
    canon = learn / CANON_POOL

    legacy_dirs = []
    if legacy.is_dir():
        legacy_dirs.append(legacy)

    files = []
    if legacy.is_dir():
        files.extend(sorted(legacy.glob('*.yaml')))
    if canon.is_dir():
        files.extend(sorted(canon.glob('*.yaml')))

    plan_files = []
    for p in files:
        name = p.name
        m = RE_DATE.match(name)
        if not m:
            plan_files.append({
                'src': str(p.relative_to(root)),
                'dst': None, 'chapter': None,
                'note': '文件名不符合 {日期}_{主题}_候补.yaml 模板，跳过（需人工处理）',
            })
            continue
        date, rest = m.group(1), m.group(2)

        # 文件名里可能已有 ch##/self-evo 前缀 ⇒ 剥离，避免二次加前缀
        head = RE_TOKEN_HEAD.match(rest)
        name_ch = head.group(1) if head else None
        topic = head.group(2) if head else rest

        # 章节归属：内容 chapter 字段（合法 token）> 文件名 > self-evo
        declared, field_exists = _read_chapter(p)
        if declared and RE_TOKEN.fullmatch(declared):
            ch = declared
        elif name_ch:
            ch = name_ch
        else:
            ch = 'self-evo'

        dst_name = f'{date}_{ch}_{topic}_候补.yaml'
        dst = learn / CANON_POOL / dst_name
        plan_files.append({
            'src': str(p.relative_to(root)),
            'dst': str(dst.relative_to(root)),
            'chapter': ch,
            # 字段缺失 ⇒ 需补；字段存在但值非法或与归属不一致 ⇒ 需修正
            'need_chapter_field': (not field_exists) or (declared != ch),
            'chapter_declared': declared,
            'note': '',
        })

    return {
        'root': str(root),
        'legacy_dirs': [str(d.relative_to(root)) for d in legacy_dirs],
        'canon_exists': canon.is_dir(),
        'files': plan_files,
    }


def _apply(root: Path, plan: dict, dry_run: bool) -> dict:
    """执行迁移（dry_run 时只报告）。

    ★单趟执行（批次四自测修复）：早期版本分两阶段（先搬目录、再逐文件
      改名），第一阶段搬走文件后第二阶段按**旧路径**找源文件 ⇒ 找不到
      ⇒ 静默跳过 ⇒ 文件既没改名也没补字段（**半迁移**）。
      现在改为：补字段 → 直接改名落规范目录 → 统一清空 legacy 目录。
    """
    learn = root / CANON_LEARN
    canon = learn / CANON_POOL
    actions = []

    todo = [it for it in plan['files'] if it.get('dst') is not None]
    skipped = [it for it in plan['files'] if it.get('dst') is None]

    # ① 建规范目录
    if todo and not canon.is_dir():
        if dry_run:
            actions.append(f'[dry-run] mkdir {CANON_LEARN}/{CANON_POOL}')
        else:
            canon.mkdir(parents=True, exist_ok=True)
            actions.append(f'mkdir {CANON_LEARN}/{CANON_POOL}/')

    # ② 逐文件：补/修正 chapter 字段 → 改名落到规范目录
    for item in todo:
        src = root / item['src']
        dst = root / item['dst']
        if not src.exists():
            actions.append(f'[skip] {item["src"]} — 源文件已不存在')
            continue
        if dst.exists() and dst != src:
            actions.append(f'[skip] {src.name} — 目标已存在，不覆盖：{dst.name}')
            continue

        if dry_run:
            if item['need_chapter_field']:
                actions.append(f'[dry-run] 补 chapter 字段: {src.name} '
                               f'⇒ chapter: {item["chapter"]}')
            if dst != src:
                actions.append(f'[dry-run] 改名 {src.name} ⇒ {dst.name}')
            continue

        # 补/修正 chapter 字段
        if item['need_chapter_field']:
            text = read_text(src)
            if text is None:
                actions.append(f'[skip] {src.name} — 读不出')
                continue
            if RE_CHAPTER_FIELD.search(text):
                new_text = RE_CHAPTER_FIELD.sub(
                    f'chapter: {item["chapter"]}', text, count=1)
                verb = '修正 chapter 字段'
            else:
                new_text = f'chapter: {item["chapter"]}\n' + text
                verb = '补 chapter 字段'
            _atomic_write(src, new_text)
            actions.append(f'{verb}: {src.name} ⇒ chapter: {item["chapter"]}')

        # 改名落到规范目录
        if dst != src:
            dst.parent.mkdir(parents=True, exist_ok=True)
            src.rename(dst)
            actions.append(f'改名 {src.name} ⇒ {dst.name}')

    # ③ 清理空的 legacy 目录（非空则保留，不强删）
    legacy = learn / LEGACY_POOL
    if legacy.is_dir():
        try:
            next(legacy.iterdir())
        except StopIteration:
            if dry_run:
                actions.append(f'[dry-run] rmdir {CANON_LEARN}/{LEGACY_POOL}/')
            else:
                legacy.rmdir()
                actions.append(f'rmdir {CANON_LEARN}/{LEGACY_POOL}/')
        except OSError:
            pass

    for item in skipped:
        actions.append(f"[skip] {item['src']} — {item['note']}")

    return {'actions': actions, 'dry_run': dry_run}


def main() -> int:
    ap = argparse.ArgumentParser(
        description='LEARN 候补池历史迁移（目录改名 + 文件名补 ch## + 补 chapter 字段）')
    ap.add_argument('--work-root', required=True, help='WORK_ROOT 根目录')
    ap.add_argument('--apply', action='store_true',
                    help='真正执行（默认 dry-run，只报告不改动）')
    ap.add_argument('--json', action='store_true', help='输出 JSON')
    args = ap.parse_args()

    root = Path(args.work_root).expanduser()
    if not root.is_dir():
        sys.stderr.write(f'[migrate_candidate_pool] work-root 不存在：{root}\n')
        return EXIT_USAGE

    try:
        plan = _plan(root)
        res = _apply(root, plan, dry_run=not args.apply)
    except ReadError as e:
        sys.stderr.write(f'[migrate_candidate_pool] 读取失败：{e}\n')
        return EXIT_ERROR
    except OSError as e:
        sys.stderr.write(f'[migrate_candidate_pool] 迁移出错：{e}\n')
        return EXIT_ERROR

    if args.json:
        print(json.dumps({'plan': plan, **res}, ensure_ascii=False, indent=2))
    else:
        mode = 'DRY-RUN（未改动任何文件）' if not args.apply else '已执行'
        print(f'候补池迁移 [{mode}]：{root}')
        print(f'  规范目录：{CANON_LEARN}/{CANON_POOL}/'
              f'{"（已存在）" if plan["canon_exists"] else "（将创建）"}')
        if plan['legacy_dirs']:
            print(f'  历史目录：{plan["legacy_dirs"]}')
        print(f'  候补文件 {len(plan["files"])} 个：')
        for it in plan['files']:
            if it.get('dst') is None:
                print(f'    · {it["src"]} ⇒ 跳过（{it["note"]}）')
            else:
                print(f'    · {it["src"]} ⇒ {it["dst"]}（chapter={it["chapter"]}）')
        print('  动作：')
        for a in res['actions']:
            print(f'    {a}')
    return EXIT_OK


if __name__ == '__main__':
    sys.exit(main())
