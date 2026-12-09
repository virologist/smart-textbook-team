#!/usr/bin/env python3
"""e3_window.py — 熔断 E3 滑动窗口计数器（2026-11-04 诊断 M5 执行体）

问题背景
========
harness §4 定义熔断 Circuit Breaker：

    CLOSED ──E5/连续E3──▶ OPEN ──用户处置后──▶ HALF_OPEN ──探测成功──▶ CLOSED

「连续 E3」的判定规则（harness §4 evo-7 补）：

    同一 correlation_id 下，滑动窗口 = 最近 3 次成员任务中
    E3 出现 ≥2 次 → 判「连续 E3」触发 OPEN

但原文明确写着「计数器持久化在黑板 retries 字段旁（e3_window），
**由编排者维护**」——即靠人/模型手工记数。在长任务里：

  · 编排者可能忘记更新窗口
  · 窗口滑出逻辑靠人工判断，不精确
  · 熔断是最后一道安全闸，不能建立在「记得数」上

本脚本把窗口计数从「编排者记」变成「脚本记」。

用法
====
  # 记一次 E3（成员返回 E3 时调用）
  python3 scripts/e3_window.py --work-root $WORK_ROOT --correlation-id ch03 --record

  # 记一次非 E3（成功/正常推进时调用，用于滑动窗口）
  python3 scripts/e3_window.py --work-root $WORK_ROOT --correlation-id ch03 --record --outcome OK

  # 用户处置后进入 HALF_OPEN（放行 1 个探测任务）
  python3 scripts/e3_window.py --work-root $WORK_ROOT --correlation-id ch03 --probe

  # 只查状态（不记）
  python3 scripts/e3_window.py --work-root $WORK_ROOT --correlation-id ch03 --status

  # 列出所有章节的窗口状态
  python3 scripts/e3_window.py --work-root $WORK_ROOT --list

状态机（R1 2026-11-05 补齐三态，此前只实现两态）
==================================================
  CLOSED ──连续E3(窗口内≥2)──▶ OPEN ──用户处置(--probe)──▶ HALF_OPEN
                                  ▲                              │
                                  └──────探测失败───────────────┘
                                  HALF_OPEN ──探测成功──▶ CLOSED

  OPEN 期间禁止一切成员调度；HALF_OPEN 只放行 1 个探测任务。
  「用户处置」必须显式 `--probe`——编排者不得自行把 OPEN 降级，
  否则熔断就成了可绕过的软闸。

退出码
======
  exit 0  CLOSED      正常调度
  exit 1  OPEN        触发熔断 → 停止一切成员调度，保存现场，通知用户
  exit 2  HALF_OPEN   半开 → 只放 1 个探测任务
  exit 3  参数/环境错误（含**状态文件损坏 ⇒ 判据未执行**，R-01 2026-12-09）

  ★exit 3 的两类含义必须可区分（靠 stderr 诊断串）：
    · 参数错（--correlation-id 缺失等）——调用方问题，重试无意义
    · 状态文件损坏（e3-window.json / e3-state.json 非法 JSON 或读不出）
      ——环境故障，**熔断计数不可信**；此时既不能判 CLOSED（放行调度，
      等于绕过安全闸），也不能判 OPEN（那是「熔断生效」的语义，会让
      编排者误以为要找人处置）。故统一走 exit 3 + 显式诊断。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 并发安全原语复用 progress.py 的实现（2026-11-23 R-B1：此前 write_text 裸写，
# 并发读-改-写丢记录 → 熔断器在最需要的并发场景静默失效，主理人+可靠性双复现）
_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
from progress import _file_lock, _atomic_write  # noqa: E402
from _common import ReadError, read_json  # noqa: E402  R-01：读端三态 SSOT

# harness §4：滑动窗口 = 最近 3 次成员任务
WINDOW_SIZE = 3
# harness §4：E3 出现 ≥2 次 → 连续 E3 → OPEN
E3_THRESHOLD = 2

E3_WINDOW_FILE = 'e3-window.json'


def _path(work_root: Path) -> Path:
    return work_root / '运行态' / E3_WINDOW_FILE


def _load(work_root: Path) -> dict:
    """读滑动窗口文件。R-01（2026-12-09）：读端改走 `_common.read_json()` 三态契约。

    ★为什么必须 fail-closed：熔断器是 harness §4 的**最后一道安全闸**。
      旧实现把「JSON 损坏」与「OSError」一起压成 `return {}`，等于
      「状态文件坏了 ⇒ 计数归零 ⇒ 熔断永远不触发」——
      安全闸在最需要它的场景（状态异常）静默失效，且**零留痕**。
      现在：文件不存在 ⇒ {}（合法缺席）；文件存在但读不出/不是合法 JSON/
      顶层不是对象/窗口条目形状不对 ⇒ 抛 ReadError，由调用点升级为
      「判据未执行」= exit 3。

    ★为什么连「顶层不是对象」「条目形状不对」也要拒：下游一律按 dict 取键
      （`.get(...)`）。顶层若是 list、或某条窗口记录不是 dict，都会抛
      AttributeError ⇒ 裸栈 + rc=1，而 rc=1 在本脚本的语义是
      「OPEN（熔断生效）」⇒ 「文件形状坏了」被误读成「熔断了」⇒
      编排者去找用户处置熔断，而真正要修的是文件。
    """
    p = _path(work_root)
    data = read_json(p)          # None=不存在（合法缺席）/ 抛 ReadError
    if data is None:
        return {}
    _check_window_shape(p, data)
    return data


def _check_window_shape(p: Path, data: dict) -> None:
    """校验窗口文件内部形状；形状不对 ⇒ 抛 ReadError（判据未执行）。

    契约：每个 correlation_id 的值必须是 list，且每个元素必须是 dict
    （窗口记录形如 {'outcome': ..., 'e3': bool, 'probe': bool}）。
    下游 `w.get('e3')` 对非 dict 元素会抛 AttributeError ⇒ 裸栈 + rc=1，
    而 rc=1 = OPEN（熔断生效）⇒ 「文件形状坏了」与「熔断了」撞车。

    `_` 前缀键是元数据（`_probes`），结构语义不同，不按窗口校验。
    """
    for corr, win in data.items():
        if corr.startswith('_'):
            continue
        if not isinstance(win, list):
            raise ReadError(
                f"{p}：窗口条目 {corr!r} 形状不对：期望 list，实得 "
                f"{type(win).__name__}")
        for i, item in enumerate(win):
            if not isinstance(item, dict):
                raise ReadError(
                    f"{p}：窗口记录 {corr}[{i}] 形状不对：期望 dict，实得 "
                    f"{type(item).__name__}")


def _save(work_root: Path, data: dict) -> None:
    p = _path(work_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write(p, json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def _is_e3(outcome: str) -> bool:
    """判定一次交付是否为 E3（门禁失败）。

    E3 的语义 = 门禁不通过，需人裁决。在 trace 的 outcome 取值里，
    对应 ERROR（执行失败）/ BLOCKED（被阻塞）/ PARTIAL（部分完成）。
    """
    o = str(outcome or '').strip().upper()
    return o in ('ERROR', 'BLOCKED', 'PARTIAL', 'E3')


def record(work_root: Path, correlation_id: str, outcome: str) -> int:
    """记录一次任务结果到 E3 滑动窗口，并判定熔断状态。

    R1（2026-11-05）修复真实缺陷：此前本函数只实现 CLOSED/OPEN **两态**，
    而 harness §4 的协议是三态：

        CLOSED ──E5/连续E3──▶ OPEN ──用户处置后──▶ HALF_OPEN ──探测成功──▶ CLOSED
                            │                        │
                            └──禁止一切调度────────探测失败──▶ OPEN

    原实现中 `HALF_OPEN` 与 `exit 2` 只写在 docstring 里、**从未实现** ⇒
    协议声明的三态与执行体行为不一致（属 check_declaration 模式 A 同类缺陷）。
    现补齐三态迁移：

      · 处于 OPEN 时收到「用户处置」标记（--probe）⇒ 进入 HALF_OPEN（exit 2）
      · HALF_OPEN 下探测任务成功（outcome 非 E3）⇒ 回 CLOSED（exit 0）
      · HALF_OPEN 下探测任务失败（outcome 为 E3）⇒ 回 OPEN（exit 1）
      · HALF_OPEN 只放行 1 个探测任务（超过 1 个仍按 OPEN 拒绝）

    「用户处置」用显式 `--probe` 标记——编排者不能在未经用户处置的情况下
    自行把 OPEN 降级为 HALF_OPEN，否则熔断就成了可绕过的软闸。
    """
    # R-B1（2026-11-23）：读-改-写全段纳入文件锁，防止并发 record 丢窗口记录
    with _file_lock(_path(work_root)):
        return _record_locked(work_root, correlation_id, outcome)


def _record_locked(work_root: Path, correlation_id: str, outcome: str) -> int:
    """record 的锁内实现（原逻辑原样迁移，仅去掉函数级 docstring 重复）。"""
    data = _load(work_root)
    win = data.get(correlation_id, [])
    is_e3 = _is_e3(outcome)

    # 探测任务：HALF_OPEN 只放行 1 个；超过 1 个按 OPEN 处理（不放行）
    probes = data.get('_probes', {}) if isinstance(data.get('_probes'), dict) else {}
    used_probes = int(probes.get(correlation_id, 0))

    prev_state = _load_state(work_root).get(correlation_id, {}).get('state', 'CLOSED')

    # ── HALF_OPEN 下记录结果 ⇒ 决定回退目标 ──
    if prev_state == 'HALF_OPEN':
        if is_e3:
            state = 'OPEN'          # 探测失败 → 回 OPEN
            probes[correlation_id] = used_probes + 1
        else:
            state = 'CLOSED'         # 探测成功 → 回 CLOSED（熔断恢复）
            probes[correlation_id] = 0
        win.append({'outcome': outcome or '', 'e3': is_e3, 'probe': True})
        win = win[-WINDOW_SIZE:]
        data[correlation_id] = win
        data['_probes'] = probes
        e3_count = sum(1 for w in win if w.get('e3'))
        _save(work_root, data)
        _save_state(work_root, data, correlation_id, state, e3_count)
        print(f'CORRELATION_ID={correlation_id}')
        print(f'WINDOW_SIZE={len(win)}  E3_COUNT={e3_count}  THRESHOLD={E3_THRESHOLD}')
        print(f'STATE={state}')
        if state == 'CLOSED':
            print(f'[熔断恢复] 探测任务成功 ⇒ {correlation_id} 回 CLOSED，恢复正常调度')
            return 0
        print(f'[熔断持续] 探测任务失败 ⇒ {correlation_id} 回 OPEN，继续禁止调度',
              file=sys.stderr)
        return 1

    win.append({'outcome': outcome or '', 'e3': is_e3})
    # 滑动窗口：只保留最近 WINDOW_SIZE 次
    win = win[-WINDOW_SIZE:]
    data[correlation_id] = win

    e3_count = sum(1 for w in win if w.get('e3'))
    triggered = e3_count >= E3_THRESHOLD

    state = 'OPEN' if triggered else 'CLOSED'
    data[correlation_id] = win
    # 状态另存一份，便于编排者直接读
    _save(work_root, data)
    _save_state(work_root, data, correlation_id, state, e3_count)

    print(f'CORRELATION_ID={correlation_id}')
    print(f'WINDOW_SIZE={len(win)}  E3_COUNT={e3_count}  THRESHOLD={E3_THRESHOLD}')
    print(f'STATE={state}')
    if triggered:
        print('CIRCUIT_OPEN=1')
        print(f'[熔断触发] {correlation_id} 最近 {len(win)} 次任务中 E3 出现 {e3_count} 次'
              f'（≥{E3_THRESHOLD}）——按 harness §4：停止一切成员调度，保存现场，'
              f'通知用户处置；处置后进入 HALF_OPEN 放 1 个探测任务', file=sys.stderr)
        return 1
    return 0


def probe(work_root: Path, correlation_id: str) -> int:
    """标记「用户已处置」⇒ OPEN → HALF_OPEN（只放 1 个探测任务）。

    必须显式调用（编排者不可自行降级熔断，否则熔断成为可绕过的软闸）。
    """
    # R-B1（2026-11-23）：与 record 同锁——probe 也做读-改-写（_probes 计数）
    with _file_lock(_path(work_root)):
        return _probe_locked(work_root, correlation_id)


def _probe_locked(work_root: Path, correlation_id: str) -> int:
    """probe 的锁内实现。"""
    data = _load(work_root)
    st = _load_state(work_root).get(correlation_id, {})
    state = st.get('state', 'CLOSED')
    if state != 'OPEN':
        print(f'当前状态 {state}，非 OPEN，无需进入 HALF_OPEN', file=sys.stderr)
        return 3
    probes = data.get('_probes', {}) if isinstance(data.get('_probes'), dict) else {}
    probes[correlation_id] = 0
    data['_probes'] = probes
    _save(work_root, data)
    win = data.get(correlation_id, [])
    e3_count = sum(1 for w in win if w.get('e3'))
    _save_state(work_root, data, correlation_id, 'HALF_OPEN', e3_count)
    print(f'CORRELATION_ID={correlation_id}')
    print('STATE=HALF_OPEN')
    print('[半开] 用户已处置 ⇒ 放行 1 个探测任务（探测成功回 CLOSED，失败回 OPEN）')
    return 2


def _state_path(work_root: Path) -> Path:
    return work_root / '运行态' / 'e3-state.json'


def _save_state(work_root: Path, data: dict, corr: str, state: str,
                e3_count: int) -> None:
    """写 e3-state.json（读-改-写 + 原子替换）。

    T4 连带加固（2026-11-30）：本文件此前**借锁**保护——调用方锁的是
    e3-window.json，而这里写的是 e3-state.json，是两个不同文件、两把不同
    锁。当前只有 record/probe 这一条写路径（已持 window 锁）故安全；但
    「借锁」是隐式契约，将来新增独立写 e3-state.json 的入口时极易漏锁。
    现补**同文件专属锁**：调用方已持 window 锁 ⇒ 此处再拿 state 锁是
    **固定顺序嵌套**（window → state），全仓无反向获取路径 ⇒ 无死锁风险；
    fcntl.flock 在同进程不同 fd 间同样互斥（A5 用例已实测），跨线程安全。
    独立调用本函数的（未来）入口由本锁直接保护，不再依赖调用方借锁。
    """
    with _file_lock(_state_path(work_root)):
        st = _load_state(work_root)
        st[corr] = {'state': state, 'e3_count': e3_count,
                    'window': data.get(corr, [])}
        p = _state_path(work_root)
        p.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(p, json.dumps(st, ensure_ascii=False, indent=2) + '\n')


def _load_state(work_root: Path) -> dict:
    """读熔断状态文件。R-01（2026-12-09）：与 `_load` 同款 fail-closed 语义。

    状态文件损坏 ⇒ 抛 ReadError（不降级 {}）：否则「状态读不出」会被
    误判成「无状态 ⇒ 按 e3_count 重算」，掩盖真实熔断态。

    形状校验：每个 correlation_id 的值必须是 dict（形如
    {'state': 'CLOSED', 'e3_count': int, 'window': list}）。下游
    `st.get('state')` 对非 dict 会抛 AttributeError ⇒ 裸栈 + rc=1，
    与「OPEN」撞车（理由同 `_check_window_shape`）。
    """
    p = _state_path(work_root)
    data = read_json(p)          # None=不存在（合法缺席）/ 抛 ReadError
    if data is None:
        return {}
    for corr, st in data.items():
        if not isinstance(st, dict):
            raise ReadError(
                f"{p}：状态条目 {corr!r} 形状不对：期望 dict，实得 "
                f"{type(st).__name__}")
    return data


def status(work_root: Path, correlation_id: str) -> int:
    data = _load(work_root)
    win = data.get(correlation_id, [])
    e3_count = sum(1 for w in win if w.get('e3'))
    st = _load_state(work_root).get(correlation_id, {})
    state = st.get('state') or ('OPEN' if e3_count >= E3_THRESHOLD else 'CLOSED')
    print(f'CORRELATION_ID={correlation_id}')
    print(f'WINDOW_SIZE={len(win)}  E3_COUNT={e3_count}  THRESHOLD={E3_THRESHOLD}')
    print(f'STATE={state}')
    for w in win:
        print(f"  outcome={w.get('outcome')!r} e3={w.get('e3')}"
              + ("  [probe]" if w.get('probe') else ''))
    if state == 'OPEN':
        return 1
    if state == 'HALF_OPEN':
        return 2
    return 0


def list_all(work_root: Path) -> int:
    # ★读端顺序（R-01）：两个运行态真相都必须在 `if not data` 早退**之前**读完。
    #   否则「窗口文件合法缺席 + 状态文件损坏」会打出 NO_WINDOWS + exit 0 ——
    #   损坏被伪装成「没有窗口」，而真相是「判据没跑」。
    #   读序仍按窗口→状态（窗口是 --list 的主对象），但状态不得被早退跳过。
    data = _load(work_root)          # 窗口（坏字节在此立红）
    states = _load_state(work_root)   # 状态（**在早退之前**）
    if not data:
        print('NO_WINDOWS')
        return 0
    for corr in sorted(data):
        if corr.startswith('_'):
            continue
        win = data[corr]
        e3_count = sum(1 for w in win if w.get('e3'))
        state = states.get(corr, {}).get('state') or (
            'OPEN' if e3_count >= E3_THRESHOLD else 'CLOSED')
        print(f'{corr}  state={state}  e3={e3_count}/{len(win)}  '
              f'outcomes={[w.get("outcome") for w in win]}')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description='e3_window — 熔断 E3 滑动窗口计数')
    ap.add_argument('--work-root', required=True)
    ap.add_argument('--correlation-id', default='')
    ap.add_argument('--record', action='store_true', help='记录一次任务结果')
    ap.add_argument('--outcome', default='', help='本次任务 outcome（决定是否算 E3）')
    ap.add_argument('--status', action='store_true', help='只查状态不记录')
    ap.add_argument('--probe', action='store_true',
                    help='标记「用户已处置」：OPEN → HALF_OPEN（放行 1 个探测任务）')
    ap.add_argument('--list', action='store_true', help='列出所有窗口')
    args = ap.parse_args()

    work_root = Path(args.work_root).expanduser().resolve()
    if not work_root.is_dir():
        print(f'WORK_ROOT 不存在: {work_root}', file=sys.stderr)
        return 3

    # R-01（2026-12-09）：状态文件读不出 ⇒ 显式「判据未执行」= exit 3。
    # ★为什么不能沿用 exit 1：exit 1 在本脚本的语义是 **OPEN（熔断生效）**，
    #   编排者据此「停止一切调度」。若文件损坏也返回 1，编排者会误以为
    #   「熔断了」而去找用户处置，实际是「熔断器自己坏了」——两者必须可区分。
    # ★为什么不能静默降级：静默 ⇒ 计数归零 ⇒ 安全闸在最需要的场景静默失效。
    try:
        if args.list:
            return list_all(work_root)
        if not args.correlation_id:
            print('必须给 --correlation-id（或用 --list）', file=sys.stderr)
            return 3
        if args.probe:
            return probe(work_root, args.correlation_id)
        if args.record:
            return record(work_root, args.correlation_id, args.outcome)
        return status(work_root, args.correlation_id)
    except ReadError as e:
        print(f'[ERROR] 熔断状态文件损坏，判据未执行: {e}——'
              f'状态不可信，已拒绝按「无记录」继续；'
              f'请检查该文件（可删除后重新计数）或改用 --probe 显式处置',
              file=sys.stderr)
        return 3


if __name__ == '__main__':
    sys.exit(main())
