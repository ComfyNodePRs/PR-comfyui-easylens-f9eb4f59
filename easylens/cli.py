"""Finds and runs Snap's Easy Lens CLI. This is the only place that talks to Snap."""
import glob
import json
import os
import re
import shutil
import subprocess
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PACK = os.path.dirname(HERE)

INSTALL_HELP = (
    "Snap's Easy Lens CLI was not found. Install it once in a terminal:\n"
    "    npm install -g @snap/easylens-cli\n"
    "    easylens auth login\n"
    "then restart ComfyUI. (Or set the EASYLENS_BIN environment variable, or put the path in "
    "easylens_config.json next to this node pack.)")
LOGIN_HELP = "Easy Lens is signed out. Run `easylens auth login` once in a terminal, then run the workflow again."


class EasyLensError(RuntimeError):
    pass


def _native_beside(launcher):
    """npm installs a small Node launcher; the real program sits in a platform package next to it. Using it
    directly means ComfyUI does not need `node` on its PATH (apps started from the Dock often do not have it)."""
    real = os.path.realpath(launcher)
    if not real.endswith('.js'):
        return real
    pkg = os.path.dirname(os.path.dirname(real))            # .../@snap/easylens-cli
    scope = os.path.dirname(pkg)                             # .../@snap
    for pat in (os.path.join(scope, 'easylens-cli-*', 'easylens', 'easylens*'),
                os.path.join(pkg, 'node_modules', '@snap', 'easylens-cli-*', 'easylens', 'easylens*')):
        for cand in sorted(glob.glob(pat)):
            if os.path.isfile(cand) and os.access(cand, os.X_OK) and os.path.basename(cand).split('.')[0] == 'easylens':
                return cand
    return launcher


_BIN = None


def find_binary():
    global _BIN
    if _BIN and os.path.exists(_BIN):
        return _BIN
    cands = []
    if os.environ.get('EASYLENS_BIN'):
        cands.append(os.environ['EASYLENS_BIN'])
    cfg = os.path.join(PACK, 'easylens_config.json')
    if os.path.exists(cfg):
        try:
            p = json.load(open(cfg)).get('easylens_bin')
            if p:
                cands.append(os.path.expanduser(p))
        except Exception:
            pass
    w = shutil.which('easylens')
    if w:
        cands.append(w)
    home = os.path.expanduser('~')
    cands += [os.path.join(d, 'easylens') for d in ('/opt/homebrew/bin', '/usr/local/bin', os.path.join(home, '.npm-global', 'bin'),
                                                    os.path.join(home, '.local', 'bin'), os.path.join(home, 'node_modules', '.bin'))]
    cands += glob.glob(os.path.join(home, '.nvm', 'versions', 'node', '*', 'bin', 'easylens'))
    appdata = os.environ.get('APPDATA')
    if appdata:
        cands += [os.path.join(appdata, 'npm', 'easylens.cmd')]
    for c in cands:
        if c and os.path.exists(c):
            _BIN = _native_beside(c)
            return _BIN
    raise EasyLensError(INSTALL_HELP)


def run(*args, timeout=900, tries=3):
    """Run one CLI command with --json. A hiccup on Snap's side (HTTP 5xx) is tried again.
    Returns dict(code, json, out, err, dt, cmd)."""
    exe = find_binary()
    cmd = [exe, *[str(a) for a in args], '--json']
    r = None
    for n in range(tries):
        t = time.time()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            code, out, err = p.returncode, p.stdout.strip(), p.stderr
        except subprocess.TimeoutExpired as e:
            code, out, err = 124, (e.stdout or '') if isinstance(e.stdout, str) else '', 'timed out'
        except FileNotFoundError:
            raise EasyLensError(INSTALL_HELP)
        js = None
        if out:
            try:
                js = json.loads(out)
            except Exception:
                js = None
        r = dict(code=code, json=js, out=out, err=err, dt=time.time() - t, cmd='easylens ' + ' '.join(str(a) for a in args))
        if code == 0 or not re.search(r'HTTP 5\d\d|connection (reset|termination|failure)|temporarily', err or '', re.I):
            break
        time.sleep(2 + 3 * n)
    return r


def friendly(r):
    """A short human sentence for a failed command."""
    text = ((r.get('err') or '') + '\n' + (r.get('out') or '')).strip()
    low = text.lower()
    if r.get('code') == 3 or 'not signed in' in low or 'auth login' in low:
        return LOGIN_HELP
    if r.get('code') == 6 or ('rate' in low and 'limit' in low):
        return 'Snap asked us to slow down. Wait a minute and run again.'
    if 'safety' in low or 'policy' in low or 'moderat' in low:
        return "Snap's safety check refused this content. Try a different picture or words."
    m = re.search(r'"(?:reason|message|detail|error)":\s*"([^"]{4,300})"', text)
    if m:
        return m.group(1)
    lines = [x.strip() for x in text.splitlines() if x.strip() and not x.strip().startswith('›')]
    return (lines[-1] if lines else 'Easy Lens did not answer.')[:300]


def check_auth():
    r = run('auth', 'status', '--check', timeout=60, tries=2)
    j = r['json'] or {}
    if r['code'] != 0 or not j.get('signed_in', True) or (j.get('checks') or {}).get('session') is False:
        raise EasyLensError(LOGIN_HELP)
    return True
