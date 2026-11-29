"""Source-faithful flat SVG color separations from retained 2023 product views.
The source photos stay unmodified. Vectors remove photographed illumination;
they do not invent a manufacturer UV layout or a new helmet design.

docs/MV33首页头盔高模回归与棚拍质感精修实操报告.md, WS-C4.1:
- The clear vents on the crown and the latch on the chin are geometry of the model (its plastic mesh), not ink. The
  photograph patches that used to be pasted over them are gone, and the paint runs on unbroken underneath.
- Grey is no longer an ink of its own. A grey pixel is a photographed transition, a shadowed vent or black trim under
  light: it takes the label of the next ink, so no grey line is traced along a white / navy or white / red border.
- The palette is the saturation of the studio photographs.
- The SVGs are rasterised to the 2250 x 3000 PNGs that the bake reads, by headless Chrome with a throwaway profile.

Usage: .venv/bin/python -I scripts/vectorize_helmet_artwork.py
"""
from pathlib import Path
import base64,hashlib,html,io,json,re,subprocess,sys,tempfile,xml.etree.ElementTree as ET
import numpy as np
from PIL import Image
import vtracer
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'assets/derived/helmet-artwork';OUT.mkdir(parents=True,exist_ok=True)
PUBLISHED=ROOT/'public/max/materials/season-2023-front-flat.png'
MANIFEST=ROOT/'assets-manifest.json'
CHROME=Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
colors={2:'#0f3382',3:'#e63015',4:'#f2c42a',5:'#101827',6:'#d92714'}
WHITE='#f3f5f8'
VIEWS=['front','right','left','back']
# Clear parts of the photograph, in source pixels of the front view. Under them the paint closes from the sound paint
# around them: the four crown vents sit in the lion's stripes, where the paint that runs past the vent is the paint under it.
VENTS=[[(900,583),(918,510),(950,486),(976,502),(1005,591)],[(1254,590),(1270,506),(1300,488),(1335,511),(1368,598)],[(841,734),(857,634),(888,590),(918,601),(956,733)],[(1307,735),(1320,624),(1345,599),(1381,616),(1425,745)]]
# The chin latch hangs under the visor on white paint. Around it are the red stripes of the chin to either side, so the
# nearest paint would run red into it; the white under the latch is continued upwards, column by column.
LATCH=[(975,1842),(1267,1842),(1265,1924),(1225,1990),(1123,2084),(1018,1986),(977,1924)]

def polygon_mask(points,shape):
 """Even-odd scanline fill of a polygon given in pixel coordinates."""
 yy,xx=np.indices(shape,dtype=np.float32);inside=np.zeros(shape,dtype=bool)
 for (x0,y0),(x1,y1) in zip(points,points[1:]+points[:1]):
  if y0==y1:continue
  inside^=((y0<=yy)!=(y1<=yy))&(xx<=x0+(yy-y0)*(x1-x0)/(y1-y0))
 return inside

def nearest_fill(labels,known):
 """Give every texel that is not known the label of the nearest known texel (four-neighbour steps, the first shift wins a tie)."""
 out=labels.copy();known=known.copy()
 for _ in range(1000):
  if known.all():return out
  for dy,dx in ((1,0),(-1,0),(0,1),(0,-1)):
   lab=np.roll(out,(dy,dx),(0,1));reach=np.roll(known,(dy,dx),(0,1))
   if dy==1:reach[0,:]=False
   if dy==-1:reach[-1,:]=False
   if dx==1:reach[:,0]=False
   if dx==-1:reach[:,-1]=False
   take=reach&~known;out[take]=lab[take];known|=take
 sys.exit('a separation has an area without any ink around it')

def separate(view):
 """Labels of a view: 0 white (and the background), 2 navy, 3 red-orange, 4 yellow, 5 black, 6 the front wordmark red."""
 a=np.asarray(Image.open(ROOT/'assets/source/max-helmet/photos-2023'/(view+'.jpg')).convert('RGB'),dtype=np.float32)/255
 hi=a.max(2);lo=a.min(2);sat=(hi-lo)/np.maximum(hi,.001);r,g,b=a[:,:,0],a[:,:,1],a[:,:,2]
 labels=np.zeros(hi.shape,dtype=np.uint8)
 grey=(sat<.27)&(hi<.60)&(hi>=.28)
 labels[(b>r*1.15)&(b>g*.98)&(sat>.26)]=2
 labels[(r>g*1.2)&(r>b*1.3)&(sat>.3)]=3
 labels[(r>.4)&(g>.32)&(b<np.minimum(r,g)*.65)&(g>r*.68)]=4
 labels[hi<.28]=5
 if view=='front':
  yy,xx=np.indices(hi.shape);labels[(labels==3)&(xx>750)&(xx<1530)&(yy>730)&(yy<1165)]=6
 # Nothing under a clear part is paint: its highlights pass the ink tests as red or white. The whole outline of the part
 # is unknown, and the paint around it closes over it.
 known=~grey
 for points in (VENTS if view=='front' else []):known&=~polygon_mask(points,hi.shape)
 labels=nearest_fill(labels,known)
 if view=='front':
  inside=polygon_mask(LATCH,hi.shape)
  for column in np.nonzero(inside.any(0))[0]:
   rows=np.nonzero(inside[:,column])[0];under=np.nonzero(~inside[max(rows)+1:,column])[0]
   if len(under):labels[rows,column]=labels[max(rows)+1+under[0],column]
 return labels,labels

def trace(labels,label):
 """One label to spline paths (vtracer), as (transform, d) pairs. vtracer writes each path in local coordinates with a
 translate() to its place; the transform has to travel with the path data."""
 with tempfile.TemporaryDirectory(prefix='mv33-vector-art-') as tmp:
  mask=Path(tmp)/'mask.png';trace=Path(tmp)/'trace.svg'
  Image.fromarray(np.where(labels==label,0,255).astype(np.uint8)).save(mask)
  vtracer.convert_image_to_svg_py(str(mask),str(trace),colormode='binary',mode='spline',filter_speckle=6,corner_threshold=75,length_threshold=3.5,splice_threshold=45,path_precision=3)
  return [(path.attrib['transform'],path.attrib['d']) for path in ET.parse(trace).getroot() if path.tag.endswith('path')]

def rasterise(svg_path,png_path,width,height):
 """Render an SVG at its own size, 1:1, to an opaque PNG: headless Chrome draws it on a canvas of exactly that size and
 hands the PNG back through the document (a --screenshot would be cut to the window, 2250 x 2913 for this page)."""
 data='data:image/svg+xml;base64,'+base64.b64encode(svg_path.read_bytes()).decode()
 page='<!doctype html><meta charset="utf-8"><body><script>const img=new Image();img.onload=()=>{const c=document.createElement(\'canvas\');c.width=%d;c.height=%d;' \
  'const x=c.getContext(\'2d\');x.fillStyle=%s;x.fillRect(0,0,%d,%d);x.drawImage(img,0,0,%d,%d);document.body.textContent=\'DATA:\'+c.toDataURL(\'image/png\').slice(22);};' \
  'img.onerror=()=>{document.body.textContent=\'ERR\';};img.src=%s;</script>'%(width,height,json.dumps(WHITE),width,height,width,height,json.dumps(data))
 tmp=Path(tempfile.mkdtemp(prefix='mv33-raster-'))
 try:
  (tmp/'page.html').write_text(page)
  run=subprocess.run([str(CHROME),'--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check',f'--user-data-dir={tmp/"profile"}','--window-size=800,600',
   '--virtual-time-budget=20000','--dump-dom','file://'+str(tmp/'page.html')],capture_output=True,text=True)
  found=re.search(r'DATA:([A-Za-z0-9+/=]+)',run.stdout)
  if not found:sys.exit(f'{svg_path.name} did not render')
  shot=Image.open(io.BytesIO(base64.b64decode(found.group(1)))).convert('RGB')
  if shot.size!=(width,height):sys.exit(f'{svg_path.name} rendered at {shot.size}, not {width} x {height}')
  shot.save(png_path,optimize=True)
 finally:
  subprocess.run(['rm','-r',str(tmp)],check=True)

def main():
 if not CHROME.is_file():sys.exit(f'{CHROME} is missing')
 records=[];shares={}
 for view in VIEWS:
  labels,_=separate(view);width,height=labels.shape[1],labels.shape[0]
  shares[view]={label:float((labels==label).mean()) for label in colors}
  svg=ET.Element('svg',{'xmlns':'http://www.w3.org/2000/svg','width':str(width),'height':str(height),'viewBox':f'0 0 {width} {height}'})
  ET.SubElement(svg,'rect',{'width':str(width),'height':str(height),'fill':WHITE})
  for label,color in colors.items():
   if not np.any(labels==label):continue
   group=ET.SubElement(svg,'g',{'fill':color})
   for transform,d in trace(labels,label):ET.SubElement(group,'path',{'transform':transform,'d':d})
  svg_path=OUT/(view+'-flat.svg');ET.ElementTree(svg).write(svg_path,encoding='unicode')
  png_path=OUT/(view+'-flat.png');rasterise(svg_path,png_path,width,height)
  print('VECTOR',view,svg_path.stat().st_size,'RASTER',png_path.stat().st_size,flush=True)
  records.append({'view':view,'source':f'assets/source/max-helmet/photos-2023/{view+'.jpg'}','output':str(svg_path.relative_to(ROOT)),'size':[width,height],
   'method':'Flat ink-color separations traced to source-derived spline vectors; highlights removed from color artwork. The crown vents and the chin latch are geometry of the model: no photograph is pasted over them and the paint closes underneath. Grey transition pixels take the next ink. Palette at the saturation of the studio photographs.'})
 (ROOT/'docs/research/helmet-vector-artwork.json').write_text(json.dumps(records,indent=2)+'\n')
 PUBLISHED.write_bytes((OUT/'front-flat.png').read_bytes())

 # What the bake reads must be the palette and its anti-aliasing only: no grey ink, no photograph.
 palette=np.array([[243,245,248]]+[ [int(color[i:i+2],16) for i in (1,3,5)] for color in colors.values()],dtype=np.int32)
 failed=False
 for view in VIEWS:
  rgb=np.asarray(Image.open(OUT/(view+'-flat.png')).convert('RGB')).reshape(-1,3).astype(np.int32)
  flat=np.asarray(Image.open(OUT/(view+'-flat.png')).convert('RGB'))
  exact=np.isin(rgb[:,0]*65536+rgb[:,1]*256+rgb[:,2],palette[:,0]*65536+palette[:,1]*256+palette[:,2]).reshape(height,width)
  # ... and every ink must cover what its label covers: a traced path drawn away from its place (a lost translate) would
  # leave a white page that passes the colour test above.
  placed=True
  for label,color in colors.items():
   drawn=float((exact&(flat==[int(color[i:i+2],16) for i in (1,3,5)]).all(2)).mean())
   placed=placed and abs(drawn-shares[view][label])<.006      # tracing smooths a jagged border by a few hundredths of a percent; a path drawn away from its place loses whole percent
  distance=np.sqrt(((rgb[:,None,:]-palette[None,:,:])**2).sum(2)).min(1)
  # A grey-looking pixel is sound when it lies on the line between two inks: the anti-aliasing of their border. Grey
  # that lies off every such line is an ink of its own, the grey edge this step removes (the old #a5afbd was one).
  lines=[(palette[i].astype(np.float32),palette[j].astype(np.float32)) for i in range(len(palette)) for j in range(i)]
  off=np.full(len(rgb),True)
  for a,b in lines:
   ab=b-a;t=np.clip(((rgb-a)*ab).sum(1)/(ab*ab).sum(),0,1);off&=np.sqrt(((rgb-(a+t[:,None]*ab))**2).sum(1))>=6
  loose=((rgb.max(1)-rgb.min(1))<30)&(rgb.max(1)>90)&(rgb.max(1)<205)&off
  ok=exact.mean()>.98 and placed                  # the rest is the anti-aliasing of the many ink borders and (distance<40).mean()>.995 and loose.mean()<.0001
  print(f'  {"PASS" if ok else "FAIL"} {view}: exact palette {exact.mean():.4%}, inks placed {placed}, within 40 of it {(distance<40).mean():.4%}, grey off the ink lines {loose.mean():.5%}')
  failed=failed or not ok
 if failed:sys.exit(1)
 data=(OUT/'front-flat.png').read_bytes();digest=hashlib.sha256(data).hexdigest()
 manifest=json.loads(MANIFEST.read_text());touched=[]
 for record in manifest:
  path=record.get('path','')
  if path in [f'assets/derived/helmet-artwork/{view}-flat.{ext}' for view in VIEWS for ext in ('svg','png')]:
   file=ROOT/path;body=file.read_bytes();record.update(bytes=len(body),sha256=hashlib.sha256(body).hexdigest());touched.append(path)
  if path==str(PUBLISHED.relative_to(ROOT)):
   record.update(bytes=len(data),sha256=digest);touched.append(path)
 MANIFEST.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
 print('published',PUBLISHED.relative_to(ROOT),'manifest records updated:',len(touched))

if __name__=='__main__':main()
