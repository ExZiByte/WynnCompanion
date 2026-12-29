#!/usr/bin/env python3
"""Add the profession API countdown to an existing Wynn Companion installation."""
import argparse
import datetime
import os
import pathlib
import shutil
import stat
import tempfile

MARK='WYNN_SYNC_COUNTDOWN_V1'
# Use the scheduler's exact three timing gates. Leave the scheduler itself alone.
REPORT_ANCHOR="            return {'player':s.get('player',''),'enabled':bool(s.get('enabled')),"
METHOD_ANCHOR='    def profession_report(self):'
METHOD_PATCH='''    # BEGIN WYNN_SYNC_COUNTDOWN_V1
    def _next_sync_delay_ms(self):
        # Called under self.lock by profession_report. All scheduler gates are
        # included, including a restored HTTP backoff after a server restart.
        s=self._sync()
        if not s.get('player') or not s.get('enabled') or self._sync_busy:
            return None
        now=time.monotonic()
        remaining=max(0.0, self._next_attempt-now,
                      self._last_attempt+MIN_INTERVAL-now if self._last_attempt else 0.0,
                      (s.get('errorUntil',0)-time.time()*1000)/1000)
        # Round up to the next millisecond, without changing the actual schedule.
        return int(remaining*1000 + 0.999999)
    # END WYNN_SYNC_COUNTDOWN_V1

'''
REPORT_PATCH=REPORT_ANCHOR+"\n                    'nextSyncInMs':self._next_sync_delay_ms(),"

JS_PATCH=r'''// BEGIN WYNN_SYNC_COUNTDOWN_V1
(() => {
  'use strict';
  // Use existing /api/state snapshots. No additional HTTP requests, and this
  // does not modify the profession-sync or crafting-render functions.
  const area = document.querySelector('.top-actions') || document.querySelector('.topbar');
  if (!area || document.getElementById('wsc-countdown')) return;
  const node = document.createElement('span');
  node.id = 'wsc-countdown';
  node.className = 'wsc-countdown';
  node.textContent = 'API sync: Connecting…';
  node.title = 'Wynncraft profession API sync';
  area.prepend(node);
  let snapshot = null, seenAt = performance.now(), deadline = null;
  let start = seenAt;
  function format(seconds) {
    if (seconds < 60) return seconds + 's';
    const minutes = Math.floor(seconds / 60), rest = seconds % 60;
    return minutes + 'm ' + String(rest).padStart(2, '0') + 's';
  }
  function show(text, mode = '', title = 'Wynncraft profession API sync') {
    if (node.textContent !== text) node.textContent = text;
    if (node.dataset.mode !== mode) node.dataset.mode = mode;
    if (node.title !== title) node.title = title;
  }
  function update() {
    const now = performance.now();
    const incoming = typeof state !== 'undefined' ? state?.professionSync : null;
    if (incoming && incoming !== snapshot) {
      snapshot = incoming;
      seenAt = now;
      deadline = typeof incoming.nextSyncInMs === 'number' && Number.isFinite(incoming.nextSyncInMs)
        ? now + Math.max(0, incoming.nextSyncInMs) : null;
    }
    // Avoid misleading countdowns when the dashboard server is stopped or
    // polling is unavailable. Allow ordinary browser/action delays.
    if (!snapshot) {
      show(now - start > 8000 ? 'API sync: Status unavailable' : 'API sync: Connecting…', 'muted');
      return;
    }
    if (now - seenAt > 8000) {
      show('API sync: Status unavailable', 'muted');
      return;
    }
    const s = snapshot;
    const last = s.lastSuccess ? new Date(s.lastSuccess).toLocaleTimeString() : 'Never';
    const title = 'Last successful Wynncraft API read: ' + last + (s.error ? '\n' + s.error : '');
    if (s.status === 'working') { show('API sync: Syncing…', 'active', title); return; }
    if (!s.player) { show('API sync: Not connected', 'muted', title); return; }
    if (!s.enabled) { show('API sync: Paused', 'muted', title); return; }
    if (deadline === null) { show('API sync: Status unavailable', 'muted', title); return; }
    const remaining = Math.max(0, Math.ceil((deadline - now) / 1000));
    if (remaining === 0) {
      show(s.error ? 'API retry due…' : 'API sync due…', s.error ? 'retry' : 'active', title);
    } else {
      show((s.error ? 'API retry in ' : 'API sync in ') + format(remaining), s.error ? 'retry' : '', title);
    }
  }
  update();
  setInterval(update, 250);
  document.addEventListener('visibilitychange', update);
})();
// END WYNN_SYNC_COUNTDOWN_V1
'''
CSS_PATCH='''/* BEGIN WYNN_SYNC_COUNTDOWN_V1 */
.wsc-countdown{display:inline-flex;align-items:center;white-space:nowrap;font-size:12px;font-weight:650;font-variant-numeric:tabular-nums;color:var(--accent,#5dd5b1);margin-right:4px}
.wsc-countdown[data-mode="retry"]{color:var(--amber,#eebd72)}
.wsc-countdown[data-mode="muted"]{color:var(--muted,#92a2b3)}
@media(max-width:620px){.wsc-countdown{flex-basis:100%}.topbar:has(.wsc-countdown){height:auto;min-height:65px;padding-top:8px;padding-bottom:8px}}
/* END WYNN_SYNC_COUNTDOWN_V1 */
'''


def patch_python(original):
    text=original.decode('utf-8')
    newline='\r\n' if '\r\n' in text else '\n'
    anchor=METHOD_ANCHOR
    patch=METHOD_PATCH.replace('\n',newline)
    report=REPORT_PATCH.replace('\n',newline)
    starts=text.count('# BEGIN '+MARK); ends=text.count('# END '+MARK)
    if starts or ends:
        if starts==ends==1 and patch in text and report in text:
            return original
        raise ValueError('Malformed or modified countdown patch in profession_sync.py; no changes made.')
    if text.count(anchor)!=1 or text.count(REPORT_ANCHOR)!=1 or "'nextSyncInMs'" in text:
        raise ValueError('Unrecognized profession_sync.py; no changes made. Send your current file for a compatible patch.')
    text=text.replace(anchor,patch+anchor,1).replace(REPORT_ANCHOR,report,1)
    compile(text,'profession_sync.py','exec')
    return text.encode('utf-8')


def append_patch(original,payload,name):
    payload=payload.encode('utf-8')
    start=original.count(('BEGIN '+MARK).encode()); end=original.count(('END '+MARK).encode())
    if not start and not end:
        return original+b'\n\n'+payload
    if start==end==1 and payload in original:
        return original
    raise ValueError(f'Malformed or modified countdown patch in {name}; no changes made.')


def atomic_replace(target,data):
    fd,tmp=tempfile.mkstemp(prefix=target.name+'.',dir=target.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data)
        os.chmod(tmp,stat.S_IMODE(target.stat().st_mode))
        os.replace(tmp,target)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def install(root):
    root=pathlib.Path(root).expanduser().resolve()
    if not (root/'server.py').is_file():
        raise ValueError('Run from the existing Wynn Companion folder, or pass --app /path/to/wynn-companion.')
    files={'profession_sync.py':patch_python,
           'web/profession-sync.js':lambda old:append_patch(old,JS_PATCH,'profession-sync.js'),
           'web/profession-sync.css':lambda old:append_patch(old,CSS_PATCH,'profession-sync.css')}
    changes=[]
    for name,fn in files.items():
        target=root/name
        if not target.is_file():raise ValueError(f'Missing {target}. Install the profession-sync add-on first.')
        old=target.read_bytes(); new=fn(old)
        if old!=new:changes.append((name,target,old,new))
    if not changes:
        print('Sync countdown already installed.');return
    # Preserve every existing custom change and back up the three modified files.
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup=root/('.sync-countdown-backup-'+stamp)
    for name,target,old,new in changes:
        dest=backup/name;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(target,dest)
    written=[]
    try:
        for name,target,old,new in changes:
            atomic_replace(target,new);written.append((target,old))
    except OSError:
        for target,old in reversed(written):atomic_replace(target,old)
        raise
    print('Countdown installed. Backups:',backup)
    print('Restart the dashboard with bash start-navigation.sh, then refresh your browser (Ctrl+Shift+R).')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app',default='.',help='Existing dashboard folder (default: current directory)')
    args=parser.parse_args()
    try:install(args.app)
    except (ValueError,OSError,SyntaxError) as exc:raise SystemExit(str(exc))
