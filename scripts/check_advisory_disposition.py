#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_advisory_disposition.py — ★P1-5 派单前 advisory 强制消费检查

病灶（方案 P1-5「触发原因」）：
  R1 报告 advisory-4 明确要求「15 项数据缺口 + 1 项 [待核实] 须按 H15 链路
  在 R2 前派检索回填」，**但 R2 任务包未派 gap-retrieval**，
  R2 的 196 秒里缺口回填为 **0**（17 条 `[待核实]` 全部原样保留）
  ⇒ R2 = 纯扩写，章节质量上限被检索覆盖率锁死。
  主理人未消费 advisory，**也无任何机制提示**。

修法（方案 P1-5 改动②）：
  **主理人派单前必须读台账；有未处置 advisory ⇒ 强制在派单指令中说明处置结论。**

本脚本把这条纪律**脚本化**（可机械判定）：
  · 有未处置 advisory ⇒ exit 1 + 打印待处置清单 + 派单指令模板；
  · 全部已处置 ⇒ exit 0；
  · `--phase` 指定下一轮次时，若该轮次是 R2/PRODUCE 且章内存在未回填
    缺口（`[待核实]` 标签）⇒ 追加提示「先派 gap-retrieval」
    （方案 P1-5 改动④：gate-retrieval 增一条）。

用法：
  python3 scripts/check_advisory_disposition.py --work-root $WORK_ROOT --chapter ch08
  python3 scripts/check_advisory_disposition.py --work-root $WORK_ROOT --chapter ch08 \\
      --phase PRODUCE-R2 --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _advisories as adv  # noqa: E402
from _common import ReadError, read_text  # noqa: E402 — 读端 SSOT

EXIT_OK = 0
EXIT_UNCONSUMED = 1
EXIT_USAGE = 2

#: 需要「先派 gap-retrieval」的轮次（方案 P1-5 改动④）
GAP_ROUNDS = ('R2', 'PRODUCE-R2', 'PRODUCE-R3', 'PRODUCE')

RE_PENDING_TAG = re.compile(r'\[待核实\]')


def _pending_gap_count(work_root: Path, chapter: str) -> int:
    """统计章内未回填缺口（`[待核实]` 标签数）。

    只扫正文区（draft*.md 与交付 md），不扫 review/ 下的报告
    （报告里提到 `[待核实]` 是**引用**缺口清单，不是新缺口）。
    """
    n = 0
    chapter_dir = work_root / '章节' / chapter
    if not chapter_dir.is_dir():
        return 0
    for f in sorted(chapter_dir.glob('draft*.md')):
        # 走读端 SSOT（_common.read_text）：文件不存在=合法缺席；
        # 读不出（权限/非 UTF-8）⇒ 抛 ReadError，绝不降级为空串假绿。
        t = read_text(f)
        if t is None:
            continue
        n += len(RE_PENDING_TAG.findall(t))
    return n


def check(work_root: Path, chapter: str, phase: str = '') -> dict:
    """检查未处置 advisory。返回结论字典。

    读端纪律：台账/草稿读不出来（ReadError）⇒ 显式上抛，
    绝不降级成「无未处置 advisory」（那是假绿）。
    """
    work_root = Path(work_root)
    try:
        un = adv.unresolved(work_root, chapter)
    except ReadError:
        raise
    stats = adv.consumption_rate(work_root, chapter)

    gap_count = _pending_gap_count(work_root, chapter)
    gap_hint = ''
    if phase and any(k in phase.upper() for k in GAP_ROUNDS) and gap_count > 0:
        gap_hint = (
            f'⚠️ 【P1-5 gate-retrieval】下一轮次 {phase} 前，章内仍有 '
            f'{gap_count} 处 [待核实] 未回填 ⇒ 建议**先派 gap-retrieval**'
            '（否则本轮仍是纯扩写，缺口不减少）')

    return {
        'ok': not un,
        'verdict': 'PASS' if not un else 'UNCONSUMED',
        'chapter': chapter,
        'phase': phase or None,
        'unconsumed': un,
        'unconsumed_count': len(un),
        'stats': stats,
        'pending_gap_count': gap_count,
        'gap_hint': gap_hint,
        'ledger_path': str(adv.ledger_path(work_root, chapter)),
        'dispatch_template': _dispatch_template(chapter, un, gap_count),
    }


def _dispatch_template(chapter: str, un: list[dict], gap_count: int) -> str:
    """生成「派单指令必须说明的处置结论」模板。"""
    lines = ['', '【advisory 处置说明（派单指令必须包含）】']
    if not un:
        lines.append('- （无未处置 advisory）')
    else:
        for r in un:
            lines.append(f"- [{r.get('advisory_id')}] "
                         f"{r.get('source_report') or '(来源未记)'} "
                         f"{r.get('item') or ''} ⇒ 处置："
                         "☐ 已派 gap-retrieval　☐ 已采纳（说明）　☐ 已驳回（理由）")
    if gap_count:
        lines.append(f'- 章内 [待核实] 缺口 {gap_count} 处 ⇒ '
                     '本轮派单请明确 gap-retrieval 是否派发')
    return '\n'.join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(
        description='派单前 advisory 强制消费检查（有未处置 ⇒ exit 1）')
    ap.add_argument('--work-root', required=True, help='WORK_ROOT 根目录')
    ap.add_argument('--chapter', required=True, help='章节号，如 ch08')
    ap.add_argument('--phase', default='', help='下一轮轮次（如 PRODUCE-R2）')
    ap.add_argument('--json', action='store_true', help='输出 JSON')
    args = ap.parse_args()

    res = check(Path(args.work_root).expanduser(), args.chapter, args.phase)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"advisory 台账：{res['ledger_path']}")
        st = res['stats']
        rate = 'N/A' if st['rate'] is None else f"{st['rate'] * 100:.1f}%"
        print(f"消费率：{st['consumed']}/{st['total']}（{rate}），"
              f"未处置 {st['unconsumed']} 条")
        if res['unconsumed']:
            print(f"\n⚠️ 有 {res['unconsumed_count']} 条未处置 advisory：")
            for r in res['unconsumed']:
                print(f"  · [{r.get('advisory_id')}] "
                      f"{r.get('source_report') or '(来源未记)'} "
                      f"{r.get('item') or ''}")
        if res['gap_hint']:
            print('\n' + res['gap_hint'])
        print(res['dispatch_template'])
        print('\n结论：' + ('全部已消费，可派单' if res['ok']
                           else '**存在未处置 advisory → 派单前必须说明处置结论**'))
    return EXIT_OK if res['ok'] else EXIT_UNCONSUMED


if __name__ == '__main__':
    sys.exit(main())
