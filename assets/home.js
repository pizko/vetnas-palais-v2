'use strict';
(() => {
  const hero = document.querySelector('.pastel-home .hero');
  if (!hero) return;
  const motion = matchMedia('(prefers-reduced-motion: no-preference)');
  const large = matchMedia('(min-width: 701px)');
  let frame = 0;
  const paint = () => {
    frame = 0;
    if (!motion.matches || !large.matches) return;
    const y = Math.min(hero.offsetHeight, Math.max(0, window.scrollY));
    hero.style.setProperty('--home-drift', `${-y * 0.12}px`);
    hero.style.setProperty('--home-photo', `${Math.min(13, y * 0.025)}px`);
  };
  const scroll = () => { if (!frame && motion.matches && large.matches) frame = requestAnimationFrame(paint); };
  const reset = () => {
    if (frame) cancelAnimationFrame(frame);
    frame = 0;
    hero.style.removeProperty('--home-drift');
    hero.style.removeProperty('--home-photo');
    scroll();
  };
  addEventListener('scroll', scroll, {passive: true});
  motion.addEventListener('change', reset);
  large.addEventListener('change', reset);
  scroll();
  if (!('IntersectionObserver' in window)) return;
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      observer.unobserve(entry.target);
      if (motion.matches) entry.target.classList.add('home-seen');
    }
  }, {threshold: 0.14});
  document.querySelectorAll('.pastel-home [data-reveal]').forEach(element => observer.observe(element));
})();
