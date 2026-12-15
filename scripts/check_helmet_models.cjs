// Unit check of the model changeover helpers at the top of scripts/helmet-scene.js. Taxi keeps the engine across pages, so a
// scene can meet the other model: mv33HelmetModel must load the model a scene asks for once and hand over one of that family.
// An empty slot once passed for the reference model, and On Track, opened from the homepage, drew no helmet. npm run check.
//
// The homepage and the scroll scenes open the same model, the reconstructed shell (reference). The only other model is the
// artist's mesh (?helmet=artist), which a scene reached from such a visit meets.
'use strict';
const fs = require('fs'), path = require('path'), assert = require('assert');
const source = fs.readFileSync(path.join(__dirname, 'helmet-scene.js'), 'utf8');
const end = source.indexOf('class F9');

// The helpers under test with a window and an asset loader of their own. A load answers on a later tick, as the real one does;
// failing counts down the loads of a URL that end in an error. The artist's mesh (?helmet=artist) carries no flag.
const flag = family => family === 'reference' ? { sourceFit: true } : {};
const artistModel = () => ({ scene: { getObjectByName: name => name === 'helmet' ? { userData: {} } : null } });
const setup = (models, failing = {}) => {
  const calls = [], window = {};
  const assets = { models, gltfLoader: { load(url, onLoad, onProgress, onError) {
    calls.push(url);
    const family = Object.keys(window.MV33_HELMET_MODELS).find(key => window.MV33_HELMET_MODELS[key] === url);
    setTimeout(() => failing[url] > 0 ? (failing[url]--, onError(new Error('offline ' + url))) : onLoad({ scene: { getObjectByName: name => name === 'helmet' ? { userData: flag(family) } : null } }), 0);
  } } };
  assert(end > 0, 'scripts/helmet-scene.js: class F9 not found');
  const helpers = new Function('window', 'assets', source.slice(0, end) + '\nreturn { family: window.mv33HelmetFamily, model: window.mv33HelmetModel, ensureScene: window.mv33EnsureSceneHelmet };')(window, assets);
  return { ...helpers, assets, calls, urls: window.MV33_HELMET_MODELS, window };
};

const main = async () => {
  const a = setup({ helmet: null });
  assert.deepStrictEqual(Object.keys(a.urls), ['reference', 'artist'], 'the two homepage helmet models are named');
  for (const empty of [undefined, null, {}, { scene: {} }]) assert.strictEqual(a.family(empty), '', 'an empty slot is of neither family');

  // A homepage opened on a visit that started elsewhere (or with an empty slot) asks for the reference model.
  const reference = await a.model(a.assets, 'reference');
  assert.strictEqual(a.family(reference), 'reference', 'the scene is handed the reference model');
  assert.deepStrictEqual(a.calls, [a.urls.reference], 'the reference model is loaded once');
  assert.strictEqual(a.assets.models.helmet, reference, 'the engine reads the model in use');
  assert.strictEqual(await a.model(a.assets, 'reference'), reference, 'asked again, the model in use is handed over without a load');

  // A model that is already in use when its scene is built is handed over without a load.
  const b = setup({ helmet: reference });
  assert.strictEqual(await b.model(b.assets, 'reference'), reference);
  assert.deepStrictEqual(b.calls, []);

  // A failed load rejects and is not remembered as done.
  const d = setup({ helmet: null }, { [a.urls.reference]: 1 });
  await assert.rejects(d.model(d.assets, 'reference'), /offline/);
  const retried = await d.model(d.assets, 'reference');
  assert.strictEqual(d.family(retried), 'reference');
  assert.strictEqual(d.calls.length, 2, 'a failed load is tried again');

  // The artist's mesh (?helmet=artist) is the other model, known by the absence of the flag. A visit that started on it and
  // reaches a scroll scene is handed the reconstructed shell; coming home, the artist's mesh is handed back without a load.
  const artist = artistModel();
  assert.strictEqual(a.family(artist), 'artist', "the artist's mesh is of its own family");
  const instance = artistModel().scene;
  assert.strictEqual(a.family(instance), 'artist', 'an instance built from a model is of the same family');
  const c = setup({ helmet: artist });
  const shell = await c.model(c.assets, 'reference');
  assert.strictEqual(c.family(shell), 'reference');
  assert.notStrictEqual(shell, artist, "the scroll scene is not handed the artist's mesh");
  assert.strictEqual(c.assets.models.helmetArtist, artist, "the artist's mesh keeps its own slot");
  assert.strictEqual(await c.model(c.assets, 'artist'), artist, "handed back the artist's mesh without a load");
  assert.strictEqual(await c.model(c.assets, 'reference'), shell, 'the shell is handed back without a load');
  assert.strictEqual(c.assets.models.helmetReference, shell);
  assert.deepStrictEqual(c.calls, [c.urls.reference], 'the reconstructed shell is loaded once');

  // The artist's mesh is loaded by name when a homepage asks for it in a visit that started on another model.
  const f = setup({ helmet: null });
  const loadedArtist = await f.model(f.assets, 'artist');
  assert.strictEqual(f.family(loadedArtist), 'artist');
  assert.strictEqual(await f.model(f.assets, 'artist'), loadedArtist, "the artist's mesh is loaded once");
  assert.strictEqual(f.assets.models.helmet, loadedArtist, 'the engine reads the model in use');
  assert.deepStrictEqual(f.calls, [f.urls.artist]);

  // Homepage first, then a scroll scene, then the homepage again: every scene opens the reconstructed shell, so no model is
  // swapped and none is loaded (the changeover without a flicker).
  const e = setup({ helmet: reference });
  assert.strictEqual(await e.model(e.assets, 'reference'), reference);
  assert.strictEqual(await e.model(e.assets, 'reference'), reference);
  assert.deepStrictEqual(e.calls, [], 'no model is loaded when every scene shows the same one');

  // Scroll scenes (y9/x9) opened after ?helmet=artist swap to the reference shell via mv33EnsureSceneHelmet,
  // and respect _disposed so a late callback never mutates an unmounted scene.
  const g = setup({ helmet: artist });
  let applied = 0;
  g.window.mv33ApplySceneHelmet = () => { applied++; };
  const makeMockHelmet = (sourceFit) => {
    const child = { isMesh: true, name: 'helmet', userData: sourceFit ? { sourceFit: true } : {}, geometry: { userData: {}, dispose() { this.disposed = true; } }, material: { dispose() { this.disposed = true; } }, clone() { return makeMockHelmet(sourceFit); } };
    const root = {
      children: [child],
      getObjectByName(n) { return root.children.find(c => c.name === n) || root.children.find(c => c.getObjectByName?.(n))?.getObjectByName?.(n) || null; },
      traverse(fn) { fn(root); for (const c of root.children) fn(c); },
      clear() { root.children = []; },
      add(c) { root.children.push(c); },
    };
    return root;
  };
  g.assets.gltfLoader.load = (url, onLoad) => {
    g.calls.push(url);
    const refScene = makeMockHelmet(true);
    setTimeout(() => onLoad({ scene: refScene }), 0);
  };
  const ctrl = { helmet: makeMockHelmet(false), gl: { assets: g.assets }, _disposed: false };
  await g.ensureScene(ctrl);
  assert.strictEqual(applied, 1, 'scroll scene swapped from artist to reference and re-applied materials');
  assert.strictEqual(g.family(ctrl.helmet), 'reference', 'scroll scene now holds the reference shell');

  // Late callback guard: if _disposed becomes true before model resolves, nothing is applied.
  const h = setup({ helmet: artist });
  let lateApplied = 0;
  h.window.mv33ApplySceneHelmet = () => { lateApplied++; };
  h.assets.gltfLoader.load = (url, onLoad) => {
    setTimeout(() => onLoad({ scene: makeMockHelmet(true) }), 10);
  };
  const deadCtrl = { helmet: makeMockHelmet(false), gl: { assets: h.assets }, _disposed: false };
  const pLate = h.ensureScene(deadCtrl);
  deadCtrl._disposed = true;
  await pLate;
  assert.strictEqual(lateApplied, 0, 'disposed scroll scene ignores late reference model callback');

  // The scene hands its helmet the homepage studio, keeps depthWrite and plastic exclusion, and wires destroy().
  for (const token of [
    'this.homeEnv=hdri.studio||hdri.faded||hdri.light',
    "return this.sourceFit?'OFF+BRAND reference geometry / Max 2023 reconstructed livery'",
    'float scan=pow(band,4.0)*smoothstep(0.0,edge,1.0-band)*0.1;float base=0.0;',
    "if (!mesh.isMesh || mesh.name === 'plastic') return;",
    'destroy(){',
    'if(this.disposed)return;',
  ]) {
    assert(source.includes(token), 'scripts/helmet-scene.js: missing ' + token);
  }
  const materials = fs.readFileSync(path.join(__dirname, '..', 'public', 'helmet-materials.js'), 'utf8');
  const matWin = {};
  new Function('window', materials)(matWin);
  class StubPhysicalMaterial {
    constructor() { this.color = { setHex() {}, copy() {} }; this.emissive = { copy() {} }; this.normalScale = { set() {}, copy() {} }; this.envMapRotation = { set() {} }; }
    clone() { return new StubPhysicalMaterial(); }
  }
  const mockShell = {
    name: 'helmet',
    userData: { sourceFit: true },
    material: { name: 'helmet', color: {}, emissive: {}, clone() { return new StubPhysicalMaterial(); } }
  };
  const compiledMat = matWin.mv33ApplyHelmetMaterial(mockShell, {}, 'season-2023', {
    PhysicalMaterial: StubPhysicalMaterial,
    offscreen: true,
    homeShell: true,
    roughnessMap: {},
    metalnessMap: {},
    frontArtwork: {}
  });
  const shader = {
    uniforms: {},
    vertexShader: '#include <common>\n#include <begin_vertex>',
    fragmentShader: '#include <common>\n#include <map_fragment>\n#include <roughnessmap_fragment>\n#include <metalnessmap_fragment>\n#include <lights_physical_fragment>\n#include <opaque_fragment>'
  };
  compiledMat.onBeforeCompile(shader);
  const coverMatch = shader.fragmentShader.match(/roughnessFactor\s*=\s*mix\(\s*roughnessFactor\s*,\s*([0-9]*\.?[0-9]+)\s*,\s*cover\s*\)/);
  assert(coverMatch, 'public/helmet-materials.js: onBeforeCompile did not emit chin cover roughness mix');
  assert(Math.abs(Number(coverMatch[1]) - matWin.MV33_HOME_SHELL.roughness) < 1e-6, `public/helmet-materials.js: chin cover roughness ${coverMatch[1]} !== MV33_HOME_SHELL.roughness ${matWin.MV33_HOME_SHELL.roughness}`);
  for (const token of ['nativeSchuberth', 'this.native', 'helmetNative', '__NATIVE_MODEL__', 'max-schuberth-2025-native']) assert(!source.includes(token), 'scripts/helmet-scene.js: the native hero is retired (' + token + ')');
  console.log('Helmet model changeover helpers: PASS');
};

main().catch(error => { console.error('Helmet model changeover helpers: FAIL —', error.message); process.exit(1); });
