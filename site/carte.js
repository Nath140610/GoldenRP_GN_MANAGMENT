// La carte du jeu : zoom, déplacement et toucher. Partagée par le rapport et la page du staff.
const RAPPORT_CARTE = 1536 / 874, COURBE = 'cubic-bezier(.22, 1, .36, 1)';
const sobre = matchMedia('(prefers-reduced-motion: reduce)').matches;
const ICONES = { loupe: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16ZM21 21l-4.3-4.3', plus: 'M5 12h14M12 5v14', moins: 'M5 12h14', retour: 'm15 18-6-6 6-6' };
function dessin(d, taille = 18, boite = 24) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS(s.namespaceURI, 'path');
  for (const [k, v] of [['viewBox', `0 0 ${boite} ${boite}`], ['width', taille], ['height', taille], ['aria-hidden', 'true']]) s.setAttribute(k, v);
  p.setAttribute('d', d); s.append(p);
  return s;
}
const animer = (n, images, options) => !sobre && n.animate ? n.animate(images, { easing: COURBE, fill: 'backwards', ...options }) : null;
const secteur = (p, c) => c.colonnes[Math.min(Math.floor(p.x * c.colonnes.length), c.colonnes.length - 1)] + (Math.min(Math.floor(p.y * c.rangees), c.rangees - 1) + 1);

// `bouge()` suit chaque mouvement, `touche({ x, y })` reçoit l'endroit touché, de 0 à 1.
function creerCarte({ nom, bouge = () => {}, touche = () => {}, dessus = [] }) {
  const monde = el('div', { className: 'monde' }, el('img', { src: '/s/carte.webp', alt: '', draggable: false }));
  const plus = el('button', { type: 'button', 'aria-label': 'Agrandir la carte' }, dessin(ICONES.plus)), moins = el('button', { type: 'button', 'aria-label': 'Réduire la carte' }, dessin(ICONES.moins));
  const carte = el('div', { className: 'carte', tabIndex: 0, role: 'application', 'aria-label': nom }, monde, ...dessus, el('div', { className: 'zooms' }, plus, moins));
  const MAX = 5, L = () => carte.clientWidth, H = () => carte.clientHeight, mh = () => L() / RAPPORT_CARTE;
  let v = { s: 1, x: 0, y: 0 }, course = 0;
  const borner = ({ s, x, y }) => {
    s = Math.min(Math.max(s, 1), MAX);
    const caler = (d, taille, cadre) => taille <= cadre ? (cadre - taille) / 2 : Math.min(0, Math.max(cadre - taille, d));
    return { s, x: caler(x, L() * s, L()), y: caler(y, mh() * s, H()) };
  };
  const poser = n => {
    v = borner(n); monde.style.transform = `translate(${v.x}px, ${v.y}px) scale(${v.s})`; monde.style.setProperty('--s', 1 / v.s);
    carte.classList.toggle('zoom', v.s > 1.01); moins.disabled = v.s <= 1.01; plus.disabled = v.s >= MAX - .01;
    bouge();
  };
  const aller = (but, duree = 520) => {
    cancelAnimationFrame(course);
    const de = v, a = borner(but), t0 = performance.now();
    if (sobre) return poser(a);
    const pas = t => {
      const p = Math.min(Math.max(t - t0, 0) / duree, 1), e = 1 - Math.pow(1 - p, 4);
      poser({ s: de.s + (a.s - de.s) * e, x: de.x + (a.x - de.x) * e, y: de.y + (a.y - de.y) * e });
      if (p < 1 && carte.isConnected) course = requestAnimationFrame(pas);
    };
    course = requestAnimationFrame(pas);
  };
  // Zoome en gardant sous le doigt l'endroit (cx, cy) du cadre.
  const vers = (s, cx = L() / 2, cy = H() / 2) => { s = Math.min(Math.max(s, 1), MAX); return { s, x: cx - (cx - v.x) / v.s * s, y: cy - (cy - v.y) / v.s * s }; };
  const centre = (p, s) => ({ s, x: L() / 2 - p.x * L() * s, y: H() / 2 - p.y * mh() * s });
  const ici = ev => { const r = carte.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; };
  const endroit = d => ({ x: (d.x - v.x) / (L() * v.s), y: (d.y - v.y) / (mh() * v.s) });
  const doigts = new Map(); let depart = null, pince = null;
  carte.onpointerdown = ev => {
    if (ev.target.closest('.zooms') || ev.button) return;
    cancelAnimationFrame(course); doigts.set(ev.pointerId, ici(ev)); try { carte.setPointerCapture(ev.pointerId); } catch {}
    if (doigts.size === 1) depart = { ...ici(ev), v, bouge: false };
    else if (doigts.size === 2) { const [a, b] = [...doigts.values()]; pince = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, s: v.s }; depart = null; }
  };
  carte.onpointermove = ev => {
    if (!doigts.has(ev.pointerId)) return;
    doigts.set(ev.pointerId, ici(ev));
    if (pince && doigts.size === 2) { const [a, b] = [...doigts.values()]; return poser(vers(pince.s * Math.hypot(a.x - b.x, a.y - b.y) / pince.d, (a.x + b.x) / 2, (a.y + b.y) / 2)); }
    if (!depart) return;
    const p = ici(ev), dx = p.x - depart.x, dy = p.y - depart.y;
    if (!depart.bouge && Math.hypot(dx, dy) < 8) return;
    depart.bouge = true; carte.classList.add('tire'); poser({ s: v.s, x: depart.v.x + dx, y: depart.v.y + dy });
  };
  carte.onpointerup = carte.onpointercancel = ev => {
    if (!doigts.delete(ev.pointerId)) return;
    carte.classList.remove('tire');
    if (doigts.size < 2) pince = null;
    const d = depart; depart = null;
    if (ev.type === 'pointercancel' || !d || d.bouge) return;
    const p = endroit(d);
    if (p.x >= 0 && p.x <= 1 && p.y >= 0 && p.y <= 1) touche(p);
  };
  carte.addEventListener('wheel', ev => { if (!ev.ctrlKey && v.s <= 1.01) return; ev.preventDefault(); const p = ici(ev); cancelAnimationFrame(course); poser(vers(v.s * Math.exp(-ev.deltaY / (ev.ctrlKey ? 120 : 500)), p.x, p.y)); }, { passive: false });
  plus.onclick = () => aller(vers(v.s * 1.7), 320); moins.onclick = () => aller(vers(v.s / 1.7), 320);
  const taille = () => carte.isConnected ? poser(v) : removeEventListener('resize', taille);
  addEventListener('resize', taille);
  return { carte, monde, poser: () => poser(v), viser: (p, s, duree) => aller(centre(p, s), duree), fixer: p => poser(centre(p, v.s)), endroit, ici,
    get zoom() { return v.s; }, pixels: p => ({ x: v.x + p.x * L() * v.s, y: v.y + p.y * mh() * v.s }) };
}
