"""MediSynapse web server.  Run:  python app.py   then open http://localhost:8080"""
from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from medisynapse import api, auth, db, evaluation, models, seed, vision
from medisynapse.auth import login_required

ROOT = Path(__file__).parent


def _secret() -> str:
    env = os.environ.get("MEDISYNAPSE_SECRET")
    if env:
        return env
    db.DATA.mkdir(parents=True, exist_ok=True)
    f = db.DATA / "secret_key"
    if not f.exists():
        f.write_text(secrets.token_hex(32))
        try:
            f.chmod(0o600)
        except OSError:
            pass
    return f.read_text().strip()


def create_app() -> Flask:
    app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
    app.config.update(
        SECRET_KEY=_secret(), MAX_CONTENT_LENGTH=32 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("MEDISYNAPSE_HTTPS") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=10))
    con = db.init_db()
    if os.environ.get("MEDISYNAPSE_SEED", "1") != "0":
        seed.run(con)
    con.close()
    app.teardown_appcontext(db.close_db)
    app.register_blueprint(auth.bp)
    app.register_blueprint(api.bp)

    @app.after_request
    def headers(resp):
        resp.headers["Cache-Control"] = "no-store" if request.path.startswith("/api") else "no-cache"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        return resp

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/demo-accounts")
    def demo_accounts():
        """Shown on the sign-in pages while the demo accounts still use their shared password."""
        con = db.get_db()
        out = {}
        for role, (email, pw, _) in seed.DEMO.items():
            u = db.one(con, "SELECT demo_password FROM users WHERE email=?", (email,))
            if u and u["demo_password"]:
                out[role] = {"email": email, "password": pw}
        return jsonify(out)

    @app.post("/api/evaluate")
    @login_required("admin")
    def evaluate_api():
        """Accuracy, precision, recall and F1. Folders are read only from inside the project directory."""
        body = request.get_json(silent=True) or {}
        include_possible = bool(body.get("include_possible"))
        try:
            if body.get("mode") == "folder":
                name = str(body.get("folder", "")).strip()
                folder = (ROOT / name).resolve()
                if not name or ROOT.resolve() not in folder.parents:
                    return jsonify({"error": "Use a folder inside the medisynapse project folder, for example iu_cxr."}), 400
                labels = folder / "labels.csv"
                if not labels.exists():
                    return jsonify({"error": f"{name}/labels.csv was not found. Create it with import_iu_cxr.py or make_subset.py."}), 400
                cases, classes, missing = evaluation.folder_cases(folder, labels, limit=300)
                note = f"{missing} labelled images were not found and were skipped. " if missing else ""
                source = f"folder {name}"
            else:
                n = max(10, min(int(body.get("n", 60)), 150))
                cases, classes = evaluation.demo_cases(n)
                note, source = "", "synthetic drawings"
            res = evaluation.evaluate(cases, classes, include_possible)
        except (ValueError, KeyError) as exc:
            return jsonify({"error": str(exc)}), 400
        eng = vision.get_engine()
        res.update(source=source, note=note, engine={"name": eng.name, "kind": eng.kind},
                   threshold="present or possible (0.35 or more)" if include_possible else "present (0.60 or more)")
        return jsonify(res)

    @app.errorhandler(413)
    def too_large(_):
        return jsonify({"error": "That file is larger than 32 MB."}), 413

    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found."}), 404
        return send_from_directory(app.static_folder, "index.html")

    return app


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8080"))
    print(f"\n  MediSynapse is running at http://localhost:{port}")
    for c in models.status()["components"]:
        print(f"  {c['name']:<16} {c['model']}  [{c['mode']}]")
    print()
    app.run(host=host, port=port, debug=False, threaded=True)
