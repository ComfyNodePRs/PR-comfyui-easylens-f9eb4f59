"""Builds, renders and pushes lenses through the Easy Lens CLI, and remembers what it already did.

One Easy Lens conversation builds one lens at a time (two builds started together in one conversation hang),
so separate recipes get independent editor conversations. Up to four variations build in parallel.
"""
import concurrent.futures as cf
import hashlib
import json
import os
import re
import threading
import time

from . import cli, recipe

POOL = 4


class BuildStuck(cli.EasyLensError):
    """Snap accepted the build but it never finished: that conversation is stuck."""


class Engine:
    def __init__(self, state_dir):
        self.dir = state_dir
        self.files_dir = os.path.join(state_dir, 'files')
        self.renders_dir = os.path.join(state_dir, 'renders')
        self.jobs_dir = os.path.join(state_dir, 'recipes')
        for d in (self.files_dir, self.renders_dir, self.jobs_dir):
            os.makedirs(d, exist_ok=True)
        self.mu = threading.RLock()
        self.cond = threading.Condition(self.mu)
        self.busy = set()
        self.convs = self._load('conversations.json', [])
        self.uploads = self._load('uploads.json', {})        # conversation -> {our file: Snap's name}
        self.last_build = self._load('last_build.json', {})  # conversation -> recipe hash of its newest build
        self.builds = self._load('builds.json', {})          # recipe hash -> {checkpoint, conv, title, url}
        self.renders = self._load('renders.json', {})        # recipe hash + person -> mp4 file
        self.checked = 0.0

    # ------------------------------------------------------------------ small helpers
    def _load(self, name, default):
        try:
            return json.load(open(os.path.join(self.dir, name)))
        except Exception:
            return default

    def _save(self, name, obj):
        p = os.path.join(self.dir, name)
        json.dump(obj, open(p + '.tmp', 'w'), indent=1)
        os.replace(p + '.tmp', p)

    def ensure_ready(self):
        if time.time() - self.checked > 600:
            cli.find_binary()
            cli.check_auth()
            self.checked = time.time()

    def store(self, data, ext):
        """Keep one of the user's files under a name made from its content. Returns that name."""
        name = hashlib.sha1(data).hexdigest()[:16] + '.' + ext.lstrip('.')
        p = os.path.join(self.files_dir, name)
        if not os.path.exists(p):
            with open(p, 'wb') as f:
                f.write(data)
        return name

    def path(self, name):
        return os.path.join(self.files_dir, name)

    def _take(self, prefer=None):
        # Easy Lens editor URLs identify conversations, not checkpoints.
        # Keep completed recipes independent even for serial, single-Lens builds.
        with self.cond:
            while len(self.busy) >= POOL or (prefer and prefer in self.busy):
                self.cond.wait()
            if prefer and prefer in self.convs:
                got = prefer
            else:
                # Earlier releases reserved several conversations in advance.
                used = set(self.last_build) | {b['conv'] for b in self.builds.values()}
                got = next((c for c in self.convs if c not in used and c not in self.busy), None)
                if not got:
                    r = cli.run('conversation', 'new', timeout=120)
                    got = (r['json'] or {}).get('conversation_id') or (r['json'] or {}).get('id')
                    if not got:
                        raise cli.EasyLensError(cli.friendly(r))
                    self.convs.append(got)
                    self._save('conversations.json', self.convs)
            self.busy.add(got)
            return got

    def _retire(self, conv):
        """Drop a conversation that stopped finishing builds; the pool makes a new one when needed."""
        with self.cond:
            self.busy.discard(conv)
            if conv in self.convs:
                self.convs.remove(conv)
                self._save('conversations.json', self.convs)
            retired = self._load('retired.json', [])
            self._save('retired.json', retired + [conv])
            self.cond.notify_all()

    def _give(self, conv):
        with self.cond:
            self.busy.discard(conv)
            self.cond.notify_all()

    # ------------------------------------------------------------------ build + render
    def _upload_one(self, conv, f, timeout=180):
        try:
            r = cli.run('upload', self.path(f), '--name', f, '--conversation', conv, timeout=timeout)
        except Exception as e:                      # a hung upload must not hold the whole lens up
            return None, dict(json=None, out='', err='upload did not finish: %s' % e, code=1)
        return (r['json'] or {}).get('filename'), r

    def _upload_all(self, conv, files, log):
        names = {f: self.uploads.get(conv, {}).get(f) for f in files}
        todo = [f for f in files if not names[f]]
        if todo:
            log('Sending %d file%s to Snap' % (len(todo), '' if len(todo) == 1 else 's'), 'easylens upload … --conversation …')
            with cf.ThreadPoolExecutor(max_workers=1) as ex:
                got = list(ex.map(lambda f: self._upload_one(conv, f, 45), todo))   # normally 3-8 s each; one can hang when sent together
            for f, (name, r) in zip(todo, got):
                if not name:               # two uploads can trip over each other: try that one again on its own
                    name, r = self._upload_one(conv, f)
                if not name:
                    raise cli.EasyLensError(cli.friendly(r))
                names[f] = name
            with self.mu:
                self.uploads.setdefault(conv, {}).update({f: names[f] for f in todo})
                self._save('uploads.json', self.uploads)
        return names

    def _build_in(self, conv, lens, name, variant, rhash, log):
        c0 = recipe.compose(lens, name, variant)
        names = self._upload_all(conv, c0['files'], log)
        c = recipe.compose(lens, name, variant, names)
        rp = os.path.join(self.jobs_dir, rhash + '.json')
        json.dump(c['recipe'], open(rp, 'w'), indent=1)
        ai = len(c['recipe']['asset_providers'])
        log("Snap's AI is making %d piece%s" % (ai, '' if ai == 1 else 's') if ai else 'Snap is building the lens', 'easylens lens build recipe.json --watch')
        wait = 150 + 200 * ai          # plain builds take 10-20 s, AI pieces up to a minute each
        r = cli.run('lens', 'build', rp, '--watch', '--interval', '1', '--wait-timeout', str(wait), '--conversation', conv, timeout=wait + 60, tries=2)
        j = r['json'] or {}
        lens_state = (j.get('asset_statuses') or {}).get('lens') or {}
        if r['code'] != 0 or lens_state.get('status') != 'SUCCESS' or not j.get('checkpoint_id'):
            if lens_state.get('status') not in ('ERROR', 'FAILED') and (r['code'] in (5, 124) or 'timed out' in (r['err'] or '').lower() or 'timeout' in (r['err'] or '').lower()):
                raise BuildStuck('Snap did not finish the build in %d s.' % wait)
            raise cli.EasyLensError(lens_state.get('reason') or cli.friendly(r))
        with self.mu:
            self.builds[rhash] = dict(checkpoint=j['checkpoint_id'], conv=conv, title=c['title'], url=j.get('ui_url'), build_s=round(r['dt'], 1))
            self.last_build[conv] = rhash
            self._save('builds.json', self.builds)
            self._save('last_build.json', self.last_build)
        return j['checkpoint_id']

    def build_one(self, lens, name='', variant=0, person='auto', preview=True, log=None):
        log = log or (lambda *a: None)
        t0 = time.time()
        c = recipe.compose(lens, name, variant)
        clip = c['clip'] if person in (None, '', 'auto') else person
        rhash = recipe.recipe_hash(c['recipe'])
        vkey = rhash + ':' + clip
        out = dict(rhash=rhash, title=c['title'], clip=clip, lens=lens, name=name, variant=variant, recipe=c['recipe'], cached=False)
        with self.mu:
            b = self.builds.get(rhash)
            # Refresh old cache entries whose editor link now points at a different recipe.
            if b and self.last_build.get(b['conv']) != rhash:
                b = None
            v = self.renders.get(vkey)
        if b and (not preview or (v and os.path.exists(os.path.join(self.renders_dir, v)))):
            out.update(checkpoint=b['checkpoint'], conv=b['conv'], url=b.get('url'), cached=True,
                       video=os.path.join(self.renders_dir, v) if (preview and v) else None, seconds=0.0)
            log('Already built: reusing it', '')
            return out
        conv = self._take(b['conv'] if b else None)
        try:
            if b:
                ckpt = b['checkpoint']
            else:
                try:
                    ckpt = self._build_in(conv, lens, name, variant, rhash, log)
                except BuildStuck:
                    log('That builder got stuck: switching to a fresh one', '')
                    self._retire(conv)
                    conv = self._take()
                    ckpt = self._build_in(conv, lens, name, variant, rhash, log)
            video = None
            if preview:
                fn = '%s_%s.mp4' % (rhash, re.sub(r'[^a-z0-9]+', '-', clip)[:40])
                for attempt in (1, 2):
                    log('Trying it on a real face', 'easylens lens render %s… --video %s' % (ckpt[:8], clip))
                    r = cli.run('lens', 'render', ckpt, '-o', os.path.join(self.renders_dir, fn), '--video', clip, timeout=900)
                    if r['code'] == 0 and os.path.exists(os.path.join(self.renders_dir, fn)):
                        break
                    if attempt == 1 and b:     # an old checkpoint may be gone: build again, once
                        ckpt = self._build_in(conv, lens, name, variant, rhash, log)
                        b = None
                        continue
                    raise cli.EasyLensError('The lens was built, but Snap could not render a preview of it (%s). '
                                            'Turn off "preview" to skip the preview, or try another person.' % cli.friendly(r))
                with self.mu:
                    self.renders[vkey] = fn
                    self._save('renders.json', self.renders)
                video = os.path.join(self.renders_dir, fn)
            with self.mu:
                bb = self.builds[rhash]
            out.update(checkpoint=ckpt, conv=bb['conv'], url=bb.get('url'), video=video, seconds=round(time.time() - t0, 1))
            return out
        finally:
            self._give(conv)

    def build_all(self, lens, name='', person='auto', preview=True, max_variations=4, log=None):
        self.ensure_ready()
        n = max(1, min(int(max_variations), recipe.count_variations(lens), 8))
        if n == 1:
            return [self.build_one(lens, name, 0, person, preview, log)]
        with cf.ThreadPoolExecutor(max_workers=min(n, POOL)) as ex:
            futs = [ex.submit(self.build_one, lens, ('%s %d' % (name, i + 1)).strip() if name else '', i, person, preview,
                              (lambda text, cmd='', i=i: (log or (lambda *a: None))('Variation %d: %s' % (i + 1, text), cmd))) for i in range(n)]
            return [f.result() for f in futs]

    # ------------------------------------------------------------------ trained live face effects
    # Snap's "Face Enhanced ML Effect": words (and a reference picture) -> before/after previews in under a minute;
    # after the user approves, Snap trains a real-time model for about two hours and assembles a lens from it.
    EFFECT = 'Face Enhanced ML Effect'

    def effect_preview(self, text, image_name=None, log=None):
        log = log or (lambda *a: None)
        self.ensure_ready()
        key = hashlib.sha1((text + '|' + (image_name or '')).encode()).hexdigest()[:16]
        effects = self._load('effects.json', {})
        e = effects.get(key)
        pdir = os.path.join(self.dir, 'effects', key)
        if not (e and e.get('gen') and os.path.isdir(pdir) and os.listdir(pdir)):
            r = cli.run('conversation', 'new', timeout=120)
            conv = (r['json'] or {}).get('conversation_id')
            if not conv:
                raise cli.EasyLensError(cli.friendly(r))
            params = {'text_prompt': text[:399]}
            if image_name:
                log('Sending your reference picture to Snap', 'easylens upload … --conversation …')
                name, r = self._upload_one(conv, image_name)
                if not name:
                    raise cli.EasyLensError(cli.friendly(r))
                params['image_prompts'] = name
            pf = os.path.join(self.jobs_dir, 'effect_%s.json' % key)
            json.dump(params, open(pf, 'w'))
            log("Snap's AI is imagining the effect on four faces", 'easylens generation preview --generator "%s" --watch' % self.EFFECT)
            r = cli.run('generation', 'preview', '--conversation', conv, '--generator', self.EFFECT, '--parameters', pf, '--watch',
                        '--wait-timeout', '600', timeout=660, tries=1)
            j = r['json'] or {}
            if r['code'] != 0 or j.get('stage') != 'PREVIEW_READY' or not j.get('generation_id'):
                raise cli.EasyLensError(j.get('failure_reason') or cli.friendly(r))
            os.makedirs(pdir, exist_ok=True)
            cli.run('generation', 'previews', conv, '--generation-id', j['generation_id'], '--dir', pdir, timeout=300)
            e = dict(conv=conv, gen=j['generation_id'], text=text, url=j.get('ui_url'), trained=False)
            with self.mu:
                effects = self._load('effects.json', {})
                effects[key] = e
                self._save('effects.json', effects)
        pairs = []
        for f in sorted(os.listdir(pdir)):
            if f.endswith('-before.webp') and os.path.exists(os.path.join(pdir, f.replace('-before', '-after'))):
                pairs.append((os.path.join(pdir, f), os.path.join(pdir, f.replace('-before', '-after'))))
        return dict(key=key, pairs=pairs, **e)

    def effect_status(self, effect):
        r = cli.run('generation', 'status', effect['conv'], '--generation-id', effect['gen'], timeout=120)
        j = r['json'] or {}
        if r['code'] != 0:
            raise cli.EasyLensError(cli.friendly(r))
        return j

    def effect_train(self, effect, log=None):
        """Approve training. Safe to call again: a training that already started is not started twice."""
        log = log or (lambda *a: None)
        self.ensure_ready()
        st = self.effect_status(effect)
        if 'StartImmersiveTraining' not in (st.get('allowed_actions') or []):
            return st
        log('Asking Snap to train the live effect (about 2 hours)', 'easylens generation train … --generation-id …')
        r = cli.run('generation', 'train', effect['conv'], '--generation-id', effect['gen'], timeout=300, tries=1)
        if r['code'] != 0:
            raise cli.EasyLensError(cli.friendly(r))
        with self.mu:
            effects = self._load('effects.json', {})
            if effect['key'] in effects:
                effects[effect['key']].update(trained=True, trained_at=time.time())
                self._save('effects.json', effects)
        return r['json'] or self.effect_status(effect)

    def effect_lens(self, effect, person=None, preview=True, log=None):
        """The finished lens of a trained effect, or None with the current stage while Snap is still training."""
        log = log or (lambda *a: None)
        self.ensure_ready()
        st = self.effect_status(effect)
        ckpt = st.get('checkpoint_id')
        if not ckpt:
            return None, st
        video = None
        if preview:
            clip = person if person not in (None, '', 'auto') else recipe.DEFAULT_CLIP
            fn = 'effect_%s_%s.mp4' % (effect['key'], re.sub(r'[^a-z0-9]+', '-', clip)[:40])
            if not os.path.exists(os.path.join(self.renders_dir, fn)):
                log('Trying the trained effect on a real face', 'easylens lens render %s… --video %s' % (ckpt[:8], clip))
                r = cli.run('lens', 'render', ckpt, '-o', os.path.join(self.renders_dir, fn), '--video', clip, timeout=900)
                if r['code'] != 0:
                    raise cli.EasyLensError(cli.friendly(r))
            video = os.path.join(self.renders_dir, fn)
        title = 'Live face effect'
        return dict(rhash='effect-' + effect['key'], title=title, checkpoint=ckpt, conv=effect['conv'], url=effect.get('url'), video=video,
                    direct=True, cached=False, seconds=0.0), st

    # ------------------------------------------------------------------ send to phone
    def push(self, built, log=None):
        log = log or (lambda *a: None)
        self.ensure_ready()
        if built.get('direct'):       # a lens Snap assembled itself (a trained effect): push its conversation as it is
            log('Sending the lens to your Snapchat', 'easylens lens push --conversation …')
            r = cli.run('lens', 'push', '--conversation', built['conv'], timeout=1200)
            if r['code'] != 0 or (r['json'] or {}).get('success') is False:
                raise cli.EasyLensError(cli.friendly(r))
            return round(r['dt'], 1)
        rhash = built['rhash']
        with self.mu:
            b = self.builds.get(rhash)
        current = b and self.last_build.get(b['conv']) == rhash and b['conv'] in self.convs
        conv = self._take(b['conv'] if current else None)
        try:
            if not current or self.last_build.get(conv) != rhash:   # that conversation built something else since: build this one again
                self._build_in(conv, built['lens'], built.get('name', ''), built.get('variant', 0), rhash, log)
            log('Sending the lens to your Snapchat', 'easylens lens push --conversation …')
            r = cli.run('lens', 'push', '--conversation', conv, timeout=1200)
            if r['code'] != 0 or (r['json'] or {}).get('success') is False:
                raise cli.EasyLensError(cli.friendly(r))
            return round(r['dt'], 1)
        finally:
            self._give(conv)
