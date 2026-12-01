"""Field-level accuracy against labelled invoices.

    python -m app.evals                      # offline extractor
    LLM_PROVIDER=openai python -m app.evals  # the real model
    python -m app.evals --json               # machine-readable, for CI or a dashboard

Each case is a document in samples/ plus evals/expected/<name>.json with the right values and the
status it should end up in. Two numbers matter to an accounts team, and they are reported apart:

    field accuracy   how often each value is right
    routing          did invoices that need a person actually go to a person

A model can be 98% accurate on fields and still approve the one invoice with a wrong total, so
routing is the number to watch before turning on auto-approve.
"""

import argparse
import json
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.llm import build_extractor
from app.normalize import collapse, squash
from app.pipeline import Pipeline
from app.store import Store

BACKEND = Path(__file__).resolve().parent.parent
FIELDS = (
    "vendor_name",
    "vendor_tax_id",
    "invoice_number",
    "issue_date",
    "due_date",
    "currency",
    "po_number",
    "bill_to",
    "subtotal",
    "tax",
    "total",
    "line_items",
)
# The labelled samples are dated late 2026; pin "today" so results do not drift with the clock.
EVAL_TODAY = date(2026, 12, 1)


def same(name: str, expected: Any, got: Any) -> bool:
    if expected is None or got is None:
        return expected is None and got is None
    if name in ("subtotal", "tax", "total"):
        return abs(float(expected) - float(got)) <= 0.01
    if name in ("vendor_tax_id", "invoice_number", "po_number"):
        return squash(str(expected)) == squash(str(got))
    if name == "line_items":
        return len(expected) == len(got) and all(
            abs(float(e["amount"]) - float(g.get("amount") or 0)) <= 0.01
            for e, g in zip(expected, got, strict=True)
        )
    return collapse(str(expected)) == collapse(str(got))


@dataclass
class CaseResult:
    name: str
    expected_status: str
    status: str
    wrong_fields: list[str] = field(default_factory=list)


def _first_dir(*candidates: Path) -> Path:
    for c in candidates:
        if c.is_dir():
            return c
    raise FileNotFoundError(f"none of these exist: {[str(c) for c in candidates]}")


def run(settings: Settings) -> dict[str, Any]:
    # Works from a source checkout (cwd = backend/) and from the Docker image alike.
    expected_dir = _first_dir(Path("evals/expected"), BACKEND / "evals" / "expected")
    samples_dir = _first_dir(Path(settings.samples_dir or "../samples"), BACKEND.parent / "samples")
    extractor = build_extractor(settings)
    cases: list[CaseResult] = []
    per_field = dict.fromkeys(FIELDS, 0)

    for expected_path in sorted(expected_dir.glob("*.json")):
        expected = json.loads(expected_path.read_text())
        source = next(samples_dir.glob(f"{expected_path.stem}.*"))
        # A fresh store per case, so one sample is never flagged as a duplicate of another run.
        with tempfile.TemporaryDirectory() as tmp:
            case_settings = settings.model_copy(
                update={
                    "database_path": f"{tmp}/eval.db",
                    "upload_dir": f"{tmp}/uploads",
                    "dry_run": True,
                }
            )
            pipeline = Pipeline(
                case_settings,
                Store(case_settings.database_path),
                extractor,
                today=lambda: EVAL_TODAY,
            )
            doc, _ = pipeline.ingest(source.name, source.read_bytes())

        got = doc.get("extracted") or {}
        result = CaseResult(expected_path.stem, expected["status"], doc["status"])
        for name in FIELDS:
            if same(name, expected["fields"].get(name), got.get(name)):
                per_field[name] += 1
            else:
                result.wrong_fields.append(name)
        cases.append(result)

    n = len(cases)
    must_review = [c for c in cases if c.expected_status == "needs_review"]
    return {
        "extractor": extractor.name,
        "cases": n,
        "field_accuracy": {k: round(v / n, 3) for k, v in per_field.items()} if n else {},
        "overall_field_accuracy": round(sum(per_field.values()) / (n * len(FIELDS)), 3) if n else 0,
        "documents_fully_correct": sum(1 for c in cases if not c.wrong_fields),
        "routing_correct": sum(1 for c in cases if c.status == c.expected_status),
        "bad_invoices_caught": sum(1 for c in must_review if c.status == "needs_review"),
        "bad_invoices_total": len(must_review),
        "results": [c.__dict__ for c in cases],
    }


def print_report(report: dict[str, Any]) -> None:
    print(f"Extractor: {report['extractor']}    cases: {report['cases']}\n")
    print(f"{'field':<16}accuracy")
    for name, acc in report["field_accuracy"].items():
        print(f"{name:<16}{acc:>7.0%}")
    print(f"\n{'overall':<16}{report['overall_field_accuracy']:>7.0%}")
    print(
        f"documents with every field right   {report['documents_fully_correct']}/{report['cases']}"
    )
    print(f"routed correctly                   {report['routing_correct']}/{report['cases']}")
    print(
        f"bad invoices sent to a person      {report['bad_invoices_caught']}/"
        f"{report['bad_invoices_total']}\n"
    )
    for r in report["results"]:
        mark = "ok " if r["status"] == r["expected_status"] and not r["wrong_fields"] else "!! "
        wrong = f"  wrong: {', '.join(r['wrong_fields'])}" if r["wrong_fields"] else ""
        print(f"{mark}{r['name']:<32}{r['status']:<14}{wrong}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = run(get_settings())
    if args.json:
        json.dump(report, sys.stdout, indent=2)
    else:
        print_report(report)
    ok = report["bad_invoices_caught"] == report["bad_invoices_total"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
