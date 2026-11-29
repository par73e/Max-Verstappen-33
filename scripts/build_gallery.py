"""Build a browsable source-backed contact sheet from the asset inventory."""
import html
import hashlib
import json
from theme import theme_colors
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
data=json.loads((ROOT/'max-assets.json').read_text())
records=json.loads((ROOT/'assets-manifest.json').read_text())
sources={r.get('path'):r.get('source',r.get('url','https://www.verstappen.com/')) for r in records}
out=['''<!doctype html><html lang="zh-CN" data-wf-domain="mv33.par73e.cn"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MV33 · 素材库</title><style>body{background:#101b30;color:#f4f6fa;font:15px/1.6 system-ui,sans-serif;margin:0;padding:40px max(20px,5vw)}h1{font-size:48px;line-height:1;margin:20px 0}h2{margin-top:65px;font-size:28px}main{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:30px 20px}figure{margin:0;min-width:0}img{width:100%;height:230px;object-fit:contain;background:#f4f6fa}figcaption{margin-top:8px;font-size:12px;overflow-wrap:anywhere}a{color:#ef6b19;text-underline-offset:4px}.actions{display:flex;gap:18px;margin-top:6px}header p{max-width:65ch;color:#d8e1ed}@media(max-width:800px){main{grid-template-columns:repeat(2,minmax(0,1fr))}img{height:170px}h1{font-size:36px}}</style><header><a href="/">← 首页 / Home</a><h1>MV33 ASSET LIBRARY</h1><p>原始图片、候选素材与来源索引。全站头盔档案收录 12 顶 2015–2026 赛季官方头盔（含 2 顶交互式 3D 重建）及多视角赛事摄影，所有原始文件保持不变。</p></header>''']
def card(path,title,source):
    return f'<figure><a href="{html.escape(path)}" target="_blank"><img src="{html.escape(path)}" alt="{html.escape(title)}" loading="lazy"></a><figcaption>{html.escape(title)}<br>{html.escape(path)}<div class="actions"><a href="{html.escape(source)}" target="_blank" rel="noopener noreferrer">来源 / Source ↗</a><a href="{html.escape(path)}" download>原图 / Download</a></div></figcaption></figure>'
groups=[('人物与标识 / Portrait & identity',[(data['portrait'],'Historical F1 portrait extraction'),('/max/portrait-studio-source.jpg','Current hero · source studio portrait'),('/max/footer-max-worn-2024.png','Footer · AI-assisted cutout of Red Bull Racing helmet reveal portrait'),('/max/portrait-studio-alpha.png','Current hero · opacity extraction'),('/max/portrait-studio-depth.png','Current hero · inferred relative depth'),('/max/portrait-front-source.png','Original front portrait'),('/max/helmet-2023-front-cutout.png','2023 front helmet cutout'),(data['logo'],'MV 标识'),('/max/signature.png','Max 签名')]),
        ('Orange Tribute 2024 / 荷兰站橙色款',[(f'/max/orange-2024-{i:02d}.jpg','Orange Tribute 2024 · Official photography') for i in range(9)]),
        ('赛事照片 / Editorial photography',[(p['path'],p.get('alt') or 'Max Verstappen') for p in data['photos']]),
        ('官方头盔商品图 / Helmet product photography',[(p,h['title']) for h in data['helmets'] if len(h['images'])>1 for p in h['images']]),
        ('头盔档案候选 / Helmet archive candidates',[(p,h['title']) for h in data['helmets'] if len(h['images'])==1 for p in h['images']]),
        ('横幅与补充素材 / Banners',[(p['path'],p.get('alt') or 'Official banner') for p in data['banners']])]
out.append('<h2>三维头盔 / 3D helmets</h2><p><a href="/helmets/season-2023/">2023 Season ↗</a> · <a href="/helmets/zandvoort-2024/">Zandvoort 2024 ↗</a></p><p>“<a href="https://skfb.ly/pEDBZ">Helmet Redbull - Max Verstappen</a>” by Maubian / <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Edition pages: geometry normalized; UVs and liveries reconstructed from the credited photographs. Approximation, not an official scan.<br>Homepage hero and scroll scenes: OFF+BRAND reference geometry (the reference site’s helmet-21.glb) with Max’s 2023 livery reconstructed from the credited photographs into its UVs (scripts/bake_source_fit_helmet.py); the standalone edition pages use Maubian’s mesh. 首页与滚动场景采用 OFF+BRAND 参考几何与摄影重建的 2023 涂装。</p>')
seen=set()
for title,items in groups:
    out.append('<h2>'+html.escape(title)+'</h2><main>')
    for path,label in items:
        if path in seen:continue
        seen.add(path);out.append(card(path,label,sources.get('public'+path,'https://www.verstappen.com/')))
    out.append('</main>')
# Unified MV33 Orange (#ef6b19) + Dark Navy (#101b30) loader matching all other routes.
loader_css=(ROOT/'public/loader.css').read_text()
logo='''<div class="mv-loader-breath" aria-hidden="true"><span class="mv-loader-piece mv-loader-right"><svg viewBox="0 0 674 336"><path fill="#101b30" d="M561.703 156.65L673.914 268.775H449.493Z"/></svg></span><span class="mv-loader-piece mv-loader-left"><svg viewBox="0 0 674 336"><path fill="#101b30" d="M112.21 156.65L224.747 268.775H0Z"/></svg></span><span class="mv-loader-piece mv-loader-core"><svg viewBox="0 0 674 336"><path fill="#101b30" d="M336.957 335.725L0 0L213.33 33.475L336.957 156.65L460.584 33.475L673.914 0Z"/></svg></span></div><span class="mv-loader-label" aria-hidden="true">MAX VERSTAPPEN</span>'''
intro_hash=hashlib.sha256((ROOT/'public/intro.js').read_bytes()).hexdigest()[:12]
transition_hash=hashlib.sha256((ROOT/'public/page-transition.js').read_bytes()).hexdigest()[:12]
loader_style='<style>.transition-w{position:fixed;inset:0;z-index:9999;background:#ef6b19}.mv-intro-poster{position:absolute;inset:0;display:grid;place-items:center}.mv-intro-poster svg{display:block;width:min(30vw,210px);height:auto}.mv-intro{position:absolute;inset:0;width:100%;height:100%}'+loader_css+'</style><script src="/intro.js?v='+intro_hash+'"></script><script src="/page-transition.js?v='+transition_hash+'"></script>'
loader_body='<div class="transition-w"><div class="mv-intro-poster">'+logo+'</div></div><script>window.mv33Transition.mount();window.addEventListener("DOMContentLoaded",()=>window.mv33Transition.reveal());</script>'
out[0]=out[0].replace('<header>',loader_style+loader_body+'<header>',1)
out.append('</html>');(ROOT/'public/assets.html').write_text(theme_colors(''.join(out)))
print('Built asset gallery:',len(seen),'files')
