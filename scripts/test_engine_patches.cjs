// Offline unit & simulation tests for scripts/engine_patches/ and scripts/helmet-scene.js.
// Generates patched engine into /tmp/mv33-engine-selftest/engine.js ONLY — never modifies public/.
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const TMP_DIR = '/tmp/mv33-engine-selftest';
const TMP_ENGINE = path.join(TMP_DIR, 'engine.js');

fs.mkdirSync(TMP_DIR, { recursive: true });

// 1. Run Python engine_patches pipeline into /tmp and verify hash-mismatch fail-fast.
execFileSync(
  path.join(ROOT, '.venv/bin/python'),
  [
    '-I',
    '-c',
    `
import sys
from pathlib import Path
sys.path.insert(0, ${JSON.stringify(path.join(ROOT, 'scripts'))})
from engine_patches import apply_engine_patches, verify_engine_source

root = Path(${JSON.stringify(ROOT)})
src = (root / 'reference/lando-engine.js').read_text()

# Hash mismatch must fail loudly
try:
    verify_engine_source(src + ' ')
    raise AssertionError('Expected SystemExit on hash mismatch')
except SystemExit as e:
    assert 'SHA256 mismatch' in str(e)

out = apply_engine_patches(src, root=root, public=root / 'public')
Path(${JSON.stringify(TMP_ENGINE)}).write_text(out)
print('Patched engine bytes:', len(out))
`,
  ],
  { stdio: 'inherit', env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } }
);

// 2. Syntax check patched engine.js via node --check.
execFileSync(process.execPath, ['--check', TMP_ENGINE], { stdio: 'inherit' });

const engine = fs.readFileSync(TMP_ENGINE, 'utf8');

const bzStart = engine.indexOf('class BZ{');
const bzEnd = engine.indexOf('var tM=VA(()=>{', bzStart);
assert(bzStart > 0 && bzEnd > bzStart, 'class BZ not found in patched engine');
const bzCode = engine.slice(bzStart, bzEnd);

// 3. Verify key invariants: no external CDN/Vimeo, decoupled disco/redundant preloads in BZ, update order, narrow pixel mask, HeadScene destroy.
assert(!engine.includes('cdn.jsdelivr.net'), 'engine.js must not reference cdn.jsdelivr.net');
assert(!engine.includes('player.vimeo.com'), 'engine.js must not reference player.vimeo.com');
assert(!bzCode.includes('models.disco'), 'BZ must not preload disco model');
assert(!bzCode.includes('textures.disco.matcap'), 'BZ must not preload disco textures');
assert(!bzCode.includes('textures.helmet.diffuseLime'), 'BZ must not preload legacy Lando helmet diffuses');
assert(!bzCode.includes('new Promise(async'), 'BZ must not use async Promise executors');
assert(engine.includes('if(!mvFont?.json?.data||!mvFont?.atlas)return{mesh:new TB,update(){}};'), 'null-safe carousel font consumer guard missing');
assert(engine.includes('clamp(fwidth(textureCursorEffect.r), 0.002, 0.006)'), 'narrow pixel cursor mask missing');
assert(engine.includes('this.helmet.update(),this.renderPlane.mesh.material.uniforms.uTime.value='), 'HeadScene update order fix missing');
assert(engine.includes('window.mv33ActivateFallback=function'), 'WebGL/critical fallback helper missing');
assert(engine.includes("if(tr&&typeof tr.reveal==='function')"), 'fallback must check window.mv33Transition.reveal and hide .transition-w if absent');
assert(engine.includes('window.mv33EnsureSceneHelmet?.(this)'), 'scroll scene reference helmet contract hook missing');
assert(!engine.includes('sc.renderPlane.bounds=A.getBoundingClientRect()'), 'on-demand tracks must not replace sc.renderPlane.bounds object reference');
assert(!engine.includes('sc.renderPlane.bounds={top:r.top'), 'tracks/scenes must preserve GSAP-tweened sc.renderPlane.bounds object identity');
assert(engine.includes('if(dom&&dom.dataset.gl==="tracks"){sc.getBounds?.()}'), 'tracks scene must update bounds via sc.getBounds()');

// Verify check_pages.py engine.js required tokens are all preserved in patched output.
for (const token of [
  'window.MV33_THREE={MeshPhysicalMaterial:bE',
  'normalMap:this.gl.assets.textures.head.normal,normalScale:new kA(1,1),roughnessMap:this.gl.assets.textures.head.roughness,roughness:1,metalness:0',
  'max/hdri/studio_small_08_1k--neutral.hdr',
  'head.diffuse.minFilter=rE',
  'head.diffuse.anisotropy=Math.min(8,',
  'samples:2,type:window.MV33_THREE?.supportsHalfFloatRT?.(this.gl.renderer.instance)?vB:L0',
  'Math.min(window.devicePixelRatio,2,Math.sqrt(5500000/(this.width*this.height)))',
  'mvKnee',
  'season-2023-home-metallic.webp',
  'roughnessMap:shell?this.shellMaps?.roughness:(glass?this.gl.assets.textures.glass.roughness:null)',
  'normalMap:shell?this.gl.assets.textures.helmet.normal:null',
  'this.hdri.faded=Q,this.hdri.studio=Q,this.hdri.faded.mapping=$I',
  'mvHoverImage=img',
  'A.cleanup?.(),TA.getAll().forEach',
]) {
  assert(engine.includes(token), 'Missing engine invariant token: ' + token);
}

const runBZSim = async () => {
  const errors = [];
  let fallbackReason = null;
  const mockWin = {
    mv33Errors: errors,
    mv33ActivateFallback(reason) { fallbackReason = reason; },
    landoGL: {
      assets: {
        draco: '/draco/', ktx2: '/ktx2/',
        textures: {
          head: { diffuse: '/h/d.webp', depth: '/h/dp.webp', alpha: '/h/a.webp', normal: '/h/n.webp', roughness: '/h/r.webp', shadow: { default: '/h/sd.webp', softerEdit: '/h/ss.webp', toZipEdit: '/h/sz.webp' } },
          helmet: { normal: '/hm/n.webp' },
          glass: { normal: '/g/n.webp', roughness: '/g/r.webp' },
          matcaps: { track: '/t/m.webp' },
          noise: { texture: '/n.webp' },
          plastic: { matcap: '/p.webp' },
          notFound: { diffuse: '/nf.webp' },
        },
        models: { helmet: '/m/helmet.glb', tracks: '/m/tracks.glb' },
        hdri: { light: '/hdri/light.hdr', faded: '/hdri/studio.hdr', dark: '/hdri/dark.hdr' },
        fonts: { brier: { atlas: '/f/b.png', json: '/f/b.json' }, mona: { atlas: '/f/m.png', json: '/f/m.json' } },
      },
    },
  };

  let tracksLoads = 0;
  let modelAttempts = 0;
  const makeLoader = (mode) => class {
    setDecoderPath() {}
    setDRACOLoader() {}
    setTranscoderPath() {}
    detectSupport() {}
    load(url, ok, _prog, err) {
      if (url === '/m/tracks.glb') tracksLoads++;
      if (mode === 'model' && url === '/fail-model.glb') {
        modelAttempts++;
        return setTimeout(() => err(new Error('404 ' + url)), 5);
      }
      if (mode === 'hdri' && url === '/timeout.hdr') {
        return; // never calls ok or err -> triggers timeout!
      }
      if (mode === 'font' && url === '/fail-font.json') {
        return setTimeout(() => err(new Error('404 ' + url)), 5);
      }
      setTimeout(() => ok({ url, minFilter: 0, magFilter: 0 }), 5);
    }
  };

  const mockRQ = class {
    constructor() {
      this.isDebug = false;
      this.renderer = { instance: { capabilities: { getMaxAnisotropy: () => 8 } } };
    }
  };
  const mockDoc = { querySelector: () => null }; // homepage without [data-gl="tracks"]
  const BZ = new Function(
    'window', 'document', 'console', 'RQ', 'wY', 'yY', 'fY', 'OJ', 'hE', 'bY', 'rE', 'q0', 'K0', 'VB', 'DC', '$I',
    bzCode + '\nreturn BZ;'
  )(mockWin, mockDoc, { error() {} }, mockRQ, makeLoader('draco'), makeLoader('model'), makeLoader('hdri'), makeLoader('tex'), makeLoader('ktx2'), makeLoader('font'), 1, 2, 3, 4, 5, 6);

  const bz = new BZ();

  // 4a. Optional model failure: retries 2 times (3 total attempts), logs error, resolves null, does NOT activate fallback.
  const resOpt = await bz.customModelLoader('/fail-model.glb', () => {}, { critical: false, retries: 2, timeoutMs: 200 });
  assert.strictEqual(resOpt, null, 'optional failed model resolves null');
  assert.strictEqual(modelAttempts, 3, 'bounded retry = 1 initial + 2 retries');
  assert.strictEqual(fallbackReason, null, 'optional failure must not trigger static fallback');

  // 4b. Real-timer never-resolving loader: retries within maxTotalMs cap and settles cleanly without hanging.
  const t0 = Date.now();
  const resTimeout = await bz.customHdriLoader('/timeout.hdr', () => {}, { critical: false, retries: 2, timeoutMs: 35, maxTotalMs: 260 });
  const dtTimeout = Date.now() - t0;
  assert.strictEqual(resTimeout, null, 'never-resolving HDRI settles null');
  assert(dtTimeout >= 30 && dtTimeout < 600, `never-resolving HDRI settled within bounded total budget (${dtTimeout}ms)`);

  // 4b2. Real-timer hanging mv33TextureURL bridge: times out bridge and still loads fallback URL cleanly.
  mockWin.mv33TextureURL = () => new Promise(() => {}); // hangs forever
  const tBridge0 = Date.now();
  const resBridge = await bz.customTextureLoader('/h/d.webp', () => {}, { critical: false, retries: 0, timeoutMs: 120, bridgeTimeoutMs: 40, maxTotalMs: 250 });
  assert(resBridge && resBridge.url === '/h/d.webp', 'hanging bridge falls back to original URL and loads');
  assert(Date.now() - tBridge0 < 400, 'hanging bridge settled promptly');
  delete mockWin.mv33TextureURL;

  // 4b3. Real-timer late success after timeout: onSuccess must NOT be called after timeout settled.
  let lateSuccessCalls = 0;
  const origTexLoad = bz.textureLoader.load.bind(bz.textureLoader);
  bz.textureLoader.load = (url, ok) => { setTimeout(() => ok({ url, late: true }), 80); };
  const resLate = await bz.customTextureLoader('/late.webp', () => { lateSuccessCalls++; }, { critical: false, retries: 0, timeoutMs: 25, maxTotalMs: 60 });
  assert.strictEqual(resLate, null, 'timed-out request resolves null');
  await new Promise(r => setTimeout(r, 100)); // wait past the 80ms late callback
  assert.strictEqual(lateSuccessCalls, 0, 'late success callback after timeout must be ignored');
  bz.textureLoader.load = origTexLoad;

  // 4b4. onSuccess throwing synchronously: caught, logged, settles null, and triggers fallback when critical.
  fallbackReason = null;
  const resThrowOpt = await bz.customTextureLoader('/h/d.webp', () => { throw new Error('boom-opt'); }, { critical: false, retries: 0, timeoutMs: 100 });
  assert.strictEqual(resThrowOpt, null, 'optional onSuccess throw resolves null');
  assert.strictEqual(fallbackReason, null, 'optional onSuccess throw does not trigger fallback');
  const resThrowCrit = await bz.customTextureLoader('/h/d.webp', () => { throw new Error('boom-crit'); }, { critical: true, retries: 0, timeoutMs: 100 });
  assert.strictEqual(resThrowCrit, null, 'critical onSuccess throw resolves null');
  assert(fallbackReason && fallbackReason.includes('boom-crit'), 'critical onSuccess throw triggers fallback');
  fallbackReason = null;

  // 4c. Critical model failure: triggers mv33ActivateFallback and still resolves cleanly.
  const resCrit = await bz.customModelLoader('/fail-model.glb', () => {}, { critical: true, retries: 0, timeoutMs: 200 });
  assert.strictEqual(resCrit, null, 'critical failed model resolves null');
  assert(fallbackReason && fallbackReason.includes('/fail-model.glb'), 'critical failure activates static fallback');

  // 4d. Cold boot load() without [data-gl="tracks"] skips tracks.glb; ensureTracks() loads it once on demand.
  await bz.load();
  assert.strictEqual(tracksLoads, 0, 'homepage cold boot must not preload tracks.glb');
  assert.strictEqual(bz.models.tracks, null, 'tracks model stays null until demanded');
  const t1 = await bz.ensureTracks();
  const t2 = await bz.ensureTracks();
  assert.strictEqual(tracksLoads, 1, 'ensureTracks loads tracks.glb exactly once');
  assert.strictEqual(t1, t2, 'ensureTracks caches loaded tracks model');

  // 4e. Null-safe setTexturesParams() when optional textures are null.
  bz.textures.head.diffuse = null;
  bz.textures.notFound.diffuse = null;
  bz.setTexturesParams();
  bz.hdri.light = null;
  bz.setHDRIParams();
};

// 5. Offline simulation of World.destroy() shared-resource protection.
const runWorldDestroySim = () => {
  const wdStart = engine.indexOf('destroy(){this._gen++;');
  const wdEnd = engine.indexOf('setDebug(){this.headSceneDebugFolder=', wdStart);
  assert(wdStart > 0 && wdEnd > wdStart, 'patched World.destroy not found');
  const methodsCode = engine.slice(wdStart, wdEnd);

  const sharedGeo = { disposed: false, dispose() { this.disposed = true; } };
  const sharedTex = { minFilter: 1, disposed: false, dispose() { this.disposed = true; } };
  const privateGeo = { disposed: false, dispose() { this.disposed = true; } };
  const privateTex = { minFilter: 1, disposed: false, dispose() { this.disposed = true; } };
  const mat = { isMaterial: true, map: sharedTex, extraMap: privateTex, disposed: false, dispose() { this.disposed = true; } };

  let headDestroyed = false;
  const mockWorld = {
    _gen: 0,
    gl: {
      isDebug: false,
      scene: { remove() {} },
      renderer: { instance: { setRenderTarget() {}, clear() {} } },
      assets: {
        textures: { head: { diffuse: sharedTex } },
        hdri: {},
        models: { helmet: { scene: { traverse(fn) { fn({ isMesh: true, geometry: sharedGeo, material: { map: sharedTex } }); } } } },
      },
    },
    scenes: [
      {
        destroy() { headDestroyed = true; },
        renderPlane: { mesh: { geometry: { dispose() {} }, material: { dispose() {} } } },
        scene: {
          traverse(fn) {
            fn({ isMesh: true, geometry: sharedGeo, material: mat });
            fn({ isMesh: true, geometry: privateGeo, material: { isMaterial: true, dispose() {} } });
          },
        },
      },
    ],
    selectors: [{}],
  };

  const W = new Function('window', 'console', `class W { ${methodsCode} } return W;`)({}, console);
  Object.setPrototypeOf(mockWorld, W.prototype);
  mockWorld.destroy();

  assert.strictEqual(headDestroyed, true, 'World.destroy calls scene.destroy()');
  assert.strictEqual(sharedGeo.disposed, false, 'World.destroy must NOT dispose shared GLB geometry');
  assert.strictEqual(sharedTex.disposed, false, 'World.destroy must NOT dispose shared asset texture');
  assert.strictEqual(privateGeo.disposed, true, 'World.destroy disposes private geometry');
  assert.strictEqual(privateTex.disposed, true, 'World.destroy disposes private texture');
  assert.strictEqual(mat.disposed, true, 'World.destroy disposes cloned scene material');
  assert.strictEqual(mockWorld._gen, 1, 'World.destroy increments generation token');
};

let completed = false;
process.on('beforeExit', () => {
  if (!completed) {
    console.error('Engine patches & reliability unit tests: FAIL — unsettled promise exited early');
    process.exit(1);
  }
});

(async () => {
  await runBZSim();
  runWorldDestroySim();
  completed = true;
  console.log('Engine patches & reliability unit tests: PASS');
})().catch(err => {
  console.error('Engine patches & reliability unit tests: FAIL —', err);
  process.exit(1);
});
