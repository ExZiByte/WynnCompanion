#!/usr/bin/env python3
"""Add refresh-safe stack popups to the existing profile dashboard; no game/API changes."""
from __future__ import annotations
import json
import pathlib
import os
import re
from urllib.parse import urlsplit

import profession_sync as ps
import profile_header as ph

ROOT = pathlib.Path(__file__).resolve().parent
CONFIG = pathlib.Path(os.environ.get('WYNN_COMPANION_CONFIG_DIR',str(ROOT))) / 'stack-sizes.json'
TYPES = ('MATERIAL', 'INGREDIENT')
KEY = re.compile(r'(?:MATERIAL:[1-3]|INGREDIENT:0):[a-z0-9_]+\Z')

def valid_count(n):
    return type(n) is int and 1 <= n <= 99

def config(path=CONFIG):
    defaults = {'default': 64, 'types': {}, 'items': {}}
    try:
        if not path.is_file() or path.stat().st_size > 64_000:
            return defaults
        doc = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(doc, dict):
            return defaults
        if valid_count(doc.get('default')):
            defaults['default'] = doc['default']
        for bucket, check in [('types', lambda k: k in TYPES), ('items', lambda k: bool(KEY.fullmatch(k)))]:
            entries = doc.get(bucket)
            if isinstance(entries, dict):
                defaults[bucket] = {k: v for k, v in list(entries.items())[:5000] if check(k) and valid_count(v)}
    except (OSError, ValueError, TypeError):
        pass
    return defaults

# Use a separate, self-contained asset, rather than relying on native title
# attributes or rewriting item rows. The optional account hook shares the
# report already fetched by the Account plan; it performs no new requests.
ACCOUNT_ANCHOR = b"  function accept(r,force=false) {"
ACCOUNT_HOOK = ACCOUNT_ANCHOR + b"\n    window.WynnStackTooltip?.setAccountReport(r);"
INJECTION = b'<link rel="stylesheet" href="/stack-tooltip.css"><script src="/stack-tooltip.js" defer></script>'

class StackHandler(ph.ProfileHandler):
    def send_bytes(self, body, content_type, code=200):
        route = urlsplit(self.path).path
        if code == 200:
            if route in ('/', '/index.html') and content_type.startswith('text/html'):
                body = body.replace(b'</head>', INJECTION+b'</head>', 1) if b'</head>' in body else INJECTION+body
            elif route == '/account-sync.js' and body.count(ACCOUNT_ANCHOR) == 1:
                body = body.replace(ACCOUNT_ANCHOR, ACCOUNT_HOOK, 1)
        return super().send_bytes(body, content_type, code)

    def do_GET(self):
        route = urlsplit(self.path).path
        if route not in ('/stack-tooltip.js', '/stack-tooltip.css'):
            return super().do_GET()
        if not self.allowed():
            return self.send_json({'error':'Local access only'}, 403)
        try:
            body = (ROOT / 'web' / route.lstrip('/')).read_bytes()
            if route.endswith('.js'):
                body = b'window.WynnStackSizes = '+json.dumps(config(),ensure_ascii=True).encode('ascii')+b';\n'+body
            return self.send_bytes(body, 'text/javascript; charset=utf-8' if route.endswith('.js') else 'text/css; charset=utf-8')
        except OSError:
            return self.send_json({'error':'Stack tooltip asset unavailable'},404)

if __name__ == '__main__':
    ps.SyncedDashboard = ph.ProfileDashboard
    ps.SyncedHandler = StackHandler
    ps.main()
