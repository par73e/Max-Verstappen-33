'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.resolve(__dirname, '..');
const MV33_JS = fs.readFileSync(path.join(ROOT, 'public/mv33.js'), 'utf8');
const INTRO_JS = fs.readFileSync(path.join(ROOT, 'public/intro.js'), 'utf8');
const PAGE_TRANSITION_JS = fs.readFileSync(path.join(ROOT, 'public/page-transition.js'), 'utf8');

function createEventTarget() {
  const map = new Map();
  return {
    addEventListener(type, fn, opts) {
      if (!map.has(type)) map.set(type, new Set());
      const entry = { fn, once: !!(opts && opts.once) };
      map.get(type).add(entry);
      if (opts && opts.signal) {
        if (opts.signal.aborted) {
          map.get(type).delete(entry);
        } else {
          opts.signal.addEventListener('abort', () => map.get(type)?.delete(entry), { once: true });
        }
      }
    },
    removeEventListener(type, fn) {
      const set = map.get(type);
      if (!set) return;
      for (const e of [...set]) if (e.fn === fn) set.delete(e);
    },
    dispatchEvent(event) {
      const set = map.get(event.type);
      if (!set) return true;
      for (const e of [...set]) {
        if (e.once) set.delete(e);
        e.fn(event);
      }
      return true;
    },
    listenerCount(type) {
      return map.get(type)?.size || 0;
    },
  };
}

function makeEl(tag = 'div', attrs = {}) {
  const et = createEventTarget();
  const children = [];
  const el = {
    tagName: tag.toUpperCase(),
    dataset: {},
    style: { cssText: '' },
    attrs: { ...attrs },
    children,
    isConnected: true,
    classList: {
      _set: new Set(),
      toggle(c, force) {
        if (force === undefined) {
          if (this._set.has(c)) this._set.delete(c);
          else this._set.add(c);
        } else if (force) this._set.add(c);
        else this._set.delete(c);
      },
      contains(c) { return this._set.has(c); },
    },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    removeAttribute(k) { delete this.attrs[k]; },
    hasAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k); },
    matches() { return false; },
    closest() { return null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    getAnimations() { return []; },
    insertAdjacentHTML() {},
    append(...nodes) { children.push(...nodes); },
    scrollIntoView() {},
    addEventListener: et.addEventListener,
    removeEventListener: et.removeEventListener,
    dispatchEvent: et.dispatchEvent,
    listenerCount: et.listenerCount,
  };
  return el;
}

test('P1-2: mv33.js keeps MediaQueryList listeners constant across repeated SPA mounts', () => {
  const motion = createEventTarget();
  motion.matches = false;

  const winEt = createEventTarget();
  const docEt = createEventTarget();

  let currentArchiveItems = [];
  let currentSocialRoot = null;
  const navEl = makeEl('nav');
  const topView = makeEl('main');
  const hamBtn = makeEl('button', { 'aria-expanded': 'false' });

  function makeArchiveItem() {
    const item = makeEl('a');
    const img = { decode: () => Promise.resolve() };
    const winEl = { animate: () => ({ pause() {}, play() {}, updatePlaybackRate() {}, currentTime: 0 }) };
    const photoEl = { animate: () => ({ pause() {}, play() {}, updatePlaybackRate() {}, currentTime: 0 }) };
    item.querySelector = (sel) => {
      if (sel === '.helmet-grid-item-reveal-img') return img;
      if (sel === '.mv-helmet-reveal-window') return winEl;
      if (sel === '.mv-helmet-reveal-photo') return photoEl;
      return null;
    };
    return item;
  }

  function swapView() {
    for (const old of currentArchiveItems) old.isConnected = false;
    currentArchiveItems = Array.from({ length: 12 }, makeArchiveItem);
    currentSocialRoot = makeEl('section');
    currentSocialRoot.querySelectorAll = () => [];
  }
  swapView();

  const rafQueue = [];
  const ctx = {
    window: null,
    document: {
      hidden: false,
      body: makeEl('body'),
      documentElement: Object.assign(makeEl('html'), { scrollHeight: 2000 }),
      addEventListener: docEt.addEventListener,
      removeEventListener: docEt.removeEventListener,
      dispatchEvent: docEt.dispatchEvent,
      querySelector(sel) {
        if (sel === '.nav') return navEl;
        if (sel === '[data-taxi-view]') return topView;
        if (sel === 'button[data-nav-ham]') return hamBtn;
        if (sel === 'section.is-callout-socials') return currentSocialRoot;
        return null;
      },
      querySelectorAll(sel) {
        if (sel === '[data-mv-worn]') return currentArchiveItems;
        return [];
      },
      createElement: (t) => makeEl(t),
    },
    location: { origin: 'http://127.0.0.1:4173', pathname: '/helmets/', search: '', href: 'http://127.0.0.1:4173/helmets/' },
    URL,
    AbortController,
    Event: class { constructor(type) { this.type = type; } },
    scrollY: 0,
    innerHeight: 900,
    matchMedia: () => motion,
    requestAnimationFrame: (cb) => { rafQueue.push(cb); return rafQueue.length; },
    cancelAnimationFrame: () => {},
    setTimeout,
    clearTimeout,
    mv33Transition: { phase: 'loading' },
    addEventListener: winEt.addEventListener,
    removeEventListener: winEt.removeEventListener,
    dispatchEvent: winEt.dispatchEvent,
  };
  ctx.window = ctx;

  vm.runInNewContext(MV33_JS, ctx);
  assert.equal(motion.listenerCount('change'), 1, 'Expected exactly 1 motion change listener on initial mount');
  assert.equal(winEt.listenerCount('mv33:intro-reveal'), 1, 'Expected 1 social warm listener on initial mount');

  for (let i = 0; i < 5; i++) {
    swapView();
    winEt.dispatchEvent({ type: 'page-transition-end' });
  }
  assert.equal(motion.listenerCount('change'), 1, 'Motion change listener count must remain 1 after 5 SPA swaps');
  assert.equal(winEt.listenerCount('mv33:intro-reveal'), 1, 'Previous view window listeners must be aborted on SPA swap');
});

test('P2-3: mv33.js same-page link with #hash scrolls to target instead of top', () => {
  const motion = Object.assign(createEventTarget(), { matches: false });
  const winEt = createEventTarget();
  const docEt = createEventTarget();
  const targetSection = makeEl('section');
  let lenisTarget = null;
  let closedNav = false;

  const ctx = {
    window: null,
    document: {
      hidden: false,
      body: makeEl('body'),
      documentElement: Object.assign(makeEl('html'), { scrollHeight: 2000 }),
      addEventListener: docEt.addEventListener,
      removeEventListener: docEt.removeEventListener,
      dispatchEvent: docEt.dispatchEvent,
      querySelector: (sel) => (sel === '#track-vis' ? targetSection : null),
      querySelectorAll: () => [],
      createElement: (t) => makeEl(t),
    },
    location: { origin: 'http://127.0.0.1:4173', pathname: '/on-track/', search: '', href: 'http://127.0.0.1:4173/on-track/' },
    URL,
    AbortController,
    scrollY: 0,
    innerHeight: 900,
    lenis: { scrollTo(t) { lenisTarget = t; } },
    closeNavigation() { closedNav = true; },
    matchMedia: () => motion,
    requestAnimationFrame: () => 1,
    cancelAnimationFrame: () => {},
    setTimeout,
    clearTimeout,
    addEventListener: winEt.addEventListener,
    removeEventListener: winEt.removeEventListener,
    dispatchEvent: winEt.dispatchEvent,
  };
  ctx.window = ctx;
  vm.runInNewContext(MV33_JS, ctx);

  const link = {
    href: 'http://127.0.0.1:4173/on-track/#track-vis',
    getAttribute: (k) => (k === 'href' ? '/on-track/#track-vis' : null),
  };
  let prevented = false;
  let stopped = false;
  docEt.dispatchEvent({
    type: 'click',
    target: { closest: (sel) => (sel === 'a[href]' ? link : null) },
    preventDefault() { prevented = true; },
    stopImmediatePropagation() { stopped = true; },
  });

  assert.equal(prevented, true);
  assert.equal(stopped, true);
  assert.equal(closedNav, true);
  assert.equal(lenisTarget, targetSection, 'Same-page link with #hash must scroll to target element, not 0');

  // Same-page link without hash still scrolls to top (0)
  lenisTarget = null;
  const topLink = {
    href: 'http://127.0.0.1:4173/on-track/',
    getAttribute: (k) => (k === 'href' ? '/on-track/' : null),
  };
  docEt.dispatchEvent({
    type: 'click',
    target: { closest: (sel) => (sel === 'a[href]' ? topLink : null) },
    preventDefault() {},
    stopImmediatePropagation() {},
  });
  assert.equal(lenisTarget, 0, 'Same-page link without hash must scroll to 0');
});

test('P2-4: mv33.js pauses artwork rAF when hidden and does not read scrollHeight in rAF loop', () => {
  const motion = Object.assign(createEventTarget(), { matches: false });
  const winEt = createEventTarget();
  const docEt = createEventTarget();

  let scrollHeightReads = 0;
  let querySelectorCalls = 0;
  const navEl = makeEl('nav');
  navEl.dataset.navTheme = 'dark';
  const topView = makeEl('main');
  const hamBtn = makeEl('button', { 'aria-expanded': 'false' });

  const docEl = makeEl('html');
  Object.defineProperty(docEl, 'scrollHeight', {
    get() { scrollHeightReads += 1; return 2400; },
  });

  let nextRafId = 1;
  const rafMap = new Map();
  let cancelledCount = 0;

  const ctx = {
    window: null,
    document: {
      hidden: false,
      body: makeEl('body'),
      documentElement: docEl,
      addEventListener: docEt.addEventListener,
      removeEventListener: docEt.removeEventListener,
      dispatchEvent: docEt.dispatchEvent,
      querySelector(sel) {
        querySelectorCalls += 1;
        if (sel === '.nav') return navEl;
        if (sel === '[data-taxi-view]') return topView;
        if (sel === 'button[data-nav-ham]') return hamBtn;
        return null;
      },
      querySelectorAll: () => [],
      createElement: (t) => makeEl(t),
    },
    location: { origin: 'http://127.0.0.1:4173', pathname: '/', search: '', href: 'http://127.0.0.1:4173/' },
    URL,
    AbortController,
    scrollY: 100,
    innerHeight: 900,
    matchMedia: () => motion,
    requestAnimationFrame: (cb) => { const id = nextRafId++; rafMap.set(id, cb); return id; },
    cancelAnimationFrame: (id) => { if (rafMap.delete(id)) cancelledCount += 1; },
    setTimeout,
    clearTimeout,
    addEventListener: winEt.addEventListener,
    removeEventListener: winEt.removeEventListener,
    dispatchEvent: winEt.dispatchEvent,
  };
  ctx.window = ctx;
  vm.runInNewContext(MV33_JS, ctx);

  // Reset counters after initial mount
  scrollHeightReads = 0;
  querySelectorCalls = 0;

  // Run 3 animation frames while visible
  for (let i = 0; i < 3; i++) {
    const entries = [...rafMap.entries()];
    rafMap.clear();
    for (const [, cb] of entries) cb();
  }
  assert.equal(scrollHeightReads, 0, 'syncArtwork rAF loop must not read documentElement.scrollHeight');
  assert.equal(querySelectorCalls, 0, 'syncArtwork rAF loop must reuse cached navEl/topView references');

  // Hide document -> rAF should be cancelled and not rescheduled
  ctx.document.hidden = true;
  docEt.dispatchEvent({ type: 'visibilitychange' });
  assert.ok(cancelledCount >= 1, 'Pending rAF must be cancelled when document becomes hidden');
  assert.equal(rafMap.size, 0, 'No rAF should remain scheduled while document is hidden');

  // Restore visibility -> rAF resumes and at-end updates via syncAtEnd
  ctx.document.hidden = false;
  docEt.dispatchEvent({ type: 'visibilitychange' });
  assert.ok(rafMap.size >= 1, 'rAF must resume when document becomes visible again');
  assert.ok(scrollHeightReads >= 1, 'syncAtEnd updates once on visibility restore');
});

test('P2-1: intro.js routeCover() settles immediately when interrupted by routeReveal() or bootCover()', async () => {
  const winEt = createEventTarget();
  const root = makeEl('div');
  const hole = makeEl('g');
  const shade = makeEl('rect');
  const logo = makeEl('div');
  const label = makeEl('span');
  const svg = makeEl('svg');
  const zoomG = makeEl('g');
  const curtain = makeEl('rect');
  const routeHole = makeEl('g');
  const routeStage = makeEl('div');

  logo.querySelector = (sel) => (sel === '.mv-loader-label' ? label : null);
  routeStage.querySelector = (sel) => {
    if (sel === '.mv-route-svg') return svg;
    if (sel === '.mv-route-zoom-group') return zoomG;
    if (sel === '.mv-route-curtain') return curtain;
    if (sel === '.mv-route-hole') return routeHole;
    return null;
  };
  root.querySelector = (sel) => {
    if (sel === '.mv-intro-poster') return logo;
    if (sel === '.mv-intro') return svg;
    if (sel === '.mv-intro-hole') return hole;
    if (sel === '.mv-intro-shade') return shade;
    if (sel === '.mv-route-stage') return routeStage;
    return null;
  };

  let nowMs = 1000;
  let rafId = 1;
  const rafs = new Map();
  const storage = new Map();

  const ctx = {
    window: null,
    document: {
      querySelector: (sel) => (sel === '.transition-w' ? root : null),
      getElementById: () => null,
    },
    innerWidth: 1440,
    innerHeight: 900,
    performance: { now: () => nowMs },
    matchMedia: () => ({ matches: false }),
    sessionStorage: {
      getItem: (k) => (storage.has(k) ? storage.get(k) : null),
      setItem: (k, v) => storage.set(k, String(v)),
      removeItem: (k) => storage.delete(k),
    },
    Event: class { constructor(type) { this.type = type; } },
    requestAnimationFrame: (cb) => { const id = rafId++; rafs.set(id, cb); return id; },
    cancelAnimationFrame: (id) => { rafs.delete(id); },
    setTimeout,
    clearTimeout,
    addEventListener: winEt.addEventListener,
    removeEventListener: winEt.removeEventListener,
    dispatchEvent: winEt.dispatchEvent,
  };
  ctx.window = ctx;
  vm.runInNewContext(INTRO_JS, ctx);

  // Start routeCover and advance only 100ms (< 440ms coverMs)
  let settled = false;
  const p1 = ctx.window.mv33Transition.routeCover({ handoff: true }).then(() => { settled = true; });
  nowMs += 100;
  const [firstId, firstCb] = [...rafs.entries()][0];
  rafs.delete(firstId);
  firstCb(nowMs);
  assert.equal(settled, false, 'routeCover should still be in-flight at 100ms');

  // Interrupt with routeReveal()
  ctx.window.mv33Transition.routeReveal();
  await p1;
  assert.equal(settled, true, 'routeCover Promise must settle immediately when interrupted by routeReveal()');

  // Also test interruption by bootCover()
  let settled2 = false;
  const p2 = ctx.window.mv33Transition.routeCover().then(() => { settled2 = true; });
  await ctx.window.mv33Transition.bootCover();
  await p2;
  assert.equal(settled2, true, 'routeCover Promise must settle immediately when interrupted by bootCover()');
});

test('P2-1 companion: page-transition.js cancels navigation if routeCover is interrupted before route-hold', async () => {
  const winEt = createEventTarget();
  const docEt = createEventTarget();
  const storage = new Map();
  let navigatedTo = null;

  const tr = {
    phase: 'complete',
    async routeCover() {
      // Simulate interruption during cover so phase becomes route-revealing instead of route-hold
      tr.phase = 'route-revealing';
    },
    reveal() { tr.phase = 'revealing'; },
  };

  const loc = {
    origin: 'http://127.0.0.1:4173',
    pathname: '/',
    search: '',
    get href() { return 'http://127.0.0.1:4173/'; },
    set href(v) { navigatedTo = v; },
  };

  const ctx = {
    window: null,
    document: { addEventListener: docEt.addEventListener },
    location: loc,
    URL,
    sessionStorage: {
      setItem: (k, v) => storage.set(k, String(v)),
      removeItem: (k) => storage.delete(k),
      getItem: (k) => storage.get(k) ?? null,
    },
    mv33Transition: tr,
    addEventListener: winEt.addEventListener,
  };
  ctx.window = ctx;
  vm.runInNewContext(PAGE_TRANSITION_JS, ctx);

  const link = {
    href: 'http://127.0.0.1:4173/helmets/season-2023/',
    dataset: {},
    target: '',
    hasAttribute: () => false,
  };
  docEt.dispatchEvent({
    type: 'click',
    button: 0,
    defaultPrevented: false,
    target: { closest: () => link },
    preventDefault() {},
    stopImmediatePropagation() {},
  });
  await new Promise((r) => setImmediate(r));
  assert.equal(navigatedTo, null, 'Interrupted routeCover must not trigger ghost location.href navigation');
});
