"""Tool behavior tests: search, shell allowlist, audit trail."""

from __future__ import annotations

import pytest

from ai_community.errors import ToolError
from ai_community.hooks import gateguard


def test_glob_and_grep(office):
    tb = office.toolbox("developer")
    gateguard.submit_facts(tb.ctx, importers="n", affected_apis="n", user_instruction="add greet")
    tb.call("write_file", path="mod.py", contents="def greet():\n    return 'hi'\n")

    reader = office.toolbox("architect")
    files = reader.call("glob", pattern="*.py")
    assert "mod.py" in files

    hits = reader.call("grep", pattern="def greet")
    assert any(h["file"] == "mod.py" for h in hits)


def test_shell_allowlist_blocks_unknown(office):
    tb = office.toolbox("qa")
    with pytest.raises(ToolError):
        tb.call("run_shell", command="curl http://example.com")


def test_shell_runs_allowed_command(office):
    tb = office.toolbox("qa")
    result = tb.call("run_shell", command="echo hello")
    assert result["exit_code"] == 0
    assert "hello" in result["stdout"]


def test_write_file_rejects_existing(office):
    tb = office.toolbox("developer")
    gateguard.submit_facts(tb.ctx, importers="n", affected_apis="n", user_instruction="x")
    tb.call("write_file", path="once.py", contents="a = 1\n")
    with pytest.raises(ToolError):
        tb.call("write_file", path="once.py", contents="a = 2\n")


def test_audit_trail_records_ops(office):
    tb = office.toolbox("developer")
    gateguard.submit_facts(tb.ctx, importers="n", affected_apis="n", user_instruction="x")
    tb.call("write_file", path="tracked.py", contents="a = 1\n")
    entries = office.store.get_audit(office.state.task_id)
    ops = {e.operation for e in entries}
    assert "write" in ops
