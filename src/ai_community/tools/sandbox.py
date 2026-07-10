"""Filesystem sandbox.

Every file path an agent touches is resolved through here. It guarantees:
- paths stay inside the workspace (no ``..`` escapes, no absolute escapes),
- protected paths cannot be deleted/overwritten,
- files above a size limit are refused,
- obvious secret files are not readable in cleartext.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from ..errors import SandboxError

_SECRET_NAMES = {".env", "credentials.json", "id_rsa", ".netrc"}
_SECRET_SUFFIXES = {".pem", ".key"}


class Sandbox:
    def __init__(
        self,
        workspace: Path,
        protected_paths: List[str],
        max_bytes: int = 2_000_000,
        project_root: Path = None,  # type: ignore[assignment]
    ) -> None:
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_bytes
        self.project_root = Path(project_root).resolve() if project_root else self.workspace.parent
        # Protected paths are resolved relative to project root.
        self.protected = [
            (self.project_root / p).resolve() for p in protected_paths
        ]

    def resolve(self, path: str) -> Path:
        """Resolve a user-supplied path to an absolute path inside the workspace."""
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.workspace / candidate
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.workspace)
        except ValueError as exc:
            raise SandboxError(
                f"Path escapes workspace boundary: {path} -> {resolved} "
                f"(workspace: {self.workspace})"
            ) from exc
        return resolved

    def _is_protected(self, resolved: Path) -> bool:
        for prot in self.protected:
            if resolved == prot:
                return True
            try:
                resolved.relative_to(prot)
                return True
            except ValueError:
                continue
        return False

    @staticmethod
    def _is_secret(resolved: Path) -> bool:
        if resolved.name in _SECRET_NAMES:
            return True
        return resolved.suffix in _SECRET_SUFFIXES

    def exists(self, path: str) -> bool:
        return self.resolve(path).exists()

    def read(self, path: str) -> str:
        resolved = self.resolve(path)
        if not resolved.exists():
            raise SandboxError(f"File does not exist: {path}")
        if not resolved.is_file():
            raise SandboxError(f"Not a file: {path}")
        if self._is_secret(resolved):
            return "[REDACTED: refusing to read a secret file]"
        size = resolved.stat().st_size
        if size > self.max_bytes:
            raise SandboxError(
                f"File too large ({size} bytes > {self.max_bytes}): {path}"
            )
        return resolved.read_text(encoding="utf-8", errors="replace")

    def write(self, path: str, contents: str) -> Path:
        resolved = self.resolve(path)
        if self._is_protected(resolved):
            raise SandboxError(f"Refusing to write protected path: {path}")
        if len(contents.encode("utf-8")) > self.max_bytes:
            raise SandboxError(f"Refusing to write file above size limit: {path}")
        resolved.parent.mkdir(parents=True, exist_ok=True)
        resolved.write_text(contents, encoding="utf-8")
        return resolved

    def delete(self, path: str) -> Path:
        resolved = self.resolve(path)
        if self._is_protected(resolved):
            raise SandboxError(f"Refusing to delete protected path: {path}")
        if not resolved.exists():
            raise SandboxError(f"Cannot delete, does not exist: {path}")
        if resolved.is_dir():
            raise SandboxError(f"Refusing to delete a directory: {path}")
        resolved.unlink()
        return resolved

    def rel(self, resolved: Path) -> str:
        """Return a workspace-relative path string for display/state."""
        try:
            return str(resolved.relative_to(self.workspace))
        except ValueError:
            return str(resolved)
