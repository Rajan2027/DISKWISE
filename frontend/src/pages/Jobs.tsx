import { Fragment, useEffect, useState } from "react";
import { api } from "../services/api";
import { canCancel } from "./Pipeline";
import { Badge, Button, Card, Empty, ErrorNote, LinkButton, PageHeader, Spinner, TableWrap, fmtDate, useAsync } from "../components/ui";
import { useConfirm } from "../components/confirm";

const PAGE = 100;
const KINDS = ["", "preprocessing", "training", "feature_extraction", "clustering", "validation", "heldout", "external", "sensitivity"];
const STATUSES = ["", "queued", "running", "cancelling", "completed", "failed", "cancelled"];
const RERUNNABLE = ["preprocessing", "training", "feature_extraction", "clustering", "validation", "heldout", "sensitivity"];
const ACTIVE = ["queued", "running", "cancelling"];
const sel = "rounded border border-line bg-ink px-2 py-1.5 text-sm";

export default function Jobs() {
  const [kind, setKind] = useState("");
  const [status, setStatus] = useState("");
  const [pg, setPg] = useState(0);
  const { data, error, loading, reload } = useAsync(() => api.jobsList(kind, status, PAGE, pg * PAGE), [kind, status, pg]);
  const [open, setOpen] = useState<number>();
  const [err, setErr] = useState<string>();
  const active = data?.items.some((j) => ACTIVE.includes(j.status));
  useEffect(() => { if (!active) return; const t = setInterval(reload, 2000); return () => clearInterval(t); }, [active]); // eslint-disable-line react-hooks/exhaustive-deps
  const confirm = useConfirm();
  const act = async (fn: () => Promise<unknown>) => { setErr(undefined); try { await fn(); reload(); } catch (e) { setErr((e as Error).message); } };

  return (
    <div className="space-y-6">
      <PageHeader title="Analysis history" description="Every preprocessing, training, extraction, clustering and validation job, with its parameters and result."
        actions={<>
          <select aria-label="Filter by kind" className={sel} value={kind} onChange={(e) => { setKind(e.target.value); setPg(0); }}>{KINDS.map((k) => <option key={k} value={k}>{k ? k.replaceAll("_", " ") : "All kinds"}</option>)}</select>
          <select aria-label="Filter by status" className={sel} value={status} onChange={(e) => { setStatus(e.target.value); setPg(0); }}>{STATUSES.map((s) => <option key={s} value={s}>{s || "All statuses"}</option>)}</select>
        </>} />
      {err && <ErrorNote message={err} />}
      <Card>
        {loading && !data ? <Spinner /> : error ? <ErrorNote message={error} onRetry={reload} /> : !data?.items.length
          ? <Empty title="No jobs" hint={kind || status ? "No jobs match these filters." : "Jobs appear when you run preprocessing, training, extraction, clustering or validation."} />
          : (<>
            <TableWrap label="Jobs">
              <table>
                <thead><tr><th>ID</th><th>Kind</th><th>Status</th><th className="num">Progress</th><th>Started</th><th>Finished</th><th>Actions</th></tr></thead>
                <tbody>{data.items.map((j) => (
                  <Fragment key={j.id}>
                    <tr>
                      <td className="font-mono">#{j.id}</td><td>{j.kind.replaceAll("_", " ")}</td><td><Badge value={j.status} /></td><td className="num">{Math.round(j.progress * 100)}%</td>
                      <td className="whitespace-nowrap text-mute">{fmtDate(j.started_at ?? j.created_at)}</td><td className="whitespace-nowrap text-mute">{fmtDate(j.finished_at)}</td>
                      <td><div className="flex flex-wrap items-center gap-1">
                        <Button variant="ghost" aria-expanded={open === j.id} onClick={() => setOpen(open === j.id ? undefined : j.id)}>Details</Button>
                        {canCancel(j) && <Button variant="danger" onClick={() => act(() => api.cancelJob(j.id))}>Cancel</Button>}
                        {j.status === "running" && !canCancel(j) && <span className="text-sm text-mute" title="This step is a single computation and cannot be interrupted">not interruptible</span>}
                        {j.kind === "clustering" && j.status === "completed" && <LinkButton to="/clusters">Open</LinkButton>}
                        {RERUNNABLE.includes(j.kind) && !ACTIVE.includes(j.status) &&
                          <Button variant="ghost" onClick={async () => { if (j.kind === "training" && !(await confirm({ title: "Re-run training", message: "Re-running training creates a new model with the same settings.", confirmLabel: "Re-run training" }))) return; await act(() => api.rerunJob(j.id)); }}>Re-run</Button>}
                        {["completed", "failed", "cancelled"].includes(j.status) &&
                          <Button variant="danger" onClick={async () => { if (await confirm({ title: "Delete job", message: "Delete this job and its derived outputs? Datasets and original FITS files are not affected.", confirmLabel: "Delete job", tone: "danger" })) await act(() => api.deleteJob(j.id)); }}>Delete</Button>}
                      </div></td>
                    </tr>
                    {open === j.id && (
                      <tr><td colSpan={7} className="bg-ink">
                        <div className="grid gap-4 py-1 md:grid-cols-2">
                          <div className="min-w-0"><div className="mb-1 text-xs font-medium text-mute">Parameters</div><pre className="overflow-x-auto text-xs">{JSON.stringify(j.params, null, 1)}</pre></div>
                          <div className="min-w-0"><div className="mb-1 text-xs font-medium text-mute">{j.error ? "Error" : "Result"}</div>{j.error ? <ErrorNote message={j.error} /> : <pre className="overflow-x-auto text-xs">{JSON.stringify(j.result, null, 1)}</pre>}</div>
                        </div>
                      </td></tr>)}
                  </Fragment>))}</tbody>
              </table>
            </TableWrap>
            <nav className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm text-mute" aria-label="Job pages"><span>Showing {pg * PAGE + 1}–{pg * PAGE + data.items.length} of {data.total}</span>
              <span className="flex gap-2"><Button variant="ghost" disabled={pg === 0} onClick={() => setPg(pg - 1)}>Previous</Button><Button variant="ghost" disabled={(pg + 1) * PAGE >= data.total} onClick={() => setPg(pg + 1)}>Next</Button></span></nav>
            <p className="mt-2 text-sm text-mute">Deleting a job removes its derived outputs only; datasets and original FITS files are never deleted from here.</p>
          </>)}
      </Card>
    </div>
  );
}
