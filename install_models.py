"""Download and check the trained models:  python install_models.py

Needs internet once. First run:  pip install -r requirements-models.txt
"""
from medisynapse import embeddings, models, vision

print("Loading models (the first run downloads weights)...\n")
try:
    vision.get_engine()
except Exception as exc:
    print("Film reader failed:", exc)
if embeddings.get_encoder() is None:
    print("Text encoder not available. Check that sentence-transformers is installed and you are online.")
for c in models.status()["components"]:
    print(f"{c['name']:<16} {c['model']}  [{c['mode']}]")
