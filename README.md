# DeepCare Offline

DeepCare Offline is a small Python web app for clinical triage in low-connectivity settings. It is designed for community health workers and nurses who need an explainable, offline decision aid on a normal laptop without depending on internet access.

## How it works

- Collects symptoms, observation data, and basic vital signs.
- Checks for common danger signs using a conservative rule-based triage logic.
- Assigns triage categories such as `EMERGENCY`, `PRIORITY`, or `ROUTINE`.
- Stores patient encounters locally in SQLite for privacy and offline use.
- Includes an optional local GGUF model path when a compatible language model is available.

## Run locally

```powershell
python app.py
```

Then open http://127.0.0.1:8080 in a browser.

## Safety

This project is a decision-support prototype for clinician-supervised use. It is not a substitute for emergency care or local clinical protocols.
