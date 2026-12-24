// Martyslog dashboard (static, vanilla JS, no build chain).
//
// SECURITY RULE: all event/report data is treated as UNTRUSTED. It is
// rendered only via textContent / createElement — never innerHTML — so a
// hostile-looking string in the evidence store cannot inject markup.
"use strict";

// Safe DOM helper: sets text only.
function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(url + " -> " + res.status);
  return res.json();
}

async function fetchText(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(url + " -> " + res.status);
  return res.text();
}

function pill(label, kind) {
  return el("span", "pill " + kind, label);
}

function timelineItem(ev, subtitle, pillKind, pillText) {
  const li = el("li");
  li.appendChild(el("span", "tl-time", ev.timestamp));
  const main = el("div", "tl-main");
  main.appendChild(el("div", "tl-title", ev.event_type));
  main.appendChild(el("div", "tl-sub", subtitle));
  li.appendChild(main);
  li.appendChild(pill(pillText, pillKind));
  return li;
}

function describe(ev) {
  const subj = ev.subject || {};
  const bits = [];
  if (subj.type) bits.push(subj.type);
  if (subj.id) bits.push(subj.id);
  if (ev.actor) bits.push("actor: " + ev.actor);
  return bits.join(" · ");
}

function kindFor(type) {
  if (type === "tool.drift_detected") return ["drift", "drift"];
  if (type === "session.incomplete" || type === "session.interrupted")
    return ["drift", "incomplete"];
  return ["ok", "recorded"];
}

function renderStats(events) {
  const box = document.getElementById("stat-cards");
  box.textContent = "";
  const counts = {
    agents: events.filter(e => e.event_type === "agent.registered").length,
    sessions: events.filter(e => e.event_type.startsWith("session.")).length,
    drift: events.filter(e => e.event_type === "tool.drift_detected").length,
    probes: events.filter(e => e.event_type === "probe.executed").length,
  };
  const defs = [
    [counts.agents, "registered agents"],
    [counts.sessions, "observed sessions"],
    [counts.drift, "drift events"],
    [counts.probes, "probes run"],
  ];
  for (const [num, label] of defs) {
    const card = el("div", "card stat");
    card.appendChild(el("span", "num", num));
    card.appendChild(el("span", "label", label));
    box.appendChild(card);
  }
}

function renderTimeline(listId, events) {
  const ul = document.getElementById(listId);
  ul.textContent = "";
  for (const ev of events) {
    const [kind, text] = kindFor(ev.event_type);
    ul.appendChild(timelineItem(ev, describe(ev), kind, text));
  }
}

function renderDrift(events) {
  const box = document.getElementById("drift-box");
  box.textContent = "";
  const drift = events.filter(e => e.event_type === "tool.drift_detected");
  if (!drift.length) {
    box.appendChild(el("p", "muted", "No observable drift recorded."));
    return;
  }
  for (const ev of drift) {
    const item = el("div", "drift-item");
    item.appendChild(el("div", "title", ev.event_type));
    item.appendChild(el("div", "tl-sub", describe(ev)));
    const d = ev.details || {};
    if (d.drift_kind) item.appendChild(el("div", "tl-sub", "drift_kind: " + d.drift_kind));
    item.appendChild(el("div", "tl-sub",
      "Interface changed; cause and internal behavior unknown."));
    box.appendChild(item);
  }
}

function renderSources() {
  return fetchJson("/sources").then((d) => {
    const grid = document.getElementById("source-grid");
    grid.textContent = "";
    for (const s of d.sources || []) {
      const card = el("div", "card source-card");
      // Decorative icon echoing the owner mockup (robot / vehicle / laptop).
      // It is purely visual; the data below is what the log actually holds.
      const icon = /proxy/i.test(s.connector || "") ? "\u{1F4BB}"
        : /vehicle|car|drive|taxi/i.test(s.id) ? "\u{1F695}"
        : "\u{1F916}";
      card.appendChild(el("div", "source-icon", icon));
      card.appendChild(el("div", "source-name", s.id));
      card.appendChild(pill(s.status, s.status === "recording" ? "ok" : "neutral"));
      card.appendChild(el("div", "tl-sub", "Connector: " + (s.connector || "\u2014")));
      card.appendChild(el("div", "tl-sub", "Last observed: " + (s.last_observed || "\u2014")));
      card.appendChild(el("div", "tl-sub", "Scope: " + (s.scope || []).join(", ")));
      grid.appendChild(card);
    }
  });
}

function renderScope() {
  const ul = document.getElementById("scope-list");
  ul.textContent = "";
  for (const t of ["Observed events only", "Probe coverage is limited",
                   "Not a compliance determination."]) {
    ul.appendChild(el("li", null, t));
  }
}

async function renderVerify() {
  const v = await fetchJson("/verify");
  const pillEl = document.getElementById("verify-pill");
  const detail = document.getElementById("verify-detail");
  pillEl.textContent = "";
  if (v.outcome === "valid") {
    pillEl.className = "verify-pill ok";
    pillEl.textContent = "Chain valid";
    detail.textContent = "Verified through sequence " + (v.verified_through || 0);
  } else {
    pillEl.className = "verify-pill bad";
    pillEl.textContent = "Chain NOT valid";
    detail.textContent = "reason: " + (v.reason || "unknown") +
      (v.at_sequence ? " at sequence " + v.at_sequence : "");
  }
}

async function renderLimits() {
  const lim = await fetchJson("/limits");
  document.getElementById("limits-text").textContent = lim.limits;
  const no = document.getElementById("not-observed");
  no.textContent = "";
  for (const t of lim.not_observed || []) no.appendChild(el("li", null, t));
  const ce = document.getElementById("cannot-establish");
  ce.textContent = "";
  for (const t of lim.cannot_establish || []) ce.appendChild(el("li", null, t));
}

const TITLES = {
  overview: "Evidence overview", agents: "Registered agents",
  sources: "Connected sources", sessions: "Sessions",
  drift: "Observable drift", probes: "Probe results",
  reports: "Reports", limits: "Limits & scope",
};

function switchView(name) {
  for (const btn of document.querySelectorAll(".nav-item")) {
    btn.classList.toggle("active", btn.dataset.view === name);
  }
  for (const v of document.querySelectorAll(".view")) {
    v.classList.toggle("hidden", v.id !== "view-" + name);
  }
  document.getElementById("view-title").textContent = TITLES[name] || name;
}

async function loadAll() {
  const data = await fetchJson("/events?limit=200");
  const events = data.events || [];
  renderStats(events);
  renderTimeline("timeline", events.slice().reverse().slice(0, 12));
  renderTimeline("agents-list", events.filter(e => e.event_type === "agent.registered").reverse());
  renderTimeline("sessions-list", events.filter(e => e.event_type.startsWith("session.")).reverse());
  renderTimeline("drift-list", events.filter(e => e.event_type === "tool.drift_detected").reverse());
  renderTimeline("probes-list", events.filter(e => e.event_type.startsWith("probe.")).reverse());
  renderDrift(events);
  renderScope();
  renderSources();
  await renderVerify();
}

async function loadReport(fmt) {
  const text = await fetchText("/report?format=" + fmt);
  document.getElementById("report-preview").textContent = text;
}

function download(name, text) {
  const blob = new Blob([text], { type: "text/plain" });
  const a = el("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}

document.getElementById("nav").addEventListener("click", (e) => {
  const btn = e.target.closest(".nav-item");
  if (btn) switchView(btn.dataset.view);
});
document.getElementById("reverify-btn").addEventListener("click", renderVerify);
document.getElementById("dl-md").addEventListener("click",
  () => fetchText("/report?format=md").then(t => download("report.md", t)));
document.getElementById("dl-json").addEventListener("click",
  () => fetchText("/report?format=json").then(t => download("report.json", t)));

loadAll().catch((err) => {
  const pillEl = document.getElementById("verify-pill");
  pillEl.className = "verify-pill bad";
  pillEl.textContent = "Load failed";
  document.getElementById("verify-detail").textContent = String(err);
});
