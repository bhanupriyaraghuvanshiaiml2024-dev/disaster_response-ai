import re
import spacy
from geopy.geocoders import Nominatim
from sentence_transformers import SentenceTransformer, util

# Load spaCy English model and lightweight SentenceTransformer
nlp = spacy.load("en_core_web_sm")
embed_model = SentenceTransformer("all-MiniLM-L6-v2")
geolocator = Nominatim(user_agent="indore_disaster_ai_project")

# Pre-encoded reference descriptions for fast zero-shot classification & noise filtering
CATEGORIES = {
    "Flood / Waterlogging": "severe flood waterlogging submerged cars heavy rain overflowing road",
    "Structural Collapse": "building collapse wall fell trapped under debris damaged structure",
    "Fire / Electrical Hazard": "fire smoke transformer short circuit electric pole burning ambulance",
    "Non-Emergency / Noise": "eating food poha jalebi watching netflix movie casual chatter"
}
cat_names = list(CATEGORIES.keys())
cat_embeddings = embed_model.encode(list(CATEGORIES.values()), convert_to_tensor=True)

# Local cache for Indore landmarks so geocoding is instant and never hits API rate limits
LOCAL_GEO_CACHE = {
    "Vijay Nagar Square, Indore": (22.7533, 75.8937),
    "Vijay Nagar, Indore": (22.7533, 75.8937),
    "Rajwada, Indore": (22.7186, 75.8557),
    "Palasia Square, Indore": (22.7244, 75.8839),
    "Bhawarkua Square, Indore": (22.6926, 75.8676),
    "Sarafa, Indore": (22.7177, 75.8545),
    "Indore": (22.7196, 75.8577)
}

def extract_casualties(text: str) -> int:
    """Extracts number of trapped/injured people from text using regex + spaCy."""
    text_lower = text.lower()
    if any(phrase in text_lower for phrase in ["zero casualties", "no injuries", "no one trapped", "0 casualties"]):
        return 0
    match = re.search(r"(\d+)\s*(people|students|trapped|injured|casualties|dead|feared)", text_lower)
    if match:
        return int(match.group(1))
    return 0

def resolve_location(text: str, location_hint: str = None, fallback_lat: float = None, fallback_lon: float = None):
    """Extracts GPE/LOC entities and resolves GPS coordinates with case-insensitive partial match."""
    search_str = f"{location_hint or ''} {text or ''}".strip().lower()

    # 1. Case-insensitive & partial match against LOCAL_GEO_CACHE
    for loc_name, (lat, lon) in LOCAL_GEO_CACHE.items():
        if loc_name == "Indore":
            continue
        base_name = (
            loc_name.lower()
            .replace(", indore", "")
            .replace(" square", "")
            .replace(" chouraha", "")
            .strip()
        )
        if loc_name.lower() in search_str or (base_name and base_name in search_str):
            return loc_name, lat, lon

    # 2. Fallback to spaCy NER + Nominatim
    doc = nlp(text)
    places = [ent.text for ent in doc.ents if ent.label_ in ("GPE", "LOC", "FAC")]
    query = f"{places[0]}, Indore" if places else (location_hint or "Indore")

    try:
        loc = geolocator.geocode(query, timeout=3)
        if loc:
            LOCAL_GEO_CACHE[query] = (loc.latitude, loc.longitude)
            return query, loc.latitude, loc.longitude
    except Exception:
        pass

    return query, fallback_lat or 22.7196, fallback_lon or 75.8577

def analyze_report_text(report: dict) -> dict:
    """Runs full NLP pipeline on an incoming raw report."""
    text = report["text"]
    text_emb = embed_model.encode(text, convert_to_tensor=True)
    scores = util.cos_sim(text_emb, cat_embeddings)[0]
    best_idx = int(scores.argmax())
    category = cat_names[best_idx]
    confidence = round(float(scores[best_idx]), 3)

    is_relevant = category != "Non-Emergency / Noise" and confidence > 0.22
    casualties = report.get("reported_casualties")
    if casualties is None:
        casualties = extract_casualties(text)

    loc_name, lat, lon = resolve_location(
        text,
        report.get("location_hint"),
        report.get("lat"),
        report.get("lon")
    )

    return {
        "is_relevant": is_relevant,
        "category": category,
        "nlp_confidence": confidence,
        "extracted_location": loc_name,
        "lat": report.get("lat") or lat,
        "lon": report.get("lon") or lon,
        "casualties": casualties
    }