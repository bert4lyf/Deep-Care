"""Explainable, offline triage rules for community health workers.

This tool supports referral decisions; it does not diagnose or replace a clinician.
"""
from dataclasses import dataclass


RED_FLAGS = {
    "unconscious": "Patient is unconscious or confused.",
    "seizure": "Patient is having, or recently had, a seizure.",
    "chest_pain": "Chest pain may require urgent cardiac assessment.",
    "difficulty_breathing": "Difficulty breathing needs urgent assessment.",
    "severe_bleeding": "Severe bleeding needs immediate bleeding control and referral.",
    "pregnancy_bleeding": "Bleeding in pregnancy needs urgent maternity assessment.",
}


@dataclass(frozen=True)
class TriageResult:
    level: str
    action: str
    reasons: list[str]


def assess(vitals: dict[str, str], symptoms: list[str], pregnant: bool = False) -> TriageResult:
    """Return a conservative, transparent triage recommendation from supplied observations."""
    reasons = [RED_FLAGS[symptom] for symptom in symptoms if symptom in RED_FLAGS]
    if pregnant and "severe_bleeding" in symptoms:
        reasons.append("Pregnancy was reported alongside severe bleeding.")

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
        )

    moderate = []
    if temperature is not None and temperature >= 38:
        moderate.append("Fever of 38°C or higher.")
    if pulse is not None and pulse >= 110:
        moderate.append("Fast pulse of 110 bpm or higher.")
    if oxygen is not None and oxygen < 94:
        moderate.append("Oxygen saturation below 94%.")
    if symptoms:
        moderate.append("Symptoms need clinician review: " + ", ".join(symptoms).replace("_", " ") + ".")
    if moderate:
        return TriageResult("PRIORITY", "Refer or consult a clinician today; monitor while arranging care.", moderate)

    return TriageResult("ROUTINE", "Provide routine care within local protocol and schedule follow-up if symptoms persist or worsen.", ["No configured danger signs were entered."])


def _number(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
