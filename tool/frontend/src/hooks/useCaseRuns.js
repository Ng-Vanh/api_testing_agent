import { useEffect, useState } from "react";
import { api } from "../api/client";

const post = (body) => ({ method: "POST", body: JSON.stringify(body) });

export default function useCaseRuns(generationId, selected, viewingReport, profileRevision) {
  const [environments, setEnvironments] = useState(null);
  const [chosenEnvironment, setEnvironment] = useState("");
  const [runs, setRuns] = useState(null);
  const [chosenRun, setRunId] = useState("");
  const [report, setReport] = useState(null);
  const [listError, setListError] = useState("");
  const [reportError, setReportError] = useState("");
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const environment = environments?.includes(chosenEnvironment)
    ? chosenEnvironment
    : environments?.[0] ?? "";
  const runId = chosenRun || runs?.[0]?.id || "";

  useEffect(() => {
    if (!generationId) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer;
    async function refresh() {
      try {
        const [available, history] = await Promise.all([
          api("/testing/environments", { signal }),
          api(`/testing/runs?generation_id=${encodeURIComponent(generationId)}`, { signal }),
        ]);
        if (signal.aborted) return;
        setEnvironments(available);
        setRuns(history);
        setListError("");
      } catch (error) {
        if (!signal.aborted) setListError(error.message);
      } finally {
        if (!signal.aborted) timer = setTimeout(refresh, 2000);
      }
    }
    refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [generationId, profileRevision]);

  useEffect(() => {
    if (!viewingReport || !runId) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer;
    async function refresh() {
      try {
        const result = await api(`/testing/runs/${runId}`, { signal });
        if (signal.aborted) return;
        setReport(result);
        setReportError("");
        if (!["queued", "running"].includes(result.status)) return;
      } catch (error) {
        if (!signal.aborted) setReportError(error.message);
      }
      if (!signal.aborted) timer = setTimeout(refresh, 2000);
    }
    refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [runId, viewingReport]);

  function selectRun(id) {
    setRunId(id);
    setReportError("");
    setActionError("");
  }

  async function execute(replayEnvironment, inputs = {}) {
    setBusy(true);
    setActionError("");
    try {
      const run = replayEnvironment
        ? await api(`/testing/runs/${runId}/replay`, post({ environment: replayEnvironment }))
        : await api("/testing/runs", post({
            generation_id: generationId,
            environment,
            case_ids: selected,
            inputs,
          }));
      setRuns((history) => history?.some((item) => item.id === run.id) ? history : [
        { ...run, environment: replayEnvironment || environment },
        ...(history ?? []),
      ]);
      selectRun(run.id);
      return true;
    } catch (error) {
      setActionError(error.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  return {
    environments, environment, setEnvironment, runs, runId, selectRun,
    report: report?.id === runId ? report : null,
    listError, reportError, actionError, busy, execute,
  };
}
