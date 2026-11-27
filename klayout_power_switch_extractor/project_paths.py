"""Development layout paths, compatible with flat release archives."""
from pathlib import Path
def source_file(root,name):
    root=Path(root)
    for folder in (root,root/'src',root/'tests/native',root/'docs',root/'tools/maintenance',root/'tools/packaging',root/'tools/install',root/'tools/cli',root/'resources',root/'requirements'):
        p=folder/name
        if p.is_file():return p
    raise FileNotFoundError(name)
