# Evaluation protocol

This repository does not include a real customer dataset or a measured performance result. The original portfolio description says classification was compared with manually labeled feedback and ticket claims were checked against source reports, but it did not preserve the evaluation sample size or scores.

Use `evaluate_feedback.py` with a manually labeled CSV containing `id`, `text`, and `gold_category`; `source` and `product_area` are optional. It reports sample size, accuracy, per-category precision/recall/F1, macro F1 over categories represented in the gold labels, and a confusion matrix. Run rules and LLM modes on the same held-out labeled records. Keep train/development records separate from the final evaluation set if you tune prompts or rules.

Ticket grounding has a separate hard check in `validate_bundle_against_sources`: every input ID must appear exactly once, every ticket evidence item must refer to a linked source, and each quote must be a verbatim substring of that source. This is a validation gate, not a measured grounding-rate result. The app also leaves incomplete reports unassigned and requires human review.

Do not report evaluation metrics until a real labeled file is evaluated and the file, labeling instructions, category definitions, and split are documented. The included sample feedback is fictional UI data, not a test or benchmark dataset.
