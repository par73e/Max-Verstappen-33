"""Modular, hash-verified, count-verified patch pipeline for reference/lando-engine.js."""
from __future__ import annotations

from pathlib import Path
from theme import theme_engine
from .core import EXPECTED_ENGINE_SHA256, verify_engine_source
from .assets import apply_asset_patches
from .scenes import apply_scene_patches
from .routes import apply_route_patches


def apply_engine_patches(
    engine_src: str,
    *,
    root: Path,
    public: Path,
    helmet_scene_path: Path | None = None,
    verify_hash: bool = True,
) -> str:
    """Verify upstream engine SHA256 and apply all MV33 engine patches in deterministic order."""
    if verify_hash:
        verify_engine_source(engine_src)
    scene_path = helmet_scene_path or (root / 'scripts' / 'helmet-scene.js')
    engine = apply_asset_patches(engine_src, public=public)
    engine = apply_scene_patches(engine, root=root, public=public, helmet_scene_path=scene_path)
    engine = apply_route_patches(engine)
    return theme_engine(engine)


__all__ = ['EXPECTED_ENGINE_SHA256', 'verify_engine_source', 'apply_engine_patches']
