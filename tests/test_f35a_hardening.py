#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F35a 加固判据的负控制回归（批次四收尾，2026-11-11）。

背景：F35a 原实现只扫 .md **正文里的字面量**，不扫真实目录名 ⇒
真实残留目录「不存在」时也能全绿（假绿）。批次四已改为两段式：
  ① 目录扫描：真实目录名含 `le候补` ⇒ 直接 FAIL（不可豁免）
  ② 正文扫描：仅当 .md 位于残留目录内才判 FAIL；库外规范说明文档
     引用旧拼写属文档叙述，不算残留；方向标记（→）豁免保留。

本文件用**原样抽取评测器中的判据块**来做黑盒验证（不重实现），
确保判据行为与被测版本一致；负向用例必须断言命中具体残留项，
不能只看退出状态（否则「探针跑挂了」会被误判成「判据正确拦住」）。

PK-TEST-01：负控制必须整块摘除实现 ⇒ 本文件另设 test_negative_control_*。
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

PKG_ROOT = Path(__file__).resolve().parent.parent
EVAL = PKG_ROOT / 'tests' / 'test_smart_textbook_team.py'


def _extract_f35a(src_text: str) -> str:
    """原样抽取 F35a 判据块（含其注释与实现），不做任何重写。"""
    start = src_text.index('    # F35a: 目录名不得含拼音残留')
    end = src_text.index('ck.check("F35a"')
    # src_text[start:end] 末尾已带 ck.check 所在层级的缩进；
    # 直接追加 return 即落在函数体层级（多加缩进会落进 for 循环内 ⇒ 只遍历一层就返回）
    return src_text[start:end] + "return (not typo), typo\n"


def _run_f35a(expert_dir: Path):
    """在给定根目录上跑真实 F35a 判据 ⇒ (passed: bool, detail: list)"""
    tmp = Path(tempfile.mkdtemp(prefix='f35a_probe_'))
    try:
        body = _extract_f35a(EVAL.read_text(encoding='utf-8'))
        prog = ("import os\nfrom pathlib import Path\n"
                f"expert_dir = {str(expert_dir)!r}\n"
                f"def run():\n{body}\n"
                "ok, detail = run()\n"
                "print(('PASS' if ok else 'FAIL'), detail)\n")
        probe = tmp / 'probe.py'
        probe.write_text(prog, encoding='utf-8')
        r = subprocess.run([sys.executable, str(probe)],
                           capture_output=True, text=True, timeout=60)
        lines = ((r.stdout or '') + (r.stderr or '')).strip().splitlines()
        assert r.returncode == 0 and lines, (
            f'F35a 探针执行失败 rc={r.returncode}: {(r.stdout or "")}{(r.stderr or "")}')
        last = lines[-1]
        passed = last.startswith('PASS')
        detail = last.split(' ', 1)[1] if ' ' in last else ''
        return passed, detail
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _make_legacy(root: Path, body: str = '# 正常内容\n无旧拼写\n'):
    d = root / '学习' / 'le候补'
    d.mkdir(parents=True)
    (d / 'note.md').write_text(body, encoding='utf-8')
    return d


class TestF35aHardened:
    """加固后的 F35a：目录扫描不可豁免。"""

    def test_real_legacy_dir_is_blocked(self, tmp_path):
        """负向①：真实残留目录 ⇒ 必须 FAIL，且命中具体残留路径。"""
        expert = tmp_path / 'expert'
        expert.mkdir()
        _make_legacy(expert)
        passed, detail = _run_f35a(expert)
        assert not passed, f'真实残留目录未被拦住：detail={detail}'
        assert 'le候补' in detail, f'未命中具体残留项（假绿）：detail={detail}'

    def test_legacy_dir_blocked_even_with_arrow_exemption(self, tmp_path):
        """负向②：md 内含方向标记（le候补 → 候补）⇒ 目录扫描仍须 FAIL。"""
        expert = tmp_path / 'expert'
        expert.mkdir()
        _make_legacy(expert, body='修正 le候补 → 候补\n')
        passed, detail = _run_f35a(expert)
        assert not passed, f'方向标记豁免泄漏到目录扫描：detail={detail}'
        assert 'le候补' in detail, f'未命中具体残留项（假绿）：detail={detail}'

    def test_clean_tree_with_documentation_mention_passes(self, tmp_path):
        """正向：目录规范 + 规范说明文档引用旧拼写 ⇒ PASS 且无残留。"""
        expert = tmp_path / 'expert'
        good = expert / '学习' / '候补'
        good.mkdir(parents=True)
        (good / 'note.md').write_text('# 正常\n', encoding='utf-8')
        (expert / 'SKILL.md').write_text(
            '| 目录 | `学习/候补/` | 禁止拼音残留目录（`学习/le候补/` → `学习/候补/`） |\n',
            encoding='utf-8')
        passed, detail = _run_f35a(expert)
        assert passed, f'规范目录被误判：detail={detail}'
        assert detail.strip() == '[]', f'正向不应报残留：detail={detail}'

    def test_repository_has_no_legacy_dir(self):
        """正向（库级）：真实仓库不得存在拼音残留目录。"""
        legacy = [p for p in PKG_ROOT.rglob('*')
                  if p.is_dir() and 'le候补' in p.name and '.git' not in p.parts]
        assert not legacy, f'仓库内存在拼音残留目录：{legacy}'


class TestNegativeControl:
    """PK-TEST-01：整块摘除目录扫描实现 ⇒ 负向用例必须红。"""

    def test_negative_control_removing_dir_scan(self, tmp_path):
        src = EVAL.read_text(encoding='utf-8')
        anchor = '        for d in list(dirnames):\n            if "le候补" in d:'
        assert anchor in src, '目录扫描锚点未命中（判据已变，负控制需同步）'
        broken = src.replace(
            anchor,
            '        for d in list(dirnames):\n            if False:')
        assert broken != src, '负控制未生效'
        broken_eval = tmp_path / 'broken_eval.py'
        broken_eval.write_text(broken, encoding='utf-8')

        expert = tmp_path / 'expert'
        expert.mkdir()
        _make_legacy(expert)

        # 在坏版本上跑同一探针
        tmp = Path(tempfile.mkdtemp(prefix='f35a_negctl_'))
        try:
            body = _extract_f35a(broken).replace(
                'if False:', 'if False:  # 负控制：目录扫描已摘除')
            prog = ("import os\nfrom pathlib import Path\n"
                    f"expert_dir = {str(expert)!r}\n"
                    f"def run():\n{body}\n"
                    "ok, detail = run()\n"
                    "print(('PASS' if ok else 'FAIL'), detail)\n")
            probe = tmp / 'probe.py'
            probe.write_text(prog, encoding='utf-8')
            r = subprocess.run([sys.executable, str(probe)],
                               capture_output=True, text=True, timeout=60)
            lines = ((r.stdout or '') + (r.stderr or '')).strip().splitlines()
            assert lines, f'探针未产出：{(r.stdout or "")}{(r.stderr or "")}'
            assert lines[-1].startswith('PASS'), (
                f'摘掉目录扫描后仍应漏放（暴露为 PASS），实际={lines[-1]}')
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
