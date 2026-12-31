import React, { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import useObligations from "../hooks/useObligations";
import { Badge } from "./Badge";
import ObligationReview, { OUTCOMES } from "./ObligationReview";
import WorkflowTabs from "./WorkflowTabs";

const tabs = [["proposals", "Đề xuất"], ["trial", "Chạy thử"], ["review", "Duyệt"], ["regression", "Hồi quy"]];
const STATUS = { queued: "đang chờ", running: "đang chạy", done: "xong", error: "lỗi" };
const STAGE = { propose: "Đề xuất", trial: "Chạy thử" };
const working = (record) => ["queued", "running"].includes(record?.status);

function Proposals({ detail }) {
  const { skipped = [], model } = detail.report;
  return (
    <>
      <h3>{detail.total} nghĩa vụ</h3>
      <p>{detail.sources.rule ?? 0} sinh bằng luật · {detail.sources.model ?? 0} do LLM đề xuất</p>
      {model && <p className="muted">LLM · {model.usage.calls} lời gọi · {model.usage.tokens} token</p>}
      {Object.entries(model?.failed_groups ?? {}).map(([group, reason]) => (
        <p className="notice" key={group}>Nhóm {group}: {reason}</p>
      ))}
      {!!model?.rejected.length && (
        <details className="case-card">
          <summary>{model.rejected.length} đề xuất bị loại vì sai nguồn hoặc định dạng</summary>
          <ul>{model.rejected.map((item) => (
            <li key={item.group + item.id}><code>{item.id}</code>: {item.problems.map((p) => p.message).join("; ")}</li>
          ))}</ul>
        </details>
      )}
      {!!skipped.length && (
        <details className="case-card">
          <summary>{skipped.length} phần luật chưa sinh được</summary>
          <ul>{skipped.map((item) => (
            <li key={item.subject + item.template}><code>{item.subject}</code> · {item.template}: {item.reason}</li>
          ))}</ul>
        </details>
      )}
    </>
  );
}

function useProfile(environment, revision) {
  const [state, setState] = useState({});
  const key = `${environment}:${revision}`;
  useEffect(() => {
    if (!environment) return;
    const controller = new AbortController();
    api(`/testing/environments/${encodeURIComponent(environment)}`, { signal: controller.signal })
      .then((profile) => setState({ key, profile }))
      .catch(() => { if (!controller.signal.aborted) setState({ key }); });
    return () => controller.abort();
  }, [environment, key]);
  return state.key === key ? state.profile : undefined;
}

function EnvironmentSelect({ work, environment, setEnvironment }) {
  if (work.environments?.length === 0) return <p>Hãy tạo profile để chọn môi trường chạy.</p>;
  return (
    <label>
      Môi trường thử nghiệm
      <select value={environment} onChange={(event) => setEnvironment(event.target.value)}>
        {work.environments?.map((name) => <option key={name}>{name}</option>)}
      </select>
    </label>
  );
}

function Trial({ detail, work, environment, setEnvironment, profile, values, setValues, limit, setLimit, onManage, execution }) {
  const missing = detail.fixtures.filter((name) => String(values[name] ?? "").trim() === "");
  return (
    <form onSubmit={(event) => { event.preventDefault(); work.tryOut(execution); }}>
      <div className="workflow-heading execution-heading">
        <h3>Chạy thử trên môi trường test</h3>
        <button type="button" onClick={onManage}>Cấu hình profile</button>
      </div>
      <EnvironmentSelect work={work} environment={environment} setEnvironment={setEnvironment} />
      {profile && !profile.allow_writes && (
        <p className="notice">Profile này không cho phép ghi, nên hầu hết nghĩa vụ sẽ không chạy được.</p>
      )}
      <p className="notice">Chạy thử tạo, sửa và xóa dữ liệu. Chỉ dùng môi trường test, không dùng production.</p>
      {!!detail.fixtures.length && (
        <fieldset>
          <legend>ID của dữ liệu có sẵn</legend>
          <div className="fixture-grid">
            {detail.fixtures.map((name) => (
              <label key={name}>
                {name}
                <input type="text" value={values[name] ?? ""}
                  onChange={(event) => setValues((old) => ({ ...old, [name]: event.target.value }))} />
              </label>
            ))}
          </div>
          {!!missing.length && <p className="field-hint">Nghĩa vụ cần {missing.join(", ")} sẽ không chạy được.</p>}
        </fieldset>
      )}
      <label>
        Giới hạn số request
        <input type="number" min="2" max="5000" required value={limit} onChange={(event) => setLimit(event.target.value)} />
      </label>
      <p className="field-hint">Mỗi vòng cần khoảng {detail.requests_per_round} request; môi trường đặt lại được sẽ chạy hai vòng.</p>
      <button className="primary workflow-action" disabled={work.busy || working(detail) || !profile}>
        {detail.tried ? "Chạy thử lại" : "Chạy thử"}
      </button>
      {detail.stage === "trial" && <p role="status">Đã chạy {detail.tried}/{detail.total} nghĩa vụ</p>}
    </form>
  );
}

function RunResult({ result }) {
  return (
    <details className="case-card report-case">
      <summary>
        <strong>{result.title}</strong>
        <Badge value={result.verdict} />
        {!!result.server_errors.length && <Badge value="HTTP 5xx" />}
      </summary>
      <p className="muted"><code>{result.obligation_id}</code> · duyệt bởi {result.reviewer}, phiên bản {result.revision}</p>
      {result.reason && <p>{result.reason}</p>}
      <div className="table-wrap">
        <table>
          <thead><tr><th>Phép kiểm</th><th>Mong đợi</th><th>Thực tế</th><th>Kết quả</th></tr></thead>
          <tbody>
            {result.assertions.map((item) => (
              <tr key={item.assertion_id}>
                <td>{item.assertion_id}</td><td>{item.expected ?? "—"}</td>
                <td>{item.actual ?? item.reason}</td><td><Badge value={item.verdict} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function Regression({ work, accepted, environment, setEnvironment, execution }) {
  const { run, runs } = work;
  return (
    <>
      <h3>Test hồi quy</h3>
      <p>{accepted} nghĩa vụ đã được chấp nhận. Chỉ các nghĩa vụ này mới có PASS hoặc FAIL.</p>
      <EnvironmentSelect work={work} environment={environment} setEnvironment={setEnvironment} />
      <button className="primary workflow-action" disabled={work.busy || !accepted || !environment}
        onClick={() => work.startRun(execution)}
      >
        Chạy chính thức
      </button>
      {!!runs?.length && (
        <label>
          Lịch sử chạy
          <select value={work.runId} onChange={(event) => work.chooseRun(event.target.value)}>
            {runs.map((item) => (
              <option key={item.id} value={item.id}>
                {item.id.slice(0, 8)} · {item.environment} · {STATUS[item.status]}{item.baseline ? " · chạy lại" : ""}
              </option>
            ))}
          </select>
        </label>
      )}
      {run && (
        <>
          <p aria-live="polite">Lượt chạy · {STATUS[run.status]} · {run.results.length}/{run.total} nghĩa vụ</p>
          {run.error && <p role="alert" className="error">{run.error}</p>}
          <div className="report-summary">
            {Object.entries(run.summary).map(([verdict, count]) => (
              <span className={`badge ${verdict.toLowerCase()}`} key={verdict}>{verdict} {count}</span>
            ))}
          </div>
          <div className="actions">
            <a className="button-link" href={`/api/obligations/runs/${run.id}`} download={`obligation-run-${run.id}.json`}>Tải báo cáo JSON</a>
            {run.status === "done" && (
              <button type="button" disabled={work.busy || !environment} onClick={() => work.replay(environment)}>Chạy hồi quy</button>
            )}
          </div>
          {run.baseline && run.status === "done" && (
            <details className="case-card" open>
              <summary>{run.changes.length} nghĩa vụ đổi kết quả so với lượt gốc</summary>
              {run.changes.map((change) => (
                <p key={change.obligation_id}>
                  <code>{change.obligation_id}</code> · {change.before} → {change.after} · {change.assertions.join(", ")}
                </p>
              ))}
            </details>
          )}
          {run.results.map((result) => <RunResult key={result.obligation_id} result={result} />)}
        </>
      )}
    </>
  );
}

function SetView({ detail, work, profileRevision, onManage }) {
  const [tab, setTab] = useState("proposals");
  const [chosenEnvironment, setEnvironment] = useState("");
  const [edited, setValues] = useState(detail.fixture_values);
  const [chosenLimit, setLimit] = useState("");
  const control = useRef(null);
  const environment = [chosenEnvironment, detail.environment].find((name) => work.environments?.includes(name))
    ?? work.environments?.[0] ?? "";
  const profile = useProfile(environment, profileRevision);
  const values = { ...profile?.fixtures, ...edited };
  const limit = chosenLimit || Math.min(5000, Math.max(100, detail.requests_per_round * 2 + 10));
  const execution = {
    environment,
    max_requests: Number(limit),
    fixtures: Object.fromEntries(detail.fixtures.flatMap((name) => {
      const text = String(values[name] ?? "").trim();
      const whole = detail.report.fixture_kinds?.[name] === "integer" && /^-?\d{1,15}$/.test(text);
      return text ? [[name, whole ? Number(text) : text]] : [];
    })),
  };
  const proposed = detail.total > 0;
  const accepted = work.queue?.review.decisions.accepted ?? 0;
  const waiting = <p role="status">{STAGE[detail.stage]} {STATUS[detail.status]}…</p>;
  const panels = {
    proposals: proposed ? (
      <>
        <Proposals detail={detail} />
        <button className="primary workflow-action" onClick={() => control.current.goTo("trial")}>Tiếp tục chạy thử</button>
      </>
    ) : waiting,
    trial: proposed ? (
      <>
        <Trial detail={detail} work={work} environment={environment} setEnvironment={setEnvironment} profile={profile}
          values={values} setValues={setValues} limit={limit} setLimit={setLimit} onManage={onManage} execution={execution} />
        {work.tried && (
          <>
            <div className="report-summary">
              {Object.entries(detail.outcomes).map(([outcome, count]) => (
                <span className={`badge ${outcome}`} key={outcome}>{OUTCOMES[outcome]} {count}</span>
              ))}
            </div>
            <button className="primary workflow-action" onClick={() => control.current.goTo("review")}>Tiếp tục duyệt</button>
          </>
        )}
      </>
    ) : waiting,
    review: work.queue
      ? <ObligationReview setId={detail.id} queue={work.queue} busy={work.busy} decide={work.decide} />
      : <p>Cần chạy thử xong mới có câu hỏi để duyệt.</p>,
    regression: <Regression work={work} accepted={accepted} environment={environment} setEnvironment={setEnvironment} execution={execution} />,
  };
  return (
    <section className="panel workflow">
      <div className="workflow-heading">
        <h2>Bộ nghĩa vụ</h2>
        <span className="muted" aria-live="polite">{STAGE[detail.stage]} · {STATUS[detail.status]}</span>
      </div>
      {detail.error && <p role="alert" className="error">{detail.error}</p>}
      <WorkflowTabs tabs={tabs} tab={tab} setTab={setTab} label="Quy trình nghĩa vụ" panels={panels} control={control} />
    </section>
  );
}

export default function ObligationWorkspace({ spec, picker, model, profileRevision, onManage }) {
  const work = useObligations(spec, profileRevision);
  const [useModel, setUseModel] = useState(false);
  return (
    <>
      {work.error && <p role="alert" className="error">{work.error}</p>}
      <div className="workspace">
        <aside>
          <form className="panel run-form" onSubmit={(event) => { event.preventDefault(); work.create(useModel); }}>
            {picker}
            <label className="check-option">
              <input type="checkbox" checked={useModel} disabled={!model?.configured}
                onChange={(event) => setUseModel(event.target.checked)} />
              Dùng LLM đề xuất quy tắc nghiệp vụ
            </label>
            <p className="field-hint">
              {model?.configured
                ? `Nội dung đặc tả sẽ được gửi tới model ${model.model}.`
                : "Chưa cấu hình model. Luật vẫn chạy được mà không cần LLM."}
            </p>
            <button className="primary" disabled={!spec || work.busy}>Tạo bộ nghĩa vụ</button>
          </form>
          <section className="panel history">
            <h2>Các bộ đã tạo</h2>
            {work.sets?.map((item) => (
              <button key={item.id} type="button" className={item.id === work.setId ? "selected" : ""}
                aria-current={item.id === work.setId ? "true" : undefined} onClick={() => work.choose(item.id)}
              >
                {item.id.slice(0, 8)} · {STAGE[item.stage]} · {STATUS[item.status]}
              </button>
            ))}
          </section>
        </aside>
        {work.detail ? (
          <SetView key={work.detail.id} detail={work.detail} work={work} profileRevision={profileRevision} onManage={onManage} />
        ) : (
          <section className="panel">
            <h2>Bộ nghĩa vụ</h2>
            <p>{work.setId ? "Đang tải…" : "Chọn đặc tả rồi tạo bộ nghĩa vụ để bắt đầu."}</p>
          </section>
        )}
      </div>
    </>
  );
}
