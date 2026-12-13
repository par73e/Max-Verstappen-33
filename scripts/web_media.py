"""Generate lightweight derived WebP display renditions under public/max/web/ without mutating originals."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
WEB_ROOT = PUBLIC / 'max' / 'web'
MANIFEST_PATH = ROOT / 'assets-manifest.json'

WEB_MEDIA_ALGO_VERSION = 'web-media-v1'
HOME_GALLERY_ALGO_VERSION = 'home-gallery-v1'

_SKIP_PREFIXES = (
    '/max/web/',
    '/max/archive/',
    '/max/calendar-2026/',
    '/max/head-webp-',
    '/max/materials/',
)

_WIDTH_SUFFIX_RE = re.compile(r'^(?P<stem>.+)-w(?P<width>\d+)$')
_DEFAULT_QUALITY_OVERRIDES = {
    'footer-max-worn-2024.webp': 85,
}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def _recipe_hash(params: dict) -> str:
    payload = json.dumps(params, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    return _sha256_bytes(payload)


def _load_manifest() -> list:
    if not MANIFEST_PATH.is_file():
        return []
    return json.loads(MANIFEST_PATH.read_text())


def _manifest_by_path(records: list | None = None) -> dict:
    items = _load_manifest() if records is None else records
    return {r['path']: r for r in items if isinstance(r, dict) and r.get('path')}


def _upsert_manifest(records: list):
    if not records:
        return
    text = MANIFEST_PATH.read_text() if MANIFEST_PATH.is_file() else '[]\n'
    existing = json.loads(text)
    incoming_by_path = {r['path']: r for r in records}
    out_records = []
    seen = set()
    for r in existing:
        p = r.get('path') if isinstance(r, dict) else None
        if p in incoming_by_path:
            out_records.append(incoming_by_path[p])
            seen.add(p)
        else:
            out_records.append(r)
    for r in records:
        if r['path'] not in seen:
            out_records.append(r)
            seen.add(r['path'])
    written = json.dumps(out_records, ensure_ascii=False, indent=2) + '\n'
    if written != text:
        MANIFEST_PATH.write_text(written)


def _web_recipe(src_sha: str, max_width, quality: int) -> str:
    return _recipe_hash({
        'algoVersion': WEB_MEDIA_ALGO_VERSION,
        'srcSha256': src_sha,
        'maxWidth': int(max_width) if max_width else None,
        'quality': int(quality),
        'format': 'WEBP',
        'method': 6,
        'exifTranspose': True,
    })


def _home_gallery_recipe(src_sha: str, item: dict, quality: int) -> str:
    return _recipe_hash({
        'algoVersion': HOME_GALLERY_ALGO_VERSION,
        'srcSha256': src_sha,
        'aspect': list(item['aspect']),
        'cropCenter': list(item['cropCenter']),
        'targetSize': list(item['targetSize']),
        'grade': item.get('grade', 'color'),
        'quality': int(quality),
        'unsharp': [0.8, 35, 2],
        'format': 'WEBP',
        'method': 6,
        'exifTranspose': True,
    })


def _build_web_ledger_record(src: Path, out: Path, src_sha: str, recipe_hash: str, max_width, quality: int, index: dict) -> dict:
    out_raw = out.read_bytes()
    out_sha = _sha256_bytes(out_raw)
    with Image.open(out) as out_im:
        ow, oh = out_im.size
    src_rel = src.relative_to(ROOT).as_posix()
    out_rel = out.relative_to(ROOT).as_posix()
    src_entry = index.get(src_rel)
    record = {
        'path': out_rel,
    }
    if src_entry:
        if 'url' in src_entry:
            record['url'] = src_entry['url']
        if 'source' in src_entry:
            record['source'] = src_entry['source']
        if 'credit' in src_entry:
            record['credit'] = src_entry['credit']
    else:
        # Never fabricate external provenance when the local source file has no recorded origin.
        record['source'] = None
        record['provenanceStatus'] = 'unrecorded'
    resize_note = f', maxWidth {max_width}' if max_width else ''
    record.update({
        'role': 'max-web-derived',
        'derivedFrom': src_rel,
        'sourceSha256': src_sha,
        'algoVersion': WEB_MEDIA_ALGO_VERSION,
        'recipeHash': recipe_hash,
        'bytes': len(out_raw),
        'sha256': out_sha,
        'status': 'derived',
        'method': f'WebP {ow}x{oh} (quality {quality}{resize_note}) derived from {src_rel}; no retouching.',
    })
    return record


def _output_matches_ledger(out: Path, existing: dict | None, src_sha: str, recipe_hash: str) -> bool:
    if not out.is_file() or not existing:
        return False
    if existing.get('recipeHash') != recipe_hash or existing.get('sourceSha256') != src_sha:
        return False
    expected_sha = existing.get('sha256')
    if not expected_sha:
        return False
    return _sha256_file(out) == expected_sha


def _ensure_webp(src_url: str, max_width=None, quality: int = 82, *, versioned: bool = False):
    if not src_url or not src_url.startswith('/max/') or src_url.lower().endswith('.svg'):
        return src_url, None, None
    if any(src_url.startswith(prefix) for prefix in _SKIP_PREFIXES):
        src = PUBLIC / src_url.lstrip('/')
        if src.is_file():
            with Image.open(src) as im:
                url = versioned_url(src_url) if versioned else src_url
                return url, im.width, im.height
        return src_url, None, None

    src = PUBLIC / src_url.lstrip('/')
    if not src.is_file():
        return src_url, None, None

    rel = src.relative_to(PUBLIC / 'max')
    stem = f'{rel.stem}-w{max_width}' if max_width else rel.stem
    out = WEB_ROOT / rel.parent / f'{stem}.webp'
    out_rel = out.relative_to(ROOT).as_posix()

    src_sha = _sha256_file(src)
    recipe_hash = _web_recipe(src_sha, max_width, quality)
    index = _manifest_by_path()
    existing = index.get(out_rel)

    if not _output_matches_ledger(out, existing, src_sha, recipe_hash):
        out.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im)
            has_alpha = im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info)
            im = im.convert('RGBA' if has_alpha else 'RGB')
            if max_width and im.width > max_width:
                new_h = max(1, round(im.height * max_width / im.width))
                im = im.resize((max_width, new_h), Image.Resampling.LANCZOS)
            im.save(out, format='WEBP', quality=quality, method=6)
        record = _build_web_ledger_record(src, out, src_sha, recipe_hash, max_width, quality, index)
        _upsert_manifest([record])
        out_sha = record['sha256']
    else:
        out_sha = existing['sha256']

    with Image.open(out) as out_im:
        w, h = out_im.size
    rel_public = '/' + out.relative_to(PUBLIC).as_posix()
    if versioned:
        rel_public = f'{rel_public}?v={out_sha[:12]}'
    return rel_public, w, h


def versioned_url(public_url: str) -> str:
    """Append ?v=<12-char sha256> for a file under public/ to bust 7-day caches deterministically."""
    if not public_url or not public_url.startswith('/') or '?v=' in public_url:
        return public_url
    clean = public_url.split('?', 1)[0].split('#', 1)[0]
    target = PUBLIC / clean.lstrip('/')
    if not target.is_file():
        return public_url
    return f'{clean}?v={_sha256_file(target)[:12]}'


def web_image(src_url: str, max_width=None, quality: int = 82, *, versioned: bool = False) -> str:
    """Return a derived WebP URL under /max/web/ for a raster /max/ asset."""
    url, _, _ = _ensure_webp(src_url, max_width=max_width, quality=quality, versioned=versioned)
    return url


def web_image_meta(src_url: str, max_width=None, quality: int = 82, *, versioned: bool = False):
    """Return (webp_url, width, height) for a raster /max/ asset."""
    return _ensure_webp(src_url, max_width=max_width, quality=quality, versioned=versioned)


def _crop_aspect(im: Image.Image, aspect_w: float, aspect_h: float, cx: float, cy: float) -> Image.Image:
    w, h = im.size
    target_ar = aspect_w / aspect_h
    if (w / h) > target_ar:
        new_w = int(round(h * target_ar))
        new_h = h
    else:
        new_w = w
        new_h = int(round(w / target_ar))
    left = max(0, min(w - new_w, int(round(cx * w - new_w / 2))))
    top = max(0, min(h - new_h, int(round(cy * h - new_h / 2))))
    return im.crop((left, top, left + new_w, top + new_h))


def _navy_mono(im: Image.Image) -> Image.Image:
    """Apply MV33 cool-slate-navy editorial monochrome split-tone LUT (#101b30 -> #f2f5fa)."""
    g = ImageOps.grayscale(im)
    g = ImageOps.autocontrast(g, cutoff=(0.4, 0.4))
    g = ImageEnhance.Contrast(g).enhance(1.06)
    r_lut, g_lut, b_lut = [], [], []
    for v in range(256):
        t = v / 255.0
        r_lut.append(max(0, min(255, int(round(16 + (242 - 16) * (t ** 0.98))))))
        g_lut.append(max(0, min(255, int(round(27 + (245 - 27) * (t ** 0.96))))))
        b_lut.append(max(0, min(255, int(round(46 + (250 - 46) * (t ** 0.92))))))
    return Image.merge('RGB', (g.point(r_lut), g.point(g_lut), g.point(b_lut)))


def build_home_gallery():
    """Build the 10 Retina-crisp horizontal editorial plates under public/max/home-gallery/."""
    manifest_path = ROOT / 'assets/source/home-gallery/manifest.json'
    items = json.loads(manifest_path.read_text())
    out_dir = PUBLIC / 'max' / 'home-gallery'
    out_dir.mkdir(parents=True, exist_ok=True)
    index = _manifest_by_path()

    results = []
    ledger = []
    for item in items:
        slot = int(item['slot'])
        src = ROOT / item['file']
        src_sha = _sha256_file(src)
        if src_sha != item['sha256']:
            raise SystemExit(f'home-gallery source does not match its recorded sha256: {src}')

        out = out_dir / f'slot-{slot:02d}.webp'
        out_rel = out.relative_to(ROOT).as_posix()
        quality = 85 if slot in (2, 7) else 84
        recipe_hash = _home_gallery_recipe(src_sha, item, quality)
        existing = index.get(out_rel)

        if not _output_matches_ledger(out, existing, src_sha, recipe_hash):
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im).convert('RGB')
                aw, ah = item['aspect']
                cx, cy = item['cropCenter']
                cropped = _crop_aspect(im, aw, ah, cx, cy)
                tw, th = item['targetSize']
                if cropped.width > tw or cropped.height > th:
                    scale = min(tw / cropped.width, th / cropped.height)
                    nw = max(1, int(round(cropped.width * scale)))
                    nh = max(1, int(round(cropped.height * scale)))
                    cropped = cropped.resize((nw, nh), Image.Resampling.LANCZOS)
                cropped = cropped.filter(ImageFilter.UnsharpMask(radius=0.8, percent=35, threshold=2))
                if item.get('grade') == 'navy-mono':
                    cropped = _navy_mono(cropped)
                cropped.save(out, format='WEBP', quality=quality, method=6)

        raw = out.read_bytes()
        out_sha = _sha256_bytes(raw)
        with Image.open(out) as out_im:
            ow, oh = out_im.size
        rel_public = '/' + out.relative_to(PUBLIC).as_posix()
        results.append({
            'slot': slot,
            'path': rel_public,
            'versionedPath': f'{rel_public}?v={out_sha[:12]}',
            'sha256': out_sha,
            'caption': item['caption'],
            'alt': item['alt'],
            'outWidth': ow,
            'outHeight': oh,
        })
        ledger.append({
            'path': out_rel,
            'url': item['url'],
            'source': item['sourcePage'],
            'credit': item['credit'],
            'role': 'max-home-horizontal-editorial',
            'derivedFrom': item['file'],
            'sourceSha256': src_sha,
            'algoVersion': HOME_GALLERY_ALGO_VERSION,
            'recipeHash': recipe_hash,
            'bytes': len(raw),
            'sha256': out_sha,
            'status': 'derived',
            'method': f"WebP {ow}x{oh} ({item.get('grade', 'color')}, quality {quality}) cropped from {item['width']}x{item['height']} official photograph; no AI or face retouching.",
        })

    _upsert_manifest(ledger)
    return results


def _resolve_web_source(web_file: Path):
    rel = web_file.relative_to(WEB_ROOT)
    m = _WIDTH_SUFFIX_RE.match(rel.stem)
    if m:
        stem = m.group('stem')
        max_width = int(m.group('width'))
    else:
        stem = rel.stem
        max_width = None
    parent = PUBLIC / 'max' / rel.parent
    cands = sorted(p for p in parent.glob(stem + '.*') if p.is_file() and p.suffix.lower() != '.svg')
    if len(cands) != 1:
        raise SystemExit(f'Cannot uniquely resolve source for {web_file}: {cands}')
    quality = _DEFAULT_QUALITY_OVERRIDES.get(rel.as_posix(), 82)
    return cands[0], max_width, quality


def sync_web_manifest() -> dict:
    """Register existing public/max/web/** and home-gallery/** derived files into assets-manifest.json without re-encoding."""
    index = _manifest_by_path()
    ledger = []
    web_count = 0
    if WEB_ROOT.is_dir():
        for wf in sorted(p for p in WEB_ROOT.rglob('*.webp') if p.is_file()):
            src, max_width, quality = _resolve_web_source(wf)
            src_sha = _sha256_file(src)
            recipe_hash = _web_recipe(src_sha, max_width, quality)
            ledger.append(_build_web_ledger_record(src, wf, src_sha, recipe_hash, max_width, quality, index))
            web_count += 1

    hg_manifest = ROOT / 'assets/source/home-gallery/manifest.json'
    hg_count = 0
    if hg_manifest.is_file():
        items = json.loads(hg_manifest.read_text())
        for item in items:
            slot = int(item['slot'])
            src = ROOT / item['file']
            out = PUBLIC / 'max' / 'home-gallery' / f'slot-{slot:02d}.webp'
            if not src.is_file() or not out.is_file():
                continue
            src_sha = _sha256_file(src)
            if src_sha != item['sha256']:
                raise SystemExit(f'home-gallery source hash mismatch: {src}')
            quality = 85 if slot in (2, 7) else 84
            recipe_hash = _home_gallery_recipe(src_sha, item, quality)
            raw = out.read_bytes()
            with Image.open(out) as out_im:
                ow, oh = out_im.size
            ledger.append({
                'path': out.relative_to(ROOT).as_posix(),
                'url': item['url'],
                'source': item['sourcePage'],
                'credit': item['credit'],
                'role': 'max-home-horizontal-editorial',
                'derivedFrom': item['file'],
                'sourceSha256': src_sha,
                'algoVersion': HOME_GALLERY_ALGO_VERSION,
                'recipeHash': recipe_hash,
                'bytes': len(raw),
                'sha256': _sha256_bytes(raw),
                'status': 'derived',
                'method': f"WebP {ow}x{oh} ({item.get('grade', 'color')}, quality {quality}) cropped from {item['width']}x{item['height']} official photograph; no AI or face retouching.",
            })
            hg_count += 1

    _upsert_manifest(ledger)
    return {'web': web_count, 'homeGallery': hg_count, 'totalUpserted': len(ledger)}


def verify_media_manifest() -> list:
    """Verify all public/max/web and public/max/home-gallery files and their manifest source/output hashes."""
    errors = []
    index = _manifest_by_path()
    if WEB_ROOT.is_dir():
        for wf in sorted(p for p in WEB_ROOT.rglob('*.webp') if p.is_file()):
            rel = wf.relative_to(ROOT).as_posix()
            rec = index.get(rel)
            if not rec:
                errors.append(f'missing manifest entry: {rel}')
                continue
            src_rel = rec.get('derivedFrom')
            if not src_rel or not (ROOT / src_rel).is_file():
                errors.append(f'missing derivedFrom source for {rel}: {src_rel}')
            else:
                actual_src_sha = _sha256_file(ROOT / src_rel)
                if actual_src_sha != rec.get('sourceSha256'):
                    errors.append(f'sourceSha256 mismatch for {rel}')
            actual_out_sha = _sha256_file(wf)
            if actual_out_sha != rec.get('sha256'):
                errors.append(f'output sha256 mismatch for {rel}')
            if wf.stat().st_size != rec.get('bytes'):
                errors.append(f'output bytes mismatch for {rel}')
            if not rec.get('recipeHash') or not rec.get('algoVersion'):
                errors.append(f'missing recipeHash/algoVersion for {rel}')

    hg_dir = PUBLIC / 'max' / 'home-gallery'
    if hg_dir.is_dir():
        for hf in sorted(hg_dir.glob('*.webp')):
            rel = hf.relative_to(ROOT).as_posix()
            rec = index.get(rel)
            if not rec:
                errors.append(f'missing manifest entry: {rel}')
                continue
            src_rel = rec.get('derivedFrom')
            if not src_rel or not (ROOT / src_rel).is_file():
                errors.append(f'missing derivedFrom source for {rel}: {src_rel}')
            elif _sha256_file(ROOT / src_rel) != rec.get('sourceSha256'):
                errors.append(f'sourceSha256 mismatch for {rel}')
            if _sha256_file(hf) != rec.get('sha256'):
                errors.append(f'output sha256 mismatch for {rel}')
            if hf.stat().st_size != rec.get('bytes'):
                errors.append(f'output bytes mismatch for {rel}')
            if not rec.get('recipeHash') or not rec.get('algoVersion'):
                errors.append(f'missing recipeHash/algoVersion for {rel}')
    return errors


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='MV33 derived web media manifest tools')
    parser.add_argument('--sync-manifest', action='store_true', help='Sync existing derived WebP files into assets-manifest.json')
    parser.add_argument('--verify', action='store_true', help='Verify derived WebP source and output hashes against assets-manifest.json')
    args = parser.parse_args()
    if args.sync_manifest:
        summary = sync_web_manifest()
        print('Synced derived media manifest:', json.dumps(summary))
    if args.verify:
        errs = verify_media_manifest()
        if errs:
            raise SystemExit('\n'.join(errs))
        print('Verified derived media manifest: PASS')
