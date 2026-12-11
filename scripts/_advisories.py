#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_advisories.py — ★P1-5 advisory 台账（review/advisories.jsonl）SSOT

病灶（方案 P1-5「触发原因」）：
  R1 报告 advisory-4 明确要求「15 项数据缺口 + 1 项 [待核实] 须按 H15 链路
  在 R2 前派检索回填」，**但 R2 任务包未派 gap-retrieval**，
  R2 的 196 秒里缺口回填为 **0**（17 条 `[待核实]` 全部原样保留）
  ⇒ R2 = 纯扩写，章节质量上限被检索覆盖率锁死。
  主理人未消费 advisory，**也无任何机制提示**。

修法（本模块承担）：
  ① **advisory 台账**：`章节/{ch}/review/advisories.jsonl`
     每条：来源报告 / 轮次 / advisory 项 / 主理人处置
     （已派 / 已采纳 / 已驳回+理由）/ 时间；
  ② **派单前强制检查**：有未处置 advisory ⇒ 强制在派单指令中说明处置结论；
  ④ `gate-retrieval` 增一条：R2/PRODUCE 轮次前若存在未回填缺口
     ⇒ advisory 提示「先派 gap-retrieval」。

⚠ 台账是**追加**的（jsonl），一条 advisory 可有多次处置记录——
  「未处置」= 台账里**没有**该 advisory_id 的任何处置记录。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from _common import ReadError, read_text  # noqa: E402 — 读端 SSOT

#: 台账相对路径（章节级）
LEDGER_REL = '章节/{ch}/review/advisories.jsonl'

#: 处置动作枚举
DISPOSITIONS = ('已派', '已采纳', '已驳回')

#: 动作 → 是否视为「已消费」
_CONSUMED = {d: True for d in DISPOSITIONS}


def ledger_path(work_root: Path, chapter: str) -> Path:
    """台账路径。chapter 为空 ⇒ 退回工作区级 `运行态/advisories.jsonl`。"""
    work_root = Path(work_root)
    if not chapter:
        return work_root / '运行态' / 'advisories.jsonl'
    rel = LEDGER_REL.format(ch=chapter)
    return work_root / rel


def _norm_action(raw: object) -> str:
    """归一化处置动作：取 `:` 前缀并去空白。

    为什么需要（批次三自测发现的真实缺陷）：
      `record_trace.py --advisory-disposition "已派:gap-retrieval"` 会**拆开**写
      （action=已派 / detail=gap-retrieval），但台账是**人工可编辑**的追加 jsonl
      —— 任何一处写成未拆分的 `已派:gap-retrieval`，原先 `action in DISPOSITIONS`
      的精确匹配就会把它判成「未处置」⇒ 已消费的被误报为未消费 ⇒
      派单被无谓阻断（假阻断）。

      归一化后两种写法等价，判定只认动作前缀，细节进 detail。
    """
    s = str(raw or '').strip()
    if not s:
        return ''
    head = s.split(':', 1)[0].strip()
    return head


def read_ledger(work_root: Path, chapter: str) -> list[dict]:
    """读台账全部记录。坏行跳过（但计数，供披露）。"""
    p = ledger_path(work_root, chapter)
    if not p.is_file():
        return []
    out: list[dict] = []
    text = read_text(p)
    if text is None:
        return out
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError as e:
            # 台账坏行 ⇒ 升级为 ReadError（静默跳过会让「未处置判定」失真）
            raise ReadError(f"{p} 第 {i} 行：JSONDecodeError: {e}") from e
        if isinstance(d, dict):
            out.append(d)
    return out


def append_ledger(work_root: Path, chapter: str, record: dict) -> Path:
    """追加一条台账记录（flock 并发安全）。"""
    p = ledger_path(work_root, chapter)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        import fcntl
    except ImportError:
        fcntl = None
    line = json.dumps(record, ensure_ascii=False) + '\n'
    with open(p, 'a', encoding='utf-8') as f:
        if fcntl:
            try:
                fcntl.flock(f, fcntl.LOCK_EX)
            except (OSError, AttributeError):
                pass
        f.write(line)
        f.flush()
        if fcntl:
            try:
                fcntl.flock(f, fcntl.LOCK_UN)
            except (OSError, AttributeError):
                pass
    return p


def new_record(advisory_id: str, chapter: str, source_report: str = '',
               round_no: str = '', item: str = '', actor: str = '',
               task_id: str = '', action: str = '', detail: str = '',
               ts: str | None = None) -> dict:
    """构造一条台账记录。"""
    return {
        'advisory_id': advisory_id or '',
        'chapter': chapter or '',
        'source_report': source_report or '',
        'round': round_no or '',
        'item': item or '',
        'actor': actor or '',
        'task_id': task_id or '',
        'action': action or '',
        'detail': detail or '',
        'ts': ts or datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
    }


def unresolved(work_root: Path, chapter: str) -> list[dict]:
    """返回**未处置**的 advisory 列表。

    判定：台账里存在 advisory_id 的**提出**记录，但**没有**任何处置记录
    （action ∈ DISPOSITIONS 且 advisory_id 相同）。
    """
    records = read_ledger(work_root, chapter)
    raised: dict[str, dict] = {}
    disposed: set[str] = set()
    for r in records:
        aid = str(r.get('advisory_id') or '').strip()
        if not aid:
            continue
        action = _norm_action(r.get('action'))
        if action in DISPOSITIONS:
            disposed.add(aid)
        else:
            raised.setdefault(aid, r)
    return [r for aid, r in raised.items() if aid not in disposed]


def consumption_rate(work_root: Path, chapter: str) -> dict:
    """advisory 消费率统计（方案 P1-5「预期指标」：0% → ≥90%）。"""
    records = read_ledger(work_root, chapter)
    raised: dict[str, dict] = {}
    disposed: set[str] = set()
    for r in records:
        aid = str(r.get('advisory_id') or '').strip()
        if not aid:
            continue
        if _norm_action(r.get('action')) in DISPOSITIONS:
            disposed.add(aid)
        else:
            raised.setdefault(aid, r)
    total = len(raised)
    done = len([a for a in raised if a in disposed])
    return {
        'total': total,
        'consumed': done,
        'unconsumed': total - done,
        'rate': round(done / total, 4) if total else None,
    }


def blocking_message(work_root: Path, chapter: str, phase: str = '') -> str:
    """生成「派单前强制检查」的阻断提示（无未处置项 ⇒ 空串）。"""
    un = unresolved(work_root, chapter)
    if not un:
        return ''
    lines = [
        f'⚠️ 【P1-5 advisory 强制消费】{chapter} 有 {len(un)} 条未处置 advisory'
        + (f'（本轮次 {phase}）' if phase else '') + '：',
    ]
    for r in un[:10]:
        lines.append(f"  · [{r.get('advisory_id')}] "
                     f"{r.get('source_report') or '(来源未记)'} "
                     f"{r.get('item') or ''}")
    if len(un) > 10:
        lines.append(f'  … 另有 {len(un) - 10} 条')
    lines.append('  ⇒ 下一轮派单前**必须**在派单指令中说明处置结论'
                 '（已派 gap-retrieval / 已采纳 / 已驳回+理由），')
    lines.append('     并用 `record_trace.py --advisory-disposition` 落台账。')
    return '\n'.join(lines)


__all__ = [
    'LEDGER_REL', 'DISPOSITIONS', 'ledger_path', 'read_ledger',
    'append_ledger', 'new_record', 'unresolved', 'consumption_rate',
    'blocking_message', '_norm_action',
]
