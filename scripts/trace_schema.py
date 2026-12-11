#!/usr/bin/env python3
"""trace_schema.py — trace 记录字段 SSOT + outcome 归一化（2026-11-04 诊断引入）

存在理由：trace.jsonl 的字段语义此前散落在 record_trace.py（写）与
compute_metrics.py（读）两处，且 outcome 取值无枚举约束——真实运行样本
实测出 `SUCCESS` 与 `OK` 并存，导致分派命中率被算成 0.000（真实全部成功）。
本模块把「字段名 + 取值枚举 + 归一化」收敛为唯一事实源，两侧共同引用。

SSOT 原则：
  · 字段名定义只在此处一份
  · 写端（record_trace.py）与读端（compute_metrics.py）都 import 本模块
  · 新增字段必须同时更新本文件与 harness §6 文档
"""
from __future__ import annotations

# ── ★P2-1（2026-12-11）：trace schema 版本号 ───────────────────────────
# 无版本号 ⇒ 未来无法区分「字段缺失」与「老版本没这字段」。
# 读旧版本文件时按版本补默认列（缺失填 None 不报错）。
SCHEMA_VERSION = 2

# ── ★P0-2（2026-12-11）：路由置信度量纲契约 ─────────────────────────────
# 病灶：`task-router/SKILL.md` §2 Step 2 声明置信度为 **0-100**、阈值 70；
# 但历史 8 条真实 trace 落的是 **0.85–0.95**（0-1 量纲）。
# ⇒ 两套量纲并存 ⇒ 阈值比较全错（旧值永远 < 70 ⇒ 永远走升级分支）。
#
# 契约：
#   · **存储量纲统一为 0-100**（与 task-router / harness 信封同源）；
#   · 写端对 `0 < conf ≤ 1` 的输入自动换算 `round(conf*100, 2)`，
#     并置 `confidence_scaled=True`（可审计：知道这条是换算来的）；
#   · `conf == 1` 视作 100%（1.0 恰在两套量纲的边界上，按 0-1 处理，
#     因为 0-100 量纲下 1 分远低于阈值 70，误判代价更大）。
ROUTING_CONF_SCALE = 100
ROUTING_CONF_THRESHOLD = 70


def normalize_routing_confidence(value):
    """把路由置信度归一到 0-100 量纲。

    返回 (归一后的值 or None, 是否做过换算)。

    规则：
      · None → (None, False)
      · v <= 0 → (v, False)          # 0 或负值原样保留（异常输入由写端另行处置）
      · 0 < v <= 1 → (round(v*100, 2), True)   # 0-1 量纲 ⇒ 换算
      · v > 1 → (v, False)            # 已是 0-100 量纲
    """
    if value is None:
        return None, False
    try:
        v = float(value)
    except (TypeError, ValueError):
        return value, False
    if 0 < v <= 1:
        return round(v * ROUTING_CONF_SCALE, 2), True
    return v, False


# ── trace 顶层字段（写入顺序即此顺序）──────────────────────────────────
TRACE_FIELDS = (
    'msg_id', 'task_id', 'correlation_id', 'from', 'to', 'type', 'outcome',
    'duration_ms', 'tokens_in', 'tokens_out', 'turns', 'artifacts',
    'blocking_open', 'task_type', 'routing_confidence', 'confidence',
    'gate_verdict', 'issues', 'root_cause', 'notes',
    # ── 2026-11-04 C2 新增：相位级时延可计算的三件套 ──
    'phase', 'start', 'ts',
    # ── ★P0-2（2026-12-11）：写端实际会写、SSOT 此前漏列的字段 ──
    # 病灶（诊断报告 P0-2）：`record_trace.py` 实际写 `estimated` /
    # `timing_degraded` / `reasoning_chain` / `divergence`，
    # 但这四个字段**不在 TRACE_FIELDS 里** ⇒
    #   ① 读端按 TRACE_FIELDS 校验时会判「未知字段」；
    #   ② 下游统计拿不到这四项数据（token 估算标记、退化标记、
    #      推理链、分歧记录全部成为盲区）；
    #   ③ 「写端与 SSOT 不一致」本身是架构缺陷——字段清单必须是唯一事实源。
    # 现补列，使 SSOT ⊇ 写端实际输出。
    'estimated', 'timing_degraded',
    # ── ★P0-2：量纲归一标记（0-1 输入被换算为 0-100 时置 True）──
    'confidence_scaled',
    # ── ★G4（v2.10）：决策推理链与分歧记录 ──
    # 病灶（诊断报告 P0-2 ②）：`record_trace.py` 自 v2.10 起实际写这两个字段，
    # 但 SSOT 的 TRACE_FIELDS **从未列它们** ⇒ 读端按 SSOT 遍历时
    # 拿不到推理链/分歧数据（compute_metrics 的 reasoning_chain_coverage
    # 指标因此恒为 0/不可计算），且「写端与 SSOT 不一致」本身是架构缺陷。
    # 现补列，使 SSOT ⊇ 写端实际输出。
    'reasoning_chain', 'divergence',
    # ── ★P2-1（2026-12-11）：schema 版本号 ──
    # 无版本号 ⇒ 未来无法区分「字段缺失」与「老版本没这字段」。
    'schema_version',
)

# ── 时延字段契约（2026-11-04 B2：start/phase 强制）───────────────────────
# 根因：avg/peak_concurrency 与 latency_by_phase 都依赖 (start, ts, phase)
# 三元组；此前 start 缺省时静默回落到 ts ⇒ 所有任务「时长为 0」，真实并发度
# 恒为 1，指标形同虚设（诊断 §3.4 效率维度）。
# ⇒ 写端默认强制：缺任一字段即拒绝写入；只有显式 --allow-degraded 才放行，
#   且必须打 timing_degraded 标记，让读端能区分「真退化」与「合规新记录」。
# ⚠ 读端 compute_metrics.py 的「退化区间排除」纪律**不变**：历史遗留的
#   无 start 记录仍按原逻辑排除，本契约只约束新写入的记录。
REQUIRED_TIMING_FIELDS = ('phase', 'start')
TIMING_DEGRADED_FLAG = 'timing_degraded'


def validate_timing(rec: dict) -> list[str]:
    """校验新 trace 记录的时延三元组，返回问题列表（空 = 合规）。

    只做「存在性 + 类型」检查，不校验相位名合法性（那是 record_trace 的
    _is_known_phase 职责，未知相位按既有契约告警但不阻断）。
    """
    problems = []
    for f in REQUIRED_TIMING_FIELDS:
        v = rec.get(f)
        if v is None or (isinstance(v, str) and not v.strip()):
            problems.append(f'缺 {f}')
    if not problems:
        v = rec.get('ts')
        if v is None or (isinstance(v, str) and not v.strip()):
            problems.append('缺 ts')
    return problems


# ── ★P2-1 ③：trace 读端版本化（补默认列 + 版本口径）────────────────────
# 病灶（方案 P2-1「触发原因」）：
#   `compute_metrics.load_traces()` 裸 `json.loads` 后原样返回，**不做字段
#   补齐**；而 TRACE_FIELDS 定义了 30 个字段却**没有任何消费方** ⇒
#   ① 旧 fixture 记录与新记录混在同一列表，下游 `.get('confidence_scaled')`
#      拿到「键不存在」而非 None ⇒ **「字段缺失」与「老版本没这字段」无法区分**；
#   ② SSOT 事实上悬空——字段清单的唯一事实源没人用。
#
# 契约：
#   · 记录缺 `schema_version` ⇒ 视作 v1（历史版本，字段集更小）；
#   · 读端按 TRACE_FIELDS **补齐缺失列**（填 None），不改已有值；
#   · 补齐是**幂等**的：已补过的记录再补不产生变化。
#
# ⚠ 为什么不报错：历史 trace 是**取证资产**（不可变），读端必须能读旧版；
#   「缺列」是版本差异，不是数据损坏。真损坏仍由读端三态契约
#   （`_common.read_text` → ReadError）负责，不在这里混判。

# ── ★P2-1 ③：trace 读端版本化（补默认列 + 版本口径）────────────────────
# 病灶（方案 P2-1「触发原因」）：
#   `compute_metrics.load_traces()` 裸 `json.loads` 后原样返回，**不做字段
#   补齐**；而 TRACE_FIELDS 定义了 30 个字段却**没有任何消费方** ⇒
#   ① 旧 fixture 记录与新记录混在同一列表，下游 `.get('confidence_scaled')`
#      拿到「键不存在」而非 None ⇒ **「字段缺失」与「老版本没这字段」无法区分**；
#   ② SSOT 事实上悬空——字段清单的唯一事实源没人用。
#
# 契约：
#   · 记录缺 `schema_version` ⇒ 视作 v1（历史版本，字段集更小）；
#   · 读端按 TRACE_FIELDS **补齐缺失列**（填 None），不改已有值；
#   · 补齐是**幂等**的：已补过的记录再补不产生变化。
#
# ⚠ 为什么不报错：历史 trace 是**取证资产**（不可变），读端必须能读旧版；
#   「缺列」是版本差异，不是数据损坏。真损坏仍由读端三态契约
#   （`_common.read_text` → ReadError）负责，不在这里混判。

#: v1 = 无 schema_version 的历史记录（字段集见 TRACE_FIELDS 的注释分层）
SCHEMA_V1 = 1


def schema_version_of(rec: dict) -> int:
    """取记录的 schema 版本；缺失 ⇒ v1（历史版本）。"""
    if not isinstance(rec, dict):
        return SCHEMA_V1
    v = rec.get('schema_version')
    if v is None:
        return SCHEMA_V1
    try:
        return int(v)
    except (TypeError, ValueError):
        return SCHEMA_V1


#: 数值型字段——**不补齐**（保持键缺席）
#:
#: 为什么（批次四自测实测到的回归）：
#:   补齐把 `tokens_in` 填成 None 后，下游 `t.get('tokens_in', 0)` 返回 None
#:   （键已存在 ⇒ 默认值失效）⇒ `None + None` 抛 TypeError
#:   ⇒ `compute_metrics.compute()` 直接崩。
#:
#:   ⇒ 方案原文「缺失填 None 不报错」的落点必须**安全**：
#:     数值型字段保持**键缺席**（`get(key, 0)` 默认值照常生效），
#:     其余字段补 None（`.get(key)` 返回 None，符合「字段缺失」语义）。
NUMERIC_FIELDS = frozenset({
    'duration_ms', 'tokens_in', 'tokens_out', 'turns',
    'routing_confidence', 'confidence',
})


def ensure_trace_fields(rec: dict) -> dict:
    """按 TRACE_FIELDS 补齐缺失列，回填 schema_version。

    补齐策略（按字段类型分档，见 NUMERIC_FIELDS 注释）：
      · 数值型字段：**不补**（保持键缺席 ⇒ 下游 `get(key, 0)` 默认值生效）；
      · 其余字段：补 None（`.get(key)` 返回 None ⇒「字段缺失」可区分）。

    幂等：已有键的值**不被改动**（含显式的 None）。
    返回**同一个 dict 对象**（原地补齐），便于链式调用。
    """
    if not isinstance(rec, dict):
        return rec
    for f in TRACE_FIELDS:
        if f in rec or f in NUMERIC_FIELDS:
            continue
        rec[f] = None
    if rec.get('schema_version') is None:
        rec['schema_version'] = SCHEMA_V1
    return rec


def iter_trace_records(lines) -> tuple[list[dict], int]:
    """逐行解析 trace 文本 + 补齐字段。返回 (记录列表, 坏行数)。

    坏行只计数不抛异常——与既有 `load_traces` 口径一致（坏行是日志损坏，
    计数供报告标注；不因单行坏掉而让整份指标计算崩掉）。
    """
    import json as _json
    out: list[dict] = []
    bad = 0
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            d = _json.loads(line)
        except _json.JSONDecodeError:
            bad += 1
            continue
        if not isinstance(d, dict):
            bad += 1
            continue
        out.append(ensure_trace_fields(d))
    return out, bad


# ── outcome 枚举（唯一权威）──────────────────────────────────────────────
# 归一化后的合法值。写入端强制归一，读端按归一后值比较。
OUTCOME_VALUES = ('OK', 'PARTIAL', 'ERROR', 'BLOCKED', 'TIMEOUT',
                  'SILENT_FAILURE')

# 别名表：主理人按直觉写的各种同义值 → 规范值
OUTCOME_ALIASES = {
    'OK': 'OK', 'SUCCESS': 'OK', 'SUCCEED': 'OK', 'PASS': 'OK', 'DONE': 'OK',
    'ERROR': 'ERROR', 'FAILED': 'ERROR', 'FAIL': 'ERROR',
    'PARTIAL': 'PARTIAL', 'BLOCKED': 'BLOCKED', 'BLOCK': 'BLOCKED',
    'TIMEOUT': 'TIMEOUT', 'SILENT_FAILURE': 'SILENT_FAILURE',
}

# 读端兼容：历史 trace 里可能残留未归一的取值，读时同样归一
_READ_ALIASES = dict(OUTCOME_ALIASES)


def normalize_outcome(raw) -> str:
    """归一 outcome 取值（大小写不敏感）。未知值原样返回。"""
    if raw in (None, ''):
        return ''
    key = str(raw).strip().upper()
    return _READ_ALIASES.get(key, str(raw).strip())


def is_success(raw) -> bool:
    """判定一次交付是否成功（归一后 == OK）。

    这是读端的唯一成功判据——所有脚本必须走这里，否则会出现
    「写端写 SUCCESS / 读端认 OK」这类口径撕裂。
    """
    return normalize_outcome(raw) == 'OK'


def is_review_task_type(task_type) -> bool:
    # B9（2026-11-16）：包内暂未调用，但为公共 API（返工率分母口径），保留。
    """判定是否「审查类任务」——返工率的分母口径。

    判据（2026-11-04 H1 修复）：审查类 task_type 以 `review-` 开头，
    但历史上真实运行存在 task_type 漏标（空串）的情况；
    漏标会导致返工率整行消失且 exit 0（静默失效）。
    故此处只做「已知审查类」识别，不做「非审查类」排除——
    是否漏标由调用方用 warn_unclassifiable 单独告警。
    """
    return str(task_type or '').strip().startswith('review-')


# ── 审查类 task_type 白名单（SSOT，与 skills/task-router §1 对齐）────────
REVIEW_TASK_TYPES = (
    'review-structure', 'review-depth', 'review-citation',
    'review-style', 'review-score', 'review-design', 'review-visual',
    # B1-3（2026-11-04）：R4+R5 合并单次派工
    'review-proofread-score',
)

# ── 共享读端（2026-11-23 R-B2：坏行静默丢弃的根治）──────────────────────
# 此前 H3 修复（2026-11-04）只落到 compute_metrics.py 一个读端；budget_guard /
# record_trace tokens / contract_check 三个读端仍 `except JSONDecodeError: continue`
# 静默丢行 ⇒ 300K token 报 STATUS=OK、硬上限不触发（可靠性工程师 BLOCKER 实测）。
# 现把「返回 (records, bad)」模式收进 SSOT，四个读端统一调用。
def read_trace_lines(path):
    """读 trace.jsonl。返回 (有效记录列表, 坏行数)。

    坏行 = 无法作为执行记录使用的行。坏行不计入记录，但**必须显式返回计数**，
    由调用方决定如何告警——预算判定须让「数据不完整」可感知，不得静默。

    ★B3（2026-11-29 全库审计发现并修复）：坏行此前**只认「非 JSON 行」**
    （`except JSONDecodeError: bad += 1`）；**合法 JSON 但非 dict 的行**
    （`123` / `"abc"` / `null` / `[1,2]`）既不计坏行、也不被剔除，
    仍被 append 进 records ⇒ 下游按 dict 取键时
    `AttributeError: 'int' object has no attribute 'get'` **崩溃**。
    实测复现：5 行混合输入 ⇒ bad=1、records 含 4 个非 dict。
    受害下游（全部经由本 SSOT 读端）：`budget_guard.compute_budget`
    （`t.get(...)` 直接崩）、`record_trace.tokens_summary`（`rec.get(...)` 直接崩）、
    `contract_check._trace_records`（有 isinstance 过滤 ⇒ 不崩，但**静默丢弃**、
    不计数、不告警 ⇒ 证据分母缩小不可感知）。

    修法：**非 dict 的合法 JSON 也算坏行**——它同样无法作为执行记录使用，
    语义上与坏行一致。改在此处（SSOT）⇒ 四个读端一次性受益，
    且**返回签名 `(records, bad)` 不变** ⇒ 零调用方破坏。
    """
    import json as _json
    from pathlib import Path as _Path
    path = _Path(path)
    if not path.is_file():
        return [], 0
    records, bad = [], 0
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = _json.loads(line)
            except _json.JSONDecodeError:
                bad += 1
                continue
            # ★合法 JSON 但非 dict ⇒ 同样是坏行（见上方 B3 说明）
            if not isinstance(obj, dict):
                bad += 1
                continue
            records.append(obj)
    return records, bad

