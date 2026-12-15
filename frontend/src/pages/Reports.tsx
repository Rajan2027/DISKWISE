import { Download } from "lucide-react";
import { api } from "../services/api";
import { Card, Empty, ErrorNote, LinkButton, PageHeader, Spinner, TableWrap, fmtDate, useAsync } from "../components/ui";

const FORMATS = [["pdf", "PDF"], ["html", "HTML"], ["json", "JSON"], ["csv", "CSV"], ["png", "PNG"]] as const;

export default function Reports() {
  const { data, error, loading, reload } = useAsync(() => api.clusterRuns(), []);
  return (
    <div className="space-y-6">
      <PageHeader title="Report center"
        description="Each report is generated on request from the stored results of one clustering run: dataset, preprocessing, model, parameters, assignments, metrics, limitations and software versions. JSON has everything; CSV has assignments; PNG is the UMAP plot." />
      <Card title="Clustering runs">
        {loading ? <Spinner /> : error ? <ErrorNote message={error} onRetry={reload} /> : !data?.length
          ? <Empty title="No clustering runs to report on" hint="Complete a clustering run first." action={<LinkButton to="/pipeline">Open Models &amp; pipeline</LinkButton>} />
          : (
            <TableWrap label="Clustering runs available for reports">
              <table>
                <thead><tr><th>Analysis</th><th>Created</th><th className="num">Clusters</th><th className="num">Noise</th><th>Download</th></tr></thead>
                <tbody>{data.map((r) => (
                  <tr key={r.id}><td className="font-mono">Job #{r.job_id}</td><td className="whitespace-nowrap text-mute">{fmtDate(r.created_at)}</td><td className="num">{r.n_clusters}</td><td className="num">{(r.noise_fraction * 100).toFixed(1)}%</td>
                    <td><div className="flex flex-wrap gap-2">{FORMATS.map(([f, l]) => (
                      <LinkButton key={f} href={api.reportUrl(r.job_id, f)} aria-label={`Download ${l} report for job #${r.job_id}`}><Download className="h-3.5 w-3.5" aria-hidden="true" />{l}</LinkButton>))}</div></td></tr>))}</tbody>
              </table>
            </TableWrap>)}
      </Card>
    </div>
  );
}
