#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_gate_produce.py 门禁 3.3（角色团声明完整）测试（正向 + 负向双向）

判据 SSOT：skills/textbook-pipeline-workflow/SKILL.md:503 + references/role-assembly.md §5/§7

纪律（PK-TEST-01）：每个负向用例**断言命中的判据 ID 与 detail 关键词**，不只看退出码
——只断言退出码的用例，在「判据 A 失效但判据 B 恰好也红」时照样绿，等于没有牙齿。

注：本环境 pytest 自带 tmp_path 被沙箱 broker 拦截，故自建临时目录（os.makedirs 可用）；
产物落 /tmp 而非仓库内，避免被「学科中立 / 静态契约」等扫描类门禁扫到而误报。
"""
from __future__ import annotations
import os
import subprocess
import sys
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "check_gate_produce.py"
_BASE = Path("/tmp/stt_test_gate_produce")

# 让「直接 import check()」与 CLI 两条路径都能测（与 test_check_gate_retrieval 同风格，
# 但本文件额外直测 API 契约：criteria 条数 / id 集合 / detail 文本）
sys.path.insert(0, str(REPO / "scripts"))
import check_gate_produce as CGP  # noqa: E402

# ── 夹具：合法声明（2–3 角色齐全，覆盖固定三视角）────────────────────────
GOOD = """---
教材名: 测试教材
章节号: ch01
角色团:
  - role_id: poultry-pathologist-vet
    role_name: 禽病学领域专家
    examines: [术语精确性, 因果链完整性, 鉴别点充分性]
  - role_id: textbook-senior-editor
    role_name: 教材资深编辑
    examines: [术语一致性, 引用格式]
  - role_id: vocational-edu-adapter
    role_name: 学段适配（按 audience 档）
    examines: [学段可消化性]
---

# 第1章 测试章节

正文内容。
"""


def _setup() -> Path:
    """建一个独立临时目录（避免跨用例互相污染）。"""
    n = len(os.listdir(_BASE)) if _BASE.exists() else 0
    d = _BASE / f"run_{os.getpid()}_{n}"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


def _write(text: str, base: Path, name: str = "draft.md") -> Path:
    p = base / name
    p.write_text(text, encoding="utf-8")
    return p


def _cli(p: Path, extra: list[str] | None = None) -> subprocess.CompletedProcess:
    """跑 CLI（子进程路径：验证 main() 的退出码 / stderr 诊断 / 输出格式）。"""
    cmd = [sys.executable, str(SCRIPT), "--draft", str(p)]
    if extra:
        cmd += extra
    return subprocess.run(cmd, capture_output=True, text=True)


def _out(r: subprocess.CompletedProcess) -> str:
    """CLI 文本输出（stdout + stderr 合一，便于统一断言）。"""
    return r.stdout + r.stderr


def _crit(rep: dict, cid: str) -> dict:
    """从 check() 返回里取某条判据（断言 detail 用）。"""
    for c in rep["criteria"]:
        if c["id"] == cid:
            return c
    raise AssertionError(f"判据 {cid} 不存在，实得 {[c['id'] for c in rep['criteria']]}")


# ══════════════════════════════════════════════════════════════════════
# 正向
# ══════════════════════════════════════════════════════════════════════

def test_valid_roles_pass():
    """合法声明（3 角色齐全）⇒ exit 0 且五条判据全 PASS。"""
    b = _setup()
    p = _write(GOOD, b)

    r = _cli(p)
    assert r.returncode == 0, _out(r)
    for cid in ("G3.3a", "G3.3b", "G3.3c", "G3.3d", "G3.3e"):
        assert f"[PASS] {cid}" in r.stdout, f"{cid} 未 PASS：{r.stdout}"
    assert "结论：全部通过" in r.stdout

    rep = CGP.check(str(p))
    assert rep["ok"] is True and rep["exit"] == 0
    assert [c["id"] for c in rep["criteria"]] == [
        "G3.3a", "G3.3b", "G3.3c", "G3.3d", "G3.3e"]
    assert "3 个角色" in _crit(rep, "G3.3a")["detail"]


def test_single_examines_item_passes():
    """★口径守护（防误伤）：每角色只声明 1 项 examines 也**必须 PASS**。

    role-assembly.md:54（§5 第 5 条）明确「声明 3 项但未覆盖 4 标准维不构成 FAIL」，
    且「≥3 项否则 blocking」已被废止。若后人按「≥3 项」加判据，本用例立红。
    """
    b = _setup()
    p = _write("""---
角色团:
  - role_id: textbook-senior-editor
    role_name: 教材资深编辑
    examines: [术语一致性]
---

正文
""", b)

    r = _cli(p)
    assert r.returncode == 0, f"1 项 examines 被误判 FAIL（口径回退到已废止的「≥3 项」）：{_out(r)}"
    rep = CGP.check(str(p))
    assert rep["exit"] == 0
    assert _crit(rep, "G3.3d")["pass"] is True


def test_json_output_shape():
    """--json 输出可解析且含五条判据（汇总层 stt.py 依赖结构化输出）。"""
    import json
    b = _setup()
    p = _write(GOOD, b)
    r = _cli(p, ["--json"])
    assert r.returncode == 0, _out(r)
    rep = json.loads(r.stdout)
    assert rep["ok"] is True and rep["total"] == 5
    assert {c["id"] for c in rep["criteria"]} == {
        "G3.3a", "G3.3b", "G3.3c", "G3.3d", "G3.3e"}


# ══════════════════════════════════════════════════════════════════════
# G3.3a：frontmatter 含 `角色团:` 且非空
# ══════════════════════════════════════════════════════════════════════

def test_no_frontmatter_fails_a():
    """无 frontmatter ⇒ exit 1 + G3.3a FAIL（内容不合规，不是判据失效）。"""
    b = _setup()
    p = _write("# 纯正文\n\n没有 frontmatter 的 draft。\n", b)

    r = _cli(p)
    assert r.returncode == 1, f"无 frontmatter 未判 FAIL（或误判为 exit 2）：{_out(r)}"
    assert "[FAIL] G3.3a" in r.stdout
    rep = CGP.check(str(p))
    assert "frontmatter" in _crit(rep, "G3.3a")["detail"]
    # b–e 不得被记成 PASS（否则是「判据没跑却绿灯」的假绿）
    for cid in ("G3.3b", "G3.3c", "G3.3d", "G3.3e"):
        assert _crit(rep, cid)["pass"] is False, f"{cid} 在无 frontmatter 时被判 PASS"
        assert "判据不成立" in _crit(rep, cid)["detail"]


def test_frontmatter_without_roles_key_fails_a():
    """有 frontmatter 但无 `角色团:` ⇒ exit 1 + G3.3a FAIL。"""
    b = _setup()
    p = _write("""---
教材名: 测试教材
章节号: ch01
---

正文
""", b)

    r = _cli(p)
    assert r.returncode == 1, _out(r)
    assert "[FAIL] G3.3a" in r.stdout
    detail = _crit(CGP.check(str(p)), "G3.3a")["detail"]
    assert "角色团" in detail and "缺" in detail, detail


def test_empty_roles_list_fails_a():
    """`角色团: []` ⇒ exit 1 + G3.3a FAIL（空列表）。"""
    b = _setup()
    p = _write("""---
角色团: []
---

正文
""", b)

    r = _cli(p)
    assert r.returncode == 1, _out(r)
    assert "[FAIL] G3.3a" in r.stdout
    detail = _crit(CGP.check(str(p)), "G3.3a")["detail"]
    assert "空列表" in detail, detail


def test_roles_not_list_fails_a():
    """`角色团:` 写成映射（非列表）⇒ exit 1 + G3.3a FAIL（结构不合规）。"""
    b = _setup()
    p = _write("""---
角色团:
  role_id: textbook-senior-editor
  role_name: 教材资深编辑
---

正文
""", b)

    rep = CGP.check(str(p))
    assert rep["exit"] == 1
    detail = _crit(rep, "G3.3a")["detail"]
    assert "列表" in detail and "dict" in detail, detail


# ══════════════════════════════════════════════════════════════════════
# G3.3b：role_id 存在且 kebab-case
# ══════════════════════════════════════════════════════════════════════

def test_missing_role_id_fails_b():
    """某角色缺 role_id ⇒ exit 1 + G3.3b FAIL。"""
    b = _setup()
    p = _write("""---
角色团:
  - role_id: textbook-senior-editor
    role_name: 教材资深编辑
    examines: [术语一致性]
  - role_name: 学段适配
    examines: [学段可消化性]
---

正文
""", b)

    r = _cli(p)
    assert r.returncode == 1, _out(r)
    assert "[FAIL] G3.3b" in r.stdout
    detail = _crit(CGP.check(str(p)), "G3.3b")["detail"]
    assert "缺 role_id" in detail, detail
    assert "第 2 项" in detail, f"detail 未点名出错角色：{detail}"


def test_non_kebab_role_id_fails_b():
    """`role_id: "Textbook Editor"`（空格 + 大写）⇒ exit 1 + G3.3b FAIL。"""
    b = _setup()
    p = _write("""---
角色团:
  - role_id: "Textbook Editor"
    role_name: 教材资深编辑
    examines: [术语一致性]
---

正文
""", b)

    r = _cli(p)
    assert r.returncode == 1, _out(r)
    assert "[FAIL] G3.3b" in r.stdout
    detail = _crit(CGP.check(str(p)), "G3.3b")["detail"]
    assert "非 kebab-case" in detail, detail


def test_underscore_role_id_fails_b():
    """`role_id: domain_expert`（下划线，§4 明令禁止）⇒ exit 1 + G3.3b FAIL。"""
    b = _setup()
    p = _write("""---
角色团:
  - role_id: domain_expert
    role_name: 领域专家
    examines: [术语精确性]
---

正文
""", b)

    rep = CGP.check(str(p))
    assert rep["exit"] == 1
    assert "非 kebab-case" in _crit(rep, "G3.3b")["detail"]


def test_non_string_role_id_fails_b():
    """`role_id: 123`（YAML 解析成整数）⇒ exit 1 + G3.3b FAIL。

    守护点：类型不符与「缺键」「格式不符」是三种不同返修动作，detail 须能区分
    ——否则返修者拿到笼统提示还得自己猜（detail 精度是判据可用性的一部分）。
    """
    b = _setup()
    p = _write("""---
角色团:
  - role_id: 123
    role_name: 教材资深编辑
    examines: [术语一致性]
---

正文
""", b)

    rep = CGP.check(str(p))
    assert rep["exit"] == 1
    detail = _crit(rep, "G3.3b")["detail"]
    assert "须为字符串" in detail, detail


# ══════════════════════════════════════════════════════════════════════
# G3.3c：role_name 存在且非空
# ══════════════════════════════════════════════════════════════════════

def test_missing_role_name_fails_c():
    """role_name 缺失 ⇒ exit 1 + G3.3c FAIL。"""
    b = _setup()
    p = _write("""---
角色团:
  - role_id: textbook-senior-editor
    examines: [术语一致性]
---

正文
""", b)

    r = _cli(p)
    assert r.returncode == 1, _out(r)
    assert "[FAIL] G3.3c" in r.stdout
    assert "role_name" in _crit(CGP.check(str(p)), "G3.3c")["detail"]


def test_empty_role_name_fails_c():
    """role_name 为空串 ⇒ exit 1 + G3.3c FAIL（空串不算「有名字」）。"""
    b = _setup()
    p = _write("""---
角色团:
  - role_id: textbook-senior-editor
    role_name: ""
    examines: [术语一致性]
---

正文
""", b)

    rep = CGP.check(str(p))
    assert rep["exit"] == 1
    assert _crit(rep, "G3.3c")["pass"] is False
    assert "role_name" in _crit(rep, "G3.3c")["detail"]


# ══════════════════════════════════════════════════════════════════════
# G3.3d：examines 存在且 ≥1 项
# ══════════════════════════════════════════════════════════════════════

def test_empty_examines_fails_d():
    """`examines: []` ⇒ exit 1 + G3.3d FAIL（§5 第 5 条：全空 = 无效声明 → blocking）。"""
    b = _setup()
    p = _write("""---
角色团:
  - role_id: textbook-senior-editor
    role_name: 教材资深编辑
    examines: []
---

正文
""", b)

    r = _cli(p)
    assert r.returncode == 1, _out(r)
    assert "[FAIL] G3.3d" in r.stdout
    detail = _crit(CGP.check(str(p)), "G3.3d")["detail"]
    assert "空列表" in detail and "无效声明" in detail, detail
    # 元素级判据（G3.3e）不应因「整项缺失」而误报（两条判据职责须分得开）
    assert _crit(CGP.check(str(p)), "G3.3e")["pass"] is True


def test_missing_examines_fails_d():
    """某角色缺 examines 键 ⇒ exit 1 + G3.3d FAIL。"""
    b = _setup()
    p = _write("""---
角色团:
  - role_id: textbook-senior-editor
    role_name: 教材资深编辑
---

正文
""", b)

    rep = CGP.check(str(p))
    assert rep["exit"] == 1
    assert "缺 examines" in _crit(rep, "G3.3d")["detail"]


# ══════════════════════════════════════════════════════════════════════
# G3.3e：examines 元素均非空字符串（防「项数够但内容空」蒙混）
# ══════════════════════════════════════════════════════════════════════

def test_blank_examines_element_fails_e():
    """`examines: [""]` ⇒ exit 1 + G3.3e FAIL（项数 1 ≥1，但元素是空串）。"""
    b = _setup()
    p = _write("""---
角色团:
  - role_id: textbook-senior-editor
    role_name: 教材资深编辑
    examines: [""]
---

正文
""", b)

    r = _cli(p)
    assert r.returncode == 1, _out(r)
    assert "[FAIL] G3.3e" in r.stdout
    rep = CGP.check(str(p))
    detail = _crit(rep, "G3.3e")["detail"]
    assert "空白" in detail or "非字符串" in detail, detail
    # 项数判据仍应 PASS（区分「项数不足」与「元素为空」两种返修动作）
    assert _crit(rep, "G3.3d")["pass"] is True


def test_null_examines_element_fails_e():
    """`examines: [null]` ⇒ exit 1 + G3.3e FAIL（null 不是可观察维度）。"""
    b = _setup()
    p = _write("""---
角色团:
  - role_id: textbook-senior-editor
    role_name: 教材资深编辑
    examines: [null]
---

正文
""", b)

    rep = CGP.check(str(p))
    assert rep["exit"] == 1
    assert _crit(rep, "G3.3e")["pass"] is False


# ══════════════════════════════════════════════════════════════════════
# 输入缺失 / 判据失效 ⇒ exit 2
# ══════════════════════════════════════════════════════════════════════

def test_missing_file_exit_2():
    """文件不存在 ⇒ exit 2 + 显式诊断；不得伪装成「0 项未通过」。"""
    b = _setup()
    r = _cli(b / "nope.md")
    assert r.returncode == 2, _out(r)
    assert "不存在" in _out(r), _out(r)
    assert "全部通过" not in r.stdout, "输入缺失却被文字伪装成全过（静默吞错）"
    assert "结论" not in r.stdout


def test_malformed_yaml_exit_2():
    """YAML 畸形（`角色团: [unclosed`）⇒ exit 2（判据未执行，不判 PASS 也不判 FAIL）。"""
    b = _setup()
    p = _write("""---
角色团: [unclosed
---

正文
""", b)

    r = _cli(p)
    assert r.returncode == 2, f"YAML 畸形未转 exit 2（既不能判 PASS 也不能判 FAIL）：{_out(r)}"
    assert "YAML 解析失败" in _out(r), _out(r)
    assert "全部通过" not in r.stdout


def test_pyyaml_missing_exit_2():
    """PyYAML 不可用 ⇒ exit 2 且报「判据未执行」，**禁止静默跳过判据**。

    模拟方式：在 PYTHONPATH 前置一个 `yaml.py` 桩，import 时抛 ImportError
    （等价于环境里没装 PyYAML）。若脚本把 ImportError 吞掉当成「无 YAML 判据」，
    本用例会看到 exit 0 / 「全部通过」而失败。
    """
    b = _setup()
    stub_dir = b / "stub"
    os.makedirs(stub_dir, exist_ok=True)
    (stub_dir / "yaml.py").write_text(
        'raise ImportError("PyYAML 被测试桩移除")\n', encoding="utf-8")
    p = _write(GOOD, b)

    env = dict(os.environ)
    env["PYTHONPATH"] = str(stub_dir) + os.pathsep + env.get("PYTHONPATH", "")
    r = subprocess.run([sys.executable, str(SCRIPT), "--draft", str(p)],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 2, f"PyYAML 缺失被静默放行（假绿）：rc={r.returncode}\n{_out(r)}"
    assert "PyYAML 不可用" in _out(r), _out(r)
    assert "判据未执行" in _out(r), _out(r)
    assert "全部通过" not in r.stdout


def test_empty_frontmatter_fails_a():
    """空 frontmatter（`---` 紧跟 `---`）⇒ 无 `角色团:` ⇒ exit 1 + G3.3a FAIL。"""
    b = _setup()
    p = _write("""---

---

正文
""", b)

    rep = CGP.check(str(p))
    assert rep["exit"] == 1
    assert _crit(rep, "G3.3a")["pass"] is False
    assert "角色团" in _crit(rep, "G3.3a")["detail"]
