#!/usr/bin/env python3
"""Read-only character completion view, sharing the existing fullResult sync."""
from __future__ import annotations

import copy
import json
import pathlib
import threading
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

import profession_sync as ps
import profile_header as ph
import stack_tooltips as stacks

ROOT = pathlib.Path(__file__).resolve().parent
QUEST_URL = 'https://api.wynncraft.com/v3/map/quests'
COUNTERS = ('contentCompletion', 'discoveries', 'caves', 'worldEvents', 'lootruns')
BLOCKS = ('dungeons', 'raids', 'timeTrials')
DETAIL_RESTRICTIONS = ('characterDataAccess', 'characterListAccess')
_capture = threading.local()
_base_normalize = ps.normalize_profile


def count(value):
    return value if type(value) is int and 0 <= value <= 2**53-1 else None


def mapping(value):
    return value if isinstance(value, dict) else {}


def restricted(raw, keys=DETAIL_RESTRICTIONS):
    rules = mapping(raw.get('restrictions'))
    return any(rules.get(key) is True for key in keys)


def removed_fields(raw):
    fields = raw.get('removedStat')
    return {x.casefold() for x in fields if isinstance(x, str)} if isinstance(fields, list) else set()


def names(value):
    if not isinstance(value, list):
        return None
    # Malformed entries must not silently turn into a smaller completion count.
    if any(not isinstance(x, str) or not x.strip() for x in value):
        return None
    return sorted(set(value), key=str.casefold)


def record_block(value, trials=False):
    if not isinstance(value, dict):
        return None
    records = None
    if isinstance(value.get('list'), dict):
        records = []
        for title, v in value['list'].items():
            if not isinstance(title, str) or not title.strip():
                records=None;break
            if trials:
                if not isinstance(v, dict):records=None;break
                records.append({'name': title, 'medals': count(v.get('medals')),
                                'bestTime': count(v.get('bestTime'))})
            else:
                n = count(v)
                if n is None:records=None;break
                records.append({'name': title, 'count': n})
        if records is not None:records.sort(key=lambda x: x['name'].casefold())
    return {'total': count(value.get('total')), 'list': records}


def normalize_completion(raw, normalized):
    """Use documented fields only; missing/null/restricted != zero."""
    result = {}
    top_hidden = restricted(raw)
    for rawid, source in mapping(raw.get('characters')).items():
        cid = ps.optional_uuid(rawid)
        if cid not in normalized['characters'] or not isinstance(source, dict):
            continue
        ch = normalized['characters'][cid]
        hidden = top_hidden or restricted(source)
        removed = removed_fields(source)
        def field(key):
            return None if hidden or key.casefold() in removed else source.get(key)
        result[cid] = {
            **{k: ch[k] for k in ('uuid', 'type', 'reskin', 'nickname', 'combatLevel')},
            'restricted': hidden,
            'quests': names(field('quests')),
            **{k: count(field(k)) for k in COUNTERS},
            **{k: record_block(field(k), k == 'timeTrials') for k in BLOCKS},
        }
    return result


def capture_normalize(raw):
    normalized = _base_normalize(raw)
    if getattr(_capture, 'active', False):
        try:
            _capture.snapshot = normalize_completion(raw, normalized)
        except Exception:
            # A new/unknown completion schema must not break crafting sync.
            _capture.snapshot = None
    return normalized


def install_capture():
    ps.normalize_profile = capture_normalize


def fetch_quest_total():
    """Shared map metadata, never send a player identifier."""
    req = Request(QUEST_URL, headers={'Accept':'application/json',
                  'User-Agent':'WynnCompanion-Completion/0.3.0'})
    with build_opener(ps.NoRedirect()).open(req, timeout=8) as response:
        raw = response.read(16001)
        if len(raw) > 16000:
            raise ValueError('Quest count response too large')
    value = count(mapping(json.loads(raw)).get('quests'))
    if not value:
        raise ValueError('Quest count unavailable')
    return value


class CompletionDashboard(ph.ProfileDashboard):
    def __init__(self, path):
        super().__init__(path)
        install_capture()
        self._completion_chars = {}
        self._completion_generation = -1
        self._completion_checked = 0
        self._completion_version = 0
        self._quest_total = None
        self._quest_due = 0
        self._quest_checked = 0
        self._quest_busy = False
        self._quest_fetch = fetch_quest_total

    def _query(self, generation, player):
        _capture.active = True
        _capture.snapshot = None
        try:
            super()._query(generation, player)
            snapshot = _capture.snapshot
            with self.lock:
                s = self._sync()
                if generation != self._sync_generation or s.get('player') != player:
                    return
                if not s.get('error'):
                    self._completion_chars = snapshot or {}
                    self._completion_generation = generation
                    self._completion_checked = s.get('lastSuccess', 0) if snapshot is not None else 0
                else:
                    # Don't retain previously public data after a denied/failed read.
                    self._completion_chars = {}
                    self._completion_checked = 0
                self._completion_version += 1
        finally:
            _capture.active = False
            _capture.snapshot = None

    def _quest_query(self):
        try:
            total = self._quest_fetch()
        except Exception:
            total = None
        with self.lock:
            self._quest_busy = False
            if total is not None:
                self._quest_total = total
                self._quest_checked = time.monotonic()
            # Keep a known count if refresh fails; wait an hour before retry.
            self._quest_due = time.monotonic() + 3600
            self._completion_version += 1

    def _need_quest_total(self):
        if not self._quest_busy and time.monotonic() >= self._quest_due:
            self._quest_busy = True
            threading.Thread(target=self._quest_query, daemon=True,
                             name='Wynncraft quest count').start()

    def _completion_status(self):
        s = self._sync()
        current = self._completion_generation == self._sync_generation
        available = current and bool(self._completion_checked) and not s.get('error')
        status = ('disconnected' if not s.get('player') else 'error' if s.get('error') else
                  'paused' if not s.get('enabled') else 'ready' if available else
                  'waiting')
        return {'version': self._completion_version, 'generation': self._sync_generation,
                'player': s.get('player', ''), 'status': status, 'available': available,
                'checked': self._completion_checked if available else 0,
                'error': s.get('error', '')}

    def report(self):
        with self.lock:
            result = super().report()
            # Tiny marker on the existing local state poll; full records only
            # requested when the completion screen is open and these change.
            result['completionTracker'] = self._completion_status()
            return result

    def completion_report(self):
        with self.lock:
            status = self._completion_status()
            s = self._sync()
            profile = mapping(s.get('profile'))
            if status['available']:
                self._need_quest_total()
            return {**status, 'username': profile.get('username', ''),
                    'activeCharacter': profile.get('activeCharacter', ''),
                    'selectedCharacter': s.get('selectedCharacter', ''),
                    'questTotal': self._quest_total,
                    'questTotalStale': bool(self._quest_total and time.monotonic() - self._quest_checked >= 3600),
                    'characters': copy.deepcopy(list(self._completion_chars.values())) if status['available'] else []}


INJECTION = b'<link rel="stylesheet" href="/completion-tracker.css"><script src="/completion-tracker.js" defer></script>'


class CompletionHandler(stacks.StackHandler):
    def send_bytes(self, body, content_type, code=200):
        if code == 200 and content_type.startswith('text/html') and urlsplit(self.path).path in ('/', '/index.html'):
            body = body.replace(b'</head>', INJECTION+b'</head>', 1) if b'</head>' in body else INJECTION+body
        return super().send_bytes(body, content_type, code)

    def do_GET(self):
        route = urlsplit(self.path).path
        if route not in ('/api/completion', '/completion-tracker.js', '/completion-tracker.css'):
            return super().do_GET()
        if not self.allowed():
            return self.send_json({'error':'Local access only'}, 403)
        if route == '/api/completion':
            return self.send_json(self.server.dashboard.completion_report())
        try:
            return self.send_bytes((ROOT/'web'/route.lstrip('/')).read_bytes(),
                                   'text/javascript; charset=utf-8' if route.endswith('.js') else 'text/css; charset=utf-8')
        except OSError:
            return self.send_json({'error':'Completion asset unavailable'},404)

    def log_message(self, fmt, *args):
        if self.path.startswith('/api/completion'):
            return
        return super().log_message(fmt, *args)


if __name__ == '__main__':
    from dashboard_features import extend
    from market_tracker import extend as extend_market
    ps.SyncedDashboard, ps.SyncedHandler = extend_market(*extend(CompletionDashboard, CompletionHandler))
    version_file = ROOT/'VERSION'
    release_version = version_file.read_text().strip() if version_file.is_file() else '0.3.0'
    print(f'Wynn Companion {release_version}: Character Completion Tracker', flush=True)
    ps.main()
