import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import ExecutionRequest from "./ExecutionRequest";

const sensitiveKeys = new Set([
  "authorization", "proxy_authorization", "cookie", "set_cookie", "password",
  "token", "access_token", "refresh_token", "api_key", "apikey", "secret", "x_api_key",
]);

function describeCase(testCase, draft, profile) {
  const overrides = Object.create(null);
  const values = Object.create(null);
  const entries = Object.entries(testCase.variables ?? {}).map(([name, kind]) => {
    const raw = Object.hasOwn(draft ?? {}, name) ? draft[name] : "";
    const fixture = Object.hasOwn(profile?.fixtures ?? {}, name) ? profile.fixtures[name] : null;
    const usableFixture = kind === "integer" ? Number.isSafeInteger(fixture) :
      typeof fixture === "string" && fixture !== "";
    const fallback = usableFixture ? fixture : null;
    const sensitive = sensitiveKeys.has(name.toLowerCase().replaceAll("-", "_"));
    const value = raw.trim() && kind === "integer" && /^-?\d+$/.test(raw.trim())
      ? Number(raw)
      : raw;
    let issue = "";
    if (sensitive) issue = "Giá trị nhạy cảm. Dùng xác thực từ profile cho Bearer token.";
    else if (!raw.trim() && fallback == null) issue = "Cần nhập giá trị.";
    else if (raw.trim() && kind === "integer" && !Number.isSafeInteger(value)) issue = "Cần nhập số nguyên hợp lệ.";
    if (!issue && raw.trim()) overrides[name] = value;
    if (!issue) values[name] = raw.trim() ? value : fallback;
    return { name, kind, raw, fallback, issue, sensitive };
  });

  const security = testCase.security ?? [];
  const authRequired = security.length > 0 && security.every((group) => Object.keys(group).length);
  const bearer = authRequired && security.some((group) => {
    const schemes = Object.keys(group);
    return schemes.length === 1 && testCase.security_schemes?.[schemes[0]]?.scheme?.toLowerCase() === "bearer";
  });
  const authReady = bearer && profile && profile.auth_mode !== "none";
  let authMessage;
  if (authRequired) {
    authMessage = bearer
      ? authReady ? "Xác thực · Bearer từ profile" : "Cần cấu hình Bearer token trong profile."
      : "Kiểu xác thực của ca này chưa được runner hỗ trợ.";
  }
  const blocked = entries.some((entry) => entry.issue) || (authRequired && !authReady);
  return { testCase, entries, overrides, values, authMessage, blocked };
}

export default function CaseExecution({
  run, cases, selectedCount, pending, active, profileRevision, onManage, onReview, onRun,
}) {
  const [draft, setDraft] = useState({});
  const [profileState, setProfileState] = useState(null);
  const profileKey = `${run.environment}:${profileRevision}`;
  const current = profileState?.key === profileKey ? profileState : null;
  const profile = current?.profile;
  const requests = cases.map((testCase) => describeCase(testCase, draft[testCase.case_id], profile));
  const missing = requests.filter(({ testCase, blocked }) => blocked && testCase.review?.review_status === "approved").length;
  const label = selectedCount ? `Chạy ${selectedCount} ca đã chọn` : "Chạy bộ ca";

  useEffect(() => {
    if (!active || !run.environment) return;
    const controller = new AbortController();
    api(`/testing/environments/${encodeURIComponent(run.environment)}`, { signal: controller.signal })
      .then((loaded) => { if (!controller.signal.aborted) setProfileState({ key: profileKey, profile: loaded }); })
      .catch((error) => { if (!controller.signal.aborted) setProfileState({ key: profileKey, error: error.message }); });
    return () => controller.abort();
  }, [active, profileKey, run.environment]);

  function changeValue(caseId, name, value) {
    setDraft((previous) => ({ ...previous, [caseId]: { ...previous[caseId], [name]: value } }));
  }

  function submit(event) {
    event.preventDefault();
    const inputs = Object.fromEntries(requests
      .filter(({ overrides }) => Object.keys(overrides).length)
      .map(({ testCase, overrides }) => [testCase.case_id, overrides]));
    onRun(inputs);
  }

  return (
    <>
      <div className="workflow-heading execution-heading">
        <h3>Thực thi testcase</h3>
        <button type="button" onClick={onManage}>Cấu hình profile</button>
      </div>
      {run.listError && <p role="alert" className="error">{run.listError}</p>}
      {run.actionError && <p role="alert" className="error">{run.actionError}</p>}
      {current?.error && <p role="alert" className="error">{current.error}</p>}
      {!run.environments && !run.listError && <p role="status">Đang tải môi trường thử nghiệm…</p>}
      {run.environments?.length === 0 && <p>Hãy tạo profile để chọn môi trường chạy.</p>}
      {!!run.environments?.length && (
        <label>
          Môi trường thử nghiệm
          <select value={run.environment} onChange={(event) => run.setEnvironment(event.target.value)}>
            {run.environments.map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>
      )}
      {run.environment && !current && <p role="status">Đang tải cấu hình profile…</p>}
      {pending > 0 && (
        <div className="notice">
          <p>{pending} ca chưa duyệt expected sẽ nhận UNKNOWN.</p>
          <button type="button" onClick={onReview}>Mở tab Expected</button>
        </div>
      )}
      <form onSubmit={submit}>
        <h4>{cases.length} ca trong lượt chạy</h4>
        {active && requests.map(({ testCase, ...request }) => (
          <ExecutionRequest key={testCase.case_id} testCase={testCase} {...request}
            baseUrl={profile?.base_url} onChange={changeValue} />
        ))}
        {!!missing && <p className="notice">{missing} ca cần bổ sung đầu vào hoặc xác thực.</p>}
        <button className="primary workflow-action" type="submit"
          disabled={run.busy || !cases.length || !profile || missing > 0}
        >
          {run.busy ? "Đang gửi lượt chạy…" : label}
        </button>
      </form>
    </>
  );
}
