"""Keep reference geometry/UVs intact and export a compact Draco + 2K WebP GLB."""
import bpy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SRC_DIR=ROOT/'public/max/materials/source-fit'
DER_DIR=ROOT/'assets/derived/helmet-artwork'

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(ROOT/'public/gl/models/helmet-21.glb'))
for obj in bpy.context.scene.objects:
 if obj.type!='MESH':continue
 mat=bpy.data.materials.new('MV33-source-fit-'+obj.name);mat.use_nodes=True
 shader=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
 shader.inputs['Roughness'].default_value=.3;shader.inputs['Metallic'].default_value=.02
 if obj.name!='plastic':
  webp_2k=DER_DIR/f'season-2023-{obj.name}-2k.webp'
  img_path=webp_2k if webp_2k.exists() else SRC_DIR/f'season-2023-{obj.name}.jpg'
  tex=mat.node_tree.nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(img_path))
  mat.node_tree.links.new(tex.outputs['Color'],shader.inputs['Base Color'])
 obj.data.materials.clear();obj.data.materials.append(mat)
 obj['sourceFit']=True;obj['geometrySource']='Lando Norris / OFF+BRAND reference helmet-21.glb'
 obj['adaptation']='Original geometry and UVs; reconstructed Max 2023 photographic livery (2K WebP + Draco). Not a Schuberth scan.'

bpy.ops.export_scene.gltf(
 filepath=str(ROOT/'public/gl/models/source-fit-season-2023.glb'),
 export_format='GLB',
 export_extras=True,
 export_image_format='WEBP',
 export_image_quality=86,
 export_draco_mesh_compression_enable=True,
 export_draco_mesh_compression_level=6,
)
