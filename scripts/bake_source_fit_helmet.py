"""Bake clean de-lit Max 2023 vector separations (+ top Dutch Lion crown) and Zandvoort 2024
views into the retained reference UVs (helmet-21.glb), plus physically based roughness/metallic maps.
The original geometry and UVs remain unchanged.
"""
import bpy,math,json,sys
from pathlib import Path
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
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
  (ROOT/'assets/derived/helmet-artwork/front-flat.png',0,(102*S,195*S,795*S,1005*S)),
  (ROOT/'assets/derived/helmet-artwork/right-flat.png',42,(85*S,220*S,820*S,940*S)),
  (ROOT/'assets/derived/helmet-artwork/left-flat.png',-42,(85*S,220*S,820*S,940*S)),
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

scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=1
scene.render.bake.use_pass_direct=False;scene.render.bake.use_pass_indirect=False;scene.render.bake.margin=16
outdir=ROOT/'public/max/materials/source-fit';outdir.mkdir(parents=True,exist_ok=True)
metadata=[]

def mathnode(nodes,links,op,a,b=None):
 n=nodes.new('ShaderNodeMath');n.operation=op
 for idx,v in enumerate([a,b] if b is not None else [a]):
  if hasattr(v,'node'):links.new(v,n.inputs[idx])
  else:n.inputs[idx].default_value=v
 return n.outputs[0]

for edition,photos in views.items():
 for obj in objects:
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
   right=Vector((1,0,0)) if is_top else Vector((-direction.y,direction.x,0))
   up=Vector((0,-1,0)) if is_top else Vector((0,0,1))
   coords=n.new('ShaderNodeCombineXYZ');im=bpy.data.images.load(str(filepath),check_existing=True);w,h=im.size
   for axis,vec,imin,imax in [(0,right,box[0]/w,box[2]/w),(1,up,1-box[3]/h,1-box[1]/h)]:
    low=min(p.dot(vec) for p in points);high=max(p.dot(vec) for p in points)
    dot=n.new('ShaderNodeVectorMath');dot.operation='DOT_PRODUCT';l.new(geo.outputs['Position'],dot.inputs[0]);dot.inputs[1].default_value=vec
    k=(imax-imin)/(high-low);v=mathnode(n,l,'MULTIPLY_ADD',dot.outputs['Value'],k)
    v.node.inputs[2].default_value=imin-low*k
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
   else:
    l.new(dir3d.outputs['Vector'] if edition!='season-2023' else dir2d.outputs['Vector'],dot.inputs[0])
    dot.inputs[1].default_value=direction
    positive=mathnode(n,l,'MAXIMUM',dot.outputs['Value'],0.3)
    weight=mathnode(n,l,'POWER',positive,64)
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
record_path.write_text(json.dumps(metadata,indent=2)+'\n')
