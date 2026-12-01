"""Evaluate ticket-category predictions against a human-labeled CSV file."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from feedback_tickets import Category, classify, generate_tickets, validate_feedback


def score(y_true: list[str], y_pred: list[str]) -> dict:
    if len(y_true) != len(y_pred) or not y_true:
        raise ValueError("Evaluation needs equally sized, non-empty gold and predicted labels.")
    labels = sorted(set(y_true) | set(y_pred))
    matrix = {gold: {pred: 0 for pred in labels} for gold in labels}
    for gold, pred in zip(y_true, y_pred, strict=True):
        matrix[gold][pred] += 1
    per_class = {}
    f1_values = []
    for label in labels:
        tp = matrix[label][label]
        fp = sum(matrix[other][label] for other in labels if other != label)
        fn = sum(matrix[label][other] for other in labels if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
        per_class[label] = {"support": y_true.count(label), "precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}
        if y_true.count(label) > 0:
            f1_values.append(f1)
    return {
        "n_labeled_records": len(y_true),
        "accuracy": round(sum(a == b for a, b in zip(y_true, y_pred, strict=True)) / len(y_true), 4),
        "macro_f1_over_gold_categories": round(sum(f1_values) / len(f1_values), 4),
        "per_class": per_class,
        "confusion_matrix_rows_gold_columns_prediction": matrix,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labeled_csv", type=Path, help="CSV columns: id,text,gold_category; optional source,product_area")
    parser.add_argument("--mode", choices=("rules", "llm"), default="rules")
    args = parser.parse_args()
    with args.labeled_csv.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    required = {"id", "text", "gold_category"}
    if not rows or not required.issubset(rows[0]):
        parser.error("CSV must contain rows and columns id,text,gold_category")
    valid = {category.value for category in Category}
    y_true = [row["gold_category"].strip() for row in rows]
    invalid = sorted(set(y_true) - valid)
    if invalid:
        parser.error("Unknown gold categories: " + ", ".join(invalid))
    feedback_rows = [{key: row[key] for key in ("id", "text", "source", "product_area") if row.get(key)} for row in rows]
    records = validate_feedback(feedback_rows)
    if args.mode == "rules":
        y_pred = [classify(record.text).value for record in records]
    else:
        bundle = generate_tickets([record.model_dump() for record in records], mode="llm")
        predictions = {source_id: ticket.category.value for ticket in bundle.tickets for source_id in ticket.source_ids}
        predictions.update({source_id: Category.OTHER.value for source_id in bundle.unassigned_feedback_ids})
        y_pred = [predictions[record.id] for record in records]
    print(json.dumps({"mode": args.mode, **score(y_true, y_pred)}, indent=2))


if __name__ == "__main__":
    main()
