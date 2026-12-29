"""Small helpers: safe output, saving, CSV export and the review questions."""
import csv
import json
import os
import re
import subprocess
import sys
from pathlib import Path

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
# Control characters and direction overrides in a document could mislead the terminal.
_UNSAFE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def clean(text):
    return _UNSAFE.sub("", str(text)).replace("\n", " ")


def safe_console():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")


def load_json(path, default):
    path = Path(path)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        sys.exit(f"{path} is damaged. Delete it or move it away, then run again.")


def save_json(path, data):
    """Write through a temporary file, so a crash cannot leave half a file behind."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def csv_cell(value):
    """A spreadsheet runs text that starts with = + - or @ as a formula. Keep it as text."""
    text = "" if value is None else str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")) and not re.fullmatch(r"-?\d+(\.\d+)?", text):
        return "'" + text
    return text


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow([csv_cell(h) for h in header])
        writer.writerows([[csv_cell(v) for v in row] for row in rows])


def open_file(path, types=IMAGE_TYPES):
    """Open a file in the system viewer, but only if it is one of the expected types."""
    path = Path(path).resolve()
    if path.suffix.lower() not in types or not path.is_file():
        print(f"Cannot open {clean(path)}")
        return
    try:
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(path)], check=False)
    except OSError as error:
        print(f"Could not open the file: {error}. Open it yourself: {clean(path)}")
