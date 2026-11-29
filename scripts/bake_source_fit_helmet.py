"""Bake clean de-lit Max 2023 vector separations (+ top Dutch Lion crown) and Zandvoort 2024
views into the retained reference UVs (helmet-21.glb), plus physically based roughness/metallic maps.
The original geometry and UVs remain unchanged.

Usage: blender -b --python scripts/bake_source_fit_helmet.py [-- <edition>:<part> ...]
Without a selection every map below is baked; a selection re-bakes only those maps and keeps the
other records in docs/research/source-fit-baking.json.

docs/MV33首页头盔高模回归与棚拍质感精修实操报告.md, WS-C4.2/4.3:
- The season-2023 shell reads the shell bake views (scripts/build_shell_bake_views.py): the top of the visor assembly
  is covered by the paint above it, so none of it lands on the lip of the brow.
- The top view owns the cap of the crown only (z_dir 0.76 to 0.88); lower, its white surround cut white wedges out of the
  side "Player 0.0" lettering.
- The horizontal views blend wider (power 20, floor 0.01), so the dead zone between the +/-42 and the 180 views fills.
- The red-orange and the yellow of top-flat.png are moved to the palette of the separations, in memory; the file stays.
"""
import bpy,math,json,sys
from pathlib import Path
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
only={tuple(v.split(':')) for v in sys.argv[sys.argv.index('--')+1:]} if '--' in sys.argv else None
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(ROOT/'public/gl/models/helmet-21.glb'))
objects=[o for o in bpy.context.scene.objects if o.type=='MESH']
for o in objects:
 matrix=o.matrix_world.copy()
 for v in o.data.vertices:v.co=matrix@v.co
 o.parent=None;o.matrix_world.identity()
points=[v.co.copy() for o in objects for v in o.data.vertices]

# Angles are camera positions around the helmet: 0 is frontal, positive is right.
# For season-2023, 2250x3000 clean flat separations scale boxes by 2.5x from 900x1200.
S=2.5
views={
 'season-2023':[
  (ROOT/'assets/derived/helmet-artwork/shell/front-shell.png',0,(102*S,195*S,795*S,1005*S)),
  (ROOT/'assets/derived/helmet-artwork/shell/right-shell.png',42,(85*S,220*S,820*S,940*S)),
  (ROOT/'assets/derived/helmet-artwork/shell/left-shell.png',-42,(85*S,220*S,820*S,940*S)),
  (ROOT/'assets/derived/helmet-artwork/back-flat.png',180,(110*S,195*S,790*S,1005*S)),
  (ROOT/'assets/derived/helmet-artwork/top-flat.png','top',(255,35,680,590)),
 ],
 'zandvoort-2024':[
  (ROOT/'public/max/orange-2024-04.jpg',30,(205,50,710,590)),
  (ROOT/'public/max/orange-2024-03.jpg',-40,(180,55,740,575)),
  (ROOT/'public/max/orange-2024-05.jpg',80,(150,65,765,570)),
  (ROOT/'public/max/orange-2024-06.jpg',180,(240,50,695,590)),
  (ROOT/'public/max/orange-2024-07.jpg',140,(190,50,735,565)),
  (ROOT/'public/max/orange-2024-08.jpg','top',(255,35,680,590)),
 ]
}
# season-2023 only. The photos were taken from slightly different positions than their boxes assume. The +/-42
# degree photos sit about 3.8 degrees further towards the side, with the helmet ~1.2% of the image width off-centre
# and ~2% of the image height lower. Unregistered, the views disagreed by more than a speed line's width at their
# seams, so the cos^64 blends doubled the speed lines next to the wordmark, broke the "B" of the side "Red Bull"
# and stepped the navy side panel. OFFSETS is the per-view registration (photo azimuth delta in degrees, box shift
# du dv in normalised image units) fitted by agreement between neighbouring views on the shell: the sides against
# the front on the crown (azimuth 23-49); it was cross-checked against the top view. It moves the mapping axes
# only; the weights keep the nominal directions. The registration fades out with the angle from a view's nominal
# direction: full within FADE[0] degrees, gone from FADE[1] degrees round (60 from the +/-42 views is 102 from the
# front). Past that every view, the back view included, keeps its first-bake reading, so the side/back seam and the
# rear crown are unchanged from the first bake: its artwork tails are drawn for that reading, and re-registering the
# back view exposed cut-off letter strokes there. That seam (the cut "B" on the +x side, the thin-stroke "d" on -x)
# stays a known limitation. A perspective photo camera was tried and rejected: it breaks
# the front brow/visor registration that the glass banner and the shell decals depend on. FRONT_GATE then keeps the
# front view owning the crown out to 32 degrees and hands over to the side views by 37: the side copy of the
# wordmark is lighter than the front copy, so blending them ghosts the letters. Below GATE_HEIGHT (ORACLE visor
# strip, chin) the original weighting is kept.
OFFSETS={'season-2023':{42:(3.75,0.01188,-0.02256),-42:(-3.84375,-0.01188,-0.02006)}}
FADE=(8.0,60.0)
FRONT_GATE=(32.0,37.0)
GATE_HEIGHT=(0.0145,0.0165)
TOP_GATE=(0.76,0.88)                              # z_dir below which the top view weighs nothing (season-2023 shell)
HORIZONTAL={'season-2023':(0.01,20),'zandvoort-2024':(0.3,64)}   # floor and power of the horizontal views
# Colours of top-flat.png as drawn, and the inks of the separations they stand for.
TOP_PAL={(255,77,33):(230,48,21),(229,59,36):(217,39,20),(255,224,0):(242,196,42)}

scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=1
scene.render.bake.use_pass_direct=False;scene.render.bake.use_pass_indirect=False;scene.render.bake.margin=16
outdir=ROOT/'public/max/materials/source-fit';outdir.mkdir(parents=True,exist_ok=True)
metadata=[]
baked={(edition,obj.name) for edition in views for obj in objects}
if only:baked&=only

def aligned(image,palette):
 """A copy of an 8-bit sRGB image in which some exact colours are replaced by others. Blender hands the pixels of such
 an image over in linear light; the matching and the replacement are done there, and the copy is written back as linear
 floats of an sRGB image, which is what the bake samples."""
 import numpy as np
 w,h=image.size;px=np.array(image.pixels[:],dtype=np.float32).reshape(h,w,4)
 def linear(c):
  c=np.array(c,dtype=np.float32)/255;return np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
 out=px.copy()
 for drawn,ink in palette.items():
  here=np.abs(px[...,:3]-linear(drawn)).max(2)<2/255;out[...,:3][here]=linear(ink)
 if (out[...,:3]!=px[...,:3]).any():
  copy=bpy.data.images.new(image.name+'-aligned',width=w,height=h,alpha=False);copy.pixels=out.reshape(-1).tolist();copy.colorspace_settings.name='sRGB'
  return copy
 return image

def mathnode(nodes,links,op,a,b=None):
 n=nodes.new('ShaderNodeMath');n.operation=op
 for idx,v in enumerate([a,b] if b is not None else [a]):
  if hasattr(v,'node'):links.new(v,n.inputs[idx])
  else:n.inputs[idx].default_value=v
 return n.outputs[0]

for edition,photos in views.items():
 for obj in objects:
  if only and (edition,obj.name) not in only:continue
  if obj.name not in (['helmet','glass'] if edition=='season-2023' else ['helmet']):continue
  # Visor for season-2023 keeps photographic source-fit glass backup; shell gets full 6-way clean bake.
  use_photos=photos
  if edition=='season-2023' and obj.name=='glass':
   use_photos=[
    (ROOT/'public/max/helmet-04-02.jpg',0,(102,195,795,1005)),
    (ROOT/'public/max/helmet-04-00.jpg',42,(85,220,820,940)),
    (ROOT/'public/max/helmet-04-01.jpg',-42,(85,220,820,940)),
    (ROOT/'public/max/helmet-04-03.jpg',180,(110,195,790,1005)),
   ]
  mat=bpy.data.materials.new(edition+'-'+obj.name);mat.use_nodes=True;n=mat.node_tree.nodes;l=mat.node_tree.links;n.clear()
  geo=n.new('ShaderNodeNewGeometry')
  dir3d=n.new('ShaderNodeVectorMath');dir3d.operation='NORMALIZE';l.new(geo.outputs['Position'],dir3d.inputs[0])
  horiz_vec=n.new('ShaderNodeVectorMath');horiz_vec.operation='MULTIPLY';l.new(geo.outputs['Position'],horiz_vec.inputs[0]);horiz_vec.inputs[1].default_value=(1,1,0)
  dir2d=n.new('ShaderNodeVectorMath');dir2d.operation='NORMALIZE';l.new(horiz_vec.outputs['Vector'],dir2d.inputs[0])
  colors=[];weights=[]
  for filepath,angle,box in use_photos:
   is_top=(angle=='top')
   direction=Vector((0,0,1)) if is_top else Vector((math.sin(math.radians(angle)),-math.cos(math.radians(angle)),0))
   shift=OFFSETS.get(edition,{}).get(angle,(0.0,0.0,0.0))
   registered=any(shift) and not is_top
   if registered:
    fdot=n.new('ShaderNodeVectorMath');fdot.operation='DOT_PRODUCT';l.new(dir2d.outputs['Vector'],fdot.inputs[0]);fdot.inputs[1].default_value=direction
    fade=n.new('ShaderNodeMapRange');fade.clamp=True;fade.interpolation_type='SMOOTHSTEP';l.new(fdot.outputs['Value'],fade.inputs['Value'])
    fade.inputs['From Min'].default_value=math.cos(math.radians(FADE[1]));fade.inputs['From Max'].default_value=math.cos(math.radians(FADE[0]))
   right=Vector((1,0,0)) if is_top else Vector((math.cos(math.radians(angle+shift[0])),math.sin(math.radians(angle+shift[0])),0))
   up=Vector((0,-1,0)) if is_top else Vector((0,0,1))
   coords=n.new('ShaderNodeCombineXYZ');im=bpy.data.images.load(str(filepath),check_existing=True);w,h=im.size
   if is_top and edition=='season-2023' and TOP_PAL:im=aligned(im,TOP_PAL)
   for axis,vec,imin,imax in [(0,right,box[0]/w,box[2]/w),(1,up,1-box[3]/h,1-box[1]/h)]:
    low=min(p.dot(vec) for p in points);high=max(p.dot(vec) for p in points)
    dot=n.new('ShaderNodeVectorMath');dot.operation='DOT_PRODUCT';l.new(geo.outputs['Position'],dot.inputs[0]);dot.inputs[1].default_value=vec
    k=(imax-imin)/(high-low);v=mathnode(n,l,'MULTIPLY_ADD',dot.outputs['Value'],k)
    v.node.inputs[2].default_value=imin-low*k+(shift[1] if axis==0 else shift[2])
    if registered:
     # Blend from the nominal reading of the same axis towards the registered one.
     vec0=Vector((math.cos(math.radians(angle)),math.sin(math.radians(angle)),0)) if axis==0 else up
     low0=min(p.dot(vec0) for p in points);high0=max(p.dot(vec0) for p in points)
     dot0=n.new('ShaderNodeVectorMath');dot0.operation='DOT_PRODUCT';l.new(geo.outputs['Position'],dot0.inputs[0]);dot0.inputs[1].default_value=vec0
     k0=(imax-imin)/(high0-low0);v0=mathnode(n,l,'MULTIPLY_ADD',dot0.outputs['Value'],k0);v0.node.inputs[2].default_value=imin-low0*k0
     v=mathnode(n,l,'ADD',mathnode(n,l,'MULTIPLY',mathnode(n,l,'SUBTRACT',v,v0),fade.outputs['Result']),v0)
    l.new(v,coords.inputs[axis])
   tex=n.new('ShaderNodeTexImage');tex.image=im;tex.extension='EXTEND';l.new(coords.outputs[0],tex.inputs['Vector']);colors.append(tex.outputs['Color'])
   dot=n.new('ShaderNodeVectorMath');dot.operation='DOT_PRODUCT'
   # Use 3D direction for top view, 2D horizontal direction for side/front/back views
   # with a smooth crown fade so the top Dutch Lion medallion owns the apex cleanly.
   if is_top:
    l.new(dir3d.outputs['Vector'],dot.inputs[0]);dot.inputs[1].default_value=direction
    positive=mathnode(n,l,'MAXIMUM',dot.outputs['Value'],0.25)
    weight=mathnode(n,l,'POWER',positive,110 if edition=='season-2023' else 64)
    if edition=='season-2023':
     weight=mathnode(n,l,'MULTIPLY',weight,14.0)
     if obj.name=='helmet':
      gate=n.new('ShaderNodeMapRange');gate.clamp=True;gate.interpolation_type='SMOOTHSTEP'
      l.new(dot.outputs['Value'],gate.inputs['Value']);gate.inputs['From Min'].default_value=TOP_GATE[0];gate.inputs['From Max'].default_value=TOP_GATE[1]
      weight=mathnode(n,l,'MULTIPLY',weight,gate.outputs['Result'])
   else:
    l.new(dir3d.outputs['Vector'] if edition!='season-2023' else dir2d.outputs['Vector'],dot.inputs[0])
    dot.inputs[1].default_value=direction
    floor,power=HORIZONTAL.get(edition,(0.3,64)) if edition=='season-2023' and obj.name=='helmet' else (0.3,64)
    positive=mathnode(n,l,'MAXIMUM',dot.outputs['Value'],floor)
    weight=mathnode(n,l,'POWER',positive,power)
    if edition=='season-2023' and obj.name=='helmet':
     # Attenuate horizontal projections right at the very top apex (z_dir > 0.80) so top-flat owns the Lion crown without fading side Player 0.0 decals.
     zdot=n.new('ShaderNodeVectorMath');zdot.operation='DOT_PRODUCT';l.new(dir3d.outputs['Vector'],zdot.inputs[0]);zdot.inputs[1].default_value=(0,0,1)
     ramp=n.new('ShaderNodeMapRange');ramp.clamp=True;ramp.interpolation_type='SMOOTHSTEP'
     l.new(zdot.outputs['Value'],ramp.inputs['Value'])
     ramp.inputs['From Min'].default_value=0.80;ramp.inputs['From Max'].default_value=0.92
     ramp.inputs['To Min'].default_value=1.0;ramp.inputs['To Max'].default_value=0.02
     weight=mathnode(n,l,'MULTIPLY',weight,ramp.outputs['Result'])
    if edition=='season-2023' and angle==0:
     weight=mathnode(n,l,'MULTIPLY',weight,4.0)
    if edition=='season-2023' and obj.name=='helmet' and angle!=0:
     # Front view keeps its weight everywhere; the other horizontal views fade out inside the gate.
     gdot=n.new('ShaderNodeVectorMath');gdot.operation='DOT_PRODUCT';l.new(dir2d.outputs['Vector'],gdot.inputs[0]);gdot.inputs[1].default_value=(0,-1,0)
     gate=n.new('ShaderNodeMapRange');gate.clamp=True;gate.interpolation_type='SMOOTHSTEP';l.new(gdot.outputs['Value'],gate.inputs['Value'])
     gate.inputs['From Min'].default_value=math.cos(math.radians(FRONT_GATE[1]));gate.inputs['From Max'].default_value=math.cos(math.radians(FRONT_GATE[0]))
     height=n.new('ShaderNodeMapRange');height.clamp=True;height.interpolation_type='SMOOTHSTEP'
     height.inputs['From Min'].default_value=GATE_HEIGHT[0];height.inputs['From Max'].default_value=GATE_HEIGHT[1]
     sep=n.new('ShaderNodeSeparateXYZ');l.new(geo.outputs['Position'],sep.inputs[0]);l.new(sep.outputs['Z'],height.inputs['Value'])
     gated=mathnode(n,l,'MULTIPLY',gate.outputs['Result'],height.outputs['Result'])
     weight=mathnode(n,l,'MULTIPLY',weight,mathnode(n,l,'SUBTRACT',1.0,gated))
   weights.append(weight)
  total=weights[0]
  for weight in weights[1:]:total=mathnode(n,l,'ADD',total,weight)
  last=None
  for color,weight in zip(colors,weights):
   normal=mathnode(n,l,'DIVIDE',weight,total)
   mix=n.new('ShaderNodeMixRGB');mix.blend_type='MULTIPLY';mix.inputs[0].default_value=1;l.new(color,mix.inputs[1]);l.new(normal,mix.inputs[2])
   if last is None:last=mix.outputs[0]
   else:
    add=n.new('ShaderNodeMixRGB');add.blend_type='ADD';add.inputs[0].default_value=1;l.new(last,add.inputs[1]);l.new(mix.outputs[0],add.inputs[2]);last=add.outputs[0]
  emission=n.new('ShaderNodeEmission');l.new(last,emission.inputs[0]);output=n.new('ShaderNodeOutputMaterial');l.new(emission.outputs[0],output.inputs[0])
  image=bpy.data.images.new(edition+'-'+obj.name,width=4096,height=4096,alpha=False)
  target=n.new('ShaderNodeTexImage');target.image=image;n.active=target
  obj.data.materials.clear();obj.data.materials.append(mat)
  bpy.ops.object.select_all(action='DESELECT');obj.select_set(True);bpy.context.view_layer.objects.active=obj
  bpy.ops.object.bake(type='EMIT')
  path=outdir/(edition+'-'+obj.name+'.jpg');image.filepath_raw=str(path);image.file_format='JPEG';image.save();metadata.append({'edition':edition,'part':obj.name,'path':str(path.relative_to(ROOT))})
  print('BAKED',edition,obj.name,flush=True)

record_path=ROOT/'docs/research/source-fit-baking.json'
record=[entry for entry in (json.loads(record_path.read_text()) if record_path.exists() and only else []) if (entry['edition'],entry['part']) not in baked]
record_path.write_text(json.dumps(record+metadata,indent=2)+'\n')
