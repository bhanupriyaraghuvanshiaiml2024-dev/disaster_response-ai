
import json
import os
import pandas as pd
from datasets import load_dataset
from PIL import Image, ImageDraw, ImageEnhance

os.makedirs("data/raw", exist_ok=True)
os.makedirs("data/images", exist_ok=True)

# 1. Fetch real disaster tweets dataset from HuggingFace
print("Downloading public disaster tweets dataset...")
try:
    dataset = load_dataset("mhamza-007/binary-class-tweets-dataset", split="train")
    df = pd.DataFrame(dataset).head(500)
    df.to_csv("data/raw/public_disaster_tweets.csv", index=False)
    print(f"Saved {len(df)} real disaster tweets to data/raw/public_disaster_tweets.csv")
except Exception as e:
    print(f"HuggingFace download skipped ({e}). Creating local fallback CSV from Indore dataset...")
    with open("data/raw/indore_demo_reports.json", "r") as f:
        fallback_data = json.load(f)
    pd.DataFrame(fallback_data).to_csv("data/raw/public_disaster_tweets.csv", index=False)

# 2. Generate sample images for testing ImageHash & CLIP pipelines
def create_sample_image(filename, color, label_text):
    img = Image.new("RGB", (400, 300), color=color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 360, 260], outline="white", width=4)
    draw.text((60, 140), label_text, fill="white")
    path = os.path.join("data/images", filename)
    img.save(path)
    return img

create_sample_image("vijay_nagar_flood_1.jpg", (30, 80, 140), "FLOOD WATER ON ROAD")
create_sample_image("vijay_nagar_flood_2.jpg", (25, 70, 130), "SUBMERGED CARS")
create_sample_image("rajwada_collapse.jpg", (110, 85, 70), "COLLAPSED BRICK WALL")
create_sample_image("bhawarkua_fire.jpg", (180, 50, 20), "ELECTRIC POLE FIRE")
create_sample_image("food_noise.jpg", (220, 180, 50), "POHA JALEBI PLATE")

# Create an original image and a slightly modified "reused" version to test Perceptual Hashing
orig = create_sample_image("old_flood_2024.jpg", (20, 90, 110), "2024 ARCHIVE FLOOD PHOTO")
reposted = ImageEnhance.Brightness(orig).enhance(1.15)  # Slightly brightened copy
reposted.save("data/images/old_flood_2024_reposted.jpg")

print("Generated 7 sample test images in data/images/")

# 3. Verify Indore Demo JSON
with open("data/raw/indore_demo_reports.json", "r") as f:
    demo_data = json.load(f)
print(f"Verified Indore demo dataset: {len(demo_data)} structured reports ready.")