# OmnyraAI

Basic old-style web chat interface backed by Python and NumPy-powered math hooks.

## Version

`0.26.0`

## Run

```bash
python3 -m pip install -r requirements.txt
python3 app.py
```

Open http://localhost:8000 in a browser.

> If NumPy cannot be installed in your environment, the app still runs with a built-in math fallback.

## Chat commands

- `help`
- `version`
- `history`
- `calc: add 2 3`
- `calc: sub 10 5`
- `calc: mul 4 6`
- `calc: div 8 2`
- `calc: pow 2 8`
- `calc: sqrt 81`
- `calc: sin 1.57`
- `calc: cos 0`
