# CHANGELOG 历史 Unreleased 段归档

> 归档日期：2026-11-30（v2.20.3）。以下 6 段原为 CHANGELOG 中并存的 `[Unreleased]` 条目，
> 其描述的内容均已于 **v2.6.0 及之前版本**实现并发布（v2.6.0 正文即引用「B4 的节级拓扑波次」）。
> 为避免版本史被多个并存的 `[Unreleased]` 割裂，整体迁出至此，CHANGELOG 原位仅留一条指针。
> **原文照录，未做内容修改**（按 Keep a Changelog 追加式历史原则保留证据）。

## [Unreleased] — 2026-11-04 诊断批次 B4：节级并行与恢复（升级 B + 升级 E + 升级 F）

> 用户 2026-11-04 批准「按优先级与建议顺序执行」，B3 完成后放行 B4。
> 口径 SSOT = `skills/textbook-pipeline-workflow/SKILL.md` §节级并行与恢复协议；
> 立项依据 = `tb-writer/docs/smart-textbook-team-诊断与升级设计-2026-11-04.md` §3.2 升级 B/E/F、Q5/Q6。

### 升级 B：节级拓扑波次（`scripts/scheduler.py --mode sections`）

- `plan --mode sections --chapter ch##` 读 `chapter_design.md` §C.1 节依赖表，
  按 `strong-dep` 做 Kahn 拓扑分波：**波内并行、波间串行**。
- 并发度**复用章级 Q2 四级授权**（`--max-concurrency` > `STB_MAX_CONCURRENCY` >
  `STB_RATE_LIMIT` > 退化为串行），不另立默认值；`BRANCH_CAP` 仍生效。
- token 预算不足 ⇒ 该波次 `budget_degraded=true`、并发降为 1（**优雅退化，不截断执行**）。
- **不恒真放行**：有强依赖却标 `no-dep=yes`、引用表外节号、列错位、字数非正整数、
  成环 ⇒ 显式报错退出，**绝不静默当「无依赖」放行**。
- 章级 `plan`（默认 `--mode chapters`）行为**完全不变** ⇒ B4 可独立回滚。

### 升级 E：缺失节恢复协议（`scripts/assemble_sections.py`）

- 拼接时发现设计节序里的节号无文件 ⇒ 不再只 exit 1 终止，查上次成功的
  `章节/{ch##}/拼接清单.json` 判定该节**曾否成功落盘**：
  - `RECOVERABLE`：清单含该节（文件后来丢失）⇒ 可复用上次 spawn 文案重派；
  - `NEVER_PRODUCED`：清单无该节 ⇒ 按成员契约 `on_partial=BLOCK` 重派。
- 报告落 `运行态/section_recovery_{ch##}.json`；两种分类都写合规 `BLOCK` trace（纳入 `retry_rate`）。
- `拼接清单.json` 损坏必须显式记 `baseline_status=corrupt`，**不得静默当「从未产出」**
  （否则会误重派已交付内容、造成版本漂移）。
- **脚本只报不 spawn**：重派是主理人的编排权（与 B3 裁决门同一纪律）。
- 退出码：`0` 成功 ｜ `1` 节级自查未过 ｜ `2` 输入缺失 ｜ `3 RECOVERY_REQUIRED`。
  `--no-trace` 仅供 CI/离线排查，常态必须写 trace。

### 升级 F：跨章术语依赖图（`scripts/check_cross_chapter.py` 第 7 项）

- 每章 `draft.md` frontmatter 声明 `exports`（本章新定义术语）与
  `imports: [{term, from}]`（用到的外章术语）；`from` 是依赖图的边，**必填**。
- 机械判据：下游 `imports` 项必须出现在上游 `exports` 且上游**当前版本**仍有该条目；
  来源章不存在 / 缺 `from` / 上游已删改术语 ⇒ `FAIL`。
- 未声明 `exports/imports` 的章记 `WARN`（渐进接入，不阻塞）——存量章节可分章补声明。
- 新增 `--affected-from ch##`：按静态 `imports` 反向边做 BFS 闭包，
  **只重跑受影响下游章**，不全量重扫。
- 第 7 项是**追加**，既有 6 项（术语/数据矛盾/重复/难度递进/字数分配/图号连续）不变；
  JSON 输出新增 `term_dependency` 摘要（含 `affected_chapters` 闭包）。

### 流程结构变更（相位枚举不变）

- 节级波次、恢复分类、依赖图都是**既有相位内的机制**，不是新相位：
  `progress.py PHASE_ORDER` 仍 23 相位，`check_phase_consistency.py` 的
  `EXPECTED_PHASES` 契约快照**不改** ⇒ 续跑顺序、相位时延桶、门禁基线全部不受影响。
- `references/path-ownership.md` v1.6.0 新增 1 条路径（27→28），
  并给出 §1.4 并行前置检查结论：同波次各节写 `sections/{节号}.md`（路径互不相同）⇒ 允许并行；
  `draft.md` 在节级模式下由 `assemble_sections.py` 拼接产出，**禁止并行 writer 各写整章稿**。
- 文档同步：`textbook-pipeline-workflow/SKILL.md` v1.4.0（新增节级并行与恢复协议章节）、
  `agent-harness-protocol/SKILL.md` v1.7.0（新增 §6.5.5 + 3 条交接检查项）、
  `didactic-architect.md` v2.2.0（新增 §C.1 节依赖标注）、
  `subject-writer.md` v2.1.0（新增节级并行生产章节 + 契约扩展）、
  `smart-textbook-team-team-lead.md` v2.3.0（PRODUCE 改节级规划 + LEARN 消费跨章信号）、
  `skills/book-orchestration/SKILL.md`（新增 §6 全书层节级调度与联动）、
  `references/chapter-structure.md` v1.2.0（新增 §3.2 节依赖表）、
  `references/path-ownership.md` v1.6.0、`README.md`（主理人体积 25.4KB→26.9KB）。

### 回归（B4 批次独立）

- `tests/test_scheduler_sections.py` **22 例全绿**｜`tests/test_assemble_recovery.py` **11 例全绿**｜
  `tests/test_cross_chapter_deps.py` **12 例全绿**——合计 **45 例**，均含反向例
  （条件翻转时结果随之改变），证明断言非恒真。
- 全量：`pytest 250 passed`｜静态契约 `280/280 = 1.000`｜router `47/47 = 1.000`｜
  manifest `33/33`｜doc-consistency `11 passed`｜相位一致 `23 相位 / 30 md / 383 字面量 / 0 不一致`。
- 踩坑（继承自 B3，本次复核确认）：`bash grep` 对中文/长文件漏检（`grep -n "版本"` 在
  path-ownership 上返回空，实际文件正常）⇒ 本批次一律用结构化检索工具核对，
  不以 bash grep 空结果下结论。

---


## [Unreleased] — 2026-11-04 诊断批次 B3：搭接并行（升级 A + 升级 C）

> 用户 2026-11-04 批准「放行 B3」，并确认**并行裁决权归主理人**。
> 口径 SSOT = `skills/textbook-pipeline-workflow/SKILL.md` §搭接并行协议；
> 立项依据 = `tb-writer/docs/smart-textbook-team-诊断与升级设计-2026-11-04.md` §3.2 升级 A/C、Q2。

### 新增执行体 `scripts/parallel_gate.py`（只报决策、不 spawn 成员）

1. `anchor`：知识块共享锚「只增不改」——v1 的 `block_id` 一个不删、字段签名逐字不变，
   允许新增块；报告落 `baseline_ids` 供**门禁 2 永远按 v1 判覆盖**。
2. `visual-drift`：R1 结构冻结稿 vs R2/R3 返修稿逐号比对图表位，
   变更率 **>0.5 严格大于** ⇒ `FALLBACK_SERIAL`；新增图位不计入分子。
   回退时经 `record_trace.py` 写合规 `STATUS` 行（带 `phase`/`start`），
   并产出 `learn_signal`（`parallel_fallback` + `metric_evidence`）接上 learn_v2 回路。
3. 退出码统一：`0` 判定通过 / `1` 判定不通过（决策码，非故障）/ `2` 输入错误 / `3` trace 写失败。
   **不得恒真放行**：无锚区块、空锚、列错位、同一文件自比对、冻结稿无图位一律 `exit 2`。
4. 图表位正则直接 import `check_manuscript.RE_FIGURE_SLOT`（唯一 SSOT，不复制第二份）；
   测试 T_B3_21 断言同源防漂移。

### 流程结构变更（相位枚举不变）

- `SPECIFY-refine` / `VISUALIZE-spec` / `VISUALIZE-final` 是**子阶段标签，不是新相位**：
  `progress.py PHASE_ORDER` 仍 23 相位，`check_phase_consistency.py` 的
  `EXPECTED_PHASES` 契约快照**不改** ⇒ 续跑顺序、相位时延桶、门禁基线全部不受影响，B3 可独立回滚。
- 结构冻结点❄ = `VERIFY-R1 pass`：`chapter-structure.md` v1.1.0 §3.1 定义；
  R1 判据与 80 分红线不变，只是把「结构稳定性」变成可判定时点。
- 两份只读冻结快照 `chapter_design_v1.md` / `draft_r1_frozen.md` 由主理人 cp 一次后禁改；
  `references/path-ownership.md` v1.5.0 新增 4 条路径（23→27），
  并给出 §1.4 并行前置检查结论：refine↔RETRIEVE、spec↔R2/R3 两组归属不同 ⇒ 允许并行。
- 文档同步：`textbook-pipeline-workflow/SKILL.md` v1.3.0（新增协议章节 + 2 张 Mermaid）、
  `agent-harness-protocol/SKILL.md` §6.5.4、`didactic-architect.md` v2.1.0、
  `visual-instructional-designer.md` v2.1.0、`smart-textbook-team-team-lead.md` v2.2.0、
  `references/chapter-structure.md` v1.1.0、`references/path-ownership.md` v1.5.0、
  `README.md`（主理人体积 19.4KB→25.4KB、router 45/45→47/47）。

### 回归（B3 批次独立）

- `tests/test_parallel_gate.py` **25 例全绿**，含 5 组反向例（删块补回翻绿 / 改块改回翻绿 /
  调高阈值翻绿 / 新增图位不越界 / 正常路径不写 trace），证明断言非恒真。
- 全量：`pytest 205 passed`｜静态契约 `280/280 = 1.000`｜router `47/47 = 1.000`｜
  manifest `33/33`｜doc-consistency `6/6`｜相位一致 `23 相位 / 30 md / 375 字面量 / 0 不一致`。
- 踩坑：新增文档写 `progress.py update --phase …` 漏 `--work-root` 触发 F34a
  （静态契约一度 279/280）⇒ 三处补成完整可执行命令后恢复 280/280。
  **纪律：文档里的命令必须能直接跑，判据会逐行查。**

---


## [Unreleased] — 2026-11-04 系统性诊断批次：P0 观测补齐 + P0 执行体落地 + P2 文档一致性

> 由 2026-11-04 对本包的四维度系统诊断产出。诊断主结论：**协议完备 + 仪表失灵**
> ——设计层（13 态流水线 / 契约 / 门禁）远超实现层（观测指标失真 / 规范无执行体）。
> 本批次按「先补观测 → 再落执行体 → 最后修文档」三步走，每步都有正负双向验证。

### P0-1 观测补齐：trace 口径撕裂修复（真实样本驱动）

- **最严重缺陷（真实运行样本暴露）**：写端 `record_trace.py` 实际写 `--outcome SUCCESS`，
  读端 `compute_metrics.py` 硬比较 `== 'OK'` → 真实 4 个**全部成功**的任务被算成
  **分派命中率 0.000**。修复后实测 **4/4 = 1.000**。
- **新建 `scripts/trace_schema.py`（字段与取值 SSOT）**：`TRACE_FIELDS`（25 字段）+
  `OUTCOME_VALUES` + `OUTCOME_ALIASES`（SUCCESS/PASS/DONE → OK 等）+ `normalize_outcome()` +
  `is_success()`。写端与读端**共同 import** → 字段名/取值枚举不再双写。
- **双向防御**：写端 `normalize_outcome()` 归一 + 未知值告警保留；读端 `is_success()`
  归一后比较 → 历史脏数据也能被正确计入（不只修新数据）。
- **相位级时延从「数学上不可计算」变为可计算**：trace 新增 `phase` / `start` 三字段，
  `ts` 改毫秒精度；`compute_metrics.py` 新增 `latency_by_phase` / `latency_tasks`
  指标组（优先 `duration_ms`，缺失时用 `start→ts` 兜底；无 phase 的历史行不计入）。
- **坏行计数**：`load_traces()` 不再静默丢弃坏行，返回坏行数并进指标 → 分母偏小不再不可观测。
- **blocking 口径统一**：改按**任务**口径（原按 trace 行口径，文档口径是总任务），
  行口径保留为参考列（`blocking_row_total` / `blocking_row_pct`）。
- **返工率不可计算时必告警**：保留 `review-` 判据，但数据不足时输出
  「⚠ 不可计算（不是「无返工」，是数据不足）」+ 缺 `task_type` 标注的行数。
- **新建 `tests/test_core_scripts.py`**（38 项）固化上述全部口径，任何回归 CI 立刻红。

### P0-2 执行体落地：把 harness 文档条款下沉为可执行脚本

> 此前 harness §1/§2/§3/§4 的关键条款**只有散文，没有可执行体**——「E2 超时」
> 「连续 E3 熔断」「信封必填校验」「预算削减优先级」全靠人读文档自觉执行。
> 本批次把四条款各落一个脚本 + 退出码判据。

- **新建 `scripts/watchdog.py`**（E2 超时执行体）：三独立通道——心跳文件 / 产物 mtime（零侵入兜底）/
  进程存活。退出码 0 ALIVE / 1 DEAD / 2 UNKNOWN / 3 参数错误。
  **三通道全盲时返回 UNKNOWN 而非误判 DEAD**（UNKNOWN 优先于误杀原则）；
  **不自动 kill**（破坏性操作须显式调用）。
- **新建 `scripts/validate_envelope.py`**（M3/M4 执行体）：6 必填缺失 → **exit 2 拒收**；
  8 扩展缺失仅 WARN；取值域校验（`type` / `status` / `confidence ∈ [0,100]`）非法判 ERROR。
- **新建 `scripts/e3_window.py`**（M5 熔断执行体）：窗口 3 / E3 阈值 2，
  不同 `correlation_id` 章节隔离计数。退出码 0 CLOSED / 1 OPEN / 3 参数错误。
- **新建 `scripts/budget_guard.py`**（H4 预算执行体）：phase 软上限 + 章节硬上限 150K；
  达 80% 触发降级；P0-P4 削减优先级（**RETRIEVE 明确标注禁止削减**）；
  无 phase 归属的 token 计入 `unknown_phase_tokens` 并告警，不静默吞掉。
- **新建 `tests/test_exec_agents.py`**（32 项）：四个执行体的正负双向回归。
- **harness SKILL.md 同步 7 处**：§1.1 信封校验执行体 / §2 相位级 token 守护 /
  §3.0 E2 超时执行体 / §4 窗口计数执行体 / §6 trace 示例补三字段 + 字段 SSOT /
  §6.1 写入协议 / §6.2 指标表补「相位级时延」「坏行计数」+ 新增「口径裁决记录」表。

### P2 文档一致性：6 处漂移修复 + 新建防漂移门禁

> 这一类漂移**不让流水线报错，也永远无人报警**——CI 里没有任何一条断言守着它们。

- **`.svg` 双归属冲突**（`references/path-ownership.md`）：修复前 `{图号}.mmd/.svg` 归 designer
  而 `{图号}.png/.svg` 归 team-lead → **同一个 `{图号}.svg` 两个写者**，
  并行安全条款「路径表唯一归属」直接失效。
  依据 `build_manuscript.py` 真实写入行为裁定：`write_source_assets()` 把 md 的 ```svg
  代码块落盘为 `{图号}.svg`（`ext = "mmd" if kind == "mermaid" else "svg"`），写者是**编排者**；
  且 `rasterize()` 对 `kind == "svg"` 直接 `a["png"] = a["src"]`（矢量直嵌 docx，不经 mmdc）
  → `.svg` 不是栅格化产物。故拆为 `.mmd` 归 designer / `.svg` 归 team-lead。
- **恢复 `.pdf` 归属**：修复前以「PDF 产出属虚构职责（B-12）」删掉 `.pdf` 归属，
  但 `skills/scientific-figure` §①cell4 明确要求导出 `{图号}.pdf`，CI「数据图执行级门禁」
  也断言 `fig.savefig('1-1.pdf')` 真实产出 → `.pdf` **确有实现**，删除归属导致该路径无主
  （谁写都算越界）。现归 designer（与 `.ipynb` 同源，由 notebook 导出）。
- **`.png` 显式标注为双写者**并新增 §1.5 仲裁规则：数据图归 notebook 产物
  （`rasterize()` 轨道B 先于 mmdc，不二次栅格化）；概念图归 mmdc 栅格化产物；
  两侧不得同时写同一 `{图号}.png`。
- **task_type 计数漂移**：`team-lead.md` 写「12 类」而 `task-router` §1 实为 **15 类** → 改 15。
- **置信度量纲撕裂**：`team-lead.md` 写「<0.7」而量纲已是 **0-100** → 改「<70」；
  同源残留 `task-router/SKILL.md` §3 标题、`harness/SKILL.md` §6 checklist 一并对齐。
- **编号与格式**：`subject-writer.md` 两个「6.」→「6./7.」；`quality-examiner.md` `.- R1` → `- R1`。
- **两份 `plugin.json` description** 写「13-type routing」→ 改 15-type；
  **README** 写「13 类 task_type / R1-R4 升级规则 / 40 用例」→ 改「15 类 / ESC1-ESC4 / 45 用例」
  （实测 `test_router_eval.py` → 45/45 = 1.000）。
- **新建 `scripts/check_doc_consistency.py`**（6 条判据）：D1 计数一致（从 router §1 **实解析**，
  不硬编码）/ D2 量纲一致 / D3 编号连续 / D4 列表标记 / D5 归属唯一 / D6 无无主路径。
  **正负双向已验证**：真实包 6/6 绿；注入 6 个**修复前的真实病灶形态**后逐条拦下。
- **新建 `tests/test_doc_consistency.py`**（11 项）固化门禁本身——
  防「判据写坏了 → 永远绿灯」这种比没有门禁更糟的失效。
- **接入 CI**（`.github/workflows/harness-gate.yml`）：新增「文档一致性门禁」步。

### 本批次验证结果

| 门禁 | 结果 |
|---|---|
| `pytest tests/` | **81 passed**（原 70 + 新增 11） |
| `check_phase_consistency.py` | PASS 23 相位 / 30 个 .md / 284 处字面量 / 0 不一致 |
| `check_doc_consistency.py` | 6/6 通过（负向 6/6 拦下） |
| `check_domain_neutral.py` | FAIL 0 / WARN 0 |
| `test_smart_textbook_team.py` | score **1.000**（280 项 / 0 失败） |
| `test_manifest_sync.py` | 31 项 / 0 失败 |
| `test_router_eval.py` | 45/45 = 1.000 |
| 真实样本 `compute_metrics.py` | 分派命中率 **4/4 = 1.000**（修复前 0.000） |


## [Unreleased] — 2026-11-04 系统性诊断批次：P1 执行体落地（并行调度 / 成员契约 / 拆分-合并 / 并发度观测）

> P0 批次解决「仪表失灵」，P1 批次解决「**规范无执行体**」。
> 诊断中确认的三处空转条款：**并行度怎么定**（Q2 动态授权）、
> **成员只写了一半怎么判**（M2 部分落盘）、**单章超上下文怎么拆怎么合**（Q3）。
> 本批次按「一条款一执行体 + 退出码即判定」落地，与 P0 同构。

### P1-1 并行调度执行体（`scripts/scheduler.py`，Q2）

- **新建 `scripts/scheduler.py`**：读 `运行态/book-spec.md` + `章节/_book/chapter-map.md` +
  `运行态/progress.md`，输出本批可并行章节与并发上限。
- **并发度动态决定，不写死（Q2 授权落地）**：优先级
  `--max-concurrency` > `STB_MAX_CONCURRENCY` > `STB_RATE_LIMIT` >
  **都没有 → 退化为 1（保守串行）+ 明确告警**。最终并发数另受
  可并行章节数与协议分支硬上限 `BRANCH_CAP` 约束。
  **写死并发数等于把动态策略固化成静态假设**，故禁止。
- **依赖判定看「最远相位」而非「有无该章」**：依赖章只走到 `PRODUCE` 时下游**不得**释放
  （负例固化：`test_scheduler_partial_dependency_not_released`）。
- **退出码与文档对齐**：修正 `book-spec` 缺失原返回 1、文档规定 2 的漂移 → 改为 2。

### P1-2 成员契约执行体 + 三级写者证据分级（`scripts/contract_check.py`）

- **新建 `scripts/contract_check.py`** + **契约 SSOT `references/member-contracts.json`**
  （6 成员 `must_produce` / `must_not_write`）。
- **越界检测三级证据分级**（M2 病灶：此前只防「越界写」，不管「该写的没写」→ 缺项被判合格）：
  - **L1 静态**：契约 `must_not_write` × `references/path-ownership.md`。
    自有 `must_produce` 落在禁写族内 = **硬矛盾**（`CONTRACT_CONFLICT`，阻断）；
    族内只拥有部分路径（如 team-lead 拥有 `review/interventions.md` 但整族禁写）= **软重叠**（仅提示，非矛盾）。
  - **L2 自报**：trace.jsonl 里该成员自报的**路径型** artifacts。
  - **L3 内嵌**：产物文件头部自述写者（如 `> 撰写：subject-writer`）。
  - 三级均无证据 → 只记 `suspected`（**提示，不阻断**）——**UNKNOWN 优先于误杀**。
- **三个实现要点（真实运行样本踩坑，非推断）**：
  - **实例 ID 归一**：trace 的 `from` 是实例 ID（`subject-writer-1`/`-2`/`didactic-architect-3`），
    必须剥离尾部 `-N` 才可比对规范角色（首版按规范角色比对 → 全员漏检）。
  - **路径型 artifact 筛选**：artifacts 混有中文描述文本（「情境策略」「DESIGN-SPEC」，
    15 条中 7 条为空数组），必须按扩展名/斜杠过滤，否则路径匹配假阳性。
  - **绝对/相对路径归一**：真实 trace 同时存在绝对路径与 `.textbook-review/...` 相对路径；
    用 `re.sub(r'^\./', '', a)` 而非 `lstrip('./')`（后者会砍掉 `.textbook-review` 的点）。
- **越界优先于产物齐备**：判定顺序「越界 → 齐备」；越界产物从 `present` 移除并计入 `missing`
  ——越界产出视同未产出（契约三原则②）。
- **退出码**：0 PASS / 1 PARTIAL / 2 MISSING / 3 OUT_OF_SCOPE_WRITE / 4 输入缺失或 CONTRACT_CONFLICT。

### P1-3 拆分-合并链路（`scripts/merge_sections.py`，Q3）

- **新建 `scripts/merge_sections.py`**：兑现 Q3 授权原文
  「单章 token 不受限；如果超过单次 AI 的上下文限度，则拆分分别执行完成后再合并
  检查和校队/润色修改，确保上下文连贯和衔接」——拆为三动作，**③ 是硬性的**。
- **与既有 `assemble_sections.py` 分工**：前者 = 节级自查 + 拼接 + 拼接清单（**节内视角**）；
  本脚本 = 合并后衔接检查 + 整章必检清单（**章间视角**）。
  节与节之间的衔接问题（术语漂移 / 图位冲突 / 数据口径打架 / 拼接感）**只有整章视角才看得出来**。
- **合并后必检清单 C1-C6**（落盘 `章节/{ch##}/合并检查清单.json`，含 `downstream_phase=VERIFY-R3`）：
  C1 节序连续性 / C2 节号唯一性 / C3 术语一致性 / C4 图表位连续性 /
  C5 数据标签完整性 / C6 章节过渡（前五项阻断，C6 提示）。
  清单记录 `downstream_phase` → **不通过不得直接进 ASSEMBLE**，必须先走检查/校对/润色。
- **C3 的两级判据（关键教训）**：
  **L1 权威源优先**（术语表三级查找，命中即阻断）；**L2 启发式仅在术语表完全缺失时启用**，
  明确标注「非权威」+ 提示级。
  早期版本在**权威源存在时另造启发式** → 19 个候选里 19 个是噪声（误报率 95%），
  反而把真阳性 `「禽病防治」(×2) vs「禽病防冶」(×1)` 一起淹掉。
  改用权威源后噪声 20 → 1（仅 C6 过渡提示），真阳性保留。
- **n-gram 滑窗抽取 + 最小独立单元降噪**：贪婪 `[一-龥]{2,6}` 会把「禽病防冶」整段切掉 →
  必须滑窗 n-gram；中文无词边界，「前后不接汉字」判独立会滤掉真阳性 →
  改用**最小独立单元**；「配项也须跨节」门槛会把真阳性一起滤掉（漂移错写本就在少数节）→
  改用**覆盖度门槛**（主项覆盖节数 > 配项覆盖节数）。

### P1-4 并发度观测指标（`compute_metrics.py`）

- **新增 `avg_concurrency`（时间加权平均并发度）**：任务视为区间 `[start, start+duration_ms]`，
  扫描线求「同时在跑任务数」的时间加权平均。**用时间加权而非峰值**——峰值会高估真实并行水平。
- **退化区间排除**：真实运行实测 `start == ts` 且 `duration_ms=0`（**未记录任务起始时刻**，
  是真实运行侧的既有缺陷）→ 此时不构成任何时间区间，**排除而非兜底造 1ms 伪区间**
  （否则会虚构出 ≈0.0 的并发）。无任何可判定区间时输出
  `⚠ 不可计算（不是「并发为 0」，是数据不足）`。
- **不设门槛（Q1/Q2）**：Q1 明确无时长限制、Q2 明确并行度动态决定 →
  **固定阈值等于把动态策略写死**。本项仅作瓶颈定位用。

### P1 批次测试与 CI

- **新建 `tests/test_scheduler.py`**（**29 用例**：scheduler 8 + contract 8 + merge 9 + 并发度 4）：
  正负双向验证，负例注入的是**修复前真实存在的病灶形态**（依赖章部分完成被误判为已满足、
  他人合法产物被误判越界、术语滑窗噪声、图位重复、节号跳号、数据标签缺失），
  不是编造的假想问题。
  fixture 用 `tempfile.mkdtemp` 自定义实现——**pytest `tmp_path` 在 OneDrive 沙箱失效**。
- **接入 CI**（`.github/workflows/harness-gate.yml`）：新增「P1 批次门禁」步。

### P1 批次文档同步

- `references/path-ownership.md` → v1.4.0：登记 `章节/{ch##}/合并检查清单.json`
  （归编排者，与 `拼接清单.json` 同责）；覆盖路径数 22 → 23。
- `skills/agent-harness-protocol/SKILL.md` → v1.6.0：新增 **§6.5 P1 三件执行体**
  （并行调度 / 成员契约 + 三级写者证据分级 / 拆分-合并链路 + C1-C6）、
  §6.2 指标表增「平均并发度」行及口径说明、§7 交接检查表增 3 条 P1 项。
- 修复 `scripts/merge_sections.py` 文档字符串中的字符损坏（`拼<?>清单` → `拼接清单`）；
  全包 U+FFFD 扫描确认无残留。
- 修正 harness SKILL.md §6.2 标题漂移：「5 项关键指标」→ **「关键指标计算」**
  （P0 批次补入相位级时延/坏行计数后实际已达 7 项，本批再补并发度 → 8 项；
  标题写死数字必然随批次漂移，故改为不带数字）。

### P1 批次验证结果

| 项 | 结果 |
|---|---|
| `pytest tests/test_scheduler.py` | **29 passed** |
| `check_doc_consistency.py` | **6/6 通过**（D1-D6） |
| `check_phase_consistency.py` | PASS 23 相位 / 30 个 .md / 288 处字面量 / 0 不一致 |
| `contract_check.py` 越界（trace 自报，实例 ID `subject-writer-1`） | EXIT=3 |
| `contract_check.py` 越界（L3 内嵌声明） | EXIT=3 |
| `contract_check.py` 他人合法产物存在 | EXIT=0（无误杀） |
| `contract_check.py` 注入契约矛盾 | EXIT=4（只报硬矛盾，软重叠仅提示） |
| `merge_sections.py` 三节合规 | EXIT=0（清单落盘，`downstream=VERIFY-R3`） |
| `merge_sections.py` 图位重复 / 节号跳号 / 缺标签 / 术语表禁用写法 | EXIT=1 |
| `merge_sections.py` 无 `sections/` | EXIT=2 |
| `compute_metrics.py` 并行 / 串行 / 退化区间 | avg=2.5 peak=3 / avg=1.0 peak=1 / avg=None + note |
| CI YAML 解析 | OK（`harness-gate` 单 job，P1 步已插入） |



## [Unreleased] — 批次 B1/B2/B3/B4/B5/B6：状态机归一（ADR-04）+ 反幻觉加固（ADR-03）+ 判据学科化（ADR-02）+ 硬门槛落盘（ADR-05）+ 全书层（ADR-01）+ 横切验收口径（GATE2 §6）

> GATE2 变更单 B1–B6 全部闭合。单章流程行为语义除判据口径加固（更严）外不变；
> 全书层与硬门槛为纯增量（4.14 缺文件 N/A）。

### 学段受众 profile 化（#71，2026-11-01 批次 2）

- **终审整改 D-01（P3 报告 §5，2026-11-01 同日闭合）**：`progress.py init/book init`
  补 audience 四档枚举断言（`validate_audience`，判据 Q2 机械执行体）——非法值
  exit 2 并提示合法枚举与 SSOT 位置、**不落盘**；空值放行（回落语义归 SSOT §0，
  本层不静默替默认值）。此前「小学生」等任意值 EXIT=0 落盘，examiner R1 的
  blocking 声明无机械反查（声明↔行为解耦）。CI「4.14 硬门槛」步追加 Q2 探针
  （非法拦 / 四档落盘 / 空值放行），步数不变。

- **新建 `references/audience-profiles.md`（唯一新文件，学段判据表 SSOT）**：四档
  （枚举四值见该文件 §0，学科中立措辞不在本条复述）× 五列判据（句长锚点/案例密度/
  公式纪律/结构裁剪/术语铺垫）；audience 未声明 → 回落默认档且**须在 issues 显式
  声明**（禁止静默回落，与 profile 缺失回落同纪律）；五维评分与 80 分红线任何档
  不豁免。
- **判据 Q1（学段中立，机械）**：`check_domain_neutral.py` 新增学段常量词表段
  （`check_audience_terms`：HARD 执行体词 → FAIL / SOFT 举例措辞 → WARN）；
  学段词扫 **md 正文**（学段画像病灶在通用行文，与学科词只扫代码块不同）；
  豁免 `references/audience-profiles.md`（SSOT 本体）与 `references/profiles/`。
  FAIL 计数并入既有出口（学科 HARD + 学段 HARD + 硬路径）。
- **判据 Q2（audience 枚举合法，LLM 执行层）**：examiner R1 校验 chapter_design
  frontmatter `audience:` ∈ audience-profiles §0 枚举；didactic-architect 输出契约
  补 frontmatter 必含 `audience:` 声明。不新增脚本（与既有门禁 1 同层）。
- **五处写死段改挂 SSOT**（不改 `vocational-edu-adapter` role_id——kebab-case
  稳定标识，保 draft frontmatter 兼容）：subject-writer 学段适配表达改按档逐列执行；
  visual-instructional-designer 认知负荷判据挂表；quality-examiner R2 学段维
  「经验式检查」→「按 SSOT 对应档逐列检查」+ R1 判据 Q2；role-assembly §1/§2/§3/§7
  判据基准与 role_name 挂表；chapter-structure §5 裁剪细则收敛为引用
  audience-profiles §1（本节只留口径引用）。
- **测试与 CI**：静态契约 +3 计分项（F41a–F41c：SSOT 结构 / 学段中立门禁实跑 /
  五处执行挂点），277 → **280**；CI「学科中立性门禁」步扩学段词探针（回潮必须拦 +
  SSOT 豁免自证）+ audience-profiles 三节结构断言（与三 profile 断言同段）。

### 评审申诉通道（#70，2026-11-01 批次 1）

- **零新脚本、零新信封字段**：申诉载体 = 既有 RESULT 信封 `issues` 带
  `APPEAL:<问题指纹>` + `context_refs` 附新证据位置；仅针对单项 blocking 提出
  （correlation_id 级全量重审仍走既有返修循环）。
- **判据 A1（新证据可判定）**：主理人 diff 申诉 `context_refs` vs 原 blocking 审查
  报告 evidence 清单，差集非空才受理；A1 属 LLM 编排层（与介入协议同层），不进
  check_manuscript。
- **判据 A2（申诉 ≤1 次）**：复用 `record_trace.py --reject-key`，键前缀
  `appeal|<correlation_id>|<指纹>`；`progress.py rejects` 对 `appeal|` 前缀键显示
  「申诉已用（该指纹禁再申诉）」。**appeal| 键与介入协议语义隔离**——介入阈值只认
  无前缀打回键（record_trace 触发分支按前缀跳过 + rejects 的 INTERVENTION 判定排除
  appeal 键，双向隔离；risk §5.5 负向断言入 CI）。
- **主理人三步裁决**：① A1/A2 校验不过 → 不受理（trace 记 appeal_denied，不计打回
  计数）；② 受理 → 派 examiner 只核新证据本身、不重开全轮（结论三选一：维持/撤销/
  部分撤销）；③ 成立 → `progress.py resolve` 撤销 blocking + trace 记 appeal_granted；
  不成立 → 维持原判 + 原指纹 reject-key 累加（与介入协议自然衔接）。
- **契约同步**：harness §0「判定冲突」行下补申诉流程段；subject-writer「SendMessage
  回传」补申诉信封通道（禁止正文口头申诉、抗辩不豁免返修时限）；quality-examiner
  补申诉复核职责（核心能力 6）。
- **测试与 CI**：静态契约 +4 计分项（F40a–F40d：声明存在性 / appeal 键隔离 / 两端
  契约 / CI 探针在场），273 → **277**；CI +1 步「申诉通道冒烟」（appeal 键两次写 →
  申诉已用显示 + INTERVENTION=0；block→resolve 撤销闭环；A1 不受理无键增量；对照
  组无前缀键照常触发介入），CI 18 → **19 步**。

### 横切验收口径（GATE2 §6，批次 B6）

- **M1 · 破坏样本 15/15 判据族**：CI 步骤「门禁4负向实验扩容」为 4.0–4.14 每族构造
  最小破坏样本（frontmatter 缺项/标题跳级/图位缺题注/悬空引用/文献断号/docx 坏 zip/
  图未栅格化/字数偏离/习题断号/无思政标记/数据图无 notebook/禁用写法/溯源表缺失/
  孤立修订标记/R5 总分不达标），断言 --strict exit≠0（4.9 存在性为 advisory 级，
  按设计断言「被标记」不阻断）。负向覆盖 4/14 族 → **15/15**（含 B4 新增 4.14）。
- **M2 · 原场景不退化**：元规则入 CONTRIBUTING（修 A 必须同时交 ① A 的新负向用例
  ② 修复前拦住过的东西修复后仍被拦住的回归用例）；M1 基线前置「破坏样本前先证明
  基线绿」即该规则的执行体。
- **M3 · 声明与行为解耦校验**：新增 `scripts/check_declaration.py`——文档「由 X 拦截/
  由 Y 生成」三模式反查（判据号→r.add 实现行 / 脚本能力词→工件词表可反查 /
  --flag→argparse 注册），查不到 → WARN 进技术债清单。首跑揪出 5 条真债并全部处置：
  **B-12 PDF 虚构职责**（path-ownership.md:41 声明 .pdf 产出、脚本无 PDF 代码 →
  对齐 D-11 口径改 PNG/SVG）、`build_chapter.py` 两处幽灵脚本引用（勘误措辞改写）、
  `--skip-skill-preload` flag 无实现（补进 assemble_spawn_prompt.py shim 包私有增量：
  注入降级指令，联邦 core 零改动）。终态 **TECH_DEBT=0**（93 条声明全反查）。
- 静态契约 269 → **273 计分项**（F39a–F39d 4 项横切守护），1.000 全绿；CI 步骤 17 → **18**。

### 硬门槛落盘（ADR-05，批次 B4）

- **R5 评分机械化**：新增 `scripts/score_quality.py`——五维得分（`--dim 名称=得分`）+
  逐维证据位置（`--evidence`）进脚本，加权/红线/权重和判定机械落盘 `运行态/r5-score.json`；
  rubric SSOT = `chapter-structure.md §2` 五维表（`--rubric` 可换六维 profile）。
- **判据 4.14 R5 硬门槛**（check_manuscript）：`r5-score.json` 存在时——total≥80 ∧
  total==Σ(维度×权重)/100（**独立重算防手改**）∧ 权重和==100（**防伪造权重**）∧
  每维 ≥1 证据位置 ∧ 缺省五维下权重与 rubric 一致（4.14f）；不存在 → N/A 不阻塞
  （可先上线观察一月再转 FAIL）。判据表（manuscript-delivery §4）同步补 4.14 行。
- **打回计数机械化**：`record_trace.py --reject-key "<correlation_id>|<问题指纹>"` 累加
  `运行态/reject-counts.json`，计数 ≥2 **自动触发介入协议**（打印 INTERVENTION_TRIGGERED）；
  `progress.py rejects` 可视入口。介入触发从「人工判 2 轮」改为脚本值。
- **trace 字段补齐**：`confidence` / `gate_verdict`（JSON 化 pass-fail 清单）/ `issues` /
  `root_cause`（A/B/C/D）4 新字段；`--from-envelope` 5 → **19 字段全解析**
  （ENVELOPE_FIELDS_PARSED=n/19，解析结果整体落 trace `envelope` 子对象——消除
  「trace 与信封两张皮」A-09/A-26）。
- **预算可行化四件套**（harness §2/§3.1）：硬上限 80K→**150K**（A-17：单 spawn 底噪
  19–29K × 6 ≥114K，80K 算术不可满足）；`tokens_per_phase` 4 态 → **全 13 相位**；
  黑板模板补 `budget.cuts` 键（A-24：规范要求了模板里不存在的键）；新增
  **`--skip-skill-preload` 降级档**（预算 ≥80% 跳过非关键 skill 预加载——原降级策略
  无可执行削减项，超限后无法回落到线内）。
- **R5 联动**：quality-examiner R5 改「**必须跑 score_quality.py**（脚本为主、LLM 为辅），
  禁止手写 r5-score.json 绕过脚本」（v2.1.0）。
- **附带清偿 B5 登记技术债**：build_manuscript 单章 PAGE 域改 `OxmlElement` 权威写法
  且不套吞错 except——旧 `add_fldChar` 调用 AttributeError 被静默吞掉，单章 docx
  页码域从未真正写入（F38g 守护：`run._r.add_fldChar` 调用绝迹）。
- **CI 修复（B5e 待确认点实证）**：「书稿交付链冒烟」夹具 2 处裸 `[实]` 被 B2 的
  4.12d 拦截（FAIL 1，实测确认）——补 `（PMID:38960123）` 锚后 FAIL 0 / PASS 25。
  新增 CI 步骤「4.14 硬门槛正负双向」：正向（score_quality 产出+4.14 放行+N/A 放行）
  + 四负向（total=79 拦 / 权重和≠100 拦 / 证据缺失拦 / 手改 total 拦）+ 打回计数
  （2 次触发介入）+ 信封 19/19，与 GATE2 量化标准逐条对齐。
- 静态契约 261 → **269 计分项**（F38a–F38h 8 项硬门槛守护），1.000 全绿。

### 全书层（ADR-01，批次 B5）

- **双层状态机**：`progress.py` `PHASE_ORDER` 扩为 23 相位（5 个 `BOOK_*` 全书相位 +
  18 个章域相位）；新增 `book init`（book-spec.md + 「Progress · 全书」段，幂等、章清单
  不符 exit 2 防串书）、`book-status`（全书进度矩阵）。单章 WORK_ROOT 行为零破坏：
  同一 WORK_ROOT 仅在「做过 book init」时允许多章，否则保留原 exit 2 硬失败。
- **新增 `scripts/check_book.py`**（全书门禁 5.1–5.5）：5.1 章清单完整 + 各章净字数和
  vs 总预算 ≤5%；5.2 每章知识域 + chapter-map 依赖序无环（DFS 三色判环，BOOK_SPEC
  未执行 N/A）；5.3 逐章复用 `check_manuscript --strict`（判据共源，不另立判据）；
  5.4 复用跨章六项（check_cross_chapter）；5.5 合稿 docx 可开（非 BadZipFile）+
  docx media 数 == 各章唯一图位对之和 + 字数达标（口径锚定各章交付 md 之和——合稿
  直数因删章级/增全书参考文献节必然漂移，装机实证）。
- **新增 `scripts/build_book.py`**（全书装配器）：各章交付 md + book-spec →
  `{教材名}_合稿.md` + `{教材名}.docx`。图号/表号按全书出现顺序重排（题注/图位/
  交叉引用同一映射，key=(章序,前缀,序) 三元组——(前缀,序) 二元组会让各章「图 1-1」
  撞成同一张）；参考文献跨章按条目串去重合并 + 全书重编号；单 pandoc 调用
  （`--toc` → TOC 域、单 sectPr → 页码连续不分节重启）；版式常量复用 build_manuscript
  TYPESET。**修复附带发现**：python-docx 的 `CT_R` 无 `add_fldChar` 方法——单章
  postprocess 的 PAGE 域写入一直在 AttributeError 后被静默吞掉；合稿版改用
  `OxmlElement` 手工构造域且不吞错。
- **新增 skill `skills/book-orchestration/SKILL.md`**（全书流程 SSOT）：BOOK_* 相位
  表 / 命令链 / book-spec 语义 / 5.1–5.5 判据表 / 与单章接缝。
- **跨章检查 3 → 6 项**（`check_cross_chapter.py`）：新增 ④难度递进（Bloom 单调不减）、
  ⑤字数分配（各章 vs 预算 ±10%）、⑥图号/表号章内连续性；术语一致性改读 profile §5.1
  五列表（ADR-02 口径），`--terms` 参数删除。
- **文档同步**：team-lead 新增 W5 全书工作流；harness §2 黑板 schema 加 `book` 段、
  §6.3 加全书续跑判定（23 相位）；manuscript-delivery 新增 §5.3 全书装配 + v1.2.0。
- **清单/安装器同步**：两份 plugin.json + marketplace.json + install.sh（3 处循环 +
  declared 集合）+ install.ps1（3 处循环）+ README（10 个 skill、261 计分项）全部登记
  book-orchestration——M7/M9a/M10b/M12d/M13a/M13c 六道清单门禁从红转绿。
- **CI 第 17 步「三章成书端到端」**：book init → 逐章 assemble → check_book --strict
  （正向 exit 0）→ build_book（合稿四要素断言：可开 / TOC 域 / 单节页码 / 参考文献去重
  合并）+ 三个负向（删 frontmatter → 5.3 拦、术语两写法 → 5.4 拦、字数偏离 15% →
  5.1 拦），与 GATE2 量化标准逐条对齐。
- 静态契约 258 → **261 计分项**（3 项清单断言），1.000 全绿。

### 反幻觉加固（ADR-03，批次 B2）

- **4.12d 逐处锚定**（修「空集恒真」）：每个 `[实]` 后 120 字符窗口内必须有可检索锚
  （PMID/DOI/ISBN/中文权威源/本地源三形态 `[[笔记]]`、`本地:路径#锚`、`ima:{kb}:{doc}`），
  裸 `[实]` FAIL（旧口径集合差为空恒 PASS，C-35 实测伪造合规结论）。
- **4.13a 逐处配对 + 显式声明**（修「全局单侧放行」）：每个 insertion 须满足
  同段配对 deletion（±200 字符）/ `[整段新增]` 标签 / 「新增章节」区锚定之一；
  `n_ins == n_del` 的计数巧合不再放行。
- `RE_SOURCE_ANCHOR` 收窄：「法」单字后缀误放行「7 日龄法氏囊病」，改 `《…法》` 书名号
  锚定并补「条例/规程」。
- H9N2 真实稿回归：FAIL 0（无误杀）；CI 负向⑤⑥⑦落地。

### 判据层学科化（ADR-02，批次 B3）

- **五项判据执行体下沉 profile**（§5.1 术语表五列 / §5.2 章节八要素 / §6 审查基准 /
  §7 数值触发词）：三 profile（veterinary/computer-science/law）齐备；veterinary §5.2
  八要素自 chapter-structure.md §1 逐字搬迁（兽医行为零退化）。
- **术语表三级查找**：`{WORK_ROOT}/学科标准/术语表.md` > profile §5.1 >
  `terminology-table.example.md`（包级单例降级为示例模板，改名保留历史）。
- **新增 `scripts/check_domain_neutral.py`**：学科常量词回潮通用层 → FAIL（HARD 执行体
  词 / SOFT 机构法规词 WARN）；`.py` 用 `ast` 识别 docstring（行级三引号开关曾把
  self_test 夹具误当代码——假阳性根因）；`.md` 只扫代码块。
- **新增 `scripts/_profile_loader.py`**（共享加载器）：`read_discipline` /
  `load_section7` / `load_term_table` 三脚本共源，消灭「同一概念多处定义」。
- CS 端到端：「人工智能（AI）」4.11 PASS（兽医域 AI 才是禁用）；「资产负债率 68.4%」
  无标签 3.1 报缺（旧写死 11 个兽医指标，非兽医学科恒绿）。
- CI 新增学科中立性门禁（正负双向）+ CS 教材章端到端。

### 状态机归一（ADR-04，批次 B1）

- **PHASE_ORDER 唯一权威归一**：僵尸态 `VERIFY-R4`/`VERIFY-R5` → `PROOFREAD-R4`/`PROOFREAD-R5`
  （R4/R5 属 PROOFREAD 态，旧名全包 0 处写入）；`PRODUCE`/`VERIFY`/`PROOFREAD` 粗粒度
  别名修正（`VERIFY` → `VERIFY-R3`）；四方文档（progress / pipeline / harness / team-lead）
  统一为「唯一权威 = PHASE_ORDER，业务视图只引用不复述枚举」。
- **相位字面量机械门禁**：新增 `scripts/check_phase_consistency.py`（A/B/C 三层自检：
  契约快照逐项且顺序比对 / 别名目标合法 / 废弃名不复活）；238 处相位字面量扫描
  **0 不一致**；CI 新增「相位一致性门禁」步（快失败位）。
- **LegacyPhaseError + `migrate`**：旧相位名写入报错并提示新名（exit 2）；
  `progress.py migrate` 一次性迁移旧运行态；续跑演练负向（`VERIFY-R4` 写入被拦）通过。
- **N-2 路径清理**：用户级插件安装根绝对路径硬编码 → 0 命中（`EXPERT_DIR` 显式解析优先，
  双宿主安装根兜底）。
- 静态契约 257 → **258 计分项**，1.000 全绿；行为语义零变化（执行顺序/门禁触发/审查
  轮次归属逐项不变）。


## [Unreleased]

### Planned
- Enable IMA OpenAPI for citation verification (currently static + offline)
- Add CHANGELOG note for A+B integration findings (see `tb-writer/docs/2026-09-10-ab-integrated-integration-report.md`)
- Hook system for member-to-member injection detection (harness §1.1 enhancement)

---

