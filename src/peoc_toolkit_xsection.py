"""XSection companion: validation and opt-in retrieval of upstream process recipes.

No code is executed and no package is silently installed. Running XSection
requires the official KLayout Salt extension and an explicit ruler/recipe selection.
"""
from pathlib import Path
import os
import urllib.request

UPSTREAM = {
  "ihp_xs": "https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/main/ihp-sg13g2/libs.tech/klayout/tech/xsect/sg13g2_for_EM.xs",
  "ihp_lyp": "https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/main/ihp-sg13g2/libs.tech/klayout/tech/xsect/cross_section.lyp",
}

def project_root():
    return Path(os.environ.get('KLAYOUT_HOME') or (Path.home() / ('KLayout' if os.name == 'nt' else '.klayout')))

def detect_package(root=None):
    """Best-effort file detection, never claim installed/working from files alone."""
    root=Path(root or project_root())
    hits=[]
    for directory in ('salt', 'macros', 'pymacros'):
        folder=root/directory
        try:
            if not folder.is_dir():
                continue
            for p in folder.rglob('*'):
                if 'xsection' in p.name.lower() and (p.is_dir() or p.suffix.lower() in ('.lym','.rb')):
                    hits.append(str(p))
                    if len(hits)>=5:return hits
        except (OSError, PermissionError):
            continue
    return hits

def validate_recipe(path, suffix='.xs'):
    if not path:return 'Select a process recipe ('+suffix+').'
    p=Path(path)
    if p.suffix.lower()!=suffix: return 'Wrong file type: expected '+suffix
    if not p.is_file():return 'File not found: '+str(p)
    if p.stat().st_size<=0:return 'The selected file is empty.'
    return ''

def fetch_ihp_files(folder, opener=None):
    """Fetch only fixed, reviewed upstream URLs when user explicitly requests it.

    Files are saved, not executed. Errors are propagated to the GUI.
    """
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    opener=opener or urllib.request.urlopen
    targets={'ihp_xs':folder/'sg13g2_for_EM.xs','ihp_lyp':folder/'cross_section.lyp'}
    for key,url in UPSTREAM.items():
        # explicit HTTPS host and a known repository path - no arbitrary URL input
        if not url.startswith('https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/'):
            raise ValueError('Unexpected upstream URL')
        with opener(url,timeout=12) as response:
            data=response.read(300000)
        if not data or len(data)>=300000:raise ValueError('Upstream response is empty or too large')
        if key=='ihp_xs' and b'output(' not in data:
            raise ValueError('Upstream .xs does not look like an XSection script')
        if key=='ihp_lyp' and b'<layer-properties' not in data:
            raise ValueError('Upstream .lyp does not look like a KLayout properties file')
        tmp=targets[key].with_suffix(targets[key].suffix+'.tmp')
        tmp.write_bytes(data);tmp.replace(targets[key])
    return targets
