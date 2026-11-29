"""Homepage shell PBR channels for the source-fit 2023 helmet, and the straightened visor banner
(docs/MV33首页真实感二期深度升级执行文档.md, WS-A3; first built for docs/MV33首页真实感重做与赛历悬停修复详细设计文档.md).

The scene-page maps season-2023-{metallic,roughness}.webp leave the white paint at a metallic value of 7/255. The
homepage shell is dielectric car paint under a clear coat, so its pair carries the physical values themselves and is
used at full strength (window.MV33_HOME_SHELL in public/helmet-materials.js), sorted from the baked colour, the two
scene-page maps and the UV layout of the model:

    metallic    white, orange-red and navy paint 8        gold of the front emblem 215   the two suns of the sides 14   dark vents, seals, seams 5
    roughness   paint 51 (gold 38)                        matte borders of the dark parts up to 162               (side suns 48)

docs/MV33首页头盔高模回归与棚拍质感精修实操报告.md, WS-C5: under the studio light of the homepage a metal of 0.90 on the
sides mirrors the black flags and the large yellow suns of the sides went dark and green. They are yellow paint now
(SIDE_YELLOW, SIDE_YELLOW_ROUGH); the gold of the front emblem stays gold leaf.

The visor banner is straightened here: the navy ORACLE band of the product photograph curves down towards its ends,
while the visor band on the model is mapped row by row. Every column of the strip is shifted so that the band fills
rows BANNER_ROWS of the 2250x280 image, and the mirrored lens around and below it (red, orange, yellow, green) is
replaced by the band's own navy. The Mobil 1 wordmarks keep their printed red.

scripts/dump_source_fit_uv.cjs decodes the Draco model with the site's own decoder and this script rasterises the
UV triangles, so only texels the shell really samples are sorted. The rim of every island (its colour is blended
with the black backing) and everything outside the islands take the class of the nearest known texel.

Usage: .venv-maps/bin/python -I scripts/build_home_shell_pbr.py [--preview <dir>] [--out <dir>]
Writes public/max/materials/source-fit/season-2023-home-{metallic,roughness}.webp,
public/max/materials/season-2023-visor-banner.webp and their records in assets-manifest.json.
The shader samples the banner between v = 1 - 211 / 280 and 1 - 40 / 280 (public/helmet-materials.js).
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
SOURCE = PUBLIC / 'max/materials/source-fit'
MODEL = PUBLIC / 'gl/models/source-fit-season-2023.glb'
MESH = 'helmet'
MANIFEST = ROOT / 'assets-manifest.json'
BANNER_SOURCE = ROOT / 'assets/source/helmet-visor-banner/season-2023-visor-banner.webp'
BANNER = PUBLIC / 'max/materials/season-2023-visor-banner.webp'
BANNER_ROWS = (40, 211)                        # rows of the 2250x280 strip that the straightened band fills
BANNER_LOGOS = ((415, 136, 580, 212), (1680, 132, 1834, 214))   # Mobil 1 wordmarks (x0, y0, x1, y1) in the source strip
N = 2048                                        # side of the scene-page maps
PAINT, GOLD, RUBBER = 8, 215, 5                # metallic, 0-255: paint 0.031, gold of the front emblem 0.843, rubber 0.020
SIDE_YELLOW = 14                               # metallic of the two large suns on the sides: yellow paint, not metal
PAINT_ROUGH, GOLD_ROUGH, RUBBER_ROUGH = 51, 38, 162   # roughness, 0-255: paint 0.20, gold 0.149, rubber 0.635 (0.508 after the home scale)
SIDE_YELLOW_ROUGH = 48                         # roughness of the side suns, glossy paint
DARK = 80                                       # below this brightest channel the colour is rubber, not paint
GOLD_HUE, GOLD_SAT = (38.0, 70.0), 0.35         # yellow to orange-yellow, OpenCV degrees
# The two large suns of the sides lie on the back island of the layout, the upper half of the canvas, each far larger
# than any yellow of the front emblem (its sun and the outline of the bulls). They are yellow paint; the emblem's
# yellow stays gold leaf, as it is on the helmet.
SIDE_SUN_ROW, SIDE_SUN_AREA = 1050, 20000
MATTE_DETAIL = 90                               # scene-page roughness from which a darker detail counts as matte
MIN_WIDTH = 3                                   # dark lines thinner than this are printed outlines: they stay paint
RIM = 2                                         # island rim in px that takes the class of the next inner texel
SOFT = 0.6                                      # px, softens the class borders
FILES = {'metallic': 'season-2023-home-metallic.webp', 'roughness': 'season-2023-home-roughness.webp'}
ROLES = {'metallic': 'max-home-shell-metallic', 'roughness': 'max-home-shell-roughness'}
BANNER_ROLE = 'source-fit-visor-banner'
BANNER_METHOD = ('Straightened offline by scripts/build_home_shell_pbr.py from the pre-cropped strip (rows 1130-1410 of the '
                 '2250x3000 product photograph): the navy band and the Mobil 1 patches fill rows 40-211, the mirrored lens '
                 'around it is replaced by navy. No painted content was added.')
ORIGIN = ('public/max/materials/source-fit/season-2023-helmet.jpg, season-2023-roughness.webp, season-2023-metallic.webp '
          'and the UV triangles of public/gl/models/source-fit-season-2023.glb')
METHODS = {
    'metallic': 'Sorted offline by scripts/build_home_shell_pbr.py: paint 8, gold of the front emblem 215, suns of the sides 14 (yellow paint), dark vents and seals 5. Lossless. Homepage shell only.',
    'roughness': 'Sorted offline by scripts/build_home_shell_pbr.py: paint 51, gold 38, side suns 48, dark vents and seals 162. Lossless. Homepage shell only.',
}


def straighten_banner(source):
    """Shift every column of the strip so that the navy band fills BANNER_ROWS; drop the mirrored lens around it."""
    height, width = source.shape[:2]
    top, bottom = BANNER_ROWS
    if (width, height) != (2250, 280):
        sys.exit(f'the banner source must be 2250 x 280, not {width} x {height}')
    red, green, blue = source[..., 2].astype(np.float32), source[..., 1].astype(np.float32), source[..., 0].astype(np.float32)
    hsv = cv2.cvtColor(source, cv2.COLOR_BGR2HSV).astype(np.float32)
    # The band is navy: dark and blue. Its columns are the ones with a run of navy; the pivot housings at the ends are grey.
    navy_texels = (hsv[..., 0] >= 100) & (hsv[..., 0] <= 125) & (hsv[..., 1] >= 100) & (hsv[..., 2] <= 100)
    columns = np.flatnonzero(navy_texels.sum(axis=0) >= 30)
    if columns.size < width // 4:
        sys.exit('the navy band was not found in the banner source')
    # Its edges per column: navy is dark in red and green, and the white ORACLE letters inside it are bridged by a wide horizontal blur.
    dark = ((red < 75) & (green < 75) & (blue < 100)).astype(np.float32)
    solid = band_solid(dark)
    found = [(x, rows[0], rows[-1]) for x in range(columns[0], columns[-1] + 1) for rows in [np.flatnonzero(solid[:, x])] if rows.size]
    found = [(x, a, b) for x, a, b in found if 120 <= b - a <= 220]      # stray lens corners also read as dark
    longest, run = [], []
    for item in found:                                       # the longest unbroken run of columns is the band
        run = (run + [item]) if run and item[0] == run[-1][0] + 1 else [item]
        longest = run if len(run) > len(longest) else longest
    if len(longest) < width // 4:
        sys.exit('the navy band is too short in the banner source')
    columns = np.array([item[0] for item in longest])
    edges = np.array([item[1:] for item in longest])
    curves = [np.poly1d(np.polyfit(columns.astype(np.float64), edges[:, i].astype(np.float64), 2)) for i in (0, 1)]
    navy = np.median(source[solid & (dark > 0)].reshape(-1, 3), axis=0)
    cleaned = drop_lens(source, navy)
    # Column by column: source rows [curve_top, curve_bottom] become rows BANNER_ROWS.
    xs = np.arange(width, dtype=np.float32)
    ys = np.arange(height, dtype=np.float32)
    band_top, band_bottom = curves[0](xs).astype(np.float32), curves[1](xs).astype(np.float32)
    scale = (bottom - top) / np.maximum(band_bottom - band_top, 60.0)
    map_y = band_top[None, :] + (ys[:, None] - top) * scale[None, :]
    map_x = np.broadcast_to(xs[None, :], map_y.shape)
    straight = cv2.remap(cleaned, map_x, map_y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    straight = drop_lens(np.rint(straight).astype(np.uint8), navy)     # the resampling mixes lens colours back in at borders
    x0, x1, _ = shader_window(straight)
    straight[bottom + 2:, x0:x1] = navy                                # mipmaps of the strip reach a few rows below the band
    straight[:top - 3] = straight[top - 3]                             # no shell paint above the band
    window = straight[top:bottom + 1, x0:x1]
    replaced = float((np.abs(window.astype(np.float32) - navy).max(axis=2) <= 3).mean())
    print(f"banner: navy band found in {columns[0]}..{columns[-1]}, rows {edges[:, 0].min()}..{edges[:, 1].max()}, straightened into rows {top}..{bottom}; "
          f"navy (band and replacement) fills {replaced:.1%} of the sampled rows")
    return np.rint(straight).astype(np.uint8), {'first': int(columns[0]), 'last': int(columns[-1]), 'topRow': int(edges[:, 0].min()),
                                               'bottomRow': int(edges[:, 1].max()), 'navy': [int(v) for v in navy[::-1]], 'replaced': replaced}


def band_solid(dark):
    """Navy runs with the white letters inside bridged."""
    return cv2.filter2D(dark.astype(np.float32), -1, np.ones((9, 41), np.float32) / 369, borderType=cv2.BORDER_CONSTANT) > .45


def is_lens(hsv):
    """Saturated red, orange, yellow or green: the mirrored lens around the band, never the band (navy) or white paint."""
    return (hsv[..., 1] > 76) & ((hsv[..., 0] <= 100) | (hsv[..., 0] >= 160))


def is_visible_lens(hsv):
    """Lens colour a viewer would notice: saturated, bright, and not the blue-grey of the band's own antialiasing."""
    return (hsv[..., 1] >= 120) & (hsv[..., 2] >= 90) & ((hsv[..., 0] <= 96) | (hsv[..., 0] >= 160))


def drop_lens(image, navy):
    """Replace the lens colours by the band's navy, with a soft edge; the Mobil 1 wordmarks keep their printed red."""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV).astype(np.float32)
    lens = is_lens(hsv).astype(np.uint8)
    for x0, y0, x1, y1 in BANNER_LOGOS:
        lens[y0:y1 + 1, x0:x1 + 1] = 0
    lens = cv2.dilate(lens, np.ones((3, 3), np.uint8))                   # thin flares are caught even after the resampling
    lens = cv2.GaussianBlur(lens.astype(np.float32), (0, 0), 0.8)[..., None]
    return np.clip(image.astype(np.float32) * (1 - lens) + navy * lens, 0, 255)


def shader_window(straight):
    """Columns and rows of the strip that the visor band of public/helmet-materials.js can sample."""
    shader = (ROOT / 'public/helmet-materials.js').read_text()
    # The banner is mapped by the azimuth around the helmet: u = 0.5 + atan(x, z) * stretch.
    found = re.search(r'float mvAz=atan\(mvPos\.x,max\(mvPos\.z,0\.001\)\);.*?bannerUv=vec2\(0\.5\+mvAz\*([\d.]+),mix\(([\d.]+),([\d.]+),', shader, re.S)
    if not found:
        sys.exit('cannot find the visor banner coordinates in public/helmet-materials.js')
    stretch, v0, v1 = (float(v) for v in found.groups())
    top, bottom = BANNER_ROWS
    if abs(1 - bottom / straight.shape[0] - v0) > 5e-6 or abs(1 - top / straight.shape[0] - v1) > 5e-6:
        sys.exit(f'BANNER_ROWS {BANNER_ROWS} do not match the v range {v0}..{v1} of the visor banner in public/helmet-materials.js')
    half = 0.85 * stretch                                      # half of the visible arc of the visor, in azimuth
    return int((0.5 - half) * straight.shape[1]), int(np.ceil((0.5 + half) * straight.shape[1])), shader


def banner_checks(straight, facts):
    """No lens colour is left in the rows the shader samples, and the band is level from end to end."""
    top, bottom = BANNER_ROWS
    x0, x1, shader = shader_window(straight)
    red, green, blue = [straight[..., i].astype(np.float32) for i in (2, 1, 0)]
    hsv = cv2.cvtColor(straight, cv2.COLOR_BGR2HSV).astype(np.float32)
    warm = is_visible_lens(hsv)[top:bottom + 1, x0:x1]
    for lx0, ly0, lx1, ly1 in BANNER_LOGOS:                             # the logos keep their printed red
        warm[max(ly0 - 60, 0):ly1 + 60, max(lx0 - x0, 0):lx1 + 1 - x0] = False
    # The band's top edge, measured again on the straightened strip: below the band everything is navy by construction.
    dark = (red < 75) & (green < 75) & (blue < 100)
    solid = band_solid(dark)[top - 12:top + 13]
    inner = np.arange(facts['first'] + 60, facts['last'] - 60)
    firsts = np.array([np.flatnonzero(solid[:, x])[0] + top - 12 if solid[:, x].any() else -999 for x in inner])
    off = np.abs(firsts - top)
    facts['levelOffsetPx'] = {'median': float(np.median(off)), 'p95': float(np.percentile(off, 95)), 'max': int(off.max())}
    core = np.zeros(straight.shape[:2], bool)
    core[top + 16:bottom - 15, facts['first'] + 60:facts['last'] - 59] = True
    odd = float((~dark[core] & ~(straight[core].min(axis=1) > 150)).mean())
    print('banner: level offset', facts['levelOffsetPx'], f'px; neither navy nor white in the band {odd:.2%}; shader window columns {x0}..{x1}')
    return {
        'bannerHasNoLensColour': not bool(warm.any()),
        'bannerBandIsLevel': facts['levelOffsetPx']['median'] <= 2 and facts['levelOffsetPx']['p95'] <= 5,
        'bannerIsNavyOrWhite': odd < .05,
        'bannerRowsMatchTheShader': True,                              # shader_window() stops the build otherwise
    }


def uv_triangles():
    """Pixel coordinates of every UV triangle of the shell; the layout repeats twice around the helmet."""
    with tempfile.TemporaryDirectory(prefix='mv33-shell-uv-') as tmp:
        result = subprocess.run(['node', str(ROOT / 'scripts/dump_source_fit_uv.cjs'), str(MODEL), MESH, tmp], capture_output=True, text=True)
        if result.returncode:
            sys.exit(f'cannot read the UV layout of {MODEL.name}:\n{result.stderr.strip()}')
        uv = np.fromfile(Path(tmp) / f'{MESH}.uv.f32', dtype='<f4').reshape(-1, 2)
        index = np.fromfile(Path(tmp) / f'{MESH}.idx.u32', dtype='<u4').reshape(-1, 3)
    triangles = uv[index]
    triangles[:, :, 0] %= 1.0
    return np.rint(triangles * N).astype(np.int32)


def sampled(triangles):
    """Texels whose centre lies inside a triangle (glTF UV origin: top-left; the baked maps are used with flipY off)."""
    mask = np.zeros((N, N), np.uint8)
    for a, b, c in triangles:
        for shift in (-N, 0, N):
            cv2.fillPoly(mask, [(np.stack([a, b, c]) + [shift, 0]).astype(np.int32)], 1)
    return mask.astype(bool)


def nearest(values, known):
    """The values where known, elsewhere those of the nearest known texel. The layout wraps left to right."""
    tiled = np.concatenate([values] * 3, axis=1)
    known = np.concatenate([known] * 3, axis=1)
    _, labels = cv2.distanceTransformWithLabels((~known).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE, labelType=cv2.DIST_LABEL_PIXEL)
    # Every known texel carries its own label, whatever number OpenCV picks for it: learn label -> texel from them.
    texels = np.flatnonzero(known.reshape(-1))
    lookup = np.zeros(int(labels[known].max()) + 1, np.int64)
    lookup[labels[known]] = texels
    return tiled.reshape(-1)[lookup[labels]].reshape(N, 3 * N)[:, N:2 * N]


def soft(weight):
    """Class weight with soft borders."""
    wide = cv2.GaussianBlur(np.concatenate([weight] * 3, axis=1), (0, 0), SOFT)
    return np.clip(wide[:, N:2 * N], 0, 1)


def build():
    """Sort the texels of the baked colour into paint, gold and rubber; return the two maps and the classes."""
    base = np.asarray(Image.open(SOURCE / 'season-2023-helmet.jpg').convert('RGB').resize((N, N), Image.BOX))
    hue, sat, value = [cv2.cvtColor(base.astype(np.float32) / 255, cv2.COLOR_RGB2HSV)[..., i] for i in range(3)]
    value *= 255
    rough = np.asarray(Image.open(SOURCE / 'season-2023-roughness.webp').convert('L')).astype(np.float32)
    metal = np.asarray(Image.open(SOURCE / 'season-2023-metallic.webp').convert('L')).astype(np.float32)
    if rough.shape != (N, N) or metal.shape != (N, N):
        sys.exit(f'the scene-page maps must be {N} x {N}')
    covered = sampled(uv_triangles())
    known = cv2.erode(covered.astype(np.uint8), np.ones((2 * RIM + 1, 2 * RIM + 1), np.uint8)).astype(bool)
    dark = known & ((value < DARK) | ((rough >= MATTE_DETAIL) & (value < 2 * DARK)))
    # A dark hairline is a printed outline under the clear coat, or the edge of an island: it is not rubber.
    solid = cv2.morphologyEx(dark.astype(np.uint8), cv2.MORPH_OPEN, np.ones((MIN_WIDTH, MIN_WIDTH), np.uint8)).astype(bool)
    yellow = (hue >= GOLD_HUE[0]) & (hue <= GOLD_HUE[1]) & (sat >= GOLD_SAT)
    side = np.zeros(yellow.shape, bool)
    count, labels, stats, centres = cv2.connectedComponentsWithStats(yellow.astype(np.uint8), 8)
    for part in range(1, count):
        if stats[part, 4] >= SIDE_SUN_AREA and centres[part][1] < SIDE_SUN_ROW and known[labels == part].mean() > .5:
            side |= labels == part
    gold = known & ((yellow | (metal >= 90)) & ~dark & ~side)
    rubber = soft(nearest(solid.astype(np.float32), known))
    gold = soft(nearest(gold.astype(np.float32), known)) * (1 - rubber)
    side = soft(nearest(side.astype(np.float32), known)) * (1 - rubber) * (1 - gold)
    maps = {
        'metallic': np.rint(PAINT + (GOLD - PAINT) * gold + (SIDE_YELLOW - PAINT) * side + (RUBBER - PAINT) * rubber).astype(np.uint8),
        'roughness': np.rint(PAINT_ROUGH + (GOLD_ROUGH - PAINT_ROUGH) * gold + (SIDE_YELLOW_ROUGH - PAINT_ROUGH) * side + (RUBBER_ROUGH - PAINT_ROUGH) * rubber).astype(np.uint8),
    }
    return maps, {'covered': covered, 'known': known, 'rubber': rubber, 'gold': gold, 'side': side, 'base': base, 'dark': dark, 'solid': solid, 'sideParts': int(sum(
        stats[part, 4] >= SIDE_SUN_AREA and centres[part][1] < SIDE_SUN_ROW for part in range(1, count)))}


def measures(maps, classes):
    """Shares and medians on the texels the shell samples, away from the island rims."""
    known, rubber, gold, side = classes['known'], classes['rubber'], classes['gold'], classes['side']
    paint = known & (rubber < .5) & (gold < .5) & (side < .5)
    golden, sunny, matte = known & (gold >= .5), known & (side >= .5), known & (rubber >= .5)
    middle = lambda image, mask: float(np.median(image[mask])) if mask.any() else float('nan')
    return {
        'sampledShare': float(classes['covered'].mean()),
        'paintShare': float(paint.sum() / known.sum()), 'goldShare': float(golden.sum() / known.sum()), 'sideShare': float(sunny.sum() / known.sum()),
        'rubberShare': float(matte.sum() / known.sum()), 'sideParts': classes['sideParts'],
        'paintMetallic': middle(maps['metallic'], paint), 'goldMetallic': middle(maps['metallic'], golden), 'rubberMetallic': middle(maps['metallic'], matte),
        'sideMetallic': middle(maps['metallic'], sunny), 'sideRoughness': middle(maps['roughness'], sunny),
        'paintRoughness': middle(maps['roughness'], paint), 'goldRoughness': middle(maps['roughness'], golden), 'rubberRoughness': middle(maps['roughness'], matte),
        'matteBorderShare': float(((maps['roughness'] >= 100) & (maps['roughness'] <= RUBBER_ROUGH) & known).sum() / known.sum()),
        'darkShare': float(classes['dark'].sum() / known.sum()), 'solidShare': float(classes['solid'].sum() / known.sum()),
    }


def preview(maps, classes, out_dir):
    """Colour, the two maps and the classes side by side: paint as photographed, gold yellow, side suns cyan, rubber magenta."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rubber, gold, side = classes['rubber'], classes['gold'], classes['side']
    classes_image = classes['base'].astype(np.float32) * (1 - np.maximum(np.maximum(rubber, gold), side))[..., None]
    classes_image += np.float32([255, 0, 200]) * rubber[..., None] + np.float32([255, 230, 0]) * gold[..., None] + np.float32([0, 220, 255]) * side[..., None]
    panels = [classes['base'], np.repeat(maps['metallic'][..., None], 3, axis=2), np.repeat(maps['roughness'][..., None] * 2, 3, axis=2), classes_image]
    assert all(panel.shape == (N, N, 3) for panel in panels)       # one slipped axis once cost 100 GB of swap
    Image.fromarray(np.uint8(np.clip(np.concatenate(panels, axis=1), 0, 255))).resize((2400, 600), Image.LANCZOS).save(out_dir / 'home-shell-pbr.jpg', quality=90)


def rgb(array):
    return np.repeat(array[..., None], 3, axis=2)


def publish():
    """Register the maps and the banner in the asset ledger, replacing the records of an earlier build."""
    entries = [(SOURCE / name, ROLES[kind], ORIGIN, 'derived', METHODS[kind]) for kind, name in FILES.items()]
    entries.append((BANNER, BANNER_ROLE, str(BANNER_SOURCE.relative_to(ROOT)), 'derived', BANNER_METHOD))
    paths = [str(path.relative_to(ROOT)) for path, *_ in entries]
    records = [r for r in json.loads(MANIFEST.read_text()) if r.get('path') not in paths]
    for path, role, source, status, method in entries:
        data = path.read_bytes()
        records.append({'path': str(path.relative_to(ROOT)), 'source': source, 'role': role, 'bytes': len(data),
                        'sha256': hashlib.sha256(data).hexdigest(), 'status': status, 'method': method})
    MANIFEST.write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description='Build the homepage shell PBR maps and the straightened visor banner.')
    parser.add_argument('--preview', type=Path, help='also write a review image into this directory')
    parser.add_argument('--out', type=Path, help='write the maps as PNG here instead of publishing (testing)')
    args = parser.parse_args()
    maps, classes = build()
    numbers = measures(maps, classes)
    print(f"sampled {numbers['sampledShare']:.1%} of the canvas; dark texels {numbers['darkShare']:.2%}, of which solid {numbers['solidShare']:.2%}; "
          f"paint {numbers['paintShare']:.2%}, gold of the emblem {numbers['goldShare']:.2%}, side suns {numbers['sideShare']:.2%} ({numbers['sideParts']} parts), "
          f"dark parts {numbers['rubberShare']:.2%} of the sampled texels")
    print(f"maps: metallic {int(maps['metallic'].min())}..{int(maps['metallic'].max())}, roughness {int(maps['roughness'].min())}..{int(maps['roughness'].max())}")
    print(f"metallic: paint {numbers['paintMetallic']:.0f}, gold {numbers['goldMetallic']:.0f}, side suns {numbers['sideMetallic']:.0f}, dark parts {numbers['rubberMetallic']:.0f}; "
          f"roughness: paint {numbers['paintRoughness']:.0f}, gold {numbers['goldRoughness']:.0f}, side suns {numbers['sideRoughness']:.0f}, dark parts {numbers['rubberRoughness']:.0f}, "
          f"matte borders (100-{RUBBER_ROUGH}) {numbers['matteBorderShare']:.3%} of the sampled texels")
    checks = {
        'paintIsDielectric': numbers['paintMetallic'] == PAINT and 49 <= numbers['paintRoughness'] <= 53,
        'goldSunIsMetal': numbers['goldMetallic'] == GOLD and numbers['goldShare'] > .003,
        'sideSunsAreYellowPaint': numbers['sideParts'] == 2 and numbers['sideMetallic'] == SIDE_YELLOW and numbers['sideRoughness'] == SIDE_YELLOW_ROUGH and numbers['sideShare'] > .01,
        'darkPartsAreRubber': numbers['rubberMetallic'] == RUBBER and 120 <= numbers['rubberRoughness'] <= RUBBER_ROUGH and numbers['rubberShare'] > .001,
        'range': RUBBER <= int(maps['metallic'].min()) <= PAINT <= int(maps['metallic'].max()) <= GOLD
                 and GOLD_ROUGH <= int(maps['roughness'].min()) <= PAINT_ROUGH and int(maps['roughness'].max()) <= RUBBER_ROUGH,
    }
    source = cv2.imread(str(BANNER_SOURCE), cv2.IMREAD_COLOR)
    straight, facts = straighten_banner(source)
    checks.update(banner_checks(straight, facts))
    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(args.preview / 'visor-banner-straight.png'), straight)
        cv2.imwrite(str(args.preview / 'visor-banner-source.png'), source)
        preview(maps, classes, args.preview)
        print('review images:', args.preview)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for kind, array in maps.items():
            Image.fromarray(rgb(array)).save(args.out / f'{kind}.png')
        cv2.imwrite(str(args.out / 'visor-banner.png'), straight)
        print('written to', args.out)
    else:
        for kind, name in FILES.items():
            Image.fromarray(rgb(maps[kind])).save(SOURCE / name, 'WEBP', lossless=True, method=6)
            checks[f'lossless_{kind}'] = bool(np.array_equal(np.asarray(Image.open(SOURCE / name).convert('RGB')), rgb(maps[kind])))
        ok, encoded = cv2.imencode('.webp', straight, [cv2.IMWRITE_WEBP_QUALITY, 94])
        if not ok:
            sys.exit('cannot encode the visor banner')
        BANNER.write_bytes(encoded.tobytes())
        back = cv2.imread(str(BANNER), cv2.IMREAD_COLOR)
        checks['bannerDecodes'] = back is not None and back.shape == straight.shape and float(np.abs(back.astype(np.float32) - straight).mean()) < 2.0
        publish()
        print('published ' + ', '.join(f'{name} {(SOURCE / name).stat().st_size / 1024:.1f} KB' for name in FILES.values())
              + f', {BANNER.name} {BANNER.stat().st_size / 1024:.1f} KB')
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'} {name}")
    if not all(checks.values()):
        sys.exit(1)


if __name__ == '__main__':
    main()
