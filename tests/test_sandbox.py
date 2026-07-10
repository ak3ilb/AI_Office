"""Sandbox boundary + protected-path tests."""

from __future__ import annotations

import pytest

from ai_community.errors import SandboxError
from ai_community.tools.sandbox import Sandbox


@pytest.fixture()
def sandbox(temp_project):
    return Sandbox(
        workspace=temp_project / "workspace",
        protected_paths=[".git", "config", "pyproject.toml"],
        max_bytes=1_000_000,
        project_root=temp_project,
    )


def test_resolve_inside_workspace(sandbox):
    p = sandbox.resolve("sub/file.txt")
    assert str(p).endswith("workspace/sub/file.txt")


def test_escape_is_blocked(sandbox):
    with pytest.raises(SandboxError):
        sandbox.resolve("../secrets.txt")


def test_absolute_escape_blocked(sandbox):
    with pytest.raises(SandboxError):
        sandbox.resolve("/etc/passwd")


def test_write_and_read(sandbox):
    sandbox.write("hello.txt", "hi")
    assert sandbox.read("hello.txt") == "hi"


def test_secret_read_redacted(sandbox):
    sandbox.write(".env", "SECRET=1")  # write is allowed for non-protected names
    # reading a secret name returns a redacted stub
    assert "REDACTED" in sandbox.read(".env")


def test_delete_missing_raises(sandbox):
    with pytest.raises(SandboxError):
        sandbox.delete("nope.txt")
