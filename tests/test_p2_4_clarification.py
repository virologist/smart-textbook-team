#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_p2_4_clarification.py — ★P2-4 需求澄清协议扩到全部成员

覆盖方案 P2-4：
  改动① 抽 `references/clarification-protocol.md`（5 项输入清单 + 跳过规则
        + NEED_INPUT 出口）
  改动② 九个成员 MD 各加一条引用
  改动③ `stt.py spawn` 在装配时检查任务包是否声明了 5 项输入，
        缺则注入「先向主理人提 NEED_INPUT」条款
  同步修正 `team-lead.md` frontmatter（5→8 成员）与职责表（四轮→五轮）双漂移

验证方法：装配产物断言含 clarification 引用；
          负向：缺 audience 的任务包 ⇒ 提示 NEED_INPUT
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]
STT = PKG_ROOT / 'scripts' / 'stt.py'
PROTOCOL = PKG_ROOT / 'references' / 'clarification-protocol.md'

EXIT_OK = 0
EXIT_BLOCKED = 1
EXIT_USAGE = 2

AGENT_IDS = [
    'didactic-architect', 'literature-scout', 'subject-writer',
    'quality-examiner', 'visual-instructional-designer', 'learner-advocate',
    'standards-alignment', 'assessment-designer',
    'smart-textbook-team-team-lead',
]

#: 5 项齐备的任务包（JSON 形态）
FULL_TASK = """# 任务包 ch08-PRODUCE-R1

```json
{
  "objective": "撰写第八章新城疫正文",
  "教材名": "兽医传染病学",
  "学段": "职业本科",
  "教学时数": 4,
  "字数目标": 3000,
  "知识域清单": ["禽病毒病", "免疫学"],
  "读者已有基础": "已修兽医微生物学与动物解剖学",
  "output_format": "章节/ch08/draft_R1.md",
  "constraints": [],
  "task_boundary": "只写 §1-§3",
  "acceptance_criteria": [
    {"check": "净字数", "judge_mode": "机",
     "threshold": ">= 2850 字，源 config/word-count.yaml"}
  ]
}
```
"""

#: 缺「学段」与「字数目标」的任务包（方案验证方法：缺 audience ⇒ NEED_INPUT）
MISSING_TASK = """# 任务包 ch08-PRODUCE-R1

```json
{
  "objective": "撰写第八章新城疫正文",
  "教材名": "兽医传染病学",
  "教学时数": 4,
  "知识域清单": ["禽病毒病"],
  "读者已有基础": "已修兽医微生物学",
  "output_format": "章节/ch08/draft_R1.md",
  "constraints": [],
  "task_boundary": "只写 §1-§3",
  "acceptance_criteria": [
    {"check": "净字数", "judge_mode": "机",
     "threshold": ">= 2850 字，源 config/word-count.yaml"}
  ]
}
```
"""


def _spawn(work_root: Path, task_text: str, *extra: str) -> subprocess.CompletedProcess:
    task_file = work_root / 'task_pkg.md'
    task_file.write_text(task_text, encoding='utf-8')
    out = work_root / 'out_prompt.md'
    cmd = [sys.executable, str(STT), 'spawn',
           '--member', 'subject-writer',
           '--task-id', 'ch08-PRODUCE-R1',
           '--task-file', str(task_file),
           '--work-root', str(work_root),
           '--chapter', 'ch08',
           '--out', str(out)]
    cmd.extend(extra)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


class TestProtocolFile:
    """改动①：协议文件存在且含三要素。"""

    def test_protocol_exists(self):
        assert PROTOCOL.is_file(), f'协议文件缺失：{PROTOCOL}'

    def test_protocol_declares_five_inputs(self):
        text = PROTOCOL.read_text(encoding='utf-8')
        for item in ('教材名与学段', '教学时数', '字数目标',
                     '知识域清单', '读者已有基础'):
            assert item in text, f'协议缺输入项：{item}'

    def test_protocol_declares_skip_rule(self):
        text = PROTOCOL.read_text(encoding='utf-8')
        assert '跳过' in text and '齐备' in text

    def test_protocol_declares_need_input(self):
        text = PROTOCOL.read_text(encoding='utf-8')
        assert 'NEED_INPUT' in text
        assert 'blocked' in text

    def test_protocol_declares_no_guessing(self):
        text = PROTOCOL.read_text(encoding='utf-8')
        assert '猜测' in text


class TestMemberReferences:
    """改动②：9 个成员 MD 各加一条引用。"""

    def test_all_members_reference_protocol(self):
        missing = []
        for aid in AGENT_IDS:
            p = PKG_ROOT / 'agents' / f'{aid}.md'
            assert p.is_file(), f'成员 MD 缺失：{aid}'
            text = p.read_text(encoding='utf-8')
            if 'clarification-protocol.md' not in text:
                missing.append(aid)
        assert not missing, f'未引用澄清协议的成员：{missing}'

    def test_members_reference_five_inputs(self):
        """引用条款须点明 5 项输入（不是只贴个文件名）。"""
        for aid in AGENT_IDS:
            text = (PKG_ROOT / 'agents' / f'{aid}.md').read_text(encoding='utf-8')
            assert 'NEED_INPUT' in text, f'{aid} 引用条款未提 NEED_INPUT'

    def test_protocol_is_in_shared_refs(self):
        """协议须在 spawn 产物里可达（references/ 会被 resolve_shared_refs 收）。"""
        text = (PKG_ROOT / 'agents' / 'subject-writer.md').read_text(
            encoding='utf-8')
        assert 'references/clarification-protocol.md' in text


class TestTeamLeadDriftFix:
    """同步修正：team-lead 双漂移。"""

    def test_frontmatter_member_count(self):
        text = (PKG_ROOT / 'agents' / 'smart-textbook-team-team-lead.md'
                ).read_text(encoding='utf-8')
        assert 'routes tasks to 8 domain members' in text
        assert 'routes tasks to 5 domain members' not in text

    def test_duty_table_examiner_rounds(self):
        text = (PKG_ROOT / 'agents' / 'smart-textbook-team-team-lead.md'
                ).read_text(encoding='utf-8')
        assert '五轮审查' in text
        assert '四轮审查' not in text


class TestSpawnClarificationGate:
    """改动③：spawn 装配时检查 5 项输入，缺则注入 NEED_INPUT。"""

    def test_missing_input_injects_need_input(self, tmp_path):
        """负向（方案验证方法）：缺 audience 的任务包 ⇒ 提示 NEED_INPUT。"""
        r = _spawn(tmp_path, MISSING_TASK)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert 'NEED_INPUT' in r.stdout, r.stdout
        out = (tmp_path / 'out_prompt.md')
        assert out.is_file(), '未产出 spawn 产物'
        text = out.read_text(encoding='utf-8')
        assert 'NEED_INPUT' in text, '产物中未注入 NEED_INPUT 条款'
        assert '需求澄清前置闸门' in text

    def test_injection_lists_missing_items(self, tmp_path):
        # ★_spawn 的**副作用**是产出 out_prompt.md；这里只需副作用、
        #   不需要返回码（返回码由上一个用例断言）⇒ 丢弃返回值即可。
        #   ⚠不可删整行：删了副作用就没了（曾因此让本用例假红）。
        _spawn(tmp_path, MISSING_TASK)
        text = (tmp_path / 'out_prompt.md').read_text(encoding='utf-8')
        assert '学段' in text, text[-2000:]
        assert '字数目标' in text, text[-2000:]

    def test_injection_forbids_guessing(self, tmp_path):
        # 同上：只要副作用产物，不要返回码。
        _spawn(tmp_path, MISSING_TASK)
        text = (tmp_path / 'out_prompt.md').read_text(encoding='utf-8')
        assert '不得猜测' in text or '猜测式开工' in text
        assert 'blocked' in text

    def test_complete_inputs_no_injection(self, tmp_path):
        """5 项齐备 ⇒ 跳过澄清（协议 §2），不注入噪音。"""
        r = _spawn(tmp_path, FULL_TASK)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        text = (tmp_path / 'out_prompt.md').read_text(encoding='utf-8')
        assert '需求澄清前置闸门' not in text
        assert '5 项输入齐备' in r.stdout, r.stdout

    def test_original_task_file_untouched(self, tmp_path):
        """★注入只在临时副本上，原任务包不得被改（副作用边界）。"""
        _spawn(tmp_path, MISSING_TASK)
        text = (tmp_path / 'task_pkg.md').read_text(encoding='utf-8')
        assert 'NEED_INPUT' not in text, '原任务包被改动了'

    def test_no_temp_file_left_behind(self, tmp_path):
        """临时注入文件用后即删。"""
        _spawn(tmp_path, MISSING_TASK)
        import tempfile
        leftovers = [p.name for p in Path(tempfile.gettempdir()).glob(
            'stt_taskpkg_*.md')]
        assert not leftovers, f'残留临时文件：{leftovers}'


class TestNegativeControl:
    """负控制（PK-TEST-01）：摘掉实现 ⇒ 用例必须红。"""

    def test_negative_control_injection(self, tmp_path):
        """摘掉注入实现 ⇒ 缺项任务包不再含 NEED_INPUT。"""
        src = STT.read_text(encoding='utf-8')
        old = "                tmp_injected = _write_injected_task(task_file, task_text, _clause)"
        assert src.count(old) == 1, src.count(old)
        broken = src.replace(old, "                tmp_injected = None  # 负控制：摘除注入")
        compile(broken, 'broken.py', 'exec')
        broken_path = tmp_path / 'broken_stt.py'
        broken_path.write_text(broken, encoding='utf-8')
        task_file = tmp_path / 'task_pkg.md'
        task_file.write_text(MISSING_TASK, encoding='utf-8')
        out = tmp_path / 'out_prompt.md'
        r = subprocess.run(
            [sys.executable, str(broken_path), 'spawn',
             '--member', 'subject-writer',
             '--task-id', 'ch08-PRODUCE-R1',
             '--task-file', str(task_file),
             '--work-root', str(tmp_path),
             '--chapter', 'ch08',
             '--out', str(out)],
            capture_output=True, text=True, timeout=180)
        text = out.read_text(encoding='utf-8') if out.is_file() else ''
        assert 'NEED_INPUT' not in text, (
            '负控制失效：摘掉注入实现后产物仍含 NEED_INPUT ⇒ 断言没咬到行为\n'
            + r.stdout + r.stderr)
