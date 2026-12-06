---
name: task-router
version: 1.5.0
description: "Structured task dispatch for the Smart Textbook Team. Defines task_type enum (24 types) with member routing table, confidence scoring, escalation rules, and offline eval harness. Load BEFORE any member dispatch to make task→member routing explicit and auditable. Trigger words: 路由 / dispatch / 派活 / task_type / 谁来做 / 调谁."
---

# task-router — 结构化任务路由

> 解决"问法歧义→分派错位"问题。把 team-lead 的 6 行关键词路由表升级为 **task_type schema + 决策表 + 置信度升级**。
> 路由器本质：把"用户口语化问法"映射成 24 个标准 task_type 之一，再查表派活。
> （G3 修复 2026-10-31：枚举 13→15——补 review-score（R5 评分）、review-proofread（R4 校稿三件套）两类；
> 此前 R4b/R5/校稿三件套无 task_type 可路由，被迫错挂 review-citation 或标 custom，路由审计失真。）
> （B1-3 2026-11-04：枚举 15→16——补 review-proofread-score：R4+R5 合并单次派工，省一次全稿重读。）

---

## 0. 何时使用

| 场景 | 是否加载 |
|---|---|
| 调度任何成员前 | ✅ 必加载（Phase B/C/D/E/F 每次 spawn 前） |
| 用户单问法路由（"X 是什么"） | ✅ 加载 |
| 已知成员 ID 直接 dispatch | ⚪ 可选（已知 task→member 对应可直接派，但仍建议标注 task_type 便于 trace）|
| 已 spawn 同 task 复审或返修 | ❌ 不需要（走 envelope 接力）|

---

## 1. task_type 枚举（24 类，SSOT）

> （★G3 v2.10：枚举 16→17——补 review-section（节级审查，波次收口检查）；
> 审查粒度与节级生产对齐：撰写已到节级，审查补上节级轻量轮。）
> （v2.17.0：枚举 17→22——补 5 类可选增强路由：review-learner / standards-parse /
> standards-audit / assessment-generate / assessment-review。三名常驻成员均属可选增强，
> 由主理人按场景 spawn，不改 13 态强制门禁链。）
> （P0-3：枚举 22→24——补 W6 微改通道两类：`write-patch`（writer 产 patch）+ `review-patch`
> （examiner 微审）。二者是**条件产物路由**，不新增相位；C-3 保守默认见下方派工纪律。）

| task_type | 中文 | 责任成员 | 输入信号 | 输出契约 |
|-----------|------|---------|---------|---------|
| `design-bloom` | 教学设计（Bloom + 块级 DAG） | didactic-architect | 教材名/受众/章节主题/课时数 | `chapter_design.md` |
| `design-review` | 教学设计复审 | didactic-architect | 现有 `chapter_design.md` | 设计评审 verdict |
| `retrieval-pmid` | 文献检索（PMID/DOI 优先） | literature-scout | 知识域关键词列表 / 缺口清单 | `retrieval/{ch}_{slug}.md` |
| `retrieval-standard` | 标准/法规检索（GB/WOAH/OIE） | literature-scout | 标准号 / 法规名 / 主题 | 标准溯源 + 现行版本核验 |
| `retrieval-wiki` | 知识沉淀（结构化入库） | literature-scout | 已核验的事实片段 | `RETRIEVED.md` 追加 |
| `write-skeleton` | 章节骨架（R1） | subject-writer | `chapter_design.md` + `retrieval/*` | `draft.md` (R1) 含要点占位 |
| `write-revise` | 章节充实（R2-R3） | subject-writer | `draft.md` (R1/R2) + 反馈 | `draft.md` (R2/R3) 含证据标签 |
| `review-structure` | 审查 R1（结构 / 框架） | quality-examiner | `draft.md` + `chapter_design.md` | R1 verdict + blocking |
| `review-depth` | 审查 R2（深度 / 内容） | quality-examiner | `draft.md` + 引用源 | R2 verdict + blocking |
| `review-citation` | 审查 R3（数据 + 引用核验） | quality-examiner | `draft.md` + 所有 `[实]/[引]` | R3 verdict + 引用核验表 |
| `review-style` | 审查 R4（校稿三件套） | quality-examiner | `draft.md` | `proofread.md` + `proofread_revisions.md` + R4 verdict |
| `review-score` | 审查 R5（五维质量评分） | quality-examiner | `draft.md` + `chapter_design.md` | R5 分数 + 质量评分段（<80 blocking） |
| `review-proofread-score` | **审查 R4+R5 合并**（单次 spawn 双产出 · B1-3） | quality-examiner | `draft.md` + `chapter_design.md` | `proofread.md` + `proofread_revisions.md` + R5 评分段 + 双轮 verdict |
| `review-section` | **节级审查**（★G3 v2.10 新增） | quality-examiner | `sections/{节号}.md` + `chapter_design.md` §C 对应节 | `sections/{节号}.verdict.md`（单节 pass/blocking） |
| `visual-spec` | 图表规格 + 代码 | visual-instructional-designer | 图表位 `[图 X-X：...]` + `draft.md` | 规格卡 + Mermaid/SVG（数据图含 .ipynb） |
| `visual-review` | 图表审查（图与正文一致性）| visual-instructional-designer | 已产图表 + 最终 `draft.md` | 图文一致性 verdict |
| `gap-retrieval` | 缺口清单检索（gaps.md 消费） | literature-scout | `章节/{ch##}/gaps.md`（architect 产出） | 按缺口逐条证据 + 覆盖追踪 |
| `review-learner` | **学习者视角试读**（v2.17.0 可选增强） | learner-advocate | `draft.md` + `chapter_design.md`（audience） | `review/learner_verdict.md`（四维裁决） |
| `standards-parse` | **标准条目解析**（v2.17.0 可选增强） | standards-alignment | `学科标准/` 标准文档 + 目标类型=设计对齐 | `standards_checklist.md`（四类条目 + 1+X 映射） |
| `standards-audit` | **成稿课标勾稽**（v2.17.0 可选增强） | standards-alignment | `standards_checklist.md` + `draft.md` | `review/alignment_report.md`（逐条覆盖状态） |
| `assessment-generate` | **题库生成**（v2.17.0 可选增强） | assessment-designer | 终稿 `draft.md` + `chapter_design.md`（Bloom）+ 题量配额 | `assessment/{题型}.md` + `assessment/bloom_map.md` |
| `assessment-review` | **题目审题**（v2.17.0，编排决策另派） | quality-examiner | `assessment/` 已产题目 | 题目 R5 同级 verdict（秦不自审，见其分工边界） |
| `write-patch` | **W6 微改提案**（P0-3；作者确认=红道） | subject-writer | `draft.md` 定点修改需求 + 明确 patch 范围 | `章节/{ch}/patches/{patch_id}.md`（微改提案，**不直接改 draft**；门禁 `scripts/check_patch.py` 过 3.6 四类边界） |
| `review-patch` | **W6 微改微审**（P0-3；作者确认=红道） | quality-examiner | `patches/{patch_id}.md` + 该节/章 draft | `章节/{ch}/review/patch_verdict.md`（微审 verdict；**不得跳过微审**） |

> **扩展规则**：未覆盖的新场景（25+），按"输入信号"最相似者降级路由，并在 trace `task_type_custom=true` 标记。

> **review-section 派工纪律（★G3 v2.10）**：
> ① 节级审查是**波次收口检查**（PRODUCE 与 VERIFY 之间），**不新增相位**；
> ② 节净字数 **<800 字跳过**独立节审（并入章级 R1-R3，防成本倒挂）；
> ③ 判据 = 章级 R2 四维矩阵在节范围内的子集 + chapter_design §C 该节契约项，
>    **不新增判据源**（防两套标准漂移）；
> ④ 单节 verdict 上限 2 轮，超限转章级返修循环（打回计数跨 task_id 累计不重置）；
> ⑤ 同波多节可并行 spawn（每节独立 `must_produce=sections/{节号}.verdict.md`，路径互异）；
> ⑥ **验收**（★J3 v2.10.4）：主理人收产出后调
>    `contract_check.py --work-root $WORK_ROOT --member quality-examiner \
>     --chapter {ch##} --task-type review-section --section {节号}`
>    激活条件产物必查（该 task_type 的 verdict 路径在契约
>    `task_type_required` 映射内）——省略 `--task-type` 的常规核对会跳过
>    条件产物（静默 = verdict 缺失核不到）。

> **B1-3 合并派工说明（2026-11-04）**：`review-style` 与 `review-score` 保留在枚举中（单轮问法仍可能只求其一），
> 但 **PROOFREAD 态的标准派工改用 `review-proofread-score`**——单次 spawn 双产出，省一次派工与一次全稿重读。
> 合并后的**顺序要求**：先 R4 校稿（产出校对后稿）→ 再 R5 对**校对后稿**评分。
> （此前「R5 评的是校对前稿还是校对后稿」未定义，合并派工顺带消除该歧义——R5 评校对后稿。）

> **W6 微改通道派工纪律（P0-3，C-3 保守默认——写进协议正文）**：
> ① **作者确认 = 红道**：patch 内容由 subject-writer 提案后，必须经用户/主理人确认
>    （`references/decision-lanes.md` §3.1 红道全链），不得自动合入；
> ② **patch 必须经 `review-patch` examiner 微审**，产出 `review/patch_verdict.md`，
>    **不得直接进 `draft.md`，不得跳过微审**——即使 patch 只改一字也不得绕过；
> ③ **四类边界由 `scripts/check_patch.py`（门禁 3.6）机械判**：patch 体积 / 标签 /
>    编号 / 术语越界 ⇒ 自动升级重写，exit≠0；`[实]` 等标签变更一律升级；
> ④ **产物路径唯一**：`patches/{patch_id}.md` 归 writer、`review/patch_verdict.md` 归
>    examiner（`references/path-ownership.md` 登记）；越界写入由门禁检出；
> ⑤ **不新增相位**：W6 是 PRODUCE/VERIFY 间的定点提案回路，`PHASE_ORDER` 23 相位不变。

---

## 2. 路由决策算法（4 步）

### Step 1：判定 task_type（必做）

```
输入：用户问法或任务描述
→ 匹配 §1 枚举的输入信号
→ 命中则标注 task_type
→ 不命中走 §3 升级规则
```

**匹配优先级**：精确匹配 > 关键词相似度 > 默认 fallback（见 Step 3）。

### Step 2：置信度评分（0-100，G3 统一量纲——与 harness §1 信封 `confidence: 0-100` 同源；旧 0-1 值 ×100 换算）

| 评分依据 | 分值 |
|----------|------|
| 输入信号明确命中 task_type 描述 | +40 |
| 与已知样例（见 §4）语法高度相似 | +30 |
| task_type 默认责任成员当前空闲（无 blocking_open）| +20 |
| 任务边界清晰（输入/输出都明确）| +10 |

**总分 ≥ 70 → 直接 dispatch**
**总分 < 70 → 走 §3 升级**

### Step 3：默认 fallback（兜底用，不依赖置信度）

| 输入含以下关键词 | task_type |
|----------------|-----------|
| "设计" + "Bloom" / "大纲" | `design-bloom` |
| "检索" / "PMID" / "DOI" | `retrieval-pmid` |
| "标准" / "GB" / "WOAH" / "法规" | `retrieval-standard` |
| "写" / "起草" / "改" / "润色" | `write-revise` 或 `write-skeleton` |
| "审查" / "检查" / "核验"（数据/引用）| `review-citation` |
| "审查"（结构/深度）| `review-structure` / `review-depth` |
| "校对" + "评分" / "校稿" + "打分" / "一起审" | `review-proofread-score` |
| "微改" / "patch" / "改这一小段" / "定点改" | `write-patch` |
| "审 patch" / "微审" / "patch verdict" | `review-patch` |
| "图" / "Mermaid" / "SVG" / "chart" | `visual-spec` |
| 其他模糊问法 | **升级 team-lead** |

### Step 4：派活前确认（dispatch checklist）

- [ ] task_type 已标注（写入 envelope `payload.task_type`）
- [ ] 责任成员当前 phase + blocking_open 已查（黑板查询）
- [ ] WORK_ROOT 已传入成员指令
- [ ] context_refs 路径已给（≤500 token 内联）
- [ ] 期望产出（输出契约）已声明
- [ ] 预期轮次 + 超时预算已声明
- [ ] 成员必须加载的 skill 已声明（如 `citation-verify` 对 `review-citation`）

---

## 3. 升级规则（confidence < 70，即旧 0-1 量纲的 0.7）

> **命名消歧 v2（批次 G-G2，2026-10-31）**：本 skill 的升级原因改用 **ESC- 前缀**
> （ESC1–ESC4）——原 R1–R4 与审查轮次（examiner R1-R5）、writer 版本（R1-R3）
> 形成 R 前缀三重命名空间碰撞（trace/黑板中 "R3" 三义：数据核验轮/成员阻塞升级/终稿版本，
> 审计与断点续跑归因错乱）。批次 D 曾把 E 码消歧为 R 码，本轮把路由侧再让位为 ESC-，
> R- 从此专属于「审查轮次/写作版本」。变更映射：R1→ESC1 候选歧义 / R2→ESC2 未知任务 /
> R3→ESC3 成员阻塞 / R4→ESC4 复合任务；trace 的 `escalation_code` 字段同步。
> `textbook-pipeline-workflow` 的 E1–E5 = 错误严重分级，不受影响。

### ESC1: 候选歧义（同一问法命中 ≥2 个 task_type）

**例**：用户说"看一下这章的引用"——可能是 `review-citation` 也可能是 `retrieval-standard` 补充。

**处置**：team-lead 追加 1 问澄清（≤1 轮）：
- "是已有 draft 的引用核验（review-citation），还是新检索标准（retrieval-standard）？"

### ESC2: 未知任务（无任何命中）

**处置**：team-lead 主动追加澄清询问用户，不直接 dispatch。

### ESC3: 成员当前阻塞（blocking_open 非空）

**处置（2026-10-30 批次 4 更新，原「换等价成员（无）」已失效）**：
按序尝试，逐级上报：

1. **换等价成员**（新增，依赖动态成员层——`skills/team-generation` §4）：
   - 等价判定：候选成员的 `examines ⊇` 原成员 examines（覆盖不缩水）
   - 来源优先：动态层已确认成员 > 生成新提案（**新提案仍要过用户闸门**）
   - 换人记账：`interventions.md` 记 `{原成员, 新成员, 等价依据, 用户是否确认}`
   - **换人不重置计数**：打回计数按 `correlation_id + 问题指纹` 跨成员累计（防换人洗计数）
2. 无等价成员可换 → 在 trace 记录 `outcome=BLOCKED` + 上报用户（原行为兜底）

### ESC4: 跨 task_type 复合任务

**例**："帮我审一下这章，顺便补一下图"——含 `review-structure` + `visual-spec`。

**处置**：拆为两个独立 task 串行或并行（按依赖），**禁止合并为一个 member call**（违反职责边界）。

---

## 4. 已知样例（路由器训练样本；置信度量纲 G3 统一为 0-100）

| 用户问法（原文） | task_type | 置信度 |
|-----------------|-----------|--------|
| "设计第 6 章禽流感鉴别诊断" | `design-bloom` | 95 |
| "查一下 GB 19438 的现行版次" | `retrieval-standard` | 95 |
| "检索 H5N1 致病性最新文献" | `retrieval-pmid` | 90 |
| "写禽流感章节的骨架" | `write-skeleton` | 85 |
| "把 draft 充实一下，加证据标签" | `write-revise` | 85 |
| "审查 ch06 的结构" | `review-structure` | 90 |
| "核验所有 [实] 标签的 PMID/DOI" | `review-citation` | 95 |
| "校对这章，出校对后稿和修订记录" | `review-style` | 90 |
| "给这章打个五维质量分" | `review-score` | 90 |
| "校对并给这章打五维质量分" | `review-proofread-score` | 90 |
| "画一张疫区封锁的决策树" | `visual-spec` | 90 |
| "按 gaps.md 把缺口逐条补证据" | `gap-retrieval` | 90 |

> **v2.18.0 扩容（三可选增强成员实测样本）**：以下 10 条为可选增强成员扩容后新增路由的实测样本——
> 来源 = 三成员 MD 的「适用场景」原文问法 + W1 runbook 挂载点（★R1/★R2/★R3），非凭空构造。

| 用户问法（原文） | task_type | 置信度 |
|-----------------|-----------|--------|
| "这是专业教学标准，帮我把知识点条目解析出来" | `standards-parse` | 90 |
| "把 1+X 证书标准映射到各节" | `standards-parse` | 85 |
| "对照课程标准逐条核查这章覆盖情况" | `standards-audit` | 90 |
| "按 standards_checklist 做申报材料对齐核查" | `standards-audit` | 85 |
| "学生读这章会不会吃力，帮我试读一下" | `review-learner` | 90 |
| "从低学段新生视角过一遍可读性"（问法保留用户原话，实际受众档按 audience-profiles §0 枚举） | `review-learner` | 85 |
| "给这章出一套节末自测题" | `assessment-generate` | 90 |
| "按 Bloom 分布补齐章末思考题和岗位案例" | `assessment-generate` | 85 |
| "审一下题库里题面语言难度超没超受众" | `assessment-review` | 85 |
| "这批 1+X 对接题的考点等级对不对" | `assessment-review` | 85 |
| "题库里那道题答案错了" | `assessment-review` | 85 |

> **P0-3 W6 微改通道实测样本（§4 补 3 条）**：

| 用户问法（原文） | task_type | 置信度 |
|-----------------|-----------|--------|
| "draft 第 3 节有个数值句想定点改一下，出个 patch" | `write-patch` | 90 |
| "对刚提交的那个 patch 做一次微审" | `review-patch` | 90 |
| "这处小改动走 W6，先出微改提案" | `write-patch` | 85 |

> **路由优先级约束**：`write-patch`/`review-patch` 含「改」但**不进** `write-revise`
> ——「patch / 微改 / 定点 / 微审」是 W6 专属信号，命中即路由，不走整章充实；
> patch 不得直接进 draft（C-3 纪律）。

> **路由优先级约束（与 §2 Step1 触发词表一致）**：
> ① `standards-parse` vs `retrieval-standard`——「解析/条目/映射」= 傅（本地文档加工）；
> 「查/现行版次/最新版」= 粟（外网检索核验）；两者可同链先后（先粟核验真伪、再傅解析）。
> ② `review-learner` vs `review-style`/`review-depth`——「学生/受众/试读/读得懂/吃力/认知负荷」= 施；
> 「可读性」**须与受众词共现**（学生/受众/读者/新生/视角）才路由给施——否则被「文风可读性」（R4 风格意图）截胡（影子实现 63 用例实测）；
> 纯风格/深度词无受众词 = 严的既有轮次不变。
> ③ `assessment-generate` vs `review-score`——「出题/题库/自测卷/补题」= 秦；
> 「打分/五维/质量分」（对正文）= 严的 R5 不变。
> ④ `assessment-review` 对象是**题库**（`assessment/` 产物），与审正文的 R1-R5 区分——
> 问法含「题/题库/考点」+「审/核/错/有误/答案不对」→ assessment-review；
> 「答案错了/考点有误」若误路由 `assessment-generate`（非幂等增题 + 秦卷舒自审）将双违规，影子实现实测堵住。

> **离线 eval 基线**：20+ 用例命中率应 ≥ 80%（Apollo 类比：首过 20%→80%）。低于此基线即判定 router 需升级。

---

## 5. 与 dispatch 的接口

```json
{
  "agent_id": "smart-textbook-team-team-lead",
  "task_id": "{ch##}-{phase}-{round}",
  "phase": "{phase}",
  "status": "success",
  "confidence": 70,
  "deliverable_summary": "<任务一句话描述>",
  "type": "STATUS",
  "correlation_id": "{ch##}",
  "context_refs": ["相对 WORK_ROOT 的路径"],
  "state_patch": {"黑板增量": "..."},
  "ts": "ISO8601",
  "payload": {
    "direction": "downstream",
    "task_type": "review-citation",
    "routing_confidence": 92,
    "routing_signals": ["PMID", "核验"],
    "required_skills": ["citation-verify"],
    "input": {},
    "output_contract": {}
  }
}
```

> **G3 两处对齐（2026-10-31）**：
> ① `confidence` 量纲统一 **0-100**（与 harness §1 信封同源，旧 0-1 废弃）；
> ② `type` 不再写 `"TASK"`（不在 harness §1 枚举 `RESULT|BLOCK|ERROR|STATUS|NEED_INPUT` 内，
> 按自家「唯一 SSOT」裁决属非法值）——下行任务包用 `type: "STATUS"` +
> `payload.direction: "downstream"` 标识下行方向；机械对账按 §1 枚举校验即可放行。

---

## 6. 离线评估（test_router_eval）

每章 DELIVER 后跑 `tests/test_router_eval.py`：
- 20+ 路由器训练样本（§4）
- 计算命中率 = 正确分派数 / 总样本
- 输出基线报告 → `tests/test_router_eval.py`（路由器命中率评估实现；历史批次曾承诺独立基线报告，当前未生成，以本测试为准）

**门槛**：命中率 < 80% → 路由器需扩展（加更多训练样本或调整权重）。

**同步义务（evo-16 增补）**：`tests/test_router_eval.py` 的枚举表已改为**从本 skill §1 表格解析派生**（SSOT 消灭漂移）；但其 route() 影子实现的**分支关键词与优先级顺序**仍需与本 skill §1 输入信号/§3 fallback 同步演进——本 skill 调整路由语义（新增 task_type / 改关键词 / 改优先级）时，必须同轮更新该文件并在 §7 Changelog 记录。

---

## 8. 人在回路（派活前后与 ESC 升级的停机契约）

> 本节把 §2 Step 4 的 dispatch checklist（7 项）与 §3 的 ESC1–ESC4（4 条）落到「不满足时到底做什么」：
> 每项检查 = 一个停机点，每条升级 = 一个交回动作，逐条写明**停机动作 / 交付物 / 交回谁 / 用户可做的决定**。
> 阈值只有一处来源：§2 Step 2 的 0-100 量纲与 70 分线（总分 ≥ 70 直接 dispatch，< 70 走升级）——
> 它只决定「派活还是升级」，**不是放行依据**；红道动作永远人工（车道分级 SSOT = `references/decision-lanes.md`，本节不复述其定义）。

### 8.1 派活前 checklist → 动作绑定（§2 Step 4 全部 7 项）

| # | 检查项（§2 Step 4 原文） | 不满足时的停机动作 | 交付物（随停机一并给出） | 交回谁 | 用户可做的决定 |
|---|---|---|---|---|---|
| ① | task_type 已标注（写入 envelope `payload.task_type`） | 停下不 dispatch；回退 §2 Step 1 重判；判不出转 §3 ESC2 | 候选 task_type 清单 + 各候选的 §1 输入信号命中理由 + 置信度分（按 §2 Step 2 四项累加） | team-lead（判不出时交回用户） | ① 直接指定 task_type 派工 ② 要求先澄清再派 ③ 终止本任务 |
| ② | 责任成员当前 phase + blocking_open 已查（黑板查询） | 停下不 dispatch（查不到 ≠ 已查）；补查黑板后重判；确认阻塞转 §3 ESC3 | 黑板查询结果：责任成员当前 phase + blocking_open 列表 | team-lead（阻塞且无等价成员时按 ESC3 上报用户） | ① 等阻塞解除再派 ② 授权按 ESC3 换等价成员 ③ 指定降级 task_type |
| ③ | WORK_ROOT 已传入成员指令 | 停下不 dispatch；不猜路径，补齐 WORK_ROOT 后重派 | 成员指令草稿里的 WORK_ROOT 取值及其来源 | team-lead | ① 确认指向当前工作目录 ② 指定另一个工作目录 ③ 终止本任务 |
| ④ | context_refs 路径已给（≤500 token 内联） | 路径缺失 → 停下补路径；内联超 500 token → 停下改传路径（不整篇复制上游产出） | context_refs 清单（相对 WORK_ROOT 的路径）+ 内联 token 估算 | team-lead | ① 确认可给的上游产出范围 ② 追加上下文文件 ③ 缩减范围，只传必要路径 |
| ⑤ | 期望产出（输出契约）已声明 | 停下不 dispatch；契约与成员职责不符 → 回 §1 改判 task_type（错挂 review-* 或标 custom 的根因就是契约对不上） | 输出契约一行：产物路径 + 裁决形态（与 §1 该 task_type 的输出契约一致） | team-lead | ① 按 §1 契约原样派工 ② 要求额外产出（须先确认路径归属唯一） ③ 拆成两次派工 |
| ⑥ | 预期轮次 + 超时预算已声明 | 停下不 dispatch；取值一律从 `references/member-contracts.json` 该成员条目取（`timeout_budget_s` / `max_retry` / `on_partial` / `on_timeout`），不自造 | 轮次上限 + 超时秒数 + 超时后动作（该成员的 `on_timeout` 取值） | team-lead | ① 沿用契约默认预算 ② 放宽轮次/超时（自行承担预算） ③ 换更快的成员 |
| ⑦ | 成员必须加载的 skill 已声明（如 `citation-verify` 对 `review-citation`） | 停下不 dispatch；skill 名不在包内已声明清单 → 停下核对，不写不存在的 skill 名 | required_skills 列表（写入 envelope `payload.required_skills`） | team-lead | ① 保留必载 skill ② 改派不需要该 skill 的 task_type ③ 授权降级为不挂 skill 的自检 |

### 8.2 ESC1–ESC4 → 动作绑定

| 升级码（§3 触发条件原文） | 触发后做什么动作 | 附什么证据 | 交回谁 | 用户可做的决定 |
|---|---|---|---|---|
| ESC1 候选歧义（同一问法命中 ≥2 个 task_type） | 不 dispatch；team-lead 追加 1 问澄清（≤1 轮） | 命中候选清单（各候选 task_type + §1 输入信号命中点）+ 置信度分（<70，来自 §2 Step 2） | team-lead 发问 → 用户答 | ① 在候选中指定一个（给出 task_type 名） ② 追加第三候选，重新路由 ③ 终止本任务 |
| ESC2 未知任务（无任何命中） | 不 dispatch；team-lead 主动追加澄清询问用户 | 原始问法 + §2 Step 3 fallback 逐条比对结果（未命中任何 fallback 关键词） | 用户（team-lead 转达） | ① 用自己的话描述目标（team-lead 重跑 §2 Step 1–3） ② 指定自定义 task_type（标 `task_type_custom=true`，见 §1 扩展规则） ③ 放弃 |
| ESC3 成员当前阻塞（blocking_open 非空） | 按 §3 顺序处理：先换等价成员（等价判定 = 候选成员 `examines ⊇` 原成员 examines；来源优先：动态层已确认成员 > 生成新提案，新提案仍要过用户闸门）；无等价成员可换 → 不派工，记 `outcome=BLOCKED` | 原成员 blocking_open 列表 + 等价判定依据（examines 覆盖关系）+ 换人记账行（`interventions.md` 记 `{原成员, 新成员, 等价依据, 用户是否确认}`）；换人不重置打回计数（按 `correlation_id + 问题指纹` 跨成员累计） | team-lead（记账与 trace）；生成新提案时交回用户过闸门；无可换时上报用户 | ① 确认换人（写 `interventions.md` 的「用户是否确认」） ② 确认新提案并过用户闸门 ③ 维持原成员、排队等阻塞解除 |
| ESC4 跨 task_type 复合任务 | 拆为两个独立 task，按依赖串行或并行；禁止合并为一个 member call（违反职责边界） | 拆分后每个 task 的 task_type + 各自输出契约 + 依赖方向（谁先谁后） | team-lead（拆分与派工）；拆分需要新成员时交回用户过闸门 | ① 确认串行 ② 确认并行（须确认两分支产物路径归属不同） ③ 缩小范围只做其中一段 |

> ESC1/ESC2 的澄清轮次按 §3 口径消耗（≤1 轮）；定案后把该问法补进 §4 训练样本，由 `tests/test_router_eval.py` 评估（§6 门槛：命中率 ≥80%）。

### 8.3 交回链（谁在什么时候接住）

1. **默认交回 team-lead**：本节所有停机点的第一收件人是 team-lead（路由决策者）；只有需要改方向、改范围、改人手时才上交用户。
2. **每次停机在 trace 留一行**：`scripts/record_trace.py --work-root $WORK_ROOT --task-id {task_id} --task-type {task_type} --routing-conf {置信度} --notes "escalation_code=ESC<n>"`（`--notes` 是自由备注字段；`escalation_code` 取 §3 命名消歧注中的码）。
3. **裁决结果回写**：ESC3 换人写 `interventions.md`（编排者可写 `章节/{ch##}/review/interventions.md`，见 `references/path-ownership.md`）；其余按 §3 的澄清轮次消耗，不另立记录位。
4. **本节不改协议**：若停机暴露的是协议/判据缺陷（而非本次派活的问题），改协议走 `references/decision-lanes.md` 的进化规范与包内评审门（协议修订权在主理人 + 管家节点评审门，见 `skills/learn-protocol/SKILL.md`），不在本节就地改协议。

> 本节只补停机契约，未改路由语义（枚举 / 关键词 / 优先级均未动）⇒ `tests/test_router_eval.py` 的影子实现无需同步改写，§6 同步义务本轮不触发。

---

## 7. Changelog

- v1.5.0 [2026-12-06] P0-3 W6 微改通道惯例链收口：枚举 22→24，`write-patch`/`review-patch` 两个 task_type 版本登记；version 1.4.0 → 1.5.0（与 test-prompts.json skill_version 成对同步，满足 T6b）
- v1.0.0 [2026-09-18] 初版：12 task_type 枚举 + 4 步决策算法 + 置信度升级 + 离线 eval harness
- v1.3.0 [2026-11-05] ★G3：枚举 16→17，新增 `review-section`（节级审查，波次收口检查；<800 字跳过；判据=章级 R2 四维节子集，不新增判据源）；§1 补派工纪律五条
- v1.4.0 [2026-11-10] 新增「§8 人在回路」小节：把 §2 Step 4 dispatch checklist 与 §3 ESC1–ESC4 升级规则逐条绑定到「停机动作 / 交付物 / 交回谁 / 用户可做的决定」；version 1.3.0 → v1.4.0
- P0-3 [2026-12-05]（红道施工·版本号待惯例链统一升）：枚举 22→24，补 `write-patch`/`review-patch` W6 微改通道路由；§1 写死 C-3 保守默认（作者确认=红道、patch 必经 examiner 微审、不得直接进正文/跳过微审）；§3 fallback + §4 三条实测样本同步。契约锚：`references/member-contracts.json` 条件产物；门禁：`scripts/check_patch.py`。
