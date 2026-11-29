/* UV triangles of one mesh of the Draco-compressed helmet model, decoded with the site's own decoder
   (public/gl/draco) exactly as THREE.DRACOLoader reads it in the browser. The result feeds the offline homepage
   shell maps (scripts/build_home_shell_pbr.py).
   Usage: node scripts/dump_source_fit_uv.cjs <model.glb> <mesh node name> <out dir>
   Writes <name>.uv.f32 (vertex u,v pairs) and <name>.idx.u32 (triangle vertex indices), little-endian. */
const fs = require('fs');
const path = require('path');

const [model, meshName, outDir] = process.argv.slice(2);
if (!model || !meshName || !outDir) {
 console.error('usage: node scripts/dump_source_fit_uv.cjs <model.glb> <mesh node name> <out dir>');
 process.exit(2);
}
const root = path.resolve(__dirname, '..');
const decoderDir = path.join(root, 'public/gl/draco');
const data = fs.readFileSync(model);
const jsonLength = data.readUInt32LE(12);
const doc = JSON.parse(data.subarray(20, 20 + jsonLength).toString('utf8'));
const binary = data.subarray(20 + jsonLength + 8);
const node = doc.nodes.find(item => item.name === meshName);
if (!node || node.mesh === undefined) throw new Error(`the model has no mesh node named "${meshName}"`);
const primitive = doc.meshes[node.mesh].primitives[0];
const packed = primitive.extensions && primitive.extensions.KHR_draco_mesh_compression;
if (!packed) throw new Error('the mesh is not Draco-compressed; read its accessors directly instead');

const box = { exports: {} };
const source = fs.readFileSync(path.join(decoderDir, 'draco_decoder.js'), 'utf8') + '\nmodule.exports = DracoDecoderModule;';
new Function('module', 'exports', 'require', '__dirname', source)(box, box.exports, require, decoderDir);

const main = async () => {
 if (typeof globalThis.self === 'undefined') globalThis.self = globalThis;
 const draco = await box.exports({ wasmBinary: fs.readFileSync(path.join(decoderDir, 'draco_decoder.wasm')) });
 const view = doc.bufferViews[packed.bufferView];
 const start = view.byteOffset || 0;
 const raw = new Uint8Array(binary.buffer, binary.byteOffset + start, view.byteLength);
 const decoder = new draco.Decoder();
 const geometry = new draco.Mesh();
 const status = decoder.DecodeArrayToMesh(raw, raw.byteLength, geometry);
 if (!status.ok() || !geometry.ptr) throw new Error(`Draco decoding failed: ${status.error_msg()}`);
 // Same low-level calls as the engine's DRACOLoader: the typed-array wrappers return nothing for this file.
 const read = semantic => {
  const attribute = decoder.GetAttribute(geometry, decoder.GetAttributeId(geometry, semantic));
  const count = geometry.num_points() * attribute.num_components();
  if (!count) throw new Error(`Draco attribute ${semantic} is empty`);
  const size = count * 4, pointer = draco._malloc(size);
  decoder.GetAttributeDataArrayForAllPoints(geometry, attribute, draco.DT_FLOAT32, size, pointer);
  const out = new Float32Array(draco.HEAPF32.buffer, pointer, count).slice();
  draco._free(pointer);
  return out;
 };
 const uv = read(draco.TEX_COORD);
 const count = geometry.num_faces() * 3, pointer = draco._malloc(count * 4);
 decoder.GetTrianglesUInt32Array(geometry, count * 4, pointer);
 const index = new Uint32Array(draco.HEAPU32.buffer, pointer, count).slice();
 draco._free(pointer);
 fs.mkdirSync(outDir, { recursive: true });
 fs.writeFileSync(path.join(outDir, `${meshName}.uv.f32`), Buffer.from(uv.buffer));
 fs.writeFileSync(path.join(outDir, `${meshName}.idx.u32`), Buffer.from(index.buffer));
 console.log(`${meshName}: ${uv.length / 2} vertices, ${count / 3} triangles`);
};
main().catch(error => {
 console.error(error);
 process.exit(1);
});
