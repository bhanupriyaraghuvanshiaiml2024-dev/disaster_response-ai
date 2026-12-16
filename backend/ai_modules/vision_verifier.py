import os
from PIL import Image
import imagehash
from transformers import CLIPProcessor, CLIPModel
import torch

# Load OpenAI CLIP model for zero-shot visual disaster verification
clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")

VISUAL_LABELS = [
    "a real disaster photo of flooding, fire, or collapsed building",
    "an unrelated photo of food, selfie, meme, or normal street"
]

# In-memory store of seen image perceptual hashes: [(report_id, phash_obj, filename, timestamp)]
KNOWN_IMAGE_HASHES = []

def verify_image(image_filename: str, report_id: str, timestamp: str, image_dir: str = "data/images") -> dict:
    """Checks if an image is a reused duplicate (via pHash) and verifies disaster relevance (via CLIP)."""
    if not image_filename:
        return {"has_image": False, "media_status": "No Media", "is_reused": False, "clip_disaster_score": None}

    img_path = os.path.join(image_dir, image_filename)
    if not os.path.exists(img_path):
        return {"has_image": True, "media_status": "File Missing", "is_reused": False, "clip_disaster_score": 0.0}

    img = Image.open(img_path).convert("RGB")

    # 1. Perceptual Hash Check (detects reused/cropped/brightened old photos)
    current_hash = imagehash.phash(img)
    is_reused = False
    matched_report = None

    for prev_id, prev_hash, prev_file, prev_time in KNOWN_IMAGE_HASHES:
        hamming_dist = current_hash - prev_hash
        if hamming_dist <=2 : # Threshold for visual similarity despite brightness/resize edits
            is_reused = True
            matched_report = f"{prev_id} ({prev_file} from {prev_time[:10]})"
            break

    KNOWN_IMAGE_HASHES.append((report_id, current_hash, image_filename, timestamp))

    # 2. CLIP Relevance Check
    inputs = clip_processor(text=VISUAL_LABELS, images=img, return_tensors="pt", padding=True)
    with torch.no_grad():
        outputs = clip_model(**inputs)
        probs = outputs.logits_per_image.softmax(dim=1)[0]

    disaster_prob = round(float(probs[0]), 3)

    if is_reused:
        status = f"Verification Required (Reused from {matched_report})"
    elif disaster_prob < 0.50:
        status = "Verification Required (Low Disaster Relevance)"
    else:
        status = "Verified Disaster Media"

    return {
        "has_image": True,
        "image_file": image_filename,
        "phash": str(current_hash),
        "is_reused": is_reused,
        "clip_disaster_score": disaster_prob,
        "media_status": status
    }