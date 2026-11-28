import json

path = r"C:\ULTRAAPI\config.json"
with open(path, "r", encoding="utf-8") as f:
    data = json.load(f)

backends = data.get("google_backends", [])
gemini_models = [b for b in backends if not (b.get("type") == "remote" or b.get("remote_name"))]
remote_models = [b for b in backends if b.get("type") == "remote" or b.get("remote_name")]

for i, b in enumerate(gemini_models):
    b["priority"] = round(1.0 + i * 0.1, 1)

for i, b in enumerate(remote_models):
    b["priority"] = round(10.0 + i * 0.1, 1)

data["google_backends"] = gemini_models + remote_models

with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print("Reordered successfully!")
