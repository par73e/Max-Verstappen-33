"""Build two standalone 3D ES-module routes for the source-backed helmet editions (zero engine.js)."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'

EDITIONS = [
    {
        'id': 'season-2023',
        'title': 'SEASON<br>2023',
        'name': 'Season 2023',
        'zh': '2023 赛季常规款',
        'year': '2023',
        'eyebrow': 'THE SEASON DESIGN',
        'poster': '/max/helmet-04-02.jpg',
        'photos': ['/max/helmet-04-02.jpg', '/max/helmet-04-00.jpg', '/max/helmet-04-01.jpg', '/max/helmet-04-03.jpg'],
        'story': 'WHITE. RED. BLUE.',
        'body': 'The season design, from the crown to the chin. Explore the lines, the visor and the details from every angle.',
        'bodyZh': '从盔顶到下颌，近看常规款的线条、镜片与涂装细节。',
        'source': 'https://www.redbullshop.com/en-int/p/RBR23248/',
    },
    {
        'id': 'zandvoort-2024',
        'title': 'ORANGE<br>TRIBUTE',
        'name': 'Zandvoort 2024',
        'zh': '2024 荷兰站 · 橙色致敬',
        'year': '2024',
        'eyebrow': 'ZANDVOORT / THE NETHERLANDS',
        'poster': '/max/orange-2024-04.jpg',
        'photos': [
            '/max/orange-2024-03.jpg',
            '/max/orange-2024-04.jpg',
            '/max/orange-2024-05.jpg',
            '/max/orange-2024-06.jpg',
            '/max/orange-2024-07.jpg',
            '/max/orange-2024-08.jpg',
        ],
        'story': 'FOR THE<br>ORANGE ARMY.',
        'body': 'An Orange Tribute to the fans. Bright orange, white lines and the crowd woven into the design: the 2024 European special worn at Zandvoort.',
        'bodyZh': '献给橙色军团的致敬。明亮的橙色、白色线条与融入涂装的车迷影像，记录 2024 年赞德沃特的主场气氛。',
        'source': 'https://news.verstappen.com/en/gallerydetail/584/',
    },
]

NAV_LINKS = [
    ('/', 'Home', '首页'),
    ('/on-track/', 'On Track', '赛场生涯'),
    ('/off-track/', 'Off Track', '赛道之外'),
    ('/calendar/', 'Calendar', '赛历与成绩'),
    ('/partnerships/', 'Racing Worlds', '竞速世界'),
    ('/helmets/', 'Helmet Archive', '头盔档案'),
]


def _asset_hash(public_dir, rel_path, length=12):
    return hashlib.sha256((public_dir / rel_path).read_bytes()).hexdigest()[:length]


def build_helmet_pages(out_dir=PUBLIC, asset_dir=PUBLIC):
    out_dir = Path(out_dir)
    asset_dir = Path(asset_dir)
    loader_css = (asset_dir / 'loader.css').read_text()
    csshash = _asset_hash(asset_dir, 'helmet-page.css', 10)
    navcsshash = _asset_hash(asset_dir, 'helmet-page-nav.css', 10)
    navjshash = _asset_hash(asset_dir, 'helmet-page-nav.js', 10)
    jshash = _asset_hash(asset_dir, 'helmet-page.js', 10)
    introhash = _asset_hash(asset_dir, 'intro.js', 12)
    transitionhash = _asset_hash(asset_dir, 'page-transition.js', 12)
    mat_hash = _asset_hash(asset_dir, 'helmet-materials.js', 12)
    logo = (
        '<div class="mv-loader-breath" aria-hidden="true">'
        '<span class="mv-loader-piece mv-loader-right"><svg viewBox="0 0 674 336"><path fill="#101b30" d="M561.703 156.65L673.914 268.775H449.493Z"/></svg></span>'
        '<span class="mv-loader-piece mv-loader-left"><svg viewBox="0 0 674 336"><path fill="#101b30" d="M112.21 156.65L224.747 268.775H0Z"/></svg></span>'
        '<span class="mv-loader-piece mv-loader-core"><svg viewBox="0 0 674 336"><path fill="#101b30" d="M336.957 335.725L0 0L213.33 33.475L336.957 156.65L460.584 33.475L673.914 0Z"/></svg></span>'
        '</div><span class="mv-loader-label" aria-hidden="true">MAX VERSTAPPEN</span>'
    )
    menu_items = ''.join(
        f'<li><a href="{href}" data-taxi-ignore="">{label}<span>{zh}</span></a></li>'
        for href, label, zh in NAV_LINKS
    )

    built = []
    for idx, base in enumerate(EDITIONS):
        e = dict(base)
        other = EDITIONS[1 - idx]
        directory = out_dir / 'helmets' / e['id']
        directory.mkdir(parents=True, exist_ok=True)
        e['materials'] = f'/helmet-materials.js?v={mat_hash}'
        model_name = 'season-2023-clean.glb' if e['id'] == 'season-2023' else e['id'] + '.glb'
        e['model'] = f"/gl/models/{model_name}?v={_asset_hash(asset_dir, f'gl/models/{model_name}', 12)}"
        config = json.dumps(e, ensure_ascii=False).replace('<', '\\u003c')
        gallery = ''.join(
            f'<figure><a href="{photo}" target="_blank" rel="noopener" aria-label="查看原图 / View original">'
            f'<img src="{photo}" alt="{e["name"]} · view {i+1:02d}" loading="lazy"></a>'
            f'<figcaption>VIEW {i+1:02d} / {e["zh"]}</figcaption></figure>'
            for i, photo in enumerate(e['photos'])
        )
        edition_links = ''.join(
            f'<a href="/helmets/{x["id"]}/" data-taxi-ignore="" '
            + ('aria-current="page" ' if x['id'] == e['id'] else '')
            + f'>{x["name"]}</a>'
            for x in EDITIONS
        )
        html = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e['name']} — MV33 Helmet Archive</title><meta name="description" content="{e['zh']} / Max Verstappen interactive 3D helmet showcase"><link rel="icon" id="mv-favicon" type="image/svg+xml" href="/max/favicon-light.svg"><link rel="stylesheet" href="/helmet-page.css?v={csshash}"><link rel="stylesheet" href="/helmet-page-nav.css?v={navcsshash}"><style>.transition-w{{position:fixed;inset:0;z-index:9999;background:#ef6b19}}.mv-intro-poster{{position:absolute;inset:0;display:grid;place-items:center}}.mv-intro-poster svg{{display:block;width:min(30vw,210px);height:auto}}.mv-intro{{position:absolute;inset:0;width:100%;height:100%}}{loader_css}</style><script src="/intro.js?v={introhash}"></script><script src="/page-transition.js?v={transitionhash}"></script><script type="importmap">{{"imports":{{"three":"/vendor/three/three.module.js"}}}}</script></head>
<body data-mv-subpage="helmets/{e['id']}" data-mv-standalone="3d-helmet"><div class="transition-w"><div class="mv-intro-poster">{logo}</div></div><script>window.mv33Transition.mount();window.addEventListener("mv33:helmet-page-ready",()=>window.mv33Transition.reveal(),{{once:true}});setTimeout(()=>window.mv33Transition.reveal({{force:true}}),8000);</script><header class="edition-nav"><a class="edition-brand" href="/" data-taxi-ignore="" aria-label="MV33 首页"><img src="/max/mv-orange.svg" alt="MV"><span>MAX<br>VERSTAPPEN</span></a><nav aria-label="头盔版本 / Helmet editions">{edition_links}</nav><div class="edition-nav-actions"><a class="edition-back-link" href="/helmets/" data-taxi-ignore="">← ALL HELMETS</a><a class="home-link" href="/" data-taxi-ignore="">HOME ↗</a><button type="button" class="edition-menu-btn" data-edition-menu-toggle="" aria-expanded="false" aria-controls="edition-menu" aria-label="Open menu / 打开菜单"><span>MENU</span><span class="edition-menu-bars" aria-hidden="true"><span></span><span></span></span></button></div></header>
<div class="edition-menu-drawer" id="edition-menu" data-edition-menu="" hidden><div class="edition-menu-top"><a class="edition-brand" href="/" data-taxi-ignore=""><img src="/max/mv-orange.svg" alt="MV"><span>MAX<br>VERSTAPPEN</span></a><button type="button" class="edition-menu-close" data-edition-menu-close="" aria-label="Close menu / 关闭菜单">CLOSE ×</button></div><div class="edition-menu-grid"><ul class="edition-menu-list">{menu_items}</ul><div class="edition-menu-meta"><p class="edition-menu-eyebrow">3D INTERACTIVE EDITIONS / 独立三维头盔</p><div class="edition-menu-editions">{edition_links}</div></div></div><div class="edition-menu-foot"><span>MV33 — Unofficial non-commercial Max Verstappen fan study.</span><div><a href="/legal/terms-conditions/" data-taxi-ignore="">About &amp; Credits</a> · <a href="/legal/privacy-policy/" data-taxi-ignore="">Privacy</a> · <a href="/assets.html" data-taxi-ignore="">Asset library ↗</a></div></div></div>
<main><section class="edition-hero" aria-labelledby="edition-title"><div class="edition-title"><p class="eyebrow">{e['eyebrow']}</p><h1 id="edition-title">{e['title']}</h1><p class="edition-zh">{e['zh']}</p></div><span class="edition-year" aria-hidden="true">{e['year']}</span><div class="model-stage"><img class="model-fallback" src="{e['poster']}" alt="{e['zh']} 正面摄影"><canvas id="helmet-canvas" tabindex="0" aria-label="可交互三维头盔。拖动旋转，方向键转动，Home 恢复正面。"></canvas><p id="model-status" role="status">LOADING HELMET / 正在加载头盔</p></div><div class="model-controls" aria-label="三维视角"><div class="view-controls"><button data-view="front" aria-pressed="true">FRONT</button><button data-view="left" aria-pressed="false">LEFT</button><button data-view="right" aria-pressed="false">RIGHT</button><button data-view="back" aria-pressed="false">BACK</button></div><button id="wireframe" aria-pressed="false">WIREFRAME / 线框</button></div><p class="interaction-hint">DRAG TO ROTATE · SCROLL TO ZOOM<span>拖动旋转 · 滚轮缩放</span></p><a class="hero-scroll" href="#details">EXPLORE THE DETAILS ↓</a></section>
<section class="edition-story" id="details"><p class="eyebrow">THE DETAILS / 设计细节</p><h2>{e['story']}</h2><div class="story-copy"><p>{e['body']}</p><p lang="zh-CN">{e['bodyZh']}</p><p class="model-note">三维展示由独立创作者网格结合多视角摄影重建，局部涂装与真实头盔可能有差异。下方保留原始摄影供对照。</p></div></section><section class="edition-gallery" aria-label="官方多角度摄影">{gallery}</section>
<footer class="edition-footer"><a class="next-edition" href="/helmets/{other['id']}/" data-taxi-ignore=""><span>NEXT HELMET / 下一款</span><strong>{other['name']} ↗</strong></a><div class="credits"><p>“<a href="https://skfb.ly/pEDBZ" target="_blank" rel="noopener">Helmet Redbull - Max Verstappen</a>” by <a href="https://sketchfab.com/Fabianmml" target="_blank" rel="noopener">Maubian</a> / <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>. Adapted: scale, web textures and edition livery reconstruction.</p><p>Photography: Verstappen.com / David Klopman; 2023 product photography via Red Bull Shop. <a href="{e['source']}" target="_blank" rel="noopener">Photo source ↗</a></p><p>MV33 — An unofficial, non-commercial fan study. <a href="/helmets/" data-taxi-ignore="">All helmets</a> · <a href="/assets.html" data-taxi-ignore="">Asset library ↗</a></p></div></footer></main><script type="application/json" id="helmet-edition">{config}</script><script src="/helmet-page-nav.js?v={navjshash}" defer></script><script type="module" src="/helmet-page.js?v={jshash}"></script></body></html>'''
        dest = directory / 'index.html'
        dest.write_text(html)
        built.append(dest)
    return built


if __name__ == '__main__':
    build_helmet_pages()
    print('Built two standalone 3D helmet edition routes (zero engine.js)')
