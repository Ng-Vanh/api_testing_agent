import React, { useEffect, useState } from "react";
import { api } from "../api/client";

const post = (body) => ({ method: "POST", body: JSON.stringify(body) });

export default function CaseExecution({ generationId, selected }) {
  const [environments, setEnvironments] = useState([]);
  const [environment, setEnvironment] = useState("");
  const [runs, setRuns] = useState([]);
  const [runId, setRunId] = useState("");
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    async function refresh() {
      try {
        const [available, history, current] = await Promise.all([
          api("/testing/environments"),
          api(
            `/testing/runs?generation_id=${encodeURIComponent(generationId)}`,
          ),
          runId ? api(`/testing/runs/${runId}`) : null,
        ]);
        if (active) {
          setEnvironments(available);
          setRuns(history);
          setEnvironment((name) =>
            available.includes(name) ? name : (available[0] ?? ""),
          );
          setReport(current);
        }
      } catch (err) {
        if (active) setError(err.message);
      }
    }
    refresh();
    const timer = setInterval(refresh, 2000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [generationId, runId]);

  async function execute(replay = false) {
    setBusy(true);
    setError("");
    try {
      const run = replay
        ? await api(`/testing/runs/${runId}/replay`, post({ environment }))
        : await api(
            "/testing/runs",
            post({
              generation_id: generationId,
              environment,
              case_ids: selected,
            }),
          );
      setRunId(run.id);
      setReport(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h3>Thực thi testcase</h3>
      {error && <p role="alert">{error}</p>}
      {environments.length ? (
        <>
          <label>
            Môi trường thử nghiệm
            <select
              value={environment}
              onChange={(event) => setEnvironment(event.target.value)}
            >
              {environments.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
          <button onClick={() => execute()} disabled={busy || !environment}>
            {selected.length
              ? `Chạy ${selected.length} ca đã chọn`
              : "Chạy bộ ca"}
          </button>
        </>
      ) : (
        <p>
          Chưa có cấu hình môi trường chạy. Thêm profile thử nghiệm để thực thi
          tại đây.
        </p>
      )}
      {!!runs.length && (
        <label>
          Lịch sử thực thi
          <select
            value={runId}
            onChange={(event) => {
              setReport(null);
              setRunId(event.target.value);
            }}
          >
            <option value="">Chọn lượt chạy</option>
            {runs.map((run) => (
              <option key={run.id} value={run.id}>
                {run.id.slice(0, 8)} · {run.environment} · {run.status}
              </option>
            ))}
          </select>
        </label>
      )}
      {report && (
        <>
          <p aria-live="polite">
            Lượt thực thi · {report.status} · {report.results.length}/
            {report.total} ca
          </p>
          {report.error && <p role="alert">{report.error}</p>}
          <a href={`/api/testing/runs/${runId}`} download={`run-${runId}.json`}>
            Tải báo cáo JSON
          </a>{" "}
          {report.status === "completed" && (
            <button
              onClick={() => execute(true)}
              disabled={busy || !environment}
            >
              Chạy hồi quy
            </button>
          )}
          {Object.keys(report.summary).length > 0 && (
            <p>
              {Object.entries(report.summary)
                .map(([label, value]) => `${label} ${value}`)
                .join(" · ")}
            </p>
          )}
          {report.baseline && (
            <details open>
              <summary>
                {report.changes.length} ca đổi kết quả so với lượt gốc
              </summary>
              {report.changes.map((change) => (
                <p key={change.case_id}>
                  {change.case_id} · {change.before} → {change.after} ·{" "}
                  {change.assertions.join(", ")}
                </p>
              ))}
            </details>
          )}
          {report.results.map((result) => (
            <details key={result.case_id}>
              <summary>
                {result.operation_id} · {result.verdict} · phiên bản{" "}
                {result.revision}
              </summary>
              <pre>{JSON.stringify(result, null, 2)}</pre>
            </details>
          ))}
        </>
      )}
    </section>
  );
}
