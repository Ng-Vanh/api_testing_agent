import React, { useEffect, useState } from "react";
import { api } from "./api/client";
import EnvironmentProfiles from "./components/EnvironmentProfiles";
import GenerationWorkspace from "./components/GenerationWorkspace";
import ObligationWorkspace from "./components/ObligationWorkspace";
import SpecPicker from "./components/SpecPicker";

const post = (body) => ({ method: "POST", body: JSON.stringify(body) });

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
  const [result, setResult] = useState(null);
  const [view, setView] = useState(
    new URLSearchParams(location.search).has("obligations") ? "obligations" : "cases",
  );
  const [manageProfiles, setManageProfiles] = useState(false);
  const [profileRevision, setProfileRevision] = useState(0);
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
    if (key === id) return;
    setResult(null);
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
  function show(next) {
    setView(next);
    history.replaceState({}, "", next === "obligations"
      ? "?obligations"
      : id ? "?generation=" + encodeURIComponent(id) : location.pathname);
  }
  const picker = (
    <SpecPicker specs={specs} spec={spec} disabled={busy} act={act} onChoose={setSpec}
      onUploaded={(added) => {
        setSpecs((old) => [added, ...old.filter((item) => item.id !== added.id)]);
        setSpec(added.id);
      }}
    />
  );
  return (
    <main>
      <header className="page-header">
        <div>
          <h1>{view === "cases" ? "Sinh testcase từ OpenAPI" : "Nghĩa vụ kiểm thử"}</h1>
          <nav className="actions" aria-label="Chế độ kiểm thử">
            <button type="button" aria-current={view === "cases" ? "page" : undefined}
              onClick={() => show("cases")}>Testcase một request</button>
            <button type="button" aria-current={view === "obligations" ? "page" : undefined}
              onClick={() => show("obligations")}>Nghĩa vụ nhiều bước</button>
          </nav>
        </div>
        <div className="actions header-actions">
          <span>Worker {worker ? "đang hoạt động" : "chưa sẵn sàng"}</span>
          <button type="button" onClick={() => setManageProfiles(true)}>Môi trường</button>
        </div>
      </header>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {view === "obligations" && (
        <ObligationWorkspace spec={spec} picker={picker} model={model}
          profileRevision={profileRevision} onManage={() => setManageProfiles(true)} />
      )}
      {view === "cases" && <div className="workspace">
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
            {picker}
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
        {result ? (
          <GenerationWorkspace
            key={result.id}
            result={result}
            profileRevision={profileRevision}
            onManage={() => setManageProfiles(true)}
            onCancel={() => act(() => api("/generations/" + id + "/cancel", post({})))}
          />
        ) : (
          <section className="panel">
            <h2>Bộ testcase</h2>
            <p>{id ? "Đang tải lượt sinh…" : "Chọn một lượt sinh hoặc tải đặc tả để bắt đầu."}</p>
          </section>
        )}
      </div>}
      {manageProfiles && (
        <EnvironmentProfiles onClose={() => setManageProfiles(false)}
          onSaved={() => setProfileRevision((revision) => revision + 1)} />
      )}
    </main>
  );
}
