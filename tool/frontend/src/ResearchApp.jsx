import React, { useEffect, useState } from 'react';
import { api } from './api/client';
import { useRun } from './hooks/useRun';
import RunForm from './components/RunForm';
import RunDetail, { Badge } from './components/RunDetail';

export default function App() {
  const [catalog, setCatalog] = useState({ profiles: [], specs: [], scenarios: [], runs: [] });
  const [health, setHealth] = useState(null);
  const [specId, setSpecId] = useState('');
  const [capabilities, setCapabilities] = useState(null);
  const [operations, setOperations] = useState([]);
  const [runId, setRunId] = useState(() => new URLSearchParams(window.location.search).get('run'));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const { detail, report, error: runError } = useRun(runId);
  useEffect(() => {
    let disposed = false;
    let timer;
    async function refresh() {
      try {
        const [profiles, specs, runs, current, caps] = await Promise.all([
          api('/profiles'), api('/specs'), api('/runs'), api('/health'), api('/capabilities')]);
        if (!disposed) { setCatalog(value => ({ ...value, profiles, specs, runs })); setCapabilities(caps); setHealth(current); setError('');
          setSpecId(value => specs.some(s => s.id === value) ? value : specs[0]?.id || ''); }
      } catch (e) { if (!disposed) { setError(e.message); setHealth(null); } }
      if (!disposed) timer = setTimeout(refresh, 2000);
    }
    refresh();
    return () => { disposed = true; clearTimeout(timer); };
  }, []);
  useEffect(() => {
    let disposed = false;
    setOperations([]);
    if (!specId) return;
    Promise.all([api(`/specs/${specId}`), api(`/scenarios?spec_id=${encodeURIComponent(specId)}`)]).then(([data, scenarios]) => { if (!disposed) { setOperations(data.operations); setCatalog(value => ({ ...value, scenarios })); } })
      .catch(e => { if (!disposed) setError(e.message); });
    return () => { disposed = true; };
  }, [specId]);
  function selectRun(id) {
    setRunId(id);
    const url = new URL(window.location.href); url.searchParams.set('run', id); window.history.replaceState({}, '', url);
  }
  async function start(payload) {
    setBusy(true);
    try { const created = await api('/runs', { method: 'POST', body: JSON.stringify(payload) }); selectRun(created.run_id); }
    finally { setBusy(false); }
  }
  async function upload(name, content) {
    const saved = await api('/specs', { method: 'POST', body: JSON.stringify({ name, content }) });
    setCatalog(value => ({ ...value, specs: [...value.specs.filter(s => s.id !== saved.id), { id: saved.id, name }] }));
    setSpecId(saved.id);
  }
  return <main>
    <header className="page-header"><div><p className="eyebrow">API TESTING TOOL</p><h1>Kiểm thử API</h1>
      <p className="subtitle">Chọn đặc tả, chạy kịch bản và kiểm tra bằng chứng của từng request.</p></div>
      <div className="system-status"><span className={`connection ${health ? 'online' : ''}`}>{health ? 'API đã kết nối' : 'Đang kết nối API'}</span>
        <span>{health?.worker.active ? 'Worker đang hoạt động' : 'Worker chưa hoạt động'}</span></div></header>
    {error && <p className="error" role="alert">Không tải được dữ liệu: {error}</p>}
    {health && !health.worker.active && <p className="notice" role="status">Chưa có worker hoạt động. Lượt kiểm thử mới sẽ chờ trong hàng đợi.</p>}
    <div className="workspace"><aside><RunForm {...catalog} capabilities={capabilities} operations={operations} specId={specId} setSpecId={setSpecId} onRun={start} onUpload={upload} busy={busy} />
      <section className="panel history"><h2>Lượt chạy gần đây</h2>{catalog.runs.length === 0 ? <p className="muted">Chưa có lịch sử kiểm thử.</p> :
        <ul>{catalog.runs.map(run => <li key={run.run_id}><button className={run.run_id === runId ? 'selected' : ''} onClick={() => selectRun(run.run_id)}>
          <code>{run.run_id.slice(0, 12)}</code><Badge value={run.status} /><small>{new Date(run.created_at).toLocaleString('vi-VN')}</small></button></li>)}</ul>}</section>
    </aside><RunDetail key={runId || 'empty'} detail={detail} report={report} error={runError} onSelectRun={selectRun} /></div>
  </main>;
}
