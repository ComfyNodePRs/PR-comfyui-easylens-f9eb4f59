"""Turns the parts collected by the nodes into an Easy Lens recipe (the JSON `easylens lens build` accepts).

A lens travelling through the graph is a plain dict:  {"parts": [part, ...]}
A part is:  {"label", "blocks": [{"key", "name", "inputs", "rank"?}], "when", "play", "needs", "code"}
Inside "inputs" two kinds of placeholder are resolved at build time:
  {"$file": ["a1b2.png", ...], "type": "texture"}       one of the user's own files (a list = variations)
  {"$gen": {"name": "Sprite 2D", "params": {...}, "idx": 0}}   an asset made by one of Snap's generators;
      a param value may be {"$upload": ["a1b2.jpg", ...]} for generators that start from the user's picture.
"""
import copy
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
LAYERS = json.load(open(os.path.join(HERE, 'layers.json')))
# back -> front; backdrops are 1 and Snap's "User Portrait" helper sits at 1.5 so the person stays in front of them
LAYER_RANK = {'2D Pre Background': 0, '2D Background': 2, '3D Background': 2, '3D Face': 3, '3D Foreground': 4, '2D Foreground': 5,
              '2D Foreground Sprites': 6, 'Post Effect': 7, '3D UI': 8, '2D UI': 8, '2D Full Screen UI': 9}

WHENS = {  # id: (label, helper block, start event, end events or None, preview person who does it)
    'always': ('Always', None, None, None, None),
    'mouth': ('Mouth opens', 'faces', 'onMouthOpened', ['onMouthClosed'], 'man-rust-henley-brick-alley'),
    'smile': ('Smile', 'faces', 'onSmileStarted', ['onSmileFinished'], 'man-long-hair-playful-faces'),
    'brows': ('Brows go up', 'faces', 'onBrowsRaised', ['onBrowsNormal', 'onBrowsLowered'], 'man-patterned-shirt-surprised'),
    'kiss': ('Kiss', 'faces', 'onKissStarted', ['onKissFinished'], 'woman-red-top-kissy-face'),
    'tap': ('Tap the screen', 'touch', 'onTap', None, None),
    'shake': ('Shake the phone', 'gyro', 'onShake', None, None),
}
WHEN_LABELS = [v[0] for v in WHENS.values()]
WHEN_BY_LABEL = {v[0]: k for k, v in WHENS.items()}
DEFAULT_CLIP = 'man-checkered-shirt-white-wall'      # Snap renders these clips at 720x1280 (some others come back 360x640)
PEOPLE = ['man-checkered-shirt-white-wall', 'man-rust-henley-brick-alley', 'man-orange-jacket-skate-park', 'man-maroon-top-fence',
          'man-pink-polo-hallway', 'man-teal-shirt-stone-arcade', 'man-mint-tshirt-string-lights', 'man-black-cap-garden',
          'man-long-hair-playful-faces', 'man-patterned-shirt-surprised', 'man-curly-hair-beach', 'man-turban-denim-jacket',
          'woman-black-headscarf', 'man-beard-plaid-kitchen', 'man-braids-park', 'teen-tousled-hair-street',
          'woman-red-top-expressions', 'woman-yellow-sweater-poses', 'man-white-windbreaker', 'person-green-hair-kitchen']


def N(x):
    return {"type": "number", "value": x}


def S(x):
    return {"type": "string", "value": x}


def B(x):
    return {"type": "bool", "value": bool(x)}


def V2(x, y):
    return {"type": "vec2", "value": [x, y]}


def V3(x, y, z):
    return {"type": "vec3", "value": [x, y, z]}


def C4(rgb, a=1.0):
    return {"type": "color", "value": [round(float(c), 3) for c in rgb] + [a]}


def FILE(names, typ):
    return {"$file": list(names), "type": typ}


def GEN(name, idx=0, **params):
    return {"$gen": {"name": name, "params": params, "idx": idx}}


def UPLOAD(names):
    return {"$upload": list(names)}


def new_lens(lens=None):
    return {"parts": list((lens or {}).get('parts', []))}


def add_part(lens, label, blocks, when='always', play=False, needs=(), code=()):
    """Returns a NEW lens with one more part (graph values must not be changed in place)."""
    out = new_lens(lens)
    out['parts'].append(dict(label=label, blocks=copy.deepcopy(blocks), when=when if when in WHENS else 'always', play=bool(play),
                             needs=list(needs), code=list(code)))
    return out


def count_variations(lens):
    n = 1

    def walk(o):
        nonlocal n
        if isinstance(o, dict):
            for k in ('$file', '$upload'):
                if k in o and isinstance(o[k], list):
                    n = max(n, len(o[k]))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(lens.get('parts', []))
    return n


def _pick(names, variant):
    return names[min(variant, len(names) - 1)]


def compose(lens, name='', variant=0, upload_names=None):
    """Returns dict(recipe, files, clip, title). `files` are the user's files this variation needs uploaded;
    `upload_names` maps them to the names Snap gave them in the conversation being built."""
    upload_names = upload_names or {}
    files, providers, blocks, order, trig, helpers, code = [], {}, {}, [], [], set(), []
    counts = {}

    def need(f):
        if f not in files:
            files.append(f)
        return upload_names.get(f, f)

    def resolve(v):
        if isinstance(v, dict) and '$file' in v:
            return {"type": "user_provided_asset", "value": {"id": need(_pick(v['$file'], variant)), "type": v.get('type', 'texture')}}
        if isinstance(v, dict) and '$gen' in v:
            g = v['$gen']
            params = {k: (need(_pick(x['$upload'], variant)) if isinstance(x, dict) and '$upload' in x else x) for k, x in g['params'].items()}
            stable = {k: (_pick(x['$upload'], variant) if isinstance(x, dict) and '$upload' in x else x) for k, x in g['params'].items()}
            pid = 'g' + hashlib.sha1((g['name'] + json.dumps(stable, sort_keys=True)).encode()).hexdigest()[:10]
            providers[pid] = {"name": g['name'], "parameters": params}
            return {"type": "asset_provider", "value": {"id": pid, "output_idx": g.get('idx', 0)}}
        return v

    for n, part in enumerate(lens.get('parts', [])):
        keys = []
        for b in part['blocks']:
            base = re.sub(r'[^a-z0-9]+', '_', b.get('key', 'part').lower()).strip('_') or 'part'
            counts[base] = counts.get(base, 0) + 1
            key = '%s_%d' % (base, counts[base])
            inputs = {k: resolve(v) for k, v in b['inputs'].items()}
            if part['play'] and part['when'] == 'always' and b['name'] == 'Sound':
                inputs['loops'] = N(-1)
            blocks[key] = {"name": b['name'], "description": part['label'], "inputs": inputs}
            keys.append(key)
            layer = LAYERS.get(b['name'])
            if layer and layer != 'None':
                order.append((b.get('rank', LAYER_RANK.get(layer, 5)), n, key))
        for c in part.get('code', []):
            code.append(c.replace('{key}', keys[0] if keys else 'part'))
        helpers.update(part.get('needs', []))
        if part['when'] != 'always' or part['play']:
            trig.append((part['when'], part['play'], keys))
            if part['when'] != 'always':
                helpers.add(WHENS[part['when']][1])

    face_whens = {w for w, _, _ in trig if w != 'always' and WHENS[w][1] == 'faces'}
    if 'faces' in helpers:
        blocks['faces'] = {"name": "Face Events", "description": "face triggers", "inputs": {"enableHint": B(len(face_whens) == 1)}}
    if 'touch' in helpers:
        blocks['touch'] = {"name": "Touch Events", "description": "tap trigger", "inputs": {"enableHint": B(True)}}
    if 'gyro' in helpers:
        blocks['gyro'] = {"name": "Gyroscope", "description": "shake trigger", "inputs": {}}
    if 'portrait' in helpers:
        blocks['portrait'] = {"name": "User Portrait", "description": "keeps the person in front of the backdrop", "inputs": {"useInvertedList": B(True)}}
        order.append((1.5, -1, 'portrait'))

    lines = []
    if trig:
        lines.append('function lbSet(keys, on) { for (var i = 0; i < keys.length; i++) { var b = script[keys[i]]; if (b) { b.enabled = on; } } }')
        lines.append('function lbPlay(keys) { for (var i = 0; i < keys.length; i++) { var b = script[keys[i]]; if (b && b.play) { b.play(); } } }')
    for when, play, keys in trig:
        ks = json.dumps(keys)
        if play:
            if when == 'always':
                lines.append('script.createEvent("OnStartEvent").bind(function () { lbPlay(%s); });' % ks)
            else:
                lines.append('script.%s.%s.add(function () { lbPlay(%s); });' % (WHENS[when][1], WHENS[when][2], ks))
            continue
        _, h, start, ends, _ = WHENS[when]
        if ends is None:   # tap / shake flips it on and off
            lines.append('(function () { var k = %s, on = false; lbSet(k, false);\n    script.%s.%s.add(function () { on = !on; lbSet(k, on); }); })();' % (ks, h, start))
        else:
            ls = ['(function () { var k = %s; lbSet(k, false);' % ks, '    script.%s.%s.add(function () { lbSet(k, true); });' % (h, start)]
            ls += ['    script.%s.%s.add(function () { lbSet(k, false); });' % (h, e) for e in ends]
            lines.append('\n'.join(ls) + ' })();')
    lines += code

    labels = [p['label'] for p in lens.get('parts', [])]
    title = (name or '').strip()[:30] or (' + '.join(labels[:2])[:30] if labels else 'ComfyUI lens')
    recipe = {
        "blocks": blocks,
        "render_order": [k for _, _, k in sorted(order)],
        "asset_providers": providers,
        "metainfo": {"name": title, "iconPrompt": ', '.join(labels)[:120] + ', bright glossy icon', "tags": []},
        "lens_description": 'Made in ComfyUI: ' + ', '.join(labels),
    }
    if lines:
        recipe["controller"] = {"code": '// Written by the ComfyUI Easy Lens nodes.\n' + '\n'.join(lines) + '\n'}
    clip = next((WHENS[w][4] for w, _, _ in trig if w != 'always' and WHENS[w][4]), DEFAULT_CLIP)
    return dict(recipe=recipe, files=files, clip=clip, title=title)


def recipe_hash(recipe):
    r = {k: recipe.get(k) for k in ('blocks', 'render_order', 'asset_providers', 'controller')}
    r['name'] = recipe.get('metainfo', {}).get('name')
    return hashlib.sha1(json.dumps(r, sort_keys=True).encode()).hexdigest()[:16]
