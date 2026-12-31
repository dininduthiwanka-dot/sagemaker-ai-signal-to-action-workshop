"""Decide whether an evaluation report is good enough to register."""
import json
import sys
from pathlib import Path


def check(report, limits):
    metrics = report["multiclass_classification_metrics"]
    failures = []
    for name, limit in (("critical_recall", limits["min_critical_recall"]),
                        ("macro_f1", limits["min_macro_f1"])):
        value = metrics[name]["value"]
        if value < limit:
            failures.append(f"{name}={value:.2f} is below {limit:.2f}")
    return failures


if __name__ == "__main__":
    report, limits = (json.loads(Path(p).read_text()) for p in sys.argv[1:3])
    failures = check(report, limits)
    print("REJECTED, not registered: " + "; ".join(failures) if failures
          else "PASSED, eligible for registration")
    raise SystemExit(1 if failures else 0)
