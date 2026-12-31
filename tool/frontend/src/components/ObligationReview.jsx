import React, { useState } from "react";
import { api } from "../api/client";
import useReviewTimer from "../hooks/useReviewTimer";
import { Badge } from "./Badge";

export const LEVELS = { explicit: "Spec nói rõ", hypothesis: "Giả thuyết", structural: "Suy từ cấu trúc" };
export const OUTCOMES = {
  conflict: "Mâu thuẫn", consistent: "Phù hợp", not_triggered: "Chưa có gì để kiểm",
  inconclusive: "Chưa kết luận được", not_run: "Không chạy được",
};
const DECISIONS = {
  accepted: "Quy tắc đúng, dùng làm test",
  rejected: "Quy tắc sai hoặc không cần",
  spec_gap: "Spec thiếu hoặc sai",
  bad_data: "Dữ liệu thử sai",
  deferred: "Để sau",
};
const SHORT = {
  accepted: "Đã chấp nhận", rejected: "Đã bác bỏ", spec_gap: "Spec thiếu hoặc sai",
  bad_data: "Dữ liệu thử sai", deferred: "Để sau",
};
const CHECKS = { holds: "Đúng", violated: "Trái", not_triggered: "Chưa xét được", inconclusive: "Thiếu dữ liệu" };
const BULK = "bulk";

function Traces({ setId, id }) {
  const [state, setState] = useState(null);
  async function load(open) {
    if (!open || state) return;
    try {
      setState(await api(`/obligations/sets/${setId}/obligations/${encodeURIComponent(id)}`));
    } catch (error) {
      setState({ error: error.message });
    }
  }
  const traces = state?.trial?.runs?.[0]?.traces ?? [];
  return (
    <details onToggle={(event) => load(event.currentTarget.open)}>
      <summary>Xem chuỗi request và response</summary>
      {!state && <p role="status">Đang tải…</p>}
      {state?.error && <p role="alert" className="error">{state.error}</p>}
      {state && !state.error && !traces.length && <p>Chưa có request nào được gửi.</p>}
      <ol>
        {traces.map((trace) => (
          <li key={trace.attempt_id}>
            <p><code>{trace.request.method} {trace.request.url}</code>{" "}
              {trace.response ? `HTTP ${trace.response.status}` : trace.error}</p>
            {trace.request.body != null && <pre tabIndex={0}>{JSON.stringify(trace.request.body, null, 2)}</pre>}
            {trace.response?.body && <pre tabIndex={0}>{trace.response.body.slice(0, 4000)}</pre>}
          </li>
        ))}
      </ol>
    </details>
  );
}

export function Member({ setId, member }) {
  const { evidence, decision } = member;
  return (
    <article className="obligation-member">
      <strong>{member.title}</strong>
      <p className="muted">
        {LEVELS[evidence.level]} · {member.source === "model" ? "LLM đề xuất" : "Sinh bằng luật"} · <code>{member.id}</code>
        {decision && <> · {SHORT[decision.decision]} bởi {decision.reviewer}</>}
      </p>
      {evidence.quote && <blockquote>{evidence.quote}</blockquote>}
      {!!member.warnings.length && <p className="notice">{member.warnings.join("; ")}</p>}
      {member.reason && <p>{member.reason}</p>}
      {!!member.server_errors.length && <p className="notice">API trả HTTP 5xx ở bước {member.server_errors.join(", ")}.</p>}
      {member.repeat === "unverified" && !!member.checks.length && (
        <p className="field-hint">Mới chạy một lần, chưa kiểm tính lặp lại.</p>
      )}
      {!!member.checks.length && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Phép kiểm</th><th>Mong đợi</th><th>Thực tế</th><th>Kết quả</th></tr></thead>
            <tbody>
              {member.checks.map((check) => (
                <tr key={check.index}>
                  <td>{check.index + 1}. {check.kind}</td>
                  <td>{check.expected ?? "—"}</td>
                  <td>{check.actual ?? check.reason}</td>
                  <td><span className={`badge ${check.outcome === "violated" ? "conflict" : ""}`}>{CHECKS[check.outcome]}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Traces setId={setId} id={member.id} />
    </article>
  );
}

function DecisionForm({ name, members, reviewer, busy, onDecide }) {
  const [decision, setDecision] = useState("");
  const [reason, setReason] = useState("");
  return (
    <form className="decision-form" onSubmit={async (event) => {
      event.preventDefault();
      if (await onDecide(members, decision, reason)) {
        setDecision("");
        setReason("");
      }
    }}>
      <fieldset className="choices">
        <legend>Quyết định cho {members.length} nghĩa vụ</legend>
        {Object.entries(DECISIONS).map(([value, text]) => (
          <label key={value}>
            <input type="radio" name={name} value={value} required checked={decision === value}
              onChange={() => setDecision(value)} />
            {text}
          </label>
        ))}
      </fieldset>
      <label>
        Lý do
        <textarea required maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      {!reviewer.trim() && <p className="field-hint">Nhập tên người duyệt ở đầu trang trước khi lưu.</p>}
      <button className="primary workflow-action" disabled={busy || !members.length || !reviewer.trim()}>
        Lưu quyết định
      </button>
    </form>
  );
}

const undecided = (group) => group.members.some((member) => !member.decision || member.decision.decision === "deferred");

export default function ObligationReview({ setId, queue, busy, decide }) {
  const [reviewer, setReviewer] = useState("");
  const [open, setOpen] = useState(null);
  const [onlyOpen, setOnlyOpen] = useState(true);
  const [picked, setPicked] = useState([]);
  const timer = useReviewTimer(open);
  const groups = queue.groups.filter((group) => !onlyOpen || undecided(group) || group.key === open);
  const conflicts = groups.filter((group) => group.outcome === "conflict");
  const matching = groups.filter((group) => group.outcome === "consistent");
  const chosen = matching.filter((group) => picked.includes(group.key));
  const left = queue.groups.filter(undecided).length;

  async function save(key, members, decision, reason) {
    const saved = await decide({
      items: members.map((member) => ({ obligation_id: member.id, based_on: member.revision })),
      decision, reviewer, reason, seconds: timer.seconds(key),
    });
    if (saved) {
      timer.clear(key);
      setOpen(null);
      if (key === BULK) setPicked([]);
    }
    return saved;
  }

  const card = (group, index) => {
    const expanded = open === group.key;
    const id = `group-${group.outcome}-${index}`;
    return (
      <section className="obligation-group" key={group.key} aria-labelledby={`${id}-title`}>
        <h4>
          <button type="button" id={`${id}-title`} aria-expanded={expanded} aria-controls={id}
            onClick={() => setOpen(expanded ? null : group.key)}
          >
            <span className={`badge ${group.outcome}`}>{OUTCOMES[group.outcome]}</span>
            <code>{group.operation_id}</code>
            <span>{group.members[0].title}</span>
            {group.members.length > 1 && <span className="muted">và {group.members.length - 1} nghĩa vụ cùng ý</span>}
            {group.server_error && <Badge value="HTTP 5xx" />}
            {!undecided(group) && <span className="badge accepted">Đã quyết định</span>}
          </button>
        </h4>
        <div id={id} className="group-body" hidden={!expanded}>
          {expanded && (
            <>
              <p><strong>{group.question}</strong></p>
              {group.members.map((member) => <Member key={member.id} setId={setId} member={member} />)}
              <DecisionForm name={id} members={group.members} reviewer={reviewer} busy={busy}
                onDecide={(...answer) => save(group.key, ...answer)} />
            </>
          )}
        </div>
      </section>
    );
  };

  return (
    <>
      <p aria-live="polite">
        Còn {left}/{queue.groups.length} câu hỏi · {queue.review.answers} câu đã trả lời
        trong {queue.review.seconds < 60
          ? `${Math.round(queue.review.seconds)} giây`
          : `${Math.round(queue.review.seconds / 6) / 10} phút`}
      </p>
      <label>
        Người duyệt
        <input type="text" maxLength={100} value={reviewer} onChange={(event) => setReviewer(event.target.value)} />
      </label>
      <label className="check-option">
        <input type="checkbox" checked={onlyOpen} onChange={(event) => setOnlyOpen(event.target.checked)} />
        Chỉ hiện câu chưa quyết định
      </label>

      <h3>Mâu thuẫn với API ({conflicts.length})</h3>
      {!conflicts.length && <p>Không còn mâu thuẫn cần quyết định.</p>}
      {conflicts.map(card)}

      <h3>Phù hợp với API ({matching.length})</h3>
      {!matching.length && <p>Không còn nhóm phù hợp cần quyết định.</p>}
      {matching.length > 1 && (
        <section className="obligation-group" aria-labelledby="bulk-title">
          <h4>
            <button type="button" id="bulk-title" aria-expanded={open === BULK} aria-controls="bulk"
              onClick={() => setOpen(open === BULK ? null : BULK)}
            >
              Quyết định nhiều nhóm phù hợp cùng lúc
            </button>
          </h4>
          <div id="bulk" className="group-body" hidden={open !== BULK}>
            {open === BULK && <>
            <button type="button" onClick={() => setPicked(chosen.length === matching.length ? [] : matching.map((group) => group.key))}>
              {chosen.length === matching.length ? "Bỏ chọn tất cả" : "Chọn tất cả"}
            </button>
            {matching.map((group) => (
              <label className="group-select" key={group.key}>
                <input type="checkbox" checked={picked.includes(group.key)}
                  onChange={() => setPicked((old) => old.includes(group.key)
                    ? old.filter((key) => key !== group.key) : [...old, group.key])} />
                <span><code>{group.operation_id}</code> · {group.members[0].title}
                  {group.members.length > 1 && ` (+${group.members.length - 1})`}</span>
              </label>
            ))}
            <DecisionForm name="bulk-decision" members={chosen.flatMap((group) => group.members)}
              reviewer={reviewer} busy={busy} onDecide={(...answer) => save(BULK, ...answer)} />
            </>}
          </div>
        </section>
      )}
      {matching.map(card)}

      {!!queue.waiting.length && (
        <details className="case-card">
          <summary>{queue.waiting.length} nghĩa vụ chưa có kết quả để duyệt</summary>
          {queue.waiting.map((member) => (
            <div key={member.id}>
              <span className="badge">{OUTCOMES[member.outcome]}</span>
              <Member setId={setId} member={member} />
            </div>
          ))}
        </details>
      )}
    </>
  );
}
