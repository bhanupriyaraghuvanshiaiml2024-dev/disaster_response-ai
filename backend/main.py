import json
import os
import shutil
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.ai_modules.incident_clusterer import IncidentEngine
from backend.ai_modules.nlp_extractor import analyze_report_text
from backend.ai_modules.vision_verifier import KNOWN_IMAGE_HASHES, verify_image
from backend.database import (
    clear_db,
    init_db,
    load_archived_incidents,
    load_incidents,
    load_noise,
    load_sim_index,
    save_incident,
    save_noise,
    save_sim_index,
)

app = FastAPI(
    title="AI Disaster Information Verification & Response Support API",
    version="1.0.0"
)

# Enable CORS so React frontend can communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve disaster images directly so the dashboard can display them
os.makedirs("data/images", exist_ok=True)
app.mount("/images", StaticFiles(directory="data/images"), name="images")

# Initialize SQLite Database
init_db()

# Initialize AI Engine & Restore Saved State from SQLite
engine = IncidentEngine()
engine.incidents = load_incidents()
engine.discarded_noise = load_noise()

# Rebuild image hashes from SQLite quickly (only existing files)
for inc in engine.incidents:
    for r in inc.get("reports", []):
        img = r.get("image_file")
        if img and os.path.exists(os.path.join("data/images", img)):
            verify_image(img, r["report_id"], r["timestamp"])

with open("data/raw/indore_demo_reports.json", "r") as f:
    DEMO_REPORTS = json.load(f)

sim_index = load_sim_index()


class StatusUpdate(BaseModel):
    status: str  # "Unassigned", "Assigned", "In Progress", "Completed"
    assigned_team: Optional[str] = None
    resolve_conflict: Optional[bool] = False


def serialize_incident(inc: dict) -> dict:
    """Removes PyTorch tensor embeddings before sending JSON to frontend or SQLite."""
    clean_inc = {k: v for k, v in inc.items() if k != "embedding"}
    return clean_inc


@app.get("/")
def health_check():
    return {"status": "online", "message": "Disaster Verification AI Backend Running"}


@app.get("/api/v1/incidents")
def get_incidents():
    """Returns all grouped Master Incidents and control-room metrics."""
    incidents_list = [serialize_incident(i) for i in engine.incidents]
    return {
        "total_incidents": len(incidents_list),
        "total_reports_processed": sim_index,
        "noise_filtered": len(engine.discarded_noise),
        "active_conflicts": sum(1 for i in incidents_list if i["has_conflict"]),
        "incidents": incidents_list,
        "discarded_noise": engine.discarded_noise,
        "remaining_sim_reports": max(0, len(DEMO_REPORTS) - sim_index)
    }


@app.post("/api/v1/simulate/next")
def simulate_next_report():
    """Processes the next report from the Indore demo dataset (for step-by-step live demo)."""
    global sim_index
    if sim_index >= len(DEMO_REPORTS):
        return {"message": "All demo reports have been processed.", "completed": True}

    raw_report = DEMO_REPORTS[sim_index]
    sim_index += 1

    nlp_res = analyze_report_text(raw_report)
    vis_res = verify_image(raw_report.get("image_file"), raw_report["report_id"], raw_report["timestamp"])
    incident = engine.process_report(raw_report, nlp_res, vis_res)

    # Persist to SQLite
    save_sim_index(sim_index)
    if incident:
        save_incident(serialize_incident(incident))
    save_noise(engine.discarded_noise)

    return {
        "processed_report": raw_report,
        "nlp_analysis": nlp_res,
        "vision_analysis": vis_res,
        "assigned_incident": serialize_incident(incident) if incident else None,
        "remaining_sim_reports": len(DEMO_REPORTS) - sim_index
    }


@app.post("/api/v1/simulate/all")
def simulate_all_reports():
    """Runs all remaining reports in the Indore demo dataset at once."""
    while sim_index < len(DEMO_REPORTS):
        simulate_next_report()
    return get_incidents()


@app.post("/api/v1/report")
async def submit_live_report(
    text: str = Form(...),
    source: str = Form("citizen_call"),
    location_hint: Optional[str] = Form(None),
    lat: Optional[float] = Form(None),
    lon: Optional[float] = Form(None),
    reported_casualties: Optional[int] = Form(None),
    image: Optional[UploadFile] = File(None)
):
    """Ingests a brand-new live report (with optional image upload) from field teams or citizens."""
    report_id = f"LIVE-{datetime.now().strftime('%H%M%S')}"
    timestamp = datetime.now().isoformat()
    saved_filename = None

    if image and image.filename:
        saved_filename = f"{report_id}_{image.filename}"
        file_path = os.path.join("data/images", saved_filename)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(image.file, buffer)

    # Normalize lowercase location hint (e.g., "rajwada" -> "Rajwada")
    normalized_location = location_hint.strip().title() if location_hint else None

    trust_map = {"field_team": 0.95, "citizen_call": 0.75, "social_media": 0.40}
    raw_report = {
        "report_id": report_id,
        "source": source,
        "source_trust": trust_map.get(source, 0.50),
        "timestamp": timestamp,
        "text": text,
        "location_hint": normalized_location,
        "lat": lat,
        "lon": lon,
        "reported_casualties": reported_casualties,
        "image_file": saved_filename
    }

    nlp_res = analyze_report_text(raw_report)
    vis_res = verify_image(saved_filename, report_id, timestamp)
    incident = engine.process_report(raw_report, nlp_res, vis_res)

    # Persist to SQLite
    if incident:
        save_incident(serialize_incident(incident))
    save_noise(engine.discarded_noise)

    return {
        "report_id": report_id,
        "nlp_analysis": nlp_res,
        "vision_analysis": vis_res,
        "assigned_incident": serialize_incident(incident) if incident else None
    }


@app.patch("/api/v1/incidents/{incident_id}/status")
def update_incident_status(incident_id: str, payload: StatusUpdate):
    """Allows control-room operator to assign teams, resolve conflicts, and update status."""
    for inc in engine.incidents:
        if inc["incident_id"] == incident_id:
            inc["status"] = payload.status
            if payload.assigned_team:
                inc["assigned_team"] = payload.assigned_team
            if payload.resolve_conflict:
                inc["has_conflict"] = False
                inc["conflict_details"] = "Verified & resolved by control room operator."

            clean_inc = serialize_incident(inc)
            save_incident(clean_inc)
            return {"message": f"{incident_id} updated", "incident": clean_inc}

    raise HTTPException(status_code=404, detail="Incident not found")


@app.get("/api/v1/archive")
def get_archived_incidents():
    """Returns previous incidents saved before reset."""
    archived = load_archived_incidents()
    return {"total_archived": len(archived), "archived_incidents": archived}


@app.post("/api/v1/reset")
def reset_system():
    """Archives active incidents, clears active dashboard/SQLite DB, and resets simulation index to 0."""
    global sim_index
    engine.incidents.clear()
    engine.discarded_noise.clear()
    KNOWN_IMAGE_HASHES.clear()
    sim_index = 0
    clear_db()
    return {"message": "System reset to clean state. Previous data archived safely."}