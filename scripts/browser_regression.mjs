#!/usr/bin/env node
/**
 * Repeatable ego-browser regression harness for MV33.
 *
 * Runs against an ephemeral read-only static server (default: <repo>/public, or --public-dir=<path>)
 * using an isolated blank TaskSpace in ego-browser and always calls `task.finish({ keep: [] })`.
 *
 * Scenarios:
 *   1. cold_boot_normal         : Home cold boot, first-screen GL/DOM objects rendered, 0 mv33Errors, 0 failed imgs.
 *   2. perf_resources           : Navigation & Resource timing, /max/web/ & /max/home-gallery/ counts, transfer bytes.
 *   3. cold_boot_asset_failure  : Injects 503 on GLB/HDR requests; verifies fault actually hit + loader settles +
 *                                 static fallback visible + page scrollable.
 *   4. cold_boot_no_webgl       : Forces canvas getContext('webgl'|'webgl2') -> null; verifies block hit + loader
 *                                 settles + static fallback visible + page scrollable.
 *   5. helmet_3d_single_context : Visits /helmets/season-2023/ & /helmets/zandvoort-2024/; deduplicates WebGL
 *                                 context objects via Set and asserts single WebGL context.
 *   6. loop_navigation          : Cycles / -> /on-track/ -> /helmets/ -> /calendar/ -> / via SPA links; verifies
 *                                 real route change, same window & document identity, settled transition, 0 errors.
 *   7. mobile_scroll_touch      : 390x844 @2x touch viewport; verifies button.btn-w.is-touch-swipe lock ->
 *                                 swipe while scroll-locked -> unlock -> scrollY > 0, overflowX <= 0.
 *
 * Usage:
 *   node scripts/browser_regression.mjs --dry-run
 *   node scripts/browser_regression.mjs [--public-dir=/path/to/public] [--report=/tmp/report.json] [--cycles=2]
 */

import fs from 'node:fs';
import fsp from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { execFileSync, spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.webp': 'image/webp',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.woff2': 'font/woff2',
  '.wasm': 'application/wasm',
  '.glb': 'model/gltf-binary',
  '.hdr': 'application/octet-stream',
  '.riv': 'application/octet-stream',
};

function parseArgs(argv) {
  const opts = {
    publicDir: path.join(ROOT, 'public'),
    baseUrl: null,
    report: null,
    cycles: 2,
    timeoutMs: 120000,
    dryRun: false,
    spaceName: `mv33-regression-${Date.now()}`,
  };
  for (const arg of argv) {
    if (arg === '--dry-run') opts.dryRun = true;
    else if (arg.startsWith('--public-dir=')) opts.publicDir = path.resolve(arg.slice('--public-dir='.length));
    else if (arg.startsWith('--base-url=')) opts.baseUrl = arg.slice('--base-url='.length).replace(/\/+$/, '');
    else if (arg.startsWith('--report=')) opts.report = path.resolve(arg.slice('--report='.length));
    else if (arg.startsWith('--cycles=')) opts.cycles = Math.max(1, Number(arg.slice('--cycles='.length)) || 2);
    else if (arg.startsWith('--timeout-ms=')) opts.timeoutMs = Math.max(10000, Number(arg.slice('--timeout-ms='.length)) || 120000);
    else if (arg.startsWith('--space=')) opts.spaceName = arg.slice('--space='.length);
  }
  return opts;
}

function commandExists(cmd) {
  try {
    execFileSync('which', [cmd], { stdio: 'ignore' });
    return true;
  } catch {
    return false;
  }
}

async function startEphemeralServer(publicDir) {
  const resolvedRoot = path.resolve(publicDir);
  if (!fs.existsSync(resolvedRoot) || !fs.statSync(resolvedRoot).isDirectory()) {
    throw new Error(`Public directory does not exist: ${resolvedRoot}`);
  }

  const faultState = { failPattern: null, hits: [] };

  const server = http.createServer(async (req, res) => {
    try {
      const reqUrl = new URL(req.url, 'http://127.0.0.1');
      const pathname = decodeURIComponent(reqUrl.pathname);

      if (pathname === '/__mv33_fault') {
        faultState.failPattern = reqUrl.searchParams.get('pattern') || null;
        if (reqUrl.searchParams.get('reset') !== '0') faultState.hits = [];
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ failPattern: faultState.failPattern, hits: faultState.hits }));
        return;
      }

      if (pathname === '/__mv33_fault_stats') {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ failPattern: faultState.failPattern, hitCount: faultState.hits.length, hits: faultState.hits }));
        return;
      }

      if (faultState.failPattern && new RegExp(faultState.failPattern, 'i').test(pathname)) {
        faultState.hits.push({ path: pathname, status: 503 });
        res.writeHead(503, { 'Content-Type': 'text/plain', 'Cache-Control': 'no-store' });
        res.end('Injected regression asset failure');
        return;
      }

      let filePath = path.resolve(resolvedRoot, pathname.replace(/^\/+/, ''));
      if (filePath !== resolvedRoot && !filePath.startsWith(resolvedRoot + path.sep)) {
        res.writeHead(403);
        res.end('Forbidden');
        return;
      }

      let stat = null;
      try { stat = await fsp.stat(filePath); } catch {}
      if (stat && stat.isDirectory()) {
        filePath = path.join(filePath, 'index.html');
        try { stat = await fsp.stat(filePath); } catch { stat = null; }
      }
      if (!stat || !stat.isFile()) {
        const nf = path.join(resolvedRoot, '404.html');
        if (fs.existsSync(nf)) {
          res.writeHead(404, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-cache' });
          fs.createReadStream(nf).pipe(res);
          return;
        }
        res.writeHead(404);
        res.end('Not Found');
        return;
      }

      const ext = path.extname(filePath).toLowerCase();
      const headers = {
        'Content-Type': MIME[ext] || 'application/octet-stream',
        'X-Content-Type-Options': 'nosniff',
      };
      if (pathname.startsWith('/max/web/') || pathname.startsWith('/max/home-gallery/') || ext === '.js' || ext === '.css') {
        headers['Cache-Control'] = reqUrl.searchParams.has('v') ? 'public, max-age=604800, immutable' : 'no-cache';
      } else if (ext === '.html') {
        headers['Cache-Control'] = 'no-cache';
      } else {
        headers['Cache-Control'] = 'public, max-age=604800';
      }
      res.writeHead(200, headers);
      fs.createReadStream(filePath).pipe(res);
    } catch (err) {
      res.writeHead(500);
      res.end(String(err));
    }
  });

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  return {
    baseUrl: `http://127.0.0.1:${port}`,
    close: () => new Promise((resolve) => server.close(resolve)),
  };
}

function buildEgoRunnerScript(config) {
  return `
const CFG = ${JSON.stringify(config)};
const report = {
  engine: 'ego-browser',
  publicDir: CFG.publicDir,
  baseUrl: CFG.baseUrl,
  startedAt: new Date().toISOString(),
  scenarios: {},
  ok: true,
};

async function setFault(pattern) {
  const url = CFG.baseUrl + '/__mv33_fault' + (pattern ? '?pattern=' + encodeURIComponent(pattern) : '');
  try { await fetch(url); } catch {}
}

async function getFaultStats() {
  try {
    const r = await fetch(CFG.baseUrl + '/__mv33_fault_stats');
    return await r.json();
  } catch {
    return { hitCount: 0, hits: [] };
  }
}

async function waitForPhase(page, targetPhase, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const state = await page.evaluate(() => ({
      phase: window.mv33Transition?.phase || document.querySelector('.transition-w')?.dataset?.phase || 'none',
      errors: Array.isArray(window.mv33Errors) ? window.mv33Errors.slice(0, 10) : [],
    }));
    if (state.phase === targetPhase) return { settled: true, elapsedMs: Date.now() - start, ...state };
    await new Promise((r) => setTimeout(r, 150));
  }
  const last = await page.evaluate(() => ({
    phase: window.mv33Transition?.phase || document.querySelector('.transition-w')?.dataset?.phase || 'none',
    errors: Array.isArray(window.mv33Errors) ? window.mv33Errors.slice(0, 10) : [],
  }));
  return { settled: false, elapsedMs: Date.now() - start, ...last };
}

async function checkDegradedReadabilityAndScroll(page) {
  const vis = await page.evaluate(() => {
    const tr = document.querySelector('.transition-w');
    const trStyle = tr ? getComputedStyle(tr) : null;
    const curtainHidden = !tr || trStyle.visibility === 'hidden' || Number(trStyle.opacity) === 0 || tr.getAttribute('aria-hidden') === 'true';
    const textLen = (document.body?.innerText || '').trim().length;
    const canScroll = document.documentElement.scrollHeight > window.innerHeight + 20;
    return { curtainHidden, textLen, canScroll, startScrollY: Math.round(window.scrollY) };
  });
  await page.mouse.wheel(0, 500);
  await new Promise((r) => setTimeout(r, 350));
  const afterWheel = await page.evaluate(() => Math.round(window.scrollY));
  let afterScrollY = afterWheel;
  if (afterScrollY <= vis.startScrollY && vis.canScroll) {
    await page.evaluate(() => window.scrollTo(0, 400));
    await new Promise((r) => setTimeout(r, 150));
    afterScrollY = await page.evaluate(() => Math.round(window.scrollY));
  }
  return {
    ...vis,
    afterScrollY,
    staticVisible: vis.curtainHidden && vis.textLen > 50,
    scrollable: vis.canScroll && afterScrollY > vis.startScrollY,
  };
}

async function collectPerfAndHero(page) {
  return await page.evaluate(() => {
    const nav = performance.getEntriesByType('navigation')[0];
    const res = performance.getEntriesByType('resource');
    const webMedia = res.filter((r) => r.name.includes('/max/web/'));
    const homeGallery = res.filter((r) => r.name.includes('/max/home-gallery/'));
    const failedImgs = [...document.querySelectorAll('img')]
      .filter((i) => i.complete && i.naturalWidth === 0)
      .map((i) => i.getAttribute('src') || i.src);
    const glCanvas = document.querySelector('.gl-wrap canvas, canvas[data-engine]') ||
      [...document.querySelectorAll('canvas')].find((c) => c.width > 100 && c.height > 100) || null;
    const glRect = glCanvas ? glCanvas.getBoundingClientRect() : null;
    const tr = document.querySelector('.transition-w');
    const trStyle = tr ? getComputedStyle(tr) : null;
    return {
      hero: {
        hasLandoGL: !!window.landoGL,
        glLoaded: !!(window.landoGL?.isLoaded || window.landoGL?.world?.isLoaded || window.mv33HeadScene),
        hasHeadScene: !!window.mv33HeadScene,
        glCanvasRendered: !!(glCanvas && glCanvas.width > 0 && glCanvas.height > 0 && glRect && glRect.width > 0 && glRect.height > 0),
        glCanvasSize: glCanvas ? [glCanvas.width, glCanvas.height] : null,
        curtainHidden: !tr || trStyle.visibility === 'hidden' || tr.getAttribute('aria-hidden') === 'true',
        textLen: (document.body?.innerText || '').trim().length,
      },
      perf: {
        domContentLoadedMs: nav ? Math.round(nav.domContentLoadedEventEnd) : null,
        loadEventMs: nav ? Math.round(nav.loadEventEnd) : null,
        resourceCount: res.length,
        transferBytes: res.reduce((s, r) => s + (r.transferSize || 0), 0),
        webMediaCount: webMedia.length,
        homeGalleryCount: homeGallery.length,
        failedImgs,
        jsHeapUsedMB: performance.memory ? +(performance.memory.usedJSHeapSize / 1048576).toFixed(2) : null,
        domNodes: document.getElementsByTagName('*').length,
        overflowX: document.documentElement.scrollWidth - window.innerWidth,
      },
    };
  });
}

const task = await createTaskSpace(CFG.spaceName);
const page = task.page('p1');

try {
  // 1 & 2. Cold boot normal + hero rendering + performance/resources
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 2, mobile: false });
  await setFault(null);
  await page.goto(CFG.baseUrl + '/');
  const normalBoot = await waitForPhase(page, 'complete', 15000);
  const { hero, perf } = await collectPerfAndHero(page);
  report.scenarios.cold_boot_normal = {
    ...normalBoot,
    hero,
    pass: normalBoot.settled && normalBoot.errors.length === 0 && hero.hasLandoGL && hero.glCanvasRendered && hero.curtainHidden && perf.overflowX <= 0 && perf.failedImgs.length === 0,
  };
  report.scenarios.perf_resources = {
    ...perf,
    pass: perf.resourceCount > 0 && perf.failedImgs.length === 0,
  };

  // 3. Cold boot with GLB/HDR asset failure (disable tab cache via CDP so requests hit fault server)
  await page.cdp('Network.enable');
  await page.cdp('Network.setCacheDisabled', { cacheDisabled: true });
  await setFault('\\\\.(glb|hdr)$');
  await page.goto(CFG.baseUrl + '/?fault-test=' + Date.now());
  const failBoot = await waitForPhase(page, 'complete', 10000);
  const faultStats = await getFaultStats();
  const failDegraded = await checkDegradedReadabilityAndScroll(page);
  await setFault(null);
  await page.cdp('Network.setCacheDisabled', { cacheDisabled: false });
  report.scenarios.cold_boot_asset_failure = {
    ...failBoot,
    faultHitCount: faultStats.hitCount,
    faultHits: faultStats.hits.slice(0, 10),
    ...failDegraded,
    pass: faultStats.hitCount > 0 && failBoot.settled && failDegraded.staticVisible && failDegraded.scrollable,
  };

  // 4. Cold boot without WebGL (verifies block hit + static fallback + scrollability)
  const { identifier: noGlId } = await page.cdp('Page.addScriptToEvaluateOnNewDocument', {
    source: \`
      (() => {
        window.__mv33NoWebGLBlocked = 0;
        const orig = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function(type, ...args) {
          if (type && /webgl/i.test(String(type))) {
            window.__mv33NoWebGLBlocked += 1;
            return null;
          }
          return orig.call(this, type, ...args);
        };
      })();
    \`,
  });
  await page.goto(CFG.baseUrl + '/?no-webgl=' + Date.now());
  const noGlBoot = await waitForPhase(page, 'complete', 10000);
  const webglBlockedCount = await page.evaluate(() => window.__mv33NoWebGLBlocked || 0);
  const noGlDegraded = await checkDegradedReadabilityAndScroll(page);
  await page.cdp('Page.removeScriptToEvaluateOnNewDocument', { identifier: noGlId });
  report.scenarios.cold_boot_no_webgl = {
    ...noGlBoot,
    webglBlockedCount,
    ...noGlDegraded,
    pass: webglBlockedCount > 0 && noGlBoot.settled && noGlDegraded.staticVisible && noGlDegraded.scrollable,
  };

  // 5. 3D detail single WebGL context check (deduplicated by context object identity)
  const { identifier: glCountId } = await page.cdp('Page.addScriptToEvaluateOnNewDocument', {
    source: \`
      (() => {
        window.__mv33WebGLSet = new Set();
        window.__mv33WebGLCanvases = new Set();
        window.__mv33WebGLCalls = 0;
        const orig = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function(type, ...args) {
          const ctx = orig.call(this, type, ...args);
          if (ctx && type && /webgl/i.test(String(type))) {
            window.__mv33WebGLCalls += 1;
            window.__mv33WebGLSet.add(ctx);
            window.__mv33WebGLCanvases.add(this);
          }
          return ctx;
        };
      })();
    \`,
  });
  const detailPages = [];
  for (const route of ['/helmets/season-2023/', '/helmets/zandvoort-2024/']) {
    await page.goto(CFG.baseUrl + route);
    const boot = await waitForPhase(page, 'complete', 15000);
    await new Promise((r) => setTimeout(r, 400));
    const info = await page.evaluate(() => ({
      uniqueWebGLContexts: window.__mv33WebGLSet ? window.__mv33WebGLSet.size : 0,
      webglCanvasCount: window.__mv33WebGLCanvases ? window.__mv33WebGLCanvases.size : 0,
      webglContextCalls: window.__mv33WebGLCalls || 0,
      helmetState: window.mvHelmetPage?.state || null,
      hasEngineRQ: !!window.landoGL,
      errors: Array.isArray(window.mv33Errors) ? window.mv33Errors.slice(0, 10) : [],
    }));
    detailPages.push({
      route,
      settled: boot.settled,
      ...info,
      pass: boot.settled && info.uniqueWebGLContexts === 1 && info.errors.length === 0,
    });
  }
  await page.cdp('Page.removeScriptToEvaluateOnNewDocument', { identifier: glCountId });
  report.scenarios.helmet_3d_single_context = {
    pages: detailPages,
    pass: detailPages.every((d) => d.pass),
  };

  // 6. Loop navigation (SPA round-trips on the SAME window & document)
  await page.goto(CFG.baseUrl + '/');
  await waitForPhase(page, 'complete', 15000);
  await page.evaluate(() => {
    window.__mv33SpaToken = 'spa-alive';
    document.__mv33DocToken = 'doc-alive';
  });
  const navRouteSeq = ['/on-track/', '/helmets/', '/calendar/', '/'];
  const navSteps = [];
  for (let c = 0; c < CFG.cycles; c++) {
    for (const target of navRouteSeq) {
      const clicked = await page.evaluate((href) => {
        const a = document.querySelector(\`a[href="\${href}"]:not([data-taxi-ignore])\`);
        if (!a) return false;
        a.click();
        return true;
      }, target);
      const start = Date.now();
      let routeMatched = false;
      while (Date.now() - start < 10000) {
        const cur = await page.evaluate(() => ({
          path: location.pathname,
          phase: window.mv33Transition?.phase || document.querySelector('.transition-w')?.dataset?.phase || 'none',
        }));
        const norm = (p) => (p || '/').replace(/\\/+$/, '') || '/';
        if (norm(cur.path) === norm(target) && cur.phase === 'complete') {
          routeMatched = true;
          break;
        }
        await new Promise((r) => setTimeout(r, 150));
      }
      const snap = await page.evaluate(() => ({
        path: location.pathname,
        phase: window.mv33Transition?.phase || document.querySelector('.transition-w')?.dataset?.phase || 'none',
        sameWindow: window.__mv33SpaToken === 'spa-alive',
        sameDocument: document.__mv33DocToken === 'doc-alive',
        domNodes: document.getElementsByTagName('*').length,
        jsHeapUsedMB: performance.memory ? +(performance.memory.usedJSHeapSize / 1048576).toFixed(2) : null,
        errors: Array.isArray(window.mv33Errors) ? window.mv33Errors.length : 0,
      }));
      navSteps.push({
        cycle: c + 1,
        target,
        clicked,
        routeMatched,
        elapsedMs: Date.now() - start,
        ...snap,
      });
    }
  }
  report.scenarios.loop_navigation = {
    steps: navSteps,
    pass: navSteps.every((s) => s.clicked && s.routeMatched && s.sameWindow && s.sameDocument && s.phase === 'complete' && s.errors === 0),
  };

  // 7. Mobile scroll & touch-lock toggle (390x844 @2x, real selector: button.btn-w.is-touch-swipe)
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await page.cdp('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
  await page.goto(CFG.baseUrl + '/');
  const mobBoot = await waitForPhase(page, 'complete', 15000);
  const beforeLock = await page.evaluate(() => {
    const btn = document.querySelector('button.btn-w.is-touch-swipe');
    const r = btn ? btn.getBoundingClientRect() : null;
    return {
      selector: 'button.btn-w.is-touch-swipe',
      exists: !!btn,
      hasDataAttr: !!btn?.hasAttribute('data-home-swipe-toggle'),
      rect: r ? { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) } : null,
      overflowX: document.documentElement.scrollWidth - window.innerWidth,
      pressed: btn?.getAttribute('aria-pressed') || null,
      scrollY: Math.round(window.scrollY),
    };
  });
  await page.evaluate(() => document.querySelector('button.btn-w.is-touch-swipe')?.click());
  await new Promise((r) => setTimeout(r, 300));
  // Swipe across hero while locked; scrollY must stay 0
  await page.mouse.move(140, 380);
  await page.mouse.down();
  await page.mouse.move(250, 380);
  await page.mouse.up();
  await new Promise((r) => setTimeout(r, 200));
  const locked = await page.evaluate(() => ({
    pressed: document.querySelector('button.btn-w.is-touch-swipe')?.getAttribute('aria-pressed') || null,
    lenisStopped: document.documentElement.classList.contains('lenis-stopped'),
    scrollY: Math.round(window.scrollY),
  }));
  await page.evaluate(() => document.querySelector('button.btn-w.is-touch-swipe')?.click());
  await new Promise((r) => setTimeout(r, 300));
  await page.mouse.wheel(0, 600);
  await new Promise((r) => setTimeout(r, 500));
  const unlocked = await page.evaluate(() => ({
    pressed: document.querySelector('button.btn-w.is-touch-swipe')?.getAttribute('aria-pressed') || null,
    lenisStopped: document.documentElement.classList.contains('lenis-stopped'),
    scrollY: Math.round(window.scrollY),
  }));
  report.scenarios.mobile_scroll_touch = {
    settled: mobBoot.settled,
    beforeLock,
    locked,
    unlocked,
    pass: mobBoot.settled && beforeLock.exists && beforeLock.overflowX <= 0 && locked.pressed === 'true' && locked.lenisStopped && locked.scrollY === 0 && unlocked.pressed === 'false' && !unlocked.lenisStopped && unlocked.scrollY > 0,
  };
} catch (err) {
  report.fatalError = err?.stack || String(err);
  report.ok = false;
} finally {
  await setFault(null);
  try { await task.finish({ keep: [] }); } catch {}
}

if (!report.fatalError) {
  report.ok = Object.values(report.scenarios).every((s) => s.pass);
}
report.finishedAt = new Date().toISOString();
const fsp = await import('node:fs/promises');
await fsp.writeFile(CFG.outFile, JSON.stringify(report, null, 2) + '\\n', 'utf8');
console.log('__MV33_REGRESSION_DONE__');
`;
}

function runEgoAsync(script, timeoutMs) {
  return new Promise((resolve, reject) => {
    const child = spawn('ego-browser', ['nodejs', '-e', script], {
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let stdout = '';
    let stderr = '';
    let timedOut = false;
    child.stdout.on('data', (chunk) => { stdout += chunk.toString('utf8'); });
    child.stderr.on('data', (chunk) => { stderr += chunk.toString('utf8'); });

    const timer = setTimeout(() => {
      timedOut = true;
      try { child.kill('SIGTERM'); } catch {}
      setTimeout(() => { try { child.kill('SIGKILL'); } catch {} }, 3000);
    }, timeoutMs);

    child.on('error', (err) => {
      clearTimeout(timer);
      reject(err);
    });
    child.on('close', (code, signal) => {
      clearTimeout(timer);
      if (timedOut) {
        reject(new Error(`ego-browser timed out after ${timeoutMs}ms (signal=${signal})\n${stderr || stdout}`));
        return;
      }
      resolve({ status: code, stdout, stderr });
    });
  });
}

async function finishSpaceBestEffort(spaceName) {
  const cleanup = `try { const t = await useTaskSpace(${JSON.stringify(spaceName)}); await t.finish({ keep: [] }); } catch {}`;
  try {
    await runEgoAsync(cleanup, 15000);
  } catch {}
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const egoAvailable = commandExists('ego-browser');

  if (opts.dryRun) {
    const srv = await startEphemeralServer(opts.publicDir);
    try {
      const res = await fetch(`${srv.baseUrl}/index.html`);
      const webRes = await fetch(`${srv.baseUrl}/max/web/footer-max-worn-2024.webp`);
      const webVRes = await fetch(`${srv.baseUrl}/max/web/footer-max-worn-2024.webp?v=test123`);
      console.log(JSON.stringify({
        dryRun: true,
        engine: 'ego-browser',
        egoAvailable,
        publicDir: opts.publicDir,
        ephemeralServer: srv.baseUrl,
        checks: {
          indexStatus: res.status,
          unversionedWebMediaCC: webRes.headers.get('cache-control'),
          versionedWebMediaCC: webVRes.headers.get('cache-control'),
        },
        scenarios: [
          'cold_boot_normal',
          'perf_resources',
          'cold_boot_asset_failure',
          'cold_boot_no_webgl',
          'helmet_3d_single_context',
          'loop_navigation',
          'mobile_scroll_touch',
        ],
      }, null, 2));
    } finally {
      await srv.close();
    }
    return;
  }

  if (!egoAvailable) {
    throw new Error('ego-browser CLI not found in PATH.');
  }

  let srv = null;
  let baseUrl = opts.baseUrl;
  if (!baseUrl) {
    srv = await startEphemeralServer(opts.publicDir);
    baseUrl = srv.baseUrl;
  }

  const outFile = opts.report || path.join(os.tmpdir(), `mv33-regression-${Date.now()}.json`);
  await fsp.mkdir(path.dirname(outFile), { recursive: true });
  try { await fsp.unlink(outFile); } catch {}

  let report;
  try {
    const script = buildEgoRunnerScript({
      publicDir: opts.publicDir,
      baseUrl,
      cycles: opts.cycles,
      spaceName: opts.spaceName,
      outFile,
    });
    const proc = await runEgoAsync(script, opts.timeoutMs);
    if (!fs.existsSync(outFile)) {
      await finishSpaceBestEffort(opts.spaceName);
      throw new Error(`ego-browser exited with ${proc.status} without writing report:\nSTDOUT:\n${proc.stdout}\nSTDERR:\n${proc.stderr}`);
    }
    report = JSON.parse(await fsp.readFile(outFile, 'utf8'));
    if (!opts.report) {
      try { await fsp.unlink(outFile); } catch {}
    }
  } catch (err) {
    await finishSpaceBestEffort(opts.spaceName);
    throw err;
  } finally {
    if (srv) await srv.close();
  }

  console.log(JSON.stringify(report, null, 2));
  if (!report.ok) process.exitCode = 1;
}

main().catch((err) => {
  console.error(err?.stack || String(err));
  process.exit(1);
});
