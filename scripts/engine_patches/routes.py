"""Routing, transition hooks, hover card guards, social callout cleanup, and copy patches."""
from __future__ import annotations

from .core import patch_exact, patch_span


def apply_route_patches(engine: str) -> str:
    """Patch transitions, Calendar cleanup, hover cards, social callouts, and retained copy."""
    engine = patch_exact(
        engine,
        'WE DID IT AT HOME WE DID IT AT HOME',
        'MAX VERSTAPPEN MAX VERSTAPPEN',
        'marquee headline copy',
    )
    engine = patch_exact(
        engine,
        'A BRITISH GP WEEKEND I WILL REMEMBER FOREVER',
        'A LIFE IN RACING ON AND OFF THE TRACK',
        'marquee subcopy',
    )

    # Cold boot & Taxi route transition hooks.
    engine = patch_exact(
        engine,
        'AL(),C(),O$(),setTimeout(()=>{H$()},1000)',
        'AL(),C(),O$(),setTimeout(()=>{H$()},150)',
        'trim cold boot reveal delay',
    )
    engine = patch_span(
        engine,
        'async function BL(){',
        'var xU,mj=',
        'async function BL(){window.mv33Transition.mount();xJ={initialInput:{value:true},transitionInInput:{value:false},transitionOutInput:{value:false}};return xJ;}'
        'function EL(){window.mv33Transition.routeCover();}'
        'function H$(){window.mv33Transition.reveal();}',
        'route transition hooks BL/EL/H$',
    )

    # Strict-mode Calendar fix, Calendar ScrollTrigger cleanup, trailing-slash active link match.
    engine = patch_exact(engine, 'j$(debug=!1)', 'j$(!1)', 'calendar strict mode undeclared debug')
    engine = patch_exact(
        engine,
        'case oB.NOT_FOUND:dL();break;',
        'case oB.CALENDAR:TA.getAll().forEach(K=>{if(K.trigger?.matches?.(\'[data-cal-item],[data-gl="tracks"],[data-stat-list],[data-countdown-wrap]\'))K.kill()});break;case oB.NOT_FOUND:dL();break;',
        'calendar leave scrolltrigger cleanup',
    )
    engine = patch_exact(
        engine,
        'if(B.getAttribute("href")===A)B.classList.add("w--current")',
        'if((B.getAttribute("href")||"").replace(/\\/+$/,"")===(A||"").replace(/\\/+$/,"")&&(B.getAttribute("href")||"").startsWith("/"))B.classList.add("w--current")',
        'active nav trailing slash normalization',
    )

    # Hover card empty-image guard in T$().
    engine = patch_exact(
        engine,
        'function T$(){let A=document.querySelectorAll("[data-stat-list]")',
        'function T$(){let mvHoverSrc=img=>img?(img.getAttribute("src")||"").trim():"",mvHoverImage=img=>{let s=mvHoverSrc(img);return!!s&&!/\\.svg$/i.test(s)};let A=document.querySelectorAll("[data-stat-list]")',
        'hover card helpers',
    )
    engine = patch_exact(
        engine,
        'if(Y&&!Z.isHovered)Z.isHovered=!0,Z.tl.timeScale(1).play();else if(!Y&&Z.isHovered)Z.isHovered=!1,Z.tl.timeScale(2).reverse();',
        'if(Y&&!Z.isHovered&&!Z.isEmpty)Z.isHovered=!0,Z.tl.timeScale(1).play();else if(!Y&&Z.isHovered)Z.isHovered=!1,Z.isEmpty=!1,Z.tl.timeScale(2).reverse();else if(!Y)Z.isEmpty=!1;',
        'hover card pointer loop',
    )
    engine = patch_exact(
        engine,
        'let Y=Z.querySelector("img");m.set(Z,{',
        'let Y=Z.querySelector("img"),mvPhotoList=!!H.querySelector("[data-stat-hover-img]");m.set(Z,{',
        'hover card list type',
    )
    engine = patch_exact(
        engine,
        'U.observe(H),E.set(H,{hoverObject:Z,tl:W,isHovered:!1}),',
        'U.observe(H),E.set(H,{hoverObject:Z,tl:W,isHovered:!1,isEmpty:!1}),',
        'hover card state',
    )
    engine = patch_exact(
        engine,
        'if(X&&Y)D.addEventListener("mouseover",()=>{let F=X.getAttribute("src");if(F)Y.src=F})})',
        'if(X&&Y)D.addEventListener("mouseover",()=>{let F=X.classList.contains("w-dyn-bind-empty")?"":mvHoverSrc(X),st=E.get(H);'
        'if(F&&mvHoverImage(X)){if(mvHoverSrc(Y)!==F)Y.src=F;if(st)st.isEmpty=!1,st.isHovered&&st.tl.timeScale(1).play()}'
        'else if(st)st.isEmpty=!0,st.tl.timeScale(2).reverse()})})',
        'hover card row image',
    )
    engine = patch_exact(
        engine,
        'H.addEventListener("mouseenter",()=>{let D=E.get(H);D.isHovered=!0,D.tl.play()})',
        'H.addEventListener("mouseenter",()=>{let D=E.get(H);D.isHovered=!0,(!mvPhotoList||mvHoverImage(Y))&&D.tl.play()})',
        'hover card enter',
    )

    # Social callout non-cloning cleanup.
    engine = patch_exact(
        engine,
        'function q8(){if(!m||!TA){console.error("GSAP or ScrollTrigger not loaded");return}let A=document.querySelector(\'[data-social-callout="wrap"]\');if(A){TA.getAll().forEach((q)=>{if(q.trigger===A)q.kill()}),m.killTweensOf(A.querySelectorAll(".callout-socials-card-w"));let Z=A.cloneNode(!0);A.parentNode.replaceChild(Z,A)}',
        'function q8(){if(!m||!TA){console.error("GSAP or ScrollTrigger not loaded");return}let A=document.querySelector(\'[data-social-callout="wrap"]\');if(A){A.cleanup?.(),TA.getAll().forEach((q)=>{if(q.trigger===A)q.kill()}),m.killTweensOf(A.querySelectorAll(".callout-socials-card-w"))}',
        'social callout q8 non-cloning',
    )
    engine = patch_exact(
        engine,
        'function M_(){TA.getAll().forEach((Q)=>{if(Q.trigger?.matches(\'[data-social-callout="wrap"]\'))Q.kill()});let A=document.querySelector(\'[data-social-callout="wrap"]\');if(A)A.querySelectorAll(".callout-socials-card-w").forEach((B)=>{B.replaceWith(B.cloneNode(!0))}),A.replaceWith(A.cloneNode(!0))}',
        'function M_(){TA.getAll().forEach((Q)=>{if(Q.trigger?.matches(\'[data-social-callout="wrap"]\'))Q.kill()});let A=document.querySelector(\'[data-social-callout="wrap"]\');if(A)A.cleanup?.()}',
        'social callout M_ cleanup',
    )

    return engine
