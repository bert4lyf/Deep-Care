"""Explainable, offline triage rules for community health workers.

Uses a structured WHO/IMCI knowledge base loaded from JSON files.
Designed for community health workers — does not replace a clinician.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from knowledge import expand_synonyms, get_conditions, get_danger_signs, get_sources, get_version


RED_FLAGS = {
    "unconscious": "Patient is unconscious or confused.",
    "seizure": "Patient is having, or recently had, a seizure.",
    "chest_pain": "Chest pain may require urgent cardiac assessment.",
    "difficulty_breathing": "Difficulty breathing needs urgent assessment.",
    "severe_bleeding": "Severe bleeding needs immediate bleeding control and referral.",
    "pregnancy_bleeding": "Bleeding in pregnancy needs urgent maternity assessment.",
}

IMMEDIATE_RED_FLAGS = frozenset({
    "unconscious", "seizure", "difficulty_breathing", "severe_bleeding", "pregnancy_bleeding",
})

IMCI_RULES = {
    "danger_signs": {
        "condition": "Danger sign present — urgent assessment needed (WHO IMCI/ETAT)",
        "description": "One or more WHO IMCI/ETAT danger signs detected. These require immediate referral and assessment.",
        "care_measures": "Medical emergency: give first aid within your training, arrange immediate referral and transport, and notify the receiving facility.",
        "urgency": "EMERGENCY",
    }
}


@dataclass(frozen=True)
class TriageResult:
    level: str
    action: str
    reasons: list[str]
    condition: str | None = None
    description: str | None = None
    care_measures: str | None = None
    matched_terms: tuple[str, ...] = ()
    confidence: str = "moderate"


def assess(vitals: dict[str, str], symptoms: list[str], pregnant: bool = False, free_text: str = "") -> TriageResult:
    """Return a conservative, transparent triage recommendation from supplied observations."""
    reasons = [RED_FLAGS[symptom] for symptom in symptoms if symptom in RED_FLAGS]
    if pregnant and "severe_bleeding" in symptoms:
        reasons.append("Pregnancy was reported alongside severe bleeding.")

    diagnosis = diagnose_from_text(free_text or " ".join(symptoms))
    if diagnosis and diagnosis.get("description"):
        if diagnosis["urgency"] == "EMERGENCY" and diagnosis["description"] not in reasons:
            reasons.append(str(diagnosis["description"]))

    temperature = _number(vitals.get("temperature"))
    pulse = _number(vitals.get("pulse"))
    systolic = _number(vitals.get("systolic"))
    oxygen = _number(vitals.get("oxygen"))

    if temperature is not None and temperature >= 39.5:
        reasons.append("Temperature is at least 39.5°C.")
    if pulse is not None and (pulse >= 130 or pulse <= 40):
        reasons.append("Pulse is outside the urgent range (40–130 bpm).")
    if systolic is not None and systolic < 90:
        reasons.append("Systolic blood pressure is below 90 mmHg.")
    if oxygen is not None and oxygen < 90:
        reasons.append("Oxygen saturation is below 90%.")

    if reasons:
        return TriageResult(
            "EMERGENCY",
            "Give immediate first aid within your training, arrange emergency transport, and contact the receiving facility.",
            reasons,
            str(diagnosis["condition"]) if diagnosis else None,
            str(diagnosis["description"]) if diagnosis else None,
            str(diagnosis["care_measures"]) if diagnosis else None,
            tuple(diagnosis.get("matched_terms", ())) if diagnosis else (),
            str(diagnosis.get("confidence", "moderate")) if diagnosis else "moderate",
        )

    moderate: list[str] = []
    if temperature is not None and temperature >= 38:
        moderate.append("Fever of 38°C or higher.")
    if pulse is not None and pulse >= 110:
        moderate.append("Fast pulse of 110 bpm or higher.")
    if oxygen is not None and oxygen < 94:
        moderate.append("Oxygen saturation below 94%.")
    if symptoms:
        moderate.append("Symptoms need clinician review: " + ", ".join(s.replace("_", " ") for s in symptoms) + ".")
    if diagnosis and diagnosis["urgency"] == "PRIORITY" and diagnosis.get("description"):
        moderate.append(str(diagnosis["description"]))
    if moderate:
        return TriageResult(
            "PRIORITY",
            "Refer or consult a clinician today; monitor while arranging care.",
            moderate,
            str(diagnosis["condition"]) if diagnosis else None,
            str(diagnosis["description"]) if diagnosis else None,
            str(diagnosis["care_measures"]) if diagnosis else None,
            tuple(diagnosis.get("matched_terms", ())) if diagnosis else (),
            str(diagnosis.get("confidence", "moderate")) if diagnosis else "moderate",
        )

    return TriageResult(
        "ROUTINE",
        "Provide routine care within local protocol and schedule follow-up if symptoms persist or worsen.",
        ["No configured danger signs were entered."],
        str(diagnosis["condition"]) if diagnosis else None,
        str(diagnosis["description"]) if diagnosis else None,
        str(diagnosis["care_measures"]) if diagnosis else None,
        tuple(diagnosis.get("matched_terms", ())) if diagnosis else (),
        str(diagnosis.get("confidence", "moderate")) if diagnosis else "moderate",
    )


def diagnose_from_text(text: str) -> dict[str, object] | None:
    """Return an offline diagnosis from user-entered symptoms using the knowledge base."""
    if not text:
        return None

    expanded = expand_synonyms(text)
    normalized = _normalize(expanded)
    if not normalized:
        return None

    tokens = set(normalized.split())

    red_flag_matches = _detect_red_flags_from_text(normalized)
    emergency_matches = [k for k in red_flag_matches if k in IMMEDIATE_RED_FLAGS]
    if emergency_matches:
        return {
            "condition": "Danger signs detected",
            "description": "Detected danger signs: " + ", ".join(k.replace("_", " ") for k in emergency_matches),
            "care_measures": "Treat as emergency: give first aid within training and arrange immediate referral.",
            "matched_terms": tuple(emergency_matches),
            "urgency": "EMERGENCY",
            "confidence": "high",
        }

    for phrase in get_danger_signs():
        kp = _normalize(phrase)
        if kp and kp in normalized:
            return {
                "condition": IMCI_RULES["danger_signs"]["condition"],
                "description": IMCI_RULES["danger_signs"]["description"] + f" Matched: {phrase}.",
                "care_measures": IMCI_RULES["danger_signs"]["care_measures"],
                "matched_terms": (phrase,),
                "urgency": "EMERGENCY",
                "confidence": "high",
            }

    ranked_matches: list[tuple[int, dict, list[str]]] = []
    for entry in get_conditions():
        matches: list[str] = []
        for keyword in entry["keywords"]:
            k = _normalize(keyword)
            if not k:
                continue
            k_tokens = k.split()
            if all(t in tokens for t in k_tokens):
                matches.append(keyword)
            elif k in normalized:
                matches.append(keyword)
        if matches:
            ranked_matches.append((len(matches), entry, matches))

    if not ranked_matches:
        return {
            "condition": "Symptoms need clinical assessment",
            "description": "The symptoms entered do not match a specific pattern in the knowledge base. Clinical assessment and monitoring are recommended.",
            "care_measures": "Rest, hydrate, and monitor closely for worsening symptoms or danger signs. Seek help early if breathing worsens, the patient becomes confused, or there is severe bleeding.",
            "matched_terms": (),
            "urgency": "ROUTINE",
            "confidence": "low",
        }

    ranked_matches.sort(key=lambda item: (-item[0], item[1]["id"]))
    match_count, best_match, matches = ranked_matches[0]
    total_keywords = len(best_match["keywords"])
    confidence = "high" if match_count >= 3 else "moderate" if match_count >= 2 else "low"

    return {
        "condition": best_match["condition"],
        "description": best_match["description"],
        "care_measures": best_match["care_measures"],
        "matched_terms": tuple(matches),
        "urgency": best_match["urgency"],
        "confidence": confidence,
        "source": best_match.get("source", "WHO"),
    }


def _detect_red_flags_from_text(norm: str) -> list[str]:
    found: list[str] = []
    for key in RED_FLAGS:
        phrase = key.replace("_", " ")
        kp = _normalize(phrase)
        if kp and kp in norm:
            found.append(key)
    return found


def _normalize(text: str) -> str:
    text = text.lower()
    text = text.replace("\n", " ")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def normalize_text(text: str) -> str:
    """Public wrapper to normalize free text for reuse in other modules."""
    return _normalize(text)


def detect_red_flags(text: str) -> list[str]:
    """Return a list of RED_FLAGS keys that appear in the free-text input."""
    expanded = expand_synonyms(text or "")
    n = _normalize(expanded)
    return _detect_red_flags_from_text(n)


def knowledge_info() -> dict[str, object]:
    """Return metadata about the loaded knowledge base."""
    return {
        "version": get_version(),
        "condition_count": len(get_conditions()),
        "danger_sign_count": len(get_danger_signs()),
        "sources": get_sources(),
    }


def _number(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
