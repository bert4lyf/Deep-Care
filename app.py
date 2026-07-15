from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import html
import json
import mimetypes

from db import initialize, recent_encounters, save_encounter
from triage import RED_FLAGS, assess

BASE_DIR = Path(__file__).parent
DATABASE_PATH = BASE_DIR / "deepcare.db"


class DeepCareHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            return self._html("index.html", {"message": "", "result": "", "encounters": recent_encounters(DATABASE_PATH), "red_flags": RED_FLAGS})
        if path == "/api/encounters":
            records = [dict(row) for row in recent_encounters(DATABASE_PATH, 100)]
            return self._send_json(records)
        if path.startswith("/static/"):
            return self._static(path.removeprefix("/static/"))
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if urlparse(self.path).path != "/triage":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        length = int(self.headers.get("Content-Length", "0"))
        form = {key: values[-1] for key, values in parse_qs(self.rfile.read(length).decode()).items()}
        symptoms = [name for name in RED_FLAGS if form.get(name) == "on"]
        if form.get("cough") == "on":
            symptoms.append("cough")
        result = assess(form, symptoms, form.get("pregnant") == "on")
        record = {
            "patient_reference": form.get("patient_reference", "").strip() or "Anonymous",
            "age": _integer(form.get("age")), "pregnant": int(form.get("pregnant") == "on"),
            "temperature": form.get("temperature", ""), "pulse": form.get("pulse", ""),
            "systolic": form.get("systolic", ""), "oxygen": form.get("oxygen", ""),
            "symptoms": ", ".join(symptoms) or "none", "triage_level": result.level,
            "action": result.action, "reasons": " ".join(result.reasons), "notes": form.get("notes", "").strip(),
        }
        encounter_id = save_encounter(DATABASE_PATH, record)
        card = f'<section class="result {result.level.lower()}"><h2>{result.level}</h2><p>{html.escape(result.action)}</p><ul>' + "".join(f"<li>{html.escape(reason)}</li>" for reason in result.reasons) + f"</ul><p class=small>Saved locally as encounter #{encounter_id}. This is decision support, not a diagnosis.</p></section>"
        self._html("index.html", {"message": "Triage saved on this device.", "result": card, "encounters": recent_encounters(DATABASE_PATH), "red_flags": RED_FLAGS})

    def _html(self, name, values):
        template = (BASE_DIR / "templates" / name).read_text(encoding="utf-8")
        rendered = template.replace("{{message}}", values["message"]).replace("{{result}}", values["result"])
        rows = "".join(f"<tr><td>{row['id']}</td><td>{html.escape(row['patient_reference'])}</td><td><span class='badge {row['triage_level'].lower()}'>{row['triage_level']}</span></td><td>{html.escape(row['created_at'])}</td></tr>" for row in values["encounters"])
        flags = "".join(f"<label><input type='checkbox' name='{name}'> {html.escape(name.replace('_', ' ').title())}</label>" for name in values["red_flags"])
        self._send(rendered.replace("{{rows}}", rows).replace("{{flags}}", flags).encode(), "text/html; charset=utf-8")

    def _static(self, relative_path):
        path = (BASE_DIR / "static" / relative_path).resolve()
        if not path.is_file() or BASE_DIR not in path.parents:
            self.send_error(HTTPStatus.NOT_FOUND); return
        self._send(path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    def _send_json(self, payload): self._send(json.dumps(payload).encode(), "application/json")
    def _send(self, body, content_type):
        self.send_response(HTTPStatus.OK); self.send_header("Content-Type", content_type); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, format, *args): print(format % args)


def _integer(value):
    try: return int(value) if value else None
    except ValueError: return None


if __name__ == "__main__":
    initialize(DATABASE_PATH)
    print("DeepCare Offline is running at http://127.0.0.1:8080")
    ThreadingHTTPServer(("127.0.0.1", 8080), DeepCareHandler).serve_forever()
