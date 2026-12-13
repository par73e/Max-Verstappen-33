"""Build a local MV33 adaptation from the retained reference DOM and renderer."""
import copy
import json
import hashlib
import re
import urllib.parse
from pathlib import Path
from bs4 import BeautifulSoup, NavigableString, Comment
from PIL import Image
from theme import theme_colors,PALETTE,rive_transfer
from engine_patches import apply_engine_patches
from web_media import web_image, web_image_meta, build_home_gallery

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT/'public'
assets = json.loads((ROOT/'max-assets.json').read_text())
content = json.loads((ROOT/'content/max.json').read_text())
soup = BeautifulSoup((ROOT/'reference/lando-home.html').read_text(), 'html.parser')

def local(url):
    if url.startswith('https://cdn.prod.website-files.com/') or url.startswith('https://d3e54v103j8qbb.cloudfront.net/'):
        name = urllib.parse.unquote(urllib.parse.urlparse(url).path.rsplit('/', 1)[-1])
        if (PUBLIC/'reference'/name).exists():
            if name.endswith('.svg'):
                original=(PUBLIC/'reference'/name).read_text()
                themed=theme_colors(original)
                if themed!=original:
                    (PUBLIC/'theme-vectors').mkdir(exist_ok=True)
                    (PUBLIC/'theme-vectors'/name).write_text(themed)
                    return '/theme-vectors/'+urllib.parse.quote(name)
            return '/reference/'+urllib.parse.quote(name)
    return url

# Keep the renderer/Webflow dependency order. Remove original analytics only.
for script in list(soup.find_all('script')):
    src = script.get('src', '')
    if src.startswith('/avlj') or 'google' in script.text or 'gtag(' in script.text:
        script.decompose()
    elif 'lando-by-OFF' in src:
        script['src'] = '/engine.js?v=20261108-photo4'
    elif src:
        script['src'] = local(src)
        script.attrs.pop('integrity', None)
        script.attrs.pop('crossorigin', None)

for tag in soup.find_all():
    tag.attrs.pop('integrity', None)
    tag.attrs.pop('crossorigin', None)
    for attr in ['src', 'href', 'poster']:
        if tag.has_attr(attr): tag[attr] = local(tag[attr])
    if tag.has_attr('srcset'):
        tag['srcset'] = ', '.join(local(p.strip().split(' ')[0])+' '+p.strip().split(' ')[-1]
                                 for p in tag['srcset'].split(', ') if ' ' in p.strip())
    if tag.has_attr('data-stream-url'): del tag['data-stream-url']

# Preserve selectors and data attributes: the original timelines bind to them.
for node in list(soup.find_all(string=True)):
    if isinstance(node, Comment): continue
    if node.parent.name in ['script', 'style']: continue
    text = str(node)
    for old, new in [('LANDO NORRIS', 'MAX VERSTAPPEN'), ('Lando Norris', 'Max Verstappen'),
                     ('Lando', 'Max'), ('lando', 'max'), ('Norris', 'Verstappen'),
                     ('norris', 'verstappen'), ('MCLAREN', 'RED BULL'), ('Mclaren', 'Red Bull'),
                     ('mclaren', 'red bull'), ('since 2019', 'since 2016'),
                     ('SINCE 2019', 'SINCE 2016'), ('2025 Red Bull Formula 1 Driver', 'Formula 1 Driver')]:
        text = text.replace(old, new)
    if text != str(node): node.replace_with(NavigableString(text))

soup.html['lang'] = 'zh-CN'
soup.html['data-wf-domain'] = 'mv33.par73e.cn'
soup.title.string = 'MV33 — Max Verstappen · 维斯塔潘'
for meta in soup.select('meta[property],meta[name]'):
    if meta.get('property','').startswith(('og:', 'twitter:')) or meta.get('name') in ['description','twitter:title','twitter:description','twitter:image']:
        if 'image' in meta.get('property','') or 'image' in meta.get('name',''):
            meta['content'] = '/max/portrait.webp'
        elif 'title' in meta.get('property','') or 'title' in meta.get('name',''):
            meta['content'] = 'MV33 — Max Verstappen'
        else: meta['content'] = '维斯塔潘主题 · 个人前端还原练习 / An unofficial fan-made frontend study.'

brand = soup.select_one('.nav-brand')
brand.clear()
brand.append(BeautifulSoup('''<svg viewBox="0 0 138 63" width="138" height="63" role="img" aria-label="Max Verstappen"><text nav-brand-path="1" x="69" y="32" text-anchor="middle" font-family="Brier" font-size="44" font-weight="700" letter-spacing="5" fill="currentColor">MAX</text><text nav-brand-path="2" x="69" y="59" text-anchor="middle" textLength="136" lengthAdjust="spacingAndGlyphs" font-family="Mona Sans Variable" font-weight="900" font-size="21.5" fill="currentColor">VERSTAPPEN</text></svg>''', 'html.parser'))

for canvas in soup.select('[data-rive-ln4]'):
    canvas['class'] = ['mv-original-logo']
    logo = BeautifulSoup((PUBLIC/'max/mv-orange.svg').read_text(), 'html.parser').svg
    # Hide the tiny registered-trademark glyph in this compact animated mark.
    for path in logo.select('g > path')[3:]: path.decompose()
    logo['viewbox'] = '0 0 674 336'
    logo['class'] = ['mv-logo-overlay']
    logo['aria-label'] = 'Max Verstappen'
    logo['role'] = 'img'
    for i, path in enumerate(logo.select('g > path')[:3]):
        path['class'] = ['mv-logo-piece', 'mv-logo-core' if i == 2 else 'mv-logo-wing']
    canvas.parent.append(logo)

mobile_name=soup.select_one('.home-hero-tablet-text-w')
if mobile_name:
    mobile_name.clear()
    mobile_name.append(BeautifulSoup('<div class="mv-mobile-wordmark"><span>MAX</span> <strong>VERSTAPPEN</strong></div>', 'html.parser'))

from season import apply_home_season
apply_home_season(soup)

photos = assets['photos']
home_gallery = build_home_gallery()
for i, image in enumerate(soup.select('.is-horizontal-scroll')):
    item = home_gallery[i % len(home_gallery)]
    image['src'] = item['path']
    image['alt'] = item['alt']
    image['width'] = str(item['outWidth'])
    image['height'] = str(item['outHeight'])
    image['decoding'] = 'async'
    image.attrs.pop('srcset', None); image.attrs.pop('sizes', None)
    tile = image.find_parent(class_='horizontal-item-w') or image.parent.parent
    eyebrow = tile.select_one('.text-eyebrow')
    if eyebrow:
        eyebrow.string = item['caption']
menu_photos = [
    web_image('/max/max-rb20-launch-3840.webp', max_width=1920),
    web_image('/max/curated/exe-0-portrait.jpg'),
    web_image('/max/curated/off-kart-00.jpg'),
    web_image('/max/curated/celebration-lv-01.jpg'),
    web_image('/max/curated/gt3-00.jpg'),
]
for i, image in enumerate(soup.select('.menu-img-top,.menu-img-no-blend')):
    image['src'] = menu_photos[(i // 2) % len(menu_photos)]
    image['alt'] = 'Max Verstappen'
    image['decoding'] = 'async'
    image.attrs.pop('srcset', None); image.attrs.pop('sizes', None)
for i, image in enumerate(soup.select('.is-social-card')):
    p = photos[[4, 5, 8, 15, 21, 27, 28][i % 7] % len(photos)]
    web_src, w, h = web_image_meta(p['path'])
    image['src'] = web_src; image['alt'] = 'Max Verstappen · 赛事影像'
    if w and h:
        image['width'] = str(w); image['height'] = str(h)
    image['loading'] = 'lazy'; image['decoding'] = 'async'
    image.attrs.pop('srcset', None); image.attrs.pop('sizes', None)
for image in soup.select('.otot-home-img'):
    if 'is-helmet' in (image.get('class') or []):
        image['src']='/max/otot-helmet-cutout.webp'
        image['alt']='Max Verstappen wearing his Red Bull helmet, side profile'
    else:
        image['src']='/max/otot-head-cutout.webp'
        image['alt']='Max Verstappen portrait, side profile'
    image.attrs.pop('srcset',None);image.attrs.pop('sizes',None)
for image in soup.select('.is-otot-home-end'):
    image['src']=web_image('/max/max-rb20-seated-3840.webp', max_width=1920);image['alt']='Max Verstappen seated beside the RB20 · Will Cornelius / Red Bull Content Pool, 2024';image['decoding']='async';image.attrs.pop('srcset',None)

# One canonical right-facing view per real design. Alternate angles remain
# in each detail page instead of repeating the same design across the archive.
archive_cards=json.loads((ROOT/'content/helmet-archive.json').read_text())
items=soup.select('.helmet-grid-item')
for i,item in enumerate(items):
    if i>=len(archive_cards):
        outer=item.find_parent(class_='w-dyn-item')
        (outer or item.parent).decompose()
        continue
    card=archive_cards[i]
    image=item.select_one('.helmet-grid-item-img-helmet')
    image['src']=card['image'];image['alt']=f"Max Verstappen {card['name']} {card['year']} · right-facing three-quarter view"
    image.attrs.pop('srcset',None);image.attrs.pop('sizes',None)
    # Read alpha bounds; position with CSS instead of mutating the source bitmap.
    with Image.open(PUBLIC/card['image'].lstrip('/')) as bitmap:
        x0,y0,x1,y1=bitmap.getchannel('A').point(lambda a:255 if a>32 else 0).getbbox()
        scale=min(406.89*.64/(x1-x0),411*.54/(y1-y0))
        left=(406.89-(x1-x0)*scale)/2-x0*scale
        top=(411-(y1-y0)*scale)/2-y0*scale-411*.01
        image['style']=f'width:{bitmap.width*scale/406.89*100:.4f}%;height:{bitmap.height*scale/411*100:.4f}%;left:{left/406.89*100:.4f}%;top:{top/411*100:.4f}%'
    reveal=item.select_one('.helmet-grid-item-reveal-img')
    worn_webp=f"/max/archive/{card['id']}-worn.webp"
    reveal['src']=worn_webp if (PUBLIC/worn_webp.lstrip('/')).exists() else card['worn']
    reveal['alt']=f"Max Verstappen wearing {card['name']} {card['year']}"
    reveal.attrs.pop('srcset',None);reveal.attrs.pop('sizes',None)
    reveal['style']=f'object-position:{card["wornPosition"]};transform:scale({card.get("wornScale",1)});transform-origin:{card["wornPosition"]}'
    reveal['loading']='lazy';reveal['decoding']='async';reveal['fetchpriority']='low'
    window=soup.new_tag('div');window['class']=['mv-helmet-reveal-window'];window['aria-hidden']='true'
    photo=soup.new_tag('div');photo['class']=['mv-helmet-reveal-photo']
    reveal.wrap(photo);photo.wrap(window)
    item['data-mv-worn']='';item['data-helmet-edition']=card['id']
    label=item.parent.select_one('h3')
    if label:label.string=card['name']
    for year in item.parent.select('.text-title-small-label.date'):year.string=card['year']
    item['data-max-helmet']=str(card['assetIndex'])
    item.name='a';item['href']='/helmets/'+card['id']+'/';item['role']='link';item['tabindex']='0'

# Replace Lando's lime/grey hover gradient extenders and organic footer blobs with MV33 assets.
for image in soup.select('.helmet-grid-extender-img'):
    if 'is-overlay' in (image.get('class') or []):
        image['src']='/max/helm-mask-extender-orange-fade.png'
    else:
        image['src']='/max/helm-mask-extender-grey-fade.png'
    image.attrs.pop('srcset',None);image.attrs.pop('sizes',None)
for image in soup.select('img[src*="blobs_footer_1"]'):
    image['src']='/max/footer-pattern.svg'
    image.attrs.pop('srcset',None);image.attrs.pop('sizes',None)

# Use the real MV emblem in signature/image positions, preserving their boxes.
for image in soup.find_all('img'):
    src=image.get('src','')
    classes=image.get('class') or []
    if 'is-exe-sticker' in classes:
        image['src']='/max/mv-champion-badge.svg';image['alt']='MV33 4x World Champion';image.attrs.pop('srcset',None);image.attrs.pop('sizes',None)
    elif 'signature' in src.lower():
        image['src']='/max/signature-orange.svg';image['alt']='Max Verstappen signature';image['class']=classes+['mv-signature-image'];image.attrs.pop('srcset',None)
    elif any(t in src.lower() for t in ['ln-logo','ln4-logo','norris-text','ln1.webp']):
        image['src']='/max/mv-orange.svg';image['alt']='MV';image.attrs.pop('srcset',None)

exe_photos=['/max/curated/celebration-lv-02.jpg','/max/curated/exe-0-portrait.jpg','/max/curated/exe-2-landscape.jpg','/max/curated/exe-3-portrait.jpg']
for i,image in enumerate(soup.select('.is-exe-scroll')):
    image['src']=web_image(exe_photos[i%len(exe_photos)]);image['alt']='Max Verstappen · Four-Time World Champion';image['decoding']='async';image.attrs.pop('srcset',None);image.attrs.pop('sizes',None)
for image in soup.select('.footer-bg-img'):
    image['src']=web_image('/max/footer-max-worn-2024.png', quality=85);image['alt']='Max Verstappen wearing his 2024 helmet and Red Bull race suit';image['decoding']='async';image.attrs.pop('srcset',None)

# Authentic motorsport & Verstappen partner marks: dark navy on paper, off-white on dark footer.
brand_marks=[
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
for i,image in enumerate(soup.select('.home-collab-marquee-svg')):
    slug,label=brand_marks[i%len(brand_marks)]
    src=f'/max/brands/{slug}-dark.svg'
    if image.name=='img':
        image['src']=src;image['alt']=label;image.attrs.pop('srcset',None);image.attrs.pop('sizes',None)
    else:
        image.clear();image.append(BeautifulSoup(f'<img src="{src}" alt="{label}" style="height:100%;width:auto;object-fit:contain">', 'html.parser'))

for i,mark in enumerate(soup.select('.footer-marquee-svg')):
    slug,label=brand_marks[i%len(brand_marks)]
    src=f'/max/brands/{slug}-light.svg'
    if mark.name=='img':
        mark['src']=src;mark['alt']=label;mark.attrs.pop('srcset',None);mark.attrs.pop('sizes',None)
    else:
        mark.clear();mark.append(BeautifulSoup(f'<img src="{src}" alt="{label}">', 'html.parser'))

# Convert the showcase section's primary CTA to a non-commerce On Track link
# BEFORE stripping all shopping/store links site-wide.
exe_section=soup.select_one('.is-lando-exe')
if exe_section:
    exe_btn=exe_section.select_one('a.btn-w')
    if exe_btn:
        exe_btn['href']='/on-track/'
        exe_btn.attrs.pop('target',None);exe_btn.attrs.pop('rel',None)
        btn_txt=exe_btn.select_one('.btn-text')
        if btn_txt:btn_txt.string='Explore On Track'

for anchor in list(soup.select('a[href]')):
    href=anchor['href']
    if 'landonorris' in href and ('store' in href or '.store' in href):
        anchor.decompose();continue
    elif 'instagram.com/' in href: anchor['href']='https://www.instagram.com/maxverstappen1/'
    elif 'youtube.com/' in href: anchor['href']='https://www.youtube.com/@MaxVerstappen1'
    elif 'tiktok.com/' in href:
        anchor['href']='https://www.facebook.com/MaxVerstappen'
        for node in anchor.find_all(string=re.compile('tiktok',re.I)):node.replace_with('Facebook')
    elif 'twitch.tv/' in href:
        anchor['href']='https://twitter.com/Max33Verstappen'
        for node in anchor.find_all(string=re.compile('twitch',re.I)):node.replace_with('X / Twitter')
    elif href.startswith('mailto:'):
        anchor['href']='/legal/terms-conditions/';anchor.attrs.pop('data-mv-panel',None)
    elif href.startswith('/legal/'):
        pass
    if anchor.has_attr('title'): anchor['title']=anchor['title'].replace('Lando','Max')
    if anchor.has_attr('data-signup-trigger'):
        anchor['href']='/legal/terms-conditions/';anchor.attrs.pop('data-mv-panel',None);anchor.attrs.pop('data-signup-trigger',None)

for text in list(soup.find_all(string=True)):
    if isinstance(text, Comment): continue
    if text.parent.name in ['script','style']:continue
    replacements={"World Drivers' Champion":"The Verstappen Collection",
                  'Load Verstappen':'Max Verstappen',
                  '© 2026 Max Verstappen.':'MV33 — Fan-made study.',
                  'business enquiries':'About this site','Sign\u00a0Up':'About','Sign Up':'About',
                  'Message from max':'Discover Max',
                  'Celebrate this incredible moment with a collection designed for the fans who never stopped believing. Wear it, frame it, treasure it forever.':'Explore the world of Max Verstappen. Racing, helmets and collectibles, brought together for the fans.',
                  'Lando is proud':'Max is proud',
                  'Since I was 7 years old and had my first experience with kart racing, I’ve worked tirelessly to make that dream come true.':'From the paddock to the podium. A life shaped by racing, on and off the track.',
                  'From his iconic blobs to innovative one-off designs, Max has always been passionate about designing innovative and memorable helmets.':'Explore the details of Max’s helmets, from season designs to special editions and memorable race weekends.',
                  'Max is proud to collaborate with a range of partners, who share his passion for performance across a range of industries.':'From Formula 1 to GT racing and the virtual circuit. Explore the worlds of Max Verstappen.'}
    value=str(text)
    for a,b in replacements.items():value=value.replace(a,b)
    if value!=str(text):text.replace_with(value)

for quote in soup.select('.horizontal-item-text'):
    if 'It doesn’t matter' in quote.get_text():
        quote.clear()
        quote.append(BeautifulSoup('A life shaped by <span class="span-green-off-white-1">racing</span>, on the track and <span class="span-green-off-white-1">beyond</span> every finish line.', 'html.parser'))
for heading in soup.select('h2'):
    if 'World Drivers' in heading.get_text():
        heading.clear();heading.append(BeautifulSoup('Four-Time World <span class="span-font-brier otot">Champion</span>', 'html.parser'))

# Preserve English line geometry; translations sit in existing paragraph flow.
translations={
    'Most recent results, career stats and photos from trackside.':'赛道之上：比赛记录与围场影像。',
    'Campaigns, shoots and other such promotional materials for fans':'赛道之外：生活、活动与赛车热爱。',
    'Explore the world of Max Verstappen. Racing, helmets and collectibles, brought together for the fans.':'2021–2024 四连冠。从围场到领奖台，记录维斯塔潘对极限的不懈追逐。',
    'Explore the details of Max’s helmets, from season designs to special editions and memorable race weekends.':'从赛季设计到特别涂装，近看维斯塔潘的头盔收藏。',
    'From Formula 1 to GT racing and the virtual circuit. Explore the worlds of Max Verstappen.':'从 F1、GT 赛车到虚拟赛道，探索维斯塔潘的竞速世界。',
}
for p in list(soup.select('p')):
    txt=p.get_text(' ',strip=True)
    if txt in translations:
        span=soup.new_tag('span');span['class']=['mv-zh'];span.string=translations[txt];p.append(span)

# This is a driver showcase: remove any remaining purchase links instead of redirecting to a shop.
for anchor in list(soup.select('a[href]')):
    if any(host in anchor['href'] for host in ['store.verstappen.com', 'landonorris.store', 'store.landonorris']):
        anchor.decompose()
for node in list(soup.find_all(string=True)):
    if node.parent.name in ['script', 'style'] or isinstance(node, Comment): continue
    text = str(node)
    for old, new in [('LANDO STORE', 'RACING LEGACY'), ('THE VERSTAPPEN', 'A LIFE IN'),
                     ('COLLECTION', 'RACING'), ('The Verstappen Collection', 'Four-Time World Champion'),
                     ('Explore the world of Max Verstappen. Racing, helmets and collectibles, brought together for the fans.',
                      '2021 — 2024. Four consecutive Formula 1 World Championships with Oracle Red Bull Racing. From the paddock to the podium, a relentless pursuit of perfection.')]:
        text = text.replace(old, new)
    if text != str(node): node.replace_with(text)
# Shopping-bag ornament belonged to the old promotion.
for label in soup.select('.text-eyebrow'):
    if label.get_text(strip=True) in ('RACING MOMENTS', 'RACING LEGACY'):
        icon = label.parent.select_one('.eyebrow-icon-w')
        if icon: icon.decompose()
# LN artwork is embedded in the transition and landscape-warning Rive files.
# Keep their timing hooks but replace the visible art with the official MV mark.
for canvas in soup.select('[data-rive-mob-landscape]'):
    canvas['class'] = canvas.get('class', []) + ['mv-original-logo']
    image = soup.new_tag('img', src='/max/mv-orange.svg', alt='MV')
    image['class'] = ['mv-transition-logo']
    canvas.parent.append(image)

# Restore the reference's primary header control as a local archive action.
reference_dom=BeautifulSoup((ROOT/'reference/lando-home.html').read_text(),'html.parser')
archive_button=copy.deepcopy(reference_dom.select_one('.btn-layout.is-nav a'))
archive_button['href']='/helmets/';archive_button.attrs.pop('target',None)
archive_button.select_one('.btn-text').string='Helmets'
icon=archive_button.select_one('.btn-icon-svg');icon.clear();icon.append(BeautifulSoup('<img src="/max/mv-orange.svg" alt="" style="width:100%;height:100%;object-fit:contain;filter:brightness(0)">','html.parser'))
soup.select_one('.btn-layout.is-nav').insert(0,archive_button)
footer=soup.select_one('.footer-links-col')
footer_archive=copy.deepcopy(reference_dom.select_one('.footer-links-col > a'))
footer_archive['href']='/helmets/';footer_archive.attrs.pop('target',None)
footer_archive.select_one('.btn-text').string='Helmets'
if footer:footer.append(footer_archive)
# Source footer columns keep their original height. Asset/geometry credits live
# in the About dialog, legal page and asset library rather than this link lane.
# Remove any remaining reference-only photographic fallbacks.
for image in soup.select('.is-collab-placeholder,.is-footer-rive'):
    image['src']='/max/mv-orange.svg';image['alt']='MV'

# A responsive srcset must never override a substituted Max photograph.
for image in soup.select('img[src^="/max/"]'):
    image.attrs.pop('srcset',None)
    image.attrs.pop('sizes',None)

for icon in list(soup.select('link[rel~="icon"],link[rel="apple-touch-icon"]')):
    icon.decompose()
soup.head.append(soup.new_tag('link', rel='icon', type='image/svg+xml', href='/max/favicon-light.svg', id='mv-favicon'))

# Render the MV loading frame in HTML, before the engine can mount its animation.
# The reference transition otherwise paints lime while scripts/assets are loading.
transition=soup.select_one('.transition-w')
# Keep the original loader hooks: the engine captures them before mount().
poster=soup.new_tag('div',attrs={'class':'mv-intro-poster','aria-label':'MV'})
breath=soup.new_tag('div',attrs={'class':'mv-loader-breath','aria-hidden':'true'})
for i,path in enumerate(BeautifulSoup((PUBLIC/'max/mv-orange.svg').read_text(),'html.parser').find_all('path')[:3]):
    path['fill']='#101b30'
    piece=soup.new_tag('span',attrs={'class':['mv-loader-piece',['mv-loader-right','mv-loader-left','mv-loader-core'][i]]})
    mark=soup.new_tag('svg',attrs={'viewBox':'0 0 674 336','aria-hidden':'true'})
    mark.append(path);piece.append(mark);breath.append(piece)
poster.append(breath)
loader_label=soup.new_tag('span',attrs={'class':'mv-loader-label','aria-hidden':'true'})
loader_label.string='MAX VERSTAPPEN'
poster.append(loader_label)
transition.append(poster)
# Provide a static Max portrait inside [data-gl="head"] that stays hidden during WebGL and appears under html.gl-fallback.
head_gl=soup.select_one('[data-gl="head"]')
if head_gl and not head_gl.select_one('.mv-gl-fallback-portrait'):
    head_gl.append(BeautifulSoup('<img class="mv-gl-fallback-portrait" src="/max/portrait-serious-2k.webp" alt="Max Verstappen" loading="lazy" decoding="async">', 'html.parser'))

critical=soup.new_tag('style',id='mv-first-paint')
# Keep the root background transparent: the reference WebGL wrapper uses z-index
# -1 and otherwise gets painted underneath the opaque body background.
critical.string='''.transition-w:not([data-phase]){display:block!important;position:fixed;inset:0;width:100%;height:100%;z-index:9999;background:#ef6b19!important}
.transition-w:not([data-phase])>:not(.mv-intro-poster),.transition-w[data-phase]>:not(.mv-intro):not(.mv-intro-poster):not(.mv-cover):not(.mv-route-stage){visibility:hidden}
.mv-intro-poster{position:absolute;inset:0;display:grid;place-items:center}
.mv-intro-poster svg{display:block;width:min(30vw,210px);height:auto}
.mv-gl-fallback-portrait{display:none}
html.gl-fallback .gl-wrap canvas{display:none!important}
html.gl-fallback [data-gl="head"]{background:#f4f6fa}
html.gl-fallback .mv-gl-fallback-portrait{display:block;position:absolute;inset:0;width:100%;height:100%;object-fit:contain;object-position:center bottom;pointer-events:none}
html.gl-fallback .nav,html.gl-fallback .nav-menu{pointer-events:auto}'''+(PUBLIC/'loader.css').read_text()

head_style=soup.new_tag('link',rel='stylesheet',href='/mv33.css');soup.head.append(head_style)
soup.head.append(soup.new_tag('link',rel='stylesheet',href='/theme.css'))
soup.head.append(soup.new_tag('link',rel='stylesheet',href='/pages.css'))
bridge=soup.new_tag('script',src='/texture-bridge.js');
soup.head.insert(0,bridge)
soup.head.insert(0,critical)
palette_script=soup.new_tag('script');palette_script.string='window.mv33Palette='+json.dumps(PALETTE)+';'
soup.head.insert(1,palette_script)
# Rive's hardware renderer retains embedded artwork colors. A palette-specific
# sRGB transfer maps only its output canvases, leaving photos and WebGL untouched.
filter_svg='<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" style="position:absolute;width:0;height:0;pointer-events:none"><defs><filter id="mv-rive-palette" color-interpolation-filters="sRGB">'+rive_transfer()+'</filter></defs></svg>'
soup.body.insert(0,BeautifulSoup(filter_svg,'html.parser'))
for src in ['/render-budget.js','/intro.js','/helmet-materials.js','/page-transition.js']:
    soup.head.append(soup.new_tag('script',src=src))
app=soup.new_tag('script',src='/mv33.js',defer='');soup.body.append(app)

# Factual adaptation is explicit and source-backed, not a surname substitution.
statement=soup.select_one('.impact-content-w .text-impact-lg-mona')
if statement:statement.clear();statement.append(BeautifulSoup(content['copy']['statement'],'html.parser'))
for quote,key in zip(soup.select('.horizontal-item-text'),['galleryTitles','galleryDebut']):
    quote.clear();quote.append(BeautifulSoup(content['copy'][key],'html.parser'))
for block,key in zip(soup.select('.otot-home-text-col'),['onTrack','offTrack']):
    p=block.select_one('p')
    if p:p.clear();p.append(BeautifulSoup(content['copy'][key]['en']+'<span class="mv-zh">'+content['copy'][key]['zh']+'</span>','html.parser'))
for p in soup.select('p'):
    if 'From Formula 1 to GT racing' in p.get_text():
        p.clear();p.append(BeautifulSoup(content['copy']['worlds']['en']+'<span class="mv-zh">'+content['copy']['worlds']['zh']+'</span>','html.parser'))
for node in list(soup.find_all(string=True)):
    if isinstance(node,Comment) or node.parent.name in ['script','style']:continue
    value=str(node)
    for old,new in [('Calendar','Calendar'),('Sāo Paulo','São Paulo'),('Hall of Fame','Design Archive'),('view partnerships','Explore racing'),('Partnerships','Racing Worlds'),('partners','COLLABS'),('&campaigns','& RACING WORLDS'),('All rights reserved','Unofficial fan site')]:value=value.replace(old,new)
    if value!=str(node):node.replace_with(value)
for badge in soup.select('.horizontal-pill-text'):badge.string='MV'
footer_title=soup.select_one('h2.footer')
if footer_title:
    footer_title.clear();footer_title.append(BeautifulSoup('Always <span class="text-impact-sm-brier c-lime-off">bringing</span> the <span class="text-impact-sm-brier c-lime-off">fight</span>.','html.parser'))
for a in soup.select('.home-hero-next-race-row[href]'):a.attrs.pop('data-mv-panel',None)
for label in soup.select('.footer-bg-bottom-btn-w .btn-text'):label.string='About this project'
for meta in soup.select('meta[property],meta[name]'):
    key=meta.get('property',meta.get('name',''))
    if key in ['og:image','twitter:image']:meta['content']='/max/portrait-serious-2k.png'
    elif key=='og:type':meta['content']='website'
    elif key in ['description','og:description','twitter:description']:meta['content']='Max Verstappen · Oracle Red Bull Racing · Four-time F1 world champion, 2021–2024. 维斯塔潘主题非官方车迷网站。'
for title in soup.select('h2.screen-reader'):title.string='Four-time Formula 1 World Champion · 2021–2024'

# Normalize internal SPA route trailing slashes, unhide Racing Worlds in footer, and mark standalone 3D viewer links for handoff.
SPA_ROUTES={'/on-track':'/on-track/','/off-track':'/off-track/','/calendar':'/calendar/','/partnerships':'/partnerships/','/helmets':'/helmets/','/legal/privacy-policy':'/legal/privacy-policy/','/legal/terms-conditions':'/legal/terms-conditions/'}
for a in soup.select('a[href]'):
    h=a.get('href','')
    if h in SPA_ROUTES:a['href']=SPA_ROUTES[h]
    a.attrs.pop('data-mv-panel',None)
    if a.get('href')=='/partnerships/' and 'display-none' in (a.get('class') or []):
        a['class']=[c for c in a['class'] if c!='display-none']
    if any(ed in a.get('href','') for ed in ('/helmets/season-2023','/helmets/zandvoort-2024','/assets.html')):
        a['data-taxi-ignore']=''

# Content-address adapters so an existing preview cannot reuse yesterday's scripts.
for tag, attr in [(t, 'src') for t in soup.select('script[src]')] + [(t, 'href') for t in soup.select('link[href]')]:
    url = tag[attr]
    if url in ['/texture-bridge.js', '/mv33.js', '/mv33.css', '/intro.js', '/helmet-materials.js', '/render-budget.js', '/page-transition.js', '/theme.css', '/pages.css']:
        tag[attr] = url + '?v=' + hashlib.sha256((PUBLIC/url.lstrip('/')).read_bytes()).hexdigest()[:12]
for path in (PUBLIC/'reference').glob('*.css'):
    css=path.read_text()
    for url in set(re.findall(r'https://cdn\.prod\.website-files\.com/[^\s"\x27)]+',css)):
        css=css.replace(url,local(url))
    path.write_text(css)

# Pre-flight verify offline head textures and homepage shell PBR assets exist before patching engine.
head_dir=re.search(r"const H='(/max/head-webp-[0-9a-f]{10}/)';",(PUBLIC/'texture-bridge.js').read_text())
if not head_dir or any(not (PUBLIC/(head_dir.group(1)+name).lstrip('/')).is_file() for name in ('diffuse.webp','alpha.webp','depth.webp','normal.webp','roughness.webp','shadow-softer-edit.webp')):
    raise SystemExit('head textures are missing: run .venv-maps/bin/python -I scripts/build_head_maps.py')
for shell_asset in ('source-fit/season-2023-home-metallic.webp','source-fit/season-2023-home-roughness.webp','season-2023-visor-banner.webp'):
    if not (PUBLIC/'max/materials'/shell_asset).is_file():
        raise SystemExit(f'{shell_asset} is missing: run .venv-maps/bin/python -I scripts/build_home_shell_pbr.py')

engine = apply_engine_patches(
    (ROOT/'reference/lando-engine.js').read_text(),
    root=ROOT,
    public=PUBLIC,
    helmet_scene_path=ROOT/'scripts/helmet-scene.js',
)
from home_art import apply_home_art
apply_home_art(soup)

(PUBLIC/'engine.js').write_text(engine)
soup.select_one('script[src^="/engine.js"]')['src'] = '/engine.js?v=' + hashlib.sha256(engine.encode()).hexdigest()[:12]
(PUBLIC/'index.html').write_text(theme_colors(str(soup)))
print('Built public/index.html and patched original renderer.')
