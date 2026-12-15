"""Scene, WebGL lifecycle, visual sync, helmet model changeover, and GPU cleanup patches."""
from __future__ import annotations

import hashlib
from pathlib import Path
from .core import patch_exact, patch_span


def _model_url(public: Path, name: str) -> str:
    digest = hashlib.sha256((public / 'gl/models' / name).read_bytes()).hexdigest()[:12]
    return f'/models/{name}?v={digest}'


def apply_scene_patches(engine: str, *, root: Path, public: Path, helmet_scene_path: Path) -> str:
    """Patch HeadScene visual sync, F9 injection, scroll scenes, and GPU lifecycle cleanup."""
    # Displaced portrait mesh resolution (256x256).
    engine = patch_exact(engine, 'new QB(1,1,128,128)', 'new QB(1,1,256,256)', 'head mesh subdivisions')

    engine = patch_exact(
        engine,
        'if(this.gl.sizes.width>768)this.camera.position.z=3,this.headDefault.instance.position.y=0,'
        'this.helmet.instance.position.y=0.05,this.helmet.wireframeMesh.position.y=0.05;'
        'else this.camera.position.z=3.75,this.headDefault.instance.position.y=-0.05,'
        'this.helmet.instance.position.y=0,this.helmet.wireframeMesh.position.y=0',
        'const desktop=this.gl.sizes.width>768;this.camera.position.z=desktop?3:3.75;'
        'this.headDefault.instance.position.y=desktop?0:-0.05;this.helmet.resize()',
        'home helmet fit and render target resize',
    )
    # Sample above the collar in the projected helmet mask so the contact shadow
    # follows the chin bar through rotation and the same reveal as the shell.
    engine = patch_exact(
        engine,
        'vec3 base = mix(background, textureDefaultDiffuse.rgb, textureDefaultDiffuse.a);',
        '''if (cursorEffect > 0.0 && vUv.y < 0.36 && textureHelmet.a < 1.0 && textureDefaultDiffuse.a > 0.0) {
                float contact = 0.0;
                for (int i = 1; i <= 6; ++i) {
                  float stepY = float(i) * 0.0025;
                  contact += texture2D(tHelmet, vUv + vec2(0.0, stepY)).a * (7.0 - float(i));
                }
                textureDefaultDiffuse.rgb *= 1.0 - 0.32 * cursorEffect * contact / 21.0;
              }
              vec3 base = mix(background, textureDefaultDiffuse.rgb, textureDefaultDiffuse.a);''',
        'home helmet contact shadow',
    )

    # Narrow-pixel cursor mask + touch pointer-trail suppression (2 occurrences: headDefault + renderPlane).
    engine = patch_exact(
        engine,
        'uHelmetHover:new YA(0),',
        'uHelmetHover:new YA(0),uPointerTrail:new YA(window.innerWidth>991?1:0),',
        'head pointer trail uniform',
        expected_count=2,
    )
    engine = patch_exact(
        engine,
        'Q.uniforms.uHelmetHover=this.uniforms.uHelmetHover,',
        'Q.uniforms.uHelmetHover=this.uniforms.uHelmetHover,Q.uniforms.uPointerTrail=this.uniforms.uPointerTrail,',
        'head pointer trail shader link',
    )
    engine = patch_exact(
        engine,
        'uniform float uHelmetHover;',
        'uniform float uHelmetHover;\n uniform float uPointerTrail;',
        'head pointer trail glsl declaration',
        expected_count=2,
    )
    engine = patch_exact(
        engine,
        'float cursorEffect = step(0.1, textureCursorEffect.r);',
        'float cursorEdge = clamp(fwidth(textureCursorEffect.r), 0.002, 0.006); float cursorEffect = smoothstep(0.1 - cursorEdge, 0.1 + cursorEdge, textureCursorEffect.r) * uPointerTrail;',
        'narrow pixel cursor mask',
        expected_count=2,
    )

    # Fix HeadScene.update() order: update headDefault, easedMouse, helmet rotation & camera BEFORE helmet.update() and render()!
    engine = patch_exact(
        engine,
        'if(this.headDefault.update(this.helmetRevealValue,this.scrollProgress),this.helmet.update(),this.easedMouse.normalized.update(this.gl.time.delta),this.easedMouse.pace.update(this.gl.time.delta),this.helmet.instance.rotation.copy(this.headDefault.instance.rotation),this.helmet.instance.rotation.y=this.helmet.instance.rotation.y/1.5,this.helmet.instance.rotation.x=this.helmet.instance.rotation.x/1.5,this.helmet.instance.rotation.x+=Math.PI*0.06,!this.gl.isDebug){if(this.camera.position.x=this.easedMouse.normalized.value.x*0.02*this.helmetRevealValue,this.gl.sizes.width>768)this.camera.position.y=this.easedMouse.normalized.value.y*-1*0.02*this.helmetRevealValue*(1-this.scrollProgress)}this.renderPlane.mesh.material.uniforms.uTime.value=',
        'if(this.renderPlane.mesh.material.uniforms.uPointerTrail.value=this.headDefault.uniforms.uPointerTrail.value=(window.innerWidth>991||document.querySelector("[data-home-swipe-toggle]")?.getAttribute("aria-pressed")==="true")?1:0,this.headDefault.update(this.helmetRevealValue,this.scrollProgress),this.easedMouse.normalized.update(this.gl.time.delta),this.easedMouse.pace.update(this.gl.time.delta),this.helmet.instance.rotation.copy(this.headDefault.instance.rotation),this.helmet.instance.rotation.y=this.helmet.instance.rotation.y/1.5,this.helmet.instance.rotation.x=this.helmet.instance.rotation.x/1.5,this.helmet.instance.rotation.x+=Math.PI*0.06,!this.gl.isDebug){if(this.camera.position.x=this.easedMouse.normalized.value.x*0.02*this.helmetRevealValue,this.gl.sizes.width>768)this.camera.position.y=this.easedMouse.normalized.value.y*-1*0.02*this.helmetRevealValue*(1-this.scrollProgress)}this.helmet.update(),this.renderPlane.mesh.material.uniforms.uTime.value=',
        'HeadScene update order sync',
    )

    # Head material: offline head maps at full normal strength + eye-only roughness map + highlight shoulder.
    engine = patch_exact(
        engine,
        'normalMap:this.gl.assets.textures.head.normal,roughnessMap:this.gl.assets.textures.head.roughness,metalnessMap:this.gl.assets.textures.head.roughness',
        'normalMap:this.gl.assets.textures.head.normal,normalScale:new kA(1,1),roughnessMap:this.gl.assets.textures.head.roughness,roughness:1,metalness:0',
        'head material',
    )
    head_shoulder = (
        'float mvMaxC = max(outgoingLight.r, max(outgoingLight.g, outgoingLight.b));\n'
        'if (mvMaxC > 0.85) {\n'
        '  float mvKnee = 0.85 + (1.0 - 0.85) * tanh((mvMaxC - 0.85) / 0.45);\n'
        '  outgoingLight *= mvKnee / mvMaxC;\n'
        '}\n'
        '#include <opaque_fragment>'
    )
    engine = patch_exact(
        engine,
        '`)},this.instance=new OQ(this.geometry,this.material)}',
        '`).replace("#include <opaque_fragment>",`' + head_shoulder + '`)},this.instance=new OQ(this.geometry,this.material)}',
        'head highlight shoulder',
    )

    # Half-float MSAA head render target & linear paper colours.
    engine = patch_exact(
        engine,
        'this.defaultRenderTarget=new XB(this.gl.sizes.width*this.gl.sizes.pixelRatio,this.gl.sizes.height*this.gl.sizes.pixelRatio,{samples:1})',
        'this.defaultRenderTarget=new XB(this.gl.sizes.width*this.gl.sizes.pixelRatio,this.gl.sizes.height*this.gl.sizes.pixelRatio,'
        '{samples:2,type:window.MV33_THREE?.supportsHalfFloatRT?.(this.gl.renderer.instance)?vB:L0})',
        'head scene render target',
    )
    for color_name in (
        'COLOR_OUTLINE',
        'COLOR_FOREGROUND',
        'COLOR_BACKGROUND',
        'COLOR_CURSOR_FOREGROUND',
        'COLOR_CURSOR_BACKGROUND',
        'COLOR_CURSOR_OUTLINE',
        'COLOR_FILTER',
    ):
        engine = patch_exact(
            engine,
            f'{color_name}:new YA(new pA(window.landoGL.params.headScene.{color_name}).convertLinearToSRGB())',
            f'{color_name}:new YA(new pA(window.landoGL.params.headScene.{color_name}))',
            f'head scene colour {color_name}',
        )
    engine = patch_exact(
        engine,
        'new pA(Q.dataset.glHover).convertLinearToSRGB()',
        'new pA(Q.dataset.glHover)',
        'hover colour',
    )

    # Pixel ratio cap (5.5 MP) + render-budget frame gate.
    engine = patch_exact(
        engine,
        'this.pixelRatio=this.width>768?Math.min(window.devicePixelRatio,1.25):Math.min(window.devicePixelRatio,2),window.addEventListener',
        'this.pixelRatio=Math.min(window.devicePixelRatio,2,Math.sqrt(5500000/(this.width*this.height))),window.addEventListener',
        'pixel ratio on boot',
    )
    engine = patch_exact(
        engine,
        'this.pixelRatio=this.width>768?Math.min(window.devicePixelRatio,1.25):Math.min(window.devicePixelRatio,2),this.trigger("resize")',
        'this.pixelRatio=Math.min(window.devicePixelRatio,2,Math.sqrt(5500000/(this.width*this.height))),this.trigger("resize")',
        'pixel ratio on resize',
    )
    engine = patch_exact(
        engine,
        'update(){if(this.isLoaded){if(this.renderer.update()',
        'update(){if(document.hidden)return;if(window.mv33RenderBudget){if(!window.mv33RenderBudget.beginFrame())return;this.time.delta=Math.min(window.mv33RenderBudget.deltaMs,33.3333333333)/10;}if(this.isLoaded){if(this.renderer.update()',
        'render budget frame gate',
    )

    # Boot helmet model URL with content hashes + HeadScene registration & destroy().
    artist_model = _model_url(public, 'season-2023-clean.glb')
    source_model = _model_url(public, 'source-fit-season-2023.glb')
    engine = patch_exact(
        engine,
        'vQ+"/models/helmet-21.glb"',
        '((window.mv33HelmetBootParam=new URLSearchParams(location.search).get("helmet"))==="artist"?vQ+"'
        + artist_model
        + '":vQ+"'
        + source_model
        + '")',
        'homepage helmet model',
    )
    engine = patch_exact(
        engine,
        'this.helmet=new F9({scene:this.defaultScene,camera:this.camera}),document.addEventListener("disco",(Q)=>{if(this.hoverAnimation(Q.detail.direction),Q.detail.direction==1)this.isDisco=!0;else this.isDisco=!1})',
        'this.helmet=new F9({scene:this.defaultScene,camera:this.camera}),window.mv33HeadScene=this,'
        'this._onDisco=(Q)=>{if(this._disposed)return;if(this.hoverAnimation(Q.detail.direction),Q.detail.direction==1)this.isDisco=!0;else this.isDisco=!1},'
        'document.addEventListener("disco",this._onDisco)',
        'HeadScene registration and disco listener handle',
    )
    engine = patch_exact(
        engine,
        'this.scrollProgress=A.progress,this.setScenePlaneDimensions()}}})}resize(){this.defaultRenderTarget.setSize(',
        'this.scrollProgress=A.progress,this.setScenePlaneDimensions()}}})}'
        'destroy(){'
        'if(this._disposed)return;this._disposed=!0;this.isRendering=!1;'
        'if(this._onDisco)document.removeEventListener("disco",this._onDisco);'
        'if(this.helmet?.destroy)this.helmet.destroy();'
        'if(this.defaultRenderTarget)this.defaultRenderTarget.dispose();'
        'if(this.headDefault?.geometry)this.headDefault.geometry.dispose();'
        'if(this.headDefault?.material)this.headDefault.material.dispose();'
        'if(window.mv33HeadScene===this)window.mv33HeadScene=null;'
        '}resize(){this.defaultRenderTarget.setSize(',
        'HeadScene destroy lifecycle',
    )

    # Inject scripts/helmet-scene.js (F9 + mv33HelmetModel + mv33EnsureSceneHelmet).
    helmet_scene = helmet_scene_path.read_text()
    for token, url in (
        ('__REFERENCE_MODEL__', '/gl' + source_model),
        ('__ARTIST_MODEL__', '/gl' + artist_model),
    ):
        if helmet_scene.count(token) != 1:
            raise SystemExit(f'{helmet_scene_path} must name {token} once')
        helmet_scene = helmet_scene.replace(token, url)
    engine = patch_span(engine, 'class F9{', 'var a5=', helmet_scene, 'inject helmet-scene.js F9')
    if 'helmet-2023-front-hq.jpg' in engine:
        raise SystemExit('engine.js still loads the 3 MB photograph for the visor banner')

    # Scroll scenes (On Track y9 and 404 x9): Max PBR materials + artist->reference contract + shared-safe cleanup.
    for variant, expected in (
        ('Lime', 4),
        ('Dark', 3),
        ('Grid', 3),
        ('Disco', 4),
        ('Google', 3),
    ):
        engine = patch_exact(
            engine,
            f'this.gl.assets.textures.helmet.diffuse{variant}',
            'this.gl.assets.models.helmet.scene.getObjectByName("helmet").material.map',
            f'scroll scene helmet diffuse {variant}',
            expected_count=expected,
        )
    engine = patch_exact(
        engine,
        'map:this.gl.assets.textures.glass.base,roughnessMap:this.gl.assets.textures.glass.roughness,normalMap:this.gl.assets.textures.glass.normal,metalnessMap:this.gl.assets.textures.helmet.metallic,',
        'map:this.gl.assets.models.helmet.scene.getObjectByName("glass").material.map,metalness:0.75,roughness:0.16,',
        'scroll scene glass material',
        expected_count=2,
    )
    engine = patch_exact(
        engine,
        'if(Q.name=="plastic")Q.renderOrder=1,Q.material=this.plasticMaterial})',
        'if(Q.name=="plastic")Q.renderOrder=1,Q.material=this.plasticMaterial}),window.mv33ApplySceneHelmet?.(this),window.mv33EnsureSceneHelmet?.(this)',
        'scroll scene apply and ensure reference helmet',
        expected_count=2,
    )
    engine = patch_exact(
        engine,
        'this.helmetMaterial.envMapIntensity=1.5',
        'this.helmetMaterial.envMapIntensity=0.9',
        'scroll scene helmet envMapIntensity',
        expected_count=3,
    )
    engine = patch_exact(
        engine,
        'm.to(this.helmetMaterial,{envMapIntensity:1.5,duration:2})',
        'm.to(this.helmetMaterial,{envMapIntensity:0.9,duration:2})',
        '404 helmet envMapIntensity tween',
        expected_count=2,
    )
    # 404 giant "4" meshes: Lando lime (0xd2ff00) -> MV33 orange (0xef6b19).
    engine = patch_exact(engine, 'color:13827840', 'color:15690521', '404 giant 4 orange color', expected_count=2)

    # Scroll helmet (y9): hide only the helmet renderPlane on leave so it never freezes over Yas Marina [data-gl="tracks"],
    # and restore visibility cleanly on scroll-up (onEnterBack).
    engine = patch_exact(
        engine,
        'setIsRendering(){TA.create({trigger:\'[data-heroflip="track"]\',start:()=>`top-=${this.gl.sizes.height/2} bottom`,end:()=>`bottom+=${this.gl.sizes.height/2} top`,invalidateOnRefresh:!0,refreshPriority:-99,onRefresh:()=>{this.isRendering=!0},onEnter:()=>{this.isRendering=!0},onEnterBack:()=>{this.isRendering=!0},onLeave:()=>{this.isRendering=!1},onLeaveBack:()=>{this.isRendering=!1}})}',
        'setIsRendering(){const setVis=v=>{this.isRendering=v;if(this.renderPlane?.mesh)this.renderPlane.mesh.visible=v;};TA.create({trigger:\'[data-heroflip="track"]\',start:()=>`top-=${this.gl.sizes.height/2} bottom`,end:"bottom top",invalidateOnRefresh:!0,refreshPriority:-99,onRefresh:st=>{setVis(st?st.isActive:!0)},onEnter:()=>{setVis(!0)},onEnterBack:()=>{setVis(!0)},onLeave:()=>{setVis(!1)},onLeaveBack:()=>{setVis(!1)}})}',
        'scroll helmet y9 hide renderPlane on leave',
    )

    # World (l9): on-demand tracks mounting + scene-owned DOM bounds sync + shared-resource-safe destroy().
    engine = patch_exact(
        engine,
        'this.selectors=[],this.scenes=[]}',
        'this.selectors=[],this.scenes=[],this._gen=0}',
        'World generation counter',
    )
    engine = patch_exact(
        engine,
        'else if(A.dataset.gl==="tracks")this.scenes.push(new k9({dom:A}));',
        'else if(A.dataset.gl==="tracks"){if(this.gl.assets.models.tracks)this.scenes.push(new k9({dom:A}));else{const gen=this._gen;this.gl.assets.ensureTracks().then(m=>{if(!m||this._gen!==gen||!A.isConnected)return;const sc=new k9({dom:A});this.scenes.push(sc);this.gl.scene.add(sc.renderPlane.mesh);sc.resize?.();TA.refresh?.();const r=A.getBoundingClientRect();if(r.top<window.innerHeight*1.5&&r.bottom>-window.innerHeight*0.5)sc.isRendering=!0;sc.setScenePlaneDimensions?.();});}}',
        'World on-demand tracks mount',
    )
    engine = patch_exact(
        engine,
        'setScenePlanesDimensions(){this.selectors.forEach((A,Q)=>{if(!this.scenes[Q].isRendering)return;if(A.dataset.gl!="helmet-scroll"){let B=A.getBoundingClientRect();this.scenes[Q].renderPlane.bounds=B}this.scenes[Q].setScenePlaneDimensions()})}',
        'setScenePlanesDimensions(){for(const sc of this.scenes){if(!sc||!sc.isRendering)continue;const dom=sc.settings?.dom;if(dom&&dom.dataset.gl==="tracks"){sc.getBounds?.()}else if(dom&&dom.dataset.gl!=="helmet-scroll"){const r=dom.getBoundingClientRect();if(sc.renderPlane?.bounds)Object.assign(sc.renderPlane.bounds,{top:r.top,left:r.left,width:r.width,height:r.height})}sc.setScenePlaneDimensions()}}',
        'World setScenePlanesDimensions decoupled from selector index',
    )
    engine = patch_span(
        engine,
        'destroy(){if(this.gl.isDebug)console.log("Before destroy:",this.gl.renderer.instance.info);',
        'setDebug(){this.headSceneDebugFolder=',
        'destroy(){'
        'this._gen++;'
        'if(this.gl.isDebug)console.log("Before destroy:",this.gl.renderer.instance.info);'
        'const sharedTex=new Set(),sharedGeo=new Set();'
        'const collectTex=obj=>{if(!obj||typeof obj!=="object")return;if("minFilter"in obj){sharedTex.add(obj);return}for(const v of Object.values(obj))if(v&&typeof v==="object")collectTex(v);};'
        'collectTex(this.gl.assets?.textures);collectTex(this.gl.assets?.hdri);collectTex(window._mv33SceneHelmetTextures);'
        'for(const m of Object.values(this.gl.assets?.models||{})){m?.scene?.traverse?.(o=>{if(o.isMesh){if(o.geometry)sharedGeo.add(o.geometry);if(o.material?.map)sharedTex.add(o.material.map);if(o.material?.normalMap)sharedTex.add(o.material.normalMap);}});}'
        'for(let A in this.scenes){'
        'const sc=this.scenes[A];sc._disposed=!0;'
        'if(typeof sc.destroy==="function")sc.destroy();'
        'if(sc.renderPlane?.mesh){this.gl.scene.remove(sc.renderPlane.mesh);sc.renderPlane.mesh.geometry?.dispose?.();sc.renderPlane.mesh.material?.dispose?.();}'
        'if(sc.renderTarget)sc.renderTarget.dispose();'
        'if(sc.scene)sc.scene.traverse(Q=>{if(!Q.isMesh)return;if(Q.geometry&&!sharedGeo.has(Q.geometry))Q.geometry.dispose();if(Q.material?.isMaterial)this.cleanMaterial(Q.material,sharedTex);else if(Array.isArray(Q.material))for(let B of Q.material)this.cleanMaterial(B,sharedTex);});'
        '}'
        'this.selectors=[],this.scenes=[],this.gl.renderer.instance.setRenderTarget(null),this.gl.renderer.instance.clear();'
        'if(this.gl.isDebug)this.removeDebug(),console.log("After destroy:",this.gl.renderer.instance.info);'
        '}'
        'cleanMaterial(A,sharedTex){'
        'A.dispose();'
        'for(let Q of Object.keys(A)){let B=A[Q];if(B&&typeof B==="object"&&"minFilter"in B&&!(sharedTex&&sharedTex.has(B)))B.dispose();}'
        '}',
        'World shared-safe destroy and cleanMaterial',
    )

    return engine
