"""SA-011 final passive acceptance s.3: every JSON and XML file that goes into SA-011_review.zip must parse.
Prints one line per failure and exits 1 if any file does not parse."""
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sa011'))
from build_review_zip import files  # noqa: E402


def main():
    n = dict(json=0, xml=0); bad = []
    for p in files():
        try:
            if p.suffix == '.json':
                json.loads(p.read_text(encoding='utf8')); n['json'] += 1
            elif p.suffix == '.xml':
                ET.parse(p); n['xml'] += 1
        except Exception as exc:        # noqa: BLE001
            bad.append(f'{p.relative_to(ROOT)}: {type(exc).__name__}: {exc}')
    print(f"parsed {n['json']} JSON and {n['xml']} XML files; failures {len(bad)}")
    for b in bad:
        print(' ', b)
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
