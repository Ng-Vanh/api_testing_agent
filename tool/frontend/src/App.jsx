import React, { useEffect, useState } from "react";
import { api } from "./api/client";
import CaseReview from "./components/CaseReview";
import CaseExecution from "./components/CaseExecution";

const post = (body) => ({ method: "POST", body: JSON.stringify(body) });
const pretty = (value) => JSON.stringify(value, null, 2);

export default function App() {
  const [specs, setSpecs] = useState([]),
    [spec, setSpec] = useState("");
  const [ops, setOps] = useState([]),
    [scope, setScope] = useState("");
  const [mode, setMode] = useState("schema-only"),
    [limit, setLimit] = useState(30),
    [seed, setSeed] = useState(13),
    [allocation, setAllocation] = useState("breadth");
  const [kinds, setKinds] = useState(["valid", "invalid", "boundary"]);
  const [preview, setPreview] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const [jobs, setJobs] = useState([]),
    [worker, setWorker] = useState(false),
    [model, setModel] = useState(null);
  const [id, setId] = useState(
    new URLSearchParams(location.search).get("generation") || "",
  );
  const [result, setResult] = useState(null),
    [filter, setFilter] = useState(""),
    [selected, setSelected] = useState([]);
  const options = {
    spec_id: spec,
    operations: scope ? [scope] : [],
    mode,
    allocation,
    seed: Number(seed),
    max_cases: Number(limit),
    kinds,
  };
  useEffect(() => {
    let live = true;
    async function refresh() {
      try {
        const [s, j, h, c, r] = await Promise.all([
          api("/specs"),
          api("/generations"),
          api("/health"),
          api("/capabilities"),
          id ? api("/generations/" + id) : null,
        ]);
        if (live) {
          setSpecs(s);
          setSpec((old) => old || s[0]?.id || "");
          setJobs(j);
          setWorker(h.worker.active);
          setModel(c.llm);
          setResult(r);
        }
      } catch (e) {
        if (live) setError(e.message);
      }
    }
    refresh();
    const timer = setInterval(refresh, 2000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [id]);
  useEffect(() => {
    let live = true;
    setScope("");
    setOps([]);
    if (spec)
      api("/specs/" + spec)
        .then((r) => {
          if (live) setOps(r.operations);
        })
        .catch((e) => setError(e.message));
    return () => {
      live = false;
    };
  }, [spec]);
  useEffect(
    () => setPreview(null),
    [spec, scope, limit, seed, kinds, mode, allocation],
  );
  function choose(key) {
    setResult(null);
    setSelected([]);
    setFilter("");
    setId(key);
    history.replaceState({}, "", "?generation=" + encodeURIComponent(key));
  }
  async function act(fn) {
    setError("");
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const running = result && ["queued", "running"].includes(result.status);
  return (
    <main>
      <header className="page-header">
        <div>
          <h1>Sinh testcase từ OpenAPI</h1>
          <p>Tải đặc tả để phân tích, xem testcase và xuất bộ kiểm thử.</p>
        </div>
        <span>Worker {worker ? "đang hoạt động" : "chưa sẵn sàng"}</span>
      </header>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <div className="workspace">
        <aside>
          <form
            className="panel run-form"
            onSubmit={(e) => {
              e.preventDefault();
              act(async () =>
                choose((await api("/generations", post(options))).id),
              );
            }}
          >
            <label htmlFor="upload">Tải OpenAPI JSON hoặc YAML</label>
            <input
              id="upload"
              type="file"
              accept=".json,.yaml,.yml"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files[0];
                if (file)
                  act(async () => {
                    const s = await api(
                      "/specs",
                      post({ name: file.name, content: await file.text() }),
                    );
                    setSpecs((old) => [s, ...old.filter((x) => x.id !== s.id)]);
                    setSpec(s.id);
                  });
              }}
            />
            <label htmlFor="spec">Đặc tả</label>
            <select
              id="spec"
              value={spec}
              onChange={(e) => setSpec(e.target.value)}
            >
              {!specs.length && <option>Chưa có đặc tả</option>}
              {specs.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            <label htmlFor="op">Phạm vi</label>
            <select
              id="op"
              value={scope}
              onChange={(e) => setScope(e.target.value)}
            >
              <option value="">Tất cả operation ({ops.length})</option>
              {ops.map((o) => (
                <option key={o.operation_id} value={o.operation_id}>
                  {o.method} {o.path}
                </option>
              ))}
            </select>
            <fieldset>
              <legend>Loại testcase</legend>
              {["valid", "invalid", "boundary"].map((k) => (
                <label key={k}>
                  <input
                    type="checkbox"
                    checked={kinds.includes(k)}
                    onChange={() =>
                      setKinds((old) =>
                        old.includes(k)
                          ? old.filter((x) => x !== k)
                          : [...old, k],
                      )
                    }
                  />
                  {k}
                </label>
              ))}
            </fieldset>
            <label htmlFor="mode">Phương pháp</label>
            <select
              id="mode"
              value={mode}
              onChange={(e) => setMode(e.target.value)}
            >
              <option>schema-only</option>
              <option disabled={!model?.configured} value="llm-assisted">
                LLM · {model?.model || "chưa cấu hình"}
              </option>
            </select>
            <label htmlFor="allocation">Phân bổ ngân sách</label>
            <select
              id="allocation"
              value={allocation}
              onChange={(e) => setAllocation(e.target.value)}
            >
              <option value="breadth">Phủ nhiều operation trước</option>
              <option value="depth">Cân bằng valid, invalid và boundary</option>
            </select>
            <label htmlFor="limit">Số ca tối đa</label>
            <input
              id="limit"
              type="number"
              required
              min="1"
              max="500"
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
            />
            <label htmlFor="seed">Seed</label>
            <input
              id="seed"
              type="number"
              required
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
            />
            <button
              type="button"
              disabled={busy || !spec || !kinds.length}
              onClick={() =>
                act(async () =>
                  setPreview(await api("/generation-plan", post(options))),
                )
              }
            >
              Xem trước mục tiêu
            </button>
            {preview && (
              <details open>
                <summary>
                  {preview.targets.length} / {preview.available} mục tiêu
                </summary>
                {!!preview.plan?.budget_excluded && (
                  <p>
                    {preview.plan.budget_excluded} mục tiêu ngoài giới hạn số
                    ca.
                  </p>
                )}
                <ul>
                  {preview.targets.map((t) => (
                    <li key={t.target_id}>{t.description}</li>
                  ))}
                </ul>
              </details>
            )}
            <button
              className="primary"
              disabled={busy || !spec || !kinds.length}
            >
              Sinh testcase
            </button>
          </form>
          <section className="panel history">
            <h2>Lịch sử sinh</h2>
            {jobs.map((j) => (
              <button key={j.id} onClick={() => choose(j.id)}>
                {j.id.slice(0, 8)} · {j.status}
              </button>
            ))}
          </section>
        </aside>
        <section className="panel">
          <h2>Bộ testcase</h2>
          {result ? (
            <>
              <p>
                {result.status} · {result.cases.length}/{result.total} ca
              </p>
              {result.error && <p role="alert">{result.error}</p>}
              {running ? (
                <button
                  onClick={() =>
                    act(() => api("/generations/" + id + "/cancel", post({})))
                  }
                >
                  Hủy
                </button>
              ) : (
                <p>
                  {["json", "csv", "postman", "environment"].map((fmt) => (
                    <React.Fragment key={fmt}>
                      <a
                        download
                        href={
                          "/api/generations/" +
                          id +
                          "/export?format=" +
                          fmt +
                          "&ids=" +
                          selected.join(",")
                        }
                      >
                        Tải {fmt.toUpperCase()}
                      </a>
                      {" · "}
                    </React.Fragment>
                  ))}
                  {selected.length
                    ? selected.length + " ca đã chọn"
                    : "Tất cả ca"}
                </p>
              )}
              {result.status === "completed" && (
                <CaseExecution key={id} generationId={id} selected={selected} />
              )}
              {result.llm && (
                <p>
                  LLM · {result.llm.calls} calls · {result.llm.tokens} token ·{" "}
                  {result.llm.errors} lỗi
                </p>
              )}
              {result.plan && (
                <p>
                  {result.plan.selected} / {result.plan.available} mục tiêu được
                  chọn
                  {result.plan.budget_excluded > 0 &&
                    ` · ${result.plan.budget_excluded} ngoài giới hạn số ca`}
                </p>
              )}
              <label>
                Lọc ca theo operation, loại hoặc trạng thái{" "}
                <input
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                />
              </label>
              {result.cases
                .filter((c) =>
                  [c.operation_id, c.intent, c.readiness, c.feasibility?.status]
                    .join(" ")
                    .toLowerCase()
                    .includes(filter.toLowerCase()),
                )
                .map((c) => (
                  <article key={c.case_id}>
                    <label>
                      <input
                        type="checkbox"
                        checked={selected.includes(c.case_id)}
                        onChange={() =>
                          setSelected((old) =>
                            old.includes(c.case_id)
                              ? old.filter((k) => k !== c.case_id)
                              : [...old, c.case_id],
                          )
                        }
                      />{" "}
                      Chọn ca {c.case_id.slice(0, 8)}
                    </label>
                    <details>
                      <summary>
                        {c.method} {c.path} · {c.intent} · {c.readiness}
                        {c.feasibility && ` · ${c.feasibility.status}`}
                      </summary>
                      <p>{c.objective}</p>
                      <pre>{pretty(c)}</pre>
                    </details>
                    {!running && <CaseReview generationId={id} testCase={c} />}
                  </article>
                ))}
            </>
          ) : (
            <p>Chọn một lượt sinh hoặc tải đặc tả để bắt đầu.</p>
          )}
        </section>
      </div>
    </main>
  );
}
