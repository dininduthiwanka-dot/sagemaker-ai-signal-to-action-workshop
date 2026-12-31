"""Copy the dataset with every label swapped, to train a model that must fail."""
import csv
import sys

source, target = sys.argv[1:]
with open(source, newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
labels = sorted({row["label"] for row in rows})
wrong = dict(zip(labels, labels[1:] + labels[:1]))
with open(target, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, ["text", "label"])
    writer.writeheader()
    writer.writerows({"text": r["text"], "label": wrong[r["label"]]} for r in rows)
