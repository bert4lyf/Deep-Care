import os
import re
import shutil
import subprocess
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import html
import json
import mimetypes
import traceback

from db import (
    encounter_stats,
    get_encounter_by_id,
    initialize,
    recent_encounters,
    save_encounter,
    search_encounters,
)

try:
    from llama_cpp import Llama
except ImportError:  # pragma: no cover
    Llama = None

from triage import TriageResult, assess, detect_red_flags, knowledge_info, normalize_text

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = Path(SCRIPT_DIR)
DATABASE_PATH = BASE_DIR / "deepcare.db"
MODEL_PATH = BASE_DIR / "model" / "deepcare-llm.gguf"

_llm = None

def get_llm():
    global _llm
    if _llm is None:
        if Llama is None:
            raise RuntimeError("llama_cpp is not installed")
        if not MODEL_PATH.is_file():
            raise FileNotFoundError(f"LLM model file not found: {MODEL_PATH}")
        _llm = Llama(model=str(MODEL_PATH), n_threads=max(1, os.cpu_count() or 1))
    return _llm


def llama_cli_path() -> str | None:
    for candidate in ["llama-cli", "main"]:
        path = shutil.which(candidate)
        if path:
            return path
    return None


def run_llama_cli(prompt: str) -> str:
    binary = llama_cli_path()
    if not binary:
        raise RuntimeError("Fallback llama-cli/main executable not found")
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(f"LLM model file not found: {MODEL_PATH}")
    args = [
        binary,
        "-m",
        str(MODEL_PATH),
        "-p",
        prompt,
        "-t",
        str(max(1, os.cpu_count() or 1)),
        "-n",
        "256",
        "--temp",
        "0.2",
        "--top-p",
        "0.9",
    ]
    process = subprocess.run(
        args,
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TERM": "dumb"},
    )
    return process.stdout.strip()


def parse_llm_json_output(raw_text: str) -> dict[str, object]:
    candidate = raw_text.strip()
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start >= 0 and end > start:
        candidate = candidate[start : end + 1]
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        parsed = {
            "triage_category": "ROUTINE",
            "danger_signs": [],
            "clinical_reasoning": raw_text.strip(),
        }
        lowered = raw_text.lower()
        if "emergency" in lowered:
            parsed["triage_category"] = "EMERGENCY"
        elif "priority" in lowered:
            parsed["triage_category"] = "PRIORITY"
        danger_matches = re.findall(
            r"\b(unable to drink|difficulty breathing|severe bleeding|unconscious|confused|convulsions|seizure|blurred vision|epigastric pain)\b",
            lowered,
        )
        parsed["danger_signs"] = list(dict.fromkeys(danger_matches))

    if "triage_level" in parsed and "triage_category" not in parsed:
        parsed["triage_category"] = parsed["triage_level"]
    if "reasoning" in parsed and "clinical_reasoning" not in parsed:
        parsed["clinical_reasoning"] = parsed["reasoning"]
    if not isinstance(parsed.get("danger_signs"), list):
        parsed["danger_signs"] = [str(parsed.get("danger_signs"))] if parsed.get("danger_signs") else []
    return parsed


def llm_assess(symptoms_text: str, vitals: dict[str, str], detected_signs: list[str]) -> dict[str, object]:
    prompt = (
        "You are an offline clinical support assistant for low-resource primary care. "
        "Use the patient data and danger signs to recommend triage category and provide brief explainable clinical reasoning. "
        "Always output valid JSON with keys: triage_category, danger_signs, clinical_reasoning.\n\n"
        f"Patient observations: {symptoms_text}\n"
        f"Vitals: {json.dumps(vitals)}\n"
        f"Detected signs: {json.dumps(detected_signs)}\n"
        "JSON only."
    )
    raw_response = ""
    if Llama is not None:
        try:
            llm = get_llm()
            response = llm.create(
                prompt=prompt,
                max_tokens=256,
                temperature=0.2,
                top_p=0.9,
            )
            raw_response = response.get("choices", [{}])[0].get("text", "").strip()
        except Exception:
            raw_response = ""
    if not raw_response:
        if llama_cli_path() is not None:
            try:
                raw_response = run_llama_cli(prompt)
            except Exception:
                raw_response = ""
    if not raw_response:
        fallback = assess(
            {
                "symptoms_text": symptoms_text,
                "temperature": vitals.get("temperature", ""),
                "pulse": vitals.get("pulse", ""),
                "systolic": vitals.get("systolic", ""),
                "oxygen": vitals.get("oxygen", ""),
            },
            detected_signs,
            "pregn" in symptoms_text.lower(),
            symptoms_text,
        )
        return {
            "triage_category": fallback.level,
            "danger_signs": detected_signs,
            "clinical_reasoning": fallback.description or fallback.action or "Rule-based fallback used.",
        }
    return parse_llm_json_output(raw_response)


def interpret_llm_result(parsed: dict[str, object], fallback_level: str) -> tuple[str, str, list[str], str]:
    level = str(parsed.get("triage_category", fallback_level)).upper()
    if level not in {"EMERGENCY", "PRIORITY", "ROUTINE"}:
        level = fallback_level
    danger_signs = parsed.get("danger_signs")
    if isinstance(danger_signs, str):
        danger_signs = [danger_signs]
    if not isinstance(danger_signs, list):
        danger_signs = []
    clinical_reasoning = str(parsed.get("clinical_reasoning", "No clinical reasoning provided."))
    return level, clinical_reasoning, danger_signs, clinical_reasoning


class DeepCareHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            return self._render_index("", "")
        if path == "/encounter":
            return self._render_encounter_page()
        if path == "/api/encounters":
            records = [dict(row) for row in recent_encounters(DATABASE_PATH, 100)]
            return self._send_json(records)
        if path == "/triage":
            self.send_response(HTTPStatus.SEE_OTHER)
            self.send_header("Location", "/")
            self.end_headers()
            return
        if path == "/api/stats":
            return self._send_json(encounter_stats(DATABASE_PATH))
        if path == "/api/knowledge":
            return self._send_json(knowledge_info())
        if path == "/api/search":
            params = dict(parse_qs(urlparse(self.path).query))
            q = (params.get("q", [""])[0] or "").strip()
            if not q:
                return self._send_json([])
            rows = [dict(row) for row in search_encounters(DATABASE_PATH, q)]
            return self._send_json(rows)
        if path == "/healthz":
            return self._send_json({"status": "ok"})
        if path == "/export":
            return self._export()
        if path == "/backup":
            return self._backup()
        if path == "/api/encounter":
            qs = urlparse(self.path).query
            params = dict(parse_qs(qs))
            try:
                eid = int(params.get("id", [None])[0])
            except (TypeError, ValueError):
                eid = None
            if eid is None:
                return self._send_json({})
            row = get_encounter_by_id(DATABASE_PATH, eid)
            return self._send_json(dict(row) if row else {})
        if path.startswith("/static/"):
            return self._static(path.removeprefix("/static/"))
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if urlparse(self.path).path != "/triage":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length)
            form = {key: values[-1] for key, values in parse_qs(raw_body.decode()).items()}

            symptom_text = (form.get("symptoms_text", "") or "").strip()[:1000]
            patient_name = (form.get("patient_name", "") or "").strip()[:200] or "Anonymous"
            patient_reference = (form.get("patient_reference", "") or "").strip()[:100]
            normalized = normalize_text(symptom_text)
            symptoms = detect_red_flags(symptom_text)
            pregnant_flag = "pregn" in normalized

            vitals = {
                "temperature": _sanitize_number(form.get("temperature", "")),
                "pulse": _sanitize_number(form.get("pulse", "")),
                "systolic": _sanitize_number(form.get("systolic", "")),
                "oxygen": _sanitize_number(form.get("oxygen", "")),
                "height_cm": _sanitize_number(form.get("height_cm", "")),
                "weight_kg": _sanitize_number(form.get("weight_kg", "")),
            }

            fallback_result = assess(form, symptoms, pregnant_flag, symptom_text)
            triage_level = fallback_result.level
            llm_reasoning = ""
            llm_danger_signs = ", ".join(symptoms) if symptoms else "none"
            llm_recommendation = fallback_result.action

            try:
                llm_parsed = llm_assess(symptom_text, vitals, symptoms)
                llm_level, llm_reasoning, llm_danger_signs, llm_recommendation = interpret_llm_result(
                    llm_parsed, fallback_result.level
                )
                if isinstance(llm_danger_signs, list):
                    llm_danger_signs = ", ".join(llm_danger_signs) if llm_danger_signs else "none"
                triage_level = llm_level
            except Exception as exc:
                print("LLM ERROR:", repr(exc), flush=True)
                traceback.print_exc()
                llm_reasoning = "LLM inference failed; using rule-based triage fallback."
                llm_danger_signs = ", ".join(symptoms) if symptoms else "none"
                llm_recommendation = fallback_result.action

            record = {
                "patient_reference": patient_reference or patient_name,
                "patient_name": patient_name,
                "facility_name": (form.get("facility_name", "") or "").strip()[:150],
                "recorded_by": (form.get("recorded_by", "") or "").strip()[:100],
                "age": _integer(form.get("age")),
                "pregnant": int(pregnant_flag),
                "temperature": vitals["temperature"],
                "pulse": vitals["pulse"],
                "systolic": vitals["systolic"],
                "oxygen": vitals["oxygen"],
                "height_cm": vitals["height_cm"],
                "weight_kg": vitals["weight_kg"],
                "symptoms": ", ".join(symptoms) if symptoms else (symptom_text or "none"),
                "symptoms_text": symptom_text,
                "likely_condition": fallback_result.condition or "",
                "diagnosis_description": llm_reasoning,
                "care_measures": llm_recommendation,
                "matched_terms": llm_danger_signs,
                "triage_level": triage_level,
                "action": llm_recommendation,
                "reasons": " | ".join(fallback_result.reasons),
                "notes": (form.get("notes", "") or "").strip()[:1000],
            }
            encounter_id = save_encounter(DATABASE_PATH, record)

            matched_terms_tuple = tuple(
                term.strip() for term in llm_danger_signs.split(",") if term.strip()
            )
            result = TriageResult(
                level=triage_level,
                action=llm_recommendation,
                reasons=fallback_result.reasons,
                condition=fallback_result.condition,
                description=llm_reasoning,
                care_measures=llm_recommendation,
                matched_terms=matched_terms_tuple,
                confidence=fallback_result.confidence,
            )
            card = self._result_card(result, encounter_id)
            self._render_index("Assessment saved on this device.", card)
        except Exception as exc:
            print("POST ERROR:", repr(exc), flush=True)
            traceback.print_exc()
            error_body = (
                '<!doctype html><html lang="en"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>DeepCare Error</title></head><body><main>'
                '<section class="panel"><h2>Server error</h2>'
                '<p>An internal error occurred while processing your triage assessment.</p>'
                '<pre>' + html.escape(str(exc)) + '</pre>'
                '<p>Please try again or restart the application.</p>'
                '<p><a href="/">Back to triage</a></p>'
                '</section></main></body></html>'
            )
            self.send_response(HTTPStatus.INTERNAL_SERVER_ERROR)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(error_body.encode('utf-8'))))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store, max-age=0")
            self.end_headers()
            self.wfile.write(error_body.encode("utf-8"))

    def _render_index(self, message: str, result_html: str):
        template = (BASE_DIR / "templates" / "index.html").read_text(encoding="utf-8")
        stats = encounter_stats(DATABASE_PATH)
        kb = knowledge_info()
        rendered = (
            template.replace("{{message}}", html.escape(message))
            .replace("{{result}}", result_html)
            .replace("{{rows}}", self._encounter_rows(recent_encounters(DATABASE_PATH)))
            .replace("{{stat_total}}", str(stats["total"]))
            .replace("{{stat_today}}", str(stats["today"]))
            .replace("{{stat_emergency}}", str(stats["emergency"]))
            .replace("{{stat_priority}}", str(stats["priority"]))
            .replace("{{stat_routine}}", str(stats["routine"]))
            .replace("{{kb_conditions}}", str(kb["condition_count"]))
            .replace("{{kb_version}}", html.escape(str(kb["version"])))
        )
        self._send(rendered.encode(), "text/html; charset=utf-8")

    def _result_card(self, result, encounter_id: int) -> str:
        matched = ", ".join(result.matched_terms) if result.matched_terms else "none detected"
        return (
            f'<section class="result {result.level.lower()}">'
            f'<h2>{html.escape(result.level)}</h2>'
            f'<p>{html.escape(result.action)}</p>'
            f'<div class="result-grid">'
            f'<p><strong>Likely issue:</strong> {html.escape(result.condition or "Assessment based on entered symptoms.")}</p>'
            f'<p><strong>What this may mean:</strong> {html.escape(result.description or "Please monitor closely.")}</p>'
            f'<p><strong>Care measures:</strong> {html.escape(result.care_measures or "Monitor closely and arrange review if symptoms worsen.")}</p>'
            f'<p><strong>Matched symptoms:</strong> {html.escape(matched)}</p>'
            f'<p><strong>Match confidence:</strong> {html.escape(result.confidence)}</p>'
            f'</div>'
            f'<ul>{"".join(f"<li>{html.escape(r)}</li>" for r in result.reasons)}</ul>'
            f'<p class="small">Saved locally as encounter #{encounter_id}. '
            f'This is decision support, not a diagnosis. Always follow local clinical protocols.</p>'
            f'</section>'
        )

    def _encounter_rows(self, encounters) -> str:
        if not encounters:
            return '<tr><td colspan="5" class="small">No encounters saved yet.</td></tr>'

        rows = []
        for row in encounters:
            name = html.escape(row["patient_name"] or "Anonymous")
            level = row["triage_level"]
            pregnant = "Yes" if row["pregnant"] else "No"
            vitals = self._format_vitals(row)
            matched = html.escape(row["matched_terms"] or "—")
            rows.append(
                f'<tr class="encounter-row" data-encounter-id="{row["id"]}">'
                f'<td>{row["id"]}</td>'
                f'<td>{name}</td>'
                f'<td><span class="badge {level.lower()}">{html.escape(level)}</span></td>'
                f'<td>{html.escape(row["created_at"])}</td>'
                f'<td>'
                f'<details class="encounter-details" id="enc-{row["id"]}">'
                f'<summary class="details-toggle">View details</summary>'
                f'<div class="details-body">'
                f'<p><strong>Patient:</strong> {name}</p>'
                f'<p><strong>Age:</strong> {html.escape(str(row["age"]) if row["age"] is not None else "n/a")} '
                f'&nbsp;|&nbsp; <strong>Pregnant:</strong> {pregnant}</p>'
                f'<p><strong>Height:</strong> {html.escape(row["height_cm"] or "n/a")} cm '
                f'&nbsp;|&nbsp; <strong>Weight:</strong> {html.escape(row["weight_kg"] or "n/a")} kg</p>'
                f'<p><strong>Vitals:</strong> {vitals}</p>'
                f'<p><strong>Symptoms reported:</strong> {html.escape(row["symptoms_text"] or row["symptoms"])}</p>'
                f'<p><strong>Detected signs:</strong> {html.escape(row["symptoms"])}</p>'
                f'<p><strong>Likely issue:</strong> {html.escape(row["likely_condition"] or "—")}</p>'
                f'<p><strong>Description:</strong> {html.escape(row["diagnosis_description"] or "—")}</p>'
                f'<p><strong>Care measures:</strong> {html.escape(row["care_measures"] or "—")}</p>'
                f'<p><strong>Matched terms:</strong> {matched}</p>'
                f'<p><strong>Triage level:</strong> <span class="badge {level.lower()}">{html.escape(level)}</span></p>'
                f'<p><strong>Recommended action:</strong> {html.escape(row["action"])}</p>'
                f'<p><strong>Reasons:</strong> {html.escape(row["reasons"])}</p>'
                f'<p><strong>Notes:</strong> {html.escape(row["notes"] or "—")}</p>'
                f'<p><strong>Saved:</strong> {html.escape(row["created_at"])}</p>'
                f'<p><a class="button secondary" href="/encounter?id={row["id"]}">Open full view</a></p>'
                f'</div></details>'
                f'</td></tr>'
            )
        return "".join(rows)

    def _format_vitals(self, row) -> str:
        parts = []
        if row["temperature"]:
            parts.append(f"Temp {row['temperature']}°C")
        if row["pulse"]:
            parts.append(f"Pulse {row['pulse']} bpm")
        if row["systolic"]:
            parts.append(f"BP {row['systolic']} mmHg")
        if row["oxygen"]:
            parts.append(f"SpO₂ {row['oxygen']}%")
        if row["height_cm"]:
            parts.append(f"Height {row['height_cm']} cm")
        if row["weight_kg"]:
            parts.append(f"Weight {row['weight_kg']} kg")
        return html.escape(", ".join(parts) if parts else "not recorded")

    def _render_encounter_page(self):
        params = dict(parse_qs(urlparse(self.path).query))
        try:
            eid = int(params.get("id", [None])[0])
        except (TypeError, ValueError):
            eid = None
        if eid is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        row = get_encounter_by_id(DATABASE_PATH, eid)
        if not row:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        name = html.escape(row["patient_name"] or "Anonymous")
        level = row["triage_level"]
        pregnant = "Yes" if row["pregnant"] else "No"
        vitals = self._format_vitals(row)

        body = (
            f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Encounter {eid} — {name}</title>'
            f'<link rel="stylesheet" href="/static/style.css"></head><body><main>'
            f'<section class="panel">'
            f'<h2>Encounter #{eid} — {name}</h2>'
            f'<p><span class="badge {level.lower()}">{html.escape(level)}</span></p>'
            f'<div class="detail-grid">'
            f'<p><strong>Age:</strong> {html.escape(str(row["age"]) if row["age"] is not None else "n/a")}</p>'
            f'<p><strong>Pregnant:</strong> {pregnant}</p>'
            f'<p><strong>Height:</strong> {html.escape(row["height_cm"] or "n/a")} cm</p>'
            f'<p><strong>Weight:</strong> {html.escape(row["weight_kg"] or "n/a")} kg</p>'
            f'<p><strong>Vitals:</strong> {vitals}</p>'
            f'<p><strong>Symptoms reported:</strong> {html.escape(row["symptoms_text"] or "—")}</p>'
            f'<p><strong>Detected signs:</strong> {html.escape(row["symptoms"])}</p>'
            f'<p><strong>Likely issue:</strong> {html.escape(row["likely_condition"] or "—")}</p>'
            f'<p><strong>Description:</strong> {html.escape(row["diagnosis_description"] or "—")}</p>'
            f'<p><strong>Care measures:</strong> {html.escape(row["care_measures"] or "—")}</p>'
            f'<p><strong>Matched terms:</strong> {html.escape(row["matched_terms"] or "—")}</p>'
            f'<p><strong>Recommended action:</strong> {html.escape(row["action"])}</p>'
            f'<p><strong>Reasons:</strong> {html.escape(row["reasons"])}</p>'
            f'<p><strong>Notes:</strong> {html.escape(row["notes"] or "—")}</p>'
            f'<p><strong>Saved:</strong> {html.escape(row["created_at"])}</p>'
            f'</div>'
            f'<p><a class="button" href="/">← Back to triage</a></p>'
            f'</section></main></body></html>'
        )
        self._send(body.encode(), "text/html; charset=utf-8")

    def _export(self):
        params = dict(parse_qs(urlparse(self.path).query))
        fmt = params.get("format", ["json"])[0].lower()
        rows = [dict(row) for row in recent_encounters(DATABASE_PATH, 10000)]
        if fmt == "csv":
            import csv
            import io

            out = io.StringIO()
            if rows:
                writer = csv.DictWriter(out, fieldnames=rows[0].keys())
                writer.writeheader()
                for r in rows:
                    writer.writerow(r)
            filename = f"deepcare-encounters-{datetime.now():%Y%m%d}.csv"
            return self._send(
                out.getvalue().encode("utf-8"),
                "text/csv; charset=utf-8",
                extra_headers={"Content-Disposition": f"attachment; filename=\"{filename}\""},
            )
        payload = {
            "meta": {
                "exported_at": datetime.now().isoformat(),
                "row_count": len(rows),
                "source": "DeepCare Offline",
                "version": knowledge_info()["version"],
            },
            "encounters": rows,
        }
        filename = f"deepcare-encounters-{datetime.now():%Y%m%d}.json"
        return self._send_json(payload, attachment_name=filename)

    def _backup(self):
        params = dict(parse_qs(urlparse(self.path).query))
        password = params.get("password", [None])[0]
        rows = [dict(row) for row in recent_encounters(DATABASE_PATH, 10000)]
        payload = json.dumps({"backup": rows, "created_at": datetime.now().isoformat()}).encode("utf-8")
        filename = f"deepcare-backup-{datetime.now():%Y%m%d}.json"
        if not password:
            return self._send(
                payload,
                "application/json; charset=utf-8",
                extra_headers={"Content-Disposition": f"attachment; filename=\"{filename}\""},
            )
        try:
            import base64
            import importlib

            Fernet = importlib.import_module("cryptography.fernet").Fernet
            default_backend = importlib.import_module("cryptography.hazmat.backends").default_backend
            hashes = importlib.import_module("cryptography.hazmat.primitives.hashes")
            PBKDF2HMAC = importlib.import_module("cryptography.hazmat.primitives.kdf.pbkdf2").PBKDF2HMAC

            salt = b"deepcare_salt_2026"
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(), length=32, salt=salt,
                iterations=100000, backend=default_backend(),
            )
            key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
            token = Fernet(key).encrypt(payload)
            download_name = f"deepcare-backup-{datetime.now():%Y%m%d}.bin"
            return self._send(
                token,
                "application/octet-stream",
                extra_headers={"Content-Disposition": f"attachment; filename=\"{download_name}\""},
            )
        except Exception:
            return self._send(
                payload,
                "application/json; charset=utf-8",
                extra_headers={
                    "Content-Disposition": f"attachment; filename=\"{filename}\"",
                    "X-Backup-Error": "Encryption unavailable: install cryptography to enable encrypted backups",
                },
            )

    def _static(self, relative_path):
        path = (BASE_DIR / "static" / relative_path).resolve()
        if not path.is_file() or BASE_DIR not in path.parents:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self._send(path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    def _send_json(self, payload, attachment_name=None):
        body = json.dumps(payload, indent=2).encode("utf-8")
        extra_headers = {}
        if attachment_name:
            extra_headers["Content-Disposition"] = f"attachment; filename=\"{attachment_name}\""
        self._send(body, "application/json; charset=utf-8", extra_headers=extra_headers)

    def _send(self, body, content_type, extra_headers=None):
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store, max-age=0")
        if extra_headers:
            for name, value in extra_headers.items():
                self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        print(format % args)


def _integer(value):
    try:
        return int(value) if value else None
    except ValueError:
        return None


def _sanitize_number(v: str | None) -> str:
    try:
        if v is None or v == "":
            return ""
        return str(float(v))
    except (TypeError, ValueError):
        return ""


if __name__ == "__main__":
    initialize(DATABASE_PATH)
    print("DeepCare Offline is running at http://127.0.0.1:8080")
    ThreadingHTTPServer(("127.0.0.1", 8080), DeepCareHandler).serve_forever()
