#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_citations_r7.py — R7 全文级引用核验器（包内固化版，v1.0.0）

来源与固化理由
================
v1–v5 的迭代版核验器一直活在 /tmp（会话临时区）——/tmp 清理即丢失，
R7 复核是「门禁 4.12d 只校验格式不校验真伪」的唯一补位手段，属**主链路资产**，
须随包分发。本文件 = /tmp/l1b_r7_verify_v5.py（分层判定 + 词表统一）
+ /tmp/l1b_r7_export_claims_v4.py（引用单元提取）合并固化，逻辑未改，
仅做三处工程化调整：
  ① 路径参数化（--work-root/--chapter 替代写死的工作区路径）；
  ② 产物落 {WORK_ROOT}/章节/{ch##}/review/r7_result.json（替代 /tmp）；
  ③ 增 --self-test 自检（不联网，验证提取器/判定器的确定性部分）。

四轮迭代史（每轮由具体假阳性/假阴性证据驱动，详见两章 r7_verification_log.md）
================================================================================
v1 整句中文匹配 → 21/21 假阳性 → v2 领域实体词典；
v2 裸数字命中 → 33518122 假阴性 → v3 数值+单位邻近；
v3 rfind("。") 跨行吞并 → 3 处假阳性 → v4 引用单元提取；
v4 NUM 词表与摘要空格形态不一致 → 41352071 '80 %-100 %' 假阴性 → v5 词表统一+空格容错。

已知边界（如实声明，禁止当「判 death」用）
================================================================================
· THEME 白名单会产生「主题错配」假阳性（v4 实测 11 处误报，题名逐条证伪）——
  「不支持（主题错配）」判定须人工复核题名后才可采信；
· 摘要级文献的数值结论只能判「未在摘要出现」，不能判「文献不支持」。

退出码：0 完成 | 2 输入错误 | 3 网络全败（无任何文献取回）

用法
================================================================================
  python3 scripts/verify_citations_r7.py --work-root "$WORK_ROOT" --chapter ch_01
  python3 scripts/verify_citations_r7.py --self-test
  # ★P2-3：消费 md 核验日志（人工逐字核验）⇒ 与联网模式同一份 r7_result.json
  python3 scripts/verify_citations_r7.py from-md --work-root "$WORK_ROOT" --chapter ch08
"""
from __future__ import annotations

import argparse
import json
import re
import ssl
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

# ── ★L（v2.11.2）：判据数据外置——通用层零学科常量（ADR-02 收口）────────────
# 病灶：v2.10.2 固化 R7 时三词典（120/32/73 条）+ 数值单位表写死在通用层脚本，
#       v2.10.5 ★K 只把 §7b 的 5 条样例与 73 个 theme 对象下沉，主体词典仍留在
#       scripts/ → CI「学科中立性门禁」自 2026-11-04 起连续红灯（22 处 HARD 命中）。
# 修法：完整数据落 references/profiles/（门禁豁免的学科化数据源唯一合法落点），
#       本文件只保留加载与判定逻辑；默认 profile 语义不变，三条数值正则 pattern
#       与外置前逐字比对通过（回归断言见 tests/test_r7_entities_externalized.py）。
_PKG_ROOT = Path(__file__).resolve().parent.parent
_ENTITY_DATA = _PKG_ROOT / "references" / "profiles" / "r7-entities-veterinary.json"


def load_entity_data(path=None):
    """载入学科化判据数据；缺失/损坏一律显式报错，禁止静默回落空词典。"""
    p = Path(path) if path else _ENTITY_DATA
    if not p.is_file():
        raise FileNotFoundError(f"R7 判据数据文件缺失：{p}")
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        raise ValueError(f"R7 判据数据文件不可解析：{p}（{e}）") from e
    if d.get("schema") != "r7-entities/v1":
        raise ValueError(f"R7 判据数据文件 schema 不合法：{d.get('schema')!r}")
    missing = [k for k in ("entity_map", "generic_entities", "theme_entities",
                           "num_units") if k not in d]
    if missing:
        raise ValueError(f"R7 判据数据文件缺键：{missing}")
    units = d["num_units"]
    miss_u = [k for k in ("NUM_RE", "NUM_TIGHT", "NUM_CN", "num_hit")
              if k not in units]
    if miss_u:
        raise ValueError(f"R7 判据数据文件 num_units 缺键：{miss_u}")
    return d


_DATA = load_entity_data()
ENTITY_MAP = {k: list(v) for k, v in _DATA["entity_map"].items()}
GENERIC_ENTITIES = set(_DATA["generic_entities"])
THEME_ENTITIES = set(_DATA["theme_entities"])
_NUM_UNITS = _DATA["num_units"]


def _units_alt(key):
    """把单位词表拼成正则分支（re.escape 保证字面量，避免元字符注入）。"""
    return "|".join(re.escape(u) for u in _NUM_UNITS[key])


STOP_EN = {
    "the", "and", "for", "with", "this", "that", "from", "when", "will", "have",
    "been", "were", "which", "than", "their", "there", "these", "those", "such",
    "also", "more", "most", "other", "into", "about", "protein", "acid", "type",
    "level", "levels", "result", "results", "study", "studies", "data", "using",
    "showed", "show", "here", "both", "after", "before", "during", "between",
    "first", "second", "third", "same", "different", "several", "various",
    "however", "therefore", "because", "while", "where", "which", "these",
    "based", "overall", "these", "thus", "hence", "via", "per", "one", "two",
}
STOP_ZH = {
    "的", "是", "在", "和", "与", "或", "为", "可", "出现", "主要", "常", "更",
    "这", "那", "如果", "基本", "其中", "以及", "因为", "因此", "所以", "具有",
    "包括", "导致", "造成", "则", "但", "也", "都", "必须", "应", "需要", "不",
    "无", "重要", "关键", "核心特征", "确证", "确诊性", "依据", "同时", "进一步",
    "提示", "显示", "表明", "研究", "分析", "观察", "特点", "特征", "情况",
}

# 数值：必须带单位，且支持区间（单位词表来自判据数据文件，通用层零学科常量）
#
# ★缺陷③修复（最终验收实测暴露，PMID 29911151）：
#   文献摘要原文 "ranged from 76.80 to 84.41%"（英文连接词 to）
#   主张写法     "76.80%–84.41%"（U+2013 短破折号）
#   ⇒ 旧分隔符集 `[~～\-—至]` 既不含 U+2013、也不含英文 to/and/or
#      ⇒ 区间两端数值漏检 ⇒ 误判「定量未获支撑」（假阴性）。
#   修法：分隔符集抽为 SSOT（`_RANGE_SEP`），NUM_RE / NUM_TIGHT / num_hit
#         三处共用，不再各写各的（此前三处各写各的，本身就是漂移源）。
#   ★只做**书写形式**等价（分隔符/尾零/单位位置），不改有效数字。
_RANGE_SEP = r"[~～\-—–至]|\b(?:to|and|or)\b"
_RANGE_SEP_ALT = (r"(?:~|～|-|—|–|至|\bto\b|\band\b|\bor\b)")

NUM_RE = re.compile(
    r"(\d+(?:\.\d+)?)"
    r"(?:\s*(?:" + _RANGE_SEP_ALT + r")\s*(\d+(?:\.\d+)?))?"
    r"\s*(?:" + _units_alt("NUM_RE") + r")"
)

# v5 修正：数值与单位之间允许空格（实测 41352071 摘要原文为 "80 %-100 % protection"
#          —— 百分号前有空格，v4 正则要求紧邻 ⇒ 假阴性「定量未获支撑」）
NUM_TIGHT = re.compile(
    r"(\d+(?:\.\d+)?)"
    r"(?:\s*(?:" + _RANGE_SEP_ALT + r")\s*(\d+(?:\.\d+)?))?"
    r"\s*(?:" + _units_alt("NUM_TIGHT") + r")"
)
# 中文计数型数值（"1568 例感染"）：数字 + 可选空格 + 中文计数词
NUM_CN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:" + _units_alt("NUM_CN") + r")"
)

SENT_END = "。！？"

# ★P0-1（2026-12-11）：锚点识别改走标签语法 SSOT（`_label_syntax`）。
#
# 病灶（诊断报告 P0-1b，真实稿实测）：旧正则 `\[实\]\(PMID:\s*(\d+)\)` 只认
# **Markdown 链接式**锚 `[实](PMID:123)`。而真实稿 `e2e-p1/章节/ch08/draft_R2.md`
# 的主形态是 `[实：PMID:33066232 等]`（冒号分隔 + 载荷内联）——
# 该正则命中 **0 处** ⇒ R7 输出「正文无 [实](PMID: …) 锚点——无事可核」
# 且 **exit 0** ⇒ **把「无法核验」报告成「无需核验」**，
# 是本包最危险的一种失败形态（真实稿实有 7 个可核验 PMID）。
#
# 新口径：三种锚形态全部识别，且只取正文区（排除 frontmatter 与文末元信息段）：
#   ① `[实](PMID:123)`   —— 旧规范
#   ② `[实：PMID:123]`   —— 真实稿主形态
#   ③ `[实·PMID:123]`   —— 分隔号变体
# ANCHOR_RE 保留为兼容入口（外部调用点仍按 group(1) 取 PMID）。
from _label_syntax import (  # noqa: E402 — scripts 同目录
    LABEL_RE, iter_body_labels, iter_label_anchors,
)

# 兼容正则：仅匹配旧的 Markdown 链接式锚（保留给自检与外部调用）
ANCHOR_RE = re.compile(r"\[实\]\(PMID:\s*(\d+)\)")
# 扩面正则：匹配全部锚形态（供 extract_all 使用）
ANCHOR_RE_ALL = re.compile(
    r'\[(?P<type>实|估|引|待核实)'
    r'(?:(?P<sep>[·・:：])(?P<payload>[^\]]*))?\]'
    r'(?:\s*\(\s*(?P<link>PMID\s*[:：]\s*\d+)'
    r'\s*\))?'
)


def _iter_anchors(text: str):
    """产出 (pmid, start, end, label_text)——全部锚形态，正文区。

    与旧 `ANCHOR_RE` 语义对齐：只取 `实` 标签（`估/引/待核实` 不是可核验数据源），
    但**放宽锚的书写形态**（旧：只认 `(PMID:N)`；新：认 `[实：PMID:N]`）。

    ★锚位置指向标签内部锚标识本身（`iter_label_anchors`）——
      一个标签可内联多个 PMID，若都指向标签起点，
      按锚切分引用作用域时第 2、3 个锚作用域为空 ⇒ claim 丢失。
    """
    for lm in iter_body_labels(text):
        if lm.type != '实':
            continue
        for a in lm.anchors:
            if not a.upper().startswith('PMID:'):
                continue
            pmid = a.split(':', 1)[1].strip()
            if not pmid.isdigit():
                continue
            yield pmid, lm.start, lm.end, lm.text


def _iter_anchors_pos(text: str):
    """产出 (pmid, anchor_start, anchor_end, label_text)——锚位置精确到标识符。"""
    for (ltype, a, st, en) in iter_label_anchors(text):
        if ltype != '实':
            continue
        if not a.upper().startswith('PMID:'):
            continue
        pmid = a.split(':', 1)[1].strip()
        if not pmid.isdigit():
            continue
        yield pmid, st, en, ''


# ───────────────────────── 主张提取（引用作用域） ─────────────────────────
def unit_of(lines, idx):
    """返回覆盖 idx 的引用单元 (start, end, text)"""
    i = idx
    while i > 0 and lines[i].strip() and not lines[i].lstrip().startswith(
            ("|", "#", ">", "<!--", "```")) and not re.match(r"^\s*(?:[-*+]\s|\d+\.\s)", lines[i]):
        i -= 1
    start = i
    j = idx
    while j + 1 < len(lines) and lines[j + 1].strip() and not lines[j + 1].lstrip().startswith(
            ("|", "#", ">", "<!--", "```")) and not re.match(r"^\s*(?:[-*+]\s|\d+\.\s)", lines[j + 1]):
        j += 1
    return start, j, "\n".join(lines[start:j + 1])


def strip_md(s):
    # ★P0-1：标签剔除改走 SSOT——旧正则只认 `[实]`/`[估]`/`[引]`/`[待核实…]`
    #   四种固定形态，真实稿的 `[实：PMID:33066232 等]` 剥不掉，
    #   会污染 claim 文本（把标签内容算进主张里）。
    s = LABEL_RE.sub("", s)
    # 悬空标签前缀：按锚位置切分作用域时，切口可能落在标签内部
    # （如 `[实：PMID:33066232 / PMID:…]` 的第二个锚切口），
    # 此时文本尾部只剩未闭合的标签开头 `[实：PMID:`，须一并清掉，
    # 否则它会混进 claim 文本。
    #   注：切口可能落在「标签开头 + 前一个锚已过」的位置 ⇒ 尾部形如
    #   `33066232 / PMID:`（无 `[`）。故先清掉带 `[` 的开头，
    #   再清掉残留的「PMID: 数字 / 」这类锚续行。
    s = re.sub(r'\[(?:实|估|引|待核实)(?:[·・:：][^\]\n]*)?$', '', s)
    s = re.sub(r'(?:PMID|DOI|ISBN|GB)\s*[:：]\s*[0-9A-Za-z._/\-]*\s*[/、,，]?\s*$',
               '', s)
    s = re.sub(r"\[来源：[^\]]*\]", "", s)
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.S)
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s, flags=re.S)
    s = re.sub(r"__(.+?)__", r"\1", s, flags=re.S)
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = s.replace("|", " ")
    return re.sub(r"\s+", " ", s).strip()


def scope_for(unit_text, anchor_positions, k, anchor_ends=None):
    """引用作用域：单锚点 → 整句；多锚点 → 紧邻分句。

    ★P0-1：`anchor_positions` 现在指向**锚标识内部**（`iter_label_anchors`），
      而非标签起点。故多锚点切分的「上一个锚之后」必须用上一个锚的**结束**位置，
      否则切点落在标签内部 ⇒ 上一个锚的数字尾巴漏进 claim
      （实测残留 `33066232 /`）。
      `anchor_ends` 缺省时退化为旧行为（用上一个锚的起点）。
    """
    a = anchor_positions[k]
    # 该锚点之前的文本
    before = unit_text[:a]
    # 剥掉锚点自身占位
    before_clean = strip_md(before)
    if len(anchor_positions) == 1:
        # 整句：从最后一个句界之后开始
        cut = -1
        for i in range(len(before_clean) - 1, -1, -1):
            if before_clean[i] in SENT_END:
                cut = i + 1
                break
        return before_clean[cut:] if cut >= 0 else before_clean
    # 多锚点：先切到上一个锚点之后，再取最后一个分句
    if k > 0:
        prev = anchor_positions[k - 1]
        prev_end = anchor_ends[k - 1] if anchor_ends else prev
        # ★P0-1：同一标签内的多个锚（如 `[实：PMID:A / PMID:B 多源一致]`）
        #   语义是「**同一主张**由多个来源共同支持」——
        #   若按锚切分，第 2、3 个锚的区间只剩分隔符 ⇒ claim 为空。
        #   故：区间内不含实质文字时，回退到**该标签之前**的分句。
        seg_raw = unit_text[max(prev_end, 0):a]
        seg = strip_md(seg_raw)
        if not seg.strip(' /、,，;；'):
            # 同标签内多锚 ⇒ 沿用第一个锚的 claim（标签前的主张）
            return scope_for(unit_text, anchor_positions, 0, anchor_ends)
    else:
        seg = before_clean
    cut = -1
    for i in range(len(seg) - 1, -1, -1):
        if seg[i] in "；;，,——":
            cut = i + 1
            break
    return seg[cut:] if cut >= 0 else seg


def extract_all(draft_text):
    body = draft_text.split("## 参考文献")[0]
    lines = body.split("\n")
    rows = []
    # ★P0-1：锚点扫描改走 SSOT（覆盖 `[实：PMID:N]` 等全部形态）
    #   旧实现逐行 `ANCHOR_RE.search(line)` ⇒ 真实稿一条都扫不到 ⇒ rows=[] ⇒
    #   R7 报「无事可核」并 exit 0（假绿）。
    #
    #   【实现注记】锚必须在**全稿**上扫描后再按行归位——
    #   若逐行调用 `_iter_anchors(line)`，`_label_syntax.split_body_and_meta`
    #   会把以 `---` 开头或命中元信息标题的单行当成整段元信息挖空 ⇒ 锚被抹掉。
    #   故此处先全稿定位，再映射到行。
    all_anchors = list(_iter_anchors_pos(body))
    if not all_anchors:
        return []
    # 行首偏移表（用于把全稿字符位置映射到行号与行内位置）
    line_offsets: list[int] = []
    off = 0
    for ln in lines:
        line_offsets.append(off)
        off += len(ln) + 1

    def _locate(pos: int) -> tuple[int, int]:
        """字符位置 → (行号 0 起, 行内偏移)。"""
        lo, hi = 0, len(line_offsets) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if line_offsets[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo, pos - line_offsets[lo]

    by_line: dict[int, list[tuple[str, int, int]]] = {}
    for (pm, st, en, _t) in all_anchors:
        idx, in_line = _locate(st)
        by_line.setdefault(idx, []).append((pm, in_line, en - line_offsets[idx]))

    for idx in sorted(by_line):
        line = lines[idx]
        s, e, utext = unit_of(lines, idx)
        utext_start = line_offsets[s]
        # 单元内的锚（按位置排序）
        unit_hits = []
        for (pm, st, en, _t) in all_anchors:
            if utext_start <= st < utext_start + len(utext):
                unit_hits.append((pm, st - utext_start, en - utext_start))
        unit_hits.sort(key=lambda x: x[1])
        pos = [h[1] for h in unit_hits]
        pmids = [h[0] for h in unit_hits]
        ends = [h[2] for h in unit_hits]
        for k, (p, pm) in enumerate(zip(pos, pmids)):
            rows.append({
                "pmid": pm,
                "line": idx + 1,
                "unit_start": s + 1,
                "unit_end": e + 1,
                "n_anchors_in_unit": len(pos),
                "claim": scope_for(utext, pos, k, anchor_ends=ends),
                "raw_line": line.strip()[:400],
            })
    return rows


# ───────────────────────── 取数通道 ─────────────────────────
def fetch(url, retries=3, timeout=45):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:      # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{last}")


def esummary(pmid):
    url = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
           f"?db=pubmed&id={pmid}&retmode=json")
    d = json.loads(fetch(url))
    res = d.get("result", {}).get(pmid)
    if not res:
        return None
    pmcid = next((a.get("value") for a in res.get("articleids", [])
                   if a.get("idtype") == "pmc"), None)
    return {"title": res.get("title", ""), "journal": res.get("fulljournalname", ""),
            "year": res.get("pubdate", ""), "pmcid": pmcid}


def pmc_fulltext(pmcid):
    xml = fetch(f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
                f"?db=pmc&id={pmcid}&retmode=xml")
    xml = re.sub(r"<ref-list.*?</ref-list>", " ", xml, flags=re.S)
    xml = re.sub(r"<[^>]+>", " ", xml)
    return re.sub(r"\s+", " ", xml)


def abstract_text(pmid):
    t = fetch(f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
              f"?db=pubmed&id={pmid}&rettype=abstract&retmode=text")
    return re.sub(r"\s+", " ", t)


# ───────────────────────── 判定工具 ─────────────────────────
def hit_en(text, tok):
    pat = r"(?<![\w])" + re.escape(tok) + r"(s|es)?(?![\w])"
    return bool(re.search(pat, text.lower()))


def _num_variants(num: str):
    """数值的等价书写形式（尾零归一）。

    ★缺陷②修复：主张与文献的尾零写法不一致会导致数值漏检。
    候选集：原值 / 去尾零（`76.80`→`76.8`）/ 补一位尾零（`76.8`→`76.80`）。
    仅在含小数点时做归一；整数保持原样（避免 `80` 与 `80.0` 的歧义）。
    """
    out = [num]
    if "." not in num:
        return out
    try:
        # 仅做「是否为合法数值」的校验；结果不参与后续逻辑，
        # 故不绑定变量（pyflakes 零告警要求：赋值后未使用会被判 unused）。
        float(num)
    except ValueError:
        return out
    trimmed = num.rstrip("0").rstrip(".")
    if trimmed and trimmed != num:
        out.append(trimmed)
    # 补一位尾零（仅当去尾零后有 1 位小数）
    if "." in trimmed:
        out.append(trimmed + "0")
    # 避免浮点格式化引入科学计数法
    out = [x for x in out if x and "e" not in x.lower() and "inf" not in x.lower()]
    seen, res = set(), []
    for x in out:
        if x not in seen:
            seen.add(x)
            res.append(x)
    return res


def num_hit(body, num):
    r"""数值 + 单位邻近命中（R7 v3 引入，v4 扩展，v5 修正空格容错）

    v5 修正证据：41352071 摘要原文 "all vaccines provided 80 %-100 % protection from
    mortality" —— 百分号前有空格；v4 的 ``num+\s*%`` 实际能匹配，但 v4 的 NUM_RE
    抽取阶段把 "80 %-100 %" 切成 (80, 100)，随后 num_hit 用 ``(?<!\w.)80\s*%``
    需要百分号紧邻，而正文中文主张写的是「80%—100%」（无空格）——
    真因是**单位集合遗漏「%」与中文计数词**在 NUM_RE 与 num_hit 之间不一致。
    v5 统一：NUM_RE 与 num_hit 共用同一单位词表，且允许中间空格。
    """
    units = _NUM_UNITS["num_hit"]
    # ★缺陷②修复（最终验收实测暴露）：主张写 `76.80%`、文献正文写 `76.8 %`
    #   ⇒ 字面量匹配不命中 ⇒ 误判「定量未获支撑」。
    #   修法：**尾零归一**——同一数值的等价写法全部纳入候选：
    #     76.80 ⇄ 76.8（去尾零）；76.8 ⇄ 76.80（补尾零）。
    #   ★只改书写形式，不改有效数字（不做四舍五入），故不引入语义误判。
    cands = _num_variants(num)
    for u in units:
        for cand in cands:
            pat = (r"(?<![\w.])" + re.escape(cand)
                   + r"(?:\s*(?:" + _RANGE_SEP_ALT + r")\s*\d+(?:\.\d+)?)?"
                   + r"\s*" + re.escape(u) + r"(?![\w])")
            if re.search(pat, body.lower()):
                return True
    # ★缺陷③补充：英文文献常见的「区间两端只挂末项单位」写法——
    #   "ranged from 76.80 to 84.41%"（76.80 后面没有 %）
    #   ⇒ 上面的「数值紧邻单位」模式对区间首项不成立。
    #   放宽：允许「首项 + 区间连接符 + 末项 + 单位」整体命中。
    for cand in cands:
        pat = (r"(?<![\w.])" + re.escape(cand)
               + r"\s*(?:" + _RANGE_SEP_ALT + r")\s*\d+(?:\.\d+)?"
               + r"\s*" + re.escape(u) + r"(?![\w])")
        if re.search(pat, body.lower()):
            return True
    return False


def entities_in(claim):
    """抽取主张内的领域实体。

    ★缺陷①修复（最终验收实测暴露）：本函数原返回 `(zh, out)`，其中
    `out = zh + en`（**中英合并**）。`evaluate()` 把第二项当纯英文实词用
    （`len(w) >= 5` 过滤）⇒ 中文实体（如「鸡」）被整段丢弃 ⇒
    「只含中文实体」的主张一律判主题错配（结构性假阳性）。

    修法：拆成三项，**职责清晰**：
      · zh        —— 中文实体词（来自 ENTITY_MAP）
      · en_words  —— **纯英文**实词（长度 ≥3、非停用词）
      · all_terms —— zh + en_words（供「任何术语命中」类判断用）
    """
    zh = [z for z in ENTITY_MAP if z in claim]
    en = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", claim)]
    en = [w for w in en if w not in STOP_EN and len(w) >= 3]
    # 去重保序（分列处理：zh 与 en_words 各自保序）
    def _dedup(items):
        seen, out = set(), []
        for x in items:
            k = x.lower()
            if k not in seen:
                seen.add(k)
                out.append(x)
        return out
    zh = _dedup(zh)
    en_words = _dedup(en)
    return zh, en_words, zh + en_words


# ── ★K（v2.10.5）：判据层学科化——profile §7b 覆盖默认判据数据 ──────────────
# 病灶（第六轮扫描 K1-K5）：三词典 100% 兽医域硬编码（120 词条 0 跨学科词）且不读
# profile——非兽医教材跑 R7 时实体命中恒不适用（判「全部缺实体」假阳性），
# 与 B3 已完成的判据层学科化（数值触发词/指标正则下沉 profile §7）同构违规。
# 修法与 B3 同源：profile `§7b` 声明 `entity_map`（中文名: 英文候选|候选）与
# `theme_entities`（白名单）——profile 有配置则**覆盖**内置默认；无则回落 + WARN。


def load_profile_entities(profile: str | None):
    """读 profile §7b → (entity_map 增补/覆盖 dict, theme_entities set, warn|None)。

    解析格式（§7b 列表行）：
      - 中文名: 候选|候选|候选          → entity_map 条目
      - theme_entities（…）：A, B, C   → 主题白名单整组替换
    profile 未给 → (None, None, WARN 文本)；§7b 缺失但 profile 是 veterinary →
    静默回落（默认数据即兽医域，语义等价）；非兽医学科缺 §7b → 显式 WARN
    （判据恒不适用，结果可能全是假阳性——不得静默）。
    """
    if not profile:
        return None, None, None
    p = _PKG_ROOT / 'references' / 'profiles' / f'{profile}.md'
    if not p.is_file():
        return None, None, f'profile 不存在：{p}（回落默认判据数据，判定可能失真）'
    text = p.read_text(encoding='utf-8')
    m = re.search(r'###\s*§?7b[\.．]?\s*R7 核验实体词典(.*?)(?=###|\Z)', text, re.S)
    if not m:
        if profile == 'veterinary':
            return None, None, None  # 内置默认即兽医域，语义等价，静默
        return (None, None,
                f'profile {profile} 缺 §7b 实体词典——实体/主题判据回落兽医默认，'
                f'非兽医学科将产生系统性假阳性（请补 §7b）')
    seg = m.group(1)
    emap: dict[str, list[str]] = {}
    themes: set[str] | None = None
    for line in seg.splitlines():
        s = line.strip()
        if s.startswith('-') and ':' in s and not s.startswith('- theme_entities'):
            body = s.lstrip('- ').strip()
            zh, _, cand = body.partition(':')
            zh, cand = zh.strip(), cand.strip()
            if zh and cand:
                emap[zh] = [c.strip() for c in cand.split('|') if c.strip()]
        elif s.startswith('- theme_entities'):
            after = s.split('：', 1)[-1] if '：' in s else ''
            if after:
                # 分隔符兼容：顿号（、）/逗号（, ,）/分号
                parts = re.split(r'[、,，;；]', after)
                themes = {x.strip() for x in parts if x.strip()}
    return emap or None, themes, None


def apply_profile(profile: str | None):
    """把 §7b 配置应用到全局词典（进程内一次）。返回 WARN 或 None。"""
    global ENTITY_MAP, THEME_ENTITIES
    emap, themes, warn = load_profile_entities(profile)
    if emap:
        merged = dict(ENTITY_MAP)
        merged.update(emap)
        ENTITY_MAP = merged
    if themes:
        THEME_ENTITIES = themes
    return warn


def evaluate(claim, title, abstract, body, source):
    """分层判定：返回 dict

    v5 核心修正
    ----------
    1. **主题判定只看「文献核心对象」**：v4 把泛化宿主（鸡/鸭/鹅…）也算进核心实体，
       于是「鸡+曲霉菌病」主张因 L1 题名无「chicken」而被误判主题错配
       ⇒ v5 用 THEME_ENTITIES 白名单，并要求**至少一个核心实体在 L1 或 L2 命中**。
    2. **实体覆盖以全文为准，摘要命中记为「题名/摘要」但不算缺失**：
       摘要级文献（无 PMC 全文）则只能到摘要层。
    3. **数值缺失只在有全文时判**：摘要级文献的数值不能由摘要单独确证，
       记为「摘要级（数值未在摘要出现）」而非硬性缺失。
    """
    zh, en_words, all_terms = entities_in(claim)
    l1 = (title + " " + abstract).lower()      # L1 题名+摘要
    l2 = body.lower()                          # L2 全文正文
    has_full = source == "全文"

    # ── 实体覆盖 ──
    missed, hit_by = [], []
    for z in zh:
        cands = ENTITY_MAP[z]
        if any(hit_en(l2, c) for c in cands):
            hit_by.append((z, "全文"))
        elif any(hit_en(l1, c) for c in cands):
            hit_by.append((z, "题名/摘要"))
        else:
            missed.append(z)

    # 英文实词（过外推检测信号）
    missed_en = [w for w in en_words if len(w) >= 4 and not hit_en(l2, w)]

    # ── 数值 ──
    nums = []
    for a, b in NUM_RE.findall(claim):
        nums.append(a)
        if b:
            nums.append(b)
    for a in NUM_CN.findall(claim):
        nums.append(a)
    nums = list(dict.fromkeys(n for n in nums if n not in ("1", "2", "3", "4", "5")))
    missed_nums = [n for n in nums if not num_hit(l2 + " " + l1, n)]

    # ── 主题相关性：核心实体在 L1 或 L2 命中 ──
    # ★缺陷①修复：无核心实体时，原实现只用**英文**实词（len≥5）判断；
    #   中文实体被上游 entities_in 合并进 en_words 后同样被 len≥5 过滤，
    #   导致「只含中文实体」的主张候选集为空 ⇒ 恒判主题错配。
    #   修法（分层，口径与 core 分支一致）：
    #   ① 有核心实体 → 核心实体在 L1/L2 命中即可；
    #   ② 无核心实体但有中文实体 → 中文实体在 L1/L2 命中即可；
    #   ③ 完全无实体（纯数值主张）→ 不判主题错配（交由数值/实体覆盖层判定）。
    core = [z for z in zh if z in THEME_ENTITIES]
    theme_ok = True
    if core:
        theme_ok = any(
            any(hit_en(l1, c) or hit_en(l2, c) for c in ENTITY_MAP[z]) for z in core
        )
    elif zh:
        theme_ok = any(
            any(hit_en(l1, c) or hit_en(l2, c) for c in ENTITY_MAP[z]) for z in zh
        )
    elif en_words:
        theme_ok = any(hit_en(l1, w) or hit_en(l2, w) for w in en_words if len(w) >= 5)

    # ── 判定 ──
    if not theme_ok:
        verdict = "不支持（主题错配）"
    elif missed_nums:
        verdict = ("部分支持（定量未获支撑）" if has_full
                   else "部分支持（摘要级·数值未在摘要出现）")
    elif missed:
        verdict = ("部分支持（定性未获全文支撑）" if has_full
                   else "部分支持（摘要级·实体未在摘要出现）")
    else:
        verdict = "支持"

    return {
        "verdict": verdict,
        "theme_ok": theme_ok,
        "entities": zh,
        "core_entities": core,
        "entities_hit": hit_by,
        "missed_entities": missed,
        "missed_en": missed_en,
        "nums": nums,
        "missed_nums": missed_nums,
        "source": source,
    }




# ═══════════════════════ 主控 ═══════════════════════

def self_test() -> int:
    """确定性自检（不联网）：提取器 + 数值判定 + 实体抽取。"""
    ok = True
    # 1) 引用单元提取：多锚点单元各取紧邻分句
    lines = ["H5Nx可感染鸡鸭鹅[实](PMID: 111)；水禽极少发ILTV[实](PMID: 222)。"]
    unit = unit_of(lines, 0)
    pos = [m.start() for m in ANCHOR_RE.finditer(unit[2])]
    c0 = scope_for(unit[2], pos, 0)
    c1 = scope_for(unit[2], pos, 1)
    print(f"  claim#0 = {c0!r}")
    print(f"  claim#1 = {c1!r}")
    if "H5Nx" not in c0 or "水禽" not in c1:
        print("  ✗ 多锚点分句归属错误"); ok = False
    # 2) 数值+单位邻近（v5 词表）
    body = "all vaccines provided 80 %-100 % protection from mortality"
    if not num_hit(body.lower(), "80") or not num_hit(body.lower(), "100"):
        print("  ✗ '80 %-100 %' 空格形态未命中"); ok = False
    # 3) 数值抽取：区间两数分别捕获 + 中文计数
    nums = []
    for a, b in NUM_RE.findall("25~50 ppm 与 1568 例"):
        nums.append(a)
        if b: nums.append(b)
    nums += NUM_CN.findall("共 1568 例感染")
    if "25" not in nums or "50" not in nums or "1568" not in nums:
        print(f"  ✗ 数值抽取不完整: {nums}"); ok = False
    # 4) 实体抽取
    zh, en_w, all_t = entities_in("鸡舍氨气读数达到 100 ppm 时出现角膜溃疡")
    if "氨气" not in zh:
        print(f"  ✗ 实体抽取失败: {zh}"); ok = False
    # ★缺陷①回归护栏：中文实体**不得**混进英文实词列表
    if any(not w.isascii() for w in en_w):
        print(f"  ✗ 英文实词列表混入非 ASCII 项: {en_w}"); ok = False
    # 5) ★K（v2.10.5）学科中立：profile §7b 加载与覆盖
    emap_v, th_v, w_v = load_profile_entities("veterinary")
    if w_v is not None:
        print(f"  ✗ veterinary 加载异常: {w_v}"); ok = False
    emap_c, th_c, w_c = load_profile_entities("computer-science")
    if not emap_c or not th_c:
        print(f"  ✗ computer-science §7b 未解析出词典: emap={bool(emap_c)} theme={bool(th_c)} warn={w_c}")
        ok = False
    else:
        if "哈希表" not in emap_c or "hash" not in emap_c["哈希表"][0].lower():
            print(f"  ✗ CS entity_map 词条解析错: {emap_c.get('哈希表')}"); ok = False
        if not ({"算法", "并发"} <= th_c):
            print(f"  ✗ CS theme_entities 解析错: {sorted(th_c)[:6]}"); ok = False
        print(f"  ✓ CS §7b 词典: entity_map {len(emap_c)} 词条 / theme {len(th_c)} 对象")
    _, _, w_missing = load_profile_entities("law")
    if w_missing is not None:
        print(f"  ✗ law §7b 应可解析（得到 warn={w_missing!r}）"); ok = False
    _, _, w_none = load_profile_entities(None)
    if w_none is not None:
        print("  ✗ 无 profile 应静默回落"); ok = False
    print("✓ self-test 通过" if ok else "✗ self-test 失败")
    return 0 if ok else 1


# ═══════════════════════ ★P2-3 md 形态消费（from-md）═══════════════════════
#
# 病灶（方案 P2-3「触发原因」）：
#   examiner 产 `r3_verification_log.md`（人工可读、逐字证据充分），
#   `verify_citations_r7.py` 产 `r7_result.json`（机器可读），
#   两者**形态不兼容** ⇒ r7 长期空转、指标「引用核验通过率」永久 N/A。
#
# 本段把 md 形态**归一**成与联网模式**逐条同构**的 r7_result.json
# ⇒ 同一份 SSOT JSON，双轨统一，指标可计算。

RE_MD_PMID = re.compile(r"PMID\s*[:：]?\s*(\d{5,9})")
RE_MD_DOI = re.compile(r"(10\.\d{4,5}/[^\s，,；;）)\]]+)")
RE_MD_YEAR = re.compile(r"(1[89]\d{2}|20\d{2})")
RE_MD_POS = re.compile(r"§\s*(\d+)\s*行\s*(\d+)")

#: 判定关键词（按优先级：失败 > 部分 > 通过）
_KW_FAIL = ("核验失败", "不通过", "FAIL", "不支持")
_KW_PART = ("部分支持", "待核实")
_KW_PASS = ("核验通过", "PASS", "通过")

#: 统计行交叉校验：统计：核验 7 / 通过 7 / 失败 0 / 待核实 0
RE_MD_STATS = re.compile(
    r"核验\s*(\d+)\s*[/|]\s*通过\s*(\d+)\s*[/|]\s*失败\s*(\d+)"
    r"\s*[/|]\s*待核实\s*(\d+)")


def _md_tables(text):
    """把 md 拆成表格块：[(表头 cells, [数据行 cells]), ...]。

    只保留**含明确结论列**（表头含「结论」或「结果」）的表块——
    否则 round*_report.md 里的「PMID | 检索产物位置 | 一致性」表
    会被误当成核验结论表（那些行没有 PASS/FAIL 语义）。
    """
    blocks, cur = [], []
    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("|") and s.count("|") >= 2:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cells and all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue  # 分隔行
            cur.append(cells)
        else:
            if cur:
                blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)

    out = []
    for rows in blocks:
        if not rows:
            continue
        header = rows[0]
        has_verdict_col = any(("结论" in h) or ("结果" in h) for h in header)
        if not has_verdict_col:
            continue
        out.append((header, rows[1:]))
    return out


def _verdict_cols(header):
    """定位「结论」/「结果」列下标（找不到返回 None）。"""
    for i, h in enumerate(header):
        if "结论" in h:
            return i
    for i, h in enumerate(header):
        if "结果" in h:
            return i
    return None


def _classify(cell_text, whole_row):
    """判 verdict。优先看结论列；结论列无关键词时退回整行。

    返回 (verdict|None, is_theme_mismatch)。
    """
    # 主题错配只在结论/结果列判定，且排除「无主题错配」这类否定表述
    theme_mismatch = ("主题错配" in cell_text
                      and "无主题错配" not in cell_text)
    for text in (cell_text, whole_row):
        if not text:
            continue
        if any(k in text for k in _KW_FAIL):
            v = ("不支持（主题错配）" if theme_mismatch
                 else "不支持（核验未通过）")
            return v, theme_mismatch
        if any(k in text for k in _KW_PART):
            return "部分支持（待核实）", theme_mismatch
        if any(k in text for k in _KW_PASS):
            return "支持", theme_mismatch
    return None, theme_mismatch


def parse_md_verification(text):
    """解析 md 核验记录 → list[dict]（与联网模式逐条同构）。

    每条：pmid / verdict / line / title / journal / year / doi / source。
    """
    records = []
    for header, rows in _md_tables(text):
        vcol = _verdict_cols(header)
        for cells in rows:
            row_text = " ".join(cells)
            m = RE_MD_PMID.search(row_text)
            if not m:
                continue
            pmid = m.group(1)
            cell_text = cells[vcol] if (vcol is not None and vcol < len(cells)) else ""
            verdict, theme_mm = _classify(cell_text, row_text)
            if verdict is None:
                # 结论列无明确结论 ⇒ 不计入统计（避免把「出处核对表」当核验结论）
                continue
            pos = RE_MD_POS.search(row_text)
            line = int(pos.group(2)) if pos else 0
            sec = pos.group(1) if pos else ""
            doi = ""
            md = RE_MD_DOI.search(row_text)
            if md:
                doi = md.group(1).rstrip(".,;，；")
            year = ""
            my = RE_MD_YEAR.search(row_text)
            if my:
                year = my.group(1)
            journal = ""
            if my:
                head = row_text[:my.start()]
                # 「核验通过（Pathogens 2020, 10.3390/...）」→ 刊名取年份前部分
                for sep in ("（", "(", "，", ","):
                    if sep in head:
                        head = head.rsplit(sep, 1)[-1]
                        break
                journal = head.strip(" ,;（）()")
            records.append({
                "pmid": pmid,
                "verdict": verdict,
                "line": line,
                "section": sec,
                "claim": "",
                "title": "",
                "journal": journal,
                "year": year,
                "doi": doi,
                "source": "md",
                "theme_mismatch": theme_mm,
            })
    return records


def _find_md_source(chapter_dir: Path, explicit: str | None):
    """定位 md 核验源：显式路径 > r3_verification_log.md > 最新 round*_report.md。"""
    if explicit:
        p = Path(explicit).expanduser()
        return (p if p.is_absolute() else chapter_dir / p)
    p = chapter_dir / "review" / "r3_verification_log.md"
    if p.is_file():
        return p
    reps = sorted((chapter_dir / "review").glob("round*_report.md"))
    if reps:
        def _verkey(p):
            m = re.search(r"round(\d+)", p.name)
            return int(m.group(1)) if m else 0
        return sorted(reps, key=_verkey)[-1]
    return None


def summarize(records, source_label):
    """聚合统计（方案 P2-3 回采字段）。"""
    total = len(records)
    support = sum(1 for r in records if r["verdict"] == "支持")
    unsupport = sum(1 for r in records if r["verdict"].startswith("不支持"))
    partial = sum(1 for r in records if r["verdict"].startswith("部分支持"))
    theme_mm = sum(1 for r in records if r.get("theme_mismatch"))
    return {
        "总数": total,
        "支持": support,
        "不支持": unsupport,
        "部分支持": partial,
        "主题错配": theme_mm,
        "来源": source_label,
        "通过率": round(support / total, 4) if total else None,
    }


def cmd_from_md(argv):
    """`from-md` 子命令：消费 md 核验日志 ⇒ 产 r7_result.json（SSOT 同构）。"""
    ap = argparse.ArgumentParser(
        prog="verify_citations_r7.py from-md",
        description="★P2-3：消费 md 核验日志（r3_verification_log.md / round*_report.md）"
                    "⇒ 产统一 r7_result.json")
    ap.add_argument("--work-root", required=True, help="WORK_ROOT")
    ap.add_argument("--chapter", default="ch_01", help="章号，如 ch08")
    ap.add_argument("--md", default=None,
                    help="md 核验日志路径（默认 章节/{ch}/review/r3_verification_log.md，"
                         "缺省回退最新 round*_report.md）")
    ap.add_argument("--out", default=None, help="r7_result.json 输出路径")
    ap.add_argument("--summary-out", default=None,
                    help="聚合统计 sidecar 路径（默认与 r7_result.json 同目录 r7_summary.json）")
    ap.add_argument("--source-label", default="r3-md(人工核验日志)",
                    help="来源标签（写入聚合统计）")
    args = ap.parse_args(argv)

    wr = Path(args.work_root).expanduser().resolve()
    chapter_dir = wr / "章节" / args.chapter
    md_path = _find_md_source(chapter_dir, args.md)
    if md_path is None or not md_path.is_file():
        print(f"[ERROR] md 核验日志不存在：{md_path}", file=sys.stderr)
        print("        （默认查找 章节/{ch}/review/r3_verification_log.md）",
              file=sys.stderr)
        return 2
    try:
        text = md_path.read_text(encoding="utf-8")
    except OSError as e:
        print(f"[ERROR] md 核验日志读不出：{e}", file=sys.stderr)
        return 2

    records = parse_md_verification(text)
    if not records:
        print(f"[WARN] {md_path} 未解析出任何核验结论——不得据此判「通过」",
              file=sys.stderr)
        return 1

    out_path = (Path(args.out) if args.out
                else chapter_dir / "review" / "r7_result.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(records, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    summary = summarize(records, args.source_label)
    # 统计行交叉校验（fail-closed：与 md 自报统计不一致 ⇒ 显式告警）
    ms = RE_MD_STATS.search(text)
    if ms:
        declared_total = int(ms.group(1))
        if declared_total != summary["总数"]:
            print(f"[WARN] 条数与 md 自报统计不一致："
                  f"解析 {summary['总数']} vs 自报 {declared_total}——"
                  f"请检查表格格式（该告警不阻塞，但结果不可直接采信）",
                  file=sys.stderr)
        summary["md_declared_total"] = declared_total
        summary["md_declared_pass"] = int(ms.group(2))

    sum_path = (Path(args.summary_out) if args.summary_out
                else out_path.parent / "r7_summary.json")
    sum_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    print(f"⇒ {args.chapter} from-md 解析 {len(records)} 条核验记录")
    print(f"   来源：{md_path}")
    for k in ("总数", "支持", "不支持", "部分支持", "主题错配"):
        print(f"   {k}: {summary[k]}")
    print(f"   通过率: {summary['通过率']}")
    print(chr(10) + "→ " + str(out_path))
    print("→ " + str(sum_path))
    return 0


# ★版本化稿名解析走 SSOT（scripts/_draft_paths.py）——与 build_manuscript /
#   assemble_sections 同口径，避免三个脚本对「真实产出是哪一稿」给出不同答案。
from _draft_paths import resolve_draft as _resolve_draft  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="R7 全文级引用核验器（包内固化版）")
    ap.add_argument("--work-root", help="WORK_ROOT")
    ap.add_argument("--chapter", default="ch_01", help="章号，如 ch_01")
    ap.add_argument("--profile", default=None,
                    help="★K v2.10.5：学科 profile 名（读其 §7b 实体词典覆盖默认判据数据；"
                         "非兽医学科必须给，否则实体/主题判据产生系统性假阳性）")
    ap.add_argument("--out", default=None,
                    help="结果 JSON 路径（默认 章节/{ch}/review/r7_result.json）")
    ap.add_argument("--self-test", action="store_true",
                    help="确定性自检（不联网）")
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    if not args.work_root:
        ap.error("--work-root 必填（或用 --self-test）")
    wr = Path(args.work_root).expanduser().resolve()
    draft = _resolve_draft(wr / "章节" / args.chapter)
    if draft is None:
        print(f"[ERROR] draft 不存在: {wr / '章节' / args.chapter}/draft.md "
              f"（亦无 draft_R*.md 版本化稿）", file=sys.stderr)
        return 2
    if draft.name != "draft.md":
        print(f"[INFO] 使用版本化稿: {draft.name}", file=sys.stderr)

    global CHAPTER
    CHAPTER = args.chapter
    # ★K：profile 词典应用（§7b 有配置则覆盖内置；非兽医学科缺配置显式 WARN）
    pw = apply_profile(args.profile)
    if pw:
        print(f"[WARN] {pw}", file=sys.stderr)
        print("[WARN] 继续运行——但实体/主题判定可能全是假阳性，结果仅供参考",
              file=sys.stderr)
    claims = extract_all(draft.read_text(encoding="utf-8"))
    uniq = sorted({c["pmid"] for c in claims})
    if not uniq:
        print("[WARN] 正文无 [实](PMID: …) 锚点——无事可核", file=sys.stderr)
        return 0

    meta, full, abs_ = {}, {}, {}
    net_fail = 0
    for p in uniq:
        try:
            m = esummary(p)
            meta[p] = m or {}
            if m and m.get("pmcid"):
                full[p] = pmc_fulltext(m["pmcid"])
            else:
                abs_[p] = abstract_text(p)
            print(f"  取回 {p}: {(meta[p] or {}).get('title','NO META')[:60]}"
                  f" [{'全文' if p in full else '摘要'}]")
            time.sleep(0.4)
        except Exception as e:      # noqa: BLE001
            print(f"  ⚠ {p} 取回失败: {e}", file=sys.stderr)
            meta[p] = {}
            net_fail += 1

    if net_fail == len(uniq):
        print("[ERROR] 全部文献取回失败（网络不可用）——本次核验无效", file=sys.stderr)
        return 3

    out = []
    for c in claims:
        p = c["pmid"]
        title = (meta.get(p) or {}).get("title", "")
        abstract = abs_.get(p, "")
        body = full.get(p, "")
        source = "全文" if p in full else ("摘要" if abstract else "无")
        ev = evaluate(c["claim"], title, abstract, body, source)
        rec = dict(c)
        rec.update(ev)
        rec["title"] = title
        rec["journal"] = (meta.get(p) or {}).get("journal", "")
        rec["pmcid"] = (meta.get(p) or {}).get("pmcid")
        out.append(rec)

    out_path = (Path(args.out) if args.out
                else wr / "章节" / args.chapter / "review" / "r7_result.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    from collections import Counter
    cnt = Counter(r["verdict"] for r in out)
    print(f"\n⇒ {args.chapter} 共 {len(out)} 处锚点")
    for k, v in cnt.most_common():
        print(f"   {k}: {v}")
    print("\n---- 非「支持」明细 ----")
    for r in out:
        if r["verdict"] != "支持":
            print(f"[{r['pmid']}] L{r['line']} {r['verdict']}")
            print(f"   主张: {r['claim'][:130]}")
            print(f"   缺实体: {r['missed_entities']} 缺数值: {r['missed_nums']}")
    print(f"\n→ {out_path}")
    print("[提醒] 「不支持（主题错配）」判定须人工复核题名后采信（THEME 白名单有假阳性史）")
    return 0


if __name__ == "__main__":
    # ★P2-3：`from-md` 子命令（argv 分派，不破坏既有 --work-root 调用形态）
    if len(sys.argv) > 1 and sys.argv[1] == "from-md":
        sys.exit(cmd_from_md(sys.argv[2:]))
    sys.exit(main())
