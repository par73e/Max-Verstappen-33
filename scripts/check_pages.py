"""Check the complete static route graph, parity invariants, factual consistency, and zero-commerce rules."""
import json
from pathlib import Path
from urllib.parse import urlsplit,unquote
from bs4 import BeautifulSoup
BASE=Path(__file__).resolve().parents[1]
ROOT=BASE/'public'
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
 s=BeautifulSoup(path.read_text(),'html.parser')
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
if not home_s.select_one('.home-hero-next-race-w canvas[data-rive-input-track="lusail"]'):errors.append('index.html: hero Next Race track must be lusail (Qatar GP)')
if not home_s.select_one('img[src="/max/brands/ford-racing-dark.svg"]'):errors.append('index.html: missing 2026 Ford Racing brand mark')
if 'color:#ef6b19!important' not in (ROOT/'pages.css').read_text():errors.append('pages.css: missing orange PODIUMS rule')
for req_asset in ['max/materials/source-fit/season-2023-roughness.webp','max/materials/source-fit/season-2023-metallic.webp','max/materials/source-fit/zandvoort-2024-helmet.webp','max/brands/ford-racing-dark.svg','max/brands/ford-racing-light.svg','max/flag-malaysia.svg']:
 if not (ROOT/req_asset).exists():errors.append(f'missing asset: {req_asset}')
if '1:2 and 1:5 scale replicas' in (ROOT/'on-track/index.html').read_text():
 errors.append('on-track: leftover store replica copy')
# Verify On Track unified 2015–2026 stats (140 podiums, 75 wins, 51 poles, 4 titles, 38 FLs), Standing 2nd, and zero First Competed 2019.
ot_raw=(ROOT/'on-track/index.html').read_text()
ot_s=BeautifulSoup(ot_raw,'html.parser')
podium_txt=ot_s.select_one('[data-podium="wrap"]').get_text(' ',strip=True) if ot_s.select_one('[data-podium="wrap"]') else ''
if '140' not in podium_txt:errors.append(f'on-track: expected 140 podiums, got {podium_txt[:40]}')
digits=[el.get_text(strip=True) for el in ot_s.select('[data-car-counter="digit"]')]
if digits!=['75','51','4','38']:errors.append(f'on-track: expected career digits [75,51,4,38], got {digits}')
sched_hdr=ot_s.select_one('.calendar-schedule-standings-w')
if sched_hdr and '2 nd' not in sched_hdr.get_text(' ',strip=True):errors.append(f'on-track: standing must be 2nd, got {sched_hdr.get_text(" ",strip=True)}')
tv_fc=ot_s.select_one('[data-cal-target="first-competed-date"]')
if tv_fc and tv_fc.get_text(strip=True)=='2019':errors.append('on-track: leftover Lando First Competed 2019')
for row in ot_s.select('.f1-highlight-grid.is-highlights'):
 cells=row.select('.f1-highlight-grid-item')
 if not cells[3].select_one('[data-text-format="position"]'):
  errors.append(f'on-track: lost [data-text-format="position"] on {cells[1].get_text(strip=True)}')
 if '+0.895s' in row.get_text():
  errors.append('on-track: leftover +0.895s gap text in Highlights')
# Verify Calendar: Saudi cancelled (no 3rd NS), Las Vegas completed (1st), upcoming Qatar/Abu Dhabi retain km, countdown 29/11/2026.
cal_raw=(ROOT/'calendar/index.html').read_text()
cal_s=BeautifulSoup(cal_raw,'html.parser')
if '29/11/2026 16:00' not in cal_raw:errors.append('calendar: countdown must target Qatar GP 29/11/2026 16:00')
for row in cal_s.select('[data-cal-item]'):
 txt=row.get_text(' ',strip=True)
 if 'Saudi Arabia' in txt and ('3rd' in txt or '1:14.398' in txt):
  errors.append(f'calendar: Saudi Arabia row still polluted with Canada R5 data: {txt[:120]}')
 if 'Saudi Arabia' in txt:
  pos_el=row.select_one('[data-text-format="position"]')
  if not pos_el or 'w-dyn-bind-empty' in (pos_el.get('class') or []) or pos_el.get_text(strip=True)!='Cancelled':
   errors.append('calendar: Saudi Arabia Cancelled cell missing or hidden by w-dyn-bind-empty')
 if 'Las Vegas' in txt and 'is-schedule' in (row.get('class') or []):
  errors.append('calendar: Las Vegas R21 should be completed (is-previous), not is-schedule')
 if 'is-schedule' in (row.get('class') or []):
  last=row.select('.f1-highlight-grid-item')[-1].get_text(' ',strip=True)
  if '—' in last or 'km' not in last.lower():
   errors.append(f'calendar: upcoming row corrupted: {last}')
# Verify assets.html uses unified MV33 Orange loader.
if 'background:#ef6b19' not in (ROOT/'assets.html').read_text():
 errors.append('assets.html: loader background must be MV33 Orange #ef6b19')
if errors:raise SystemExit('\n'.join(errors))
print(f'Validated {len(pages)} HTML pages: unified 2015-2026 stats (140/75/51/4/38), Standing 2nd, Qatar R22 next race, Ford Racing 2026, zero Lando/store residue, and all route hooks passed.')
