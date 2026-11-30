import { useEffect, useState } from 'react';
import { api } from '../api/client';

export function useRun(runId) {
  const [detail, setDetail] = useState(null);
  const [report, setReport] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!runId) { setDetail(null); setReport(null); return; }
    let disposed = false;
    let timer;
    const controller = new AbortController();
    setDetail(null); setReport(null); setError('');
    async function poll() {
      try {
        const next = await api(`/runs/${encodeURIComponent(runId)}`, { signal: controller.signal });
        if (disposed) return;
        setDetail(next); setError('');
        if (next.report_available) {
          const value = await api(`/runs/${runId}/report`, { signal: controller.signal });
          if (!disposed) setReport(value);
        }
        if (['queued', 'running'].includes(next.run.status)) timer = setTimeout(poll, 700);
      } catch (e) {
        if (!disposed) { setError(e.message); timer = setTimeout(poll, 2000); }
      }
    }
    poll();
    return () => { disposed = true; clearTimeout(timer); controller.abort(); };
  }, [runId]);
  return { detail, report, error };
}
