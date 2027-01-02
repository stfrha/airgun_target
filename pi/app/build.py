"""Packs the Python files for the phone test page: airgun/*.py -> airgun.json.
Run in the repo after changing Python code: python build.py"""
import json
from pathlib import Path

web = Path(__file__).resolve().parent / "web"
files = [{"path": f"airgun/{f.name}", "source": f.read_text(encoding="utf-8")}
         for f in sorted((web / "airgun").glob("*.py")) if f.name != "server.py"]
(web / "airgun.json").write_text(json.dumps(files, indent=0, ensure_ascii=False),
                                 encoding="utf-8")
print(len(files), "files packed")
