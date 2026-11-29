"""SA-007 Test E: physical-validation audit record (files only; no simulation, no fit).

    python tools/sa007/physical_audit.py  -> docs/SA-007/evidence/test_e_physical_audit.json

Reads the pinned PDK archive (IHP-Open-PDK-main/IHP-Open-PDK-main.zip) as data: MOS measurement inventory, the S540/S542
MDM headers (instrument configuration, device parameters, pins), and the S540-S565 pad map. Re-uses the SA-001 RSW1 trace
and the exploratory S540/S542 comparison (docs/SA-001/PSP_BOUNDARY_AUDIT.md), unchanged."""
import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ZIP = ROOT / 'IHP-Open-PDK-main/IHP-Open-PDK-main.zip'
OUT = ROOT / 'docs/SA-007/evidence/test_e_physical_audit.json'
B = 'IHP-Open-PDK-main/ihp-sg13g2/libs.doc/meas/MOS/'
DUTS = ['SG13_nmosXm1Y3/SG13_nmos~W05u0_L0u13_S542_1~dc_idvd~300K.mdm', 'SG13_nmosXm1Y3/SG13_nmos~W10u0_L0u13_S540_2~dc_idvd~300K.mdm']


def header(text):
    h = text.split('END_HEADER')[0]
    inputs = re.findall(r'^\s+(\w+)\s+([VI])\s+(\w+)\s+(\w+)\s+(SMU\d)\s+(\S+)\s+(\w+)', h.split('ICCAP_INPUTS')[1].split('ICCAP_OUTPUTS')[0], re.M)
    vals = dict(re.findall(r'^\s+([\w.]+)\s+"([^"]*)"', h, re.M))
    return dict(inputs=[dict(name=a, forced=b, terminal=c, reference=d, instrument=e, compliance=f, sweep=g) for a, b, c, d, e, f, g in inputs],
                outputs=re.findall(r'^\s+(\w+)\s+I\s+(\w+)\s+\w+\s+(SMU\d)', h.split('ICCAP_OUTPUTS')[1].split('ICCAP_VALUES')[0], re.M),
                values={k: vals.get(k) for k in ('TEMP', 'MAIN.W', 'MAIN.L', 'MAIN.NF', 'MAIN.AD', 'MAIN.AS', 'MAIN.PD', 'MAIN.PS', 'MAIN.NRD',
                                                  'MAIN.NRS', 'MODULE', 'PIN_D', 'PIN_G', 'PIN_S', 'PIN_B', 'COMMENT')})


def main():
    z = zipfile.ZipFile(ZIP)
    files = [i for i in z.infolist() if i.filename.startswith(B) and not i.is_dir()]
    inv = {}
    for i in files:
        top = i.filename[len(B):].split('/')[0]
        inv.setdefault(top, {}).setdefault(i.filename.rsplit('.', 1)[-1], 0)
        inv[top][i.filename.rsplit('.', 1)[-1]] += 1
    duts = {}
    for d in DUTS:
        b = z.read(B + d)
        txt = b.decode('latin-1')
        duts[d.split('/')[-1]] = dict(sha256=hashlib.sha256(b).hexdigest(), header=header(txt),
                                       sense_channels_declared=bool(re.search(r'(?i)sense|kelvin|4-?wire', txt.split('END_HEADER')[0])))
    out = dict(schema='peoc.sa007.test_e/1', git_head=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
               pdk_archive=dict(path=str(ZIP.relative_to(ROOT)), sha256=hashlib.sha256(ZIP.read_bytes()).hexdigest(),
                                pinned_commit='5e6d592 (S540_S565.gds in the archive byte-identical to the pinned tree; S542_1 MDM hash = SA-001 record c7d864e9...)'),
               mos_measurement_inventory=inv, mos_reports=[i.filename[len(B):] for i in files if i.filename.endswith('.pdf') and '/doc/' in i.filename],
               duts=duts,
               pad_map_S540_565=('one pad per terminal: 5 DUTs per segment on 20 pads (Sub, Gate, Source, Drain); e.g. S542 W 5 / L 0.13: '
                                 'Sub 19, Gate 1, Source 2, Drain 20 (test_structures/S540_565.pdf); no separate force/sense pads'),
               findings=[
                   'Each terminal is forced and measured by one SMU (ICCAP_INPUTS/OUTPUTS: V forced, I measured on the same SMU); no sense '
                   'channel is declared; the layout has one pad per terminal. Whether the SMUs used remote sense at the probe tips is not '
                   'documented. The reference plane therefore includes at least the on-chip pad/access metal, contacts and diffusion, and '
                   'possibly probe-contact and cabling resistance; no de-embedding is documented.',
                   'MDM device parameters: W 5 um, L 0.13 um, NF 1, AD = AS = 1.7 pm2, PD = PS = 10.68 um, NRD = NRS = 0, 27 C (300 K files), '
                   'body and source at 0 V; mos_tt card is the target (no wafer/corner identification in the files).',
                   'The official PSP card was extracted by IHP from these test structures (reports doc/report_nmos_lv*.pdf compare model and '
                   'measurement): agreement of the card with S540/S542 is a model-fit property, not an independent validation; RSW1 (93.6 ohm um, '
                   'mos_tt) is a fitted lumped series term that may contain part of the structure access (SA-001 audit s.2-6).',
                   'Exploratory SA-001 comparison (compact model only, no BEOL): PSP - measured = -5.8...-7.7 ohm (S540_2, W 10) and '
                   '+0.8...-8.0 ohm (S542_1, W 5) at VGS 0.91-1.35 V, VDS 0.05-0.1 V; not used for any fit.',
                   'The S540_S565.gds pads contain about 3.4 M vias (SA-001): meshing the full access is outside the SA-007 resource policy.',
                   'No dataset with a demonstrably compatible reference plane for a distributed (multi-finger, BEOL-extracted) power device '
                   'exists in the pinned PDK.'],
               verdict='SILICON_VALIDATION_NOT_ESTABLISHED',
               not_done=['no fit or refit of PSP/RSW1/contact resistance', 'no digitisation of report plots', 'no meshing of S540/S542 pads'])
    OUT.write_text(json.dumps(out, indent=1), encoding='utf8')
    print(json.dumps({k: out[k] for k in ('verdict',)}), json.dumps(duts, indent=0)[:1500])


if __name__ == '__main__':
    main()
