import React, { useState } from 'react';
import { api } from '../api/client';
import { Badge } from './Badge';

export default function SuiteResults({ detail, report, filters, setFilters, onSelectRun }) {
  const [dimension, setDimension] = useState('all');
  const [limit, setLimit] = useState(20);
  const [replayBusy, setReplayBusy] = useState(false);
  const [replayError, setReplayError] = useState('');
  const coverage = detail.coverage || {};
  const cases = detail.cases || [];
  const defects = report?.defects || detail.defects || [];
  if (!cases.length && !coverage.targets?.length) return null;
  const shown = cases.filter(c => (!filters.operation || c.operation_id === filters.operation) && (!filters.verdict || c.verdict === filters.verdict));
  const targets = (coverage.targets || []).filter(t => dimension === 'all' || t.dimension === dimension);
  const dimensions = report?.metrics?.coverage_by_dimension;
  async function replay() {
    setReplayBusy(true); setReplayError('');
    try { const created = await api(`/runs/${detail.run.run_id}/replay`, { method: 'POST' }); onSelectRun(created.run_id); }
    catch (e) { setReplayError(e.message); setReplayBusy(false); }
  }
  return <div className="suite-results">
    <h3>Độ phủ runtime</h3>
    <p className="field-hint">Sinh ca → thực thi đúng ý định → kiểm tra bằng oracle tin cậy. Verified gồm cả vi phạm được xác minh; đây không phải độ chính xác benchmark.</p>
    <div className="metrics"><div><span>Đã sinh / tổng mục tiêu</span><strong>{coverage.generated?.length || 0} / {coverage.total_targets || 0}</strong></div>
      <div><span>Đã thực thi</span><strong>{coverage.executed?.length || 0}</strong></div><div><span>Đã xác minh</span><strong>{coverage.verified?.length || 0}</strong></div></div>
    {dimensions && <div className="table-wrap"><table><thead><tr><th>Loại mục tiêu</th><th>Thực thi / tổng</th><th>Xác minh / tổng</th></tr></thead><tbody>
      {Object.entries(dimensions).map(([name, value]) => <tr key={name}><td>{name}</td><td>{value.executed} / {value.denominator}</td><td>{value.verified} / {value.denominator}</td></tr>)}
    </tbody></table></div>}
    <details className="coverage-targets"><summary>Mục tiêu và bằng chứng</summary>
      <label htmlFor="coverage-dimension">Loại độ phủ</label><select id="coverage-dimension" value={dimension} onChange={e => { setDimension(e.target.value); setLimit(20); }}>
        <option value="all">Tất cả</option>{['operation', 'parameter', 'boundary', 'intent', 'status', 'sequence'].map(d => <option key={d}>{d}</option>)}
      </select>
      <ul className="target-list">{targets.slice(0, limit).map(t => <li key={t.target_id}><code>{t.operation_id}</code> · {t.dimension} · {t.intent}
        <small>{JSON.stringify(t.selector)}</small><span>{coverage.verified?.includes(t.target_id) ? 'Đã xác minh' : coverage.executed?.includes(t.target_id) ? 'Đã thực thi' : coverage.generated?.includes(t.target_id) ? 'Đã sinh' : 'Chưa bao phủ'}</span>
        {(coverage.evidence?.[t.target_id] || []).map((e, i) => <small key={i}>Case <a href={`#case-${e.case_id}`}>{e.case_id}</a> · {e.verdict} · {e.attempt_ids.length} attempt</small>)}</li>)}</ul>
      {limit < targets.length && <button onClick={() => setLimit(n => n + 20)}>Xem thêm mục tiêu ({targets.length - limit})</button>}
    </details>
    <h3>Test case ({cases.length})</h3>
    <div className="case-filters"><div><label htmlFor="filter-operation">Lọc operation</label><select id="filter-operation" value={filters.operation} onChange={e => setFilters(v => ({ ...v, operation: e.target.value }))}>
      <option value="">Tất cả operation</option>{[...new Set(cases.map(c => c.operation_id))].map(op => <option key={op}>{op}</option>)}</select></div>
      <div><label htmlFor="filter-verdict">Lọc kết luận</label><select id="filter-verdict" value={filters.verdict} onChange={e => setFilters(v => ({ ...v, verdict: e.target.value }))}>
        <option value="">Tất cả kết luận</option>{['PASS', 'FAIL', 'UNKNOWN', 'BLOCKED', 'ERROR', 'SKIPPED'].map(v => <option key={v}>{v}</option>)}</select></div></div>
    <p className="field-hint">{shown.length} / {cases.length} ca phù hợp. Bộ lọc cũng áp dụng cho trace và assertion bên dưới.</p>
    {shown.map(c => <details className="case-card" id={`case-${c.case_id}`} key={c.case_id}><summary><code>{c.operation_id}</code><span>{c.intent}</span><Badge value={c.verdict || 'Đang sinh'} /></summary>
      <p>{c.description}</p><code>{c.case_id}</code><p>Kiểm tra ý định: {c.intent_valid ? 'Đạt' : 'Chưa đạt'}</p>
      {(c.reasons || [c.reason]).filter(Boolean).map((r, i) => <p className="notice" key={i}>{r}</p>)}
      {c.assertions?.filter(a => a.verdict !== 'PASS').map(a => <p key={a.assertion_id}><Badge value={a.verdict} /> {a.reason || a.oracle?.source}</p>)}
      {c.attempt_ids?.map(id => <p key={id}><a href={`#attempt-${id}`}>Xem attempt {id}</a></p>)}
      <details><summary>Kế hoạch thực thi</summary><pre>{JSON.stringify(c.plan, null, 2)}</pre></details>
    </details>)}
    <h3>Lỗi và khả năng tái hiện ({defects.length})</h3>
    {defects.length === 0 && <p className="muted">Chưa có vi phạm oracle tin cậy. UNKNOWN không được gắn nhãn defect.</p>}
    {defects.map(d => <details className="case-card" key={d.defect_id}><summary><code>{d.operation_id}</code><span>{d.status}</span></summary>
      <p>{d.check}</p><p>{d.replay_reason}</p><p>Nguồn oracle: <code>{d.oracle.source}</code></p>
      {d.source_run_id && <p><a href={`?run=${d.source_run_id}`}>Mở lượt chạy gốc</a></p>}
      {(d.replay_evidence?.length ? d.replay_evidence : d.evidence).map((e, i) => <p key={i}><a href={`#case-${e.case_id}`}>Case {e.case_id}</a> · <code>{e.assertion_id}</code></p>)}
    </details>)}
    {defects.length > 0 && <><p className="field-hint">Replay tạo lượt chạy mới, reset DB tạm thuộc tool và kiểm tra cùng seed/spec/snapshot. Chỉ khả dụng khi lượt gốc đã bắt đầu từ reset.</p>
      <button disabled={!detail.replay_available || replayBusy || ['queued', 'running'].includes(detail.run.status)} onClick={replay}>{replayBusy ? 'Đang xếp hàng…' : 'Reset và replay lỗi'}</button>
      {replayError && <p role="alert" className="error">{replayError}</p>}</>}
    {report?.metrics && <p className="field-hint">Thời gian: {report.duration_seconds.toFixed(2)} s · {report.metrics.unique_attempts} attempt · {report.metrics.llm_calls} LLM call. Nhãn benchmark: chưa đánh giá.</p>}
    {detail.decisions?.length > 0 && <details className="planner-log"><summary>Quyết định planner ({detail.decisions.length})</summary><ol>{detail.decisions.map(d => <li key={d.index}><code>{d.action}</code> · seed {d.seed}<p>{d.reason}</p></li>)}</ol></details>}
  </div>;
}
