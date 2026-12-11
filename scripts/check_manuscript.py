#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_manuscript.py — 大学教材书稿校验器（门禁 4）

==============================================================================
校验交付书稿的 md（源）与 docx（交付）两套产物是否合规。
判据来源：skills/manuscript-delivery/SKILL.md §4「校验项（门禁 4）」。

用法
------------------------------------------------------------------------------
  python3 scripts/check_manuscript.py --work-root "$WORK_ROOT" --chapter ch01
  python3 scripts/check_manuscript.py --work-root "$WORK_ROOT" --chapter ch01 --strict
  python3 scripts/check_manuscript.py --work-root "$WORK_ROOT" --chapter ch01 --json

退出码
------------------------------------------------------------------------------
  0 全部通过（可能有 WARN）
  1 --strict 下存在 FAIL（或 --require-raster 下存在未栅格化图表）
  2 输入缺失（交付 md 或 docx 找不到）

判据
------------------------------------------------------------------------------
  4.0 frontmatter 七项必填
  4.1 md 标题层级无跳级（# 后直接 ###）
  4.2 图/表题注编号连续，且与图位一一对应
  4.3 交叉引用目标可解析（[见 §1.2] / [见图 1-3]）
  4.4 参考文献编号连续 + 基本格式合规
  4.5 docx 可打开 + 标题层级完整
  4.6 md 与 docx 图数一致（docx 媒体数 == 栅格化成功数）
  4.7 净字数 ±5%（以 count_net_words.py 脚本值为准）
  4.8 习题位编号连续 / 4.9 思政融入点存在
  4.10 数据图 notebook（assets/{图号}.ipynb 存在且 cell 结构合规；v1.1.0 补实现）
  4.11 术语一致性（对照 profile §5.1 术语表，三级查找：禁用写法零出现/别名并存/首见；v1.1.0 补实现）
  4.12 溯源表（存在 + 唯一标识符全覆盖 + 4.12d 逐处锚定；v1.1.0 补实现）
  4.13 修订态完整性（4.13a 标记成对合法 / 4.13b md==docx 修订数 / 4.13c 校稿结论；v1.1.0 新增）
  4.14 R5 硬门槛（r5-score.json 存在时：total≥80 ∧ total==Σ(维度×权重)/100 ∧
       权重和==100 ∧ 每维 ≥1 证据位置；不存在 → N/A 不阻塞——ADR-05 硬门槛落盘）
==============================================================================
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# ★P0-1（2026-12-11）：数据标签语法 SSOT——所有标签识别统一走这里，
#   杜绝「四套正则各自定义什么算标签」导致的漏检与假阳性。
# ★P0-1 补齐：可检索锚判定也上移到 SSOT（锚作用域 = 标签载荷 ∪ 后随窗口），
#   原私有副本的实现已删除——同一概念只允许一份定义。
from _label_syntax import (  # noqa: E402 — scripts 同目录
    iter_body_labels, split_body_and_meta, RE_SOURCE_ANCHOR, RE_OBSIDIAN, RE_LOCAL_FILE, RE_IMA, is_anchored_label, extract_anchor_identifiers,
    has_retrievable_anchor,
)

# ★v2.23.0 兼容别名（**指向同一函数对象，不是第二份实现**）。
#
# 为什么保留：CI 的「门禁4负向实验（4.12d std-skill 第④锚正负双向）」step
# 直接断言 `cm._has_retrievable_anchor(...)`。P0-1 删除该私有实现后，
# 该 step 报 `AttributeError: module 'cm' has no attribute '_has_retrievable_anchor'`。
# 而修改 `.github/workflows/` 需要 GitHub Token 的 `workflow` scope（当前
# OAuth App 仅有 gist/read:org/repo）⇒ 无法在代码侧修 CI。
#
# ⇒ 用**同对象别名**兼顾两边：
#   · CI 旧引用可用（属性存在、行为与上移前完全一致）；
#   · 「同一概念一份定义」不被破坏——`_has_retrievable_anchor is
#     has_retrievable_anchor` 恒为 True，没有第二份实现；
#   · 防「悄悄自造第二份副本」由 tests/test_label_syntax.py 的同一性断言守护
#     （见 `test_alias_is_same_object`）。
_has_retrievable_anchor = has_retrievable_anchor

try:
    from count_net_words import count_net_words  # 复用既有 SSOT，禁止自行重算
except ImportError:  # pragma: no cover
    count_net_words = None

# 必须 re.M：`^…$` 缺省只匹配整串首尾，标题行将永不命中
# 多行模式说明：凡用 `^…$` 且需逐行判定的正则，一律带 re.M。
# 缺省时 `^`/`$` 只匹配整串首尾 → 判据静默失效（曾致 4.1「无任何标题」误报）。
RE_HEADING = re.compile(r"^(#{1,6})\s+(.*)$", re.M)
RE_FIGURE_SLOT = re.compile(r"\[图\s*(\d+)-(\d+)：([^\]]*)\]")
RE_TABLE_SLOT = re.compile(r"\[表\s*(\d+)-(\d+)：([^\]]*)\]")
# 题注行：行首直接是「图/表」+ 编号。**不允许 `[` 前缀**——
# 否则图位行 `[图 1-1：标题]` 会被同时计为「图位」和「题注」，
# 造成重复计数 → 4.2b 误报断号（实测：断号处 [(1,1)]）。
# 图位由 RE_FIGURE_SLOT / RE_TABLE_SLOT 单独识别，两者互不重叠。
RE_CAPTION_LINE = re.compile(r"^\s*(图|表)\s*(\d+)-(\d+)", re.M)
RE_XREF_SEC = re.compile(r"\[见\s*§(\d+(?:\.\d+)*)\]")
RE_XREF_FIG = re.compile(r"\[见图\s*(\d+)-(\d+)\]")
RE_REF_ITEM = re.compile(r"^\[(\d+)\]\s+(.*)$", re.M)
RE_YEAR = re.compile(r"(1[89]\d{2}|20\d{2})")
# ── 习题位标记（v2.9.0 口径统一，2026-11-05 R3-遗留 L1a）────────────────────
# 【书稿层唯一合法形式】`[习题 {章}-{序}]` —— 判据 4.8（编号连续）/ 4.8b（格式合规）。
#
# 【为什么曾有第二套形式】subject-writer.md 历史上规定书稿里写
#   `[习题位 {节号}：{Bloom 层级}×{题数}]`（节号 + Bloom + 题数），
# 而 chapter-structure.md / veterinary.md / manuscript-delivery §1.3 /
# 本检查器 RE_EXERCISE / compute_metrics C9 五处一律用 `[习题 {章}-{序}]`。
# ⇒ writer 按自己规范写的习题位，RE_EXERCISE **永远匹配不到**
#   ⇒ 判据 4.8 恒走「本章无 [习题 X-Y] 标记」WARN 分支
#   ⇒ 习题位缺失/断号永不被拦（真实病灶，stt-diag-20261101/B/findings-B.md:202）。
#
# 【两套形式的层级归属（v2.9.0 裁决）】
#   · 设计层 chapter_design §C：按**节**分配梯度题 → 保留「节号 + Bloom + 题数」
#     结构化语义（这正是 didactic-architect 契约要求的 `习题位预留`）。
#   · 书稿层 draft/delivery：按**全章习题流水号**编号 → `[习题 {章}-{序}]`，
#     与图位/表位同一套编号学，判据 4.8 可机械校验连续性。
#   落位时由 writer 做「节级设计 → 全章流水号」的映射。
#
# 【为何必须显式判 legacy 为 FAIL，而不是继续无视】
#   legacy 形式若不被识别，真实稿件里已存在的习题位（e2e_ch06 5 处 /
#   ch08 e2e 5 处 / fixtures ch03 1 处）就是**静默隐身**的——
#   章节「看起来有习题」，但 4.8 与 C9 都当它不存在。
#   「失败必须显式报错，不得静默放行」⇒ legacy 必须被 4.8b 抓出来并给出迁移指引。
RE_EXERCISE = re.compile(r"\[习题\s*(\d+)-(\d+)\]")
# legacy 形式：`[习题位 {节号}：{Bloom}×{题数}]`；节号形如 6.1 / 3.2
RE_EXERCISE_LEGACY = re.compile(r"\[习题位\s*(\d+(?:\.\d+)*)\s*[：:][^\]]*\]")
# 书稿层习题位的规范形态（供报告文案引用；**非 f-string**——`{章}` 会被当占位符）
EXERCISE_CANON_FORM = "[习题 {章}-{序}]"
RE_IDEOLOGY = re.compile(r"\[思政·([^\]]+)\]")
# frontmatter 七项（书稿元数据，见 manuscript-delivery §1.2）
FM_REQUIRED = ["教材名", "章节号", "章节标题", "字数目标", "实际净字数", "版本", "学科profile"]
# ── v1.1.0 新增判据的正则 ──
# 修订标记（与 build_manuscript.RE_REVISION 同源；re.S 因回流后 pandoc 折行）
RE_REVISION = re.compile(
    r"\[(?P<text>[^\]]+)\]\{(?P<kind>\.insertion|\.deletion)\s+"
    r'author="(?P<author>[^"]*)"\s+date="(?P<date>[^"]*)"\}',
    re.S,
)
RE_PROOFREAD_SECTION = re.compile(r"^##\s+校稿结论\s*$", re.M)
RE_PROOFREAD_VERDICT = re.compile(r"^\s*[-*]?\s*\**\s*结论\**[:：]\s*(\S+)", re.M)
# 数据图位识别（非纯示意）：兼容「数据来源：」「数据来源=」「数据来源 =」三种官方写法
# （R5 红队：manuscript-delivery §2 官方示例用「数据来源=」，只认冒号会整类逃检）
RE_DATA_FIG_HINT = re.compile(r"数据来源\s*[:：=]\s*(?!纯示意)")

# ── ADR-03 反幻觉加固（2026-11-01 批次 B2）──────────────────────────────
# 本地知识源四形态的可检索锚（Tier 0 与 PMID/DOI 同等可核验地位，
# 见 literature-scout「五层降级」Tier 0 / citation-verify §4d）——
# ★P0-1（2026-12-11）：四形态正则与「可检索」判定已上移到 SSOT
#   `_label_syntax`（RE_OBSIDIAN / RE_LOCAL_FILE / RE_IMA / RE_STD_SKILL /
#   has_retrievable_anchor），本模块只 import，不再私藏副本。
#
# 4.13a 的显式放行标签：整段/整章新增须声明，不能靠「全局单侧」计数巧合放行
RE_WHOLE_NEW = re.compile(r"\[整段新增\]")
# 「## …新增」小节标题（4.13a 放行条件 c：新增章节区）
RE_NEW_SECTION = re.compile(r"^#{2,4}\s*[^\n]*新增[^\n]*$", re.M)



# ★P0-4（2026-12-11）：相位感知——「门禁 4」在不同相位下语义不同。
#
# 【病灶】门禁 4 是 DELIVER 相位的**终审门**，但历史上它只有一种口径：
#   所有 FAIL 一律算 FAIL、--strict 一律 exit 1。缺陷有二：
#   ① **早跑假红**：PRODUCE / VERIFY / PROOFREAD 中途跑门禁 4，
#      会因「docx 还没生成」「溯源表还没转写」「校稿结论还没出」等
#      **尚未发生**的交付态缺项而判 FAIL——但那些缺项此刻本就不该存在。
#      结果：早跑得到的结论恒为「一堆 FAIL」，无法用于诊断当前轮次的真实问题。
#   ② **口径不可辨**：输出里 FAIL 与「本阶段本来就没有」的缺项混在一起，
#      人读不出哪些是「真缺陷」哪些是「还没到那一步」。
#
# 【新语义】判据 ID → 归属相位。`--phase` 指定当前相位：
#   · 归属相位 == 当前相位（或晚于当前相位的交付态判据）→ 保持 FAIL 语义；
#   · 归属相位晚于当前相位 → 降级为 WARN（detail 前缀「早跑豁免：」）；
#   · --phase 不给 → 保持历史口径（全部 FAIL），**不破坏既有调用方**。
#
# 【相位归属怎么定】按「该判据要求的产物在哪个相位才必然存在」：
#   · 4.0 frontmatter / 4.1 标题 / 4.3 交叉引用 / 4.8 习题位 / 4.9 思政
#     → PRODUCE-R1（写作期即必须成立）
#   · 4.2 题注 ↔ 图位一一对应 → VISUALIZE（题注由 VISUALIZE 产出，
#     PRODUCE 相位天然缺失 ⇒ 与 P0-3 同源的相位错配，这里一并归位）
#   · 4.4 参考文献 → ASSEMBLE
#   · 4.5/4.6 docx 与图数 → DELIVER
#   · 4.10 数据图 notebook → VISUALIZE
#   · 4.11 术语 → PRODUCE-R1
#   · 4.12 溯源表 / 4.12b / 4.12d → ASSEMBLE
#   · 4.13a 修订标记 → PROOFREAD-R4；4.13b md==docx 修订数 → DELIVER；
#     4.13c 校稿结论 → ASSEMBLE（PROOFREAD 转写）
#   · 4.14 R5 硬门槛 → PROOFREAD-R5
PHASE_ORDER = [
    "PRODUCE-R1", "VERIFY-R1", "PRODUCE-R2", "VERIFY-R2",
    "PRODUCE-R3", "VERIFY-R3", "PROOFREAD-R4", "PROOFREAD-R5",
    "CONSOLIDATION", "VISUALIZE", "ASSEMBLE", "DELIVER", "LEARN",
]

# 判据 ID（精确或前缀）→ 该判据「归属相位」（即产物在哪个相位才必然存在）
_CRIT_PHASE: dict[str, str] = {
    "4.0": "PRODUCE-R1", "4.1": "PRODUCE-R1", "4.3": "PRODUCE-R1",
    "4.4": "ASSEMBLE", "4.4a": "ASSEMBLE", "4.4b": "ASSEMBLE",
    "4.7": "PRODUCE-R1", "4.8": "PRODUCE-R1", "4.8b": "PRODUCE-R1",
    "4.9": "PRODUCE-R1", "4.10": "VISUALIZE", "4.10e": "VISUALIZE",
    "4.11": "PRODUCE-R1",
    "4.12": "ASSEMBLE", "4.12b": "ASSEMBLE", "4.12c": "ASSEMBLE",
    "4.12d": "PRODUCE-R1",
    "4.13a": "PROOFREAD-R4", "4.13b": "DELIVER", "4.13c": "ASSEMBLE",
    "4.13d": "DELIVER",
    "4.14": "PROOFREAD-R5",
    "4.5": "DELIVER", "4.5d": "DELIVER",
    "4.6a": "DELIVER", "4.6b": "DELIVER", "4.6c": "DELIVER", "4.6d": "DELIVER",
}
# 4.2 题注判据：归 VISUALIZE 相位（题注由 VISUALIZE 产出）。
#   ★P0-4：与 P0-3 同源问题——PRODUCE 相位书稿只有图位、无题注，
#   4.2a「每个图位都有对应图题注」恒 FAIL ⇒ 早跑假红。
_CRIT_PHASE["4.2-图"] = "VISUALIZE"
_CRIT_PHASE["4.2-表"] = "VISUALIZE"
_CRIT_PHASE["4.2a-图"] = "VISUALIZE"
_CRIT_PHASE["4.2a-表"] = "VISUALIZE"
_CRIT_PHASE["4.2b-图"] = "VISUALIZE"
_CRIT_PHASE["4.2b-表"] = "VISUALIZE"


def _crit_phase(cid: str) -> str | None:
    """判据 ID → 归属相位；精确命中优先，其次按「长前缀 + 段首」兜底。"""
    if cid in _CRIT_PHASE:
        return _CRIT_PHASE[cid]
    # 段首匹配：4.12d → 4.12；4.6a → 4.6（但 4.6 已在表中，会先被精确命中）
    for k, v in _CRIT_PHASE.items():
        if cid.startswith(k + "."):
            return v
    return None


class Result:
    """判据结果容器。

    ★P0-4：`phase` 生效时，「归属相位晚于当前相位」的 FAIL 自动降级为 WARN
    （detail 前缀「早跑豁免：」），用于区分「真缺陷」与「还没到那一步的交付态缺项」。
    """

    def __init__(self, phase: str | None = None):
        self.items: list[dict] = []
        self.phase = phase or ""
        self._phase_idx = (PHASE_ORDER.index(phase)
                           if phase in PHASE_ORDER else -1)

    def _demote(self, cid: str, level: str, detail: str) -> tuple[str, str]:
        """相位早跑豁免：返回 (level, detail)。"""
        if level != "FAIL" or self._phase_idx < 0:
            return level, detail
        cp = _crit_phase(cid)
        if not cp or cp not in PHASE_ORDER:
            return level, detail
        ci = PHASE_ORDER.index(cp)
        if ci <= self._phase_idx:
            return level, detail
        return "WARN", (f"早跑豁免（该判据归属 {cp} 相位，当前 {self.phase}）；"
                       + (detail or ""))

    def add(self, cid: str, desc: str, ok: bool, detail: str = "", level: str = "FAIL"):
        if ok:
            self.items.append({"id": cid, "desc": desc, "ok": True,
                               "detail": detail, "level": "PASS"})
            return
        lv, dt = self._demote(cid, level, detail)
        self.items.append({"id": cid, "desc": desc, "ok": False,
                           "detail": dt, "level": lv})

    def warn(self, cid: str, desc: str, detail: str = ""):
        self.add(cid, desc, False, detail, level="WARN")

    @property
    def failures(self):
        return [i for i in self.items if i["level"] == "FAIL"]

    @property
    def warns(self):
        return [i for i in self.items if i["level"] == "WARN"]


def find_delivery(work_root: Path, chapter: str, suffix: str) -> Path | None:
    """定位交付物。多命中 = 歧义，报错而非静默取第一个（2026-10-30 修复）。"""
    d = work_root / "交付"
    hits = sorted(d.glob(f"*_{chapter}.{suffix}")) if d.is_dir() else []
    if not hits:
        return None
    if len(hits) > 1:
        print(f"[ERROR] 交付目录下 *_{chapter}.{suffix} 命中 {len(hits)} 个："
              f"{[h.name for h in hits]}；请清理重名文件后重跑", file=sys.stderr)
        sys.exit(2)
    return hits[0]


# ── 4.0 frontmatter 七项必填
def check_frontmatter(text: str, r: Result):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        r.add("4.0", "md 含 frontmatter（书稿元数据）", False,
              "文件未以 --- frontmatter 开头")
        return
    fm = m.group(1)
    missing = [k for k in FM_REQUIRED
               if not re.search(rf"^{re.escape(k)}\s*:", fm, re.M)]
    r.add("4.0", f"frontmatter 七项齐全（{'/'.join(FM_REQUIRED)}）",
          not missing, f"缺: {missing}")


# ── 4.1 标题层级
def check_headings(text: str, r: Result):
    levels = [len(m.group(1)) for m in RE_HEADING.finditer(text)]
    jumps = [(i, levels[i - 1], lv) for i, lv in enumerate(levels)
             if i > 0 and lv - levels[i - 1] > 1]
    if not levels:
        r.add("4.1", "md 存在标题层级", False, "文件无任何标题")
        return
    r.add("4.1", "md 标题层级无跳级（相邻层级差 ≤1）", not jumps,
          f"跳级位置（序号, 上层, 本层）: {jumps}")


# ── 4.2 题注编号连续 + 与图位一一对应
def _seq_gaps(nums: list[int]) -> list[tuple]:
    gaps = []
    for i, v in enumerate(nums):
        if i > 0 and v != nums[i - 1] + 1:
            gaps.append((nums[i - 1], v))
    return gaps


def _nums(pairs: list[str]) -> list[int]:
    out = []
    for s in pairs:
        try:
            out.append(int(s.split("-")[1]))
        except (IndexError, ValueError):
            pass
    return out


def check_captions(text: str, r: Result):
    """图 + 表双向校验（2026-10-30：原实现只查图，表题注与 [表 X-Y] 完全未覆盖）。"""
    for kind, slot_re in (("图", RE_FIGURE_SLOT), ("表", RE_TABLE_SLOT)):
        slots = [f"{a}-{b}" for a, b, _ in slot_re.findall(text)]
        caps = [f"{m.group(2)}-{m.group(3)}"
                for m in RE_CAPTION_LINE.finditer(text) if m.group(1) == kind]
        if not slots and not caps:
            r.add(f"4.2-{kind}", f"{kind}：无 {kind}位（N/A）", True)
            continue
        missing_cap = [s for s in slots if s not in caps]
        r.add(f"4.2a-{kind}", f"每个{kind}位都有对应{kind}题注",
              not missing_cap, f"缺题注的{kind}位: {missing_cap}")
        gaps = _seq_gaps(_nums(caps))
        r.add(f"4.2b-{kind}", f"{kind}题注编号连续（步长 1，无跳号）",
              not gaps, f"断号处: {gaps}")


# ── 4.3 交叉引用可解析
def check_xrefs(text: str, r: Result):
    headings = [m.group(2).strip() for m in RE_HEADING.finditer(text)]
    # 收集形如 "1.2 xxx" / "1.2.3 xxx" 的节号
    sec_nums = set()
    for h in headings:
        m = re.match(r"^(\d+(?:\.\d+)+)\s", h)
        if m:
            sec_nums.add(m.group(1))
    fig_nums = {f"{a}-{b}" for a, b, _ in RE_FIGURE_SLOT.findall(text)}

    bad_sec = [s for s in RE_XREF_SEC.findall(text) if s not in sec_nums]
    bad_fig = [f"{a}-{b}" for a, b in RE_XREF_FIG.findall(text) if f"{a}-{b}" not in fig_nums]
    r.add("4.3a", "交叉引用 [见 §X.Y] 目标节号真实存在", not bad_sec,
          f"悬空引用: {bad_sec}（现有节号: {sorted(sec_nums)}）")
    r.add("4.3b", "交叉引用 [见图 X-Y] 目标图号真实存在", not bad_fig,
          f"悬空引用: {bad_fig}（现有图号: {sorted(fig_nums)}）")


# ── 4.4 参考文献
def check_refs(text: str, r: Result):
    m = re.search(r"^##\s*参考文献\s*$", text, re.M)
    if not m:
        r.warn("4.4", "存在参考文献节", "未找到 '## 参考文献' 标题")
        return
    tail = text[m.end():]
    nums, bad_year = [], []
    for line in tail.splitlines():
        mm = RE_REF_ITEM.match(line.strip())
        if mm:
            nums.append(int(mm.group(1)))
            if not RE_YEAR.search(mm.group(2)):
                bad_year.append(mm.group(1))
    if not nums:
        r.warn("4.4", "参考文献条目非空", "参考文献节无任何 [n] 条目")
        return
    seq_ok = nums == list(range(1, len(nums) + 1))
    r.add("4.4a", "参考文献编号从 1 连续递增", seq_ok, f"实际编号: {nums}")
    r.add("4.4b", "每条参考文献含出版年份（GB/T 7714 基本合规）", not bad_year,
          f"缺年份条目: {bad_year}")


# ── 4.8 习题位 / 思政融入点（落实 manuscript-delivery §1.3 的标记要求）
def check_exercise_ideology(text: str, r: Result):
    """习题位判据（v2.9.0 口径统一，2026-11-05 R3-遗留 L1a）。

    4.8  习题位编号连续（`[习题 {章}-{序}]`，全章流水号从 1 起）
    4.8b 习题位格式合规（**legacy `[习题位 …]` 判 FAIL**——静默隐身即缺陷）
    """
    exs = [f"{a}-{b}" for a, b in RE_EXERCISE.findall(text)]
    if exs:
        gaps = _seq_gaps(_nums(exs))
        r.add("4.8", f"习题位编号连续（{len(exs)} 个）", not gaps, f"断号处: {gaps}")
    else:
        r.warn("4.8", "存在习题位", "本章无 [习题 X-Y] 标记（教材通常需要）")

    # ── 4.8b：legacy 形式显式判 FAIL（v2.9.0 新增）
    # 病灶：legacy 形式 RE_EXERCISE 匹配不到 ⇒ 习题位静默隐身 ⇒
    #       4.8 走「无标记」WARN 分支、C9 结构完整率扣分，
    #       但**没有任何一条判据说「这里格式错了」**——只表现为「缺」。
    # 现在把「格式用错」与「压根没有」区分开：错误要报错，不是消失。
    legacy = RE_EXERCISE_LEGACY.findall(text)
    if legacy:
        # ⚠ 不可写成 f-string 里的 `{章}-{序}`——那是 f-string 占位符，会 NameError。
        #   形态说明用普通字符串拼（下面 `FORM` 常量），只让计数/清单进 f-string。
        r.add("4.8b", f"习题位格式合规（书稿层用 `{EXERCISE_CANON_FORM}`）", False,
              f"检出 legacy 形式 {len(legacy)} 处: {legacy[:5]}；"
              f"书稿层唯一合法形式为 `{EXERCISE_CANON_FORM}`（全章流水号），"
              f"迁移指引见 manuscript-delivery §1.3")

    ide = RE_IDEOLOGY.findall(text)
    if ide:
        r.add("4.9", f"思政融入点已标注（{len(ide)} 处）", True)
    else:
        r.warn("4.9", "存在思政融入点标记", "无 [思政·主题] 标记（教材通常要求 2-3% 占比）")


# ── 4.5 docx 可打开 + 标题层级
def check_docx(docx_path: Path, r: Result) -> int:
    """返回 docx 内嵌媒体数（图片数）；打不开返回 -1。"""
    if not docx_path.is_file():
        r.add("4.5", "docx 产物存在", False, f"未找到: {docx_path}")
        return -1
    try:
        # R4：本处只探测 python-docx 是否可用（实际使用在下方 `from docx import
        # Document`）⇒ 用 find_spec 替代 `import docx as _docx  # noqa: F401`，
        # 避免 pyflakes「imported but unused」（pyflakes 不读 noqa）。
        if importlib.util.find_spec("docx") is None:
            raise ImportError("python-docx 未安装")
    except (ImportError, ValueError):
        r.warn("4.5", "python-docx 可用（docx 深度校验依赖）",
               "未安装 python-docx，跳过 4.5/4.6 深度校验")
        return -1

    try:
        with zipfile.ZipFile(docx_path) as z:
            media = [n for n in z.namelist() if n.startswith("word/media/")]
    except zipfile.BadZipFile:
        r.add("4.5a", "docx 是合法 zip（可被 Word 打开）", False, "BadZipFile")
        return -1
    r.add("4.5a", "docx 是合法 zip（可被 Word 打开）", True)

    try:
        from docx import Document
        d = Document(str(docx_path))
        h1 = sum(1 for p in d.paragraphs if p.style.name == "Heading 1")
        h2 = sum(1 for p in d.paragraphs if p.style.name == "Heading 2")
        r.add("4.5b", "docx 含 Heading 1（章标题）", h1 >= 1, f"H1 数量={h1}")
        r.add("4.5c", "docx 含 Heading 2（节标题）", h2 >= 1, f"H2 数量={h2}")
    except Exception as e:
        r.add("4.5b", "docx 可被 python-docx 解析", False, str(e)[:200])
    return len(media)


# ── 4.7 净字数
def check_words(md_path: Path, target: int | None, r: Result):
    if count_net_words is None:
        r.warn("4.7", "净字数校验（依赖 count_net_words.py）", "脚本不可用，跳过")
        return
    res = count_net_words(md_path.read_text(encoding="utf-8"))
    # 键名以 net_final 为准（count_net_words.py 的实际返回）；保留 net 兜底防改名断裂
    net = res.get("net_final", res.get("net", 0))
    if target is None:
        # 从 frontmatter 取字数目标
        m = re.search(r"^字数目标:\s*(\d+)", md_path.read_text(encoding="utf-8"), re.M)
        target = int(m.group(1)) if m else None
    if not target:
        r.warn("4.7", "净字数校验", f"未给定字数目标；实测净字数={net}")
        return
    dev = abs(net - target) / target
    r.add("4.7", f"净字数 {net} 在目标 {target} 的 ±5% 内（偏差 {dev:.1%}）",
          dev <= 0.05, f"实测 {net} / 目标 {target} / 偏差 {dev:.1%}")


# ── 4.10 数据图 notebook（v1.1.0 补实现：此前仅规范声称、脚本零实现）
def check_data_figure_notebooks(text: str, work_root: Path, chapter: str, r: Result,
                                exec_notebooks: bool = False,
                                exec_timeout: int = 300):
    """每个数据图位（数据来源非「纯示意」）必须配 assets/{图号}.ipynb，且 cell 结构合规。

    cell 契约（scientific-figure §1③）：4 cell = markdown 图说明 + 原始数据 +
    绘图代码 + 导出；本函数默认查结构与数据内联， 时
    额外真执行（判据 4.10e，见 _exec_notebook 的双档说明）。
    """
    slots = RE_FIGURE_SLOT.findall(text)
    if not slots:
        r.add("4.10", "数据图 notebook 校验（本章无图位，N/A）", True)
        return
    # 逐图位判断是否数据图：图位标记块内「数据来源」非「纯示意」即数据图
    data_slots = []
    for m in re.finditer(r"\[图\s*(\d+)-(\d+)：([^\]]*)\][^\n]*", text):
        seg = text[m.start():m.start() + 400]
        if RE_DATA_FIG_HINT.search(seg):
            data_slots.append(f"{m.group(1)}-{m.group(2)}")
    if not data_slots:
        r.add("4.10", "数据图 notebook 校验（无数据图位，全部纯示意/概念图，N/A）", True)
        return
    asset_dir = work_root / "章节" / chapter / "figures" / "assets"
    missing, bad_struct = [], []
    for stem in data_slots:
        nb = asset_dir / f"{stem}.ipynb"
        if not nb.is_file():
            missing.append(stem)
            continue
        try:
            nb_json = json.loads(nb.read_text(encoding="utf-8"))
            cells = nb_json.get("cells", [])
            n_md = sum(1 for c in cells if c.get("cell_type") == "markdown")
            n_code = sum(1 if c.get("cell_type") == "code" else 0 for c in cells)
            # 结构：契约（scientific-figure §notebook 契约）= 4 cell：
            # cell1 markdown 图说明 + cell2 原始数据 + cell3 绘图 + cell4 导出。
            # P2-4：旧实现只查 >=3 cell/>=1 md/>=2 code，与 docstring 自己写的
            # 「≥4 cell」矛盾（少一个 cell 也能过 = 「图能画但导不出」不被发现）。
            if len(cells) < 4 or n_md < 1 or n_code < 3:
                bad_struct.append(f"{stem}(cells={len(cells)},md={n_md},code={n_code}"
                                  f"；契约需 md≥1+code≥3 共 4 cell)")
            else:
                # 数据内联抽查：code cell 须含**字面数据结构**（= 后跟 [/{ 或纯数字列表）。
                # R5 红队：旧正则 `\[.*\d.*\]` 会被 str(source) 的 repr 括号 + 文件名数字
                # 误命中（`pd.read_csv('data.csv'); savefig('1-1.png')` → 假 PASS）。
                # 现按 cell 原始行逐行判：命中 `= [数字...]` / `= {` / 裸数字序列 才算内联。
                has_inline = False
                for c in cells:
                    if c.get("cell_type") != "code":
                        continue
                    src = c.get("source", "")
                    lines = src if isinstance(src, list) else str(src).splitlines(True)
                    for ln in lines:
                        s = ln.strip()
                        if re.search(r"=\s*[\[{]", s) or re.search(r"=\s*[\d.]+(\s*,|$)", s) \
                           or re.match(r"^[\d.\s,]+$", s):
                            has_inline = True
                            break
                    if has_inline:
                        break
                if not has_inline:
                    bad_struct.append(f"{stem}(数据未内联——须 cell2 字面数据，禁仅 import 外部文件)")
        except Exception as e:
            bad_struct.append(f"{stem}(ipynb 解析失败: {type(e).__name__})")
    # ── P2-4 执行级校验（默认关，--exec-notebooks 开）─────────────────────
    # 「结构合规」只证明 notebook 长得像契约，不证明它**跑得通**：语法错、
    # 缺依赖、savefig 路径写错，结构查全 PASS 而图根本产不出来。此前该判据
    # 的「可执行」纯属人工承诺。现按需真跑 nbconvert。
    if exec_notebooks and not missing:
        exec_bad, exec_skip = [], ""
        for stem in data_slots:
            ok, msg = _exec_notebook(asset_dir / f"{stem}.ipynb", timeout=exec_timeout)
            if ok is None:                       # 环境缺 jupyter → 整体降级
                exec_skip = msg
                break
            if not ok:
                exec_bad.append(f"{stem}({msg})")
        if exec_skip:
            r.add("4.10e", f"notebook 执行级校验（降级：{exec_skip}）", True,
                  "结构校验已过；执行级需安装 nbconvert（pip install nbconvert matplotlib）")
        else:
            r.add("4.10e", f"notebook 真执行（nbconvert --execute，{len(data_slots)} 个）",
                  not exec_bad,
                  f"执行失败: {exec_bad}" if exec_bad else "全部 exit 0")

    r.add("4.10", f"数据图 notebook 齐备且结构合规（数据图 {len(data_slots)} 个）",
          not missing and not bad_struct,
          (f"缺 notebook: {missing}" if missing else "") +
          (f"；结构不合规: {bad_struct}" if bad_struct else ""))


_NBCONVERT_OK: bool | None = None


def _nbconvert_available() -> bool:
    """一次性探测 nbconvert 可用性（结果进程内缓存）。

    不做这层探测时，每个 notebook 都要先白等一次内核超时（实测本机 30s/个），
    一章多张数据图就是数分钟纯浪费。探测只查 CLI 能否响应版本，不启内核。
    """
    global _NBCONVERT_OK
    if _NBCONVERT_OK is None:
        try:
            p = subprocess.run(["jupyter", "nbconvert", "--version"],
                               capture_output=True, text=True, timeout=8)
            _NBCONVERT_OK = p.returncode == 0
        except Exception:
            _NBCONVERT_OK = False
    return _NBCONVERT_OK


def _exec_notebook(nb_path: Path, timeout: int = 300) -> tuple[bool | None, str]:
    """真执行 notebook：优先 nbconvert，不可用时降级为「逐 cell 直执行」。

    为什么双档（P2-4 实测）：
      · 首选 `jupyter nbconvert --execute`——语义最真（内核、magic、输出全走 Jupyter）；
      · 但实测环境常不可用（本机 python3 无 nbconvert；jupyter 内核启动挂死超时），
        若直接判 FAIL，**没装 nbconvert 的机器上整章恒红**，等于把环境问题当稿件问题。
    降级档：把 code cell 按序拼接进同一命名空间执行（IPython magic/`!` 行跳过），
    足以抓住「语法错 / 缺依赖 / savefig 路径错」三类真实故障，但**抓不到 magic 相关故障**。
    判据 detail 会显式写明是否降级，绝不静默等价——降级结论可审计。

    返回 (ok, msg)：`ok is None` = 两档都不可用 → 调用方判 N/A（不得 FAIL）。
    """
    # ── 档 1：nbconvert ──────────────────────────────────────────────
    if not _nbconvert_available():
        return _exec_nb_fallback(nb_path, timeout, "nbconvert 不可用")
    try:
        p = subprocess.run(
            ["jupyter", "nbconvert", "--to", "notebook", "--execute", "--stdout",
             str(nb_path)],
            capture_output=True, text=True, timeout=timeout, cwd=str(nb_path.parent))
        if p.returncode != 0:
            lines = [l.strip() for l in (p.stderr or "").splitlines() if l.strip()]
            return False, f"nbconvert exit {p.returncode}｜{lines[-1][:150] if lines else '无 stderr'}"
        return True, "nbconvert exit 0"
    except FileNotFoundError:
        reason = "nbconvert 未安装"
    except subprocess.TimeoutExpired:
        reason = f"nbconvert 超时 >{timeout}s（内核不可用）"
    return _exec_nb_fallback(nb_path, timeout, reason)


def _exec_nb_fallback(nb_path: Path, timeout: int, reason: str) -> tuple[bool | None, str]:
    """降级档：把 code cell 按序拼进同一命名空间执行（IPython magic/`!` 行跳过）。

    能抓：SyntaxError / ImportError（缺依赖）/ FileNotFoundError（savefig 路径错）。
    抓不到：magic 相关故障、内核特有行为。detail 必须写明降级原因。
    """
    try:
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"ipynb 解析失败: {type(e).__name__}"
    script_lines: list[str] = []
    skipped = 0
    for c in nb.get("cells", []):
        if c.get("cell_type") != "code":
            continue
        src = c.get("source", "")
        src = "".join(src) if isinstance(src, list) else str(src)
        for ln in src.splitlines():
            if ln.lstrip().startswith(("%", "!")):
                script_lines.append(f"# [降级跳过 IPython 语法] {ln.lstrip()}")
                skipped += 1
                continue
            script_lines.append(ln)
    script = "\n".join(script_lines)
    try:
        r2 = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True,
            timeout=timeout, cwd=str(nb_path.parent))
    except subprocess.TimeoutExpired:
        # ★B1（2026-11-29 全库审计发现并修复）：原写 `except TimeoutExpired:`，
        #   漏了 `subprocess.` 前缀 ⇒ 该名字从未被 import。
        #   **except 子句只在异常真的发生时才求值** ⇒ 平时（不超时）完全隐形，
        #   一旦子进程超时反而抛 `NameError: name 'TimeoutExpired' is not defined`
        #   ⇒ 本应返回的「降级直执行亦超时」友好判定被崩溃取代。
        #   同文件 :524 的 nbconvert 分支用的是正确写法 `subprocess.TimeoutExpired`。
        return False, f"{reason} → 降级直执行亦超时 >{timeout}s"
    except FileNotFoundError:
        return None, "python 解释器不可用（无法执行校验）"
    if r2.returncode != 0:
        err = [l.strip() for l in (r2.stderr or "").splitlines() if l.strip()]
        return False, f"直执行失败（{reason}）: {err[-1][:140] if err else '无 stderr'}"
    note = f"，跳过 magic {skipped} 行" if skipped else ""
    return True, f"降级直执行通过（{reason}{note}）"


# ── 4.11 术语一致性（v1.1.0 补实现；E3 修复解析三缺陷；B3 三级查找）
def _extract_term_table(text: str) -> str:
    """从术语表源文本提取「| 标准写法 |…」表头所在的表格（表头起连续 | 行）。

    B3（ADR-02）：术语表权威源从包内单例改为三级查找，来源可能是独立文件
    （WORK_ROOT/学科标准）或 profile §5.1 内嵌段——两处都可能混有其他表格
    （§1 填表规则、§5.2 章节结构），故必须精确锚定「标准写法」表头，
    不能按「## 2.」段硬定位（否则 profile 的 §5.2 章节结构表会被误消费）。
    """
    lines = text.splitlines()
    out, in_table = [], False
    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if cells and cells[0] == "标准写法":
                in_table = True
        if in_table:
            if stripped.startswith("|"):
                out.append(ln)
            else:
                break
    return "\n".join(out)


def _resolve_term_table(work_root: Path, discipline: str,
                        expert_dir: Path) -> tuple[str, str, str]:
    """术语表三级查找 → (表格文本, 来源描述, warn)。ADR-02：权威源不再是包内单例。

    ① {WORK_ROOT}/学科标准/术语表.md（每本书自己的，首选）
    ② references/profiles/{discipline}.md §5.1（学科默认）
    ③ references/terminology-table.example.md（仅示例，命中 WARN 提示补真实表）
    """
    p1 = work_root / "学科标准" / "术语表.md"
    if p1.is_file():
        seg = _extract_term_table(p1.read_text(encoding="utf-8"))
        if seg:
            return seg, f"{work_root.name}/学科标准/术语表.md", ""
    profile = expert_dir / "references" / "profiles" / f"{discipline}.md"
    if profile.is_file():
        seg = _extract_term_table(profile.read_text(encoding="utf-8"))
        if seg:
            return seg, f"profile:{discipline} §5.1", ""
    p3 = expert_dir / "references" / "terminology-table.example.md"
    if p3.is_file():
        seg = _extract_term_table(p3.read_text(encoding="utf-8"))
        if seg:
            return seg, "terminology-table.example.md（示例）", \
                f"未找到《{work_root.name}》学科标准/术语表.md 或 profile {discipline} " \
                "§5.1 术语表，已用示例模板——请补充真实术语表（否则禁用写法/别名口径失真）"
    return "", "无术语表", "三级术语表均缺失"


def _read_discipline(text: str) -> str:
    """从 frontmatter 读「学科profile」值，缺省回落 veterinary（默认 profile）。"""
    m = re.search(r"^学科profile\s*:\s*(\S+)\s*$", text, re.M)
    return m.group(1).strip() if m else "veterinary"


def _parse_term_rows(table_text: str) -> tuple[list[tuple[str, str, list[str], str]], str]:
    """解析「| 标准写法 |…」表格 → [(标准写法, 别名, [禁用写法...], 首次出现), ...]。

    E3 修复：① 只消费「标准写法」表头起的表格（不再全文 grep）；② 解析行内 `\\|`
    转义（表格 §2 声明的约定）；③ 表头/分隔行严格按列头识别。
    P2-5：第 4 列「首次出现」纳入解析，供 4.11c 判定用。
    B3：入参从「文件路径」改为「已提取的表格文本」（三级查找由 _resolve_term_table 负责）。
    """
    rows: list[tuple[str, str, list[str], str]] = []
    header_seen = False
    for line in table_text.splitlines():
        if not line.strip().startswith("|"):
            continue
        # 先按未转义的 | 切列（\| 视为字面量占位 \x00 后还原）
        safe = line.replace("\\|", "\x00")
        cells = [c.strip().replace("\x00", "|") for c in safe.strip("|").split("|")]
        if len(cells) < 5 or set(cells[0]) <= {"-", ":", " "}:
            continue
        if cells[0] == "标准写法":      # 表头行
            header_seen = True
            continue
        if not header_seen:
            continue                    # 表头前的任何行（规范说明等）不消费
        std, alias, banned = cells[0], cells[1], cells[2]
        first_seen = cells[3] if len(cells) > 3 else "—"
        if not std or std == "—":
            continue
        banned_list = [b.strip() for b in banned.replace("，", "、").split("、")
                       if b.strip() and b.strip() != "—"]
        rows.append((std, alias, banned_list, first_seen))
    if not header_seen:
        return rows, "未找到「| 标准写法 |…」表头行——表结构异常"
    return rows, ""


def _chapter_num(ch: str) -> int | None:
    """`ch01` / `第1章` / `1` → 1；无法解析 → None（4.11c 判 N/A）。"""
    m = re.search(r"(\d+)", ch or "")
    return int(m.group(1)) if m else None


def _occurrences(hay: str, needle: str) -> list[tuple[int, int]]:
    """返回 needle 在 hay 中全部出现的 [start, end) 区间（允许重叠，逐字符步进）。

    纯 ASCII 词加词界约束（与禁用词匹配同语义）：避免 "AI" 把 "AIV" 内部算作
    一次出现，否则包含关系判定的区间覆盖会算错。
    """
    if not needle:
        return []
    out, start = [], 0
    pure_ascii = bool(re.fullmatch(r"[A-Za-z0-9 .\-]+", needle))
    while start <= len(hay) - len(needle):
        i = hay.find(needle, start)
        if i < 0:
            break
        j = i + len(needle)
        if pure_ascii:
            left_ok = i == 0 or not (hay[i - 1].isalnum() and hay[i - 1].isascii())
            right_ok = (j == len(hay)
                        or not (hay[j].isalnum() and hay[j].isascii()))
            if left_ok and right_ok:
                out.append((i, j))
        else:
            out.append((i, j))
        start = i + 1
    return out


# ★P0-4（2026-12-11）：4.11 英文对照豁免 + **检查范围**收窄到正文区。
#
# 【范围病灶】4.11 此前扫描**整篇文本**（含 frontmatter、参考文献节、
#   校稿结论节、文末元信息段）。后果：
#   ① 参考文献节的**英文题名**天然含疾病英文名
#      （`[1] Insights into ... of Class II Newcastle Disease Virus in China[J].`）
#      ⇒ 「Newcastle」被判为「正文拿英文名当称谓」⇒ 恒 FAIL；
#   ② frontmatter 的「章节标题: 第八章 新城疫（Newcastle Disease）」同样被扫；
#   ③ 文末元信息段里的口径自述（「[实] 10 处」等）也被扫。
#   4.11 的本义是「**正文**术语一致性」——参考文献是题录、元信息是自述，
#   都不是正文 ⇒ 必须排除。
#
# 【新范围】正文检查区 = 挖空 frontmatter + 文末元信息段（SSOT 口径）
#   + `## 参考文献` 节 + `## 校稿结论` 节。挖空用空格占位保持索引对齐。
RE_REFS_SECTION_SCAN = re.compile(r"^##\s*参考文献\s*$", re.M)
RE_PROOFREAD_SECTION_SCAN = re.compile(r"^##\s+校稿结论\s*$", re.M)


def _terminology_scope(text: str) -> str:
    """4.11 的正文检查区（挖空非正文段，空格占位保持索引对齐）。"""
    body, _ = split_body_and_meta(text)
    buf = list(body)
    for rx in (RE_REFS_SECTION_SCAN, RE_PROOFREAD_SECTION_SCAN):
        for m in rx.finditer(text):
            # 该节从标题行到下一个同级标题（或文末）之间的内容全部挖空
            nxt = re.search(r"^##\s", text[m.end():], re.M)
            end = m.end() + (nxt.start() if nxt else len(text) - m.end())
            for i in range(m.start(), min(end, len(buf))):
                if buf[i] != '\n':
                    buf[i] = ' '
    return ''.join(buf)


# ★P0-4（2026-12-11）：4.11 禁用词「英文对照豁免」——识别**英文对照位**。
#
# 【病灶】术语表把英文名列为禁用写法（新城疫 → 禁用「Newcastle」），
# 理由是正文不应拿英文名当正式称谓。但教材标题写成
#   `# 第八章 新城疫（Newcastle Disease）`
# 是**标准的中英对照写法**，英文名紧邻中文标准名出现，属规范要求的对照位，
# 却被禁用词判据判 FAIL ⇒ 真实稿恒红、且无法通过改稿消除（改标题就丢了对照）。
#
# 【豁免口径】英文对照位 = 禁用词的**每一次出现**都处于下列任一形态：
#   ① 书名号内：`《Newcastle Disease》`
#   ② 紧邻中文标准名（左右任一侧距离 ≤ 邻接窗口内）：
#      `新城疫（Newcastle Disease）` / `（Newcastle Disease）新城疫`
#   ③ 圆括号/方括号包裹：`（Newcastle）` / `[Newcastle]`
# 全部命中 → 该禁用词记 advisory（detail 声明豁免次数），**不 FAIL**；
# 部分命中 → 仍有独立出现 ⇒ 维持 FAIL（判据有牙齿）。
#
# 【窗口定义】邻接窗口 = 紧邻括号内的连续中文/英文对照串。
#   取「标准写法」与禁用词的**最近距离**：禁用词起始位置左侧 40 字符、
#   右侧 40 字符内若出现标准写法 ⇒ 判为对照位。
#   40 字符 ≈ 一个中文标题短语的量级，足以覆盖
#   `（Newcastle Disease）` 与 `新城疫（Newcastle Disease）`，
#   又不至于让相隔整段的两个词互相豁免。
_ADJACENCY_WINDOW = 40
# 括号包裹形态（中文/英文全角半角皆收）
RE_PAREN_WRAPPED = re.compile(r"[（(【\[]\s*[^）)】\]]{0,40}\s*[）)】\]]")
# 书名号形态
RE_BOOK_TITLE = re.compile(r"《[^》]{0,80}》")


def _norm_ident(ident: str) -> str:
    """标识符规范化（★P0-4）——统一 PMID/DOI 的书写形态后再做集合比较。

    病灶：同一标识符在不同位置写法不同 ⇒ 集合比较假红：
      · 正文/参考文献节 `10.3390/pathogens9100837.`（句末带句点）
      · 溯源表 `10.3390/pathogens9100837`（无句点）
    ⇒ 4.12「唯一标识符覆盖」判未覆盖 ⇒ 假红。
    规则：
      · PMID → `PMID:<数字>`（去掉冒号后空格与全角冒号）
      · DOI  → 小写 + 去尾部句点/空白（DOI 路径末段的 `.` 是合法字符，
        但句末标点形态与「结尾即句点」不可区分 ⇒ 统一去尾点，
        与 CrossRef 输出的 canonical 形态一致）
    """
    s = (ident or "").strip()
    m = re.match(r"^PMID[:：]?\s*(\d{5,9})$", s, re.I)
    if m:
        return f"PMID:{m.group(1)}"
    if re.match(r"^10\.\d{4,5}/", s):
        return s.rstrip(". ").lower()
    return s


def _english_parity_occurrences(text: str, banned: str, std: str) -> tuple[list, list]:
    """返回 (独立出现区间, 英文对照位区间)。

    「独立出现」= 禁用词出现但**不**处于任何对照形态（书名号 / 括号包裹 /
    紧邻标准写法）。「对照位」= 处于上述形态之一。

    仅对**含 ASCII 字母**的禁用词生效（英文对照位只可能发生在英文名上；
    中文禁用词如「禽流感（AI）」的括号形态由括号规则覆盖）。
    """
    spans = _occurrences(text, banned)
    if not spans:
        return [], []
    # 预扫对照形态区间
    cover: list[tuple[int, int]] = []
    for m in RE_BOOK_TITLE.finditer(text):
        cover.append((m.start(), m.end()))
    for m in RE_PAREN_WRAPPED.finditer(text):
        cover.append((m.start(), m.end()))
    # 紧邻标准写法：禁用词起点左右窗口内出现标准写法 ⇒ 该次出现为对照位
    std_spans = _occurrences(text, std) if std else []
    independent, parity = [], []
    for (s, e) in spans:
        is_parity = False
        for (c0, c1) in cover:
            if c0 <= s and e <= c1:
                is_parity = True
                break
        if not is_parity and std_spans:
            lo, hi = max(0, s - _ADJACENCY_WINDOW), min(len(text), e + _ADJACENCY_WINDOW)
            if any(hi > s0 and s1 > lo for s0, s1 in std_spans):
                is_parity = True
        (parity if is_parity else independent).append((s, e))
    return independent, parity


def check_terminology(text: str, r: Result, chapter: str = "",
                      work_root: Path | None = None, discipline: str = ""):
    """禁用写法零出现 + 同章内标准写法与别名不并存 + 表内标准写法唯一（4.11d）
    + 首次出现位置正确（4.11c）。

    E3 修复：词界匹配（"AI" 不得命中 "AIV"——英文缩写禁用词用 \\b 词界，
    中文词用原样子串）；示例行/判据表行不再被消费。
    P2-5（2026-11-01）：补 4.11c 实现——此前该判据只在 §3 表里声明、脚本零实现。
    B3（ADR-02）：术语表权威源三级查找（WORK_ROOT 学科标准 > profile §5.1 > example），
    学科随 frontmatter「学科profile」切换——计算机教材禁用列不含 AI，兽医教材含 AI。
    """
    expert_dir = Path(__file__).resolve().parent.parent
    work_root = work_root or Path(".")
    discipline = discipline or _read_discipline(text)
    table_text, source, warn = _resolve_term_table(work_root, discipline, expert_dir)
    if not table_text:
        r.add("4.11", "术语一致性校验（无术语表，N/A）", True, warn)
        return
    rows, err = _parse_term_rows(table_text)
    if err and not rows:
        r.add("4.11", "术语一致性校验（表结构异常，N/A）", True, err)
        return
    if not rows:
        r.add("4.11", "术语一致性校验（术语表无有效条目，N/A）", True, warn)
        return
    bad_banned, bad_coexist, exempted, early_used = [], [], [], []
    parity_exempt: list[str] = []
    cur_no = _chapter_num(chapter)
    # ★P0-4：4.11 只查**正文区**——参考文献节 / 校稿结论节 / frontmatter /
    #   文末元信息段全部排除（否则英文题名里的 "Newcastle" 恒判违规）。
    scope = _terminology_scope(text)
    for std, alias, banned_list, first_seen in rows:
        for b in banned_list:
            if not b:
                continue
            # 词界匹配：纯 ASCII 词用 \b（AI 不命中 AIV/E.coli 的 coli），
            # 含中文的词用原样子串（中文无词界概念）
            if re.fullmatch(r"[A-Za-z0-9 .\-]+", b):
                if re.search(rf"(?<![A-Za-z0-9]){re.escape(b)}(?![A-Za-z0-9])", scope):
                    # ★P0-4：英文对照位豁免——`新城疫（Newcastle Disease）` 这类
                    # 规范中英对照写法不应判 FAIL。独立出现（不在对照位）才 FAIL。
                    indep, parity = _english_parity_occurrences(scope, b, std)
                    if indep:
                        bad_banned.append(b)
                    elif parity:
                        parity_exempt.append(f"{b}（英文对照位 {len(parity)} 处）")
            elif b in scope:
                bad_banned.append(b)
        # 4.11b 并存判定（P1-2 真实章节修正：子串误判）
        # 旧实现 `std in text and alias in text` 在别名是标准写法**子串**时恒真：
        # 表里「H9N2 亚型」是「H9N2 亚型禽流感病毒」的子串，正文只要用全称，
        # 别名就"出现"了 → 判据必然 FAIL 且无法通过改稿消除（真实章节实测踩中）。
        # 新语义：**独立出现才算并存**——逐个定位别名出现位置，若全部被标准写法
        # 的出现区间覆盖，说明只是长形式的一截，不算两种写法并存；
        # 存在未被覆盖的独立出现 → 真并存 → FAIL。
        if alias and alias != "—" and std in scope:
            std_spans = _occurrences(scope, std)
            standalone = [(a0, a1) for a0, a1 in _occurrences(scope, alias)
                          if not any(s0 <= a0 and a1 <= s1 for s0, s1 in std_spans)]
            # 包含关系豁免：两句互为子串时"独立出现"无法从字符串层判定（长形式
            # 一定含短形式），此时 4.11b 降级为 advisory，只在 detail 声明不外判
            containment = std in alias or alias in std
            if standalone and not containment:
                bad_coexist.append(f"{std} vs {alias}（独立出现 {len(standalone)} 处）")
            elif containment:
                exempted.append(f"{std} ⊃ {alias}" if alias in std else f"{alias} ⊃ {std}")
        # 4.11c 首次出现位置（P2-5 新增实现）：术语不得早于表中声明的首章出现。
        # 口径：只判「当前章号 < 声明首章」的情形（提前出现 = 首见位置错，
        # 读者还没读到全称就先见到简称/专业名）。声明为 `—` 或无法解析 → 不判。
        declared_no = _chapter_num(first_seen)
        if cur_no is not None and declared_no is not None and cur_no < declared_no:
            if std in scope:
                early_used.append(f"{std}（声明首见 {first_seen}，本章 ch{cur_no:02d} 已用）")
    dup = len(rows) - len({s for s, *_ in rows})
    ok = not bad_banned and not bad_coexist and dup == 0 and not early_used
    detail = (f"禁用写法出现: {bad_banned} " if bad_banned else "") + \
             (f"标准写法与别名并存: {bad_coexist} " if bad_coexist else "") + \
             (f"表内标准写法重复 {dup} 行（4.11d） " if dup else "") + \
             (f"早于声明首章出现（4.11c）: {early_used} " if early_used else "") + \
             (f"包含关系豁免 4.11b: {exempted} " if exempted else "") + \
             (f"英文对照位豁免 4.11e（advisory）: {parity_exempt} "
              if parity_exempt else "")
    r.add("4.11", f"术语一致性（对照 {source} {len(rows)} 条术语）", ok,
          detail.strip() or "全部通过" + (f"；{warn}" if warn else ""))


# ── 4.12 溯源表（v1.1.0 补实现；P1-1 口径修复 2026-11-01）
def check_provenance(text: str, work_root: Path, chapter: str, md_path: Path, r: Result):
    """溯源表存在 + 覆盖判定 + 标识符↔参考文献核验。

    P1-1 口径修复（真实章节实战暴露）：正文 `[实]` **处数**与溯源**行数**天然不等——
    同一 PMID 在不同节被引用多次（教材常态，一处引用多处出现）时处数 >> 行数，
    旧「处数==行数」恒 FAIL 且无法通过补日志修复（examiner 按标识符核验而非按处数）。
    新口径：**唯一标识符覆盖**——正文出现的每个唯一 PMID/DOI 都必须在溯源表中有行。

    ⚠口径如实声明（R4，2026-11-30 对齐实现）：历史上还曾写过「溯源行数 == 唯一标识符数」
    这一更严口径，但**实际未实现**——同一标识符可能分行记录（如正文/图表分列），
    硬比较会误拦正常书稿；真要实现须先定义「冗余行」的合法例外。当前实现只有
    覆盖判定（`cover_ok = not uncovered`），不比较行数。
    """
    # 正文 [实] 后随的标识符（教材格式：[实]（PMID:xxx / DOI:xxx））
    # ★P0-1（2026-12-11）：改用标签语法 SSOT（`_label_syntax`）——
    #   旧口径 `re.findall(r"\[实[·\]]", text)` 只认裸 `[实]` 与 `[实·…]`，
    #   真实稿主形态 `[实：PMID:xxx]` **完全看不见**（实测 12 处只数到 2 处，漏 83%）。
    #   现按 SSOT 的正文区标签统计 + 锚提取，正文区自动排除 frontmatter
    #   与文末元信息段（口径自述里的「[实] 10 处」不是标签）。
    body_labels = list(iter_body_labels(text))
    n_shi = sum(1 for lm in body_labels if lm.type == '实')
    # ★P0-4 修回归：DOI 抽取尾随标点。
    #   旧式 `10\.\d{4,5}/\S+` 会把句末标点吞进标识符
    #   （参考文献条目 `... DOI: 10.3390/xxx, PMID: 123` ⇒ 抽出 `10.3390/xxx,`），
    #   与溯源表里的 `10.3390/xxx` 不匹配 ⇒ 4.12「唯一标识符覆盖」假红。
    #   现按 DOI 合法字符集截断（RFC 后缀段允许 `.` `-` `_` `:` `/` `;` `(` `)` `+`）。
    ids_in_text = set(re.findall(r"(PMID[:：]?\s*\d{5,9}|10\.\d{4,5}/[^\s,，;；。、)）\]]+)", text))
    # 交付目录下的溯源表（文件名含「溯源」且含章号）
    # N2（2026-12-01 审计修复）：多命中 = 歧义，必须 fail-closed 而非静默取第一个。
    # 病史（沙箱四轮实证）：Path.glob 返回顺序 = APFS 目录项哈希序（非字母序、
    # 非创建序稳定），交付/ 里同时存在新旧两份溯源表（如 ch01_溯源.md 与
    # ch01_溯源_v2.md）时，判据基于哪份完全由目录项顺序决定 ⇒ 同一工作区
    # 两次运行结论可翻转；实测好稿（正文 PMID 在新版表中）遇旧版排前 →
    # --strict rc=1 假红。修复纪律与 find_delivery 2026-10-30 完全同款：
    # 多命中报错让用户清理重名，绝不静默取第一个。
    hits = [p for p in (work_root / "交付").glob(f"*{chapter}*溯源*.md")] \
        if (work_root / "交付").is_dir() else []
    if len(hits) > 1:
        print(f"[ERROR] 交付目录下 *{chapter}*溯源*.md 命中 {len(hits)} 个："
              f"{[h.name for h in hits]}；判据基于哪份会随目录项顺序翻转"
              f"（同一批文件两次运行结论不同）——请清理旧版溯源表后重跑",
              file=sys.stderr)
        sys.exit(2)
    if n_shi == 0:
        r.add("4.12", "溯源表校验（正文无 [实] 条目，N/A）", True)
        return
    # ADR-03 4.12d：逐处锚定——每个 [实] 后同一句窗口内必须有可检索锚。
    # 修「空集恒真」：旧口径只做集合差，[实] 不写标识符 → ids_in_text 为空 → 恒 PASS，
    # 且 detail 写「全部溯源」主动伪造合规结论（C-35 实测）。逐处锚定把「有声明必有锚」变成硬判据。
    # ★P0-1：逐处锚定改走 SSOT 标签匹配——旧口径遍历 `\[实[·\]]`，
    #   真实稿的 `[实：PMID:xxx]` 不在匹配集内 ⇒ 无锚清单恒空 ⇒ 4.12d 恒 PASS（假绿）。
    # ★P0-1 补齐：锚作用域修正为「标签载荷 ∪ 后随同句窗口」（SSOT `is_anchored_label`）。
    #   真实稿 10 处 [实] 中有 5 处把权威源写在**标签里**
    #   （`[实：2026 国家指南原文核验]` / `[实：GB/T 16550 口径]`），
    #   旧口径只扫后随窗口 ⇒ 误判「5 处无锚」；
    #   而方案 P0-1 的验收基准是「10 有锚 / 0 无锚」。
    bare_shi: list[str] = []
    for lm in body_labels:
        if lm.type != '实':
            continue
        if not is_anchored_label(text, lm):
            bare_shi.append(text[max(0, lm.start - 12): lm.end].replace("\n", " ").strip())
    r.add("4.12d", f"逐处锚定（[实] {n_shi} 处，无锚 {len(bare_shi)} 处）",
          not bare_shi,
          (f"以下 [实] 后无任何可检索来源: {bare_shi[:5]}" if bare_shi
           else "每个 [实] 均带可检索锚"))
    if not hits:
        r.add("4.12", f"溯源表存在（正文 [实] {n_shi} 处需溯源）", False,
              "交付/ 下未找到溯源表——build --assemble 会自动生成，或回 examiner 补 R3 日志")
        return
    prov = hits[0].read_text(encoding="utf-8")
    rows_prov = [l for l in prov.splitlines()
                 if l.strip().startswith("|") and not l.strip().startswith("|--")
                 and not l.strip().startswith("| 序")]
    ids_in_prov = set()
    for s in rows_prov:
        for ident in re.findall(r"(PMID[:：]?\s*\d{5,9}|10\.\d{4,5}/[^\s,，;；。、)）\]]+)", s):
            ids_in_prov.add(_norm_ident(ident))
    ids_text_norm = {_norm_ident(i) for i in ids_in_text}
    uncovered = ids_text_norm - ids_in_prov
    # E3（红队 H4 修复）：SKILL §4.1 判据③「标识符在参考文献中存在」此前零实现——
    # 溯源行可写 FAKE-DOI-999 而行数对齐全绿。现机械核验：溯源行「标识符/来源」列的
    # PMID/DOI/ISBN 或中文源名须能在正文「参考文献」节或溯源表自身的核验状态中对应。
    refs_sec = re.split(r"^##\s*参考文献\s*$", text, flags=re.M)
    refs_body = refs_sec[1] if len(refs_sec) > 1 else ""
    # ★P0-4（2026-12-11）：4.12b 口径放宽为「标识符存在于**溯源表或参考文献节任一**
    # 即 PASS」。
    # 【病灶】旧口径只查正文 `## 参考文献` 节 ⇒ 两种真实稿必假红：
    #   ① 书稿把溯源登记内嵌在正文（`## 溯源表` 节）而参考文献节由文末自动生成
    #      或另立文件 —— 标识符明明在书稿里，却因不在「参考文献」节而判 FAIL；
    #   ② 装配链尚未跑到 ASSEMBLE（参考文献节还没生成）⇒ 早跑恒红。
    # 【新口径】可核验清单 = 正文「参考文献」节 ∪ 正文内嵌「溯源表」节，
    #   命中任一即 PASS；两处都没有 ⇒ 判 FAIL（标识符无处可核验），
    #   并在 detail 指明「正文缺参考文献节/溯源表节」——判据仍有牙齿。
    prov_sec = re.split(r"^##\s*溯源(?:表|记录|登记)?\s*$", text, flags=re.M)
    prov_body = prov_sec[1] if len(prov_sec) > 1 else ""
    check_body = refs_body + "\n" + prov_body
    bad_ident: list[str] = []
    for line in prov.splitlines():
        s = line.strip()
        if not s.startswith("|") or s.startswith("|--") or s.startswith("| 序"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 5:
            continue
        ident = cells[3]  # 序|正文位置|陈述要点|标识符/来源|核验状态 → 第3列=标识符（0起）
        if ident in ("—", "", "待核实"):
            continue
        # ADR-03：本地源三形态不要求出现在「参考文献」节——按各自可检索性核验。
        # 存在性由检索员/ima MCP 在 R3 保证，机械层不误杀；「本地:」路径可做文件存在性核验。
        if RE_OBSIDIAN.search(ident) or RE_IMA.search(ident) or re.search(r"(?i)obsidian[:/]", ident):
            continue
        lf = RE_LOCAL_FILE.search(ident)
        if lf:
            if not (work_root / lf.group(1)).exists():
                bad_ident.append(ident[:40])
            continue
        # 提取标识符中的可检索锚（PMID 数字 / DOI 串 / ISBN / 中文源名词）
        anchors = re.findall(r"PMID[:：]?\s*(\d{5,9})|(10\.\d{4,5}/[^\s,，;；。、)）\]]+)|(ISBN[^\s|,，]*)|([\u4e00-\u9fff]{2,12}(?:版|典|法|标准|公告|指南|手册))", ident)
        flat = [a for tup in anchors for a in tup if a]
        if not flat:
            # 无法提取锚的来源名：整串进参考文献模糊匹配
            flat = [ident]
        # ★P0-4：溯源表 ∪ 参考文献节 任一命中即 PASS
        ok_row = any(a in check_body for a in flat)
        if not ok_row:
            bad_ident.append(ident[:40])
    # P1-1 口径：唯一标识符覆盖（处数口径已废弃——一处引用多处出现是教材常态）
    cover_ok = not uncovered
    r.add("4.12", f"溯源表覆盖正文全部唯一标识符（正文 {len(ids_text_norm)} 个，"
          f"溯源表 {len(ids_in_prov)} 个）",
          cover_ok,
          f"[实] {n_shi} 处；未覆盖标识符: {sorted(uncovered)}" if uncovered
          else f"[实] {n_shi} 处全部溯源（按标识符 {len(ids_text_norm)} 个）")
    r.add("4.12b", f"溯源行标识符在参考文献/溯源表中存在（{len(bad_ident)} 条异常）",
          not bad_ident,
          (f"正文参考文献节与溯源表节均找不到对应条目: {bad_ident}" if bad_ident
           else "全部可对应（参考文献节 ∪ 溯源表节）"))


# ── 4.12c 引用标签闭环（P2-6 新增）
# ★P0-1（2026-12-11）：标签识别改走 SSOT `_label_syntax`——
#   旧正则 `\[引(?:·[^\]]*)?\]` 只认 `[引]` 与 `[引·…]`，漏 `[引：…]`；
#   且**未排除元信息段** ⇒ frontmatter 口径备注与文末引用统计里的
#   「[引] 0 处」被当成正文标签 ⇒ 假阳性（真实稿实测 2 处假阳性）。
# 现由 iter_body_labels 统一处理：只取正文区、覆盖全部标签形态。
RE_QUOTE_TAG = re.compile(r"\[引(?:[·・:：][^\]]*)?\]")   # 兼容保留（旧调用点）
# 可检索来源锚（PMID / DOI / ISBN / 中文权威源名 / 标准号）——
# ★P0-1（2026-12-11）：已上移到 SSOT `_label_syntax.RE_SOURCE_ANCHOR`，
#   本模块顶部 import，不再私藏第二份定义。
#   （旧 B2 收窄史：原「法」单字后缀会误判「法氏囊病」「免疫法」⇒ 改书名号锚定
#     《…法》，并补「条例/规程」；★P0-1 另补标准号段形态 GB/T 等。）


def check_quotation_tags(text: str, r: Result):
    """4.12c：每个 `[引]` 必须携带可核验来源标识符，且该来源在「参考文献」节中存在。

    为什么必须机械判（P2-6，修红队中危 #8）：writer 可把**编造的结论**打上 `[引]`
    （语义="引用他人结论"），而 R3 的数据核验只认 `[实]/[估]` → `[引]` 成了
    **绕过引用核验的后门标签**：不打 [实] 就不进溯源表、不被 4.12/4.12b 触碰。
    本判据封死机械层：裸 `[引]`（不给来源）直接 FAIL，来源对不上参考文献也 FAIL。
    语义层（结论是否被原文支持、有无过度外推）仍由 examiner R3 按
    `skills/citation-verify` 方法 4c 人工核——机械层只保证"来源可追"。
    """
    # ★P0-1：改用 SSOT 正文区标签（元信息段自动排除）
    quote_labels = [lm for lm in iter_body_labels(text) if lm.type == '引']
    if not quote_labels:
        r.add("4.12c", "引用标签闭环（正文无 [引]，N/A）", True,
              "[引] 一经使用即须带来源标识符，见 subject-writer 数据标签契约")
        return
    refs_sec = re.split(r"^##\s*参考文献\s*$", text, flags=re.M)
    refs_body = refs_sec[1] if len(refs_sec) > 1 else ""
    bare, dangling = [], []
    for lm in quote_labels:
        # ★P0-1：标签自带锚（[引：PMID:xxx]）⇒ 直接算有来源
        if lm.anchored:
            continue
        m = lm
        # 取标签后同一句内的窗口（切到句末标点/换行为止；跨句不算"随标来源"）
        tail = re.split(r"[。！？\n]", text[m.end: m.end + 120], maxsplit=1)[0]
        hit = re.search(RE_SOURCE_ANCHOR, tail)
        if not hit:
            bare.append(text[max(0, m.start - 10): m.end].replace("\n", " ").strip())
            continue
        ident = hit.group(1)
        # 锚提取口径与 RE_SOURCE_ANCHOR 同源（SSOT `extract_anchor_identifiers`）——
        # 旧实现在此处另写一份提取正则（B2 同步的临时办法），是口径漂移温床。
        flat = extract_anchor_identifiers(ident)
        if not any(a in refs_body for a in flat):
            dangling.append(ident[:40])
    ok = not bare and not dangling
    detail = (f"裸 [引]（无来源标识符）{len(bare)} 处: {bare[:3]} " if bare else "") + \
             (f"来源不在参考文献节: {sorted(set(dangling))}" if dangling else "")
    r.add("4.12c", f"引用标签闭环（正文 [引] {len(quote_labels)} 处）", ok,
          detail.strip() or "全部带可检索来源")


# ── 4.13 修订态完整性（v1.1.0 新增：方案甲的机械守护）
def check_revision_state(text: str, work_root: Path, chapter: str,
                         docx_path: Path | None, r: Result):
    """4.13a 修订标记成对且 author/date 合法；4.13b md==docx 修订数；4.13c 校稿结论存在。"""
    mark_objs = list(RE_REVISION.finditer(text))
    marks = [m.groups() for m in mark_objs]
    n_ins = sum(1 for m in mark_objs if m.group("kind") == ".insertion")
    n_del = sum(1 for m in mark_objs if m.group("kind") == ".deletion")
    # ── 4.13a ADR-03 逐处配对（2026-11-01 批次 B2）────────────────────────
    # 病史（B-17 实测）：旧实现 `paired = (n_ins==n_del) if mixed else True`，
    # 只看**全局**单侧就放行——一个凭空插入的句子与一份整章新增的审稿意见
    # 在 4.13a 眼里完全相同，孤立插入写进 draft 再 build 后 4.13a/b/d 全 PASS。
    # 新口径：每个 insertion 必须满足其一——① 同段(±200 字符)有配对 deletion；
    # ② ±200 内有 [整段新增] 声明；③ 位于「## …新增」小节。放行必须显式。
    ins_pos = [m.start() for m in mark_objs if m.group("kind") == ".insertion"]
    del_pos = [m.start() for m in mark_objs if m.group("kind") == ".deletion"]
    all_headings = [(m.start(), m.group(2)) for m in RE_HEADING.finditer(text)]

    def _in_new_section(pos: int) -> bool:
        """最近一个位于 pos 之前的标题是否含「新增」。"""
        prev = None
        for hs, title in all_headings:
            if hs > pos:
                break
            prev = title
        return bool(prev) and ("新增" in prev)

    unpaired = []
    for pos in ins_pos:
        lo, hi = max(0, pos - 200), min(len(text), pos + 200)
        window = text[lo:hi]
        if any(abs(d - pos) <= 200 for d in del_pos):
            continue
        if RE_WHOLE_NEW.search(window):
            continue
        if _in_new_section(pos):
            continue
        unpaired.append(text[max(0, pos - 15): pos + 15].replace("\n", " ").strip())
    bad_author = [a for _, _, a, _ in marks if not a.strip()]
    bad_date = [d for _, _, _, d in marks if not re.match(r"\d{4}-\d{2}-\d{2}", d)]
    r.add("4.13a",
          f"修订标记逐处成对/显式声明且 author/date 合法（插{n_ins}/删{n_del}，孤立 {len(unpaired)}）",
          not unpaired and not bad_author and not bad_date,
          (f"孤立插入 {len(unpaired)} 处（无配对 deletion、无 [整段新增]、不在新增小节）: "
           f"{unpaired[:3]} " if unpaired else "") +
          (f"author 空: {bad_author} " if bad_author else "") +
          (f"date 非法: {bad_date}" if bad_date else ""))
    # 4.13b：md 标记数 == docx w:ins+w:del 数（docx 存在且 python-docx/zip 可读时）
    if docx_path is None:
        r.warn("4.13b", "md 与 docx 修订数一致", "docx 缺失，4.5d/4.6d 已另行 FAIL")
    else:
        try:
            with zipfile.ZipFile(docx_path) as z:
                xml = z.read("word/document.xml").decode("utf-8")
            n_docx = len(re.findall(r"<w:ins ", xml)) + len(re.findall(r"<w:del ", xml))
            r.add("4.13b", f"md 修订标记({len(marks)}) == docx 修订数({n_docx})",
                  len(marks) == n_docx,
                  "不一致 = md 与 docx 分叉（改而不回流），须重建或回流")
        except Exception as e:
            r.warn("4.13b", "md 与 docx 修订数一致", f"docx 读取失败: {type(e).__name__}")
    # 4.13c：校稿结论节存在且含结论判定
    if RE_PROOFREAD_SECTION.search(text):
        m = RE_PROOFREAD_VERDICT.search(text)
        r.add("4.13c", "校稿结论节存在且含结论", bool(m),
              "" if m else "有「## 校稿结论」节但缺「结论:」行")
    else:
        r.add("4.13c", "校稿结论节存在且含结论", False,
              "交付 md 缺「## 校稿结论」——PROOFREAD 三件套未转写（build --assemble 自动补）")


def _docx_fingerprint(docx_path: Path) -> str | None:
    """读 docx 核心属性里的构建指纹（STT_MANUSCRIPT_FINGERPRINT=...）；无则 None。

    B8（2026-11-16 澄清）：本函数与 build_manuscript 的两个 fingerprint **不是重复实现**，
    而是 4.13d 双向锚的两个不同端点：
      · build_manuscript.manuscript_fingerprint(md 正文) → 写入属性的 md= 溯源值
      · build_manuscript.docx_text_fingerprint(docx XML 现算) → 写入属性的主指纹
      · 本函数 → 从属性**读回**主指纹，与校验侧现算值比对
    三者职责不同（写 md 溯源 / 写内容指纹 / 读属性指纹），刻意不合并。
    """
    try:
        from docx import Document
        cp = Document(str(docx_path)).core_properties.comments or ""
        if "STT_MANUSCRIPT_FINGERPRINT=" in cp:
            return cp.split("STT_MANUSCRIPT_FINGERPRINT=")[1].split()[0].strip()
    except Exception:
        return None
    return None


# ── 4.13d 构建指纹（R5 红队 b2/b3：拦「无修订标记的静默篡改」与审阅版法外区）
def check_fingerprint(text: str, work_root: Path, chapter: str, r: Result):
    """双向锚定：属性内指纹（构建时文本 hash） vs 校验时**重算**的 docx 文本 hash。

    改文本不回流 → 重算值 ≠ 属性 → FAIL；换旧 docx（无属性）→ FAIL；
    篡改属性 → 仍与现文本不匹配 → FAIL。快照式指纹（不重算）拦不住就地改字，已废弃。
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from build_manuscript import FINGERPRINT_KEY, docx_text_fingerprint
    except ImportError:
        r.warn("4.13d", "构建指纹校验（依赖 build_manuscript）", "导入失败，跳过")
        return
    deliver_p = find_delivery(work_root, chapter, "docx")
    review_p = next(iter(sorted((work_root / "交付").glob(f"*{chapter}*_审阅.docx"))), None) \
        if (work_root / "交付").is_dir() else None
    for label, p in (("交付", deliver_p), ("审阅版", review_p)):
        if p is None:
            continue  # 缺产物由 4.5d/4.13b 口径另行报告
        fp_attr = _docx_fingerprint(p)
        if not fp_attr:
            r.add(f"4.13d-{label}", f"{label} docx 含构建指纹", False,
                  f"{p.name} 无 {FINGERPRINT_KEY}（旧版/外来产物，须用 build_manuscript 重建）")
            continue
        fp_now = docx_text_fingerprint(p)
        if fp_now is None:
            # B1（2026-11-16）：读失败 fail-closed——单独报错，不与「文本被改动」混淆
            r.add(f"4.13d-{label}", f"{label} docx 文本完整（现算 hash == 属性指纹）",
                  False, f"无法读取 {p.name} 的 document.xml 计算指纹（IO 故障/文件损坏）")
            continue
        r.add(f"4.13d-{label}", f"{label} docx 文本完整（现算 hash == 属性指纹）",
              fp_now == fp_attr,
              f"属性={fp_attr} 现算={fp_now} —— docx 在构建后被改动且未回流/重建（铁律违规）")


# ── 4.14 R5 硬门槛（ADR-05 批次 B4：散文级硬数字 → 结构化文件 + 门禁读取）──
# 反伪造口径：total 与权重和**独立重算**，不信任文件自报——
# 手改 total（如 79 伪装 82）或权重和 ≠100（伪造维度权重）必被拦截。
def check_r5_score(work_root: Path, chapter: str, r: Result):
    """4.14：r5-score.json 存在时成立——total≥80 ∧ total==Σ(维度×权重)/100
    ∧ 权重和==100 ∧ 每维 ≥1 证据位置。文件不存在 → N/A（不阻塞，可先上线观察）。"""
    p = work_root / "运行态" / "r5-score.json"
    if not p.is_file():
        r.add("4.14", "R5 硬门槛（r5-score.json 不存在 → N/A，不阻塞）", True)
        return
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        r.add("4.14", "r5-score.json 可解析", False, f"读取/解析失败: {e}")
        return
    dims = data.get("dims")
    if not isinstance(dims, dict) or not dims:
        r.add("4.14", "r5-score.json 含维度明细", False,
              "dims 缺失或为空——评分未逐维落盘，无法复核")
        return
    try:
        total = float(data.get("total"))
        weight_sum = int(data.get("weight_sum"))
    except (TypeError, ValueError):
        r.add("4.14", "r5-score.json 数值字段合法", False,
              f"total/weight_sum 非数值: total={data.get('total')!r} "
              f"weight_sum={data.get('weight_sum')!r}")
        return

    # 4.14b 权重和 == 100（防伪造维度权重）
    r.add("4.14b", f"权重和 == 100（实际 {weight_sum}）", weight_sum == 100,
          "权重和 ≠100 = 维度权重被伪造/篡改（ADR-05 反伪造硬口径）")

    # 4.14c total == Σ(维度×权重)/100（独立重算，防手改 total）
    calc = 0.0
    shape_ok = True
    for name, d in dims.items():
        try:
            calc += float(d["score"]) * float(d["weight"]) / 100.0
        except (TypeError, ValueError, KeyError):
            shape_ok = False
            break
    if not shape_ok:
        r.add("4.14c", "维度明细含 score/weight 数值", False,
              f"dims 存在缺 score/weight 的维度: {sorted(dims)}")
    else:
        r.add("4.14c", f"total({total}) == Σ(维度×权重)/100({round(calc, 4)})",
              abs(total - calc) <= 0.01,
              f"独立重算 {round(calc, 4)} ≠ 文件自报 {total} —— total 被手改（反伪造）")

    # 4.14d 80 分红线（散文级硬数字机械化）
    r.add("4.14d", f"total({total}) ≥ 80（R5 红线）", total >= 80,
          "总分 <80 = blocking 不交付（chapter-structure §2 / examiner R5）")

    # 4.14e 每维 ≥1 证据位置（评分不可空口）
    ev_missing = [name for name, d in dims.items()
                  if not d.get("evidence") or
                  (isinstance(d.get("evidence"), list)
                   and not any(str(x).strip() for x in d["evidence"]))]
    r.add("4.14e", "每维 ≥1 证据位置", not ev_missing,
          f"缺证据维度: {ev_missing}" if ev_missing else "")

    # 4.14f 缺省五维 rubric 下权重不得篡改（dim 集 == 默认 rubric 集时才成立；
    # 六维/自定义 profile 走 --rubric，只受 4.14b 权重和约束）
    #
    # ★N3（2026-12-02）fail-closed 修复——本判据是**唯一**能拦
    # 「权重此消彼长但 total 自洽」篡改的判据（4.14b 只查权重和=100、
    # 4.14c 只查 total 自洽），一旦失效等于反伪造能力归零。
    # 旧实现（:1131-1143）三处缺陷叠加成假绿通道：
    #   ① `except Exception: rubric = {}` —— 解析器任何异常都吞掉；
    #   ② `if rubric and ...` —— 空字典落 else 分支，判「自定义维度集 N/A」；
    #   ③ load_default_rubric() 本身**静默返回 {}**（表格格式漂移时），
    #      不抛异常 ⇒ ① 永不触发、② 恒真 ⇒ 篡改权重后 4.14f 判 PASS。
    # 实测复现：把 chapter-structure.md §2 表的「30%」写成「30」，
    # 4.14f 输出「维度权重与 rubric SSOT 一致（自定义维度集，N/A）」ok=True。
    # 现口径（与 score_quality.py 主流程对齐）：
    #   · rubric SSOT 解析失败（抛 RubricError / 不可用）⇒ **判 FAIL**
    #     （判据失效 ≠ 通过；fail-closed）
    #   · rubric 可用但 dim 集 ≠ rubric 集 ⇒ 合法「自定义维度集」⇒ N/A 放行
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from score_quality import load_default_rubric
    except Exception as e:
        # 连模块都导不进来 ⇒ 判据跑不了 ⇒ FAIL（不放行）
        r.add("4.14f", "维度权重与 rubric SSOT 一致", False,
              f"rubric 模块导入失败（判据未执行，非通过）: {e}")
    else:
        try:
            rubric = load_default_rubric()
        except Exception as e:
            # ★关键修复：SSOT 解析失败不再降级为「自定义维度集 N/A」，
            # 而是显式 FAIL——这正是旧实现放行篡改权重的通道。
            r.add("4.14f", "维度权重与 rubric SSOT 一致", False,
                  f"rubric SSOT 不可用（判据失效，非通过）: {e}")
        else:
            if set(dims) == set(rubric):
                bad = {n: (dims[n].get("weight"), rubric[n])
                       for n in rubric if dims[n].get("weight") != rubric[n]}
                r.add("4.14f", "维度权重与 rubric SSOT 一致", not bad,
                      f"权重被篡改（文件/rubric）: {bad}" if bad else "")
            else:
                # 合法自定义维度集（六维 profile / --rubric）⇒ N/A 放行。
                # 此时反伪造只剩 4.14b（权重和=100）+ 4.14c（total 自洽）。
                r.add("4.14f", "维度权重与 rubric SSOT 一致（自定义维度集，N/A）", True)


def main() -> int:
    ap = argparse.ArgumentParser(description="大学教材书稿校验器（门禁 4）")
    ap.add_argument("--work-root", required=True)
    ap.add_argument("--chapter", required=True)
    ap.add_argument("--target", type=int, default=None, help="字数目标（缺省取 frontmatter）")
    ap.add_argument("--strict", action="store_true", help="存在 FAIL 即 exit 1")
    ap.add_argument("--require-raster", action="store_true",
                    help="未栅格化图表也判 FAIL（默认仅 WARN，因 mmdc 可能不可用）")
    ap.add_argument("--json", action="store_true", help="JSON 输出")
    ap.add_argument("--exec-notebooks", action="store_true",
                    help="对数据图 notebook 真跑 nbconvert --execute（P2-4）；"
                         "环境无 jupyter 时自动降级为 N/A 而非 FAIL")
    ap.add_argument("--exec-timeout", type=int, default=300,
                    help="单 notebook 执行超时秒数（默认 300）")
    # ★P0-4（2026-12-11）：相位感知——DELIVER 保持 FAIL 语义，早跑相位把
    # 「尚未发生的交付态缺项」降级为 WARN，避免中途跑门禁 4 恒假红。
    # 不给 --phase → 保持历史口径（全部 FAIL），零破坏既有调用方。
    ap.add_argument("--phase", default=None,
                    choices=PHASE_ORDER,
                    help=f"当前相位（默认不指定＝历史口径：全部 FAIL）。"
                         f"可选：{'/'.join(PHASE_ORDER)}")
    args = ap.parse_args()

    work_root = Path(args.work_root).expanduser()
    md_path = find_delivery(work_root, args.chapter, "md")
    if md_path is None:
        print(f"[ERROR] 未找到 交付/*_{args.chapter}.md", file=sys.stderr)
        return 2
    text = md_path.read_text(encoding="utf-8")

    r = Result(phase=args.phase)
    check_frontmatter(text, r)
    check_headings(text, r)
    check_captions(text, r)
    check_xrefs(text, r)
    check_refs(text, r)
    check_exercise_ideology(text, r)
    check_words(md_path, args.target, r)
    # v1.1.0 四条新判据（此前仅规范声称、脚本零实现）
    check_data_figure_notebooks(text, work_root, args.chapter, r,
                                exec_notebooks=args.exec_notebooks,
                                exec_timeout=args.exec_timeout)
    check_terminology(text, r, args.chapter, work_root)
    check_provenance(text, work_root, args.chapter, md_path, r)
    check_quotation_tags(text, r)
    docx_path_pre = find_delivery(work_root, args.chapter, "docx")
    check_revision_state(text, work_root, args.chapter, docx_path_pre, r)
    check_fingerprint(text, work_root, args.chapter, r)
    check_r5_score(work_root, args.chapter, r)

    docx_path = find_delivery(work_root, args.chapter, "docx")
    media = check_docx(docx_path, r) if docx_path else -1
    if docx_path is None:
        # ── D-5 修复（2026-10-30 批次 B）─────────────────────────────────
        # 旧实现：docx 缺失时只记一条 WARN 并整段跳过 4.6 → `--strict` 仍 exit 0，
        # 即「docx 交付物根本没生成」被判通过（实测 FAIL 1 但 exit 0）。
        # 交付形态铁律是 md+docx 双格式，docx 缺失 = 交付物不完整 = 必须 FAIL。
        # 判据 ID 用 4.5d / 4.6d（docx-missing 专属），避免与正常分支的
        # 4.5 / 4.6a / 4.6b 同 ID 重复出现（重复 ID 会让报告出现两条同名判据）。
        r.add("4.5d", "docx 产物存在（交付形态 md+docx 双格式，缺一即不完整）", False,
              f"未找到 docx：{work_root / '交付'}/*_{args.chapter}.docx")
        r.add("4.6d", "docx 图数一致性可校验", False,
              "docx 缺失，无法校验图数一致性（4.6a/4.6b 不可评估）")

    # 4.6 图数一致：docx 媒体数 == 本次可嵌入图数
    # 关键（2026-10-30 修复）：assets/ 可能残留**上一章的陈旧资产**（如 9-9.png），
    # 直接数 PNG 个数会把陈旧资产算进来，导致 4.6a 误判为「一致」而实际缺图。
    # 判据改为：只统计 stem 属于**本章图位集合**的资产。
    #
    # ── D-11 修复（2026-10-30 批次 B）─────────────────────────────────
    # 旧实现只数 *.png，但 build_manuscript 对 SVG 记 raster="ok-vector"（矢量直嵌），
    # docx media 会 +1 而 png 数为 0 → **SVG 图一进交付必判 4.6a FAIL**（假红）。
    # 现口径改为「本章图位集合下所有可嵌入图（png + svg）」，与 build 侧对齐。
    asset_dir = work_root / "章节" / args.chapter / "figures" / "assets"
    slot_stems = {f"{a}-{b}" for a, b, _ in RE_FIGURE_SLOT.findall(text)}
    n_slots = len(slot_stems)
    pngs, svgs = [], []
    if asset_dir.is_dir():
        for p in sorted(asset_dir.glob("*.png")):
            if p.stem in slot_stems:
                pngs.append(p)
        for p in sorted(asset_dir.glob("*.svg")):
            if p.stem in slot_stems:
                svgs.append(p)
        stale = [p.name for p in sorted(asset_dir.iterdir())
                 if p.is_file() and p.suffix in (".png", ".svg") and p.stem not in slot_stems]
        if stale:
            r.warn("4.6c", "assets/ 无不属于本章的陈旧资产",
                   f"残留: {stale}（已忽略，不计入图数；建议清理）")
    n_png = len(pngs)
    n_embed = len(pngs) + len(svgs)   # 可嵌入图总数（PNG 栅格图 + SVG 矢量图）

    if media >= 0:
        # D-11：口径与 build 侧对齐 —— 可嵌入图 = PNG(栅格) + SVG(矢量直嵌)
        r.add("4.6a", f"docx 内嵌图数({media}) == 可嵌入图数({n_embed})",
              media == n_embed,
              f"docx media={media} / png={n_png} + svg={len(svgs)} = {n_embed}")
    if n_embed < n_slots:
        lv = "FAIL" if args.require_raster else "WARN"
        r.add("4.6b", f"全部图表已栅格化（{n_embed}/{n_slots}）", False,
              f"未栅格化 {n_slots - n_embed} 个；交付时必须在质量报告显式列出", level=lv)

    if args.json:
        print(json.dumps({"items": r.items,
                          "failures": len(r.failures),
                          "warns": len(r.warns)}, ensure_ascii=False, indent=2))
    else:
        print("=" * 62)
        print(f"书稿校验（门禁 4）| {md_path.name}")
        print("=" * 62)
        for i in r.items:
            mark = "✓" if i["ok"] else ("⚠" if i["level"] == "WARN" else "✗")
            print(f"  {mark} [{i['id']}] {i['desc']}")
            if not i["ok"] and i["detail"]:
                print(f"        → {i['detail']}")
        print("-" * 62)
        print(f"FAIL {len(r.failures)} | WARN {len(r.warns)} | PASS "
              f"{sum(1 for i in r.items if i['ok'])}")
        print("=" * 62)

    if args.require_raster and any(i["id"] == "4.6b" and not i["ok"] for i in r.items):
        return 1
    return 1 if (args.strict and r.failures) else 0


if __name__ == "__main__":
    sys.exit(main())
