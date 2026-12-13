/* Standalone navigation drawer & smooth anchor controller for 3D helmet detail pages.
   Integrates with page-transition.js via window.closeNavigation() without loading engine.js. */
(() => {
 const toggle = document.querySelector('[data-edition-menu-toggle]');
 const drawer = document.getElementById('edition-menu');
 const closeBtn = drawer?.querySelector('[data-edition-menu-close]');
 const motion = matchMedia('(prefers-reduced-motion: reduce)');
 let isOpen = false;

 function setOpen(next) {
  if (!drawer || !toggle) return;
  isOpen = Boolean(next);
  drawer.hidden = !isOpen;
  toggle.setAttribute('aria-expanded', String(isOpen));
  toggle.setAttribute('aria-label', isOpen ? 'Close menu / 关闭菜单' : 'Open menu / 打开菜单');
  document.body.classList.toggle('edition-menu-open', isOpen);
  if (isOpen) {
   (closeBtn || drawer.querySelector('a'))?.focus();
  } else if (drawer.contains(document.activeElement)) {
   toggle.focus();
  }
 }

 window.closeNavigation = () => {
  if (isOpen) setOpen(false);
 };

 toggle?.addEventListener('click', () => setOpen(!isOpen));
 closeBtn?.addEventListener('click', () => setOpen(false));
 drawer?.addEventListener('click', event => {
  if (event.target === drawer) setOpen(false);
 });
 document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && isOpen) setOpen(false);
 });

 // Smooth in-page hash links (#details) with reduced-motion support.
 document.addEventListener('click', event => {
  const link = event.target.closest('a[href^="#"]');
  if (!link) return;
  const href = link.getAttribute('href');
  if (!href || href.length <= 1) return;
  const target = document.querySelector(href);
  if (!target) return;
  event.preventDefault();
  target.scrollIntoView({ behavior: motion.matches ? 'auto' : 'smooth' });
 });
})();
