# Forge

Forge is a local AI software engineering platform. Its current backend can plan a request, schedule dependency-safe tasks, run configured specialist agents, and place proposed file changes in a human approval queue. Agents return proposals; the approval service is the only path that writes changes to managed project workspaces.

## Current capabilities

- FastAPI dashboard API with health, approval review, decision, and apply endpoints.
- SQLite-backed approval records with `pending → approved/rejected → applied` transitions.
- Workspace path validation and all-change preflight checks before applying a proposal batch.
- LangGraph workflow that asks the Planner for a validated task plan, batches dependencies, runs specialist handlers concurrently within the configured limit, and queues successful file proposals.
- React dashboard approval queue with file-by-file content review, approve/reject actions, and confirmed apply action.
- `POST /workflows` to run the configured pipeline for a managed project and return its plan, execution results, events, and approval IDs.

Workflow execution currently runs synchronously in the request. Workflow history, background execution, retry/recovery, live status, Git worktrees, and automated merge/integration are not implemented yet. Dashboard agent and workflow metrics remain prototype values.

## Setup

Requirements: Python 3.14+, `uv`, Node.js, and npm.

1. Copy `.env.example` to `.env` and set `FORGE_PROJECTS_ROOT` to a directory containing managed project folders. Keep `.env` local; it is ignored by Git.
2. Configure models and agents in `config/models.yaml` and `config/agents.yaml`. Add provider credentials to `.env` only.
3. Install backend dependencies with `uv sync`.
4. Start the API with `uv run forge-dashboard` (default: `http://127.0.0.1:8000`).
5. In `dashboard-ui`, run `npm install` and `npm run dev` (default: `http://localhost:5173`).

API documentation is available at `http://127.0.0.1:8000/docs`.

## Submit a development task

Send a request to `POST /workflows`:

```json
{
  "project_id": "my-project",
  "task_request": "Add a settings page and cover it with tests"
}
```

`project_id` must name an existing directory directly under `FORGE_PROJECTS_ROOT`. The workflow response includes task results and any approval IDs. Review proposals in the dashboard or through `/approvals`; only approve changes you intend to apply to the managed project.

## Verification

Run backend tests from the repository root:

```powershell
uv run pytest -v
```

Build and lint the dashboard:

```powershell
cd dashboard-ui
npm run build
npm run lint
```

## Development boundaries

Forge operates on managed projects outside this repository. It does not write directly from agent execution. The approval apply endpoint enforces project scoping and workspace path protections. Do not commit `.env`, provider keys, runtime databases, or generated project data.
