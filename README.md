# DeepCare Offline

A dependency-free Python web application for offline clinical triage, built around the Africa Deep Tech Challenge constraints: ordinary laptop hardware, no cloud dependency, limited connectivity, and practical health-care impact.

## Run

```powershell
python app.py
```

Open `http://127.0.0.1:8080`. The first run creates `deepcare.db`; all encounter data remains on that device.

## What it does

- Captures lightweight patient observations and reported danger signs.
- Uses conservative, explainable rules to assign `EMERGENCY`, `PRIORITY`, or `ROUTINE`.
- Saves records locally in SQLite and exposes a JSON endpoint for later integration.
- Runs with Python's standard library only, making installation and offline deployment straightforward.

## Scaling path

Keep the triage rules versioned and reviewed by licensed local clinicians. Move SQLite to PostgreSQL for multi-facility deployments, add authenticated sync when connectivity is available, and implement encryption, access controls, audit logs, consent, and data-retention policies before handling real patient data at scale.

## Safety

This is a prototype for clinician-supervised referral support, not a diagnostic device or substitute for emergency services or local clinical protocol.
