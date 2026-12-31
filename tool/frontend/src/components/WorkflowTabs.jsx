import React, { useImperativeHandle, useRef, useState } from "react";

// Tabs follow the manual-activation pattern: arrows move focus, Enter or Space opens.
export default function WorkflowTabs({ tabs, tab, setTab, label, panels, control }) {
  const [focusedTab, setFocusedTab] = useState(null);
  const tablist = useRef(null);

  function focusTab(id) {
    tablist.current?.querySelector(`#workflow-tab-${id}`)?.focus();
  }

  useImperativeHandle(control, () => ({
    goTo(id) {
      setTab(id);
      focusTab(id);
    },
  }));

  function handleTabKeys(event, index) {
    const destinations = {
      ArrowLeft: (index - 1 + tabs.length) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    };
    const next = destinations[event.key];
    if (typeof next === "number") {
      event.preventDefault();
      focusTab(tabs[next][0]);
    }
  }

  return (
    <>
      <div className="workflow-tabs" role="tablist" aria-label={label} ref={tablist}
        onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setFocusedTab(null); }}
      >
        {tabs.map(([id, name], index) => (
          <button key={id} type="button" id={`workflow-tab-${id}`} role="tab"
            aria-selected={tab === id} aria-controls={`workflow-panel-${id}`}
            tabIndex={(focusedTab ?? tab) === id ? 0 : -1}
            onFocus={() => setFocusedTab(id)} onClick={() => setTab(id)}
            onKeyDown={(event) => handleTabKeys(event, index)}
          >
            {name}
          </button>
        ))}
      </div>
      {tabs.map(([id]) => (
        <section key={id} id={`workflow-panel-${id}`} role="tabpanel" tabIndex={0}
          aria-labelledby={`workflow-tab-${id}`} hidden={tab !== id}
        >
          {panels[id]}
        </section>
      ))}
    </>
  );
}
