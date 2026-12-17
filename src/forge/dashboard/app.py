
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal
import uuid

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from forge.core.approvals import ApprovalRequest, ApprovalStore
from forge.core.config import load_forge_config
from forge.core.git_worktrees import GitWorktreeManager
from forge.core.workspace import ProjectWorkspace
from forge.core.workflow_runs import WorkflowRun, WorkflowRunStore

from fastapi.middleware.cors import CORSMiddleware

class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]


class WorkflowSubmission(BaseModel):
    project_id: str
    task_request: str


def _run_workflow(
    workflow,
    store: WorkflowRunStore,
    workflow_id: str,
    body: WorkflowSubmission,
    workspace_resolver,
    worktree_manager: GitWorktreeManager | None,
) -> None:
    from forge.core.state import create_workflow_state

    store.update(workflow_id, "running")
    workspace_root = None
    if worktree_manager is not None:
        try:
            source_workspace = workspace_resolver(body.project_id)
            workspace_root = worktree_manager.create(
                source_workspace.root, body.project_id, workflow_id
            )
            store.update(
                workflow_id,
                "running",
                worktree_path=str(workspace_root),
                events=[f"Created isolated Git worktree at {workspace_root}."]
            )
        except Exception as error:
            store.update(
                workflow_id,
                "failed",
                errors=[f"{type(error).__name__}: {error}"],
            )
            return

    state = create_workflow_state(
        project_id=body.project_id,
        workflow_id=workflow_id,
        task_request=body.task_request,
        workspace_root=str(workspace_root) if workspace_root else None,
    )
    try:
        result = workflow.invoke(state)
        status = result.get("status", "completed")
        if status not in {"completed", "awaiting_approval", "failed"}:
            status = "completed"
        store.update(
            workflow_id,
            status,
            tasks=result.get("tasks", []),
            execution_results=result.get("execution_results", []),
            approval_ids=result.get("approval_ids", []),
            events=result.get("events", []),
            errors=result.get("errors", []),
        )
    except Exception as error:
        store.update(
            workflow_id,
            "failed",
            errors=[f"{type(error).__name__}: {error}"],
        )


def create_app(
    approval_store: ApprovalStore,
    workspace_resolver: Callable[[str], ProjectWorkspace],
    workflow=None,
    workflow_store: WorkflowRunStore | None = None,
    worktree_manager: GitWorktreeManager | None = None,
) -> FastAPI:
    app = FastAPI(
        title="Forge API",
        version="0.1.0",
        description="Forge approval management API",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    active_workflow_store = workflow_store or WorkflowRunStore(
        approval_store.db_path.with_name("forge.db")
    )
    active_workflow_store.fail_interrupted()
    workflow_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="forge-workflow")
    app.state.workflow_executor = workflow_executor

    @app.on_event("shutdown")
    def shutdown_workflow_executor():
        workflow_executor.shutdown(wait=False, cancel_futures=False)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/workflows", status_code=202, response_model=WorkflowRun)
    def submit_workflow(body: WorkflowSubmission):
        if workflow is None:
            raise HTTPException(503, "Workflow execution is not configured.")
        if not body.project_id.strip() or not body.task_request.strip():
            raise HTTPException(422, "Project ID and task request are required.")
        try:
            workspace_resolver(body.project_id)
            workflow_id = str(uuid.uuid4())
            run = active_workflow_store.create(
                workflow_id, body.project_id, body.task_request
            )
            workflow_executor.submit(
                _run_workflow,
                workflow,
                active_workflow_store,
                workflow_id,
                body,
                workspace_resolver,
                worktree_manager,
            )
            return run
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/workflows", response_model=list[WorkflowRun])
    def list_workflows(limit: int = Query(default=50, ge=1, le=200)):
        return active_workflow_store.list(limit)

    @app.get("/workflows/{workflow_id}", response_model=WorkflowRun)
    def get_workflow(workflow_id: str):
        run = active_workflow_store.get(workflow_id)
        if run is None:
            raise HTTPException(404, "Workflow run not found.")
        return run

    @app.get("/workflows/{workflow_id}/diff")
    def get_workflow_diff(workflow_id: str):
        run = active_workflow_store.get(workflow_id)
        if run is None:
            raise HTTPException(404, "Workflow run not found.")
        if worktree_manager is None or run.worktree_path is None:
            raise HTTPException(409, "This workflow has no Git worktree.")
        try:
            return {
                "workflow_id": workflow_id,
                "diff": worktree_manager.diff(
                    run.project_id, workflow_id, run.worktree_path
                ),
            }
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get("/approvals", response_model=list[ApprovalRequest])
    def list_approvals(project_id: str | None = Query(default=None)):
        return approval_store.list_pending(project_id)

    @app.get("/approvals/{approval_id}", response_model=ApprovalRequest)
    def get_approval(approval_id: str):
        request = approval_store.get(approval_id)

        if request is None:
            raise HTTPException(404, "Approval request not found.")

        return request

    @app.post(
        "/approvals/{approval_id}/decision",
        response_model=ApprovalRequest,
    )
    def decide_approval(approval_id: str, body: ApprovalDecision):
        if approval_store.get(approval_id) is None:
            raise HTTPException(404, "Approval request not found.")

        try:
            return approval_store.decide(approval_id, body.decision)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/approvals/{approval_id}/apply",
              response_model=ApprovalRequest)
    def apply_approval(approval_id: str):
        request = approval_store.get(approval_id)

        if request is None:
            raise HTTPException(404, "Approval request not found.")

        try:
            if request.workflow_id:
                run = active_workflow_store.get(request.workflow_id)
                if run is None or run.project_id != request.project_id:
                    raise ValueError("Approval workflow could not be verified.")
                if worktree_manager is None or run.worktree_path is None:
                    raise ValueError("Approval workflow has no available worktree.")
                workspace = worktree_manager.workspace(
                    request.project_id,
                    request.workflow_id,
                    run.worktree_path,
                )
                applied = approval_store.apply_approved(approval_id, workspace)
                worktree_manager.include_in_diff(
                    request.project_id,
                    request.workflow_id,
                    [change.path for change in request.changes],
                    run.worktree_path,
                )
                active_workflow_store.update(
                    run.workflow_id,
                    run.status,
                    events=[
                        *run.events,
                        f"Applied approved proposal {approval_id} to the workflow worktree.",
                    ],
                )
                return applied

            workspace = workspace_resolver(request.project_id)
            return approval_store.apply_approved(approval_id, workspace)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    return app


def create_configured_app() -> FastAPI:
    """Build the API using Forge's configured storage and projects."""

    config = load_forge_config()
    storage = config["storage"]

    approval_store = ApprovalStore(storage["database"])
    workflow_store = WorkflowRunStore(storage["database"])
    projects_root = Path(storage["projects"])

    from forge.orchestrator.workflow import build_workflow

    workflow = build_workflow(
        projects_root=projects_root,
        approval_store=approval_store,
    )

    worktrees_root = Path(storage.get("worktrees", "runtime/worktrees"))
    if not worktrees_root.is_absolute():
        worktrees_root = Path(__file__).resolve().parents[3] / worktrees_root
    worktree_manager = GitWorktreeManager(worktrees_root)

    def resolve_workspace(project_id: str) -> ProjectWorkspace:
        return ProjectWorkspace(
            projects_root=projects_root,
            project_id=project_id,
        )

    return create_app(
        approval_store, resolve_workspace, workflow, workflow_store,
        worktree_manager,
    )
