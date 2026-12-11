#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_doc_consistency.py — 文档计数/量纲/编号/归属一致性门禁（P2 批次，2026-11-04）

==============================================================================
背景（2026-11-04 系统性诊断的 P2 批次）
------------------------------------------------------------------------------
包内存在一类**低烈度但会持续累积**的漂移：文档里复述了 SSOT 的**数字**
（枚举几类、评分阈值多少、用例多少条），SSOT 改了而复述处没改 → 两边对不上。
这类漂移不会让流水线报错，但会让审计者按旧数字做决策（如「12 类 task_type」
让人以为 router 只覆盖 12 类），且**永远无人报警**——CI 里没有任何一条断言
守着它们。

与既有 `check_phase_consistency.py` 的分工：
  · check_phase_consistency 守「相位字面量」这一类（枚举值本身）
  · 本脚本守「**引用计数与量纲**」这一类（枚举的个数、阈值的数值、编号序列）

八条判据
------------------------------------------------------------------------------
  D1  task_type 计数一致：文档声明的「N 类 task_type」必须等于
      `skills/task-router/SKILL.md` §1 表实际行数（SSOT 解析，非硬编码）。
      ★DEF-5（v2.20.0）加固：覆盖「N 个标准 task_type」等**量词句式**
      （旧正则只认「类/种/-type」，量词为「个」时完全漏网），并对计数做
      **语义绑定**——只有确实指代 task_type 的计数才参与判定，
      「22 个成员」「13 类 skill」不误伤。
  D2  置信度量纲一致：全包不得出现 0-1 量纲的置信度阈值写法
      （`confidence < 0.7` / `routing_confidence ≥ 0.7`）——当前量纲是 0-100
      （与 harness §1 信封 `confidence: 0-100` 同源），旧写法是量纲撕裂。
  D3  编号序列连续：markdown 有序列表 `1. 2. 3.` 不得出现**同级重复编号**
      （两个「6.」）——重复编号会让渲染器静默重排，读者以为漏了一条。
  D4  列表标记格式：不得出现 `.- ` 这类残缺标记（应为 `- `）。
  D5  路径归属唯一：同一文件扩展名不得在 path-ownership 表中出现**两次**
      （两个归属者 = 并行安全条款「路径表唯一归属」直接失效）。
      唯一例外是显式标注「双写者」并给出仲裁规则的路径（当前：`{图号}.png`）。
  D6  路径无主：path-ownership 表中出现的**扩展名**必须在表内有归属行，
      不允许「表里提到但无归属」（如 `.pdf` 被删归属后成为无主路径）。
  D7  契约键闭合：成员契约 `task_type_required` 的键必须 ⊆ router §1 枚举，
      且 scout/examiner 成员 MD 必须含工具编排总表锚引用行。
  D8  计数类事实声明与 SSOT 一致：文档里的「CI 门禁 N 步」「本地机械门禁 N 条」
      必须等于实测值（`.github/workflows/harness-gate.yml` 的 step 数、
      `tests/run_all.py` 的 STEPS 长度 − 1）。
      ⚠️ SSOT 口径：本地机械门禁条数 = `len(STEPS) - 1`——**与 run_all.py:60
      的运行时 print 完全同源**（末位「静态契约」步按 run_all.py docstring
      计入 ②「静态契约评测」而非 ③「机械门禁」）。若 D8 取 `len(STEPS)`
      而 run_all.py 打印 `len(STEPS)-1`，则「本地机械门禁 10 条」这种
      **正确表述**会被误判红 ⇒ 判据自身制造假红。
      ★设计取舍（可靠性优先于覆盖面）：只认**固定搭配**且**强语义绑定**——
      实测扫描面内 12 行命中，仅 1 行是真目标（README.md:5），其余 11 行是
      误伤候选（「§2 Step 4」「门禁 4.11」「checklist（7 项）」「13 态强制门禁链」
      「check_cross_chapter.py（共 6 项）」…）⇒ 粗匹配必然误伤。
      ★与既有守护的分工：静态契约**计分项**声明已由
      `tests/test_smart_textbook_team.py` 的 F32a 守护（它自己知道真实计分），
      版本号/技能数/体积由 `tests/test_manifest_sync.py` 的 M10a/b/c 守护
      ⇒ **D8 不重复造这两道门禁**，只补 CI 步数与本地门禁条数这两个缺口。
      ★覆盖面边界（诚实声明）：当前扫描面为 `_iter_md` 覆盖的**活资产
      `.md`**（agents/skills/references/scripts 下 + README/CONTRIBUTING/
      AGENTS.md），**不含** `tests/*.py`、`docs/`、`04-test/` 等；
      CHANGELOG.md / SKILL_CHANGELOG.md 走免检通道（照抄旧数字是证据要求）。
      ⇒ 若历史上「十道机械门禁」这类**中文数词**表述出现在 `.py` 注释里
      （如 tests/run_all.py docstring），D8 **抓不到**——中文数词「十道」
      不在量词表（计分项/步/条）内。此为已知覆盖缺口，非缺陷伪装。

免检通道
------------------------------------------------------------------------------
  · 文件级：`CHANGELOG.md` / `skills/SKILL_CHANGELOG.md`（追加式历史流水，
    照抄旧数字是证据要求，改它等于篡改历史）
  · 行级：含 `doc-consistency:ignore` 的行

用法
------------------------------------------------------------------------------
  python3 scripts/check_doc_consistency.py --root . [--verbose] [--json]
  python3 scripts/check_doc_consistency.py --root . --work-root "$WORK_ROOT"

★P0-2（2026-12-11）：D2 增「运行数据量纲」子判。
  病灶：D2 只查**文档里**的量纲写法，查不出**运行数据里**的量纲
  ⇒ 8/8 真实 trace 写 0-1 量纲而 D2 全绿，两条评测线互不连通。
  加 `--work-root` 后，D2 追加读 `{WORK_ROOT}/运行态/trace.jsonl`，
  逐条判 routing_confidence 是否 0-100 量纲（阈值口径 SSOT =
  trace_schema.ROUTING_CONF_THRESHOLD = 70）。
  不传 `--work-root` ⇒ 该子判不执行（裸包校验场景本就没有运行数据）。

退出码
------------------------------------------------------------------------------
  0 一致 | 1 发现不一致 | 2 权威源不可用、扫描源读取失败或判据自身失效
==============================================================================
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ReadError, read_text  # noqa: E402  F3：读端 SSOT
# ★P0-2（2026-12-11）：D2 运行数据量纲子判的阈值口径必须与写端 SSOT 同源——
#   `trace_schema.ROUTING_CONF_THRESHOLD` 是唯一事实源（router §2 声明 70）。
from trace_schema import (  # noqa: E402 — scripts 同目录
    ROUTING_CONF_THRESHOLD as CONF_THRESHOLD,
    normalize_routing_confidence,
    read_trace_lines,
)

# 扫描范围：包内全部 markdown（不含 vendor/ 与 .git/）
SCAN_DIRS = ("agents", "skills", "references", "scripts")
SCAN_FILES = ("README.md", "CONTRIBUTING.md", "AGENTS.md")
# 历史流水文件：照抄旧数字是证据要求，不参与判据
IMMUNE_FILES = ("CHANGELOG.md", "SKILL_CHANGELOG.md")
IGNORE_MARK = "doc-consistency:ignore"

# ── D1：task_type 计数 ────────────────────────────────────────────────────
# 形态有多种：「13 类 task_type」「task_type（15 类）」「…等 15 类」「15-type routing」。
# 共同点：**所在行提到 task_type（或 task-router N-type）** + 该行出现一个「N 类 / N-type」数字。
# 故判据改为「行内触发词 + 行内计数」的组合，而非固定词序。
#
# ★DEF-5（v2.20.0）加固——**量词面 + 语义绑定**两处同时补：
#   ① 量词面：原 RE_TT_COUNT 只认「类/种/-type」三种量词，「17 个标准 task_type」
#      这类**量词句式**完全漏网（实证：真实仓库带着该漂移跑门禁仍 7/7 PASS）。
#      现扩到「类/种/个/款/项」。
#   ② 语义绑定：原实现是「行内触发词 + 行内计数」的**粗匹配**——行内任意
#      「N 类 / N 种」都被当成 task_type 计数。量词面一扩，误伤面同步扩大
#      （「22 个成员」「13 类 skill」这类**非 task_type** 计数会被判失败）。
#      故计数须**确实指代 task_type** 才算数，按三态判定（见 _tt_count_claims）：
#        · 直邻：中心词是 task_type 语义（task_type / 枚举 / 路由 / 类型 / 种类）
#        · 省略：中心词缺省（计数是所在括号/分句的末项，如「等 22 类」
#                「（22 类，SSOT）」）→ 由枚举语境锚兜底
#        · 异指：中心词存在但非 task_type 语义 ⇒ 不算 task_type 计数
#      另：阈值语境（「命中 ≥2 个 task_type」）是**候选命中阈值**而非枚举总数，豁免。
#      覆盖形态：中文量词（类/种/个/款/项）+「N-type」+ 英文「N type(s)」。
RE_TT_TRIGGER = re.compile(r"\btask_type\b|task-router\b|task router\b", re.I)
RE_TT_COUNT = re.compile(r"(\d+)\s*(?:类|种|个|款|项)")
RE_TT_COUNT_ALT = re.compile(r"(\d+)\s*类\s*task_type")
# 「N-type」形态（15-type routing）——数字自带 task_type 语义，直接绑定
RE_TT_COUNT_TYPE = re.compile(r"(\d+)\s*-type\b", re.I)
# 「N type(s)」形态（frontmatter 的 `task_type enum (22 types)`）——
# 英文复数形态，量词与中心词合一。语义绑定靠**同段锚点**（task_type / 枚举 /
# enum），避免把「22 types of content」这类无关计数收进来。
RE_TT_COUNT_EN = re.compile(r"(\d+)\s+types?\b", re.I)
RE_TT_EN_ANCHOR = re.compile(r"task[\s_-]?types?|枚举|\benum\b", re.I)
# 计数前的阈值前缀 → 该数字是阈值（命中数下限）而非枚举总数
RE_TT_THRESHOLD = re.compile(
    r"(?:[<>≥≤]=?|至少|不少于|不超过|不多于|少于|多于|超过|超出|大于|小于)\s*$")
# 中心词：task_type 语义（决定「这个计数数的是什么」）
RE_TT_HEAD = re.compile(r"^(?:task[\s_-]?types?|tasktype|枚举|路由|种类|类型)", re.I)
# 中心词前的标点与修饰词（剥离用；修饰词后允许无空格）
RE_TT_HEAD_LEAD = re.compile(
    r"^[\s，、。；：:（）()\[\]【】「」『』·*/\\\-_>`*~]+")
RE_TT_HEAD_MOD = re.compile(
    r"^(?:标准|常用|核心|基本|内置|可选|主要|通用|全部)\s*")
# 枚举语境锚（中心词缺省时用）：回看窗口内出现即视为枚举计数。
# ★收窄（自审实测）：原锚含**裸「等」**——但「等」在中文里绝大多数是并列连词
# （「加载 task-router 等 22 个」= 22 个 skill），不是枚举语境标记，
# 会把行尾省略中心的计数误认成 task_type 计数 ⇒ 误伤。
# 现改为：裸「等」**不单独成立**，须与强枚举信号**同现**
# （如「按 §1 枚举（… 等 22 类）」）；强信号单独出现即可成立。
RE_TT_ENUM_CTX = re.compile(
    r"task[\s_-]?types?|枚举|路由|扩至|扩为|增至|增加到|覆盖", re.I)
# 裸列举连词（仅作**辅助**信号，须与 RE_TT_ENUM_CTX 同现才成立）
RE_TT_ETC = re.compile(r"等")
# 强分隔符：其后的文本不再属于当前计数的作用域
RE_TT_STRONG_SEP = re.compile(r"[，、；：。,;!！?？]")

# ── D2：置信度 0-1 量纲残留 ───────────────────────────────────────────────
# 只匹配「阈值比较 + 0-1 小数」这一形态，避免误伤正文里普通的 0.7
RE_CONF_01 = re.compile(
    r"(?:confidence|置信度|routing_confidence|路由置信度)\s*"
    r"(?:≥|>=|<|<=|>|<|=|为|：|:)\s*0\.[0-9]+"
)

# 语义组合式：路由/评分上下文词 + 0-1 小数阈值（不含显式 confidence 字样）
RE_CONF_CTX = re.compile(
    r"(?:走升级|升级规则|总分|评分)"
    r"[^\n]{0,12}?(?:≥|>=|<|<=|>|=|为)\s*0\.[0-9]+"
)

# ── D3：有序列表同级重复编号 ──────────────────────────────────────────────
RE_OL_ITEM = re.compile(r"^(\s*)(\d+)\.\s+\S")

# ── D5/D6：path-ownership 归属表解析 ─────────────────────────────────────
RE_OWN_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|")


def _read(p: Path) -> str | None:
    """读文本：不存在 → None，读不出来 → 抛 ReadError（F3，2026-11-30）。

    ★修复前的病灶：`except OSError: return ""` 把「读失败」压成空串，
      而空串在下游等价于「该文件没有可判定内容」⇒ D1–D6/D8 对它零命中
      ⇒ 门禁绿灯。编码错、权限缺、扫描后文件被删，全都能静默 PASS。
      现在读失败一律抛 ReadError（上抛到 main → exit 2「判据没跑」），
      绝不允许降级为空串。
    """
    return read_text(p)


def _iter_md(root: Path):
    """产出 (相对路径, 全文) —— 跳过免疫文件与 vendor/.git。

    读取失败抛 ReadError（不吞）；文件在 rglob 之后消失（竞态）则跳过——
    这一支不会造成假绿：文件已不在扫描面内，不存在「有内容却漏检」。
    """
    for d in SCAN_DIRS:
        base = root / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.md")):
            if p.name in IMMUNE_FILES or "vendor" in p.parts:
                continue
            text = _read(p)
            if text is None:
                continue
            yield str(p.relative_to(root)), text
    for f in SCAN_FILES:
        p = root / f
        # ★v2.20.0（2026-11-27，主理人独立复核发现并修复；coder-A 复核指出影响面应为 D1–D4）：
        #   分支 B 此前**漏掉 IMMUNE_FILES 检查** —— 免疫承诺（CHANGELOG /
        #   SKILL_CHANGELOG 照抄旧数字是证据要求，不参与判据）在分支 A 生效、
        #   在分支 B **完全失效** ⇒ D1–D4 对这两个文件的漂移**静默漏检**。
        #   分支 A 的检查不可外推到分支 B：两者是独立 if，必须各自判定。
        #   ★影响面更正（2026-11-27）：`_iter_md` 是 D1/D2/D3/D4 四条判据的
        #   **唯一扫描入口**（D5/D6 直读 path-ownership.md、D7 直读契约 JSON，
        #   均不经此函数）⇒ 原写「D1+D2」少报两条（D3/D4），应为 D1–D4。
        if p.is_file() and p.name not in IMMUNE_FILES:
            text = _read(p)
            if text is None:
                continue
            yield f, text


# ── D2b：运行数据量纲子判（★P0-2 ④，2026-12-11）────────────────────────
# 病灶（诊断报告 P0-2）：D2 只查「**文档里**有没有 0-1 量纲写法」，
# 查不出「**运行数据里**的量纲」⇒ router eval 66/66 全绿，
# 真实 trace 却 8/8 量纲非法 ⇒ 两条评测线互不连通。
#
# 本子判读 `{WORK_ROOT}/运行态/trace.jsonl`，逐条判 routing_confidence 量纲：
#   · 存储量纲须为 0-100（契约见 trace_schema.normalize_routing_confidence）；
#   · `confidence_scaled=True` 的行是**换算来的**（写端已归一）⇒ 合规；
#   · `0 < v ≤ 1` 且未标 scaled ⇒ 仍是非法量纲（写端漏归一或手写）。
#
# ⚠ 判据自身失效的处置：trace 文件不存在 ⇒ 「无可判数据」⇒
#   报 PASS 但在 detail 注明「未发现运行数据」——不得把「没数据」当「有问题」
#   （否则 CI 裸跑必红），也不得把「没数据」静默当「已验证」（detail 必须留痕）。
def _check_runtime_confidence_scale(work_root: Path) -> tuple[bool, str]:
    """返回 (是否合规, 详情)。"""
    trace_path = work_root / "运行态" / "trace.jsonl"
    if not trace_path.is_file():
        return True, f"未发现运行数据（{trace_path} 不存在）——无可判样本"
    records, bad_lines = read_trace_lines(trace_path)
    if not records:
        return True, (f"运行数据为空（{trace_path} 无有效记录）"
                      + (f"；坏行 {bad_lines}" if bad_lines else ""))
    illegal, scaled, legal = [], 0, 0
    for i, rec in enumerate(records, 1):
        v = rec.get("routing_confidence")
        if v is None or v == "":
            continue
        if rec.get("confidence_scaled") is True:
            scaled += 1
            legal += 1
            continue
        try:
            fv = float(v)
        except (TypeError, ValueError):
            illegal.append(f"第{i}行 非数值 routing_confidence={v!r}")
            continue
        if 0 < fv <= 1:
            # 仍是 0-1 量纲 ⇒ 非法（写端未归一 / 历史遗留）
            illegal.append(f"第{i}行 0-1 量纲 routing_confidence={fv}")
        else:
            legal += 1
    detail = (f"运行数据量纲：合规 {legal} 条（含换算 {scaled} 条）"
              f"；非法 {len(illegal)} 条")
    if bad_lines:
        detail += f"；坏行 {bad_lines}"
    if illegal:
        detail += "；" + "; ".join(illegal[:5])
    else:
        detail += f"；阈值 {CONF_THRESHOLD}（0-100 量纲）"
    return (not illegal), detail


def _lines_with_no_ignore(text: str):
    """产出 (行号(1-based), 行文本)，跳过免疫标记行与代码块内的行。"""
    in_fence = False
    for i, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if IGNORE_MARK in line:
            continue
        yield i, line


# ── D1 语义绑定：判定「这个计数数的是什么」 ──────────────────────────────
def _tt_head_region(line: str, pos: int):
    """计数之后**中心词的作用域**文本。

    作用域的右边界：
      · 若计数位于括号内 → 止于**配对的闭括号**（括号里的枚举清单收尾于
        计数本身，如「（… 等 22 类）」→ 作用域为空 ⇒ 中心词缺省）
      · 否则 → 止于**强分隔符**（，、；：。 等）
    """
    tail = line[pos:]
    depth = 0
    for i, ch in enumerate(tail):
        if ch in "（(":
            depth += 1
        elif ch in "）)":
            depth -= 1
            if depth < 0:          # 计数右侧的闭括号 → 作用域到此为止
                return tail[:i]
    sep = RE_TT_STRONG_SEP.search(tail)
    return tail[:sep.start()] if sep else tail


def _tt_count_claims(line: str):
    """产出 (起始位置, 计数数字, 量词) —— 该行中**指代 task_type 枚举总数**的计数。

    ★DEF-5 加固核心：不再是「行内有数字量词就算」，而是逐个计数做**语义绑定**
    ——只收「这个 N 数的是 task_type」的计数，行内无关数字（「22 个成员」
    「13 类 skill」）一律不算。

    判定分四步（顺序即优先级）：
      ① 阈值豁免：数字前有比较符/至少等 → 是阈值（命中数下限），不是枚举总数 → 跳过
      ② 中心词直邻：数字量词后紧跟的词是 task_type 语义（task_type / 枚举 /
         路由 / 种类 / 类型）→ 收
      ③ 中心词异指：数字量词后紧跟的词存在但**不是** task_type 语义
         （成员 / skill / 项 / 步 / 个 / 条…）→ 不收
      ④ 中心词省略：数字量词后**没有**中心词（该计数是所在括号/分句的末项，
         如「等 22 类」「（22 类，SSOT）」）→ 由**枚举语境锚**兜底：
         回看窗口内出现 task_type/枚举/路由/扩至 等锚 → 收，否则不收

    「N-type」形态（15-type routing）数字自带 task_type 语义，直接收。
    """
    claims = []
    seen = set()

    def _add(pos, num, quant, end):
        # 同一处计数可能被 RE_TT_COUNT 与 RE_TT_COUNT_ALT 各命中一次
        # （「22 类 task_type」两正则都吃）→ 按**跨度重叠**去重，避免
        # 详情里同一声明重复报两行（旧实现有此噪声，一并收敛）。
        for s, n, _q, e in seen:
            if pos < e and s < end:
                return
        seen.add((pos, num, quant, end))
        claims.append((pos, num, quant))

    for m in list(RE_TT_COUNT.finditer(line)) + list(RE_TT_COUNT_ALT.finditer(line)):
        prefix = line[:m.start()]
        # ① 阈值豁免（「命中 ≥2 个 task_type」= 命中数下限，不是枚举总数）
        if RE_TT_THRESHOLD.search(prefix):
            continue
        num = int(m.group(1))
        quant = m.group(2) if m.lastindex and m.lastindex >= 2 else "类"
        # 中心词作用域 → 截到强分隔符 → 剥前导标点 → 剥修饰词
        scope = _tt_head_region(line, m.end())
        sep = RE_TT_STRONG_SEP.search(scope)
        if sep:
            scope = scope[:sep.start()]
        scope = RE_TT_HEAD_LEAD.sub("", scope, count=1)
        for _ in range(3):                       # 修饰词可叠加（「标准的」）
            scope = RE_TT_HEAD_MOD.sub("", scope, count=1)
        # ② 直邻：作用域首词即 task_type 语义
        if RE_TT_HEAD.match(scope):
            _add(m.start(), num, quant, m.end())
            continue
        # ③ 异指：作用域首词存在但非 task_type 语义 → 不是 task_type 计数
        first = re.match(r"[^\s]*", scope).group(0)
        if first:
            continue
        # ④ 省略：中心词缺省 → 回看枚举语境锚（同一分句内、该计数之前）
        back = prefix
        cut = None
        for sep_m in RE_TT_STRONG_SEP.finditer(prefix):
            cut = sep_m.end()
        if cut is not None:
            back = prefix[cut:]
        # 枚举语境锚成立条件：
        #   · 出现**强枚举信号**（task_type/枚举/路由/扩至…）→ 收
        #   · 仅出现裸「等」→ **不收**（「加载 task-router 等 22 个」= 22 个 skill）
        #     但「按 §1 枚举（… 等 22 类）」这类已在强信号分支覆盖
        if RE_TT_ENUM_CTX.search(back):
            _add(m.start(), num, quant, m.end())
        elif RE_TT_ETC.search(back) and RE_TT_ENUM_CTX.search(prefix):
            # 「等」+ 强枚举信号同现（强信号可落在「等」之前的整段前缀里）→ 收
            _add(m.start(), num, quant, m.end())

    # 「N-type」形态单独收（数字自带 task_type 语义）
    for m in RE_TT_COUNT_TYPE.finditer(line):
        if RE_TT_THRESHOLD.search(line[:m.start()]):
            continue
        _add(m.start(), int(m.group(1)), "-type", m.end())
    # 「N type(s)」形态（frontmatter `task_type enum (22 types)`）→
    # 须**同段有 task_type/枚举/enum 锚**才认领（避免「22 types of content」误伤）
    for m in RE_TT_COUNT_EN.finditer(line):
        if RE_TT_THRESHOLD.search(line[:m.start()]):
            continue
        back = line[:m.start()]
        cut = None
        for sep_m in RE_TT_STRONG_SEP.finditer(back):
            cut = sep_m.end()
        if cut is not None:
            back = back[cut:]
        if RE_TT_EN_ANCHOR.search(back):
            _add(m.start(), int(m.group(1)), "type(s)", m.end())
    return claims


# ── D8：计数类事实声明的强语义绑定 ─────────────────────────────────────────
# 设计原则：**主题词 + 计数必须成对出现且相邻**，而不是「行内有数字 + 行内有
# CI 词」的粗匹配。后者在本仓实测 12 行命中里误伤 11 行。
_RE_D8_CLAIM = re.compile(r"(\d+)\s*(计分项|步|条)")
# 「CI 语境」锚：须在同一搭配窗口内出现 CI / 门禁 / 全绿 之一
_RE_D8_CI_CTX = re.compile(r"(?:CI|ci\b|门禁|workflow|流水线|全绿)", re.I)
# 「本地门禁语境」锚：须明确指向**本地机械门禁条数**
_RE_D8_LOCAL_CTX = re.compile(r"(?:本地|run_all|机械门禁|门禁条数|回归入口)", re.I)
# ★语境词白名单：这些词出现在计数**前面**时，是「主语/语境」而非「编号」，
#   计数必须照常参与判定。
#   （v2.20.2 实测教训：原前缀规则用 `[A-Za-z]\d*\s*$`，而 `\d*` 可为空
#   ⇒ 「CI 」「run_all 」这类纯字母词也被当成编号而滤掉 ⇒ **真实病灶原文
#   「CI 23 步全绿」根本抓不到**，门禁沦为假绿。）
_RE_D8_CTX_WORDS = {
    "CI", "ci", "Ci", "E2E", "e2e", "CI/CD", "workflow", "Workflow", "WORKFLOW",
    "run_all", "runall", "harness-gate", "harness", "门禁", "全绿", "pipeline",
    "Pipeline", "step", "Step", "STEP", "steps", "Steps", "gate", "Gate",
}


def _d8_is_number_prefix(prefix: str) -> bool:
    """判断计数前面的内容是否为「编号」而非「语境主语」。

    返回 True ⇒ 该计数是编号的一部分（如「§2.3 23 步」「F41a 23 步」），
    应**排除**在事实声明之外。
    """
    if not prefix:
        return False
    # ① §N.N / 第 N.N
    if re.search(r"(?:§\s*[\d.]+|第\s*[\d.]+)\s*$", prefix):
        return True
    # ② 末尾的标识符 token
    m = re.search(r"([A-Za-z0-9][A-Za-z0-9_\-.]*)\s*$", prefix)
    if not m:
        return False
    tok = m.group(1)
    # 语境词白名单 ⇒ 是主语不是编号
    if tok in _RE_D8_CTX_WORDS:
        return False
    # 纯数字形态（4.10 / 4.2）⇒ 编号
    if re.fullmatch(r"[\d.]+", tok):
        return True
    # 含数字的标识符（F41a / ESC1 / R-B1 / M10a / E3）⇒ 编号
    if re.search(r"\d", tok):
        return True
    return False


def _d8_claims(line: str, quant: str, require_ci_ctx: bool = False,
               require_local_ctx: bool = False):
    """产出一行里属于「计数类事实声明」的计数（强语义绑定）。

    ``quant`` 为目标量词（"计分项" / "步" / "条"）。

    绑定规则（逐条都是为排除实测误伤而设）：
      · 数字必须**紧邻**量词（``30 步``），中间不得隔词
      · 量词前不得出现 § / 第 / 第N 条 / 编号形态（排除「§2 Step 4」「4.10 判据」）
      · 「步」还须排除英文 Step 写法（``Step 4``）——中文「步」天然满足
      · ``require_ci_ctx``：搭配窗口内须有 CI/门禁 语境锚
      · ``require_local_ctx``：搭配窗口内须有本地门禁语境锚
    """
    out = []
    for m in _RE_D8_CLAIM.finditer(line):
        if m.group(2) != quant:
            continue
        start = m.start()
        # 量词后紧跟汉字时，只排除**构成更长量词**的情况（如「330 计数项」
        # 的「计分项」被「计」抢先匹配）。注意不可一律排除——「23 步全绿」
        # 的「全」是搭配后续词，不是更长量词的一部分，必须放行。
        tail = line[m.end():m.end() + 2]
        if re.match(r"[\u4e00-\u9fff]", tail):
            longer_quant = re.match(r"(计数项|分项|项数|步数|条数|条款|条目|步幅)", tail)
            if longer_quant:
                continue
        # 量词前若紧邻编号（形如 "§4.10 步"）→ 是编号不是计数。
        # ⚠️ 不能用「字母+数字」的粗规则：`\d*` 可为空会把「CI 」「run_all 」
        # 这类**语境主语**误判成编号 ⇒ 连真实病灶「CI 23 步全绿」都抓不到。
        prefix = line[max(0, start - 12):start]
        if _d8_is_number_prefix(prefix):
            continue
        # 语境窗口取**整行**（README 那类 458 字的长行里，主题词可能远在数十字外）
        if require_ci_ctx and not _RE_D8_CI_CTX.search(line):
            continue
        if require_local_ctx and not _RE_D8_LOCAL_CTX.search(line):
            continue
        out.append(int(m.group(1)))
    return out


# ── D8：计数类事实声明的 SSOT 取数（零依赖） ──────────────────────────────
# ⚠️ 禁顶层 `import yaml`：**CI 的「文档一致性门禁」step 是裸跑的**
# （.github/workflows/harness-gate.yml 里该 step 无任何 `pip install` 前置，
# PyYAML 装在后面的 step）⇒ 顶层 import yaml 会让 CI 直接 ImportError 崩掉。
# 故下面两个取数器都用**纯文本解析**，不依赖任何第三方库。

def count_workflow_steps_per_job(text: str) -> dict:
    """按 ``jobs.<job>.steps`` 分块统计每个 job 的 step 数（零依赖）。

    为何不能用「`- name:` 正则」计数——**实测会漏计 2 步**：
    workflow 的前两步是 ``- uses: actions/checkout@v5`` /
    ``- uses: actions/setup-python@v6``，**没有 ``name:`` 字段** ⇒
    ``^\\s*- name:`` 只数到 29，真值是 31（2026-12-02 实测订正：
    原文档写「只数到 28，真值是 30」——随 CI 新增 step 已再次漂移，
    故本函数与本注释的**真值一律以实测为准**，不要硬编码）。
    仓库自己的 ``04-test/一致性审计报告.md:63`` 早已记载此陷阱
    （「具名 `- name:` step = 28 个，另 checkout/setup-python 两个 `uses:`」）。

    为何要**按 job 分块**而非全文正则——全文正则会把多个 job 的 step 混算。
    本函数与 ``yaml.safe_load`` 的取值在本仓实测完全一致（单 job 30、多 job
    模拟 30+2 均一致），但**不依赖 PyYAML**，可在 CI 裸跑环境工作。

    返回 ``{job_name: step_count}``；解析不出任何 job 时返回空 dict。
    """
    jobs: dict = {}
    cur_job = None
    in_steps = False
    item_indent = 0
    in_on_block = False
    for ln in text.splitlines():
        # 顶层 `on:` 块里的 push/pull_request 是**触发器不是 job**
        if re.match(r"^on:\s*$", ln):
            in_on_block = True
            continue
        if in_on_block:
            if ln.strip() and not ln.startswith("  "):
                in_on_block = False
            else:
                continue
        m_job = re.match(r"^  ([\w.-]+):\s*$", ln)
        if m_job:
            cur_job = m_job.group(1)
            jobs.setdefault(cur_job, 0)
            in_steps = False
            continue
        if cur_job is None:
            continue
        m_steps = re.match(r"^(\s*)steps:\s*$", ln)
        if m_steps:
            in_steps = True
            item_indent = len(m_steps.group(1)) + 2
            continue
        if in_steps:
            if not ln.strip() or ln.lstrip().startswith("#"):
                continue
            cur = len(ln) - len(ln.lstrip())
            if cur < item_indent:
                in_steps = False
                continue
            if cur == item_indent and re.match(r"^\s{%d}- " % item_indent, ln):
                jobs[cur_job] += 1
    return {k: v for k, v in jobs.items() if v > 0}


def count_run_all_steps(root: Path):
    """数 ``tests/run_all.py`` 的 ``STEPS`` 列表长度（AST 节点计数，零依赖）。

    ⚠️ 不可用 ``ast.literal_eval(node.value)``——STEPS 元素里含
    ``sys.executable``（ast.Attribute），literal_eval 会抛
    ``ValueError: malformed node or string``。必须用 ``len(node.value.elts)``。

    ★口径：返回**机械门禁条数** = ``len(STEPS) - 1``，与 ``run_all.py:60``
    的运行时 print（``{len(STEPS) - 1} 机械门禁``）**完全同源**。
    末位「静态契约」步按 run_all.py docstring 计入 ②「静态契约评测」，
    不计入 ③「机械门禁」。⇒ D8 8b 判「本地机械门禁 N 条」时用本返回值，
    与用户看到的运行时输出一致，不会制造假红。
    """
    p = root / "tests" / "run_all.py"
    if not p.is_file():
        return None
    text = _read(p)
    if text is None:      # is_file() 之后消失（竞态）→ 判据失效，不冒充满分
        return None
    try:
        import ast
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "STEPS":
                    if isinstance(node.value, ast.List):
                        return len(node.value.elts) - 1
    return None


# ── SSOT 解析：task-router §1 表的 task_type 个数 ─────────────────────────
def parse_task_type_count(root: Path):
    """从 skills/task-router/SKILL.md §1 表解析 task_type 数量。

    返回 (count, table_rows) —— 解析失败返回 (None, [])。
    刻意**不复述**枚举值：只数 §1 表里 `` `task_type` `` 形态的行。
    """
    p = root / "skills" / "task-router" / "SKILL.md"
    if not p.is_file():
        return None, []
    text = _read(p)
    if text is None:      # 竞态消失 → 与「权威源不可用」同等处理（D1 判 FAIL）
        return None, []
    if "## 1. task_type" not in text:
        return None, []
    sec = text.split("## 1. task_type", 1)[1]
    # 到下一个二级标题为止
    m = re.search(r"\n## ", sec)
    if m:
        sec = sec[:m.start()]
    types = re.findall(r"^\|\s*`([a-z][a-z0-9\-]*)`\s*\|", sec, re.M)
    return len(types), types


def check(root: Path, verbose: bool = False, work_root: Path | None = None):
    items = []          # (id, desc, ok, detail)
    notes = []

    def add(cid, desc, ok, detail=""):
        items.append((cid, desc, bool(ok), detail if not ok else ""))

    # ── D1：task_type 计数 ────────────────────────────────────────────────
    tt_count, tt_types = parse_task_type_count(root)
    if not tt_count:
        add("D1", "task_type 计数一致（文档声明 == router §1 表实际行数）", False,
            "无法解析 skills/task-router/SKILL.md §1 表——权威源不可用，判据失效")
    else:
        bad = []
        for rel, text in _iter_md(root):
            for ln, line in _lines_with_no_ignore(text):
                if not RE_TT_TRIGGER.search(line):
                    continue
                # ★DEF-5：只收「确实指代 task_type 枚举总数」的计数
                #   （行内触发词 + 计数**语义绑定**，见 _tt_count_claims）
                for _pos, claimed, _quant in _tt_count_claims(line):
                    if claimed != tt_count:
                        bad.append(f"{rel}:{ln} 声明 {claimed} 类，实际 {tt_count} 类")
        add("D1", f"task_type 计数一致（文档声明 == router §1 表实际 {tt_count} 类）",
            not bad, "; ".join(bad[:8]))
        notes.append(f"router §1 解析出 {tt_count} 类：{', '.join(tt_types)}")

    # ── D2：置信度量纲 ────────────────────────────────────────────────────
    bad = []
    for rel, text in _iter_md(root):
        for ln, line in _lines_with_no_ignore(text):
            if RE_CONF_01.search(line) or RE_CONF_CTX.search(line):
                bad.append(f"{rel}:{ln} 仍用 0-1 量纲：{line.strip()[:60]}")
    # ★P0-2 ④：运行数据量纲子判——文档写法合规 ≠ 运行数据合规。
    #   病灶：8/8 真实 trace 写 0-1 量纲，而 D2 只查文档 ⇒ 静默漏检。
    #   契约：存储量纲统一 0-100（trace_schema.ROUTING_CONF_THRESHOLD=70）。
    if work_root is not None:
        rt_ok, rt_detail = _check_runtime_confidence_scale(work_root)
        if not rt_ok:
            bad.append(f"[运行数据] {rt_detail}")
        notes.append(f"D2 运行数据子判：{rt_detail}")
    add("D2", "置信度量纲一致（0-100，不得残留 0-1 阈值写法）",
        not bad, "; ".join(bad[:8]))

    # ── D3：有序列表同级重复编号 ──────────────────────────────────────────
    bad = []
    for rel, text in _iter_md(root):
        prev_num = None
        prev_indent = None
        for ln, line in _lines_with_no_ignore(text):
            m = RE_OL_ITEM.match(line)
            if not m:
                # 非列表项 → 断开序列
                if line.strip() and not line.startswith(" ") and not line.strip().startswith(">"):
                    prev_num, prev_indent = None, None
                continue
            indent, num = len(m.group(1)), int(m.group(2))
            if prev_num is not None and num == prev_num and indent == prev_indent:
                bad.append(f"{rel}:{ln} 编号 {num}. 与同级上一项重复")
            prev_num, prev_indent = num, indent
    add("D3", "有序列表编号连续（同级不得重复编号）",
        not bad, "; ".join(bad[:8]))

    # ── D4：残缺列表标记 ──────────────────────────────────────────────────
    bad = []
    for rel, text in _iter_md(root):
        for ln, line in _lines_with_no_ignore(text):
            if re.match(r"^\s*\.\-\s+", line):
                bad.append(f"{rel}:{ln} 残缺列表标记 `.-`")
    add("D4", "列表标记格式正确（不得出现 `.- `）",
        not bad, "; ".join(bad[:8]))

    # ── D5/D6：path-ownership 归属唯一性与无主路径 ────────────────────────
    po = root / "references" / "path-ownership.md"
    po_text = _read(po)
    if po_text is None:
        add("D5", "path-ownership 表扩展名归属唯一", False,
            "references/path-ownership.md 不存在或读取时消失——无法校验")
        add("D6", "path-ownership 表内扩展名均有归属行", False,
            "references/path-ownership.md 不存在或读取时消失——无法校验")
    else:
        rows = []
        for ln, line in enumerate(po_text.splitlines(), 1):
            m = RE_OWN_ROW.match(line.strip())
            if not m:
                continue
            path_cell, owner, action, others = m.group(1), m.group(2), m.group(3), m.group(4)
            rows.append((ln, path_cell, owner, action, others))

        # 提取每行声明的扩展名
        ext_owner = {}      # ext -> [(line, owner)]
        for ln, path_cell, owner, action, others in rows:
            exts = set(re.findall(r"\.([A-Za-z0-9]+)", path_cell))
            for e in exts:
                ext_owner.setdefault(e, []).append((ln, owner, path_cell))

        # D5：同一**路径模式**被多个**不同归属者**声明 → 冲突。
        #     注意：判据按路径模式（归一化掉 {ch##} / {图号} / {节号} 等占位符）
        #     而非按扩展名——`章节/{ch##}/draft.md` 与 `章节/{ch##}/gaps.md`
        #     扩展名都是 .md 但归属不同（writer / architect），不是冲突。
        #     真冲突的形态是：同一路径模式（如 `figures/assets/{图号}.svg`）
        #     同时被两个归属者声明。
        def _pattern(path_cell: str) -> str:
            """把路径归一化成可比形态：占位符统一 + 扩展名保留。"""
            p = path_cell.strip().strip("`")
            p = re.sub(r"\{[^}]*\}", "{*}", p)
            return p

        pat_owner = {}
        for ln, path_cell, owner, action, others in rows:
            pat_owner.setdefault(_pattern(path_cell), []).append((ln, owner, path_cell))

        conflicts = []
        for pat, lst in sorted(pat_owner.items()):
            owners = {o for _, o, _ in lst}
            if len(owners) > 1:
                # 例外：显式标注「双写者」且给出仲裁规则的路径
                if all("双写者" in o for _, o, _ in lst):
                    continue
                conflicts.append(
                    f"路径模式 `{pat}` 有 {len(owners)} 个归属者：" +
                    "; ".join(f"L{ln} {o[:40]}" for ln, o, _ in lst))

        # D5b：**同一目录 + 同一文件名主干 + 同一扩展名**被两个归属者声明 → 冲突。
        #     这正是修复前的历史病灶形态：`figures/assets/{图号}.mmd/.svg`
        #     （designer）与 `figures/assets/{图号}.png/.svg`（team-lead）
        #     —— 路径模式不同（一个 .mmd 一个 .png），但**都在 assets/ 目录下
        #     都声明了 .svg** → 同一个 `{图号}.svg` 两个写者。
        #
        #     关键约束：**必须落到同一个具体文件名**才算冲突。
        #     同目录下不同文件名的两个扩展名（`章节/{ch##}/draft.md` 归 writer
        #     vs `章节/{ch##}/chapter_design.md` 归 architect）是合法的。
        #
        #     实现要点（实测踩坑两次）：
        #       ① 多扩展名连写 `{图号}.mmd/.svg` 必须**先剥扩展名再切目录**，
        #          否则末段会被斜杠切成 `.svg`，目录也错位；
        #       ② 目录与主干必须**共用同一个归一化路径**，
        #          否则 dir 取自原串、stem 取自剥过的串，两边对不上。
        def _split_path(path_cell: str):
            """归一化路径 → (目录, 文件名主干)。

            实现要点（实测踩坑三次，全部在「多扩展名连写」这一形态上）：
              ① `{图号}.mmd/.svg` 里含斜杠，**先按 `/` 切末段会切错**——
                 末段变成 `.svg`，主干丢失 `{图号}`；
              ② 正确顺序：先把路径里**所有** `.ext` 片段（连同其前的斜杠）剥掉，
                 得到「纯路径 + 纯文件名」；
              ③ 再切目录。目录与主干必须共用同一份归一化结果，
                 否则两边对不上（聚合键错位 → 冲突检测形同虚设）。

            例：`章节/{ch##}/figures/assets/{图号}.mmd/.svg`
              → 剥扩展名片段 → `章节/{ch##}/figures/assets/{图号}`
              → dir=`章节/{*}/figures/assets`，stem=`{*}`

            ★H3 修正（v2.10.1，真实误伤驱动）：**复合双扩展名是不同文件名**。
              `sections/{节号}.md`（writer 节稿）与 `sections/{节号}.verdict.md`
              （examiner 节审 verdict）是**两个不同文件**——归一化后若都剥成
              `sections/{*}` + ext=md，会把合法的双归属误判为冲突。
              修正：剥扩展名前**先保留首个扩展名到主干**——即把
              `.verdict.md` 视为「主干 `{节号}.verdict` + 扩展名 md」，
              而非「主干 `{节号}` + 扩展名 verdict+md 连写」。
              判别规则（正则见下，名字段为实义词）→ 主干含该复合后缀；
              裸连写（`.mmd/.svg` 斜杠分隔）仍按多扩展名剥。
            """
            p = path_cell.strip().strip("`")
            p = re.sub(r"\{[^}]*\}", "{*}", p)          # ★先归一占位符，正则才匹配到 {N}/{节号}
            # ★H3：复合双扩展名（`{N}.verdict.md` 形态）→ 主干保留 `.verdict`
            m = re.search(r"/([^/]+)\.(verdict|report|revisions|score|log)\.(md|json)$", p)
            if m:
                stem_full = m.group(1) + "." + m.group(2)
                d = p[: m.start()]
            else:
                # 剥掉所有扩展名片段：`.ext` 或 `/.ext`（连写形式）
                p2 = re.sub(r"(?:/)?\.[A-Za-z0-9]+", "", p)
                if "/" in p2:
                    d, stem_full = p2.rsplit("/", 1)
                else:
                    d, stem_full = "", p2
            return d, stem_full

        dir_ext_owner = {}
        for ln, path_cell, owner, action, others in rows:
            d, stem = _split_path(path_cell)
            for e in set(re.findall(r"\.([A-Za-z0-9]+)", path_cell)):
                dir_ext_owner.setdefault((d, stem, e), []).append((ln, owner, path_cell))

        for (d, stem, e), lst in sorted(dir_ext_owner.items()):
            owners = {o for _, o, _ in lst}
            if len(owners) > 1:
                if all("双写者" in o for _, o, _ in lst):
                    continue
                conflicts.append(
                    f"文件 `{d}/{stem}.{e}` 有 {len(owners)} 个归属者：" +
                    "; ".join(f"L{ln} {o[:36]}" for ln, o, _ in lst))

        add("D5", "path-ownership 表归属唯一（同路径模式 / 同文件不得有两个归属者）",
            not conflicts, "; ".join(conflicts[:8]))

        # D6：表内被提及但无归属行的**资产扩展名**
        #     判据：正文（§1-§2 表格区）提到的扩展名必须能在归属行里找到；
        #     变更记录是历史叙述，按定义可提旧名 → 排除。
        notes_po = []
        body = po_text.split("## 3. 资源冲突仲裁")[0]
        body = re.sub(r"```.*?```", "", body, flags=re.S)      # 去掉代码块
        body = re.sub(r"^>.*$", "", body, flags=re.M)            # 去掉引用块
        # 归属行覆盖到的扩展名
        owned_exts = set(ext_owner.keys())
        mentioned = set(re.findall(r"\.([A-Za-z0-9]+)", body))
        # 非资产类扩展名（文档/配置/代码类，本就不在图表资产归属范围内）
        NON_ASSET = {
            "md", "yaml", "yml", "json", "py", "sh", "ps1", "txt", "csv",
            "ipynb_placeholder",
        }
        for e in sorted(mentioned - owned_exts - NON_ASSET):
            # 排除版本号/小数误匹配（如 §4.1 里的 ".1"）
            if e.isdigit() or len(e) < 2:
                continue
            notes_po.append(f".{e} 在表中被提及但无归属行")
        add("D6", "path-ownership 表内提及的资产扩展名均有归属行（无无主路径）",
            not notes_po, "; ".join(notes_po[:8]))

    # ── D7：task_type_required 键 ⊆ router §1 枚举 + 工具总表锚计分（★I-2 v2.10.2）──
    # 缺口（第四轮扫描实证）：H2 增的条件产物映射键若与 task-router §1 枚举漂移，
    # contract_check --task-type 会静默判 UNKNOWN_TASK_TYPE（或漏判）⇒ 机械拦截。
    # 另：G5 声明的「总表 vs 成员 MD 一致性计分」此前只在文档，本判据落地。
    try:
        bad_d7 = []
        router_count, router_types = parse_task_type_count(root)
        contracts_p = root / "references" / "member-contracts.json"
        if not contracts_p.is_file():
            bad_d7.append("references/member-contracts.json 不存在——判据失效")
        else:
            try:
                _ct = _read(contracts_p)
                if _ct is None:
                    bad_d7.append("references/member-contracts.json 读时消失——判据失效")
                else:
                    cdata = json.loads(_ct)
                    for mname, mc in (cdata.get("members") or {}).items():
                        for tt in (mc.get("task_type_required") or {}):
                            if router_types and tt not in router_types:
                                bad_d7.append(
                                    f"member {mname} 的 task_type_required 键 {tt!r} "
                                    f"不在 router §1 枚举内（{len(router_types)} 类）")
            except (json.JSONDecodeError, KeyError, TypeError) as e:
                bad_d7.append(f"契约 JSON 解析失败: {e}")
        # C-TOOL：工具编排总表锚——scout/examiner MD 必须含引用行
        to = root / "references" / "tool-orchestration.md"
        if not to.is_file():
            bad_d7.append("references/tool-orchestration.md 缺失（G5 SSOT）")
        else:
            for member_rel, need in (
                    ("agents/literature-scout.md", "L1"),
                    ("agents/quality-examiner.md", "L3"),
            ):
                mp = root / member_rel
                if mp.is_file():
                    mt = _read(mp)
                    if mt is None:
                        bad_d7.append(f"{member_rel} 读时消失——判据失效")
                        continue
                    if "tool-orchestration.md" not in mt:
                        bad_d7.append(f"{member_rel} 缺工具编排总表锚引用行")
                    elif need not in mt:
                        bad_d7.append(f"{member_rel} 总表锚未含 {need} 行引用")
        add("D7", "task_type_required ⊆ router 枚举 + 工具总表锚齐备（★I-2）",
            not bad_d7, "; ".join(bad_d7[:8]))
    except ReadError:
        # 审-P2-3：读失败是环境故障（exit 2「判据没跑」），不得被下面的
        # 宽泛 except 吞成 D7 内容 FAIL，更不得降级为空串假绿。
        raise
    except Exception as e:  # 判据自身崩 → 显式失败，不静默
        add("D7", "task_type_required ⊆ router 枚举 + 工具总表锚齐备（★I-2）",
            False, f"判据执行异常: {e}")

    # ── D8：计数类事实声明与 SSOT 一致（★P3.5 v2.20.2）────────────────────
    # 缺口（v2.20.1 遗留裁决第 2 项）：D1 只管 **task_type 计数**，
    # 而「CI 步数 / 本地门禁条数」这类**计数类事实声明**此前无任何机械门禁。
    # 实证（v2.20.0 → v2.20.1）：references/decision-lanes.md:46「CI 23 步全绿」
    # （v2.11.0 引入，漂移至 v2.20.1 真值已是 30 步；★该处已于 v2.20.1 由
    # **人工**修掉——但人工修一处 ≠ 根治，同根因硬编码同时存在于
    # tests/run_all.py 的 docstring 与运行时 print ⇒ 同一事实 3–4 处同源表述，
    # **仍无机械门禁守护** ⇒ 这正是 D8 的存在意义）。
    #
    # ★设计取舍（可靠性优先于覆盖面）：本判据**只认两个强歧义固定搭配**，
    #   其余一律不判——宁可覆盖面小，也不要误伤。实测扫描面内 12 行命中，
    #   仅 1 行是真目标（README.md:5），其余 11 行是误伤候选
    #   （「§2 Step 4」「门禁 4.11」「checklist（7 项）」「13 态强制门禁链」
    #   「check_cross_chapter.py（共 6 项）」…）⇒ 粗匹配必然误伤。
    #   语义绑定靠「主题词 + 计数」**成对固定搭配**，而非「行内有数字」。
    try:
        bad_d8 = []

        # ── SSOT-1：CI workflow step 数 ──────────────────────────────────
        wf_p = root / ".github" / "workflows" / "harness-gate.yml"
        ci_steps = None
        wf_text = _read(wf_p)
        if wf_text is None:
            bad_d8.append(".github/workflows/harness-gate.yml 不存在或读取时消失——判据失效")
        else:
            per_job = count_workflow_steps_per_job(wf_text)
            if not per_job:
                bad_d8.append("harness-gate.yml 解析不出 job 的 steps——判据失效")
            else:
                # 本仓单 job（harness-gate）；多 job 时取**总和**并按 job 名标注
                ci_steps = sum(per_job.values())
                job_desc = ", ".join(f"{k}={v}" for k, v in sorted(per_job.items()))

        # ── SSOT-2：本地机械门禁条数（tests/run_all.py 的 STEPS 长度）──────
        run_steps = count_run_all_steps(root)

        # ── 判据 8a：「CI/门禁 N 步」 → workflow step 数 ─────────────────
        # 固定搭配要求「步」为**中文量词**且数字紧邻 ⇒ 天然排除
        # 「§2 Step 4」「workflow-state.yaml」「Step 2」等英文 Step 写法。
        if ci_steps is not None:
            for rel, text in _iter_md(root):
                for ln, line in _lines_with_no_ignore(text):
                    for claimed in _d8_claims(line, "步", require_ci_ctx=True):
                        if claimed != ci_steps:
                            bad_d8.append(
                                f"{rel}:{ln} 声明 {claimed} 步，实际 {ci_steps} 步")

        # ── 判据 8b：「本地机械门禁 N 条」→ run_all.py 机械门禁条数 ─────
        # ⚠️ 仅在**显式指向本地机械门禁**时判（「本地机械门禁」「本地回归」
        # 「门禁 N 条全绿」这类搭配），避免与业务侧「N 条判据」「N 条用例」
        # 混淆。SSOT 取值 = len(STEPS)-1，与 run_all.py:60 运行时 print 同源。
        if run_steps is not None:
            for rel, text in _iter_md(root):
                for ln, line in _lines_with_no_ignore(text):
                    for claimed in _d8_claims(line, "条", require_local_ctx=True):
                        if claimed != run_steps:
                            bad_d8.append(
                                f"{rel}:{ln} 声明 {claimed} 条门禁，实际 {run_steps} 条")
        else:
            # ★F3 连带（2026-11-30）：此前 run_steps 为 None 时整条 8b 判据被
            #   静默跳过 —— SSOT 不可用反而绿灯。改为显式失败：判据失效 ≠ 通过。
            bad_d8.append("tests/run_all.py 不存在或 STEPS 解析不出——"
                          "本地门禁条数 SSOT 不可用，判据失效")

        add("D8", "计数类事实声明与 SSOT 一致（CI 步数 / 本地门禁条数）",
            not bad_d8, "; ".join(bad_d8[:8]))
        if ci_steps is not None:
            notes.append(f"D8：CI workflow step 数实测 {ci_steps}（{job_desc}）")
        if run_steps is not None:
            notes.append(f"D8：本地机械门禁条数实测 {run_steps}"
                         "（tests/run_all.py STEPS 长度 − 1，与 run_all.py 运行时 print 同源）")
    except ReadError:
        # 读失败是环境故障（exit 2「判据没跑」），不得伪装成 D8 判据 FAIL 的
        # 「判据执行异常」，更不得被吞成绿灯 —— 上抛到 main 统一出口。
        raise
    except Exception as e:  # 判据自身崩 → 显式失败，不静默
        add("D8", "计数类事实声明与 SSOT 一致（CI 步数 / 本地门禁条数）",
            False, f"判据执行异常: {e}")

    failed = [i for i in items if not i[2]]
    return items, failed, notes


def emit(items, failed, notes, as_json, verbose):
    if as_json:
        print(json.dumps({
            "total": len(items),
            "failed": len(failed),
            "items": [{"id": i[0], "desc": i[1], "pass": i[2], "detail": i[3]}
                      for i in items],
            "notes": notes,
        }, ensure_ascii=False, indent=2))
    else:
        print("=" * 64)
        print("文档一致性门禁（计数 / 量纲 / 编号 / 归属）")
        print("=" * 64)
        for cid, desc, ok, detail in items:
            print(f"  {'✓' if ok else '✗'} [{cid}] {desc}")
            if detail:
                for part in detail.split("; "):
                    print(f"          → {part}")
        if verbose:
            for n in notes:
                print(f"  · {n}")
        print("-" * 64)
        print(f"检查项 {len(items)} | 通过 {len(items) - len(failed)} | 失败 {len(failed)}")
        print("=" * 64)
    return 0 if not failed else 1


def main():
    ap = argparse.ArgumentParser(description="文档计数/量纲/编号/归属一致性门禁")
    ap.add_argument("--root", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    # ★P0-2 ④：D2 运行数据量纲子判的数据源（{WORK_ROOT}/运行态/trace.jsonl）。
    #   不传 ⇒ 该子判不执行（裸包校验场景无运行数据）；传入 ⇒ 执行。
    ap.add_argument("--work-root", default=None,
                    help="工作区根目录；提供后 D2 追加「运行数据量纲」子判")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"根目录不存在: {root}", file=sys.stderr)
        return 2
    work_root = Path(args.work_root).resolve() if args.work_root else None
    if work_root is not None and not work_root.is_dir():
        print(f"工作区根目录不存在: {work_root}", file=sys.stderr)
        return 2
    try:
        items, failed, notes = check(root, verbose=args.verbose,
                                     work_root=work_root)
    except ReadError as e:
        # F3（2026-11-30）：扫描源读不出来 ⇒ 判据根本没跑完整，不得出报告。
        # 退出码 2 与 check_skill_frontmatter / check_test_prompts 的
        # 「判据没跑 ≠ FAIL」约定一致。
        print(f"✗ 扫描源读取失败（判据没跑，不得视为通过）：{e}", file=sys.stderr)
        return 2
    return emit(items, failed, notes, args.json, args.verbose)


if __name__ == "__main__":
    sys.exit(main())
