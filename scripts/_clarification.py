#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""_clarification.py — 需求澄清「5 项输入」判定 SSOT（单一事实源）

方案 P2-4「需求澄清协议扩到全部成员（不止 architect）」
======================================================
  触发原因：LE-20261015-06 记录「需求澄清协议只覆盖 architect」——
  `didactic-architect` 有「苏格拉底双轨追问 + 5 项输入齐备即跳过」，
  而 writer / examiner / designer **无同类协议**
  ⇒ 需求缺失只能在下游暴露（写完才发现不知道写给谁、不知道写多少字）。

  改动① 抽 `references/clarification-protocol.md`（本模块是该文件的机械执行体）
  改动③ `stt.py spawn` 在装配时检查任务包是否声明了 5 项输入，
        缺则注入「先向主理人提 NEED_INPUT」条款

本模块提供
==========
  · `REQUIRED_INPUTS`  —— 5 项输入的 SSOT 清单（顺序即协议 §1 表序）
  · `check_task_inputs(task_text)` —— 判任务包声明了哪几项 ⇒ 缺哪几项
  · `build_need_input_clause(missing)` —— 生成注入 spawn 文案的 NEED_INPUT 条款

判定口径（与协议 §1 一致）
========================
  · 「已声明」= 任务包文本里出现该项的**声明键**且其值非空非占位；
  · 占位符（TBD / 待定 / 待补 / xxx / <...> / 按常规 / 视情况而定）
    一律判**未给出**（与协议「未声明 ≠ 已知」一致）；
  · 键名匹配大小写不敏感，支持中英文与下划线/连字符变体。

为什么是 SSOT
============
  协议文件（人读）与本模块（机械）必须同源：若两处各写一份清单，
  协议改了模块没改 ⇒ 装配时按旧清单判定 ⇒ 又是一处「协议改了、执行体没跟上」
  （与本包记载的老病同源）。故：本模块是协议 §1 的**唯一机器可读副本**，
  协议文件与本模块不一致时以本模块为准并须同步修协议。
"""
from __future__ import annotations

import re

#: 5 项输入的 SSOT 清单：(规范名, 键名别名元组, 人类可读说明)
REQUIRED_INPUTS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ('教材名与学段', ('教材名', '教材名称', 'textbook', 'textbook_name',
                    '学段', 'audience', 'audience_level', 'stage',
                    '教材名与学段'),
     '教材名 + 学段（学段取 audience-profiles §0 四档枚举之一）'),
    ('教学时数', ('教学时数', '学时', '课时', 'teaching_hours', 'hours',
                 'class_hours'),
     '数值 >0，可带单位（如「4 学时/章」）'),
    ('字数目标', ('字数目标', '目标字数', 'word_count', 'target_words',
                 'words', '字数'),
     '数值 >0，可带单位（如「3000 字/节」）'),
    ('知识域清单', ('知识域', '知识域清单', 'knowledge_scope', 'knowledge_domains',
                   'domains', 'scope'),
     '≥1 个知识域（对应 chapter_design §B 的数据需求来源）'),
    ('读者已有基础', ('读者已有基础', '读者基础', '已有基础', 'prerequisites',
                     'prior_knowledge', 'learner_baseline', '基础'),
     '明确的前置知识水平声明（含「零基础」也算声明）'),
)

#: 占位符（判「未给出」）
_PLACEHOLDERS = {
    'tbd', 'todo', 'to do', 'n/a', 'na', 'null', 'none', 'xxx', 'xx',
    '待定', '待补', '待填', '待明确', '待确认', '暂无', '无', '略',
    '按常规', '视情况而定', '酌情', '自定', '参考', '占位',
}

#: 明显占位形态：<...> / {{...}} / [...] / 【...】
_RE_ANGLE_PLACEHOLDER = re.compile(r'^[<\[【{].*[>\]】}]$')


def _norm_key(s: str) -> str:
    """键名归一：小写 + 去下划线/连字符/空格。"""
    return re.sub(r'[\s_\-]+', '', s.strip().lower())


def _is_placeholder(v: str) -> bool:
    """判占位值（空 / 占位符 / 尖括号包裹）。"""
    s = v.strip()
    if not s:
        return True
    if _RE_ANGLE_PLACEHOLDER.match(s):
        return True
    return _norm_key(s) in _PLACEHOLDERS


def _declared_values(task_text: str, aliases: tuple[str, ...]) -> list[str]:
    """从任务包文本里抽某输入项的声明值（多行/多形态命中都收）。

    命中形态：
      ① `键: 值` / `键：值`（行首或 `-`/`*` 后）
      ② JSON 形态 `"键": "值"`
      ③ 表格形态 `| 键 | 值 |`
    """
    out: list[str] = []
    norm_aliases = {_norm_key(a) for a in aliases}
    for raw in task_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        # ③ 表格行
        if line.startswith('|') and line.count('|') >= 2:
            cells = [c.strip() for c in line.strip('|').split('|')]
            if len(cells) >= 2 and _norm_key(cells[0]) in norm_aliases:
                out.append(cells[1])
                continue
        # ① 行首键值（允许前置列表符号）
        m = re.match(r'^[-*+]\s*([^:：]{1,40})\s*[:：]\s*(.+)$', line)
        if m and _norm_key(m.group(1)) in norm_aliases:
            out.append(m.group(2))
            continue
        m = re.match(r'^([^:：]{1,40})\s*[:：]\s*(.+)$', line)
        if m and _norm_key(m.group(1)) in norm_aliases:
            out.append(m.group(2))
            continue
        # ② JSON 形态
        for a in aliases:
            na = re.escape(a)
            m = re.search(r'["\']' + na + r'["\']\s*:\s*(.+?)(?:,|\n|})', line)
            if m:
                out.append(m.group(1).strip().strip('"\''))
    return out


def check_task_inputs(task_text: str) -> dict:
    """检查任务包声明了 5 项输入中的哪几项。

    返回：
      {
        'declared': [规范名, ...],
        'missing':  [规范名, ...],
        'ok': bool,          # 5 项齐备
        'details': {规范名: {'values': [...], 'given': bool}},
      }
    """
    details: dict[str, dict] = {}
    declared: list[str] = []
    missing: list[str] = []
    for canon, aliases, _desc in REQUIRED_INPUTS:
        vals = _declared_values(task_text, aliases)
        # 只要有**一个**非占位值 ⇒ 视为已声明
        given = any(not _is_placeholder(v) for v in vals)
        details[canon] = {'values': vals, 'given': given}
        if given:
            declared.append(canon)
        else:
            missing.append(canon)
    return {
        'declared': declared,
        'missing': missing,
        'ok': not missing,
        'details': details,
    }


def build_need_input_clause(missing: list[str]) -> str:
    """生成注入 spawn 文案的 NEED_INPUT 条款（缺项清单 + 处置指令）。

    条款须明确：
      · 缺哪几项（逐项列出 + 每项的补法要求）
      · 出口形态（`status: blocked` + `issues: NEED_INPUT:<缺项>`）
      · 禁止猜测式开工
    """
    if not missing:
        return ''
    desc = {c: d for c, _a, d in REQUIRED_INPUTS}
    lines = [
        '',
        '【需求澄清前置闸门｜★P2-4 五项输入未齐备（协议 SSOT：'
        'references/clarification-protocol.md）】',
        '本任务包**未声明齐全** 5 项输入（教材名与学段 / 教学时数 / 字数目标 / '
        '知识域清单 / 读者已有基础）。缺失项：',
    ]
    for m in missing:
        lines.append(f'  · **{m}** —— 须补：{desc.get(m, "")}')
    lines += [
        '',
        '⚠️ **执行要求（不得猜测式开工）**：',
        '① 先**自查**能否从任务包 / chapter_design / 检索产物推定上述缺项——'
        '能查到的先自查，不要甩给主理人；',
        '② 仍缺的 ⇒ 走 **NEED_INPUT 出口**：回传信封 `status: blocked` + '
        '`issues` 含 `NEED_INPUT:<缺失项名>`（逐项列），并给出「主理人补齐」'
        '或「成员可自查来源」的建议补法；',
        '③ **在 blocked 状态下不得继续产出正文**（含草稿）——'
        '需求不明的产出 = 返工，且会污染契约核对。',
        '⚠️ 5 项齐备时**跳过澄清直接开工**（协议 §2 跳过规则）。',
    ]
    return '\n'.join(lines)
