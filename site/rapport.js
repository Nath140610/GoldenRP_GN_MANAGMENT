// Une étape à la fois : qui tu es, où c'était, ce qu'il s'est passé.
const ident = location.pathname.split('/').filter(Boolean)[1], chemin = 'rapport/' + ident, place = 'rapport:' + ident + quelBot;
const sobre = matchMedia('(prefers-reduced-motion: reduce)').matches;
const COURBE = 'cubic-bezier(.22, 1, .36, 1)', RAPPORT_CARTE = 1536 / 874;
let f, point = null, saisie = {}, compte;

const ICONES = { loupe: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16ZM21 21l-4.3-4.3', plus: 'M5 12h14M12 5v14', moins: 'M5 12h14', retour: 'm15 18-6-6 6-6' };
function dessin(d, taille = 18, boite = 24) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS(s.namespaceURI, 'path');
  for (const [k, v] of [['viewBox', `0 0 ${boite} ${boite}`], ['width', taille], ['height', taille], ['aria-hidden', 'true']]) s.setAttribute(k, v);
  p.setAttribute('d', d); s.append(p);
  return s;
}
const animer = (n, images, options) => !sobre && n.animate ? n.animate(images, { easing: COURBE, fill: 'backwards', ...options }) : null;
// Le code en attente : aller le lire dans Discord peut recharger la page sur un téléphone.
function attente(v) {
  try {
    if (v !== undefined) return v ? sessionStorage.setItem(place + ':code', JSON.stringify(v)) : sessionStorage.removeItem(place + ':code');
    const c = JSON.parse(sessionStorage.getItem(place + ':code'));
    return c && Date.now() - c.le < 6e5 ? c : null;
  } catch { return null; }
}
const garder = () => { try { sessionStorage.setItem(place, JSON.stringify({ saisie, point })); } catch {} };

// Passe d'un écran à l'autre : l'ancien s'efface, le nouveau arrive du côté où l'on va.
let passage = 0;
async function montrer(ecran, { sens = 1, etape } = {}) {
  const scene = $('scene'), ancien = scene.firstElementChild, moi = ++passage;
  clearInterval(compte);
  if (ancien && !ancien.classList.contains('chargement')) {
    const a = animer(ancien, [{ opacity: 1, transform: 'none' }, { opacity: 0, transform: `translateX(${-16 * sens}px)` }], { duration: 160, fill: 'forwards' });
    if (a) await a.finished.catch(() => {});
    if (moi !== passage) return;
  }
  $('fil').hidden = !etape;
  [...$('fil').querySelectorAll('li')].forEach((li, i) => {
    li.className = i + 1 < etape ? 'fait' : '';
    i + 1 === etape ? li.setAttribute('aria-current', 'step') : li.removeAttribute('aria-current');
  });
  scene.replaceChildren(ecran); scrollTo(0, 0);
  [...ecran.children].slice(0, 6).forEach((n, i) => animer(n, [{ opacity: 0, transform: `translateX(${20 * sens}px)` }, { opacity: 1, transform: 'none' }], { duration: 420, delay: i * 45 }));
  const t = ecran.querySelector('h2');
  if (t && passage > 1) { t.tabIndex = -1; t.style.outline = 'none'; t.focus({ preventScroll: true }); }
}
const attendre = texte => el('div', {}, el('div', { className: 'chargement', role: 'status' }, orbe(), el('p', { textContent: texte })));
const avis = (titre, texte, ...suite) => el('div', {}, el('section', { className: 'message' }, el('h2', { textContent: titre }), el('p', { textContent: texte }), ...suite));

function afficherMoi() {
  const m = f.membre;
  $('moi').replaceChildren(...(m ? [el('img', { src: m.avatar, alt: '' }), el('b', { textContent: m.nom }),
    el('button', { className: 'btn doux', textContent: 'Changer', title: `Tu es ${m.nom}`, onclick: changer })] : []));
}
async function changer() {
  try { await api(chemin + '/oublier', 'POST', {}); } catch {}
  attente(null); saisie = {}; point = null;
  try { sessionStorage.removeItem(place); } catch {}
  f.membre = null; afficherMoi(); choisir(-1);
}

// ---- 1. qui tu es
async function choisir(sens = 1) {
  let gens;
  try { gens = (await api(chemin + '/membres')).membres; } catch (e) { return panne(e, () => choisir(sens)); }
  const simple = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const liste = el('div', { className: 'gens' }), reste = el('p', { className: 'indice' }), erreur = el('p', { className: 'erreur', role: 'alert' });
  const champ = el('input', { className: 'champ', type: 'search', placeholder: 'Cherche ton nom', 'aria-label': 'Cherche ton nom', autocomplete: 'off', spellcheck: false });
  const filtrer = () => {
    const mot = simple(champ.value.trim()), vus = gens.filter(m => simple(m.nom).includes(mot));
    liste.replaceChildren(...vus.slice(0, 40).map(m => {
      const b = el('button', { type: 'button' }, el('img', { src: m.avatar, alt: '', loading: 'lazy' }), el('span', { textContent: m.nom }));
      b.onclick = () => envoyer(m, b);
      return b;
    }));
    reste.textContent = !vus.length ? 'Personne avec ce nom sur le serveur' : vus.length > 40 ? `Et ${vus.length - 40} autres, écris ton nom pour te trouver` : '';
  };
  const envoyer = async (m, b) => {
    const c = attente();
    if (c && c.m.id === m.id && Date.now() - c.le < 45e3) return coder(c.m, c.ticket);
    erreur.textContent = ''; b.classList.add('choisi'); b.append(el('small', { textContent: 'Envoi du code…' }));
    const tous = [...liste.children, champ]; tous.forEach(x => x.disabled = true);
    try { const { ticket } = await api(chemin + '/code', 'POST', { membre: m.id }); attente({ m, ticket, le: Date.now() }); coder(m, ticket); }
    catch (e) { tous.forEach(x => x.disabled = false); b.classList.remove('choisi'); b.lastChild.remove(); erreur.textContent = e.message; erreur.scrollIntoView({ block: 'nearest', behavior: sobre ? 'auto' : 'smooth' }); }
  };
  champ.oninput = filtrer; filtrer();
  montrer(el('div', {}, el('h2', { textContent: 'Qui es-tu ?' }), el('p', { className: 'indice', textContent: 'Le bot t\'enverra un code en message privé. Aucune connexion à Discord.' }),
    el('div', { className: 'chercher' }, dessin(ICONES.loupe), champ), erreur, liste, reste), { sens, etape: 1 });
}

// ---- le code reçu en message privé
function coder(m, ticket) {
  const cases = Array.from({ length: 6 }, () => el('i')), erreur = el('p', { className: 'erreur', role: 'alert' });
  const champ = el('input', { inputMode: 'numeric', autocomplete: 'one-time-code', maxLength: 7, 'aria-label': 'Code à six chiffres' });
  const boite = el('div', { className: 'cases' }, champ, ...cases), encoreUn = el('button', { type: 'button', className: 'btn doux' });
  const peindre = () => cases.forEach((c, i) => { c.textContent = champ.value[i] || ''; c.classList.toggle('ici', i === Math.min(champ.value.length, 5)); });
  let occupe = false;
  champ.oninput = async () => {
    champ.value = champ.value.replace(/\D/g, '').slice(0, 6); peindre(); erreur.textContent = '';
    if (champ.value.length < 6 || occupe) return;
    occupe = true;
    try {
      await api(chemin + '/verifier', 'POST', { ticket, code: champ.value });
      attente(null); boite.classList.add('bon'); f = await api(chemin);
      if (!sobre) await new Promise(r => setTimeout(r, 350));
      afficherMoi(); reprendre(); situer();
    } catch (e) {
      erreur.textContent = e.message; champ.value = ''; peindre(); boite.classList.remove('bon');
      animer(boite, [0, -6, 6, -3, 0].map(x => ({ transform: `translateX(${x}px)` })), { duration: 280 }); champ.focus();
    }
    occupe = false;
  };
  const patienter = () => {
    let s = Math.max(0, 45 - Math.floor((Date.now() - (attente()?.le || 0)) / 1000)); clearInterval(compte); encoreUn.disabled = true;
    const dire = () => { encoreUn.textContent = s ? `Renvoyer le code dans ${s} s` : 'Renvoyer le code'; encoreUn.disabled = s > 0; if (!s--) clearInterval(compte); };
    dire(); compte = setInterval(dire, 1000);
  };
  encoreUn.onclick = async () => {
    encoreUn.disabled = true; erreur.textContent = '';
    try { ticket = (await api(chemin + '/code', 'POST', { membre: m.id })).ticket; attente({ m, ticket, le: Date.now() }); champ.value = ''; peindre(); champ.focus(); patienter(); }
    catch (e) { erreur.textContent = e.message; encoreUn.disabled = false; }
  };
  const ecran = el('div', { className: 'qui-code' }, el('img', { src: m.avatar, alt: '' }), el('h2', { textContent: 'Regarde tes messages privés' }),
    el('p', { className: 'indice', textContent: `Le bot vient d'écrire à ${m.nom} sur Discord` }), boite, erreur, encoreUn,
    el('button', { type: 'button', className: 'btn doux', textContent: 'Ce n\'est pas moi', onclick: () => choisir(-1) }));
  peindre();
  montrer(ecran, { etape: 1 }).then(() => { patienter(); champ.focus({ preventScroll: true }); });
}

// ---- 2. la carte
const secteur = p => f.carte.colonnes[Math.min(Math.floor(p.x * f.carte.colonnes.length), f.carte.colonnes.length - 1)] + (Math.min(Math.floor(p.y * f.carte.rangees), f.carte.rangees - 1) + 1);
function situer(sens = 1) {
  const monde = el('div', { className: 'monde' }, el('img', { src: '/s/carte.jpg', alt: '', draggable: false })), zone = el('div', { className: 'case' });
  const goutte = dessin('M12 29C12 29 3 17.5 3 11a9 9 0 0 1 18 0c0 6.500-9 18-9 18Z', 36, 24); goutte.setAttribute('viewBox', '0 0 24 30'); goutte.setAttribute('height', 45);
  const epingle = el('div', { className: 'epingle', hidden: true }, el('i'), goutte);
  const plus = el('button', { type: 'button', 'aria-label': 'Agrandir la carte' }, dessin(ICONES.plus)), moins = el('button', { type: 'button', 'aria-label': 'Réduire la carte' }, dessin(ICONES.moins));
  const carte = el('div', { className: 'carte', tabIndex: 0, role: 'application', 'aria-label': 'Carte du jeu. Flèches pour déplacer le repère, Entrée pour continuer.' }, monde, epingle, el('div', { className: 'zooms' }, plus, moins));
  const dit = el('p', { role: 'status', textContent: 'Touche l\'endroit de l\'intervention' }), suite = el('button', { type: 'button', className: 'btn fort grand', textContent: 'Continuer', disabled: true, onclick: () => raconter() });
  monde.append(zone);
  let v = { s: 1, x: 0, y: 0 }, course = 0;
  const MAX = 5, L = () => carte.clientWidth, H = () => carte.clientHeight, mh = () => L() / RAPPORT_CARTE;
  const borner = ({ s, x, y }) => {
    s = Math.min(Math.max(s, 1), MAX);
    const caler = (d, taille, cadre) => taille <= cadre ? (cadre - taille) / 2 : Math.min(0, Math.max(cadre - taille, d));
    return { s, x: caler(x, L() * s, L()), y: caler(y, mh() * s, H()) };
  };
  const poser = n => {
    v = borner(n); monde.style.transform = `translate(${v.x}px, ${v.y}px) scale(${v.s})`;
    carte.classList.toggle('zoom', v.s > 1.01); moins.disabled = v.s <= 1.01; plus.disabled = v.s >= MAX - .01;
    if (point) epingle.style.transform = `translate(${v.x + point.x * L() * v.s}px, ${v.y + point.y * mh() * v.s}px)`;
  };
  const aller = (but, duree = 520) => {
    cancelAnimationFrame(course);
    const de = v, a = borner(but), t0 = performance.now();
    if (sobre) return poser(a);
    const pas = t => {
      const p = Math.min((t - t0) / duree, 1), e = 1 - Math.pow(1 - p, 4);
      poser({ s: de.s + (a.s - de.s) * e, x: de.x + (a.x - de.x) * e, y: de.y + (a.y - de.y) * e });
      if (p < 1 && carte.isConnected) course = requestAnimationFrame(pas);
    };
    course = requestAnimationFrame(pas);
  };
  // Zoome en gardant sous le doigt l'endroit (cx, cy) du cadre.
  const vers = (s, cx = L() / 2, cy = H() / 2) => { s = Math.min(Math.max(s, 1), MAX); return { s, x: cx - (cx - v.x) / v.s * s, y: cy - (cy - v.y) / v.s * s }; };
  const marquer = (p, tombe = true) => {
    point = p; garder(); epingle.hidden = false; suite.disabled = false;
    const nom = secteur(p), col = f.carte.colonnes.indexOf(nom[0]);
    zone.style.left = col * 10 + '%'; zone.style.top = (nom[1] - 1) * 100 / 6 + '%'; zone.classList.add('vue');
    dit.replaceChildren('Lieu de l\'intervention', el('b', { textContent: 'Secteur ' + nom }));
    poser(v);
    if (tombe) {
      animer(goutte, [{ transform: 'translateY(-36px)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 380 });
      animer(epingle.firstChild, [{ transform: 'scale(2.4)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 380 });
    }
  };
  const doigts = new Map(); let depart = null, pince = null;
  const ici = ev => { const r = carte.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; };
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
  const lacher = ev => {
    if (!doigts.delete(ev.pointerId)) return;
    carte.classList.remove('tire');
    if (doigts.size < 2) pince = null;
    const d = depart; depart = null;
    if (ev.type === 'pointercancel' || !d || d.bouge) return;
    const x = (d.x - v.x) / (L() * v.s), y = (d.y - v.y) / (mh() * v.s);
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    marquer({ x, y });
    // Le premier toucher approche la carte, pour pouvoir viser juste au second.
    if (v.s < 2.2) { const s = 2.8; aller({ s, x: L() / 2 - x * L() * s, y: H() / 2 - y * mh() * s }); }
  };
  carte.onpointerup = carte.onpointercancel = lacher;
  carte.addEventListener('wheel', ev => { if (!ev.ctrlKey && v.s <= 1.01) return; ev.preventDefault(); const p = ici(ev); cancelAnimationFrame(course); poser(vers(v.s * Math.exp(-ev.deltaY / (ev.ctrlKey ? 120 : 500)), p.x, p.y)); }, { passive: false });
  plus.onclick = () => aller(vers(v.s * 1.7), 320); moins.onclick = () => aller(vers(v.s / 1.7), 320);
  carte.onkeydown = ev => {
    if (ev.target !== carte) return;
    if (ev.key === 'Enter' && point) return raconter();
    const k = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[ev.key];
    if (!k) return;
    ev.preventDefault(); const p = point || { x: .5, y: .5 }, n = .01 / Math.sqrt(v.s), b = t => Math.min(Math.max(t, 0), 1);
    marquer({ x: b(p.x + k[0] * n), y: b(p.y + k[1] * n * RAPPORT_CARTE) }, !point);
    if (v.s > 1.01) poser({ s: v.s, x: L() / 2 - point.x * L() * v.s, y: H() / 2 - point.y * mh() * v.s });
  };
  const taille = () => carte.isConnected ? poser(v) : removeEventListener('resize', taille);
  addEventListener('resize', taille);
  montrer(el('div', {}, el('h2', { textContent: 'Où ça s\'est passé ?' }), el('p', { className: 'indice', textContent: 'Touche la carte une première fois pour approcher, puis ajuste le repère' }), carte,
    el('div', { className: 'suivant' }, dit, suite)), { sens, etape: 2 }).then(() => { poser(v); if (point) marquer(point); });
}

// ---- 3. le récit
function raconter() {
  const erreur = el('p', { className: 'erreur', role: 'alert' }), bouton = el('button', { className: 'btn fort grand', textContent: 'Envoyer le rapport' });
  const champs = Object.fromEntries(f.questions.map(q => [q.id, champ({ ...q, defaut: saisie[q.id] })]));
  // L'extrait de carte : 112 × 72 pris dans une image large de 560.
  const l = 560, h = l / RAPPORT_CARTE, caler = (c, cadre, t) => Math.min(Math.max(c - cadre / 2, 0), t - cadre), gx = caler(point.x * l, 112, l), gy = caler(point.y * h, 72, h), vignette = el('i');
  vignette.style.backgroundPosition = `${-gx}px ${-gy}px`; vignette.style.setProperty('--px', point.x * l - gx + 'px'); vignette.style.setProperty('--py', point.y * h - gy + 'px');
  const form = el('form', {},
    el('button', { type: 'button', className: 'endroit', onclick: () => situer(-1) }, vignette, el('span', {}, el('b', { textContent: 'Secteur ' + secteur(point) }), el('small', { textContent: 'Lieu de l\'intervention' })), el('em', { textContent: 'Modifier' })),
    champs.lieu, el('div', { className: 'cote' }, champs.date, champs.heure), ...f.questions.filter(q => !['lieu', 'date', 'heure'].includes(q.id)).map(q => champs[q.id]), erreur, bouton);
  form.oninput = () => { for (const q of f.questions) saisie[q.id] = form.elements[q.id].value; garder(); };
  form.onsubmit = async ev => {
    ev.preventDefault(); form.oninput(); bouton.disabled = true; bouton.textContent = 'Envoi…'; erreur.textContent = '';
    try {
      const r = await api(chemin, 'POST', { reponses: { ...saisie, point } });
      saisie = {}; point = null; f.defauts = { matricule: f.questions.some(q => q.id === 'matricule') ? form.elements.matricule.value : '' };
      try { sessionStorage.removeItem(place); } catch {}
      finir(r);
    } catch (e) {
      bouton.disabled = false; bouton.textContent = 'Envoyer le rapport';
      if (e.code === 401) { f.membre = null; afficherMoi(); return choisir(-1); }
      erreur.textContent = e.message;
    }
  };
  montrer(el('div', {}, el('button', { type: 'button', className: 'btn doux retour', onclick: () => situer(-1) }, dessin(ICONES.retour), 'Retour à la carte'), el('h2', { textContent: 'Que s\'est-il passé ?' }), form), { etape: 3 });
}

function finir(r) {
  const feuille = el('img', { src: r.image, alt: 'Ton rapport' });
  montrer(el('div', { className: 'envoye' }, el('h2', { textContent: 'Rapport envoyé' }),
    el('p', { className: 'indice', textContent: r.prive ? 'Le staff l\'a reçu. Si tu t\'es trompé, le bot t\'a écrit en privé avec un bouton pour le supprimer.' : 'Le staff l\'a reçu. Tes messages privés sont fermés : si tu t\'es trompé, préviens le staff.' }),
    feuille, el('button', { type: 'button', className: 'btn grand', textContent: 'Faire un autre rapport', onclick: () => { reprendre(); situer(-1); } })), { etape: 4 })
    .then(() => animer(feuille, [{ opacity: 0, transform: 'translateY(56px) rotate(-3deg) scale(.94)' }, { opacity: 1, transform: 'none' }], { duration: 700, delay: 120 }));
}

// Ce qui était commencé dans cet onglet, sinon le rapport que la personne vient de supprimer.
function reprendre() {
  let s = null;
  try { s = JSON.parse(sessionStorage.getItem(place)); } catch {}
  const { point: p, ...d } = f.defauts || {};
  saisie = { ...d, ...Object.fromEntries(Object.entries(s?.saisie || {}).filter(([, v]) => v)) };
  if (!saisie.amende) delete saisie.amende;
  point = s?.point || p || null;
}
function panne(e, refaire) {
  if (encore(e)) { setTimeout(refaire, 3000); return montrer(attendre(REDEMARRE)); }
  montrer(avis('Impossible d\'ouvrir la page', e.message, el('button', { className: 'btn', textContent: 'Réessayer', onclick: () => location.reload() })));
}
async function ouvrir() {
  try { f = await api(chemin); } catch (e) { return panne(e, ouvrir); }
  document.body.dataset.style = f.style; $('icone').src = f.icone; $('chez').textContent = f.serveur;
  if (!f.ouvert) return montrer(avis('Les rapports sont fermés', 'Reviens plus tard, le staff peut les rouvrir.'));
  afficherMoi();
  const c = attente();
  if (!f.membre) return c ? coder(c.m, c.ticket) : choisir();
  reprendre(); situer();
}
ouvrir();
