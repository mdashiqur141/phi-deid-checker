"""Scan a table column by column and build a findings report."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from .rules import (HINT_VALUE_RULE, HINTS, ID_LIKE, SAFE_HARBOR_CATEGORIES, VALUE_RULES,
                    column_hints, hint_verified_safe)

DEFAULT_MIN_RATE = 0.01      # share of non-empty values that makes a rule a failure
UNIQUE_RATIO = 0.90          # distinct/non-empty ratio treated as "near-unique"
UNIQUE_MIN_VALUES = 20       # do not judge uniqueness on tiny columns
MAX_EXAMPLES = 3


@dataclass(frozen=True)
class Finding:
    """One flagged (column, rule) pair."""

    column: str
    rule: str
    category: str            # Safe Harbor letter A-R
    basis: str               # "value" (pattern matched) or "name" (column name only)
    severity: str            # "fail" or "review"
    matches: int
    non_empty: int
    rate: float
    detail: str
    examples: tuple[str, ...] = ()


@dataclass
class Report:
    """Scan result for one table."""

    source: str
    rows: int
    columns: list[str]
    min_rate: float
    findings: list[Finding] = field(default_factory=list)

    @property
    def status(self) -> str:
        """FAIL if any finding fails, REVIEW if any needs review, else PASS."""
        severities = {f.severity for f in self.findings}
        return "FAIL" if "fail" in severities else "REVIEW" if "review" in severities else "PASS"

    def count(self, severity: str) -> int:
        """Number of findings with the given severity."""
        return sum(f.severity == severity for f in self.findings)

    def for_column(self, column: str) -> list[Finding]:
        """Findings raised on one column."""
        return [f for f in self.findings if f.column == column]

    def to_dict(self) -> dict:
        """Plain-dict form for JSON output."""
        return {
            "source": self.source, "rows": self.rows, "columns": len(self.columns),
            "min_rate": self.min_rate, "status": self.status,
            "fail": self.count("fail"), "review": self.count("review"),
            "findings": [asdict(f) | {"category_name": SAFE_HARBOR_CATEGORIES[f.category]}
                         for f in self.findings],
        }

    def to_frame(self) -> pd.DataFrame:
        """Findings as a DataFrame (one row per finding)."""
        cols = ["column", "rule", "category", "basis", "severity", "matches",
                "non_empty", "rate", "detail"]
        return pd.DataFrame([{c: getattr(f, c) for c in cols} for f in self.findings],
                            columns=cols)


def mask_value(value: str, max_len: int = 40) -> str:
    """Hide content but keep shape: digits become 9, letters become X."""
    masked = "".join("9" if ch.isdigit() else "X" if ch.isalpha() else ch for ch in value)
    return masked if len(masked) <= max_len else masked[: max_len - 1] + "…"


def load_table(path: str | Path) -> pd.DataFrame:
    """Read a CSV (optionally .gz) with every cell kept as text."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False)


def scan_column(name: str, values: pd.Series, min_rate: float = DEFAULT_MIN_RATE) -> list[Finding]:
    """Apply every rule to one column and return its findings."""
    counts = Counter(str(v).strip() for v in values.tolist())
    counts.pop("", None)
    non_empty = sum(counts.values())
    hints = column_hints(name)
    if non_empty == 0:
        return []

    findings: list[Finding] = []
    fired: set[str] = set()
    for rule in VALUE_RULES:
        hit_values = [v for v in counts if rule.matcher(v, hints)]
        matches = sum(counts[v] for v in hit_values)
        if matches == 0:
            continue
        rate = matches / non_empty
        category = "E" if rule.rule_id == "phone" and "fax" in hints else rule.category
        severity = "fail" if rule.strict or rate >= min_rate else "review"
        fired.add(rule.rule_id)
        findings.append(Finding(name, rule.rule_id, category, "value", severity, matches,
                                non_empty, rate, rule.description,
                                tuple(mask_value(v) for v in hit_values[:MAX_EXAMPLES])))

    if "long_number" not in fired and non_empty >= UNIQUE_MIN_VALUES:
        id_like = sum(c for v, c in counts.items() if ID_LIKE.fullmatch(v))
        if len(counts) / non_empty >= UNIQUE_RATIO and id_like / non_empty >= UNIQUE_RATIO:
            findings.append(Finding(
                name, "unique_code", "R", "value", "review", id_like, non_empty,
                id_like / non_empty,
                f"Near-unique code-like values ({len(counts)} distinct in {non_empty})",
                tuple(mask_value(v) for v in list(counts)[:MAX_EXAMPLES])))

    for hint in sorted(hints):
        category, label = HINTS[hint]
        value_rule = HINT_VALUE_RULE.get(hint)
        if value_rule is None:
            detail = f"Column name suggests a {label}; no value pattern exists for this type"
        elif value_rule in fired or hint_verified_safe(hint, list(counts)):
            continue
        else:
            detail = (f"Column name suggests a {label} but the values did not match the "
                      f"'{value_rule}' pattern; inspect manually")
        findings.append(Finding(name, f"name_hint:{hint}", category, "name", "review",
                                0, non_empty, 0.0, detail))
    return findings


def scan_table(table: pd.DataFrame, source: str = "<dataframe>",
               min_rate: float = DEFAULT_MIN_RATE) -> Report:
    """Scan every column of a table."""
    if not 0 < min_rate <= 1:
        raise ValueError("min_rate must be in (0, 1]")
    report = Report(source, len(table), [str(c) for c in table.columns], min_rate)
    for column in table.columns:
        report.findings.extend(scan_column(str(column), table[column], min_rate))
    return report


def scan_file(path: str | Path, min_rate: float = DEFAULT_MIN_RATE) -> Report:
    """Load a CSV file and scan it."""
    return scan_table(load_table(path), source=Path(path).name, min_rate=min_rate)


def format_text(report: Report) -> str:
    """Human-readable report."""
    lines = [
        f"PHI de-identification screen: {report.source}",
        f"rows={report.rows}  columns={len(report.columns)}  min_rate={report.min_rate:g}",
        f"STATUS: {report.status}  ({report.count('fail')} fail, {report.count('review')} review)",
    ]
    if report.findings:
        lines.append("")
        lines.append(f"{'column':30s} {'rule':22s} {'cat':3s} {'basis':5s} {'sev':6s} "
                     f"{'matches':>8s} {'non-empty':>9s} {'rate':>7s}  examples (masked)")
        for f in sorted(report.findings, key=lambda f: (f.severity != "fail", f.column, f.rule)):
            lines.append(f"{f.column[:30]:30s} {f.rule[:22]:22s} {f.category:3s} {f.basis:5s} "
                         f"{f.severity:6s} {f.matches:8d} {f.non_empty:9d} {f.rate:7.1%}  "
                         f"{' | '.join(f.examples)}")
    lines.append("")
    lines.append("Screening aid only: this is not a legal determination that a dataset is "
                 "de-identified under HIPAA.")
    return "\n".join(lines)
