"""Homepage art-direction DOM refinements for MV33.

Contract: ``scripts/build.py`` invokes ``apply_home_art(soup)`` **once**, right
before writing ``public/index.html``, after gallery, menu, socials, champion
(``.is-lando-exe``), On/Off Track and footer ``src``/copy have all been written.

All transforms are idempotent, compare image sources by query-stripped path,
validate every fallback against files actually present under ``public/``, and
preserve all Webflow / GSAP / Taxi / Rive hooks plus ``.mv-zh`` bilingual copy.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'

OTOT_HEAD_INWARD_PATH = '/max/otot-head-inward-2026.webp'
FOOTER_PATTERN_PATH = '/max/footer-pattern.svg'

# Reproducible provenance for art-direction derived assets referenced here.
ASSET_SOURCES = {
    OTOT_HEAD_INWARD_PATH: {
        'url': 'https://media.formula1.com/image/upload/f_png,q_100/v1740000001/common/f1/2026/redbullracing/maxver01/2026redbullracingmaxver01right.png',
        'source': 'https://www.formula1.com/en/drivers/max-verstappen',
        'sourceSha256': 'f7703fb601ae1f7d1a77abcff18780b3c90589b6a1fd725200de4caa20bc612c',
        'cropBox': [160, 0, 1060, 1800],
        'size': [900, 1800],
        'method': 'Tighter head-and-collar crop of official 2026 F1 studio RGBA cutout (3/4 left-facing torso, no horizontal flip so suit lettering stays legible).',
    },
    FOOTER_PATTERN_PATH: {
        'url': '',
        'source': 'local vector art-direction asset',
        'method': 'Organic racing-circuit topographic contour SVG matching MV33 navy/orange palette.',
    },
}

_GALLERY_CANDIDATES = [f'/max/home-gallery/slot-{i:02d}.webp' for i in range(10)]

_MENU_CURATED_CANDIDATES = [
    '/max/web/curated/celebration-us-01.webp',
    '/max/web/curated/celebration-br-01.webp',
    '/max/web/curated/off-casual-01.webp',
    '/max/web/curated/sim-00.webp',
    '/max/web/curated/gt3-03.webp',
    '/max/web/curated/off-kart-01.webp',
]

_SOCIAL_CURATED_ORDER = [
    '/max/web/photo-04.webp',
    '/max/web/photo-05.webp',
    '/max/web/photo-12.webp',
    '/max/web/photo-15.webp',
    '/max/web/photo-21.webp',
    '/max/web/photo-10.webp',
    '/max/web/photo-07.webp',
]

_SOCIAL_CANDIDATES = [
    *_SOCIAL_CURATED_ORDER,
    '/max/web/photo-00.webp',
    '/max/web/photo-01.webp',
    '/max/web/photo-02.webp',
    '/max/web/photo-06.webp',
    '/max/web/photo-11.webp',
    '/max/web/photo-27.webp',
]


def _norm_path(src: str | None) -> str:
    if not src:
        return ''
    return urlsplit(src.strip()).path


def _public_exists(web_path: str) -> bool:
    clean = _norm_path(web_path)
    if not clean.startswith('/'):
        return False
    return (PUBLIC / clean.lstrip('/')).is_file()


def _versioned(web_path: str) -> str:
    clean = _norm_path(web_path)
    disk = PUBLIC / clean.lstrip('/')
    if not disk.is_file():
        return clean
    digest = hashlib.sha256(disk.read_bytes()).hexdigest()[:8]
    return f'{clean}?v={digest}'


def _existing_pool(candidates: list[str]) -> list[str]:
    return [p for p in candidates if _public_exists(p)]


def _dedupe_image_srcs(images, fallback_pool: list[str], reserved: set[str] | None = None) -> set[str]:
    pool = _existing_pool(fallback_pool)
    blocked = set(reserved or ())
    seen: set[str] = set()
    used = {_norm_path(img.get('src')) for img in images if _norm_path(img.get('src'))}
    for img in images:
        key = _norm_path(img.get('src'))
        if key and key not in seen and key not in blocked and _public_exists(key):
            seen.add(key)
            continue
        replacement = next((c for c in pool if c not in seen and c not in blocked and c not in used), None)
        if replacement is None:
            replacement = next((c for c in pool if c not in seen and c not in blocked), None)
        if replacement:
            img['src'] = replacement
            seen.add(replacement)
            used.add(replacement)
        elif key:
            seen.add(key)
    return seen


def _dedupe_menu_against_exe(soup: BeautifulSoup) -> set[str]:
    """Ensure menu duotone pairs never reuse champion-section (.is-lando-exe) photos."""
    exe_paths = {
        _norm_path(img.get('src'))
        for img in soup.select('.is-lando-exe img')
        if _norm_path(img.get('src')) and not _norm_path(img.get('src')).endswith('.svg')
    }
    menu_imgs = soup.select('.menu-img-top, .menu-img-no-blend')
    if not menu_imgs:
        return exe_paths

    pool = _existing_pool(_MENU_CURATED_CANDIDATES)
    # Menu images come in pairs (top + no-blend) per navigation row.
    pair_count = (len(menu_imgs) + 1) // 2
    used_menu: set[str] = set()
    for pair_idx in range(pair_count):
        pair = menu_imgs[pair_idx * 2: pair_idx * 2 + 2]
        key = _norm_path(pair[0].get('src'))
        if key and key not in exe_paths and key not in used_menu and _public_exists(key):
            used_menu.add(key)
            continue
        replacement = next((c for c in pool if c not in exe_paths and c not in used_menu), None)
        if replacement:
            for img in pair:
                img['src'] = replacement
                img['decoding'] = 'async'
            used_menu.add(replacement)
        elif key:
            used_menu.add(key)
    return exe_paths | used_menu


def _enhance_horizontal_track(soup: BeautifulSoup) -> set[str]:
    track = soup.select_one('.is-horizontal-track')
    if not track:
        return set()
    used = _dedupe_image_srcs(track.select('img.is-horizontal-scroll'), _GALLERY_CANDIDATES)

    callout = track.select_one('.callout-1 .horizontal-item-text')
    if callout and not callout.find('strong'):
        target = 'Four consecutive'
        for node in list(callout.contents):
            if isinstance(node, str) and target in node:
                before, after = node.split(target, 1)
                strong = soup.new_tag('strong')
                strong.string = target
                node.replace_with(before, strong, after)
                break
    return used


def _enhance_on_off_track(soup: BeautifulSoup) -> None:
    otot = soup.select_one('.is-otot-home')
    if not otot or not _public_exists(OTOT_HEAD_INWARD_PATH):
        return
    head_src = _versioned(OTOT_HEAD_INWARD_PATH)
    for img in otot.select('.otot-home-img'):
        classes = img.get('class') or []
        if 'is-helmet' in classes:
            continue
        img['src'] = head_src
        img['alt'] = 'Max Verstappen portrait, 2026 Oracle Red Bull Ford Racing'
        img['decoding'] = 'async'
        img.attrs.pop('srcset', None)
        img.attrs.pop('sizes', None)


def _enhance_socials(soup: BeautifulSoup, reserved: set[str]) -> None:
    socials = soup.select_one('.is-callout-socials')
    if not socials:
        return
    cards = socials.select('img.is-social-card')
    for idx, img in enumerate(cards):
        if idx < len(_SOCIAL_CURATED_ORDER) and _public_exists(_SOCIAL_CURATED_ORDER[idx]):
            img['src'] = _SOCIAL_CURATED_ORDER[idx]
    _dedupe_image_srcs(cards, _SOCIAL_CANDIDATES, reserved=reserved)
    for img in cards:
        img['decoding'] = 'async'
        clean = _norm_path(img.get('src'))
        disk = PUBLIC / clean.lstrip('/')
        if disk.is_file():
            with Image.open(disk) as im:
                img['width'] = str(im.width)
                img['height'] = str(im.height)


def _enhance_footer(soup: BeautifulSoup) -> None:
    footer = soup.select_one('.is-footer')
    if not footer:
        return
    pattern = footer.select_one('.footer-bg-pattern-w img')
    if pattern and _public_exists(FOOTER_PATTERN_PATH):
        pattern['src'] = _versioned(FOOTER_PATTERN_PATH)
        pattern['decoding'] = 'async'
    worn = footer.select_one('img.footer-bg-img')
    if worn:
        worn['decoding'] = 'async'


def apply_home_art(soup: BeautifulSoup) -> BeautifulSoup:
    """Apply final-DOM homepage art-direction polish in-place and return ``soup``."""
    if soup is None:
        return soup
    reserved = _dedupe_menu_against_exe(soup)
    reserved |= _enhance_horizontal_track(soup)
    _enhance_on_off_track(soup)
    _enhance_socials(soup, reserved=reserved)
    _enhance_footer(soup)
    return soup
