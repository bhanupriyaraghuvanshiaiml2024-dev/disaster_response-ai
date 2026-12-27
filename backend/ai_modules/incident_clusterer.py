import math
from sentence_transformers import util
from backend.ai_modules.nlp_extractor import embed_model as cluster_model


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    """Calculates distance in kilometers between two GPS coordinates."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def calculate_priority(
    category: str, max_casualties: int, report_count: int, has_conflict: bool
) -> str:
    """Determines incident priority level for control room triage."""
    if max_casualties >= 5 or "Fire" in category:
        return "Critical"
    if max_casualties > 0 or report_count >= 3 or has_conflict:
        return "High"
    return "Medium"


class IncidentEngine:
    def __init__(self):
        self.incidents = []
        self.discarded_noise = []

    def process_report(self, raw_report: dict, nlp_data: dict, vision_data: dict):
        # 1. Filter out irrelevant noise
        if not nlp_data["is_relevant"]:
            self.discarded_noise.append({
                "report_id": raw_report["report_id"],
                "text": raw_report["text"],
                "reason": f"Classified as {nlp_data['category']}"
            })
            return None

        new_emb = cluster_model.encode(raw_report["text"], convert_to_tensor=True)

        # 2. Search existing Master Incidents within 1.5 km radius & same category
        matched_incident = None
        for inc in self.incidents:
            dist = haversine_km(nlp_data["lat"], nlp_data["lon"], inc["lat"], inc["lon"])

            # Rebuild embedding safely if incident was loaded from SQLite
            if "embedding" not in inc or inc["embedding"] is None:
                inc_text = (
                    inc["reports"][0]["text"]
                    if inc.get("reports")
                    else inc.get("location", "")
                )
                inc["embedding"] = cluster_model.encode(inc_text, convert_to_tensor=True)

            sim = float(util.cos_sim(new_emb, inc["embedding"])[0])
            if dist <= 1.5 and (inc["category"] == nlp_data["category"] or sim >= 0.45):
                matched_incident = inc
                break

        report_entry = {
            "report_id": raw_report["report_id"],
            "source": raw_report["source"],
            "trust": raw_report["source_trust"],
            "timestamp": raw_report["timestamp"],
            "text": raw_report["text"],
            "casualties": nlp_data["casualties"],
            "media_status": vision_data["media_status"],
            "image_file": raw_report.get("image_file")
        }

        # 3. Merge into existing Master Incident OR create a new one
        if matched_incident:
            matched_incident["reports"].append(report_entry)
            matched_incident["report_count"] += 1

            # Check for Casualty Conflict across reports
            casualty_values = {r["casualties"] for r in matched_incident["reports"]}
            if len(casualty_values) > 1:
                matched_incident["has_conflict"] = True
                matched_incident["conflict_details"] = (
                    f"Conflicting casualty reports detected: {sorted(list(casualty_values))} reported across sources."
                )

            if vision_data["is_reused"]:
                matched_incident["media_flag"] = vision_data["media_status"]

            max_cas = max(casualty_values)
            matched_incident["max_casualties"] = max_cas
            matched_incident["priority"] = calculate_priority(
                matched_incident["category"],
                max_cas,
                matched_incident["report_count"],
                matched_incident["has_conflict"]
            )
            return matched_incident

        else:
            inc_id = f"INC-{len(self.incidents) + 1:03d}"
            new_inc = {
                "incident_id": inc_id,
                "category": nlp_data["category"],
                "location": nlp_data["extracted_location"],
                "lat": nlp_data["lat"],
                "lon": nlp_data["lon"],
                "embedding": new_emb,
                "report_count": 1,
                "max_casualties": nlp_data["casualties"],
                "has_conflict": False,
                "conflict_details": None,
                "media_flag": (
                    vision_data["media_status"]
                    if vision_data["has_image"]
                    else "No Media"
                ),
                "status": "Unassigned",
                "priority": calculate_priority(
                    nlp_data["category"], nlp_data["casualties"], 1, False
                ),
                "reports": [report_entry]
            }
            self.incidents.append(new_inc)
            return new_inc