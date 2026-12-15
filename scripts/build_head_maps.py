"""Build the homepage head textures offline from studio photography: colour, cut-out, depth, normals and the hover shadow.

The engine draws the head as a displaced, alpha-cut, lit plane: depth -> displacement (scale 0.25), alpha -> cut-out,
normal -> lighting, diffuse -> colour; when the helmet is hovered, the neck reads the hover shadow. Every map is
generated from the same registered portrait.

Shape comes from Microsoft DAViD (ICCV 2025), a portrait model that predicts relative depth, surface normals and a
soft foreground mask from one photograph. It runs twice: on the whole head-and-shoulders canvas for the global shape
(crown, ears, neck, collar) and on a close-up of the face, whose result is fused into the global one through a
feathered face mask. For the default build, the 2026 head portrait (1080x1920) is joined along a natural under-jaw/collar
seam to the 2025 full-shoulder suit cut-out. Real studio skin tone and texture stay (no smoothing, no retouching), with
a subtle large-scale shading balance (delitStrength, default 0.08), soft midtone face fill (up to 0.18), and under-eye/socket shadow lift (up to 0.24) to
preserve catchlights. Three map layers are added: restrained luminance micro-detail on the normals (hair, brows, lashes,
stubble and subtle band-pass micro-relief on skin; eyeballs, lips and suit protected so nothing printed on the chest is
embossed), a roughness map that is glossy on the eyeballs only (the engine light puts a catchlight in the eyes, skin,
hair and suit stay matte), the helmet's shadow on the neck and collar for the hover state, and an sRGB-encoded depth
calibrated to the ranges measured on the reference site's head maps.

Registration is by MediaPipe face landmarks: the eye line is levelled, then the eye anchor and the face width are
placed on fixed canvas points, so the eyes meet the visor and the chin the chin pad.

Normal polarity is checked offline and written into params.json. The reference site's own head maps are the
yardstick: there the red channel follows +dz/dx (the map is mirrored across X, so that the engine's point light,
which sits at the viewer's left, re-lights the side the photograph was lit from) and the green channel follows
+dz/dy (green above 128 faces up, towards the sky light). This build mirrors its normals when the photograph was lit
from the viewer's right, as the reference was, and is checked against its own depth the same way.

Environment (kept apart from the site dependencies):
    python3.12 -m venv .venv-maps && .venv-maps/bin/python -m pip install -r requirements-head-maps.txt
Run it with -I, because it reads downloaded model files:
    .venv-maps/bin/python -I scripts/build_head_maps.py [--portrait assets/source/portraits-candidates/f1-2025-front-rgba.png]

Downloaded models (not committed; fetched on first use and checked against the recorded hashes):
    MediaPipe face landmarker  https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
                               sha256 64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff
    DAViD multi-task ViT-L/16  https://facesyntheticspubwedata.z6.web.core.windows.net/iccv-2025/models/multi-task-model-vitl16_384.onnx
                               md5 cb446197401714b1bd2830e5443d9789 (the download server's Content-MD5)
                               sha256 cf993e33ac7d6acac642c59b1512bdf97cd576975e93fe5c9697f3425023b6c1 (recorded at the first download, after that check)

Output: public/max/head-webp-<content hash>/ (diffuse, alpha, depth, normal, roughness, shadow-softer-edit,
params.json). The hash is written into public/texture-bridge.js, because /max/ is served with a long cache and the
directory name has to change with the content.
"""
import argparse
import hashlib
import http.client
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

os.environ.setdefault('GLOG_minloglevel', '2')
ROOT = Path(__file__).resolve().parents[1]
MODEL_URL = 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task'
MODEL_SHA256 = '64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff'
MODEL = ROOT / 'assets/source/face-landmarker/face_landmarker.task'
DAVID_URL = 'https://facesyntheticspubwedata.z6.web.core.windows.net/iccv-2025/models/multi-task-model-vitl16_384.onnx'
DAVID_BYTES = 1380619058
DAVID_MD5 = 'cb446197401714b1bd2830e5443d9789'
DAVID_SHA256 = 'cf993e33ac7d6acac642c59b1512bdf97cd576975e93fe5c9697f3425023b6c1'
DAVID = ROOT / 'assets/source/david-models/multi-task-model-vitl16_384.onnx'
PORTRAITS = ROOT / 'assets/source/portraits-candidates'
DEFAULT_PORTRAIT = PORTRAITS / 'rb-2026-kxube9.png'
DEFAULT_SHOULDERS = PORTRAITS / 'f1-2025-front-rgba.png'
REFERENCE = ROOT / 'public/gl/textures/head/webp'      # the reference site's head maps: the yardstick for depth and polarity
BRIDGE = ROOT / 'public/texture-bridge.js'
MANIFEST = ROOT / 'assets-manifest.json'
RESEARCH = ROOT / 'docs/research/head-maps.json'
HEAD_DIR = 'head-webp-'

N = 2048                                    # head texture canvas: the plane's UV square
DEPTH_N = 1024                              # the mesh is 256 x 256 segments, so the depth map needs less
DISPLACEMENT = 0.25                         # engine displacementScale; z below is in these units
FACE_WIDTH = 645.0                          # px between the cheeks' outermost landmarks (234 and 454) on the canvas
EYE_ANCHOR = (1022.0, 950.0)                # canvas point the eye line meets: eyes under the visor, chin in the chin pad
FACE_CROP = 1.45                            # side of the close-up pass, in face widths
FUSE_SIGMA = 0.08                           # feather of the face mask, in face widths
BACKDROP = 215                              # canvas backdrop the portrait is composited on for the model
EDGE_FALL = 15.0                            # px over which the depth returns to the plane outside the silhouette
# Depth, measured on the reference site head maps with the landmarks and regions this build uses (displacement units).
CORE_QUANTILES = [(5, 0.0761), (25, 0.0932), (50, 0.1018), (75, 0.1072), (95, 0.1141)]   # percentiles inside the face oval
Z_NOSE, Z_CEILING, Z_RIM = 0.1255, 0.130, 0.010      # nose tip (0.123-0.128 on the reference), ceiling, rim of the head
Z_NECK, Z_COLLAR, Z_CHEST = 0.040, 0.040, 0.058      # neck rows, collar row, chest 0.6 face widths below the collar
Z_SHOULDER_MEDIAN = 0.046                            # median of everything below the collar (0.045-0.062 on the reference)
CHEST_RISE, BODY_FALLOFF = 0.60, 4.0                 # face widths over which the chest comes forward; falloff of what recedes from a row's centre
# Weight of the luminance micro-detail normals. Suit gets none (nothing printed on the chest is embossed); skin gets
# subtle band-pass micro-relief, hair/brows/stubble more, and eyeballs/lips are protected.
DETAIL_SKIN, DETAIL_STUBBLE, DETAIL_HAIR, DETAIL_SUIT = 0.14, 0.10, 0.38, 0.0
DETAIL_EYE_BROW, DETAIL_LIPS = 0.22, 0.04   # eyelids/brows protected around eyeballs; lips protected from harsh bump
EYE_ROUGHNESS = 24                         # 8-bit roughness of the eyeballs (0.094); everything else stays matte (255)
EYE_INSET, EYE_FEATHER = 2.0, 2.0          # px the eyeball masks stay inside the eyelid contours, and their feather
DEFAULT_NORMAL_XY_GAIN = 0.48              # tilt strength of the predicted normals (sculptural relief inside 17.0-20.5 deg gate)
DEFAULT_DELIT_STRENGTH = 0.08              # subtle large-scale shading balance (0-0.2), keeping real studio RGB and skin texture
HEMI, POINT, POINT_AT = 2.5, 2.5, (-0.75, 0.2, 0.4)           # the engine's light rig: sky from above, one point light
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150,
        136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
FOREHEAD_TOP = [234, 127, 162, 21, 54, 103, 67, 109, 10, 338, 297, 332, 284, 251, 389, 356, 454]      # hairline, left to right
JAW = [454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234]   # right to left
FOREHEAD = [10, 151, 9, 107, 105, 66, 63, 70, 46, 53, 52, 55, 65, 285, 295, 282, 283, 276, 300, 293, 334, 296, 336]
EYES = [[33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161],       # eyelid contours: lower arc, then upper arc
        [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466]]
BROWS = [[70, 63, 105, 66, 107, 55, 65, 52, 53, 46], [336, 296, 334, 293, 300, 285, 295, 282, 283, 276]]
LIPS = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
# Shadow of the helmet's chin bar: darkness below the jaw line (face widths below it, darkness). The reference site
# darkens the neck and collar to a ratio of 0.30-0.65 from the chin down to the collar row + 120 px; the face stays 1.00.
SHADOW_PROFILE = [(0.0, 0.0), (0.04, 0.22), (0.09, 0.41), (0.14, 0.53), (0.20, 0.61), (0.26, 0.65), (0.32, 0.67)]
SHADOW_HOLD = 120.0                         # px below the collar row the shadow keeps its strength before it fades
SHADOW_FADE = 0.38                          # face widths over which it fades out below that
SHADOW_HALF_WIDTH = (0.40, 0.72)            # face widths from the face mid-line: full strength inside, gone outside
FILES = ('diffuse', 'alpha', 'depth', 'normal', 'roughness', 'shadow-softer-edit')
LOSSLESS = ('alpha', 'depth', 'normal', 'roughness')
QUALITY = {'diffuse': 92, 'shadow-softer-edit': 90}
METHODS = {
    'diffuse': 'The registered portrait (for default build, 2026 head joined at natural under-jaw/collar seam to 2025 neck/shoulders; premultiplied resampling, 16 px colour bleed under transparent pixels). Studio skin tone and texture kept (no smoothing, no retouching) with subtle large-scale shading balance and mild eye-socket shadow lift.',
    'alpha': 'Opacity: the cut-out channel the photograph brings, resampled in premultiplied form. For a photograph on a backdrop: the DAViD portrait mask, corrected along its own contour by the colour edge between backdrop and subject. Nothing is drawn that is not in the photograph.',
    'depth': 'Relative depth predicted by Microsoft DAViD (whole canvas plus a face close-up fused through a feathered face mask), calibrated to the depth ranges measured on the reference site head maps, sRGB-encoded for the engine displacement. A prediction, not a scan.',
    'normal': 'Surface normals predicted by Microsoft DAViD (two passes fused), X mirrored when the photograph was lit from the viewer right so the engine light agrees with the photograph, tilt at configurable normalXyGain (default 0.48), plus restrained luminance micro-detail on hair, brows, lashes, stubble and subtle band-pass micro-relief on skin (eyeballs, lips and suit protected so nothing printed on the chest is embossed). A prediction, not a scan.',
    'roughness': 'Catchlight map: roughness 24/255 (0.094) inside the eyelid contours of the MediaPipe landmarks, inset 2 px and feathered 2 px; 1.0 everywhere else, so that skin, hair and suit stay matte and only the eyes take a highlight from the engine light.',
    'shadow-softer-edit': 'Helmet hover diffuse with chin-bar shadow and, for the default portrait, extended inner collar sampled from the suit.',
    'params': 'Landmarks, rows, depth calibration, fusion coefficients, light direction, mirror flag, polarity checks, model and source hashes and metrics of the head texture build.',
}
# Acceptance (displacement units): ranges measured on the reference site head maps, on the alpha > 0.5 subject.
ACCEPTANCE = {'noseTipZ': (0.123, 0.128), 'faceZP50': (0.098, 0.105), 'neckZP50': (0.032, 0.048), 'shoulderZP50': (0.045, 0.062),
              'maxZ': (0.0, 0.145), 'shadowBandP50': (0.35, 0.65), 'shadowBandP10': (0.25, 0.40)}
LIMITS = {'noseAboveForehead': 0.018, 'faceShadowP50': 0.995}
# Tilt of the normals inside the face at the default gain: the reference site's head maps (docs/MV33首页真实感二期深度升级执行文档.md, WS-A5).
FACE_TILT = (17.0, 20.5)


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def download(url, target, size=None, attempts=8):
    """Stream a file to target's .part, resuming what an earlier run left; the caller checks the hashes before use."""
    part = target.with_name(target.name + '.part')
    for attempt in range(1, attempts + 1):
        have = part.stat().st_size if part.exists() else 0
        if size and have >= size:
            return
        request = urllib.request.Request(url, headers={'Range': f'bytes={have}-'} if have else {})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                resumed = bool(have) and response.status == 206     # a server that ignores the range sends the whole file
                with open(part, 'ab' if resumed else 'wb') as out:
                    while True:
                        block = response.read(4 << 20)
                        if not block:
                            break
                        out.write(block)
            return
        except (OSError, http.client.HTTPException) as error:
            if attempt == attempts:
                raise
            print(f'download interrupted ({error}); resuming', flush=True)
            time.sleep(5)


def ensure_model():
    """Download the landmarker model on first use; never use a file that does not match the recorded hash."""
    if not MODEL.exists():
        MODEL.parent.mkdir(parents=True, exist_ok=True)
        download(MODEL_URL, MODEL)
        part = MODEL.with_name(MODEL.name + '.part')
        if sha256_file(part) != MODEL_SHA256:
            part.unlink()
            sys.exit(f'downloaded model does not match sha256 {MODEL_SHA256}')
        part.rename(MODEL)
    if sha256_file(MODEL) != MODEL_SHA256:
        sys.exit(f'{MODEL} does not match sha256 {MODEL_SHA256}: delete it and run again')
    return MODEL


def david_digests(path):
    md5, sha256 = hashlib.md5(), hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(8 << 20), b''):
            md5.update(block)
            sha256.update(block)
    return md5.hexdigest(), sha256.hexdigest()


def ensure_david():
    """Download DAViD on first use (1.38 GB, resumable) into its own directory; never use a file that does not match
    the size, MD5 and SHA-256 recorded above."""
    if not DAVID.exists():
        DAVID.parent.mkdir(parents=True, exist_ok=True)
        part = DAVID.with_name(DAVID.name + '.part')
        download(DAVID_URL, DAVID, DAVID_BYTES)
        if not part.exists() or part.stat().st_size != DAVID_BYTES or david_digests(part) != (DAVID_MD5, DAVID_SHA256):
            part.unlink(missing_ok=True)
            sys.exit('the DAViD download does not match the recorded size, MD5 and SHA-256: run again')
        part.rename(DAVID)
    if DAVID.stat().st_size != DAVID_BYTES or david_digests(DAVID) != (DAVID_MD5, DAVID_SHA256):
        sys.exit(f'{DAVID} does not match the recorded size, MD5 and SHA-256: delete it and run again')
    return DAVID


def load_portrait(path):
    """The photograph as RGBA, whether it brings its own cut-out, and the backdrop colour when it does not."""
    image = Image.open(path)
    native = 'A' in image.getbands() or (image.mode == 'P' and 'transparency' in image.info)
    photo = image.convert('RGBA')
    if native and photo.getchannel('A').getextrema()[0] < 255:
        return photo, True, None
    rgb = np.asarray(photo.convert('RGB'), dtype=np.float32) / 255.0
    h, w = rgb.shape[:2]
    frame = np.concatenate([rgb[:h // 40].reshape(-1, 3), rgb[-h // 40:].reshape(-1, 3), rgb[:, :w // 40].reshape(-1, 3), rgb[:, -w // 40:].reshape(-1, 3)])
    return photo, False, np.median(frame, axis=0).astype(np.float32)


def detect_landmarks(photo, model):
    """MediaPipe FaceLandmarker: 478 points in portrait pixels. A tall standing photograph is also tried as its top
    square, where the face is large enough for the detector."""
    import mediapipe as mp
    from mediapipe.tasks import python as mpp
    from mediapipe.tasks.python import vision
    flat = Image.new('RGBA', photo.size, (128, 128, 128, 255))
    flat.alpha_composite(photo)
    options = vision.FaceLandmarkerOptions(base_options=mpp.BaseOptions(model_asset_path=str(model)), num_faces=1)
    detector = vision.FaceLandmarker.create_from_options(options)
    width, height = flat.size
    found = None
    for x0, y0, x1, y1 in ((0, 0, width, height), (0, 0, width, min(height, width))):
        rgb = np.ascontiguousarray(np.asarray(flat.convert('RGB').crop((x0, y0, x1, y1))))
        result = detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        if result.face_landmarks:
            w, h = x1 - x0, y1 - y0
            found = np.array([[x0 + p.x * w, y0 + p.y * h] for p in result.face_landmarks[0]], np.float32)
            break
    detector.close()
    if found is None:
        sys.exit('no face found in the portrait')
    return found


def f32(array):
    return np.ascontiguousarray(array, dtype=np.float32)


def blur(array, sigma):
    return cv2.GaussianBlur(f32(array), (0, 0), sigma)


def erode(mask, px):
    return cv2.erode(f32(mask), np.ones((max(1, int(px) | 1),) * 2, np.uint8)) > .5


def smooth_step(edge0, edge1, value):
    t = np.clip((value - edge0) / np.maximum(1e-6, edge1 - edge0), 0.0, 1.0)      # edges may be arrays
    return t * t * (3 - 2 * t)


def linear_to_srgb(value):
    """Linear [0, 1] -> sRGB encoded, the transfer the engine undoes when it reads a colour texture."""
    value = np.clip(value, 0.0, 1.0)
    return np.where(value <= .0031308, value * 12.92, 1.055 * np.power(value, 1 / 2.4) - .055)


def srgb_to_linear(value):
    return np.where(value <= .04045, value / 12.92, ((value + .055) / 1.055) ** 2.4)


def luminance(rgb):
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def correlation(a, b, mask):
    a, b = np.broadcast_to(f32(a), mask.shape)[mask].astype(np.float64), np.broadcast_to(f32(b), mask.shape)[mask].astype(np.float64)
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / max(1e-12, np.sqrt((a * a).sum() * (b * b).sum())))


def register(photo, points, args, native, backdrop):
    """Portrait -> head canvas. The eye line is levelled, then the eye anchor and the face width go to fixed canvas
    points. Returns float opacity and straight colour (0..1) on the canvas and the landmarks on it. Resampling is
    premultiplied: interpolating the straight colour of a cut-out draws a dark fringe around head and shoulders."""
    width, height = photo.size
    left, right = points[33], points[263]
    roll = float(np.arctan2(right[1] - left[1], right[0] - left[0]))            # image y points down
    cos, sin = float(np.cos(roll)), float(np.sin(roll))
    turn = np.float32([[cos, sin], [-sin, cos]])                                 # portrait -> levelled, about the anchor
    anchor = (float(points[[1, 168, 152], 0].mean()), float(points[[33, 263], 1].mean()))   # face mid-line, eye line
    levelled = (points - np.float32(anchor)) @ turn.T
    face_width = float(levelled[454, 0] - levelled[234, 0])
    scale = args.face_width_px / face_width
    offset = np.float32(args.eye_anchor)
    matrix = np.float32([[cos, -sin], [sin, cos]]) / scale                       # canvas -> portrait
    translation = np.float32(anchor) - matrix @ offset
    corners = np.float32([[0, 0], [N, 0], [0, N], [N, N]]) @ matrix.T + translation
    margin = 8
    x0, y0 = np.maximum(np.floor(corners.min(axis=0)).astype(int) - margin, 0)
    x1, y1 = np.minimum(np.ceil(corners.max(axis=0)).astype(int) + margin, [width, height])
    translation = translation - np.float32([x0, y0])                            # source coordinates -> window coordinates
    matrix = np.float32([[matrix[0, 0], matrix[0, 1], translation[0]], [matrix[1, 0], matrix[1, 1], translation[1]]])
    pixels = np.asarray(photo, dtype=np.float32) / 255.0
    if native:
        pre = np.concatenate([pixels[..., :3] * pixels[..., 3:4], pixels[..., 3:4]], axis=2)
    else:
        pre = np.concatenate([pixels[..., :3], np.ones_like(pixels[..., :1])], axis=2)
    warped = cv2.warpAffine(np.ascontiguousarray(pre[y0:y1, x0:x1]), matrix, (N, N), flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT, borderValue=0)   # M is given as canvas -> portrait
    alpha = np.clip(warped[..., 3], 0, 1)
    rgb = np.clip(warped[..., :3] / np.maximum(alpha, 1e-4)[..., None], 0, 1)
    if not native:                                                               # outside the photograph: its backdrop
        rgb[alpha < .5] = backdrop
        alpha[:] = 1
    info = {'rollDeg': round(float(np.degrees(roll)), 3), 'scale': round(scale, 5), 'sourceWindow': [int(x0), int(y0), int(x1), int(y1)],
            'nativeFaceWidthPx': round(face_width, 2)}
    return f32(alpha), f32(rgb), f32(offset + levelled * scale), info


def david_infer(session, bgr):
    """DAViD on one BGR image: relative depth (nearer is larger), unit normals and a soft foreground mask, each at the
    image's own size. Official preprocessing: centred square padding with replicated borders, halved while the side is
    over 1536, linear to 512 x 512, BGR floats in [0, 1] without mean or std."""
    h, w = bgr.shape[:2]
    side = max(h, w)
    top, left = (side - h) // 2, (side - w) // 2
    padded = cv2.copyMakeBorder(bgr, top, side - h - top, left, side - w - left, cv2.BORDER_REPLICATE)
    while padded.shape[0] > 1536:
        padded = cv2.pyrDown(padded)
    tensor = cv2.resize(padded, (512, 512), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0
    depth, normal, alpha = session.run(None, {session.get_inputs()[0].name: np.ascontiguousarray(tensor.transpose(2, 0, 1)[None])})

    def back(array, interpolation):
        full = cv2.resize(array[0].astype(np.float32), (padded.shape[1], padded.shape[0]), interpolation=interpolation)
        return cv2.resize(full[top:top + h, left:left + w], (w, h), interpolation=interpolation)

    # The mask comes back as a plain two-dimensional image: OpenCV drops a singleton channel when it resizes, so
    # taking channel 0 afterwards would read the first column of the picture instead.
    normals = back(normal.transpose(0, 2, 3, 1), cv2.INTER_CUBIC)
    normals /= np.linalg.norm(normals, axis=2, keepdims=True) + 1e-8
    mask = back(np.ascontiguousarray(alpha.transpose(0, 2, 3, 1))[..., :1], cv2.INTER_LINEAR)
    return -back(depth, cv2.INTER_CUBIC), f32(normals), f32(np.clip(mask, 0, 1))


def silhouette_rows(alpha, y_chin, fw):
    """Rows of the cut-out: crown, narrowest row of the neck, and the collar, where the neck widens into the shoulders."""
    silhouette = alpha > .5
    occupied = np.nonzero(silhouette.any(axis=1))[0]
    y_top = float(occupied[0]) if len(occupied) else 0.0
    span = silhouette.sum(axis=1)
    low, high = int(y_chin + .10 * fw), int(min(N - 1, y_chin + 1.1 * fw))
    y_neck = y_collar = float(high)
    if high - low >= 8:
        y_neck = float(low + int(np.argmin(span[low:high])))
        wider = np.nonzero(span[int(y_neck):high] > 1.22 * max(1, int(span[int(y_neck)])))[0]
        y_collar = float(int(y_neck) + int(wider[0])) if len(wider) else float(high)
    return y_top, y_neck, y_collar


def row_median(values, mask):
    """Median of values over the mask, per row; rows the mask does not touch are NaN."""
    out = np.full(values.shape[0], np.nan, np.float32)
    for y in np.nonzero(mask.any(axis=1))[0]:
        out[y] = np.median(values[y][mask[y]])
    return out


def smooth_rows(profile, sigma):
    """Fill the rows a profile does not cover from its nearest defined row, then smooth it vertically."""
    defined = ~np.isnan(profile)
    if not defined.any():
        return np.zeros_like(profile)
    index = np.arange(profile.size)
    filled = np.interp(index, index[defined], profile[defined]).astype(np.float32)
    return cv2.GaussianBlur(filled[:, None], (0, 0), sigma, borderType=cv2.BORDER_REPLICATE)[:, 0]


def orient_normals(normals, g, rows, cols):
    """DAViD's axes are read from its own output instead of being assumed: the cheeks' normals point away from the
    face mid-line, what is on top (shoulders, else crown) faces up, and the visible surface faces the viewer."""
    subject, cx, fw = g['subject'], g['cx'], g['faceWidth']
    inner = erode(subject, 41)
    cheeks = inner & (np.abs(rows - g['eyeY']) < .25 * fw) & (np.abs(cols - cx) < .42 * fw)
    shoulder = inner & (rows > g['yCollar'] + .05 * fw)
    crown = inner & (rows < g['P'][10, 1] - .25 * fw)
    upper = shoulder if shoulder.sum() > 4000 else crown
    under = inner & (rows > g['yChin'] + .03 * fw) & (rows < g['yChin'] + .16 * fw) & (np.abs(cols - cx) < .28 * fw)
    mean = lambda image, mask: round(float(image[mask].mean()), 3) if mask.sum() > 200 else None
    report = {'cheeksXOutward': round(correlation(normals[..., 0], cols - cx, cheeks), 3), 'upperBodyMeanY': mean(normals[..., 1], upper),
              'underChinMeanY': mean(normals[..., 1], under), 'towardViewerShare': round(float((normals[..., 2][subject] > 0).mean()), 4)}
    flipped = []
    if report['cheeksXOutward'] < 0:
        normals[..., 0] *= -1
        flipped.append('x')
    if report['upperBodyMeanY'] is not None and report['upperBodyMeanY'] < .1:
        normals[..., 1] *= -1
        flipped.append('y')
    if report['towardViewerShare'] < .5:
        normals *= -1
        flipped.append('z')
    report.update({'flippedAxes': flipped, 'frame': 'x to the right, y up, z towards the viewer'})
    return normals, report


def matte_backdrop(rgb, soft, backdrop):
    """Opacity and clean colour for a photograph taken on a backdrop (plain, gradient or with soft streaks).

    The model's mask says where the contour is. Inside its transition band, and only there, the colour edge decides: a
    pixel is read as a mix of the backdrop colour behind it and of the subject colour just inside, both read from
    nearby pixels the model is sure about. Where subject and backdrop do not separate along the contour, the model's
    contour stands as it is. Returns the opacity, the unmixed colour, the backdrop colour behind every pixel and a report."""
    soft = f32(np.clip(soft, 0, 1))
    plain = f32(smooth_step(.25, .75, soft))
    sure_out, core_in = soft < .05, erode(soft > .95, 13)
    band = ~((soft < .05) | (soft > .95))
    weight = blur(f32(sure_out), .03 * N)                                       # how much sure backdrop lies behind the pixel
    field = np.stack([blur(rgb[..., c] * sure_out, .03 * N) for c in range(3)], axis=2) / np.maximum(weight, 1e-3)[..., None]
    field = f32(np.where((weight > .05)[..., None], field, backdrop))
    alpha = plain
    report = {'refined': False, 'bandShare': round(float(band.mean()), 5)}
    if band.any():
        distance = np.sqrt(((rgb - field) ** 2).sum(axis=2))                    # how much subject colour the pixel holds
        inner_weight = blur(f32(core_in), 10)
        inner = blur(distance * core_in, 10) / np.maximum(inner_weight, 1e-3)   # the subject's own distance from the backdrop, just inside
        inner = np.where(inner_weight > .02, inner, float(np.median(distance[core_in])) if core_in.any() else 1.0)
        near = sure_out & (cv2.dilate(f32(band), np.ones((25, 25), np.uint8)) > 0)
        edge = band & (weight > .1) & (inner_weight > .02)                      # on a real contour, backdrop and subject both near
        deviation = float(np.percentile(distance[near], 90)) if near.any() else 0.0          # the backdrop's own variation
        contrast = float(np.percentile(inner[edge], 10)) if int(edge.sum()) > 500 else 0.0  # the weakest stretch of the contour
        report.update({'backdropDeviation': round(deviation, 4), 'subjectContrastP10': round(contrast, 4), 'edgePixels': int(edge.sum())})
        if contrast > 2.5 * max(deviation, .02):                                # the subject stands out from the backdrop's variation
            colour = np.clip((distance - deviation) / np.maximum(inner - deviation, 1e-3), 0, 1)
            alpha = f32(np.clip(blur(np.where(band, colour, soft), .8), 0, 1))
            report['refined'] = True
    solid = alpha > .5
    clean = np.clip((rgb - (1 - alpha)[..., None] * field) / np.maximum(alpha, .5)[..., None], 0, 1)   # unmixed where the subject is solid
    # Blue or warm-yellow despill in the transition band: hair strands lit by the backdrop keep its tint after unmixing.
    red, green, blue_channel = (clean[..., i] for i in range(3))
    trans = (alpha > .02) & (alpha < .98)
    blue_fringe = (field[..., 2] > 1.15 * np.maximum(field[..., 0], field[..., 1])) & trans
    capped_blue = np.minimum(blue_channel, 0.55 * red + 0.45 * green + .04)
    yellow_fringe = (np.minimum(field[..., 0], field[..., 1]) > 1.35 * field[..., 2] + .05) & trans
    solid_bleed = edge_bleed(clean, f32(alpha > .90), 24)
    report['despill'] = {'fringePixels': int((blue_fringe | yellow_fringe).sum()),
                         'meanCut': round(float((blue_channel - capped_blue)[blue_fringe].mean()), 4) if blue_fringe.any() else 0.0}
    clean[..., 2] = np.where(blue_fringe, capped_blue, blue_channel)
    if yellow_fringe.any():
        # Replace yellow-contaminated transition fringe colour with the clean solid interior hair/skin colour.
        clean[yellow_fringe] = 0.25 * clean[yellow_fringe] + 0.75 * solid_bleed[yellow_fringe]
    clean = edge_bleed(clean, f32(solid), 24)                                          # fringe pixels take the colour of the solid subject
    return alpha, clean, field, report


def eye_roughness_map(P):
    """Roughness (8-bit) that is glossy on the eyeballs only: the eyelid contours of the landmarks, inset so that
    lashes and lid skin stay out, feathered; 255 (fully matte) everywhere else."""
    eyeballs = np.zeros((N, N), np.uint8)
    for indices in EYES:
        cv2.fillPoly(eyeballs, [np.round(P[indices]).astype(np.int32)], 255)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(2 * EYE_INSET) | 1,) * 2)
    eyeballs = cv2.erode(eyeballs, kernel)
    glossy = blur(eyeballs / 255.0, EYE_FEATHER)
    roughness = np.uint8(np.clip(255 - (255 - EYE_ROUGHNESS) * glossy + .5, 0, 255))
    return roughness, int((eyeballs > 0).sum())


def edge_bleed(rgb, alpha, px=16):
    """Carry the colour of the cut-out px into the fully transparent pixels, so that filtered sampling along hair and
    ears mixes in colour instead of black."""
    out, known = rgb.copy(), alpha > .02
    weight = f32(known)
    for _ in range(px):
        total = cv2.blur(out * weight[..., None], (3, 3), borderType=cv2.BORDER_REPLICATE)
        count = cv2.blur(weight, (3, 3), borderType=cv2.BORDER_REPLICATE)
        fill = ~known & (weight < .5) & (count > 1e-4)
        out[fill] = total[fill] / count[fill][:, None]
        weight[fill] = 1
    return out


def jaw_contour(P):
    jaw_x, jaw_y = P[JAW, 0][::-1], P[JAW, 1][::-1]
    order = np.argsort(jaw_x)
    jaw_x, jaw_y = jaw_x[order], jaw_y[order]
    keep = np.concatenate([[True], np.diff(jaw_x) > .5])
    return np.interp(np.arange(N), jaw_x[keep], jaw_y[keep]).astype(np.float32)[None, :]   # jaw line, per column


def shadow_map(P, alpha, fw, y_chin, y_collar, rows, cols):
    """Darkness (0 = none) of the hovered helmet's chin bar: it starts under the jaw line, follows its curve, is
    strongest over the neck and fades out below the collar. Its lateral extent is the neck, not the shoulders."""
    line = jaw_contour(P)
    below = rows - line                                                                    # px below it
    ramp = np.interp(below, [d * fw for d, _ in SHADOW_PROFILE], [s for _, s in SHADOW_PROFILE]) * (below > 0)
    end = line + (y_collar - y_chin) + SHADOW_HOLD                                          # where it starts fading, per column
    ramp *= 1 - smooth_step(end, end + SHADOW_FADE * fw, rows)
    lateral = 1 - smooth_step(SHADOW_HALF_WIDTH[0] * fw, SHADOW_HALF_WIDTH[1] * fw, np.abs(cols - P[[1, 168, 152], 0].mean()))
    return f32(ramp * lateral * smooth_step(.02, .5, alpha))


def extend_collar_for_hover(diffuse, alpha, P, fw, cx, y_chin, y_collar, rows, cols):
    """For the default composite hover map only: extend the unbranded white inner-collar fabric from the collar top up
    to the jaw curve so no bare neck skin shows under the helmet, while keeping the collar logo and navy suit intact."""
    # Work only on the neck. Use a narrow strip of white fabric above the print,
    # interpolating its lighting across columns where the collar is in shadow.
    y0 = max(0, round(y_chin - .30 * fw))
    y1 = min(N, round(y_collar + .12 * fw))
    x0 = max(0, round(cx - .50 * fw))
    x1 = min(N, round(cx + .50 * fw))
    image = diffuse[y0:y1, x0:x1]
    opacity = alpha[y0:y1, x0:x1]
    y = rows[y0:y1]
    x = cols[:, x0:x1]
    lum = luminance(image)
    white = (np.ptp(image, axis=2) < .08) & (lum > .36) & (opacity > .5) & (y > y_chin + .03 * fw)
    valid = white.any(axis=0) & (np.abs(x[0] - cx) < .45 * fw)
    if not valid.any():
        raise ValueError('No white inner collar found for helmet hover')
    top = np.interp(x, x[0, valid], y0 + white.argmax(axis=0)[valid]).astype(np.float32)
    top = cv2.blur(top, (21, 1))
    samples = white & (y >= top + 2) & (y <= top + 16)
    counts = samples.sum(axis=0)
    valid = counts >= 2
    if not valid.any():
        raise ValueError('No unbranded fabric samples for helmet hover')
    colors = (image * samples[..., None]).sum(axis=0)[valid] / counts[valid, None]
    fabric = np.stack([np.interp(x, x[0, valid], channel) for channel in colors.T], axis=-1)
    fabric = cv2.GaussianBlur(f32(fabric), (45, 1), 0)

    # Reflect the small weave sample at its boundaries to avoid tile seams.
    cy = int(round(top[0, round(cx) - x0] + 8))
    mid = round(cx)
    patch = diffuse[cy - 6:cy + 6, mid - 40:mid + 40]
    weave = patch - cv2.GaussianBlur(patch, (9, 9), 0)
    weave = cv2.copyMakeBorder(weave, 0, y1 - y0 - len(patch), 0, x1 - x0 - patch.shape[1], cv2.BORDER_REFLECT)
    fabric = np.clip(fabric + .45 * weave, 0, 1)

    jaw = jaw_contour(P)[:, x0:x1]
    navy = (lum < .16) & (image[..., 2] >= image[..., 0] - .01)
    mask = smooth_step(jaw - 6, jaw + 4, y) * (1 - smooth_step(top + 2, top + 10, y))
    mask *= (1 - smooth_step(.445 * fw, .475 * fw, np.abs(x - cx))) * (1 - blur(f32(navy), 2.5))
    mask *= smooth_step(.02, .5, opacity)
    result = diffuse.copy()
    result[y0:y1, x0:x1] = image + (fabric - image) * mask[..., None]
    return result


def engine_shade(normals, z, rows, cols):
    """Grey probe with the engine's light rig over the displaced plane: sky light from above and one point light at the
    viewer's upper left. It backs the polarity checks and the review images; it is not the engine."""
    x, y, _ = np.broadcast_arrays(cols / N - .5, .5 - rows / N, z)          # plane units, y up
    to_light = np.stack([POINT_AT[0] - x, POINT_AT[1] - y, POINT_AT[2] - z], axis=2)
    distance2 = (to_light ** 2).sum(axis=2)
    to_light /= np.sqrt(distance2)[..., None] + 1e-8
    return HEMI * (.5 * normals[..., 1] + .5) + POINT * np.clip((normals * to_light).sum(axis=2), 0, 1) / np.maximum(distance2, 1e-3)


def reference_polarity():
    """The reference site's head maps under the measurements this build checks itself with: red against +dz/dx, green
    against +dz/dy, from the depth map each is compared with."""
    try:
        alpha = np.asarray(Image.open(REFERENCE / 'alpha.webp').convert('L')) > 127
        depth = np.asarray(Image.open(REFERENCE / 'depth.webp').convert('L'))
        normal = np.asarray(Image.open(REFERENCE / 'normal.webp').convert('RGB')).astype(np.float64) - 127.5
    except OSError:
        return None
    depth = cv2.resize(srgb_to_linear(np.asarray(depth, np.float32) / 255.0) * DISPLACEMENT, (N, N), interpolation=cv2.INTER_CUBIC)
    filled = blur(np.where(alpha, depth, 0).astype(np.float32), 6) / np.maximum(blur(f32(alpha), 6), 1e-3)
    dx = cv2.Sobel(filled, cv2.CV_32F, 1, 0, ksize=3) / 8 * N
    dy = cv2.Sobel(filled, cv2.CV_32F, 0, 1, ksize=3) / 8 * N
    inner = erode(alpha, 41)
    mask = inner & (np.hypot(dx, dy) < 2.0)
    cols = np.arange(N)[None, :]
    xs = np.nonzero(alpha.any(axis=0))[0]
    left = alpha & (cols < (xs.min() + xs.max()) / 2)
    right = alpha & ~left
    return {'redVsDzDx': round(correlation(normal[..., 0], dx, mask), 3), 'greenVsDzDy': round(correlation(normal[..., 1], dy, mask), 3),
            'leftMeanRed': round(float(normal[..., 0][left].mean() + 127.5), 1), 'rightMeanRed': round(float(normal[..., 0][right].mean() + 127.5), 1),
            'mirrored': bool(normal[..., 0][left].mean() > normal[..., 0][right].mean())}


def geometry(portrait_path, args):
    """Registration and the two DAViD passes, fused: the raw material of every map."""
    photo, native, backdrop = load_portrait(portrait_path)
    points = detect_landmarks(photo, ensure_model())
    alpha, rgb, P, registration = register(photo, points, args, native, backdrop)
    fw, cx = float(P[454, 0] - P[234, 0]), float(P[[1, 168, 152], 0].mean())
    y_chin = float(P[152, 1])
    g = {'alpha': alpha, 'rgb': rgb, 'P': P, 'faceWidth': fw, 'cx': cx, 'eyeY': float(P[[33, 263], 1].mean()), 'yChin': y_chin,
         'registration': registration, 'photoSize': list(photo.size), 'nativeAlpha': native, 'matte': None,
         'backdrop': None if backdrop is None else [round(float(v), 4) for v in backdrop]}
    rows = (np.arange(N, dtype=np.float32) + .5)[:, None]
    cols = (np.arange(N, dtype=np.float32) + .5)[None, :]

    import onnxruntime
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3
    providers = args.providers.split(',')
    session = onnxruntime.InferenceSession(str(ensure_david()), options, providers=providers)
    started = time.time()
    canvas = rgb if not native else rgb * alpha[..., None] + BACKDROP / 255.0 * (1 - alpha[..., None])
    depth_g, normal_g, soft = david_infer(session, np.ascontiguousarray(np.uint8(np.clip(canvas * 255 + .5, 0, 255))[..., ::-1]))
    if not native:                                                               # on a backdrop: opacity and clean colour from the model's mask and the colour edge
        g['alpha'], g['rgb'], _, g['matte'] = matte_backdrop(rgb, soft, backdrop)
        del _
    if Path(portrait_path).resolve() == DEFAULT_PORTRAIT.resolve():
        if not DEFAULT_SHOULDERS.is_file():
            sys.exit(f'missing required shoulders portrait: {DEFAULT_SHOULDERS}')
        sh_photo, sh_nat, sh_bg = load_portrait(DEFAULT_SHOULDERS)
        sh_pts = detect_landmarks(sh_photo, ensure_model())
        sh_alpha, sh_rgb, _, _ = register(sh_photo, sh_pts, args, sh_nat, sh_bg)
        # Eye registration leaves the necks offset. Match their centres immediately below the
        # ears, easing back to the original shoulder position before the collar starts.
        anchor = int(round(y_chin - .23 * fw))

        def neck_center(mask):
            band = mask[anchor - 4:anchor + 5] > .5
            left = band.argmax(axis=1)
            right = N - 1 - band[:, ::-1].argmax(axis=1)
            return float(np.median((left + right) * .5))

        offset = neck_center(sh_alpha) - neck_center(g['alpha'])
        shift = offset * (1 - smooth_step(anchor, y_chin, rows))
        source_x = f32(cols - .5 + shift)
        source_y = np.broadcast_to(rows - .5, source_x.shape)
        sh_color = cv2.remap(sh_rgb * sh_alpha[..., None], source_x, source_y, cv2.INTER_LINEAR)
        sh_alpha = cv2.remap(sh_alpha, source_x, source_y, cv2.INTER_LINEAR)
        sh_rgb = sh_color / np.maximum(sh_alpha[..., None], 1e-5)

        # Follow the jaw into the shadow and complete the outer blend above the collar.
        jaw_x, jaw_y = P[JAW, 0][::-1], P[JAW, 1][::-1]
        j_order = np.argsort(jaw_x)
        jx, jy = jaw_x[j_order], jaw_y[j_order]
        j_keep = np.concatenate([[True], np.diff(jx) > .5])
        jaw_curve = np.interp(np.arange(N, dtype=np.float32), jx[j_keep], jy[j_keep]).astype(np.float32)
        outer_start = anchor - .065 * fw
        lateral = smooth_step(.28 * fw, .39 * fw, np.abs(np.arange(N, dtype=np.float32) - cx))
        seam_y = (1 - lateral) * jaw_curve + lateral * outer_start
        seam_2d = seam_y[None, :]
        w_sh = smooth_step(seam_2d + 0.015 * fw, seam_2d + 0.115 * fw, rows)
        # Calibrate 2025 neck skin tone to match the 2026 under-jaw skin tone, fading out before the white collar.
        sh_lum = luminance(sh_rgb)
        sh_skin_mask = (sh_rgb[..., 0] > 1.08 * sh_rgb[..., 2]) & (sh_lum > 0.20) & (sh_alpha > 0.8)
        ref_band = (rows > seam_2d - 0.02 * fw) & (rows < seam_2d + 0.05 * fw) & (np.abs(cols - cx) < 0.22 * fw) & (g['alpha'] > 0.8) & (luminance(g['rgb']) > 0.15)
        tgt_band = (rows > seam_2d + 0.02 * fw) & (rows < seam_2d + 0.12 * fw) & (np.abs(cols - cx) < 0.22 * fw) & sh_skin_mask
        if ref_band.any() and tgt_band.any():
            ratio_rgb = np.clip(np.median(g['rgb'][ref_band], axis=0) / np.maximum(np.median(sh_rgb[tgt_band], axis=0), 1e-3), 0.82, 1.18)
            skin_fade = blur(f32(sh_skin_mask & (rows < y_chin + 0.25 * fw)), 8.0)[..., None]
            sh_rgb = np.clip(sh_rgb * (1.0 + skin_fade * (ratio_rgb - 1.0)), 0, 1)
        # Premultiplied-alpha composite for colour; inside the transition band (0 < w_sh < 1),
        # interpolate the signed distance fields of both alpha contours by w_sh with a narrow feather
        # so neck-width differences never leave semi-transparent notches on either side.
        a_lin = f32(np.clip(g['alpha'] * (1.0 - w_sh) + sh_alpha * w_sh, 0, 1))
        pre_out = g['rgb'] * (g['alpha'] * (1.0 - w_sh))[..., None] + sh_rgb * (sh_alpha * w_sh)[..., None]
        rgb_out = f32(np.clip(pre_out / np.maximum(a_lin, 1e-4)[..., None], 0, 1))

        def alpha_sdf(a):
            m = a > 0.5
            d_in = cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5)
            d_out = cv2.distanceTransform((~m).astype(np.uint8), cv2.DIST_L2, 5)
            return np.where(m, d_in - 0.5, -(d_out - 0.5)).astype(np.float32)

        sdf_blend = alpha_sdf(g['alpha']) * (1.0 - w_sh) + alpha_sdf(sh_alpha) * w_sh
        a_sdf = f32(smooth_step(-1.5, 1.5, sdf_blend))
        trans = (w_sh > 0.0) & (w_sh < 1.0)
        a_out = f32(np.where(trans, a_sdf, a_lin))
        fringe = trans & (a_out > 0.02) & (a_lin <= 0.02)
        if fringe.any():
            rgb_bled = edge_bleed(rgb_out, a_lin, px=4)
            rgb_out[fringe] = rgb_bled[fringe]
        g['alpha'] = a_out
        g['rgb'] = rgb_out
        g['shouldersSource'] = {'portrait': str(DEFAULT_SHOULDERS.resolve().relative_to(ROOT)), 'sha256': sha256_file(DEFAULT_SHOULDERS)}
        # Re-run global DAViD pass on the unified head+shoulders composite so depth & normals are coherent across the seam.
        canvas = g['rgb'] * g['alpha'][..., None] + BACKDROP / 255.0 * (1 - g['alpha'][..., None])
        depth_g, normal_g, _ = david_infer(session, np.ascontiguousarray(np.uint8(np.clip(canvas * 255 + .5, 0, 255))[..., ::-1]))
    g['yTop'], g['yNeck'], g['yCollar'] = silhouette_rows(g['alpha'], y_chin, fw)   # crown, neck and collar of the cut-out as built
    g['subject'] = g['alpha'] > .5
    normal_g, axes = orient_normals(normal_g, g, rows, cols)
    side = int(round(FACE_CROP * fw))
    crop_x, crop_y = int(round(cx)), int(round(.5 * (P[10, 1] + y_chin)))
    fx0, fy0 = min(max(crop_x - side // 2, 0), N - side), min(max(crop_y - side // 2, 0), N - side)
    depth_f, normal_f, _ = david_infer(session, np.ascontiguousarray(np.uint8(np.clip(canvas[fy0:fy0 + side, fx0:fx0 + side] * 255 + .5, 0, 255))[..., ::-1]))
    seconds = round(time.time() - started, 2)
    for axis in axes['flippedAxes']:
        normal_f[..., {'x': 0, 'y': 1, 'z': 2}[axis]] *= -1

    # Fusion through the feathered face mask: the close-up keeps its detail and takes over the low frequencies of the
    # global pass (normals), or is fitted to it by a straight line (depth).
    def polygon(indices, softness=0.0, grow=0.0):
        mask = np.zeros((N, N), np.uint8)
        cv2.fillPoly(mask, [np.round(P[indices]).astype(np.int32)], 255)
        if grow > 0:
            mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(2 * grow) | 1,) * 2))
        return blur(mask / 255.0, softness) if softness > 0 else f32(mask / 255.0)

    oval = polygon(OVAL)
    g.update({'polygon': polygon, 'faceSoft': polygon(OVAL, FUSE_SIGMA * fw, grow=.06 * fw),
              'core': erode(oval > .99, .04 * fw) & g['subject'], 'inner': erode(g['subject'], .06 * fw)})
    window = (slice(fy0, fy0 + side), slice(fx0, fx0 + side))
    blend = g['faceSoft'][window][..., None]
    inside = g['core'][window]
    sigma = .25 * fw

    def low(image):
        return np.stack([blur(image[..., i] * g['core'], sigma) / np.maximum(blur(f32(g['core']), sigma), 1e-3) for i in range(3)], axis=2)

    fitted = normal_g.copy()
    fitted[window] = normal_f
    calibrated = normal_f + (low(normal_g) - low(fitted))[window]
    calibrated /= np.linalg.norm(calibrated, axis=2, keepdims=True) + 1e-8
    normal = normal_g.copy()
    normal[window] = calibrated * blend + normal_g[window] * (1 - blend)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True) + 1e-8
    x, y = depth_f[inside].astype(np.float64), depth_g[window][inside].astype(np.float64)
    a, b = (float(v) for v in np.polyfit(x, y, 1)) if x.size > 100 else (1.0, 0.0)
    depth = depth_g.copy()
    depth[window] = (a * depth_f + b) * blend[..., 0] + depth_g[window] * (1 - blend[..., 0])
    cosine = (normal * normal_g).sum(axis=2)[g['core']]
    g.update({'depth': f32(depth), 'normal': f32(normal), 'soft': soft, 'axes': axes,
              'faceCrop': {'side': side, 'origin': [fx0, fy0], 'fuseSigmaPx': round(FUSE_SIGMA * fw, 2)},
              'fusion': {'depthScale': round(a, 4), 'depthOffset': round(b, 4),
                         'closeUpAngleToGlobalDeg': round(float(np.degrees(np.arccos(np.clip(cosine, -1, 1))).mean()), 2)},
              'inferenceSeconds': seconds, 'providers': providers})
    return g


def calibrate_depth(depth, g, regions, rows, cols):
    """DAViD's relative depth -> displacement units, in two parts that meet under the jaw.

    Head: the model's values are mapped, piecewise and monotonically, onto the depth distribution the reference site's
    head maps have inside the same face oval, onto the reference's nose tip and rim. Everything the model sees (lids,
    nostrils, lips, jaw line) stays; only its scale is fixed.

    Body: a monocular model reads 'lower in the picture' as 'nearer' and puts the shoulders well behind the neck, where
    the reference has them level with it. So below the jaw each row is placed on the reference's profile (neck, collar,
    chest coming forward), and the model shapes the row: what stands in front of the row's centre keeps the face's gain,
    what recedes from it falls away with a soft exponential instead of sinking through the plane.

    The two meet along the feathered face mask, so the chin-to-neck step stays where the model put it."""
    fw, y_chin, y_collar = g['faceWidth'], g['yChin'], g['yCollar']
    core, inner = g['core'], g['inner']
    level = lambda region, percent: float(np.percentile(depth[region], percent))
    raw = {'headP1': level(regions['head'], 1), **{f'coreP{p}': level(core, p) for p, _ in CORE_QUANTILES},
           'nose': float(np.median(depth[regions['nose']])), 'forehead': float(np.median(depth[regions['forehead']]))}
    gain = (Z_NOSE - [z for p, z in CORE_QUANTILES if p == 50][0]) / max(1e-4, raw['nose'] - raw['coreP50'])   # face: raw -> z
    xs = [raw['headP1']] + [raw[f'coreP{p}'] for p, _ in CORE_QUANTILES] + [raw['nose'], raw['nose'] + .5 * (raw['nose'] - raw['coreP50'])]
    for i in range(1, len(xs)):                                   # a flat nose would tie its anchor to the oval's top percentile
        xs[i] = max(xs[i], xs[i - 1] + 1e-5)
    zs = [Z_RIM] + [z for _, z in CORE_QUANTILES] + [Z_NOSE, Z_CEILING]
    head = np.interp(depth, xs, zs)
    head = np.maximum(head + np.minimum(depth - xs[0], 0) * (zs[1] - zs[0]) / (xs[1] - xs[0]), 0.0)   # same slope beyond the rim

    band = inner & (np.abs(cols - g['cx']) < .35 * fw)            # the centre of each row: neck, then chest
    centre = smooth_rows(row_median(depth, band), .03 * fw)[:, None]
    delta = depth - centre
    base = np.where(rows <= y_collar, Z_NECK, Z_COLLAR + (Z_CHEST - Z_COLLAR) * np.clip((rows - y_collar) / (CHEST_RISE * fw), 0, 1))
    ramp = smooth_step(y_collar - .05 * fw, y_collar + .15 * fw, rows)

    def body(profile):
        return profile + np.maximum(delta, 0) * gain + profile * np.expm1(np.minimum(delta, 0) * BODY_FALLOFF)

    shift = 0.0
    for _ in range(4):                                            # what is below the collar lands on the reference's median
        shift = float(np.clip(shift + Z_SHOULDER_MEDIAN - np.median(body(base + shift * ramp)[regions['shoulders']]), -.02, .03))
    below = smooth_step(y_chin - .30 * fw, y_chin - .02 * fw, rows)          # the face map holds above this band
    weight = np.maximum(g['faceSoft'], 1 - below)
    z = f32(weight * head + (1 - weight) * body(base + shift * ramp))
    info = {'anchors': [[round(x, 4), round(z_, 4)] for x, z_ in zip(xs, zs)], 'gain': round(gain, 4),
            'body': {'neckZ': Z_NECK, 'collarZ': Z_COLLAR, 'chestZ': Z_CHEST, 'chestRiseFaceWidths': CHEST_RISE, 'falloff': BODY_FALLOFF,
                     'shoulderShift': round(shift, 4), 'fuseSigmaPx': round(FUSE_SIGMA * fw, 2)},
            'rawDepth': {k: round(v, 4) for k, v in raw.items()}}
    return z, info


def build(portrait_path, args):
    """Return the maps (uint8 arrays), the record with calibration / light / metrics / checks, and data for the review images."""
    g = geometry(portrait_path, args)
    P, polygon = g['P'], g['polygon']
    alpha, rgb, normal = g['alpha'], g['rgb'], g['normal'].copy()
    fw, cx, eye_y, y_chin, y_collar = g['faceWidth'], g['cx'], g['eyeY'], g['yChin'], g['yCollar']
    subject, core, inner = g['subject'], g['core'], g['inner']
    rows = (np.arange(N, dtype=np.float32) + .5)[:, None]
    cols = (np.arange(N, dtype=np.float32) + .5)[None, :]
    nose = np.zeros((N, N), np.uint8)
    cv2.circle(nose, (int(round(P[1, 0])), int(round(P[1, 1]))), max(2, int(round(.035 * fw))), 1, -1)
    regions = {'nose': (nose > 0) & subject, 'forehead': (polygon(FOREHEAD, 3.0) > .9) & subject, 'head': inner & (rows < y_chin - .05 * fw),
               'neck': subject & (rows > max(g['yNeck'], y_chin + .06 * fw)) & (rows < y_collar) & (np.abs(cols - cx) < .35 * fw),
               'shoulders': inner & (rows > y_collar + .06 * fw)}

    # Depth: calibrated, lightly smoothed, and back to the plane over EDGE_FALL px outside the cut-out.
    z, calibration = calibrate_depth(g['depth'], g, regions, rows, cols)
    z = blur(z, 2.0)
    outside = ~(alpha > .5)
    weight = f32(~outside)
    extended = blur(z * weight, 10.0) / np.maximum(blur(weight, 10.0), 1e-3)
    distance = cv2.distanceTransform(outside.astype(np.uint8), cv2.DIST_L2, 5)      # px to the cut-out
    z = f32(np.where(outside, extended * (1 - smooth_step(0, EDGE_FALL, distance)), z))
    depth_map = np.uint8(np.clip(linear_to_srgb(z / DISPLACEMENT) * 255 + .5, 0, 255))
    depth_map = cv2.resize(depth_map, (args.depth_size, args.depth_size), interpolation=cv2.INTER_AREA)

    # Photo light: which halves of the face are brighter decides the X mirror and the sign of the detail normals.
    lum = f32(luminance(rgb)) * subject
    mean = lambda region: float(lum[region].mean()) if region.any() else 0.0
    left_half, right_half = core & (cols <= cx), core & (cols > cx)
    ratio_lr = mean(left_half) / max(1e-3, mean(right_half))
    ratio_tb = mean(core & (rows <= eye_y)) / max(1e-3, mean(core & (rows > eye_y)))
    light = ('right' if ratio_lr < 1 else 'left') + '-' + ('top' if ratio_tb >= 1 else 'bottom')
    mirror_x = {'auto': ratio_lr < .92, 'yes': True, 'no': False}[args.mirror_x]

    # Diffuse: the photograph with natural soft studio fill on the face (dark cheek, eye sockets and midtones),
    # protecting highlights, black point, skin hue, neck transition, suit and hover collar.
    diffuse = rgb.copy()
    lift = {'delitStrength': args.delit_strength, 'shadowLift': 0.0}
    asymmetry = max(ratio_lr, 1.0 / max(ratio_lr, 1e-3))
    wants_lift = args.shadow_lift == 'auto' and asymmetry > 1.08
    above_suit = 1.0 - smooth_step(y_collar - .06 * fw, y_collar + .02 * fw, rows)
    if args.delit_strength > 0 or wants_lift:
        r, g_, b = (rgb[..., i] for i in range(3))
        skin_rule = (r > 1.12 * b + 4 / 255) & (r >= g_ - 6 / 255) & (lum > 45 / 255) & (lum < 246 / 255) & subject
        skin = f32(skin_rule)
        near = blur(lum * skin, .07 * fw) / np.maximum(blur(skin, .07 * fw), 1e-3)
        far = blur(lum * skin, .25 * fw) / np.maximum(blur(skin, .25 * fw), 1e-3)
        confidence = blur(skin, .07 * fw)
        shading = blur(np.where(confidence > .05, near, far), .02 * fw)
        target = float(np.median(shading[skin_rule]))
        gain = np.ones_like(shading)
        if args.delit_strength > 0:
            gain *= np.clip(np.power(np.maximum(shading, 1e-3) / max(1e-3, target), -args.delit_strength), .6, 2.0)
        if wants_lift:
            dark = float(np.percentile(shading[skin_rule], 5))
            amount = min(.22, .22 * (asymmetry - 1.08) / (2.03 - 1.08))
            shadow_side = np.clip((target - shading) / max(1e-3, target - dark), 0, 1) * np.clip(confidence * 4, 0, 1)
            gain *= 1.0 + amount * shadow_side * above_suit
            lift['shadowLift'] = round(amount, 4)
        diffuse = np.clip(rgb * gain[..., None], 0, 1)
    # Soft midtone studio fill on head/face/neck above the collar (luminance-scaled to preserve skin hue, blacks and highlights).
    face_zone = (polygon(OVAL, 32.0, grow=36.0) * 0.85 + above_suit * 0.35).clip(0.0, 1.0) * above_suit * smooth_step(.02, .5, alpha)
    d_lum = luminance(diffuse)
    mid_fill = 1.0 + 0.18 * face_zone * smooth_step(0.04, 0.14, d_lum) * (1.0 - smooth_step(0.58, 0.86, d_lum))
    diffuse = np.clip(diffuse * mid_fill[..., None], 0, 1)
    # Eye-socket / under-brow fill to keep eyes bright and expressive while preserving dark pupils.
    eye_socket = np.zeros((N, N), dtype=np.float32)
    for indices in EYES + BROWS:
        eye_socket = np.maximum(eye_socket, polygon(indices, 16.0, grow=18.0))
    eye_lum = luminance(diffuse)
    eye_lift = 1.0 + 0.24 * eye_socket * (1.0 - smooth_step(0.10, 0.38, eye_lum)) * smooth_step(0.04, 0.09, eye_lum)
    diffuse = np.clip(diffuse * eye_lift[..., None], 0, 1)
    diffuse = np.clip(edge_bleed(diffuse, alpha), 0, 1)
    if args.alpha_smooth > 0:
        alpha = f32(smooth_step(.5 - 1.5 * args.alpha_smooth / 255, .5 + 1.5 * args.alpha_smooth / 255, blur(alpha, args.alpha_smooth)))
    diffuse_u8 = np.uint8(np.clip(diffuse * 255 + .5, 0, 255))

    # Normals: DAViD's surface plus restrained luminance micro-detail that keeps the photograph's light.
    # Skin gets subtle band-pass micro-relief; eyes, lips and suit logos are protected.
    detail_lum = f32(luminance(diffuse)) * smooth_step(.02, .5, alpha)
    detail_hair_bp = .5 * ((detail_lum - blur(detail_lum, 1.2)) + (detail_lum - blur(detail_lum, 3.5)))
    detail_skin_bp = blur(detail_lum, 1.0) - blur(detail_lum, 3.0)
    arc_x, arc_y = P[FOREHEAD_TOP, 0], P[FOREHEAD_TOP, 1]
    order = np.argsort(arc_x)
    keep = np.concatenate([[True], np.diff(arc_x[order]) > .5])
    hairline = np.interp(np.arange(N), arc_x[order][keep], arc_y[order][keep]).astype(np.float32)[None, :]
    r, g_, b = (diffuse[..., i] for i in range(3))
    skin_rule = (r > 1.12 * b + 4 / 255) & (r >= g_ - 6 / 255)
    skin = blur(f32(skin_rule & (rows > hairline + 2) & (rows < y_collar - .03 * fw)), 3.0)
    # 1 on the head, 0 on the chest (smooth_step takes rising edges only)
    head_above_collar = 1 - smooth_step(y_collar - .08 * fw, y_collar - .01 * fw, rows)
    hair = head_above_collar * (1 - skin)
    weight_detail = DETAIL_SUIT + hair * (DETAIL_HAIR - DETAIL_SUIT) + skin * (DETAIL_SKIN - DETAIL_SUIT)
    stubble = (polygon(JAW, 4.0) > .5) & (rows > P[2, 1] - .5 * (P[2, 1] - P[164, 1])) & skin_rule
    weight_detail = np.where(stubble, np.maximum(weight_detail, DETAIL_STUBBLE), weight_detail)
    lip_region = polygon(LIPS, 3.0, grow=3.0)
    weight_detail = weight_detail * (1 - lip_region) + DETAIL_LIPS * lip_region
    eyeballs_protect = np.zeros((N, N), dtype=np.float32)
    for indices in EYES:
        eyeballs_protect = np.maximum(eyeballs_protect, polygon(indices, 2.0, grow=0.0))
    for indices in EYES + BROWS:
        region = polygon(indices, 3.0, grow=4.0)
        weight_detail = weight_detail * (1 - region) + DETAIL_EYE_BROW * region
    weight_detail *= (1.0 - eyeballs_protect) * (1.0 - smooth_step(y_collar - .02 * fw, y_collar + .01 * fw, rows))
    detail = hair * detail_hair_bp + (1.0 - hair) * detail_skin_bp
    direction = np.float32([1 if light.startswith('right') else -1, 1 if light.endswith('top') else -1]) / np.sqrt(2)
    amount = args.detail_gain * weight_detail * detail
    normal[..., 0] += amount * direction[0]
    normal[..., 1] += amount * direction[1]
    normal /= np.linalg.norm(normal, axis=2, keepdims=True) + 1e-8
    if mirror_x:
        normal[..., 0] *= -1
    normal[..., :2] *= args.normal_xy_gain
    normal /= np.linalg.norm(normal, axis=2, keepdims=True) + 1e-8
    encoded = np.stack([.5 + .5 * normal[..., 0], .5 + .5 * normal[..., 1], .5 + .5 * normal[..., 2]], axis=2)
    keep_alpha = smooth_step(0.0, .25, alpha)[..., None]
    normal_u8 = np.uint8(np.clip(((1 - keep_alpha) * np.float32([.5, .5, 1.0]) + keep_alpha * encoded) * 255 + .5, 0, 255))

    # Hover shadow: the helmet's chin bar over the neck and collar (plus white collar extension for default composite).
    darkness = shadow_map(P, alpha, fw, y_chin, y_collar, rows, cols)
    shadow_base = extend_collar_for_hover(diffuse, alpha, P, fw, cx, y_chin, y_collar, rows, cols) if 'shouldersSource' in g else diffuse
    shadow_u8 = np.uint8(np.clip(shadow_base * (1 - darkness[..., None]) * 255 + .5, 0, 255))
    roughness_u8, eyeball_px = eye_roughness_map(P)
    maps = {'diffuse': diffuse_u8, 'alpha': np.uint8(np.clip(alpha * 255 + .5, 0, 255)), 'depth': depth_map, 'normal': normal_u8,
            'roughness': roughness_u8, 'shadow-softer-edit': shadow_u8}

    # Metrics and checks.
    def stats(region):
        values = z[region & ~outside]
        return {'p5': round(float(np.percentile(values, 5)), 4), 'p50': round(float(np.median(values)), 4), 'p95': round(float(np.percentile(values, 95)), 4)} if values.size else None

    lit = subject & (luminance(diffuse_u8) > 12)                 # a black suit would divide by almost nothing
    ratio = luminance(shadow_u8) / np.maximum(luminance(diffuse_u8), 1e-3)
    band = lit & (rows > y_chin) & (rows < y_collar + SHADOW_HOLD) & (abs(cols - cx) < SHADOW_HALF_WIDTH[1] * fw)
    face_band = lit & (rows > P[10, 1]) & (rows < y_chin - .03 * fw) & (abs(cols - cx) < .45 * fw)
    red, green = normal_u8[..., 0].astype(np.float64) - 127.5, normal_u8[..., 1].astype(np.float64) - 127.5
    left = inner & (cols < cx)
    right = inner & ~left
    hair_top = subject & (rows < P[10, 1] - .2 * fw)
    shoulder_tops = inner & (rows > y_collar + .02 * fw) & (rows < y_collar + .30 * fw)
    under_chin = subject & (rows > y_chin + .03 * fw) & (rows < y_chin + .20 * fw) & (abs(cols - cx) < .3 * fw)
    chest = inner & (rows > y_collar + .02 * fw)                        # the suit: no micro-detail, nothing printed is embossed
    filled = blur(np.where(subject, z, 0).astype(np.float32), 6) / np.maximum(blur(f32(subject), 6), 1e-3)
    dx = cv2.Sobel(filled, cv2.CV_32F, 1, 0, ksize=3) / 8 * N
    dy = cv2.Sobel(filled, cv2.CV_32F, 0, 1, ksize=3) / 8 * N
    slopes = inner & (np.hypot(dx, dy) < 2.0)
    probe = engine_shade(normal, z, rows, cols)
    reference = reference_polarity()

    def shade_ratio(region_a, region_b):
        return round(float(probe[region_a].mean() / max(1e-6, probe[region_b].mean())), 3) if region_a.any() and region_b.any() else None

    polarity = {
        'davidAxes': g['axes'],
        'leftMeanRed': round(float(red[left].mean() + 127.5), 1), 'rightMeanRed': round(float(red[right].mean() + 127.5), 1),
        'crownMeanGreen': round(float(green[hair_top].mean() + 127.5), 1) if hair_top.any() else None,
        'shoulderMeanGreen': round(float(green[shoulder_tops].mean() + 127.5), 1) if shoulder_tops.any() else None,
        'underChinMeanGreen': round(float(green[under_chin].mean() + 127.5), 1) if under_chin.any() else None,
        'redVsDzDx': round(correlation(red, dx, slopes), 3), 'greenVsDzDy': round(correlation(green, dy, slopes), 3),
        'shadeRightHalfOverLeft': shade_ratio(right_half, left_half), 'shadeShouldersOverUnderChin': shade_ratio(shoulder_tops, under_chin),
        'reference': reference,
    }
    tilt = np.degrees(np.arcsin(np.clip(np.hypot(red, green) / 127.5, 0, 1)))
    diffuse_lum = luminance(diffuse_u8 / 255)
    metrics = {
        'noseTipZ': round(float(np.median(z[regions['nose']])), 4), 'foreheadZ': round(float(np.median(z[regions['forehead']])), 4),
        'faceZ': stats(core), 'neckZ': stats(regions['neck']), 'shoulderZ': stats(regions['shoulders']), 'maxZ': round(float(z.max()), 4),
        'faceShadowP50': round(float(np.median(ratio[face_band])), 4) if face_band.any() else None,
        'shadowBandP50': round(float(np.median(ratio[band])), 4) if band.any() else None,
        'shadowBandP10': round(float(np.percentile(ratio[band], 10)), 4) if band.any() else None,
        'shadowMin': round(float(ratio[band].min()), 3) if band.any() else None,
        'photoLeftRight': round(ratio_lr, 3), 'photoTopBottom': round(ratio_tb, 3),
        'diffuseLeftRight': round(float(diffuse_lum[left_half].mean() / max(1e-6, diffuse_lum[right_half].mean())), 3),
        'normalTiltDeg': {'faceP50': round(float(np.percentile(tilt[core], 50)), 1), 'faceP90': round(float(np.percentile(tilt[core], 90)), 1),
                          'bodyP90': round(float(np.percentile(tilt[inner], 90)), 1)},
        'roughness': {'eyeballPx': eyeball_px, 'glossy': EYE_ROUGHNESS, 'matteShare': round(float((roughness_u8 == 255).mean()), 5)},
        'detailWeight': {'chestMax': round(float(weight_detail[chest].max()), 4) if chest.any() else None,
                         'skinMean': round(float(weight_detail[core & (skin > .9)].mean()), 4) if (core & (skin > .9)).any() else None},
    }
    metrics['noseAboveForehead'] = round(metrics['noseTipZ'] - metrics['foreheadZ'], 4)
    within = lambda value, span: bool(value is not None and span[0] <= value <= span[1])
    checks = {
        'noseTipZ': within(metrics['noseTipZ'], ACCEPTANCE['noseTipZ']),
        'faceZP50': within(metrics['faceZ']['p50'] if metrics['faceZ'] else None, ACCEPTANCE['faceZP50']),
        'noseAboveForehead': metrics['noseAboveForehead'] >= LIMITS['noseAboveForehead'],
        'neckZP50': within(metrics['neckZ']['p50'] if metrics['neckZ'] else None, ACCEPTANCE['neckZP50']),
        'shoulderZP50': within(metrics['shoulderZ']['p50'] if metrics['shoulderZ'] else None, ACCEPTANCE['shoulderZP50']),
        'maxZ': within(metrics['maxZ'], ACCEPTANCE['maxZ']),
        'faceShadowP50': (metrics['faceShadowP50'] or 0) >= LIMITS['faceShadowP50'],
        'shadowBandP50': within(metrics['shadowBandP50'], ACCEPTANCE['shadowBandP50']),
        'shadowBandP10': within(metrics['shadowBandP10'], ACCEPTANCE['shadowBandP10']),
        'redFollowsMirror': bool((polarity['leftMeanRed'] > 128 > polarity['rightMeanRed']) if mirror_x else (polarity['rightMeanRed'] > 128 > polarity['leftMeanRed'])),
        'greenFacesUp': bool((polarity['crownMeanGreen'] or 128) > 128 and (polarity['shoulderMeanGreen'] or 128) > 128 and polarity['greenVsDzDy'] > .2),
        'depthAndNormalAgree': bool((polarity['redVsDzDx'] > 0) == mirror_x and polarity['greenVsDzDy'] > 0),
        'referenceHolds': bool(reference and reference['mirrored'] == (reference['redVsDzDx'] > 0) and reference['greenVsDzDy'] > 0),
        'engineLightAgreesWithPhoto': bool(polarity['shadeRightHalfOverLeft'] is not None and ((polarity['shadeRightHalfOverLeft'] > 1) == mirror_x)),
        'skyLightsShouldersNotUnderChin': bool((polarity['shadeShouldersOverUnderChin'] or 0) > 1),
        'faceTiltInReferenceRange': within(metrics['normalTiltDeg']['faceP50'], FACE_TILT),
        'onlyTheEyesAreGlossy': bool(eyeball_px > 0 and int(roughness_u8.min()) == EYE_ROUGHNESS and bool((roughness_u8[~subject] == 255).all())
                                    and bool((roughness_u8[int(y_collar):] == 255).all())),
        'chestHasNoEmbossedPrint': bool(metrics['detailWeight']['chestMax'] is not None and metrics['detailWeight']['chestMax'] == 0),
    }
    if 'shouldersSource' in g:
        # A pinched seam can pass every depth check. Measure inward excursions from
        # each side's jaw-to-neck chord, stopping above the flared suit collar.
        neck = subject[round(y_chin - .20 * fw):round(y_chin - .03 * fw)]
        insets = []
        for side in (neck, neck[:, ::-1]):
            edge = side.argmax(axis=1)
            chord = np.linspace(edge[0], edge[-1], len(edge))
            insets.append(round(float((edge - chord).max()), 2))
        metrics['neckInsetPx'] = insets
        checks['neckContour'] = bool(neck.any(axis=1).all() and max(insets) <= .015 * fw)
    try:
        portrait = str(Path(portrait_path).resolve().relative_to(ROOT))
    except ValueError:
        portrait = str(portrait_path)
    record = {
        'method': 'offline head maps from studio photography (head portrait joined inside under-jaw shadow to 2025 neck, collar and shoulders for default build): DAViD depth and normals, photograph kept as diffuse, chin bar shadow for helmet hover',
        'model': {'mediapipe': {'url': MODEL_URL, 'sha256': MODEL_SHA256},
                  'david': {'url': DAVID_URL, 'bytes': DAVID_BYTES, 'md5': DAVID_MD5, 'sha256': DAVID_SHA256, 'inferenceSeconds': g['inferenceSeconds'], 'providers': g['providers']}},
        'source': {'portrait': portrait, 'sha256': sha256_file(portrait_path), 'size': g['photoSize'], 'nativeAlpha': g['nativeAlpha'],
                   'backdrop': g['backdrop'], 'matte': g['matte'],
                   **({'shoulders': g['shouldersSource']} if 'shouldersSource' in g else {})},
        'registration': {'canvas': N, 'eyeAnchor': [float(v) for v in args.eye_anchor], 'faceWidthPx': args.face_width_px, **g['registration']},
        'face': {'width': round(fw, 3), 'height': round(float(y_chin - P[168, 1]), 3), 'centre': [round(cx, 3), round(float(.5 * (P[10, 1] + y_chin)), 3)]},
        'rows': {'top': g['yTop'], 'eye': round(eye_y, 3), 'chin': round(y_chin, 3), 'neck': g['yNeck'], 'collar': y_collar},
        'faceCrop': g['faceCrop'], 'fusion': g['fusion'], 'depthCalibration': {**calibration, 'edgeFallPx': EDGE_FALL},
        'light': light, 'mirrorX': bool(mirror_x), 'normalXyGain': args.normal_xy_gain, 'detailGain': args.detail_gain,
        'detailWeights': {'skin': DETAIL_SKIN, 'stubble': DETAIL_STUBBLE, 'hair': DETAIL_HAIR, 'suit': DETAIL_SUIT, 'eyesAndBrows': DETAIL_EYE_BROW},
        'alphaSmoothPx': args.alpha_smooth, **lift,
        'shadow': {'profile': SHADOW_PROFILE, 'holdBelowCollarPx': SHADOW_HOLD, 'fadeOutFaceWidths': SHADOW_FADE, 'halfWidthFaceWidths': list(SHADOW_HALF_WIDTH)},
        'maps': {'diffuse': [N, N, 'sRGB WebP q92'], 'alpha': [N, N, 'lossless grey'], 'depth': [args.depth_size, args.depth_size, 'lossless, sRGB-encoded z/0.25'],
                 'normal': [N, N, 'lossless linear RGB'], 'roughness': [N, N, 'lossless grey, eyeballs only'], 'shadow-softer-edit': [N, N, 'sRGB WebP q90']},
        'polarity': polarity, 'metrics': metrics, 'acceptance': {**{k: list(v) for k, v in ACCEPTANCE.items()}, **LIMITS, 'faceTiltDeg': list(FACE_TILT)}, 'passed': checks,
        'points': np.round(P, 2).tolist(),
    }
    extra = {'alphaRaw': g['alpha'], 'alpha': alpha, 'probe': probe, 'probeMedian': float(np.median(probe[core])), 'faceWidth': fw, 'cx': cx,
             'eyeY': eye_y, 'yChin': y_chin, 'yTop': g['yTop'], 'yCollar': y_collar}
    return maps, record, extra


def save_preview(maps, extra, out_dir):
    """Review images for a build without a browser: the maps side by side, the face at 1:1 next to the grey probe,
    and the cut-out contour before and after."""
    out_dir.mkdir(parents=True, exist_ok=True)
    a = extra['alpha'][..., None]
    over = lambda image: np.clip(image * a + .5 * (1 - a), 0, 1)
    grey = np.clip(extra['probe'] / extra['probeMedian'] / 1.6, 0, 1)[..., None]      # shading of a white head, normalised to the face
    panels = [np.repeat(cv2.resize(maps['depth'], (N, N), interpolation=cv2.INTER_LINEAR)[..., None] / 255, 3, axis=2), over(maps['diffuse'] / 255),
              over(maps['shadow-softer-edit'] / 255), over(maps['normal'] / 255), np.repeat(grey * a, 3, axis=2)]
    assert all(panel.shape == (N, N, 3) for panel in panels)             # one slipped axis once cost 100 GB of swap
    Image.fromarray(np.uint8(np.clip(np.concatenate(panels, axis=1), 0, 1) * 255 + .5)).resize((2500, 500), Image.LANCZOS).save(out_dir / 'preview-maps.jpg', quality=90)
    fw, cx, eye_y, y_chin = extra['faceWidth'], extra['cx'], extra['eyeY'], extra['yChin']
    x0, x1, y0, y1 = int(cx - .75 * fw), int(cx + .75 * fw), int(eye_y - 1.0 * fw), int(y_chin + .9 * fw)
    face = np.concatenate([over(maps['diffuse'] / 255)[y0:y1, x0:x1], np.repeat(grey * a, 3, axis=2)[y0:y1, x0:x1], over(maps['normal'] / 255)[y0:y1, x0:x1]], axis=1)
    Image.fromarray(np.uint8(np.clip(face, 0, 1) * 255 + .5)).resize((2100, int(2100 * face.shape[0] / face.shape[1])), Image.LANCZOS).save(out_dir / 'preview-face.jpg', quality=90)
    box = (int(cx - .35 * fw), int(eye_y - .25 * fw), int(cx + .35 * fw), int(eye_y + .45 * fw))
    Image.fromarray(maps['normal'][box[1]:box[3], box[0]:box[2]]).save(out_dir / 'normal-1to1.png')
    eyes = np.concatenate([maps['normal'][box[1]:box[3], box[0]:box[2]], np.repeat(maps['roughness'][box[1]:box[3], box[0]:box[2], None], 3, axis=2),
                           (over(maps['diffuse'] / 255)[box[1]:box[3], box[0]:box[2]] * 255).astype(np.uint8)], axis=1)
    Image.fromarray(eyes).save(out_dir / 'eyes-normal-roughness-1to1.png')      # where the catchlight mask falls on the eyes
    y_collar = extra['yCollar']
    box = (max(0, int(cx - fw)), int(y_collar - .05 * fw), min(N, int(cx + fw)), min(N, int(y_collar + .9 * fw)))   # the chest at 1:1
    chest = np.concatenate([(over(maps['diffuse'] / 255) * 255)[box[1]:box[3], box[0]:box[2]], maps['normal'][box[1]:box[3], box[0]:box[2]]], axis=0)
    Image.fromarray(np.uint8(np.clip(chest, 0, 255))).save(out_dir / 'normal-chest-1to1.png')      # nothing printed may be embossed here
    crops = {'crown': (int(cx - .3 * fw), max(0, int(extra['yTop'] - 30)), int(cx + .3 * fw), max(0, int(extra['yTop'] - 30)) + 240),
             'shoulder': (0, int(y_chin + .6 * fw), 360, int(y_chin + .6 * fw) + 240)}
    for name, (x0, y0, x1, y1) in crops.items():
        before = np.repeat(extra['alphaRaw'][y0:y1, x0:x1, None] * 255, 3, axis=2)
        after = np.repeat(maps['alpha'][y0:y1, x0:x1, None], 3, axis=2)
        Image.fromarray(np.uint8(np.clip(np.concatenate([before, np.full_like(before, 255), after], axis=1), 0, 255))).save(out_dir / f'alpha-edge-{name}.png')


def portrait_origin(record):
    """URL and source page of the portrait: the candidates index, else the asset ledger."""
    path = Path(record['source']['portrait'])
    index = PORTRAITS / 'manifest.json'
    if index.exists():
        for item in json.loads(index.read_text()):
            if item.get('file') == path.name:
                return {'url': item.get('url', ''), 'source': item.get('source', '')}
    return next((r for r in json.loads(MANIFEST.read_text()) if r.get('path') == str(path)), {})


def portrait_info_js(record):
    """Build the window.mv33PortraitInfo JS assignment from a head-maps build record, keeping field compatibility."""
    src = record['source']
    reg = record['registration']
    size = src['size']
    canvas = reg['canvas']
    eye_anchor = reg['eyeAnchor']
    shoulders = src.get('shoulders', {}).get('portrait')
    method = (
        f"offline maps from {src['portrait']} ({size[0]}x{size[1]}"
        + (f", joined at jaw/collar to {shoulders}" if shoulders else "")
        + f"): real studio RGB with {record['delitStrength']} large-scale shading balance + eye-socket lift, "
        + f"DAViD depth and {record['normalXyGain']}-gain normals with micro-detail registered to reference landmarks, "
        + "deepened chin-bar contact shadow"
    )
    payload = {
        'method': method,
        'nativeSource': size,
        'asset': [canvas, canvas],
        'source': size,
        'texture': canvas,
        'depthTexture': record['maps']['depth'][0],
        'meshSegments': 256,
        'faceWidth': int(round(reg['faceWidthPx'])),
        'eyeAnchor': {'x': int(round(eye_anchor[0])), 'y': int(round(eye_anchor[1]))},
        'registration': {
            'headCenterX': round(eye_anchor[0] / canvas, 3),
            'eyeY': round(eye_anchor[1] / canvas, 3),
        },
        'normalXyGain': record['normalXyGain'],
        'delitStrength': record['delitStrength'],
        **({'shoulders': shoulders} if shoulders else {}),
    }
    encoded = json.dumps(payload, separators=(',', ':'))[:-1] + ',directory:H}'
    return f' window.mv33PortraitInfo={encoded};'


def publish(maps, record, maps_only=False):
    """Write the maps into a content-hashed directory; optionally update bridge, research record and asset ledger."""
    public_max = ROOT / 'public/max'
    staging = public_max / f'.head-build-{os.getpid()}'
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    for name in FILES:
        image = Image.fromarray(maps[name], 'L' if maps[name].ndim == 2 else 'RGB')
        image.save(staging / f'{name}.webp', 'WEBP', lossless=name in LOSSLESS, quality=100 if name in LOSSLESS else QUALITY[name], method=6)
    digest = hashlib.sha256()
    for path in sorted(staging.iterdir()):
        digest.update(path.name.encode() + b'\0' + path.read_bytes())
    out_dir = public_max / (HEAD_DIR + digest.hexdigest()[:10])
    if out_dir.exists():
        shutil.rmtree(staging)
    else:
        staging.rename(out_dir)
    (out_dir / 'params.json').write_text(json.dumps(record, indent=1) + '\n')
    if maps_only:
        return out_dir
    bridge = BRIDGE.read_text()
    new_bridge, count = re.subn(r"(const H=')/max/head-webp-[0-9a-f]*(/';)", lambda m: m.group(1) + f'/max/{out_dir.name}' + m.group(2), bridge)
    if count != 1:
        sys.exit('public/texture-bridge.js does not contain exactly one head texture directory line')
    new_bridge, info_count = re.subn(r'^[^\n]*window\.mv33PortraitInfo\s*=.*;$', lambda _: portrait_info_js(record), new_bridge, flags=re.MULTILINE)
    if info_count != 1:
        sys.exit('public/texture-bridge.js does not contain exactly one mv33PortraitInfo line')
    BRIDGE.write_text(new_bridge)
    RESEARCH.write_text(json.dumps(record, indent=1) + '\n')
    records = [r for r in json.loads(MANIFEST.read_text()) if not str(r.get('role', '')).startswith('max-portrait-head-')]
    origin = portrait_origin(record)
    for name in FILES + ('params',):
        path = out_dir / ('params.json' if name == 'params' else f'{name}.webp')
        data = path.read_bytes()
        records.append({'path': str(path.relative_to(ROOT)), 'url': origin.get('url', ''), 'source': origin.get('source', ''), 'role': f'max-portrait-head-{name}',
                        'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(), 'status': 'derived', 'method': METHODS[name]})
    MANIFEST.write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n')
    return out_dir


def main():
    parser = argparse.ArgumentParser(description='Build the homepage head textures from studio photography.')
    parser.add_argument('--portrait', default=str(DEFAULT_PORTRAIT), help='RGBA cut-out, or a photograph on a backdrop (default: the 2026 Red Bull studio portrait)')
    parser.add_argument('--face-width-px', type=float, default=FACE_WIDTH, help=f'face width on the canvas in px (default {FACE_WIDTH:g})')
    parser.add_argument('--eye-anchor', type=float, nargs=2, default=list(EYE_ANCHOR), metavar=('X', 'Y'), help=f'canvas point the eye line meets (default {EYE_ANCHOR[0]:g} {EYE_ANCHOR[1]:g})')
    parser.add_argument('--mirror-x', choices=('auto', 'yes', 'no'), default='auto', help='mirror the normals across X so that the engine light agrees with the photograph (auto: when the face is lit from the viewer right)')
    parser.add_argument('--normal-xy-gain', type=float, default=DEFAULT_NORMAL_XY_GAIN, help=f'tilt strength of the normals (default {DEFAULT_NORMAL_XY_GAIN:g}; 1.0 = as predicted)')
    parser.add_argument('--detail-gain', type=float, default=1.0, help='strength of the luminance micro-detail normals')
    parser.add_argument('--delit-strength', type=float, default=DEFAULT_DELIT_STRENGTH, help=f'0-0.2: how much of the large-scale shading is divided out of the diffuse (default: {DEFAULT_DELIT_STRENGTH:g})')
    parser.add_argument('--shadow-lift', choices=('auto', 'off'), default='auto', help="lift the dark half of a face lit hard from either side, at most 22 percent")
    parser.add_argument('--alpha-smooth', type=float, default=0.0, help='cut-out contour smoothing in px (default 0: the cut-out as it is)')
    parser.add_argument('--depth-size', type=int, default=DEPTH_N, help=f'side of the depth map in px (default {DEPTH_N})')
    parser.add_argument('--providers', default='CPUExecutionProvider', help='comma-separated onnxruntime execution providers')
    parser.add_argument('--preview', type=Path, help='also write review images into this directory')
    parser.add_argument('--out', type=Path, help='write the maps as PNG here instead of publishing (testing)')
    parser.add_argument('--maps-only', action='store_true', help='write only the content-hashed public/max/head-webp-* directory without touching bridge, manifest or older directories')
    parser.add_argument('--strict', action='store_true', help='exit with status 1 when an acceptance number fails')
    args = parser.parse_args()
    maps, record, extra = build(Path(args.portrait), args)
    metrics, polarity, raw = record['metrics'], record['polarity'], record['depthCalibration']['rawDepth']
    num = lambda value: float(value) if value is not None else float('nan')
    print(f"face width {record['face']['width']:.0f} px, centre ({record['face']['centre'][0]:.0f}, {record['face']['centre'][1]:.0f}); roll {record['registration']['rollDeg']:+.2f} deg; "
          f"rows: top {record['rows']['top']:.0f}, eyes {record['rows']['eye']:.0f}, chin {record['rows']['chin']:.0f}, neck {record['rows']['neck']:.0f}, collar {record['rows']['collar']:.0f}")
    print(f"DAViD: {record['model']['david']['inferenceSeconds']:.1f} s for two passes on {', '.join(record['model']['david']['providers'])}; axes {polarity['davidAxes']['frame']}, "
          f"flipped {polarity['davidAxes']['flippedAxes'] or 'none'} (cheeks x-outward {polarity['davidAxes']['cheeksXOutward']:+.2f}, upper body y {num(polarity['davidAxes']['upperBodyMeanY']):+.2f}, "
          f"toward viewer {polarity['davidAxes']['towardViewerShare']:.1%}); close-up fitted to global depth: x{record['fusion']['depthScale']:.3f}{record['fusion']['depthOffset']:+.4f}")
    print('raw depth: ' + ', '.join(f'{k} {v:+.4f}' for k, v in raw.items()))
    print('calibration: ' + ', '.join(f'{d:+.4f} -> {z:.4f}' for d, z in record['depthCalibration']['anchors']) + f"; gain {record['depthCalibration']['gain']:.3f}")
    print(f"height: nose tip {metrics['noseTipZ']:.4f}, forehead {metrics['foreheadZ']:.4f} (nose above forehead {metrics['noseAboveForehead']:+.4f}); "
          f"face p50 {num(metrics['faceZ'] and metrics['faceZ']['p50']):.4f}; neck p50 {num(metrics['neckZ'] and metrics['neckZ']['p50']):.4f}; "
          f"shoulders p50 {num(metrics['shoulderZ'] and metrics['shoulderZ']['p50']):.4f}; max {metrics['maxZ']:.4f}")
    print(f"normals: tilt inside the face p50 {metrics['normalTiltDeg']['faceP50']:.1f} deg, p90 {metrics['normalTiltDeg']['faceP90']:.1f} deg")
    print(f"roughness: eyeballs {metrics['roughness']['eyeballPx']} px at {EYE_ROUGHNESS}/255, matte elsewhere ({metrics['roughness']['matteShare']:.2%} of the canvas); "
          f"micro-detail weight: chest max {metrics['detailWeight']['chestMax']}, skin mean {metrics['detailWeight']['skinMean']}")
    print(f"polarity: left / right mean red {polarity['leftMeanRed']} / {polarity['rightMeanRed']}; crown green {polarity['crownMeanGreen']}, shoulders green {polarity['shoulderMeanGreen']}, "
          f"under-chin green {polarity['underChinMeanGreen']}")
    print(f"          red vs +dz/dx {polarity['redVsDzDx']:+.3f}, green vs +dz/dy {polarity['greenVsDzDy']:+.3f}; reference site maps: {polarity['reference']}")
    print(f"          engine-rig probe: right / left half of the face {polarity['shadeRightHalfOverLeft']}, shoulders / under-chin {polarity['shadeShouldersOverUnderChin']}")
    print(f"diffuse: left / right luminance, photograph {metrics['photoLeftRight']:.3f} -> map {metrics['diffuseLeftRight']:.3f}; de-light {record['delitStrength']:.2f}, shadow lift {record['shadowLift']:.3f}")
    print(f"shadow: band ratio p50 {metrics['shadowBandP50']}, p10 {metrics['shadowBandP10']}, min {metrics['shadowMin']}; face {metrics['faceShadowP50']}")
    for name, ok in record['passed'].items():
        print(f"  {'PASS' if ok else 'FAIL'} {name}")
    if args.preview:
        save_preview(maps, extra, args.preview)
        print('review images:', args.preview)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for name, array in maps.items():
            Image.fromarray(array, 'L' if array.ndim == 2 else 'RGB').save(args.out / f'{name}.png')
        (args.out / 'params.json').write_text(json.dumps(record, indent=1) + '\n')
        print('written to', args.out)
    else:
        out_dir = publish(maps, record, maps_only=args.maps_only)
        print('published', out_dir.relative_to(ROOT), ', '.join(f'{path.name} {path.stat().st_size / 1024:.0f} KB' for path in sorted(out_dir.iterdir())))
    if args.strict and not all(record['passed'].values()):
        sys.exit(1)


if __name__ == '__main__':
    main()
