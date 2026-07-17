import React, { useState, useMemo, useEffect } from "react";
import {
  BarChart, Bar, LineChart, Line, PieChart, Pie, Cell, ScatterChart, Scatter,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from "recharts";

// ============================================================
// BI Dashboard frontend.
// DEMO = true  -> preview with fake data, no backend needed.
// DEMO = false -> calls your API at API_BASE.
// ============================================================
const API_BASE = "http://localhost:8000";
const DEMO = false;

const ALL_CHARTS = ["bar", "line", "pie", "kpi", "scatter", "table"];

const ink = "#1a1d29";
const paper = "#f7f5f0";
const blue = "#306991";        // UI accent: questions, section labels, links, arrows
const blueDark = "#26557a";
const amber = "#b45309";
const line = "#e7e2d7";
const muted = "#6b7280";
const tableLine = "#b9b3a4";   // table borders need real contrast — the page hairline vanishes
// Data palette: indigo -> magenta (hues 248-318). Deliberately >=40 degrees from the UI
// blue (hue 205) so no bar/slice/line can ever be mistaken for a question or a link.
const chartColors = ["#3d3091", "#543091", "#6b3091", "#813091", "#91308b", "#913074"];

// ---------- demo data ----------
const DEMO_SCHEMA_TABLES = [
  { name: "customer", refs: ["address", "store"] },
  { name: "film", refs: ["language"] },
  { name: "film_actor", refs: ["film", "actor"] },
  { name: "film_category", refs: ["film", "category"] },
  { name: "actor", refs: [] }, { name: "category", refs: [] },
  { name: "inventory", refs: ["film", "store"] },
  { name: "rental", refs: ["inventory", "customer", "staff"] },
  { name: "payment", refs: ["customer", "rental", "staff"] },
  { name: "staff", refs: ["store", "address"] },
  { name: "store", refs: ["staff", "address"] },
  { name: "address", refs: ["city"] }, { name: "city", refs: ["country"] },
  { name: "country", refs: [] }, { name: "language", refs: [] },
];
const DEMO_OVERVIEW = [
  { title: "Top 10 Most Rented Films", attempts: 1, charts: ["bar", "table"],
    rows: [["BUCKET BROTHERHOOD", 34], ["ROCKETEER MOTHER", 33], ["FORWARD TEMPLE", 32], ["GRIT CLOCKWORK", 32], ["JUGGLER HARDLY", 32], ["RIDGEMONT SUBMARINE", 32], ["SCALAWAG DUCK", 32], ["APACHE DIVINE", 31], ["GOODFELLAS SALUTE", 31], ["HOBBIT ALIEN", 31]] },
  { title: "Revenue by Store", attempts: 1, charts: ["bar", "pie", "table"], rows: [["Store 1", 37001.52], ["Store 2", 30414.99]] },
  { title: "Monthly Revenue Trend", attempts: 2, charts: ["line", "bar", "table"], rows: [["Jan", 4824.43], ["Feb", 9631.88], ["Mar", 23886.56], ["Apr", 28559.46], ["May", 514.18]] },
  { title: "Total Payments Collected", attempts: 1, charts: ["kpi", "table"], rows: [[67416.51]] },
  { title: "Film Category Popularity", attempts: 1, charts: ["bar", "table"], rows: [["Sci-Fi", 2490], ["New", 2474], ["Drama", 2452], ["Animation", 2436], ["Family", 2416], ["Sports", 2380], ["Action", 2349], ["Documentary", 2334]] },
];
const DEMO_LABELS = {
  customer: "Your customers", film: "Your films", payment: "Your sales & revenue",
  rental: "Your rentals", inventory: "Your inventory",
};
const DEMO_SUGGESTIONS = {
  customer: [{ title: "Who are my top-spending customers?" }, { title: "Which customers haven't rented recently?" }, { title: "Where are my customers located?" }],
  film: [{ title: "Which films are rented most often?" }, { title: "Which films have never been rented?" }, { title: "Average rental rate by film rating" }],
  payment: [{ title: "How has revenue changed month over month?" }, { title: "Which staff processed the most payments?" }, { title: "Total revenue by store" }],
  rental: [{ title: "How many rentals are still outstanding?" }, { title: "Busiest rental days of the week" }],
  inventory: [{ title: "Inventory levels by store" }, { title: "Which films are low in stock?" }],
};
const DEMO_ONE = { attempts: 1, charts: ["bar", "table"], rows: [["KARL SEAL", 221.55], ["ELEANOR HUNT", 216.54], ["CLARA SHAW", 195.58], ["RHONDA KENNEDY", 194.61], ["MARION SNYDER", 194.61], ["TOMMY COLLAZO", 186.62]] };

// ---------- API helpers ----------
async function apiConnect(details) {
  const res = await fetch(`${API_BASE}/connect`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(details) });
  if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || "Couldn't connect."); }
  return true;
}
// Every helper checks res.ok before reading the body. Without this, a 500 whose body is
// {"detail": "..."} silently becomes `d.reports || []` -> an empty array, and the UI
// confidently reports "no questions" when the truth is "the request failed". Swallowing
// an error into a plausible-looking empty result is exactly the failure this project
// exists to prevent, so failures throw and the caller surfaces them.
async function apiJson(url, options) {
  let res;
  try { res = await fetch(url, options); }
  catch { throw new Error("Can't reach the server."); }
  let body = {};
  try { body = await res.json(); } catch { body = {}; }
  if (!res.ok) throw new Error(body.detail || `Server error (${res.status}).`);
  return body;
}
async function apiSchema() {
  const d = await apiJson(`${API_BASE}/schema`);
  return { tables: parseSchema(d.schema || ""), labels: d.labels || {} };
}
async function apiReports(username, table) {
  const d = await apiJson(`${API_BASE}/reports`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username, table }) });
  return d.reports || [];
}
async function apiRegenerate(username, table) {
  const d = await apiJson(`${API_BASE}/reports/regenerate`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username, table }) });
  return d.reports || [];
}
async function apiPipeline(username, table) {
  const d = await apiJson(`${API_BASE}/pipeline`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username, table }) });
  return d.results || [];
}

export default function App() {
  const [view, setView] = useState("connect");   // connect | dashboard | explore | tablequestions | schema
  const [username, setUsername] = useState("");
  const [details, setDetails] = useState({ host: "localhost", dbname: "", user: "", password: "", port: 5432 });
  const [connecting, setConnecting] = useState(false);
  const [connectError, setConnectError] = useState("");
  const [schemaTables, setSchemaTables] = useState([]);
  const [labels, setLabels] = useState({});
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState([]);
  const [scope, setScope] = useState("Whole database");
  const [scopeTable, setScopeTable] = useState(null); // the table (or null) currently shown, for regenerate
  const [focusTitle, setFocusTitle] = useState(null); // when set, dashboard shows ONLY this report (Explore / Data map single-card)
  const [cameFrom, setCameFrom] = useState("explore"); // where the focused card's back link returns to
  // Table-questions screen (Data map -> pick a question)
  const [tqTable, setTqTable] = useState(null);
  const [tqLabel, setTqLabel] = useState("");
  const [tqLoading, setTqLoading] = useState(false);
  const [tqReports, setTqReports] = useState([]);
  const [loadError, setLoadError] = useState(null);

  async function handleConnect() {
    setConnecting(true); setConnectError("");
    try {
      if (DEMO) { await wait(500); setSchemaTables(DEMO_SCHEMA_TABLES); setLabels(DEMO_LABELS); }
      else { await apiConnect(details); const s = await apiSchema(); setSchemaTables(s.tables); setLabels(s.labels); }
      setConnecting(false);
      loadReports(null, "Whole database");
    } catch (e) { setConnectError(e.message); setConnecting(false); }
  }

  // loadReports runs the whole scope (one pipeline call, cached), then either shows the full
  // dashboard (focus === null, e.g. overview) or focuses a single report (focus set, from
  // Explore / Data map). The whole scope is still generated + cached; we just choose what to show.
  async function loadReports(table, label, focus = null, origin = "explore") {
    setScope(label); setScopeTable(table); setFocusTitle(focus); setCameFrom(origin);
    setView("dashboard"); setLoading(true); setResults([]); setLoadError(null);
    try {
      if (DEMO) {
        await wait(850);
        if (table === null) setResults(DEMO_OVERVIEW);
        else setResults((DEMO_SUGGESTIONS[table] || [{ title: `Report for ${table}` }]).map((s) => ({ ...DEMO_ONE, title: s.title })));
      } else {
        setResults(await apiPipeline(username || "user", table));
      }
    } catch (e) { setResults([]); setLoadError((e && e.message) || "Couldn't load this report."); }
    finally { setLoading(false); }
  }

  // Data map: clicking a table opens a dedicated questions screen (report titles only, no SQL run).
  async function openTableQuestions(table) {
    const lbl = (labels && labels[table]) || table;
    setTqTable(table); setTqLabel(lbl); setView("tablequestions");
    setTqLoading(true); setTqReports([]);
    try {
      if (DEMO) { await wait(500); setTqReports(DEMO_SUGGESTIONS[table] || []); }
      else { setTqReports(await apiReports(username || "user", table)); }
    } catch { setTqReports([]); } finally { setTqLoading(false); }
  }

  async function regenerateCurrent() {
    setLoading(true);
    try {
      if (DEMO) { await wait(700); setResults((r) => [...r].reverse()); }  // fake "different" set
      else { await apiRegenerate(username || "user", scopeTable); setResults(await apiPipeline(username || "user", scopeTable)); }
    } catch {} finally { setLoading(false); }
  }

  const nav = { onHome: () => loadReports(null, "Whole database"), onExplore: () => setView("explore"),
    onSchema: () => setView("schema"), onDisconnect: () => setView("connect") };

  return (
    <Shell showBar={view !== "connect"} dbname={details.dbname || (DEMO ? "pagila" : "")} view={view} {...nav}>
      {view === "connect" && <ConnectView username={username} setUsername={setUsername} details={details} setDetails={setDetails} onConnect={handleConnect} connecting={connecting} error={connectError} />}
      {view === "dashboard" && <DashboardView scope={scope} loading={loading} results={results} loadError={loadError} focusTitle={focusTitle} onFocusSibling={(t) => setFocusTitle(t)} onBack={() => { if (cameFrom === "tablequestions") setView("tablequestions"); else setView("explore"); }} onExplore={() => setView("explore")} onRegenerate={regenerateCurrent} />}
      {view === "explore" && <ExploreView username={username} tables={schemaTables} labels={labels} onRun={(table, label, title) => loadReports(table, label, title, "explore")} />}
      {view === "tablequestions" && <TableQuestionsView loading={tqLoading} reports={tqReports} table={tqTable} label={tqLabel} onRun={(title) => loadReports(tqTable, tqLabel, title, "tablequestions")} onBack={() => setView("schema")} />}
      {view === "schema" && <SchemaView tables={schemaTables} onOpenTable={openTableQuestions} />}
    </Shell>
  );
}

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// ============================================================
// Shell
// ============================================================
function Shell({ children, showBar, dbname, view, onHome, onExplore, onSchema, onDisconnect }) {
  return (
    <div style={{ minHeight: "100vh", background: paper, color: ink, fontFamily: "'Inter', -apple-system, system-ui, sans-serif" }}>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;450;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
        * { box-sizing: border-box; } body { margin: 0; }
        .mono { font-family: 'JetBrains Mono', monospace; }
        .btn-primary { transition: background .15s, transform .05s, opacity .15s; }
        .btn-primary:hover:not(:disabled) { background: ${blueDark}; }
        .btn-primary:active:not(:disabled) { transform: translateY(1px); }
        .card-hover { transition: border-color .15s, transform .12s, box-shadow .15s; cursor: pointer; }
        .card-hover:hover { border-color: ${blue}; transform: translateY(-2px); box-shadow: 0 10px 28px rgba(13,148,136,.10); }
        .field:focus { outline: none; border-color: ${blue}; box-shadow: 0 0 0 3px rgba(13,148,136,.12); }
        .navlink { transition: color .15s; cursor: pointer; }
        .navlink:hover { color: ${ink}; }
        .regen { transition: background .15s, color .15s, border-color .15s; }
        .regen:hover:not(:disabled) { background: ${blue}; color: #fff; border-color: ${blue}; }
        .qrow:hover { background: #faf9f5; }
        .tile { transition: box-shadow .18s, transform .12s; }
        .tile:hover { box-shadow: 0 8px 30px rgba(26,29,41,.08); transform: translateY(-2px); }
        .chip { transition: border-color .15s, background .15s, transform .1s; }
        .chip:hover { border-color: ${blue}; background: #f0faf8; transform: translateY(-1px); }
        @keyframes spin { to { transform: rotate(360deg); } }
        @keyframes rise { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
        @keyframes shimmer { to { background-position: -200% 0; } }
      `}</style>
      {showBar && (
        <header style={{ borderBottom: `1px solid ${line}`, padding: "0 28px", height: 56, display: "flex", alignItems: "center", gap: 20, background: "rgba(247,245,240,.85)", backdropFilter: "blur(8px)", position: "sticky", top: 0, zIndex: 10 }}>
          <button onClick={onHome} style={{ display: "flex", alignItems: "center", background: "none", border: "none", cursor: "pointer", padding: 0 }}>
            <span style={{ width: 22, height: 22, borderRadius: 6, background: ink, display: "grid", placeItems: "center" }}><span style={{ width: 9, height: 9, borderRadius: 2, background: blue, display: "block" }} /></span>
          </button>
          {dbname && <span className="mono" style={{ fontSize: 12.5, color: muted }}>{dbname}</span>}
          <nav style={{ display: "flex", gap: 18, marginLeft: 14, fontSize: 13.5 }}>
            <span className="navlink" onClick={onHome} style={navStyle(view === "dashboard" || view === "table")}>Reports</span>
            <span className="navlink" onClick={onExplore} style={navStyle(view === "explore")}>Explore</span>
            <span className="navlink" onClick={onSchema} style={navStyle(view === "schema")}>Data map</span>
          </nav>
          <button onClick={onDisconnect} className="navlink" style={{ marginLeft: "auto", background: "none", border: "none", color: muted, fontSize: 13, fontFamily: "inherit" }}>Disconnect</button>
        </header>
      )}
      <main style={{ maxWidth: 1060, margin: "0 auto", padding: showBar ? "36px 28px 80px" : "0 28px" }}>{children}</main>
    </div>
  );
}
const navStyle = (active) => ({ color: active ? ink : muted, fontWeight: active ? 600 : 400 });

// ============================================================
// Connect
// ============================================================
function ConnectView({ username, setUsername, details, setDetails, onConnect, connecting, error }) {
  const set = (k) => (e) => setDetails({ ...details, [k]: e.target.value });
  const canConnect = DEMO ? username : (details.dbname && details.user && username);
  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center" }}>
      <div style={{ width: 400, animation: "rise .35s ease" }}>
        <div style={{ background: "#fff", border: `1px solid ${line}`, borderRadius: 16, padding: 26, boxShadow: "0 4px 24px rgba(26,29,41,.05)" }}>
          <Field label="Name" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="shubhi" first />
          <div style={{ height: 1, background: line, margin: "16px -26px" }} />
          <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 10 }}>
            <Field label="Host" value={details.host} onChange={set("host")} />
            <Field label="Port" value={details.port} onChange={set("port")} />
          </div>
          <Field label="Database" value={details.dbname} onChange={set("dbname")} placeholder="pagila" />
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <Field label="User" value={details.user} onChange={set("user")} placeholder="postgres" />
            <Field label="Password" type="password" value={details.password} onChange={set("password")} />
          </div>
          {error && <div style={{ marginTop: 14, padding: "9px 12px", borderRadius: 8, background: "#fdf3ef", border: "1px solid #f0cdbf", color: amber, fontSize: 12.5 }}>{error}</div>}
          <button className="btn-primary" disabled={!canConnect || connecting} onClick={onConnect} style={{ width: "100%", marginTop: 20, padding: "11px 16px", borderRadius: 9, background: blue, color: "#fff", border: "none", fontSize: 14.5, fontWeight: 600, cursor: canConnect && !connecting ? "pointer" : "not-allowed", opacity: canConnect ? 1 : 0.5, display: "flex", alignItems: "center", justifyContent: "center", gap: 8 }}>
            {connecting ? <><Spinner /> Connecting</> : "Connect"}
          </button>
        </div>
      </div>
    </div>
  );
}
function Field({ label, value, onChange, placeholder, type = "text", first }) {
  return (
    <label style={{ display: "block", marginTop: first ? 0 : 12 }}>
      <span style={{ fontSize: 12, fontWeight: 500, color: muted, display: "block", marginBottom: 5 }}>{label}</span>
      <input className="field" type={type} value={value} onChange={onChange} placeholder={placeholder} style={{ width: "100%", padding: "9px 11px", borderRadius: 8, fontSize: 13.5, border: `1px solid ${line}`, background: paper, color: ink, fontFamily: "inherit" }} />
    </label>
  );
}

// ============================================================
// Dashboard (overview or a table's reports) — with regenerate
// ============================================================
function DashboardView({ scope, loading, results, loadError, focusTitle, onFocusSibling, onBack, onExplore, onRegenerate }) {
  // FOCUSED MODE (Explore / Data map): show only the clicked report + sibling chips.
  // The whole scope still ran (and cached) in loadReports; we just render one card.
  if (focusTitle != null) {
    const focused = results.find((r) => r.title === focusTitle) || results[0];
    const siblings = results.filter((r) => !focused || r.title !== focused.title);
    return (
      <div style={{ animation: "rise .35s ease" }}>
        <div style={{ marginBottom: 18 }}>
          <span onClick={onBack} className="navlink" style={{ fontSize: 13, color: blue, cursor: "pointer", fontWeight: 500 }}>← Back to {scope} questions</span>
        </div>
        <div style={{ fontSize: 12, color: blue, fontWeight: 600, letterSpacing: 0.4, marginBottom: 4 }}>{String(scope).toUpperCase()}</div>
        <h1 style={{ fontSize: 25, margin: "0 0 22px", letterSpacing: -0.5, fontWeight: 650 }}>{loading ? "Building your report…" : (focused ? focused.title : "")}</h1>
        {loading ? <LoadingReports /> : (focused && (isKpiResult(focused) ? <KpiTile report={focused} index={0} accent={chartColors[0]} /> : <ReportCard report={focused} index={0} accent={chartColors[0]} />))}
        {!loading && siblings.length > 0 && (
          <div style={{ marginTop: 28 }}>
            <div style={{ fontSize: 12.5, color: muted, fontWeight: 500, marginBottom: 10 }}>More from {scope}</div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
              {siblings.map((s, i) => (
                <div key={i} className="chip" onClick={() => onFocusSibling(s.title)} style={{ padding: "9px 14px", borderRadius: 10, border: `1px solid ${line}`, background: "#fff", fontSize: 13, color: ink, maxWidth: 300, cursor: "pointer" }}>{s.title}</div>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }
  // PLURAL MODE (overview / whole database): unchanged — full grid of report cards.
  return (
    <div style={{ animation: "rise .35s ease" }}>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", marginBottom: 22, flexWrap: "wrap", gap: 12 }}>
        <div>
          <div style={{ fontSize: 12, color: blue, fontWeight: 600, letterSpacing: 0.4, marginBottom: 4 }}>{String(scope).toUpperCase()}</div>
          <h1 style={{ fontSize: 25, margin: 0, letterSpacing: -0.5, fontWeight: 650 }}>Here's what we found</h1>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <RegenButton onClick={onRegenerate} loading={loading} label="New suggestions" />
          <button onClick={onExplore} style={{ padding: "9px 15px", borderRadius: 9, background: "#fff", color: ink, border: `1px solid ${line}`, fontSize: 13.5, fontWeight: 500, cursor: "pointer" }}>
            Explore questions →
          </button>
        </div>
      </div>
      {loadError && !loading && (
        <div style={{ padding: "12px 14px", borderRadius: 9, background: "#fdf8f2", border: `1px solid #ebd9c0`, fontSize: 13, color: amber, marginBottom: 14 }}>
          Couldn't build these reports — {loadError}
        </div>
      )}
      {loading ? <LoadingReports /> : <DashboardGrid results={results} />}
    </div>
  );
}

// Dashboard layout: KPI row (single-number reports, equal weight), then one full-width
// hero chart, then the rest in a responsive grid. Hierarchy comes from LAYOUT, not from
// guessing which metric matters — we can't know that in a stranger's database.
function DashboardGrid({ results }) {
  const kpis = results.filter(isKpiResult);
  const charts = results.filter((r) => !isKpiResult(r));
  const hero = charts[0];
  const rest = charts.slice(1);
  return (
    <>
      {kpis.length > 0 && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(200px,1fr))", gap: 13, marginBottom: 15 }}>
          {kpis.map((r, i) => <KpiTile key={i} report={r} index={i} accent={chartColors[i % chartColors.length]} />)}
        </div>
      )}
      {hero && <div style={{ marginBottom: 15 }}><ReportCard report={hero} index={0} accent={chartColors[0]} /></div>}
      {rest.length > 0 && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(330px,1fr))", gap: 15 }}>
          {rest.map((r, i) => <ReportCard key={i} report={r} index={i + 1} accent={chartColors[(i + 1) % chartColors.length]} />)}
        </div>
      )}
    </>
  );
}

function RegenButton({ onClick, loading, label = "Regenerate" }) {
  return (
    <button className="regen" onClick={onClick} disabled={loading}
      style={{ padding: "9px 13px", borderRadius: 9, background: "#fff", color: muted, border: `1px solid ${line}`, fontSize: 13, fontWeight: 500, cursor: loading ? "default" : "pointer", display: "flex", alignItems: "center", gap: 7, fontFamily: "inherit" }}>
      <span style={{ display: "inline-block", animation: loading ? "spin .7s linear infinite" : "none" }}>↻</span> {label}
    </button>
  );
}

// ============================================================
// Explore — upfront fetch of per-table suggestions, regenerate per category
// ============================================================
function ExploreView({ username, tables, labels, onRun }) {
  const [data, setData] = useState({});        // { table: [suggestions] } — filled lazily
  const [failed, setFailed] = useState({});    // { table: errorMessage } — a failed fetch is NOT "no questions"
  const [loadingTable, setLoadingTable] = useState(null);
  const [open, setOpen] = useState(null);
  const [regenning, setRegenning] = useState(null);

  // Label priority: DB-provided friendly label -> prettified table name.
  const friendly = (name) => (labels && labels[name]) || name.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

  const areas = (tables || []).filter((t) => (DEMO ? DEMO_SUGGESTIONS[t.name] : true));

  // LAZY: fetch a table's questions only when its section is opened, and remember it.
  // Fetching all tables upfront cost one LLM call PER TABLE on first visit (~15 for
  // Pagila) — fine once cached, unusable cold, which is exactly what a first visit is.
  // Trade-off: the question count can't be shown until a section has been opened.
  async function toggle(name, force) {
    if (open === name && !force) { setOpen(null); return; }
    setOpen(name);
    if (data[name] && !force) return;          // already fetched — free
    setLoadingTable(name);
    setFailed((f) => { const n = { ...f }; delete n[name]; return n; });
    try {
      if (DEMO) { await wait(500); setData((d) => ({ ...d, [name]: DEMO_SUGGESTIONS[name] || [] })); }
      else { const r = await apiReports(username || "user", name); setData((d) => ({ ...d, [name]: r })); }
    } catch (e) {
      // A failed request is NOT "no questions" — saying so would be a confident lie.
      // Surface the failure and let the user retry.
      setFailed((f) => ({ ...f, [name]: (e && e.message) || "Couldn't load questions." }));
    }
    finally { setLoadingTable(null); }
  }

  async function regen(table) {
    setRegenning(table);
    try {
      if (DEMO) { await wait(600); setData((d) => ({ ...d, [table]: [...(d[table] || [])].reverse() })); }
      else { const fresh = await apiRegenerate(username || "user", table); setData((d) => ({ ...d, [table]: fresh })); }
    } catch {} finally { setRegenning(null); }
  }

  return (
    <div style={{ animation: "rise .35s ease" }}>
      <h1 style={{ fontSize: 25, margin: "0 0 6px", letterSpacing: -0.5, fontWeight: 650 }}>What do you want to know?</h1>
      <p style={{ color: muted, fontSize: 14, margin: "0 0 24px" }}>Pick an area, then a question — we'll build that report.</p>
      <div style={{ display: "grid", gap: 12 }}>
        {areas.map(({ name }) => {
          const suggestions = data[name];
          const isOpen = open === name;
          const isLoading = loadingTable === name;
          return (
            <div key={name} style={{ background: "#fff", border: `1px solid ${line}`, borderRadius: 13, overflow: "hidden" }}>
              <div style={{ padding: "16px 18px", display: "flex", alignItems: "center", gap: 12 }}>
                <span onClick={() => toggle(name)} style={{ width: 34, height: 34, borderRadius: 9, background: isOpen ? blue : "#eef1f0", display: "grid", placeItems: "center", color: isOpen ? "#fff" : blue, fontSize: 15, flexShrink: 0, cursor: "pointer" }}>◆</span>
                <div onClick={() => toggle(name)} style={{ fontWeight: 600, fontSize: 15, cursor: "pointer", flex: 1 }}>{friendly(name)}</div>
                {suggestions && <RegenButton onClick={() => regen(name)} loading={regenning === name} label="" />}
                {suggestions && !failed[name] && <span style={{ color: muted, fontSize: 13 }}>{suggestions.length}</span>}
                <span onClick={() => toggle(name)} style={{ color: muted, transform: isOpen ? "rotate(90deg)" : "none", transition: "transform .15s", cursor: "pointer" }}>›</span>
              </div>
              {isOpen && (
                <div style={{ borderTop: `1px solid ${line}`, padding: "6px 0" }}>
                  {isLoading && <div style={{ padding: "11px 60px", fontSize: 13.5, color: muted }}>Finding the questions we can answer…</div>}
                  {!isLoading && failed[name] && (
                    <div style={{ padding: "12px 18px 12px 60px", fontSize: 13, color: amber }}>
                      Couldn't load questions for this area — {failed[name]}
                      <span onClick={() => toggle(name, true)} style={{ marginLeft: 8, color: blue, cursor: "pointer", fontWeight: 500 }}>Retry</span>
                    </div>
                  )}
                  {!isLoading && !failed[name] && (suggestions || []).map((s, i) => (
                    <div key={i} className="qrow" onClick={() => onRun(name, friendly(name), s.title)} style={{ padding: "11px 18px 11px 60px", fontSize: 14, cursor: "pointer", color: ink, display: "flex", alignItems: "center", gap: 8 }}>
                      <span style={{ color: blue }}>→</span> {s.title}
                    </div>
                  ))}
                  {!isLoading && !failed[name] && suggestions && suggestions.length === 0 && <div style={{ padding: "11px 60px", fontSize: 13.5, color: muted }}>No questions available for this table.</div>}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ============================================================
// Table questions (Data map -> a table's report questions, no SQL run yet)
// ============================================================
function TableQuestionsView({ loading, reports, table, label, onRun, onBack }) {
  return (
    <div style={{ animation: "rise .35s ease" }}>
      <div style={{ marginBottom: 18 }}>
        <span onClick={onBack} className="navlink" style={{ fontSize: 13, color: blue, cursor: "pointer", fontWeight: 500 }}>← Back to Data map</span>
      </div>
      <div style={{ fontSize: 12, color: blue, fontWeight: 600, letterSpacing: 0.4, marginBottom: 4 }}>
        {String(label).toUpperCase()} <span className="mono" style={{ color: muted, fontWeight: 400, letterSpacing: 0 }}>· {table}</span>
      </div>
      <h1 style={{ fontSize: 25, margin: "0 0 6px", letterSpacing: -0.5, fontWeight: 650 }}>What do you want to know?</h1>
      <p style={{ color: muted, fontSize: 14, margin: "0 0 24px" }}>Pick a question and we'll build just that report.</p>
      {loading ? (
        <div style={{ display: "grid", gap: 12 }}>{[0, 1, 2].map((i) => <div key={i} style={{ height: 56, background: "#fff", border: `1px solid ${line}`, borderRadius: 13 }} />)}</div>
      ) : reports.length > 0 ? (
        <div style={{ display: "grid", gap: 12 }}>
          {reports.map((s, i) => (
            <div key={i} className="qrow" onClick={() => onRun(s.title)} style={{ background: "#fff", border: `1px solid ${line}`, borderRadius: 13, padding: "16px 18px", fontSize: 14.5, cursor: "pointer", color: ink, display: "flex", alignItems: "center", gap: 10 }}>
              <span style={{ color: blue }}>→</span> {s.title}
            </div>
          ))}
        </div>
      ) : (
        <div style={{ background: "#fff", border: `1px solid ${line}`, borderRadius: 13, padding: "20px 18px", color: muted, fontSize: 14 }}>No questions available for this table.</div>
      )}
    </div>
  );
}

// ============================================================
// Data map (ER diagram) — visible lines, clickable tables
// ============================================================
function SchemaView({ tables, onOpenTable }) {
  const layout = useMemo(() => computeLayout(tables || []), [tables]);
  const W = 900, H = Math.max(420, layout.rows * 130 + 40);
  const [hover, setHover] = useState(null);
  const hasEdges = layout.edges.length > 0;
  return (
    <div style={{ animation: "rise .35s ease" }}>
      <h1 style={{ fontSize: 25, margin: "0 0 6px", letterSpacing: -0.5, fontWeight: 650 }}>Data map</h1>
      <p style={{ color: muted, fontSize: 14, margin: "0 0 22px" }}>
        {hasEdges ? "How your tables connect. Click any table to see its reports." : "Your tables. Click any table to see its reports."}
      </p>
      <div style={{ background: "#fff", border: `1px solid ${line}`, borderRadius: 14, padding: 16, overflowX: "auto" }}>
        <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ minWidth: 640 }}>
          {layout.edges.map((e, i) => {
            const active = hover && (e.from === hover || e.to === hover);
            return <line key={i} x1={e.x1} y1={e.y1} x2={e.x2} y2={e.y2} stroke={active ? blue : "#c4bfb2"} strokeWidth={active ? 2 : 1.4} opacity={hover && !active ? 0.25 : 1} />;
          })}
          {layout.nodes.map((n) => {
            const active = hover === n.name;
            return (
              <g key={n.name} style={{ cursor: "pointer" }} onClick={() => onOpenTable(n.name)} onMouseEnter={() => setHover(n.name)} onMouseLeave={() => setHover(null)}>
                <rect x={n.x} y={n.y} width={n.w} height={30} rx={7} fill={active ? blue : "#fff"} stroke={blue} strokeWidth={1.4} />
                <text x={n.x + n.w / 2} y={n.y + 19} textAnchor="middle" fontFamily="'JetBrains Mono', monospace" fontSize={12} fill={active ? "#fff" : ink}>{n.name}</text>
              </g>
            );
          })}
        </svg>
      </div>
      <p style={{ color: muted, fontSize: 12.5, marginTop: 12 }}>
        {(tables || []).length} tables
        {hasEdges ? " · relationships from your foreign keys" : " · no foreign-key relationships defined"}
        {" · click a table for its reports"}
      </p>
    </div>
  );
}
function computeLayout(tables) {
  const perRow = 4, nodeW = 150, gapX = 40, gapY = 100, startX = 30, startY = 30;
  const pos = {};
  const nodes = tables.map((t, i) => {
    const col = i % perRow, row = Math.floor(i / perRow);
    const x = startX + col * (nodeW + gapX), y = startY + row * gapY;
    pos[t.name] = { x: x + nodeW / 2, y: y + 15 };
    return { name: t.name, x, y, w: nodeW };
  });
  const edges = [];
  tables.forEach((t) => (t.refs || []).forEach((r) => { if (pos[t.name] && pos[r]) edges.push({ x1: pos[t.name].x, y1: pos[t.name].y, x2: pos[r].x, y2: pos[r].y, from: t.name, to: r }); }));
  return { nodes, edges, rows: Math.ceil(tables.length / perRow) };
}

// ============================================================
// Report card — full chart dropdown (suggested + all types)
// ============================================================
// A single number (one row, one numeric column) -> KPI tile. Everything else -> chart tile.
function isKpiResult(r) {
  return r && r.rows && r.rows.length === 1 && r.rows[0].length === 1 && !isNaN(Number(r.rows[0][0]));
}

// KPI tile: short label + big number. Coloured top-strip from the data palette.
function KpiTile({ report, index, accent }) {
  const val = report.rows[0][0];
  const money = /payment|revenue|sales|amount|collect|total.*paid/i.test(report.title || "");
  return (
    <div className="tile" style={{ ...cardBase, padding: "16px 18px", cursor: "default", borderTop: `3px solid ${accent}`, animation: `rise .4s ease ${index * 0.05}s both` }}>
      <div style={{ fontSize: 12.5, color: blue, fontWeight: 600, marginBottom: 10 }}>{report.title}</div>
      <div className="mono" style={{ fontSize: 28, fontWeight: 600, letterSpacing: -1, color: ink, lineHeight: 1 }}>
        {money ? "$" + formatCompact(val) : formatNum(val)}
      </div>
    </div>
  );
}

function ReportCard({ report, index, accent = chartColors[0] }) {
  const suggested = (report.charts && report.charts.length ? report.charts : ["table"]).filter((c) => c !== "kpi");
  const list = suggested.length ? suggested : ["table"];
  const [chart, setChart] = useState(list[0]);
  const rows = report.rows || [];
  const failed = report.error && !rows.length;
  const others = ALL_CHARTS.filter((c) => c !== "kpi" && !list.includes(c));

  return (
    <div className="tile" style={{ ...cardBase, cursor: "default", animation: `rise .4s ease ${index * 0.05}s both` }}>
      <div style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontWeight: 600, fontSize: 14.5, color: blue, letterSpacing: -0.1 }}>{report.title}</div>
          {!failed && (
            <div style={{ color: muted, fontSize: 11.5, marginTop: 5 }}>
              {rows.length} rows{chart !== "table" && chart !== "kpi" && rows.length > 12 ? " · charting first 12" : ""}
            </div>
          )}
        </div>
        {!failed && (
          <select value={chart} onChange={(e) => setChart(e.target.value)} style={{ fontSize: 12, padding: "5px 8px", borderRadius: 7, border: `1px solid ${line}`, background: paper, color: ink, cursor: "pointer", fontFamily: "inherit" }}>
            <optgroup label="Suggested">{list.map((c) => <option key={c} value={c}>{chartLabel(c)}</option>)}</optgroup>
            {others.length > 0 && <optgroup label="All types">{others.map((c) => <option key={c} value={c}>{chartLabel(c)}</option>)}</optgroup>}
          </select>
        )}
      </div>
      <div style={{ marginTop: 14 }}>{failed ? <FailNotice query={report.query} /> : <ChartRender type={chart} rows={rows} accent={accent} title={report.title} query={report.query} columns={report.columns} />}</div>
      {rows.length > 0 && <QueryDetails query={report.query} />}
    </div>
  );
}

function Dot({ color, text }) { return <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 11.5, fontWeight: 500, color }}><span style={{ width: 6, height: 6, borderRadius: "50%", background: color }} />{text}</span>; }
function FailNotice({ query }) {
  return (
    <div style={{ padding: "12px 14px", borderRadius: 9, background: "#fdf8f2", border: `1px solid #ebd9c0` }}>
      <div style={{ fontSize: 12.5, color: amber }}>Couldn't validate a query for this — nothing shown rather than a guess.</div>
      {query && <QueryDetails query={query} label="See the query that failed" />}
    </div>
  );
}

// ============================================================
// Charts (bar / line / pie / kpi / scatter / table)
// ============================================================
// Multi-colour only when bars are genuine CATEGORIES. Shape alone can't decide this:
// "Top Spending Customers"(5 rows) and "Rentals by Category"(5 rows) look identical but
// mean different things. A RANKING compares one metric across items -> one colour
// (colouring each differently would imply they're different kinds of thing). A CATEGORY
// breakdown shows distinct buckets -> colour each. Intent lives in the title, so read it
// there, and default to single-colour when unsure.
function isCategorical(title, n) {
  if (n < 2 || n > 12) return false;                  // too many bars: colour stops helping
  const t = (title || "").toLowerCase();
  // A RANKING compares one metric across items ("top 5 customers") -> one colour, because
  // colouring each differently would imply they're different kinds of thing.
  if (/\btop\b|\bbest\b|\bworst\b|\bhighest\b|\blowest\b|\bmost\b|\bleast\b|\branking\b|\brank\b/.test(t)) return false;
  // A TIME SERIES is one metric over time -> one colour.
  if (/\btrend\b|over time|monthly|daily|weekly|yearly|by month|by day|by year|per month|per day/.test(t)) return false;
  return true;                                        // otherwise: distinct buckets -> colour each
}
// X-axis labels collide when they're long ("TELEGRAPH VOYAGER" next to "WIFE TURN").
// Rotating them is the usual fix but it's hard to read; instead we stack each word on
// its own line under the bar, which keeps them horizontal and legible.
function WrappedTick({ x, y, payload }) {
  const words = String(payload && payload.value != null ? payload.value : "").split(/\s+/).filter(Boolean).slice(0, 3);
  return (
    <g transform={`translate(${x},${y})`}>
      {words.map((w, i) => (
        <text key={i} x={0} y={0} dy={13 + i * 11} textAnchor="middle" fill={ink} fontSize={10}>
          {w.length > 12 ? w.slice(0, 12) + "…" : w}
        </text>
      ))}
    </g>
  );
}
// Reserve enough axis height for the tallest stacked label.
function axisHeight(data) {
  const maxWords = Math.min(3, Math.max(1, ...data.map((d) => String(d.label).split(/\s+/).filter(Boolean).length)));
  return 16 + maxWords * 11;
}
// Vertical bars give each category only (tile width / n) pixels. Long names ("BUCKET
// BROTHERHOOD") can't fit in ~35px no matter how we wrap or rotate them. Horizontal bars
// put the label on the Y axis where there's room to read it — the standard fix, and what
// every real BI tool does. Flip when the labels are long enough to collide.
function preferHorizontal(data) {
  if (data.length < 4) return false;
  const avgLen = data.reduce((s, d) => s + String(d.label).length, 0) / data.length;
  return avgLen > 9;
}

function ChartRender({ type, rows, accent = chartColors[0], title = "", query, columns }) {
  if (!rows.length) return <Empty query={query} />;
  const nCols = rows[0].length;
  if (type === "kpi") {
    // KPI: show the numeric value in the row (find it by type, not position)
    const numIdx = findNumericCol(rows);
    const idx = numIdx >= 0 ? numIdx : nCols - 1;
    return <div className="mono" style={{ fontSize: 38, fontWeight: 600, color: ink, letterSpacing: -1, padding: "12px 2px" }}>{formatNum(rows[0][idx])}</div>;
  }
  if (type === "table") return <DataTable rows={rows} columns={columns} />;

  if (type === "scatter") {
    const pts = rows.slice(0, 60).map((r) => ({ x: Number(r[0]) || 0, y: Number(r[nCols - 1]) || 0 }));
    return (
      <ResponsiveContainer width="100%" height={250}>
        <ScatterChart margin={{ top: 8, right: 12, bottom: 8, left: -8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={line} />
          <XAxis type="number" dataKey="x" tick={{ fontSize: 11, fill: ink }} />
          <YAxis type="number" dataKey="y" tick={{ fontSize: 11, fill: ink }} />
          <Tooltip cursor={{ strokeDasharray: "3 3" }} />
          <Scatter data={pts} fill={accent} />
        </ScatterChart>
      </ResponsiveContainer>
    );
  }

  // For bar/line/pie: find the label column (text/temporal) and value column (numeric)
  // by TYPE, not position — SQL may return them in either order.
  const labelIdx = findLabelCol(rows);
  const valueIdx = findNumericCol(rows);
  const li = labelIdx >= 0 ? labelIdx : 0;
  const vi = valueIdx >= 0 ? valueIdx : nCols - 1;
  const data = rows.slice(0, 12).map((row) => ({ label: String(row[li]), value: Number(row[vi]) || 0 }));

  if (type === "pie") return (
    <ResponsiveContainer width="100%" height={250}><PieChart><Pie data={data} dataKey="value" nameKey="label" cx="50%" cy="50%" outerRadius={88}>{data.map((_, i) => <Cell key={i} fill={chartColors[i % chartColors.length]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer>);
  if (type === "line") return (
    <ResponsiveContainer width="100%" height={270}><LineChart data={data} margin={{ top: 6, right: 10, bottom: 4, left: -12 }}><CartesianGrid strokeDasharray="3 3" stroke={line} /><XAxis dataKey="label" tick={<WrappedTick />} interval={0} height={axisHeight(data)} /><YAxis tick={{ fontSize: 11, fill: ink }} /><Tooltip /><Line type="monotone" dataKey="value" stroke={accent} strokeWidth={2.5} dot={{ r: 3, fill: accent }} /></LineChart></ResponsiveContainer>);
  const multi = isCategorical(title, data.length);
  const cells = data.map((_, i) => <Cell key={i} fill={multi ? chartColors[i % chartColors.length] : accent} />);

  if (preferHorizontal(data)) {
    return (
      <ResponsiveContainer width="100%" height={Math.max(200, 34 * data.length + 30)}>
        <BarChart data={data} layout="vertical" margin={{ top: 6, right: 16, bottom: 4, left: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={line} horizontal={false} />
          <XAxis type="number" tick={{ fontSize: 11, fill: ink }} />
          <YAxis type="category" dataKey="label" width={132} interval={0}
            tick={{ fontSize: 10.5, fill: ink }}
            tickFormatter={(v) => (String(v).length > 20 ? String(v).slice(0, 20) + "…" : String(v))} />
          <Tooltip cursor={{ fill: "rgba(48,105,145,.06)" }} />
          <Bar dataKey="value" radius={[0, 4, 4, 0]}>{cells}</Bar>
        </BarChart>
      </ResponsiveContainer>
    );
  }
  return (
    <ResponsiveContainer width="100%" height={270}><BarChart data={data} margin={{ top: 6, right: 10, bottom: 4, left: -12 }}><CartesianGrid strokeDasharray="3 3" stroke={line} vertical={false} /><XAxis dataKey="label" tick={<WrappedTick />} interval={0} height={axisHeight(data)} /><YAxis tick={{ fontSize: 11, fill: ink }} /><Tooltip cursor={{ fill: "rgba(48,105,145,.06)" }} /><Bar dataKey="value" radius={[4, 4, 0, 0]}>{cells}</Bar></BarChart></ResponsiveContainer>);
}

// find the first column whose values are numeric (across a few sample rows)
function findNumericCol(rows) {
  const n = rows[0].length;
  for (let c = 0; c < n; c++) {
    const v = rows[0][c];
    if (typeof v === "number") return c;
    if (typeof v === "string" && v.trim() !== "" && !isNaN(Number(v))) return c;
  }
  return -1;
}
// find the first column that's NOT numeric (text/label) — for the category axis
function findLabelCol(rows) {
  const numIdx = findNumericCol(rows);
  const n = rows[0].length;
  for (let c = 0; c < n; c++) {
    if (c === numIdx) continue;
    return c; // first non-numeric column
  }
  return -1;
}
function DataTable({ rows, columns }) {
  const [expanded, setExpanded] = useState(false);
  const shown = expanded ? rows.slice(0, 200) : rows.slice(0, 8);
  // Column names come from PostgreSQL's cursor.description (the column name, or whatever
  // alias the query gave it). Without a header the user is left guessing what a number
  // means — "2,022 | 16,044" is meaningless until you know it's year and rental count.
  const heads = columns && columns.length === (rows[0] || []).length ? columns : null;
  return (
    <div style={{ overflowX: "auto", border: `1px solid ${tableLine}`, borderRadius: 9 }}>
      <table className="mono" style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
        {heads && (
          <thead>
            <tr style={{ background: paper, borderBottom: `1.5px solid ${tableLine}` }}>
              {heads.map((h, i) => (
                <th key={i} style={{ padding: "8px 11px", textAlign: "left", fontSize: 11, fontWeight: 600, color: ink, whiteSpace: "nowrap", letterSpacing: 0.2, borderRight: i < heads.length - 1 ? `1px solid ${tableLine}` : "none" }}>{h}</th>
              ))}
            </tr>
          </thead>
        )}
        <tbody>
          {shown.map((row, ri) => (
            <tr key={ri} style={{ borderBottom: ri < shown.length - 1 ? `1px solid ${tableLine}` : "none" }}>
              {row.map((cell, ci) => (
                <td key={ci} style={{ padding: "7px 11px", color: ink, whiteSpace: "nowrap", borderRight: ci < row.length - 1 ? `1px solid ${tableLine}` : "none" }}>{typeof cell === "number" ? formatNum(cell) : String(cell)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > 8 && (
        <div onClick={() => setExpanded(!expanded)} className="qrow"
          style={{ padding: "8px 11px", fontSize: 11.5, color: blue, borderTop: `1px solid ${tableLine}`, cursor: "pointer", fontWeight: 500 }}>
          {expanded ? "Show less" : `Show ${rows.length - 8} more`}
        </div>
      )}
    </div>
  );
}
function LoadingReports() {
  return <div style={{ display: "grid", gap: 16 }}>{[0, 1, 2].map((i) => <div key={i} style={{ ...cardBase, cursor: "default" }}><div style={{ height: 13, width: `${38 + i * 14}%`, background: line, borderRadius: 4 }} /><div style={{ height: 110, marginTop: 16, borderRadius: 8, background: "linear-gradient(90deg,#f1eee7 25%,#f8f6f1 50%,#f1eee7 75%)", backgroundSize: "200% 100%", animation: "shimmer 1.3s linear infinite" }} /></div>)}</div>;
}
// An empty result is the quietest failure mode there is: the query ran, Postgres was
// happy, and the user gets nothing. That's indistinguishable from "your data genuinely
// has none" unless we say what was actually asked — so we do.
function Empty({ query }) {
  return (
    <div style={{ padding: "16px 14px", borderRadius: 9, background: paper, border: `1px solid ${line}` }}>
      <div style={{ fontSize: 13, fontWeight: 500, color: ink, marginBottom: 4 }}>No matching data</div>
      <div style={{ fontSize: 12.5, color: muted, lineHeight: 1.5 }}>
        The query ran successfully and returned nothing. Either your data genuinely has no matches,
        or the question was interpreted more narrowly than you meant — check the query below.
      </div>
      {query && <QueryDetails query={query} label="See the query that ran" open />}
    </div>
  );
}

// The exact SQL behind a report. Collapsed by default so it never gets in a normal
// user's way, but always one click from view — a report you can't inspect is a report
// you have to take on faith, which is the opposite of the point.
function QueryDetails({ query, label = "See the query", open = false }) {
  if (!query) return null;
  return (
    <details open={open} style={{ marginTop: 10 }}>
      <summary style={{ fontSize: 11.5, color: blue, cursor: "pointer", fontWeight: 500 }}>{label}</summary>
      <pre className="mono" style={{ marginTop: 8, padding: 12, background: paper, border: `1px solid ${line}`, borderRadius: 8, fontSize: 11, lineHeight: 1.5, overflowX: "auto", whiteSpace: "pre-wrap", color: ink }}>{String(query).trim()}</pre>
    </details>
  );
}
function Spinner() { return <span style={{ width: 14, height: 14, borderRadius: "50%", border: "2px solid rgba(255,255,255,.4)", borderTopColor: "#fff", display: "inline-block", animation: "spin .7s linear infinite" }} />; }
const cardBase = { background: "#fff", border: `1px solid ${line}`, borderRadius: 13, padding: 18, boxShadow: "0 1px 2px rgba(26,29,41,.03)" };
function chartLabel(c) { return { bar: "Bar", line: "Line", pie: "Pie", kpi: "KPI", table: "Table", scatter: "Scatter" }[c] || c; }
// Compact form for big headline numbers on KPI tiles: 67416.51 -> "67.4K".
function formatCompact(v) {
  const n = Number(v);
  if (isNaN(n)) return String(v);
  if (Math.abs(n) >= 1000) return (n / 1000).toFixed(1).replace(/\.0$/, "") + "K";
  return Number.isInteger(n) ? n.toLocaleString() : n.toFixed(2);
}
function formatNum(v) { const n = Number(v); if (isNaN(n)) return String(v); if (Number.isInteger(n)) return n.toLocaleString(); return n.toLocaleString(undefined, { maximumFractionDigits: 2 }); }
function parseSchema(ddl) {
  const tables = []; const re = /CREATE TABLE (\w+)/g; let m;
  while ((m = re.exec(ddl)) !== null) tables.push({ name: m[1], refs: [] });
  const blocks = ddl.split(/CREATE TABLE /).slice(1);
  blocks.forEach((b, i) => { const refs = [...b.matchAll(/REFERENCES (\w+)/g)].map((x) => x[1]); if (tables[i]) tables[i].refs = [...new Set(refs)]; });
  return tables;
}