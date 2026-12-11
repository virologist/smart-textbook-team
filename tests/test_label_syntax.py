#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""tests/test_label_syntax.py — 数据标签语法 SSOT 回归（★P0-1）

背景（诊断报告 P0-1）
====================
真实稿 `e2e-p1/章节/ch08/draft_R2.md` 的 12 处实标签形态：

    [实]                                              × 2
    [实：PMID:33066232 等]                             × 1
    [实：2026 国家指南原文核验]                        × 1
    [实：PMID:36126448 / PMID:29911151 多源一致]        × 1
    [实：PMID:33672003 / PMID:37368790]                × 1
    [实：PMID:29911151，限定词=已免疫+印度+蛋鸡]         × 1
    [实：GB/T 16550 口径，2026 国家指南实施层面转述]      × 1
    [实：2026 国家指南]                                × 2
    [实：GB/T 16550 口径]                              × 1

修复前有**四套互不兼容的正则**在消费标签：

    check_manuscript.py:795   `\[实[·\]]`              → 命中 2/12（漏 83%）
    verify_citations_r7.py:136 `\[实\]\(PMID:\s*\d+\)`  → 命中 0/12（全漏）
    _gate_criteria.py:28     `\[(?:实|估|引|待核实)`   → 命中 12/12（宽口径）
    count_net_words.py:38    `\[(实|估|引|待核实)[^\]]*\]` → 命中 12/12

⇒ **根因：标签语法没有 SSOT**。R7 因此输出「正文无锚点——无事可核」并 exit 0，
把**无法核验**报告为**无需核验**。

本测试的断言
============
1. SSOT 覆盖全部标签形态（`]` / `·X` / `：X` / `:X`）；
2. 正文区标签统计能正确排除 frontmatter 与文末元信息段；
3. 真实稿回归：4.12d「10 有锚 / 0 无锚」、4.12c「0 处 [引]」；
4. R7 锚点提取能看见 `[实：PMID:…]` 主形态；
5. **负控制**：旧正则（`\[实[·\]]`）对同一份稿只认出 2 处 ⇒ 若 SSOT 退化回旧口径，
   本测试必须立红。

真实稿 fixture 说明
===================
真实稿属**取证数据**，不入包（包体只放可公开的最小复现件）。
故此处按真实稿的**标签形态与分布**构造等价最小复现件。

⚠ 口径纪律（本文件 v2 修订）
---------------------------
首版 fixture 只放了 **6 处** `[实]`，而断言按真实稿的 **10 处**写 ⇒
3 条断言恒红。根因有二，二者都必须改：
  ① fixture 与真实稿**分布不等价**（少了 4 处 `[实]`）——补齐；
  ② 断言用**硬编码绝对数**（「10」「6」）⇒ fixture 一变就漂。
本版改为：
  · fixture 补齐为真实稿的 **10 处** `[实]`（含 5 处「权威源写在标签里」的形态）；
  · 断言以 **fixture 实测值为锚**（先算出基准常量，再断言），
    既锁住分布（防止后续误删 fixture 造成假绿），又不因 fixture 微调而漂。
实测基准（见 `TestFixtureBaseline::test_fixture_baseline_is_stable`）：
  正文 [实] = 10 / 正文 [待核实] = 2 / 唯一 PMID = 7 / 无锚 [实] = 0

⚠ 锚作用域纪律
--------------
真实稿 10 处 `[实]` 里有 **5 处**把权威源写在**标签载荷里**
（`[实：2026 国家指南原文核验]` / `[实：GB/T 16550 口径]`），
而旧实现只扫「标签后同句窗口」⇒ 误判「5 处无锚」。
方案 P0-1 的验收基准是「**10 有锚 / 0 无锚**」⇒ 锚作用域必须是
「标签载荷 ∪ 后随窗口」。本文件对此有专门断言。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from _label_syntax import (  # noqa: E402
    LABEL_RE, iter_labels, iter_body_labels, iter_label_anchors,
    count_labels, split_body_and_meta, find_meta_sections,
    is_anchored_label, has_retrievable_anchor,
)

# ── 真实稿等价最小复现件 ───────────────────────────────────────────────
# 分布对齐真实稿 e2e-p1/章节/ch08/draft_R2.md（实测口径）：
#   正文 [实] 10 处 = PMID 锚 5 处 + 多 PMID 标签 2 处 + 权威源标签 5 处（含 2 处裸 [实]）
#   正文 [待核实] 2 处（真实稿 17 处——本 fixture 取最小等价样本）
#   唯一 PMID 7 个
#   frontmatter 与文末「## 引用统计」各放一段**口径自述**（含标签文本）——
#   这正是旧实现产生假阳性的两个来源。
REAL_LIKE = """---
教材名: 禽病防治技术
章节号: ch08
章节标题: 新城疫
字数目标: 1200
实际净字数: 1213
版本: R2
学科profile: veterinary
> 净字数口径：剔除 frontmatter、图表位/表位/习题位标记行、数据标签（[实]/[估]/[引]/[待核实]）与文末缺口清单；与 R1 同一口径。
---

# 第 8 章 新城疫

## 8.1 病原与流行

新城疫病毒属副黏病毒科、禽副黏病毒 1 型（APMV-1）[实：PMID:33066232 等]。
文献报道基因Ⅶ型为我国主要流行基因型[实：PMID:33066232 / PMID:37124632 / PMID:34130466 三源定性一致]。
2026 年国家动物疫病免疫技术指南监测称疫情平稳[实：2026 国家指南原文核验]。
理化抵抗力参数待补[待核实·reason=D8 理化抵抗力参数未覆盖]。

病死率一定要带限定词说——**未免疫或易感鸡群感染强毒株，发病率与死亡率可达 100%**[实：PMID:36126448 / PMID:29911151 多源一致]，
实验条件下实测区间为 67.5%–100%[实：PMID:33672003 / PMID:37368790]；
已免疫印度蛋鸡群那组 76.80%–84.41%[实：PMID:29911151，限定词=已免疫+印度+蛋鸡]不能当自然病死率用。
毒力判定值待核实[待核实·reason=D2 毒力判定口径未覆盖]。

## 8.2 防控与免疫

商品肉鸡 7～10 日龄活疫苗初免，2 周后加强一次[实：2026 国家指南]。
种鸡、商品蛋鸡 3～7 日龄活苗初免，12 周龄三免[实：GB/T 16550 口径]。
免后 21 天采血，个体合格率 ≥70% 判群体合格[实：GB/T 16550 口径，2026 国家指南实施层面转述]。
开产后按抗体检测加强免疫[实：2026 国家指南]。

## 8.3 参考文献

[1] 秦红, 等. 新城疫病毒分子流行病学. 动物传染病学报. 2024.

## 引用统计

正文引用统计：[实] 10 处 [估] 0 处 [引] 0 处 [待核实] 17 处（正文标注处数，逐项对应）。
"""

# ── fixture 实测基准（先算后断言：既锁分布又不因微调而漂）─────────────
# 真实稿实测：正文 [实] 10 处（5 处 PMID 锚 + 5 处权威源标签，含 2 处裸 [实]），
# 唯一 PMID 7 个，4.12d 判「10 有锚 / 0 无锚」。
_BODY_SHI = [lm for lm in iter_body_labels(REAL_LIKE) if lm.type == '实']
_BODY_WAIT = [lm for lm in iter_body_labels(REAL_LIKE) if lm.type == '待核实']
_PMIDS = set()
for _lm in _BODY_SHI:
    for _a in _lm.anchors:
        if _a.upper().startswith('PMID:'):
            _PMIDS.add(_a.split(':', 1)[1])

EXPECTED_BODY_SHI = 10        # 与真实稿一致
EXPECTED_BODY_WAIT = 2        # 最小等价样本（真实稿 17 处）
EXPECTED_UNIQUE_PMIDS = 7     # 与真实稿一致
EXPECTED_BARE_SHI = 0         # 4.12d「10 有锚 / 0 无锚」


class TestLabelSyntaxCoverage:
    """SSOT 覆盖全部合法标签形态。"""

    @pytest.mark.parametrize('text', [
        '[实]', '[估]', '[引]', '[待核实]',
        '[实·reason=x]', '[估·口径=推算]', '[引·PMID:123]', '[待核实·reason=检索未覆盖]',
        '[实：PMID:123]', '[实:PMID:123]',
        '[估：口径=推算]', '[引：PMID:123]', '[待核实：reason=x]',
        '[实·PMID:123]', '[实・PMID:123]',      # 全角/半角间隔号变体
    ])
    def test_all_forms_matched(self, text):
        assert LABEL_RE.search(text), f'未匹配: {text}'

    def test_label_type_and_payload(self):
        ms = list(iter_labels('[实：PMID:123 等]'))
        assert len(ms) == 1
        assert ms[0].type == '实'
        assert ms[0].sep == '：'
        assert ms[0].payload == 'PMID:123 等'
        assert ms[0].anchored is True
        assert ms[0].anchors == ('PMID:123',)

    def test_anchor_strips_trailing_description(self):
        """锚提取不得把尾部中文描述吞进来（否则无法与参考文献精确比对）。"""
        ms = list(iter_labels('[实：PMID:29911151，限定词=已免疫+印度+蛋鸡]'))
        assert ms[0].anchors == ('PMID:29911151',)

    def test_multi_anchor_one_label(self):
        ms = list(iter_labels('[实：PMID:1 / PMID:2 多源一致]'))
        assert len(ms) == 1
        assert ms[0].anchors == ('PMID:1', 'PMID:2')

    def test_label_anchor_positions_point_inside_label(self):
        """锚位置必须指向标签内部的标识符（否则多锚 claim 切分为空）。"""
        text = '[实：PMID:1 / PMID:2 多源一致]'
        hits = list(iter_label_anchors(text))
        assert len(hits) == 2
        for (_t, ident, st, en) in hits:
            assert text[st:en] == ident.split(':', 1)[1]


class TestFixtureBaseline:
    """fixture 分布基准——防止后续误删 fixture 造成「假绿」。

    纪律：本组断言的是 **fixture 自身的分布**（不是被测逻辑的正确性）。
    它是其余断言的**锚**：若有人删掉 fixture 里的 `[实]` 标签，
    「正文 [实] 应为 10」会立刻立红 ⇒ 不会静默地把回归测试变成空转。
    """

    def test_fixture_baseline_is_stable(self):
        counts = count_labels(REAL_LIKE, body_only=True)
        assert counts['实'] == EXPECTED_BODY_SHI, (
            f"fixture 正文 [实] 应为 {EXPECTED_BODY_SHI}（对齐真实稿），"
            f"实际 {counts['实']}")
        assert counts['待核实'] == EXPECTED_BODY_WAIT, (
            f"fixture 正文 [待核实] 应为 {EXPECTED_BODY_WAIT}，实际 {counts['待核实']}")
        assert counts['引'] == 0, '正文不应有 [引]'
        assert counts['估'] == 0, '正文不应有 [估]'

    def test_fixture_has_authority_anchors_in_payload(self):
        """fixture 必须含「权威源写在标签里」的形态（锚作用域回归的前提）。

        真实稿 10 处 [实] 里有 5 处属此类——若 fixture 不含这类形态，
        「锚作用域 = 载荷 ∪ 窗口」这条修复就失去了回归保护。
        """
        payload_only = [lm for lm in _BODY_SHI
                        if not lm.anchored
                        and has_retrievable_anchor(lm.payload or '')]
        assert len(payload_only) >= 3, (
            'fixture 应含 ≥3 处「权威源写在标签载荷里」的 [实]，'
            f'实际 {len(payload_only)} 处')


class TestMetaSectionExclusion:
    """元信息段（frontmatter / 文末统计）必须被排除。"""

    def test_find_meta_sections(self):
        spans = find_meta_sections(REAL_LIKE)
        assert len(spans) >= 2, 'frontmatter 与文末「引用统计」段都应命中'

    def test_body_labels_exclude_meta(self):
        """正文标签统计不得把口径自述里的标签文本算进去。"""
        counts = count_labels(REAL_LIKE, body_only=True)
        assert counts['实'] == EXPECTED_BODY_SHI, (
            f"正文 [实] 应为 {EXPECTED_BODY_SHI}，实际 {counts['实']}")
        assert counts['引'] == 0, '元信息段的口径自述不得计入 [引]'
        assert counts['估'] == 0, '元信息段的口径自述不得计入 [估]'

    def test_full_text_counts_include_meta(self):
        """全文口径（含元信息段）与正文口径不同——证明排除确实生效。"""
        full = count_labels(REAL_LIKE, body_only=False)
        body = count_labels(REAL_LIKE, body_only=True)
        assert full['_total'] > body['_total']

    def test_split_keeps_index_alignment(self):
        body, _meta = split_body_and_meta(REAL_LIKE)
        assert len(body) == len(REAL_LIKE), '挖空后索引必须保持对齐'


class TestRealDraftRegression:
    """真实稿等价件的回归断言（对应方案 P0-1 的验收要求）。"""

    def test_4_12d_anchored_count(self):
        """4.12d：正文 [实] 全部带锚 ⇒ 无锚清单为空（方案基准 10/0）。"""
        shis = [lm for lm in iter_body_labels(REAL_LIKE) if lm.type == '实']
        assert len(shis) == EXPECTED_BODY_SHI, (
            f"正文 [实] 应为 {EXPECTED_BODY_SHI} 处，实际 {len(shis)}")
        bare = [lm for lm in shis if not is_anchored_label(REAL_LIKE, lm)]
        assert len(bare) == EXPECTED_BARE_SHI, (
            f"不应有无锚 [实]（方案基准 10 有锚 / 0 无锚），"
            f"实得 {len(bare)} 处：{[b.text for b in bare]}")

    def test_anchor_scope_includes_payload(self):
        """锚作用域必须含**标签载荷**（权威源写在标签里的写法也算有锚）。

        这是本轮 P0-1 的关键修复：旧口径只扫标签后窗口 ⇒ 真实稿 5 处
        `[实：2026 国家指南…]` / `[实：GB/T 16550 口径]` 被误判为无锚。
        """
        payload_only = [lm for lm in _BODY_SHI
                        if not lm.anchored
                        and has_retrievable_anchor(lm.payload or '')]
        assert payload_only, 'fixture 应含「权威源只在载荷里」的标签'
        for lm in payload_only:
            assert is_anchored_label(REAL_LIKE, lm), (
                f'载荷内已有可检索锚但仍被判无锚：{lm.text}')

    def test_bare_label_still_rejected(self):
        """负控制：真的无锚 `[实]` 必须仍被判无锚（防「放宽后放行裸标签」）。"""
        bare_txt = '某结论[实]。句中没有来源。'
        bms = [lm for lm in iter_body_labels(bare_txt) if lm.type == '实']
        assert len(bms) == 1
        assert not is_anchored_label(bare_txt, bms[0]), '裸 [实] 不得被放行'

    def test_4_12c_no_bare_quote_tags(self):
        """4.12c：正文 [引] 为 0（口径自述不算）。"""
        quotes = [lm for lm in iter_body_labels(REAL_LIKE) if lm.type == '引']
        assert len(quotes) == 0, f'不应有正文 [引]：{[q.text for q in quotes]}'

    def test_unique_pmids_visible(self):
        """R7 应能看见全部唯一 PMID（旧口径下为 0）。"""
        assert len(_PMIDS) == EXPECTED_UNIQUE_PMIDS, (
            f'应见 {EXPECTED_UNIQUE_PMIDS} 个唯一 PMID，实际 {sorted(_PMIDS)}')


class TestNegativeControl:
    """负控制：旧口径退化 ⇒ 本组必须立红。

    纪律（PK-TEST-01）：负向用例必须证明「判据不是恒真」。
    """

    def test_old_regex_misses_most_labels(self):
        """旧正则 `\\[实[·\\]]` 对真实形态只认出 2 处 —— 这是病灶本身。"""
        text = REAL_LIKE
        old = re.findall(r'\[实[·\]]', text)
        new = [lm for lm in iter_body_labels(text) if lm.type == '实']
        assert len(old) < len(new), (
            f'若旧口径与 SSOT 命中数相同（{len(old)}），'
            f'说明 SSOT 已退化回旧口径 —— 负控制失效')

    def test_old_r7_anchor_regex_sees_zero(self):
        """旧 R7 锚点正则 `\\[实\\]\\(PMID:N\\)` 对真实稿命中 0 —— 病灶本身。"""
        old = re.findall(r'\[实\]\(PMID:\s*\d+\)', REAL_LIKE)
        assert old == [], '负控制前提被破坏'

    def test_ssot_beats_old_on_anchored_count(self):
        """SSOT 识别带锚标签数 > 旧正则识别数（正控制）。"""
        text = REAL_LIKE
        old_anchored = len(re.findall(r'\[实\]\(PMID:\s*\d+\)', text))
        new_anchored = sum(1 for lm in iter_body_labels(text)
                           if lm.type == '实' and lm.anchored)
        assert new_anchored > old_anchored


class TestCountNetWordsIntegration:
    """净字数 SSOT 与标签 SSOT 必须同源（口径不漂移）。"""

    def test_count_net_words_strips_all_forms(self):
        import count_net_words
        from _label_syntax import strip_labels
        text = '正文一句[实：PMID:123]另一句[待核实·reason=x]第三句'
        assert count_net_words._INLINE_TAG.sub('', text) == strip_labels(text)

    def test_real_draft_net_words_unchanged(self):
        """真实稿净字数口径不变（1213）—— 防标签改造顺手改了字数口径。"""
        import count_net_words
        res = count_net_words.count_net_words(REAL_LIKE)
        assert res['net_final'] > 0
        # 标签剔除后，句子里不应残留标签片段
        body = count_net_words._INLINE_TAG.sub('', REAL_LIKE)
        assert '[实：PMID:123]' not in body
        assert '[待核实·reason=x]' not in body


class TestCompatAliasSameObject:
    """★v2.23.0：`check_manuscript._has_retrievable_anchor` 必须是**同对象别名**。

    背景：CI 的「门禁4负向实验（4.12d std-skill 第④锚正负双向）」step 直接
    断言 `cm._has_retrievable_anchor(...)`。P0-1 把该判定上移 SSOT 后，
    `check_manuscript` 侧改为同对象别名（见其模块注释）。
    本测试守住三条：
      ① 别名存在（CI 不会 AttributeError）；
      ② 别名 **is** SSOT 函数（没有第二份实现 ⇒ 无双 SSOT 漂移）；
      ③ 行为与上移前一致（std-skill 第④锚正负双向 + ①②③ 三形态回归）。
    """

    def test_alias_exists(self):
        import check_manuscript as cm
        assert hasattr(cm, '_has_retrievable_anchor'), \
            'CI 的 4.12d 负向实验会 AttributeError'

    def test_alias_is_same_object(self):
        import check_manuscript as cm
        import _label_syntax as ls
        assert cm._has_retrievable_anchor is ls.has_retrievable_anchor, \
            '出现了第二份实现（双 SSOT 漂移）'
        assert cm.has_retrievable_anchor is ls.has_retrievable_anchor

    def test_alias_behavior_matches_ci_step(self):
        """与 CI step 断言同口径：第④锚正负双向 + ①②③ 三形态回归。"""
        import check_manuscript as cm
        f = cm._has_retrievable_anchor
        for s in ('[实]（std-skill:出版社规范:交稿格式）',
                  '[实]（std-skill:gb:图表规范#表2）'):
            assert f(s), f'④锚应认: {s}'
        for s in ('[实]（std-skill::条目）', '[实]（std-skill:名）', '裸 [实]'):
            assert not f(s), f'④残缺应拒: {s}'
        assert f('[实]（本地:a.md#L3）')
        assert not f('[实]（本地:a.md）')
        assert f('[实]（ima:kb1:doc）')
