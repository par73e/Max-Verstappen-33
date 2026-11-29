"""Downscale the 4K Cycles bakes to the 2K WebP textures embedded in source-fit-season-2023.glb.
Run after scripts/bake_source_fit_helmet.py and before scripts/export_source_fit_helmet.py.
LANCZOS 2048 + WebP q86 method 6 keeps the hero texture at ~0.4 MB; the 4K JPGs stay in the repo as masters.

Usage: .venv/bin/python scripts/downscale_source_fit_webp.py [season-2023:helmet season-2023:glass ...]
"""
from pathlib import Path
import sys
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
SRC_DIR=ROOT/'public/max/materials/source-fit'
DER_DIR=ROOT/'assets/derived/helmet-artwork'
only={tuple(v.split(':')) for v in sys.argv[1:]}

for src in sorted(SRC_DIR.glob('season-2023-*.jpg')):
 edition,part=src.stem.rsplit('-',1)
 if only and (edition,part) not in only:continue
 out=DER_DIR/f'{src.stem}-2k.webp'
 im=Image.open(src).convert('RGB').resize((2048,2048),Image.LANCZOS)
 im.save(out,'WEBP',quality=86,method=6)
 print('DOWNSCALED',out.relative_to(ROOT),out.stat().st_size)
