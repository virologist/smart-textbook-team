#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""_label_syntax.py — 数据标签语法 SSOT（单一事实源）

为什么需要这个模块（诊断报告 P0-1）
====================================
    真实稿 `e2e-p1/章节/ch08/draft_R2.md` 的 12 处实标签形态是：
    [实]                                              × 2
    [实：PMID:33066232 等]                             × 1
    [实：2026 国家指南原文核验]                        × 1
    [实：PMID:36126448 / PMID:29911151 多源一致]        × 1
    [实：PMID:33672003 / PMID:37368790]                × 1
    [实：PMID:29911151，限定词=已免疫+印度+蛋鸡]         × 1
    [实：GB/T 16550 口径，2026 国家指南实施层面转述]      × 1
    [实：2026 国家指南]                                × 2
    [实：GB/T 16550 口径]                              × 1

而修复前有**四套互不兼容的正则**在消费标签：

    check_manuscript.py:795   `\[实[·\]]`              → 命中 2/12（漏 83%）
    verify_citations_r7.py:136 `\[实\]\(PMID:\s*\d+\)`  → 命中 0/12（全漏）
    _gate_criteria.py:28     `\[(?:实|估|引|待核实)`   → 命中 12/12（宽口径）
    count_net_words.py:38    `\[(实|估|引|待核实)[^\]]*\]` → 命中 12/12

⇒ **根因：标签语法没有 SSOT**。四套正则各自定义「什么算标签」，
  且门禁 4 与 R7 两套都不覆盖真实稿的主形态（`[实：…]`）。
  ⇒ R7 因此输出「正文无锚点——无事可核」并 exit 0，
     把**无法核验**报告为**无需核验**——最危险的一种失败形态。

本模块提供
========
  · `LABEL_RE`           —— 匹配全部合法标签形态（含 `]` / `·X` / `：X` / `:X`）
  · `ANCHORED_LABEL_RE`  —— 匹配带可核验锚点的标签（`[实](PMID:123)` 形式）
  · `iter_labels(text)`  —— 产出标签匹配对象（位置 / 标签名 / 载荷 / 是否带锚）
  · `strip_labels(text)` —— 剔除标签（净字数口径用）
  · `iter_body_labels(text)` —— **只取正文区**标签（排除 frontmatter 与文末元信息段）
  · `META_SECTION_RE`    —— 元信息段判据（frontmatter 口径备注 / 文末引用统计等）

标签语法规范（SSOT）
===================
    标签 := "[" 类型 ("·" | "：" | ":")? 载荷? "]"
    类型 := 实 | 估 | 引 | 待核实

合法形态（全部覆盖）：
    [实]  [实·reason=x]  [实：PMID:123]  [实:PMID:123]
    [估·口径=推算]  [引·PMID:123]  [待核实·reason=检索未覆盖]

带锚形态（R7 核验用；`[实](PMID:123)` 兼容保留）：
    [实](PMID:12345678)
    [实](DOI:10.1234/abc)
    [实：PMID:12345678]        ← 真实稿主形态，此前 R7 完全看不见

退出码：不适用（本模块是纯库）。
"""
from __future__ import annotations

import re
from typing import Iterator, NamedTuple

__all__ = [
    'LABEL_RE', 'ANCHORED_LABEL_RE', 'META_SECTION_RE', 'META_HEADINGS',
    'LABEL_TYPES', 'LabelMatch',
    'iter_labels', 'iter_body_labels', 'iter_label_anchors', 'strip_labels',
    'count_labels', 'find_meta_sections', 'split_body_and_meta',
    # ── ★P0-1 补齐：可检索来源锚 SSOT（自 check_manuscript.py 上移）──
    'RE_SOURCE_ANCHOR', 'RE_OBSIDIAN', 'RE_LOCAL_FILE', 'RE_IMA',
    'RE_STD_SKILL', 'RE_ANCHOR_IDENT', 'ANCHOR_WINDOW',
    'has_retrievable_anchor', 'label_anchor_region', 'is_anchored_label',
    'iter_anchored_labels', 'extract_anchor_identifiers',
]

# 标签类型白名单（与 subject-writer 数据标签契约一致）
LABEL_TYPES = ('实', '估', '引', '待核实')

# 标签载荷：不允许出现 `]`；允许中英文标点、冒号、斜杠、空格、括号
_PAYLOAD = r'[^\]]*'

# ── 主标签正则 ────────────────────────────────────────────────────────
# 覆盖：`[实]` / `[实·…]` / `[实：…]` / `[实:…]`
# 说明：
#   · 分隔符用 `(?::|：|·)`——`·`（间隔号 U+00B7）与 `・`（U+30FB）
#     在真实稿与文档中混用，故一并覆盖。
#   · 载荷可空 ⇒ `[实]` 亦命中。
LABEL_RE = re.compile(
    r'\[(?P<type>' + '|'.join(LABEL_TYPES) + r')'
    r'(?P<sep>[·・:：])?'
    r'(?P<payload>' + _PAYLOAD + r')?\]'
)

# ── 带锚标签正则（R7 核验）────────────────────────────────────────────
# 三种锚形态：
#   ① `[实](PMID:123)`      —— 旧规范（Markdown 链接式）
#   ② `[实：PMID:123]`      —— 真实稿主形态
#   ③ `[实·PMID:123]`      —— 分隔号变体
# 锚值支持 PMID / DOI / ISBN / GB 等权威源标识。
ANCHORED_LABEL_RE = re.compile(
    r'\[(?P<type>' + '|'.join(LABEL_TYPES) + r')'
    r'(?:(?P<sep>[·・:：])(?P<payload>' + _PAYLOAD + r')?)?\]'
    r'\s*'
    r'(?:\(\s*(?P<anchor>PMID|DOI|ISBN|GB|T)\s*[:：]?\s*[^)\s]+'
    r'(?:\s*[/、,，]\s*(?:PMID|DOI|ISBN|GB|T)\s*[:：]?\s*[^)\s]+)*\s*\))?'
    r'(?P<anchor2>(?:PMID|DOI|ISBN|GB|T)\s*[:：]\s*[^\]、，,；;）)]+)'
)

# ── 元信息段判据 ──────────────────────────────────────────────────────
# frontmatter：文件开头的 `---` 围栏块
_FRONTMATTER_RE = re.compile(r'\A---\r?\n.*?\r?\n---\r?\n', re.S)

# 文末元信息段标题（教材稿件里固定出现的几类「自述统计」段）
_META_HEADINGS = (
    '引用统计', '数据缺口清单', '缺口清单', '裁决执行',
    '审查意见', '引用统计与核验', '统计', '核验记录',
)
_META_SECTION_RE = re.compile(
    r'(?m)^#{1,6}\s*(?:' + '|'.join(_META_HEADINGS) + r')[^\n]*$'
)

# frontmatter 内的口径备注行（如「剔除 … 数据标签（[实]/[估]/[引]/[待核实]）…」）
# ——它们在元信息里**提到**标签，不是标签本身
_META_NOTE_RE = re.compile(
    r'(?m)^(?:>|\||\s{0,3})[^\n]*'
    r'(?:剔除|排除|不计|不计入|口径|净字数)[^\n]*'
    r'(?:\[(?:实|估|引|待核实)[^\]]*\][^\n]*){1,}'
)

# 文末元信息段标题（对外暴露，供其他脚本复用同一口径）
META_HEADINGS = (
    '引用统计', '数据缺口清单', '缺口清单', '裁决执行',
    '审查意见', '引用统计与核验', '统计', '核验记录',
)

# ═══════════════════════════════════════════════════════════════════════
# ★P0-1（2026-12-11）：可检索来源锚 SSOT —— 自 check_manuscript.py 上移
# ═══════════════════════════════════════════════════════════════════════
# 为什么必须上移（诊断报告 P0-1 的「锚作用域」盲区）
# ------------------------------------------------------
# 病灶：真实稿 `[实：2026 国家指南原文核验]` / `[实：GB/T 16550 口径]` 这类
# **权威源锚写在标签载荷里**，而旧 `_has_retrievable_anchor()` 只扫描标签
# **之后**的同句窗口 ⇒ 标签自己声明的来源被忽略 ⇒ 4.12d 报「5 处无锚」。
#
# 但方案 P0-1 的验收基准明确写着：「4.12d **10 有锚 / 0 无锚**」——
# 即这 5 处**应当**算有锚（它们的权威源就写在标签里，是 writer 的显式声明）。
#
# ⇒ 修法不是「放宽判据」，而是**修正锚作用域**：
#    锚作用域 = 标签载荷 ∪ 标签后同句窗口。
#
# ⚠ 纪律：识别正则（RE_SOURCE_ANCHOR）与标识符提取正则（RE_ANCHOR_IDENT）
#   必须**同处 SSOT 且同步演进**——旧代码里两者分列两处，注释明确警告
#   「防『同一概念两处定义』漂移」，此处由 SSOT 从根上消除该风险。

# 学术锚（PMID / DOI / ISBN）——量纲与旧实现逐字一致
# ⚠ 捕获组纪律：本模式被 `re.search(...).group(1)` 消费（4.12c 取命中的锚原文），
#   故**整体必须恰好有一个捕获组**（group(1) = 命中的锚文本）。
#   下面是「(A|B|C)」单组包裹写法——拆成多个顶层组会让 group(1) 只覆盖第一支，
#   更严重的是若全部写成非捕获组，group(1) 会抛 IndexError。
_ANCHOR_ACADEMIC = (r"PMID[:：]?\s*\d{5,9}|10\.\d{4,5}/\S+|ISBN[^\s|，,]*")

# 中文权威源锚：书名号法 / 「…版|典|标准|公告|指南|手册|条例|规程」
# B2 收窄（2026-11-01）：「法」单字后缀会误判「法氏囊病」「免疫法」⇒ 改书名号锚定；
# 补「条例/规程」（法规/技术文件专属词，误判风险极低）。
_ANCHOR_AUTHORITY = (r"《[^》]{2,12}法》"
                     r"|[\u4e00-\u9fff]{2,12}(?:版|典|标准|公告|指南|手册|条例|规程)")

# ★新增：标准号锚（GB/T、NY/T、DB 等国标/行标形态）
# 通用形态而非具体标准号——具体号（GB/T 16550）是学科数据，
# 通用层只认**号段结构**，换学科时零改动。
_ANCHOR_STANDARD = (r"(?:GB|DB|JC|SN|NY|QB|MZ|TS)\s*/\s*[A-Z]?\s*\d+(?:[.\-]\d+)*")

# 本地知识源四形态（与 literature-scout「五层降级」Tier 0 / citation-verify §4d 同源）：
#   ① Obsidian 双链  [[笔记名]] 或 [[路径#小节]]
#   ② 本地文件     本地:相对路径#小节（或 #L行号）——**必须带 #锚**，只给路径不可检索
#   ③ ima 知识库   ima:{kb_id}:{doc_title}
#   ④ std-skill    std-skill:{skill名}:{条目}——三段齐全才算锚
RE_OBSIDIAN = re.compile(r"\[\[([^\]\n]+)\]\]")
RE_LOCAL_FILE = re.compile(r"本地[:：]\s*([^\s\]\)，,#]+)(?:#([^\s\]\)，,）]+))?")
RE_IMA = re.compile(r"ima[:：]\s*([^:\s，,]+):([^\s\]\)，,]+)")
RE_STD_SKILL = re.compile(r"std-skill[:：]\s*([^:\s\]\)，,]+):([^\s\]\)，,）]+)")

# 「是否含可检索锚」识别正则（判定用）
# ⚠ 必须保持**恰好一个捕获组**——外部调用点用 `hit.group(1)` 取命中的锚原文
#   （check_manuscript 4.12c）。整体用 `(...)` 包裹，内部各支一律非捕获组。
RE_SOURCE_ANCHOR = ("(" + _ANCHOR_ACADEMIC + "|" + _ANCHOR_AUTHORITY + "|"
                    + _ANCHOR_STANDARD + ")")

# 「标识符提取」正则（取证用）——与识别正则同源同构，仅分组方式不同
RE_ANCHOR_IDENT = (
    r"PMID[:：]?\s*(\d{5,9})|(10\.\d{4,5}/\S+)|(ISBN[^\s|,，]*)"
    r"|(《[^》]{2,12}法》|[\u4e00-\u9fff]{2,12}(?:版|典|标准|公告|指南|手册|条例|规程))"
    r"|((?:GB|DB|JC|SN|NY|QB|MZ|TS)\s*/\s*[A-Z]?\s*\d+(?:[.\-]\d+)*)"
)


def extract_anchor_identifiers(anchor_text: str) -> list[str]:
    """从锚原文中抽出**可与参考文献节比对**的标识符。

    与 `RE_ANCHOR_IDENT` 同源（SSOT 单一事实源）——旧实现里
    「识别正则」与「提取正则」分列两处、各写一遍，是口径漂移的温床。
    """
    if not anchor_text:
        return []
    flat = [a for tup in re.findall(RE_ANCHOR_IDENT, anchor_text)
            for a in tup if a]
    return flat or [anchor_text]

# 锚扫描窗口（字符）——标签后**同句**内的可见文本上限。
# 跨句不算「随标来源」（旧口径纪律保留：防止蹭下一句的 PMID）。
ANCHOR_WINDOW = 120


class LabelMatch(NamedTuple):
    """一次标签匹配。"""
    start: int          # 起始位置（含 `[`）
    end: int            # 结束位置（含 `]`）
    type: str           # 标签类型：实 / 估 / 引 / 待核实
    sep: str | None     # 分隔符：· / ・ / : / ：（无则 None）
    payload: str | None # 载荷（分隔符后的内容）
    text: str           # 标签原文
    anchored: bool      # 是否带可核验锚（PMID/DOI/…）
    anchor: str | None  # 首个锚标识（如 `PMID:33066232`）
    anchors: tuple[str, ...]  # 全部锚标识


# 锚标识：PMID / DOI / ISBN / GB（国标）/ T（标准号）
# 取值边界：数字、字母、点、横线、斜杠 —— 到空白或中文描述词为止
_ANCHOR_ID_RE = re.compile(
    r'(PMID|DOI|ISBN|GB|T)\s*[:：]\s*'
    r'([0-9A-Za-z][0-9A-Za-z._/\-]*)'
)


def _extract_anchors(payload: str | None) -> tuple[str, ...]:
    """从载荷里抽全部可核验锚标识。

    载荷常有尾部中文描述（如 `PMID:33066232 等`、`PMID:29911151，限定词=…`），
    故**只取标识符本身**，不吞描述词——否则锚无法与参考文献节精确比对。
    """
    if not payload:
        return ()
    out: list[str] = []
    for m in _ANCHOR_ID_RE.finditer(payload):
        ident = f'{m.group(1)}:{m.group(2).rstrip("._/-")}'
        if ident not in out:
            out.append(ident)
    return tuple(out)


def iter_labels(text: str) -> Iterator[LabelMatch]:
    """遍历全文中的所有标签。"""
    if not text:
        return
    for m in LABEL_RE.finditer(text):
        payload = m.group('payload')
        sep = m.group('sep')
        anchors = _extract_anchors(payload)
        # `[实](PMID:123)` 旧式锚（标签体不含锚，锚在括号里）
        if not anchors:
            tail = text[m.end(): m.end() + 80]
            link = re.match(r'\s*\(\s*((?:PMID|DOI|ISBN|GB|T)\s*[:：]\s*'
                            r'[0-9A-Za-z][0-9A-Za-z._/\-]*)', tail)
            if link:
                anchors = (link.group(1).strip(),)
        yield LabelMatch(
            start=m.start(), end=m.end(),
            type=m.group('type'), sep=sep, payload=payload,
            text=m.group(0), anchored=bool(anchors),
            anchor=anchors[0] if anchors else None,
            anchors=anchors,
        )


def find_meta_sections(text: str) -> list[tuple[int, int]]:
    """找出元信息段的字符区间 [(start, end), ...]。

    覆盖：frontmatter 块 + 文末「引用统计/缺口清单/裁决执行」等自述段。
    """
    spans: list[tuple[int, int]] = []
    fm = _FRONTMATTER_RE.match(text)
    if fm:
        spans.append((fm.start(), fm.end()))
    for m in _META_SECTION_RE.finditer(text):
        start = m.start()
        # 该标题到下一个同级或更高级标题之间，都算元信息段
        level = len(re.match(r'#+', m.group(0)).group(0))
        nxt = re.search(r'(?m)^#{1,' + str(level) + r'}\s', text[m.end():])
        end = m.end() + (nxt.start() if nxt else len(text) - m.end())
        spans.append((start, end))
    return spans


def split_body_and_meta(text: str) -> tuple[str, str]:
    """把文本拆成 (正文区, 元信息区)。

    元信息区的字符从正文区**挖掉**（用空格占位，保持索引对齐）。
    这样调用方可以既拿到纯正文做标签统计，又保留原始索引。
    """
    if not text:
        return '', ''
    buf = list(text)
    for start, end in find_meta_sections(text):
        for i in range(start, min(end, len(buf))):
            if buf[i] != '\n':
                buf[i] = ' '
    body = ''.join(buf)
    meta = text
    return body, meta


def iter_body_labels(text: str) -> Iterator[LabelMatch]:
    """遍历**正文区**标签（自动排除 frontmatter 与文末元信息段）。

    这是门禁 4 的 4.12/4.12c/4.12d 与门禁 3 的 G3.1a 应统一使用的入口——
    元信息段里的「剔除 …[实]/[估]/[引]/[待核实]…」「[引] 0 处」这类
    **口径自述**不是正文标签，计入即产生假阳性。
    """
    body, _ = split_body_and_meta(text)
    # 用挖空后的 body 扫描：位置与原文一致，标签内容也一致
    for lm in iter_labels(body):
        # 被挖空区域内的匹配（payload 已被替换成空格）→ 跳过
        if lm.payload and not lm.payload.strip():
            continue
        if lm.text.strip() in ('', '[]'):
            continue
        yield lm


def strip_labels(text: str) -> str:
    """剔除全部标签（净字数口径用）。"""
    if not text:
        return ''
    return LABEL_RE.sub('', text)


def iter_label_anchors(text: str) -> Iterator[tuple[str, str, int, int]]:
    """产出 (标签类型, 锚标识, 锚起始位置, 锚结束位置)。

    与 `iter_labels` 的区别：**锚的位置指向标签内部锚标识本身**，
    而不是标签起点。

    为什么必须这样（诊断报告 P0-1b 的实现细节）：
    一个标签可内联多个锚，如

        [实：PMID:33066232 / PMID:37124632 / PMID:34130466 三源定性一致]

    若三个锚都指向标签起点，则「按锚切分引用作用域」时，
    第 2、3 个锚与第 1 个锚同位置 ⇒ 作用域切片为空 ⇒ claim 丢失。
    故此处逐个定位锚标识在标签内的偏移。
    """
    for lm in iter_labels(text):
        if not lm.anchors:
            continue
        payload = lm.payload or ''
        if not payload:
            continue
        # 载荷在标签内的起始偏移：`[类型` + 分隔符
        payload_off = len(f'[{lm.type}') + (len(lm.sep) if lm.sep else 0)
        for a in lm.anchors:
            ident = a.split(':', 1)[1] if ':' in a else a
            # 在载荷里找该标识（取第一次出现，避免与前一个锚重复）
            pos = payload.find(ident)
            if pos < 0:
                continue
            yield (lm.type, a, lm.start + payload_off + pos,
                   lm.start + payload_off + pos + len(ident))


def count_labels(text: str, body_only: bool = True) -> dict[str, int]:
    """统计各类型标签数量。"""
    src = iter_body_labels(text) if body_only else iter_labels(text)
    out = {t: 0 for t in LABEL_TYPES}
    total = 0
    for lm in src:
        out[lm.type] = out.get(lm.type, 0) + 1
        total += 1
    out['_total'] = total
    return out


# ═══════════════════════════════════════════════════════════════════════
# ★P0-1（2026-12-11）：可检索锚判定 —— 自 check_manuscript.py 上移到 SSOT
# ═══════════════════════════════════════════════════════════════════════
def has_retrievable_anchor(s: str) -> bool:
    """窗口文本内是否含可检索来源锚（学术 + 中文权威 + 标准号 + 本地源）。

    这是 ADR-03「可检索是硬门槛」的判定本体。原实现位于
    `check_manuscript.py::_has_retrievable_anchor`（私有、仅一处调用），
    现上移到 SSOT 供门禁 4 / 门禁 3 / R7 共用，消除「同一概念两份定义」。

    形态边界（逐条保留旧语义，不得擅自放宽）：
      · 本地源必须带可定位串（#小节 或 #L行号）——只给路径不带锚仍算不可检索；
      · std-skill 必须三段齐全（skill 名 + 条目）；
      · 中文权威源用「书名号法」与「…版|典|标准|公告|指南|手册|条例|规程」后缀，
        「法」单字后缀已被 B2 收窄（否则「法氏囊病」被误判为法规来源）。
    """
    if not s:
        return False
    if re.search(RE_SOURCE_ANCHOR, s):
        return True
    if RE_IMA.search(s):
        return True
    if RE_OBSIDIAN.search(s):
        return True
    m = RE_STD_SKILL.search(s)    # ④ std-skill:skill名:条目 三段齐全即认锚（★M2）
    if m and m.group(1) and m.group(2):
        return True
    m = RE_LOCAL_FILE.search(s)
    if m and m.group(2):          # 本地:路径 必须带 #锚，否则不可检索
        return True
    return False


def label_anchor_region(text: str, lm: LabelMatch) -> str:
    """取该标签的**完整锚作用域**文本：标签载荷 ∪ 标签后同句窗口。

    ★P0-1 修正的正是此处：旧实现只取「标签后同句窗口」，导致
    `[实：2026 国家指南原文核验]` 这类**把权威源写在标签里**的写法
    被判为「无锚」。真实稿 10 处 `[实]` 里有 5 处属此类，
    而方案 P0-1 的验收基准是「10 有锚 / 0 无锚」⇒ 作用域必须含标签载荷。

    跨句仍不算（只取到句末标点/换行为止）——防止蹭下一句的 PMID。
    """
    payload = lm.payload or ''
    tail = re.split(r"[。！？\n]", text[lm.end: lm.end + ANCHOR_WINDOW],
                    maxsplit=1)[0]
    return payload + ' ' + tail


def is_anchored_label(text: str, lm: LabelMatch) -> bool:
    """判定该标签是否**带可检索锚**（标签自带锚 或 后随窗口内有锚）。"""
    # ① 标签自带标识符锚（[实：PMID:123] / [实](PMID:123) / [实·GB/T 16550]）
    if lm.anchored:
        return True
    # ② 标签载荷或后随窗口内有可检索锚（中文权威源 / 标准号 / 本地源 …）
    return has_retrievable_anchor(label_anchor_region(text, lm))


def iter_anchored_labels(text: str, label_type: str | None = None):
    """产出**已确认带锚**的标签（正文区口径）。

    这是 4.12d「逐处锚定」的统一入口：
      · 有锚 ⇒ 该处 `[实]` 声明了可追溯来源 ⇒ PASS；
      · 无锚 ⇒ 进无锚清单 ⇒ FAIL。
    """
    for lm in iter_body_labels(text):
        if label_type and lm.type != label_type:
            continue
        if is_anchored_label(text, lm):
            yield lm
