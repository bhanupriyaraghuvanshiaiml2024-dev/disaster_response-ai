import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "./App.css";

const API_BASE = "http://127.0.0.1:8000";

const PRIORITY_COLORS = {
  Critical: "#dc2626",
  High: "#ea580c",
  Medium: "#eab308",
};

export default function App() {
  const [data, setData] = useState({
    total_incidents: 0,
    total_reports_processed: 0,
    noise_filtered: 0,
    active_conflicts: 0,
    incidents: [],
    discarded_noise: [],
    remaining_sim_reports: 12,
  });
  const [archived, setArchived] = useState([]);
  const [selectedIncident, setSelectedIncident] = useState(null);
  const [rightTab, setRightTab] = useState("report"); // "inspect" | "report" | "history"
  const [loading, setLoading] = useState(false);

  // Live report form state
  const [reportText, setReportText] = useState("");
  const [reportSource, setReportSource] = useState("citizen_call");
  const [reportLocation, setReportLocation] = useState("Vijay Nagar Square, Indore");
  const [reportCasualties, setReportCasualties] = useState(0);
  const [reportImage, setReportImage] = useState(null);

  const mapRef = useRef(null);
  const markersLayerRef = useRef(null);

  const fetchIncidents = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/v1/incidents`);
      const json = await res.json();
      setData(json);
      if (selectedIncident) {
        const updated = json.incidents.find(
          (i) => i.incident_id === selectedIncident.incident_id
        );
        setSelectedIncident(updated || null);
      }
    } catch (err) {
      console.error("Backend not reachable:", err);
    }
  };

  const fetchArchive = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/v1/archive`);
      const json = await res.json();
      setArchived(json.archived_incidents || []);
    } catch (err) {
      console.error("Archive fetch failed:", err);
    }
  };

  const selectIncidentAndInspect = (inc) => {
    setSelectedIncident(inc);
    setRightTab("inspect");
  };

  // Initialize Leaflet Map centered on Indore
  useEffect(() => {
    if (!mapRef.current) {
      const map = L.map("indore-map").setView([22.725, 75.875], 12);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(map);
      markersLayerRef.current = L.layerGroup().addTo(map);
      mapRef.current = map;
    }
    fetchIncidents();
    fetchArchive();
  }, []);

  // Update map markers whenever incidents change
  useEffect(() => {
    if (!markersLayerRef.current) return;
    markersLayerRef.current.clearLayers();

    data.incidents.forEach((inc) => {
      const color = PRIORITY_COLORS[inc.priority] || "#2563eb";
      const marker = L.circleMarker([inc.lat, inc.lon], {
        radius: 12,
        fillColor: color,
        color: "#ffffff",
        weight: 2,
        opacity: 1,
        fillOpacity: 0.9,
      });

      marker.bindPopup(
        `<strong>[${inc.incident_id}] ${inc.category}</strong><br/>
         Location: ${inc.location}<br/>
         Priority: ${inc.priority} | Reports: ${inc.report_count}<br/>
         ${inc.has_conflict ? "<span style='color:red'>⚠️ Conflict Detected</span>" : ""}`
      );

      marker.on("click", () => selectIncidentAndInspect(inc));
      marker.addTo(markersLayerRef.current);
    });
  }, [data.incidents]);

  const handleSimulateNext = async () => {
    setLoading(true);
    await fetch(`${API_BASE}/api/v1/simulate/next`, { method: "POST" });
    await fetchIncidents();
    setLoading(false);
  };

  const handleSimulateAll = async () => {
    setLoading(true);
    await fetch(`${API_BASE}/api/v1/simulate/all`, { method: "POST" });
    await fetchIncidents();
    setLoading(false);
  };

  const handleReset = async () => {
    setLoading(true);
    await fetch(`${API_BASE}/api/v1/reset`, { method: "POST" });
    setSelectedIncident(null);
    setRightTab("report");
    await fetchIncidents();
    await fetchArchive();
    setLoading(false);
  };

  const handleStatusUpdate = async (incidentId, status, resolveConflict = false) => {
    await fetch(`${API_BASE}/api/v1/incidents/${incidentId}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, resolve_conflict: resolveConflict }),
    });
    await fetchIncidents();
  };

  const handleLiveSubmit = async (e) => {
    e.preventDefault();
    if (!reportText.trim()) return;
    setLoading(true);
    const formData = new FormData();
    formData.append("text", reportText);
    formData.append("source", reportSource);
    formData.append("location_hint", reportLocation);
    formData.append("reported_casualties", reportCasualties);
    if (reportImage) formData.append("image", reportImage);

    await fetch(`${API_BASE}/api/v1/report`, {
      method: "POST",
      body: formData,
    });
    setReportText("");
    setReportImage(null);
    await fetchIncidents();
    setLoading(false);
  };

  return (
    <div className="dashboard">
      {/* Header & Simulator Controls */}
      <header className="topbar">
        <div>
          <h1>AI Disaster Verification & Response Control Room</h1>
          <p>From Information Overload &rarr; Situation Awareness &rarr; Better Human Decisions</p>
        </div>
        <div className="controls">
          <button onClick={handleSimulateNext} disabled={loading || data.remaining_sim_reports === 0}>
            + Simulate Next Report ({data.remaining_sim_reports} left)
          </button>
          <button onClick={handleSimulateAll} disabled={loading || data.remaining_sim_reports === 0} className="btn-primary">
            Run All Demo Reports
          </button>
          <button
            onClick={() => {
              fetchArchive();
              setRightTab("history");
            }}
          >
            History ({archived.length})
          </button>
          <button onClick={() => setRightTab("report")}>
            + Field / Citizen Report
          </button>
          <button onClick={handleReset} disabled={loading} className="btn-danger">
            Reset
          </button>
        </div>
      </header>

      {/* KPI Metrics Row */}
      <section className="kpi-grid">
        <div className="kpi-card">
          <span>Active Master Incidents</span>
          <strong>{data.total_incidents}</strong>
        </div>
        <div className="kpi-card">
          <span>Raw Reports Processed</span>
          <strong>{data.total_reports_processed}</strong>
        </div>
        <div className="kpi-card">
          <span>Noise Filtered Out</span>
          <strong>{data.noise_filtered}</strong>
        </div>
        <div className="kpi-card alert">
          <span>Active Conflicts</span>
          <strong>{data.active_conflicts}</strong>
        </div>
      </section>

      {/* Main 3-Column Control Room Layout */}
      <main className="main-grid">
        {/* Left: Grouped Incidents Feed */}
        <div className="panel">
          <h2>Master Incidents ({data.incidents.length})</h2>
          {data.incidents.length === 0 && (
            <p className="muted">Click "Simulate Next Report" or "Run All Demo Reports" to begin.</p>
          )}
          {data.incidents.map((inc) => (
            <div
              key={inc.incident_id}
              className={`incident-card ${selectedIncident?.incident_id === inc.incident_id && rightTab === "inspect" ? "selected" : ""}`}
              onClick={() => selectIncidentAndInspect(inc)}
            >
              <div className="card-header">
                <span className="badge" style={{ backgroundColor: PRIORITY_COLORS[inc.priority] }}>
                  {inc.priority}
                </span>
                <span className="status-tag">{inc.status}</span>
              </div>
              <h3>[{inc.incident_id}] {inc.category}</h3>
              <p className="loc">{inc.location}</p>
              <div className="meta">
                <span>Grouped Reports: <strong>{inc.report_count}</strong></span>
                <span>Casualties: <strong>{inc.max_casualties}</strong></span>
              </div>
              {inc.has_conflict && (
                <div className="conflict-pill">⚠️ Conflict Alert: Verification Required</div>
              )}
              {inc.media_flag.includes("Verification Required") && (
                <div className="media-pill">🖼️ {inc.media_flag}</div>
              )}
            </div>
          ))}
        </div>

        {/* Center: Live Indore Map */}
        <div className="panel map-panel">
          <h2>Live Situation Map (Indore)</h2>
          <div id="indore-map" style={{ height: "480px", width: "100%", borderRadius: "8px" }} />
        </div>

        {/* Right: Always-Accessible Tabs (Inspect / Live Report / History) */}
        <div className="panel">
          <div style={{ display: "flex", gap: "6px", marginBottom: "12px" }}>
            <button
              className={rightTab === "inspect" ? "btn-primary" : ""}
              onClick={() => setRightTab("inspect")}
              style={{ flex: 1, fontSize: "12px", padding: "6px" }}
            >
              Inspect
            </button>
            <button
              className={rightTab === "report" ? "btn-primary" : ""}
              onClick={() => setRightTab("report")}
              style={{ flex: 1, fontSize: "12px", padding: "6px" }}
            >
              + Live Report
            </button>
            <button
              className={rightTab === "history" ? "btn-primary" : ""}
              onClick={() => {
                fetchArchive();
                setRightTab("history");
              }}
              style={{ flex: 1, fontSize: "12px", padding: "6px" }}
            >
              History ({archived.length})
            </button>
          </div>

          {rightTab === "inspect" && (
            <div className="details-box">
              {selectedIncident ? (
                <>
                  <h2>Inspect {selectedIncident.incident_id}</h2>
                  <p><strong>Type:</strong> {selectedIncident.category}</p>
                  <p><strong>Location:</strong> {selectedIncident.location}</p>
                  <p><strong>Media Check:</strong> {selectedIncident.media_flag}</p>

                  {selectedIncident.has_conflict && (
                    <div className="conflict-box">
                      <strong>⚠️ Conflict Detected:</strong>
                      <p>{selectedIncident.conflict_details}</p>
                      <button
                        className="btn-primary"
                        onClick={() =>
                          handleStatusUpdate(
                            selectedIncident.incident_id,
                            selectedIncident.status,
                            true
                          )
                        }
                      >
                        Mark Conflict Verified
                      </button>
                    </div>
                  )}

                  <div className="status-control">
                    <label><strong>Response Team Status:</strong></label>
                    <select
                      value={selectedIncident.status}
                      onChange={(e) =>
                        handleStatusUpdate(selectedIncident.incident_id, e.target.value)
                      }
                    >
                      <option value="Unassigned">Unassigned</option>
                      <option value="Assigned">Assigned</option>
                      <option value="In Progress">In Progress</option>
                      <option value="Completed">Completed</option>
                    </select>
                  </div>

                  <h3>Grouped Source Reports ({selectedIncident.reports.length})</h3>
                  <div className="reports-list">
                    {selectedIncident.reports.map((r) => (
                      <div key={r.report_id} className="sub-report">
                        <small>
                          <strong>{r.report_id}</strong> ({r.source} | Trust: {r.trust})
                        </small>
                        <p>{r.text}</p>
                        {r.image_file && (
                          <img
                            src={`${API_BASE}/images/${r.image_file}`}
                            alt={r.report_id}
                            style={{ width: "100%", borderRadius: "4px", marginTop: "6px" }}
                          />
                        )}
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <p className="muted">Left list ya map par kisi incident par click karein detail dekhne ke liye.</p>
              )}
            </div>
          )}

          {rightTab === "report" && (
            <div className="details-box">
              <h2>Simulate Field / Citizen Report</h2>
              <form onSubmit={handleLiveSubmit} className="report-form">
                <label>Source Type</label>
                <select value={reportSource} onChange={(e) => setReportSource(e.target.value)}>
                  <option value="citizen_call">Citizen Call</option>
                  <option value="field_team">Field Response Team</option>
                  <option value="social_media">Social Media</option>
                </select>

                <label>Location Landmark</label>
                <input
                  type="text"
                  value={reportLocation}
                  onChange={(e) => setReportLocation(e.target.value)}
                  placeholder="e.g., bhawarkua, rajwada"
                />

                <label>Incident Description</label>
                <textarea
                  rows="3"
                  value={reportText}
                  onChange={(e) => setReportText(e.target.value)}
                  placeholder="Describe flood, fire, or collapse..."
                  required
                />

                <label>Reported Casualties / Trapped</label>
                <input
                  type="number"
                  min="0"
                  value={reportCasualties}
                  onChange={(e) => setReportCasualties(Number(e.target.value))}
                />

                <label>Attach Photo Evidence (Optional)</label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => setReportImage(e.target.files[0])}
                />

                <button type="submit" className="btn-primary" disabled={loading}>
                  Send Report to AI Pipeline
                </button>
              </form>
            </div>
          )}

          {rightTab === "history" && (
            <div className="details-box">
              <h2>Archived Incidents ({archived.length})</h2>
              {archived.length === 0 ? (
                <p className="muted">Abhi tak koi archived data nahi hai. Reset dabane ke baad purane incidents yahan save dikhenge.</p>
              ) : (
                <div className="reports-list">
                  {archived.map((inc, idx) => (
                    <div key={`${inc.incident_id}-${idx}`} className="sub-report">
                      <small>
                        <strong>[{inc.incident_id}]</strong> {inc.priority} | Archived:{" "}
                        {new Date(inc.archived_at).toLocaleString()}
                      </small>
                      <p>
                        <strong>{inc.category}</strong> — {inc.location} ({inc.report_count} reports,{" "}
                        {inc.max_casualties} casualties)
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}