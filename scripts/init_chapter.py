#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""init_chapter.py — ★P1-3 章节初始化「双工件」一条命令完成

病灶（方案 P1-3「触发原因」③）：
  黑板（`运行态/workflow-state.yaml`）由主理人**手工补建**——
  e2e-before 黑板里的自白原文：
    「人工补救备注: 专家团无任何 Phase 声明创建本文件,
      由主理人在 ch08-SPECIFY 后手工补建」
  ⇒ 手工路径必然带来「键名漂移 / 段缺失 / 格式不一致」（实测 artifacts
  键名 before=`draft` → p1=`draft_r1`，正是手工 patch 的产物）。

修法（方案 P1-3 改动⑤「初始化强制化」）：
  team-lead 的「初始化双工件」从「必做」改为「由本脚本一条命令完成」，
  消除手工补建路径。产物：
    ① `运行态/workflow-state.yaml`（黑板，固定骨架 + 固定 artifacts 键名）
    ② `运行态/progress.md`（进度表骨架）

用法：
  python3 scripts/init_chapter.py --work-root $WORK_ROOT --chapter ch08 \
      --textbook 禽病学 --phase SPECIFY
  python3 scripts/init_chapter.py --work-root $WORK_ROOT --chapter ch08 --dry-run
  python3 scripts/init_chapter.py --work-root $WORK_ROOT --chapter ch08 --force
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _blackboard as bb  # noqa: E402

EXIT_OK = 0
EXIT_EXISTS = 5
EXIT_BAD_ARGS = 2

#: 默认预算（与 harness §2 的默认口径一致）
DEFAULT_TOKENS_LIMIT = 80000
DEFAULT_TURNS_LIMIT = 200
DEFAULT_TOKENS_PER_PHASE = {
    'SPECIFY': 8000, 'RETRIEVE': 16000, 'PRODUCE': 12000, 'VERIFY': 10000,
}


def build_blackboard(chapter: str, textbook: str, phase: str,
                     trace_ref: str = '运行态/trace.jsonl') -> dict:
    """构造黑板骨架（**固定** artifacts 键名，版本信息进值不进键）。"""
    return {
        'chapter': chapter,
        'textbook': textbook,
        'phase': phase,
        # 固定键名；空值用 None（键在、值待填）——键名缺失是漂移的主因
        'artifacts': {
            'design': None,
            'retrieval': None,
            'draft': None,
            'review': None,
            'figures': None,
            'assessment': None,
        },
        'gates': {'gate1': 'pending', 'gate2': 'pending', 'gate3': 'pending'},
        'blocking_open': [],
        'retries': {f'{chapter}-{phase}': 0},
        'budget': {
            'turns_used': 0,
            'turns_limit': DEFAULT_TURNS_LIMIT,
            'tokens_used': 0,
            'tokens_limit': DEFAULT_TOKENS_LIMIT,
            'tokens_per_phase': dict(DEFAULT_TOKENS_PER_PHASE),
        },
        'circuit': 'CLOSED',
        'trace_ref': trace_ref,
    }


def build_progress(chapter: str, textbook: str, phase: str) -> str:
    ts = datetime.now(timezone.utc).isoformat(timespec='seconds')
    return (
        f'# Progress · {chapter}\n\n'
        f'> 章节: {chapter} ｜ 教材: {textbook} ｜ 初始化: {ts}\n'
        f'> 续跑方式: `python3 scripts/progress.py --work-root $WORK_ROOT show`\n'
        f'>           再 `team-lead: spawn 成员 -task_id={chapter}-<NEXT_PHASE>-state=resume`\n'
        f'> 初始化: 由 scripts/init_chapter.py 生成（★P1-3，取代手工补建）\n\n'
        '## 阶段进度\n\n'
        '| Phase | 状态 | 摘要 | 时间 |\n'
        '|-------|------|------|------|\n'
        f'| {phase} | ACTIVE | 章节初始化 | {ts} |\n\n'
        '## 阻塞清单 (H15 缺口)\n\n（暂无）\n\n'
        '## 下次恢复\n\n'
        '```\n'
        'spawn smart-textbook-team-team-lead\n'
        '  → Phase A 续读此 progress.md\n'
        '  → 进入下一个 phase\n'
        '```\n'
    )


def init_chapter(work_root: Path, chapter: str, textbook: str, phase: str,
                 force: bool = False, dry_run: bool = False) -> dict:
    """初始化双工件。返回结果字典。"""
    work_root = Path(work_root)
    bb_path = bb.blackboard_path(work_root)
    pg_path = work_root / '运行态' / 'progress.md'

    created, skipped = [], []
    if bb_path.exists() and not force:
        skipped.append(str(bb_path))
    else:
        if not dry_run:
            bb.save_blackboard(work_root, build_blackboard(chapter, textbook, phase))
        created.append(str(bb_path))

    if pg_path.exists() and not force:
        skipped.append(str(pg_path))
    else:
        if not dry_run:
            pg_path.parent.mkdir(parents=True, exist_ok=True)
            pg_path.write_text(build_progress(chapter, textbook, phase),
                               encoding='utf-8')
        created.append(str(pg_path))

    return {'created': created, 'skipped': skipped, 'dry_run': dry_run,
            'chapter': chapter, 'phase': phase, 'textbook': textbook}


def main() -> int:
    ap = argparse.ArgumentParser(
        description='初始化章节「双工件」（黑板 + progress），取代手工补建')
    ap.add_argument('--work-root', required=True, help='WORK_ROOT 根目录')
    ap.add_argument('--chapter', required=True, help='章节号，如 ch08')
    ap.add_argument('--textbook', default='教材', help='教材名')
    ap.add_argument('--phase', default='SPECIFY', help='起始相位')
    ap.add_argument('--force', action='store_true', help='覆盖已存在的工件')
    ap.add_argument('--dry-run', action='store_true', help='只报告不落盘')
    args = ap.parse_args()

    if not args.chapter.strip():
        print('[ERROR] --chapter 不能为空', file=sys.stderr)
        return EXIT_BAD_ARGS

    res = init_chapter(Path(args.work_root).expanduser(), args.chapter.strip(),
                       args.textbook, args.phase.strip(),
                       force=args.force, dry_run=args.dry_run)
    for c in res['created']:
        print(f"[OK] {'(dry-run) ' if res['dry_run'] else ''}已创建 {c}")
    for s in res['skipped']:
        print(f'[SKIP] 已存在，未覆盖 {s}（--force 可强制覆盖）')
    print(f"INIT_CHAPTER={res['chapter']} PHASE={res['phase']}")
    return EXIT_OK


if __name__ == '__main__':
    sys.exit(main())
