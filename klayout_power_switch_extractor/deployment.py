"""Manifest-owned local deployment. Files are archived, never permanently deleted.

Only paths claimed by a previous manifest or exact paths of this release are
managed. Unrelated similarly named modules and user profiles are left alone.
"""
from __future__ import annotations
from pathlib import Path, PurePosixPath
import hashlib
import json
import shutil
import uuid
import os
import stat

MANIFEST = 'peoc-install-manifest.json'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def safe_path(root, name):
    root=Path(root).absolute()
    parts=PurePosixPath(name.replace('\\','/'))
    if parts.is_absolute() or '..' in parts.parts or ':' in name:
        raise ValueError(f'Unsafe deployment path: {name}')
    target=root.joinpath(*parts.parts)
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError(f'Path escapes destination: {target}')
    for p in [target,*target.parents]:
        reparse = p.exists() and bool(getattr(os.lstat(p),'st_file_attributes',0) & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0))
        if p.is_symlink() or reparse or (hasattr(p,'is_junction') and p.is_junction()):
            raise ValueError(f'Linked deployment path refused: {p}')
    return target


def payload(source, declared=None):
    source=Path(source)
    from .project_paths import source_file
    result={'pymacros/PEoC_Layout_Toolkit.lym':source_file(source,'PEoC_Layout_Toolkit.lym')}
    for p in sorted((source/'klayout_power_switch_extractor').rglob('*')):
        if p.is_file() and p.suffix in ('.py','.json') and not any(part.startswith('.') or part=='__pycache__' for part in p.relative_to(source).parts):
            result['python/'+p.relative_to(source).as_posix()]=p
    for p in sorted((source/'src' if (source/'src').is_dir() else source).glob('peoc_toolkit_*.py')):
        result['python/'+p.name]=p
    for p in sorted((source/'peoc_profiles').glob('*.json')):
        result['python/peoc_profiles/'+p.name]=p
    result['python/peoc_gf180_default.json']=source_file(source,'peoc_gf180_default.json')
    if declared is not None:
        result = {name: p for name, p in result.items() if p.relative_to(source).as_posix() in declared}
    for p in result.values():
        if not p.is_file(): raise FileNotFoundError(p)
    return result


def validate_release(source):
    """Verify the complete content set, not just a hand-picked subset."""
    source=Path(source)
    manifest=source/'release-manifest.json'
    if not manifest.is_file():
        raise ValueError('Missing release-manifest.json; build a verified release first')
    doc=json.loads(manifest.read_text(encoding='utf8'))
    # Never waive a declared file's hash because its name looks temporary.
    for name,expected in doc['files'].items():
        if digest(safe_path(source,name))!=expected: raise ValueError(f'Release hash mismatch: {name}')
    from .release_artifacts import is_ephemeral
    actual=set()
    for p in source.rglob('*'):
        if not p.is_file():
            continue
        name=p.relative_to(source).as_posix()
        if name=='release-manifest.json':
            continue
        safe_path(source,name)
        if name in doc['files'] or not is_ephemeral(name):
            actual.add(name)
    if actual!=set(doc['files']):
        raise ValueError(f'Release file set mismatch: unexpected={sorted(actual-set(doc["files"]))}')
    return doc


def deploy(source, destination, uninstall=False, dry_run=False, verify_release=False):
    source=Path(source).resolve();dest=Path(destination).absolute()
    if (dest/'klayout_app.exe').exists() or dest==Path(dest.anchor):
        raise ValueError('Select KLayout user configuration, not its application directory or drive root')
    release = validate_release(source) if verify_release else None
    release_id=digest(source/'release-manifest.json') if (source/'release-manifest.json').exists() else None
    source_files={} if uninstall else payload(source, declared=release['files'] if release else None)
    manifest_path=safe_path(dest,MANIFEST)
    previous=json.loads(manifest_path.read_text(encoding='utf8')) if manifest_path.exists() else {'files':{}}
    previous_files=previous.get('files',{})
    for sub in ('pymacros','macros'):
        legacy=sub+'/klayout_power_switch_extractor.lym'
        if safe_path(dest,legacy).exists() and legacy not in previous_files:
            raise ValueError(f'Unmanaged legacy launcher: {legacy}; migrate explicitly before installing')
    for name in ('klayout-power-switch-extractor','PEoC_Layout_Toolkit'):
        if safe_path(dest,'salt/'+name).exists():
            raise ValueError('Disable the duplicate known Salt installation before deployment')
    # Validate ownership before touching anything. Modified installed files stay active.
    removable={}
    for name,h in previous_files.items():
        p=safe_path(dest,name)
        if p.is_file() and digest(p)==h: removable[name]=p
    for name,p in source_files.items():
        target=safe_path(dest,name)
        if target.exists() and name not in removable and digest(target)!=digest(p):
            if 'profiles/' in name or name.endswith('peoc_gf180_default.json'):
                continue  # User profile: preserve and do not claim ownership.
            raise ValueError(f'Unowned or modified file: {target}. Archive/migrate it explicitly first.')
    preserved={name for name,p in source_files.items() if safe_path(dest,name).is_file()
               and ('profiles/' in name or name.endswith('peoc_gf180_default.json'))
               and name not in removable}
    source_files={k:v for k,v in source_files.items() if k not in preserved}
    plan={'archive':sorted(removable),'install':sorted(source_files),'preserved_profiles':sorted(preserved),
          'modified_or_unowned':sorted(set(previous_files)-set(removable))}
    if dry_run: return plan
    backup=safe_path(dest,'_peoc_backups/'+uuid.uuid4().hex)
    backup.mkdir(parents=True)
    saved=[];written=[]
    def archive(name):
        a=safe_path(dest,name);b=safe_path(backup,name);b.parent.mkdir(parents=True,exist_ok=True)
        a.replace(b);saved.append(name)
    try:
        for name in removable: archive(name)
        if manifest_path.exists(): archive(MANIFEST)
        for name,src in source_files.items():
            target=safe_path(dest,name);target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists(): archive(name)
            written.append(name);shutil.copyfile(src,target)
            if digest(target)!=digest(src): raise IOError(f'Copy verification failed: {name}')
        doc={'schema':1,'source':str(source),'release_manifest_sha256':release_id,
             'files':{name:digest(safe_path(dest,name)) for name in source_files},'plan':plan}
        # Preserve ownership of locally modified files for a future explicit resolution.
        if uninstall:
            doc['files']={n:h for n,h in previous_files.items() if n not in removable}
        manifest_path.write_text(json.dumps(doc,sort_keys=True,indent=2),encoding='utf8')
        (backup/'operation.json').write_text(json.dumps(doc,sort_keys=True,indent=2),encoding='utf8')
    except Exception:
        for name in written+[MANIFEST]:
            target=safe_path(dest,name)
            if target.exists():
                failed=safe_path(backup,'failed/'+name);failed.parent.mkdir(parents=True,exist_ok=True);target.replace(failed)
        for name in reversed(saved):
            target=safe_path(dest,name);target.parent.mkdir(parents=True,exist_ok=True);safe_path(backup,name).replace(target)
        raise
    plan['backup']=str(backup)
    return plan
