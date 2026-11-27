"""SA-001: run the baseline tests by category, or summarise a JUnit report by category.

    python tools/sa001/run_tests.py --category scientific_numerical
    python tools/sa001/run_tests.py --category scientific      # both scientific_* groups
    python tools/sa001/run_tests.py --summarise report.xml     # per-category counts

Categories are defined in tools/sa001/test_categories.json. The baseline test
files are not moved or edited.
"""
from __future__ import annotations
import argparse
import collections
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "tools/sa001/test_categories.json").read_text(encoding="utf8"))


def files_for(category: str):
    return [f for f, c in SPEC["files"].items() if c == category or c.startswith(category + "_")]


def category_of_case(classname: str, file_attr: str | None):
    if file_attr:
        key = file_attr.replace("\\", "/")
        if key in SPEC["files"]:
            return SPEC["files"][key]
    dotted = classname.replace(".", "/")
    for f, c in SPEC["files"].items():
        if dotted.startswith(f[:-3]):
            return c
    return "unclassified"


def summarise(xml_path: Path):
    root = ET.parse(xml_path).getroot()
    table = collections.defaultdict(lambda: collections.Counter())
    failures = []
    for case in root.iter("testcase"):
        cat = category_of_case(case.get("classname", ""), case.get("file"))
        outcome = "passed"
        for tag in ("failure", "error", "skipped"):
            node = case.find(tag)
            if node is not None:
                outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
                if tag != "skipped":
                    failures.append(dict(category=cat, test=f"{case.get('classname')}::{case.get('name')}",
                                         message=(node.get("message") or "")[:300]))
                break
        table[cat][outcome] += 1
        table[cat]["time_s"] += float(case.get("time", 0))
    return dict(per_category={k: dict(v) for k, v in table.items()}, failures=failures)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--category")
    ap.add_argument("--summarise")
    ap.add_argument("pytest_args", nargs="*")
    a = ap.parse_args()
    if a.summarise:
        print(json.dumps(summarise(Path(a.summarise)), indent=1))
        return
    files = files_for(a.category)
    if not files:
        sys.exit(f"no files for category {a.category}")
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", *files, *a.pytest_args], cwd=ROOT))


if __name__ == "__main__":
    main()
