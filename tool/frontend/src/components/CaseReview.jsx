import React, { useState } from "react";
import { api } from "../api/client";

export default function CaseReview({ generationId, testCase }) {
  const [statusCode, setStatusCode] = useState("");
  const [media, setMedia] = useState("");
  const [schema, setSchema] = useState(false);
  const [reviewer, setReviewer] = useState("");
  const [evidence, setEvidence] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [saved, setSaved] = useState(null);
  const current =
    (saved?.revision ?? 0) > (testCase.review?.revision ?? 0)
      ? saved
      : testCase.review;

  async function approve(event) {
    event.preventDefault();
    setBusy(true);
    setFeedback(null);
    try {
      const version = await api(
        `/generations/${generationId}/cases/${testCase.case_id}/review`,
        {
          method: "POST",
          body: JSON.stringify({
            based_on: current?.revision ?? 1,
            reviewer,
            evidence,
            status_code: Number(statusCode),
            media_type: media.trim() || null,
            response_schema: schema,
          }),
        },
      );
      setSaved(version);
      setFeedback({ message: `Đã duyệt phiên bản ${version.revision}.` });
    } catch (error) {
      setFeedback({ error: true, message: error.message });
    } finally {
      setBusy(false);
    }
  }

  if (!testCase.validation?.valid) return null;
  const id = testCase.case_id;
  return (
    <details>
      <summary>
        {current
          ? `Expected đã duyệt · phiên bản ${current.revision}`
          : "Duyệt expected"}
      </summary>
      {current && (
        <ul>
          {current.assertions.map((assertion) => (
            <li key={assertion.kind}>
              {assertion.kind} ·{" "}
              {assertion.kind === "schema" ? "JSON Schema" : assertion.expected}
              <small> ({assertion.source})</small>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={approve} className="run-form">
        <label htmlFor={`status-${id}`}>HTTP status mong đợi</label>
        <input
          id={`status-${id}`}
          type="number"
          min="100"
          max="599"
          required
          value={statusCode}
          onChange={(event) => setStatusCode(event.target.value)}
        />
        <label htmlFor={`media-${id}`}>Content type từ spec (tùy chọn)</label>
        <input
          id={`media-${id}`}
          placeholder="application/json"
          value={media}
          onChange={(event) => {
            setMedia(event.target.value);
            if (!event.target.value.trim()) setSchema(false);
          }}
        />
        <label>
          <input
            type="checkbox"
            disabled={!media.trim()}
            checked={schema}
            onChange={(event) => setSchema(event.target.checked)}
          />
          Kiểm response schema
        </label>
        <label htmlFor={`reviewer-${id}`}>Người duyệt</label>
        <input
          id={`reviewer-${id}`}
          required
          maxLength={100}
          value={reviewer}
          onChange={(event) => setReviewer(event.target.value)}
        />
        <label htmlFor={`evidence-${id}`}>Căn cứ của expected</label>
        <textarea
          id={`evidence-${id}`}
          required
          maxLength={1000}
          value={evidence}
          onChange={(event) => setEvidence(event.target.value)}
        />
        <button disabled={busy}>Xác nhận expected</button>
        {feedback && (
          <p role={feedback.error ? "alert" : "status"}>{feedback.message}</p>
        )}
      </form>
    </details>
  );
}
