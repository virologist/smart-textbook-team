#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_blackboard.py — ★P1-3 黑板（workflow-state.yaml）读写与 diff 的 SSOT

病灶（方案 P1-3「触发原因」）：
  ① **无 diff 机制**——`artifacts` 键名 before=`draft` → p1=`draft_r1`，
     无法判定谁改的；
  ② **gates 恒 pending**；
  ③ 主理人自白「专家团无任何 Phase 声明创建本文件, 由主理人在 ch08-SPECIFY
     后手工补建」；
  ④ 黑板 `tokens_used=8000` vs trace 实际 64300（**8 倍差**），
     p1 黑板 `tokens_used=0` vs trace 23208（**完全没记**）
     ⇒ 黑板与 trace **双源打架**。

修法（本模块承担的部分）：
  ① **黑板 diff 落盘**：每次 patch 前写 `运行态/blackboard-diff.jsonl`
     （`{ts, actor, key, old, new, task_id}`）；
  ② **artifacts 键名固定**（`draft`/`design`/`retrieval`/`review`），
     **版本信息进值不进键**（`draft: 章节/ch08/draft_R2.md`）；
  ③ 原子更新黑板（写临时文件 + os.replace），杜绝「写一半的黑板」。

本模块是**纯 SSOT**，不定义 CLI；CLI 入口见：
  · `scripts/record_trace.py --blackboard-patch`（写端）
  · `scripts/blackboard_reconcile.py`（对账端）
  · `scripts/init_chapter.py`（初始化端）

⚠ YAML 依赖：PyYAML 为可选依赖（顶层不 import，函数内延迟 import）——
   与 scripts/budget_guard.py 的既有纪律一致（CI 裸跑不崩）。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from _common import ReadError, read_text  # noqa: E402 — 读端 SSOT

# ── 黑板文件布局（SSOT）────────────────────────────────────────────────
BLACKBOARD_REL = '运行态/workflow-state.yaml'
DIFF_REL = '运行态/blackboard-diff.jsonl'

#: **固定**的 artifacts 键名（★P1-3 改动②：键名固定，版本进值）
ARTIFACT_KEYS = ('design', 'retrieval', 'draft', 'review', 'figures', 'assessment')

#: 黑板顶层段（对账覆盖面）
BLACKBOARD_SECTIONS = (
    'chapter', 'phase', 'artifacts', 'gates', 'blocking_open',
    'retries', 'budget', 'circuit', 'trace_ref',
)


# ═════════════════════════════════════════════════════════════════════
# YAML 读写（延迟 import）
# ═════════════════════════════════════════════════════════════════════


def _yaml():
    try:
        import yaml  # type: ignore
        return yaml
    except ImportError as e:  # pragma: no cover — 环境缺 PyYAML
        raise RuntimeError(
            'PyYAML 未安装——黑板读写依赖它。装法：pip install pyyaml'
        ) from e


def blackboard_path(work_root: Path) -> Path:
    return Path(work_root) / BLACKBOARD_REL


def diff_path(work_root: Path) -> Path:
    return Path(work_root) / DIFF_REL


def load_blackboard(work_root: Path) -> dict:
    """读黑板。文件不存在 ⇒ 返回 {}（**不报错**，由调用方判定）。"""
    p = blackboard_path(work_root)
    if not p.is_file():
        return {}
    text = read_text(p)          # 读端 SSOT：不存在=None / 读不出=ReadError
    if text is None:
        return {}
    try:
        data = _yaml().safe_load(text)
    except Exception as e:
        # YAML 解析失败 = 黑板内容坏了 ⇒ 升级为 ReadError（不得降级 {} 假绿）
        raise ReadError(f"{p}：YAML 解析失败: {type(e).__name__}: {e}") from e
    return data if isinstance(data, dict) else {}


def save_blackboard(work_root: Path, data: dict) -> Path:
    """**原子**写黑板（临时文件 + os.replace）。

    原子性是硬要求：黑板是全队的断点续跑依据，写一半的黑板会让
    「断点续跑可用率」直接归零（比写错更糟——写错能被发现）。
    """
    p = blackboard_path(work_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    yaml = _yaml()
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False,
                          default_flow_style=False)
    tmp = p.with_suffix(p.suffix + f'.tmp.{os.getpid()}')
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, p)
    return p


# ═════════════════════════════════════════════════════════════════════
# diff 落盘（★P1-3 改动①）
# ═════════════════════════════════════════════════════════════════════


def record_diff(work_root: Path, actor: str, key: str, old: Any, new: Any,
                task_id: str = '', ts: str | None = None) -> dict:
    """往 `运行态/blackboard-diff.jsonl` 追加一条 diff 记录。

    记录形状（方案 P1-3 改动①）：`{ts, actor, key, old, new, task_id}`。
    ⚠ 追加用 flock（与 record_trace.py 的原子写入同纪律），并发安全。
    """
    rec = {
        'ts': ts or datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
        'actor': actor or '',
        'key': key or '',
        'old': old,
        'new': new,
        'task_id': task_id or '',
    }
    p = diff_path(work_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(rec, ensure_ascii=False) + '\n'
    try:
        import fcntl
    except ImportError:
        fcntl = None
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
    return rec


def load_diffs(work_root: Path) -> list[dict]:
    """读全部黑板 diff（坏行跳过但计数，供对账端披露）。"""
    p = diff_path(work_root)
    if not p.is_file():
        return []
    out: list[dict] = []
    bad = 0
    text = read_text(p)
    if text is None:
        return out
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if isinstance(d, dict):
            out.append(d)
    if bad:
        out.append({'_bad_lines': bad})
    return out


# ═════════════════════════════════════════════════════════════════════
# patch（★P1-3 改动③：原子更新 + 记 diff，取代手工 patch）
# ═════════════════════════════════════════════════════════════════════


def _coerce_value(cur: Any, new: Any) -> Any:
    """按当前值的类型归一 new 值（避免 YAML 类型漂移：int→str 等）。"""
    if isinstance(cur, bool):
        return bool(new)
    if isinstance(cur, int) and not isinstance(cur, bool):
        try:
            return int(new)
        except (TypeError, ValueError):
            return new
    if isinstance(cur, float):
        try:
            return float(new)
        except (TypeError, ValueError):
            return new
    if isinstance(cur, list):
        if isinstance(new, (list, tuple)):
            return list(new)
        return [new]
    if isinstance(cur, dict):
        return new if isinstance(new, dict) else (cur if not new else new)
    return new


def set_path(data: dict, dotted: str, value: Any) -> tuple[Any, Any]:
    """在嵌套 dict 上按点分路径设值，返回 (old, new)。

    支持 `budget.tokens_used` / `gates.gate1` / `artifacts.draft` 这类路径。
    中间层不存在 ⇒ 自动建 dict。
    """
    parts = [p for p in dotted.split('.') if p]
    if not parts:
        return None, None
    cur = data
    for p in parts[:-1]:
        nxt = cur.get(p)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[p] = nxt
        cur = nxt
    leaf = parts[-1]
    old = cur.get(leaf)
    cur[leaf] = value
    return old, value


def get_path(data: dict, dotted: str) -> Any:
    """按点分路径取值（不存在 ⇒ None）。"""
    cur = data
    for p in [x for x in dotted.split('.') if x]:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(p)
        if cur is None:
            return None
    return cur


def patch_blackboard(work_root: Path, patches: dict[str, Any],
                     actor: str = '', task_id: str = '',
                     record: bool = True) -> dict:
    """按点分路径批量 patch 黑板，并落盘 diff。

    `patches` 形如 `{'budget.tokens_used': 64300, 'gates.gate2': 'pass'}`。
    ⚠ **先记 diff 再写黑板**：diff 是「谁改的」的唯一证据，
       顺序颠倒会在写失败时留下无 diff 的静默改动。
    """
    data = load_blackboard(work_root)
    if not data:
        raise RuntimeError(
            f'黑板不存在或不可解析：{blackboard_path(work_root)}'
            '（先跑 init_chapter.py 或人工补建）')
    applied: list[dict] = []
    for dotted, value in (patches or {}).items():
        old = get_path(data, dotted)
        new = _coerce_value(old, value)
        old_, _ = set_path(data, dotted, new)
        applied.append({'key': dotted, 'old': old_, 'new': new})
    # 先记 diff
    if record:
        for a in applied:
            record_diff(work_root, actor=actor, key=a['key'],
                        old=a['old'], new=a['new'], task_id=task_id)
    # 再原子写黑板
    save_blackboard(work_root, data)
    return {'applied': applied, 'blackboard': data}


def normalize_artifact_keys(data: dict) -> tuple[dict, list[dict]]:
    """把 artifacts 的键名归一到固定键名集合（★P1-3 改动②）。

    旧黑板曾用 `draft_r1` / `draft_R2` 这类**版本化键名**，
    导致「谁改的」无法判定。归一规则：
      · 键名去掉版本后缀（`_r1` / `_R2` / `_v3`）后落在固定键名集合
        ⇒ 版本信息移进**值**（`draft: 章节/ch08/draft_R2.md`）；
      · 已是固定键名 ⇒ 原样保留；
      · 无法归一的键 ⇒ 保留在 `artifacts_extra`（不丢数据，审计可见）。

    返回 (归一后的 data, 归一记录列表)。
    """
    arts = data.get('artifacts')
    if not isinstance(arts, dict):
        return data, []
    fixed, extra, changes = {}, {}, []
    for k, v in arts.items():
        base = k
        for suf in ('_r1', '_r2', '_r3', '_v1', '_v2', '_v3'):
            if base.lower().endswith(suf):
                base = base[: -len(suf)]
                break
        if base in ARTIFACT_KEYS and base not in fixed:
            fixed[base] = v
            if base != k:
                changes.append({'key': k, 'new_key': base, 'value': v})
        elif base in ARTIFACT_KEYS and base in fixed:
            # 同键多条 ⇒ 合并为列表（版本信息进值）
            cur = fixed[base]
            fixed[base] = (cur if isinstance(cur, list) else [cur]) + [v]
            changes.append({'key': k, 'new_key': base, 'value': v,
                            'merged': True})
        else:
            extra[k] = v
            changes.append({'key': k, 'new_key': None, 'value': v,
                            'reason': 'UNMAPPABLE'})
    data['artifacts'] = fixed
    if extra:
        data['artifacts_extra'] = extra
    return data, changes


__all__ = [
    'BLACKBOARD_REL', 'DIFF_REL', 'ARTIFACT_KEYS', 'BLACKBOARD_SECTIONS',
    'blackboard_path', 'diff_path', 'load_blackboard', 'save_blackboard',
    'record_diff', 'load_diffs', 'set_path', 'get_path', 'patch_blackboard',
    'normalize_artifact_keys',
]
