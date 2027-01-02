# Airgun target app

Web UI, shot database and API. Python standard library only, nothing to install.

Run on a PC or the Pi, in the folder `web`:

    python -m airgun.server --db shots.db --port 8080 --dev

Then open http://localhost:8080. `--dev` adds simulated shots, SQL queries and
"delete all"; leave it out on a real target.

Tests, in this folder: `python tests/test_app.py`

`build.py` packs `web/airgun/*.py` into `web/airgun.json` for the phone test page,
which runs the same code in the browser. That page also needs Pyodide, which is
stored with the page and not in this repo.

Database changes: add a new entry to `MIGRATIONS` in `web/airgun/db.py`, never
edit an old one.

Background and status: `claude/web-app.md` in the Claude project.
