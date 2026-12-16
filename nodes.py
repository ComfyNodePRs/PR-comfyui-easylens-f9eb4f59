"""ComfyUI nodes that turn what a workflow makes into a real Snapchat lens, through Snap's Easy Lens CLI.

Part nodes add one thing to a lens and pass the lens on (chain them like conditioning). "Build Snapchat Lens" has
Snap build it and brings a real preview back into the graph. "Send to my Snapchat" puts it on your phone.
"""
import os
import shutil

import numpy as np
import torch

import folder_paths

from .easylens import cli, media
from .easylens import recipe as R
from .easylens.engine import Engine

try:
    from server import PromptServer
except Exception:  # running outside ComfyUI (tests)
    PromptServer = None
try:
    from comfy_api.latest import InputImpl
    HAS_VIDEO = hasattr(InputImpl, 'VideoFromFile')
except Exception:
    InputImpl, HAS_VIDEO = None, False

CAT = "Snapchat Lens"
MAX_VARIATIONS = 8
ENGINE = Engine(os.path.join(folder_paths.get_user_directory(), 'easylens'))

WHEN = (R.WHEN_LABELS, {"default": "Always", "tooltip": "When this part shows. Anything but Always writes the lens code for you."})
LENS_IN = ("EASYLENS", {"tooltip": "Optional: a lens to add this part to. Leave empty to start a new lens."})


def when_id(label):
    return R.WHEN_BY_LABEL.get(label, 'always')


def notifier(unique_id):
    # Across connected browsers the same graph-local node ID can occur repeatedly.
    # Capture the owner before starting any parallel work. Never broadcast job status.
    server = getattr(PromptServer, "instance", None)
    owner = getattr(server, "client_id", None)

    def log(text, cmd=''):
        print('[Easy Lens] %s %s' % (text, ('  $ ' + cmd) if cmd else ''), flush=True)
        if owner:
            try:
                server.send_sync('easylens.status', {'node': str(unique_id), 'text': text, 'cmd': cmd}, sid=owner)
            except Exception:
                pass
    return log


def alphas(image, mask, invert):
    """One uint8 alpha per batch image (or None when there is no mask)."""
    out = []
    for i in range(min(image.shape[0], MAX_VARIATIONS)):
        if mask is None:
            out.append(None)
            continue
        m = mask[min(i, mask.shape[0] - 1)] if mask.dim() == 3 else mask
        a = media.mask_to_numpy(m, (image.shape[2], image.shape[1]))
        out.append(255 - a if invert else a)
    return out


def stills(image, mask=None, invert=False, max_side=1024, square=False, post=None):
    """Store every image of the batch (each one becomes a variation). Returns the stored names."""
    names = []
    for i, alpha in enumerate(alphas(image, mask, invert)):
        img = image[i]
        if post is not None:
            alpha = post(img, alpha)
        data, ext = media.image_bytes(img, alpha, max_side=max_side, square=square)
        names.append(ENGINE.store(data, ext))
    return names


def crop_to(image, ratio):
    """Centre-crop a batch (B,H,W,C) to width/height = ratio."""
    b, h, w, c = image.shape
    if abs(w / h - ratio) < 0.01:
        return image
    if w / h > ratio:
        nw = max(2, int(round(h * ratio)))
        x = (w - nw) // 2
        return image[:, :, x:x + nw, :]
    nh = max(2, int(round(w / ratio)))
    y = (h - nh) // 2
    return image[:, y:y + nh, :, :]


def crop_mask_to(mask, ratio):
    if mask is None:
        return None
    m = mask if mask.dim() == 3 else mask.unsqueeze(0)
    return crop_to(m.unsqueeze(-1), ratio).squeeze(-1)


def hex_rgb(text, default=(1.0, 1.0, 1.0)):
    t = (text or '').strip().lstrip('#')
    if len(t) == 6:
        try:
            return tuple(int(t[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
        except ValueError:
            pass
    return default


# ============================================================================= parts made from your own outputs

class FacePaint:
    """Your image, wrapped round the face."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE", {"tooltip": "Square works best. Use the Face Layout Guide node to see where eyes, nose and mouth sit."}),
            "opacity": ("FLOAT", {"default": 0.9, "min": 0.1, "max": 1.0, "step": 0.05}),
            "keep_eyes_clear": ("BOOLEAN", {"default": True, "tooltip": "Cut soft holes so the wearer's own eyes show."}),
            "show_when": WHEN,
        }, "optional": {"lens": LENS_IN, "mask": ("MASK", {"tooltip": "White = painted, black = bare skin."}),
                        "invert_mask": ("BOOLEAN", {"default": False})}}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, image, opacity, keep_eyes_clear, show_when, lens=None, mask=None, invert_mask=False):
        image, mask = crop_to(image, 1.0), crop_mask_to(mask, 1.0)

        def post(img, alpha):
            if not keep_eyes_clear:
                return alpha
            if alpha is None:
                alpha = np.full((img.shape[0], img.shape[1]), 255, np.uint8)
            return media.clear_eyes(alpha)

        names = stills(image, mask, invert_mask, max_side=1024, post=post)
        blocks = [dict(key='face_paint', name='Face Art', inputs={'texture': R.FILE(names, 'texture'), 'opacity': R.N(round(opacity, 2))})]
        return (R.add_part(lens, 'Face paint', blocks, when_id(show_when)),)


class Background:
    """Your image or video behind the person (Snap cuts the person out)."""
    @classmethod
    def INPUT_TYPES(cls):
        opt = {"lens": LENS_IN, "image": ("IMAGE", {"tooltip": "A still background. A batch gives one variation per image."})}
        if HAS_VIDEO:
            opt["video"] = ("VIDEO", {"tooltip": "A moving background (the first 6 seconds are used)."})
        opt["batch_is_animation"] = ("BOOLEAN", {"default": False, "tooltip": "Treat the image batch as the frames of one moving background."})
        opt["fps"] = ("FLOAT", {"default": 16.0, "min": 1.0, "max": 60.0, "step": 1.0})
        opt["smooth_loop"] = ("BOOLEAN", {"default": True, "tooltip": "A moving background repeats in the lens: fade its end into its start so the loop has no jump."})
        return {"required": {"show_when": WHEN}, "optional": opt}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, show_when, lens=None, image=None, video=None, batch_is_animation=False, fps=16.0, smooth_loop=True):
        def clip(frames, rate):
            frames = frames[: int(rate * 6)]
            if smooth_loop:
                frames = media.loop_frames(frames)
            return [ENGINE.store(media.frames_to_mp4(frames, rate, max_side=1024), 'mp4')]

        if video is not None:
            comp = video.get_components()
            rate = float(comp.frame_rate) if getattr(comp, 'frame_rate', None) else fps
            names = clip(crop_to(comp.images, 9 / 16), rate)
        elif image is not None and batch_is_animation and image.shape[0] > 1:
            names = clip(crop_to(image, 9 / 16), fps)
        elif image is not None:
            names = stills(crop_to(image, 9 / 16), max_side=1280)
        else:
            raise ValueError("Background needs an image or a video.")
        blocks = [dict(key='background', name='Background Image', rank=1,
                       inputs={'imageTex': R.FILE(names, 'texture'), 'useSegmentation': R.B(True)})]
        return (R.add_part(lens, 'Background', blocks, when_id(show_when)),)


PLACES = {"Left cheek": ('face', 'LeftCheek'), "Right cheek": ('face', 'RightCheek'), "Forehead": ('face', 'Forehead'), "Chin": ('face', 'Chin'),
          "Nose": ('face', 'CandideCenter'), "Screen: top left": ('screen', (0.2, 0.14)), "Screen: top right": ('screen', (0.8, 0.14)),
          "Screen: top": ('screen', (0.5, 0.11)), "Screen: bottom left": ('screen', (0.2, 0.78)), "Screen: bottom right": ('screen', (0.8, 0.78))}


class Sticker:
    """Your cut-out image stuck to the face or pinned to the screen."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "place": (list(PLACES), {"default": "Left cheek"}),
            "size": ("FLOAT", {"default": 0.5, "min": 0.05, "max": 1.0, "step": 0.05}),
            "show_when": WHEN,
        }, "optional": {"lens": LENS_IN, "mask": ("MASK", {"tooltip": "White = the sticker, black = see-through."}),
                        "invert_mask": ("BOOLEAN", {"default": False})}}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, image, place, size, show_when, lens=None, mask=None, invert_mask=False):
        names = stills(image, mask, invert_mask, max_side=768)
        kind, where = PLACES[place]
        if kind == 'face':
            blocks = [dict(key='sticker', name='Sticker On Face', inputs={
                'texture': R.FILE(names, 'texture'), 'scale': R.N(round(0.05 + size * 0.25, 3)), 'attachmentPoint': R.S(where), 'isSurfaceMode': R.B(True)})]
        else:
            s = round(0.1 + size * 0.7, 2)
            blocks = [dict(key='sticker', name='Sticker On Screen', inputs={
                'texture': R.FILE(names, 'texture'), 'position': R.V2(*where), 'scale': R.V2(s, s)})]
        return (R.add_part(lens, 'Sticker', blocks, when_id(show_when)),)


MOTIONS = {"Falling": None, "Rising": None, "From the mouth": [12], "Laser eyes": [9, 10], "From the head": [0], "Tears": [2, 3], "From the ears": [4, 5], "Breath": [1]}


class Particles:
    """Your cut-out image as many small things: raining, rising, or shooting out of the face."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "motion": (list(MOTIONS), {"default": "Falling"}),
            "amount": ("FLOAT", {"default": 0.5, "min": 0.05, "max": 1.0, "step": 0.05}),
            "size": ("FLOAT", {"default": 0.4, "min": 0.05, "max": 1.0, "step": 0.05}),
            "show_when": WHEN,
        }, "optional": {"lens": LENS_IN, "mask": ("MASK", {"tooltip": "White = the thing, black = see-through."}),
                        "invert_mask": ("BOOLEAN", {"default": False})}}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, image, motion, amount, size, show_when, lens=None, mask=None, invert_mask=False):
        names = stills(image, mask, invert_mask, max_side=384, square=True)
        tex = R.FILE(names, 'texture')
        presets = MOTIONS[motion]
        if presets is None:
            up = motion == "Rising"
            s = round(2.0 + size * 10.0, 1)
            blocks = [dict(key='particles', name='Particle Effect', inputs={
                'texture': tex, 'count': R.N(int(120 + amount * 780)), 'lifeTime': R.N(4.5), 'initialLocation': R.V3(0, -100 if up else 100, 0),
                'spawnSphere': R.V3(400, 100, 100), 'gravity': R.N(10.0 if up else -10.0), 'speed': R.N(2.0), 'sizeStart': R.V2(s, s),
                'sizeEnd': R.V2(s, s), 'fadeToAlpha': R.N(1.0), 'rotationRate': R.V2(2.0, 0.0)})]
        else:
            blocks = [dict(key='face_particles', name='Head Particles', inputs={
                'texture': tex, 'preset': R.N(p), 'intensity': R.N(round(0.5 + amount * 2.0, 2)), 'scale': R.N(round(0.5 + size * 2.0, 2))}) for p in presets]
        return (R.add_part(lens, motion if presets else motion + ' things', blocks, when_id(show_when)),)


class Frame:
    """Your image as a border round the picture."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE", {"tooltip": "Portrait (9:16) works best."}),
            "window": ("FLOAT", {"default": 0.72, "min": 0.0, "max": 0.95, "step": 0.01,
                                 "tooltip": "Size of the see-through middle. 0 = use the mask (or the image's own transparency) as it is."}),
            "show_when": WHEN,
        }, "optional": {"lens": LENS_IN, "mask": ("MASK", {"tooltip": "White = frame, black = see-through."}),
                        "invert_mask": ("BOOLEAN", {"default": False})}}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, image, window, show_when, lens=None, mask=None, invert_mask=False):
        image, mask = crop_to(image, 9 / 16), crop_mask_to(mask, 9 / 16)

        def post(img, alpha):
            if window <= 0:
                return alpha
            h, w = img.shape[0], img.shape[1]
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            dx = np.abs(xx - w / 2) / (w / 2 * window)
            dy = np.abs(yy - h / 2) / (h / 2 * window)
            d = np.power(np.power(dx, 4) + np.power(dy, 4), 0.25)        # a rounded rectangle
            hole = np.clip((d - 0.94) / 0.08, 0, 1)
            a = (hole * 255).astype(np.uint8)
            return a if alpha is None else np.minimum(a, alpha)

        names = stills(image, mask, invert_mask, max_side=1280, post=post)
        blocks = [dict(key='frame', name='Lens Frame 2D', inputs={'imageTex': R.FILE(names, 'texture')})]
        return (R.add_part(lens, 'Frame', blocks, when_id(show_when)),)


class Outfit:
    """An outfit from your picture, put on the wearer."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE", {"tooltip": "A person wearing the top you want to try on."}),
            "garment_mask": ("MASK", {"tooltip": "White over the garment in that picture."}),
        }, "optional": {"lens": LENS_IN, "invert_mask": ("BOOLEAN", {"default": False})}}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, image, garment_mask, lens=None, invert_mask=False):
        pics, masks = [], []
        for i, a in enumerate(alphas(image, garment_mask, invert_mask)):
            data, ext = media.image_bytes(image[i], None, max_side=1280)
            pics.append(ENGINE.store(data, ext))
            m = torch.from_numpy(np.repeat(a[..., None], 3, axis=2).astype(np.float32) / 255.0)
            mdata, mext = media.image_bytes(m, a, max_side=1280)   # white where the garment is, see-through elsewhere
            masks.append(ENGINE.store(mdata, mext))
        blocks = [dict(key='outfit', name='Garment', inputs={'garmentImage': R.FILE(pics, 'texture'), 'garmentMask': R.FILE(masks, 'mask')})]
        return (R.add_part(lens, 'Outfit', blocks, 'always'),)


class PictureTo3D:
    """Snap's AI turns the main thing in your picture into a 3D object worn on the head or shoulder."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "what_is_it": ("STRING", {"default": "", "tooltip": "Optional, helps the AI: a parrot, my cat, a red sneaker."}),
            "show_when": WHEN,
        }, "optional": {"lens": LENS_IN}}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, image, what_is_it, show_when, lens=None):
        names = stills(image, max_side=1024)
        words = (what_is_it or '').strip()[:120] or 'the main object in the picture'
        model = R.GEN('Fast Selfie Attachments From Image', prompt=words, upload_uid=R.UPLOAD(names))
        blocks = [dict(key='object_3d', name='Selfie Attachments From Image', inputs={'model': model})]
        return (R.add_part(lens, '3D ' + ((what_is_it or '').strip()[:18] or 'object'), blocks, when_id(show_when)),)


class Sound:
    """Your audio in the lens: looping, or played when the trigger fires."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "audio": ("AUDIO",),
            "volume": ("FLOAT", {"default": 0.9, "min": 0.1, "max": 1.0, "step": 0.05}),
            "play_when": (R.WHEN_LABELS, {"default": "Always", "tooltip": "Always = loops from the start. Anything else = plays once each time it happens."}),
        }, "optional": {"lens": LENS_IN,
                        "max_seconds": ("FLOAT", {"default": 30.0, "min": 1.0, "max": 60.0, "step": 1.0, "tooltip": "Longer audio is cut (lenses must stay small)."}),
                        "seamless_loop": ("BOOLEAN", {"default": True, "tooltip": "For music that loops: fade the end into the start so the loop has no jump."})}}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, audio, volume, play_when, lens=None, max_seconds=30.0, seamless_loop=True):
        wav = audio['waveform']
        loops = play_when == 'Always' and seamless_loop
        name = ENGINE.store(media.audio_to_mp3(wav[0] if wav.dim() == 3 else wav, audio['sample_rate'], max_seconds, seamless=loops), 'mp3')
        blocks = [dict(key='sound', name='Sound', inputs={'audioTrack': R.FILE([name], 'mp3'), 'volume': R.N(round(volume, 2)), 'loops': R.N(0)})]
        return (R.add_part(lens, 'Sound', blocks, when_id(play_when), play=True),)


FONTS = {"Headline": 2, "Comic": 3, "Playful": 5, "Retro": 6, "Handwritten": 7, "Elegant": 8, "Quirky": 10}
TEXT_STYLES = ["Over the head", "Caption: bottom", "Caption: top", "Thought bubble", "Speech bubble"]


class Text:
    """Words in the lens (connect an LLM node's text, or type)."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "text": ("STRING", {"default": "MAIN CHARACTER", "multiline": False}),
            "style": (TEXT_STYLES, {"default": "Over the head"}),
            "font": (list(FONTS), {"default": "Headline"}),
            "color": ("STRING", {"default": "#ffe11a", "tooltip": "A hex colour such as #ffe11a."}),
            "show_when": WHEN,
        }, "optional": {"lens": LENS_IN}}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, text, style, font, color, show_when, lens=None):
        t = (text or '').strip()[:60] or '...'
        col, f = R.C4(hex_rgb(color)), R.N(FONTS[font])
        needs, code = [], []
        if style == "Over the head":
            blocks = [dict(key='title', name='Text On Head', inputs={'text': R.S(t[:24]), 'color': col, 'font': f, 'scale': R.N(1.15), 'enableOutline': R.B(True),
                                                                      'outlineColor': R.C4((0.07, 0.07, 0.07)), 'outlineThickness': R.N(0.25)})]
        elif style.startswith("Caption"):
            y = 0.68 if style.endswith('bottom') else 0.17
            size = 52 if len(t) <= 10 else (40 if len(t) <= 18 else (30 if len(t) <= 34 else 24))
            blocks = [dict(key='caption', name='Text On Screen', inputs={
                'text': R.S(t), 'textSize': R.N(size), 'bounds': {"type": "color", "value": [0.06, y, 0.94, y + 0.1]}, 'color': col, 'font': f,
                'alignment': R.N(1), 'outlineEnabled': R.B(True), 'outlineColor': R.C4((0.07, 0.07, 0.07)), 'outlineThickness': R.N(0.3)})]
        else:
            needs = ['faces']
            code = ['script.createEvent("UpdateEvent").bind(function () {\n    var p = script.faces.getForeheadPosition2D();\n'
                    '    if (p && script.{key}) { script.{key}.position = p; }\n});']
            blocks = [dict(key='bubble', name='Text Bubble', inputs={'text': R.S(t[:40]), 'bubbleType': R.N(1 if style.startswith('Thought') else 0),
                                                                     'position': R.V2(0.5, 0.3), 'offsetX': R.N(0.22), 'offsetY': R.N(0.25), 'scale': R.N(0.8)})]
        return (R.add_part(lens, 'Text', blocks, when_id(show_when), needs=needs, code=code),)


# ============================================================================= parts made by Snap's own AI (from words)

GARMENTS = ['hoodie', 't-shirt', 'bomber-jacket', 'sweater', 'dress-suit']
SNAP_KINDS = ["3D thing on my head", "Face paint", "Background", "Outfit", "Corner sticker", "Falling things", "From my mouth", "Frame",
              "Restyle everything (live)"]


class SnapAIPart:
    """Ask Snap's own generators for a part, from a few words. Handy next to parts made from your own outputs."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "kind": (SNAP_KINDS, {"default": "3D thing on my head"}),
            "words": ("STRING", {"default": "a wizard hat made of galaxy", "multiline": False}),
            "show_when": WHEN,
        }, "optional": {"lens": LENS_IN}}

    RETURN_TYPES = ("EASYLENS",)
    RETURN_NAMES = ("lens",)
    FUNCTION = "add"
    CATEGORY = CAT

    def add(self, kind, words, show_when, lens=None):
        w = (words or '').strip()[:160] or 'a golden crown'
        if kind == "3D thing on my head":
            blocks = [dict(key='head_prop', name='Selfie Attachments', inputs={'model': R.GEN('Fast Selfie Attachments', prompt=w)})]
        elif kind == "Face paint":
            blocks = [dict(key='face_paint', name='Face Art', inputs={'texture': R.GEN('Face Art', positive_prompt='painting of %s makeup theme' % w), 'opacity': R.N(0.85)})]
        elif kind == "Background":
            blocks = [dict(key='background', name='Background Image', rank=1,
                           inputs={'imageTex': R.GEN('Background Image', positive_prompt=w + ', highly detailed, 4k'), 'useSegmentation': R.B(True)})]
        elif kind == "Outfit":
            g = next((x for x in GARMENTS if x.split('-')[0] in w.lower() or x.replace('-', ' ') in w.lower()), 'hoodie')
            p = dict(prompt=' '.join(w.split()[:12]), garmentType=g)
            blocks = [dict(key='outfit', name='Garment', inputs={'garmentImage': R.GEN('Garment Generator', 0, **p), 'garmentMask': R.GEN('Garment Generator', 1, **p)})]
            show_when = 'Always'
        elif kind == "Corner sticker":
            blocks = [dict(key='sticker', name='Sticker On Screen', inputs={
                'texture': R.GEN('Sticker', positive_prompt='a cute cartoon %s sticker with a thick white outline' % w), 'position': R.V2(0.8, 0.14), 'scale': R.V2(0.3, 0.3)})]
        elif kind == "Falling things":
            blocks = [dict(key='particles', name='Particle Effect', inputs={
                'texture': R.GEN('Sprite 2D', positive_prompt='a single %s' % w), 'count': R.N(380), 'lifeTime': R.N(5.0), 'initialLocation': R.V3(0, 100, 0),
                'spawnSphere': R.V3(400, 100, 100), 'gravity': R.N(-10.0), 'speed': R.N(1.8), 'sizeStart': R.V2(5, 5), 'sizeEnd': R.V2(5, 5),
                'fadeToAlpha': R.N(1.0), 'rotationRate': R.V2(2.0, 0.0)})]
        elif kind == "From my mouth":
            blocks = [dict(key='face_particles', name='Head Particles', inputs={
                'texture': R.GEN('Sprite 2D', positive_prompt='a single %s' % w), 'preset': R.N(12), 'intensity': R.N(1.4), 'scale': R.N(1.3)})]
        elif kind == "Frame":
            blocks = [dict(key='frame', name='Lens Frame 2D', inputs={'imageTex': R.GEN('Lens Frame 2D', positive_prompt='A %s picture frame, creative, high-quality, vector art,' % w)})]
        else:
            blocks = [dict(key='restyle', name='HyperGen', inputs={'asset': R.GEN('HyperGen', prompt=w)})]
        return (R.add_part(lens, w[:24], blocks, when_id(show_when)),)


# ============================================================================= build, preview, send

class BuildLens:
    """Snap builds the lens for real and a preview on a real face comes back into the graph."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "lens": ("EASYLENS",),
            "name": ("STRING", {"default": "", "tooltip": "Lens name (up to 30 letters). Empty = named after its parts."}),
            "preview_person": (["auto"] + R.PEOPLE, {"default": "auto", "tooltip": "Whose face the preview uses. Auto picks someone who does the trigger."}),
            "preview": ("BOOLEAN", {"default": True, "tooltip": "Off = build only (faster), no preview video."}),
            "max_variations": ("INT", {"default": 4, "min": 1, "max": MAX_VARIATIONS,
                                       "tooltip": "If a part got a batch of images, build this many lenses side by side."}),
        }, "hidden": {"unique_id": "UNIQUE_ID"}}

    RETURN_TYPES = ("IMAGE", "VIDEO", "EASYLENS_BUILT", "STRING") if HAS_VIDEO else ("IMAGE", "EASYLENS_BUILT", "STRING")
    RETURN_NAMES = ("preview_frames", "preview_video", "built_lens", "info") if HAS_VIDEO else ("preview_frames", "built_lens", "info")
    FUNCTION = "build"
    CATEGORY = CAT
    OUTPUT_NODE = True

    def build(self, lens, name, preview_person, preview, max_variations, unique_id=None):
        if not lens or not lens.get('parts'):
            raise ValueError("This lens has no parts yet. Connect at least one part node.")
        log = notifier(unique_id)
        try:
            built = ENGINE.build_all(lens, name.strip(), preview_person, preview, max_variations, log)
        except cli.EasyLensError as e:
            log('Stopped: %s' % e)
            raise
        lines = []
        for i, b in enumerate(built):
            lines.append('%s%s: %s' % ('Variation %d, ' % (i + 1) if len(built) > 1 else '', b['title'],
                                       'reused (already built)' if b['cached'] else 'built and rendered in %.0f s' % b['seconds']))
        info = '\n'.join(lines + ['Open it in Easy Lens to keep editing or publish: ' + (built[0].get('url') or '')])
        ui = {"easylens": [dict(text=lines[0] if len(lines) == 1 else '%d lenses built' % len(built), url=built[0].get('url') or '')]}
        vids = [b['video'] for b in built if b.get('video')]
        if vids:
            # Bound the separate IMAGE output without shortening the MP4.
            arr, fps = media.read_video(vids[0])
            if len(vids) > 1:
                arr = media.grid([arr] + [media.read_video(v)[0] for v in vids[1:]])
            frames = torch.from_numpy(arr).float().div_(255.0)
            sub = 'easylens'
            out_dir = os.path.join(folder_paths.get_temp_directory(), sub)
            os.makedirs(out_dir, exist_ok=True)
            fn = '%s_%d.mp4' % (built[0]['rhash'], len(built))
            path = os.path.join(out_dir, fn)
            if len(vids) == 1:
                # Serve Snap's complete render, retaining timing, resolution and audio.
                shutil.copyfile(vids[0], path)
            else:
                with open(path, 'wb') as f:
                    f.write(media.frames_to_mp4(frames, fps, max_side=1280))
            ui["images"] = [{"filename": fn, "subfolder": sub, "type": "temp"}]
            ui["animated"] = (True,)
            video = InputImpl.VideoFromFile(path) if HAS_VIDEO else None
        else:
            frames = torch.zeros((1, 64, 36, 3))
            video = None
        log('Ready: ' + lines[0] if len(lines) == 1 else 'Ready: %d lenses' % len(built))
        result = (frames, video, built, info) if HAS_VIDEO else (frames, built, info)
        return {"ui": ui, "result": result}


class SendToSnapchat:
    """Puts the built lens on your phone (the Snapchat account the Easy Lens CLI is signed in to)."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "built_lens": ("EASYLENS_BUILT",),
            "variation": ("INT", {"default": 1, "min": 1, "max": MAX_VARIATIONS, "tooltip": "Which one to send when several were built."}),
            "send": ("BOOLEAN", {"default": False, "tooltip": "Enable to send the selected variation to the signed-in Snapchat account."}),
        }, "hidden": {"unique_id": "UNIQUE_ID"}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("status",)
    FUNCTION = "send_it"
    CATEGORY = CAT
    OUTPUT_NODE = True

    def send_it(self, built_lens, variation, send, unique_id=None):
        log = notifier(unique_id)
        if not send:
            msg = 'Not sent (send is off).'
        else:
            b = built_lens[min(variation, len(built_lens)) - 1]
            try:
                secs = ENGINE.push(b, log)
            except cli.EasyLensError as e:
                log('Stopped: %s' % e)
                raise
            msg = '"%s" is on your phone (sent in %.0f s). Open Snapchat and look in your lenses.' % (b['title'], secs)
        log(msg)
        return {"ui": {"easylens": [dict(text=msg, url='')]}, "result": (msg,)}


class OpenInEasyLens:
    """The lens's page in Snap's Easy Lens web app: keep editing it there with the live preview, or publish it."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"built_lens": ("EASYLENS_BUILT",), "variation": ("INT", {"default": 1, "min": 1, "max": MAX_VARIATIONS})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("url",)
    FUNCTION = "link"
    CATEGORY = CAT
    OUTPUT_NODE = True

    def link(self, built_lens, variation):
        b = built_lens[min(variation, len(built_lens)) - 1]
        url = b.get('url') or ''
        return {"ui": {"easylens": [dict(text='Open "%s" in Easy Lens' % b['title'], url=url)]}, "result": (url,)}


class FaceLayoutGuide:
    """Where eyes, nose and mouth sit in a Face Paint image: draw over it, or use it to guide generation."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"size": ("INT", {"default": 1024, "min": 256, "max": 2048, "step": 64})}}

    RETURN_TYPES = ("IMAGE", "MASK", "MASK", "MASK")
    RETURN_NAMES = ("guide", "face_mask", "eyes_mask", "mouth_mask")
    FUNCTION = "make"
    CATEGORY = CAT

    def make(self, size):
        guide = torch.from_numpy(media.face_guide(size).astype(np.float32) / 255.0).unsqueeze(0)
        face, eyes, mouth = [torch.from_numpy(m.astype(np.float32) / 255.0).unsqueeze(0) for m in media.face_masks(size)]
        return (guide, face, eyes, mouth)


# ============================================================================= trained live face effects

STAGES = {'PREVIEW_RUNNING': 'making previews', 'PREVIEW_READY': 'previews ready, not trained yet', 'TRAINING_RUNNING': 'training',
          'IMMERSIVE_TRAINING': 'training', 'LENS_BUILDING': 'assembling the lens', 'COMPLETED': 'ready'}


def stage_words(st):
    s = str(st.get('stage') or 'unknown')
    return STAGES.get(s, s.replace('_', ' ').lower())


class EffectDesign:
    """Describe (and show) a look. Snap's AI previews it on four different faces in under a minute."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "description": ("STRING", {"default": "turn the face into a tiger with orange fur, bold black stripes and a white muzzle", "multiline": True}),
        }, "optional": {"reference_image": ("IMAGE", {"tooltip": "Optional: an image of the look, for example one your own model made."})},
            "hidden": {"unique_id": "UNIQUE_ID"}}

    RETURN_TYPES = ("IMAGE", "EASYLENS_EFFECT", "STRING")
    RETURN_NAMES = ("before_and_after", "effect", "info")
    FUNCTION = "design"
    CATEGORY = CAT
    OUTPUT_NODE = True

    def design(self, description, reference_image=None, unique_id=None):
        from PIL import Image
        log = notifier(unique_id)
        name = stills(reference_image[:1], max_side=1024)[0] if reference_image is not None else None
        try:
            e = ENGINE.effect_preview(description.strip(), name, log)
        except cli.EasyLensError as err:
            log('Stopped: %s' % err)
            raise
        rows = []
        for before, after in e['pairs'][:4]:
            b, a = Image.open(before).convert('RGB').resize((512, 512)), Image.open(after).convert('RGB').resize((512, 512))
            rows.append(np.concatenate([np.asarray(b), np.asarray(a)], axis=1))
        frames = torch.from_numpy(np.stack(rows).astype(np.float32) / 255.0) if rows else torch.zeros((1, 512, 1024, 3))
        if e.get('trained'):
            msg = 'Previews ready. Training was already approved for this look.'
        else:
            msg = 'Previews ready. If you like them, approve training in the Train node (about 2 hours on Snap\'s servers).'
        log(msg)
        return {"ui": {"easylens": [dict(text=msg, url=e.get('url') or '')]}, "result": (frames, e, msg)}


class EffectTrain:
    """Approve training: Snap turns the previewed look into a real-time face effect and builds a lens from it."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "effect": ("EASYLENS_EFFECT",),
            "approve_training": ("BOOLEAN", {"default": False, "tooltip": "Switch on after you looked at the previews. Training runs on Snap's servers for about 2 hours."}),
        }, "hidden": {"unique_id": "UNIQUE_ID"}}

    RETURN_TYPES = ("EASYLENS_EFFECT", "STRING")
    RETURN_NAMES = ("effect", "status")
    FUNCTION = "train"
    CATEGORY = CAT
    OUTPUT_NODE = True

    @classmethod
    def IS_CHANGED(cls, **kw):
        return float('nan')      # the answer depends on Snap's servers, so ask every time

    def train(self, effect, approve_training, unique_id=None):
        log = notifier(unique_id)
        try:
            st = ENGINE.effect_train(effect, log) if approve_training else ENGINE.effect_status(effect)
        except cli.EasyLensError as err:
            log('Stopped: %s' % err)
            raise
        if st.get('checkpoint_id'):
            msg = 'Trained. The lens is ready: use "Live Face Effect: Lens".'
        elif not approve_training and 'StartImmersiveTraining' in (st.get('allowed_actions') or []):
            msg = 'Not started. Switch on approve_training when you are happy with the previews.'
        else:
            msg = 'Snap is working on it (%s). Training takes about 2 hours; you can close ComfyUI meanwhile.' % stage_words(st)
        log(msg)
        return {"ui": {"easylens": [dict(text=msg, url=effect.get('url') or '')]}, "result": (effect, msg)}


class EffectLens:
    """The finished lens of a trained effect: preview it, send it to your phone, or open it in Easy Lens."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "effect": ("EASYLENS_EFFECT",),
            "preview_person": (["auto"] + R.PEOPLE, {"default": "auto"}),
            "preview": ("BOOLEAN", {"default": True}),
        }, "hidden": {"unique_id": "UNIQUE_ID"}}

    RETURN_TYPES = ("IMAGE", "EASYLENS_BUILT", "STRING")
    RETURN_NAMES = ("preview_frames", "built_lens", "info")
    FUNCTION = "get"
    CATEGORY = CAT
    OUTPUT_NODE = True

    @classmethod
    def IS_CHANGED(cls, **kw):
        return float('nan')

    def get(self, effect, preview_person, preview, unique_id=None):
        log = notifier(unique_id)
        try:
            built, st = ENGINE.effect_lens(effect, preview_person, preview, log)
        except cli.EasyLensError as err:
            log('Stopped: %s' % err)
            raise
        if built is None:
            msg = 'Not ready yet: Snap is %s. Training takes about 2 hours from approval. Run this again later.' % stage_words(st)
            log(msg)
            raise RuntimeError(msg)
        ui = {"easylens": [dict(text='Trained effect ready', url=built.get('url') or '')]}
        frames = torch.zeros((1, 64, 36, 3))
        if built.get('video'):
            arr, fps = media.read_video(built['video'])
            frames = torch.from_numpy(arr.astype(np.float32) / 255.0)
            out_dir = os.path.join(folder_paths.get_temp_directory(), 'easylens')
            os.makedirs(out_dir, exist_ok=True)
            fn = os.path.basename(built['video'])
            with open(os.path.join(out_dir, fn), 'wb') as f:
                f.write(open(built['video'], 'rb').read())
            ui["images"] = [{"filename": fn, "subfolder": "easylens", "type": "temp"}]
            ui["animated"] = (True,)
        log('Trained effect ready')
        return {"ui": ui, "result": (frames, [built], 'Trained effect ready. ' + (built.get('url') or ''))}


class CutOut:
    """Removes a flat, single-colour background (ask your image model for "on a plain white background")."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "tolerance": ("FLOAT", {"default": 0.12, "min": 0.01, "max": 0.6, "step": 0.01, "tooltip": "How far from the edge colour still counts as background."}),
            "feather": ("INT", {"default": 2, "min": 0, "max": 12}),
        }}

    RETURN_TYPES = ("IMAGE", "MASK")
    RETURN_NAMES = ("image", "mask")
    FUNCTION = "cut"
    CATEGORY = CAT

    def cut(self, image, tolerance, feather):
        masks = [torch.from_numpy(media.cut_out(media.to_numpy(image[i]), tolerance, feather).astype(np.float32) / 255.0) for i in range(image.shape[0])]
        return (image, torch.stack(masks))


NODE_CLASS_MAPPINGS = {
    "EasyLensFacePaint": FacePaint, "EasyLensBackground": Background, "EasyLensSticker": Sticker, "EasyLensParticles": Particles,
    "EasyLensFrame": Frame, "EasyLensOutfit": Outfit, "EasyLensPictureTo3D": PictureTo3D, "EasyLensSound": Sound, "EasyLensText": Text,
    "EasyLensSnapAIPart": SnapAIPart, "EasyLensBuild": BuildLens, "EasyLensSend": SendToSnapchat, "EasyLensOpen": OpenInEasyLens,
    "EasyLensFaceGuide": FaceLayoutGuide, "EasyLensCutOut": CutOut,
    "EasyLensEffectDesign": EffectDesign, "EasyLensEffectTrain": EffectTrain, "EasyLensEffectLens": EffectLens,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "EasyLensFacePaint": "Lens: Face Paint", "EasyLensBackground": "Lens: Background", "EasyLensSticker": "Lens: Sticker",
    "EasyLensParticles": "Lens: Particles", "EasyLensFrame": "Lens: Frame", "EasyLensOutfit": "Lens: Outfit (try-on)",
    "EasyLensPictureTo3D": "Lens: Picture to 3D", "EasyLensSound": "Lens: Sound", "EasyLensText": "Lens: Text",
    "EasyLensSnapAIPart": "Lens: Ask Snap's AI", "EasyLensBuild": "Build Snapchat Lens", "EasyLensSend": "Send to my Snapchat",
    "EasyLensOpen": "Open in Easy Lens", "EasyLensFaceGuide": "Face Layout Guide", "EasyLensCutOut": "Cut Out (plain background)",
    "EasyLensEffectDesign": "Live Face Effect: Design", "EasyLensEffectTrain": "Live Face Effect: Train",
    "EasyLensEffectLens": "Live Face Effect: Lens",
}
