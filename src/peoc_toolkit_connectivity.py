"""Conservative physical interconnect extraction for KLayout 0.30.x.

Only explicitly configured conductors and connector masks are connected. A transistor
channel is NEVER replaced by an ohmic connection. In v0.1.4, COMP, Poly2 and Contact
are NOT part of the default metal-only extraction: users can locate terminal points on
actual metal geometry, and extraction does not assign a device model or R_ON.
"""
import copy
import json
import math
import re

ID = re.compile(r"^\d+/\d+$")

# Rule-based 'technology map'; no assumptions based on layer number sorting.
GF180_METAL_RULES = {
    "schema": 1,
    "name": "GF180MCU — metal routing only",
    "technology": "GF180MCU",
    "scope": "DC metal/via connectivity; no device conduction, no contact-to-semiconductor extraction",
    "conductors": ["34/0", "36/0", "42/0", "46/0", "81/0"],
    "bridges": [
        {"via": "35/0", "lower": "34/0", "upper": "36/0"},
        {"via": "38/0", "lower": "36/0", "upper": "42/0"},
        {"via": "40/0", "lower": "42/0", "upper": "46/0"},
        {"via": "41/0", "lower": "46/0", "upper": "81/0"},
    ],
    "notes": [
        "Contact 33/0, COMP 22/0, Poly2 30/0 and implant masks are intentionally excluded.",
        "A missing Via mask never implicitly connects overlapping metals.",
        "Probe points must lie on a configured conductor; terminal names are user-defined.",
    ],
}


IHP_METAL_RULES = {
    'schema':1, 'name':'IHP SG13G2 — metal routing only', 'technology':'IHP SG13G2',
    'scope':'DC metal/via connectivity only; no contact or transistor conduction',
    'conductors':['8/0','10/0','30/0','50/0','67/0','126/0','134/0'],
    'bridges':[
        {'lower':'8/0','via':'19/0','upper':'10/0'},
        {'lower':'10/0','via':'29/0','upper':'30/0'},
        {'lower':'30/0','via':'49/0','upper':'50/0'},
        {'lower':'50/0','via':'66/0','upper':'67/0'},
        {'lower':'67/0','via':'125/0','upper':'126/0'},
        {'lower':'126/0','via':'133/0','upper':'134/0'},
    ],
    'notes':['Official SG13G2 layer IDs; topology only, not resistive.',
             'Contact 6/0, active 1/0 and gate poly 5/0 are excluded.'],
}
SKY130_METAL_RULES = {
    'schema':1,'name':'SKY130 — metal routing only', 'technology':'SKY130',
    'scope':'DC metal/via connectivity only; no contact or transistor conduction',
    'conductors':['67/20','68/20','69/20','70/20','71/20','72/20'],
    'bridges':[
        {'lower':'67/20','via':'67/44','upper':'68/20'},
        {'lower':'68/20','via':'68/44','upper':'69/20'},
        {'lower':'69/20','via':'69/44','upper':'70/20'},
        {'lower':'70/20','via':'70/44','upper':'71/20'},
        {'lower':'71/20','via':'71/44','upper':'72/20'},
    ],
    'notes':['Contact 66/44 from active/poly to li1 is excluded; no devices modeled.',
             'Mcon 67/44 is the bridge from li1 to Metal1.']
}

def starter_rules(technology):
    tech = str(technology).upper()
    if 'GF180' in tech: return copy.deepcopy(GF180_METAL_RULES)
    if 'IHP' in tech or 'SG13' in tech: return copy.deepcopy(IHP_METAL_RULES)
    if 'SKY130' in tech: return copy.deepcopy(SKY130_METAL_RULES)
    return None


def validate_rules(rules):
    if not isinstance(rules, dict) or rules.get('schema') != 1:
        raise ValueError('Connectivity rules must contain schema: 1')
    layers = rules.get('conductors')
    bridges = rules.get('bridges')
    if not isinstance(layers, list) or not layers:
        raise ValueError('conductors must be a nonempty array of GDS IDs')
    if len(layers) != len(set(layers)) or any(not isinstance(x, str) or not ID.fullmatch(x) for x in layers):
        raise ValueError('conductors must have unique IDs in layer/datatype format')
    if not isinstance(bridges, list):
        raise ValueError('bridges must be an array')
    via_ids = set()
    for row in bridges:
        if not isinstance(row, dict) or set(('lower', 'via', 'upper')) - set(row):
            raise ValueError('Each bridge requires lower, via, upper')
        a, via, b = row['lower'], row['via'], row['upper']
        if any(not isinstance(k, str) or not ID.fullmatch(k) for k in (a, via, b)):
            raise ValueError('Invalid bridge GDS ID')
        if a == b or via in (a, b):
            raise ValueError('Bridge must use three distinct layers')
        if a not in layers or b not in layers:
            raise ValueError('Every bridge endpoint must be a declared conductor')
        if via in layers or via in via_ids:
            raise ValueError('Via cannot be a conductor or reused by multiple bridges')
        via_ids.add(via)
    return rules


def parse_probes(text):
    """One probe per line: NAME LAYER/DATATYPE X_UM Y_UM.
    Whitespace or commas accepted; coordinate input is never evaluated as code.
    """
    out = []
    names = set()
    for lineno, line in enumerate(str(text).splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        fields = [s for s in re.split(r'[\s,;]+', line) if s]
        if len(fields) != 4:
            raise ValueError('Line {}: expected NAME LAYER/DATATYPE X_um Y_um'.format(lineno))
        name, layer, xs, ys = fields
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}', name):
            raise ValueError('Line {}: invalid terminal name'.format(lineno))
        if name in names:
            raise ValueError('Line {}: duplicate terminal name'.format(lineno))
        if not ID.fullmatch(layer):
            raise ValueError('Line {}: invalid GDS layer'.format(lineno))
        try:
            x, y = float(xs), float(ys)
        except ValueError as exc:
            raise ValueError('Line {}: invalid coordinates'.format(lineno)) from exc
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError('Line {}: coordinates must be finite'.format(lineno))
        out.append({'name': name, 'layer': layer, 'x_um': x, 'y_um': y})
        names.add(name)
    return out


def rule_coverage(found, rules):
    validate_rules(rules)
    seen = set(found)
    conductors = [key for key in rules['conductors'] if key in seen]
    bridges = [dict(br) for br in rules['bridges'] if all(br[k] in seen for k in ('via', 'lower', 'upper'))]
    incomplete = []
    for br in rules['bridges']:
        present = [k for k in ('via', 'lower', 'upper') if br[k] in seen]
        if present and len(present) < 3:
            incomplete.append({'bridge': dict(br), 'missing': [br[k] for k in ('via','lower','upper') if br[k] not in seen]})
    ignored = sorted(seen - set(rules['conductors']) - {b['via'] for b in rules['bridges']})
    return {'conductors': conductors, 'bridges': bridges, 'incomplete_bridges': incomplete, 'ignored': ignored}


def classify_probes(results):
    """Pure analysis; status only for resolved pairs, never infer transistor continuity."""
    good = [row for row in results if row['status'] == 'resolved']
    pairs = []
    for i, a in enumerate(good):
        for b in good[i+1:]:
            pairs.append({'a': a['name'], 'b': b['name'],
                          'same_metal_net': a['net'] == b['net']})
    return pairs


def extract_connectivity(db, layout, cell, found, rules, probes):
    """Native KLayout LayoutToNetlist backend; read-only with respect to user's layout.

    l2n and result lifetime is scoped to this call, so no stored C++ wrappers escape.
    Floatings nets may be suppressed in a device-less exported netlist; probe_net is
    the authoritative observation for terminal membership in this first version.
    """
    coverage = rule_coverage(found, rules)
    for p in probes:
        if p['layer'] not in rules['conductors']:
            raise ValueError('Probe {} uses unconfigured conductor layer {}'.format(p['name'], p['layer']))
    if not coverage['conductors']:
        raise ValueError('No configured metal conductor is present in the selected cell')
    l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(layout, cell, []))
    shapes = {}
    for key in coverage['conductors']:
        no, typ = map(int, key.split('/'))
        index = layout.find_layer(no, typ)
        if index is None:
            continue
        region = l2n.make_polygon_layer(index, 'PEOC_METAL_' + key.replace('/', '_'))
        l2n.connect(region)
        shapes[key] = region
    active_bridges = []
    for br in coverage['bridges']:
        key = br['via']
        no, typ = map(int, key.split('/'))
        index = layout.find_layer(no, typ)
        if index is None or br['lower'] not in shapes or br['upper'] not in shapes:
            continue
        via = l2n.make_polygon_layer(index, 'PEOC_VIA_' + key.replace('/', '_'))
        l2n.connect(via)
        l2n.connect(shapes[br['lower']], via)
        l2n.connect(via, shapes[br['upper']])
        active_bridges.append(br)
    l2n.extract_netlist()
    observations = []
    for p in probes:
        row = dict(p)
        if p['layer'] not in shapes:
            row.update(status='layer_absent', net=None)
        else:
            net = l2n.probe_net(shapes[p['layer']], db.DPoint(p['x_um'], p['y_um']))
            if net is None:
                row.update(status='no_metal_at_point', net=None)
            else:
                # KLayout .qname uniquely qualifies the net in the circuit
                value = getattr(net, 'qname')
                row.update(status='resolved', net=str(value() if callable(value) else value))
        observations.append(row)
    return {
        'schema': 1,
        'engine': 'KLayout LayoutToNetlist',
        'mode': 'metal_only',
        'cell': str(cell.name),
        'technology': rules.get('technology', 'unassigned'),
        'coverage': coverage,
        'probes': observations,
        'pairs': classify_probes(observations),
        'applied_bridges': active_bridges,
        'limitations': [
            'This checks DC topological connectivity of selected metals and via masks only.',
            'Contact-to-COMP/Poly2 and MOS channel connectivity are NOT included.',
            'No Source/Drain inference, R_ON, parasitic resistance, DRC, LVS or FEM calculation.',
            'Net names are extraction identifiers, not physical terminal names.',
        ],
    }


def result_to_text(report, lang='en'):
    es = lang == 'es'
    nl = lang == 'nl'
    def choose(en,es_value,nl_value):
        return nl_value if nl else es_value if es else en
    cc = report['coverage']
    lines = [
        choose('Cell', 'Celda', 'Cel') + ': ' + report['cell'],
        choose('Technology','Tecnología','Technologie') + ': ' + str(report['technology']),
        choose('Metal layers','Capas metálicas','Metaallagen') + ': ' + (', '.join(cc['conductors']) or '-'),
        choose('Metal-to-metal via bridges applied','Conexiones metal-vía-metal aplicadas','Toegepaste metaal-via-metaal-overgangen') + ': ' + str(len(report['applied_bridges'])),
        choose('Ignored layers','Capas ignoradas','Genegeerde lagen') + ': ' + (', '.join(cc['ignored']) or '-'),
    ]
    if cc['incomplete_bridges']:
        lines.append(choose('Higher-layer stack options not present (informational)','Niveles superiores no presentes (informativo)','Hogere lagen ontbreken (informatief)') + ':')
        for row in cc['incomplete_bridges']:
            lines.append('  {} -> {} -> {} (missing {})'.format(row['bridge']['lower'],row['bridge']['via'],row['bridge']['upper'], ', '.join(row['missing'])))
    lines.append('\n' + choose('Probe points:','Puntos de prueba:','Meetpunten:'))
    if not report['probes']:
        lines.append('  ' + choose('No probes: add two or more to compare nets.','Sin puntos: añade al menos dos para comparar nets.','Geen meetpunten: voeg minstens twee meetpunten toe.'))
    for item in report['probes']:
        lines.append('  {} @ {} ({:g}, {:g}) -> {} {}'.format(item['name'],item['layer'],item['x_um'],item['y_um'],item['status'],item['net'] or ''))
    for pair in report['pairs']:
        lines.append('  {} ↔ {}: {}'.format(pair['a'],pair['b'], choose('SAME METAL NET','MISMA RED METÁLICA','HETZELFDE METAALNET') if pair['same_metal_net'] else choose('DISCONNECTED METAL NETS','REDES METÁLICAS APARTE','NIET VERBONDEN METAALNETTEN')))
    lines.append('\n' + choose('Warning: semiconductor channels and R_ON are not modeled.','Advertencia: no incluye conducción por semiconductor ni R_ON.','Waarschuwing: halfgeleiderkanalen en R_ON worden niet gemodelleerd.'))
    return '\n'.join(lines)


def gf180_rules():
    return copy.deepcopy(GF180_METAL_RULES)


def rules_to_json(rules):
    validate_rules(rules)
    return json.dumps(rules, indent=2, ensure_ascii=False) + '\n'
