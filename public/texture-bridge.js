/* Homepage head textures, built offline from the official F1 studio portrait by scripts/build_head_maps.py. */
(() => {
 window.mv33Errors=[];
 window.addEventListener('error',e=>window.mv33Errors.push(e.message||e.target?.src),true);
 window.addEventListener('unhandledrejection',e=>window.mv33Errors.push(String(e.reason)));
 // One directory holds colour, opacity, depth, normal, roughness and the hover helmet shadow of the head, all on the
 // same 2048 canvas, registered on the reference face frame (eye line 46.4%, face centre 49.9%, face width 645 px).
 // The directory name carries a content hash and is rewritten by the build script: /max/ is served with a long cache.
 const H='/max/head-webp-6842160732/';
 const files={diffuse:H+'diffuse.webp',alpha:H+'alpha.webp',depth:H+'depth.webp',normal:H+'normal.webp',roughness:H+'roughness.webp','shadow-softer-edit':H+'shadow-softer-edit.webp'};
 files.shadow=files['shadow-to-zip-edit']=files['shadow-softer-edit'];
 window.mv33TextureURL=async url=>{if(url.includes('/textures/head/')){const key=url.split('/').pop().split('.')[0];return files[key]||url;}return url;};
 window.mv33TexturesReady=Promise.resolve();
 window.mv33PortraitInfo={method:'offline maps from the official 2025 F1 studio portrait: colour kept as photographed, opacity from the native cutout, depth and normals from the Microsoft DAViD portrait model registered to the reference face landmarks, separate hover helmet shadow',nativeSource:[1608,3840],asset:[2048,2048],source:[1608,3840],texture:2048,depthTexture:1024,meshSegments:256,faceWidth:645,eyeAnchor:{x:1022,y:950},registration:{headCenterX:.499,eyeY:.464},directory:H};
 const media=matchMedia('(prefers-color-scheme: dark)');const icon=()=>{const i=document.getElementById('mv-favicon');if(i)i.href=media.matches?'/max/favicon-dark.svg':'/max/favicon-light.svg';};document.addEventListener('DOMContentLoaded',icon,{once:true});media.addEventListener('change',icon);
})();
