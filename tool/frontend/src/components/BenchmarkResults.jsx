import React, { useEffect, useState } from 'react';
import { api } from '../api/client';

export default function BenchmarkResults({ detail, report }) {
  const [evaluation, setEvaluation] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const runId = detail.run.run_id;
  useEffect(() => {
    let disposed = false;
    api(`/runs/${runId}/evaluation`).then(value => { if (!disposed) setEvaluation(value); }).catch(() => {});
    return () => { disposed = true; };
  }, [runId]);
  async function evaluate() {
    setBusy(true); setError('');
    try { setEvaluation(await api(`/runs/${runId}/evaluate`, { method: 'POST' })); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  function download() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(evaluation, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a'); link.href = url; link.download = `evaluation-${runId}.json`; link.click(); URL.revokeObjectURL(url);
  }
  if (!detail.benchmark_available) return null;
  return <section className="benchmark-results" aria-label="Đánh giá benchmark độc lập"><h3>Đánh giá benchmark độc lập</h3>
    <p className="field-hint">Chấm sau khi kết thúc run. Nhãn benchmark không được đưa vào bộ sinh; chỉ oracle approved và đủ bằng chứng đi vào mẫu số.</p>
    <div className="actions"><button disabled={!report || busy} onClick={evaluate}>{busy ? 'Đang đánh giá…' : 'Chấm benchmark'}</button>
      {evaluation && <button onClick={download}>Tải kết quả đánh giá</button>}</div>
    {error && <p className="error" role="alert">{error}</p>}
    {evaluation && <><p className={evaluation.official_ground_truth_available ? 'field-hint' : 'notice'}>
      {evaluation.catalog.approved_ready} / {evaluation.catalog.total} nghĩa vụ approved và sẵn sàng; {evaluation.catalog.excluded} mục loại khỏi mẫu số.
      {!evaluation.official_ground_truth_available && ' Chưa có ground truth được duyệt; các metric phụ thuộc nhãn chưa khả dụng.'}</p>
      <div className="table-wrap"><table><thead><tr><th>Metric</th><th>Kết quả</th><th>Tử số / mẫu số</th></tr></thead><tbody>
        {Object.entries(evaluation.metrics).map(([name, metric]) => <tr key={name}><td>{name}</td><td>{metric.value == null ? 'Chưa khả dụng' : metric.unit === 'seconds' ? `${metric.value.toFixed(2)} s` : `${(metric.value * 100).toFixed(1)}%`}</td><td>{metric.denominator == null ? '—' : `${metric.numerator} / ${metric.denominator}`}</td></tr>)}
      </tbody></table></div>
      <p className="field-hint">{evaluation.abstentions} kết luận abstain; {evaluation.unscorable.length} mục/case chưa chấm được. Xem JSON để đối chiếu từng phép ghép nghĩa vụ.</p>
    </>}
  </section>;
}
