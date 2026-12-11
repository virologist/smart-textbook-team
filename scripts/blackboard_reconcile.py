#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""blackboard_reconcile.py — ★P1-3 黑板/trace 对账（fail-closed）

病灶（方案 P1-3「触发原因」④）：
  黑板 `tokens_used=8000` vs trace 实际 64300（**8 倍差**），
  p1 黑板 `tokens_used=0` vs trace 23208（**完全没记**）
  ⇒ 黑板与 trace **双源打架**。主理人读黑板做预算裁决 ⇒ 裁决依据失真。

对账三面（方案 P1-3 改动④）：
  ① **tokens**：黑板 `budget.tokens_used` vs trace 累加（tokens_in+out）；
  ② **gates**：黑板 `gates` vs `运行态/gate-verdicts.jsonl`；
  ③ **phase**：黑板 `phase` vs `运行态/progress.md`。

⚠ **fail-closed**：任一面不一致 ⇒ exit 1（不允许「差一点点」当通过）。
   差异明细全部打印（可审计），但**不自动修**——黑板是主理人的裁决位，
   脚本无权代填（与 wave_verdict 同一纪律）。

用法：
  python3 scripts/blackboard_reconcile.py --work-root $WORK_ROOT
  python3 scripts/blackboard_reconcile.py --work-root $WORK_ROOT --json
  python3 scripts/blackboard_reconcile.py --work-root $WORK_ROOT --chapter ch08
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _blackboard as bb  # noqa: E402
from _common import ReadError, read_text  # noqa: E402 — 读端 SSOT

EXIT_OK = 0
EXIT_MISMATCH = 1
EXIT_NO_BLACKBOARD = 4

#: tokens 允许的绝对误差（trace 累加是权威口径，黑板只允许滞后于它——
#: 因为主理人可能还没来得及 patch；但**不能超前**——超前意味着编造）
TOKENS_TOLERANCE = 0

GATE_VERDICTS_REL = '运行态/gate-verdicts.jsonl'
PROGRESS_REL = '运行态/progress.md'


# ── 读端 ──────────────────────────────────────────────────────────────


def _trace_records(work_root: Path) -> tuple[list[dict], int]:
    from trace_schema import read_trace_lines  # SSOT 共享读端
    p = work_root / '运行态' / 'trace.jsonl'
    if not p.is_file():
        return [], 0
    recs, bad = read_trace_lines(p)
    if not recs and bad:
        # 全是坏行 ⇒ trace 内容不可信 ⇒ 升级为 ReadError（不得当 0 条放行）
        raise ReadError(f"{p}：{bad} 条坏行且无合法记录——trace 不可信")
    return [r for r in recs if isinstance(r, dict)], bad


def _trace_tokens(records: list[dict]) -> tuple[int, int]:
    """trace 累加 tokens。返回 (总额, 其中 estimated 部分)。"""
    total = est = 0
    for r in records:
        v = int(r.get('tokens_in') or 0) + int(r.get('tokens_out') or 0)
        total += v
        if r.get('estimated'):
            est += v
    return total, est


def _gate_verdicts(work_root: Path) -> list[dict]:
    p = work_root / GATE_VERDICTS_REL
    if not p.is_file():
        return []
    out = []
    text = read_text(p)
    if text is None:
        return out
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out


def _progress_phase(work_root: Path) -> str:
    """从 progress.md 解析当前相位。

    表格形态：`| PRODUCE-R1 | DONE | 摘要 | 时间 |`
    ⇒ 取**最后一个非 BOOTSTRAP 的相位**作为「当前相位」。
    """
    p = work_root / PROGRESS_REL
    if not p.is_file():
        return ''
    phases: list[str] = []
    text = read_text(p)
    if text is None:
        return ''
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith('|'):
            continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if len(cells) < 2:
            continue
        name = cells[0]
        status = cells[1].upper()
        if name.upper() in ('PHASE', '---', '阶段进度') or set(name) <= set('-: '):
            continue
        if status in ('DONE', 'ACTIVE', 'IN_PROGRESS', 'PENDING', 'RUNNING'):
            phases.append(name)
    return phases[-1] if phases else ''


# ── 对账 ──────────────────────────────────────────────────────────────


def reconcile(work_root: Path, chapter: str = '') -> dict:
    """对账黑板与 trace / gate-verdicts / progress。返回结论字典。"""
    work_root = Path(work_root)
    data = bb.load_blackboard(work_root)
    if not data:
        return {
            'ok': False,
            'verdict': 'NO_BLACKBOARD',
            'detail': f'黑板不存在或不可解析：{bb.blackboard_path(work_root)}',
            'mismatches': [],
        }

    mismatches: list[dict] = []
    records, bad_lines = _trace_records(work_root)
    if bad_lines:
        mismatches.append({
            'aspect': 'trace_integrity',
            'expected': '全部合法 JSON 行',
            'actual': f'{bad_lines} 条坏行',
            'detail': 'trace 存在坏行 → tokens 累加分母偏小，结论不可信',
        })

    # ① tokens ────────────────────────────────────────────────────────
    trace_tokens, est_tokens = _trace_tokens(records)
    bb_tokens = bb.get_path(data, 'budget.tokens_used')
    try:
        bb_tokens_i = int(bb_tokens) if bb_tokens is not None else 0
    except (TypeError, ValueError):
        bb_tokens_i = 0
    if bb_tokens_i != trace_tokens:
        mismatches.append({
            'aspect': 'tokens',
            'expected': trace_tokens,
            'actual': bb_tokens_i,
            'delta': bb_tokens_i - trace_tokens,
            'detail': (f'黑板 budget.tokens_used={bb_tokens_i} vs '
                       f'trace 累加={trace_tokens}（差 {bb_tokens_i - trace_tokens}）'
                       + (f'；其中 estimated {est_tokens}' if est_tokens else '')),
        })

    # ② gates ────────────────────────────────────────────────────────
    gates = data.get('gates') or {}
    if not isinstance(gates, dict):
        gates = {}
    verdicts = _gate_verdicts(work_root)
    v_by_gate: dict[str, str] = {}
    for v in verdicts:
        g = str(v.get('gate') or v.get('gate_id') or v.get('id') or '').strip()
        verdict = str(v.get('verdict') or v.get('result') or '').strip()
        if g:
            v_by_gate[g] = verdict or v_by_gate.get(g, '')
    for g, expected in v_by_gate.items():
        actual = str(gates.get(g, '')).strip()
        if not actual:
            mismatches.append({
                'aspect': 'gates',
                'expected': expected,
                'actual': '(缺失)',
                'gate': g,
                'detail': f'gate-verdicts.jsonl 记 {g}={expected}，'
                          f'但黑板 gates 无该键（gates 恒 pending 的病灶）',
            })
        elif actual.lower() != expected.lower():
            mismatches.append({
                'aspect': 'gates',
                'expected': expected,
                'actual': actual,
                'gate': g,
                'detail': f'gate {g}：黑板={actual} vs gate-verdicts={expected}',
            })
    # 黑板里已判 pass 但 gate-verdicts 完全没记录 ⇒ 也是不一致
    if verdicts:
        for g, actual in gates.items():
            if str(actual).strip().lower() in ('pass', 'fail', 'blocked'):
                if g not in v_by_gate:
                    mismatches.append({
                        'aspect': 'gates',
                        'expected': '(gate-verdicts.jsonl 无记录)',
                        'actual': actual,
                        'gate': g,
                        'detail': f'黑板记 {g}={actual}，但 gate-verdicts.jsonl 无该门禁记录',
                    })
    # ── gates 未推进判定（方案 P1-3「gates 恒 pending」病灶）────────────
    #   判据仅在**无权威门禁证据**时启用：即 gate-verdicts.jsonl 缺失。
    #   有 gate-verdicts.jsonl 时，它才是权威口径（逐条比对已在上方完成），
    #   黑板里某些 gate 停在 pending 属正常（如 PRODUCE 后 gate3 尚未到
    #   VERIFY 阶段）——此时报「未推进」是误报。
    #
    #   无 gate-verdicts.jsonl ⇒ 门禁裁决无任何持久化证据；若 trace 已
    #   推进到 PRODUCE/VERIFY，仍有 gate 停在 pending ⇒ 「gates 恒 pending」
    #   病灶成立（方案 P1-3 触发原因②）。
    if not verdicts and records:
        pending_gates = [g for g, v in gates.items()
                         if str(v).strip().lower() == 'pending']
        adv = ' '.join([str(r.get('phase') or '') for r in records]
                       + [str(r.get('task_id') or '') for r in records]).upper()
        progressed = ('PRODUCE' in adv) or ('VERIFY' in adv)
        if pending_gates and progressed:
            mismatches.append({
                'aspect': 'gates',
                'expected': 'gate 已随流程推进而更新',
                'actual': f'{pending_gates} 仍为 pending',
                'gate': ','.join(pending_gates),
                'detail': '黑板仍有 gate 停在 pending，但 trace 已推进到 '
                          'PRODUCE/VERIFY 相位 ⇒ gates 从未被记录'
                          '（「gates 恒 pending」病灶）',
            })
        # 另：无 gate-verdicts.jsonl ⇒ 门禁裁决无任何持久化证据
        mismatches.append({
            'aspect': 'gates',
            'expected': '运行态/gate-verdicts.jsonl 存在',
            'actual': '(缺失)',
            'detail': 'gate-verdicts.jsonl 不存在 ⇒ 门禁裁决无持久化证据，'
                      '黑板 gates 无从核对',
        })

    # ③ phase ────────────────────────────────────────────────────────
    bb_phase = str(data.get('phase') or '').strip()
    pg_phase = _progress_phase(work_root)
    if pg_phase and bb_phase and pg_phase != bb_phase:
        # 相位名口径：黑板用 PRODUCE（不带轮次），progress 用 PRODUCE-R1
        # ⇒ 前缀相同不算不一致（不同粒度，不是真冲突）。
        if not (bb_phase.startswith(pg_phase) or pg_phase.startswith(bb_phase)):
            mismatches.append({
                'aspect': 'phase',
                'expected': pg_phase,
                'actual': bb_phase,
                'detail': f'黑板 phase={bb_phase} vs progress.md 当前相位={pg_phase}',
            })

    # ④ chapter ──────────────────────────────────────────────────────
    if chapter:
        bb_ch = str(data.get('chapter') or '').strip()
        if bb_ch and bb_ch != chapter:
            mismatches.append({
                'aspect': 'chapter',
                'expected': chapter,
                'actual': bb_ch,
                'detail': f'黑板 chapter={bb_ch} 与 --chapter {chapter} 不一致',
            })

    # ⑤ artifacts 键名固定性（★P1-3 改动②）─────────────────────────
    arts = data.get('artifacts') or {}
    if isinstance(arts, dict):
        bad_keys = [k for k in arts if k not in bb.ARTIFACT_KEYS]
        if bad_keys:
            mismatches.append({
                'aspect': 'artifacts_keys',
                'expected': f'仅 {list(bb.ARTIFACT_KEYS)}',
                'actual': bad_keys,
                'detail': 'artifacts 键名未固定（版本信息应进值不进键）',
            })

    return {
        'ok': not mismatches,
        'verdict': 'PASS' if not mismatches else 'MISMATCH',
        'blackboard_path': str(bb.blackboard_path(work_root)),
        'trace_tokens': trace_tokens,
        'estimated_tokens': est_tokens,
        'blackboard_tokens': bb_tokens_i,
        'blackboard_phase': bb_phase,
        'progress_phase': pg_phase,
        'gates': gates,
        'gate_verdicts_seen': v_by_gate,
        'bad_trace_lines': bad_lines,
        'mismatches': mismatches,
        'detail': ('黑板与 trace/gate-verdicts/progress 一致' if not mismatches
                   else f'发现 {len(mismatches)} 项不一致（fail-closed）'),
    }


# ── CLI ───────────────────────────────────────────────────────────────


def _fmt(r: dict) -> str:
    lines = ['=' * 62, '黑板对账（blackboard_reconcile）', '=' * 62]
    lines.append(f"黑板：{r.get('blackboard_path', '(无)')}")
    lines.append(f"tokens：黑板 {r.get('blackboard_tokens')} vs "
                 f"trace 累加 {r.get('trace_tokens')}"
                 + (f"（estimated {r.get('estimated_tokens')}）"
                    if r.get('estimated_tokens') else ''))
    lines.append(f"phase：黑板 {r.get('blackboard_phase')!r} vs "
                 f"progress {r.get('progress_phase')!r}")
    lines.append(f"gates：{r.get('gates')}")
    if r.get('gate_verdicts_seen'):
        lines.append(f"gate-verdicts：{r.get('gate_verdicts_seen')}")
    ms = r.get('mismatches') or []
    if ms:
        lines.append('')
        lines.append(f'不一致 {len(ms)} 项：')
        for i, m in enumerate(ms, 1):
            lines.append(f"  {i}. [{m['aspect']}] {m['detail']}")
            lines.append(f"       expected={m.get('expected')!r} "
                         f"actual={m.get('actual')!r}")
    else:
        lines.append('')
        lines.append('结论：一致')
    lines.append('=' * 62)
    return '\n'.join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(
        description='黑板/trace 对账（fail-closed：任一面不一致即 exit 1）')
    ap.add_argument('--work-root', required=True, help='WORK_ROOT 根目录')
    ap.add_argument('--chapter', default='', help='章节号（校验黑板 chapter 字段）')
    ap.add_argument('--json', action='store_true', help='输出 JSON')
    args = ap.parse_args()

    wr = Path(args.work_root).expanduser()
    r = reconcile(wr, chapter=args.chapter)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(_fmt(r))
    if r['verdict'] == 'NO_BLACKBOARD':
        return EXIT_NO_BLACKBOARD
    return EXIT_OK if r['ok'] else EXIT_MISMATCH


if __name__ == '__main__':
    sys.exit(main())
