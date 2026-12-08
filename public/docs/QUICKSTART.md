# Five commands

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/owl doctor
.venv/bin/owl formats
.venv/bin/owl demo ./synthetic-owl --to openrouter --model google/gemini-3.1-flash-lite
.venv/bin/owl verify ./synthetic-owl
```

Then use `owl convert` for an explicitly approved export. All generated
text/ZIP files include conversation plaintext and must be stored privately.
No model is contacted until an external, separately authorized caller uses
the generated `route/target.json` request.
