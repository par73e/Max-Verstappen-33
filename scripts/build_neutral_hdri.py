"""Neutral-white studio HDRI for every 3-D scene (docs/MV33首页真实感二期深度升级执行文档.md, WS-A2).

The reference HDRI gl/hdri/studio_small_08_1k--light.hdr is not white: averaged over the sphere, its red channel
sits below the luminance mean and its green and blue channels above, a magenta cast of about 18% between red and
green. A diffuse map is lit by it as photographed, so white paint reads pink and neutral surfaces are tinted.
This script rescales the three channels of the reference file so that each carries the mean of the luminance.
The light positions, the soft boxes and the contrast of the studio stay as they are: every pixel is only
multiplied by its channel's gain, nothing is clipped (the peak stays far above 60; a grey pixel keeps its
luminance, a warm one loses a little, a cool one gains), and the original file is left untouched for the
reference-renderer scenes.

Usage: .venv-maps/bin/python -I scripts/build_neutral_hdri.py
Writes public/max/hdri/studio_small_08_1k--neutral.hdr and its record in assets-manifest.json.

A second file, studio_small_08_1k--studio.hdr, is the homepage hero's own light (docs/MV33首页头盔高模回归与棚拍质感精修实操报告.md,
WS-C2). The white-balanced studio is a bright white box: its walls and floor light every side of a white shell to within
a factor of about two, so the paint reads flat and the red paint, pushed past the knee of the tone curve, goes pale. The
homepage map keeps the soft boxes and flags the rest like a product set (walls and floor to 20 %, the floor to 9 %), and adds
a small overhead strip for the crown and the gold sun.
"""
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'public/gl/hdri/studio_small_08_1k--light.hdr'
TARGET = ROOT / 'public/max/hdri/studio_small_08_1k--neutral.hdr'
STUDIO = ROOT / 'public/max/hdri/studio_small_08_1k--studio.hdr'
MANIFEST = ROOT / 'assets-manifest.json'
ROLE = 'neutral-studio-hdri'
STUDIO_ROLE = 'home-studio-hdri'
LUMA = np.float32([0.2126, 0.7152, 0.0722])
TOLERANCE = .005                                  # largest accepted channel / luminance ratio distance from 1
MIN_PEAK = 60.0
# Homepage studio: share of the walls and floor that stays, and the luminance range in which a texel is a soft box.
FLAG = .20
FLOOR_EXTRA = .45                                 # taken off the floor on top of the flag
SOFTBOX_LO, SOFTBOX_HI = .95, 3.2
SOFTBOX_GAIN = 1.08
OVERHEAD_U, OVERHEAD_V, OVERHEAD_SIGMA_V, OVERHEAD_SIGMA_U, OVERHEAD_LEVEL = .72, .22, .055, .16, 4.2


def read_rgbe(path):
    """Independent Radiance RGBE reader, written here to check what OpenCV wrote: (height, width, 3) linear RGB."""
    data = path.read_bytes()
    blank = data.index(b'\n\n') + 2                             # the header ends with an empty line
    end = data.index(b'\n', blank)                               # then comes the one resolution line
    parts = data[blank:end].split()
    if len(parts) != 4 or parts[0] != b'-Y' or parts[2] != b'+X':
        sys.exit(f'{path} has no resolution line')
    height, width = int(parts[1]), int(parts[3])
    body = memoryview(data)[end + 1:]
    if len(body) < height * 8:                                         # run-length encoded scanlines are shorter than 4 * width
        sys.exit(f'{path} is truncated')
    rgbe = np.zeros((height, width, 4), np.uint8)
    offset = 0
    for y in range(height):
        if width < 8 or width > 0x7fff or body[offset] != 2:
            rgbe[y] = np.frombuffer(body[offset:offset + width * 4], np.uint8).reshape(width, 4)
            offset += width * 4
            continue
        if body[offset + 1] != 2 or body[offset + 2] & 0x80:
            sys.exit(f'{path} mixes run-length and flat scanlines')
        channel_width = (body[offset + 2] << 8) + body[offset + 3]
        if channel_width != width:
            sys.exit(f'{path} has a wrong run-length header on row {y}')
        offset += 4
        for c in range(4):
            x = 0
            while x < width:
                count = body[offset]
                offset += 1
                if count > 128:
                    rgbe[y, x:x + count - 128, c] = body[offset]
                    offset += 1
                    x += count - 128
                else:
                    rgbe[y, x:x + count, c] = np.frombuffer(body[offset:offset + count], np.uint8)
                    offset += count
                    x += count
    scale = np.exp2(rgbe[..., 3].astype(np.float32) - 136)          # 2^(E-128) / 256, the usual shared exponent
    return rgbe[..., :3].astype(np.float32) * scale[..., None]


def means(rgb):
    """Channel means and the mean luminance of a float RGB image."""
    return rgb.reshape(-1, 3).mean(axis=0), float((rgb @ LUMA).mean())


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def flag_studio(neutral):
    """The white-balanced studio with its walls and floor flagged black, the soft boxes kept and an overhead strip added.

    The white balance of the neutral file holds for the whole sphere, walls included. Once the walls are flagged, the mean
    of the map is the soft boxes', and they are a little cool (R 13.65, G 13.71, B 13.90 of the neutral file), so the
    flagged map would read blue. The channels are balanced again on the result, with one gain per channel: the contrast
    and the dynamic range do not change."""
    height, width = neutral.shape[:2]
    lum = neutral @ LUMA
    u = (np.arange(width, dtype=np.float32) + 0.5) / width
    v = (np.arange(height, dtype=np.float32) + 0.5) / height
    uu, vv = np.meshgrid(u, v)
    floor_fade = 1.0 - FLOOR_EXTRA * smoothstep(0.52, 0.76, vv)
    softbox = smoothstep(SOFTBOX_LO, SOFTBOX_HI, lum)
    studio = neutral * (FLAG * floor_fade + (SOFTBOX_GAIN - FLAG * floor_fade) * softbox)[..., None]
    du = np.minimum(np.abs(uu - OVERHEAD_U), 1.0 - np.abs(uu - OVERHEAD_U))
    overhead = np.exp(-((vv - OVERHEAD_V) / OVERHEAD_SIGMA_V) ** 2) * np.exp(-(du / OVERHEAD_SIGMA_U) ** 2)
    studio = studio + (overhead * OVERHEAD_LEVEL)[..., None]
    mean, luminance = means(studio)
    return (studio * (np.float32(luminance) / mean)[None, None, :]).astype(np.float32)


def hemisphere_irradiance(rgb, normal):
    """Cosine-weighted mean radiance over the hemisphere around a direction, per channel, of an equirectangular map:
    E(n) = (1 / pi) * integral L(w) max(n.w, 0) dw, summed over the cells of the map with their solid angle. The map's
    first row is the zenith (v = 0)."""
    height, width = rgb.shape[:2]
    theta = ((np.arange(height, dtype=np.float64) + 0.5) / height) * np.pi       # polar angle, 0 at the top row
    phi = ((np.arange(width, dtype=np.float64) + 0.5) / width - 0.5) * 2 * np.pi
    cos_t, sin_t = np.cos(theta)[:, None], np.sin(theta)[:, None]
    sin_p, cos_p = np.sin(phi)[None, :], np.cos(phi)[None, :]
    solid = sin_t * (np.pi / height) * (2 * np.pi / width)
    nx, ny, nz = normal
    dot = np.clip(cos_t * nz + sin_t * (cos_p * nx + sin_p * ny), 0, None)
    return (rgb.astype(np.float64) * (dot * solid)[..., None]).sum(axis=(0, 1)) / np.pi


def directions(rgb):
    """Luminance of the hemisphere irradiance straight up, straight down, and the lowest and highest around the horizon."""
    lum = lambda normal: float(hemisphere_irradiance(rgb, normal) @ LUMA.astype(np.float64))
    ring = [lum((np.cos(a), np.sin(a), 0)) for a in np.linspace(0, 2 * np.pi, 72, endpoint=False)]
    return {'up': lum((0, 0, 1)), 'down': lum((0, 0, -1)), 'ringMin': min(ring), 'ringMax': max(ring)}


def write_hdr(path, rgb):
    """Write a Radiance file and return what OpenCV reads back from it."""
    if not cv2.imwrite(str(path), np.ascontiguousarray(rgb[..., ::-1])):
        sys.exit(f'cannot write {path.relative_to(ROOT)}')
    return cv2.imread(str(path), cv2.IMREAD_ANYDEPTH | cv2.IMREAD_COLOR)[..., ::-1]


def main():
    if not SOURCE.is_file() or SOURCE.stat().st_size == 0:
        sys.exit(f'{SOURCE.relative_to(ROOT)} is missing')
    source = cv2.imread(str(SOURCE), cv2.IMREAD_ANYDEPTH | cv2.IMREAD_COLOR)
    if source is None or source.ndim != 3 or source.shape[2] != 3 or source.dtype != np.float32:
        sys.exit('the reference HDRI did not decode to a float32 RGB image')
    source = source[..., ::-1]                                         # BGR to RGB
    height, width = source.shape[:2]
    mean, luminance = means(source)
    gain = np.float32(luminance) / mean
    neutral = source * gain[None, None, :]
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    back = write_hdr(TARGET, neutral)
    independent = read_rgbe(TARGET)
    reference = read_rgbe(SOURCE)
    neutral_mean, neutral_luminance = means(back)
    ratios = neutral_mean / neutral_luminance
    peak, source_peak = float(back.max()), float(source.max())
    print(f'{width} x {height}: channel means {mean.round(4).tolist()}, luminance mean {luminance:.4f}, gains R {gain[0]:.4f} G {gain[1]:.4f} B {gain[2]:.4f}')
    print(f'neutral file: channel means {neutral_mean.round(4).tolist()}, ratios {ratios.round(5).tolist()}, peak {peak:.1f} (source {source_peak:.1f}), '
          f'luminance mean {neutral_luminance:.4f}, {TARGET.stat().st_size / 1024:.1f} KB')
    same_shape = independent.shape == back.shape and reference.shape == source.shape
    checks = {
        'gainIsNotOne': bool(np.abs(gain - 1).max() > .05),
        'threeChannelsAreTheLuminance': bool(np.abs(ratios - 1).max() < TOLERANCE),
        'independentReaderAgrees': same_shape and float(np.abs(independent - back).max() / peak) < .01,
        'orientationIsKept': same_shape and float(np.abs(cv2.imread(str(SOURCE), cv2.IMREAD_ANYDEPTH | cv2.IMREAD_COLOR)[..., ::-1] - reference).max() / source_peak) < .01,
        'luminanceIsKept': abs(neutral_luminance / luminance - 1) < .01,
        'peakSurvives': peak > MIN_PEAK and .8 < peak / source_peak < 1.25,      # a warm soft box loses a little, a cool one gains
        'finiteValues': bool(np.isfinite(back).all()),
    }

    # The homepage studio: the neutral file flagged, written and read back the same way.
    studio_back = write_hdr(STUDIO, flag_studio(neutral))
    studio_independent = read_rgbe(STUDIO)
    studio_mean, studio_luminance = means(studio_back)
    studio_ratios = studio_mean / studio_luminance
    studio_peak = float(studio_back.max())
    neutral_dirs, studio_dirs = directions(back), directions(studio_back)
    print(f'studio file: channel means {studio_mean.round(4).tolist()}, ratios {studio_ratios.round(5).tolist()}, peak {studio_peak:.1f}, '
          f'luminance mean {studio_luminance:.4f}, {STUDIO.stat().st_size / 1024:.1f} KB')
    print('hemisphere irradiance (luminance), up / down / horizon min..max: '
          f'neutral {neutral_dirs["up"]:.3f} / {neutral_dirs["down"]:.3f} / {neutral_dirs["ringMin"]:.3f}..{neutral_dirs["ringMax"]:.3f}, '
          f'studio {studio_dirs["up"]:.3f} / {studio_dirs["down"]:.3f} / {studio_dirs["ringMin"]:.3f}..{studio_dirs["ringMax"]:.3f}')
    checks.update({
        'studioNeutralBalance': bool(np.abs(studio_ratios - 1).max() < TOLERANCE),
        'studioPeakSurvives': studio_peak > MIN_PEAK,
        'studioFloorFlagged': studio_dirs['down'] < .12,
        'studioDirectionalContrast': studio_dirs['ringMax'] / studio_dirs['ringMin'] > 5.0,
        'studioOverheadPresent': .75 <= studio_dirs['up'] <= 1.15,
        'studioIndependentReaderAgrees': studio_independent.shape == studio_back.shape and float(np.abs(studio_independent - studio_back).max() / studio_peak) < .01,
        'studioFiniteValues': bool(np.isfinite(studio_back).all()),
    })
    failed = False
    for name, ok in checks.items():
        print(f'  {"PASS" if ok else "FAIL"} {name}')
        failed = failed or not ok
    if failed:
        sys.exit(1)
    method = (f'Channel gains R {gain[0]:.4f}, G {gain[1]:.4f}, B {gain[2]:.4f} applied offline by scripts/build_neutral_hdri.py to '
              'public/gl/hdri/studio_small_08_1k--light.hdr, so that each channel carries the luminance mean. '
              'Lights, soft boxes and contrast unchanged; nothing clipped.')
    studio_method = (f'From the neutral studio by scripts/build_neutral_hdri.py: everything below a luminance of {SOFTBOX_LO} (walls, floor) '
                     f'multiplied by {FLAG}, the floor by {FLAG * (1 - FLOOR_EXTRA):.2f}; soft boxes above {SOFTBOX_HI} kept at {SOFTBOX_GAIN}; '
                     f'a Gaussian overhead strip of {OVERHEAD_LEVEL} added at u = {OVERHEAD_U}, v = {OVERHEAD_V}. Homepage hero only.')
    records = [r for r in json.loads(MANIFEST.read_text()) if r.get('path') not in (str(TARGET.relative_to(ROOT)), str(STUDIO.relative_to(ROOT)))]
    for path, role, text in ((TARGET, ROLE, method), (STUDIO, STUDIO_ROLE, studio_method)):
        data = path.read_bytes()
        records.append({'path': str(path.relative_to(ROOT)), 'source': str(SOURCE.relative_to(ROOT)), 'role': role, 'bytes': len(data),
                        'sha256': hashlib.sha256(data).hexdigest(), 'status': 'derived', 'method': text})
    MANIFEST.write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n')
    print('published', TARGET.relative_to(ROOT), 'and', STUDIO.relative_to(ROOT))


if __name__ == '__main__':
    main()
