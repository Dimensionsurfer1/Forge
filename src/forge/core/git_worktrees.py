"""Create and validate isolated Git worktrees for workflow runs."""

import re
import subprocess
from pathlib import Path

from forge.core.workspace import ProjectWorkspace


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

    def resolve(
        self,
        project_id: str,
        workflow_id: str,
        recorded_path: str | Path | None = None,
    ) -> Path:
        """Resolve a persisted run path and confirm it is its expected worktree."""
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", project_id):
            raise GitWorktreeError("Invalid project ID for worktree.")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", workflow_id):
            raise GitWorktreeError("Invalid workflow ID for worktree.")

        expected = (self.worktrees_root / project_id / workflow_id).resolve()
        if not expected.is_relative_to(self.worktrees_root):
            raise GitWorktreeError("Workflow worktree destination escapes its root.")
        try:
            target = (
                Path(recorded_path).resolve(strict=True)
                if recorded_path
                else expected
            )
        except OSError as error:
            raise GitWorktreeError("Workflow worktree is unavailable.") from error
        if target != expected or not target.is_dir():
            raise GitWorktreeError("Workflow worktree path is invalid.")
        top_level = Path(
            self._git("rev-parse", "--show-toplevel", cwd=target)
        ).resolve()
        if top_level != target:
            raise GitWorktreeError("Workflow path is not the expected Git worktree.")
        branch = self._git("branch", "--show-current", cwd=target)
        if branch != f"forge/workflow-{workflow_id}":
            raise GitWorktreeError("Workflow worktree is on an unexpected branch.")
        return target

    def workspace(
        self,
        project_id: str,
        workflow_id: str,
        recorded_path: str | Path | None = None,
    ) -> ProjectWorkspace:
        root = self.resolve(project_id, workflow_id, recorded_path)
        return ProjectWorkspace(
            projects_root=root.parent,
            project_id=project_id,
            workspace_path=root,
        )

    def diff(
        self,
        project_id: str,
        workflow_id: str,
        recorded_path: str | Path | None = None,
    ) -> str:
        root = self.resolve(project_id, workflow_id, recorded_path)
        return self._git("diff", "--no-ext-diff", "--no-color", "HEAD", "--", cwd=root)

    def include_in_diff(
        self,
        project_id: str,
        workflow_id: str,
        paths: list[str],
        recorded_path: str | Path | None = None,
    ) -> None:
        """Make newly created approved files visible in `git diff` without staging content."""
        root = self.resolve(project_id, workflow_id, recorded_path)
        if paths:
            self._git("add", "--intent-to-add", "--", *paths, cwd=root)
