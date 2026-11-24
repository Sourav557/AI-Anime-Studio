"""CLI retention audit."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.editor.model import Timeline
from core.project import load_project
from core.quality.retention import audit_retention


def main() -> int:
    project = load_project(sys.argv[1])
    timeline = Timeline.from_project(project)
    report = audit_retention(project, timeline)
    print(json.dumps(report.as_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
