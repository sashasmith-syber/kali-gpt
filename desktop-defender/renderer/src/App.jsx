/**
 * Desktop Defender App — Modernized Tokyo Noir UI
 * Author: sashasmith-syber
 */
import React, { useEffect, useMemo, useState } from "react";
import axios from "axios";

const DEFAULT_POLICIES = {
  mode: "alert",
  monitorProcesses: true,
  monitorFiles: true,
  monitorLogins: true,
  autoContainHighRisk: false
};

function App() {
  const [config, setConfig] = useState({
    agentBaseUrl: "http://127.0.0.1:8787",
    agentToken: ""
  });
  const [securityWarning, setSecurityWarning] = useState("");
  const [health, setHealth] = useState({ status: "unknown" });
  const [incidents, setIncidents] = useState([]);
  const [severityFilter, setSeverityFilter] = useState("all");
  const [policies, setPolicies] = useState(DEFAULT_POLICIES);
  const [message, setMessage] = useState("Ready. Configure agent token and check health.");

  const client = useMemo(() => {
    return axios.create({
      baseURL: config.agentBaseUrl,
      timeout: 8000,
      headers: {
        "X-Agent-Token": config.agentToken
      }
    });
  }, [config]);

  useEffect(() => {
    (async () => {
      if (window.desktopDefender?.getConfig) {
        const saved = await window.desktopDefender.getConfig();
        setConfig({
          agentBaseUrl: saved.agentBaseUrl || "http://127.0.0.1:8787",
          agentToken: saved.agentToken || ""
        });
        if (!saved.agentToken) {
          setSecurityWarning(
            "Agent token not configured. Set a secure token to connect to the local security agent."
          );
        } else {
          setSecurityWarning("");
        }
      }
    })();
  }, []);

  async function refreshHealth() {
    try {
      const { data } = await client.get("/health");
      setHealth(data);
      setMessage("Agent reachable and healthy.");
    } catch (err) {
      setHealth({ status: "offline" });
      setMessage(`Health check failed: ${err.message}`);
    }
  }

  async function refreshIncidents() {
    try {
      const { data } = await client.get("/incidents");
      setIncidents(data.incidents || []);
      setMessage(`Loaded ${(data.incidents || []).length} incident(s).`);
    } catch (err) {
      setMessage(`Failed to load incidents: ${err.message}`);
    }
  }

  async function saveConfig() {
    try {
      const payload = { agentBaseUrl: config.agentBaseUrl };
      if (config.agentToken) payload.agentToken = config.agentToken;
      const result = await window.desktopDefender?.setConfig(payload);
      if (result && result.ok === false) {
        setMessage(`Save config failed: ${result.error}`);
        return;
      }
      setSecurityWarning(config.agentToken ? "" : securityWarning);
      setMessage("Local configuration saved.");
    } catch (err) {
      setMessage(`Save config failed: ${err.message}`);
    }
  }

  async function savePolicies() {
    try {
      await client.post("/policy", policies);
      setMessage(`Policy updated (mode: ${policies.mode}).`);
    } catch (err) {
      setMessage(`Policy update failed: ${err.message}`);
    }
  }

  async function runQuickScan() {
    try {
      const { data } = await client.post("/scan/quick", {});
      setMessage(`Quick scan complete. Findings: ${data.findings}`);
      await refreshIncidents();
    } catch (err) {
      setMessage(`Quick scan failed: ${err.message}`);
    }
  }

  const filteredIncidents =
    severityFilter === "all"
      ? incidents
      : incidents.filter((i) => (i.severity || "").toLowerCase() === severityFilter);

  return (
    <div className="layout">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">DD</div>
          <div>
            <h1>Desktop Defender</h1>
            <p className="author">Local Defensive Agent Console · sashasmith-syber</p>
          </div>
        </div>

        <div className="metrics">
          <div className="pill">
            <span className={`dot ${health.status === "healthy" ? "healthy" : health.status === "offline" ? "offline" : ""}`} />
            <span>Agent:</span>
            <strong>{health.status}</strong>
          </div>
          <div className="pill">
            <span>Mode:</span>
            <strong>{health.policy_mode || policies.mode}</strong>
          </div>
          <div className="pill">
            <span>Incidents:</span>
            <strong>{incidents.length}</strong>
          </div>
        </div>
      </header>

      {securityWarning && (
        <section className="warning-banner">
          <p><strong>Security Warning:</strong> {securityWarning}</p>
          <p>
            Locate the generated token in the agent startup logs or <code>~/.desktop-defender-agent-token</code>.
          </p>
        </section>
      )}

      <div className="grid-2">
        <section className="card">
          <h2>Agent Connection</h2>
          <div className="field">
            <label>Agent Base URL</label>
            <input
              type="text"
              value={config.agentBaseUrl}
              onChange={(e) => setConfig({ ...config, agentBaseUrl: e.target.value })}
            />
          </div>
          <div className="field">
            <label>Agent Token</label>
            <input
              type="password"
              autoComplete="off"
              placeholder="dd_..."
              value={config.agentToken}
              onChange={(e) => setConfig({ ...config, agentToken: e.target.value })}
            />
          </div>
          <div className="row">
            <button className="primary" onClick={saveConfig}>Save Config</button>
            <button className="secondary" onClick={refreshHealth}>Check Health</button>
          </div>

          <div className="health-grid">
            <div className="stat-box">
              <span>Status</span>
              <strong>{health.status || "unknown"}</strong>
            </div>
            <div className="stat-box">
              <span>Version</span>
              <strong>{health.version || "—"}</strong>
            </div>
            <div className="stat-box">
              <span>Agent Incidents</span>
              <strong>{health.incident_count ?? "—"}</strong>
            </div>
          </div>
        </section>

        <section className="card">
          <h2>Defensive Policy</h2>
          <div className="field">
            <label>Response Mode</label>
            <select
              value={policies.mode}
              onChange={(e) => setPolicies({ ...policies, mode: e.target.value })}
            >
              <option value="monitor">monitor (observe only)</option>
              <option value="alert">alert (record incidents)</option>
              <option value="contain">contain (allow process suspension)</option>
            </select>
          </div>

          <div className="toggle-list">
            {[
              ["monitorProcesses", "Monitor Processes"],
              ["monitorFiles", "Monitor File Integrity"],
              ["monitorLogins", "Monitor Login Signals"],
              ["autoContainHighRisk", "Auto-contain High Risk Alerts"]
            ].map(([key, label]) => (
              <label className="toggle-row" key={key}>
                <span>{label}</span>
                <input
                  type="checkbox"
                  checked={policies[key]}
                  onChange={(e) => setPolicies({ ...policies, [key]: e.target.checked })}
                />
              </label>
            ))}
          </div>

          <div className="row">
            <button className="primary" onClick={savePolicies}>Save Policy</button>
            <button className="secondary" onClick={runQuickScan}>Run Quick Scan</button>
          </div>
        </section>
      </div>

      <section className="card">
        <div className="incidents-header">
          <h2 style={{ margin: 0 }}>Incidents</h2>
          <div className="filter-group">
            {["all", "high", "medium", "low"].map((sev) => (
              <button
                key={sev}
                className={`filter-btn ${severityFilter === sev ? "active" : ""}`}
                onClick={() => setSeverityFilter(sev)}
              >
                {sev.toUpperCase()}
              </button>
            ))}
            <button className="secondary" onClick={refreshIncidents}>
              Refresh
            </button>
          </div>
        </div>

        {filteredIncidents.length === 0 ? (
          <div className="empty">No incidents match the current filter.</div>
        ) : (
          <ul className="incident-list">
            {filteredIncidents.map((i) => (
              <li className="incident-item" key={i.id}>
                <div>
                  <span className={`badge ${(i.severity || "low").toLowerCase()}`}>
                    {i.severity}
                  </span>
                  <strong>{i.type}</strong> — {i.summary}
                </div>
                <span className="incident-meta">
                  {i.timestamp ? new Date(i.timestamp).toLocaleTimeString() : ""}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="status-bar">{message}</div>
    </div>
  );
}

export default App;
