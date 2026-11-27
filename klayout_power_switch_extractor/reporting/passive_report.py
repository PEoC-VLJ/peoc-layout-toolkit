"""Render a passive solution without fabricating transistor/channel quantities."""
from dataclasses import asdict
from pathlib import Path
import html
import json
import math


def write_passive_report(result, output_path):
    def portable(value):
        if isinstance(value, float) and not math.isfinite(value):
            return 'Infinity' if value > 0 else '-Infinity' if value < 0 else 'NaN'
        if isinstance(value, dict):
            return {k: portable(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [portable(v) for v in value]
        return value
    data = json.dumps(portable(asdict(result)), indent=2, allow_nan=False)
    path = Path(output_path)
    content = data if path.suffix.lower() == '.json' else (
        '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Passive extraction</title></head><body>'
        '<h1>Passive metal/cut resistance — NOT MOS R_ON / NOT SIGN-OFF</h1>'
        '<p>Open/short refer to this passive model and its ideal electrode assumptions. '
        'No MOS compact model, semiconductor channel or silicon correlation was simulated.</p>'
        '<pre>' + html.escape(data) + '</pre></body></html>')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf8')
    return path
