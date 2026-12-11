#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""silent_exit_detector.py — ★P1-4 静默退出检测器（T+90s 产物存在性）

病灶（方案 P1-4「触发原因」）：
  LE-20261015-05 是该环境最严重的单点故障——
  首轮 quality-examiner 运行约 **15 分钟静默结束**：未落盘产物、
  无 SendMessage、无状态更新，主理人**三通道全盲**，
  只能靠文件 mtime 判死活；而 `timeout_budget_s=1200`（20 分钟）
  意味着主理人要**再等 5 分钟**才等到超时处置。
  实测有效解：重试轮加了「先落盘骨架再补内容」后 **90 秒即有首版产物**。

修法（方案 P1-4 改动③④）：
  ③ **静默退出检测器**：主理人在 spawn 后 T+90s 查产物路径是否存在；
     不存在 ⇒ 立即按 E1 处置（**不等到 timeout_budget_s**）；
  ④ **超时预算收紧**：quality-examiner 首轮 300s。

本脚本提供**可机械执行**的检测（方案要求「负向用例：故意让成员不落盘
⇒ 检测器在 90s 内报 E1」）：
  · `--spawn-ts <ISO8601>`  + `--artifact <路径>`：判定该时刻产物是否存在；
  · `--watch`：轮询模式（默认检测间隔 10s，最多等到 --timeout-s）；
  · 产物存在 ⇒ exit 0（首版产物已落盘，正常）；
  · 产物不存在且已过 T+90s ⇒ exit 1（**静默退出**），
     并输出 E1 处置指引（重试派单模板三条加固）。

用法：
  python3 scripts/silent_exit_detector.py --work-root $WORK_ROOT \\
      --member quality-examiner --chapter ch08 --spawn-ts 2026-12-11T02:00:00+00:00
  python3 scripts/silent_exit_detector.py --work-root $WORK_ROOT \\
      --artifact 章节/ch08/review/round2_report.md --spawn-ts ...
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# ★读端三态契约 SSOT（_common）：本脚本读运行态 JSON 必须走 read_json，
# 坏字节/非法 JSON 抛 ReadError（=「读不出」，环境故障）而非降级为空对象。
from _common import read_json, ReadError  # noqa: E402 — scripts 同目录

EXIT_OK = 0            # 产物已落盘（首版产物存在）
EXIT_SILENT = 1        # 静默退出（T+90s 无产物）→ 按 E1 处置
EXIT_USAGE = 2

#: 默认静默退出判定窗口（方案 P1-4 改动③：T+90s）
DEFAULT_DETECT_S = 90
#: 默认轮询间隔
DEFAULT_POLL_S = 10


def _parse_ts(s: str) -> datetime:
    raw = (s or '').strip()
    if not raw:
        raise ValueError('时间戳为空')
    if raw.endswith('Z'):
        raw = raw[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as e:
        raise ValueError(f'时间戳非法：{s!r}（应形如 2026-12-11T02:00:00+00:00）') from e
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _contract_silent_s(work_root: Path, member: str, default: int) -> int:
    """从契约读 silent_exit_detect_s（缺省用 default）。"""
    try:
        from pathlib import Path as _Path
        p = _Path(__file__).resolve().parent.parent / 'references' / 'member-contracts.json'
        if not p.is_file():
            return default
        d = read_json(p)
        if not d:
            return default
        v = (d.get('members', {}).get(member) or {}).get('silent_exit_detect_s')
        return int(v) if v is not None else default
    except ReadError:
        raise
    except Exception:
        return default


def _expected_artifacts(work_root: Path, member: str, chapter: str) -> list[str]:
    """从契约推导该成员本轮的预期产物路径（展开 {ch}）。"""
    try:
        from pathlib import Path as _Path
        p = _Path(__file__).resolve().parent.parent / 'references' / 'member-contracts.json'
        d = read_json(p)
        if not d:
            return []
        mc = (d.get('members', {}) or {}).get(member) or {}
        out = []
        for pat in (mc.get('must_produce') or []):
            out.append(pat.replace('{ch}', chapter))
        return out
    except Exception:
        return []


def _find_artifact(work_root: Path, rels: list[str]) -> tuple[str, str]:
    """返回 (命中的相对路径, 状态)。状态 ∈ {found, empty}。"""
    for rel in rels:
        f = work_root / rel
        if f.is_file():
            if f.stat().st_size > 0:
                return rel, 'found'
            return rel, 'empty'
    return '', 'missing'


def detect(work_root: Path, member: str, chapter: str,
           spawn_ts: str, detect_s: int = DEFAULT_DETECT_S,
           artifact: str = '', now: datetime | None = None) -> dict:
    """做一次检测。返回判定字典。"""
    now = now or _now()
    spawn = _parse_ts(spawn_ts)
    elapsed = (now - spawn).total_seconds()

    rels = [artifact] if artifact else _expected_artifacts(work_root, member, chapter)
    hit, status = _find_artifact(work_root, rels) if rels else ('', 'missing')

    return {
        'ok': status in ('found',),
        'status': status,
        'artifact_hit': hit,
        'expected': rels,
        'elapsed_s': round(elapsed, 1),
        'detect_s': detect_s,
        'spawn_ts': spawn.isoformat(),
        'now': now.isoformat(),
        'silent_exit': status != 'found' and elapsed >= detect_s,
        'member': member,
        'chapter': chapter,
    }


def _e1_guidance(member: str, chapter: str) -> str:
    """E1 处置指引（三条加固，与派单模板一致）。"""
    return (
        f'\n[E1 静默退出处置] {member} 在 T+90s 未落盘任何产物 ⇒ 按 E1 立即重试。\n'
        f'  重试派单必须逐条带上三条加固（模板见 assemble_spawn_prompt.py）：\n'
        f'  ① 重申落盘绝对路径（章节/{chapter}/… 的完整绝对路径，不要相对描述）\n'
        f'  ② 写明「先落盘骨架再补内容」（把【开工三件套】整段复制进指令）\n'
        f'  ③ MCP 不可用走 citation-verify 的 URL 降级链，不为单点卡死\n'
        f'  ⚠️ 不要等到 timeout_budget_s —— 已实证「15 分钟即静默」，\n'
        f'     等满 1200s 空转是主理人盲等的最大浪费。'
    )


def main() -> int:
    ap = argparse.ArgumentParser(
        description='静默退出检测器（T+90s 产物存在性；无产物即报 E1）')
    ap.add_argument('--work-root', required=True, help='WORK_ROOT 根目录')
    ap.add_argument('--member', default='', help='成员 ID（用于从契约推产物路径）')
    ap.add_argument('--chapter', default='', help='章节号，如 ch08')
    ap.add_argument('--artifact', default='', help='显式指定产物路径（覆盖契约推导）')
    ap.add_argument('--spawn-ts', required=True, help='spawn 时刻（ISO8601 带时区）')
    ap.add_argument('--detect-s', type=int, default=DEFAULT_DETECT_S,
                    help=f'静默判定窗口秒数（默认 {DEFAULT_DETECT_S}）')
    ap.add_argument('--watch', action='store_true',
                    help='轮询模式：直到产物出现或超过 --timeout-s')
    ap.add_argument('--timeout-s', type=int, default=0,
                    help='轮询模式的总超时（默认不额外限制）')
    ap.add_argument('--poll-s', type=int, default=DEFAULT_POLL_S,
                    help=f'轮询间隔秒数（默认 {DEFAULT_POLL_S}）')
    ap.add_argument('--json', action='store_true', help='输出 JSON')
    args = ap.parse_args()

    work_root = Path(args.work_root).expanduser()
    detect_s = args.detect_s
    if not args.artifact and args.member:
        detect_s = _contract_silent_s(work_root, args.member, detect_s)

    deadline = time.monotonic() + args.timeout_s if args.timeout_s else None
    while True:
        try:
            res = detect(work_root, args.member, args.chapter, args.spawn_ts,
                         detect_s=detect_s, artifact=args.artifact)
        except ValueError as e:
            print(f'[ERROR] {e}', file=sys.stderr)
            return EXIT_USAGE
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"检测 {res['member'] or '(未指定)'}："
                  f"已过 {res['elapsed_s']}s / 阈值 {res['detect_s']}s")
            print(f"  预期产物：{res['expected']}")
            print(f"  状态：{res['status']}"
                  + (f"（命中 {res['artifact_hit']}）" if res['artifact_hit'] else ''))
        if res['ok']:
            if not args.json:
                print('结论：首版产物已落盘（正常，无需 E1）')
            return EXIT_OK
        if res['elapsed_s'] >= detect_s:
            if not args.json:
                print(_e1_guidance(args.member, args.chapter))
            return EXIT_SILENT
        if not args.watch:
            if not args.json:
                print(f'结论：尚未到 T+{detect_s}s 判定窗口（继续等待）')
            return EXIT_OK
        if deadline is not None and time.monotonic() >= deadline:
            if not args.json:
                print('结论：轮询超时')
            return EXIT_SILENT
        time.sleep(args.poll_s)


if __name__ == '__main__':
    sys.exit(main())
