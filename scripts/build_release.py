#!/usr/bin/env python3
"""Create the precisely named ZIP + SHA-256 files consumed by the launcher."""
import argparse
import hashlib
from pathlib import Path
import re
import stat
import zipfile

ROOT=Path(__file__).resolve().parents[1]
REQUIRED=('VERSION','completion_tracker.py','server.py','profession_sync.py','navigation_sync.py',
          'account_sync.py','crafting_plan.py','ingredient_substitutions.py','profile_header.py','profile_media.py','stack_tooltips.py','web/index.html',
          'web/app.js','event_alerts.py','ingredient_catalog.py','material_catalog.py','web/material-finder.js','web/ingredient-optimizer.js','web/ingredient-optimizer.css','web/ingredient-finder.js','web/ingredient-finder.css','account_overview.py','web/account-overview.js','web/account-overview.css','web/completion-tracker.js','data/plan.json','data/full-cart.json','data/cart-1-103.json')
SKIP={'wynn_update.py','install-sync-countdown.py','market_tracker.py'}


def build(root, output, tag):
    version=(root/'VERSION').read_text().strip()
    if not re.fullmatch(r'v(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})',tag) or tag != 'v'+version:
        raise SystemExit(f'Tag {tag!r} must match VERSION (v{version}).')
    files=[root/f for f in ('VERSION','README.md')]
    files += [p for p in root.glob('*.py') if p.name not in SKIP and not p.name.startswith('test_')]
    files += list(root.glob('*.example.json'))
    for directory in ('web','data','modules'):
        if (root/directory).exists():
            files += [p for p in (root/directory).rglob('*') if p.is_file()
                      and not any(x.startswith('.') or x=='__pycache__' for x in p.relative_to(root).parts)
                      and p.suffix not in ('.pyc','.pyo') and p.name not in ('market-tracker.js','market-tracker.css')]
    paths={p.relative_to(root).as_posix():p for p in files}
    if not set(REQUIRED) <= paths.keys():
        raise SystemExit('Missing required dashboard files.')
    # Refuse symlinks and never include local state/credential files.
    for rel,p in paths.items():
        if not p.is_file() or p.is_symlink() or any(parent.is_symlink() for parent in p.parents if parent!=root and root in parent.parents):
            raise SystemExit(f'Invalid release file: {rel}')
        if p.name in ('state.json','background-media.json','stack-sizes.json','repository.json','github-token','api-token.json','wynnventory-key.json','quest-catalog-cache.json','launch-options.json') or p.name.endswith('-account-storage.json') or p.suffix in ('.pem','.key'):
            raise SystemExit(f'Local config or credential file not permitted: {rel}')
    output.mkdir(parents=True,exist_ok=True)
    name = f'wynn-companion-dashboard-{tag}.zip'
    target = output/name
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for rel,p in sorted(paths.items()):
            entry=zipfile.ZipInfo(rel,(2020,1,1,0,0,0))
            entry.compress_type=zipfile.ZIP_DEFLATED
            entry.external_attr=(stat.S_IFREG|0o644)<<16
            z.writestr(entry,p.read_bytes())
    checksum=hashlib.sha256(target.read_bytes()).hexdigest()
    (output/(name+'.sha256')).write_text(f'{checksum}  {name}\n',encoding='ascii')
    bootstrap = output/'wynn-companion-updater.zip'
    with zipfile.ZipFile(bootstrap,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for rel in ('run-wynn.sh','wynn_update.py','UPDATER-README.md'):
            p=root/rel
            if not p.is_file() or p.is_symlink():
                raise SystemExit(f'Missing or invalid bootstrap file: {rel}')
            z.write(p,rel)
    print(f'Built {target} ({target.stat().st_size:,} bytes) and {bootstrap.name}')
    return target


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--tag',required=True)
    parser.add_argument('--out',type=Path,default=ROOT/'dist')
    args=parser.parse_args()
    build(ROOT,args.out,args.tag)
