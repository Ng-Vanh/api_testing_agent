import React from "react";
import { api } from "../api/client";

export default function SpecPicker({ specs, spec, disabled, onChoose, onUploaded, act }) {
  return (
    <>
      <label htmlFor="upload">Tải OpenAPI JSON hoặc YAML</label>
      <input
        id="upload"
        type="file"
        accept=".json,.yaml,.yml"
        disabled={disabled}
        onChange={(event) => {
          const file = event.target.files[0];
          if (file) act(async () => onUploaded(await api("/specs", {
            method: "POST",
            body: JSON.stringify({ name: file.name, content: await file.text() }),
          })));
        }}
      />
      <label htmlFor="spec">Đặc tả</label>
      <select id="spec" value={spec} onChange={(event) => onChoose(event.target.value)}>
        {!specs.length && <option>Chưa có đặc tả</option>}
        {specs.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
    </>
  );
}
