"""SQLite persistence for submitted workflow runs."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


WorkflowStatus = Literal[
    "queued", "running", "completed", "awaiting_approval", "failed"
]


class WorkflowRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workflow_id: str
    project_id: str
    task_request: str
    status: WorkflowStatus
    worktree_path: str | None = None
    created_at: str
    updated_at: str
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    execution_results: list[dict[str, Any]] = Field(default_factory=list)
    approval_ids: list[str] = Field(default_factory=list)
    events: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class WorkflowRunStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS forge_workflow_runs (
                    workflow_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    task_request TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
            """)

    def _connect(self):
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def create(self, workflow_id: str, project_id: str, task_request: str) -> WorkflowRun:
        now = datetime.now(timezone.utc).isoformat()
        run = WorkflowRun(
            workflow_id=workflow_id,
            project_id=project_id,
            task_request=task_request,
            status="queued",
            created_at=now,
            updated_at=now,
        )
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO forge_workflow_runs VALUES (?, ?, ?, ?, ?, ?, ?)",
                (workflow_id, project_id, task_request, "queued", now, now, run.model_dump_json()),
            )
        return run

    def get(self, workflow_id: str) -> WorkflowRun | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM forge_workflow_runs WHERE workflow_id = ?",
                (workflow_id,),
            ).fetchone()
        if row is None:
            return None
        return WorkflowRun.model_validate_json(row["payload_json"])

    def update(self, workflow_id: str, status: WorkflowStatus, **payload) -> WorkflowRun:
        current = self.get(workflow_id)
        if current is None:
            raise KeyError(f"Workflow run not found: {workflow_id}")
        updated = current.model_copy(update={**payload, "status": status, "updated_at": datetime.now(timezone.utc).isoformat()})
        with self._connect() as connection:
            connection.execute(
                "UPDATE forge_workflow_runs SET status = ?, updated_at = ?, payload_json = ? WHERE workflow_id = ?",
                (updated.status, updated.updated_at, updated.model_dump_json(), workflow_id),
            )
        return updated

    def list(self, limit: int = 50) -> list[WorkflowRun]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload_json FROM forge_workflow_runs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [WorkflowRun.model_validate_json(row["payload_json"]) for row in rows]

    def fail_interrupted(self) -> int:
        """Mark work left in flight by a prior process as interrupted."""
        interrupted = 0
        for run in self.list(limit=10000):
            if run.status not in {"queued", "running"}:
                continue
            self.update(
                run.workflow_id,
                "failed",
                errors=["Workflow process stopped before completion."],
            )
            interrupted += 1
        return interrupted
