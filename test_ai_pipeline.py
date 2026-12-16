import json
from backend.ai_modules.nlp_extractor import analyze_report_text
from backend.ai_modules.vision_verifier import verify_image
from backend.ai_modules.incident_clusterer import IncidentEngine

with open("data/raw/indore_demo_reports.json", "r") as f:
    reports = json.load(f)

engine = IncidentEngine()

print("Processing 12 incoming disaster reports...\n")
for r in reports:
    nlp_res = analyze_report_text(r)
    vis_res = verify_image(r.get("image_file"), r["report_id"], r["timestamp"])
    engine.process_report(r, nlp_res, vis_res)

print("=" * 60)
print(f"FINAL SITUATION PICTURE: {len(engine.incidents)} MASTER INCIDENTS")
print(f"NOISE FILTERED OUT: {len(engine.discarded_noise)} IRRELEVANT REPORTS")
print("=" * 60)

for inc in engine.incidents:
    print(f"\n[{inc['incident_id']}] {inc['category']} @ {inc['location']}")
    print(f"  Priority: {inc['priority']} | Grouped Reports: {inc['report_count']} | Status: {inc['status']}")
    print(f"  Media Status: {inc['media_flag']}")
    if inc["has_conflict"]:
        print(f"  ⚠️ CONFLICT ALERT: {inc['conflict_details']}")