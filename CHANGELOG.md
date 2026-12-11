# Changelog

All notable changes to **smart-textbook-team** are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.23.0] — 2026-12-11 ★v2.22.2 审计整改全量实施（P0-1~P2-4，5 批次）

> 本轮按《诊断与重构方案》把 14 项审计发现**全部落地**：P0 基座止血 5 项、
> P1 契约/黑板/派单闭环 5 项、P2 Schema/规范/双轨收口 4 项，外加验收期实测
> 暴露的 3 类判据自身缺陷。
> 总病灶一句话：**协议层定义了状态义务，但没有机械执行体去校验义务是否被履行**。
> 本轮为每一条义务补上执行体、SSOT 与负向护栏。

### Added

- **P0-1｜标签语法 SSOT（`scripts/_label_syntax.py`，447 行）**
  标签语法与可检索锚的唯一定义源。此前 6 个消费方各自手抄正则，
  同一语法在不同脚本里判定不一致（真实稿 `[实：PMID:…]` 在主形态下命中 0 处）。
  6 个消费方全部改为 import SSOT。
- **P0-2｜路由量纲一致性与 schema 版本化**
  - `record_trace.py`：`0 < confidence ≤ 1` 自动 ×100 并标 `confidence_scaled: true`
    （此前 8/8 历史 trace 写 0.85–0.95，与 router §2 声明的 0-100 量纲相反
    ⇒ 路由准确率不可计算）；
  - `protocol_eval.py` 新增 `routing-scale-consistency` 组件；
  - `trace_schema.py` 补齐 29 字段（`estimated`/`timing_degraded`/`reasoning_chain`/
    `divergence` 等写端会写、SSOT 不认的列）。
- **P1-3｜黑板脚本化推进与对账**
  - `scripts/_blackboard.py`（316 行）：`ARTIFACT_KEYS` 固定六个键名
    （`design`/`retrieval`/`draft`/`review`/`figures`/`assessment`），版本进值不进键
    （此前 `draft` → `draft_r1` 漂移使黑板不可机读）；`patch_blackboard()`
    **先落盘 diff 再写黑板**；原子写；
  - `scripts/blackboard_reconcile.py`（347 行）：对账 tokens / gates / phase 三面，
    任一不一致即 exit 1（fail-closed）；
  - `scripts/init_chapter.py`（156 行）：章节初始化，消除「主理人手工补建黑板」；
  - `scripts/record_trace.py` 新增 `--blackboard-patch`。
- **P1-4｜治成员静默退出**
  - `assemble_spawn_prompt.py` 任务包尾部强制注入「开工三件套（3 步内先落盘骨架）」
    （实测：历史 spawn 产物命中数 0 → 重新生成命中 3）；
  - `scripts/silent_exit_detector.py`（220 行）+ E1 重试模板固化；
  - `quality-examiner` 首轮 `timeout_budget_s` 收紧为 300s + T+90s 产物存在性检测。
- **P1-5｜advisory 强制消费**
  - `scripts/_advisories.py`（204 行）：`review/advisories.jsonl` 台账；
  - `scripts/check_advisory_disposition.py`（156 行）：下一轮派单前强制检查
    未处置 advisory（按 `:` 取前缀归一化 `action`，避免 `已派:gap-retrieval` 误判）；
  - `record_trace.py` 新增 `--advisory-disposition`。
- **P2-2｜LEARN 候补池路径与命名规范化**
  - `scripts/check_candidate_pool.py`（190 行）：C1.1 目录名 / C1.2 文件名模板 /
    C1.3 `chapter:` 字段一致三项判据；C1.3 **独立检查**（不依赖 C1.2 命中，
    否则不合规文件名被 `continue` 跳过 ⇒ 缺字段的 yaml 被判「一致」假绿）；
    章节归属合法值 `ch##` 或 `self-evo`；
  - `scripts/migrate_candidate_pool.py`（276 行）：一次性历史迁移，默认 dry-run，
    单趟执行（补字段 → 改名落规范目录），避免「先搬目录再按旧路径找源文件」的
    半迁移；
  - `stt.py gate --phase learn` 接线；`learn-protocol/SKILL.md` 补模板校验条款。
- **P2-3｜引用核验 md ⇄ json 双轨统一**
  - `verify_citations_r7.py` 新增 `from-md` 真子命令（argv 分派，不破坏既有形态）：
    消费 `r3_verification_log.md` 产出统一 `r7_result.json`（**保持 list 契约**，
    下游 `compute_metrics` / `build_manuscript` 零改动）+ `r7_summary.json`
    （聚合统计 sidecar，不污染 list 形态）；
  - 表格隔离：只解析**表头含「结论」或「结果」**的 md 表格，避免把
    「PMID | 检索产物位置 | 一致性」误当核验结论表。
- **P2-4｜需求澄清协议扩到全部成员**
  - `references/clarification-protocol.md`（93 行）：5 项输入 SSOT
    （教材名与学段 / 教学时数 / 字数目标 / 知识域清单 / 读者已有基础）+
    跳过规则 + `NEED_INPUT` 出口；
  - `scripts/_clarification.py`（187 行）：判定 SSOT，占位符（`TBD`/`待定`/`<...>`/
    `按常规`）一律判未给出；
  - `stt.py spawn`：缺项 ⇒ 向**临时副本**注入 NEED_INPUT 条款（原任务包不动，
    临时文件用后即删）；
  - 9 个成员 MD 各加统一澄清前置条款；修正 `team-lead` 双漂移
    （frontmatter 5→8 成员；职责表四轮→五轮审查）。
- **`scripts/_draft_paths.py`（70 行）｜版本化稿名解析唯一 SSOT**
  最终验收实测暴露：`verify_citations_r7.py` / `build_manuscript.py` /
  `assemble_sections.py` 三处各自硬编码 `章节/{ch}/draft.md`，而协议规定
  PRODUCE-R2 的真实产物名是 `draft_R2.md` ⇒ V3 装配失败、V4 exit 2
  ⇒ 三个脚本对「真实产出是哪一稿」给出不同答案。统一走 SSOT
  （优先 `draft.md`，否则取 `draft_R*.md` 最大版本号）。

### Fixed

- **P0-3｜门禁 3.3 的 G3.4a/c 对真实稿恒 FAIL**
  `check_gate_produce.py` 原判「每个图位都有对应图题注」——而图题注由
  `visual-instructional-designer` 产于 VISUALIZE 相位，PRODUCE 稿天然只有
  `[图 8-1：…]` 图表位 ⇒ 整章模式下恒 FAIL，`stt.py gate --phase produce`
  对真实稿 exit 1。改为判「图表位与习题位**编号连续 + 格式合法**」。
  同步修正 `NAMES` 判据名硬编码冲突。实测 V2：exit 1 → **exit 0**。
- **P0-4｜门禁 4 对「尚未发生的交付态缺项」判 FAIL**
  `check_manuscript.py` 新增 `--phase`：归属相位晚于当前相位的 FAIL 自动降级
  为 WARN（detail 前缀「早跑豁免：」），区分「真缺陷」与「还没到那一步」。
  连带：4.11 术语禁用词加英文对照豁免；4.12b 允许标识符存在于溯源表**或**
  参考文献节任一即 PASS；装配脚本自动生成 `## 参考文献` 节与校稿结论。
  实测 V3：FAIL 11 / WARN 5 / PASS 8 → **FAIL 3 / WARN 3 / PASS 23**。
- **P0-5｜G3.1a 数据标签判据 4 处误报**
  `find_untagged_data_lines` 排除图表位行、Markdown 表格行及 `_META_SECTION`
  元信息段；判据名动态渲染；`veterinary.md` 补 §7 `trigger_whitelist`。
  实测 V5：5 行命中（4 误报）→ **0 行**。
- **P1-1｜`contract_check.py` 向历史 trace 写观测行（诊断工具污染取证底稿）**
  默认只写 stdout，显式 `--emit-trace` 才落盘；新增 `--read-only`；
  检测到 `.omc/e2e-*` 或 `学习/候补/` 特征时拒绝写入并告警。
  实测 V7：多次运行后历史 trace 行数 **3/4/1 完全不变**。
- **P1-2｜契约 `must_produce` 与真实产出路径冲突**
  `member-contracts.json` 增 `must_produce_patterns`（如 `章节/{ch}/draft_R*.md`）；
  校验升级为「文件存在 + `trace.artifacts` 声明 + `from` 匹配」三项齐备
  （缺②③判「疑似」不 PASS）；补齐 `team-lead` 的 `must_produce`。
  实测 V6：MISSING exit 2 → **PASS**。
- **R7 判据自身三处假阳性/假阴性**（最终验收对真实工作区实测暴露，
  证据 PMID 29911151 / PMC6003064）：
  - ① `entities_in()` 返回 `(zh, zh+en)`——中文实体混入「英文实词」列表，
    调用方用 `len(w) >= 5` 过滤 ⇒ **只含中文实体的主张恒判主题错配**。
    改为三返回值 `(zh, en_words, all_terms)`，主题判定分层
    （核心实体 → 中文实体 → 英文实词）；
  - ② `num_hit()` 字面量比对，`76.80` vs `76.8` 尾零差异即漏检。
    增 `_num_variants()` 尾零归一（只改书写形式，不改有效数字）；
  - ③ 区间分隔符集 `[~～\-—至]` 既不含 U+2013「–」也不含英文 `to`/`and`/`or`
    ⇒ 文献原文 "ranged from 76.80 to 84.41%" 两端数值全漏检。
    抽 `_RANGE_SEP_ALT` SSOT，`NUM_RE`/`NUM_TIGHT`/`num_hit` 三处共用；
    补「区间首项不挂单位」的匹配形态。
  实测 V4：0 锚点「无事可核」→ 8 支持/1 错配 → **9 锚点 / 9 支持**。
- **F35a 静态契约判据假阳性 + 假绿**
  原实现只扫 `.md` **正文里的字面量**，不扫真实目录名 ⇒ ① 规范文档写
  「禁止 `学习/le候补/`」被判为残留（假阳性）；② 真实残留目录「不出现」
  时也能全绿（假绿）。改为两段式：① 目录扫描（真实目录名含 `le候补` ⇒
  直接 FAIL，不可豁免）；② 正文扫描收窄为「仅残留目录内的 `.md` 才判 FAIL」。

### Changed

- **`compute_metrics.py` 版本化产物语义对齐**
  原稿只认 `draft.md` ⇒ 真实产物 `draft_R2.md` 的整章产物质量恒 N/A。
  改为优先 `draft.md`、否则取最大版本号，渲染层补「（稿 draft_R2.md）」审计标注；
  同时接入 trace 读端版本化（schema 版本分布 + 量纲口径告警）。
- **`trace_schema.py` 读端版本化（P2-1）**
  `SCHEMA_VERSION = 2`；新增 `ensure_trace_fields()` / `schema_version_of()` /
  `iter_trace_records()`。**数值型字段不补齐**（保持键缺席）——补齐填 `None`
  会让下游 `t.get(key, 0)` 拿到 `None`（键已存在 ⇒ 默认值失效）
  ⇒ `None + None` 抛 TypeError ⇒ `compute_metrics` 直接崩。
  其余字段补 `None`（`.get(key)` 返回 `None` ⇒「字段缺失」可区分）。
- `stt.py` 新增 `gate --phase learn`、`spawn` 前置 5 项输入检查。
- 清理 `trace_schema.py` 中 `SCHEMA_V1` / `schema_version_of` 的重复定义
  （后者静默覆盖前者，任一份被单独修改都会产生「看起来生效其实被覆盖」的幽灵行为）。

### Verification

- `tests/run_all.py`：16 机械门禁全 PASS + 静态契约 **330/330（1.000）** +
  pytest **1017 passed / 3 skipped**（v2.22.2 基线 156 → +861）
- **V1** 量纲一致性 `routing-scale-consistency` 8/8 不合规 → **7/7 + 8/8 合规**
- **V2** `stt.py gate --phase produce` exit 1 → **exit 0**（G3 全 PASS）
- **V3** `check_manuscript --strict` FAIL 11 → **FAIL 3**（余 3 项属 VISUALIZE
  相位产物缺失，真实稿从未跑到该相位，非判据缺陷）
- **V4** R7 0 锚点 → **9 锚点 / 9 支持**
- **V5** G3.1a 命中 5 行（4 误报）→ **0 行**
- **V6** 契约核对 MISSING exit 2 → **PASS**
- **V7** 历史 trace 行数 **3/4/1 不变**（零污染）
- **V8** spawn 产物「先落盘骨架」0 → **3**
- **V9** 净字数 **1213** 保持
- **V10** 引用核验通过 **1.000**（原 N/A）
- **V11** router eval **66/66** 保持
- **V12** protocol eval **42/42**（原 38/38，新增组件用例）
- **V13** `blackboard_reconcile` 对 e2e-before 报出 tokens 差 **-56300**、
  gates 未推进、phase 漂移（与方案负例基线一致）
- **V14** 全量 pytest **1017 passed / 3 skipped**
- 原始取证目录零污染：trace **4/3/1 行**、sha256 三项与基线逐字节一致、
  `review/` 无 `r7_result.json`、`学习/` 6 个原始候补文件保留

### Notes

- 负控制纪律（PK-TEST-01）在本轮被实测教训加固两条：
  ① **必须断言命中具体判据/关键词**，不能只看 FAIL——否则「探针跑挂了」
     会被当成「判据正确拦住」；
  ② **必须整块摘除并复原修复前的完整代码链**，不是改一个条件
     （只把 `elif zh:` 改成 `elif False:` 会落到空分支、`theme_ok` 保持初始
     `True` ⇒ 仍判「支持」⇒ 假负控制）。

## [2.22.2] — 2026-12-09 ★R-01/R-02 运行态状态文件损坏 fail-closed

> 本轮闭环两项**运行期安全闸失效**缺陷。共性病灶：两个执行体各自手抄了一份读端，
> 把「文件存在但读不出/非法 JSON」与「文件不存在」一起压成 `{}`——这是本仓
> F3 已在四个门禁脚本上修过、但**漏掉了运行态执行体**的同型假绿。

### Fixed

- **R-01｜`scripts/e3_window.py` 熔断状态文件损坏 ⇒ 安全闸静默失效**
  - `_load()`（`运行态/e3-window.json`）与 `_load_state()`（`运行态/e3-state.json`）
    原先均为 `except (json.JSONDecodeError, OSError): return {}`，且**未捕获
    `UnicodeDecodeError`** ⇒ 坏字节时抛裸 Python 栈，退出码 **1**。
  - 危害一（安全）：静默 `return {}` ⇒ 熔断计数归零 ⇒ **熔断器在最需要的场景
    （状态异常）静默失效**，零留痕。
  - 危害二（可区分性）：rc=1 在本脚本语义是 `OPEN（熔断生效）` ⇒ 编排者会把
    「熔断器自己坏了」误读成「熔断了」，去找用户处置，实际故障点完全不同。
  - 危害三（形状）：JSON **合法但顶层是 list**（或窗口记录不是 dict）⇒ 下游
    `.get()` 抛 `AttributeError` ⇒ 裸栈 + rc=1 ⇒ 同样与 `OPEN` 撞车。
  - 修复：两处读端改走 `_common.read_json()` 三态契约（读端 SSOT）——
    文件不存在 ⇒ `{}`（合法缺席）；存在但读不出/非法 JSON/顶层或条目形状不符
    ⇒ 抛 `ReadError`，由 `main()` 转为 **exit 3（判据未执行）+ 中文诊断**
    （含文件路径与失败类型）。四个入口（`record` / `probe` / `status` /
    `list_all`）统一走该路径。
  - 附带修正读序：`list_all()` 原先在 `if not data` 早退**之后**才读状态文件
    ⇒ 「窗口合法缺席 + 状态文件损坏」会打出 `NO_WINDOWS + exit 0`（损坏被
    伪装成「没有窗口」）。现两个运行态真相都在早退之前读完。

- **R-02｜`scripts/watchdog.py` 任务句柄文件损坏 ⇒ 僵死进程漏杀**
  - `_load_handles()`（`运行态/task-handles.json`）同款手抄读端。
  - 危害：`kill_task` 是僵死进程的**唯一终止路径**，句柄读不出 ⇒ 走
    `NO_PID={task_id}` 分支（exit 2，打印「未登记 pid」）⇒ **「文件坏了」被
    伪装成「没登记过」** ⇒ 编排者据此以为无进程需杀 ⇒ 漏杀且零留痕。
  - 同款形状危害：顶层是 list / 条目不是 dict ⇒ `.get()` 抛 `AttributeError`
    ⇒ 裸栈 + rc=1，而 rc=1 在本脚本是 `DEAD（确认已死）` ⇒ 处置动作完全相反。
  - 修复：读端改走 `_common.read_json()` 三态契约；坏字节 ⇒ **exit 3 +
    中文诊断**（含路径与失败类型），五个入口（`register_task` / `heartbeat` /
    判存活 / `kill_task` / `list_tasks`）统一。exit 3 与既有语义严格分层：
    不落 exit 2（`UNKNOWN` 会被读成「无需干预」⇒ 同样漏杀）、不落 exit 1
    （`DEAD` 是「确认已死」的语义）。

### Changed

- **`scripts/_common.py` 新增 `read_json()`**（读端 SSOT 扩展）：把「读不出」
  「JSON 非法」「顶层类型不符 `expect`」三类失败统一升级为 `ReadError`，
  绝不降级成空对象。与既有 `read_text()` 同款三态契约（`str` / `None` /
  抛 `ReadError`），供运行态状态文件读端复用。
- 两个脚本的模块 docstring 补写 exit 3 的**两类含义**（参数错 vs 状态文件损坏）
  及各自的判据处置口径——避免调用方把 exit 3 一律当成「参数写错了」。
- `scripts/watchdog.py` 新增 `sys.path` 注入 + `_common` 导入（此前该脚本
  **完全没有** `_common` 依赖，是读端口径分裂的源头之一）。
- **`tests/test_read_endpoints.py` 静态守护 scope 扩容**：`e3_window.py` 与
  `watchdog.py` 此前属「分期债务」不在 scope 内（裸读数未计），现纳入
  `READ_ENDPOINT_SCOPE` ⇒ 静态判据禁止这两个脚本回退到手抄读端，防止
  本轮修复被将来改动悄悄撤销。

### Verified

- **负向回归用例 27 条**（新建 `tests/test_runtime_state_failclosed.py`，
  为 R-01/R-02 负向用例的**唯一权威源**）：
  - 覆盖三处读端各自的坏字节（非法 JSON / 非 UTF-8 字节 / 路径是目录）×
    全部相关入口（e3_window 四入口、watchdog 五入口，含「判存活」这个
    无 flag 的默认动作）；
  - 覆盖**形状损坏**：顶层是 list、窗口记录不是 dict、句柄条目不是 dict、
    状态条目不是 dict；
  - 断言**退出码 3 + 中文诊断 + 诊断含路径与失败类型**；
  - 断言**不得出现 `NO_WINDOWS` / `NO_TASKS` / `NO_PID` / `STATE=` /
    `VERDICT=`**（合法缺席与判定结果的专属输出）；
  - 断言**不得抛裸 Python 栈**（`Traceback` 不在 stderr）；
  - 正向不回归：熔断照常触发（连续 2 次 E3 ⇒ exit 1 `STATE=OPEN`）、
    合法缺席仍走 `NO_TASKS` / `NO_WINDOWS` + exit 0。
- **负控制自证**（PK-TEST-01 铁律，两种手段并行）：
  - **生产码就地改坏 → 逐字节还原**（主理人执行）：负控制 1 改坏 `_load`
    ⇒ 2 条立红；负控制 2 改坏 `_load_handles` ⇒ 3 条立红；每轮均 sha256
    比对确认还原后复绿；
  - **沙箱副本负控制固化进测试**（`TestNegativeControlIsNotVacuous`，
    D1–D5）：把旧式手抄读端注入 `scripts/` 的**整目录副本**（单文件副本会
    因兄弟模块解析不到而行为漂移），用**与正例同一套断言函数**跑它 ⇒ 必须
    立红；D5 断言负控制跑完后**生产代码逐字节未变**（不靠 try/finally 还原
    生产资产——本仓历史教训：进程被 SIGTERM 时 finally 不执行，破坏样本会
    永久留在生产资产）。
- 全量 pytest：**752 passed / 3 skipped**（基线 725 ⇒ +27）；
  `tests/run_all.py --fast` **16 机械门禁全绿**；`pyflakes` 零告警；
  `py_compile` 通过；`git diff --check` 干净。

### Compatibility

- **无破坏性变更**：正常路径（文件不存在 / 合法 JSON / 合法形状）行为
  **逐字节不变**，既有 725 条用例零改动通过；仅「文件存在但读不出/形状不对」
  这一此前无覆盖的场景由「静默降级 / 裸栈」改为「exit 3 + 诊断」。
- 依赖不变（零新增第三方依赖）；`_common.py` 的新增只做**加法**
  （新增 `read_json()` 与 `import json`），既有 `read_text()` / `guard_cli()`
  / `log()` 行为与签名均未改动。
- **无 skill 升版**：本轮未触及 `skills/*/SKILL.md` 正文 ⇒ 不触发 T6b 漂移对。

## [2.22.1] — 2026-12-08 ★C-03 三门禁执行点接线 + T-02 元护栏加固

> 本轮闭环 2026-12-08 全库审计的 C-03（高）与 T-02 两项。核心病灶是本仓记载过的
> 「脚本存在≠生效」老病——v2.22.0 新增的三个门禁只出现在 pytest 里，CI / run_all /
> stt 三条生产链路零执行点，脚本写得再对也不会在真实流程里被调用。

### Fixed

- **C-03 三门禁生产接线（高）**：`check_access_status.py`（AS-0～AS-4）/
  `check_patch.py`（P3.6-1～5）/ `term_table_diff.py`（TT-1～TT-4）此前零生产执行点。
  现接入三条链路：
  - **CI**（`harness-gate.yml`）：各增 1 个正负双向 step（CI 34→37 步）。每个 step
    **不只断言 rc**——正例逐条断言判据 id 全 PASS，负例断言命中判据 id **且**命中
    诊断串，输入缺失断言 rc=2 且有中文诊断，防 argparse 用法错误凑出假 rc=2
    （M-1/M-2/M-3 元护栏要求）。
  - **run_all**（`tests/run_all.py`）：STEPS 13→17 项（机械门禁 13→16 条），夹具
    运行期 tempfile 生成（沿用「不入库固定样例」纪律）。
  - **stt CLI**（`scripts/stt.py`）：新增 `gate --phase governance` 门禁组。**非
    13 态流水线新增相位**（W6「不新增相位」纪律不变），三条判据用 `_merge_rc`
    串联**不短路**——前一条红了右侧仍执行（NEW-03 教训：禁 `rc = rc or _run(...)`）。
    缺任一必填输入 ⇒ rc=2 + 中文诊断，不静默跳过任何门禁。
- **T-02 元护栏加固**：三个新门禁纳入 `tests/test_negative_controls.py` 的
  `PRODUCTION_PREDICATES`（守卫与被守卫共用同一生产谓词，不复制判定逻辑）；
  manifest 扩至 72 夹具（58 红 / 14 绿，新增 28 条含真实病灶：正文 `[实·A1]`
  升报但溯源表仍 A4、GBK 坏字节伪装 UTF-8 等）。
- **提交期陷阱堵口**：新夹具曾以 `git add -N`（intent-to-add）入库，index 记空 blob
  `e69de29` 而工作树有内容——只 commit 当前 index 会让夹具**空内容入库**，CI 干净
  检出后夹具全空，复现 v2.21.0「本地绿 / CI 红」。已实体化 70 个夹具
  （唯一保留的空 blob 是 `patch_missing/.gitkeep`，本就应为空的目录占位）。

### Changed

- 声明计数同步：CI 34→37 步（workflow 头注 + README）、本地机械门禁 13→16 条
  （`count_run_all_steps` 实测 16，与运行时 print 同源）、`test_doc_consistency`
  的 D8 计数断言 34/13/14→37/16/17（D8 负向例仍用 17 作反例，口径未漂）。

### Verified

- 主理人独立复验：`run_all --fast` 17 步全绿 / **pytest 725 passed 3 skipped**
  （exit 0，118.60s）/ `pyflakes` 0 告警 / `py_compile` OK / `git diff --check` 干净 /
  `package_release --check` rc=0（334 文件）/ 负控制 75 passed。
- 三门禁 9 向负证主理人逐条实测：正例 rc=0 且判据全 PASS、负例 rc=1 且命中判据 id
  + 诊断串、缺输入 rc=2 且有中文诊断——与 CI step 断言串逐字吻合。
- 不短路实证：`test_stt_gate_governance_access_fail_still_runs_other_two` 断言
  AS-1 红了之后 patch 与术语判据**仍被执行**。

### Compatibility

- **无 skill 版本变更**（本轮未改任何 `skills/*/SKILL.md`）⇒ 不触发 T6b
  skill_version 漂移对，三个 skill 的 frontmatter 与用例集版本保持不动。
- `stt gate --phase governance` 是新增 CLI 门禁组，既有六个相位行为不变；
  `stt env` 输出新增三行脚本存在性诊断（安装态裁剪时可提前发现缺失）。

## [2.22.0] — 2026-12-06 ★红道功能闭环：NEW-02 口径对齐 + P0-2/P0-3/P0-6 三项缺口

> 本轮把已复验的四项红道功能与 R-11 订正统一提版；版本声明（install.sh / install.ps1 /
> 两个 plugin.json / marketplace.json 两处 / README 三处）与三个 skill 的 frontmatter
> `version`、用例集 `skill_version` 成对同步，满足 T6b 与 R1–R6 红道登记门禁。

### Added

- **P0-2 引用访问状态分级（A1–A5）**：新增 `references/access-status.md`（SSOT：A1 全文级已核验 /
  A2 摘要级 / A3 题录级 / A4 合法受限未获取 / A5 不可获取或工具不可用）与独立门禁
  `scripts/check_access_status.py`（判据 AS-0 可判定性 / AS-1 正文声明==溯源表 /
  AS-2 A4 受限清单完整登记 / AS-3 A4≠A5 阻塞分级 / AS-4 A4 承载数值禁用；退出码 0/1/2，
  2=输入/依赖不可用 fail-closed）。保守默认 C-2：A4 默认全部受限、白名单初始为空只增不减、
  必须受限原因 + 人工签字 + 书末清单登记。**A 级不放宽任何既有零容忍判据**；
  `citation-verify` 新增「访问状态分级」小节接入，门禁 4.12c/4.12d 一字未放宽。
- **P0-3 W6 微改通道**：新增 `write-patch`（subject-writer）/ `review-patch`（quality-examiner）
  两个 task_type（枚举 22→24），`references/path-ownership.md` 登记 `patches/{patch_id}.md`
  与 `review/patch_verdict.md` 归属，`references/member-contracts.json` 增对应条件产物
  （不动 examiner 既有 5 项平铺 `must_produce`）；`skills/task-router/SKILL.md` 写死 C-3 保守默认：
  作者确认=红道、patch 必经 `review-patch` examiner 微审、不得直接进正文、不得跳过微审。
  新增门禁 3.6 `scripts/check_patch.py`（P3.6-1 patch 体积上限 / P3.6-2 标签边界 /
  P3.6-3 编号边界 / P3.6-4 术语边界 / P3.6-5 越界写入），共享谓词复用 `scripts/_gate_criteria.py`。
  router 评测集 +3 条 W6 样本、`tests/test_router_eval.py` 影子路由同步（66/66）。
- **P0-6 术语表 SSOT 与变更传播**：`学科标准/术语表.md` 归 `smart-textbook-team-team-lead`
  代管（写一次后只读冻结，非主理人写入=越界）。新增 `scripts/term_table_diff.py`
  只做「发现与建议」、**不自动改写正文**：判据 TT-1 写者归属 / TT-2 C-4 分道（改标准写法=
  定义性红道须人工签字，只改允许别名/禁用写法=表述性黄道）/ TT-3 受影响章传播 /
  TT-4 draft 前后 sha256 一致自证只读；复用 `check_cross_chapter.py` 的 exports/imports 依赖图。
  `agents/smart-textbook-team-team-lead.md` 增术语表红道条款（W1–W5 未动）。

### Changed

- **NEW-02 节级自查口径对齐**：`skills/textbook-pipeline-workflow/SKILL.md` §3.6 执行序列 ② 改为
  只过节内可机械判子集（数据标签行级 + 图位编号格式）；净字数交门禁 3.2 拼接后统一校验、
  交叉引用交整章/跨章门禁，节级不机械判。`references/decision-lanes.md` §2 归绿道理由同步订正。
- **R-11 陈旧注释订正 + 共享谓词**：闸口级 G3.1a / G3.4a–d / G3.5 执行体与共享谓词
  `scripts/_gate_criteria.py` 早于本轮落地；本轮订正 `tests/run_all.py` 门禁 3 注释段与
  `.github/workflows/harness-gate.yml` 两处注释段为 R-11 后口径，并订正
  `skills/textbook-pipeline-workflow/SKILL.md` role_id 说明（只校验 kebab-case 形态，
  不校验是否在 role-assembly 清单）。新增 `check_patch.py` 复用同一共享谓词模块。

### Compatibility

- 新增判据默认不改既有章的通过/失败语义（G3.1a 默认 WARN，`--strict` 才 FAIL）；
  两个新 task_type 属枚举扩容（22→24），不影响既有路由。
- skill 版本：citation-verify 1.9.0→1.10.0、textbook-pipeline-workflow 1.6.0→1.7.0、
  task-router 1.4.0→1.5.0（frontmatter 与 test-prompts `skill_version` 成对升级）。

## [2.21.1] — 2026-12-04 ★CI 检出夹具丢失修复 + 宿主安装态同步

> 触发：v2.21.0 推送后 GitHub Actions run `47251673951` **failure**
> （`pytest 全量回归` step：3 failed / 652 passed）。

### Fixed

- **CI 检出夹具丢失（P0 集成回归）**：`tests/fixtures/gate_negatives/cases/`
  下 `md_empty_dir` / `xref_empty_dir` 是空目录，**git 不跟踪空目录**——
  本地工作树存在故 655 passed 全绿，push 后 CI 干净检出时二者消失，
  `test_manifest_integrity` + 2 个参数化用例立红。
  修复：两个目录加 `.gitkeep` 使其可 git 跟踪；`_copy_fixture_to_tmp()`
  复制到 tmp 时用 `shutil.ignore_patterns('.gitkeep')` 排除，保持真正的空目录语义。
- **负向元护栏新增守卫**：`test_all_fixtures_are_git_trackable()` 用
  `git -c core.quotePath=false ls-files` 校验每个 manifest 夹具至少有一个
  被跟踪文件（中文路径默认 octal 转义会导致假红，故显式关转义）。
  该守卫把「本地绿 / CI 红」缺口在提交前暴露。
- **发布链闭环**：v2.21.0 的 tag / GitHub Release（含 4.6M 分发包）与
  宿主 cache 同步均已完成；`install_state_check --pkg smart-textbook-team`
  实测 CONSISTENT 216/216。

### Tests

- 修复先红实证：未 `git add` 的 `.gitkeep` 状态下，
  `test_all_fixtures_are_git_trackable` 精确命中 `md_empty_dir` 立红。
- 干净 clone（`git clone` 到 `/tmp/stt-ci-sim-20261204`）模拟 CI 检出：
  `pytest tests/` **656 passed, 3 skipped**；`run_all.py --fast` 全绿；
  `test_manifest_sync.py` 33/33；pyflakes 0 告警。

## [2.21.0] — 2026-12-04 ★待办清收 + 负向元护栏 + 门禁 3.1/3.4 执行体 + 目录治理

> 编排：主理人直接施工黄道项，两个独立 worker 并行施工 P0-5 / R-11。
> 每次 worker 自报后均由主理人独立复验（磁盘核验 + 全量回归），不采信自报结论。

### Changed

- **目录治理**：移走 gitignore 的纯派生产物（`tests/__pycache__/`、`.pytest_cache/`、
  `receipts/`、`rubric`、`.r3-run/`），备份在 `/tmp/stt-cleanup-20261204/` 可回滚；
  git 跟踪的 `04-test/` 流程留档与 SOP 状态机 `.harness-kb/` 一律保留。
- **`04-test/README.md` 新建治理索引**：定义留档目录定位、四类文件分组、
  命名/归档/禁删/禁运行时依赖纪律；同步补齐 `docs/00_archive/README.md` 的
  CHANGELOG 历史归档说明。
- **README 口径对齐主理人 SSOT**：预设 Workflow 补 W5 全书（此前只列 W1–W4，
  team-lead 已定义 W5）；主理人常驻核心体积按实测 38254B→38011B 更新为 37.1KB。

### Fixed

- **P0-4 读端三态收口**：`tests/test_read_endpoints.py` 从 2 failed 修到 10 passed。
  负向用例原只断言 rc=2，会把 argparse 用法错误伪装成「读端立红」；现要求 stderr
  同时出现脚本的「读取失败（判据未执行）」标记。静态扫描收窄到已收口脚本，
  其余历史裸读由债务封顶（85）约束只减不增。README 同步适用脚本范围。
- **N-07 / N-08 / P1-8 CI**：分项数改动态解析（实测 29=8+9+8+4，原 echo 把
  contract/merge 写反）；声明数改动态解析（原硬编码 93，实测 172）；
  P1 / appeal / M3 三个 step 补 `set -eo pipefail`。
- **NEW-01 分发包剪枝**：`package_release.sh` 追加 `receipts/` / `rubric` /
  `.pending-preview-session` 排除，`tests/test_package_release.py` 增谓词自检负控制。
- **NEW-03 退出码语义**：`scripts/stt.py` 新增 `_merge_rc()`（数值最大者胜出，
  2 优先于 1），三处串联点收敛；修复 `rc = rc or c` 把「判据未执行」掩盖成
  「内容不合规」的真语义缺陷，同时保留两行式避免短路。
- **NEW-04 角色口径**：`references/role-assembly.md` 声明「默认构成非门禁 3.3 判据」，
  消除 §2「3 视角」与 §5「两固定视角」被误读为硬约束的张力。
- **审-P1-6 / P1-7 / P2-3**：学段豁免目录改为段边界匹配（`s+'/'`），避免前缀过宽；
  字数判据依赖不可用时 exit 2 而非静默跳过（fail-closed）；D7 契约读端改走统一 `_read()`。
- **P0-5 负向验证元护栏**：`tests/fixtures/gate_negatives/cases/` 40 个夹具
  （30 应立红 / 10 不应立红），`tests/test_negative_controls.py` 42 passed；
  直接复用 5 个生产谓词，禁止测试内复制判定逻辑；M-3(c) 实测 30 ≥ 26。
- **R-11 门禁 3.1/3.4 执行体**：新增 `scripts/_gate_criteria.py`（6 个共享谓词），
  `assemble_sections.py` 改调同一谓词；`check_gate_produce.py` 判据 5→11，
  增 G3.1a（默认 WARN，`--strict` 转 FAIL）、G3.4a–d、G3.5（无 checklist 为 N/A）。
- **集成回归**：负控制坏字节夹具曾被 4 个全仓扫描门禁当活资产读，打断 `run_all.py`；
  扫描面统一排除 `tests/fixtures/`，负控制测试改为复制夹具到临时目录再调生产判据。
- **低效冗余**：`check_cross_chapter.check_terms()` 原本在内层 alias 循环反复调用
  纯函数 `strip_code(text)`；改为按章预计算一次，判定口径零变化。

### Tests

- `python3 -m pytest tests/ -q`：655 passed, 3 skipped。
- `python3 tests/run_all.py --fast`：全绿；`python3 -m pyflakes scripts/ tests/`：0 告警。
- 版本自洽：8 处声明 + `skills/SKILL_CHANGELOG.md` 登记；CI workflow 语法解析通过。

### 待审核（本轮未施工）

- **NEW-02** R-12：`skills/textbook-pipeline-workflow/SKILL.md:522` 声称节级自查覆盖
  标签/字数/编号/交叉引用，实现只覆盖标签与图位格式；红道，须走完整惯例链。
- **NEW-05** D8 扫描面未含 `.github/workflows/*.yml`；扩面会改变门禁行为，需先定自指豁免。
- **P0-2 / P0-3 / P0-6**：引用访问状态 A1–A5、W6 `write-patch` 路由、术语表 SSOT 归属；
  均为红道，待用户批准后同批施工。
- 提版后 tag / Release / 宿主安装态 cache 同步：tag 随本版发布，宿主 cache 同步需用户确认。

## [2.20.9] — 2026-12-03 ★门禁 3.3 补执行体 + 门禁 1/2 接入 CI 与 run_all（P0-1 + P0-2）

> 管家节点指令：按审计报告 §四 P0 清单，把 **P0-1（门禁 3.3 补机械执行体）与 P0-2
> （门禁 1/2 纳入 CI 与 run_all）合并为一个版本**推进。
> 团队编排：coder 实现 + tester 独立对抗验证（后者含独立复现短路缺陷、注入变红、
> D8 非恒绿三项反证），主理人做事实核对与提版。

### Fixed

- **P0-1 门禁 3.3「角色团声明完整」零机械实现**（门禁 3 五项判据里唯一零实现者）：
  新增 `scripts/check_gate_produce.py`（301 行），判据拆为 G3.3a–G3.3e：
  frontmatter 含 `角色团:` 且非空列表 / 每项 `role_id` 存在且 kebab-case /
  `role_name` 非空 / `examines` ≥1 项 / `examines` 元素均为非空字符串。
  权威源逐条标注到行号（`SKILL.md:503` + `role-assembly.md` §4/§5/§7）。

- **`scripts/stt.py` 的 `produce` 相位只派发 3.2，3.3 成「脚本存在但零执行点」**：
  `gate --phase produce` 此前只 `return _run("count_net_words.py", ...)`。现串联
  3.2 + 3.3 且**不短路**（前一门红了仍跑后一门，否则 writer 修完字数再撞角色团，
  白多一轮返修）。这是本仓记载过的老病复发形态（`agent_ci_gate.py`「脚本存在 ≠ 生效」）。

- **多门禁串联的 `or` 短路陷阱**：`rc = rc or _run(...)` 因 Python `or` 惰性求值，
  rc 已为 1 时右侧根本不执行 ⇒ 后者永不运行，**且退出码仍正确**（单看 rc 查不出）。
  改为与 `_run_consistency()` 同构的两行式（`c = _run(...)` → `rc = rc or c`）。
  该陷阱由 tester 独立复现（改回一行式后 3.3 段只有标题、零正文），用例立红。

- **三处注释事实性夸大（D-1）**：`harness-gate.yml:24` / `:1451`、`tests/run_all.py:118`
  原写「3.1/3.2/3.4/3.5 都有脚本」。**该处经两轮订正才写准**（首轮仍误把
  `build_manuscript.py` 列为 3.1/3.4 的承载者，由 tester 复验证伪）。最终准确口径：
  - 按 **PRODUCE 闸口语义**，闸口后真跑的机械判据**只有 3.2**（`count_net_words.py`），
    3.3 是唯一零机械执行体者；
  - **3.1 的节内子集在 `assemble_sections.py`**（行级标签完整率，不过 exit 1 拒拼——
    `SKILL.md:522` 明示「工具化：assemble_sections.py 内置自检」）；
  - **3.4 的编号连续判据在 `check_manuscript.py` 的 4.2a/4.2b/4.8**，挂在**门禁 4**
    （proofread 相位跑），**PRODUCE 闸口不跑**；`assemble_sections` 只判图位**格式**；
  - **`build_manuscript.py` 不判 3.1/3.4**——它只做图位↔代码块配对与 orphan 告警；
    其中对 `[实]` 的计数属**门禁 4.12**（正文实标处 vs 溯源行数相等）的辅助；
  - **3.1（整章级）/ 3.4（闸口级）至今无机械执行体**（见下轮待办 R-11）；
  - 3.5 为人工判据（`SKILL.md:597`：未提供可判定条目则自动 N/A，不阻塞）。

- **主理人 SSOT 映射表与命令示例漏 3.3（D-2）**：`team-lead.md:362` 自称
  「门禁相位映射（SSOT）」却只写 `produce→count_net_words.py(门禁3.2)`；
  `:351-359` 命令示例块虽 design / retrieve / proofread / cross / consistency 齐全，
  **唯独没有 produce** ⇒ 照表直调或照示例操作都会静默漏判 3.3。两处均已补，
  并加一句「若绕过 `stt.py` 直调脚本，必须两条都跑，只跑 3.2 会静默漏判 3.3」。

### Added

- `scripts/check_gate_produce.py`（新，301 行）：`check(path)->dict` + `main()` +
  `--json`，退出码 0 全 PASS / 1 存在 FAIL / 2 输入缺失或判据失效。
  **fail-closed 三条**：PyYAML 不可用 ⇒ exit 2（不静默跳过）、YAML 语法错误 ⇒ exit 2、
  读不出（权限 / 非 UTF-8）⇒ exit 2；**无 frontmatter ⇒ exit 1**（内容不合规，
  非判据失效）。读端走 `_common.read_text()` 三态契约，不用 `errors="ignore"`。
- `tests/test_check_gate_produce.py`（新，503 行，**21 用例**）：判据双向 + API 契约 +
  PyYAML 缺失路径。
- **CI 新增 3 个双向 step**（`harness-gate.yml`）：门禁1 / 门禁2 / 门禁3.3，
  每个都跑「正例 PASS + 负例 FAIL」，fixture 用 heredoc 在 `/tmp` 内联生成，
  不新增仓库文件。
- `tests/run_all.py` STEPS **11 → 14 项**（新增门禁1 / 门禁2 / 门禁3.3，
  fixture 用 `tempfile` 运行期生成 + `atexit` 清理）。
- `tests/test_stt_cli.py` **+4 用例**：produce 相位正例、3.3 负例、**3.2 负例
  （证明 3.3 仍被执行、不短路）**、缺参 rc=2。
- `scripts/stt.py` 的 `_run()` 加 `sys.stdout/stderr.flush()`：不加时「`=== 脚本名 ===`」
  段标题在管道/CI 日志下被块缓冲甩到子进程输出**之后**，多门禁串联读起来像
  「报错归属错段」。修在 `_run()` 单点，`consistency` 相位的 4 段标题同时受益。
- `scripts/stt.py` 的 `cmd_env()` 增 `check_gate_produce` 存在性诊断行：3.3 成为
  produce 执行点后，安装态裁剪应在 `stt env` 就看见「缺失」，而非等 `gate --phase produce` 拿 rc=3。

### Verified

- **主理人事实核对**（独立于成员自报）：
  - 误伤 4/4 全 rc=0（单角色 / examines 仅 1 项 / `vet-3d-designer` 含数字 / 块状 examines）
  - 漏判 7/7 全 rc=1 且**命中判据精准对应**（`examines:[""]`→只 G3.3e；
    `role_id:a_b`→只 G3.3b；`role_name:"   "`→只 G3.3c；两角色只有第 2 个坏→只 G3.3b；
    `[null]`/`[123]`→只 G3.3e；`角色团:"字符串"`→G3.3a+b–e「判据不成立」）
  - fail-closed 3/3 全 rc=2（YAML 畸形 / 文件不存在 / chmod 000）
  - `stt gate --phase produce` 三组合：3.2 败时 3.3 **仍执行**（两段 `===` 都在）
  - CI 三个新 step 的 `run:` 原样抽出 bash 实跑，rc=0 且双向断言成立
  - `run_all --fast` **14 项全绿**；`check_doc_consistency` **8/8**（D8 绿）；
    `check_redlane_registry` R1–R6 全 PASS
  - **D8 非恒绿反证**：副本内把 README 34→35 步，D8 立即报红 rc=1
- **tester 独立对抗验证**（`04-test` 之外另存 `.harness-kb/04-test/测试报告.md`）：
  - 误伤 **9/9** rc=0（含 CRLF、frontmatter 闭合在 EOF、额外键并存等主理人未覆盖的边界）
  - 漏判 **26/26** rc=1 且命中对应判据（含 `role_id` 首尾连字符、中文泛名、大写）
  - fail-closed **7 类**全 rc=2（畸形 YAML / 制表符 / 非 UTF-8 / 不存在 / 目录 /
    **chmod 000** / latin-1）
  - **独立复现短路**：副本改回 `rc = rc or _run(...)` → 3.3 段只有标题零正文，
    拿编码者用例打过去立红；再改成「只跑 3.2」→ 3 例立红
  - **注入变红**：三个门禁脚本分别注入 exit 1 → run_all 对应项逐条变红（非空壳）；
    把 3.3 换成恒绿空壳 → CI 该 step 立红
  - `pytest -q` = **580 passed / 3 skipped**（583 collected 自洽）；
    `pyflakes scripts/ tests/` 干净
  - tester 另判：`test_doc_consistency.py` 的 D8 常量 31/10/11→34/13/14 是
    **适配真实变化而非迎合代码**（决定性检验：副本内把 D8 口径改成 `len(STEPS)` 后
    3 例立红 ⇒ 实现一坏就红，测试性质未变）
- README 体积声明精确化：主理人 MD 实测 `38254 B = 37.36KB` ⇒ README 两处由
  「36.9KB（v2.19.0 实测）」改为「**37.4KB（v2.20.9 实测）**」，
  `test_manifest_sync` M10c 33/33 绿。

### 下轮待办（本轮**未做**，诚实登记，不装成已解决）

| 编号 | 事项 | 性质 |
|---|---|---|
| R-3 | `rc = rc or c` 保留**首个**非零码：3.2=1 且 3.3=2 时最终 rc=1，把「判据未执行」标成「内容不合规」 | 与既有 `_run_consistency` 同范式，改动需全局裁决 |
| R-6 | `run_all --fast` 三个新步只做正向冒烟：脚本退化成恒绿空壳时 run_all 仍全绿（CI 有双向断言可兜底） | 加固，建议各补一条负向夹具 |
| R-7 | `chmod 000` 的 rc=2 有 tester 实测但**仓内无用例** | PK-TEST-01 口子 |
| R-8 | `SKILL.md:503` 的 3.3 行未登记执行体脚本名（3.1 行同样不写，为保持表格口径一致） | 待裁决 |
| R-9 | `stt.py env` 新增诊断行无用例 | 小缺口 |
| R-10 | 「role_id 取自 `role-assembly.md`」这半句无机械实现（脚本只判形态，未声明该边界） | 口径声明缺口 |
| **R-11** ★ | **门禁 3 的 3.1（整章级）与 3.4（PRODUCE 闸口级）至今无机械执行体**——PRODUCE 闸口实际只跑 3.2 + 3.3 两项。3.1 只有 `assemble_sections` 的**节级**完整率、3.4 只有 `check_manuscript` 挂**门禁 4** 的整稿判据 | **本轮新识别的能力缺口**（由 D-1 措辞订正过程暴露）；建议下轮按 P0-1 同一范式补 `check_gate_produce.py` 的 3.1/3.4 判据 |
| — | 口径张力：`role-assembly.md` §2 标题为「角色团**最小构成（3 视角**，可扩展）」，而 3.3 判「1 个角色即 PASS」（与 `SKILL.md:503` 一致） | 建议 §2 或脚本补一句「角色数下限不属 3.3 判据」 |

> 已确认**无**「声明有执行无」的残留：tester 全仓执行点盘点，除上表 R-8 属声明滞后外，
> 各相位「声明的执行体」与「实际派发」一致。

## [2.20.8] — 2026-12-02 ★非 ASCII 路径忽略失效：中文名被忽略文件被误报「安装态缺失」（真缺陷）

> 管家节点指令：按 v2.20.7 的同一口径，逐个同步其余 4 个自建包
> （vet-med-ppt-team / triz-invention-team / viral-evo-lab / research-orchestration-team）。
> 同步过程中在 **vet-med** 上撞出本缺陷——它不是某个包的问题，而是
> `install_state_check.py` 的解析口径问题，影响**所有含中文名被忽略文件的包**。

### Fixed

- **P1 `install_state_check._git_ignored_paths` 非 ASCII 路径忽略失效**
  ⇒ 中文名被 `.gitignore` 忽略的文件被误算作「安装态缺失」= **假漂移**：

  **病灶**：git 默认对含非 ASCII 字符的路径做**引号包裹 + 八进制转义**：
  ```
  "02-design/C1b_R18_\345\256\236\346\226\275\350\247\204\346\240\274.md"
  ```
  旧实现（`:207-208`）只做 `line.strip().strip('"')` —— **引号去掉了、转义没解码**
  ⇒ 集合里存的是 `02-design/C1b_R18_\345\256\236...`（字面反斜杠+数字），
  而 `collect_files` 里的 `rel` 是真实 UTF-8 文件名 ⇒ **永不相等**
  ⇒ 该文件的忽略判定静默失效，被当成「源码有、安装态没有」报为缺失。

  **实证（vet-med，2026-12-02）**：同步 3.28.8 → 3.31.5 后仍报「缺失 3 项」，
  全部落在 `02-design/` `03-code/` 下且**都是中文名**：
  - `02-design/C1b_R18_实施规格.md`
  - `03-code/C1b_R18_改动说明.md`
  - `03-code/任务F_病灶②_改动说明.md`
  `git check-ignore -v` 证明三者**确实被 `.gitignore:110/118` 忽略**；
  `ls-files --error-unmatch` 证明**未被跟踪** ⇒ 它们本不该进分发包，
  却因转义未解码而漏排。同一文件：旧解析命中=False / `-z` 解析命中=True。

  **修复**：改用 `git ... --full-name -z`（NUL 分隔、**不做任何转义/引号**）+
  `split('\0')` 解析，路径原样字节输出。
  为什么不用手写八进制解码：要处理 `\"` `\\` `\t` `\n` 全套 C 转义 +
  多字节 UTF-8 逐字节还原，容易漏；`-z` 是 git 官方机器可读模式，一步到位且不依赖 locale。

  **影响面实测**（修复前后对比，5 个包）：
  | 包 | 修复前源码计入 | 修复后 | 差异 |
  |---|---|---|---|
  | vet-med-ppt-team | 417 | 414 | **-3**（正是那 3 个中文名假漂移） |
  | triz / viral-evo / research-orch / smart-textbook | 133 / 82 / 91 / 159 | 同 | 0 |

  **性质判定**：这是「假漂移淹没真漂移」的又一变体——与 v2.9.0（假漂移 30:39）、
  v2.20.0（`04-test` 双向剪枝导致漏报）同族。中文文件名在本项目**极其常见**
  （`04-test/` 全是中文报告名），若不修，后续每次同步都会看到无法消除的假红。

### Added

- `tests/test_install_state_check.py` **+2 例**（负向回归，PK-TEST-01）：
  - `test_git_ignored_non_ascii_path_is_matched`：中文名忽略路径必须能匹配上，
    且集合中**不得残留任何八进制转义形态**（`\\3` 反证）。
  - `test_non_ascii_ignored_file_not_reported_as_missing`：端到端复现 vet-med 现场
    （源码有 `02-design/中文.md` 且被忽略、安装态没有）⇒ 必须判 CONSISTENT。
  **判别力已实证**：把 `-z` 回滚成旧实现后，这 2 例**全红**（`assert 1 == 0`）；
  恢复后 2 例全绿 ⇒ 不是「写了但测不出」的空壳用例。

### Verified

- 本地 `run_all.py` 全绿：10 机械门禁 + 静态契约 + pytest **555 passed / 3 skipped**
  （collected 558，较 v2.20.7 的 553/556 新增 2 例）。
- 4 个自建包同步后逐包实证（`git archive HEAD` 口径，只取已提交内容）：
  | 包 | 版本变化 | 安装态文件 | 检查结果 |
  |---|---|---|---|
  | triz-invention-team | 2.11.2 → **2.19.0** | 133 | CONSISTENT（133 全一致） |
  | vet-med-ppt-team | 3.28.8 → **3.31.5** | 416（计入 414） | CONSISTENT（414 全一致） |
  | viral-evo-lab | 1.5.40 → **1.5.44** | 81 | 4 项未提交在制品 + 1 项宿主产物（见下） |
  | research-orchestration-team | 2.6.0 → **2.6.0**（原地更新） | 88 | 7 项未提交在制品 + 3 项未跟踪（见下） |
- 安装态导入冒烟（按注册表 `installPath`，非目录枚举）：
  triz 24/24、vet-med 94/94、viral-evo 20/20、research-orch 12/12、smart-textbook 42/42。
- 安装态功能级自检：`triz scripts/self_gate.py` 19/19 通过 +
  `verify_triz_data.py --strict` 权威数据全通过；`viral-evo check_gates.py` rc=0；
  `research-orch workmap_check.py` rc=0；`smart-textbook check_doc_consistency.py` rc=0。
- 安装态与 `git ls-tree HEAD` 的 `-z` 精确比对（排除中文转义假象）：
  triz 133/133、vet-med 416/416、viral-evo 81/81、research-orch 88/88
  —— **多余 0 / 缺失 0**（各包按分发口径排除项除外）。
- 冒烟副产物已清理并复测：`triz` 跑 `self_gate.py` 产生 `.harness/verify_state.json`
  ⇒ 删除后复测 CONSISTENT（133 文件）。

### 已知残留（不是缺陷，是「源码有未提交在制品」的正确表现）

`git archive HEAD` 只同步**已提交内容**（沿用 v2.9.0「L4b 安装态同步」口径，
不把在制品混进安装态）。因此下列包在检查器里仍显示漂移，**符合预期**：

| 包 | 残留项 | 成因 |
|---|---|---|
| viral-evo-lab | 4 项陈旧（`_text_guard.py` / `check_gates.py` / `check_scope.py` / `verify_numbers.py`，+346/-48 行） | 未提交改动（工作树脏） |
| viral-evo-lab | 1 项缺失（`receipts/receipts.jsonl`） | 宿主 MCP 运行产物，untracked 且未 ignore |
| research-orchestration-team | 7 项陈旧（`rot.py` +121 / `workmap_check.py` +101 / `state_io.py` +113 等，+343/-11 行） | 未提交改动 |
| research-orchestration-team | 3 项缺失（`observe.py` / `log_spawn.py` / `test_observe_and_spawn_ledger.py`，共 28KB） | 未跟踪新文件 |

⇒ 待这两包的在制品提交后再跑一次同步即可归零。是否提交、何时提交属于发版决策，
留给管家节点裁决，本轮**未擅自 commit 他包的工作树**。


> 管家节点指令：对「智能教材编写天团」做系统性诊断与复核（四项诊断任务 + 全库代码
> 审计六类清单），结论须区分「事实观察」与「推断」并标明依据来源。成员分线执行
> （tester / consistency-auditor / architect），其中后两名因 429 配额上限中断，
> 其职责由主理人独立承担（机械核对 + 沙箱负控制实证）。
> 完整报告见 `04-test/专家团诊断与全库审计报告-2026-12-02.md`。
> 结论：**3 条真缺陷已修（含 1 条 P0 反伪造假绿）+ 3 条低危登记 + 5 条待审清单**。

### Fixed
- **P0 `check_manuscript.check_r5_score` 4.14f rubric SSOT 失效 ⇒ 静默假绿**（反伪造能力归零）：
  4.14f 是**唯一**能拦「权重此消彼长但 total 自洽」篡改的判据——4.14b 只查权重和=100、
  4.14c 只查 total 自洽，两者都能被「调高便宜维度 + 降贵维度 + 维持权重和与 total」
  同时骗过。旧实现（`:1131-1143`）三处缺陷叠加成假绿通道：
  ① `except Exception: rubric = {}` 吞掉解析器任何异常；② `if rubric and ...`
  在空字典时落 else 分支判「自定义维度集 N/A」放行；③ `load_default_rubric()` 本身
  **静默返回 `{}`**（表格格式漂移时）⇒ ① 永不触发、② 恒真。
  端到端复现：把 `chapter-structure.md` §2 表的「30%」写成「30」，
  4.14f 输出「维度权重与 rubric SSOT 一致（自定义维度集，N/A）」`ok=True`。
  现口径：**rubric SSOT 解析失败 ⇒ 4.14f 判 FAIL**（判据失效 ≠ 通过）；
  合法自定义维度集（六维 profile / `--rubric`）⇒ 仍 N/A 放行，与 `score_quality.py`
  主流程（对同一情况 `exit 2`）口径对齐。
- **P0 `score_quality.load_default_rubric` 解析器脆条件**（返 SSOT 校验能力）：
  ① 表格格式漂移（`30%` → `30`）时静默返回空字典；② `## 2.` 标题改名时
  `section = text` 落全文误匹配；③ 键集与权重和从不校验。
  现改为 **`%` 可选 + §2 小节定位失败即抛 + 键集自检 + 权重和=100 自检**，
  失败抛 `RubricError`（新增公开异常类）。取舍说明：`%` 丢失属装饰性漂移，
  放宽正则后仍能正确解析并照常拦截权重篡改（不退化）；维度行缺失 / 权重和≠100 /
  §2 定位失败属**真损坏** ⇒ fail-closed。
- **P1 `check_gate_retrieval.py` 坏字节 ⇒ 覆盖率 100% 假绿**（门禁 2）：
  `_retrieval_text` 用 `errors="ignore"` 静默丢弃非法字节，实测坏字节文件 →
  「数据型行 0，带标签 0，覆盖率 100.0%」「年份样本 0，近10年 0，占比 100.0%」
  → `ok=True exit=0`；1 正常 + 1 坏字节混合场景同样假绿。根因两层：
  ① `errors='ignore'` 吞坏字节；② `cov = ... if lines else 1.0` 让 **0/0 恒真**
  ⇒ 样本量为 0 反被判 100% 合格。现接入 `_common.read_text()` 三态契约
  （`ReadError` → `exit 2`「判据没跑」）+ 样本量为 0 时判据**不成立 ⇒ FAIL**。
- **P1 `test_manifest_sync.M10c` 正则盲区 ⇒ 6.7KB 体积漂移长期无人报警**：
  旧正则 `主理人[^。\n]*?([0-9]+\.?[0-9]*)\s*KB` 限定「主理人」与数字之间**不能跨句号**，
  而 README「…主理人糜编澜会先澄清需求（…）。…常驻核心 30.2KB」跨了一个句号
  ⇒ 该行匹配不到 ⇒ 30.2KB（v2.14.0 旧值）与实测 36.9KB 的漂移**从未被门禁发现**。
  现改为段落级匹配（含「常驻核心 N KB」独立句式），并订正 README 该处声明。
- **P2 `contract_check._match_glob()` 零调用孤儿函数**（删除）：
  全仓仅定义处命中、无 B9「公共 API 保留」裁决注释、包内无
  `pyproject.toml`/`setup.py`/`entry_points` 暴露 ⇒ 无包外消费者路径。
  按 D1/D2 先例删除。★同时订正 v2.20.4 CHANGELOG 里「`_match_glob` 仍有真实调用
  （`:817/819/888`）」的错误记述——那三个行号是 `_norm_path` 的调用点，
  `_match_glob` 自 v2.20.4 起已无调用点（唯一调用点 `:656` 在 eef8977 的
  路径归一化重构中被内联为 `fnmatch.fnmatch` 直调）。
- **P2 CI 步数声明漂移**（3 处）：实测真值 **31 步**（29 具名 `- name:` +
  2 个无 name 的 `uses:` step），但 `.github/workflows/harness-gate.yml` 头注写
  「30 个 step」、`check_doc_consistency.count_workflow_steps_per_job` docstring
  写「真值是 30」、README 写「31 步」。三处口径不一。已统一为 31。
  ★根因留痕：**D8 判据只扫 `.md`**（实测 `_iter_md` 命中 35 个文件、全为 `.md`），
  ⇒ 扫不到 `.yml` 头注与 `.py` docstring ⇒ 这两处漂移不可能被门禁抓住。
- **P2 `.gitignore` 未覆盖宿主运行时产物**：宿主 WorkBuddy MCP 在包根生成
  `receipts/receipts.jsonl`（本会话 41 条调用签名日志，全部 `signed=false`——
  `protect-mcp.key` 缺失）与 0 字节哨兵文件 `rubric`。二者与本项目资产无关，
  入库会污染工作树并把宿主操作轨迹带进分发包。已加 ignore 规则。

### Added
- `tests/test_rubric_ssot_failclosed.py`（新文件，9 例）：rubric SSOT fail-closed
  全链路回归——装饰性漂移仍正确解析 / 小数权重 fail-closed / 维度行缺失 fail-closed /
  权重和≠100 fail-closed / §2 标题改名 fail-closed / 不可读文件 fail-closed /
  **4.14f 在 rubric SSOT 失效时判 FAIL** / 4.14f 对篡改权重仍 FAIL（旧防线不退化）。
  含「还原后字节级校验」断言，防止测试污染工作区。
- `tests/test_check_gate_retrieval.py` +7 例：坏字节 / 坏字节 exit 码为 2 /
  正常+坏字节混合 / 权限 000（且不抛裸 traceback）/ **0 数据型行 ⇒ FAIL** /
  **0 年份样本 ⇒ FAIL** / 正常检索稿仍 PASS（防修复堵死好路径）。

### Verified
- 本地 `run_all.py` 全绿：10 机械门禁 + 静态契约 + pytest **553 passed / 3 skipped**
  （collected 556，较 v2.20.6 的 537/540 新增 16 例）；pyflakes 零告警（rc=0）。
- 性能基线复测：10 项机械门禁合计 **1.49s**（学科中立最慢 0.56s，本轮读端接入后
  由 0.85s 降下来）；pytest 82.24s 占全流程 **98.2%** ⇒ 瓶颈在测试套件而非门禁。
- 4.14f 端到端假绿复现与修复验证均在**沙箱副本**完成，`finally` 还原 + 字节校验 OK。

#### 发布后补记（2026-12-02，不动版本号）

> 以下为 **tag/Release 之后**的运维收尾与事实核对记录，不属于 `v2.20.7` 分发包内容
> （沿用 `83aea7c` docs 类型后补先例，不升版本号、不打新 tag）。

- **宿主 cache 同步 2.20.4 → 2.20.7**（发布链最后一环）：`my-experts` 是
  `type: directory` + `autoUpdate: false` 的目录型 marketplace，**宿主不会自动同步源码到
  安装态**，且宿主运行时实际加载的是 `plugins/cache/` 而非源码 ⇒ 源码改了/推了/tag 了，
  专家团跑的仍是旧代码。本轮实测同步前 `install_state_check.py --pkg smart-textbook-team`
  报 **DRIFT**（安装态 158 文件 / 缺 `tests/test_rubric_ssot_failclosed.py` / 22 项内容陈旧），
  即 v2.20.5/2.20.6/2.20.7 三个版本的门禁修复在宿主侧**全部未生效**。同步做法沿用
  v2.9.0「L4b 安装态同步」既有口径：`git archive v2.20.7`（只含已提交内容，不混入在制品）
  → 按 `package_release.sh` 的分发排除口径清理（`04-test` / `docs/00_archive` /
  `.harness-kb` / `.wiki-creator` / `__pycache__` / `.pytest_cache`）→ 写入
  `cache/my-experts/smart-textbook-team/2.20.7/`（159 文件）→ 注册表 `installPath` /
  `version` / `lastUpdated` 更新、**保留 `installedAt`** → 旧目录打 `.orphaned_at`
  （宿主既有孤儿回收机制）。同步前注册表已备份至
  `plugins/installed_plugins.20261202-123356-2.20.7-sync.json`。
  同步后 `install_state_check.py` 报 **CONSISTENT（159 文件全一致）**。
- 安装态冒烟（不只是「文件一致」，而是「跑起来真生效」）：① 破坏 rubric 维度键集后
  `load_default_rubric()` 在安装态真实抛 `RubricError`（P0-1 fail-closed 生效）；
  ② 坏字节检索稿 → `check_gate_retrieval.py` exit 2 并打中文诊断（P0-2 读端生效）；
  ③ 0 数据行稿 → G2.1/G2.2 双 FAIL 且 detail 明示「判据不成立，不是 100% 合格」
  （0/0 恒真假绿已堵）；④ 12 个关键模块导入 12/12 通过；
  ⑤ 安装态 `tests/run_all.py` 全绿（556 collected / 553 passed / 3 skipped）。
  验证后清理了跑测试产生的 `.pytest_cache`（安装态文件数回到 159，重新校验仍 CONSISTENT）。
- **Release Latest 指针修正**：v2.20.5/v2.20.6 为事后补建，`gh release list` 的 `Latest`
  标记曾误指 v2.20.5（GitHub 按创建时间而非版本号排序）⇒ 已 `gh release edit v2.20.7 --latest`
  正位。
- **工程陷阱留痕：docs-only 提交也会造成安装态漂移**。本条补记本身写进 `CHANGELOG.md`
  之后，`install_state_check.py` 立即从 CONSISTENT 回到 DRIFT（1 项：`CHANGELOG.md`
  内容陈旧）——因为 `CHANGELOG.md` **是分发资产**，源码侧一改、安装态就滞后。
  ⇒ **正确顺序：安装态同步必须是「所有提交都落定之后」的最后一个动作**；任何在其后
  的提交（含纯文档）都要重跑同步。本轮已按此顺序二次收敛（同步 HEAD 版 `CHANGELOG.md`
  后复测 CONSISTENT / 159 文件全一致）。
  ⇒ 反向推论（供后续排期参考）：`04-test/` 与 `.harness-kb/` 不在分发口径内，改动它们
  **不会**造成安装态漂移；**只有分发包内的文件改动才会**。

## [2.20.7] — 2026-12-02 ★N3 复核闭环：4.14f 反伪造假绿 + 门禁 2 读端假绿 + 体积漂移盲区（三条真缺陷）

> 管家节点指令：对「智能教材编写天团」做系统性诊断与复核（四项诊断任务 + 全库代码
> 审计六类清单），结论须区分「事实观察」与「推断」并标明依据来源。成员分线执行
> （tester / consistency-auditor / architect），其中后两名因 429 配额上限中断，
> 其职责由主理人独立承担（机械核对 + 沙箱负控制实证）。
> 完整报告见 `04-test/专家团诊断与全库审计报告-2026-12-02.md`。
> 结论：**3 条真缺陷已修（含 1 条 P0 反伪造假绿）+ 3 条低危登记 + 5 条待审清单**。

### Fixed
- **P0 `check_manuscript.check_r5_score` 4.14f rubric SSOT 失效 ⇒ 静默假绿**（反伪造能力归零）：
  4.14f 是**唯一**能拦「权重此消彼长但 total 自洽」篡改的判据——4.14b 只查权重和=100、
  4.14c 只查 total 自洽，两者都能被「调高便宜维度 + 降贵维度 + 维持权重和与 total」
  同时骗过。旧实现（`:1131-1143`）三处缺陷叠加成假绿通道：
  ① `except Exception: rubric = {}` 吞掉解析器任何异常；② `if rubric and ...`
  在空字典时落 else 分支判「自定义维度集 N/A」放行；③ `load_default_rubric()` 本身
  **静默返回 `{}`**（表格格式漂移时）⇒ ① 永不触发、② 恒真。
  端到端复现：把 `chapter-structure.md` §2 表的「30%」写成「30」，
  4.14f 输出「维度权重与 rubric SSOT 一致（自定义维度集，N/A）」`ok=True`。
  现口径：**rubric SSOT 解析失败 ⇒ 4.14f 判 FAIL**（判据失效 ≠ 通过）；
  合法自定义维度集（六维 profile / `--rubric`）⇒ 仍 N/A 放行，与 `score_quality.py`
  主流程（对同一情况 `exit 2`）口径对齐。
- **P0 `score_quality.load_default_rubric` 解析器脆条件**（返 SSOT 校验能力）：
  ① 表格格式漂移（`30%` → `30`）时静默返回空字典；② `## 2.` 标题改名时
  `section = text` 落全文误匹配；③ 键集与权重和从不校验。
  现改为 **`%` 可选 + §2 小节定位失败即抛 + 键集自检 + 权重和=100 自检**，
  失败抛 `RubricError`（新增公开异常类）。取舍说明：`%` 丢失属装饰性漂移，
  放宽正则后仍能正确解析并照常拦截权重篡改（不退化）；维度行缺失 / 权重和≠100 /
  §2 定位失败属**真损坏** ⇒ fail-closed。
- **P1 `check_gate_retrieval.py` 坏字节 ⇒ 覆盖率 100% 假绿**（门禁 2）：
  `_retrieval_text` 用 `errors="ignore"` 静默丢弃非法字节，实测坏字节文件 →
  「数据型行 0，带标签 0，覆盖率 100.0%」「年份样本 0，近10年 0，占比 100.0%」
  → `ok=True exit=0`；1 正常 + 1 坏字节混合场景同样假绿。根因两层：
  ① `errors='ignore'` 吞坏字节；② `cov = ... if lines else 1.0` 让 **0/0 恒真**
  ⇒ 样本量为 0 反被判 100% 合格。现接入 `_common.read_text()` 三态契约
  （`ReadError` → `exit 2`「判据没跑」）+ 样本量为 0 时判据**不成立 ⇒ FAIL**。
- **P1 `test_manifest_sync.M10c` 正则盲区 ⇒ 6.7KB 体积漂移长期无人报警**：
  旧正则 `主理人[^。\n]*?([0-9]+\.?[0-9]*)\s*KB` 限定「主理人」与数字之间**不能跨句号**，
  而 README「…主理人糜编澜会先澄清需求（…）。…常驻核心 30.2KB」跨了一个句号
  ⇒ 该行匹配不到 ⇒ 30.2KB（v2.14.0 旧值）与实测 36.9KB 的漂移**从未被门禁发现**。
  现改为段落级匹配（含「常驻核心 N KB」独立句式），并订正 README 该处声明。
- **P2 `contract_check._match_glob()` 零调用孤儿函数**（删除）：
  全仓仅定义处命中、无 B9「公共 API 保留」裁决注释、包内无
  `pyproject.toml`/`setup.py`/`entry_points` 暴露 ⇒ 无包外消费者路径。
  按 D1/D2 先例删除。★同时订正 v2.20.4 CHANGELOG 里「`_match_glob` 仍有真实调用
  （`:817/819/888`）」的错误记述——那三个行号是 `_norm_path` 的调用点，
  `_match_glob` 自 v2.20.4 起已无调用点（唯一调用点 `:656` 在 eef8977 的
  路径归一化重构中被内联为 `fnmatch.fnmatch` 直调）。
- **P2 CI 步数声明漂移**（3 处）：实测真值 **31 步**（29 具名 `- name:` +
  2 个无 name 的 `uses:` step），但 `.github/workflows/harness-gate.yml` 头注写
  「30 个 step」、`check_doc_consistency.count_workflow_steps_per_job` docstring
  写「真值是 30」、README 写「31 步」。三处口径不一。已统一为 31。
  ★根因留痕：**D8 判据只扫 `.md`**（实测 `_iter_md` 命中 35 个文件、全为 `.md`），
  ⇒ 扫不到 `.yml` 头注与 `.py` docstring ⇒ 这两处漂移不可能被门禁抓住。
- **P2 `.gitignore` 未覆盖宿主运行时产物**：宿主 WorkBuddy MCP 在包根生成
  `receipts/receipts.jsonl`（本会话 41 条调用签名日志，全部 `signed=false`——
  `protect-mcp.key` 缺失）与 0 字节哨兵文件 `rubric`。二者与本项目资产无关，
  入库会污染工作树并把宿主操作轨迹带进分发包。已加 ignore 规则。

### Added
- `tests/test_rubric_ssot_failclosed.py`（新文件，9 例）：rubric SSOT fail-closed
  全链路回归——装饰性漂移仍正确解析 / 小数权重 fail-closed / 维度行缺失 fail-closed /
  权重和≠100 fail-closed / §2 标题改名 fail-closed / 不可读文件 fail-closed /
  **4.14f 在 rubric SSOT 失效时判 FAIL** / 4.14f 对篡改权重仍 FAIL（旧防线不退化）。
  含「还原后字节级校验」断言，防止测试污染工作区。
- `tests/test_check_gate_retrieval.py` +7 例：坏字节 / 坏字节 exit 码为 2 /
  正常+坏字节混合 / 权限 000（且不抛裸 traceback）/ **0 数据型行 ⇒ FAIL** /
  **0 年份样本 ⇒ FAIL** / 正常检索稿仍 PASS（防修复堵死好路径）。

### Verified
- 本地 `run_all.py` 全绿：10 机械门禁 + 静态契约 + pytest **553 passed / 3 skipped**
  （collected 556，较 v2.20.6 的 537/540 新增 16 例）；pyflakes 零告警（rc=0）。
- 性能基线复测：10 项机械门禁合计 **1.49s**（学科中立最慢 0.56s，本轮读端接入后
  由 0.85s 降下来）；pytest 82.24s 占全流程 **98.2%** ⇒ 瓶颈在测试套件而非门禁。
- 4.14f 端到端假绿复现与修复验证均在**沙箱副本**完成，`finally` 还原 + 字节校验 OK。

#### 发布后补记（2026-12-02，不动版本号）

> 以下为 **tag/Release 之后**的运维收尾与事实核对记录，不属于 `v2.20.7` 分发包内容
> （沿用 `83aea7c` docs 类型后补先例，不升版本号、不打新 tag）。

- **宿主 cache 同步 2.20.4 → 2.20.7**（发布链最后一环）：`my-experts` 是
  `type: directory` + `autoUpdate: false` 的目录型 marketplace，**宿主不会自动同步源码到
  安装态**，且宿主运行时实际加载的是 `plugins/cache/` 而非源码 ⇒ 源码改了/推了/tag 了，
  专家团跑的仍是旧代码。本轮实测同步前 `install_state_check.py --pkg smart-textbook-team`
  报 **DRIFT**（安装态 158 文件 / 缺 `tests/test_rubric_ssot_failclosed.py` / 22 项内容陈旧），
  即 v2.20.5/2.20.6/2.20.7 三个版本的门禁修复在宿主侧**全部未生效**。同步做法沿用
  v2.9.0「L4b 安装态同步」既有口径：`git archive v2.20.7`（只含已提交内容，不混入在制品）
  → 按 `package_release.sh` 的分发排除口径清理（`04-test` / `docs/00_archive` /
  `.harness-kb` / `.wiki-creator` / `__pycache__` / `.pytest_cache`）→ 写入
  `cache/my-experts/smart-textbook-team/2.20.7/`（159 文件）→ 注册表 `installPath` /
  `version` / `lastUpdated` 更新、**保留 `installedAt`** → 旧目录打 `.orphaned_at`
  （宿主既有孤儿回收机制）。同步前注册表已备份至
  `plugins/installed_plugins.20261202-123356-2.20.7-sync.json`。
  同步后 `install_state_check.py` 报 **CONSISTENT（159 文件全一致）**。
- 安装态冒烟（不只是「文件一致」，而是「跑起来真生效」）：① 破坏 rubric 维度键集后
  `load_default_rubric()` 在安装态真实抛 `RubricError`（P0-1 fail-closed 生效）；
  ② 坏字节检索稿 → `check_gate_retrieval.py` exit 2 并打中文诊断（P0-2 读端生效）；
  ③ 0 数据行稿 → G2.1/G2.2 双 FAIL 且 detail 明示「判据不成立，不是 100% 合格」
  （0/0 恒真假绿已堵）；④ 12 个关键模块导入 12/12 通过；
  ⑤ 安装态 `tests/run_all.py` 全绿（556 collected / 553 passed / 3 skipped）。
  验证后清理了跑测试产生的 `.pytest_cache`（安装态文件数回到 159，重新校验仍 CONSISTENT）。
- **Release Latest 指针修正**：v2.20.5/v2.20.6 为事后补建，`gh release list` 的 `Latest`
  标记曾误指 v2.20.5（GitHub 按创建时间而非版本号排序）⇒ 已 `gh release edit v2.20.7 --latest`
  正位。
- **工程陷阱留痕：docs-only 提交也会造成安装态漂移**。本条补记本身写进 `CHANGELOG.md`
  之后，`install_state_check.py` 立即从 CONSISTENT 回到 DRIFT（1 项：`CHANGELOG.md`
  内容陈旧）——因为 `CHANGELOG.md` **是分发资产**，源码侧一改、安装态就滞后。
  ⇒ **正确顺序：安装态同步必须是「所有提交都落定之后」的最后一个动作**；任何在其后
  的提交（含纯文档）都要重跑同步。本轮已按此顺序二次收敛（同步 HEAD 版 `CHANGELOG.md`
  后复测 CONSISTENT / 159 文件全一致）。
  ⇒ 反向推论（供后续排期参考）：`04-test/` 与 `.harness-kb/` 不在分发口径内，改动它们
  **不会**造成安装态漂移；**只有分发包内的文件改动才会**。

## [2.20.6] — 2026-12-01 ★N2 补跑闭环：溯源表多命中歧义 + sections 模式 design 缺失假绿（两条真缺陷）

> 审计报告 N2 项补跑（v2.20.3 首轮四成员分线因 429 中断）：`check_manuscript.py` 与
> `contract_check.py` 的逐判据审计，主理人独立完成（范式同首轮：机械核对 + 沙箱负控制实证）。
> 结论：**2 条真缺陷已修 + 3 条低危观察项登记**（详见 `04-test/全库代码审计报告-2026-11-29.md` N2 节）。

### Fixed
- **C2 `check_manuscript.check_provenance` 溯源表多命中歧义**：`glob` 结果无排序、
  无多命中防护，静默取 `hits[0]`。`Path.glob` 返回顺序 = APFS 目录项哈希序 ⇒
  交付/ 下新旧两份溯源表并存时，判据基于哪份完全由目录项顺序决定——同一工作区
  两次运行结论可翻转；端到端复现好稿遇旧版排前 → `--strict rc=1` 假红。
  现多命中 → `exit 2` 报重名清单（与 `find_delivery` 同款 fail-closed 纪律）。
- **C1 `contract_check --mode sections` 在 chapter_design.md 缺失时假绿**：
  `_section_numbers` 静默吞 ImportError/解析失败返回 `[]` ⇒ targets=[] ⇒
  「应产出零项」被判 PASS rc=0。chapter_design.md 是上游 architect 契约产物，
  writer 验收时缺失 = 上游断裂，门禁必须 exit 4「判据没跑」而非绿灯
  （与 v2.20.4 D8 8b 同款根病：SSOT 不可用 → 静默跳过）。

### Added
- `test_check_book.py` +1：溯源表重名 → rc=2（真实 assemble 链路注入重名表）。
- `test_wave_state.py` +3（`TestN2SectionsModeFailClosed`）：design 缺失→exit 4 /
  在+零交付→MISSING / 在+已交付→PASS（防误伤正向对照）。

### Verified
- 本地 `run_all.py` 全绿（10 机械门禁 + 静态契约 + pytest **537 passed / 3 skipped**，
  collected 540）；pyflakes 零告警；新用例 3/3 连跑绿。
- N2 观察项（低危登记不修）：`_embedded_writers` 的 `errors='ignore'`（语义合理降级，
  无假绿通道）；`check_manuscript` 裸 `read_text`（有 `is_file()` 守卫 + OSError
  traceback 退出 fail-closed）；`check_r5_score` rubric 导入失败降级（4.14b/c/d
  独立重算仍在）。将来统一接 `_common.read_text` 时一并收口。

## [2.20.5] — 2026-11-30 ★T4 并发加固：tmp 名带线程 id + e3-state.json 专属锁（堵借锁漏洞）

> 审计报告 `04-test/全库代码审计报告-2026-11-29.md` 的 T4 项（潜在加固项）。原定级
> 「非活跃缺陷」（调用点全在锁内），按管家节点裁决做防御性加固，并连带堵掉试跑时
> 发现的跨文件借锁隐式契约。

### Fixed
- **`progress._atomic_write` tmp 名补线程 id**：`.tmp<pid>` → `.tmp<pid>.<线程id>`。
  病史：只含 pid 时，同进程多线程并发写同一目标会撞同一个 tmp 名（一个线程
  `os.replace` 掉 tmp 后，另一个再 replace 就抛 `OSError: [Errno 5] No such file
  or directory`，实测 8 线程×15 轮裸写 7 例）。pid 保留 ⇒ 跨进程场景仍安全。
- **`e3_window._save_state` 补 `e3-state.json` 同文件专属锁**：此前写 e3-state.json
  却依赖外层锁 e3-window.json（跨文件借锁的隐式契约）——当前只有 record/probe 一条
  写路径故安全，但将来新增独立写入口极易漏锁。现锁序固定（window → state），全仓
  无反向获取路径 ⇒ 无死锁风险；flock 同进程不同 fd 间互斥已由 A5 用例实测背书。

### Added
- `test_concurrency_regression` 新增 3 例（共 25 → 28）：
  - **A8** 裸并发 `_atomic_write`（绕锁 8 线程×20 轮）零异常、零残留 tmp，含形态断言
    （源码必须含 `threading.get_ident()`）防回退；
  - **A9** `_save_state` 必须自带 `_file_lock(_state_path(...))` 结构契约；
  - **A9b** 并发 record 不同 cid ⇒ e3-state.json 全部条目在、状态均 CLOSED（行为级）。
- 负控制自证：tmp 名回退 → A8 立；state 锁移除 → A9 立（两条均实测立红后生产代码
  逐字节还原）。A6 docstring 同步（「生产路径不可达」的表述已成历史）。

### Verified
- 本地 `run_all.py` 全绿（10 机械门禁 + 静态契约 + pytest **533 passed / 3 skipped**，
  collected 536）；pyflakes `scripts/ tests/` 零告警。

## [2.20.4] — 2026-11-30 ★F3 读端三态契约：堵住「读不出来 = 空文件 = 绿灯」这条假绿通道 + 死函数清理（D1/D2）

> 审计报告 `04-test/全库代码审计报告-2026-11-29.md` 的 F3 项。四个门禁脚本各自手抄的
> `_read()` 把**读取失败**与**文件不存在**一起压成空串；空串在下游等价于「该文件没有任何
> 可判定内容」⇒ 判据零命中 ⇒ 门禁绿灯。本版把读端收拢为 `_common.read_text()` 单点实现
> （``str`` / ``None`` / 抛 `ReadError` 三态），四个脚本一行接入，全部调用点按缺席/故障分治。

### Fixed
- **F3 读端 SSOT（新增 `_common.read_text` / `ReadError`）**：`_read(p) -> str | None`，
  读不出来抛 `ReadError` 而非返回空串。四个脚本的 `_read` 改为薄封装，实现单点、修一处全修。
- **假绿实证（修复前 → 修复后）**：

  | 场景 | 修复前 | 修复后 |
  |---|---|---|
  | `check_doc_consistency`：37KB 核心成员文档 `chmod 000` | **rc=0，D1–D8 全绿** | rc=2，报出文件与 `PermissionError` |
  | `check_redlane_registry`：`plugin.json` 前置非法 UTF-8 字节 | **rc=0，R1–R6 全 PASS** | rc=2，报出文件与 `UnicodeDecodeError` |
  | `check_skill_frontmatter`：`SKILL.md` 非法编码 | rc=1，误报「文件为空」+「缺记录节」双缺陷 | rc=2，「读取失败（判据没跑）」 |
  | `check_test_prompts`：`SKILL.md` 非法编码 | rc=1，误报 T5「引用了不存在的标识」 | rc=2，同上 |

  前两行是真假绿（故障被吞成绿灯）；后两行是假红 + 误诊（把环境故障报成内容缺陷）。
- **`check_doc_consistency` D8 8b 断口**：`count_run_all_steps()` 返回 `None`（SSOT 不可用）时
  整条判据被 `if run_steps is not None:` **静默跳过** —— SSOT 缺失反而绿灯。现改为显式 FAIL
  「本地门禁条数 SSOT 不可用，判据失效」。
- **`check_doc_consistency` D8 `except` 分治**：`except Exception` 会把 `ReadError` 吞成
  「D8 判据执行异常」这条内容层 FAIL，掩盖真实的环境故障。现前置 `except ReadError: raise`，
  由 `main` 统一出口为 exit 2。
- **`check_doc_consistency` D5/D6 变量泄漏**：D6 的 `body = text.split(...)` 依赖同名局部变量，
  `text` 在 D6 作用域内已不再赋值 ⇒ 会用到 D4 循环残留的**上一个文件全文**（实测报出
  「`.cursor` 在表中被提及但无归属行」这种凭空错误）。现统一为 `po_text`。

### Added
- `tests/test_doc_consistency.py` 增 3 例：`ReadError` 必须抛出 / 不存在必须返回 `None` /
  本地 SSOT 缺失时 D8 必须 FAIL。
- `tests/test_check_redlane_registry.py` 增 1 例：核心声明文件非法编码 ⇒ exit 2 且不出现 `[PASS]`。
- README 增「门禁脚本读端契约」节，显式登记 `_read(p) -> str | None` 签名与三态语义。

### Removed
- **D1 `install_state_check.py` `snapshot_path()`**：零调用死函数，且**与真实行为矛盾**——
  实现硬编码 `return plugins_root / 'install-state.json'`，入参 `report` 完全未使用；而 CLI 实际
  走 `--snapshot <用户传入路径>`（docstring 示例为 `运行态/install-state.json`，与前者是**不同位置**）。
  该函数无 B9「公共 API 保留」裁决（与 D3 的 3 个保留函数明确区分）⇒ 留存只会诱导误用指错路径，删除。
- **D2 `contract_check.py` `_scan_glob()`**：零调用死函数，是路径归一化重构后的孤儿——现判定逻辑
  改为对 `produces` / `present` 列表直接 `fnmatch` 匹配，不再需要「扫盘找实际文件」这条独立通道。
  同样无 B9 注释。删除后 `fnmatch` 仍有 14 处使用点，`_norm_path` 仍有真实调用，
  无悬空 import。
  ⚠️ **2026-12-02 订正**：此处原写「`_match_glob` / `_norm_path` 均有真实调用
  （`contract_check.py:817/819/888`）」——**该表述有误**：`817/819/888` 是
  `_norm_path` 的调用点；`_match_glob` 自 v2.20.4 起已无任何调用点
  （其唯一调用点 `:656` 在 eef8977 引入时的路径归一化重构中被内联为
  `fnmatch.fnmatch` 直调）。该函数已于 v2.20.7 作为零调用孤儿一并删除。
- **包外消费者核验依据**：全仓全类型 `grep` 仅命中定义处；两脚本为 `scripts/` 下独立 CLI，
  包内无 `pyproject.toml` / `setup.py` / `entry_points` / `console_scripts` 暴露 ⇒ 不存在以 import
  形式消费这两个符号的包外路径。

## [2.20.3] — 2026-11-30 ★全库审计闭环 + 代码级静态检查门禁 + CHANGELOG 版本史归并

> 来源：`04-test/全库代码审计报告-2026-11-29.md`（主理人独立静态扫描；四名成员分线因 429 中断，
> 报告已标注哪些结论未经交叉验证）。本版闭环其中「已确证且可安全修复」的 9 项，
> 并新增 CI 代码级静态检查门禁（T1），防止 B1 这类「未定义名」缺陷再次长期潜伏。

### Fixed
- **B1 `check_manuscript.py`**：`except TimeoutExpired:` → `except subprocess.TimeoutExpired:`。
  该名字从未 import；而 `except` 子句**只在异常真的发生时才求值** ⇒ 平时完全隐形，
  一遇降级直执行超时反而抛 `NameError`，把「可诊断的降级」变成「不可诊断的崩溃」。
  （同文件另一处早已写成带前缀的正确形式，属漏写。）
- **B3 `trace_schema.read_trace_lines`**：合法 JSON 但**非 dict** 的行（`123` / `"abc"` / `null` / `[1,2]`）
  此前既不计坏行、也不剔除，直接进 records ⇒ `budget_guard.compute_budget` 与
  `record_trace tokens` 实测 `AttributeError` 崩溃、`contract_check` 静默丢弃。
  现计坏行并剔除；改在 SSOT 读端 ⇒ 四个下游一次性受益，返回签名 `(records, bad)` 不变。
- **B2 `scheduler.py`** docstring：补退出码 `5`（波次状态落盘失败）声明——此前实现处注释称
  「退出码严格对齐文档」，文档却无此码，属自相矛盾。
- **I2 `check_manuscript.py` 4.12 判据**：docstring 曾声明「溯源行数 == 唯一标识符数」这一
  **从未实现**的更严口径（实现只做覆盖判定 `cover_ok = not uncovered`，另 `n_rows` 算出即弃）。
  现按实现对齐 docstring（并说明该更严口径为何不宜硬比：同一标识符可分行记录），删除 `n_rows`。
- **I3 `_exit_codes.py`**：自称退出码 SSOT 却漏收在用的 4/5 ⇒ 补 `EXIT_EXTERNAL_TOOL`(4，
  外部工具失败) 与 `EXIT_STATE_WRITE`(5，波次状态落盘失败)，使 0–5 全覆盖。
- **R4 pyflakes 告警清零（26→0）**：19 处 `f"..."` 无占位符删 `f` 前缀；两处 python-docx
  「探测型 import」（带 `# noqa: F401`，但 pyflakes 不读 noqa）改用 `importlib.util.find_spec`；
  `compute_metrics` 的 `_guard_applied`/`_g` 死代码块删除（全仓零使用、`main` 不依赖 `_common`）；
  `metrics_baseline` 的 `p_lst` 不接返回值；`build_manuscript` 的 `qn` 同名 import 改别名 `_qn`
  （分属不同函数，pyflakes 误报遮蔽）；`tests/` 6 处死变量清理、`test_protocol_eval` 删掉
  `pytest_main() if False else 0` 的坏 `__main__` 块。
- **B4 `e3_window.py`**：删未使用 `import os`。**B5 `stt.py`**：删未使用 `ed = resolve_expert_dir()`。

### Added
- **B3-R `tests/test_concurrency_regression.py`**：新增 D4/D5 两用例（非 dict 行计坏行、
  两个直接受害下游不再崩），并改 C4 的负控制定位方式；回退 B3 后 D4/D5 立即立红。
- **T1 代码级静态检查门禁（`.github/workflows/harness-gate.yml`）**：新增
  「代码级静态检查（pyflakes）」step，跑 `python3 -m pyflakes scripts/ tests/`。
  此前 CI 只有「文档声明↔脚本实现」反查（`check_declaration`）与 pytest，没有代码级检查 ⇒
  B1 的 undefined name 长期潜伏。**CI 步数 30 → 31**（README 计数经 D8 自动抓出并同步）。

### Changed
- **C1 CHANGELOG 版本史归并**：CHANGELOG 曾有 **6 个并存 `[Unreleased]` 段**（2026-11-04 的
  诊断批 B4/B3、P0 观测补齐、P1 执行体、B1–B6 批次 + v2.0.0 时代 1 段 `Planned`），其内容均已于
  v2.6.0 及之前版本实现并发布（v2.6.0 正文即引用「B4 的节级拓扑波次」），却从未转正式版本号 ⇒
  版本史被割裂。现整体迁出至 `docs/00_archive/CHANGELOG-历史Unreleased归档.md`（原文照录），
  CHANGELOG 原位仅留一条 `[历史归档]` 指针。CHANGELOG 行数 2794 → 2270。

### Verified
- **pyflakes 零告警**（`scripts/` + `tests/`）；`compileall` 全通过。
- **D8 实战验证**：加入 pyflakes step 后 step 数 30→31，D8 **立即报出**
  `README.md:5 声明 30 步，实际 31 步` ⇒ 修正 README 后 8/8 通过（证明 D8 对计数漂移确有牙齿）。
- 独立复核（2026-11-30）：`pytest tests/` **526 passed / 3 skipped**；八道门禁 RC=0
  （doc_consistency 8/8 · md_links 54 md/380 条 0 断链 · declaration TECH_DEBT=0 ·
  cross_refs 0 死链 · manifest_sync 33/33 · vendor_core 6/6）。
  ⚠ 可复现的环境坑：若 `TMPDIR` 落在受限沙箱（`pytest-of-*` 由沙箱 shim 接管），
  `tests/test_md_links.py` 整组以 `FileExistsError` error——**是环境问题不是本批回归**；
  指定可写 `TMPDIR` 后该文件 **12/12 通过**。

## [2.20.2] — 2026-11-27 ★P3.5 遗留闭环（计数类事实声明门禁 D8 + 并发安全原语回归用例 + PK-TEST-01 晋升）

### 背景
v2.20.1 发布后主理人按 SOP 做遗留裁决，本轮闭环 v2.20.1 `open_items` 的两项具体缺口：

1. **计数类事实声明仍无机械门禁** —— 该类声明的**历史病灶**是
   `references/decision-lanes.md:46` 的「CI 23 步全绿」（v2.11.0 引入，真值 30 步）。
   **★主理人复核更正本条事实（勿再沿用旧表述）**：该处**已在 v2.20.1（`2e197a5`）
   由人工修掉**（v2.20.1 CHANGELOG「Fixed — 红道链事实漂移」条明载），
   **并非「从未更新」**。但人工修一处 **≠ 根治**——同一形态的声明仍散布在活资产中
   （如 `README.md:5`「CI 门禁 30 步全绿」），**无任何机械判据守护**：
   D1 门禁只管 `task_type` 计数，管不到「CI 步数 / 本地门禁条数」这类计数声明 ⇒
   计数漂移随时可能复发（D8 的存在意义正在于此）。
2. **并发安全原语零回归用例** —— `e3_window` / `metrics_baseline` / `budget_guard`
   三个脚本承载运行态写入，v2.19.0 修过三类真实并发缺陷（R-B1 丢记录 / R-B3 TOCTOU
   重复基线 / R-B2 静默吞坏行），但**修复本身零回归用例** ⇒ 一旦被改坏（锁被摘除、
   语义被放宽），无任何门禁会红。

### Added — D8 判据：计数类事实声明与 SSOT 一致（`scripts/check_doc_consistency.py`）
- **8a「CI/门禁 N 步」→ `.github/workflows/harness-gate.yml` 的 step 数**；
  **8b「本地机械门禁 N 条」→ `tests/run_all.py` 的 STEPS 长度 − 1**。
- **零依赖取数（关键约束）**：CI 的「文档一致性门禁」step 是**裸跑的**（该 step 无任何
  `pip install` 前置，PyYAML 装在后面的 step）⇒ 顶层 `import yaml` 会让 CI 直接
  ImportError 崩掉。两个取数器（`count_workflow_steps_per_job` /
  `count_run_all_steps`）全部用纯文本/AST 解析，**不依赖任何第三方库**。
- **取数本身也会漂移（实测教训）**：`^\s*- name:` 正则计 step 数会**漏计 2 步**——
  workflow 前两步是 `- uses: actions/checkout@v5` / `- uses: actions/setup-python@v6`，
  **没有 `name:` 字段** ⇒ 该正则只数到 28，真值 30（仓库 `04-test/一致性审计报告.md:63`
  早已记载此陷阱但未被继承）。改用**按 `jobs.<job>.steps` 分块计数**，实测与
  `yaml.safe_load` 在单 job 与多 job 模拟下完全一致。
- **强语义绑定（可靠性优先于覆盖面）**：只认「主题词 + 计数」**成对固定搭配**，
  而非「行内有数字 + 行内有 CI 词」。实测扫描面内 12 行命中，**仅 1 行是真目标**
  （`README.md:5`），其余 11 行是误伤候选（「§2 Step 4」「门禁 4.11」「checklist（7 项）」
  「13 态强制门禁链」「check_cross_chapter.py（共 6 项）」…）⇒ 粗匹配必然误伤。
- **⚠️ 一次致命的假门禁（已修，附回归护栏）**：prefix 判定初版用 `[A-Za-z]\d*\s*$`，
  而 `\d*` **可为空** ⇒「CI 」「ci 」「run_all 」这类**语境主语**被误判成编号而滤掉
  ⇒ **真实病灶原文「CI 23 步全绿」根本抓不到**，门禁沦为假绿。改为
  `_d8_is_number_prefix()` + 语境词白名单（`_RE_D8_CTX_WORDS`）。**独立验证**：注入
  原始粗规则后，负控制用例立即立红（`test_d8_catches_stale_ci_step_count` FAILED）。

### Added — 并发安全原语的负向回归用例（`tests/test_concurrency_regression.py`，20 例）
- 覆盖三个原语的并发语义：`e3_window`（同 cid 窗口不丢记录）、`metrics_baseline`
  （同章不写重复基线）、`budget_guard`（坏行计数不被吞）。
- **每个用例都配负控制**：只有正向断言的用例证明不了门禁有牙齿——断言可能恒真。
  负控制让**同一段判据**在「机制被破坏」时明确失败。
- **负控制用沙箱副本，绝不改生产代码**：改真实包 + `try/finally` 还原的坑——进程被
  SIGTERM 杀死时 finally 不执行，破坏样本会**永久留在生产资产里**（本仓已实际发生过）。
  一律把整个 `scripts/` 复制到 `/tmp` 沙箱下再改，物理上不可能污染生产资产。
- **并发必须确定性，不能靠运气**：「跑得够多总能碰上竞态」是错误做法（实测：去 flock
  后单轮约 40% 概率凑巧只写 1 行 ⇒ 负控制时红时绿）。本文件用**跨进程文件屏障** +
  进程内 `threading.Barrier` + **人为放宽竞态窗口**（正例与负控制注入同一个放宽）
  ⇒ 被测变量恒为「有没有锁」这**一个**。
- **D 组「负控制自证」**：把负控制本身当作被测对象。若负控制注入后正例仍通过，说明
  **负控制是空的**（比没有负控制更糟——给人「已覆盖」的错觉），本组让这种情况显式失败。

### Fixed — 并发负控制的跨平台 flaky（★v2.20.2 发布后 CI 首次运行即暴露）
- **症状**：v2.20.2 首次 push 的 GitHub Actions（`ubuntu-latest`，**2 vCPU**）红在
  `test_A2_multiprocess_same_cid_negative_control_breaks_lock` /
  `test_A6_threaded_same_cid_negative_control_breaks_lock` /
  `test_D1_e3_window_negative_control_assertion_actually_fails` 三例，
  报错「负控制失效：去掉 _file_lock 后窗口仍有 3 条（期望 < 3）」。
  **本地 macOS 8/8 连跑全绿，CI Linux 上必红** ⇒ 典型的跨平台 flaky。
- **根因（两处，均为实测定位）**：
  ① **e3_window 的负控制缺少竞态窗口放宽**。`metrics_baseline` 有
     `_widen_race_window`（把「查重→追加」窗口人为放大），但 e3 的
     「读-改-写」窗口**没有对应装置** ⇒ 负控制只能靠「起跑屏障同时开始」，
     而起跑屏障**不保证同时到达读-改-写窗口** ⇒ 在 2 vCPU runner 上各进程
     错开执行，反而每个都完整写入了 1 条 ⇒ 落盘窗口 3 条 ⇒ 负控制立不了红。
  ② **放宽点放错了位置（更隐蔽）**。初版把同步点放在 **`_load` 之后**（读后），
     实测**仍然 flaky**：无锁时最终落盘是**最后一个写入者**的内容，读后同步
     时 N 个进程都读到同一份旧状态、各自算出 1 条，但「谁最后写谁赢」⇒
     落盘条数取决于写入顺序，可能是 1 条也可能是 3 条。实测错开 200ms 时
     读后同步仍假绿。
- **修法**：新增 `_widen_e3_race_window`（进程内线程屏障）+ `_E3_WORKER` 内的
  跨进程文件屏障，**同步点落在 `_save`（写盘前）而非 `_load`（读后）**——
  写前同步 ⇒ N 个进程全部完成「读-改」后一起等 → 全部放行 → 全部写**同一份**
  「1 条」的内容 ⇒ 落盘**必然**是 1 条 ⇒ 负控制**必然**立红。
  跨进程版另加 `timeout.flag`：有锁时第 1 个进程进临界区后宣告「锁在起作用」，
  其余进程立即放行（不等满超时）⇒ 正例不被拖慢。
- **⚠ 纪律**：正例与负控制注入**同一个**放宽 ⇒ 被测变量恒为「有没有
  `_file_lock`」这**一个**，放宽本身不改变判据语义。
- **验证（模拟 CI 的 2 vCPU 错开条件，0～500ms 全覆盖）**：无锁负控制**恒红**
  （窗口=1）、有锁正例**恒绿**（窗口=3），14 组全部符合预期；本地 5/5 连跑全绿。

### Fixed — D8 的 SSOT 口径与 `run_all.py` 运行时输出对齐（主理人复核发现）
- **判据自身会制造假红**：8b 初版取 `len(STEPS)`=11，而 `tests/run_all.py:60` 的运行时
  print 输出 `len(STEPS) - 1`=**10**（末位「静态契约」步按 run_all.py docstring 计入
  ②「静态契约评测」而非 ③「机械门禁」）⇒ 两个 SSOT 口径不一致 ⇒ 文档写
  「本地机械门禁 10 条」（与 run_all.py 自述一致的**正确**表述）会被 D8 误判红。
- **裁决**：8b 取 `len(STEPS) - 1`，与运行时 print **完全同源**；并在
  `tests/test_doc_consistency.py` 补「口径未对齐」负控制（注入 `len(STEPS)` 后必须立红）。

### Fixed — 新增判据必须同步「判据条数断言」（D13 信号第 8 类）
- D8 引入后 `tests/test_doc_consistency.py` 的 `test_gate_has_seven_criteria` 仍写死
  7 条 ⇒ 全量 pytest 因 `Extra items in the left set: 'D8'` 报红。断言已改为 8 条，
  并补 D8 的 5 个用例（负向×2 + 正向防误伤×2 + SSOT 非硬编码×1）。
- **负控制必须用真实病灶形态**：若写成「CI 门禁 23 步」（语境词在中间）而非真实病灶
  「**CI 23 步全绿**」（紧邻），则判据里「语境主语 vs 编号」那条严格规则即使失效
  也照样绿 ⇒ **负控制失真**。已实测验证两种形态的红绿差异。

### Changed — 知识底座（`.harness-kb/`，gitignored 本地底座，不入库不进分发包）
- **`PK-TEST-01` 由 candidate 晋升 promoted**（复现 6 → 8）：原裁决的阻塞项是
  「首条 D13『并发用例仍缺』至今未闭环」——现已补 `tests/test_concurrency_regression.py`
  （20 例，每例配负控制，含 D 组自证与 A7 生产代码零污染守护）。
- **`_state.json` 的 `open_items` 更正**：原表述「计数类事实声明仍无机械门禁守护」**过宽**
  （静态契约计分项已由 F32a 守护、版本号/技能数/体积已由 M10a/b/c 守护）⇒ 改为
  记录三个**具体**的已知边界：D8 覆盖面边界（只扫活资产 `.md`，中文数词不在量词表）、
  与既有守护的分工边界、以及 8b 口径与 `run_all.py` 的耦合目前无机械守护。

### Verification
- **门禁自测**：`tests/test_doc_consistency.py` 24 passed；D8 负控制独立注入验证有牙齿
  （注入原始粗规则 ⇒ 立红；注入口径未对齐 ⇒ 2 例立红）。
- **并发用例**：20 passed，**8/8 连续连跑全绿**（每次 24–37s）；修复 CI 跨平台
  flaky 后再次 **5/5 连续连跑全绿**（每次 ~47s）。
- **跨平台 flaky 复现与修复验证**：模拟 CI 的 2 vCPU 进程错开条件
  （0/50/100/150/200/250/300/400/500ms 共 9 组）⇒ 无锁负控制**恒红**（窗口=1）、
  有锁正例**恒绿**（窗口=3）；修复前在同条件下负控制假绿。
- **三组负控制独立验收**（主理人亲自注入生产代码副本，非采信自报）：
  摘 e3_window 的 `with _file_lock(...)` ⇒ **8 failed**；摘 metrics_baseline 的
  `fcntl.flock` ⇒ **5 failed**；摘 trace_schema 的 `bad += 1` ⇒ **4 failed**。
  注入后生产文件 md5 全部还原一致。
- **D1–D7 输出逐字节不变**：D8 落地前后对比（git stash）门禁输出一致 ⇒ 零回归。

### Known Limits（如实声明，不掩饰）
- **★新发现的活跃缺陷（本轮不修，交下一轮闭环）**：`scripts/trace_schema.py` 的
  `read_trace_lines` 只把**非 JSON 行**计为坏行（`except JSONDecodeError: bad += 1`）；
  **合法 JSON 但非 dict 的行**（`123` / `"abc"` / `null` / `[1,2]`）**既不计坏行、
  也不被剔除**，仍被 append 进 records ⇒ 下游按 dict 取键时
  `AttributeError: 'int' object has no attribute 'get'` **崩溃**。实测复现
  （5 行混合输入 ⇒ `bad=1`、records 含 4 个非 dict）。属独立缺陷类，超出本轮
  「D8 + 并发用例」两项任务范围 ⇒ 本轮只记录不修（避免扩大变更面），
  已记入 `.harness-kb/mode2-log.md` 与 `_state.json` 的 `open_items`。
- **D8 覆盖面**：只扫 `_iter_md` 覆盖的**活资产 `.md`**（agents/skills/references/scripts
  + README/CONTRIBUTING/AGENTS.md），**不含** `tests/*.py`、`docs/`、`04-test/`；
  `CHANGELOG.md` / `skills/SKILL_CHANGELOG.md` 走免检通道（照抄旧数字是证据要求）。
  ⇒ 中文数词形态（如「十道机械门禁」）不在量词表（计分项/步/条）内 ⇒ 抓不到。
  若将来扩到 `.py` 扫描面，须先给 `scripts/check_doc_consistency.py` 自身加豁免——
  其注释里有 4 处「CI 23 步全绿」反例文本，会自指误伤。
- **`progress.py:187` `_atomic_write` 潜在加固项**：tmp 文件名只含 `os.getpid()`、
  **不含线程 id** ⇒ 同进程多线程并发写同一目标时撞名（实测 8 线程 7 例抛
  `OSError: [Errno 5]`）。**生产路径不可达**（`_atomic_write` 全部 5 个调用点均在
  `_file_lock` 内，锁内单线程）⇒ 定级「潜在加固项」非活跃缺陷；但它使「用线程测
  e3_window」不可行（并发用例必须用多进程）。

## [2.20.1] — 2026-11-27 ★P3.5 遗留裁决闭环（注释影响面更正 + 红道链事实漂移 + 测试数字勘误）

### 背景与勘误（实测）
v2.20.0 发布后主理人按 SOP 做**遗留裁决**——逐项复核上一轮上报但未落盘的遗留条目，
并对**已发布资产**做事实性核查。本轮共 6 项：5 项事实/表述缺陷闭环 + 1 项历史数字勘误。

> **背景与勘误（实测）**：v2.20.0 条目的 Verification 节记 `pytest 490 passed / 3 skipped
> （493 collected）`，而**同一次发布**的 commit message 记 `498 passed / 3 skipped
> （501 collected）` —— 同一发布内 CHANGELOG 与 commit message **自相矛盾**。
> 经 `git worktree add` checkout 到 `c932e2b` 时点实跑全量（501 collected），
> 权威数字为 **498 passed / 3 skipped（501 collected）** ⇒ **commit message 正确，
> CHANGELOG 数字系错记**。按仓库既有勘误范式（不抹原文，另起勘误说明，
> 见本文件「批次 2」段的「背景与勘误（实测）」块），**v2.20.0 条目原文保持不改**，
> 闭环以本条目为准。

### Fixed — 注释影响面更正（1 项，主理人自引入）
- **`scripts/check_doc_consistency.py` `_iter_md` 分支 B 注释**：v2.20.0 修复「分支 B 漏
  `IMMUNE_FILES` 检查」时，主理人所写注释称影响面为「**D1+D2**」，但 `_iter_md` 实为
  **D1/D2/D3/D4 四条判据的唯一扫描入口**（调用点 334/349/358/377；D5/D6 直读
  `references/path-ownership.md`、D7 直读契约 JSON，均不经此函数）⇒ 原注释**少报两条**
  （D3/D4）。同一事实的同源表述在 `tests/test_doc_consistency.py:377`（模块注释）与
  `:406`（断言消息）亦有两处，一并更正为 **D1–D4**。注释内补记「为什么是 D1–D4」，
  防后续维护者再次少报/多报影响面。**纯注释改动，零行为变化**（改前/改后门禁输出
  逐字节一致）。

### Fixed — 红道链事实漂移（2 项，主理人独立复核发现）
- **`references/decision-lanes.md:46`「CI 23 步全绿」**：实测 `harness-gate.yml`
  `steps_total = 30`（`README.md:5` 已正确写「CI 门禁 30 步全绿」）。git 追溯该数字自
  commit `20c6f5a`（v2.11.0）引入后**从未更新** ⇒ 长期滞后。**不改为硬编码「30 步」**
  （否则重蹈 v2.20.0 修 DEF-4 的覆辙），改为**动态表述**「CI 全绿（门禁 step 数以
  workflow 实测为准）」。
- **`references/decision-lanes.md:46`「SKILL_CHANGELOG 登记」**：根目录**不存在**
  `SKILL_CHANGELOG.md`，真实路径为 **`skills/SKILL_CHANGELOG.md`**（`git ls-files`
  确认在库随包分发）→ 修正为完整路径。

### Fixed — 本地回归入口数字漂移（1 项，主理人独立复核发现）
- **`tests/run_all.py` 头部 docstring 三处硬编码**：①「静态契约评测（282 计分项）」——
  实测 `total_checks = 330`；②「十道机械门禁」——实测 `STEPS` 共 **11** 条（该「十道」说法
  自 commit `f566c34` 写下后，v2.18.1 加入「链接核验」未同步）；③「只单跑 2 个 pytest
  文件」——实测 CI `harness-gate.yml` 引用 **6** 个。三处**一律改为动态表述**
  （「以评测器输出为准」/「以本文件 STEPS 为准」/「以 workflow 实际引用为准」），
  不写死新数字——否则只是把同一个坑推迟一版。
- **`tests/run_all.py:59` 运行时 print 输出「10 机械门禁」**：与 docstring 同根因但**位于
  可执行路径**（只改文档不改运行时输出，缺陷仍在）→ 改为 f-string 动态计算
  `len(STEPS) - 1`。实测：临时追加一条 step ⇒ 输出自动变 11；还原 ⇒ 回到 10。

### Fixed — 知识底座失效指针（1 项，主理人独立复核发现）
- **`.harness-kb/learnings.md` / `mode2-log.md` 协议指针全部失效**：两文件头部引用的
  `coding-prompt/references/evolution.md`、`coding-prompt/references/learnings.md`、
  `coding-prompt/SKILL.md` 及 `agents/_harness_kb_init.py` —— 经 `git log --all` 核实
  **在整个 git 历史中从不存在**（`coding-prompt/` 目录从未有过），属**失效指针**。
  改为如实陈述：D11–D16 信号由 Mode 2 运行时追加至 `mode2-log.md`，PK 晋升由主理人裁决。
  另将 mode2-log 中累计 **6 次**的 `D13-缺回归测试` 信号按同根因判定**晋升为
  `PK-TEST-01` 候选**（`.harness-kb/` 为 gitignored 本地底座，不入库、不进分发包，
  不影响版本同步）。

### Verification
- pytest **499 passed / 3 skipped**（502 collected）；`run_all.py` 11 步门禁全绿（步数以该文件 STEPS 为准）；
  静态契约 1.000；路由 63/63；文档一致性 7/7；链接 0 断链；学科中立 FAIL 0；
  manifest 33/33；版本自洽 R1-R5 / R6 PASS。
- 负向对照：摘除 `_iter_md` 分支 B 免疫检查 ⇒ `test_iter_md_skips_immune_files_in_both_branches`
  **立红**（证明用例非空转）；恢复后 7/7 全绿。
- 历史追溯留证：`git worktree` checkout `c932e2b` 实跑全量 = 498/3（501 collected），
  坐实 v2.20.0 CHANGELOG 数字错记；临时 worktree 已清理。

## [2.20.0] — 2026-11-27 ★P3.5 审计遗留缺陷闭环（4 项漂移修复 + 2 项门禁盲区根治）

### 背景
v2.19.1 发布后主理人按 SOP 做**三源对账**（`_state.json` 声明 vs 成员回传 vs 落盘实物），
发现状态机记 `P4-done / open_items=[]`，但**实物层面 P3.5 审计遗留缺陷并未真正闭环**——
其中数项曾被记为「建议后续处理」而未落盘。本轮逐项复核、修复、回归，并发布。

### Fixed — 审计遗留漂移（4 项）
- **DEF-2** 分发包排除 `04-test/`：`scripts/package_release.sh` 排除清单追加流程留档目录
  （此前 zip 带入 3 条目成员报告）。zip 内 `04-test` 条目 4 → 0。
- **DEF-5** task-router 正文计数漂移：`skills/task-router/SKILL.md:10` 「17 个标准 task_type」
  → 「22 个」（与 §1 SSOT 表 22 类一致）。该项**审计员曾误报为「§1 表 17 行」而被驳回**，
  但正文残留确为真缺陷——驳回的是「表行数」结论，不是「正文数字」结论。
- **DEF-4** CI 注释漂移两处：workflow 头注「P0 阶段扩至 4 道」与实列 9 道族/30 step 不符；
  `:322` 注释「避免 282 计分项重复执行」与实测 330 不符 → 均改为**动态表述**（以评测器输出为准），
  杜绝硬编码数字再次滞后。
- **README 日期**：`2026-11-13` 经 git 历史追溯为 v2.15.1 引入的**固定基准日期**（历次 bump 保持
  不变），属既有约定而非漂移 → 判定**不改**。

### Fixed — 主理人独立复核追加（3 项，非审计员所报）
- **安装态检查器真残留漏报**（`install_state_check.py`）：剪枝常量 `EXCLUDE_DIRS` 是**双向**的
  （两侧共用），把「源码留痕但不进分发包」的目录塞进它 ⇒ 安装态侧的真残留被一并屏蔽
  （实测 cache_only=[] / EXIT=0 = 漏报）。改为**单向剪枝**通道 `SRC_ONLY_EXCLUDE_DIRS`：
  源码侧有/安装态无 ⇒ 不算漂移；安装态有/源码无 ⇒ 仍报 cache_only。覆盖 `04-test` 与
  `00_archive`（后者为**既存**同根因缺陷，本轮一并闭环）。
- **`_iter_md` 分支 B 免疫失效**（`check_doc_consistency.py`）：两条扫描分支是独立 if，
  分支 A 带 `IMMUNE_FILES` 检查、分支 B 漏掉 ⇒ 免疫承诺（CHANGELOG 照抄旧数字不参与判据）
  在分支 B 完全失效。当前 `SCAN_FILES` 恰不含免疫文件故**尚未发作**，但属埋雷（任何人把
  CHANGELOG 加入根文件扫描列表即静默漏检）→ 补齐 + 回归锁定。
- **负向测试污染生产资产**（`tests/test_doc_consistency.py`）：D7 负向例直接改**真实包**的
  `references/member-contracts.json`，靠 `try/finally` 恢复——进程被 SIGTERM 杀死时 finally
  不执行，破坏样本**永久留在生产资产**（实测已发生：`fake-task-xx` 键残留致 D7 对真实包持续报红）。
  改为在**沙箱副本**上破坏，从根上杜绝污染。

### Fixed — 文档可执行性（2 项）
- **CONTRIBUTING.md clone URL 指向不存在的仓库**：`biodog/smart-textbook-team` 经 GitHub API
  实证 **Could not resolve**（实际为 `virologist/smart-textbook-team`）→ 修正。贡献者按原文
  克隆必然失败。
- **CONTRIBUTING.md 引用已不存在的脚本**：`tb-writer/scripts/validate_chapter.py`（`tb-writer/`
  目录 v2.19.1 已不存在）→ 改为真实可执行的 `scripts/check_manuscript.py --work-root … --chapter … --strict`。
  另修正「private pre-release」表述（仓库实为 PUBLIC，GitHub API 实证）。

### Added — 门禁盲区根治
- **D1 计数门禁量词面 + 语义面双补**（`check_doc_consistency.py`）：旧 `RE_TT_COUNT` 只认
  「类/种/-type」三种量词 ⇒「N 个标准 task_type」**整行零判定**（真实仓库带着该漂移跑门禁仍
  7/7 PASS = 假门禁）。现扩量词面 + 新增四态语义绑定（直邻/省略/异指/阈值豁免），
  避免只扩量词导致的误伤（「22 个成员」「13 类 skill」）。实测破坏 → D1 FAIL / 退出码 1；
  恢复 → 7/7 全绿。**同一缺陷第 2 次复发**（2026-11-12 审计 A3 修的是「15→17」措辞，
  未根治量词面）。

### Verification
- pytest **490 passed / 3 skipped**（493 collected）；`run_all.py` 12/12 门禁全绿；
  静态契约 1.000；路由 63/63；文档一致性 7/7；链接 0 断链；学科中立 FAIL 0。
- manifest 同步 33/33；版本七处 2.19.1 → 2.20.0 自洽。
- 负向对照：回退 D1 加固 → 正例立红；回退 `_iter_md` 免疫修复 → 新用例立红。
- 留档纪律：审计报告 / `SKILL.md:317` 历史变更行 / `docs/2026-11-12` 报告 A3 三处**保持原貌不改**
  （按留档纪律保留证据快照，闭环记录以本条目为准）；已验证 D1 对这些留档的豁免生效。

## [2.19.1] — 2026-11-24 P3.5 一致性审计收口（撞限重跑完成）

### 背景
v2.19.0 发布后按团队 SOP 补跑 P3.5 发布门禁审计（上轮撞限）+ 知识底座编译 + curator 语义审计。

### Fixed（审计发现，主理人核实后处置 4 项 / 驳回 1 项误报）
- **DEF-1** README 体积声明漂移：team-lead 35.7KB（v2.18.0 声明）→ 实测 36.9KB，更新声明。
- **DEF-4** CI 计数漂移两处：README「26 步全绿」→ 实际 30 步；workflow 注释「199 计分项」
  → 实际 330（test_smart_textbook_team.py total_checks 实测）。
- **DEF-3** 三份 04-test 成员报告含 `/Users/biodog` 宿主绝对路径（默认假设：脱敏入库保留
  流程证据，路径相对化为 `<PKG_ROOT>`/`~`；可推翻）。
- **驳回 DEF-5**：审计员称「§1 表 17 类 vs 声明 22」与实物不符——实测表 22 行 = 声明 22 类，
  判误报。

### Added — 知识底座（SOP §7 首次编译）
- `.wiki-creator/` 建立：2 主题页（retest-2026-11 事件 + concurrency-write-paradigm 方法，
  互链合规）+ 3 raw 源；lint 全清（0 orphans / 0 nonconforming / 0 schema drift）。
- curator 语义审计：0 矛盾 / 0 陈旧 / 3 不对题引用（F1「复用原语」以偏概全 / F2 退出码
  透传归属 / F3 learnings 同款措辞）——全部修正并记处置台账
  （`.harness-kb/knowledge-audit.md`）。

### Verification
- 版本七处 2.19.0→2.19.1；wiki lint 全清；三报告脱敏后仍为有效流程证据；
  DEF-5 驳回理由与实物证据（§1 表 22 行）已记录。
## [2.19.0] — 2026-11-23 ★全面复测闭环（13 缺陷修复 · 双 BLOCKER 并发安全根治）

### 背景
管家节点指令「全面复测：覆盖主要功能/关键流程/条件分支/边界/异常路径，迭代修复至全部稳定」。团队四维实测
（tester 380+ 用例 / reliability 故障注入 / 主理人 11 路独立核验）+ 主理人独立复现确认，共 13 项真缺陷。

### Fixed — 并发安全（2 BLOCKER，可靠性工程师发现、主理人双复现）
- **R-B1** `e3_window.py` 并发下熔断器静默失效：`_save/_save_state` 裸 `write_text`，并发读-改-写
  丢窗口记录——并发 3 次 E3 只记 1（STATE=CLOSED），串行则正确 OPEN。「最后一道安全闸」恰在
  并发常态（章节级并行调度）失效。修复：复用 `progress.py` 的 `_file_lock`(fcntl flock)+
  `_atomic_write`(tmp+os.replace)，record/probe 读-改-写全段纳锁，退出码经壳函数透传。
- **R-B2** trace 坏行静默丢弃（修复未传播）：H3 修复（2026-11-04）只落 `compute_metrics.py`
  一个读端；`budget_guard`/`record_trace tokens`/`contract_check` 仍 `except: continue`——
  300K token 报 STATUS=OK、硬上限不触发。修复：`trace_schema.read_trace_lines()` 共享读端
  （SSOT），4 读端统一；`budget_guard` 坏行>0 时 stderr 告警 + OK 结论抬一级 exit 1。

### Fixed — 状态机与语义（6 BUG）
- **R-B3** `metrics_baseline` 查重/追加 TOCTOU（锁外查锁内写）：并发 6 次 record 写 6 条重复
  ch01 污染 running mean。修复：flock 内完成 load→查重→append。
- **BUG-3** `progress.py book init --word-budget -200` 静默接受 → 下游 \d+ 解析整章消失、
  5.1 字数判据静默跳过。修复：入口拒绝负数（exit 2）。
- **BUG-1** `progress.py block/resolve` 缺 progress.md 时裸 FileNotFoundError 栈。修复：
  对齐 update/show/migrate 范式（中文诊断 + exit 2）。
- **BUG-2** `progress.py rejects` work-root 不存在时静默报 0（唯一违反「不得静默成功」）。
  修复：区分「路径不存在（exit 2）」与「已初始化无记录（合法 0）」。
- **#5** `watchdog --list` 只回显登记态（恒 RUNNING）不套超时阈值，与 `check_task` 矛盾
  （同任务一 RUNNING 一 DEAD），僵尸任务漏判。修复：增量 `timed_out=` 字段（check_task
  同语义），保留原字段不破坏下游解析。
- **#3** `progress.py show` 的「下次恢复」空指引（无下一相位，跳相位续跑必错）。修复：
  `NEXT_PHASE=` 按 PHASE_ORDER 推进语义推导（最后完成相位之后首个未完成；W2 跳相位
  实测 PROOFREAD-R4 DONE → NEXT=PROOFREAD-R5）。

### Fixed — 健壮性与声明（5 项）
- **R-B5** `stt.py _run()` 被调脚本缺失报解释器原话。修复：存在性前置检查 + 中文诊断 + exit 3。
- **R-B4** 只读目录/依赖缺失裸 Traceback。修复：`_common.guard_cli()` 兜底装饰器
  （PermissionError→exit 2 中文诊断、ModuleNotFoundError→exit 3 提示重装），已套
  record_trace/metrics_baseline/compute_metrics 三个本组入口。
- **BUG-4** `check_book.py` 5.3 detail 恒取分隔线 `====`（真实 FAIL/WARN 计数丢失）。修复：
  语义行提取（优先「FAIL N |」统计行）。
- **R-B7** install.sh/install.ps1 无 Python 版本闸门（声明 >=3.10 无检查，py3.9 装完即崩）。
  修复：双脚本入口闸门 + 安装建议。
- **R-B6** `progress.py` 半写行不识别 upsert 产生重复 phase 行。修复：upsert 前检测残行
  显式报错不静默新增。

### Fixed — 运行态目录声明与门禁口径（4 项）
- `.harness-kb/`/`.wiki-creator/`（agent-harness SOP 项目级运行态）四处声明：.gitignore /
  package_release.sh 排除（此前 zip 带入 5 条目泄漏内部流程状态）/ install_state_check
  EXCLUDE_DIRS / check_md_links SKIP_DIRS；`04-test/` 成员报告（流程留档，跨包引用）加入
  链接核验免疫与学科中立路径豁免。
- **MINOR-1** scheduler 章级模式不提示单章超预算（与节级 budget_degraded 口径不一致）→
  notes 告警。**MINOR-2** watchdog timeout 边界（timeout_s<=0 → timed_out=None 不可判定）。
  **MINOR-3** package_release.sh 加 --help。**R-M3** scheduler PHASE_ORDER 降级加 stderr 告警。
  **R-M4** 新增 requirements.txt（python-docx/PyYAML 软依赖 + pytest，分级注释）。
  **D4** CI step 名过时用例数标签改为动态表述（校验逻辑本就动态自洽）。

### Verification
- pytest 474 passed / 3 skipped（477 collected，run_all 收集数自洽 ✓）
- tests/run_all.py 12 步全绿；静态契约 1.0（score 0.9977→1.0）；学科中立 FAIL 0/WARN 6；
  链接核验 0 断链；红道 R1-R6 全 PASS；打包零混入（harness-kb/wiki-creator/00_archive/pycache=0）
- 13 项缺陷逐一负向复测转绿（原复现命令原样执行）；R-B1 三态机（CLOSED/OPEN/HALF_OPEN）
  冒烟无损；R-B2 四读端统一走 SSOT；vendor/shared-core C19 同步（11-22 另一工作流产物）
  经 sha256+防漂移门禁+上游逐字节三重验证后一并纳入。

## [2.18.2] — 2026-11-18 ★专家团内部功能测试（6 项实测 + 2 处修复）

### Fixed（实测发现并修复）
- **路由误派**：fuzz 抓到「题库里那道题答案错了」误路由 `assessment-generate`（非幂等增题 +
  quality-examiner 自审边界双违规）→ assessment-review 审查词表补「错/有误/答案不对/批改」，
  SKILL.md §4 +2 样例 / 影子实现 +2 KNOWN_SAMPLES +2 EVAL_CASES（61→63，1.000）。
- **安装态假漂移**：`install_state_check.py` 的 EXCLUDE_DIRS 补 `00_archive`——该目录 git 跟踪
  但打包有意排除，`git ls-files --others --ignored` 不列 tracked 文件 ⇒ 恒报 src_only 假漂移。
  修复后 src_only 0（剩余 diff 仅本次改动文件，属真实漂移）。

### Verified（内部测试覆盖）
- 40 个脚本 usage 冒烟零崩溃；contract_check 三级证据分级正反例（L2 trace / L3 内嵌写者声明）正确；
- W1 沙盘 18 相位全推进 + 缺节恢复路径（RECOVERY_REQUIRED + BLOCK trace + spawn_hint）实测；
- 三成员 spawn 链四方对账（契约/文件/plugin 声明/team-lead 引用）一致、task_type 激活链正反例正确；
- 路由边界 fuzz 16 条（安全 NONE 走 ESC2、误派已修）；zip 解包 155 文件/版本 2.18.1、install.sh --dry-run 全绿；
- 宿主 cache 从分发包重建 2.18.1（昨日清缓存副作用修复，注册表已备份），installState DRIFT 仅剩本次真实改动。

### Verification
- pytest 474 passed / 3 skipped；run_all 12 步全绿；全门禁绿；router 63/63；链接核验 353 条零断链。

## [2.18.1] — 2026-11-17 ★三成员跨工作流适配 + Markdown 链接有效性门禁

### Added
- **W2/W5 场景适配条款**：team-lead 的 W2 只审查 / W5 全书路径补三可选增强成员挂载说明
  （施学露受众试读、傅标正课标勾稽、秦卷舒分章配题）；三成员 MD 增「W1/W2/W5 挂载点」反向锚节，
  与 team-lead runbook 双向锚定——派工时机 SSOT 唯一，避免跨路径语义漂移。
- **链接有效性门禁** `scripts/check_md_links.py`：全量核验包内 md 相对链接与反引号路径引用
  （本次实测 49 md / 352 条 / 0 断链）。免疫设计：CHANGELOG / SKILL_CHANGELOG / docs 日期报告
  （历史留档照抄旧引用）、tests/fixtures（测试夹具）、{占位符}（模板变量）、勘误行（声明不存在的提及）。
- **CI + run_all 接入**：harness-gate.yml 加「Markdown 链接有效性门禁」step，tests/run_all.py 加
  「链接核验」step——与 check_doc_consistency 同级守引用有效性，防 router_baseline / build_chapter.py
  类虚构引用回潮。新增 tests/test_md_links.py 12 正反例（核心功能 / 免疫豁免 / 负例必抓）。

### Fixed
- 宿主版本缓存区（46MB / 5 个旧版本目录）备份至 OneDrive 归档后清空，消除双副本版本漂移风险；
  真源 marketplaces 与 cache 目录骨架保留。

### Verification
- pytest 474 passed / 3 skipped；run_all 12 步全绿；红道 R1-R6、manifest 33/33、doc 7/7、
  学科中立 FAIL 0 / WARN 6（基线持平）、router 61/61、链接核验 352 条零断链。

## [2.18.0] — 2026-11-17 ★三成员 runbook 化（W1 spawn 时机固化）+ 路由评测 47→61 实测样本

### W1 runbook（三可选增强成员 spawn 时机固化）
- team-lead 四个 Phase 插入派工条款（★R1/★R2/★R2-补/★R2b/★R3 标记），触发式默认执行、用户跳过须 trace 留痕（`notes: <member>-skipped`）：
  - **★R1 Phase A**：用户提供标准文档 → 默认派 `standards-parse` 产 `standards_checklist.md`（禁自拟红线不 变）；无文档不派不阻塞
  - **★R2 Phase E**：R2 pass 且 audience 已声明 → 默认插单 `review-learner` 试读（与 R3 并行，只读无冲突）；blocking 并入当轮返修单**不双倍打回计数**；audience 未声明 → 先补声明不空派
  - **★R2-补 PROOFREAD 前**：verdict 缺失且未跳过 → 最后一次提示并默认派工
  - **★R2b PROOFREAD**：有 checklist → 默认派 `standards-audit` 勾稽；无 checklist → 3.5 按 N/A 口径放行不代造
  - **★R3 ASSEMBLE**：PROOFREAD pass → 默认派 `assessment-generate`；⚠ 非幂等——重复派工前确认上轮收口，返修下发「只补缺失题型」；装配前查资源位占位与题库覆盖差集
- W1 描述行更新挂载点总览；DELIVER 交付物含题库

### task-router 实测样本扩容（47→61 用例，1.000）
- skill §4 新增 10 条实测样本表（问法取自三成员「适用场景」原文 + runbook 挂载点，非凭空构造）
- **路由优先级约束四条成文**（skill ↔ 影子实现双向锚定）：
  ① standards-parse（解析/映射，本地加工）vs retrieval-standard（查/版次，外网检索）——可同链先后
  ② review-learner 受众词优先定性；**「可读性」须与受众词共现**（否则截胡 R4「文风可读性」——61 用例实测抓到的真回归）
  ③ assessment-generate（出题）vs review-score（对正文打分）分流
  ④ assessment-review 对象是题库非正文（含「题/题库/考点」+「审/核」）
- 影子实现新增 4 个路由分支（置于既有分支之前防截胡）+ KNOWN_SAMPLES +10 + EVAL_CASES +14（每类 ≥3）
- **学科中立**：样例问法「高职新生」改写为受众档引用式（WARN 不回潮）；README 计数 47→61、主理人体积 30.2→35.7KB（runbook 增容实测）

### 验证
- router eval **61/61 = 1.000**（门槛 0.80）；静态契约 1.0 零失败；manifest 33/33（M10c 体积声明同步）；doc consistency D1-D7 全过；学科中立 FAIL 0 / WARN 6（基线持平）；版本 R1-R6 自洽（2.18.0）

## [2.17.0] — 2026-11-16 ★团队补位：3 名可选增强成员（学习者视角/课标对齐/习题考核）

> 触发：用户「按设计稿落地，发 v2.17.0」。立项依据为前几轮审计的三个实证缺口（学习者视角零覆盖 / 门禁 3.5 条目无生产者 / 题库只有占位无实体），非凭空扩编。

### 新增成员（3 名 · 常驻但可选增强）
- **learner-advocate（施学露 · 验证者 Verifier）**：以 `audience` 画像试读草稿，产出认知负荷 / 前置知识断层 / 语言难度 / 动机设计「四维可读性裁决」+ blocking 清单（位置锚 + 修法方向），落 `review/learner_verdict.md`。与 quality-examiner 互补——严正词判「专业对不对」，施学露判「学生读不读得懂」；R5 五维无独立可读性维，正好补位。幂等；audience 缺失 → `NEED_INPUT` 不猜画像。
- **standards-alignment（傅标正 · 分析者 Analyzer）**：把用户提供的标准文档（专业教学标准 / 人才培养方案 / 课程标准 / 1+X 证书标准）解析为四类可判定条目（知识点 / 能力等级 / 术语表 / 禁用表述）+ 验收判据 + 1+X 节号映射，落 `standards_checklist.md`；成稿后产出 `review/alignment_report.md` 逐条勾稽，使 pipeline 门禁 3.5 从「无条目自动 N/A 不阻塞」变为真检验。E1 文档缺失 → `NEED_INPUT`，**禁止自拟标准**。
- **assessment-designer（秦卷舒 · 生成者·考核 Generator-A）**：按 chapter_design 的 Bloom 目标分布出题，四题型模板（节自测 / 章末思考 / 岗位案例 / 1+X 对接）+ 参考答案 + 评分要点 + `assessment/bloom_map.md` 四元组核对表，填充 writer 的 `[资源位：题库]` 占位。**唯一非幂等成员**——写前必查已有题目指纹去重。draft 非终稿 → blocked；数据正文无据 → 标 `[待补充证据]` 不编造。

### 编排与契约同步
- `references/member-contracts.json` 1.0.0→1.1.0，新增三条 must_produce / must_not_write 契约；standards-alignment 的条件产物（standards-audit → alignment_report）进 `task_type_required`。
- `scripts/contract_check.py` `KNOWN_MEMBERS` 白名单 +3；`references/path-ownership.md` 路径归属表 +4 行（含 assessment/ 非幂等标注）。
- team-lead 成员表 +3 行 + 可选增强定位说明、全局路径约定 +3 类产物、单 agent 直调路由表 +5 条问法。
- `skills/agent-harness-protocol/SKILL.md` 角色矩阵 +3 行（验证者 / 分析者 / 生成者·考核）。
- `skills/task-router/SKILL.md` task_type 枚举 **17→22 类**：新增 `review-learner` / `standards-parse` / `standards-audit` / `assessment-generate` / `assessment-review`（审题另派 quality-examiner，出题者不自审）；扩展规则阈值 18+→23+。
- 三新成员均**不改 13 态 SSOT 强制门禁链、不新增相位**（试读记 VERIFY、配题记 ASSEMBLE），由主理人按场景 spawn。

### 清单与安装态同步
- 两份 `plugin.json` agents[] +3、`.codebuddy-plugin` teamInfo.memberAgents +3；`marketplace.json` 版本/描述同步。
- `install.sh` / `install.ps1` 各 3 处成员循环 +3（安装态成员可达）；`vendor/shared-core/VENDOR.json` members +3 → `--list-members` 实测输出 8 名。
- `avatars/` 新增 3 张同风格头像（暖粉渐变 / 扁平插画 / 主题图标 / AI生成水印）：learner-advocate.png / standards-alignment.png / assessment-designer.png。
- README 成员表 +3 行 + 成员数声明 5→8；文档一致性门禁 D1「task_type 计数」两处声明 17→22（该门禁当场抓到漂移，实证有效）。

### 验证
- py_compile / 静态契约 / manifest sync（33 项全过）/ doc consistency（D1-D7 全过）/ 学科中立（0 FAIL，三新成员零新增 WARN）/ router eval（22 类解析，47/47 = 1.000）/ 版本自洽 R1-R5 全 PASS；pytest 全量回归与 CI 见发布记录。

## [2.16.0] — 2026-11-16 ★A 组 4 硬伤 + B/C/D 组审计修复（CI 判据集/假绿/吞错/接口一致性）

### A 组 4 硬伤（架构 / 语义）
- **A1 CI 判据集分叉**：新增「pytest 全量回归」step（收集数自洽校验），把此前 CI 0 收集的 23 个测试文件纳入远端执行——消除「CI 绿但新用例未跑」的假绿。
- **A2 负向实验还原无保护**：三个含探针的 step（用例契约 / frontmatter / 学科中立）加 `trap ... EXIT` 兜底还原，任何中途失败或 CI 取消都能恢复被改的真实 `skills/` 文件。
- **A3 `install_state_check.py` OSError 空哈希 fail-open**：读失败改返回带路径的哨兵（不缓存），两端读失败不再得到同一常量哈希而误判「不漂移」；补负例测试。
- **A4 两处门禁空跑仍 exit 0**：`check_cross_chapter`（<2 章）、`check_declaration`（checked==0）改为显式拒绝（exit 2），与 check_phase_consistency「扫 0 处拒绝判 PASS」口径对齐；cross 加 `--allow-single-chapter` 逃生口；补 7 个反向例。

### B 组（接口 / 错误处理 / 重复代码）
- **B1** `docx_text_fingerprint` 读失败由 `""` 改 `None`（fail-closed），两个调用方分别处理，避免写出空指纹属性。
- **B4/B5** 三份逐字相同的 `log()`（build_manuscript/assemble_sections/merge_sections）抽取为 `scripts/_common.py` 统一日志通道（stderr）。
- **B6** `compute_metrics._product_quality` 的未用导入改为 `importlib.util.find_spec` 显式依赖探测（行为不变）。
- **B7a** `count_net_words --self-test` 从手撕 sys.argv 改为注册 argparse flag。
- **B10** CI `actions/checkout@v4→v5`、`setup-python@v5→v6`，消除 Node 20 runner 弃用告警。
- **B2/B3/B7b/B8/B9** 实证后保守保留并文档化：退出码 SSOT 模块 `_exit_codes.py`（不改既有契约）、17 处 except 均为明确降级语义、skip-preload flag 是 M3 反查锚不可外移、三个 fingerprint 是双向锚的不同端点、3 个公共 API 死函数保留。

### C / D 组
- **C1** `compute_metrics` 3 个常量正则外提模块级（只编译一次），动态 trigger 保留。
- **D5** CI 静态契约 step 双跑合并为单次 `--json`（退出码语义等效）。
- **D2** 11-12 报告 §六/§七过期状态加时点勘误。
- **C2/D1/D3/D4** 实证后保留：os.walk 带剪枝语义、avatars 资产涉平台回退规则、CHANGELOG 跨仓死链属历史留档、workbench 孤儿副本在仓库外。

### 验证
- py_compile / bash -n / YAML parse 全绿；十门禁 + 静态契约全绿；pytest **462 passed / 3 skipped**（新增 7 反向例）；版本七处自洽 R1-R6 全 PASS。

## [2.15.2] — 2026-11-15 ★通读全包审计：死链/版本缺登/数值漂移清零（文档一致性）

> 范围＝用户「通读整个项目」指令中**有把握直接修**的文档/链接/数值一致性缺陷；
> 25 项需语义裁决 / 架构改动 / 历史留档的清单**一项未动**，待人工裁决后另议版本。

- **死链修复 ×3（文件内链接）**：
  - `skills/task-router/SKILL.md` 基线报告链接 `docs/evals/router_baseline.md`（不存在）→ 改为指向真实存在的评估实现 `tests/test_router_eval.py`
  - `skills/textbook-pipeline-workflow/SKILL.md` 升级设计链接 `docs/smart-textbook-team-诊断与升级设计-2026-11-04.md`（不存在）→ 删除该背景引用行
  - `scripts/score_quality.py` 用法示例 `--rubric references/profiles/custom-rubric.json`（不存在）→ 改为缺省 rubric 源 `references/chapter-structure.md`
- **版本登记补缺**：补 `## [2.10.1]` 顶层条目（此前仅 `skills/SKILL_CHANGELOG.md` 登记，主 CHANGELOG 漏登）
- **版本号唯一性**：合并重复的 `## [2.2.2]` 续段为单版本号下两个子段
- **数值漂移修正**：`vendor/shared-core/README.md` 的 core/shim 行数声明（369/378/45）更新为实测值（694/131）

## [2.15.1] — 2026-11-13 ★全面审计确定性修复：假绿·吞错·版本漂移·缓存入包

> 补丁版。范围＝「通读全包审计」中**有把握直接修**的 24 处 / 19 文件；
> 审计报告的 25 项需语义裁决 / 架构改动 / 历史留档的清单**一项未动**，待人工裁决后另议版本。
> 未改任何 `SKILL.md` 的 frontmatter version，10 个 Skill 版本位不动。

### 事实与文档一致性

- `install.ps1` 版本从 `2.8.0` 追平到当前版，并纳入版本自洽集合（此前 Windows 安装态
  长期注册成 2.8.0，且不在任何检查器视野内）。
- 「6 agents + 9 skills」→ 10（`AGENTS.md` / `install.sh` / `install.ps1`）；
  `task-router/SKILL.md` 正文「15 类」→ 17 类（与同文件 SSOT 及 README 一致）。
- 改造交付报告：CI/push 状态更新为已闭环、删除逐字重复的备份段、标注所对应发布版本。
- `.gitignore` 补 `__pycache__/` / `*.pyc` / `.pytest_cache/`，清理已核实的未跟踪缓存。

### 确定性逻辑缺陷（含反向例）

- **空集假绿**：`check_redlane_registry.py` 核心版本声明全缺失时不再打印 PASS，改 `exit 2`；
  实证空目录 `rc=2` 且输出无 `[PASS]`。
- **版本盲区**：`install.ps1` 纳入 R1-R5 权威源（第 7 处）；只漂移它 → `rc=1` + `[FAIL]`。
- **吞错**：`check_external_skills.py` 把「清单空但有挂载残留」的 problems 提到 `n==0` 之前，
  `load_manifest()` 补 `OSError` 让死分支生效；`scheduler.py` 预算解析异常不再裸 `pass`，打 WARN。
- **退出码口径**：`check_skill_frontmatter.py` / `check_test_prompts.py` 输入缺失时
  `--json` 与非 JSON 统一 `exit 2` 且 `total_fails=0`。
- **CLI 与实现对齐**：`stt.py` 抽 `_run_consistency()` 消重、严格模式改默认（留 `--no-strict`
  调试逃生口）、补文档已用而 CLI 不认识的 `--affected-from`、删未用 import 与不实 docstring；
  `check_gate_retrieval.py` 删从未引用的 `--strict` 死参数（冲突项恒 WARN 交人工的设计不变）。
- **分发包**：`package_release.sh` 排除运行态缓存（实测曾带入 28 项 / 556 KiB）。
- **本地门禁补位**：`run_all.py` 增「红道登记」步、pytest 段增
  `collected == passed + skipped` 自洽校验、头注释改为诚实声明「与 CI 判据集不完全同源」。
- **测试**：`test_check_redlane_registry.py` 补 3 反向例（空目录 / 缺核心 / install.ps1 漂移），
  `test_stt_cli.py` 补 3 用例并把 verify 断言加强为「4 检查器确实执行」。

### 验证

- 反向例 9/9；新增与改动测试 24 passed；8 个改动脚本 `py_compile`、`bash -n` 均 PASS。
- 发布前复验：十门禁 + 静态契约 `FAST_RC=0`；pytest `455 passed / 3 skipped`
  （收集 458 自洽）；临时打包 0 缓存条目。
- 正式导出 zip 重打为本版；远端 CI 结论见发布记录。

### 未纳入本版

审计报告 §四 25 项（CI 判据集分叉 / 负向实验还原保护 / OSError 哨兵比对链 /
两处空跑 PASS / 死链 / CHANGELOG 跳号 / 大体积 PNG / frontmatter 解析收敛 /
stt.py 覆盖盲区等）全部保留待人工裁决。

## [2.15.0] — 2026-11-11 ★T6 批次收口（U-2）：Skill 契约评测用例第三层一致性

> 本批改动（check_test_prompts.py T6a/T6b + 10 个用例集 skill_version 声明 +
> harness-gate CI 判据 + 配套测试）此前已实现、已随多轮全量回归通过，但一直
> 未提交、未登记、未走发布链——本版收口。实现归属架构师审计挂起项 U-2。

### 第三层一致性：用例集 ↔ Skill 自身证据域 ↔ Skill 当前版本

- **T6a 域内定位**：编号类标识（4.13 / 4.10e / 5.5 等）必须能在**该 Skill 自身
  证据域**（SKILL.md + 自身 references/）以**精确 token** 定位；只在别处残留
  不再算数。病灶：T5 证据池是全包，本 Skill 已删某机制、别处仍有残留时用例
  静默失效。
- **T6b 版本对齐**：用例集顶层须声明 `skill_version` 且等于该 Skill frontmatter
  version；Skill 升版后用例集未同步 = FAIL。病灶：expected 随版本静默过期，
  零机制提示。
- 精确 token 判据（编号前后不得是 word char 或 `.`）：防 `4.1` 蒙混 `4.13`、
  `4.10` 蒙混 `4.10e` 的前缀误判；文件名类标识仍归 T5 按真实文件系统判定
  （脚本常在包级 scripts/，判域内会假阴性）。
- 10 个 `skills/*/test-prompts.json` 均补 `skill_version` 声明（10/10 与
  frontmatter 对齐）；顶层键白名单收紧为 skill/prompts/skill_version。

### 配套

- `tests/test_check_test_prompts.py` 扩容（+119 行，含 T6 正反向例；全文件 29 用例）。
- `harness-gate.yml` 用例门禁升为 7 条判据，新增负向 3（T6b 版本漂移必须被拦）。
- 实测：正向 rc=0（7 类 × 10 Skill）；负向 task-router 版本漂移 rc=1 含明确报错。

## [2.14.0] — 2026-11-10 ★改造批次：统一 CLI + 门禁 1/2 确定性 linter + 红道登记检查

> 承 2.13.0。本批把「依赖 AI 理解与执行的操作说明」升级为「工具可靠、结果可验证」：
> 已确认范围仅两项（①统一 CLI 入口；②把文字无检查的缺口转为真实检查），偏好项不做。
> 注：git HEAD commit 标签为 v2.13.1，但版本声明从未升（停在 2.13.0），故本批直接
> 收敛到 2.14.0，不留 2.13.1 空号。

### ① 统一 CLI `scripts/stt.py`（新建）

- 从脚本自身 `__file__` 派生专家包根，收敛 `team-lead` 中重复 5 处的
  `for r in .workbuddy .codebuddy` 兜底循环（换机首 spawn 死锁零线索的真实病灶）。
- 子命令：`env`（诊断）/ `gate --phase {design|retrieve|produce|proofread|cross|consistency}`
  / `spawn`（封装 `assemble_spawn_prompt.py`）/ `net-words` / `verify`（聚合静态契约）。
- 薄封装、不重写既有脚本逻辑；`EXPERT_DIR` 未设时自动反推包根。
- `agents/smart-textbook-team-team-lead.md`：新增「统一 CLI」章节；「强制三步」step-1
  由手抄长串命令改为 `stt.py spawn` 一行调用（其余协议原样保留）。

### ② 三处「文字无检查」缺口转为确定性检查

- `scripts/check_gate_design.py`（门禁 1）：G1.1 knowledge_scope 非空 / G1.2 时数 ≥ 1 /
  G1.3 含知识块锚区块。退出码 0 通过 / 1 FAIL / 2 输入缺失。
- `scripts/check_gate_retrieval.py`（门禁 2）：G2.1 覆盖率 ≥ 80%（数据型行带
  `[实]/[估]/[引]/[待核实]` 标签）/ G2.2 时效性近 10 年 ≥ 80% / G2.3 冲突项标记
  （WARN，不自动 FAIL，交人工）。数据型行以「含数值」判据识别，通用层零学科常量。
- `scripts/check_redlane_registry.py`（红道登记）：R1–R5 版本各处声明自洽 + R6
  CHANGELOG 顶部须等于当前发布版本。堵住 `CHANGELOG.md` / `SKILL_CHANGELOG.md` 为
  `IMMUNE_FILES` 免检、且红道「登记」步骤无执行体导致的「版本已升未登记」缺口。
  权威版本源与 `package_release.sh` 完全一致（两份 plugin.json / marketplace.json×2 /
  install.sh / README.md）。

### 测试与验证

- 新增 5 个测试文件、18 用例（含正/反向例与 `spawn` 真实任务包端到端）。
- 反向例覆盖：版本升而不登记 CHANGELOG 必 FAIL、设计缺要素必 FAIL、
  输入缺失必 exit 2 且显式报错（不得伪装成「0 项未通过」）、未知相位 exit 2。
- 修复本批自引入的 3 类缺陷：新测试产物写进仓库内 `.pytest-tmp/` 污染 repo 扫描类
  门禁（改放 `/tmp`）、门禁 2 写死学科词触发学科中立门禁（改为数值判据）、
  `check_gate_design.py` 输入缺失静默吞错（补 error 分支）。
- 全量回归：7 道机械门禁 + 静态契约 282/282 + pytest 全量全绿。

### CI 红修复（推送后首次远端 run 42867038211 实测捕获）

- **M10c 失败**：team-lead.md 并入统一 CLI 章节（+33 行）后实际体积 26.9 → 30.2 KB，
  README 两处「主理人常驻核心 26.9KB」声明漂移出 ±2KB 容差 → 同步更新为 30.2KB
  （line 5 头部声明 + line 68 WorkBuddy 用法行）。
- **根因堵漏**：`tests/run_all.py` 自称「本地绿 CI 红同一扇门」，但 STEPS 漏收
  `tests/test_manifest_sync.py`（M 门禁 33 项）——本批 CI 红正是漏在这。
  已补「清单同步」步骤（frontmatter 之后、静态契约之前），注释留痕。
- 教训固化：体积类「文档声明 vs 实测」判据只会由 M 门禁抓，改 agents/*.md 或
  README 体积相关内容后**必须本地跑 `tests/test_manifest_sync.py`**。

### 四态标注

自动验证通过（CLI/三个 linter/18 用例/全量回归） · AI 评估通过（team-lead 叙事） ·
人工确认（语义充分性、冲突裁决、同步活动副本） · 尚未验证（线上真实章节任务）。

## [2.13.0] — 2026-11-10 ★S3-S7 批次：D4 人在回路 ×4 + S5 渐进式披露 + S7 frontmatter 门禁 + T5 假阴性修复

> 承 2.12.0（S1+S2），本批落地 darwin 审计建议清单的 S3/S4/S5/S6/S7 五项红道改动。
> S6（多 skill 渐进式披露）以 S5 单点落地替代——包内仅 agent-harness-protocol 一份
> 超大文件（864 行），其余 9 个 Skill 均在 100–420 行合理区间，无需批量外置。

### ★S3 「人在回路」小节 ×4（修 D4 系统性短板：5/10 Skill ≤6 分）

- `multi-agent-patterns` v1.1.0 → v1.2.0：新增「人在回路（到上限/触限时的停机契约）」——
  把 5 个模式的**既有上限值**（3 轮 / 2 轮 / 2 轮 / 3 次 / 分支 ≤5）统一绑定到
  四要素「停机动作 / 交付物 / 交回谁 / 用户可做的决定」；上限值零杜撰（机械校验）。
- `scientific-figure` v1.0.0 → v1.1.0：新增「§5 人在回路」——§3 严禁 6 条逐条绑定
  停机动作与降级形式（含「无实测数据 → 示意数据降级契约」）；§4 复核清单 7 项逐条绑定
  判定与失败处置；停机包 4 类附件。
- `task-router` v1.3.0 → v1.4.0：新增「§8 人在回路」——§2 Step 4 dispatch checklist
  **全部 7 项** + §3 ESC1–ESC4 逐条绑定四要素；阈值只有一处来源（§2 Step 2 的 70 分线），
  未新造阈值；ESC3 换人仍过用户闸门。
- `citation-verify` v1.8.0 → v1.9.0：§方法5 由 2 行扩写为 5 段，明确回答
  「全部失败时是否阻断交付」——逐条独立不互相阻断，但**该章不得进入交付门禁**
  （人工裁决口径，不虚构机械判项：实测 check_manuscript.py 无此判据，诚实标注）。
- 通用纪律：车道口径一律指向 `references/decision-lanes.md`（只引用不复述），
  无「置信度 ≥ X 自动放行」形态表述，红道动作永远人工。

### ★S5+S6 agent-harness-protocol v1.8.0 → v1.9.0（渐进式披露）

- 顶部新增「路由表（做 X 读 §N）」18 行查找表（角色边界/派活/校验/黑板/超时/预算/
  熔断/降级/trace/续跑/交接/回传 → §N 直达）。
- §6.2 关键指标计算 + §6.5 P1 三件执行体（223 行）完整下沉 →
  **`references/harness-protocol-details.md`（新建，265 行）**——逐字保留（机械核验
  `body(orig)==body(ref)` 双 True），主文件留指针 + 退出码摘要；关键判据探针
  （≥0.80 / ≤0.30 / ≤0.10 / BRANCH_CAP / OUT_OF_SCOPE_WRITE 等）全部保留。
- 主文件 **864 → 648 行**。

### ★S7 frontmatter 门禁（锁死 S2/S4 成果，防回归）

- **存量补齐**：agent-harness-protocol / learn-protocol / textbook-pipeline-workflow
  补「## 变更记录」节（各登记当前版本一条，不杜撰历史）；manuscript-delivery 补
  v1.4.0 条目（frontmatter 与记录错位的**存量真实病灶**，F3 首战即中）。
- **新增门禁** `scripts/check_skill_frontmatter.py`（F1 版本必填 semver / F2 记录节存在
  含别名 / F3 版本与记录对齐 / F4 name=目录名 / F5 边界完整），零依赖（CI 依赖安装前可跑）。
- **反向例测试** `tests/test_check_skill_frontmatter.py`（19 用例 = 5 正向 + 14 反向）。
- **接线**：tests/run_all.py 六→七道机械门禁；CI 新增 step（正负双向，还原用 cp 备份）。

### ★T5 假阴性修复（S1 门禁的两条逃逸路径，实测发现）

- **逃逸一（子串）**：T5 用「整池字符串 + 子串包含」判定 ⇒ 假名 `check_foo.py` 是
  真实文件 `check_doc_consistency.py` 的**子串** ⇒ 判「存在」⇒ 假阴性。
- **逃逸二（门禁自证）**：门禁自身 docstring 里的反例名（「如 `check_foo.py`」）
  被抽成 token 进池 ⇒ 写该假名反而「查得到」。
- **修复**：证据池改为「文件名查真实文件系统 + 其余标识符查 token **精确集合**」，
  门禁自身与被检文件均不入 token 池；新增 3 条反向例锁定（子串假名 / docstring 反例名 /
  真实命令不误杀）。**通则升级：内容真实性判据不仅要排除被检文件，还要排除判据自身
  文本，且必须精确匹配而非子串包含。**

### 验证与版本自洽

- 全量回归：pytest **421 passed / 3 skipped**（+22）；七道机械门禁 + 静态契约
  282 计分项全绿（1.000）；路由评测 47/47（1.000）；router_eval 分数不受 S3 影响。
- 版本五处自洽 2.12.0 → 2.13.0（两份 plugin.json / marketplace.json×2 / install.sh）；
  README 头部（版本 + CI 26 步）。

## [2.12.0] — 2026-11-10 ★S 批次：Skill 契约评测用例补齐（10/10）+ 用例门禁化 + book-orchestration 边界修复

> 起点：2026-11-10 对本包 10 个 Skill 做 darwin 8 维审计（D8 降级 dry_run），
> 产出 14 项进化建议。本批落地 S1 + S2 两项**红道**改动（SKILL.md / 判据脚本属
> 权威源变更，按 `references/decision-lanes.md` §3.1 走全链：diff 预览 → 实现 →
> 反向例测试 → 全量 pytest + CI 全绿 → 版本四处自洽 → 推送）。

### ★S1 契约评测用例补齐 + 门禁化（新增 1 门禁 + 1 测试文件 + 6 用例集）

- **病灶**：10 个 Skill 中只有 4 个有 `test-prompts.json`（agent-harness-protocol /
  citation-verify / multi-agent-patterns / textbook-pipeline-workflow，源自 commit `2a3ce4b`），
  其余 6 个（book-orchestration / learn-protocol / manuscript-delivery / scientific-figure /
  task-router / team-generation）**缺失**；且全仓 `scripts/` `tests/` `.github/`
  对 test-prompts **零消费方** ⇒「有则加餐、无则全无」，新增/删除/写错用例都不被任何门禁发现。
- **补齐**：新增 6 个 `test-prompts.json`，每份 3 条用例，覆盖正常/异常/边界三型
  （例：book-orchestration 第 2 条「8 章能全量开跑吗」→ 样章先行、不合格返修样章本身）。
  全部 10 份用例的 `expected` 所引用的命令/门禁编号/判据码**逐条核验存在于包内文本池**，
  0 编造。
- **新增门禁** `scripts/check_test_prompts.py`（5 条判据）：
  - T1 存在性——每个 Skill 目录必须有用例文件（新增 Skill 漏配即 FAIL）
  - T2 结构——顶层只许 `skill`/`prompts`；`skill` 字段须 == 目录名（== frontmatter.name = 平台索引键）
  - T3 条数——`prompts` ≥ 3 条（覆盖三型场景）
  - T4 字段——每条须有 `id`/`prompt`/`expected`；`id` 从 1 连续递增（无重复/跳号）；文本非空
  - T5 引用真实性——`expected` 中的命令名/门禁编号/判据码必须在包内文本池中存在，
    否则判「编造引用」= FAIL（防**假门禁**：用例本身写错却逼 Skill 满足不存在的机制，
    比缺用例更坏——缺是明着缺，假是暗着错）
- **★首版自证循环缺陷（实测发现并修复）**：T5 首版把 `test-prompts.json` 自身读进了证据池
  ⇒ 被检文件自证（用例里写什么池里就有什么）⇒ 判据恒绿。反向例测试当场暴露，
  修复方案：`POOL_EXCLUDE_NAMES = {"test-prompts.json"}` 把被检文件排除出池。
  **教训**：任何「内容真实性」判据，必须显式排除被检对象，否则必成自证循环。
- **反向例测试** `tests/test_check_test_prompts.py`：16 用例（3 正向 + 13 反向），
  负向样本取自审计实测病灶形态（删文件 / skill 名写错 / 顶层多键 / JSON 坏 / 仅 1 条 /
  id 重复跳号 / expected 空 / 缺字段 / 编造命令 / 编造门禁编号 / 新增 Skill 漏配 /
  失败计数准确性 / skills 目录缺失）。
- **接线**：`tests/run_all.py` 增第六道机械门禁「用例契约」；CI `harness-gate.yml`
  增 1 step「Skill 契约评测用例门禁（正负双向）」——正跑真实包 exit 0，
  负跑「删用例文件」「写编造引用」各须 exit≠0，否则 CI 红。

### ★S2 book-orchestration 三项缺陷修复

- **缺陷 1**：`frontmatter` 缺 `version` 字段（10 个 Skill 中唯一）→ 补 `version: 1.0.0`。
- **缺陷 2**：无「变更记录」小节 → 补 `## 变更记录`（格式对齐 team-generation：
  `- v{版本} [{YYYY-MM-DD}] {摘要}`）。
- **缺陷 3**：边界覆盖最薄（关键词密度 0.57%、`fallback/兜底/降级/回退` 0 次命中）
  → 新增 `### 2.1 命令失败处置` 表：`progress.py book init` / `book-status` /
  `update --phase` / `check_book.py --strict` / `build_book.py` 五条命令的
  **退出码 → 全书层动作**映射，含「同一命令连续失败 2 次即停并上报」
  （对齐 multi-agent-patterns「换策略而非重复」纪律）与红道停机口径
  （BOOK_DELIVER 放行 / 样章批准 / 合稿覆盖 三类失败一律停下上报，不许「先交付后补」）。
  口径 SSOT 仍为 `references/decision-lanes.md`，本节只列命令级退出码，不复述车道定义。

### 版本四处自洽

- `2.11.5 → 2.12.0`：`plugin.json`（.codebuddy / .claude 两份）/ `marketplace.json`
  （metadata + plugins[0] 两处）/ `install.sh VERSION` 共 5 个版本位全部同步。
- README 头部版本 + 进化状态行同步（CI 步数 23 → 24，补「10/10 均配契约评测用例」）。

## [2.11.5] — 2026-11-09 ★N 批次：续跑收尾——测试欠账补齐 + 副本同步义务履行

> 断点续跑复核发现候补 1 的「5.3/5.4/5.5 测试补齐」子句未做（M1 只做了第 7 项
> 与端到端顺序），另发现 workflow:1086 同步义务长期欠账（tb-writer 侧副本停留
> evo-11 快照）→ 本批收口，随后 2.11.4 冻结。

### ★N1 全书门禁测试补齐（候补 1 尾巴）

- 5.3 单章门禁：assemble 正向（最小合格稿 strict 零 issue）+ 删交付 md
  frontmatter 负向（判据不静默）——夹具用「交付态实测回写字数目标」手法
  （4.7 的 target = 交付 md frontmatter，非 book-spec，实测两轮才定位）。
- 5.4 组装层接线锁：第 7 项必须在 5.4 输出产生「术语依赖图」行（M1 漏调
  病灶的永久回归锁）+ 依赖环 FAIL 断言。
- 5.5 子判据：图数不一致 FAIL / 图数一致 PASS / 字数达标 FAIL / 全要素齐 PASS
  （zip media 计数 IO 夹具）。
- test_check_book.py 11→19 用例；docstring「六项」旧口径同步七项。
- 回归：pytest 383+3skip（+8）。

### ★N2 tb-writer 副本同步（workflow:1086 同步义务）

- 主仓 tests/test_smart_textbook_team.py = evo-11(2026-09-01) 快照（214 项/
  旧权重 A-E），包内已演进 282 项（21/21/16/16/26 权重 A-D-F）——同步义务
  SSOT 在包内（workflow 注释原文），欠账近两个半月。
- 处置：包内新版覆盖主仓副本（--expert-dir 适配器形态，行为兼容）；
  主仓提交通知（非本包 CHANGELOG 语义，仅同步义务履行）。

## [2.11.4] — 2026-11-08 ★M3/M4/M5/M6/M7/M8 批次：候补池中低优 6 项全清（8/8 收口）

### ★M3 挂载执行体接 CI + 三目标分发（候补 3）

- CI 新增步骤：`check_external_skills.py`（无挂载 N/A exit 0 也照跑——防脚本腐化）。
- install.sh：claude-desktop/cursor 两目标补 `_harness-scripts/` 分发
  （skill-mounting.md SSOT + check_external_skills.py）；头部声明补 PyYAML
  （5.4 第 7 项 exports/imports 解析的可选依赖，缺失按「不静默」升 FAIL）。

### ★M4 F2 样章批准态机械落盘（候补 4，F 项三缺口收口 3/3）

- `progress.py update` 增 `--notes`：非空时段内 upsert
  `- notes[{phase}]: {notes}` 行（BOOK_ 域与章域同构）；空串删除（幂等）。
- book-orchestration §2 步骤③b 文档同步：`notes=sample-chapter-approved`
  自此有机械落点（CLI→progress.md→show 反查闭环，此前零执行体）。
- 回归：tests/test_m_batch_gates.py M4.0–M4.5（落盘/反查/清空）全过。

### ★M5 跨文件 §引用一致性拦截（候补 5）

- 新增 `scripts/check_cross_refs.py`：扫 skills/agents/references 的
  「`skills/{x}/SKILL.md` §节名/编号」引用（21 条），死链 exit 1。
- 判据经两轮实测收紧：括注剥离（「§搭接并行协议（升级 C）」）+ 编号段
  精确匹配（「1.」vs「1」）+ 节名剥括注整段比对（子串匹配会漏判改名——
  反向例真改节名抓出后修正）。
- CI 同步接入（含负向实验：改节名必拦）；回归 M5.1–M5.3 全过。

### ★M6 SKILL_CHANGELOG 2.11.1 补登记（候补 6）

五要素模板/样章协议/std-skill 锚三项 SKILL.md 正文改动追认登记——
D 项「登记漂移」病灶的存量清零。

### ★M7 静态契约纳入常规回归（候补 7）

新增 `tests/run_all.py` 本地回归统一入口（五机械门禁 + 静态契约 + pytest
全量，判据同源 CI）；--fast 模式跳过 pytest。本地绿 = CI 绿的同一扇门。

### ★M8 workflow 吞错盲区清理（候补 8）

`2>/dev/null` 14 处分类处置：负向实验 if-探针保留（判据本身）；--json 采集
2 处改 2>&1（stderr 不再吞诊断）；score_quality/record_trace 探针 stderr
落盘备查（此前的静默失败链在 L5 批次已实证）。

### 回归

pytest 375+3skip 全绿；M 批次门禁 10/10；run_all --fast 6/6；
静态契约 282/282（本地复跑）。版本 → **2.11.4**。候补池 8 项全部核销。

## [2.11.3] — 2026-11-08 ★M 批次：候补池高优 2 项落地（F 项三缺口收口 2/3）

> 管家节点批准候补池 8 项全做；按文件族纪律拆 3 批，本批 = 高优 2 项。

### ★M1 5.4 补第 7 项 + 端到端 5.5 实跑（候补 1）

- `check_book.py` 补调 `check_term_dependency_graph`（术语 imports ⊆ 上游 exports
  依赖闭包）——七项口径与 book-orchestration SKILL.md 对齐，六/七项漂移收口；
  docstring/注释同步「跨章七项」。
- CI 三章成书端到端：装配（build_book）后新增 ⑤b 全量复检步骤——docx 落盘后
  5.5 三项（可开/图数一致/字数达标）首次在端到端真正执行（此前永远 N/A 短路，
  「5.1–5.5 全过」是假命题）。
- 本地实证：三章夹具装配后 check_book 0 FAIL（5.5 三项实跑通过）+ 坏 zip 反向例
  strict exit 1。

### ★M2 std-skill 第④锚机械认锚（候补 2）

- `check_manuscript.py` 增 `RE_STD_SKILL` + `_has_retrievable_anchor` 认第④形态
  `std-skill:{skill名}:{条目}`（三段齐全即认锚，与 citation-verify §4d 逐字对齐；
  skill 可用性仍走 ToolSearch 成员协议，不在静态门禁范围）。
- 正负双向 10 例本地全过（④齐全/④带子锚/缺名/缺段 + ①②③ 形态回归不变形）。
- CI 新增「4.12d std-skill 第④锚正负双向」步骤（steps 24→25）。

### 回归

pytest 375+3skip 全绿；快速子集 69 passed。版本 → **2.11.3**。

## [2.11.2] — 2026-11-08 ★L 批次：CI 红灯修复（学科中立门禁回潮）+ 八轮审计增量收口

> 第七轮增量审计（v2.10.5→v2.11.1 delta 复核 + 三路独立只读审计交叉验证）确认的唯一
> P0 = **CI harness-gate step 7「学科中立性门禁」自 2026-11-04 起连续红灯**（~15 次），
> 与 CHANGELOG 各批次「CI 23 步全绿」声明矛盾（该声明从未被机械核验——两本 changelog
> 是 check_doc_consistency 免检文件，见 audit 交叉验证根因族）。

### ★L1 R7 判据数据外置（通用层零学科常量，ADR-02 收口）

- 病灶：v2.10.2 固化 R7 时三词典（ENTITY_MAP 120 / GENERIC 32 / THEME 73）+ 数值
  单位表写死 `scripts/verify_citations_r7.py` → 门禁 22 处 HARD 命中。v2.10.5 ★K
  只下沉 §7b 样例（5 词条），主体词典未动。
- 修法：完整判据数据外置 → `references/profiles/r7-entities-veterinary.json`
  （schema r7-entities/v1；entity_map/generic_entities/theme_entities/num_units 四键）；
  脚本只留加载与判定逻辑（`load_entity_data()`，坏文件显式 raise 不静默）。
- 等价性：三条数值正则 pattern 与外置前逐字比对通过；120/32/73 词典逐键相等；
  v5 迭代史三处实证样本（'80 %-100 %' 空格 / 25~50 区间 / 1568 例中文计数）回归通过。
- 门禁终态：`check_domain_neutral.py --root .` → **FAIL 0 | WARN 5**（HARD 0 / 路径 0），
  CI step 7 正向恢复绿。

### ★L2 路径中立性回潮修复（N-2，2 处）

- `tests/test_vendor_core.py:37`：`~/` 字面量 → `$WB_PLUGINS_ROOT` env 优先 +
  `$HOME` 展开拼装（行为等价，V1–V6 六项门禁重跑全过）。
- `references/skill-mounting.md:27`：平台路径写法改 `$HOME` 点目录描述，并把该处
  【待核实】升级为【已核验 2026-11-08】（平台依赖声明机制 = plugin.json
  `dependencies.mcpServers`/`connectors` 或根目录 `.mcp.json` 兜底——来源：开放平台
  官方文档 open.workbuddy.cn/docs/expert，联网核验完成）。

### ★L3 新增回归测试（tests/test_r7_entities_externalized.py，16 检查项）

T1 数据文件在位/schema/四键/规模 + 坏文件反向例（ValueError/FileNotFoundError 必抛）；
T2 判定行为不变（v5 三实证 + §7b 覆盖链 + pattern 字面等价）；
T3 门禁 0 HARD/0 路径/exit 0。

### 审计增量结论（本批登记，详见对话审计报告）

- **A 假边**：v2.11.0「未发现」措辞不严谨——`append_proofread_conclusion` 消费点
  在 ASSEMBLE（build_manuscript.py:814/:613），不在 CONSOLIDATION；CONSOLIDATION
  checklist（pipeline SKILL.md:681-692）不读 PROOFREAD 三件套 → 边名与消费点错位，
  按严格定义是弱/名义边（无协议语义变更，仅登记事实）。
- **E3/F3 断点坐实 [实]**：G6 第④锚 `std-skill:{skill}:{条目}` 在
  check_manuscript.py `_has_retrievable_anchor()`（:132-147）未实现——文档声称
  「4.12d 认锚」与机械实现不同源，标准 skill 挂载后判据无法被门禁消费。
- **机械护栏缺失根因族 [实]**：两本 changelog 为 check_doc_consistency
  IMMUNE_FILES（:61-62,:107）→ `CHANGELOG.md:62`「零结构耦合」失实（实测 ≥20 条
  引用/≥11 条结构耦合）与 SKILL_CHANGELOG 对 2.11.1 零登记均不被 CI 抓；
  E2 章节号引用（口径 SSOT=另一 skill §X）无机械拦截。
- **F 项三缺口 [实]**：5.4 文档称七项、check_book.py 只跑六项（漏
  check_term_dependency_graph）；5.5 在 CI 端到端先 check 后 build，docx 未生成
  时 N/A 短路整条；F2 样章协议零执行体（progress.py 无 notes 落点）。

### ★L4 连带修复（CI 静态契约评测抓出的 2 处，本地门禁盲区）

- F31b 判据收窄：`references/profiles/` 下新增判据数据 JSON 后，"每个 profile 含四节
  结构"把 JSON 也当 profile 文档扫 → 评测器只校验 `*.md`（JSON 是 R7 判据数据载体，
  schema r7-entities/v1，无四节结构是预期形态）。
- F32a 计数同步：README「静态契约基准 281 计分项」→ 282（实际计分项以评测器为准）。
- 本地静态契约评测复跑：282/282 全绿 1.000。此二项暴露「静态契约评测不在本地默认
  回归链」的盲区 → 列候补池第 7 项。

### ★L5 CI step 10「4.14 信封 19 字段」静默失败修复（L4 推送后实测暴露）

- 病灶：B2 批次（97545b7，2026-11-04）给 record_trace 加了时延门禁——缺
  `--phase`/`--start` 即 exit 2 拒写。CI 里该调用 `2>/dev/null` 吞掉 ERROR 且
  管道无 pipefail → 失败被静默成绿步输出，后置 python 断言找不到 trace 记录
  才 exit 1（本地复现 rc=2 但 pipeline rc=0）。
- 修法：CI 样例调用补显式 `--phase VERIFY --start <ISO8601>`（合规路径，非降级）；
  断言口径 19/19 → 19/21（★G4 后解析器按 21 字段枚举计数，19 = 信封样例平铺数，
  原断言在 B2 之前就写死了 19/19，从未对齐）；`2>/dev/null` → `2>&1`（不再吞错）。
- 教训：CI 门禁脚本自身的错误通路（吞 stderr/无 pipefail）会让「门禁失败」伪装成
  「门禁通过」→ 候补池第 8 项：harness-gate.yml 全文清理 `2>/dev/null` 盲区。
- L5b 补全（同根因扫描）：CI 内 record_trace 共 4 处调用（打回计数 / 信封 / 申诉
  正向 / 申诉负向对照）全部补齐 `--phase/--start`——4.14 step 首跑失败定位时逐处
  本地复现确认，未漏第三处。

### 候补池（本轮审计新增，按严重度排序，未实施）

1. 5.4 补跑第 7 项 + 5.5/5.3/5.4 测试补齐 + CI 端到端改「build→check」顺序（高）
2. std-skill 第④锚机械认锚（4.12d 增 RE_STD_SKILL）（高）
3. check_external_skills.py 接入 CI + 挂载消费闭环（中）
4. F2 样章批准态机械落盘（progress.py notes 字段）（中）
5. 章节号跨 skill 引用一致性拦截（中）
6. SKILL_CHANGELOG 对 2.11.1/2.11.2 补登记（低，纯登记·2.11.2 部分已补）
7. 静态契约评测（test_smart_textbook_team.py）纳入本地/CI 常规回归链（中）
8. harness-gate.yml 全文清理 `2>/dev/null` 吞错盲区（中——step 10 实证其可把门禁失败伪装成通过）

### 回归

pytest 全量（含新 16 项）；相位一致 23/0 不一致；文档一致 7/7；manifest 33/33；
domain_neutral FAIL 0；vendor V1-V6 全过；R7 self-test 通过。版本 → **2.11.2**。

## [2.11.1] — 2026-11-08 候补项全清（七项核销）

> 第七轮候补段 7 项逐项处理完毕：5 项本轮落地，2 项经核验为登记滞后（此前批次已做）→ 核销。

### ★F1 全书门禁测试（新增 tests/test_check_book.py，11 用例）

5.1 章清单（齐备 PASS / 缺章 / 孤儿章 / 字数偏差 >5% FAIL）×4；
5.2 知识域（未执行 N/A / 缺 domain FAIL / 依赖环 FAIL / 无环 PASS）×4；
5.5 合稿（无 docx N/A / 坏 zip FAIL）×2；CLI 无 book-spec exit 2 ×1。
—— check_book.py 门禁从零测试到 11 用例覆盖（判据共源：5.3 复用 check_manuscript、
5.4 复用 check_cross_chapter 已有测试，不重复测）。

### ★F2 样章验证→批量放大协议（book-orchestration §2 步骤③b）

CHAPTER_SCHEDULE 首批只跑样章（依赖序第一层 = B4 Kahn 第一波）；样章合格判据
三条（strict 全绿 / 字数 ±5% / 形态可作模板）；合格记 `notes=sample-chapter-approved`
后放大；不合格返修样章本身禁止放大。

### ★B SCOPE 字段化（pipeline §介入协议 增五要素模板）

【单元|判定|原因|证据|SCOPE】模板——SCOPE 的既有等价约束（返修粒度=节/examiner
禁改 draft/path-ownership 归属）字段化，不新增语义；G3 verdict/R5 报告天然携带
前四要素，主理人转派工单补 SCOPE 行即可。

### ★E4 运行时依赖显式声明（install.sh 头部）

硬依赖 python3>=3.10 / pytest / zip-unzip + 环境隐性依赖六项（指挂载规范 §7 附表）。
不虚构平台 dependencies 字段（WorkBuddy plugin.json 无该键——[待核实] 平台文档）。

### ★J5 std-skill 锚补进 scientific-figure

cell1 图说明行补 `[实]（std-skill:{skill名}:{条目}）` 锚形态引用（判据不作内容源）。

### 核销 2 项（登记滞后，此前批次已实现）

R7 THEME 白名单 profile 化（= K 批次 v2.10.5 theme_entities）；metrics 消费
conditional_skipped（= I-3a v2.10.3 [12] 指标）。

### 回归

pytest **375+3skip**（+11 = F1 新用例）；router 47/47；protocol_eval 1.000；
doc 7/7；manifest 33/33。版本 → **2.11.1**。候补池清零。

## [2.11.0] — 2026-11-08 第七轮：架构审计（loop+graph/耦合度）+ WIP 双升级

> 第七轮 = 架构审计员视角验证性审计（六项全覆盖：A 假边/B 五要素/C 车道/D 学习边/
> E 可插拔/F 生命周期）+ WIP=2 升级落地。零协议语义变更；PHASE_ORDER 23 相位不变。

### 审计结论（详见对话审计报告 GATE 1）

- **A 假边**：未发现（PROOFREAD→CONSOLIDATION 由 append_proofread_conclusion 实消费；
  B4/R2 边 scheduler×compute_metrics 双向命中；门禁 3 与节级自查是「子集 vs 全集」非重复）。
- **B 五要素**：四要素齐备；SCOPE 语义存在（「只回改对应节/禁改 draft/唯一归属」三处散落）
  但未字段化 → 候补段。
- **D 学习边**：manuscript-delivery v1.4.0 合并真实改进 SSOT+执行体（非空转）；
  发现 SKILL_CHANGELOG 登记漂移（task-router 1.3.0 与 v2.10.x 全漏）→ **本批回填修复**。
- **E2 依赖方向**：全包仅 4 条 skill 间引用，全部契约引用，零结构耦合。
- **F 生命周期**：立项→大纲→批量→统稿→交付全有协议；F1（check_book 零测试）/
  F2（无样章协议）/F3（无出版社挂载点）→ F3 由本批 WIP-1 解决，F1/F2 入候补段。

### ★WIP-1 自定义/标准类判据 skill 挂载规范（解锁外部标准 skill 生态）

- `references/skill-mounting.md`（新建 SSOT）：目录约定（`学科标准/external/` +
  external-skills.yaml 唯一登记）/ frontmatter 六必填（purpose 只许「判据」）/
  namespace 命名隔离（与包内 10 skill 零撞名）/ 卸载无残留双向判据 /
  B7 铁律继承（判据≠内容源；优先级 profile>用户文档>overrides>外部 skill）/ 
  隐性依赖附表（E4 实测：WebFetch/ToolSearch/ima/Obsidian/markitdown 六项）。
- `scripts/check_external_skills.py`（新建执行体）：四项机械校验（清单/撞名/
  frontmatter/双向一致），退出码 0/1/2。
- 七探针实测：无挂载 N/A / 正常挂载 / 撞名 FAIL / 卸载残留 FAIL /
  内容源拒载 FAIL / 挂载残留 FAIL / 双挂载共存 PASS。
- 过程自愈（如实记录）：清单解析 YAML 双形态（`- name: x` vs `- x`）首版漏 → 
  相对目录解析 bug → frontmatter 列表键（criteria_refs 值空）误判 → 空清单提前返回
  跳过反向残留扫描——四处全由探针抓出后修复。

### ★WIP-2 裁决车道分级 + 进化安全规范

- `references/decision-lanes.md`（新建 SSOT）：绿/黄/红三车道定义 + 11 个运行时
  裁决点逐一归道（判道公式：可逆性×影响面×判据机械化程度）；进化红道全链
  （diff 预览→实现→反向例测试→CI→changelog→版本→release-check→推送）/
  黄道/禁改项（信封字段集/归属表/PHASE_ORDER/脚本只报不 spawn/生成者审查者分离）。
  **只定义分级，不改任何现有门禁阈值**。

### D 项回填（顺手修）

SKILL_CHANGELOG 补登记：task-router v1.3.0、agent-harness-protocol v1.8.0、
citation-verify v1.7/1.8、pipeline v1.6.0、team-generation v2.0.0、
learn-protocol 枚举扩容、book-orchestration 新增（此前漏登记）、本批两规范。

### 候补段（登记不丢弃）

F1 check_book 门禁测试、F2 样章验证协议、B SCOPE 字段化、E4 dependencies 声明、
J5 std-skill 双挂 scientific-figure、R7 THEME 白名单 profile 化、metrics 消费
conditional_skipped。

### 回归

pytest 364+3skip；router 47/47；protocol_eval 1.000；doc 7/7；manifest 33/33。
版本 → **2.11.0**。

## [2.10.5] — 2026-11-07 第六轮：R7 核验器判据层学科化（K 批次）

> 第六轮扫描（K1-K5）确认唯一结构性缺口：verify_citations_r7 的三词典
> （ENTITY_MAP 120 词条 / GENERIC_ENTITIES / THEME_ENTITIES 74 对象）100% 兽医域
> 硬编码且不读 profile——「任意专业」目标的直接障碍（与 B3 已完成的判据层学科化同构违规）。

### ★K R7 词典下沉 profile §7b

- **profile 侧**：三 profile（veterinary/computer-science/law）各增 §7b
  「R7 核验实体词典」扩展位——`entity_map`（中文名: 英文候选|候选）+
  `theme_entities`（文献核心对象白名单，顿号/逗号分隔兼容）。
  veterinary 配置为与内置同源的 74 对象全量；CS/law 各配 8 对象示例
  （真实教材按知识域扩充）。
- **核验器侧**：`--profile` 参数 + `load_profile_entities()` / `apply_profile()`——
  §7b 有配置则**覆盖**内置兽医默认；profile 缺失显式 WARN；veterinary 无 §7b
  静默回落（内置即兽医域，语义等价）；非兽医学科缺 §7b → WARN「系统性假阳性」。
- **examiner MD**：R7 命令模板补 `--profile {discipline}` 必给项。
- **self-test 扩学科中立断言**（第 5 组）：veterinary 无 WARN / CS §7b 解析
  （哈希表→hash）/ law 可解析 / 无 profile 静默。

### 修复过程自愈（如实记录）

- §7b 标题正则首版漏「句点+空格」形态 → 兼容 `[.．]?\s*`；
- veterinary §7b theme 首配 9 对象示例 → **端到端回归当场抓出 6 处主题错配假阳性**
  （野鸟界面/类器官等不命中）→ 扩为 74 对象全量 + 顿号分隔兼容后判定分布恢复 21/3。
  此事故即 K 批次的价值证明：示例配置当全量用会被回归探针抓住。

### 回归

pytest 364+3skip（单独复跑确认此前 1 error 为并发资源抖动非代码问题）；
ch_02 + profile=veterinary 端到端 **21/3 与基线完全一致（零回归）**；
self-test 5 组断言全过。版本 → **2.10.5**。

## [2.10.4] — 2026-11-07 第五轮：R7 消费接线 + 疫情统计源 + 观测相位白名单

> 第五轮「声明 vs 实现」扫描（J1-J9）。零协议语义变更——全部是消费端接线与判据补全。

### ★J1 R7 核验器接线进 examiner MD（R3 追加手段）

固化后的 verify_citations_r7.py 此前无消费端接线（成员 MD 不知道它存在）。
examiner MD R3 段增「R7 批量复核」条款：整章 [实] 锚点 >10 条时追加运行，
判读纪律三则（部分支持=返修线索 / 主题错配须人工复核题名 / 摘要级只记不判死）
随派单注入生效。

### ★J2 citation-verify 方法 4 增「疫情/流行病学统计源」行（v1.8.0）

R7 ch_02 实证的病灶类型进判据表：病毒学/病原学综述支撑疫情统计数字 =
「主题对、数据源错」→ 判「数值无源」，处置换专属统计源（WHO 区域办/FAO
EMPRES-i/WOAH WAHIS/卫健委公报/CNKI 流行病学综述）或降级待核实。标签
`[实·疫情统计]`。

### ★J3 task-router review-section 纪律⑥：contract_check --task-type 验收

主理人收节审产出后必须调 `--task-type review-section --section {节号}`
激活条件产物必查（省略 = verdict 缺失核不到）。

### ★J4 record_trace 观测相位白名单 OBSERVATION_PHASES = {CONTRACT, COLLAPSE}

I-3 两机制用的观测相位此前会 WARN「未知相位」（不在 PHASE_ORDER）。
入白名单后告警清零，latency_by_phase 按观测桶归类。

### ★J7 learn-protocol signal_type 枚举 7→8 值：+citation_r7_flagged

R7 标记的「部分支持」锚点自动生成候补（此前 R7 结果无 learn 侧通路，
L2/L3 返修批次容易漏掉）。

### ★J8 compute_metrics citation_pass 优先源 = R7 全文级结果

r7_result.json 存在 → 用 R7 判定（支持/总数）并标 citation_pass_source=r7(全文级)；
无 → 回退 R3 报告正则（标 r3）。真实工作区验证：ch_02 = 0.88 (r7, 21/24) ✓

### ★J9 metrics_baseline 新指标覆盖验证（零改动）

flatten_numbers 通用展平器自动覆盖 reasoning_chain_coverage /
conditional_artifacts_coverage / product_quality.citation_pass_rate——
实跑验证 conditional_artifacts_coverage 入快照 ✓（None 时正确跳过不造 0）。

### 回归

pytest 364+3skip；router 47/47；protocol_eval 1.000；doc 7/7；manifest 33/33。
版本 → **2.10.4**。

## [2.10.3] — 2026-11-06 I-3 收口：两项残余观测缺口清零

> 上轮（v2.10.2）登记的最后 2 项未落地观测增强。零协议语义变更。

### ★I-3a 条件产物核对结论落 trace + [12] conditional_artifacts_coverage

- **缺口**：H2 条件产物机制只有 contract_check 的 stdout 信息行，metrics 无法回答
  「--task-type 激活率」——机制是否被真实使用不可观测。
- **落地**：contract_check 常规/激活核对各落一行 STATUS 观测行
  （notes=conditional-skip (N skipped) / conditional-checked: <task_type>，
  附 conditional 子对象 {skipped, verdict}；fcntl flock 同源口径，写失败 WARN 不阻断）；
  compute_metrics 增 [12] conditional_artifacts_coverage（激活占比；无数据 → None 不当 0）。
- **端到端冒烟**：常规+激活各一次 → 2 观测行 → [12] = 0.50 正确。

### ★I-3b 坍缩跳过机械锚（generate_team.py --declined-trace）

- **缺口**：G1「用户跳过节级坍缩 → trace 记 section-collapse-declined」只是主理人手记义务，
  无脚本入口 ⇒ 「提示义务是否履行」不可机械审计。
- **落地**：generate_team.py 增 `--declined-trace WORK_ROOT` 快速通道——落一行
  notes=section-collapse-declined 观测行后退出；与 --scope/--section/--blocks 互斥（exit 2）；
  --design/--out 改为条件必填（declined 通道可省，常规路径缺参显式报错不静默）。
- **冒烟 4 例**：正例落锚 / 互斥反例 exit 2 / 无 design 报错 / 常规提案回归 exit 0。

### 回归

pytest 364+3skip；router 47/47；protocol_eval 1.000（6 组件）；doc_consistency 7/7；
manifest 33/33。版本 → **2.10.3**。

## [2.10.2] — 2026-11-06 第四轮深化：R7 核验器固化 + D7 门禁 + 推理链覆盖率指标

> 立项依据 = 第四轮「声明 vs 实现」扫描（9 缺口，按「文档承诺 ≠ 实现存在」纪律）。
> 本批零协议语义变更——全部是「把已声明但未落地的机制变成可执行体」。

### ★I-1 R7 核验器固化入包（scripts/verify_citations_r7.py 新建）

- **缺口**：v1–v5 迭代核验器一直活在 /tmp（会话临时区），清理即丢失——而 R7 复核是
  「门禁 4.12d 只校验格式不校验真伪」的唯一补位手段，属主链路资产。
- **固化**：合并 /tmp v5（分层判定+词表统一）与 v4（引用单元提取），逻辑零改动；
  三处工程化调整（路径参数化 / 产物落 章节/{ch}/review/r7_result.json / --self-test 自检）。
- **已知边界如实写入 docstring**：THEME 白名单有「主题错配」假阳性史（v4 实测 11 处误报）——
  该判定须人工复核题名后采信；脚本输出自带此提醒行。
- **双章真跑对照**：ch_02 支持 21/部分 3（与 /tmp v5 完全一致）；ch_01 判定与已知边界一致。
- **self-test 4 断言**：多锚分句归属 / '80 %-100 %' 空格形态 / 区间+中文计数抽取 / 实体抽取。
  修复合并遗漏的 UA/CTX 常量与 docstring 非法转义（SyntaxWarning 清零）。

### ★I-1b protocol_eval 增第 6 组件 conditional-artifacts（4 用例）

- H2 六探针的语义固化为离线评测：常规核对跳条件产物 / review-proofread-score 激活 r5_score /
  review-section 占位清单 / 未知 task_type ⇒ None。
- 修复两处新写代码缺陷：结果字段名 pass→ok（run_cases 消费 'ok'）；用例期望值改 {ch} 未展开口径。
- 全组件 6 组件 1.000。

### ★I-2 D7 门禁 + reasoning_chain_coverage + 段级抽查契约锚

- **D7（check_doc_consistency 第 7 判据）**：契约 task_type_required 键 ⊆ router §1 枚举
  （枚举漂移会静默 UNKNOWN_TASK_TYPE）+ G5 工具总表锚计分（scout L1/examiner L3 引用行必查）。
  正反双向验证：负向例（混入 fake-task-xx）必拦；恢复后 7/7。
- **compute_metrics [11] reasoning_chain_coverage**：带 gate_verdict/root_cause 的关键决策行中
  reasoning_chain 非空占比（G4 声明的可审计性指标落地）；冒烟 1/2=0.50 正确。
- **契约登记 review_duties.R2_paragraph_spot_check**：段级抽查义务（数值段 100%/定性段 30%
  因果三段）此前只是 pipeline §3.7 文字声明，现入契约锚。

### 回归

- pytest **364 passed + 3 skipped**（+1 = D7 负向例测试）；router 47/47；protocol_eval 1.000（6 组件）；
  doc_consistency 7/7；manifest 33/33。版本 → **2.10.2**。

## [2.10.1] - 2026-11-06 ★升维收口 H1-H5：执行体接线补全（文档承诺 → 实现存在）

- quality-examiner / team-lead 路由装配补强（R7 信号 → 路由分发链路打通）
- references/member-contracts.json / path-ownership.md 补建（角色装配可达性 + 路径唯一归属）
- scripts/check_doc_consistency.py / contract_check.py 强化（契约一致性判据）
- tests/test_router_eval.py 扩用例（+7）
- 配套 `skills/SKILL_CHANGELOG.md` 登记：task-router v1.2.0→v1.3.0 / agent-harness-protocol v1.7.0→v1.8.0 / textbook-pipeline-workflow v1.5.0→v1.6.0 / team-generation v1.0.0→v2.0.0

## [2.10.0] — 2026-11-05 升维批次：三级坍缩 + 节级审查 + 推理链信封 + 工具编排总表

> 立项依据 = 第三轮升维诊断（`tb-writer/docs/smart-textbook-team-升维设计-2026-11-05.md`）G1–G7。
> 本批 **不新增相位**（`PHASE_ORDER` 仍 23 相位），全部为「新增可选协议」——
> 旧路径行为零破坏：坍缩不指定 scope 即章级、不派 review-section 即跳过节审、
> 缺 reasoning_chain 仅 WARN。

### ★G1 · 三级坍缩（章/节/块）—— team-generation v2.0.0 + generate_team.py 扩参

- **病灶**：动态坍缩只到章级（`dynamic-members.yaml` 以 `chapter:` 为作用域键），
  长章内异质主题（如一章含病毒病+细菌病+寄生虫病）被迫共用一套领域视角——
  不满足「按主题/模块以章/节/更小单位动态坍缩」目标。
- **变更**：
  - 作用域三级化：`chapter`（默认，v1 行为）/ `section`（单节）/ `block`（知识块簇）；
  - `generate_team.py` 新增 `--scope {chapter,section,block}` + `--section <节号>` + `--blocks KB-xx,...`
    （scope 与参数互检 fail-fast：缺参/语义冲突 exit 2，不静默降级）；
  - 节级域提取三级来源：§C「覆盖知识块」列反查 §A 锚 → 退化为 §C 行文本域名词匹配 → 空则报错不猜；
  - 注册表 v2 `scopes:` 结构（v1 扁平 `members:` 兼容可读，等价 `scope: chapter`）；
  - **闸门 per-scope**：章级确认 ≠ 节级确认；节级提案否决 ≤3 轮 → 停机报用户；
  - **节级坍缩提示义务**：异质知识域 ≥2 且字数 >8000 → 主理人必须提示（用户跳过记 trace 放行）；
  - 节级视角注入链：注册表 → writer 派单「本节领域视角」段 → examiner R2 同视角复核。
- **实测**：正例（章级/节级 section 3/块级 KB-01,KB-03 全部正确产出提案）+
  反例（KB-07 不存在 → exit 2；scope 缺参 → exit 2；语义冲突 → exit 2）全部通过。

### ★G3 · 节级审查回路 —— task-router v1.3（16→17 类）+ pipeline §3.7

- **病灶**：撰写已节级化（§3.6），但 VERIFY R1-R3 仍是整章审查——40 节大章 R2
  一次性吞整章上下文，逐节深度核验靠 examiner 自觉。
- **变更**：
  - task-router 新增 `review-section`（波次收口检查，不新增相位）；
  - pipeline 新增 §3.7：节净字数 **<800 字跳过节审**（防成本倒挂）；判据 = 章级 R2
    四维矩阵节子集 + §C 节契约项（**判据源唯一，不新增判据**）；单节 verdict ≤2 轮；
    同波多节可并行（verdict 落 `sections/{节号}.verdict.md`，路径互异）；
  - **段级抽查**（R2 内嵌）：含数值段 100% / 纯定性段 30%（固定步长）查因果三段；
  - member-contracts examiner 增可选产物 `sections/{节号}.verdict.md`。

### ★G4 · 决策推理链结构化 —— harness v1.8.0 信封 19→21 字段

- **病灶**：三类关键决策（四道门禁裁决 / examiner blocking 判定 / 介入根因判定）
  无强制推理链字段，trace 的 gate_verdict 只有结论无依据链，事后审计靠翻报告。
- **变更**：
  - 信封新增 `reasoning_chain`（decision/criteria_refs/evidence_refs/computation/
    alternatives_considered——criteria_refs 必指 SSOT 文件 §节）与 `divergence`
    （parties/issue/resolution/rule_ref——裁决必引 harness §0 仲裁表条目）；
  - `record_trace.py` 新增 `--reasoning-chain` / `--divergence`：非法 JSON 拒收（exit 2），
    decision+criteria_refs 缺失 WARN（渐进接入）；`ENVELOPE_FIELDS` 19→21，
    `ENVELOPE_FIELDS_PARSED=n/21`；
  - `validate_envelope.py`、静态契约 F38d、harness §1 模板与 §6.1 字段表同步 21 字段口径。
- **实测**：正向写入（reasoning_chain+divergence 全落 trace）+ 非法 JSON 拒收（exit 2）通过。

### ★G5 · 工具编排总表 —— references/tool-orchestration.md（新建，SSOT）

- **病灶**：工具降级链散落 5 处（scout 五层 / examiner R3 / harness §5 /
  citation-verify 方法 1–4d / scientific-figure 数据四级），新增工具要改 5 处，
  单点故障替补靠记忆。
- **变更**：8 行编排总表（L1 本地检索 / L2 学术 / L3 引用核验 / L4 法规 / L5 数值触发词 /
  L6 绘图数据 / L7 绘图执行 / L8 文献级定位）× 7 列（环节/P0/P1/P2/单点故障替补/消费成员）；
  通用铁律 4 条（前缀禁写死/静默失败判定/失败留痕/兜底穷尽≠默认通过）；
  scout/examiner MD 加「编排总表锚」引用行（总表与成员 MD 冲突时以总表为准并上报）。

### ★G2 · R5 评分默认落盘路径 —— score_quality.py 双落盘 + 契约登记

- **病灶**：R5 评分段依赖运行时 `--produce` 显式指定，漏传即静默无处落盘，
  静态契约抓不到（复诊 R5 遗留）。
- **变更**：`score_quality.py` 默认双落盘——运行态 SSOT（门禁 4.14 消费，不变）+
  契约路径 `章节/{ch}/review/r5_score.json`（contract_check 必查）；
  契约路径写失败不阻塞主产物但显式 WARN；member-contracts examiner must_produce 登记。

### ★G6 · 学科标准 skill 挂接 —— Tier 0 第④形态

- **变更**：scout Tier 0 增「std-skill」形态（ToolSearch 按「教材标准/教学标准/curriculum
  standard」现查，命中与 ima 同级）；本地源锚第④形态 `[实]（std-skill:{skill名}:{条目}）`；
  citation-verify v1.7.0 方法 4d 承接（三段齐全门槛；skill 不可用降 `[待核实]` 不阻塞检索）。

### 一致性

- 两份 plugin.json + install.sh VERSION → **2.10.0**（manifest 同步门禁 M 系覆盖）；
- 版本升档：team-generation 1.0.0→**2.0.0**、task-router 1.2.0→**1.3.0**、
  harness 1.7.0→**1.8.0**、citation-verify 1.6.0→**1.7.0**、pipeline 1.5.0→**1.6.0**；
- ★G7 SSOT 收敛路线声明（维持三处对齐 + 机械检查现状，收敛随下次协议修订顺带做）。

### 回归基线（本批收口实测）

- `pytest tests/ -q`：**363 passed, 3 skipped**（改动后全绿）；
- router eval：**17 类 / 47 用例 PASS**（枚举表 SSOT 派生自动跟随）；
- 三级坍缩正反例 8 项、reasoning_chain 正反例 2 项全过。

## [2.9.0] — 2026-11-05 R3 遗留批次：习题位标记口径统一（L1a）+ 标签/漂移口径修正（L2/L4a）

> 立项依据 = R3 真实节级跑批报告 §8「遗留发现 L1–L4」的逐条收口。
> 本批四条病灶中，**L4a / L2 / L4b 已在前序批次落地**（见下「本批已含」）；
> 本条目主记 **L1a（习题位标记口径统一）** 与 **版本号/清单对齐**。
> **R3 不新增相位**：`PHASE_ORDER` 仍 23 相位。

### 修复：习题位标记两套形式并存（L1a · 真缺陷，4.8 形同虚设）

**病灶（实测，非推测）**：`stt-diag-20261101/B/findings-B.md:202` 已记录——
`RE_EXERCISE.findall('[习题位 3.6：理解×2]')` → `[]`，
而 `findall('[习题 1-1]')` → `[('1','1')]`。
即 `agents/subject-writer.md` 规定 writer 写的 `[习题位 {节号}：{Bloom}×{题数}]`
**永远匹配不到**判据正则 ⇒ 判据 4.8 恒走「本章无 [习题 X-Y] 标记」WARN 分支
⇒ **习题位缺失 / 断号永不被拦**。

**权威数**：书稿层形式 `[习题 {章}-{序}]` 在 **5 处**声明
（`references/chapter-structure.md` / `references/profiles/veterinary.md` /
`skills/manuscript-delivery/SKILL.md` §1.3 / `scripts/check_manuscript.py` 的
`RE_EXERCISE` / `scripts/compute_metrics.py` C9），
legacy 形式只在 **1 处**声明（`agents/subject-writer.md`）⇒ 以书稿层形式为唯一权威。

**两层语义分工（v2.9.0 裁决，不再抹平）**：
| 层 | 位置 | 形式 | 编号依据 | 判据 |
|---|---|---|---|---|
| 设计层 | `chapter_design.md` §C | `[习题位 {节号}：{Bloom}×{题数}]` | 所在节 | examiner R1/R2 按 §C 核 |
| 书稿层 | `draft.md` / `交付/*.md` | **`[习题 {章}-{序}]`** | 全章习题流水号 | 4.8（连续）/ **4.8b（格式）** |

**变更**：
- **新增判据 4.8b**：legacy 形式在书稿层**显式判 FAIL**。
  理由：legacy 若不被识别，真实稿件里已存在的习题位就是**静默隐身**的——
  章节「看起来有习题」，但 4.8 与 C9 都当它不存在，只表现为「缺」而非「错」。
  「失败必须显式报错，不得静默放行」⇒ 格式用错必须报错。
- `agents/subject-writer.md`（v2.1.0 → **v2.2.0**）：书稿层形式改为 canonical，
  并**显式禁止** legacy 形态 + 说明「设计层节号 → 全章流水号」的映射职责。
- `agents/didactic-architect.md`（v2.2.0 → **v2.3.0**）：保留设计层结构化语义，
  并声明「不得原样落进书稿」。
- `scripts/count_net_words.py`：`[习题 {章}-{序}]` 整行 / 行内**必须剔除**——
  否则统一后新形式不被剔除 ⇒ 净字数口径漂移（两个形式都剔除）。
- `scripts/compute_metrics.py` C9：canonical 与 legacy **都算「习题位存在」**——
  结构完整率只答「有没有」，格式由 4.8b 单独判，否则同一处缺陷被
  **重复计一次**（结构扣分 + 格式 FAIL）⇒ 指标失真。
- `references/chapter-structure.md`（v1.2.0 → **v1.3.0**）/
  `references/profiles/veterinary.md`（v1.0.0 → **v1.1.0**）/
  `skills/manuscript-delivery/SKILL.md`（v1.3.0 → **v1.4.0**，含 §1.3 两层分工表 +
  §4 判据表登记 4.8b）/
  `skills/textbook-pipeline-workflow/SKILL.md`（v1.4.0 → **v1.5.0**，3.4 判据 + 统稿 checklist）：
  口径同步。

**真实产物迁移（书稿层 5 文件 / 16 处）**：
`tests/fixtures/smart-textbook-team/章节/ch03/draft.md`（1 处）、
`tests/fixtures/smart-textbook-team/e2e_ch06/章节/ch06/draft.md`（5 处）、
`.omc/e2e-p1/章节/ch08/draft_R1.md` / `draft_R2.md`（各 5 处）、
`.omc/e2e-before/章节/ch08/draft.md`（5 处）。
迁移后实测：4.8 由「**恒 WARN（无标记）**」变为「**习题位编号连续（N 个）PASS**」——
即这些章节的习题位**第一次真正进入门禁视野**。
（`chapter_design.md` 属设计层，保留 legacy 语义不动。）

### 修复：数据标签完整率分母口径（L2 · 指标说真话）

- **病灶**：触发词命中 188 句中 **155 句只有触发词而无数值**
  （如「本病多见于日龄较大鸡群」）⇒ 原口径把无数值定性描述计入分母
  ⇒ 覆盖率被系统性稀释（真值约 0.21，口径读数 0.17）。
- **修法**：分母只算「**带具体数值**」的陈述句（数字 + 单位/百分号；
  纯序号「3号舍」不算数据）——协议原文是「每条**学科数据**必须带标签」。
- **效果**：标签完整率 0.172 → **0.203**（ch_01 32/188 → 27/133）。
  剩余 106 个未标注句**确认为真实内容缺陷**（非指标问题），转入内容返修。

### 修复：安装态检查器假漂移淹没真漂移（L4a）

- **病灶**：`install_state_check.py` 用**逐个点名**的固定排除目录清单
  ⇒ 每包有自己的运行态目录（`.harness-runs/` / `02-design/` / `03-code/` /
  `packages/.mirror_backups/` …），漏一个就多一批假漂移。
  实测 30 项「假漂移」淹没 39 项真漂移。
- **修法**：改用**源码仓自己的 .gitignore 语义**
  （`git ls-files --others --ignored --exclude-standard --full-name`），
  逐路径**精确匹配**（不做任何目录级推断——两次踩坑：
  取首段会把整个 `packages/` 剪掉，取所在目录会把整个 `scripts/` 剪掉）。
  **必须加 `--full-name`**：不加时路径相对当前工作目录而非仓根，
  与 `collect_files` 的「相对包根」口径对不上 ⇒ 排除静默失效。
- **效果**：假漂移 30 项消除；真漂移 39 项正常报出。

### 本批已含（前序批次已落地，此处仅记录）

- **L4b 安装态同步**：`vet-med-ppt-team` 安装态 3.28.6 → **3.28.8**
  （`git archive HEAD` 只同步**已提交内容**，不混入源码侧 11 个未提交在制品）；
  注册表 `installed_plugins.json` 更新 `installPath`/`version`/`lastUpdated`，
  **保留 `installedAt`**；同步前已备份注册表到宿主安装根的 `backups/` 目录
  （文件名 `installed_plugins.20261105-3.28.8.json`）。

### 修复：跨平台清单版本漂移（继承的 P3-1 缺陷）

- `.codebuddy-plugin/plugin.json` 版本 2.5.0 ≠ `.claude-plugin/plugin.json` 2.8.0；
  `description` 两份不一致；`install.sh` VERSION 与 plugin.json 不一致；
  README 头部版本号与 plugin.json 不一致 ⇒ **清单同步门禁 29/33（4 项失败）**。
- 现全部对齐 **2.9.0** ⇒ **清单同步门禁 33/33 全绿**。

### 测试

- `tests/test_exercise_marker.py` — **新增 23 例**（L1a 专项，正反双向）：
  canonical 识别 / legacy 显式 FAIL / 4.8 与 4.8b 互不遮蔽 / 规范层口径一致 /
  净字数剔除（整行 + 行内）/ C9 canonical 与 legacy 都算存在 /
  **3 轮反向注入**（关 4.8b / 正则放宽 / 净字数退回旧口径 ⇒ 用例必须 FAIL）。
- `tests/test_install_state_check.py` — **新增 7 例**（L4a），并修正 4 处**恒真断言**
  （`assert 'SRC_ONLY' not in stdout` 恒真——报告从不出现该字面量 ⇒ 无保护力）。
- `tests/test_compute_metrics_label.py` — **新增 6 例**（L2 分母口径）。
- 全量 pytest：**340 → 363 passed**（3 skipped），0 failed。
- 静态契约基准：**281/281 = 1.000**（新增 F19b）。
- 五道静态门禁全绿：protocol_eval / doc-consistency 6/6 / 相位一致性 23 相位 /
  declaration（TECH_DEBT=0）/ domain-neutral（FAIL 0）。

### 破坏性变更

- **书稿层习题位标记必须用 `[习题 {章}-{序}]`**；legacy `[习题位 …]` 被 4.8b 判 **FAIL**。
  存量书稿需迁移（迁移规则见上；本批已迁 5 文件 16 处）。
- `count_net_words.py` 剔除口径扩展到 canonical 形式 ⇒ 含新形式习题位的稿件，
  净字数读数会**下降**（此前被计入）——这是修正，不是回归。

---

## [2.8.0] — 2026-11-05 R1 批次：protocol-eval 组件评测集（闭环末环落地）

> 立项依据 = 实施后复诊报告 §3.2 R1：「首诊 §3.4.2 的五环闭环里，
> **评测回归**是唯一的**验证闸门**——它决定「协议改完到底有没有变好」。
> 现在缺它，等于**改协议变成盲改**」。
> 病灶实证 = `skills/learn-protocol/SKILL.md` 流程第 4 步「protocol-eval 回归」
> **只存在于文字、零实现** ⇒ 首诊 §3.3 模块表承诺的 `L4 反馈 / ★protocol-eval`
> 是「文档已承诺但零实现」。
> **R1 不新增相位**：`PHASE_ORDER` 仍 23 相位。

### 新增：协议组件评测执行体 `scripts/protocol_eval.py`

- **首批 5 组件**（复诊 §3.2 R1 表）：
  | 组件 | 评测维度 | 判据 |
  |---|---|---|
  | 路由置信度阈值 | `routing_confidence ≥70` 的升级/直派边界 | 阈值上下各 1 分的归属须翻转 |
  | 熔断窗口 | E3 `CLOSED→OPEN→HALF_OPEN` 状态迁移 | 半开探测次数、恢复条件 |
  | 预算优先级 | `budget_guard` 三档削减顺序 | 削减次序符合 protocol |
  | 节级拓扑（B4） | `strong-dep` 必先行、同波无强依赖 | 波次划分确定且可复现 |
  | 恢复分类（B4） | `RECOVERABLE`/`NEVER_PRODUCED` 判据 | 基线损坏 ⇒ 不判「从未产出」 |
- **调用真实组件实现**（`importlib` 加载 `scripts/` 下真实模块），
  **不造影子实现**——影子实现会与真实现漂移，评测就变成「自己判自己」（自证）。
- **输出格式 = 分数 + 失败项清单**（与 `tests/test_router_eval.py` 同范式），
  schema `stt.protocol_eval/1`。
- **边界纪律**：**只报分、不改协议**——协议修订权在主理人 + 管家节点评审门。
- `--component` 单组件评测 / `--threshold` 总分门槛 /
  `--component-threshold` 组件级底线 / `--save-eval` 落盘 /
  `--cases` 外部用例集；退出码 `0` 达标 / `1` 未达标 / `2` 输入错 / `3` 用例集损坏。

### 门禁接入：双闸（总分 + 组件级底线）

- 复诊 §3.4 指标表口径 = 「各组件 eval 通过项 / 总项」**跨组件合并**算总分。
- ⚠️ **实测发现合并口径的稀释缺陷**：把熔断阈值改坏（熔断永不触发）后，
  总分仅从 1.000 掉到 **0.882**，**仍 ≥0.80 门槛** ⇒ 门禁放行了一个已坏的协议。
  这与「熔断是最后一道安全闸」的性质直接冲突。
- ⇒ 门禁改为**双闸**：① 总分 ≥0.80；② **每组件 ≥0.80**，任一组件跌破即拒绝合入。
- CI 接入（`harness-gate.yml` 第 9 道门禁），含**负向验证**
  （组件阈值抬到不可达 ⇒ 必须 exit≠0）。

### 顺带修复真实缺陷

1. **熔断状态机缺 HALF_OPEN 态**（`scripts/e3_window.py`）：
   协议（`skills/agent-harness-protocol/SKILL.md` §4）定义三态
   `CLOSED→OPEN→HALF_OPEN→CLOSED`，但实现只有两态——
   `HALF_OPEN` 与 `exit 2` **只写在 docstring 里、从未实现**。
   现补齐三态迁移 + `--probe`（显式「用户已处置」标记）：
   OPEN → HALF_OPEN（放行 1 个探测任务）→ 探测成功回 CLOSED / 探测失败回 OPEN。
   「用户处置」必须显式 `--probe`——编排者不得自行把 OPEN 降级，
   否则熔断就成了可绕过的软闸。
2. **`--json` 输出被组件 stdout 污染**（`protocol_eval.py`）：
   被测组件（`e3_window.record` 等）直接 print 到 stdout ⇒ JSON 不可解析、
   机器读不了评测结果。现评测执行期间重定向 stdout。
3. **`load_component` 不缓存导致反向注入失效**（`protocol_eval.py`）：
   每次重新加载模块 ⇒ patch 的是旧实例、评测跑的是新实例 ⇒
   反向用例假绿。现缓存已加载模块。

### 指标接入：`protocol_eval_score`（`scripts/compute_metrics.py`）

- 新增 `[10] 协议评测分数` 段：总分 / 通过数 / 分组件得分 / 失败项前 5。
- 数据源 = `运行态/protocol_eval.json`（由 `protocol_eval.py --save-eval` 落盘）。
- 数据不足 ⇒ **`None` + 说明，不静默当 0**——0 分会被误读成「协议全挂」，
  而真相是「没跑过」。
- `references/path-ownership.md` 补 `运行态/protocol_eval.json` 归属行。

### 协议层

- `skills/learn-protocol/SKILL.md` **v2.0.0 → v2.1.0**：
  流程第 4 步「protocol-eval 回归」从**文字承诺落地为执行体**，
  补命令、退出码表、双闸口径说明。

### 回归

- 新增 `tests/test_protocol_eval.py`：**23 例**（含 6 条**反向注入**）。
- **核心纪律**：评测集全绿本身不能证明评测集有效（它可能什么都没测）。
  故本文件的核心是**反向注入**——把真实组件行为改坏
  （阈值、削减顺序、状态机、分波、分类判据），
  评测集**必须**报 FAIL 且跌破门槛；注入后仍全绿 ⇒ 该组件用例是自证的。
- 全量 pytest **304 → 330 passed**（3 skipped）；
  doc-consistency 6/6；相位 23 相位 / 32 md / 386 字面量 / 0 不一致；
  declaration `TECH_DEBT=0`；domain-neutral FAIL 0 / WARN 0。

## [2.7.0] — 2026-11-05 R4 批次：存量章节 exports/imports 补声明（依赖图真激活）

> 立项依据 = 实施后复诊报告 §3.4 残留 R4：「`exports`/`imports` 存量章节零声明
> ⇒ 第 7 项只产 `WARN`，依赖图是空的。机制可用但**未被真实数据激活**」。
> 口径 SSOT = `skills/textbook-pipeline-workflow/SKILL.md` §3F-1
> 「存量章节渐进接入」。
> **R4 不新增相位**：`PHASE_ORDER` 仍 23 相位。

### 数据层：首批存量章节补声明（真实教材）

- 教材工作区 `tb_禽病学-职业本科版` 的 `ch_01` / `ch_02` 补 YAML frontmatter：
  - `ch_01` **exports** 6 项（`五维鉴别框架`/`六类临床表型分型`/
    `实验室诊断标准操作规程`/`H9N2亚型禽流感`/`低致病性禽流感`/`新城疫`）
    —— 每项都在正文有**定义性表述**（小节号已逐一取证）；
  - `ch_02` **exports** 4 项 + **imports** 3 项（`H9N2亚型禽流感`/`新城疫`/
    `低致病性禽流感`，均 `from: ch_01`）。
- 顺带补齐两章的七项 frontmatter 元数据（原先**完全没有** frontmatter）。
- **实测**：第 7 项 `WARN 2 → 0`、`declared_chapters` 非空、
  `--affected-from ch_01` BFS 闭包命中 `['ch_02']`、`imports ⊆ exports` 零 FAIL。
- **反向例**：删 `ch_01` 的 `新城疫` exports ⇒ `ch_02` 立即 FAIL
  「已不在 ch_01 的 exports 里」；补回 ⇒ 翻绿。

### 符号口径澄清（依赖图 vs 术语表，两套口径不可混用）

- 依赖图的 `imports.term` 必须与上游 `exports` 项**逐字相同**（判据按精确匹配），
  但**本章正文的书写形式可以不同**：上游导出「H9N2亚型禽流感」、下游正文写「H9N2」
  ⇒ `imports.term` 仍写「H9N2亚型禽流感」。
- `references/profiles/veterinary.md` §5.1 的「标准写法」是**内容门禁**
  （术语别名检查）的口径；依赖图用的是**符号标识**口径。两者不可互相替代。

### 顺带修复真实缺陷（`scripts/build_manuscript.py`）

- **「draft 无 frontmatter」WARN 被静默吞掉**：原判据 `if not existing:`——
  draft 只需带上**任何一个**键（如渐进接入的 `exports`/`imports`），`existing`
  就非空 ⇒ 这条 WARN 整条消失，而七项其实仍靠推导兜底。
  存量章节补依赖声明**正是**这个场景。
- 改为**按缺项计数**：`draft frontmatter 缺 N 项元数据（[...]）→ 已按推导值补齐`。
  「实际净字数」不计入缺失项（它由装配器实测得出，draft 侧本来就没有，
  算作缺失会永远报一条假 WARN）。
- 三态判据回归：① 无 frontmatter ⇒ 「draft 无 frontmatter」；
  ② 只有 `exports` ⇒ 「缺 6 项元数据」并逐项列出；③ 七项齐全 ⇒ 无 frontmatter WARN。

### 零污染自检（三条，均实测通过）

- 交付稿 frontmatter **不含** `exports/imports`（装配器只重建七项）；
- **净字数零变化**（`count_net_words.py` 剥离 frontmatter）：
  `ch_01` 34093 → 34093、`ch_02` 4491 → 4491；
- 「draft 无 frontmatter」的 WARN **不得被部分 frontmatter 静默吞掉**。

### 回归与门禁

- pytest 284 → **303 passed**（新增 `tests/test_chapter_deps_declaration.py`
  19 例；带 `STT_REAL_ROOT` 环境变量时 22 例，真值对照另加 3 例）；
- 新增包内自包含 fixture `tests/fixtures/chapter_deps/`（12 KB：
  真实章节 frontmatter **逐字** + 「声明术语所在行 ± 1 上下文」正文窗口），
  使「术语必须有正文实证」这条判据**可在包内独立验证**，不依赖外部仓；
  fixture 与真实教材 frontmatter 的逐字一致性由 `T_R4_20` 守住（防快照过期）；
- 静态门禁：doc-consistency 6/6；相位 23 相位 / 30 md / 385 字面量 / 0 不一致；
  declaration `TECH_DEBT=0`；domain-neutral **FAIL 0 / WARN 0**
  （本批次修掉了测试里硬编码的 `/Users/...` 绝对路径）。

## [2.6.0] — 2026-11-05 R2 批次：波次状态落盘与契约回写

> 立项依据 = 实施后复诊报告 §3.4 残留 R2：「B4 的节级拓扑波次只 print 到 stdout，
> 调度器算出的波次结构没有持久化锚点」⇒ 契约回写无对象、效率指标无数据源、
> 中断续跑不知上次跑到哪个波次。
> 口径 SSOT = `skills/textbook-pipeline-workflow/SKILL.md` §波次状态与契约回写协议。
> **R2 不新增相位**：`PHASE_ORDER` 仍 23 相位。

### 波次状态锚点（`scripts/scheduler.py --write-wave-state`）

- `plan --mode sections --chapter ch## --write-wave-state` 把波次计划落盘为
  `运行态/wave_{ch##}_w{n}.json`（schema = `stt.wave_state/1`），
  **每波一个文件** = 调度计划、契约快照与主理人裁决之间的**唯一落盘接口**。
- 顶层保留既有 `out_waves` **全字段**（`wave_id`/`sections`/`concurrency`/
  `estimated_tokens`/`budget_degraded`/`tasks`）⇒ 既有消费方按同一形状读取。
- 增量字段：`plan_hash`/`wave_verdict`/`proposed_verdict`/`runtime`/
  `contract`/`net_words`/`reason`/`patched_at`/`patched_by` 等。
- `plan_hash` = sha256，**只覆盖波次内容**（不含并发度/预算等运行时授权）
  ⇒ 同一份 §C.1 在不同授权下不会被误判「计划已变更」。
- **只在计划成立时落盘**：依赖成环 / §C.1 表非法 ⇒ **不落盘**，
  绝不把一份失败的计划写成事实。
- 退出码新增 `5` = 落盘失败（锚点未建立 ⇒ **不得据此派工**）。

### 计划与授权分离（核心纪律）

- `proposed_verdict` = 脚本的**机器建议**（预算不足 ⇒ `BUDGET_DEGRADED`）。
- `wave_verdict` = **主理人裁决位**，初始 `PENDING`，
  由主理人落定 `READY` / `BLOCKED` / `BUDGET_DEGRADED`。
- **脚本不写 `wave_verdict`**——脚本写它等于「计划存在」被误读成「已获执行授权」
  （与 B3 裁决门、B4 恢复报告同一纪律：脚本只报不 spawn）。

### 契约回写与主理人裁决（`scripts/contract_check.py --wave`）

- `--wave {n}` 增量 patch `contract[节号].produced` / `net_words[节号]` / `reason`；
  净字数口径**同源** `count_net_words.py`（与 `assemble_sections.py`、
  `check_manuscript.py` 一致）——否则回写值与章节门禁量的是不同的东西。
- `--wave {n} --verdict READY|BLOCKED|BUDGET_DEGRADED` 落定主理人裁决，
  记录 `wave_verdict`/`verdict_by`/`verdict_at`/`verdict_reason`；
  非法裁决值 ⇒ 报错退出，不静默写入。
- 波次状态文件缺失 / schema 不匹配 ⇒ 报错退出（**宁可报错也不污染锚点**）。

### 效率指标数据源（`scripts/compute_metrics.py`）

- 新增 `[9] 波次级效率`：`wave_time`（波次墙钟耗时）与 `parallel_gain`
  （**串行基准耗时 ÷ 波次墙钟耗时**；1.0 = 无并行收益，3.0 = 3 倍加速）。
- join 键：波次 `contract[节号].task_id` 与 trace 的 `task_id` 格式完全一致
  （`ch01-PRODUCE-R1-节1.10`）⇒ 不引入第二套 ID 体系。
- **观测项，不设门槛**（与 `avg_concurrency` 同纪律）；
  数据不足 ⇒ `None` + 说明，**不静默当 0**。

### 顺带修复（真实跑批暴露）

- **§C.1「关键术语」列此前无处落地**：调度器只把**上游**术语注入
  `required_terms`，本节**定义/首用**的术语未进任何结构化字段 ⇒
  「术语定义改到别的节」不可检测。现新增 `defined_terms`（与 `required_terms`
  方向相反：前者=本节该定义什么，后者=本节须沿用什么），
  并纳入 `plan_hash` 与契约快照。

### 路径归属

- `references/path-ownership.md` **v1.6.0 → v1.7.0**：
  新增 `运行态/wave_{ch##}_w{n}.json` 归主理人（覆盖路径数 28 → 29）。
  归属理由：波次计划、契约回写、主理人裁决三者都是**编排权动作**的产物；
  若归 writer，则成员可自行宣布「已获授权」并自行回写契约 ⇒ 越界。

### 回归

- 新增 `tests/test_wave_state.py`（**24 例**，含反向例）：
  落盘完整性 / `plan_hash` 稳定性与敏感性 / 计划-授权分离 /
  契约回写 / 非法输入不落盘 / 落盘失败显式报错 / 效率指标数据源。
- 全量回归 **284 passed**（原 260 + 新增 24）。

## [历史归档] 2026-11-30 — 6 个历史 Unreleased 段已迁出

> 2026-11-04 的 5 段（诊断批 B4/B3、P0 观测补齐、P1 执行体、B1–B6 批次）与 v2.0.0 时代的 1 段
> `Planned` 条目，内容均已于 **v2.6.0 及之前版本**实现并发布（v2.6.0 正文即引用「B4 的节级
> 拓扑波次」）。为消除 6 个并存 `[Unreleased]` 造成的版本史割裂，整体迁出至
> `docs/00_archive/CHANGELOG-历史Unreleased归档.md`（原文照录）。

## [2.5.0] - 2026-11-01

### P1-P3 全量执行（真实章节全链路 + 遗留清单清零）

> **本轮性质**：上一轮（2.4.0）是"按诊断清单修"，本轮是**"拿真实章节去跑，让缺陷自己冒出来"**。
> 用真实题材（H9N2 禽流感，>2000 字 R1 全链验证稿）走完 SPECIFY→DELIVER，
> 实战暴露 4 个夹具测不出的缺陷；随后执行上一轮登记的 P2/P3 遗留 6 项。

### P1-1 真实章节全链路验证（实战暴露 4 缺陷，修 3）

- **轨道 B 补齐（高价值）**：数据图由 `ipynb` 直接产 PNG，md 里没有 mermaid/svg 代码块 →
  `build_manuscript.write_source_assets` 把它们全判成 orphan 图位，**docx 里一张图都没有**
  （4.6a 却显示 0 == 0 全绿）。现 `rasterize` 前先扫 `assets/{stem}.png` 并注册为
  `kind=data-png` 资产；图位替换按 `fence_start` 偏移定位，两侧永不分歧。
  实测 docx 187KB → 243KB，2 图真实嵌入。
- **4.12 口径修正**：`[实]` **处数** == 溯源**行数** 是错口径（同一 PMID 在一章内多处引用是
  教材常态，处数 >> 行数，恒 FAIL 且无法靠补日志修好）。改为**唯一标识符覆盖**：
  正文每个唯一 PMID/DOI 都必须有溯源行。
- **nbconvert 本机卡死**：`jupyter nbconvert --execute` 对任意 notebook 超时（内核启动挂死）。
  设计上改为双档执行（见 P2-4），不再把环境问题当稿件问题。
- **术语 AIV 残留**：真实稿把 `[引]` 写成裸标签（见 P2-6）。

### P1-2 terminology-table 真实化

- 由 4 条示例行 → 6 条**真实术语**（禽流感 / H9N2 亚型禽流感病毒 / 低致病性禽流感 /
  新城疫 / 传染性法氏囊病 / 大肠杆菌病），并在真实章节下复跑 4.11 全绿。
- **修 4.11b 子串误判**（真实章节踩中）：别名是标准写法**子串**时（`H9N2 亚型` ⊂
  `H9N2 亚型禽流感病毒`），旧判定 `std in text and alias in text` **恒真** →
  只要用全称就判"两种写法并存"，且改稿无法消除。新增 `_occurrences()` 区间覆盖算法：
  **独立出现才算并存**；含包含关系的条目显式豁免并在 detail 声明
  （`包含关系豁免 4.11b: [...]`），不外判也不静默。
- §2 补「填表铁律」：别名列只放别名本身（塞说明文字 → 判据去找永不存在的字符串 = 假绿）。

### P2-4 nbconvert 执行级校验入 CI

- 4.10 的「可执行」此前只是**人工承诺**：结构查得像契约，语法错/缺依赖/导出路径错一律查不出。
  新增 `--exec-notebooks`（判据 **4.10e**）：真跑 notebook，**双档**——
  优先 `nbconvert --execute`；环境不可用时降级「逐 cell 直执行」（跳过 IPython magic 行），
  detail **显式标注降级原因**，绝不静默等价。
- **修导出路径契约缺陷**（P1-1 发现 #2）：`savefig('figures/assets/{图号}.pdf')` 在执行
  cwd = assets 目录时会去找 `assets/figures/assets/…`（不存在）→ 必失败。改为**裸文件名**
  `savefig('{图号}.pdf')`，notebook 可整体搬移、可被原样执行。负向实测：改回旧路径
  立刻被 `FileNotFoundError` 抓住。
- 4.10 结构阈值对齐契约：docstring 写「≥4 cell」而代码只查「≥3」，现统一为
  `4 cell = md 图说明 + 原始数据 + 绘图 + 导出`。
- CI 新增「数据图执行级门禁」步（正负双向）：合规 notebook 必须 exit 0 且产出 PNG；
  故障 notebook 必须被 4.10e 拦住。本地抽 run 块复演通过。

### P2-5 4.11c 首见位置判据实现

- 该判据此前只在 `terminology-table.md §3` 声明、**脚本零实现**（"判据表有、校验器没有"
  = 门禁可被绕过的假绿）。现实现：当前章号 < 表声明首见章号 且术语在正文出现 → FAIL。
- 实测发现表内 `大肠杆菌病: ch04` 是模板占位值与真实稿件冲突（ch01 鉴别诊断已正常引用），
  按**真实首见**改 `ch01`，并写明口径：`首次出现` 记录真实首见章，不是"希望它出现在哪章"。

### P2-6 `[引]` 标签核验缺口修复（红队中危 #8）

- **缺口**：`[引]` 只有 writer 会产出，examiner R3 与 citation-verify **全程不核** →
  编造的结论打上 `[引]` 即可绕过 `[实]` 溯源链（`[实]` 进溯源表被 4.12/4.12b 管，
  `[引]` 无人管）。**真实章节当场命中 1 处**裸 `[引]`（指向《兽药典》却不在参考文献）。
- 机械层：新增 **4.12c**——每个 `[引]` 必须同句紧跟可检索来源标识符，且来源在
  «参考文献»节中存在；裸引 / 悬空 / 跨句蹭来源三类全部拦截（四向行为测试入 F37d）。
- 语义层：`citation-verify` **方法 4c**（结论级核验）——①来源可检索 ②原文确有该结论
  ③**断言强度不外推**（相关≠因果、可能≠确定、动物≠人、体外≠体内、特定条件≠普适）④时效性。
  版本 1.5.0 → 1.6.0。
- 三方口径闭环：writer（产出铁律）/ examiner（R3 扩核验对象）/ citation-verify（方法 4c）。

### P3-7 多章成书跨章检测实战

- 真实 ch01 + 构造 ch02 注入三类矛盾（术语别名 / 数据矛盾 / 长句重复）实测
  `check_cross_chapter.py`：**当场抓到检测器缺陷**——数据矛盾的对象名正则限定为纯汉字，
  而教材指标几乎都挂在病原名上（H9N2 / H5N1 / E. coli / PRRSV 全是 ASCII）→
  **真实稿件里最该抓的一类矛盾永远不命中**（ch01 1% vs ch02 25% 双章 `[实]` 静默放过）。
  修后三类全命中（脏态 `--strict` exit 1），清理后 0 矛盾 exit 0。

### P3-8 H 框架对照审计文档

- 新增 `docs/harness-framework-mapping.md`：本包「13 态 / 五档预算 / E 码 / 门禁 4」
  与 H=(E,T,C,S,L,V)+P 六层的概念映射 + 覆盖度标记 + 缺口反查。
- 复用 H 框架「必答设计问题」**问出本包 3 个真缺口**（已登记）：
  ① E 层无墙钟预算与并行度上限；② C 层无上下文压缩/蒸馏策略（靠分批落盘绕开上限）；
  ③ L 层只有流程级生命周期、无事件级 pre/post hook。
- 反向补充 3 条可移植实践：机械/语义双轨门禁及顺序、判据表↔实现↔契约三方断言（F37）、
  **降级必留痕**（不允许静默等价）。

### 测试与门禁

- 静态契约 253 → **257 计分项**（新增 F37a–F37d 判据表↔实现↔行为对齐守护）
- router 45/45、manifest 31/31、vendor 6/6 全绿；CI 12 步（新增执行级门禁步）
- **F37c 设计教训**：判据表出现「4.6 / 4.13」这类**族 ID**（脚本按 4.6a/4.13a 子判据实现），
  断言须按前缀命中判定，否则误报

## [2.4.0] - 2026-10-31

### 从零独立诊断（第三轮，9 维度 × 3 并行红队子代理 + 教职成厅函〔2025〕1 号对标）→ 批次 E-H

> **诊断实证**（每条附证据，共 6 高危 + 11 中危）：R4/R5 轮次归属三文件矛盾（R5 无人派工）；
> 节级推进只有规范无派工动作；generate_team 三维评估两维恒真（构造「量子计算」等全未命中域
> 仍输出「全部来自 profile 映射」——实跑复现）；4.12 标识符核验零实现（FAKE-DOI 可伪造溯源全绿）；
> 金教材硬指标只有 R5 评分端无生产端；4.11 三缺陷（示例行消费/无词界/转义不解析）。

### Added（批次 E：机制核心）
- **pipeline §轮次归属 SSOT**：VERIFY=R1-R3（内容正确性）、PROOFREAD=R4+R5（交付质量）——
  team-lead/examiner/pipeline 三处统一，R5 五维+80 分红线接入派工链（`review-score` task_type）
- `scripts/assemble_sections.py`（新）：节级拼接器——设计 §C 节序解析 + 节级自检前置
  （缺标签 exit 1 拒拼）+ `拼接清单.json`（返修定位锚）；team-lead Phase D 补逐节派工序列
- progress.py：`VERIFY-R5` 态 + `resolve` 子命令（H15 回填后机械清零，防螺旋死锁）
- check_manuscript：**4.12b** 溯源标识符↔参考文献机械核验（PMID/DOI/ISBN/中文源锚提取）

### Added（批次 F：金教材生产端——评分端之外补生产端）
- architect 能力 7「岗课赛证融通规划」：§B 逐节三锚点（1+X 对接 / 赛点标注 / 立体化资源位），
  规划缺失 = R1 blocking；writer 能力 6 融通行文（`[资源位]` 标记）
- gap-types 枚举 7→**7+1**（`vocational-skill`：证书/大赛/岗位标准，核验深度=版次现行）
- chapter-structure §2 对接教职成厅函〔2025〕1 号遴选原则（五维 ↔ 五原则映射表）
- terminology-table 补 **4.11d** 口径（表内标准写法唯一——此前 §5 引用悬空）

### Changed（批次 G：口径统一）
- 打回介入阈值统一 **=2**（harness 防逃逸条款对齐 pipeline SSOT；第 3 轮仍败才停机）
- 路由升级码 **R→ESC**（ESC1-4——消除与审查轮次/写作版本的 R 前缀三重命名空间碰撞）
- task_type 枚举 **15 类**（+`review-score`/`review-style` 重定义/`gap-retrieval`）；
  confidence 统一 **0-100**；下行 `type: TASK`→`STATUS`+`payload.direction`（入 §1 枚举）
- record_trace 新增 **tokens 子命令**（确定性累加 trace，estimated 单列告警——
  替代「手工 patch tokens_used」必漂移路径，harness §2 规则 6 同步）
- citation-verify **1.5.0**：方法 4b 补 4 行（司法判例 `[实·判例]` / 司法解释 /
  RFC·语言规范 `[实·规范]` / dblp——对接 law/cs profile §3，换学科 R3 无行可套修复）

### Hardened（批次 H：对抗硬化）
- CI 第 8 步「门禁 4 负向实验」：FAKE 标识符 / 孤立插入标记 / 缺 notebook / 禁用写法
  4 组破坏样本**必须全 FAIL** 才过（此前 4.10-4.13 声称负向守护但无实体，CI 回退不红）
- router 评测 40→**45 用例**（新枚举 3 类 + 量纲统一 0-100 + gap 分支前移修复截胡）
- architect/writer/designer 副作用与输出契约同步（gaps.md/sections/.ipynb 三处此前越界死锁）

### Fixed（复查第 2 轮，独立验收代理查出）
- examiner 延迟预算行重复损坏（R1-R4 段粘贴两遍）+ 总超 240s 与 ≤300s 目标矛盾
- pipeline §3.6 步骤④残留「R1-R4」与新 SSOT 打架（E1 漏改点）

### Verified
- 静态契约 **253/253 = 1.000** + router **45/45** + manifest 31/31 + vendor 6/6 + lint-ps1 PASS
- 负向实验本地演练 4/4 全拦截；generate_team 正负双向（全未命中 0/3 构造 vs 命中 2/2）
- assemble_sections 正负实测（缺标签拒拼 exit 1 / 修复后拼接+清单落盘）
- 4.12b 双向（真 PMID 过 / FAKE-DOI-999 拦截 strict exit 1）

## [2.3.0] - 2026-10-31

### 修订态交付链（方案甲：md 承载修订语义 → docx 渲染 Word 真修订；管家拍板 + 铁律收窄）

> **诊断背景（2026-10-31 从零核查实测）**：① 全包 grep `追踪修订|track changes|w:ins|w:del|批注`
> = **0 命中**——「审稿校稿须在 Word 追踪修订模式下修改或标注」无任何载体；规范层「docx 禁止手改」
> 与该要求直接冲突。② 判据 4.10/4.11/4.12 只有 manuscript-delivery §4 声称、`check_manuscript.py`
> **零实现**（grep `4.10|4.11|4.12|ipynb|溯源|术语` 在 scripts/ 与 tests/ 全 0 命中）。
> ③ PROOFREAD 态产出「校对后稿」无人产出（examiner 副作用禁改 draft + 无成员认领）——校稿结论无落点。
> ④ 溯源表「ASSEMBLE 转写」从未发生（`assemble_md()` 不读 r3_verification_log）。

### Added
- **审稿修订标记（manuscript-delivery §1.5）**：md 源承载修订语义
  （`[旧]{.deletion author="X" date="D"}[新]{.insertion author="X" date="D"}`），
  pandoc 渲染为 Word 原生 `<w:ins>`/`<w:del>`（实测 3.13 + `postprocess_docx` 后处理不破坏修订标记）
- **`build_manuscript.py --revisions`**：构建审阅版 `交付/{教材名}_{ch##}_审阅.docx`
  （含 Word 真修订态，剔除校稿结论节——内部 QA 不进审阅对象）
- **`build_manuscript.py --apply-revisions --from-docx <审改过的docx> --revision-mode accept|reject|all`**：
  Word 审改回流 md（防 md/docx 分叉）；回流自动清洗 TOC 伪标题与转义方括号、重算净字数、补写校稿结论节。
  三模式语义实测：accept=净稿（标记 0）/ reject=恢复原文 / all=保留标记（2 处往返无损）
- **溯源表自动生成**：`--assemble` 从 `review/r3_verification_log.md` 转写
  `交付/{教材名}_{ch##}.溯源.md`（兑现 §4.1 从未发生的承诺；日志缺失 → WARN + 4.12 FAIL）
- **校稿结论落盘**：PROOFREAD 三件套（`review/proofread.md` 校对后稿·修订标记版 +
  `review/proofread_revisions.md` 修订记录+结论行）→ ASSEMBLE 自动转写进交付 md
  「## 校稿结论」节（判据 4.13c）；结论/修订计数/遗留待办随 docx 交付
- **门禁 4 四条新判据（`check_manuscript.py` 真实现）**：
  **4.10** 数据图 ipynb（存在 + cell 结构合规 + 数据内联抽查；此前零实现）；
  **4.11** 术语一致性（对照 terminology-table 4 条，N/A 豁免防空表死锁；此前零实现）；
  **4.12** 溯源表（`[实]` 处数 == 溯源行数；此前零实现）；
  **4.13** 修订态完整性（4.13a 标记成对+author/date 合法 / 4.13b md 标记数==docx 修订数——
  「改而不回流」机械拦截 / 4.13c 校稿结论存在）
- **静态契约 F36a-f（6 条）**：判据实装守护、双支柱（--revisions/--apply-revisions）、
  铁律收窄文案、PROOFREAD 三件套三方一致（examiner 义务/pipeline 产出/路径登记）、
  结论行格式同源、显式 --assemble 重装语义。**245 → 252 计分项**
- **CI 第 7 道扩展**：修订往返回归（审阅版含 w:ins/w:del 断言 + 回流 accept 标记清零 +
  回流后重建 docx 再 strict 全过）

### Changed
- **铁律收窄（管家拍板）**：「docx 禁止手改」→「**改 docx 不回流才禁止**」——docx 允许且推荐
  在 Word 追踪修订模式下审改；违规对象从「在 docx 上改」换成「改完不回流」（4.13b 拦截）
- **PROOFREAD 断链修复**：13 态表产出列落主「校稿三件套」；examiner 增第 6 条核心能力
  （校对后稿以修订标记呈现——「生成者≠审查者」靠修改可见维持，禁改 draft 本体的边界不变）；
  path-ownership 登记两条 review/ 路径 + 交付/ 动作扩写
- **显式 `--assemble` 重装语义**：交付 md 已存在时从 `章节/` 重装覆盖（旧语义只在缺失时装配
  → PROOFREAD 三件套完成后旧交付稿永不更新——实测断链）；溯源表+校稿结论转写移出
  assemble-only 分支，两条路径都补
- 版本四处同步 2.2.2 → 2.3.0；README 主理人体积声明 16.0KB → 18.4KB（M10a/M10c 实际拦截后修正）

### Verified
- 四套门禁全绿：静态契约 252/252（1.000）+ router 40/40 + vendor 6/6 + manifest 31/31
- CI 模拟（第 7 道全流程含修订往返）：构建 exit 0 / 审阅版含 w:ins+w:del / strict 全过 /
  回流后标记清零且「修订表述」在文 / 回流后重建再 strict 全过
- 负向实验：孤立修订标记 → 4.13a FAIL；删校稿结论节 → 4.13c FAIL；删溯源表 → 4.12 FAIL；
  数据图位缺 ipynb → 4.10 FAIL（补合规 notebook 后转 PASS）；md/docx 修订数不一致 → 4.13b FAIL

### 红队复查轮（独立子代理对抗验证 → 5 高危 + 4 漂移当日修复，R5）
> 红队实测（未读对话、只以文件与实跑为准）：链路机械闭环成立，但存在 5 个高危缺口。
> 全部当日修复并复测。

- **[高危→已修] b2 静默改字盲区**：4.13b 只数修订个数，拦不住「关追踪修订直接改字」。
  初版快照式指纹（构建时存 hash、校验不重算）实测**拦不住就地改字**（属性原样保留）；
  且初版基于 python-docx 文本的 hash 对 **w:ins 内文本全盲**（修订内 run 对 python-docx
  不可见——XML 级篡改实测穿透）。终版 **4.13d 双向锚**：属性存 `document.xml` 原始字节
  hash，校验侧**重算**比对——改正文/改修订内文本/换外来 docx 三向全部实测拦截
- **[高危→已修] b3 审阅版法外区**：`_审阅.docx` 此前不在任何判据覆盖内 → 纳入 4.13d
  （`4.13d-交付` + `4.13d-审阅版` 双行）
- **[高危→已修] c 4.10 数据内联检测失效**：`str(source)` 的 repr 括号 + 文件名数字
  误命中 `\[.*\d.*\]`（纯 import 假 notebook 实测穿透）→ 改为**逐行字面判据**
  （`= [` / `= {` / `= 数字` / 裸数字行），假 notebook 实测 FAIL
- **[高危→已修] 回流吞图位**：docx 渲染态已删 `[图 X-Y]` 占位行，回流以 docx 为准覆写
  → 图位永久蒸发（4.10/4.6a 静默 N/A）→ 回流时按题注行定位**恢复**旧 md 独有的图位行
- **[高危→已修] 4.13c 兜底漂绿**：三件套缺失时的兜底文本「未完成校稿（...）」可被
  `结论[:：]` 正则匹配 → 改为不含可解析形态的措辞 + 修订计数只认**修订标记语法**
  （不认表格叙述字面量）
- **[中→已修] TOC 残留**：pandoc 3.13 回流输出无属性块的 `# Table of Contents`，
  旧正则（要求 `{...}`）失效 → 改为无属性兼容 + 大小写不敏感
- **[中→已修] 4.10 冒号口径漂移**：官方示例规格卡用「数据来源=」而校验只认「：」→
  兼容 `[:：=]`
- **[中→已修] 溯源表列错位**：examiner 4 列（位置|标识符|结果|动作）被直接切片进 5 列
  溯源表 → 语义重映射（位置|结果→陈述要点|标识符→来源|动作→核验状态）+ 异常行 WARN
- **[中→已修] 4.12 口径**：契约「==」实现「>=」→ 对齐 `==`（多行也 FAIL）
- **[中→已修] 4.13a 纯插入语义**：整章一致纯插入/纯删除被「插删等量」误杀 →
  改为「替换场景（两侧均 >0）须等量；单侧场景放行」

## [2.2.2] - 2026-10-30

### 批次 1：机制补强（独立从零诊断后，按用户拍板 Q1-Q5 执行；低风险项先行）
- **A5 阻塞解除通路修复（P7）**：`scripts/progress.py` CLI `choices` 漏收 `BLOCKED_RESOLVED`
  → 阻塞登记后**无法标记为已解除**（`:104` 分支是死代码）。修复后 5 用例正负样本验证通过
  （init 新章 / update BLOCKED_RESOLVED / 换章 exit 2 / 同章幂等 / 非法状态仍拒）
- **A6 多章串档修复（P17）**：`progress.py init` 遇章节不符原只 WARN 后 return（调用方误判成功，
  `show` 仍返回旧章）→ 改为 `exit 2` 硬失败并报出现有章节
- **C15 role-assembly 可达性修复（横向归因 ①）**：`references/role-assembly.md` ← 原位于包根，
  成员需从 scripts 路径 `dirname` 两次反推包根（未声明推导链）。移入 `references/` 后由装配器
  `resolve_shared_refs()` 自动注入——**零代码改动，不碰联邦 shared-core**（实测装配产物资源清单
  已含该绝对路径）。同步更新 subject-writer / quality-examiner / CONTRIBUTING 三处引用；
  role-assembly 升 v1.1.0
- **C4 路径归属表补建（横向归因 ②，P10）**：`references/path-ownership.md` 新建（15 条路径 +
  4 条仲裁规则）。此前 harness §0「并行安全：路径表唯一归属」与「资源冲突」两条仲裁**指向空气**
- **C5 门禁 3 判据（P9）**：pipeline skill 补 PRODUCE 后内容门禁四项（数据标签完整率 /
  净字数脚本值 ±5% / 角色团声明完整 / 图表位编号连续）+ fail 一律回 PRODUCE 返修
- **C6 LEARN 信号枚举对齐（P16）**：harness §2 用 `token_overrun`、§7 用 `metric_breach`，
  均不在 learn-protocol 枚举内 → 枚举扩至 7 值并标为 SSOT
- **C7 预算优先级（P12）**：harness §3.1 新增五档（P0 RETRIEVE → P4 PROOFREAD）+ 硬规则
  「禁止为保 P1/P3 削减 P0」+ 削减须记黑板 `budget.cuts` 并在质量报告声明
- **C12 工具健康检查（P19）**：harness §3.2 新增静默失败 5 条判定（空返回/零结果/条数腰斩/
  主题无关/授权包装成成功）+ 记 `outcome=SILENT_FAILURE`（对标 arXiv 2603.01548）
- **C8 冗余度与可执行性（P13）**：harness §8 新增上下文三档裁剪 + 响应可执行性 4 判据
  （产物路径 / 结论可判定 / 下一步动作 / 异常已声明）；§7 检查表 +2 项
- **C13 boundary filter 落地（P18 实证升级）**：实测 5 个成员 MD 中 `boundary filter` **命中 0**
  （只在 team-lead dispatch 检查表出现）→ 义务完全依赖派单复述，而 evo-16 已实证「不复述必漏」。
  给 5 个成员 MD「注意事项」段补**成员自身义务行** + 门禁断言 F24a
- **B5 英文/国际标准核验链（citation-verify v1.4.0）**：方法 4 的 7 行权威源**全为中文且全兽医域**
  → 新增方法 4b（DOI/Crossref/ISBN/ISO/IEEE/WHO/FAO/EU/预印本 8 类，**学科中立**），
  三要素与中文源同构；预印本必须标明身份不得冒充已发表
- **C15b 可达性门禁（总纲级，P22）**：新增 F24a–F29b 共 14 条断言，特点是不验「字符串存在」、
  验**可达性与可执行性**（路径是否位于可注入区 / 引用是否指向真实文件 / CLI 是否受理该状态）。
  静态契约计分项 199 → **213**，4 道门禁全绿

### 批次 2：书稿交付链（续 2.2.2；docx + md｜按用户拍板 Q1 重做的能力补齐）
> **背景与勘误（实测）**：`team-lead.md:105` 曾写「按 CHANGELOG 工具链 `scripts/build_chapter.py`
> 模板，可选生成 docx」。实测 `scripts/` 无该文件、CHANGELOG/README/AGENTS/CONTRIBUTING 全文
> `grep docx|pandoc|build_chapter` **0 命中**、git 全历史无此文件 → **引用了不存在的文件且伪造了出处**。
> 批次 2 用真实实现兑现该承诺，并在 team-lead / pipeline 两处留下勘误说明（不抹除原文痕迹）。

- **A1′ 新增 `skills/manuscript-delivery/SKILL.md`（第 7 个 skill）**：书稿交付规格 SSOT——
  ① **md 为源、docx 为交付**双格式铁律（docx 禁止手改，改则回 md 重建）；
  ② md 结构契约（标题层级禁跳级 / frontmatter 7 项 / 图位·题注·习题位·思政标记 / **交叉引用可解析** / GB/T 7714 参考文献）；
  ③ 内置教材版式默认 + 三级覆写（--reference-doc > 学科 profile > 内置）；
  ④ **双轨图表**：md 保留可渲染源码（可编辑复用），docx 嵌栅格化 PNG；
  ⑤ 门禁 4 七项判据
- **A2′ 新增 `scripts/build_manuscript.py`**（兑现虚构的 build_chapter.py）：
  pandoc 转 docx + python-docx 后处理（中文字体 eastAsia / 字号 / 行距 / 首行缩进 /
  题注居中 / 页眉章标题 / 页脚 PAGE 域 / 页边距）+ Mermaid 源码落盘 + 三级降级栅格化。
  **实测**：端到端构建成功（12.2KB docx 回读验证 H1/H2 层级、宋体12pt/黑体16pt/14pt eastAsia、
  题注 CENTER、页眉章标题、页脚 PAGE 域、页边距 2.54/3.17cm 全部正确）
- **A3′ 新增 `scripts/check_manuscript.py`（门禁 4）**：7 项判据（标题跳级 / 题注连续与配对 /
  交叉引用悬空 / 参考文献编号与年份 / docx 可打开与层级 / md-docx 图数一致 / 净字数 ±5%）。
  **双向验证**：正向 12 PASS exit 0；构造坏稿 → 跳级·断号·悬空节引用·悬空图引用·
  参考文献断裂·字数偏差 **6 项全部正确 FAIL**，exit 1
- **实测修正 1（空行强制）**：图位/题注/规格卡三行连写无空行 → pandoc 按 Markdown 合并为
  同一段落，题注居中**实测 0 命中**。已在 skill 立规「三者必须空行分隔」并纳入校验 4.2
- **实测修正 2（docx 渲染态清理）**：图位占位标记 `[图 X-Y：…]` 在 docx 中会让读者看到
  占位符与题注重复两遍 → 构建时移除（md 源保留，docx 属渲染态）
- **栅格化环境实测**：本机 `mmdc` 因 Chrome 版本不匹配（期望 148，缓存为 131/156）不可用 →
  **三级降级实战生效**：保留源码 + 醒目占位框 + 显式 WARN「未栅格化 N 个」，**未静默丢图**。
  已在 skill §2.0 记录运维前提与排障命令
- **流程接入**：team-lead Phase ASSEMBLE（构建）/ DELIVER（先过门禁 4 再交付，双格式 +
  质量报告须列未栅格化图表数）；pipeline 目录树改为 `交付/{md,docx}` 双档、状态机 ASSEMBLE/DELIVER
  门禁列更新、「与原 v5 差异」段补勘误
- **CI 第 7 道门禁**：书稿交付链冒烟（build_manuscript --assemble → docx 落盘 → check_manuscript --strict）。
  本地复现 exit 0 / FAIL 0（CI 内 mmdc 不可用，正好回归「降级路径不阻断交付」）

### 批次 1 复查后的修正（独立复查代理查出，均已修）
- **install.ps1 完全未同步（高）**：此前**无任何门禁覆盖** PowerShell 安装路径——清单既无
  `references`，又长期缺 `scripts`/`tests`/`vendor`/`.claude-plugin`，还留着已迁走的
  `role-assembly.md` 死条目 → **Windows 安装态连 assemble_spawn_prompt.py 都不存在且无人报警**。
  修复：清单与 install.sh 对齐；新增 M12a/b/c 三条门禁（含两安装器核心目录集合一致性）
- **恒真断言修复（中，3 条）**：复查代理用「父提交回退法」实测——
  ① `F24a` 原为全文子串匹配，义务行被挪进代码块仍 PASS → 改为**位置敏感**（只认注意事项段内、排除代码块内），
     负向实验（挪进代码块）正确 FAIL；
  ② `F26b` 父提交 pipeline:151 已提及 count_net_words.py → 改为**只认门禁 3 小节内**，负向实验正确 FAIL；
  ③ `F29a` 父提交 progress.py:119 已有该字面量 → 改为**解析 argparse choices**（并加 F29b 校验解析本身未失效），
     负向实验正确 FAIL
- **M11 重构**：原 M11c 与 M11a 判据重复（同一条件计数两次）→ 改为 M11c 校验 `scripts/` 运行期可达
- **README 同步**：技能数 6→7、计分项 213→214、CI 门禁 5→6→7 道；新增交付形态说明行
  （M10b 门禁实际拦截一次，证明散文漂移门禁有效）

### 批次 3：学科解耦（唯一重构项，按 Q3=A 保留兽医为默认 profile）
> **问题（实测）**：`role-assembly.md` §6 是一张**写死的 10 行兽医映射表**，§3 术语判据
> 写死《兽药典》+ ICTV；`citation-verify` 方法 4 的权威源表全为兽医域。
> 跨专业（法学/计算机/经济）复用时**这些表整体失效，而规范本身对换专业毫无提示**——
> 「看起来通用、实际单学科」的隐性耦合。

- **B1 `role-assembly.md` v1.1.0 → v2.0.0**：§6 改为 **profile 加载协议**
  （取 `discipline` → 读 `references/profiles/{discipline}.md` → 缺失回落 `veterinary`
  并**在 issues 显式声明，禁止静默换学科**）；§3 术语判据改为引用 profile §2；
  §7 frontmatter 示例改为学科中立 `{domain}-specialist`；命名约定示例同步去兽医化
  → **规范本体零学科常量**（门禁 F30c 校验）
- **B2 新增 3 个学科 profile**（`references/profiles/`）：
  `veterinary.md`（默认，原 10 行表迁入 + 术语源 + 核验源 + 版式）、
  `computer-science.md`、`law.md`。每个统一四节结构（映射表 / 术语权威源 / 核验源清单 / 版式 preference）。
  **实测 3 个文件均被装配器 `resolve_shared_refs()` 递归注入**（rglob 生效，无需改代码）
- **B4 citation-verify 学科源分层**：方法 4 表头声明分层——中国区通用源（任何专业）
  + 🐾 兽医域默认源（2 行标注）；**学科专属源由 profile §3 提供**，换专业以 profile 为准；
  法律行举例改为跨专业并列（兽医：动物防疫法 / 法学：民法典）
- **B7 外部学科规范注入协议**：pipeline 新增「外部学科规范注入协议」——
  三来源（profile §2/§3 > 用户 `{WORK_ROOT}/学科标准/` > profile-overrides），
  门禁 **3.5 专业规范符合性**（未提供可判定条目时自动 N/A，**不得因此阻塞交付**）；
  硬规则「外部规范只作判据不作内容来源」（涉著作权）
- **新增门禁 F30a-e / F31a-d（9 条）**：校验解耦**实质**而非形式——
  加载协议存在、≥3 个 profile（含默认）、**正文无学科专属 role_id**、
  回落规则存在、术语判据不写死、profile 位于可注入区、四节结构完整、
  pipeline 有 3.5、citation-verify 声明 profile 来源。
  **负向实验**：把兽医 role_id 写回正文定义区 → F30c 正确 FAIL

### 批次 2 独立复查后的 14 项修正（并行审计代理查出，逐条已修）
> 复查代理用「负向实验 + 父提交回退法」查出的问题，其中 2 条高严重度是**功能性硬伤**。

**高**
- **C-1 图表源码错位（教材硬伤）**：`write_source_assets` 原用「图位数 vs 代码块数」**下标配对**，
  只要某图位前多一个代码块（示例/表格）→ 后续**全部错位**，把第 2 张图源码挂到 `图 1-1` 名下，
  且**不报错、静默产出错误书稿**。改为**按位置就近匹配**（每个图位取其之后、下一图位之前的
  第一个未占用代码块），两侧失配项分别落盘为 `ch01-orphanNN` 并 WARN。
  **回归用例**：图位间插入额外代码块 → 旧实现必错位，新实现 `1-1=ONE / 1-2=TWO / EXTRA=orphan` ✓
- **C-2 陈旧资产误报**：`4.6a` 原以 `assets/*.png` 计数为基准 → 上一章残留的 `9-9.png`
  会被计入，造成「图数一致」的假通过。改为**只统计 stem 属于本章图位集合的资产**，
  并对残留资产发 WARN 建议清理

**中**
- **C-7（严重）`install.ps1` 取错父目录**：`$REPO_DIR = $PSScriptRoot | Split-Path -Parent`
  指向仓库**父目录** → 所有 `Test-Path` 判假 → **WorkBuddy 安装态实际什么都不装且不报错**。
  改为 `$REPO_DIR = $PSScriptRoot`
- **C-8** `install.ps1` VERSION 仍为 `2.0.0`（与 plugin.json 2.2.2 不符）→ 同步
- **C-6** SVG 源码被送进 mmdc（mmdc 只吃 .mmd）→ 必然 exit 1、无谓触发降级占位。
  改为 SVG 直接交 pandoc 嵌入（Word 支持矢量，优于二次栅格化）；删除未使用的
  `RE_TABLE_FENCE` 死代码
- **C-9** 交付目录多命中时静默取第一个 → 改为**歧义报错 exit 2**（build 与 check 两处）
- **C-3** 新增判据 **4.0**：frontmatter 七项必填（教材名/章节号/章节标题/字数目标/实际净字数/版本/学科profile）
- **C-4** 新增判据 **4.8/4.9**：习题位编号连续、思政融入点存在性；
  并在 skill §1.3 逐行标注判据编号，**明确「思政占比 2–3%」无自动判据**（规范不再声称超出实际能力的校验）
- **C-5** 判据 4.2 由「只查图」扩展为**图+表双向**（表题注与 `[表 X-Y]` 此前完全未覆盖）

**低**
- **C-10** 三个正则补 `re.M`（`^…$` 缺省只匹配整串首尾，曾致 4.1「无任何标题」误报）
- **C-11** README 三处漂移：正文第二处残留 `13.4KB`、计分项 214→227、CI 门禁 6→7 道；
  `M10c` 由 `search` 改 `findall` 并**排除里程碑表格行**（把历史值 22.1KB 误判为漂移）
- **C-12** `install.ps1` heredoc 与 `AGENTS.md` 的技能数文案同步（5/6 → 7）
- **C-13** `skills/SKILL_CHANGELOG.md` 补 manuscript-delivery 条目
- **C-14** CI 第 7 步去掉「失败再跑一次」的兜底（掩盖真实失败原因）
- **附带修复**：`settings.json` 被误删（A5a 门禁捕获，已 `git checkout` 恢复）；
  skill §1.3 表格被 blockquote 截断成两半（格式修复）

**新增守护门禁**：`F32a`（README 声明的静态契约计分项 == 实际，放进测试自身 → 漂移必被抓，
实测声明 226 vs 实际 227 立即 FAIL）。静态契约 **227 项全绿**

### 批次 4：动态成员层（C1+C2+C3+C11 同批落地；Q2=B 运行时真生成）
> **为什么四项必须同批**：C3 门禁改造（解锁人数硬编码）必须与 C1/C2（动态生成）同批——
> 否则门禁先红或能力先上而门禁不认；C11（E3 替补）依赖动态层存在才有「等价成员」可换。

- **C1 新增 `skills/team-generation/SKILL.md`（第 8 个 skill）**：
  **双层成员架构**（静态层 5 人常驻 + 动态层按章节生成）；**「先对齐后生效」硬闸门**
  （构成表 → 用户对齐三问 → confirmed_by_user: true 才可注册——未经确认的提案成员
  在装配器层面就被拒绝，不只靠自觉）；三维评估（覆盖深度/领域匹配度/准确性保障）；
  E3 替补机制（examines 覆盖不缩水 + 换人不洗计数）；动态成员**禁止代行审查职责**（契约三原则不可被动态层绕过）
- **C2 新增 `scripts/generate_team.py`**：读 chapter_design 的 knowledge_scope +
  学科 profile 映射表 → 产团队构成提案（`confirmed_by_user: false`，**只出提案不落盘注册表**）。
  实测修复：不同知识域构造出重名 ID（「病毒学/病毒」「病毒」均落 `domain-specialist`）
  → 加序号去重（`domain-specialist-2`）。正/负样本验证：未命中映射表的域由命名约定构造并 WARN
- **装配器动态通道（联邦件改动，vendor 已同步，VENDOR sha 已更新 02a69d1f→3a502d93）**：
  新增 `--work-root` + `--allow-dynamic-members`（**默认关闭**）；注册表只收录
  `confirmed_by_user: true` 条目；动态成员角色由 `build_dynamic_member_md()` 从注册表条目
  **即时合成**（无静态 agents/*.md 依赖）——这正是「运行时真生成」的实现。
  **闸门三态实测**：false → exit 2 拒绝；true → exit 0 合成角色（含 examines/收尾三件套/资源注入）；
  无 --work-root → exit 2。**首版手搓 YAML 状态机解析器有顺序 bug 导致闸门失效**
  （false 态也放行，实测抓出）→ 重写为「正则判确认标志 + PyYAML 全量解析」两段式
- **C3 门禁 A6e 改造**：`memberAgents == MEMBER_IDS`（锁死 5 人）→ **声明一致性**
  （声明的每个成员都有 agents/*.md；不锁人数）——静态层增员不再误红
- **C11 E3 替补通路**：task-router E3 处置由「换等价成员（无）」改为按序
  ①换等价成员（examines ⊇ 原成员；动态层优先；新提案过闸门；interventions 记账；
  打回计数跨成员累计）②无可换再上报用户
- **流程接入**：team-lead 新增 Phase B0（动态团队生成四步，闸门在第③步）；
  plugin.json ×3 / install.sh ×3 / install.ps1 ×3 / README 全量同步第 8 个 skill
  （上一轮 manuscript-delivery 漏登记的教训，本轮**主动**同步）
- **新增门禁 F33a-g（7 条）**：闸门定义、提案器不落盘注册表（行为级按行判据——
  首版 `re.S` 判据跨全文件误报文档字符串，已修）、装配器默认关闭、
  confirmed_by_user 过滤、角色即时合成、E3 替补、审查分离不可绕过。
  **F32a 自指序修复**：F32（README 计分项守护）必须排在所有断言之后，否则算不准总数——
  F33 移至 F32 前。静态契约 **237 项全绿**

### 批次 5：评测增强 + 信封统一（C9 + C10 + C14）
- **C9 整章产物质量（`compute_metrics.py` 第 6 指标）**：过程指标 [1]-[5] 只答「流程顺不顺」，
  新增 [6] 答「产物好不好」——① 结构完整率（5 类必备段）② 数据标签完整率（数值陈述带
  [实]/[估]/[引]/[待核实]）③ 引用核验通过率（R3 报告汇总）。数据源缺失 → 整体 N/A 不阻塞。
  实测修复：`compute()` 的 `if not traces` 早退分支漏算产物质量（无 trace 的纯产物工作区恒 N/A）；
  `render` 从 `[6]` 段正确输出三维度 PASS/FAIL（实测 0.90 < 0.95 正确 FAIL）
- **C10 新增 `scripts/check_cross_chapter.py`**：单章流程只看本章，多章成书的三类跨章矛盾
  无人看守——① 术语多写法（同缩写标注多个中文名 / 术语表别名）② 数据矛盾（同「对象+指标」
  多章数值不一，只比对带 [实] 标签的断言）③ 内容重复（跨章 ≥60 字相同句）。
  **双向验证**：构造术语不一致+数据矛盾 → WARN+FAIL exit 1；内容一致 → 0 矛盾 exit 0
- **C14 信封统一**：
  ① harness §1 定为**唯一 SSOT**（此前三处模板并存、字段集互不相同：上行16/下行13/成员12）；
  ② 模板补 `from`/`to` 字段——此前反投毒对账以 `from` 为锚但模板无此字段，
     成员按模板回传**必然**被判 SPOOFED_SENDER（规则恒误杀）；
  ③ 5 个成员 MD 的 result_envelope v2.4 模板改为**引用 harness §1**（不再复制字段表）；
  ④ `record_trace.py` 新增 `--from-envelope`：from/to/task_id/type 以信封为准
     （不一致 WARN 以信封为准），信封缺 from/to **拒收 exit 2**（来源不可验证=不可信回传）。
     三态实测：CLI 模式 / 信封覆盖+WARN / 缺 from 拒收，全部符合预期

## [2.2.0] - 2026-10-15

### Re-execution（同日，按用户裁决执行改进方案 P0-1/2/3 + P1-1/2）
- **P0-1 顺序裁决**：13 态 SSOT（pipeline skill + progress.py PHASE_ORDER）确立为权威；
  team-lead SOP 重排：保留 B/C/D/E 派工，PROOFREAD 独立成段显式派给 quality-examiner R4 风格审查，
  CONSOLIDATION 排 VISUALIZE 之前（取代原 F 可视化与 E 并行方案），ASSEMBLE+DELIVER 拆段。
  W1/W2/W3/W4 流程同步更新。**静态契约 C7 新增**：13 态每态在 SOP 中有派工段 + PROOFREAD→examiner 显式断言
- **P0-2 PROOFREAD 派工**：quality-examiner R4（AI 腔/术语一致/学段语言/排版节奏），
  与 E 串行且全 pass 后启动——保持四轮审查结构不变
- **P0-3 工具名前缀去写死**：scout.md / examiner.md / citation-verify.md 移除裸
  `mcp__paper_search_server__*` / `mcp__pubmed__*` 等前缀写死；harness §5.1 新条款
  明确「首次使用必须 ToolSearch 解析当前环境可用工具」+ 唯一可写死的常值是降级链 URL。
  新增静态契约 C7b（grep 成员 MD/skill 排除裸前缀）+ harness §5.1 豁免白名单段
- **P1-1 散文漂移门禁**：M 门禁扩至 14 项（M10a/b/c）—— README 头部版本/技能数声明
  /主理人体积声明 与 `wc -c`/`ls skills/` 实际比对；人为改 13.4KB→9.9KB → M10c FAIL 验证
  通过
- **P1-2 install.sh 注册路径行为验证**：干净 HOME 实测发现 install.sh 写入
  `$WB/my-experts/marketplace.json` 是 dead 位置，host 实际识别的 v3 路径是
  `$WB/my-experts/.codebuddy-plugin/marketplace.json`（register_expert 走的就是这个）。
  修复：改写路径 + 移除 `-d "$WB/my-experts"` 守卫（首次安装时 my-experts/ 尚未建） +
  拆 if 嵌套规避 zsh set -u 在 `[[ && $var && ]]` 中的作用域误判 + 改用 `${var:-}` 兜底。
  复测：干净 HOME 端到端 exit 0 且 marketplace.json 真实落到 v3 路径
- **P0-3 grep 门禁已入 M**：C7b 兜底 + 反向验证通过

### 缺口闭环（2026-10-15 交付核查后）
- **实锤缺口 1：导出 zip 长期过期**——`smart-textbook-team.zip` 实为 2026-08-29 的
  **2.0.0 / 21 文件**老包，本轮全部改动（v2.2.1 / count_net_words / vendor / 两个新测试）
  一个都不在其中；根因是**手工打包无任何门禁**，一个月无人发现
- 新增 `scripts/package_release.sh`：版本四处自洽校验（.codebuddy-plugin / .claude-plugin /
  marketplace.json / install.sh）→ 打包 → 回读 zip 版本自检；`--check` 只校验不打包。
  正负样本双向验证：zip=2.0.0 时 exit 1 拒绝，zip=2.2.1 时 exit 0
- 导出包刷新至 **2.2.1 / 71 文件**（含打包脚本本身）
- CI 第 6 道门禁：`package_release.sh` 打包冒烟（导出物不入库，仅验脚本可跑）
- **实锤缺口 2：4 份报告长期未入库**——tb-writer 内 09-10 红队 / 09-18 提案 /
  10-15 诊断 / 10-15 执行报告长期 `??` 状态，已 commit（`38705a5`），
  并把 3.6MB zip 加入 .gitignore（真源在本仓，不应二次入库）
- 脚本自身踩坑记录：check 分支内 `ZIP_VER` 赋值后在 `set -u` 下引用报 unbound——
  与同日 install.sh 三次踩坑同源，已用 `${VAR:-}` 显式规避

### 延后任务（evo-17 候补，LE-20261015-06）
- P1-3 评测双端化（LLM-judge）、P1-4 整章级真实基线、P2-1 trace schema 版本化、
  P2-2 成本硬门槛、P2-3 evo-17 tag 合并、P2-4 澄清协议泛化—— 共 6 项登记候补,
  待用户下一章真实任务或专项迭代触发

> P1 真实运行（e2e-p1：ch08 PRODUCE-R2 → VERIFY-R2，含 E1 重试）产出 5 条 LEARN 候补，
> P2 按证据逐条落地修复。运行态证据 `tb-writer/.omc/e2e-p1/`。

### Added
- `scripts/count_net_words.py` — 净字数 SSOT 计数器（P2-4 / LE-20261015-01）：
  口径写死为代码 + 分步明细可审计 + `--self-test` 内置夹具 + `--target` 门禁判定；
  真实 ch08 稿三方口径 1203/1213/1329 → SSOT 终审 1213，与审查官独立复核一致
- subject-writer / quality-examiner MD 接入 SSOT 计数器，禁止手工自报净字数
- harness §6.4「成员开工三件套」+ §7 检查表 +1 项（P2-7 / LE-20261015-05）：
  接任务 3 步内先落盘骨架再逐段补全；E1 重试指令模板固化三条加固
- trace 信封新增 `estimated` 字段 + record_trace `--estimated` 旗标（P2-6 / LE-04）

### Changed
- `compute_metrics.py` 口径修复（P2-6 / LE-20261015-03）：
  ① 分派命中率按 task_id 去重取末态（E1 重试不双扣）；② 返工率改按
  「同 task_id ≥2 次成功交付」判定（旧口径把任务名里的 R2 第二轮审查误判为
  返工，真实数据 2/2=1.000 恒 FAIL）；③ 新增 retry_rate 参考指标。
  修复后 e2e-p1：1.000 / 0.000 / 0.000 / 1.5 全 PASS
- router 评测样本 26 → 40（P2-3）：13 类每类 ≥2（12 类达 3）+ 3 升级用例；
  检索-标准分支补中文法规关键词（兽药典/动物防疫法/畜牧法/公告）
- `assemble_spawn_prompt.py`（shared-core，4 包同受益）正文技能路径解析
  （P2-5 / LE-20261015-02）：成员 MD 正文声明的 `skills/*/SKILL.md` 相对路径
  解析为绝对路径注入（仅收录真实存在的文件），「前置门禁」从不可执行变为可执行

### Fixed
- **P2-1 citation-verify v1.3**：新增「中文法规/标准/公告源核验链」——
  国家法律法规数据库 / gov.cn / 农业农村部公告 / 国家标准全文公开系统 /
  中国兽药信息网 / WOAH 六类权威入口 + 中文源核验三要素（源真实/版次现行/数据可定位）
  + 时效性陷阱条款（旧版次引用 = FAIL）
- **P2-2 规则冲突消除**：examiner 鉴别点阈值 ≥2 与 role-assembly §3 ≥3 矛盾 →
  统一 ≥3 并互标 SSOT；role-assembly §5「examines ≥3 项否则 blocking」与
  examiner evo-10 口径（仅全空 FAIL）矛盾 → 对齐并废止旧条款

### Ops
- V4 防漂移门禁在 P2-5 后实际拦截 vendor 漂移一次（联邦 sha 02a69d1f… ≠ vendor b808ff8d…），
  按提示同步后 6/6 通过——设计目的首次达成

### CI（P3-2 归档）
- **实证：harness-gate 自 2026-09-30 建立以来 4 连 failure，从未通过**（静态契约
  默认路径指向安装态，runner 上必 FATAL）——P0 修复后首次转绿：
  - 首绿 run: https://github.com/virologist/smart-textbook-team/actions/runs/38651831819（P0-2b，2026-10-14）
  - 最新 run: https://github.com/virologist/smart-textbook-team/actions/runs/38658898153（v2.2.0，2026-10-15，
    ubuntu + Python 3.12.15，5 道门禁全过，router 40/40=1.000）
- P3-1（install.sh 清单同步检查）已于 2.1.1 提前落地：tests/test_manifest_sync.py M1–M9

### Re-audit（2026-10-15 独立再诊断驱动，同日第二轮）
- 静态分析代理 12 项发现中 8 项当日修复：task-router §1「12 类」计数失真、
  pipeline 统稿净字数「>20%」与 ±5% 门禁冲突（对齐 SSOT 脚本）、harness §6.2
  门槛表与 compute_metrics 实现同步、writer examines「≥3 项否则 blocking」残留
  对齐 evo-10（F21b 断言随改）、learn-protocol「环境无 tests/」失真、
  progress.py「append-only」自述失真 + init 幂等校验、README 版本/进化状态/
  技能清单/常驻体积失真、marketplace.json 2.0.0 漂移（M 门禁扩至 M9a，11 项）
- 诊断「CONTRIBUTING clone 地址 biodog」经复查**不成立**（全文无 github URL），未采纳
- 遗留进改进方案：VISUALIZE/统稿顺序双说法、PROOFREAD 无人调度、install.sh
  注册文件路径与测试读取路径不一致、检索工具名漂移、评测双端化等

## [2.1.1] - 2026-10-15

> P0 分发可安装性修复。来源：10-15 五维诊断（资源配置 3/5，「建而未用」）
> 报告 `tb-writer/docs/2026-10-15-smart-textbook-team-diagnosis-report.md`。

### Added
- `vendor/shared-core/` — shared-core 兜底副本 + `VENDOR.json` 清单（sha256/来源/同步命令）
- `tests/test_vendor_core.py`（V1–V6）：清单自洽 + 防漂移 + 安装态冒烟 + **git-clone 态隔离冒烟**
- `tests/test_manifest_sync.py`（M1–M9）：两份 plugin.json 必一致字段 + install.sh 逐循环技能覆盖
- shim `SHIM_DEBUG=1` 开关：打印 core 解析来源（federal / vendor）

### Fixed
- **P0-1 git clone 后 shim 退出码 3**（R9 联邦下沉回归）：解析顺序改为
  ① 联邦真源（自包根**父目录**起向上 4 层）→ ② `vendor/shared-core` 兜底 → ③ exit 3。
  安装态仍走真源不产生第二副本；clone/CI/离线态开箱可用。
- **P0-1b install.sh 漏拷 scripts/tests/vendor/.claude-plugin**：新建装的
  trace / progress / assemble_spawn_prompt 全部不可用（v2.0 起即存在）
- **P0-3 跨平台漂移**：`.claude-plugin` version 2.0.0→2.1.0、skills 补 `task-router`、
  description/author 对齐；install.sh 三处技能循环补 `task-router`
  （原 Claude Code / Desktop / Cursor 用户拿不到 router）
- **P0-2 E1c 伪阴性**：`.created-by-session` 为宿主安装标记，实测本机 7 个专家包
  全不存在 → git/CI 态恒失败。降级为不计分环境观测项（`Checker.check_env`）

### Changed
- 静态契约评测 0.983 → **1.000**（199 计分项 + 1 环境观测项）
- CI 门禁 2 道 → 5 道（+ vendor core、+ 清单同步、+ install.sh 干跑冒烟）；
  静态契约阈值 0.95 → **0.99**（E1c 解耦后 1.000 可达）

## [2.1.0] - 2026-09-30

> 九维编排诊断（evo-16）驱动修复 + 成员人设注入协议（并行会话平台实测）合成落地。
> 诊断全程轨迹与 before/after diff 见 `tb-writer/docs/2026-09-30-smart-textbook-team-orchestration-audit.md`。

### Added
- `scripts/assemble_spawn_prompt.py` — 确定性装配器：成员 MD 全文注入 + skill 绝对路径 + 白名单/任务包校验（teammate 裸 spawn 不注入人设的平台实测对策）
- team-lead「成员人设注入协议」（P0 强制三步：装配 → spawn → 以落盘文件收产出，SendMessage 仅作通知）
- harness §2「黑板权属双模式」（evo-16b 合成）：注入模式成员亲 patch / 裸跑模式 lead 核验代 patch——消除两协议矛盾
- 成员 MD ×5 新增「工具白名单」与「收尾三件套」契约行（trace + progress + 黑板，义务不再依赖派单指令复述）
- harness §6.3 第 0 条 + team-lead「初始化双工件」：Phase A 同轮创建黑板 + progress（堵初始化断链）
- harness §2 操作规则 5/6：门禁即时推进 + 预算对账活字段（tokens_used 按 trace 累加）
- task-router §6 同步义务声明；harness §7 检查表 +2 项（黑板初始化 / gate 即时推进）

### Changed
- `compute_metrics.py` 平均轮次口径修复：改按「同 task_id trace 行数中位数」（可审计），成员自报 turns 降为参考列
- `tests/test_router_eval.py` 重构：枚举改从 skill §1 SSOT 解析派生（消灭双 SSOT）；修 2 处分支优先级误路由（核验→检索、图文一致→出图）+ 1 处运算符优先级 bug；置信度按 §2 四步信号合成；用例 22 → 26

### Fixed
- **P0 黑板/进度初始化断链**（实战实证：黑板缺失 → 全员「读黑板/patch」义务落空）：Phase A 强制双工件初始化
- **P1 成员义务可达性**（实战实证：指令不复述则 trace/progress 双落空）：义务写死进成员 MD + 成员侧加载范围扩至 harness §6
- **P1 router 离线评测失真**：19/22 → 26/26（含 2 个实战级误路由修复）

### Tests
- 静态契约评测 0.983（185/186，E1c 为应用侧会话标记，非本轮引入）
- router eval 26/26（1.000）；metrics 口径 median=1.0 PASS（自报 9.0 仅参考）

## [2.0.0] - 2026-09-10

### Added
- `role-assembly.md` — single source of truth for multi-expert role assembly (replaces external `expert-pool.yaml` reference)
- `install.sh` (macOS/Linux) — cross-platform installer with `--target` selector
- `install.ps1` (Windows PowerShell) — cross-platform installer with `-Target` selector
- `LICENSE` (MIT) and `CHANGELOG.md` and `CONTRIBUTING.md` — preparation for public release
- Bilingual README (Chinese / English) with platform support matrix and uninstall instructions

### Changed
- `plugin.json`: removed placeholder `email` (full anonymity), replaced PNG avatar references with emoji fallback (no PNG assets shipped)
- `subject-writer.md`: rewrote role-assembly reference from external `expert-pool.yaml` to internal `role-assembly.md` (closes cross-team dependency)
- `agent-harness-protocol/SKILL.md`: added explicit "layer distinction" between tool-level retry and task-level retry (closes semantic ambiguity)
- `smart-textbook-team-team-lead.md`: added `version: 2.0.0` (was missing after evo-11/13 compaction), W2/W3/W4 workflows now declare prerequisites
- `plugin.json`: `tags` and `quickPrompts` arrays preserved unchanged

### Fixed
- **BUG-1 (P0)**: subject-writer reference to external `expert-pool.yaml` was broken (file outside the team, no path declaration, role_id naming mismatch, missing `examines` field). Now references `role-assembly.md` inside the team.
- **BUG-2 (P1)**: semantic ambiguity between `E1 retry ≤3` (tool-level degradation chain) and harness `same-approach retry ≤2` (task-level). Explicitly distinguished.
- **BUG-3 (P1)**: boundary filter and token budget rules in `agent-harness-protocol` were unreachable for members. Added explicit "member-side safety obligation" in team-lead and a dispatch checklist item in harness §7.
- **BUG-4 (P2)**: `team-lead.md` was missing `version: 2.0.0` field after evo-11/13 compaction. Restored.
- **BUG-5 (P2)**: W2/W3/W4 workflows declared "skip X" without declaring prerequisites. Each now states what input must already exist.

### Tests
- `tests/test_smart_textbook_team.py` — **1.000 / 1.000** (183 checks, 0 fail)
- `tests/test_triz_invention_team.py` — **1.000 / 1.000** (regression, 0 fail)
- Red-team audit — 5 bugs found via 32-perspective parallel analysis, all fixed in commit `d2da143`

---

## [1.x] - Evolution History

This package evolved from `content-forge v5` (tb-writer project) through **evo-1 to evo-13** iterative cycles:

- **evo-1**: Initial team scaffold with 5 agents
- **evo-2**: 1.000 score on internal test suite
- **evo-3 to evo-7**: Harness protocol upgrades — role matrix, message envelopes, state blackboard, retry/timeout/budget, circuit breaker
- **evo-8**: Red-team + Darwin audit — injection defense, examination verification, blackboard anti-poisoning, budget reconciliation, sender authentication, cache discipline, version discipline (1.0.0 → 1.1.0-1.2.0)
- **evo-9**: LEARN candidate pool — first activation, deadlock resolution, degradation fatigue cooling, cross-`task_id` retry counting, side-effect boundary check; harness v1.2; R-class protection 32 → 37
- **evo-10**: Three-pronged deep evaluation — examination-explosion contradiction unification, retry rounds 4→3 alignment, first real LEARN candidate import (ch06 field practice 3 items), R12 semantic sync
- **evo-11**: Compact team-lead from 22KB to 6.8KB (-69%); 154 → 347 baseline checks all green; safety C→B+
- **evo-12 / 12a**: P2 candidate merge, schema-versioned patches
- **evo-13**: Final hardening before v2.0.0 release

See `tb-writer/docs/2026-09-10-smart-textbook-team-redteam-report.md` for the full red-team audit.
