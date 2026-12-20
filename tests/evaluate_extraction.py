import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models.inquiry import ExtractedField
from app.services.extraction_service import extract_inquiry


FIXTURE_PATH = Path(__file__).with_name("fixtures") / "extraction_evaluation.json"


def field_value(field):
    if isinstance(field, ExtractedField):
        return field.value
    return field


def evaluate():
    cases = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    correct = 0
    total = 0
    per_field = {}
    for case in cases:
        result = extract_inquiry(case["message"])
        for field_name, expected in case["expected"].items():
            total += 1
            actual = field_value(getattr(result, field_name))
            matches = actual == expected
            correct += int(matches)
            per_field.setdefault(field_name, [0, 0])[1] += 1
            per_field[field_name][0] += int(matches)
    accuracy = correct / total if total else 0
    return {
        "cases": len(cases),
        "fields": total,
        "correct": correct,
        "accuracy": accuracy,
        "per_field": {
            name: {"correct": counts[0], "total": counts[1], "accuracy": counts[0] / counts[1]}
            for name, counts in per_field.items()
        },
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
