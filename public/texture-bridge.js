/* Homepage head textures, built offline from studio photography (2026 portrait + 2025 neck/shoulders) by scripts/build_head_maps.py. */
(() => {
 window.mv33Errors=[];
 window.addEventListener('error',e=>window.mv33Errors.push(e.message||e.target?.src),true);
 window.addEventListener('unhandledrejection',e=>window.mv33Errors.push(String(e.reason)));
 // One directory holds colour, opacity, depth, normal, roughness and the hover helmet shadow of the head, all on the
 // same 2048 canvas, registered on the reference face frame (eye line 46.4%, face centre 49.9%, face width 645 px).
 // The directory name carries a content hash and is rewritten by the build script: /max/ is served with a long cache.
 const H='/max/head-webp-b1c2caac87/';
 const files={diffuse:H+'diffuse.webp',alpha:H+'alpha.webp',depth:H+'depth.webp',normal:H+'normal.webp',roughness:H+'roughness.webp','shadow-softer-edit':H+'shadow-softer-edit.webp'};
 files.shadow=files['shadow-to-zip-edit']=files['shadow-softer-edit'];
 window.mv33TextureURL=async url=>{if(url.includes('/textures/head/')){const key=url.split('/').pop().split('.')[0];return files[key]||url;}return url;};
 window.mv33TexturesReady=Promise.resolve();
 window.mv33PortraitInfo={"method":"offline maps from assets/source/portraits-candidates/rb-2026-kxube9.png (1080x1920, joined at jaw/collar to assets/source/portraits-candidates/f1-2025-front-rgba.png): real studio RGB with 0.08 large-scale shading balance + eye-socket lift, DAViD depth and 0.48-gain normals with micro-detail registered to reference landmarks, deepened chin-bar contact shadow","nativeSource":[1080,1920],"asset":[2048,2048],"source":[1080,1920],"texture":2048,"depthTexture":1024,"meshSegments":256,"faceWidth":645,"eyeAnchor":{"x":1022,"y":950},"registration":{"headCenterX":0.499,"eyeY":0.464},"normalXyGain":0.48,"delitStrength":0.08,"shoulders":"assets/source/portraits-candidates/f1-2025-front-rgba.png",directory:H};
 const media=matchMedia('(prefers-color-scheme: dark)');const icon=()=>{const i=document.getElementById('mv-favicon');if(i)i.href=media.matches?'/max/favicon-dark.svg':'/max/favicon-light.svg';};document.addEventListener('DOMContentLoaded',icon,{once:true});media.addEventListener('change',icon);
})();
