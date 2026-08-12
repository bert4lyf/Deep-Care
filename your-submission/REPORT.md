# Africa Deep Tech Challenge 2026 Submission

## Problem

DeepCare Offline addresses the challenge of providing fast, explainable triage decision support for community health workers operating in low-connectivity African settings. The target user is a clinician or health worker in remote clinics who needs offline assistance to assess danger signs and prioritize urgent referrals without relying on internet access.

## Design Decisions

- Base approach: offline triage inference using a GGUF-quantized language model compatible with `llama.cpp`.
- Chosen quantization: `GGUF Q4_K_M`, which balances memory use and inference quality for a laptop profile under 8 GB RAM.
- Packaging: `binary_bundle`, with the model stored as a public GGUF weight file and referenced by `model/deepcare-llm.gguf`.
- The submission uses a compact prompt representation tailored for healthcare triage and danger sign detection.

## Constraints

- Hardware: 4 vCPU, 8 GB RAM laptop profile.
- Connectivity: offline inference only during evaluation, with downloads permitted only before runtime.
- Storage: model weights are excluded from source control and downloaded on demand by `download_model.sh`.

## Benchmarks

- Inference speed: expected to run at acceptable throughput on laptop hardware when using `llama.cpp` with Q4_K_M quantization.
- Memory: Q4_K_M quantization is designed for models that fit inside 8 GB of RAM during evaluation.

## Submission Notes

- `metadata.json` includes exactly two domain-specific prompts.
- `.gitignore` excludes both `*.gguf` and `model/`.
- `download_model.sh` is idempotent and safe to rerun.
- The model path in `_runtime.model_path` matches the downloaded file location.

## Next Steps

1. Replace `MODEL_URL` in `download_model.sh` with a valid public GGUF download URL.
2. Confirm the downloaded file is a real `.gguf` weight file.
3. Run `bash download_model.sh` successfully on your system.
4. Use the ADTC profiler to verify the submission produces `measured_on: participant_laptop`.
