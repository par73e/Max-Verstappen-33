"""Shell bake views of the 2023 livery (docs/MV33首页头盔高模回归与棚拍质感精修实操报告.md, WS-C4.2).

The bake projects the flat separations onto the shell. The visor opening of the model sits a little lower than the one of
the photographed helmet, so the top of the visor assembly (the navy-black ORACLE band, the white "Mobil 1" plates, the
lens) was baked into the lip of the brow above the visor: the jagged dark-grey seam above the visor.

A shell view is the separation with the top of that assembly covered by the paint above it: in every column, from the
top of the black band down COVER rows take the paint that stands ABOVE rows over the band. The plates of "Mobil 1" are
white shell paint and are left as they are. The visor bake and season-2023-visor-banner.webp do not read these views.

Usage: .venv-maps/bin/python -I scripts/build_shell_bake_views.py
Writes assets/derived/helmet-artwork/shell/{front,right,left}-shell.png.
"""
from pathlib import Path
import hashlib,json,sys
import cv2,numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'assets/derived/helmet-artwork';OUT=ART/'shell';OUT.mkdir(parents=True,exist_ok=True)
BLACK=np.array([16,24,39]);TOLERANCE=60
WINDOWS={'front':(1100,1450),'right':(1050,1450),'left':(1050,1450)}      # rows of the image in which the band lies
MIN_RUN,ABOVE,COVER=90,15,45

def band_top(path,window):
 """Per column, the first row of the black band, or -1 where the column has no band."""
 a=np.asarray(Image.open(path).convert('RGB'),dtype=np.int32)
 black=(np.abs(a-BLACK).sum(2)<TOLERANCE).astype(np.uint8)
 mask=np.zeros_like(black);mask[window[0]:window[1]]=black[window[0]:window[1]]
 # The white letters cut the band into pieces: close them, then keep the largest piece, the band itself (the dark trim
 # at the sides and the bottom of the helmet are separate pieces, or thin).
 closed=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(61,61)))
 count,labels,stats,_=cv2.connectedComponentsWithStats(closed,8)
 if count<2:sys.exit(f'{path.name}: no black band')
 band=labels==(1+int(np.argmax(stats[1:,4])))
 top=np.full(band.shape[1],-1)
 for column in range(band.shape[1]):
  rows=np.nonzero(band[:,column])[0]
  if len(rows):top[column]=rows[0]
 return top

def main():
 records={}
 for view,window in WINDOWS.items():
  source=ART/(view+'-flat.png');top=band_top(source,window)
  covered=top>=0
  # A column of the band without a neighbour that has one is a spur of the closing: it needs the paint of the columns
  # next to it, so the top is continued from the nearest column of the band.
  columns=np.nonzero(covered)[0]
  if not len(columns):sys.exit(f'{view}: no band')
  for column in range(columns.min(),columns.max()+1):
   if top[column]<0:
    left=column-1
    while left>=0 and top[left]<0:left-=1
    right=column+1
    while right<len(top) and top[right]<0:right+=1
    top[column]=top[left if left>=0 else right]
  a=np.asarray(Image.open(source).convert('RGB'))
  out=a.copy();height=a.shape[0]
  for column in range(columns.min(),columns.max()+1):
   start=top[column];out[start:min(height,start+COVER),column]=a[max(0,start-ABOVE),column]
  path=OUT/(view+'-shell.png');Image.fromarray(out).save(path,optimize=True)
  changed=int((np.abs(out.astype(np.int32)-a.astype(np.int32)).sum(2)>0).sum())
  print(f'{view}: band in columns {columns.min()}..{columns.max()}, rows {int(top[columns].min())}..{int(top[columns].max())}, covered {changed} px, {path.stat().st_size} B')
  if changed<1000:sys.exit(f'{view}: nothing was covered')
  records[str(path.relative_to(ROOT))]={'source':str(source.relative_to(ROOT)),'bandColumns':[int(columns.min()),int(columns.max())],'coveredPixels':changed}
 (OUT/'shell-views.json').write_text(json.dumps(records,indent=2)+'\n')

if __name__=='__main__':main()
