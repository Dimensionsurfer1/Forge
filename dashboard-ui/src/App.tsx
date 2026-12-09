import { useCallback, useEffect, useState } from "react";

interface FileChange {
  path: string;
  operation: "create" | "update";
  content: string;
}

interface Approval {
  approval_id: string;
  project_id: string;
  task_id: string;
  agent_id: string;
  summary: string;
  changes: FileChange[];
  status: "pending" | "approved" | "rejected" | "applied";
  created_at: string;
  decided_at?: string;
  applied_at?: string;
}

const API_URL = "http://127.0.0.1:8000";

async function responseError(response: Response): Promise<string> {
  try {
    const body: { detail?: string } = await response.json();
    return body.detail ?? `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}

function App() {
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [selectedApproval, setSelectedApproval] = useState<Approval | null>(null);
  const [apiStatus, setApiStatus] = useState("Connecting");
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionLoading, setActionLoading] = useState(false);

  const loadApprovals = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/approvals`);
      if (!response.ok) throw new Error(await responseError(response));
      const data: Approval[] = await response.json();
      setApprovals(data);
      setApiStatus("Connected");
      setError("");
      setSelectedApproval((current) => {
        if (!current || current.status !== "pending") return current;
        return data.find((item) => item.approval_id === current.approval_id) ?? current;
      });
    } catch (cause) {
      setApiStatus("Disconnected");
      setError(cause instanceof Error ? cause.message : "Cannot connect to Forge API.");
    }
  }, []);

  useEffect(() => {
    const initialLoad = window.setTimeout(() => void loadApprovals(), 0);
    const interval = window.setInterval(() => void loadApprovals(), 5000);
    return () => {
      window.clearTimeout(initialLoad);
      window.clearInterval(interval);
    };
  }, [loadApprovals]);

  async function decideApproval(decision: "approved" | "rejected") {
    if (!selectedApproval) return;
    setActionLoading(true);
    setActionError("");
    try {
      const response = await fetch(`${API_URL}/approvals/${selectedApproval.approval_id}/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision }),
      });
      if (!response.ok) throw new Error(await responseError(response));
      const updated: Approval = await response.json();
      setSelectedApproval(updated);
      setApprovals((current) => current.filter((item) => item.approval_id !== updated.approval_id));
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Could not save the decision.");
    } finally {
      setActionLoading(false);
    }
  }

  async function applyApproval() {
    if (!selectedApproval || selectedApproval.status !== "approved") return;
    if (!window.confirm(`Apply ${selectedApproval.changes.length} proposed file change(s) to ${selectedApproval.project_id}?`)) return;
    setActionLoading(true);
    setActionError("");
    try {
      const response = await fetch(`${API_URL}/approvals/${selectedApproval.approval_id}/apply`, { method: "POST" });
      if (!response.ok) throw new Error(await responseError(response));
      const updated: Approval = await response.json();
      setSelectedApproval(updated);
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Could not apply this approval.");
    } finally {
      setActionLoading(false);
    }
  }

  const agents = [
    ["Orchestrator", "Workflow coordination", "Online"],
    ["Planner", "Task decomposition", "Idle"],
    ["Architect", "System architecture", "Idle"],
    ["Backend", "Backend development", "Idle"],
    ["Frontend", "Frontend development", "Idle"],
    ["QA Engineer", "Testing and validation", "Idle"],
  ];
  const statusColor = selectedApproval?.status === "pending"
    ? "text-yellow-400"
    : selectedApproval?.status === "rejected"
      ? "text-red-400"
      : "text-emerald-400";

  return (
    <div className="min-h-screen bg-[#09090b] text-slate-200 flex">
      <aside className="w-64 border-r border-white/10 p-6 hidden md:block">
        <h1 className="text-2xl font-bold text-white">FORGE<span className="text-violet-500">.</span></h1>
        <p className="text-xs text-slate-500 mt-1">AI ENGINEERING PLATFORM</p>
        <nav className="mt-12 space-y-2 text-sm">
          {["Overview", "Agents", "Workflows", "Approvals", "Projects", "Settings"].map((item, index) => (
            <div key={item} className={`px-4 py-3 rounded-lg ${index === 0 ? "bg-violet-500/15 text-violet-400" : "text-slate-400 hover:bg-white/5"}`}>{item}</div>
          ))}
        </nav>
        <div className="absolute bottom-6 text-xs text-slate-600">FORGE v0.1.0 · DEVELOPMENT</div>
      </aside>

      <main className="flex-1 p-6 md:p-10">
        <header className="flex justify-between items-center mb-10">
          <div><p className="text-sm text-slate-500">Workspace / Overview</p><h2 className="text-3xl font-semibold text-white mt-2">Control Centre</h2></div>
          <div className="flex items-center gap-2 text-sm border border-white/10 rounded-full px-4 py-2">
            <span className={`w-2 h-2 rounded-full ${apiStatus === "Connected" ? "bg-green-400" : "bg-red-400"}`} />API {apiStatus}
          </div>
        </header>

        <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {[["Total Agents", "9"], ["Active Workflows", "0"], ["Pending Approvals", String(approvals.length)], ["Completed Tasks", "0"]].map(([label, value]) => (
            <div key={label} className="bg-[#111114] border border-white/10 rounded-xl p-5"><p className="text-sm text-slate-500">{label}</p><p className="text-3xl font-semibold text-white mt-3">{value}</p></div>
          ))}
        </section>

        <section className="grid grid-cols-1 xl:grid-cols-3 gap-6 mt-8">
          <div className="xl:col-span-2 bg-[#111114] border border-white/10 rounded-xl p-6">
            <h3 className="text-lg font-semibold text-white mb-6">Agent Team</h3>
            <div className="grid sm:grid-cols-2 gap-3">{agents.map(([name, role, status]) => (
              <div key={name} className="border border-white/10 rounded-lg p-4"><div className="flex justify-between"><p className="font-medium text-white">{name}</p><span className="text-xs text-slate-500">{status}</span></div><p className="text-xs text-slate-500 mt-2">{role}</p></div>
            ))}</div>
          </div>
          <div className="bg-[#111114] border border-white/10 rounded-xl p-6"><h3 className="text-lg font-semibold text-white">System Activity</h3><p className="text-sm text-slate-500 mt-5">No active workflows.</p></div>
        </section>

        <section className="grid grid-cols-1 xl:grid-cols-2 gap-6 mt-6 items-start">
          <div className="bg-[#111114] border border-white/10 rounded-xl p-6">
            <div className="flex justify-between items-center"><h3 className="text-lg font-semibold text-white">Approval Queue</h3><span className="text-sm text-violet-400">{approvals.length} pending</span></div>
            {error && <p role="alert" className="text-red-400 text-sm mt-4">{error}</p>}
            {approvals.length === 0 && !error && <p className="text-sm text-slate-500 mt-4">No pending approvals.</p>}
            <div className="space-y-3 mt-4">{approvals.map((approval) => (
              <button key={approval.approval_id} type="button" onClick={() => { setSelectedApproval(approval); setActionError(""); }} className={`block text-left w-full border rounded-lg p-4 ${selectedApproval?.approval_id === approval.approval_id ? "border-violet-500/70 bg-violet-500/5" : "border-white/10 hover:border-white/20"}`}>
                <span className="flex justify-between gap-4"><span className="font-medium text-white">{approval.summary}</span><span className="text-xs text-yellow-400">{approval.status}</span></span>
                <span className="block text-xs text-slate-500 mt-2">Project: {approval.project_id} · Agent: {approval.agent_id}</span>
                <span className="block text-xs text-slate-500 mt-1">Task: {approval.task_id} · {approval.changes.length} file change(s)</span>
              </button>
            ))}</div>
          </div>

          <div className="bg-[#111114] border border-white/10 rounded-xl p-6" aria-live="polite">
            <h3 className="text-lg font-semibold text-white">Review proposal</h3>
            {!selectedApproval ? <p className="text-sm text-slate-500 mt-5">Select an approval to inspect its proposed changes.</p> : <>
              <div className="flex justify-between gap-4 mt-5"><p className="font-medium text-white">{selectedApproval.summary}</p><span className={`text-xs capitalize ${statusColor}`}>{selectedApproval.status}</span></div>
              <p className="text-xs text-slate-500 mt-2">{selectedApproval.project_id} · {selectedApproval.task_id} · {selectedApproval.agent_id}</p>
              <div className="space-y-4 mt-5">{selectedApproval.changes.map((change) => (
                <article key={change.path} className="border border-white/10 rounded-lg overflow-hidden">
                  <div className="flex justify-between gap-3 bg-white/[0.03] px-4 py-3"><code className="text-sm text-slate-200 break-all">{change.path}</code><span className="text-xs uppercase text-violet-300 shrink-0">{change.operation}</span></div>
                  <pre className="p-4 text-xs text-slate-300 overflow-auto max-h-72 whitespace-pre-wrap break-words">{change.content}</pre>
                </article>
              ))}</div>
              {actionError && <p role="alert" className="text-sm text-red-400 mt-4">{actionError}</p>}
              <div className="flex flex-wrap gap-3 mt-5">
                {selectedApproval.status === "pending" && <>
                  <button type="button" disabled={actionLoading} onClick={() => void decideApproval("approved")} className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{actionLoading ? "Saving…" : "Approve"}</button>
                  <button type="button" disabled={actionLoading} onClick={() => void decideApproval("rejected")} className="rounded-lg border border-red-500/40 px-4 py-2 text-sm text-red-300 disabled:opacity-50">Reject</button>
                </>}
                {selectedApproval.status === "approved" && <button type="button" disabled={actionLoading} onClick={() => void applyApproval()} className="rounded-lg bg-violet-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{actionLoading ? "Applying…" : "Apply approved changes"}</button>}
              </div>
              {selectedApproval.decided_at && <p className="text-xs text-slate-500 mt-4">Decision recorded: {new Date(selectedApproval.decided_at).toLocaleString()}</p>}
              {selectedApproval.applied_at && <p className="text-xs text-slate-500 mt-1">Applied: {new Date(selectedApproval.applied_at).toLocaleString()}</p>}
            </>}
          </div>
        </section>
      </main>
    </div>
  );
}

export default App;
