"""Clean denim albedo + normal in the jeans' UV layout, from the photo atlas: keep the pinstripes, seams, pockets and
rivets (fine detail) and take out the crease shading (broad light and dark), so the jeans look ironed."""
import json, numpy as np, cv2
W = '/home/user/work'; gid = __import__('os').environ.get('GID', 'jeans')
P = json.load(open(f'{W}/garments/{gid}_pattern.json')); V2 = np.array(P['v2']); nb = P['nb']
img = cv2.imread(f'{W}/garments/{gid}_albedo.jpg').astype(np.float32) / 255; TH, TW = img.shape[:2]
A = np.c_[V2, np.ones(len(V2))]
mask = np.zeros((TH, TW), np.uint8)
for key in ('uvF', 'uvB'):
    c = np.linalg.lstsq(A, np.array(P[key]), rcond=None)[0]; uv = np.c_[V2[:nb], np.ones(nb)] @ c
    pts = np.c_[uv[:, 0] * TW, (1 - uv[:, 1]) * TH].astype(np.int32); cv2.fillPoly(mask, [pts], 255)
_E = int(__import__('os').environ.get('ERODE', '25')); inner = cv2.erode(mask, np.ones((_E, _E), np.uint8)) > 0
m = inner.astype(np.float32)
lin = img ** 2.2
lum = lin.mean(2)
def mblur(x, s):   # blur that only averages inside the garment
    num = cv2.GaussianBlur(x * m, (0, 0), s); den = cv2.GaussianBlur(m, (0, 0), s); return num / np.maximum(den, 1e-4)
low = mblur(lum, 14)                       # crease shading lives here
detail = lum / np.maximum(low, 1e-4)        # pinstripes, seams, pocket edges
detail = np.clip(detail, 0.4, 2.4)
detail = cv2.GaussianBlur(detail.astype(np.float32), (0, 0), float(__import__('os').environ.get('BLUR', '1.3'))); 
# keep the pinstripes (run along the leg) and the fine weave; smear out the crease lines that run across
_ld = np.log(np.maximum(detail, 1e-3)).astype(np.float32)
_fine = _ld - cv2.GaussianBlur(_ld, (0, 0), 1.0)                       # weave speckle
_mid = _ld - _fine
_ang = float(__import__('os').environ.get('VBLUR', '6'))
_stripe = cv2.GaussianBlur(_mid, (1, 0), sigmaX=0.01, sigmaY=_ang)      # blur along the stripes only
detail = np.nan_to_num(np.exp(_stripe + _fine * float(__import__('os').environ.get('WEAVE', '1.0'))), nan=1.0, posinf=1.0, neginf=1.0).astype(np.float32)
detail = 1 + (detail - 1) * float(__import__('os').environ.get('DETAIL', '0.6'))
chroma = np.stack([mblur(lin[..., k], float(__import__('os').environ.get('CHROMA', '40'))) for k in range(3)], -1)
chroma /= np.maximum(chroma.mean(2, keepdims=True), 1e-4)
target = np.median(lum[inner])
out = (target * detail)[..., None] * chroma
# outside the panels: plain denim colour, so edge texels never pull in background
wm = inner.astype(np.float32); fill = out * wm[..., None]
for sg in (2, 4, 8, 16, 32, 64, 128):     # bleed the garment's own colours outward, so seam texels never pick up a flat fill
    num = cv2.GaussianBlur(fill, (0, 0), sg); den = cv2.GaussianBlur(wm, (0, 0), sg)[..., None]
    hole = (wm < 0.5) & (den[..., 0] > 1e-3); fill[hole] = (num / np.maximum(den, 1e-6))[hole]; wm = np.maximum(wm, (den[..., 0] > 1e-3).astype(np.float32))
if __import__('os').environ.get('FLATFILL') == '1':   # outside the panels: the garment's own median colour, no smears from the photo's edge
    fill = np.broadcast_to(np.median(out[inner], 0), out.shape)
out = np.where(inner[..., None], out, fill)
out = out * float(__import__('os').environ.get('DARK', '0.8'))
out = np.clip(out, 0, 1) ** (1 / 2.2)
cv2.imwrite(f'{W}/garments/{gid}_albedo2.jpg', (out * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
# normal from the fine detail only
h = cv2.GaussianBlur(np.where(inner, np.log(np.maximum(detail, 1e-3)), 0).astype(np.float32), (0, 0), 1.2)
gx = cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3)
s = 2.5; n = np.dstack([-gx * s, gy * s, np.ones_like(h)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
cv2.imwrite(f'{W}/garments/{gid}_normal2.jpg', (((n[..., ::-1] + 1) / 2) * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
print('ok', target)
small = cv2.resize((out * 255).astype(np.uint8), (1024, 512)); cv2.imwrite('/tmp/ja2.jpg', small)
cv2.imwrite('/tmp/ja2crop.jpg', (out[200:1000, 300:1100] * 255).astype(np.uint8))
