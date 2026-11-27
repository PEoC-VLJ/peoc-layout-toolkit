"""Technology-agnostic geometry / mask coverage audit (NOT LVS or PEX).

This component does not assume a particular transistor, compact model,
source/drain assignment, or that a PCell with metal shapes is electrically valid.
"""
from collections import defaultdict


def audit_layout(found, profile, cell_name='TOP'):
    """Describe a layout using the currently selected technology profile."""
    present = set(found)
    specs = profile.get('layers', {})
    groups = defaultdict(list)
    for lid in sorted(present, key=lambda s: tuple(map(int,s.split('/')))):
        cfg=specs.get(lid)
        kind=str(cfg.get('kind', 'unmapped') if cfg else 'unmapped').lower()
        label=str(cfg.get('name') or found[lid]) if cfg else str(found[lid])
        groups[kind].append({'id':lid,'name':label})
    return {
        'cell':str(cell_name),
        'technology':str(profile.get('technology','Unspecified')),
        'profile_id':str(profile.get('profile_id','')),
        'present_layers':len(present),
        'mapped_layers':len(present.intersection(specs)),
        'unmapped':sorted(present.difference(specs)),
        'groups':dict(groups),
        'layers':sorted(present),
        'scope':'mask inventory only; no connectivity, LVS, transistor identification or DC solution'
    }


def gf180_solver_ready(audit):
    """Compatibility of existing *educational* GF180 NMOS model, not PDK signoff."""
    tech=audit['technology'].lower().replace(' ','')
    return 'gf180' in tech and {'22/0','30/0','32/0','33/0','34/0'} <= set(audit['layers'])


def format_audit(audit,lang='en'):
    titles={
     'en':('Layout geometry inspection','Technology profile','Mapped masks','Mask roles','Unmapped masks','Electrical model','Geometry-only; no calibrated transistor solution. Mask presence does not establish connectivity or D/S identity.'),
     'es':('Inspección geométrica del layout','Perfil tecnológico','Máscaras reconocidas','Funciones de las máscaras','Máscaras sin mapear','Modelo eléctrico','Solo geometría; sin solución calibrada de transistor. La presencia de máscaras no demuestra conectividad ni identidad D/S.'),
     'nl':('Geometriecontrole van de layout','Technologieprofiel','Herkende maskers','Maskerfuncties','Niet-toegewezen maskers','Elektrisch model','Alleen geometrie; geen gekalibreerde transistorsimulatie. Maskers bewijzen geen verbinding of D/S-identiteit.')
    }
    title,tech,cov,kinds,unmapped,model,scope=titles.get(lang,titles['en'])
    out=[title, 'Cell: '+audit['cell'],tech+': '+audit['technology'],
         cov+': {}/{}'.format(audit['mapped_layers'],audit['present_layers']),kinds+':']
    for kind,entries in sorted(audit['groups'].items()):
        out.append('  {}: {}'.format(kind,', '.join(e['name']+' ['+e['id']+']' for e in entries)))
    out.append(unmapped+': '+(', '.join(audit['unmapped']) if audit['unmapped'] else 'none'))
    out.append(model+': '+('GF180 educational NMOS (user R_ON; not compact model)' if gf180_solver_ready(audit) else 'not available for this geometry/PDK'))
    out.append(scope)
    return '\n'.join(out)
