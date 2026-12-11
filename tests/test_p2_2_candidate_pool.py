#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_p2_2_candidate_pool.py — ★P2-2 LEARN 候补池路径与命名规范化

覆盖方案 P2-2：
  改动① learn-protocol SKILL 补文件名模板校验（含 ch##）
  改动② 提供一次性迁移脚本（历史 6 个候补 yaml 改名 + 目录改名）
  改动③ check_gate 增「候补文件名合规」轻判据
  验证方法：对副本跑迁移脚本 ⇒ 目录/文件名合规；
            负向：造 `学习/le候补/x.yaml` ⇒ 被拦。

判据脚本：`scripts/check_candidate_pool.py`
迁移脚本：`scripts/migrate_candidate_pool.py`
接线点：`scripts/stt.py` 的 `cmd_gate`（learn 相位）
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = PKG_ROOT / 'scripts'
CHECK = SCRIPTS / 'check_candidate_pool.py'
MIGRATE = SCRIPTS / 'migrate_candidate_pool.py'
STT = SCRIPTS / 'stt.py'

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2

CAND_BODY = """- date: 2026-10-15
  signal_type: metric_breach
  observed_pattern: 某指标偏离基线
  proposed_rule: 应当……
  target: team-lead
  priority: P1
  status: OPEN
"""


def _write_cand(path: Path, body: str = CAND_BODY, chapter: str | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = body if chapter is None else f'chapter: {chapter}\n' + body
    path.write_text(text, encoding='utf-8')
    return path


def _run(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args],
                          capture_output=True, text=True, timeout=120)


def _check(work_root: Path) -> subprocess.CompletedProcess:
    return _run(CHECK, '--work-root', str(work_root))


def _migrate(work_root: Path, apply: bool = False) -> subprocess.CompletedProcess:
    args = ['--work-root', str(work_root)]
    if apply:
        args.append('--apply')
    return _run(MIGRATE, *args)


class TestCandidatePoolCriteria:
    """C1.1 目录名 / C1.2 文件名 / C1.3 chapter 字段三项判据。"""

    def test_legacy_dir_is_rejected(self, tmp_path):
        """负向（方案验证方法）：造 `学习/le候补/x.yaml` ⇒ 被拦。"""
        _write_cand(tmp_path / '学习' / 'le候补' / '2026-10-15_x_候补.yaml')
        r = _check(tmp_path)
        assert r.returncode == EXIT_FAIL, r.stdout + r.stderr
        assert 'C1.1' in r.stdout and 'FAIL' in r.stdout

    def test_filename_without_chapter_token_is_rejected(self, tmp_path):
        """文件名无章节归属 ⇒ C1.2 FAIL。"""
        _write_cand(tmp_path / '学习' / '候补' / '2026-10-15_x_候补.yaml')
        r = _check(tmp_path)
        assert r.returncode == EXIT_FAIL, r.stdout + r.stderr
        assert 'C1.2' in r.stdout and 'FAIL' in r.stdout

    def test_missing_chapter_field_is_rejected(self, tmp_path):
        """★C1.3 假绿回归：文件名合规但**没有 chapter 字段** ⇒ 必须 FAIL。

        早期实现依赖 C1.2 的正则命中，不合规文件名直接 continue ⇒
        6 个没有 chapter 字段的 yaml 反而被判「一致」PASS。
        """
        _write_cand(tmp_path / '学习' / '候补' / '2026-10-15_ch08_x_候补.yaml',
                    chapter=None)
        r = _check(tmp_path)
        assert r.returncode == EXIT_FAIL, r.stdout + r.stderr
        assert 'C1.3' in r.stdout and 'FAIL' in r.stdout
        assert '缺 chapter 字段' in r.stdout

    def test_chapter_field_mismatch_is_rejected(self, tmp_path):
        """文件名 ch08 但内容写 ch09 ⇒ FAIL。"""
        _write_cand(tmp_path / '学习' / '候补' / '2026-10-15_ch08_x_候补.yaml',
                    chapter='ch09')
        r = _check(tmp_path)
        assert r.returncode == EXIT_FAIL, r.stdout + r.stderr
        assert 'C1.3' in r.stdout and 'FAIL' in r.stdout

    def test_self_evo_is_legal_chapter_token(self, tmp_path):
        """协议级候补用 `self-evo` ⇒ 合规（SKILL §3 明确允许）。"""
        _write_cand(tmp_path / '学习' / '候补' / '2026-10-15_self-evo_x_候补.yaml',
                    chapter='self-evo')
        r = _check(tmp_path)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert '全部通过' in r.stdout

    def test_canonical_pool_passes(self, tmp_path):
        """规范形态 ⇒ 全 PASS。"""
        _write_cand(tmp_path / '学习' / '候补' / '2026-10-15_ch08_x_候补.yaml',
                    chapter='ch08')
        r = _check(tmp_path)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr

    def test_missing_pool_passes(self, tmp_path):
        """没有候补池 ⇒ 合规（无违规项），不报假红。"""
        r = _check(tmp_path)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr

    def test_json_output_shape(self, tmp_path):
        """--json 输出含三判据 id，便于机械消费。"""
        _write_cand(tmp_path / '学习' / '候补' / '2026-10-15_ch08_x_候补.yaml',
                    chapter='ch08')
        r = _run(CHECK, '--work-root', str(tmp_path), '--json')
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        import json
        rep = json.loads(r.stdout)
        ids = [c['id'] for c in rep['criteria']]
        assert ids == ['C1.1', 'C1.2', 'C1.3']


class TestMigration:
    """迁移脚本：默认 dry-run、目录改名、文件名补前缀、补 chapter 字段。"""

    def _legacy(self, tmp_path) -> Path:
        return _write_cand(tmp_path / '学习' / 'le候补' / '2026-10-15_x_候补.yaml')

    def test_dry_run_does_not_modify(self, tmp_path):
        """默认 dry-run ⇒ 任何文件都不许动。"""
        legacy = self._legacy(tmp_path)
        r = _migrate(tmp_path)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert legacy.exists(), 'dry-run 竟然改了文件'
        assert not (tmp_path / '学习' / '候补').exists()

    def test_apply_migrates_dir_and_name(self, tmp_path):
        """--apply ⇒ 目录改名 + 文件名补 self-evo 前缀。"""
        self._legacy(tmp_path)
        r = _migrate(tmp_path, apply=True)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert not (tmp_path / '学习' / 'le候补').exists(), 'legacy 目录未清理'
        dst = tmp_path / '学习' / '候补' / '2026-10-15_self-evo_x_候补.yaml'
        assert dst.exists(), f'目标文件缺失：{dst}'

    def test_apply_adds_chapter_field(self, tmp_path):
        """--apply ⇒ 补 chapter 字段且与文件名一致。"""
        self._legacy(tmp_path)
        _migrate(tmp_path, apply=True)
        dst = tmp_path / '学习' / '候补' / '2026-10-15_self-evo_x_候补.yaml'
        text = dst.read_text(encoding='utf-8')
        assert text.startswith('chapter: self-evo'), text[:120]

    def test_migration_then_check_passes(self, tmp_path):
        """端到端：迁移前 FAIL ⇒ 迁移后全 PASS。"""
        self._legacy(tmp_path)
        assert _check(tmp_path).returncode == EXIT_FAIL
        _migrate(tmp_path, apply=True)
        r = _check(tmp_path)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr

    def test_migration_is_idempotent(self, tmp_path):
        """二次执行不应重复加前缀或产生 `ch08_ch08_` 之类畸形名。"""
        self._legacy(tmp_path)
        _migrate(tmp_path, apply=True)
        _migrate(tmp_path, apply=True)
        names = [p.name for p in (tmp_path / '学习' / '候补').glob('*.yaml')]
        assert names == ['2026-10-15_self-evo_x_候补.yaml'], names

    def test_existing_chapter_token_not_duplicated(self, tmp_path):
        """文件名已含 ch08 ⇒ 不再叠一层前缀。"""
        _write_cand(tmp_path / '学习' / '候补' / '2026-10-15_ch08_x_候补.yaml',
                    chapter='ch08')
        _migrate(tmp_path, apply=True)
        names = [p.name for p in (tmp_path / '学习' / '候补').glob('*.yaml')]
        assert names == ['2026-10-15_ch08_x_候补.yaml'], names

    def test_content_chapter_wins_over_filename(self, tmp_path):
        """内容 chapter 字段优先于文件名 token（避免文件名猜错章节）。"""
        _write_cand(tmp_path / '学习' / '候补' / '2026-10-15_ch08_x_候补.yaml',
                    chapter='ch09')
        _migrate(tmp_path, apply=True)
        names = [p.name for p in (tmp_path / '学习' / '候补').glob('*.yaml')]
        assert names == ['2026-10-15_ch09_x_候补.yaml'], names

    def test_non_template_filename_is_skipped(self, tmp_path):
        """文件名不合模板 ⇒ 跳过并提示，不静默改动。"""
        p = tmp_path / '学习' / '候补' / '随手写的一个.yaml'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(CAND_BODY, encoding='utf-8')
        r = _migrate(tmp_path, apply=True)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert p.exists(), '不合模板的文件被删了'
        assert '跳过' in r.stdout

    def test_missing_work_root_is_usage_error(self, tmp_path):
        r = _migrate(tmp_path / 'nope')
        assert r.returncode == EXIT_USAGE, r.stdout + r.stderr


class TestGateWiring:
    """★改动③：check_gate 增「候补文件名合规」轻判据 ⇒ 有真实执行点。"""

    def test_learn_phase_rejects_legacy_dir(self, tmp_path):
        _write_cand(tmp_path / '学习' / 'le候补' / '2026-10-15_x_候补.yaml')
        r = subprocess.run(
            [sys.executable, str(STT), 'gate', '--phase', 'learn',
             '--work-root', str(tmp_path)],
            capture_output=True, text=True, timeout=120)
        assert r.returncode == EXIT_FAIL, r.stdout + r.stderr
        assert 'C1.1' in r.stdout

    def test_learn_phase_passes_on_canonical(self, tmp_path):
        _write_cand(tmp_path / '学习' / '候补' / '2026-10-15_ch08_x_候补.yaml',
                    chapter='ch08')
        r = subprocess.run(
            [sys.executable, str(STT), 'gate', '--phase', 'learn',
             '--work-root', str(tmp_path)],
            capture_output=True, text=True, timeout=120)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr

    def test_learn_phase_without_work_root_is_usage_error(self, tmp_path):
        r = subprocess.run(
            [sys.executable, str(STT), 'gate', '--phase', 'learn'],
            capture_output=True, text=True, timeout=120)
        assert r.returncode == EXIT_USAGE, r.stdout + r.stderr


class TestSkillDocContract:
    """★改动①：SKILL 补文件名模板校验条款。"""

    def test_skill_declares_filename_template(self):
        text = (PKG_ROOT / 'skills' / 'learn-protocol' / 'SKILL.md').read_text(
            encoding='utf-8')
        assert '学习/候补/' in text
        assert '_候补.yaml' in text

    def test_skill_declares_self_evo(self):
        text = (PKG_ROOT / 'skills' / 'learn-protocol' / 'SKILL.md').read_text(
            encoding='utf-8')
        assert 'self-evo' in text

    def test_skill_declares_check_command(self):
        text = (PKG_ROOT / 'skills' / 'learn-protocol' / 'SKILL.md').read_text(
            encoding='utf-8')
        assert 'check_candidate_pool.py' in text

    def test_skill_declares_migrate_command(self):
        text = (PKG_ROOT / 'skills' / 'learn-protocol' / 'SKILL.md').read_text(
            encoding='utf-8')
        assert 'migrate_candidate_pool.py' in text


class TestNegativeControl:
    """负控制（PK-TEST-01）：摘掉实现块 ⇒ 用例必须红。

    ★ 必须**整块摘除**实现（不是改标题行）：只改标题会漏过断言；
    只替换首行会留悬挂 else 分支 ⇒ IndentationError ⇒ 测的就不是行为。
    """

    def test_negative_control_check_script(self, tmp_path):
        src = CHECK.read_text(encoding='utf-8')
        # 摘掉 C1.3 的整个判据块（从注释锚到 results.append 结束）
        start = src.index('    # ── C1.3 yaml 内 chapter 字段与文件名一致 ──')
        end = src.index('    failed = [r for r in results if not r[\'pass\']]')
        broken = src[:start] + src[end:]
        compile(broken, 'broken.py', 'exec')  # 语法自检
        broken_path = tmp_path / 'broken_check.py'
        broken_path.write_text(broken, encoding='utf-8')
        # 把 import 路径指回 scripts/，让它能跑起来
        broken_path.write_text(
            broken.replace(
                "sys.path.insert(0, str(Path(__file__).resolve().parent))",
                f"sys.path.insert(0, {str(SCRIPTS)!r})"),
            encoding='utf-8')
        # 造一个「文件名合规但无 chapter 字段」的场景：摘掉 C1.3 后必须变绿
        root = tmp_path / 'wr'
        _write_cand(root / '学习' / '候补' / '2026-10-15_ch08_x_候补.yaml')
        r = subprocess.run([sys.executable, str(broken_path),
                            '--work-root', str(root)],
                           capture_output=True, text=True, timeout=120)
        assert r.returncode == EXIT_OK, (
            '负控制失效：摘掉 C1.3 后缺 chapter 字段仍应 PASS（说明断言没咬到行为）\n'
            + r.stdout + r.stderr)

    def test_negative_control_migrate_script(self, tmp_path):
        """摘掉迁移的「补 chapter 字段」实现 ⇒ 迁移后 C1.3 必须 FAIL。"""
        src = MIGRATE.read_text(encoding='utf-8')
        old = """        # 补/修正 chapter 字段
        if item['need_chapter_field']:"""
        assert src.count(old) == 1, src.count(old)
        broken = src.replace(old, """        # 补/修正 chapter 字段（负控制：已摘除）
        if False:""")
        compile(broken, 'broken.py', 'exec')
        broken_path = tmp_path / 'broken_migrate.py'
        broken_path.write_text(
            broken.replace(
                "sys.path.insert(0, str(Path(__file__).resolve().parent))",
                f"sys.path.insert(0, {str(SCRIPTS)!r})"),
            encoding='utf-8')
        root = tmp_path / 'wr'
        _write_cand(root / '学习' / 'le候补' / '2026-10-15_x_候补.yaml')
        subprocess.run([sys.executable, str(broken_path),
                        '--work-root', str(root), '--apply'],
                       capture_output=True, text=True, timeout=120)
        r = _check(root)
        assert r.returncode == EXIT_FAIL, (
            '负控制失效：摘掉补字段实现后 C1.3 仍 PASS（说明断言没咬到行为）\n'
            + r.stdout + r.stderr)
        assert 'C1.3' in r.stdout
