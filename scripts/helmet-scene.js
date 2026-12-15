/* Inserted into the retained engine: Max's helmet in the head scene, shared wireframe.
   The homepage, the scroll scenes (On Track, 404) and the 404 page all show the same helmet, source-fit-season-2023.glb:
   the reference geometry (29,926 shell triangles, the proportions of the helmet on the reference site) with Max's 2023 livery
   reconstructed from the product photographs into its UVs. One model everywhere, so a Taxi changeover never swaps a mesh.
   It is lit by the homepage studio with black flags (public/max/hdri/studio_small_08_1k--studio.hdr) under the clear-coat
   recipe of public/helmet-materials.js. ?helmet=artist still opens the artist's mesh (the earlier homepage helmet, kept for
   comparison); ?helmet=bell2023 is the default model under its earlier name.
   Taxi keeps the engine and its models across pages, so a scene can meet the other model: a visit opened with
   ?helmet=artist and a scene reached from it. mv33HelmetModel hands a scene the model it needs, loads it once per session
   and makes it the engine's current model.
   The wireframe is built from the shell and the visor only: the brow strip, vents and trim (plastic) add nothing to the
   resting outline and only darkened the crown. */
window.MV33_HELMET_MODELS={reference:'__REFERENCE_MODEL__',artist:'__ARTIST_MODEL__'};
// Which of the two models this is, by the flag on its shell: a loaded model, or an instance built from one. '' when there is
// no shell: a scene asking for a model by name must load it, not be handed an empty slot as if it were it.
window.mv33HelmetFamily=model=>{const shell=(model?.scene||model)?.getObjectByName?.('helmet');return !shell?'':shell.userData.sourceFit?'reference':'artist';};
const mv33HelmetSlot=family=>'helmet'+family[0].toUpperCase()+family.slice(1);
window.mv33HelmetModel=(assets,family)=>{
  const key=mv33HelmetSlot(family);
  // The model in use keeps a slot of its family, so that it is loaded once per session too when another one takes its place.
  const inUse=assets.models.helmet,own=window.mv33HelmetFamily(inUse);
  if(own&&!assets.models[mv33HelmetSlot(own)])assets.models[mv33HelmetSlot(own)]=inUse;
  if(window.mv33HelmetFamily(assets.models[key])===family)return Promise.resolve(assets.models[key]);
  if(own===family)return Promise.resolve(inUse);
  const waits=assets.helmetWaits||(assets.helmetWaits={});
  return waits[key]||(waits[key]=new Promise((resolve,reject)=>{
    assets.gltfLoader.load(window.MV33_HELMET_MODELS[family],gltf=>{
      assets.models[key]=gltf;assets.models.helmet=gltf;      // the engine reads the model in use for its scene variants
      resolve(gltf);
    },undefined,error=>{delete waits[key];reject(error);});
  }));
};
// Scroll scenes (On Track y9, 404 x9) always display the reconstructed reference shell, even when the visit started on ?helmet=artist.
window.mv33EnsureSceneHelmet=(ctrl)=>{
  if(!ctrl||!ctrl.helmet||!ctrl.gl?.assets)return Promise.resolve();
  if(window.mv33HelmetFamily(ctrl.helmet)==='reference')return Promise.resolve(ctrl.gl.assets.models?.helmet);
  return window.mv33HelmetModel(ctrl.gl.assets,'reference').then(model=>{
    if(ctrl._disposed||!model?.scene||!ctrl.helmet)return null;
    ctrl.helmet.traverse(mesh=>{if(!mesh.isMesh)return;if(mesh.geometry?.userData?.warped)mesh.geometry.dispose();mesh.material?.dispose?.();});
    ctrl.helmet.clear();
    for(const child of model.scene.children)ctrl.helmet.add(child.clone(true));
    window.mv33ApplySceneHelmet?.(ctrl);
    return model;
  },error=>{window.mv33Errors?.push('Scene helmet failed to load (reference): '+error);return null;});
};
class F9 {
  constructor(settings) {
    this.gl = new RQ(); this.settings = settings;this.surfaceRevision=0;this.draws=0;this.disposed=false;this._ownedTextures=new Set();
    // A homepage names its helmet by its own parameter, or by the page the visit started on: the navigation links carry none,
    // so a visit opened with ?helmet=artist keeps that helmet when it comes back home through Taxi.
    const asked=new URLSearchParams(location.search).get('helmet')||window.mv33HelmetBootParam,want=asked==='artist'?'artist':'reference';
    this.instance = this.gl.assets.models.helmet.scene.clone(true);
    // Match the reference helmet scale while retaining the artist mesh proportions.
    this.sourceFit=this.instance.children.some(o=>o.userData.sourceFit);
    this.fitHelmet();
    // Maps of the reconstructed shell on the homepage (visor banner, home PBR channels, front artwork): dress() loads them the
    // first time the instance shows that shell for good. An instance built on the artist's mesh and exchanged onto it gets them
    // as well; one that is about to be exchanged for another model does not fetch them.
    this.bannerTexture=null;this.shellMaps=null;this.frontArtwork=null;this.frontArtworkReady={value:0};
    const pending=window.mv33HelmetFamily(this.instance)!==want;
    // The homepage studio with black flags is the light of the shell and the visor; the head and the hardware keep theirs.
    // It is read before dress(): dress() lights the meshes from it, and read after, it left the shell under the neutral map.
    const hdri=this.gl.assets.hdri;this.homeEnv=hdri.studio||hdri.faded||hdri.light;
    this.dress(pending);
    this.scene = new rB(); this.scene.add(this.instance);
    // Clear-coat highlights reach 4.0 and more: keep them in a half-float target when the GPU can render to one.
    const rtType = window.MV33_THREE?.supportsHalfFloatRT?.(this.gl.renderer.instance) ? vB : L0;
    this.renderTarget = new XB(...this.targetSize(), {samples: 2, type: rtType});
    this.wireframeMeshMaterial = new fQ({wireframe: true, transparent: true,
      uniforms: {uTime: new YA(0), uOpacity: new YA(1)},
      vertexShader: 'varying vec3 vPosition;void main(){vPosition=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}',
      fragmentShader: 'varying vec3 vPosition;uniform float uTime;uniform float uOpacity;void main(){float phase=-vPosition.y*10.0-uTime;float band=fract(phase);float edge=max(fwidth(phase),0.002);float scan=pow(band,4.0)*smoothstep(0.0,edge,1.0-band)*0.1;float base=0.0;gl_FragColor=vec4(vec3(0.063,0.106,0.188),(base+scan)*uOpacity);}'
    });
    this.wireframeMesh = new OQ(this.wireframeGeometry(), this.wireframeMeshMaterial);
    this.wireframeMesh.position.copy(this.instance.position);
    this.wireframeMesh.scale.copy(this.instance.scale);
    this.settings.scene.add(this.wireframeMesh);
    window.mv33Helmet = {instance: this.instance, wireframe: this.wireframeMesh, source: this.credit()};
    if(pending)
      window.mv33HelmetModel(this.gl.assets,want).then(model=>{if(this.disposed)return;this.exchange(model.scene);this.dress();},error=>window.mv33Errors?.push('Helmet failed to load ('+want+'): '+error));
  }
  credit(){
    return this.sourceFit?'OFF+BRAND reference geometry / Max 2023 reconstructed livery':'Maubian / CC BY 4.0';
  }
  sourceFitMaps(deferred){
    if(!this.sourceFit||this.shellMaps||deferred||this.disposed)return;
    const own=tex=>{if(tex)this._ownedTextures.add(tex);return tex;};
    // Visor banner: rows 1130..1410 of the 2250x3000 photograph, cropped offline (public/helmet-materials.js maps v onto them).
    this.bannerTexture=own(this.gl.assets.textureLoader.load('/max/materials/season-2023-visor-banner.webp',t=>{if(this.disposed){t.dispose();return;}this.surfaceRevision++;}));
    // Homepage shell PBR channels (scripts/build_home_shell_pbr.py): paint, gold sun and rubber in the model's UV layout, so no vertical flip.
    const shellMap=url=>{
      const texture=own(this.gl.assets.textureLoader.load(url,t=>{if(this.disposed){t.dispose();return;}this.surfaceRevision++;},undefined,()=>{window.mv33Errors?.push('Shell map failed to load: '+url);}));
      texture.flipY=false;texture.anisotropy=Math.min(8,this.gl.renderer.instance.capabilities.getMaxAnisotropy());return texture;
    };
    this.shellMaps={metalness:shellMap('/max/materials/source-fit/season-2023-home-metallic.webp'),roughness:shellMap('/max/materials/source-fit/season-2023-home-roughness.webp')};
    this.frontArtworkReady={value:0};
    this.frontArtwork=own(this.gl.assets.textureLoader.load('/max/materials/season-2023-front-flat.png',t=>{if(this.disposed){t.dispose();return;}this.frontArtworkReady.value=1;this.surfaceRevision++;},undefined,()=>{window.mv33Errors?.push('Front artwork failed to load');}));
  }
  dress(deferred){
    // Maps, materials and wireframe of the meshes in the instance: for the model that is loaded, and again after a changeover.
    // deferred: this instance is to be exchanged for another model, so the maps of a reconstructed shell are not fetched for it.
    const meshes=[];this.instance.traverse(mesh=>{if(mesh.isMesh)meshes.push(mesh)});
    this.sourceFit=this.instance.children.some(o=>o.userData.sourceFit)||meshes.some(mesh=>mesh.userData.sourceFit);
    this.sourceFitMaps(deferred);
    this.fitHelmet();
    for(const mesh of meshes){
      // Refit the lower front and visor band without changing the source GLB.
      // All helmet components share the same vertical mapping to avoid gaps.
      if(!this.sourceFit){
        mesh.geometry=mesh.geometry.clone();mesh.geometry.userData.warped=true;
        const position=mesh.geometry.attributes.position;
        const smooth=(a,b,x)=>{const t=Math.max(0,Math.min(1,(x-a)/(b-a)));return t*t*(3-2*t);};
        for(let i=0;i<position.count;i++){
          let x=position.getX(i),y=position.getY(i),z=position.getZ(i);
          const front=smooth(.008,.035,z),lower=1-smooth(-.034,-.018,y),center=1-smooth(.006,.031,Math.abs(x));
          x*=1-.055*front*lower;
          y-=.0015*front*lower*center;
          z+=.0010*front*lower*center;
          // Compress the visor-height band and redistribute that height into
          // the chin. Apply the same continuous mapping to every component.
          const top=.0217,bottom=-.00825,chin=-.0345,visorScale=.82;
          const raised=top+(bottom-top)*visorScale;
          let ySlope=1;
          if(y<top&&y>=bottom){y=top+(y-top)*visorScale;ySlope=visorScale;}
          else if(y<bottom&&y>chin){ySlope=(raised-chin)/(bottom-chin);y=chin+(y-chin)*ySlope;}
          position.setXYZ(i,x,y,z);
          const normal=mesh.geometry.attributes.normal;
          if(normal&&ySlope!==1){
            const nx=normal.getX(i),ny=normal.getY(i)/ySlope,nz=normal.getZ(i),length=Math.hypot(nx,ny,nz)||1;
            normal.setXYZ(i,nx/length,ny/length,nz/length);normal.needsUpdate=true;
          }
        }
        position.needsUpdate=true;mesh.geometry.computeBoundingBox();mesh.geometry.computeBoundingSphere();
      }
      if(this.sourceFit&&mesh.name==='plastic'){
        mesh.material=new rC({transparent:true,opacity:.25,matcap:this.gl.assets.textures.plastic.matcap,side:hB,depthWrite:false});
        continue;
      }
      // Homepage shell: the clear-coat recipe with the reference 4K normal that is already loaded for this geometry, the home
      // PBR channels on the shell and the reference visor roughness (lens, tear-off strips, rubber seal, pivots) on the visor,
      // under the homepage studio. The artist's mesh brings its own maps in its own UV layout.
      const shell=mesh.name==='helmet',glass=mesh.name==='glass'&&this.sourceFit;
      window.mv33ApplyHelmetMaterial(mesh,this.homeEnv||this.gl.assets.hdri.light,'season-2023',{offscreen:true,homeShell:this.sourceFit,
        normalMap:shell?this.gl.assets.textures.helmet.normal:null,
        roughnessMap:shell?this.shellMaps?.roughness:(glass?this.gl.assets.textures.glass.roughness:null),
        metalnessMap:shell?this.shellMaps?.metalness:null,
        bannerTexture:this.bannerTexture,frontArtwork:this.frontArtwork,frontArtworkReady:this.frontArtworkReady});
      if(mesh.name==='helmet'&&!this.sourceFit){
        const normalTex=this.gl.assets.textureLoader.load('/max/materials/shell-surface-normal.png',normal=>{
          if(this.disposed){normal.dispose();return;}
          normal.flipY=false;mesh.material.normalMap=normal;mesh.material.normalScale.set(.55,.55);mesh.material.needsUpdate=true;this.surfaceRevision++;
        },undefined,error=>window.mv33Errors?.push('Shell surface normal failed: '+error));
        if(normalTex)this._ownedTextures.add(normalTex);
      }
      // Anisotropy on every map of the mesh. A map that is still loading (the home PBR channels) is marked by its own
      // loader when the image arrives: marking it now drew an empty texture and logged a warning per map.
      for(const key of ['map','normalMap','roughnessMap','metalnessMap'])if(mesh.material[key]){mesh.material[key].anisotropy=Math.min(8,this.gl.renderer.instance.capabilities.getMaxAnisotropy());if(mesh.material[key].image)mesh.material[key].needsUpdate=true;}
    }
    if(this.wireframeMesh){
      this.wireframeMesh.geometry.dispose();this.wireframeMesh.geometry=this.wireframeGeometry();this.wireframeMesh.scale.copy(this.instance.scale);
      window.mv33Helmet.source=this.credit();
    }
    this.surfaceRevision++;this.lastFrameSignature=null;
  }
  exchange(scene){
    // Same object, because the engine copies its rotation every frame; new meshes. What dress() made for the old meshes goes.
    // It is the changeover between the reconstructed shell and the artist's mesh (?helmet=artist), the only two models left.
    this.instance.traverse(mesh=>{if(!mesh.isMesh)return;if(mesh.geometry.userData.warped)mesh.geometry.dispose();mesh.material.dispose?.();});
    this.instance.clear();
    for(const child of scene.children)this.instance.add(child.clone(true));
  }
  wireframeGeometry(){
    const geometries = [];
    this.instance.traverse(mesh => {
      if (!mesh.isMesh || mesh.name === 'plastic') return;
      const geometry = mesh.geometry.clone();
      for (const key of Object.keys(geometry.attributes)) if (key !== 'position') geometry.deleteAttribute(key);
      geometries.push(geometry);
    });
    return s5(geometries);
  }
  fitHelmet(){
    const headY = this.gl.sizes.width > 768 ? 0 : -0.05;
    if(this.sourceFit){
      // Centre the reconstructed shell and bring its chin bar down to the collar.
      this.instance.position.set(0.0011, headY + 0.027, 0);
      this.instance.scale.set(6.9, 6.9, 7.1).multiplyScalar(1.01);
    }else{
      this.instance.position.set(0, headY + 0.05, 0);
      const scale = this.gl.sizes.width > 991 ? [7.75,7.104,7.644] : [7.3332,6.7221,7.23135];
      this.instance.scale.set(...scale);
    }
    if(this.wireframeMesh){
      this.wireframeMesh.position.copy(this.instance.position);
      this.wireframeMesh.scale.copy(this.instance.scale);
    }
  }
  targetSize(){
    const {width,height,pixelRatio}=this.gl.sizes;
    const ratio=Math.min(window.devicePixelRatio,2,Math.sqrt(5000000/(width*height)));
    return [Math.max(1,Math.round(width*ratio)),Math.max(1,Math.round(height*ratio))];
  }
  resize(){if(this.disposed)return;this.fitHelmet();this.renderTarget.setSize(...this.targetSize());this.lastFrameSignature=null;}
  destroy(){
    if(this.disposed)return;
    this.disposed=true;
    if(this.renderTarget)this.renderTarget.dispose();
    if(this.wireframeMesh){
      this.settings.scene?.remove?.(this.wireframeMesh);
      this.wireframeMesh.geometry?.dispose?.();
    }
    this.wireframeMeshMaterial?.dispose?.();
    this.instance?.traverse?.(mesh=>{
      if(!mesh.isMesh)return;
      if(mesh.geometry?.userData?.warped)mesh.geometry.dispose();
      mesh.material?.dispose?.();
    });
    for(const tex of this._ownedTextures)tex?.dispose?.();
    this._ownedTextures.clear();
    if(window.mv33Helmet?.instance===this.instance)window.mv33Helmet=null;
  }
  update(){
    if(this.disposed)return;
    this.wireframeMesh.visible=window.innerWidth>991||document.querySelector('[data-home-swipe-toggle]')?.getAttribute('aria-pressed')==='true'||window.mv33HeadScene?.headDefault.uniforms.uHelmetHover.value>.001;
    this.wireframeMesh.position.copy(this.instance.position);
    this.wireframeMesh.scale.copy(this.instance.scale);
    this.wireframeMesh.rotation.copy(this.instance.rotation);
    this.wireframeMeshMaterial.uniforms.uTime.value=this.gl.time.elapsed;
    // A stationary PBR helmet can be sampled by the fluid compositor without
    // redrawing its full-resolution color target on every animation frame.
    this.instance.updateMatrixWorld(true);this.settings.camera.updateMatrixWorld();
    const signature=[...this.instance.matrixWorld.elements,...this.settings.camera.matrixWorldInverse.elements,...this.settings.camera.projectionMatrix.elements,this.surfaceRevision,this.renderTarget.width,this.renderTarget.height].map(v=>Math.round(v*100000)).join(',');
    if(signature===this.lastFrameSignature)return;
    this.lastFrameSignature=signature;this.draws++;
    this.gl.renderer.instance.setRenderTarget(this.renderTarget);
    this.gl.renderer.instance.render(this.scene,this.settings.camera);
    this.gl.renderer.instance.clear();
  }
}
