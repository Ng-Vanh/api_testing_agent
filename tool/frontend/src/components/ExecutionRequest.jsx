import React, { useId } from "react";

function fill(value, values) {
  if (Array.isArray(value)) return value.map((entry) => fill(entry, values));
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([key, entry]) => [key, fill(entry, values)]));
  }
  const variable = typeof value === "string" && value.match(/^\{\{(.+)\}\}$/);
  return variable && Object.hasOwn(values, variable[1]) ? values[variable[1]] : value;
}

export default function ExecutionRequest({
  testCase, values, entries, baseUrl, authMessage, onChange,
}) {
  const inputPrefix = useId();
  const request = fill(testCase.request ?? {}, values);
  const path = testCase.path.replace(/\{([^{}]+)\}/g, (placeholder, key) => {
    const value = request.path?.[key];
    return value == null || /^\{\{.+\}\}$/.test(value) ? placeholder : encodeURIComponent(value);
  });
  const query = new URLSearchParams(request.query ?? {}).toString();
  const url = `${baseUrl?.replace(/\/+$/, "") ?? ""}${path}${query ? `?${query}` : ""}`;
  const expectedStatus = testCase.review?.assertions.find(({ kind }) => kind === "status")?.expected;

  return (
    <article className="case-card execution-request">
      <h4><strong>{testCase.method}</strong> <code>{testCase.path}</code></h4>
      <p className="field-hint">
        {testCase.operation_id} · {testCase.intent}
        {expectedStatus && ` · Expected HTTP ${expectedStatus}`}
      </p>
      <p className="execution-url"><code>{url}</code></p>
      {authMessage && <p className="field-hint">{authMessage}</p>}
      {entries.map(({ name, kind, raw, fallback, issue, sensitive }, index) => {
        const description = `${inputPrefix}-${index}`;
        return (
          <div key={name}>
            <label>
              {name} <small>({kind === "integer" ? "số nguyên" : "chuỗi"})</small>
              <input
                value={raw}
                inputMode={kind === "integer" ? "numeric" : undefined}
                disabled={sensitive}
                aria-describedby={issue ? description : undefined}
                aria-invalid={!!issue}
                placeholder={fallback != null ? `Giá trị từ profile: ${fallback}` : "Nhập giá trị cho lượt chạy"}
                onChange={(event) => onChange(testCase.case_id, name, event.target.value)}
              />
            </label>
            {issue && <p className="field-hint" id={description}>{issue}</p>}
          </div>
        );
      })}
      {!Object.keys(request).length && <p className="field-hint">Ca này không có tham số.</p>}
      {!!Object.keys(request).length && (
        <details>
          <summary>Tham số request</summary>
          <pre tabIndex={0}>{JSON.stringify(request, null, 2)}</pre>
        </details>
      )}
    </article>
  );
}
