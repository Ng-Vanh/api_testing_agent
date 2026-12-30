import React, { useState } from "react";
import { Badge } from "./Badge";

function display(value) {
  if (value == null) return "—";
  return typeof value === "string" ? value : JSON.stringify(value);
}

function responseBody(body) {
  try {
    return JSON.stringify(JSON.parse(body), null, 2);
  } catch {
    return body;
  }
}

function CaseResult({ result }) {
  const [open, setOpen] = useState(false);
  const [showJson, setShowJson] = useState(false);
  const { trace } = result;
  return (
    <details className="case-card report-case" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <strong>{result.operation_id}</strong>
        <Badge value={result.verdict} />
        {trace?.response && <span>HTTP {trace.response.status}</span>}
        <span className="muted">Phiên bản {result.revision}</span>
      </summary>
      {result.reason && <p>{result.reason}</p>}
      {trace?.error && <p>Lỗi HTTP · {trace.error}</p>}
      {trace?.request && <p><code>{trace.request.method} {trace.request.url}</code></p>}
      {!!result.assertions.length && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Assertion</th><th>Mong đợi</th><th>Thực tế</th><th>Kết quả</th></tr></thead>
            <tbody>
              {result.assertions.map((assertion) => (
                <tr key={assertion.assertion_id}>
                  <td>{assertion.assertion_id}</td>
                  <td>{display(assertion.expected)}</td>
                  <td>{display(assertion.actual)}</td>
                  <td><Badge value={assertion.verdict} />{assertion.reason && <div>{assertion.reason}</div>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {open && trace?.response && (
        <>
          <h4>Response body</h4>
          {trace.response.body_complete === false && <p>Response vượt giới hạn lưu trữ.</p>}
          {trace.response.body ? (
            <pre tabIndex={0} aria-label="Response body">{responseBody(trace.response.body)}</pre>
          ) : <p>Response không có body.</p>}
        </>
      )}
      <details onToggle={(event) => setShowJson(event.currentTarget.open)}>
        <summary>Dữ liệu thực thi JSON</summary>
        {showJson && <pre tabIndex={0}>{JSON.stringify(result, null, 2)}</pre>}
      </details>
    </details>
  );
}

export default function CaseReport({ run }) {
  const { report, runs, runId } = run;
  return (
    <>
      <h3>Báo cáo thực thi</h3>
      {run.listError && <p role="alert" className="error">{run.listError}</p>}
      {run.reportError && <p role="alert" className="error">{run.reportError}</p>}
      {run.actionError && <p role="alert" className="error">{run.actionError}</p>}
      {!!(runs?.length || runId) && (
        <label>
          Lịch sử thực thi
          <select value={runId} onChange={(event) => run.selectRun(event.target.value)}>
            {runId && !runs?.some((entry) => entry.id === runId) && (
              <option value={runId}>{runId.slice(0, 8)}</option>
            )}
            {runs?.map((entry) => (
              <option key={entry.id} value={entry.id}>
                {entry.id.slice(0, 8)} · {entry.environment} · {entry.status}
              </option>
            ))}
          </select>
        </label>
      )}
      {!report && !run.reportError && !run.listError && (
        <p role="status">{runs && !runId ? "Chưa có lượt thực thi." : "Đang tải báo cáo…"}</p>
      )}
      {report && (
        <>
          <p aria-live="polite">Lượt thực thi · {report.status} · {report.results.length}/{report.total} ca</p>
          <p className="muted">{report.environment} · <code>{report.base_url}</code></p>
          {report.error && <p role="alert" className="error">{report.error}</p>}
          <div className="report-summary">
            {Object.entries(report.summary).map(([verdict, count]) => (
              <span className={`badge ${verdict.toLowerCase()}`} key={verdict}>{verdict} {count}</span>
            ))}
          </div>
          <div className="actions">
            <a className="button-link" href={`/api/testing/runs/${runId}`} download={`run-${runId}.json`}>
              Tải báo cáo JSON
            </a>
            {report.status === "completed" && (
              <button
                onClick={() => run.execute(run.environment)}
                disabled={run.busy || !run.environment}
              >
                Chạy hồi quy
              </button>
            )}
          </div>
          {report.status === "completed" && run.environment && run.environment !== report.environment && (
            <p className="field-hint">Chạy hồi quy trên môi trường {run.environment}.</p>
          )}
          {report.baseline && (
            <details className="case-card" open>
              <summary>{report.changes.length} ca đổi kết quả so với lượt gốc</summary>
              {report.changes.map((change) => (
                <p key={change.case_id}>
                  {change.case_id} · {change.before} → {change.after} · {change.assertions.join(", ")}
                </p>
              ))}
            </details>
          )}
          {report.results.map((result) => <CaseResult key={result.case_id} result={result} />)}
        </>
      )}
    </>
  );
}
