#!/usr/bin/env python3
"""Parse IHP IC-CAP MDM DC Id-Vd measurement data and calculate R=Vds/Id.

Standard library only. Does NOT perform KLayout/PEX extraction.
"""
from __future__ import annotations
import argparse
import csv
from pathlib import Path
import re

NUM = re.compile(r"^[+\-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+\-]?\d+)?$")

def read_mdm(path: Path):
    records = []
    params = {}
    db = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if s.startswith('MAIN.') and '"' in s:
            k, val = s.split('"', 1)
            params[k.strip()] = val.split('"', 1)[0]
        if s == 'BEGIN_DB':
            db = {"vg": None, "vb": None, "vs": None}
            continue
        if s == 'END_DB':
            db = None
            continue
        if db is None:
            continue
        if s.startswith('ICCAP_VAR'):
            vals = s.split()
            if len(vals) >= 3 and vals[1] in db:
                db[vals[1]] = float(vals[2])
            continue
        if s.startswith('#') or not s:
            continue
        fields = s.split()
        if len(fields) >= 5 and all(NUM.fullmatch(f) for f in fields[:5]):
            if db['vg'] is None or db['vs'] is None or db['vb'] is None:
                raise ValueError('MDM BEGIN_DB missing Vg/Vs/Vb metadata')
            vd, id_, ig, ib, is_ = map(float, fields[:5])
            vds = vd - db['vs']
            vgs = db['vg'] - db['vs']
            records.append({
                'vgs_V': vgs, 'vds_V': vds, 'vbs_V': db['vb'] - db['vs'],
                'id_A': id_, 'ig_A': ig, 'ib_A': ib, 'is_A': is_,
                'r_secant_ohm': vds / id_ if vds > 0 and id_ > 0 else None,
            })
    if not records:
        raise ValueError('No measured DC samples found in MDM')
    return params, records


def closest(records, vgs, vds):
    row = min(records, key=lambda r: (r['vgs_V']-vgs)**2 + (r['vds_V']-vds)**2)
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('measurement', type=Path, help='Original IHP dc_idvd~300K.mdm')
    ap.add_argument('--vgs', type=float, default=1.35)
    ap.add_argument('--vds', type=float, default=0.1)
    ap.add_argument('--csv', type=Path, help='Export all measured samples')
    args = ap.parse_args()
    params, rows = read_mdm(args.measurement)
    match = closest(rows, args.vgs, args.vds)
    print('IHP measured MOS reference — not a PEX prediction')
    print('Device:', {k: params[k] for k in ('MAIN.W', 'MAIN.L','MAIN.NF','MODULE') if k in params})
    print('Requested: VGS={:.6g} V, VDS={:.6g} V'.format(args.vgs, args.vds))
    print('Nearest measured: VGS={vgs_V:.6g} V, VDS={vds_V:.6g} V, ID={id_A:.8g} A'.format(**match))
    if abs(match['vgs_V']-args.vgs)>1e-5 or abs(match['vds_V']-args.vds)>1e-5:
        print('NOTE: Requested bias not directly measured; result uses NEAREST sampled bias, not interpolation.')
    print('R_DC = VDS / ID = {:.6g} ohm'.format(match['r_secant_ohm']) if match['r_secant_ohm'] is not None else 'R_DC = undefined at this operating point')
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        print('CSV exported:', args.csv)

if __name__ == '__main__':
    main()
