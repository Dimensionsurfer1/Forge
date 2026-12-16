"""Create and validate isolated Git worktrees for workflow runs."""

import re
import subprocess
from pathlib import Path


class GitWorktreeError(ValueError):
    """Raised when a workflow cannot safely use a Git worktree."""


class GitWorktreeManager:
    def __init__(self, worktrees_root: str | Path):
        self.worktrees_root = Path(worktrees_root).resolve()
        self.worktrees_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _git(*args: str, cwd: Path | None = None) -> str:
        command = ["git"]
        if cwd is not None:
            command.extend(["-C", str(cwd)])
        command.extend(args)
        try:
            result = subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            )
        except (
            OSError,
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
        ) as error:
            detail = getattr(error, "stderr", "")
            if isinstance(detail, bytes):
                detail = detail.decode(errors="replace")
            raise GitWorktreeError(
                f"Git worktree operation failed: {str(detail).strip() or error}"
            ) from error
        return result.stdout.strip()

    def create(
        self,
        project_root: str | Path,
        project_id: str,
        workflow_id: str,
    ) -> Path:
        source = Path(project_root).resolve(strict=True)
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", project_id):
            raise GitWorktreeError("Invalid project ID for worktree.")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", workflow_id):
            raise GitWorktreeError("Invalid workflow ID for worktree.")

        top_level = Path(
            self._git("rev-parse", "--show-toplevel", cwd=source)
        ).resolve()
        if top_level != source:
            raise GitWorktreeError("Managed project must be a Git repository root.")

        destination = (self.worktrees_root / project_id / workflow_id).resolve()
        if not destination.is_relative_to(self.worktrees_root):
            raise GitWorktreeError("Worktree destination escapes its configured root.")
        if destination.exists():
            raise GitWorktreeError("A worktree already exists for this workflow.")
        destination.parent.mkdir(parents=True, exist_ok=True)

        branch = f"forge/workflow-{workflow_id}"
        self._git(
            "worktree", "add", "-b", branch, str(destination), "HEAD",
            cwd=source,
        )
        return destination
