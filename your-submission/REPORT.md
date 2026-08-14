# DeepCare Offline

## Problem statement

Many front-line health workers in rural and low-connectivity settings do not have reliable internet access when they need to triage symptoms. DeepCare Offline is a decision-support tool that runs locally on an ordinary laptop and helps identify danger signs, prioritize urgent cases, and keep records in a private, offline workflow.

## Design approach

The app combines a lightweight rule-based triage engine with an optional local GGUF inference pathway. The rule engine is the primary path for explainability and reliability, while the GGUF path is used only when a compatible local model is available. This keeps the tool practical for offline use without depending on cloud infrastructure.

## Technical details

- Language: Python
- Local storage: SQLite
- Web interface: small Flask-style HTTP server using standard library components
- Model runtime: llama.cpp-compatible GGUF support when installed locally
- Download script: `download_model.sh` checks for the model and downloads it when missing

## Constraints and deployment

- Runs without cloud access during normal operation
- Keeps data stored on the local device
- Uses small, portable artifacts for a laptop-class environment
- Avoids hidden cloud dependencies and keeps the triage flow transparent

## Submission notes

This repository includes the app, the local triage logic, the offline GGUF model hook, and the required submission metadata. The model file is intentionally excluded from source control and is downloaded on demand to keep the repository portable and compliant with the challenge packaging rules.
