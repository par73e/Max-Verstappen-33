"""Adapt retained page DOMs; keep source hooks for the original page controllers."""
import copy, hashlib, html, json, re, urllib.parse, urllib.request
from pathlib import Path
from datetime import date
from bs4 import BeautifulSoup, NavigableString, Comment
from PIL import Image
from theme import theme_colors
ROOT=Path(__file__).resolve().parents[1];PUBLIC=ROOT/'public'
assets=json.loads((ROOT/'max-assets.json').read_text());bio=json.loads((ROOT/'content/max.json').read_text())
home=BeautifulSoup((PUBLIC/'index.html').read_text(),'html.parser')
photos=assets['photos'];sources=json.loads((ROOT/'reference/pages/resources.json').read_text()) if (ROOT/'reference/pages/resources.json').exists() else {}

def clean_markup(markup):return '\n'.join(line.expandtabs(2).rstrip() for line in markup.splitlines())+'\n'
def fragment(markup):return BeautifulSoup(markup,'html.parser')
def sethtml(el,markup):
 if el:el.clear();el.append(fragment(markup))
def text(el,value):
 if el:el.clear();el.append(str(value))
def ordinal(n):return str(n)+('th' if 10<int(n)%100<14 else {1:'st',2:'nd',3:'rd'}.get(int(n)%10,'th'))
def results(year):
 path=ROOT/f'content/results-{year}.json'
 return json.loads(path.read_text())['MRData']['RaceTable']['Races'] if path.exists() else []
def local(url):
 if 'plugins/Basic/assets/placeholder' in url:return '/max/mv-orange.svg'
 if not url.startswith(('https://cdn.prod.website-files.com/','https://d3e54v103j8qbb.cloudfront.net/')):return url
 name=urllib.parse.unquote(urllib.parse.urlparse(url).path.rsplit('/',1)[-1]);p=PUBLIC/'reference'/name
 if not p.exists():
  try:p.write_bytes(urllib.request.urlopen(url,timeout=20).read());sources[str(p.relative_to(ROOT))]=url
  except Exception as e:print('Missing reference resource',url,e);return url
 if name.endswith('.svg'):
  themed=PUBLIC/'theme-vectors'/name;themed.parent.mkdir(exist_ok=True);themed.write_text(theme_colors(p.read_text()));return '/theme-vectors/'+urllib.parse.quote(name)
 return '/reference/'+urllib.parse.quote(name)

def upsert_manifest(records):
 """Add or replace asset ledger records by path; rewrite the ledger only when something changed."""
 path=ROOT/'assets-manifest.json';text=path.read_text()
 kept=[r for r in json.loads(text) if r.get('path') not in {n['path'] for n in records}]
 written=json.dumps(kept+records,ensure_ascii=False,indent=2)+'\n'
 if written!=text:path.write_text(written)

CALENDAR_2026_SOURCE=ROOT/'assets/source/calendar-2026'
CALENDAR_2026_DIR=PUBLIC/'max/calendar-2026'
CALENDAR_2026_WIDTH=640
def calendar_2026_photos():
 """Light WebP copies of the 2026 round photographs for the /calendar/ hover card, keyed by round number.
 The originals (assets/source/calendar-2026) stay out of the site; each copy is resized only, never retouched."""
 index=CALENDAR_2026_SOURCE/'manifest.json'
 if not index.exists():return {}
 CALENDAR_2026_DIR.mkdir(parents=True,exist_ok=True)
 photos={};records=[]
 for item in json.loads(index.read_text()):
  src=ROOT/item['file'];out=CALENDAR_2026_DIR/f"r{int(item['round']):02d}-{item['slug']}.webp"
  if hashlib.sha256(src.read_bytes()).hexdigest()!=item['sha256']:raise SystemExit(f'calendar source does not match its recorded sha256: {src}')
  if not out.exists() or out.stat().st_mtime<src.stat().st_mtime:
   with Image.open(src) as im:
    im=im.convert('RGB').resize((CALENDAR_2026_WIDTH,round(im.height*CALENDAR_2026_WIDTH/im.width)),Image.LANCZOS)
    im.save(out,'WEBP',quality=82,method=6)
  data=out.read_bytes()
  photos[int(item['round'])]={'path':'/'+str(out.relative_to(PUBLIC)),'raceName':item['raceName']}
  records.append({'path':str(out.relative_to(ROOT)),'url':item['url'],'source':item['sourcePage'],'role':'max-calendar-2026-hover',
                  'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'status':'derived',
                  'method':f"WebP {CALENDAR_2026_WIDTH} px wide, quality 82, from the {item['width']}x{item['height']} photograph; resized only, no retouching."})
 upsert_manifest(records)
 return photos

def hover_image(row,src='',alt=''):
 """The hidden per-row photograph the engine copies into the hover card. A row without one keeps Webflow's 'no image'
 marker (w-dyn-bind-empty) and has no src attribute at all: an empty src="" makes the browser request the page's own
 URL again and logs an error (the calendar's console errors), and the engine never pops a card for that row."""
 img=row.select_one('[data-stat-hover-img]')
 if img is None:
  if not src:return None
  row.insert(0,fragment(f'<div class="display-none"><img class="f1-highlight-img-item" data-stat-hover-img="" loading="lazy" src="{html.escape(src,quote=True)}" alt="{html.escape(alt,quote=True)}"></div>'))
  img=row.select_one('[data-stat-hover-img]')
 img['src']=src;img['alt']=alt;img.attrs.pop('srcset',None);img.attrs.pop('sizes',None)
 if not src:img.attrs.pop('src',None)
 classes=[c for c in (img.get('class') or []) if c!='w-dyn-bind-empty']
 if not src:classes.append('w-dyn-bind-empty')
 if classes:img['class']=classes
 else:del img['class']
 return img

def promote_completed_rounds(view,completed):
 """A round belongs to the results table once its result is in the snapshot. On the reference site the schedule list
 only holds rounds still to run, so a completed round found there is rendered again from a results row (round badge,
 day and year cells, result cells, photograph hover) with its circuit and session data carried over, and the schedule
 copy is dropped. Re-labelling it in place is not enough: a schedule row has a date range instead of a date, no
 photograph, and hovers the circuit visualiser."""
 season=next(iter(view.select('.f1-highlight-collection-w[data-mouse-area="highlights"] > .f1-highlight-collection')),None)
 schedule=next(iter(view.select('.f1-highlight-collection-w[data-mouse-area="schedule"] > .f1-highlight-collection')),None)
 model=season.select_one('[data-cal-item].is-previous') if season is not None else None
 if model is None or schedule is None:return
 for old in list(schedule.select('[data-cal-item]')):
  rnd=old.select_one('[data-text-format="round"]');rnd_val=rnd.get_text(strip=True) if rnd else ''
  if rnd_val not in completed:continue
  row=copy.deepcopy(model)
  carried={};slots={}
  for el in old.select('[data-cal-list]'):carried.setdefault(el['data-cal-list'],[]).append(el)
  for el in row.select('[data-cal-list]'):slots.setdefault(el['data-cal-list'],[]).append(el)
  for key,els in slots.items():
   for el,prev in zip(els,carried.get(key,[])):
    if el.name=='img':el['src']=prev.get('src','');el['alt']=prev.get('alt','')
    elif not key.endswith(('-result','-pos')):text(el,prev.get_text(strip=True))
   # Results are bound from the snapshot below, so a completed round no longer carries the 'no result yet' marker.
   if key.endswith(('-result','-pos')):
    for el in els:
     kept=[c for c in (el.get('class') or []) if c!='w-dyn-bind-empty']
     if kept:el['class']=kept
     else:del el['class']
  cells=row.select(':scope > .f1-highlight-grid-item');old_cells=old.select(':scope > .f1-highlight-grid-item')
  text(row.select_one('[data-text-format="round"]'),rnd_val)
  text(cells[1].select_one('.text-on-t-stat-label-major'),old_cells[1].select_one('.text-on-t-stat-label-major').get_text(strip=True))
  day,month,year=re.match(r'(\d+)/(\d+)/(\d+)',old.select_one('[data-cal-list="date-actual"]').get_text(strip=True)).groups()
  when=date(int(year),int(month),int(day));labels=cells[2].select('.text-on-t-stat-label-major')
  text(labels[0],when.strftime('%-d %b'));text(labels[1],when.strftime('%y'))
  season.append(row);old.decompose()

BRAND_MARKS=[
 ('oracle-redbull','Oracle Red Bull Racing'),
 ('verstappen-racing','Verstappen.com Racing'),
 ('verstappen-sim','Verstappen Sim Racing'),
 ('team-redline','Team Redline'),
 ('tag-heuer','TAG Heuer'),
 ('mobil-1','Mobil 1'),
 ('heineken-00','Heineken 0.0'),
 ('ea-sports','EA Sports'),
 ('ford-racing','Ford Racing · Red Bull Powertrains'),
 ('mv-emblem','MV33'),
]
COUNTRY_FLAGS={
 'Qatar':'/reference/67e02c71cd46156653ca8316_ln4-flag-Qatar.svg',
 'Brazil':'/reference/67e02cca06a4f0bcad744855_ln4-flag-Brazil.png',
 'Spain':'/reference/697f188a0eb87a09cf3acc24_ln4-flag-Spain.svg',
 'Canada':'/reference/67e02cbb06a4f0bcad743e27_ln4-flag-Canada.svg',
 'Italy':'/reference/67e02c562400d3782e18c6c2_ln4-flag-Italy.svg',
 'China':'/reference/67e02b520e635e4ebfc71a15_ln4-flag-China.svg',
 'Japan':'/reference/67e02c6ac95ae0a662d65330_ln4-flag-Japan.svg',
 'Saudi Arabia':'/reference/67e02b60ed90c1081e0d27f9_ln4-flag-Saudi-Arabia.svg',
 'Bahrain':'/reference/67e02ce70be011b4a7c0bf13_ln4-flag-Bahrain.svg',
 'Malaysia':'/max/flag-malaysia.svg',
 'Netherlands':'/reference/67e02b692a635bdc4c50a03f_ln4-flag-Netherlands.svg',
 'USA':'/reference/67e02b48c95ae0a662d55700_ln4-flag-USA.svg',
 'United States':'/reference/67e02b48c95ae0a662d55700_ln4-flag-USA.svg',
 'UK':'/reference/67e02c5d68e84cb0b53857b1_ln4-flag-UK.svg',
 'Monaco':'/reference/67e02b595cbde22c4828fc37_ln4-flag-Monaco.svg',
 'Austria':'/reference/67e02cf25e4717ddaccf0e80_ln4-flag-Austria.svg',
 'Hungary':'/reference/67e02c63ce2c79cb6d5ad322_ln4-flag-Hungary.svg',
 'Belgium':'/reference/67e02cd86e1c07f5f092911e_ln4-flag-Belgium.svg',
 'Azerbaijan':'/reference/67e02cdf22140410bbc1aa85_ln4-flag-Azerbaijan.svg',
 'Singapore':'/reference/67e02b32b0a9560a829bf11c_ln4-flag-Singapore.svg',
 'Mexico':'/reference/67e02b8f0b8b4f570a2af153_ln4-flag-Mexico.png',
 'UAE':'/reference/67e02cf7aefc55f749a2647d_ln4-flag-Abu-Dabi.svg',
 'Australia':'/reference/67e02ca7bc20675ff4b811f7_ln4-flag-Australia.svg',
 'France':'/reference/67e6ba2ea2924e3173662010_ln4-flag-France.svg',
 'Germany':'/reference/67e6ba6eb45dca47f14ebea1_ln4-flag-Germany.svg',
 'Russia':'/reference/67e6ba8d77ecd2e914dac030_ln4-flag-Russia.svg',
 'Turkey':'/reference/67e6bacbd3510907fa63fb78_ln4-flag-Turkey.svg',
 'Portugal':'/reference/67e6bc6acc224de525ef7782_ln4-flag-Portugal.png',
}
MAX_FIRST_COMPETED={
 'melbourne':'2015','shanghai':'2015','suzuka':'2015','jeddah':'2021',
 'miami':'2022','montreal':'2015','monaco':'2015','barcelona':'2015',
 'speilberg':'2015','spielberg':'2015','silverstone':'2015',
 'spa-francorchamps':'2015','mogyorod':'2015','zandvoort':'2021',
 'monza':'2015','madrid':'2026','madring':'2026','baku':'2016',
 'sakhir':'2015','sepang':'2015','singapore':'2015','austin':'2015',
 'mexico-city':'2015','sao-paulo':'2015','las-vegas':'2023',
 'lusail':'2021','yas-marina':'2015',
}
OFF_TRACK_POOL=[
 '/max/curated/off-kart-00.jpg','/max/curated/off-casual-00.jpg','/max/curated/celebration-lv-01.jpg',
 '/max/curated/off-kart-01.jpg','/max/curated/off-casual-01.jpg','/max/curated/celebration-lv-02.jpg',
 '/max/curated/off-kart-02.jpg','/max/curated/celebration-us-01.jpg','/max/curated/off-casual-02.jpg',
 '/max/curated/off-kart-03.jpg','/max/curated/celebration-br-01.jpg','/max/curated/off-kart-04.jpg',
 '/max/curated/celebration-lv-04.jpg','/max/curated/off-kart-05.jpg','/max/curated/celebration-us-02.jpg',
 '/max/curated/celebration-br-02.jpg',
]
PARTNERSHIPS_POOL=[
 '/max/curated/gt3-00.jpg','/max/curated/sim-00.jpg','/max/curated/gt3-01.jpg',
 '/max/curated/sim-01.jpg','/max/curated/gt3-02.jpg','/max/curated/sim-02.jpg',
 '/max/curated/gt3-03.jpg','/max/curated/sim-03.jpg','/max/curated/gt3-04.jpg',
 '/max/curated/gt3-05.jpg','/max/banner-10.jpg','/max/max-rb20-launch-3840.webp',
 '/max/curated/off-kart-00.jpg','/max/curated/celebration-lv-01.jpg',
]
ROUTE_META={
 'on-track':('On Track — Max Verstappen · MV33','Max Verstappen Formula 1 career statistics (2015–2026): 4 World Titles, 75 Wins, 140 Podiums, 51 Pole Positions, and 2026 season highlights.'),
 'off-track':('Off Track — Max Verstappen · MV33','Away from the Formula 1 paddock: Max Verstappen in karting, GT3 endurance, sim racing, and trackside life with the Orange Army.'),
 'calendar':('Calendar — Max Verstappen · MV33','2026 Formula 1 race calendar, circuit visualiser, live countdown to Qatar GP, and Max Verstappen’s 2015–2026 race archive.'),
 'partnerships':('Racing Worlds — Max Verstappen · MV33','Explore Max Verstappen’s racing worlds: Oracle Red Bull Racing with Ford Powertrains, Verstappen.com Racing GT3, and Verstappen Sim Racing.'),
 'helmets':('Helmet Archive — Max Verstappen · MV33','Twelve iconic Max Verstappen helmet designs from 2015 to 2026, including interactive 3D reconstructions and multi-angle photography.'),
 'legal/privacy-policy':('Privacy — Max Verstappen · MV33','Privacy note for MV33, an independent non-commercial Max Verstappen fan frontend study.'),
 'legal/terms-conditions':('About & Credits — Max Verstappen · MV33','About MV33, source credits, photography attribution, and open asset library for this non-commercial Max Verstappen frontend study.'),
 '404':('404 — Veered Off Track — Max Verstappen · MV33','Page not found — return to MV33 Max Verstappen showcase.'),
}

def adapt_view(view,photo_pool=None):
 # Footer, archive and social controls are shared, not independently approximated.
 for selector in ['.is-footer','.home-helmets','.is-callout-socials']:
  old=view.select_one(selector);shared=home.select_one(selector)
  if old and shared:old.replace_with(copy.deepcopy(shared))
 shared={img.get('src') for img in view.select('img[src^="/max/"]')}
 # Each narrative slot gets its own photograph; avoid the known alternate
 # exports of the same shot and images already present in shared sections.
 pool_list=list(photo_pool) if photo_pool else [p['path'] for i,p in enumerate(photos) if i not in [3,9,16,25] and p['path'] not in shared]
 pool_idx=0;brand_idx=0
 for i,img in enumerate(view.select('img')):
  src=img.get('src','');classes=' '.join(img.get('class',[]))
  if '/max/' in src:
   img.attrs.pop('srcset',None);img.attrs.pop('sizes',None);continue
  # A row photograph whose binding is empty has no hover image. It must never become a visible stand-in: the
  # engine copies this src into the hover card, and the MV mark used to open as a giant orange "V" over the calendar.
  if 'w-dyn-bind-empty' in classes:
   if img.has_attr('data-stat-hover-img'):
    img.attrs.pop('src',None);img['alt']='';img.attrs.pop('srcset',None);continue
   img['src']='/max/mv-orange.svg';img['alt']='';img.attrs.pop('srcset',None);continue
  if 'signature' in src.lower():img['src']='/max/signature-orange.svg';img['alt']='Max Verstappen signature'
  elif 'flag-UK' in src and 'hero' in str(img.parent.get('class')):img['src']='/max/netherlands.svg';img['alt']='Netherlands'
  elif any(k in src.lower() for k in ['logo-','ln4-ln4-collab']):
   slug,label=BRAND_MARKS[brand_idx%len(BRAND_MARKS)];brand_idx+=1
   img['src']=f'/max/brands/{slug}-dark.svg';img['alt']=label
  elif 'blobs_footer' in src:img['src']='/max/footer-pattern.svg'
  elif any(k in classes for k in ['off-t-hero-scroll','is-horizontal-scroll','is-visor-scroll','is-clip-fix','f1-highlight-img','is-otot-home-end','is-highlight-mouse']):
   img['src']=pool_list[pool_idx%len(pool_list)];pool_idx+=1;img['alt']='Max Verstappen · Racing archive'
  else:img['src']=local(src)
  img.attrs.pop('srcset',None);img.attrs.pop('sizes',None)
 for el in view.find_all():
  for attr in ['href','src','poster']:
   if el.has_attr(attr):el[attr]=local(el[attr])
  el.attrs.pop('data-stream-url',None)
 for node in list(view.find_all(string=True)):
  if isinstance(node,Comment) or node.parent.name in ['script','style']:continue
  value=str(node)
  for old,new in [
   ('Explore the exclusive collection of 1:2 and 1:5 scale replicas','Explore twelve iconic helmet designs from Max’s Formula 1 career'),
   ('takes on the 2025 Formula 1 season','takes on the 2026 Formula 1 season'),
   ('It doesn’t matter where you start, it’s how you progress from there.','Every lap is another chance to push the limit further.'),
   ("It doesn't matter where you start, it's how you progress from there.",'Every lap is another chance to push the limit further.'),
   ('follow lando.jpg','follow @maxverstappen1'),('FOLLOW LANDO.JPG','FOLLOW @MAXVERSTAPPEN1'),
   ('lando.jpg','@maxverstappen1'),('LANDO.JPG','@MAXVERSTAPPEN1'),
   ('LANDO NORRIS','MAX VERSTAPPEN'),('Lando Norris','Max Verstappen'),
   ('Lando’s','Max’s'),("Lando's",'Max’s'),('Lando','Max'),('lando','max'),
   ('last lap max','MAX VERSTAPPEN'),('mclaren','red bull'),('McLaren','Red Bull'),('MCLAREN','RED BULL'),
   ('since 2019','since 2016'),('26 y.o','29 y.o'),('Bristol, UK','Hasselt, Belgium'),
   ('Sāo Paulo','São Paulo'),('Speilberg','Spielberg')
  ]:value=value.replace(old,new)
  if value!=str(node):node.replace_with(NavigableString(value))
 for a in list(view.select('a[href]')):
  href=a['href']
  if any(x in href for x in ['landonorris.store','store.landonorris']):
   a['href']='/helmets/';
   for n in list(a.find_all(string=True)):
    if n.strip():n.replace_with('VIEW HELMETS')
  elif 'instagram.com' in href:a['href']='https://www.instagram.com/maxverstappen1/'
  elif 'youtube.com' in href:a['href']='https://www.youtube.com/@MaxVerstappen1'
  elif 'tiktok.com' in href:a['href']='https://www.facebook.com/MaxVerstappen';text(a,'Facebook')
  elif 'twitch.tv' in href:a['href']='https://twitter.com/Max33Verstappen';text(a,'X / Twitter')
  elif href.startswith('mailto:') or a.has_attr('data-signup-trigger'):a['href']='/legal/terms-conditions/';a.attrs.pop('data-mv-panel',None);a.attrs.pop('data-signup-trigger',None)
 for el in view.select('.on-t-hero-stats-ui-box2-col-2-svg'):sethtml(el,'<img src="/max/mv-orange.svg" alt="MV" style="width:100%;height:100%;object-fit:contain">')
 for el in view.select('.impact-text-w .text-impact-lg-mona'):sethtml(el,bio['copy']['statement'])
 for el in view.select('.text-eyebrow'):
  if 'red bull f1' in el.get_text().lower():text(el,'RED BULL RACING · SINCE 2016')
 # Populate Max's true first-competed year per circuit (never Lando's 2019).
 for row in view.select('[data-cal-item]'):
  cid_el=row.select_one('[data-cal-list="circuit-id"]')
  cid=cid_el.get_text(strip=True).lower() if cid_el else ''
  fc_el=row.select_one('[data-cal-list="first-competed-date"]')
  if fc_el:text(fc_el,MAX_FIRST_COMPETED.get(cid,'2015'))
 # Sync static Track Visualiser fallback card to Round 22 Qatar GP (Lusail) so zero Silverstone/2019 placeholder flashes.
 tv=view.select_one('[data-cal-track-wrap]')
 if tv:
  tv_defaults={
   'date-from-to-num':'27-29','date-from-to-month':'Nov',
   'circuit-lap-length':'5.419','first-competed-date':'2021',
   'circuit-distance':'308.883','circuit-lap-amount':'57',
   'circuit-name':'Lusail','prac1-date':'27 Nov','prac1-time':'13:30',
   'prac2-date':'27 Nov','prac2-time':'17:00','prac3-date':'28 Nov','prac3-time':'14:30',
   'qual-date':'28 Nov','qual-time':'18:00','race-date':'29 Nov','race-time':'16:00',
  }
  for key,val in tv_defaults.items():
   for el in tv.select(f'[data-cal-target="{key}"]'):text(el,val)
  for el in tv.select('.calendar-rich-text'):text(el,'Max first raced at Lusail in 2021 and returns for Round 22 of the 2026 Formula 1 season.')
 # Sync countdown sections to Next Race: Round 22 Qatar GP (29/11/2026 16:00).
 for cw in view.select('[data-countdown-wrap]'):
  for c in cw.select('canvas[data-rive-input-track]'):c['data-rive-input-track']='lusail'
  for node in list(cw.find_all(string=True)):
   if '22/11/2026' in str(node):node.replace_with('29/11/2026 16:00')
 for el in view.select('[data-cal-item] .calendar-rich-text'):text(el,'Explore this circuit and its place on the Formula 1 calendar.')
 for el in view.select('.horizontal-item-text'):
  if any(term in el.get_text() for term in ['Lego','Sawaya','replica','photography','green']):text(el,'Precision. Competition. A shared passion for racing, on the track and beyond.')
 for el in view.select('.horizontal-item-layout .text-eyebrow'):
  if re.search(r'20\d\d',el.get_text()):text(el,'MAX VERSTAPPEN · RACE ARCHIVE')
 return view

def render(route,view,source=None,out_path=None,custom_title=None,custom_desc=None):
 page=copy.deepcopy(home);page.select_one('[data-taxi-view]').replace_with(view)
 if source:
  page.html['data-wf-page']=source.html.get('data-wf-page','')
 page.html['data-wf-domain']='mv33.par73e.cn'
 meta_title,meta_desc=ROUTE_META.get(route,(custom_title or 'Helmet Edition — Max Verstappen · MV33',custom_desc or 'Max Verstappen · Oracle Red Bull Racing · Four-time F1 world champion, 2021–2024. 维斯塔潘主题非官方车迷网站。'))
 if custom_title:meta_title=custom_title
 if custom_desc:meta_desc=custom_desc
 page.title.string=meta_title
 for meta in page.select('meta[property],meta[name]'):
  key=meta.get('property',meta.get('name',''))
  if key in ['og:title','twitter:title']:meta['content']=meta_title
  elif key in ['description','og:description','twitter:description']:meta['content']=meta_desc
 SPA_MAP={'/on-track':'/on-track/','/off-track':'/off-track/','/calendar':'/calendar/','/partnerships':'/partnerships/','/helmets':'/helmets/','/legal/privacy-policy':'/legal/privacy-policy/','/legal/terms-conditions':'/legal/terms-conditions/'}
 is_standalone_page=route in ('helmets/season-2023','helmets/zandvoort-2024','404')
 for a in page.select('a[href]'):
  a.attrs.pop('data-mv-panel',None)
  if a.get('href')=='#about' and a.get_text(strip=True) in ['Privacy Policy','Terms']:a['href']='/legal/privacy-policy/' if 'Privacy' in a.get_text() else '/legal/terms-conditions/'
  elif a.get('href')=='#about':a['href']='/legal/terms-conditions/'
  if a.get('href','').rstrip('/')=='/off-track' and 'Racing Worlds' in a.get_text():a['href']='/partnerships/'
  if a.get('href') in SPA_MAP:a['href']=SPA_MAP[a['href']]
  if a.get('href')=='/partnerships/' and 'display-none' in (a.get('class') or []):
   a['class']=[c for c in a['class'] if c!='display-none']
  if is_standalone_page or any(ed in a.get('href','') for ed in ('/helmets/season-2023','/helmets/zandvoort-2024','/assets.html')):
   if a.get('href','').startswith('/'):a['data-taxi-ignore']=''
  if 'w--current' in a.get('class',[]):a['class'].remove('w--current')
  if a.get('href','').rstrip('/')=='/'+route.rstrip('/'):a['class']=a.get('class',[])+['w--current'];a['aria-current']='page'
  else:a.attrs.pop('aria-current',None)
 if not page.head.select_one('link[href^="/pages.css"]'):
  css=page.new_tag('link',rel='stylesheet',href='/pages.css?v='+hashlib.sha256((PUBLIC/'pages.css').read_bytes()).hexdigest()[:10]);page.head.append(css)
 page.body['data-mv-subpage']=route
 if route=='404':
  glw=page.select_one('.gl-wrap')
  if glw:
   for c in list(glw.select('canvas')):c.decompose()
   if 'not-found' not in (glw.get('class') or []):glw['class']=(glw.get('class') or [])+['not-found']
   glw['style']='touch-action: none;'
  nav=page.select_one('.nav')
  if nav:nav['data-nav-theme']='light'
 path=out_path if out_path else PUBLIC/route/'index.html'
 path.parent.mkdir(parents=True,exist_ok=True);path.write_text(clean_markup(theme_colors(str(page))))

standing_2026=json.loads((ROOT/'content/standings-2026.json').read_text())['MRData']['StandingsTable']['StandingsLists'][0]['DriverStandings'][0]

for route in ['on-track','off-track','calendar']:
 source=BeautifulSoup((ROOT/'reference/pages'/f'{route}.html').read_text(),'html.parser')
 pool=OFF_TRACK_POOL if route=='off-track' else None
 view=adapt_view(copy.deepcopy(source.select_one('[data-taxi-view]')),photo_pool=pool)
 if route=='on-track':
  sethtml(view.select_one('.on-t-hero-stats-para-w h2'),'From a Formula 1 debut in 2015 to four consecutive world titles. Max Verstappen keeps <span class="text-body-lg-brier c-lime">chasing the limit</span>.')
  # Unified 2015–2026 career totals through Round 21 (2026 Las Vegas GP, 2026-11-25).
  rs=[r for y in range(2015,2027) for r in results(y)]
  podiums=sum(int(r['Results'][0]['position'])<=3 for r in rs)
  wins=sum(r['Results'][0]['position']=='1' for r in rs)
  poles=sum(r['Results'][0].get('grid')=='1' for r in rs)
  fls=sum(r['Results'][0].get('FastestLap',{}).get('rank')=='1' for r in rs)
  wrap=view.select_one('[data-podium="wrap"]');first=wrap.select_one('.w-dyn-item') if wrap else None
  if first:
   for n in first.find_all(string=re.compile(r'^\d+$')):n.replace_with(str(podiums))
  stats=view.select('.f1-car-stats-item')
  if len(stats)>1:text(stats[1].select_one('h3'),'POLE POSITIONS')
  if len(stats)>2:text(stats[2].select('h3')[0],'world titles')
  values=[wins,poles,4,0,fls]
  for el,value in zip(view.select('[data-car-counter="digit"]'),values):text(el,value)
  if len(stats)>2:
   for el in stats[2].select('.f1-car-stat-label-w'):el.decompose()
  sethtml(view.select_one('.on-t-career'),'F1 CAREER<br><span class="text-title-lg-brier c-grey-on-track">2015–2026</span>')
  # Sync Hero Previous (R21 Las Vegas 1st) & Next (R22 Qatar 27-29 Nov).
  prev_sec=view.select_one('.on-t-hero-stats-ui-sec')
  if prev_sec:
   for c in prev_sec.select('canvas[data-rive-input-track]'):c['data-rive-input-track']='las-vegas'
   for node in list(prev_sec.find_all(string=True)):
    if str(node).strip()=='Brazil':node.replace_with('Las Vegas')
   for el in prev_sec.select('.on-t-hero-stats-ui-sec1-row.is-2 [data-text-format="position"]'):
    text(el,ordinal(results(2026)[-1]['Results'][0]['position']))
  next_box=view.select_one('.on-t-hero-stats-ui-box1-w')
  if next_box:
   for node in list(next_box.find_all(string=True)):
    s=str(node).strip()
    if s=='21':node.replace_with('22')
    elif s=='Las Vegas':node.replace_with('Qatar')
    elif s=='19-21':node.replace_with('27-29')
   for img in next_box.select('.flag-w img'):
    img['src']=COUNTRY_FLAGS['Qatar'];img['alt']='Qatar'
   for c in next_box.select('canvas[data-rive-input-track]'):c['data-rive-input-track']='lusail'
  # Fix P0-1: Sync On Track upcoming schedule Standing (2nd, never Lando's 6th) and Round (22).
  sched_hdr=view.select_one('.calendar-schedule-standings-w')
  if sched_hdr:
   nums=sched_hdr.select('.text-on-t-stat-label-major')
   if len(nums)>=1:
    text(nums[0],standing_2026['position'])
    suffix=nums[0].find_parent(class_='f1-highlight-grid-item-text-layout')
    if suffix:
     for el in suffix.select('.text-on-t-stat-label-sm'):text(el,ordinal(standing_2026['position'])[len(standing_2026['position']):])
   if len(nums)>=2:
    text(nums[1],'22')
  # Remove completed Round 21 (Las Vegas) from upcoming schedule list on On Track.
  for row in list(view.select('[data-cal-item].is-schedule')):
   rnd=row.select_one('[data-text-format="round"]')
   if rnd and rnd.get_text(strip=True)=='21':row.decompose()
  # Full 2015–2026 season standings & podiums table.
  years=view.select_one('.f1-car-stat-past-v2-grid-w');template=copy.deepcopy(years.select_one('[data-stat-item]'));years.clear()
  standings={2026:2,2025:2,2024:1,2023:1,2022:1,2021:1,2020:3,2019:3,2018:4,2017:6,2016:5,2015:12}
  for year in range(2026,2014,-1):
   row=copy.deepcopy(template);cells=row.select('.f1-car-stat-past-v2-grid-inner');text(cells[0],year);text(cells[1],ordinal(standings[year]));text(cells[2],sum(int(r['Results'][0]['position'])<=3 for r in results(year)));years.append(row)
  for el in view.select('.title-para-w p'):
   if 'seven seasons' in el.get_text():text(el,'A selection of Max’s most recent Formula 1 victories. Career totals and season results cover 2015–2026 (through Round 21, Las Vegas).')
  # Latest 7 victories across 2026 & 2025 with clean cells (no hidden +0.895s / stray "- s" residue).
  recent_wins=[r for y in (2026,2025) for r in reversed(results(y)) if r['Results'][0]['position']=='1']
  for row,r in zip(view.select('.f1-highlight-grid.is-highlights'),recent_wins):
   cells=row.select('.f1-highlight-grid-item')
   if len(cells)>=5:
    country=r['Circuit']['Location']['country']
    display_name={'USA':'Las Vegas' if 'Las Vegas' in r['raceName'] else 'USA','UAE':'Abu Dhabi','Malaysia':'Malaysia'}.get(country,country)
    text(cells[1].select_one('.text-on-t-stat-label-major'),display_name)
    flag_img=cells[1].select_one('.flag-w img')
    if flag_img and country in COUNTRY_FLAGS:
     flag_img['src']=COUNTRY_FLAGS[country];flag_img['alt']=country
     flag_img.attrs.pop('srcset',None);flag_img.attrs.pop('sizes',None)
    dt=date.fromisoformat(r['date'])
    date_els=cells[2].select('.text-on-t-stat-label-major')
    if len(date_els)>=2:
     text(date_els[0],dt.strftime('%-d %b'));text(date_els[1],dt.strftime('%y'))
    elif date_els:
     text(date_els[0],dt.strftime('%-d %b %y'))
    else:
     text(cells[2],dt.strftime('%-d %b %y'))
    pos_el=cells[3].select_one('[data-text-format="position"]')
    if pos_el:text(pos_el,'1st')
    else:text(cells[3],'1st')
    # Strip hidden gap / stray "- s" nodes from Highlights time column.
    for inv in list(cells[4].select('.w-condition-invisible')):inv.decompose()
    time_el=cells[4].select_one('.text-on-t-stat-label-reg')
    if time_el:text(time_el,r['Results'][0].get('Time',{}).get('time','—'))
    else:text(cells[4],r['Results'][0].get('Time',{}).get('time','—'))
    for extra in list(cells[4].select('.text-descriptor')):extra.decompose()
  for el in view.select('.horizontal-item-text'):text(el,'Four consecutive titles. One racing instinct.')
  for el in view.select('.horizontal-item-img-text'):text(el,'MAX VERSTAPPEN · RACE ARCHIVE')
  junior=[('FIA Formula 3 European Championship · 3rd','2014'),('Zandvoort Masters · Winner','2014'),('CIK-FIA World KZ Championship · Winner','2013'),('European KF & KZ Championships · Winner','2013')]
  for i,el in enumerate(view.select('.pre-f1-car-stats-item')):
   if i>=len(junior):el.decompose();continue
   text(el.select_one('.pre-f1-car-stats-text-w'),junior[i][0]);text(el.select_one('.text-eyebrow'),junior[i][1])
  for el in view.select('h2 span'):
   if el.get_text()=='2007-2019':text(el,'2005–2014')
 elif route=='off-track':
  sethtml(view.select_one('.on-t-hero-stats-para-w h2'),'Away from the Formula 1 paddock, the racing never stops. A world of <span class="text-body-lg-brier c-green-off-white-2">karting, GT &amp; sim racing</span>.')
  sethtml(view.select_one('.off-t-hero-sub-para-mw p'),bio['copy']['offTrack']['en'])
  titles=['KARTING ROOTS','TRACKSIDE LIFE','VERSTAPPEN RACING','THE ORANGE ARMY']
  descriptions=['Where the instinct started — back in the seat with the next generation.','Between race weekends, staying sharp and grounded away from the spotlight.','One racing world, from Formula 1 to GT3 and endurance circuits.','A shared passion for racing, at home in Zandvoort and around the world.']
  quotes=[
   'Everything starts with pure racing — karting taught the instinct that still drives every lap.',
   'Quiet hours away from the grid keep the focus sharp when the visor comes down.',
   'Precision. Competition. A shared passion for racing, on the track and beyond.',
   'From Zandvoort to every grandstand in orange — racing hits harder with the fans behind you.',
  ]
  for i,h in enumerate(view.select('h3.text-title-reg-brier')):
   text(h,titles[i%4])
   caption=h.find_parent(class_='off-t-horiz-title-w')
   if caption:text(caption.select_one('.text-eyebrow'),descriptions[i%4])
  for i,q in enumerate(view.select('.horizontal-item-text')):
   text(q,quotes[i%len(quotes)])
 elif route=='calendar':
  # Bind the 2026-11-25 Max snapshot (through Round 21 Las Vegas GP) to the reference hooks.
  current={r['round']:r for r in results(2026)}
  qualifying={r['round']:r['QualifyingResults'][0] for r in json.loads((ROOT/'content/qualifying-2026.json').read_text())['MRData']['RaceTable']['Races']}
  # Rounds with a result in the snapshot move from the schedule list to the results table (Round 21 Las Vegas GP).
  promote_completed_rounds(view,current)
  header=view.select_one('.is-on-t-calendar')
  if header:
   nums=header.select('.text-on-t-stat-label-major')
   if nums:
    text(nums[0],standing_2026['position'])
    suffix=nums[0].find_parent(class_='f1-highlight-grid-item-text-layout')
    if suffix:
     for el in suffix.select('.text-on-t-stat-label-sm'):text(el,ordinal(standing_2026['position'])[len(standing_2026['position']):])
   if len(nums)>=2:
    text(nums[1],'22')
  for row in view.select('[data-cal-item]'):
   rnd=row.select_one('[data-text-format="round"]')
   rnd_val=rnd.get_text(strip=True) if rnd else ''
   cid_el=row.select_one('[data-cal-list="circuit-id"]')
   cid=cid_el.get_text(strip=True).lower() if cid_el else ''
   # Fix P0-2: 2026 Saudi Arabian GP (Jeddah) was cancelled; never collide with Round 5 Canada!
   if cid=='jeddah' or 'Saudi Arabia' in row.get_text():
    if rnd:text(rnd,'—')
    pos=row.select_one('[data-text-format="position"]')
    if pos:
     pos['class']=[c for c in (pos.get('class') or []) if c!='w-dyn-bind-empty']
     text(pos,'Cancelled')
    for el in row.select('.f1-highlight-grid-item'):
     for n in list(el.find_all(string=re.compile(r'^\s*NS\s*$'))):n.replace_with('')
    for el in row.select('[data-cal-list]'):
     key=el['data-cal-list']
     if key.endswith(('-time-result','-time-pos')):text(el,'—')
    about=row.select_one('.calendar-rich-text')
    if about:text(about,'The 2026 Saudi Arabian Grand Prix was cancelled from the Formula 1 calendar.')
    cells=row.select('.f1-highlight-grid-item')
    if cells:
     reg=cells[-1].select_one('.text-on-t-stat-label-reg')
     unit=cells[-1].select_one('.text-descriptor')
     if reg:text(reg,'—')
     if unit:unit['class']=unit.get('class',[])+['w-condition-invisible']
    for el in row.select('.f1-highlight-trophy-w'):el['class']=el.get('class',[])+['w-condition-invisible']
    continue
   # Fix P1-4: 2026 Bahrain GP was relocated to Malaysia's Sepang International Circuit (4 Oct 2026).
   if cid=='sakhir':
    about=row.select_one('.calendar-rich-text')
    if about:text(about,'The 2026 Bahrain Grand Prix was relocated to Malaysia’s Sepang International Circuit (4 Oct 2026), where Max took pole position, victory and the fastest lap.')
   race=current.get(rnd_val)
   res=race['Results'][0] if race else {}
   qual=qualifying.get(rnd_val,{})
   # Completed rounds sit in the results table (promote_completed_rounds) and show their result and fastest lap.
   is_prev='is-previous' in (row.get('class') or [])
   pos=row.select_one('[data-text-format="position"]')
   if pos:text(pos,ordinal(res['position']) if res else '—')
   for el in row.select('[data-cal-list]'):
    key=el['data-cal-list']
    if key.endswith(('-time-result','-time-pos')):text(el,'—')
    if key=='qual-time-pos' and qual:text(el,ordinal(qual['position']))
    if key=='qual-time-result' and qual:text(el,qual.get('Q3') or qual.get('Q2') or qual.get('Q1') or '—')
    if key=='race-time-pos' and res:text(el,ordinal(res['position']))
    if key=='race-time-result' and res:
     rt=res.get('Time',{}).get('time','') or res.get('status','') or 'DNF'
     text(el,rt)
   for el in row.select('.f1-highlight-trophy-w'):el['class']=el.get('class',[])+['w-condition-invisible']
   cells=row.select('.f1-highlight-grid-item')
   # Only overwrite fastest lap on completed races; preserve LAPS/DISTANCE km on upcoming rounds (Qatar & Abu Dhabi).
   if cells and is_prev:
    fl=res.get('FastestLap',{}).get('Time',{}).get('time','')
    reg=cells[-1].select_one('.text-on-t-stat-label-reg')
    unit=cells[-1].select_one('.text-descriptor')
    if fl:
     text(reg,fl)
     if unit and 'w-condition-invisible' in (unit.get('class') or []):unit['class'].remove('w-condition-invisible')
    else:
     text(reg,'—')
     if unit:
      if 'w-condition-invisible' not in (unit.get('class') or []):unit['class']=unit.get('class',[])+['w-condition-invisible']
      text(unit,'')
  # Hover card photographs. Every completed 2026 round offers its own race photograph; the card opens on the first
  # round until a row is hovered. A round without a photograph, and the cancelled Saudi Arabian GP, keep an empty one.
  season=calendar_2026_photos()
  season_area=next((el.parent for el in view.select('.f1-highlight-collection-w[data-mouse-area="highlights"] > .f1-highlight-collection')),None)
  if season_area:
   for row in season_area.select('[data-cal-item][data-stat-item]'):
    rnd=row.select_one('[data-text-format="round"]');rnd_val=rnd.get_text(strip=True) if rnd else ''
    cid_el=row.select_one('[data-cal-list="circuit-id"]');cid=cid_el.get_text(strip=True).lower() if cid_el else ''
    photo=season.get(int(rnd_val)) if rnd_val.isdigit() else None
    if photo and cid!='jeddah':hover_image(row,photo['path'],f"Max Verstappen — 2026 {photo['raceName']}")
    else:hover_image(row)
   first=season.get(1) or next(iter(season.values()),None)
   card=season_area.select_one('[data-mouse-track] img.is-highlight-mouse')
   if card and first:
    card['src']=first['path'];card['alt']=f"Max Verstappen — 2026 {first['raceName']}";card.attrs.pop('srcset',None);card.attrs.pop('sizes',None)
   for row in view.select('[data-cal-item]'):
    if season_area not in row.parents:hover_image(row)
  for el in view.select('h2'):
   if 'schedule' in el.get_text():text(el,'Explore the 2026 Formula 1 calendar and Max’s archived season results.')
  for el in view.select('[data-cal-target="standing"]'):text(el,ordinal(standing_2026['position']))
  # Rebuild historical accordions with real Max race records and source row hooks.
  items=view.select('[data-calendar-history="item"]');template=copy.deepcopy(items[0]);host=items[0].parent
  for item in items:item.decompose()
  for year in range(2025,2014,-1):
   item=copy.deepcopy(template);trigger=item.select_one('[data-calendar-history="trigger"]');text(trigger.select_one('h3'),year)
   text(trigger.select_one('[data-text-format="position"]'),ordinal({2025:2,2024:1,2023:1,2022:1,2021:1,2020:3,2019:3,2018:4,2017:6,2016:5,2015:12}[year]))
   nums=trigger.select('.text-on-t-stat-label-major.flex')
   if nums:text(nums[-1],sum(int(r['Results'][0]['position'])<=3 for r in results(year)))
   listing=item.select_one('.f1-highlight-list');rowtemplate=copy.deepcopy(listing.select_one('[data-stat-item-dd]'));listing.clear()
   hover_image(rowtemplate)   # archive rows have no hover photograph
   for r in results(year):
    row=copy.deepcopy(rowtemplate);res=r['Results'][0];cells=row.select('.f1-highlight-grid-item')
    country=r['Circuit']['Location']['country']
    text(cells[0].select_one('[data-text-format="round"]'),r['round']);text(cells[1].select_one('h4'),country)
    flag_img=cells[1].select_one('.flag-w img')
    if flag_img and country in COUNTRY_FLAGS:
     flag_img['src']=COUNTRY_FLAGS[country];flag_img['alt']=country
     flag_img.attrs.pop('srcset',None);flag_img.attrs.pop('sizes',None)
    else:
     for flag in cells[1].select('.flag-w'):flag.decompose()
    text(cells[2],date.fromisoformat(r['date']).strftime('%-d %b %y'));text(cells[3].select_one('[data-text-format="position"]'),ordinal(res['position']));text(cells[4],res.get('FastestLap',{}).get('Time',{}).get('time','—'))
    for trophy in row.select('.f1-highlight-trophy-w'):trophy.decompose()
    listing.append(row)
   host.append(item)
  # The 2015–2025 archive has no hover card on the reference site either: drop the hover hook and empty the duplicate
  # photographs, so the card belongs to the 2026 rounds and the On Track highlights alone.
  history=next((el.parent for el in view.select('.f1-highlight-collection-w[data-mouse-area="highlights"] > .calendar-dropdown-list')),None)
  if history:
   history.attrs.pop('data-mouse-area',None)
   for row in history.select('[data-stat-item-dd]'):hover_image(row)
 render(route,view,source)

# The source Partnerships URL currently serves its 404 page. Adapt its Off Track
# composition for the documented racing worlds rather than reproduce a dead end.
source=BeautifulSoup((ROOT/'reference/pages/off-track.html').read_text(),'html.parser')
view=adapt_view(copy.deepcopy(source.select_one('[data-taxi-view]')),photo_pool=PARTNERSHIPS_POOL)
sethtml(view.select_one('h1'),'<span class="text-on-t-hero-heading-mona margin">RACING</span>WORLDS')
sethtml(view.select_one('.on-t-hero-stats-para-w h2'),bio['copy']['worlds']['en']);text(view.select_one('.off-t-hero-sub-para-mw p'),bio['copy']['worlds']['zh'])
for el in view.select('.text-descriptor'):
 if '@maxverstappen1' in el.get_text().lower():text(el,'verstappen.com racing')
rw_titles=['ORACLE RED BULL','VERSTAPPEN.COM GT3','VERSTAPPEN SIM RACING','TEAM REDLINE HERITAGE']
rw_eyebrows=[
 'Formula 1 with Oracle Red Bull Racing & Red Bull Ford Powertrains — chasing titles into the 2026 era.',
 'GT3 endurance racing and Nürburgring 24h competition under the Verstappen.com Racing banner.',
 'Formally rebranded from Team Redline in March 2026 — elite esports racing united under Verstappen Racing.',
 'Over 25 years of championship-winning sim racing roots, now driving the next chapter of Verstappen Sim Racing.',
]
rw_quotes=[
 'Formula 1 engineering, Ford Powertrains, and relentless racecraft at the sharp end of the grid.',
 'From Nordschleife GT3 stints to European endurance tracks — pure racing beyond Sunday afternoons.',
 'Real-world racecraft and virtual precision, built under one Verstappen Racing roof.',
 'Decades of sim racing heritage carried forward into Verstappen Sim Racing.',
]
for h,value in zip(view.select('h3.text-title-reg-brier'),rw_titles):text(h,value)
for i,p in enumerate(view.select('.off-t-horiz-title-w .text-eyebrow')):text(p,rw_eyebrows[i%len(rw_eyebrows)])
for i,q in enumerate(view.select('.horizontal-item-text')):text(q,rw_quotes[i%len(rw_quotes)])
render('partnerships',view,source)

# Archive is the same source helmet display, with real edition destinations.
view=fragment('<div data-taxi-view data-page="partnerships" class="taxi-w mv-archive-page" data-nav-theme-target="light"><section class="s"><div class="c"><a class="mv-archive-return" href="/" aria-label="返回主页 / Back to home">← HOME / 返回主页</a><h1 class="text-impact-lg-mona">Helmet<br><strong>Archive</strong></h1></div></section></div>').div
view.append(copy.deepcopy(home.select_one('.home-helmets')));view.append(copy.deepcopy(home.select_one('.is-footer')));render('helmets',view)

for route,title,body in [('legal/privacy-policy','Privacy','<p>This independent fan study has no account system, checkout or newsletter subscription. It serves local fonts and media. External links open services with their own privacy policies.</p><p>本网站为独立车迷练习，没有账户、结账或邮件订阅系统。外部网站适用其各自的隐私政策。</p>'),('legal/terms-conditions','About & Credits','<p>MV33 is an unofficial, non-commercial Max Verstappen frontend study. It is not affiliated with Max Verstappen, Red Bull Racing or Formula 1.</p><p>Interface structure and animation reference: Lando Norris / OFF+BRAND. Photography: the credited F1, Verstappen and Red Bull sources. Helmet model “<a href="https://skfb.ly/pEDBZ" target="_blank" rel="noopener noreferrer">Helmet Redbull - Max Verstappen</a>” by Maubian / <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>: the standalone edition pages (/helmets/season-2023/, /helmets/zandvoort-2024/) use the author’s mesh with UVs and liveries reconstructed from the credited photographs. The homepage hero and the scroll scenes (On Track, 404) show OFF+BRAND reference geometry (the reference site’s helmet-21.glb) with Max’s 2023 livery reconstructed from the credited photographs into its UVs; it is an approximation, not an official scan.</p><p><a href="/assets.html">Explore the full asset library and source credits ↗</a></p>')]:
 source=BeautifulSoup((ROOT/'reference/pages/legal-terms-conditions.html').read_text(),'html.parser');view=copy.deepcopy(source.select_one('[data-taxi-view]'));section=view.select_one('section');section.clear();section.append(fragment(f'<div class="c"><div class="legal-rich-text w-richtext"><h1>{title}</h1>{body}</div></div>'));view.select_one('.is-footer').replace_with(copy.deepcopy(home.select_one('.is-footer')));render(route,view,source)
(ROOT/'reference/pages/resources.json').write_text(json.dumps(sources,indent=2))

# Interactive 3D detail pages share the source navigation, full-screen menu and ending scene.
INTERACTIVE_3D_EDITIONS={'season-2023','zandvoort-2024'}
for edition in sorted(INTERACTIVE_3D_EDITIONS):
 detail=BeautifulSoup((PUBLIC/'helmets'/edition/'index.html').read_text(),'html.parser')
 view=fragment('<div data-taxi-view data-page="partnerships" class="taxi-w mv-edition-page" data-nav-theme-target="dark"></div>').div
 for child in list(detail.main.children):view.append(copy.deepcopy(child))
 view.append(copy.deepcopy(home.select_one('.is-footer')))
 render('helmets/'+edition,view,custom_title=detail.title.string,custom_desc=f'{detail.title.string} — Interactive 3D helmet showcase and official photography.')
 dest=PUBLIC/'helmets'/edition/'index.html';page=BeautifulSoup(dest.read_text(),'html.parser')
 for link in detail.select('link[rel=stylesheet]'):page.head.append(copy.deepcopy(link))
 page.head.append(copy.deepcopy(detail.select_one('script[type=importmap]')))
 for script in detail.select('#helmet-edition,script[type=module]'):page.body.append(copy.deepcopy(script))
 page.title.string=detail.title.string
 dest.write_text(clean_markup(str(page)))

# Generate photo detail pages for all other documented editions in helmet-archive.json.
archive_cards=json.loads((ROOT/'content/helmet-archive.json').read_text())
for card in archive_cards:
 edition=card['id']
 if edition in INTERACTIVE_3D_EDITIONS:continue
 title_text=f"{card['name'].upper()} {card['year']}"
 page_title=f"{card['name']} {card['year']} — Helmet Archive · MV33"
 page_desc=f"Max Verstappen {card['name']} ({card['year']}) helmet design archive and multi-angle photography."
 images=list(card.get('gallery') or [])
 if not images:
  h=assets['helmets'][card['assetIndex']]
  images=list(h['images'])
 cover=images[0]
 if card.get('worn') and card['worn'] not in images:
  images.append(card['worn'])
 gallery=''.join(f'<figure><img src="{photo}" alt="Max Verstappen {title_text} · view {i+1}" loading="lazy"></figure>' for i,photo in enumerate(images))
 view=fragment(f'<div data-taxi-view data-page="partnerships" class="taxi-w mv-edition-page mv-photo-edition" data-nav-theme-target="dark"><section class="s"><div class="c"><h1 class="text-impact-lg-mona">{title_text}</h1><img class="mv-edition-cover" src="{cover}" alt="Max Verstappen {title_text}"><a class="mv-archive-return" href="/helmets/">ALL HELMETS ↗</a></div></section><section class="mv-edition-photos">{gallery}</section></div>').div
 view.append(copy.deepcopy(home.select_one('.is-footer')))
 render('helmets/'+edition,view,custom_title=page_title,custom_desc=page_desc)

# Interactive 3D 404 page from reference's native data-gl="not-found" composition.
nf_source=BeautifulSoup((ROOT/'reference/pages/partnerships.html').read_text(),'html.parser')
nf_view=adapt_view(copy.deepcopy(nf_source.select_one('[data-taxi-view]')))
# Remove duplicate Go to Home CTA from reference 404 so only our crisp MV33 home link renders.
for dup in list(nf_view.select('a[href="/"]')):
 if 'go to home' in dup.get_text(' ',strip=True).lower():dup.decompose()
nf_text=nf_view.select_one('.utility__text--w')
if nf_text:
 nf_text.append(fragment('<a class="mv-archive-return mv-404-home" href="/">← BACK TO HOME / 返回主页</a>'))
render('404',nf_view,nf_source,out_path=PUBLIC/'404.html')
print(f'Built {7 + len(archive_cards)} internal routes + 3D 404 page with shared navigation')
