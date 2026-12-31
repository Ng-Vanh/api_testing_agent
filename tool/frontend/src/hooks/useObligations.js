import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";

const working = (record) => ["queued", "running"].includes(record?.status);

// Poll while work is in progress; otherwise load once per `revision`.
function usePolled(path, revision, busy) {
  const [state, setState] = useState({});
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer;
    async function load() {
      let again = true;
      try {
        const data = await api(path, { signal });
        if (signal.aborted) return;
        setState({ path, data });
        again = busy(data);
      } catch (error) {
        if (signal.aborted) return;
        setState((old) => ({ ...(old.path === path ? old : { path }), error: error.message }));
      }
      if (!signal.aborted && again) timer = setTimeout(load, 1500);
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, revision, busy]);
  return state.path === path ? state : {};
}

const settled = () => false;
const anyWorking = (records) => records.some(working);

export default function useObligations(spec, profileRevision) {
  const [chosen, setChosen] = useState("");
  const [chosenRun, setChosenRun] = useState("");
  const [revision, setRevision] = useState(0);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const sets = usePolled(spec && `/obligations/sets?spec_id=${spec}`, revision, anyWorking);
  const setId = sets.data?.some((item) => item.id === chosen) ? chosen : sets.data?.[0]?.id ?? "";
  const base = setId && `/obligations/sets/${setId}`;
  const detail = usePolled(base, revision, working);
  const tried = detail.data?.stage === "trial" && detail.data.status === "done";
  const queue = usePolled(tried ? `${base}/queue` : "", revision, settled);
  const runs = usePolled(base && `${base}/runs`, revision, anyWorking);
  const runId = runs.data?.some((item) => item.id === chosenRun) ? chosenRun : runs.data?.[0]?.id ?? "";
  const run = usePolled(runId && `/obligations/runs/${runId}`, revision, working);
  const environments = usePolled("/testing/environments", profileRevision, settled);

  const send = useCallback(async (path, body, { onDone } = {}) => {
    setBusy(true);
    setActionError("");
    try {
      const answer = await api(path, { method: "POST", body: JSON.stringify(body) });
      onDone?.(answer);
      return true;
    } catch (error) {
      setActionError(error.message);
      return false;
    } finally {
      // Reload even after a failure: a rejected decision means someone else has changed it.
      setRevision((value) => value + 1);
      setBusy(false);
    }
  }, []);

  return {
    sets: sets.data, setId, choose: setChosen,
    detail: detail.data, queue: queue.data, tried,
    runs: runs.data, runId, chooseRun: setChosenRun, run: run.data,
    environments: environments.data,
    error: actionError || sets.error || detail.error || queue.error || runs.error || run.error
      || environments.error,
    busy,
    create: (useModel) => send("/obligations/sets", { spec_id: spec, use_model: useModel },
      { onDone: (created) => setChosen(created.id) }),
    tryOut: (execution) => send(`${base}/trial`, execution),
    decide: (answer) => send(`${base}/decisions`, answer),
    startRun: (execution) => send(`${base}/runs`, execution, { onDone: (made) => setChosenRun(made.id) }),
    replay: (environment) => send(`/obligations/runs/${runId}/replay`, { environment },
      { onDone: (made) => setChosenRun(made.id) }),
  };
}
