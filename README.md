# Forge

Forge is a local AI software engineering platform. Its current backend can plan a request, schedule dependency-safe tasks, run configured specialist agents, and place proposed file changes in a human approval queue. Agents return proposals; the approval service is the only path that writes changes to managed project workspaces.

## Current capabilities

- FastAPI dashboard API with health, approval review, decision, and apply endpoints.
- SQLite-backed approval records with `pending → approved/rejected → applied` transitions.
- Workspace path validation and all-change preflight checks before applying a proposal batch.
- LangGraph workflow that asks the Planner for a validated task plan, batches dependencies, runs specialist handlers concurrently within the configured limit, and queues successful file proposals.
- React dashboard approval queue with file-by-file content review, approve/reject actions, and confirmed apply action.
- `POST /workflows` to queue the configured pipeline for a managed project; `GET /workflows/{workflow_id}` returns its current status and results, and `GET /workflows` lists recent runs.
- Git-backed workflow runs use a dedicated `forge/workflow-<id>` branch and isolated worktree; specialists read and validate proposals against that checkout.
- Approval requests retain their workflow association; approved proposals are applied to that workflow worktree, and the dashboard can show the combined branch diff.
- Dashboard task form polls workflow status and displays task results, events, errors, and approvals.

Workflow runs and results persist in SQLite, and active runs are processed by a bounded in-process worker pool. Worktrees are retained for inspection; approved proposals are applied there and remain behind the approval service. They are not committed or merged into the managed project checkout automatically. Automatic resumption, retries, multi-process worker coordination, automated merge/integration, and cleanup controls are not implemented yet. Dashboard agent metrics remain prototype values.

## Setup

Requirements: Python 3.14+, `uv`, Node.js, and npm.

1. Copy `.env.example` to `.env` and set `FORGE_PROJECTS_ROOT` to a directory containing managed Git project folders. Keep `.env` local; it is ignored by Git. Worktree data defaults to `runtime/worktrees` and can be changed with `storage.worktrees` in `config/forge.yaml`.
2. Configure models and agents in `config/models.yaml` and `config/agents.yaml`. Add provider credentials to `.env` only.
3. Install backend dependencies with `uv sync`.
4. Start the API with `uv run forge-dashboard` (default: `http://127.0.0.1:8000`).
5. In `dashboard-ui`, run `npm install` and `npm run dev` (default: `http://localhost:5173`). The dashboard calls the API through the same-origin `/api` path; Vite proxies it to `http://127.0.0.1:8000` in development. Set `FORGE_API_PROXY_TARGET` if the local API uses another address. Production hosting should route `/api` to Forge through the same HTTPS origin.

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
