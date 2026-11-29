import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.services.day_timeline import build_day_timeline

events = [
    {
        "source": "jira",
        "start": "2026-05-11T14:46:00+00:00",
        "duration_minutes": 15,
        "title": "Created Task: KAN-11 — testing 4 (Created task 'testing 4')",
        "activity_type": "Created Task",
    },
    {
        "source": "gitlab",
        "start": "2026-05-11T14:56:00+00:00",
        "duration_minutes": 30,
        "title": "Initial project upload",
        "activity_type": "commit",
        "project": "group/proj",
    },
]
print(json.dumps(build_day_timeline("2026-05-11", events), indent=2))
