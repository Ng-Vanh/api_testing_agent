import React, { useRef, useState } from "react";
import useCaseRuns from "../hooks/useCaseRuns";
import CaseExecution from "./CaseExecution";
import CaseExport from "./CaseExport";
import CaseReport from "./CaseReport";
import CaseReview from "./CaseReview";
import { Badge } from "./Badge";

const tabs = [
  ["cases", "Testcase"],
  ["expected", "Expected"],
  ["execution", "Thực thi"],
  ["report", "Báo cáo"],
];

function CaseSearch({ filter, setFilter }) {
  return (
    <label className="workflow-search">
      Lọc ca theo endpoint, loại hoặc trạng thái
      <input type="search" value={filter} onChange={(event) => setFilter(event.target.value)} />
    </label>
  );
}

export default function GenerationWorkspace({ result, onCancel, profileRevision, onManage }) {
  const [tab, setTab] = useState("cases");
  const [focusedTab, setFocusedTab] = useState(null);
  const [selected, setSelected] = useState([]);
  const [filter, setFilter] = useState("");
  const [reviews, setReviews] = useState({});
  const tablist = useRef(null);
  const running = ["queued", "running"].includes(result.status);
  const completed = result.status === "completed";
  const run = useCaseRuns(completed ? result.id : null, selected, tab === "report", profileRevision);
  const cases = result.cases.map((testCase) => {
    const review = reviews[testCase.case_id];
    if (!review || (testCase.review?.revision ?? 1) >= review.revision) return testCase;
    return { ...testCase, review, expected_review: review.review_status };
  });
  const scope = selected.length ? cases.filter((testCase) => selected.includes(testCase.case_id)) : cases;
  const pending = scope.filter((testCase) => testCase.review?.review_status !== "approved").length;
  const approved = cases.filter((testCase) => testCase.review?.review_status === "approved").length;
  const reviewKey = scope.map((testCase) => testCase.review?.revision ?? 1).join(",");
  const query = filter.trim().toLowerCase();
  const visibleCases = cases.filter((testCase) => (
    [testCase.operation_id, testCase.method, testCase.path, testCase.intent, testCase.readiness, testCase.feasibility?.status]
      .join(" ").toLowerCase().includes(query)
  ));

  function focusTab(id) {
    tablist.current?.querySelector(`#workflow-tab-${id}`)?.focus();
  }

  function goTo(id) {
    setTab(id);
    focusTab(id);
  }

  function handleTabKeys(event, index) {
    const destinations = {
      ArrowLeft: (index - 1 + tabs.length) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    };
    const next = destinations[event.key];
    if (typeof next === "number") {
      event.preventDefault();
      focusTab(tabs[next][0]);
    }
  }

  function toggleCase(id) {
    setSelected((previous) => previous.includes(id)
      ? previous.filter((item) => item !== id)
      : [...previous, id]);
  }

  function saveReview({ case: _case, ...review }) {
    setReviews((previous) => ({ ...previous, [review.case_id]: review }));
  }

  const panels = {
    cases: (
      <>
        <h3>Testcase đã sinh</h3>
        {result.llm && (
          <p className="muted">LLM · {result.llm.calls} calls · {result.llm.tokens} token · {result.llm.errors} lỗi</p>
        )}
        {result.plan && (
          <p className="muted">
            {result.plan.selected} / {result.plan.available} mục tiêu được chọn
            {result.plan.budget_excluded > 0 && ` · ${result.plan.budget_excluded} ngoài giới hạn số ca`}
          </p>
        )}
        {!running && (
          <CaseExport generationId={result.id} selected={selected} reviewKey={reviewKey} active={tab === "cases"} />
        )}
        {!!cases.length && <CaseSearch filter={filter} setFilter={setFilter} />}
        {cases.length > 0 && !visibleCases.length && <p>Không tìm thấy ca phù hợp.</p>}
        {!cases.length && <p>{running ? "Đang sinh testcase…" : "Lượt sinh này chưa có testcase."}</p>}
        {visibleCases.map((testCase) => (
          <article className="case-card workflow-case" key={testCase.case_id}>
            <label>
              <input type="checkbox" checked={selected.includes(testCase.case_id)} onChange={() => toggleCase(testCase.case_id)} />
              Chọn ca {testCase.case_id.slice(0, 8)}
            </label>
            <details>
              <summary>
                <strong>{testCase.method} {testCase.path}</strong>
                <span className="muted"> · {testCase.intent} · {testCase.readiness}</span>
                {testCase.feasibility && <Badge value={testCase.feasibility.status} />}
              </summary>
              <p>{testCase.objective}</p>
              {tab === "cases" && <pre tabIndex={0}>{JSON.stringify(testCase, null, 2)}</pre>}
            </details>
          </article>
        ))}
        {completed && !!cases.length && (
          <button className="primary workflow-action" onClick={() => goTo("expected")}>Tiếp tục duyệt expected</button>
        )}
      </>
    ),
    expected: (
      <>
        <h3>Duyệt expected</h3>
        {!running && !!cases.length ? (
          <>
            <p>{approved}/{cases.length} ca đã duyệt</p>
            <CaseSearch filter={filter} setFilter={setFilter} />
            {!visibleCases.length && <p>Không tìm thấy ca phù hợp.</p>}
            {visibleCases.map((testCase) => (
              <article className="case-card workflow-case" key={testCase.case_id}>
                <h4><code>{testCase.method} {testCase.path}</code> · {testCase.intent}</h4>
                <p>{testCase.objective}</p>
                {testCase.validation?.valid ? (
                  <CaseReview generationId={result.id} testCase={testCase} onApproved={saveReview} />
                ) : (
                  <p className="muted">Request chưa được xác minh nên ca này chưa thể duyệt expected.</p>
                )}
              </article>
            ))}
            {completed && (
              <button className="primary workflow-action" onClick={() => goTo("execution")}>Tiếp tục thực thi</button>
            )}
          </>
        ) : <p>Expected sẽ hiển thị khi lượt sinh có testcase hoàn chỉnh.</p>}
      </>
    ),
    execution: completed ? (
      <CaseExecution run={run} cases={scope} selectedCount={selected.length} pending={pending}
        active={tab === "execution"} profileRevision={profileRevision} onManage={onManage}
        onReview={() => goTo("expected")}
        onRun={async (inputs) => { if (await run.execute(null, inputs)) goTo("report"); }}
      />
    ) : <p>Chờ lượt sinh hoàn thành để thực thi.</p>,
    report: tab === "report" && (
      <CaseReport run={completed ? run : { ...run, runs: [] }} />
    ),
  };

  return (
    <section className="panel workflow">
      <div className="workflow-heading">
        <h2>Bộ testcase</h2>
        <span className="muted" aria-live="polite">{result.status} · {cases.length}/{result.total} ca</span>
        {running && <button type="button" onClick={onCancel}>Hủy</button>}
      </div>
      {result.error && <p role="alert" className="error">{result.error}</p>}
      <div className="workflow-tabs" role="tablist" aria-label="Quy trình kiểm thử" ref={tablist}
        onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setFocusedTab(null); }}
      >
        {tabs.map(([id, label], index) => (
          <button key={id} type="button" id={`workflow-tab-${id}`} role="tab"
            aria-selected={tab === id} aria-controls={`workflow-panel-${id}`}
            tabIndex={(focusedTab ?? tab) === id ? 0 : -1}
            onFocus={() => setFocusedTab(id)} onClick={() => setTab(id)}
            onKeyDown={(event) => handleTabKeys(event, index)}
          >
            {label}
          </button>
        ))}
      </div>
      {tabs.map(([id]) => (
        <section key={id} id={`workflow-panel-${id}`} role="tabpanel" tabIndex={0}
          aria-labelledby={`workflow-tab-${id}`} hidden={tab !== id}
        >
          {panels[id]}
        </section>
      ))}
    </section>
  );
}
