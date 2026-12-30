import React, { useEffect, useState } from "react";

const formats = {
  json: "JSON",
  csv: "CSV",
  postman: "Postman Collection",
  environment: "Postman Environment",
};

export default function CaseExport({ generationId, selected, reviewKey, active }) {
  const [format, setFormat] = useState("json");
  const [open, setOpen] = useState(false);
  const [preview, setPreview] = useState(null);
  const params = new URLSearchParams({ format, ids: selected.join(",") });
  const url = `/api/generations/${generationId}/export?${params}`;
  const key = `${url}:${reviewKey}`;

  useEffect(() => {
    if (!active || !open) return;
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(url, { signal: controller.signal });
        if (!response.ok) {
          const data = await response.json();
          throw new Error(typeof data.detail === "string" ? data.detail : `HTTP ${response.status}`);
        }
        const content = await response.text();
        if (!controller.signal.aborted) setPreview({ key, content });
      } catch (error) {
        if (!controller.signal.aborted) setPreview({ key, error: error.message });
      }
    }
    load();
    return () => controller.abort();
  }, [active, key, open, url]);

  const current = preview?.key === key ? preview : null;
  return (
    <div className="export-panel">
      <div className="export-controls">
        <label>
          Định dạng xuất
          <select value={format} onChange={(event) => setFormat(event.target.value)}>
            {Object.entries(formats).map(([value, name]) => (
              <option key={value} value={value}>{name}</option>
            ))}
          </select>
        </label>
        <button
          type="button"
          aria-expanded={open}
          aria-controls="export-preview"
          onClick={() => {
            setPreview(null);
            setOpen(!open);
          }}
        >
          {open ? "Ẩn bản xem trước" : "Xem trước file"}
        </button>
        <a className="button-link" href={url} download>Tải {formats[format]}</a>
      </div>
      <p className="field-hint">{selected.length ? `Xuất ${selected.length} ca đã chọn` : "Xuất tất cả ca"}</p>
      <div id="export-preview" hidden={!open}>
        {open && !current && <p role="status">Đang tải bản xem trước…</p>}
        {open && current?.error && <p role="alert" className="error">Không thể xem trước. {current.error}</p>}
        {open && current?.content != null && (
          <pre tabIndex={0} aria-label={`Xem trước ${formats[format]}`}>{current.content}</pre>
        )}
      </div>
    </div>
  );
}
