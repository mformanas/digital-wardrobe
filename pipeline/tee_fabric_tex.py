"""Smooth cotton-jersey albedo + normal map in the tee's UV layout: the photo's colour, a fine heathered knit,
and the real seams (double-needle hems at the cuffs and hem, dropped-shoulder seam).  usage: tee_fabric_tex.py <gid> r g b"""
import json, sys, numpy as np, cv2
from PIL import Image
gid = sys.argv[1]; base = np.array([float(x) for x in sys.argv[2:5]])
W = '/home/user/work'; P = json.load(open(f'{W}/garments/{gid}_pattern.json'))
V2 = np.array(P['v2']); nb = P['nb']; tags = P['tags']
A = np.c_[V2, np.ones(len(V2))]
cF = np.linalg.lstsq(A, np.array(P['uvF']), rcond=None)[0]; cB = np.linalg.lstsq(A, np.array(P['uvB']), rcond=None)[0]
TW, TH = 4096, 2048
rng = np.random.default_rng(7)
# heather: fine multi-scale noise in luminance, very gentle
def noise(scale, amp):
    n = rng.standard_normal((TH // scale + 2, TW // scale + 2)).astype(np.float32)
    return cv2.resize(n, (TW, TH), interpolation=cv2.INTER_CUBIC) * amp
fine = noise(1, 2.0); lum = fine + noise(3, 1.0) + noise(12, 0.5) + noise(60, 0.4)
# faint vertical wales (jersey columns run along the garment's length = texture v)
xx = np.arange(TW)[None, :].astype(np.float32)
lum += 0.8 * np.sin(xx * 2 * np.pi / 2.6)
alb = np.clip(base[None, None, :] + lum[..., None] * np.array([1.0, 0.95, 1.0]), 0, 255)
# per-pixel pattern coordinates (cm) for each half
yy, xg = np.mgrid[0:TH, 0:TW].astype(np.float32)
u = (xg + 0.5) / TW; v = 1 - (yy + 0.5) / TH
def inv(c):
    M = c[:2].T; Mi = np.linalg.inv(M)
    d = np.stack([u - c[2, 0], v - c[2, 1]], -1)
    return d @ Mi.T
pf = inv(cF); pb = inv(cB)
front_half = u < 0.5
pc = np.where(front_half[..., None], pf, pb)
# distance (cm) to hem and cuff edges -> stitch lines; dropped shoulder seam near |x|=28.3 above the underarm
def seg_dist(points, P0, P1):
    d = P1 - P0; L2 = (d ** 2).sum(-1)
    best = np.full(points.shape[:2], 1e9, np.float32)
    for a, b, l2 in zip(P0, P1, L2):
        t = np.clip(((points - a) @ (b - a)) / max(l2, 1e-9), 0, 1)
        q = a + t[..., None] * (b - a); best = np.minimum(best, np.linalg.norm(points - q, axis=-1))
    return best
B = V2[:nb]
def edges(tag):
    idx = [i for i in range(nb) if tags[i] == tag and tags[(i + 1) % nb] == tag]
    return B[idx], B[[(i + 1) % nb for i in idx]]
stitch = np.zeros((TH, TW), np.float32)
sub = 4  # evaluate distances on a coarse grid, then upsample
pcs = pc[::sub, ::sub]
def line_band(points, p0, p1):
    d = p1 - p0; L = np.linalg.norm(d); t = ((points - p0) @ d) / L ** 2
    nrm = np.array([-d[1], d[0]]) / L
    dist = np.abs((points - p0) @ nrm)
    return np.where((t > -0.02) & (t < 1.02), dist, 1e9)
runs = []
for tag in ('hem', 'cuff'):
    i = 0
    while i < nb:
        if tags[i] == tag and tags[i - 1] != tag:
            j = i
            while tags[(j + 1) % nb] == tag: j += 1
            runs.append((tag, i - 1, (j + 1) % nb)); i = j + 1
        else: i += 1
for tag, i0, i1 in runs:
    lines = (2.1, 2.7)
    d = line_band(pcs, B[i0], B[i1])
    d = cv2.resize(d, (TW, TH), interpolation=cv2.INTER_LINEAR)
    for L in lines: stitch = np.maximum(stitch, np.exp(-((d - L) / 0.07) ** 2))
xs = np.abs(pc[..., 0]); ys = pc[..., 1]
seam = np.exp(-((xs - 28.3) / 0.09) ** 2) * (ys > 2.6) * (ys < 25.5)
stitch = np.maximum(stitch, seam)
# stitches are dashed thread: modulate along the line
dash = 0.55 + 0.45 * np.sin((pc[..., 0] + pc[..., 1]) * 2 * np.pi / 0.32)
alb = alb * (1 - 0.22 * (stitch * dash)[..., None])
# a light fold shadow just inside each hem line (the turned-up hem)
Image.fromarray(alb.astype(np.uint8)).save(f'{W}/garments/{gid}_albedo2.jpg', quality=92)
# normal map: fine knit bumps + raised stitching
h = (cv2.GaussianBlur(fine, (0, 0), 0.6) * 0.03 - 0.6 * cv2.GaussianBlur((stitch * dash).astype(np.float32), (0, 0), 1.0)).astype(np.float32)
gx = cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3)
n = np.dstack([-gx, gy, np.ones_like(h) * 1.0]); n /= np.linalg.norm(n, axis=-1, keepdims=True)
Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8)).save(f'{W}/garments/{gid}_normal2.jpg', quality=92)
print('ok')
