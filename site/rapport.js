// Une étape à la fois : qui tu es, où c'était, ce qu'il s'est passé.
const ident = location.pathname.split('/').filter(Boolean)[1], chemin = 'rapport/' + ident, place = 'rapport:' + ident + quelBot;
let f, point = null, saisie = {}, compte;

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
function situer(sens = 1) {
  const zone = el('div', { className: 'case' });
  const goutte = dessin('M12 29C12 29 3 17.500 3 11a9 9 0 0 1 18 0c0 6.500-9 18-9 18Z', 36, 24); goutte.setAttribute('viewBox', '0 0 24 30'); goutte.setAttribute('height', 45);
  const epingle = el('div', { className: 'epingle', hidden: true }, el('i'), goutte);
  const dit = el('p', { role: 'status', textContent: 'Touche l\'endroit de l\'intervention' }), suite = el('button', { type: 'button', className: 'btn fort grand', textContent: 'Continuer', disabled: true, onclick: () => raconter() });
  const c = creerCarte({
    nom: 'Carte du jeu. Flèches pour déplacer le repère, Entrée pour continuer.', dessus: [epingle],
    bouge: () => { if (point) { const p = c.pixels(point); epingle.style.transform = `translate(${p.x}px, ${p.y}px)`; } },
    // Le premier toucher approche la carte, pour pouvoir viser juste au second.
    touche: p => { marquer(p); if (c.zoom < 2.2) c.viser(p, 2.8); },
  });
  c.monde.append(zone);
  const marquer = (p, tombe = true) => {
    point = p; garder(); epingle.hidden = false; suite.disabled = false;
    const nom = secteur(p, f.carte);
    zone.style.left = f.carte.colonnes.indexOf(nom[0]) * 10 + '%'; zone.style.top = (nom[1] - 1) * 100 / 6 + '%'; zone.classList.add('vue');
    dit.replaceChildren('Lieu de l\'intervention', el('b', { textContent: 'Secteur ' + nom }));
    c.poser();
    if (tombe) {
      animer(goutte, [{ transform: 'translateY(-36px)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 380 });
      animer(epingle.firstChild, [{ transform: 'scale(2.4)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 380 });
    }
  };
  c.carte.onkeydown = ev => {
    if (ev.target !== c.carte) return;
    if (ev.key === 'Enter' && point) return raconter();
    const k = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[ev.key];
    if (!k) return;
    ev.preventDefault(); const p = point || { x: .5, y: .5 }, n = .01 / Math.sqrt(c.zoom), b = t => Math.min(Math.max(t, 0), 1);
    marquer({ x: b(p.x + k[0] * n), y: b(p.y + k[1] * n * RAPPORT_CARTE) }, !point);
    if (c.zoom > 1.01) c.fixer(point);
  };
  montrer(el('div', {}, el('h2', { textContent: 'Où ça s\'est passé ?' }), el('p', { className: 'indice', textContent: 'Touche la carte une première fois pour approcher, puis ajuste le repère' }), c.carte,
    el('div', { className: 'suivant' }, dit, suite)), { sens, etape: 2 }).then(() => { c.poser(); if (point) marquer(point); });
}

// ---- 3. le récit
function raconter() {
  const erreur = el('p', { className: 'erreur', role: 'alert' }), bouton = el('button', { className: 'btn fort grand', textContent: 'Envoyer le rapport' });
  const champs = Object.fromEntries(f.questions.map(q => [q.id, champ({ ...q, defaut: saisie[q.id] })]));
  // L'extrait de carte : 112 × 72 pris dans une image large de 560.
  const l = 560, h = l / RAPPORT_CARTE, caler = (c, cadre, t) => Math.min(Math.max(c - cadre / 2, 0), t - cadre), gx = caler(point.x * l, 112, l), gy = caler(point.y * h, 72, h), vignette = el('i');
  vignette.style.backgroundPosition = `${-gx}px ${-gy}px`; vignette.style.setProperty('--px', point.x * l - gx + 'px'); vignette.style.setProperty('--py', point.y * h - gy + 'px');
  const form = el('form', {},
    el('button', { type: 'button', className: 'endroit', onclick: () => situer(-1) }, vignette, el('span', {}, el('b', { textContent: 'Secteur ' + secteur(point, f.carte) }), el('small', { textContent: 'Lieu de l\'intervention' })), el('em', { textContent: 'Modifier' })),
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
