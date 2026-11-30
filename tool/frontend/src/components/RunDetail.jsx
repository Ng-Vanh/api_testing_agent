import React, { useState } from 'react';
import { api } from '../api/client';
import SuiteResults from './SuiteResults';
import BenchmarkResults from './BenchmarkResults';
import { Badge } from './Badge';
export { Badge } from './Badge';

const roles = { setup: 'Chuẩn bị', action: 'Thực thi', observation: 'Quan sát', cleanup: 'Dọn dữ liệu' };
function pretty(value) {
  let text = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
  if (text == null) return '—';
  try { if (typeof value === 'string') text = JSON.stringify(JSON.parse(text), null, 2); } catch {}
  return text.length > 50000 ? text.slice(0, 50000) + '\n… Tải báo cáo để xem toàn bộ.' : text;
}

export default function RunDetail({ detail, report, error, onSelectRun }) {
  const [cancelError, setCancelError] = useState('');
  const [cancelling, setCancelling] = useState(false);
  const [filters, setFilters] = useState({ operation: '', verdict: '' });
  if (!detail) return <section className="panel empty"><h2>{error ? 'Chưa tải được lượt chạy' : 'Kết quả kiểm thử'}</h2>
    <p role={error ? 'alert' : undefined}>{error || 'Chọn đặc tả và môi trường để bắt đầu. Request, response và kết luận sẽ xuất hiện tại đây.'}</p></section>;
  const active = ['queued', 'running'].includes(detail.run.status);
  const cases = detail.cases || [];
  const filteredIds = new Set(cases.filter(c => (!filters.operation || c.operation_id === filters.operation) && (!filters.verdict || c.verdict === filters.verdict)).map(c => c.case_id));
  const filtering = Boolean(cases.length && (filters.operation || filters.verdict));
  const traces = filtering ? detail.traces.filter(t => filteredIds.has(t.case_id)) : detail.traces;
  const assertionIds = new Set(traces.map(t => t.attempt_id));
  const assertions = (report?.assertions || []).filter(a => !filtering || assertionIds.has(a.assertion_id.split('.')[0]));
  async function cancel() {
    setCancelling(true); setCancelError('');
    try { await api(`/runs/${detail.run.run_id}/cancel`, { method: 'POST' }); }
    catch (e) { setCancelError(e.message); setCancelling(false); }
  }
  function download() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }));
    const a = document.createElement('a'); a.href = url; a.download = `run-${detail.run.run_id}.json`; a.click(); URL.revokeObjectURL(url);
  }
  return <section className="panel detail" aria-label="Chi tiết lượt chạy">
    <div className="detail-heading"><div><p className="eyebrow">LƯỢT KIỂM THỬ</p><h2 aria-live="polite"><Badge value={detail.run.status} /></h2>
      <code className="run-id">{detail.run.run_id}</code></div>
      <div className="actions">{active && detail.job.managed !== false && <button onClick={cancel} disabled={cancelling || detail.job.cancel_requested}>
        {cancelling || detail.job.cancel_requested ? 'Đã yêu cầu dừng' : 'Dừng lượt chạy'}</button>}
        <button onClick={download} disabled={!report}>Tải báo cáo</button></div></div>
    {report?.markdown_file && <p><a href={`/api/runs/${detail.run.run_id}/report.md`} download>Tải báo cáo Markdown</a></p>}
    {(error || cancelError || detail.job.error) && <p className="error" role="alert">{error || cancelError || detail.job.error}</p>}
    <div className="metrics"><div><span>Request đã ghi nhận</span><strong>{detail.traces.length}</strong></div>
      <div><span>Bước đã xử lý</span><strong>{detail.steps.length || detail.traces.filter(t => t.delivery === 'response_received').length}</strong></div><div><span>Kết luận</span><strong><Badge value={report?.verdict} /></strong></div></div>
    {report?.reasons.map((reason, i) => <p className="notice" key={i}>{reason}</p>)}
    <SuiteResults detail={detail} report={report} filters={filters} setFilters={setFilters} onSelectRun={onSelectRun} />
    <BenchmarkResults detail={detail} report={report} />
    {detail.steps.length > 0 && <><h3>Các bước trong kịch bản</h3><ol className="steps">{detail.steps.map(step =>
      <li key={step.step_id}><span><small>{roles[step.role]}</small><code>{step.step_id}</code></span><Badge value={step.verdict} />
        {step.reason && <p>{step.reason}</p>}</li>)}</ol></>}
    <h3>Request và response</h3>
    {detail.traces.length === 0 && <p className="muted">Chưa có request được gửi. Lượt chạy sẽ được worker xử lý.</p>}
    {traces.map(trace => <details className="trace" id={`attempt-${trace.attempt_id}`} key={trace.attempt_id}>
      <summary><span className="method">{trace.request.method}</span><span className="trace-url">{trace.request.url}</span>
        <span>{trace.response?.status || trace.delivery}</span></summary>
      <div className="trace-content"><p><code>{trace.attempt_id}</code> · {trace.elapsed_ms?.toFixed(1) || '—'} ms</p>
        <h4>Request</h4><pre>{pretty(trace.request)}</pre><h4>Response</h4><pre>{pretty(trace.response?.body ?? trace.error ?? trace.delivery)}</pre>
        <p className="field-hint">Các trường nhạy cảm đã được che trước khi lưu.</p></div></details>)}
    {assertions.length > 0 && <><h3>Kiểm tra response</h3><div className="table-wrap"><table className="assertion-table"><thead><tr><th>Assertion</th><th>Kết luận</th><th>Căn cứ / ghi chú</th></tr></thead>
      <tbody>{assertions.map(a => <tr key={a.assertion_id}><td><code>{a.assertion_id.split('.').slice(1).join('.')}</code></td><td><Badge value={a.verdict} /></td><td>{a.reason || (a.oracle?.basis === 'contract' ? 'OpenAPI contract' : 'Quy tắc nghiệp vụ')}
        {a.oracle && <details className="oracle-source"><summary>Nguồn oracle</summary><code>{a.oracle.source}</code></details>}</td></tr>)}</tbody></table></div></>}
  </section>;
}
