"""Turns ComfyUI's images, masks, videos and audio into the files Easy Lens takes, and back. Pillow + PyAV only."""
import io
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Where things sit in the square texture that Snap's Face Art block wraps round a face (u to the right, v down, 0..1).
# Measured by wearing a labelled grid as face paint, then checked by wearing this guide itself.
FACE = dict(oval=(0.5, 0.53, 0.37, 0.47), eye_l=(0.36, 0.445), eye_r=(0.64, 0.445), eye_r_xy=(0.085, 0.042),
            brow_y=0.365, nose=(0.5, 0.60), mouth=(0.5, 0.80, 0.14, 0.05))


def to_numpy(img):
    """ComfyUI image (torch or numpy, HxWxC float 0..1) -> uint8 numpy."""
    a = img.detach().cpu().numpy() if hasattr(img, 'detach') else np.asarray(img)
    return np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8)


def mask_to_numpy(mask, size):
    """ComfyUI mask (HxW float) -> uint8 alpha at `size` (w, h)."""
    a = mask.detach().cpu().numpy() if hasattr(mask, 'detach') else np.asarray(mask)
    while a.ndim > 2:
        a = a[0]
    m = Image.fromarray(np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8), 'L')
    if m.size != size:
        m = m.resize(size, Image.LANCZOS)
    return np.asarray(m)


def fit(im, max_side):
    w, h = im.size
    s = max_side / float(max(w, h))
    return im.resize((max(2, int(round(w * s))), max(2, int(round(h * s)))), Image.LANCZOS) if s < 1 else im


def image_bytes(img, alpha=None, max_side=1024, square=False):
    """PNG with transparency when there is an alpha (given, or a 4th channel), else a JPEG. Returns (bytes, ext)."""
    a = to_numpy(img)
    if a.shape[-1] == 4 and alpha is None:
        alpha, a = a[..., 3], a[..., :3]
    im = Image.fromarray(a[..., :3], 'RGB')
    if alpha is not None:
        al = Image.fromarray(alpha if alpha.dtype == np.uint8 else np.clip(alpha, 0, 255).astype(np.uint8), 'L')
        if al.size != im.size:
            al = al.resize(im.size, Image.LANCZOS)
        im.putalpha(al)
    if square and im.size[0] != im.size[1]:
        s = max(im.size)
        canvas = Image.new(im.mode, (s, s), (0, 0, 0, 0) if im.mode == 'RGBA' else (0, 0, 0))
        canvas.paste(im, ((s - im.size[0]) // 2, (s - im.size[1]) // 2))
        im = canvas
    im = fit(im, max_side)
    buf = io.BytesIO()
    if im.mode == 'RGBA':
        im.save(buf, 'PNG', optimize=True)
        return buf.getvalue(), 'png'
    im.save(buf, 'JPEG', quality=92)
    return buf.getvalue(), 'jpg'


def frames_to_mp4(frames, fps=24.0, max_side=720):
    """A batch of images -> H.264 mp4 bytes (even sizes, yuv420p)."""
    import av
    arr = [(f if isinstance(f, np.ndarray) and f.dtype == np.uint8 else to_numpy(f))[..., :3] for f in frames]   # loop_frames gives uint8
    h, w = arr[0].shape[:2]
    s = min(1.0, max_side / float(max(w, h)))
    w2, h2 = max(2, int(w * s) // 2 * 2), max(2, int(h * s) // 2 * 2)
    buf = io.BytesIO()
    with av.open(buf, mode='w', format='mp4') as out:
        st = out.add_stream('libx264', rate=max(1, int(round(fps))))
        st.width, st.height, st.pix_fmt = w2, h2, 'yuv420p'
        st.options = {'crf': '20', 'preset': 'medium'}
        for a in arr:
            im = Image.fromarray(a)
            if im.size != (w2, h2):
                im = im.resize((w2, h2), Image.LANCZOS)
            for pkt in st.encode(av.VideoFrame.from_image(im)):
                out.mux(pkt)
        for pkt in st.encode():
            out.mux(pkt)
    return buf.getvalue()


def loop_frames(frames, blend=0.25):
    """Make a clip loop without a jump: its last part fades into its first frames (the clip gets that much shorter).
    frames: list or batch of images.  Returns a list of numpy uint8 frames."""
    arr = [to_numpy(f)[..., :3].astype(np.float32) for f in frames]
    n = len(arr)
    k = int(n * blend)
    if n < 8 or k < 2:
        return [a.astype(np.uint8) for a in arr]
    out = []
    for j in range(n - k):
        if j < k:
            t = (j + 1) / float(k + 1)
            out.append((arr[n - k + j] * (1 - t) + arr[j] * t).astype(np.uint8))
        else:
            out.append(arr[j].astype(np.uint8))
    return out


def audio_to_mp3(waveform, sample_rate, max_seconds=30.0, seamless=False):
    """ComfyUI audio (channels x samples float) -> mono 44.1 kHz mp3 bytes.
    seamless: the end fades into the start (2 s), so a looping sound has no jump."""
    import av
    a = waveform.detach().cpu().numpy() if hasattr(waveform, 'detach') else np.asarray(waveform)
    while a.ndim > 2:
        a = a[0]
    if a.ndim == 2:
        a = a.mean(axis=0)
    a = a[: int(max_seconds * sample_rate)].astype(np.float32)
    if a.size:                                  # drop silence at the end (music models often finish early)
        env = np.abs(a)
        loud = np.nonzero(env > max(1e-4, float(env.max()) * 0.003))[0]
        if loud.size:
            a = a[: min(a.size, loud[-1] + int(0.05 * sample_rate))]
    k = int(2.0 * sample_rate)
    if seamless and a.size > 4 * k:
        t = np.linspace(0, 1, k, dtype=np.float32)
        head = a[:k] * np.sqrt(t) + a[-k:] * np.sqrt(1 - t)      # equal-power crossfade
        a = np.concatenate([head, a[k:-k]])
    peak = float(np.max(np.abs(a))) if a.size else 0.0
    if peak > 1e-6:
        a = a / peak * 0.89          # about -1 dBFS
    buf = io.BytesIO()
    with av.open(buf, mode='w', format='mp3') as out:
        st = out.add_stream('libmp3lame', rate=44100)
        st.bit_rate = 128000
        res = av.AudioResampler(format='s16p', layout='mono', rate=44100)
        frame = av.AudioFrame.from_ndarray(a.reshape(1, -1), format='flt', layout='mono')
        frame.sample_rate = int(sample_rate)
        for fr in res.resample(frame):
            for pkt in st.encode(fr):
                out.mux(pkt)
        for fr in res.resample(None):
            for pkt in st.encode(fr):
                out.mux(pkt)
        for pkt in st.encode():
            out.mux(pkt)
    return buf.getvalue()


def read_video(path, max_frames=180, height=640):
    """mp4 -> (uint8 array N x H x W x 3, fps)."""
    import av
    frames, fps = [], 30.0
    with av.open(path) as c:
        vs = c.streams.video[0]
        if vs.average_rate:
            fps = float(vs.average_rate)
        for fr in c.decode(vs):
            im = fr.to_image()
            if height and im.size[1] != height:
                im = im.resize((max(2, int(round(im.size[0] * height / im.size[1])) // 2 * 2), height), Image.LANCZOS)
            frames.append(np.asarray(im.convert('RGB')))
            if len(frames) >= max_frames:
                break
    if not frames:
        raise ValueError('The preview video is empty.')
    return np.stack(frames), fps


def grid(videos, gap=6, bg=18):
    """Several videos (each N x H x W x 3) side by side, at most 4 per row."""
    n = min(len(v) for v in videos)
    h = min(v.shape[1] for v in videos)
    vs = []
    for v in videos:
        if v.shape[1] != h:
            w = max(2, int(round(v.shape[2] * h / v.shape[1])))
            v = np.stack([np.asarray(Image.fromarray(f).resize((w, h), Image.LANCZOS)) for f in v[:n]])
        vs.append(v[:n])
    cols = min(4, len(vs))
    rows = int(math.ceil(len(vs) / cols))
    w = max(v.shape[2] for v in vs)
    out = np.full((n, rows * h + (rows - 1) * gap, cols * w + (cols - 1) * gap, 3), bg, np.uint8)
    for i, v in enumerate(vs):
        r, c = divmod(i, cols)
        x = c * (w + gap) + (w - v.shape[2]) // 2
        out[:, r * (h + gap): r * (h + gap) + h, x: x + v.shape[2]] = v
    return out


# ----------------------------------------------------------------------------- face layout helpers

def _ellipse(d, cx, cy, rx, ry, s, **kw):
    d.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s], **kw)


def face_masks(size=1024):
    """(face, eyes, mouth) masks as uint8 arrays in the Face Art layout."""
    s = size
    face = Image.new('L', (s, s), 0)
    cx, cy, rx, ry = FACE['oval']
    _ellipse(ImageDraw.Draw(face), cx, cy, rx, ry, s, fill=255)
    face = face.filter(ImageFilter.GaussianBlur(s * 0.012))
    eyes = Image.new('L', (s, s), 0)
    d = ImageDraw.Draw(eyes)
    ex, ey = FACE['eye_r_xy']
    for key in ('eye_l', 'eye_r'):
        _ellipse(d, FACE[key][0], FACE[key][1], ex, ey, s, fill=255)
    eyes = eyes.filter(ImageFilter.GaussianBlur(s * 0.008))
    mouth = Image.new('L', (s, s), 0)
    mx, my, mrx, mry = FACE['mouth']
    _ellipse(ImageDraw.Draw(mouth), mx, my, mrx, mry, s, fill=255)
    mouth = mouth.filter(ImageFilter.GaussianBlur(s * 0.008))
    return np.asarray(face), np.asarray(eyes), np.asarray(mouth)


def face_guide(size=1024):
    """A line drawing of where the face parts sit in the Face Art texture: paint over it, or feed it to a ControlNet."""
    s = size
    im = Image.new('RGB', (s, s), (255, 255, 255))
    d = ImageDraw.Draw(im)
    lw = max(3, s // 170)
    ink = (20, 19, 26)
    cx, cy, rx, ry = FACE['oval']
    _ellipse(d, cx, cy, rx, ry, s, outline=ink, width=lw)
    ex, ey = FACE['eye_r_xy']
    for key in ('eye_l', 'eye_r'):
        x, y = FACE[key]
        _ellipse(d, x, y, ex, ey, s, outline=ink, width=lw)
        _ellipse(d, x, y, ey * 0.8, ey * 0.8, s, fill=ink)
        d.arc([(x - ex * 1.25) * s, (FACE['brow_y'] - 0.03) * s, (x + ex * 1.25) * s, (FACE['brow_y'] + 0.05) * s], 200, 340, fill=ink, width=lw)
    nx, ny = FACE['nose']
    d.line([(nx * s, (ny - 0.13) * s), ((nx - 0.045) * s, ny * s), ((nx + 0.045) * s, ny * s)], fill=ink, width=lw, joint='curve')
    mx, my, mrx, mry = FACE['mouth']
    _ellipse(d, mx, my, mrx, mry, s, outline=ink, width=lw)
    d.line([((mx - mrx) * s, my * s), ((mx + mrx) * s, my * s)], fill=ink, width=lw)
    return np.asarray(im)


def clear_eyes(alpha, amount=1.0):
    """Make the eye area of a Face Art alpha transparent so the wearer's own eyes show."""
    size = alpha.shape[0]
    _, eyes, _ = face_masks(size)
    if eyes.shape != alpha.shape:
        eyes = np.asarray(Image.fromarray(eyes).resize((alpha.shape[1], alpha.shape[0]), Image.LANCZOS))
    return np.clip(alpha.astype(np.float32) * (1.0 - amount * eyes.astype(np.float32) / 255.0), 0, 255).astype(np.uint8)


def _reach(close):
    """Which `close` pixels connect to the picture's edge (4-neighbour flood from all four sides)."""
    r = np.zeros_like(close)
    r[0, :], r[-1, :], r[:, 0], r[:, -1] = close[0, :], close[-1, :], close[:, 0], close[:, -1]
    while True:
        g = r.copy()
        g[1:, :] |= r[:-1, :]
        g[:-1, :] |= r[1:, :]
        g[:, 1:] |= r[:, :-1]
        g[:, :-1] |= r[:, 1:]
        g &= close
        if np.array_equal(g, r):
            return r
        r = g


def cut_out(img, tolerance=0.12, feather=2):
    """Remove a flat background (white, green, any single colour) from a uint8 RGB array.
    Starts at the picture's edges and eats everything close to the edge colour, so a white highlight inside the
    subject stays. Returns a uint8 alpha (255 = keep)."""
    a = img[..., :3].astype(np.int16)
    h, w = a.shape[:2]
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bg = np.median(border, axis=0)
    close = (np.abs(a - bg).max(axis=2) <= tolerance * 255.0)
    # flood at a small size (fast), then sharpen the result against the full-size colour test
    sw, sh = max(2, min(w, 256)), max(2, min(h, 256))
    small = np.asarray(Image.fromarray((close * 255).astype(np.uint8), 'L').resize((sw, sh), Image.BOX)) > 127
    reach = Image.fromarray((_reach(small) * 255).astype(np.uint8), 'L').resize((w, h), Image.NEAREST)
    reach = np.asarray(reach.filter(ImageFilter.MaxFilter(2 * max(1, int(round(max(w, h) / 256.0))) + 1))) > 127
    keep = Image.fromarray(((~(reach & close)) * 255).astype(np.uint8), 'L')
    if feather > 0:
        keep = keep.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(feather * 0.6))
    return np.asarray(keep)
