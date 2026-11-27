"""Profile storage and validation, independent from Qt and KLayout.

Profiles live under ~/.klayout/peoc_toolkit/profiles or ~/KLayout/... on Windows.
No network access. Built-in GF180MCU profile is seeded only if absent.
"""
import copy
import json
import math
import re
import shutil
from pathlib import Path

from peoc_toolkit_core import validate_profile

SLUG = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')


def _slug(name):
    name = str(name).strip()
    if not SLUG.fullmatch(name) or name in ('.', '..'):
        raise ValueError('Profile ID: use 1-80 ASCII letters, numbers, _, - or .; start with a letter or number.')
    return name


class ProfileStore:
    def __init__(self, directory, default_template):
        self.directory = Path(directory)
        self.default_template = Path(default_template)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.seed()

    def seed(self):
        """Install bundled technology starter profiles once; never overwrite user edits."""
        base = self.default_template.parent
        if base.name == 'resources' and not (base / 'pyproject.toml').is_file() and (base.parent / 'pyproject.toml').is_file(): base = base.parent
        templates = base / 'peoc_profiles'
        if templates.is_dir():
            for source in sorted(templates.glob('*.json')):
                target = self.directory / source.name
                if not target.exists():
                    doc = json.loads(source.read_text(encoding='utf-8'))
                    self.save(source.stem, doc, allow_new=True)
        target = self.directory / 'gf180mcu_educational_profile.json'
        if not target.exists():
            if not self.default_template.is_file():
                raise FileNotFoundError(self.default_template)
            doc = json.loads(self.default_template.read_text(encoding='utf-8'))
            self.save('gf180mcu_educational_profile', doc, allow_new=True)

    def path(self, profile_id):
        return self.directory / (_slug(profile_id) + '.json')

    def list(self):
        out = []
        for entry in sorted(self.directory.glob('*.json')):
            try:
                profile = validate_profile(json.loads(entry.read_text(encoding='utf-8')))
            except (OSError, ValueError, TypeError, KeyError) as exc:
                out.append({'key': entry.stem, 'display': '[INVALID] ' + entry.stem,
                            'valid': False, 'reason': str(exc)})
                continue
            out.append({'key': entry.stem, 'display': str(profile.get('technology') or entry.stem)
                        + ' · ' + entry.stem, 'valid': True, 'reason': ''})
        return out

    def load(self, profile_id):
        return validate_profile(json.loads(self.path(profile_id).read_text(encoding='utf-8')))

    def save(self, profile_id, profile, allow_new=False):
        target = self.path(profile_id)
        validate_profile(profile)
        if not allow_new and not target.is_file():
            raise FileNotFoundError(target)
        data = copy.deepcopy(profile)
        data['profile_id'] = str(data.get('profile_id') or profile_id)
        if not str(data.get('technology') or '').strip():
            raise ValueError('Technology name is required.')
        text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
        tmp = target.with_suffix('.json.tmp')
        tmp.write_text(text, encoding='utf-8')
        try:
            if target.exists():
                shutil.copy2(target, target.with_suffix('.json.bak'))
            tmp.replace(target)
        finally:
            if tmp.exists():
                tmp.unlink()
        return target

    def duplicate(self, from_id, new_id, technology_name=None):
        dst = self.path(new_id)
        if dst.exists():
            raise FileExistsError(dst)
        doc = copy.deepcopy(self.load(from_id))
        doc['profile_id'] = _slug(new_id)
        doc['technology'] = str(technology_name or new_id)
        doc['description'] = 'Copy of ' + from_id + '. Verify all layer mappings and physical parameters.'
        return self.save(new_id, doc, allow_new=True)

    def import_file(self, filename, new_id=None):
        source = Path(filename)
        doc = validate_profile(json.loads(source.read_text(encoding='utf-8')))
        key = _slug(new_id or source.stem)
        target = self.path(key)
        if target.exists():
            raise FileExistsError('Profile already exists: ' + key)
        doc = copy.deepcopy(doc)
        doc['profile_id'] = key
        self.save(key, doc, allow_new=True)
        return key

    def export_file(self, profile_id, target):
        source = self.path(profile_id)
        target = Path(target)
        if target.resolve() == source.resolve():
            raise ValueError('Choose a different export location.')
        if target.exists():
            raise FileExistsError(target)
        target.write_text(source.read_text(encoding='utf-8'), encoding='utf-8')
        return target

    def remove(self, profile_id):
        if _slug(profile_id) == 'gf180mcu_educational_profile':
            raise ValueError('The bundled GF180MCU profile cannot be deleted; duplicate it instead.')
        self.path(profile_id).unlink()


def compare_layers(found, profile):
    mapping = profile['layers']
    mapped = sorted(set(found) & set(mapping))
    missing = sorted(set(found) - set(mapping))
    unused = sorted(set(mapping) - set(found))
    return {'mapped': mapped, 'missing': missing, 'unused': unused}


def update_from_rows(original, rows, technology=None):
    """Preserve unknown per-layer metadata such as resistivity and data provenance."""
    doc = copy.deepcopy(original)
    rebuilt = {}
    for row in rows:
        key = str(row['id']).strip()
        if key in rebuilt:
            raise ValueError('Duplicate GDS layer ID: ' + key)
        cfg = copy.deepcopy(original.get('layers', {}).get(key, {}))
        for field in ('name', 'kind', 'color'):
            cfg[field] = str(row[field]).strip()
        cfg['z_start_um'] = float(row['z_start_um'])
        height = str(row.get('height_um') or '').strip()
        top = str(row.get('z_top_um') or '').strip()
        if height and top:
            raise ValueError('Use height OR z_top for ' + key + ', not both.')
        if not height and not top:
            raise ValueError('Enter height OR z_top for ' + key)
        cfg.pop('height_um', None)
        cfg.pop('z_top_um', None)
        if height:
            cfg['height_um'] = float(height)
        else:
            cfg['z_top_um'] = float(top)
        cfg['z_source'] = str(row.get('z_source') or cfg.get('z_source') or 'illustrative')
        cfg['thickness_source'] = str(row.get('thickness_source') or cfg.get('thickness_source') or 'illustrative')
        mat = str(row.get('material') or '').strip()
        if mat:
            cfg['material'] = mat
        else:
            cfg.pop('material', None)
        for field in ('resistivity_ohm_m', 'temperature_coefficient_per_K'):
            raw = str(row.get(field) if row.get(field) is not None else '').strip()
            if raw:
                value = float(raw)
                if not math.isfinite(value) or (field == 'resistivity_ohm_m' and value <= 0):
                    raise ValueError('Invalid ' + field + ' in ' + key)
                cfg[field] = value
            else:
                cfg.pop(field, None)
        rebuilt[key] = cfg
    doc['layers'] = rebuilt
    if technology is not None:
        doc['technology'] = str(technology).strip()
    return validate_profile(doc)
