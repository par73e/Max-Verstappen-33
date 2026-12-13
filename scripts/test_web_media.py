"""Offline unit tests for scripts/web_media.py (hash-based rebuild, cache versioning, manifest integrity)."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import web_media  # noqa: E402


class WebMediaUnitTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = web_media.ROOT
        self._orig_public = web_media.PUBLIC
        self._orig_web_root = web_media.WEB_ROOT
        self._orig_manifest = web_media.MANIFEST_PATH
        self._orig_algo = web_media.WEB_MEDIA_ALGO_VERSION
        self._orig_hg_algo = web_media.HOME_GALLERY_ALGO_VERSION

        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        web_media.ROOT = self.base
        web_media.PUBLIC = self.base / 'public'
        web_media.WEB_ROOT = web_media.PUBLIC / 'max' / 'web'
        web_media.MANIFEST_PATH = self.base / 'assets-manifest.json'
        (web_media.PUBLIC / 'max' / 'curated').mkdir(parents=True, exist_ok=True)
        (self.base / 'assets' / 'source' / 'home-gallery').mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        web_media.ROOT = self._orig_root
        web_media.PUBLIC = self._orig_public
        web_media.WEB_ROOT = self._orig_web_root
        web_media.MANIFEST_PATH = self._orig_manifest
        web_media.WEB_MEDIA_ALGO_VERSION = self._orig_algo
        web_media.HOME_GALLERY_ALGO_VERSION = self._orig_hg_algo
        self.tmp.cleanup()

    def _make_img(self, path: Path, size=(600, 400), color=(239, 107, 25)):
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', size, color).save(path)
        return path

    def test_rebuild_controlled_by_content_params_algo_and_output_integrity(self):
        src = self._make_img(web_media.PUBLIC / 'max' / 'sample.jpg', (800, 600), (20, 40, 80))
        web_media.MANIFEST_PATH.write_text(json.dumps([
            {'path': 'public/max/sample.jpg', 'url': 'https://example.test/sample.jpg', 'source': 'https://example.test/', 'credit': 'Test Credit', 'status': 'downloaded'}
        ], indent=2) + '\n')

        # 1. Initial build + backward-compatible API (unversioned by default)
        url1, w1, h1 = web_media.web_image_meta('/max/sample.jpg', max_width=400, quality=82)
        self.assertEqual(url1, '/max/web/sample-w400.webp')
        self.assertEqual((w1, h1), (400, 300))

        # Versioned URL opt-in appends ?v=<12hex>
        vurl = web_media.web_image('/max/sample.jpg', max_width=400, quality=82, versioned=True)
        self.assertRegex(vurl, r'^/max/web/sample-w400\.webp\?v=[0-9a-f]{12}$')

        out = web_media.PUBLIC / 'max/web/sample-w400.webp'
        first_mtime = out.stat().st_mtime_ns

        # 2. Touching source mtime alone must NOT trigger rebuild when content/params/algo unchanged
        future = src.stat().st_mtime + 3600
        os.utime(src, (future, future))
        web_media.web_image('/max/sample.jpg', max_width=400, quality=82)
        self.assertEqual(out.stat().st_mtime_ns, first_mtime, 'mtime change alone must not rebuild')

        # 3. Changing encoding quality MUST trigger rebuild
        rec_before = web_media._manifest_by_path()['public/max/web/sample-w400.webp']
        web_media.web_image('/max/sample.jpg', max_width=400, quality=70)
        rec_after_q = web_media._manifest_by_path()['public/max/web/sample-w400.webp']
        self.assertNotEqual(rec_before['recipeHash'], rec_after_q['recipeHash'])

        # 4. Changing algorithm version MUST trigger rebuild
        web_media.WEB_MEDIA_ALGO_VERSION = 'web-media-v2-test'
        web_media.web_image('/max/sample.jpg', max_width=400, quality=70)
        rec_after_algo = web_media._manifest_by_path()['public/max/web/sample-w400.webp']
        self.assertNotEqual(rec_after_q['recipeHash'], rec_after_algo['recipeHash'])
        self.assertEqual(rec_after_algo['algoVersion'], 'web-media-v2-test')

        # 5. Changing source content MUST trigger rebuild
        self._make_img(src, (800, 600), (200, 100, 50))
        web_media.web_image('/max/sample.jpg', max_width=400, quality=70)
        rec_after_src = web_media._manifest_by_path()['public/max/web/sample-w400.webp']
        self.assertNotEqual(rec_after_algo['sourceSha256'], rec_after_src['sourceSha256'])
        self.assertEqual(rec_after_src['url'], 'https://example.test/sample.jpg')
        self.assertEqual(rec_after_src['credit'], 'Test Credit')

        # 6. Corrupting output file MUST trigger rebuild (output sha256 verification)
        out.write_bytes(b'corrupted')
        web_media.web_image('/max/sample.jpg', max_width=400, quality=70)
        self.assertEqual(web_media._sha256_file(out), rec_after_src['sha256'])

    def test_unrecorded_source_never_guesses_provenance_and_preserves_old_records(self):
        self._make_img(web_media.PUBLIC / 'max/curated/local-only.jpg', (320, 240))
        web_media.MANIFEST_PATH.write_text(json.dumps([
            {'path': 'public/max/keep-me.jpg', 'url': 'https://keep.test/1', 'status': 'downloaded'}
        ], indent=2) + '\n')

        web_media.web_image('/max/curated/local-only.jpg')
        index = web_media._manifest_by_path()
        self.assertIn('public/max/keep-me.jpg', index, 'Existing manifest entries must be preserved')
        rec = index['public/max/web/curated/local-only.webp']
        self.assertEqual(rec['derivedFrom'], 'public/max/curated/local-only.jpg')
        self.assertEqual(rec['provenanceStatus'], 'unrecorded')
        self.assertIsNone(rec['source'])
        self.assertNotIn('url', rec)

    def test_home_gallery_crop_hash_triggers_rebuild(self):
        src = self._make_img(self.base / 'assets/source/home-gallery/slot0.jpg', (1600, 1200), (16, 27, 48))
        src_sha = hashlib.sha256(src.read_bytes()).hexdigest()
        manifest_file = self.base / 'assets/source/home-gallery/manifest.json'
        entry = {
            'slot': 0,
            'file': 'assets/source/home-gallery/slot0.jpg',
            'sha256': src_sha,
            'width': 1600,
            'height': 1200,
            'aspect': [4, 5],
            'cropCenter': [0.5, 0.5],
            'targetSize': [800, 1000],
            'grade': 'color',
            'caption': 'Test, 2026',
            'alt': 'Test alt',
            'url': 'https://example.test/slot0',
            'sourcePage': 'https://example.test/',
            'credit': 'Test Credit',
        }
        manifest_file.write_text(json.dumps([entry], indent=2))
        web_media.MANIFEST_PATH.write_text('[]\n')

        res1 = web_media.build_home_gallery()
        self.assertEqual(res1[0]['path'], '/max/home-gallery/slot-00.webp')
        self.assertRegex(res1[0]['versionedPath'], r'^/max/home-gallery/slot-00\.webp\?v=[0-9a-f]{12}$')
        rec1 = web_media._manifest_by_path()['public/max/home-gallery/slot-00.webp']

        # Change cropCenter -> recipeHash must change and rebuild
        entry['cropCenter'] = [0.4, 0.5]
        manifest_file.write_text(json.dumps([entry], indent=2))
        web_media.build_home_gallery()
        rec2 = web_media._manifest_by_path()['public/max/home-gallery/slot-00.webp']
        self.assertNotEqual(rec1['recipeHash'], rec2['recipeHash'])
        self.assertEqual(web_media.verify_media_manifest(), [])


class RepoMediaManifestIntegrityTest(unittest.TestCase):
    def test_real_repo_manifest_has_all_derived_media_and_valid_hashes(self):
        errs = web_media.verify_media_manifest()
        self.assertEqual(errs, [], f'Repo derived media manifest errors: {errs}')


if __name__ == '__main__':
    unittest.main()
