import React, { useEffect, useState } from 'react';
import { api } from '../api/client';

export default function RunForm({ profiles, specs, operations, scenarios, capabilities, specId, setSpecId, onRun, onUpload, busy }) {
  const [profileId, setProfileId] = useState('');
  const [operationId, setOperationId] = useState('');
  const [mode, setMode] = useState('operation');
  const [scenarioId, setScenarioId] = useState('');
  const [generationMode, setGenerationMode] = useState('schema-only');
  const [uploading, setUploading] = useState(false);
  const [localError, setLocalError] = useState('');
  const [suiteOperation, setSuiteOperation] = useState('all');
  const [maxCases, setMaxCases] = useState(30);
  const [seed, setSeed] = useState(0);
  const [includeScenario, setIncludeScenario] = useState(false);
  const [reset, setReset] = useState(false);
  const [preview, setPreview] = useState(null);
  const [previewing, setPreviewing] = useState(false);
  const target = profiles.find(p => p.id === profileId) || profiles[0];
  const candidates = operations.filter(o => o.method === 'GET' && !o.path.includes('{'));
  const operation = candidates.find(o => o.operation_id === operationId) || candidates[0];
  const scenario = scenarios.find(s => s.id === scenarioId) || scenarios[0];
  const canRun = target && specId && (mode === 'suite' ? operations.length > 0 && maxCases >= 1 && maxCases <= 500 : mode === 'operation' ? operation : scenario && target.allow_writes);
  useEffect(() => { setPreview(null); }, [specId, target?.id, mode, generationMode, suiteOperation, maxCases, seed, includeScenario, reset]);
  useEffect(() => { setSuiteOperation('all'); setIncludeScenario(false); }, [specId, target?.id]);
  useEffect(() => { setReset(false); }, [target?.id]);
  function payload() {
    return { spec_id: specId, profile_id: target.id, ...(mode === 'suite' ? {
      suite: { mode: generationMode, operations: suiteOperation === 'all' ? [] : [suiteOperation], max_cases: Number(maxCases), seed: Number(seed),
        scenario_ids: includeScenario && scenario ? [scenario.id] : [], reset_before_run: Boolean(reset && target.reset_available) }
    } : mode === 'operation' ? { operation_id: operation.operation_id } : { scenario_id: scenario.id }) };
  }
  async function showPreview() {
    setPreviewing(true); setLocalError('');
    try { setPreview(await api('/preview', { method: 'POST', body: JSON.stringify(payload()) })); }
    catch (e) { setLocalError(e.message); }
    finally { setPreviewing(false); }
  }
  async function upload(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setLocalError(''); setUploading(true);
    try {
      if (file.size > 5 * 1024 * 1024) throw new Error('Đặc tả tối đa 5 MiB.');
      await onUpload(file.name, await file.text());
    } catch (e) { setLocalError(e.message); }
    finally { setUploading(false); event.target.value = ''; }
  }
  async function submit(event) {
    event.preventDefault(); setLocalError('');
    if (!canRun) return;
    try {
      await onRun(payload());
    } catch (e) { setLocalError(e.message); }
  }
  return <form onSubmit={submit} className="panel run-form">
    <div className="section-heading"><span className="step-number">01</span><h2>Cấu hình kiểm thử</h2></div>
    <label htmlFor="spec">Đặc tả OpenAPI</label>
    <select id="spec" value={specId} onChange={e => setSpecId(e.target.value)}>
      {specs.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
    </select>
    <label className="upload" htmlFor="spec-file">{uploading ? 'Đang kiểm tra đặc tả…' : 'Tải lên JSON hoặc YAML'}</label>
    <input id="spec-file" type="file" accept=".json,.yaml,.yml" onChange={upload} disabled={uploading || busy} />
    <label htmlFor="profile">Môi trường đích</label>
    <select id="profile" value={target?.id || ''} onChange={e => setProfileId(e.target.value)}>
      {profiles.map(p => <option key={p.id} value={p.id}>{p.id}</option>)}
    </select>
    {target && <p className="field-hint"><code>{target.base_url}</code><br />
      {target.allow_writes ? 'Cho phép kịch bản ghi dữ liệu.' : 'Chỉ kiểm thử đọc dữ liệu.'}</p>}
    <fieldset><legend>Phạm vi chạy</legend><div className="mode-options">
      <label><input type="radio" name="mode" value="operation" checked={mode === 'operation'} onChange={() => setMode('operation')} />Một operation</label>
      <label><input type="radio" name="mode" value="scenario" checked={mode === 'scenario'} onChange={() => setMode('scenario')} />Kịch bản nhiều bước</label>
      <label><input type="radio" name="mode" value="suite" checked={mode === 'suite'} onChange={() => setMode('suite')} />Tự sinh test case</label>
    </div></fieldset>
    {mode === 'suite' ? <>
      <label htmlFor="generation-mode">Chế độ sinh ca</label><select id="generation-mode" value={generationMode} onChange={e => setGenerationMode(e.target.value)}>
        <option value="schema-only">Schema-only · không gọi LLM</option><option value="agent-assisted" disabled={!capabilities?.llm.configured}>Agent-assisted · lập kế hoạch theo feedback</option><option value="one-shot-llm" disabled={!capabilities?.llm.configured}>One-shot LLM · kế hoạch ban đầu cố định</option>
      </select>{!capabilities?.llm.configured && <p className="field-hint">Chưa cấu hình nhà cung cấp LLM. Chế độ Schema-only sẵn sàng.</p>}
      <label htmlFor="suite-operation">Phạm vi sinh ca</label><select id="suite-operation" value={suiteOperation} onChange={e => setSuiteOperation(e.target.value)}>
        <option value="all">Tất cả operation trong đặc tả</option>
        {operations.map(o => <option key={o.operation_id} value={o.operation_id}>{o.method} {o.path} · {o.operation_id}</option>)}
      </select>
      <label htmlFor="max-cases">Số ca tối đa</label><input id="max-cases" type="number" min="1" max="500" required value={maxCases} onChange={e => setMaxCases(e.target.value)} />
      <label htmlFor="seed">Seed tái lập</label><input id="seed" type="number" step="1" required value={seed} onChange={e => setSeed(e.target.value)} />
      {target?.allow_writes && scenarios.length > 0 && <><label className="check-option"><input type="checkbox" checked={includeScenario} onChange={e => setIncludeScenario(e.target.checked)} />Thêm kịch bản nhiều bước</label>
        {includeScenario && <><label htmlFor="suite-scenario">Kịch bản bổ sung</label><select id="suite-scenario" value={scenario?.id || ''} onChange={e => setScenarioId(e.target.value)}>{scenarios.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></>}</>}
      {target?.reset_available && <label className="check-option"><input type="checkbox" checked={reset} onChange={e => setReset(e.target.checked)} />Reset môi trường cô lập trước lượt chạy để cho phép replay lỗi</label>}
      <p className="field-hint">{generationMode}: các ca mới xuất hiện trong lúc chạy; ca cần fixture hoặc quyền ghi sẽ được ghi BLOCKED. LLM đề xuất dữ liệu/mục tiêu, không phê duyệt oracle.</p>
      <button type="button" onClick={showPreview} disabled={!canRun || previewing || busy}>{previewing ? 'Đang phân tích…' : 'Xem trước mục tiêu'}</button>
      {preview && <div className="preview" role="status"><strong>{preview.targets.length} mục tiêu runtime · tối đa {preview.max_cases} ca</strong>
        <p>Đây là tập mục tiêu và một số ca ban đầu; danh sách ca hoàn chỉnh được tạo trong lúc chạy.</p>
        <ul>{preview.initial_cases.map(c => <li key={c.target_id}><code>{c.operation_id}</code>: {c.ready ? 'Sẵn sàng sinh ca' : c.reason}</li>)}</ul></div>}
    </> : mode === 'operation' ? <><label htmlFor="operation">Operation</label>
      <select id="operation" value={operation?.operation_id || ''} onChange={e => setOperationId(e.target.value)}>
        {candidates.map(o => <option key={o.operation_id} value={o.operation_id}>{o.method} {o.path} · {o.operation_id}</option>)}
      </select><p className="field-hint">Ca contract đơn lẻ hiện hỗ trợ GET không có tham số bắt buộc.</p></> :
      <><label htmlFor="scenario">Kịch bản</label><select id="scenario" value={scenario?.id || ''} onChange={e => setScenarioId(e.target.value)}>
        {scenarios.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
      </select><p className="field-hint">Setup → action → quan sát trạng thái → cleanup theo kịch bản đã cấu hình.</p>
        {!target?.allow_writes && <p className="notice">Chọn môi trường cô lập cho phép ghi để chạy kịch bản này.</p>}</>}
    {localError && <p className="error" role="alert">{localError}</p>}
    <button className="primary" type="submit" disabled={!canRun || busy || uploading}>{busy ? 'Đang tạo lượt chạy…' : 'Bắt đầu kiểm thử'}</button>
  </form>;
}
