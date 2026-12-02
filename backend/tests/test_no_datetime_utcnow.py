"""Guardrail test ensuring deprecated `datetime.utcnow` never reappears under app/."""

from pathlib import Path


def test_no_datetime_utcnow_in_app():
    app_dir = Path(__file__).resolve().parents[1] / "app"
    offenders: list[str] = []
    for py_file in sorted(app_dir.rglob("*.py")):
        if py_file.name == "timeutils.py" and py_file.parent.name == "core":
            continue
        text = py_file.read_text(encoding="utf-8")
        if "datetime.utcnow" in text:
            offenders.append(str(py_file.relative_to(app_dir.parent)))
    assert offenders == [], f"Found forbidden 'datetime.utcnow' in: {offenders}"
