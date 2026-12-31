# Phase 10 experiments

Run from the project root with the existing backend virtual environment.

```powershell
.\backend\.venv\Scripts\python.exe evaluation\evaluate.py --part offline
.\backend\.venv\Scripts\python.exe evaluation\evaluate.py --part model
.\backend\.venv\Scripts\python.exe evaluation\evaluate.py --part integrated
.\backend\.venv\Scripts\python.exe evaluation\evaluate.py --part hybrid
.\backend\.venv\Scripts\python.exe evaluation\productivity_compare.py
.\backend\.venv\Scripts\python.exe evaluation\render.py
```

The integrated evaluator creates a generated disposable PostgreSQL database and Qdrant collection and removes only those generated resources. The model evaluator uses the same Ollama structured schema and plan validator as the app, without an external provider. Its raw plan results do not imply actual task execution. The isolated acceptance suite checks dispatch and approvals separately. Use `--skip-model` if the local model is unavailable, and keep the resulting coverage distinction.

The [cases](cases.json) contain synthetic intent prompts, source documents, retrieval questions, speech references and meeting line annotations. Result files record tested cases, missing outputs, runtimes and scores. The meeting rubric is deterministic and has no independent team review yet.

Run `rehearse.py` with the demo launcher in mock mode. It creates a fresh synthetic workspace and stores its generated login details only in the ignored `.local/demo-workspace` directory. Its timings are programmatic. They do not measure human time savings.
