"""Check the complete static route graph, parity invariants, factual consistency, and zero-commerce rules."""
import hashlib,json,os,re
from pathlib import Path
from urllib.parse import urlsplit,unquote
from bs4 import BeautifulSoup
from season import load_season_state
BASE=Path(__file__).resolve().parents[1]
ROOT=BASE/'public'
SEASON=load_season_state(BASE)
STANDALONE_3D_ROUTES={'helmets/season-2023','helmets/zandvoort-2024'}
archive_cards=json.loads((BASE/'content/helmet-archive.json').read_text())
errors=[];pages=list(ROOT.rglob('*.html'))
FORBIDDEN_HOSTS=('store.verstappen.com','landonorris.store','store.landonorris')
FORBIDDEN_TOKENS=(
 'MAX.JPG','max.jpg','blobs_footer_1.svg','lime-fade.png','lando__matcap-02.webp',
 'data-wf-domain="landonorris.com"','ln4-2-helm-mask-extender-grey-fade',
 'It doesn’t matter where you start','takes on the 2025 Formula 1 season',
)
for path in pages:
 raw=path.read_text()
 soup=BeautifulSoup(raw,'html.parser')
 for tok in FORBIDDEN_TOKENS:
  if tok in raw:errors.append(f'{path.relative_to(ROOT)}: forbidden leftover token {tok}')
 for a in soup.select('a[href]'):
  if any(h in a['href'].lower() for h in FORBIDDEN_HOSTS):
   errors.append(f'{path.relative_to(ROOT)}: forbidden store link {a["href"]}')
 for el,attr in [(a,'href') for a in soup.select('a[href]')]+[(a,'src') for a in soup.select('img[src],script[src]')]+[(a,'href') for a in soup.select('link[rel=stylesheet]')]:
  url=urlsplit(el[attr])
  if url.scheme or url.netloc or not url.path.startswith('/'):continue
  target=ROOT/unquote(url.path.lstrip('/'))
  if target.is_dir():target=target/'index.html'
  if not target.exists():errors.append(f'{path.relative_to(ROOT)}: missing {el[attr]}')
routes=['on-track','off-track','calendar','partnerships','helmets','legal/privacy-policy','legal/terms-conditions']+[f'helmets/{c["id"]}' for c in archive_cards]
for route in routes:
 path=ROOT/route/'index.html'
 if not path.exists():errors.append(f'Missing route {route}');continue
 raw_route=path.read_text()
 s=BeautifulSoup(raw_route,'html.parser')
 if route in STANDALONE_3D_ROUTES:
  for forbidden_js in ('/engine.js','/texture-bridge.js','/render-budget.js','/mv33.js'):
   if forbidden_js in raw_route:errors.append(f'{route}: standalone 3D page must not load {forbidden_js}')
  if s.select_one('[data-taxi-view]'):errors.append(f'{route}: standalone 3D page must not embed [data-taxi-view]')
  if not s.select_one('script[type="importmap"]'):errors.append(f'{route}: missing Three.js importmap')
  if not s.select_one('script[type="module"][src^="/helmet-page.js"]'):errors.append(f'{route}: missing /helmet-page.js module')
  if not s.select_one('script[src^="/helmet-page-nav.js"]'):errors.append(f'{route}: missing /helmet-page-nav.js')
  if 'mv33:helmet-page-ready' not in raw_route:errors.append(f'{route}: missing mv33:helmet-page-ready reveal hook')
  if not s.select_one('[data-edition-menu-toggle]') or not s.select_one('#edition-menu'):errors.append(f'{route}: missing standalone navigation drawer')
  if not s.select_one('a[href="/helmets/"]') or not s.select_one('a[href="/"]'):errors.append(f'{route}: missing return links to /helmets/ or /')
 else:
  if not s.select_one('[data-taxi-view][data-page]'):errors.append(f'{route}: missing source controller hook')
  if not s.select_one('[data-nav-ham]'):errors.append(f'{route}: missing shared menu')
  if s.select_one('a[data-mv-panel][href="/on-track"],a[data-mv-panel][href="/calendar"]'):errors.append(f'{route}: navigation still intercepted by a content panel')
# Verify 404.html exists with 3D scene hook.
nf=ROOT/'404.html'
if not nf.exists():errors.append('Missing public/404.html')
else:
 s404=BeautifulSoup(nf.read_text(),'html.parser')
 if not s404.select_one('[data-gl="not-found"]'):errors.append('404.html: missing data-gl="not-found"')
 if s404.select('.gl-wrap canvas'):errors.append('404.html: unexpected pre-baked .gl-wrap canvas')
# Verify homepage has 12 archive helmets (4x3), Next Race Qatar GP, Ford Racing brand, and zero .mv-editions bar.
home_s=BeautifulSoup((ROOT/'index.html').read_text(),'html.parser')
if len(home_s.select('.helmet-grid-item'))!=12:errors.append(f'index.html: expected 12 helmet-grid-item, got {len(home_s.select(".helmet-grid-item"))}')
if home_s.select_one('.mv-editions'):errors.append('index.html: unexpected .mv-editions bar')
if not home_s.select_one('.is-lando-exe a.btn-w[href="/on-track/"]'):errors.append('index.html: missing non-commerce CTA in .is-lando-exe')
if not home_s.select_one('head link[href^="/pages.css"]'):errors.append('index.html: missing global /pages.css for Taxi SPA transitions')
if not home_s.select_one('.c.is-callout a.btn-w[href="/on-track/"]'):errors.append('index.html: missing VIEW ON TRACK callout link')
if 'background:#ef6b19!important' not in (ROOT/'index.html').read_text():errors.append('index.html: first-paint loader background must be MV33 Orange #ef6b19')
if home_s.select('[data-mv-panel]'):errors.append('index.html: unexpected legacy data-mv-panel modal link')
rw_footer=home_s.select_one('.is-footer a[href="/partnerships/"]')
if not rw_footer or 'display-none' in (rw_footer.get('class') or []):errors.append('index.html: footer Racing Worlds link missing or hidden')
expected_home_track=SEASON['focus'].get('track','yas-marina')
if not home_s.select_one(f'.home-hero-next-race-w canvas[data-rive-input-track="{expected_home_track}"]'):errors.append(f'index.html: hero race track must be {expected_home_track}')
if not home_s.select_one('img[src="/max/brands/ford-racing-dark.svg"]'):errors.append('index.html: missing 2026 Ford Racing brand mark')
if 'color:#ef6b19!important' not in (ROOT/'pages.css').read_text():errors.append('pages.css: missing orange PODIUMS rule')
for req_asset in ['max/materials/source-fit/season-2023-roughness.webp','max/materials/source-fit/season-2023-metallic.webp','max/materials/source-fit/season-2023-home-roughness.webp','max/materials/source-fit/season-2023-home-metallic.webp','max/materials/season-2023-visor-banner.webp','max/materials/source-fit/zandvoort-2024-helmet.webp','max/brands/ford-racing-dark.svg','max/brands/ford-racing-light.svg','max/flag-malaysia.svg']:
 if not (ROOT/req_asset).exists():errors.append(f'missing asset: {req_asset}')
# The homepage head textures are built offline (scripts/build_head_maps.py) into a content-hashed directory named in the bridge.
bridge=(ROOT/'texture-bridge.js').read_text()
head_dir=re.search(r"const H='(/max/head-webp-[0-9a-f]{10}/)';",bridge)
if not head_dir:errors.append('texture-bridge.js: missing head texture directory')
else:
 for name in ('diffuse','alpha','depth','normal','roughness','shadow-softer-edit'):
  if not (ROOT/(head_dir.group(1)+name+'.webp').lstrip('/')).is_file():errors.append(f'missing head texture: {head_dir.group(1)}{name}.webp')
 # Hovering the page puts a helmet on the head: the neck and collar must take the helmet shadow, not the plain colour.
 if '=files.diffuse' in bridge or not (re.search(r"'shadow-softer-edit':H\+'shadow-softer-edit\.webp'",bridge) and re.search(r"files\.shadow=files\['shadow-to-zip-edit'\]=files\['shadow-softer-edit'\]",bridge)):
  errors.append('texture-bridge.js: shadow, shadow-softer-edit and shadow-to-zip-edit must all resolve to shadow-softer-edit.webp')
engine_text=(ROOT/'engine.js').read_text()
if 'normalMap:this.gl.assets.textures.head.normal,normalScale:new kA(1,1),roughnessMap:this.gl.assets.textures.head.roughness,roughness:1,metalness:0' not in engine_text:errors.append('engine.js: head material must use the offline head maps at full normal strength, with the eyeball roughness map bound')
# Phase 1 rendering pipeline (docs/MV33首页真实感二期深度升级执行文档.md, WS-A1 to WS-A5): the engine exposes the physical
# material and the half-float type, loads the head maps with mipmaps and anisotropy, and lights every scene with the neutral HDRI.
for token in ('window.MV33_THREE={MeshPhysicalMaterial:bE','roughnessMap:this.gl.assets.textures.head.roughness,roughness:1,metalness:0','max/hdri/studio_small_08_1k--neutral.hdr',
              'head.diffuse.minFilter=rE','head.diffuse.anisotropy=Math.min(8,','samples:2,type:window.MV33_THREE?.supportsHalfFloatRT?.(this.gl.renderer.instance)?vB:L0',
              'Math.min(window.devicePixelRatio,2,Math.sqrt(5500000/(this.width*this.height)))','mvKnee',
              'season-2023-home-metallic.webp','roughnessMap:shell?this.shellMaps?.roughness:(glass?this.gl.assets.textures.glass.roughness:null)','normalMap:shell?this.gl.assets.textures.helmet.normal:null'):
 if token not in engine_text:errors.append(f'engine.js: missing {token}')
if re.search(r'headScene\.[A-Za-z_]+\)\.convertLinearToSRGB\(\)',engine_text) or 'new pA(Q.dataset.glHover).convertLinearToSRGB()' in engine_text:
 errors.append('engine.js: the head scene background colours must not be encoded to sRGB twice (the shader encodes once)')
neutral_hdri=ROOT/'max/hdri/studio_small_08_1k--neutral.hdr'
if not neutral_hdri.is_file() or neutral_hdri.stat().st_size==0:errors.append('missing asset: max/hdri/studio_small_08_1k--neutral.hdr (run npm run hdri:neutral)')
# Homepage helmet: dielectric clear-coat paint and Khronos PBR Neutral tone curve on the offscreen pass (other editions keep their
# own curve), the obsidian visor with the cropped visor strip at its original place, and no request for the 3 MB photograph.
materials=(ROOT/'helmet-materials.js').read_text()
for token in ("curve:'neutral'",'mvPbrNeutral','MeshPhysicalMaterial','0x04060b','clearcoat:1','/max/materials/season-2023-visor-banner.webp','clamp(0.045+roughnessFactor*0.22,0.045,0.24)','if(home)material.envMap=mv33VisorEnvironment(environment);','float mvAz=atan(mvPos.x,max(mvPos.z,0.001));','bannerUv=vec2(0.5+mvAz*0.44,'):
 if token not in materials:errors.append(f'helmet-materials.js: missing {token}')
shell_cfg_m=re.search(r'window\.MV33_HOME_SHELL\s*=\s*\{([^}]+)\}',materials)
if not shell_cfg_m:
 errors.append('helmet-materials.js: missing window.MV33_HOME_SHELL config block')
else:
 shell_cfg_body=shell_cfg_m.group(1)
 for key,lo_b,hi_b in (('clearcoatRoughness',0.005,0.12),('env',0.5,1.5)):
  km=re.search(rf'\b{key}\s*:\s*([0-9]*\.?[0-9]+)',shell_cfg_body)
  if not km:errors.append(f'helmet-materials.js: MV33_HOME_SHELL missing numeric {key}')
  elif not (lo_b<=float(km.group(1))<=hi_b):errors.append(f'helmet-materials.js: MV33_HOME_SHELL.{key}={km.group(1)} outside [{lo_b}, {hi_b}]')
# The helmet outline is depth-tested (the wireframe no longer glows through the crown); the head scene renders into a half-float target.
scene=(BASE/'scripts/helmet-scene.js').read_text()
wire=re.search(r'this\.wireframeMeshMaterial\s*=\s*new fQ\(\{.*?\n\s*\}\);',scene,re.S)      # the material block only: the translucent vents may still skip depth
if not wire or re.search(r'depthWrite\s*:\s*(?:!1|false)',wire.group(0)):errors.append('scripts/helmet-scene.js: the wireframe material must write depth')
# Homepage hero: the reconstructed 2023 shell (scripts/bake_source_fit_helmet.py), the model of the scroll scenes too, lit by the
# homepage studio. ?helmet=artist fetches the artist's mesh when a scene asks for it.
for token in ('supportsHalfFloatRT?.(this.gl.renderer.instance) ? vB : L0','{samples: 2, type: rtType}',
              'this.instance.scale.set(6.9, 6.9, 7.1).multiplyScalar(1.01)',
              'this.instance.position.set(0.0011, headY + 0.027, 0)',"mesh.name === 'plastic') return",
              "return !shell?'':shell.userData.sourceFit?'reference':'artist';",     # each model is known by its flag: scripts/check_helmet_models.cjs
              "if(own&&!assets.models[mv33HelmetSlot(own)])assets.models[mv33HelmetSlot(own)]=inUse;",      # the model the visit started on is loaded once
              "new URLSearchParams(location.search).get('helmet')||window.mv33HelmetBootParam,want=asked==='artist'?'artist':'reference';",
              "const pending=window.mv33HelmetFamily(this.instance)!==want;","this.dress(pending);","if(pending)"):
 if token not in scene:errors.append(f'scripts/helmet-scene.js: missing {token}')
for token in ('nativeSchuberth','this.native','__NATIVE_MODEL__','helmetNative'):
 if token in scene:errors.append(f'scripts/helmet-scene.js: the native hero is retired ({token})')
if not re.search(r'this\.sourceFitMaps\(deferred\);',scene):errors.append('scripts/helmet-scene.js: dress() must load the maps of the reconstructed shell')
if re.search(r'this\.(bannerTexture|frontArtwork|shellMaps)=this\.sourceFit\?',scene):errors.append('scripts/helmet-scene.js: the maps of the reconstructed shell must not be decided from the model the instance was built on')
if "this.homeEnv=hdri.studio||hdri.faded||hdri.light" not in scene:errors.append('scripts/helmet-scene.js: the homepage helmet must be lit by the homepage studio HDRI (studio || faded || light)')
# ... and it is read before dress(): set after it, the shell and the visor were left under the neutral map with the studio loaded and unused.
if not re.search(r'this\.homeEnv=hdri\.studio\|\|hdri\.faded\|\|hdri\.light;\s*this\.dress\(pending\);',scene):errors.append('scripts/helmet-scene.js: the homepage studio must be set before dress() lights the meshes')
for name,text in (('engine.js',engine_text),('helmet-materials.js',materials)):
 if 'helmet-2023-front-hq.jpg' in text:errors.append(f'{name}: still requests the 3 MB photograph for the visor banner')
 if 'max-schuberth-2025-native' in text:errors.append(f'{name}: still names the retired native hero')
 if 'nativeSchuberth' in text:errors.append(f'{name}: still carries the native hero flag')
# The engine boots on the reconstructed shell everywhere, fetches the artist's mesh by hash when a scene asks for it, and loads
# the homepage studio in its faded slot.
source_glb=ROOT/'gl/models/source-fit-season-2023.glb'
def model_hash(name):
 return hashlib.sha256((ROOT/'gl/models'/name).read_bytes()).hexdigest()[:12]
if not source_glb.is_file() or source_glb.stat().st_size==0:errors.append('missing asset: gl/models/source-fit-season-2023.glb')
else:
 reference_hash=model_hash('source-fit-season-2023.glb');artist_hash=model_hash('season-2023-clean.glb')
 boot=f'((window.mv33HelmetBootParam=new URLSearchParams(location.search).get("helmet"))==="artist"?vQ+"/models/season-2023-clean.glb?v={artist_hash}"'
 if boot not in engine_text:errors.append('engine.js: the boot does not record the helmet parameter of the first page')
 if f'vQ+"/models/source-fit-season-2023.glb?v={reference_hash}"' not in engine_text:errors.append('engine.js: the boot does not open the reconstructed shell by its hash')
 for label,pattern in (('reference',r"reference:'/gl/models/source-fit-season-2023\.glb\?v="+reference_hash+"'"),('artist',r"artist:'/gl/models/season-2023-clean\.glb\?v="+artist_hash+"'")):
  if not re.search(pattern,engine_text):errors.append(f'engine.js: the {label} model URL does not carry the current file hash')
 if 'document.querySelector(\'[data-gl="helmet-scroll"],[data-gl="not-found"]\')?' in engine_text:errors.append('engine.js: the boot no longer picks a model by page')
 if '"/max/hdri/studio_small_08_1k--studio.hdr"' not in engine_text:errors.append('engine.js: the faded HDRI slot does not load the homepage studio')
 if 'this.hdri.faded=Q,this.hdri.studio=Q,this.hdri.faded.mapping=$I' not in engine_text:errors.append('engine.js: the homepage studio is not mounted as hdri.studio')
 if not re.search(r'hdri:\{light:"/max/hdri/studio_small_08_1k--neutral\.hdr",faded:"/max/hdri/studio_small_08_1k--studio\.hdr"',engine_text):errors.append('engine.js: light = neutral, faded = homepage studio')
 studio=(ROOT/'max/hdri/studio_small_08_1k--studio.hdr').read_bytes()
 if len(studio)<1000:errors.append('missing asset: max/hdri/studio_small_08_1k--studio.hdr (run npm run hdri:neutral)')
 if studio[:10]!=b'#?RADIANCE':errors.append('max/hdri/studio_small_08_1k--studio.hdr is not a Radiance HDR file')
 if os.path.exists(ROOT/'gl/models/max-schuberth-2025-native.glb'):errors.append('gl/models/max-schuberth-2025-native.glb is retired: remove it')
 for token in ('mv-source-fit-shell-360-v6','if(home)material.envMap=mv33VisorEnvironment(environment);',
               "window.mv33ApplySceneHelmet?.(this)"):
  if token not in engine_text and token not in materials:errors.append(f'helmet-materials.js: missing {token}')
 visor_env_m=re.search(r'const\s+out\s*=\s*new\s+Uint16Array\(data\.length\)\s*,\s*lo\s*=\s*([0-9]*\.?[0-9]+)\s*,\s*hi\s*=\s*([0-9]*\.?[0-9]+)\s*,\s*floor\s*=\s*([0-9]*\.?[0-9]+)',materials)
 if not visor_env_m:
  errors.append('helmet-materials.js: missing Uint16Array visor environment tone-range parameters (lo/hi/floor)')
 else:
  v_lo,v_hi,v_fl=map(float,visor_env_m.groups())
  if not (0.1<=v_lo<v_hi<=10.0 and 0.005<=v_fl<=0.5):
   errors.append(f'helmet-materials.js: visor environment lo={v_lo}, hi={v_hi}, floor={v_fl} out of valid range')
 for token in ('envMapRotation?.set(home?2.5*Math.PI/180:7.5*Math.PI/180,home?0:-12.5*Math.PI/180,0)',):
  if token not in materials:errors.append(f'helmet-materials.js: missing {token}')
 # A scroll scene takes the reconstructed shell with the scene's own materials; its render plane and disco effect are left alone.
 for token in ("if(!mesh.isMesh||!mv33SceneHelmetParts.test(mesh.name))return;","ctrl.helmetMaterial=mat;","ctrl.glassMaterial=mat;","if(ctrl.plasticMaterial){mesh.renderOrder=1;mesh.material=ctrl.plasticMaterial;}"):
  if token not in materials:errors.append(f'helmet-materials.js: the scroll scene changeover is incomplete ({token[:50]})')
 # The credits name the helmet of the homepage and of the edition pages for what each is.
 about=(ROOT/'legal/terms-conditions/index.html').read_text();library=(ROOT/'assets.html').read_text()
 for token in ('Maubian','CC BY 4.0','OFF+BRAND reference geometry','standalone edition pages'):
  for label,text in (('About & Credits',about),('assets.html',library)):
   if token not in text:errors.append(f'{label}: the credit must name the helmet geometry ({token})')
 for token in ('skfb.ly/pEDBZ','creativecommons.org/licenses/by/4.0/'):
  if token not in about or token not in library:errors.append(f'credits: missing link {token}')
 if 'max-schuberth-2025-native.glb' in library or 'max-schuberth-2025-native.glb' in about:errors.append('credits: the retired native hero is still listed')
if '1:2 and 1:5 scale replicas' in (ROOT/'on-track/index.html').read_text():
 errors.append('on-track: leftover store replica copy')
# Verify On Track unified 2015–2026 stats, Standing, and season recap/countdown state from single-source scripts/season.py.
ot_raw=(ROOT/'on-track/index.html').read_text()
ot_s=BeautifulSoup(ot_raw,'html.parser')
expected_podiums=str(SEASON['career']['podiums'])
expected_digits=[str(x) for x in SEASON['career']['digits']]
expected_standing_txt=f"{SEASON['standing']['positionText']} {SEASON['standing']['ordinal'][len(SEASON['standing']['positionText']):]}"
podium_txt=ot_s.select_one('[data-podium="wrap"]').get_text(' ',strip=True) if ot_s.select_one('[data-podium="wrap"]') else ''
if expected_podiums not in podium_txt:errors.append(f'on-track: expected {expected_podiums} podiums, got {podium_txt[:40]}')
digits=[el.get_text(strip=True) for el in ot_s.select('[data-car-counter="digit"]')]
if digits!=expected_digits:errors.append(f'on-track: expected career digits {expected_digits}, got {digits}')
sched_hdr=ot_s.select_one('.calendar-schedule-standings-w')
if sched_hdr and expected_standing_txt not in sched_hdr.get_text(' ',strip=True):errors.append(f'on-track: standing must be {expected_standing_txt}, got {sched_hdr.get_text(" ",strip=True)}')
tv_fc=ot_s.select_one('[data-cal-target="first-competed-date"]')
if tv_fc and tv_fc.get_text(strip=True)=='2019':errors.append('on-track: leftover Lando First Competed 2019')
# Above-the-fold On Track Hero cards: Previous = Qatar (4th, lusail), Final = Abu Dhabi (04–06 Dec, yas-marina), zero Las Vegas residue.
ot_prev=ot_s.select_one('.on-t-hero-stats-ui-sec')
if ot_prev and SEASON['is_completed']:
 prev_txt=ot_prev.get_text(' ',strip=True)
 if SEASON['previous_race']['name'] not in prev_txt or SEASON['previous_race']['ordinal'] not in prev_txt:
  errors.append(f'on-track: hero Previous card must show {SEASON["previous_race"]["name"]} {SEASON["previous_race"]["ordinal"]}, got {prev_txt[:80]}')
 if not ot_prev.select_one(f'canvas[data-rive-input-track="{SEASON["previous_race"]["track"]}"]'):
  errors.append(f'on-track: hero Previous track must be {SEASON["previous_race"]["track"]}')
ot_final_boxes=ot_s.select('.on-t-hero-stats-ui-box1-w, .on-t-hero-stats-ui-box2-w')
if ot_final_boxes and SEASON['is_completed']:
 final_txt=' '.join(b.get_text(' ',strip=True) for b in ot_final_boxes)
 for bad in ('Las Vegas','19-21','19–21'):
  if bad in final_txt:errors.append(f'on-track: hero Finale card still contains stale {bad!r}: {final_txt[:120]}')
 for req in ('2026 Final',SEASON['focus']['name'],'04–06','Dec'):
  if req not in final_txt:errors.append(f'on-track: hero Finale card missing {req!r}: {final_txt[:120]}')
 if not any(b.select_one(f'canvas[data-rive-input-track="{expected_home_track}"]') for b in ot_final_boxes):
  errors.append(f'on-track: hero Finale track canvas must be {expected_home_track}')
for row in ot_s.select('.f1-highlight-grid.is-highlights'):
 cells=row.select('.f1-highlight-grid-item')
 if not cells[3].select_one('[data-text-format="position"]'):
  errors.append(f'on-track: lost [data-text-format="position"] on {cells[1].get_text(strip=True)}')
 if '+0.895s' in row.get_text():
  errors.append('on-track: leftover +0.895s gap text in Highlights')
# Verify Calendar: Saudi cancelled, completed rounds promoted, and expired countdown replaced by season recap when completed.
cal_raw=(ROOT/'calendar/index.html').read_text()
cal_s=BeautifulSoup(cal_raw,'html.parser')
if SEASON['is_completed']:
 cal_h1=cal_s.select_one('.is-calendar-hero h1')
 if cal_h1 and 'upcoming' in cal_h1.get_text(' ',strip=True).lower():
  errors.append(f'calendar: hero heading still says Upcoming: {cal_h1.get_text(" ",strip=True)}')
 for label,page_raw,page_s in (('on-track',ot_raw,ot_s),('calendar',cal_raw,cal_s)):
  for cw in page_s.select('[data-countdown-wrap]'):
   if '29/11/2026 16:00' in cw.get_text(' ',strip=True):errors.append(f'{label}: expired Qatar countdown 29/11/2026 16:00 still present in countdown section')
   if cw.select('.on-t-countdown-phrase-rive-w,.on-t-countdown-digits-w,[data-anim-high]'):errors.append(f'{label}: completed-season recap must not retain countdown/highlight animation hooks')
  if page_s.select('[data-countdown-date-target]') or page_s.select('[data-countdown-digit]'):
   errors.append(f'{label}: completed season must not keep active countdown target/digits')
  recap=page_s.select_one(f'[data-countdown-wrap][data-season-recap="{SEASON["year"]}"]')
  if not recap or not recap.select_one(f'canvas[data-rive-input-track="{expected_home_track}"]') or len(recap.select('.mv-recap-card'))!=4:
   errors.append(f'{label}: missing self-contained 4-card completed-season recap section for {expected_home_track}')
for row in cal_s.select('[data-cal-item]'):
 txt=row.get_text(' ',strip=True)
 if 'Saudi Arabia' in txt and ('3rd' in txt or '1:14.398' in txt):
  errors.append(f'calendar: Saudi Arabia row still polluted with Canada R5 data: {txt[:120]}')
 if 'Saudi Arabia' in txt:
  pos_el=row.select_one('[data-text-format="position"]')
  if not pos_el or 'w-dyn-bind-empty' in (pos_el.get('class') or []) or pos_el.get_text(strip=True)!='Cancelled':
   errors.append('calendar: Saudi Arabia Cancelled cell missing or hidden by w-dyn-bind-empty')
 rnd_el=row.select_one('[data-text-format="round"]')
 rnd_txt=rnd_el.get_text(strip=True) if rnd_el else ''
 if rnd_txt in SEASON['completed_rounds'] and 'is-schedule' in (row.get('class') or []):
  errors.append(f'calendar: completed Round {rnd_txt} should be is-previous, not is-schedule')
 if 'is-schedule' in (row.get('class') or []):
  last=row.select('.f1-highlight-grid-item')[-1].get_text(' ',strip=True)
  if '—' in last or 'km' not in last.lower():
   errors.append(f'calendar: upcoming row corrupted: {last}')
# Hover card photographs. A row never offers an SVG stand-in: the MV mark used to open as a giant orange "V" over the calendar.
for path in pages:
 for img in BeautifulSoup(path.read_text(),'html.parser').select('[data-stat-hover-img]'):
  src=urlsplit((img.get('src') or '').strip()).path
  if src and ('mv-orange.svg' in src or src.lower().endswith('.svg')):errors.append(f'{path.relative_to(ROOT)}: hover image must be a photograph, not {src}')
season_area=cal_s.select_one('.f1-highlight-collection-w[data-mouse-area="highlights"] > .f1-highlight-collection')
season_hover=season_area.select('[data-cal-item] [data-stat-hover-img]') if season_area else []
season_src=[urlsplit((img.get('src') or '').strip()).path for img in season_hover]
bound=[src for src in season_src if src]
expected_photo_rounds=SEASON['hover_photo_rounds']
if len(expected_photo_rounds)<21:
 errors.append(f'calendar: manifest must document at least 21 round photographs, got {len(expected_photo_rounds)}')
if len(set(bound))!=len(expected_photo_rounds) or len(bound)!=len(set(bound)) or any(not re.fullmatch(r'/max/calendar-2026/r\d\d-[a-z0-9-]+\.webp',src) for src in bound):
 errors.append(f'calendar: the 2026 table must bind exactly {len(expected_photo_rounds)} distinct /max/calendar-2026/ photographs, got {len(set(bound))}')
for row in season_area.select('[data-cal-item]') if season_area else []:
 num=row.select_one('[data-text-format="round"]').get_text(strip=True);img=row.select_one('[data-stat-hover-img]');src=urlsplit((img.get('src') or '').strip()).path if img else ''
 # Documented rounds show their own race photograph; rounds without a verified photograph and the cancelled round keep an empty hover slot.
 if num.isdigit() and int(num) in expected_photo_rounds:
  if not src or not src.startswith(f'/max/calendar-2026/r{int(num):02d}-'):errors.append(f'calendar: round {num} must hover its own /max/calendar-2026/ photograph, got {src!r}')
 elif src:
  errors.append(f'calendar: round {num} without verified photo must not hover a photograph: {src}')
 elif img is not None and 'w-dyn-bind-empty' not in (img.get('class') or []):
  errors.append(f'calendar: round {num} empty hover image must keep the w-dyn-bind-empty marker')
for img,src in zip(season_hover,season_src):
 if src and 'w-dyn-bind-empty' in (img.get('class') or []):errors.append(f'calendar: 2026 round photograph {src} must not keep the w-dyn-bind-empty marker')
 if src and not img.get('alt','').strip():errors.append(f'calendar: 2026 round photograph {src} has no alt text')
 if src and not (ROOT/src.lstrip('/')).is_file():errors.append(f'missing asset: {src.lstrip("/")}')
season_card=season_area.select_one('[data-mouse-track] img.is-highlight-mouse') if season_area else None
if season_card and not urlsplit((season_card.get('src') or '').strip()).path.startswith('/max/calendar-2026/'):errors.append('calendar: hover card default image must be a 2026 round photograph')
# A round with a result is a results-table row: the schedule list only holds rounds still to run, as on the reference site.
for row in cal_s.select('[data-cal-item].is-previous'):
 if (row.select_one('[data-text-format="round"]').get_text(strip=True)).isdigit() and season_area not in row.parents:
  errors.append('calendar: a completed round is still listed in the schedule instead of the results table')
schedule_area=cal_s.select_one('.f1-highlight-collection-w[data-mouse-area="schedule"] > .f1-highlight-collection')
if schedule_area and any('is-schedule' not in (row.get('class') or []) for row in schedule_area.select('[data-cal-item]')):errors.append('calendar: the schedule list must only hold rounds still to run')
for row in cal_s.select('[data-cal-item].is-previous'):
 cells=row.select(':scope > .f1-highlight-grid-item');labels=cells[2].select('.text-on-t-stat-label-major') if len(cells)>2 else []
 if len(labels)!=2 or not re.fullmatch(r'\d{1,2} [A-Z][a-z]{2}',labels[0].get_text(strip=True)) or not re.fullmatch(r'\d{2}',labels[1].get_text(strip=True)):
  errors.append(f'calendar: completed row {row.get_text(" ",strip=True)[:40]} lost its typed day and year cells')
for row in cal_s.select('[data-cal-item]'):
 if 'Saudi Arabia' in row.get_text(' ',strip=True):
  for img in row.select('[data-stat-hover-img]'):
   if (img.get('src') or '').strip() or 'w-dyn-bind-empty' not in (img.get('class') or []):errors.append('calendar: the cancelled Saudi Arabian GP row must keep an empty hover image')
archive=cal_s.select_one('.calendar-dropdown-list')
if archive:
 if archive.parent.get('data-mouse-area'):errors.append('calendar: the 2015–2025 archive must not be a hover area')
 if any((img.get('src') or '').strip() for img in archive.select('[data-stat-hover-img]')):errors.append('calendar: archive rows must not carry hover photographs')
if 'mvHoverImage=img' not in (ROOT/'engine.js').read_text():errors.append('engine.js: hover card empty-image guard is missing')
# Verify assets.html uses unified MV33 Orange loader.
if 'background:#ef6b19' not in (ROOT/'assets.html').read_text():
 errors.append('assets.html: loader background must be MV33 Orange #ef6b19')
# Verify social callout cards and footer cutout use derived WebP renditions, non-black backdrop, and non-cloning q8/M_.
social_imgs=home_s.select('.is-social-card')
if len(social_imgs)!=7:
 errors.append(f'index.html: expected 7 .is-social-card images, got {len(social_imgs)}')
for img in social_imgs:
 src=urlsplit((img.get('src') or '').strip()).path
 if not re.fullmatch(r'/max/web/photo-\d+\.webp',src):
  errors.append(f'index.html: social card must use /max/web/photo-*.webp, got {img.get("src","")}')
 else:
  f=ROOT/src.lstrip('/')
  if not f.is_file():errors.append(f'missing social WebP: {src}')
  elif f.stat().st_size>=120*1024:errors.append(f'index.html: social WebP too large ({f.stat().st_size} bytes): {src}')
 if img.get('decoding')!='async':errors.append(f'index.html: social card missing decoding="async": {src}')
 if not (str(img.get('width','')).isdigit() and str(img.get('height','')).isdigit()):
  errors.append(f'index.html: social card missing numeric width/height: {src}')
footer_img=home_s.select_one('.footer-bg-img')
footer_src=urlsplit((footer_img.get('src') or '').strip()).path if footer_img else None
if not footer_img or footer_src!='/max/web/footer-max-worn-2024.webp':
 errors.append(f'index.html: .footer-bg-img must use /max/web/footer-max-worn-2024.webp, got {footer_img.get("src") if footer_img else None}')
elif (ROOT/'max/web/footer-max-worn-2024.webp').stat().st_size>=250*1024:
 errors.append('index.html: /max/web/footer-max-worn-2024.webp must be < 250 KB')
if 'A.cleanup?.(),TA.getAll().forEach' not in engine_text:
 errors.append('engine.js: q8() must call A.cleanup?.() without cloning [data-social-callout="wrap"]')
if 'let Z=A.cloneNode(!0);A.parentNode.replaceChild(Z,A)' in engine_text:
 errors.append('engine.js: q8() still clones [data-social-callout="wrap"]')
if '.callout-socials-card-w [data-video-stream]{background-color:#dfe6f0}' not in (ROOT/'mv33.css').read_text():
 errors.append('mv33.css: missing non-black .callout-socials-card-w [data-video-stream] backdrop rule')
mv33_js=(ROOT/'mv33.js').read_text()
for tok in ('section.is-callout-socials','mv33:intro-reveal'):
 if tok not in mv33_js:errors.append(f'mv33.js: missing {tok}')
# Verify homepage horizontal editorial gallery uses the 10 Retina-crisp plates under /max/home-gallery/ and distinct curated captions.
from PIL import Image as _PILImage
horiz_imgs=home_s.select('.is-horizontal-scroll')
expected_captions=['Spielberg, 2026','Las Vegas, 2025','Las Vegas, 2024','Monza, 2025','Abu Dhabi, 2023','Las Vegas, 2026','Nürburgring, 2026','Barcelona, 2016','Qatar, 2025','São Paulo, 2016']
if len(horiz_imgs)!=10:
 errors.append(f'index.html: expected 10 .is-horizontal-scroll images, got {len(horiz_imgs)}')
else:
 for idx,img in enumerate(horiz_imgs):
  expected_src=f'/max/home-gallery/slot-{idx:02d}.webp'
  actual_path=urlsplit((img.get('src') or '').strip()).path
  if actual_path!=expected_src:
   errors.append(f'index.html: horizontal slot {idx} must use {expected_src}, got {img.get("src")}')
  f=ROOT/expected_src.lstrip('/')
  if not f.is_file():
   errors.append(f'missing horizontal plate: {expected_src}')
  else:
   if f.stat().st_size>=400*1024:
    errors.append(f'index.html: horizontal plate too large ({f.stat().st_size} bytes): {expected_src}')
   with _PILImage.open(f) as _im:
    if _im.width<900:errors.append(f'index.html: horizontal plate {expected_src} width < 900 ({_im.width})')
    if idx in (2,7) and (_im.width<1500 or _im.height<1400):
     errors.append(f'index.html: giant hero plate {expected_src} must be >=1500x1400, got {_im.size}')
  tile=img.find_parent(class_='horizontal-item-w') or img.parent.parent
  eyebrow=tile.select_one('.text-eyebrow') if tile else None
  cap_txt=eyebrow.get_text(strip=True) if eyebrow else ''
  if cap_txt!=expected_captions[idx]:
   errors.append(f'index.html: horizontal slot {idx} caption expected {expected_captions[idx]!r}, got {cap_txt!r}')
if errors:raise SystemExit('\n'.join(errors))
print(f'Validated {len(pages)} HTML pages: unified 2015-{SEASON["year"]} stats ({SEASON["career"]["podiums"]}/{SEASON["career"]["wins"]}/{SEASON["career"]["poles"]}/{SEASON["career"]["titles"]}/{SEASON["career"]["fastest_laps"]}), Standing {SEASON["standing"]["ordinal"]} ({SEASON["standing"]["points"]} pts), {expected_home_track}, standalone 3D helmet pages (zero engine.js), Ford Racing 2026, zero Lando/store residue, and all route hooks passed.')
