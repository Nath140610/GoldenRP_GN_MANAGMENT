const $ = id => document.getElementById(id);
const cle = location.hash.slice(1); // vide en ligne : la session est dans un cookie
const CROIX = '<svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M3 3l8 8M11 3l-8 8"/></svg>';
const CRAYON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19z"/></svg>';
const GRIP = '<svg width="10" height="18" viewBox="0 0 10 18" fill="currentColor" aria-hidden="true"><circle cx="2" cy="3" r="1.6"/><circle cx="8" cy="3" r="1.6"/><circle cx="2" cy="9" r="1.6"/><circle cx="8" cy="9" r="1.6"/><circle cx="2" cy="15" r="1.6"/><circle cx="8" cy="15" r="1.6"/></svg>';
const quelBot = new URLSearchParams(location.search).get('bot') || '';
let etat, g, glisse = null, minuteur = null, passe = [], envoi = Promise.resolve();

function el(balise, props = {}, ...enfants) {
  const n = document.createElement(balise);
  for (const [k, v] of Object.entries(props)) {
    if (k === 'html') n.innerHTML = v;
    else if (k in n && k !== 'list') n[k] = v;
    else n.setAttribute(k, v);
  }
  n.append(...enfants);
  return n;
}
// À la place d'AbortSignal.timeout, inconnu des iPhone avant iOS 16.
function delai(ms) { const c = new AbortController(); setTimeout(() => c.abort(), ms); return c.signal; }
async function api(chemin, methode = 'GET', corps) {
  let r;
  try {
    // Une lecture sans réponse est abandonnée au bout de 20 s (90 s pour l'aperçu, long à dessiner) : elle sera relancée, la page ne reste pas figée.
    r = await fetch('/api/' + chemin, { method: methode, signal: methode === 'GET' ? delai(chemin.endsWith('apercu') ? 90e3 : 20e3) : undefined, headers: { 'X-Cle': cle, 'X-Demande': '1', 'X-Bot': quelBot, 'Content-Type': 'application/json' },
      body: corps && JSON.stringify(corps) });
  } catch { throw Error('Le site ne répond plus, réessaie dans un instant'); }
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 && etat?.en_ligne) location.reload();
  if (!r.ok) throw Object.assign(Error(d.erreur || 'Erreur du bot'), { code: r.status });
  return d;
}
function dire(texte, erreur = false) { $('etat').textContent = texte; $('etat').className = erreur ? 'erreur' : ''; }

// ---- modèle : liste à plat, chaque équipe connaît celle du dessus
const trouve = id => g.equipes.find(e => e.id === id);
const enfants = id => g.equipes.filter(e => e.parent === id);
function ranger() {
  const res = [];
  const visite = (id, p) => enfants(id).forEach(e => { res.push([e, p]); visite(e.id, p + 1); });
  visite(null, 0);
  g.equipes = res.map(([e]) => e);
  return res;
}
function estSous(id, ancetre) {
  for (let e = trouve(id); e; e = trouve(e.parent)) if (e.id === ancetre) return true;
  return false;
}
function change(action) {
  if (g.lecture) return;
  passe.push(JSON.stringify(g.equipes));
  if (passe.length > 60) passe.shift();
  action();
  dessiner();
  enregistrer();
}
function enregistrer() {
  if (g.lecture) return;
  dire('Enregistrement…');
  clearTimeout(minuteur);
  minuteur = setTimeout(envoyer, 350);
}
// Les envois se suivent : le dernier état gagne toujours.
function envoyer() {
  clearTimeout(minuteur); minuteur = null;
  const serveur = g;
  return envoi = envoi.then(async () => {
    try {
      const r = await api('serveurs/' + serveur.id, 'PUT', { equipes: serveur.equipes, titre: serveur.titre });
      serveur.codes = r.codes;
      if (serveur === g) { majGalons(); apercuBientot(); }
      if (!minuteur) dire(serveur.salon ? 'Enregistré, Discord se met à jour' : 'Enregistré');
    } catch (e) { dire(e.message, true); }
  });
}
function creer(parent) {
  if (g.equipes.length >= etat.max) return dire(`${etat.max} équipes au maximum`, true);
  const id = neuf();
  change(() => g.equipes.push({ id, nom: 'Nouvelle équipe', parent, insigne: '', membres: [] }));
  const champ = document.querySelector(`[data-id="${id}"] .nom`);
  champ.scrollIntoView({ block: 'center' }); champ.focus(); champ.select();
}
function supprimer(e) {
  // Les équipes du dessous remontent d'un cran, rien d'autre n'est perdu.
  change(() => {
    const i = g.equipes.indexOf(e);
    g.equipes.splice(i, 1);
    g.equipes.forEach(x => { if (x.parent === e.id) x.parent = e.parent; });
  });
  dire(`${e.nom} supprimée. Annuler pour revenir`);
}
function ajouter(membre, vers, depuis) {
  if (vers === depuis) return;
  change(() => {
    if (depuis) trouve(depuis).membres = trouve(depuis).membres.filter(m => m !== membre);
    if (vers && !trouve(vers).membres.includes(membre)) trouve(vers).membres.push(membre);
  });
}
function deplacer(id, cible, zone) {
  change(() => {
    const e = trouve(id);
    g.equipes.splice(g.equipes.indexOf(e), 1);
    if (!cible) { e.parent = null; g.equipes.push(e); return; }
    const c = trouve(cible);
    if (zone === 'dans') { e.parent = cible; g.equipes.push(e); return; }
    e.parent = c.parent;
    g.equipes.splice(g.equipes.indexOf(c) + (zone === 'apres' ? 1 : 0), 0, e);
  });
}
function clavier(e, ev) {
  const freres = enfants(e.parent), i = freres.indexOf(e);
  const faire = { ArrowUp: () => i > 0 && deplacer(e.id, freres[i - 1].id, 'avant'),
    ArrowDown: () => i < freres.length - 1 && deplacer(e.id, freres[i + 1].id, 'apres'),
    ArrowRight: () => i > 0 && deplacer(e.id, freres[i - 1].id, 'dans'),
    ArrowLeft: () => e.parent && deplacer(e.id, e.parent, 'apres') }[ev.key];
  if (!faire) return;
  ev.preventDefault(); faire();
  document.querySelector(`[data-id="${e.id}"] .poignee`)?.focus();
}

// ---- affichage
const vignette = code => etat.vignettes[code] || g.persos.find(p => 'p:' + p.id === code);
const insigneDe = e => vignette(e.insigne) || vignette(g.codes[e.id]) || etat.vignettes[etat.defaut];
const pluriel = n => n ? `${n} membre${n > 1 ? 's' : ''}` : 'Aucun membre';
function fiche(id) { return g.index[id] || (g.index = Object.fromEntries(g.membres.map(m => [m.id, m])))[id]; }
function dessiner() {
  const defile = $('zone').scrollTop;
  const lignes = ranger();
  $('equipes').replaceChildren(...lignes.map(([e, p]) => ligne(e, p)));
  if (!lignes.length && g.lecture) $('equipes').append(el('p', { className: 'vide', textContent: 'Aucune équipe créée sur ce serveur' }));
  else if (!lignes.length) $('equipes').append(el('div', { className: 'accueil' },
    el('h2', { textContent: 'Commence par une équipe' }),
    el('p', { textContent: etat.exemple }),
    el('button', { className: 'btn fort', textContent: 'Créer la première équipe', onclick: () => creer(null) })));
  $('zone').scrollTop = defile;
  $('annuler').disabled = !passe.length;
  $('grades').hidden = lignes.length < 2;
  $('compte').textContent = lignes.length ? `${lignes.length} sur ${etat.max}` : '';
  liaisons(); listeMembres();
}
function liaisons() {
  for (const n of document.querySelectorAll('.equipe[data-lie]')) {
    const haut = document.querySelector(`[data-id="${n.dataset.lie}"]`);
    n.style.setProperty('--h', n.offsetTop - haut.offsetTop - haut.offsetHeight - 10 + 'px');
  }
}
function majGalons() {
  for (const e of g.equipes) {
    const img = document.querySelector(`[data-id="${e.id}"] .galon img`);
    const v = insigneDe(e);
    if (img) { img.src = v.image; img.alt = v.nom; }
  }
}
function ligne(e, p) {
  const v = insigneDe(e);
  const n = el('section', { className: 'equipe', 'data-id': e.id, 'aria-label': e.nom });
  n.style.setProperty('--p', Math.min(p, 8));
  if (e.parent) n.dataset.lie = e.parent;
  const poignee = el('button', { className: 'poignee', html: GRIP,
    title: 'Glisser pour déplacer, ou utiliser les flèches du clavier', 'aria-label': `Déplacer ${e.nom}`, onkeydown: ev => clavier(e, ev) });
  saisir(poignee, n, { type: 'equipe', id: e.id });
  const nom = el('input', { className: 'nom', value: e.nom, maxLength: 60, 'aria-label': "Nom de l'équipe", readOnly: !!g.lecture, tabIndex: g.lecture ? -1 : 0 });
  nom.onkeydown = ev => { if (ev.key === 'Enter') nom.blur(); if (ev.key === 'Escape') { nom.value = e.nom; nom.blur(); } };
  // Sans tout redessiner : sinon le clic qui fait quitter le champ serait perdu.
  nom.onchange = () => {
    const v = nom.value.trim();
    if (!v || v === e.nom) { nom.value = e.nom; return; }
    passe.push(JSON.stringify(g.equipes));
    trouve(e.id).nom = v;
    $('annuler').disabled = false;
    listeMembres(); enregistrer();
  };
  const puces = e.membres.map(id => {
    const m = fiche(id);
    if (!m) return '';
    const x = el('div', { className: 'puce', title: m.pseudo },
      el('img', { src: m.avatar, alt: '', draggable: false }), el('span', { textContent: m.nom }),
      el('button', { className: 'x', html: CROIX, 'aria-label': `Retirer ${m.nom}`, onclick: () => ajouter(id, null, e.id) }));
    saisir(x, x, { type: 'membre', id, depuis: e.id });
    return x;
  }).filter(Boolean);
  n.append(poignee,
    el('button', { className: 'galon', title: "Changer l'insigne", disabled: !!g.lecture, onclick: () => ouvrirInsignes(e) },
      el('img', { src: v.image, alt: v.nom, draggable: false })),
    el('div', { className: 'corps' }, nom, el('div', { className: 'puces' }, ...puces,
      el('button', { className: 'ajout', textContent: 'Ajouter', onclick: () => choisirMembre(e) }))),
    el('div', { className: 'actions' },
      el('button', { className: 'btn doux', textContent: 'Équipe en dessous', onclick: () => creer(e.id) }),
      el('button', { className: 'x', html: CROIX, 'aria-label': `Supprimer ${e.nom}`, title: "Supprimer l'équipe", onclick: () => supprimer(e) })));
  return n;
}
const simple = s => s.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
const correspond = (m, q) => simple(m.nom + ' ' + m.pseudo).includes(simple(q.trim()));
function listeMembres() {
  const dans = {};
  g.equipes.forEach(e => e.membres.forEach(m => (dans[m] ||= []).push(e.nom)));
  const vus = g.membres.filter(m => correspond(m, $('cherche').value) && !($('libres').checked && dans[m.id]));
  $('membres').replaceChildren(...vus.slice(0, 300).map(m => {
    const n = el('div', { className: 'membre' },
      el('img', { src: m.avatar, alt: '', loading: 'lazy', draggable: false }),
      el('div', {}, el('b', { textContent: m.nom }), el('small', { textContent: dans[m.id]?.join(', ') || 'Sans équipe' })));
    saisir(n, n, { type: 'membre', id: m.id });
    return n;
  }));
  if (!vus.length) $('membres').append(el('p', { className: 'vide', textContent: 'Aucun membre trouvé' }));
  else if (vus.length > 300) $('membres').append(el('p', { className: 'vide', textContent: `${vus.length - 300} autres, utilise la recherche` }));
}

// ---- glisser-déposer, à la souris comme au doigt
let attente = null, fantome = null, dernier = null;
function saisir(prise, noeud, quoi) {
  prise.addEventListener('pointerdown', ev => {
    if (g.lecture || ev.button || ev.target.closest('.x')) return;
    attente = { quoi, noeud, x: ev.clientX, y: ev.clientY };
  });
}
function partir() {
  const r = attente.noeud.getBoundingClientRect();
  glisse = attente.quoi;
  fantome = attente.noeud.cloneNode(true);
  fantome.classList.add('fantome');
  fantome.removeAttribute('data-id'); fantome.removeAttribute('data-lie');
  fantome.style.width = r.width + 'px';
  fantome.dx = attente.x - r.left; fantome.dy = attente.y - r.top;
  document.body.append(fantome); document.body.classList.add('en-main');
  attente.noeud.classList.add('glisse');
  requestAnimationFrame(defiler);
}
function nettoyer() {
  document.querySelectorAll('.avant,.apres,.dans').forEach(n => n.classList.remove('avant', 'apres', 'dans'));
  $('cote').classList.remove('cible'); $('legende').hidden = true;
}
function viser(ev) {
  const sous = document.elementFromPoint(ev.clientX, ev.clientY);
  const n = sous?.closest('.equipe'), id = n?.dataset.id;
  if (glisse.type === 'membre') {
    if (n) return { n, id, zone: 'dans', texte: id === glisse.depuis ? '' : `Ajouter à ${trouve(id).nom}` };
    if (glisse.depuis && sous?.closest('#cote')) return { retirer: true, texte: `Retirer de ${trouve(glisse.depuis).nom}` };
    return null;
  }
  if (!n) return sous?.closest('#zone') ? { id: null, texte: 'Tout en bas, au premier niveau' } : null;
  if (estSous(id, glisse.id)) return null;
  const r = n.getBoundingClientRect(), y = (ev.clientY - r.top) / r.height, nom = trouve(id).nom;
  if (y < .28) return { n, id, zone: 'avant', texte: `Au-dessus de ${nom}, même niveau` };
  if (y > .72 && !enfants(id).some(e => e.id !== glisse.id)) return { n, id, zone: 'apres', texte: `Après ${nom}, même niveau` };
  return { n, id, zone: 'dans', texte: `Sous les ordres de ${nom}` };
}
function survoler() {
  const v = viser(dernier), l = $('legende');
  nettoyer();
  fantome.style.left = dernier.clientX - fantome.dx + 'px';
  fantome.style.top = dernier.clientY - fantome.dy + 'px';
  if (!v) return;
  v.n?.classList.add(v.zone);
  if (v.retirer) $('cote').classList.add('cible');
  if (v.texte) {
    l.textContent = v.texte; l.hidden = false;
    l.style.left = Math.min(dernier.clientX + 16, innerWidth - l.offsetWidth - 8) + 'px';
    l.style.top = Math.min(dernier.clientY + 20, innerHeight - 40) + 'px';
  }
}
function defiler() {
  if (!glisse) return;
  const bord = $('zone').getBoundingClientRect(), y = dernier.clientY, avant = $('zone').scrollTop;
  if (dernier.clientX > bord.left) $('zone').scrollTop += y > bord.bottom - 60 ? 10 : y < bord.top + 40 ? -10 : 0;
  if ($('zone').scrollTop !== avant) survoler();
  requestAnimationFrame(defiler);
}
document.addEventListener('pointermove', ev => {
  if (!attente) return;
  dernier = ev;
  if (!glisse && Math.hypot(ev.clientX - attente.x, ev.clientY - attente.y) > 5) partir();
  if (glisse) { ev.preventDefault(); survoler(); }
});
document.addEventListener('pointerup', ev => {
  const q = glisse, v = q && viser(ev);
  fin();
  if (!v) return;
  if (q.type === 'membre') ajouter(q.id, v.retirer ? null : v.id, q.depuis);
  else deplacer(q.id, v.id, v.zone);
});
document.addEventListener('pointercancel', fin);
document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && glisse) fin(); });
function fin() {
  if (glisse) nettoyer();
  glisse = attente = null;
  fantome?.remove(); fantome = null;
  document.body.classList.remove('en-main');
  document.querySelectorAll('.glisse').forEach(n => n.classList.remove('glisse'));
}

// ---- fenêtres
let pour = null; // équipe dont on choisit l'insigne, ou null depuis le bouton « Insignes »
function ouvrirInsignes(e) {
  pour = e?.id || null;
  $('t-galon').textContent = e ? `Insigne de ${e.nom}` : 'Insignes';
  $('c-galon').value = '';
  remplirInsignes();
  $('d-galon').showModal();
}
function remplirInsignes() {
  const q = simple($('c-galon').value.trim()), actuel = pour && trouve(pour).insigne;
  const poser = code => {
    if (!pour) return;
    $('d-galon').close();
    change(() => trouve(pour).insigne = code);
  };
  const tuile = (code, v, modifier) => {
    const b = el('button', { className: 'tuile', onclick: () => pour ? poser(code) : modifier(), title: v.nom },
      el('img', { src: v.image, alt: '' }), el('span', { textContent: v.nom }));
    b.setAttribute('aria-pressed', actuel === code);
    return el('div', { className: 'case' }, b, el('button', { className: 'x modif', html: CRAYON, onclick: modifier,
      'aria-label': `${code.startsWith('p:') ? 'Modifier' : 'Personnaliser'} ${v.nom}`,
      title: code.startsWith('p:') ? 'Modifier' : 'Personnaliser une copie' }));
  };
  const rayon = (titre, tuiles) => tuiles.length ? [el('h3', { textContent: titre }), el('div', { className: 'grille' }, ...tuiles)] : [];
  const garde = v => simple(v.nom + ' ' + (v.famille || '')).includes(q);
  const miens = g.persos.filter(garde).map(p => tuile('p:' + p.id, p, () => ouvrirAtelier(p)));
  if (!q) {
    miens.unshift(el('div', { className: 'case' }, el('button', { className: 'tuile neuve', onclick: () => ouvrirAtelier(null, pour ? insigneDe(trouve(pour)).modele : null) },
      el('b', { textContent: '+' }), el('span', { textContent: 'Créer un insigne' }))));
    if (pour) {
      const auto = el('button', { className: 'tuile neuve', onclick: () => poser('') }, el('b', { textContent: 'Auto' }), el('span', { textContent: "Selon le nom" }));
      auto.setAttribute('aria-pressed', actuel === '');
      miens.unshift(el('div', { className: 'case' }, auto));
    }
  }
  const familles = {};
  for (const [c, v] of Object.entries(etat.vignettes)) if (garde(v))
    (familles[v.famille] ||= []).push(tuile(c, v, () => ouvrirAtelier(null, v.modele, v.nom)));
  $('rayons').replaceChildren(...rayon('Tes insignes', miens), ...Object.entries(familles).flatMap(([f, t]) => rayon(f, t)));
  if (!$('rayons').children.length) $('rayons').append(el('p', { className: 'vide', textContent: 'Aucun insigne trouvé' }));
}
$('c-galon').oninput = remplirInsignes;
$('insignes').onclick = () => ouvrirInsignes(null);

// ---- atelier : composer un insigne, le serveur dessine l'aperçu
const FONDS = ['#22314f', '#14171d', '#1f5c99', '#123a5e', '#3a4a3a', '#5b2333', '#a8242c', '#e8edf4'];
const FILS = ['#e8edf4', '#ffffff', '#e3c06c', '#7ab2e2', '#c9ced6', '#d8303a', '#22314f', '#14171d'];
let brouillon = null, essai = 0, minuteurEssai = null;
function ouvrirAtelier(perso, depart, nom) {
  const base = { forme: 'rect', fond: FONDS[0], fil: FILS[0], galon: 'aucun', nombre: 1, embleme: etat.embleme, texte: '' };
  brouillon = { id: perso?.id || null, modele: { ...base, ...(perso?.modele || depart) } };
  $('a-nom').value = perso?.nom || (nom ? `${nom} (copie)` : '');
  $('a-texte').value = brouillon.modele.texte;
  $('t-atelier').textContent = perso ? "Modifier l'insigne" : 'Créer un insigne';
  $('a-supprimer').hidden = !perso; $('a-supprimer').textContent = 'Supprimer'; $('a-erreur').textContent = '';
  $('a-image').value = '';
  dessinerAtelier(); $('d-atelier').showModal(); $('a-nom').focus();
}
function dessinerAtelier() {
  const m = brouillon.modele;
  const regler = (cle, v) => () => { m[cle] = v; if (cle !== 'fond') delete m.image; dessinerAtelier(); };
  const segments = (id, cle, choix) => $(id).replaceChildren(...choix.map(([v, texte]) => {
    const b = el('button', { type: 'button', textContent: texte, onclick: regler(cle, v) });
    b.setAttribute('aria-pressed', m[cle] === v); return b;
  }));
  segments('a-forme', 'forme', Object.entries(etat.formes));
  if (m.image) $('a-forme').querySelectorAll('button').forEach((b, i) => b.onclick = () => { m.forme = Object.keys(etat.formes)[i]; dessinerAtelier(); });
  segments('a-galon', 'galon', Object.entries(etat.galons));
  segments('a-nombre', 'nombre', [1, 2, 3, 4, 5].map(n => [n, String(n)]));
  $('l-nombre').hidden = m.galon === 'aucun';
  $('a-embleme').replaceChildren(...Object.entries(etat.emblemes).map(([c, v]) => {
    const b = el('button', { type: 'button', title: v.nom, onclick: regler('embleme', c) },
      c === 'aucun' ? 'Aucun' : el('img', { src: v.image, alt: v.nom }));
    b.setAttribute('aria-pressed', m.embleme === c); return b;
  }));
  const couleurs = (id, cle, liste) => {
    const libre = el('input', { type: 'color', value: m[cle], title: 'Autre couleur', 'aria-label': 'Autre couleur' });
    libre.oninput = () => { m[cle] = libre.value; $(id).querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', false)); essayer(); };
    $(id).replaceChildren(...liste.map(c => {
      const b = el('button', { type: 'button', title: c, 'aria-label': `Couleur ${c}`, onclick: () => { m[cle] = c; dessinerAtelier(); } });
      b.style.background = c; b.setAttribute('aria-pressed', m[cle] === c); return b;
    }), libre);
  };
  couleurs('a-fond', 'fond', FONDS); couleurs('a-fil', 'fil', FILS);
  $('a-retirer').hidden = !m.image;
  document.querySelectorAll('.sans-image').forEach(n => n.classList.toggle('eteint', !!m.image));
  essayer();
}
function essayer() {
  clearTimeout(minuteurEssai);
  minuteurEssai = setTimeout(async () => {
    const n = ++essai;
    try {
      const r = await api('insigne', 'POST', { modele: brouillon.modele });
      if (n !== essai) return; // une réponse plus récente est attendue
      $('a-grand').src = $('a-petit').src = r.image; $('a-erreur').textContent = '';
    } catch (e) { if (n === essai) $('a-erreur').textContent = e.message; }
  }, 90);
}
$('a-texte').oninput = () => { brouillon.modele.texte = $('a-texte').value; delete brouillon.modele.image; essayer(); };
$('a-retirer').onclick = () => { delete brouillon.modele.image; $('a-image').value = ''; dessinerAtelier(); };
$('a-image').onchange = async () => {
  const f = $('a-image').files[0];
  if (!f) return;
  try {
    // Recadrée et réduite ici : le serveur ne reçoit qu'une petite image carrée.
    const im = await createImageBitmap(f), c = el('canvas', { width: 256, height: 256 }), k = 256 / Math.min(im.width, im.height);
    const x = c.getContext('2d'); x.imageSmoothingQuality = 'high';
    x.drawImage(im, (256 - im.width * k) / 2, (256 - im.height * k) / 2, im.width * k, im.height * k);
    brouillon.modele.image = c.toDataURL('image/png');
    if (!$('a-nom').value) $('a-nom').value = f.name.replace(/\.[^.]+$/, '').slice(0, 40);
    dessinerAtelier();
  } catch { $('a-erreur').textContent = "Cette image ne s'ouvre pas : choisis un PNG, JPG ou WebP"; }
};
async function envoyerPersos(liste) {
  const serveur = g;
  const r = await api(`serveurs/${serveur.id}/insignes`, 'PUT', { persos: liste.map(({ id, nom, modele }) => ({ id, nom, modele })) });
  serveur.persos = r.persos; serveur.codes = r.codes;
  if (serveur === g) { majGalons(); apercuBientot(); }
}
const neuf = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), o => o.toString(16).padStart(2, '0')).join('');
$('f-atelier').onsubmit = async ev => {
  ev.preventDefault();
  const p = { id: brouillon.id || neuf(), nom: $('a-nom').value.trim() || 'Insigne', modele: brouillon.modele };
  const creation = !brouillon.id;
  $('a-valider').disabled = true;
  try {
    if (minuteur) envoyer();
    await envoi;
    await envoyerPersos(creation ? [...g.persos, p] : g.persos.map(x => x.id === p.id ? p : x));
    $('d-atelier').close();
    if (creation && pour) { $('d-galon').close(); change(() => trouve(pour).insigne = 'p:' + p.id); }
    else remplirInsignes();
    dire('Insigne enregistré');
  } catch (e) { $('a-erreur').textContent = e.message; }
  $('a-valider').disabled = false;
};
$('a-supprimer').onclick = async () => {
  const utilise = g.equipes.filter(e => e.insigne === 'p:' + brouillon.id).length;
  if ($('a-supprimer').textContent === 'Supprimer') { // un second clic confirme
    $('a-supprimer').textContent = 'Confirmer la suppression';
    if (utilise) $('a-erreur').textContent = `Utilisé par ${utilise} équipe${utilise > 1 ? 's' : ''}, qui repassera en automatique`;
    return;
  }
  try { await envoyerPersos(g.persos.filter(p => p.id !== brouillon.id)); $('d-atelier').close(); remplirInsignes(); }
  catch (e) { $('a-erreur').textContent = e.message; }
};

function choisirMembre(e) {
  $('t-ajout').textContent = `Ajouter à ${e.nom}`;
  const remplir = () => $('liste').replaceChildren(...g.membres
    .filter(m => !trouve(e.id).membres.includes(m.id) && correspond(m, $('c-ajout').value)).slice(0, 60)
    .map(m => el('button', { className: 'choix', onclick: () => { ajouter(m.id, e.id); $('c-ajout').value = ''; remplir(); $('c-ajout').focus(); } },
      el('img', { src: m.avatar, alt: '' }), m.nom)));
  $('c-ajout').value = ''; $('c-ajout').oninput = remplir;
  $('c-ajout').onkeydown = ev => { if (ev.key === 'Enter') $('liste').firstChild?.click(); };
  remplir(); $('d-ajout').showModal(); $('c-ajout').focus();
}
// ---- ordre des grades : le serveur propose, le gérant décide
async function ouvrirGrades() {
  const serveur = g;
  try {
    if (minuteur) envoyer();
    await envoi;
    const r = await api(`serveurs/${serveur.id}/ordre`);
    if (serveur !== g) return;
    $('n-grades').textContent = !r.a_ranger ? 'Tes grades sont déjà du plus fort au moins fort.'
      : serveur.autre ? "Voici l'ordre proposé, du plus fort au moins fort. Le gérant du serveur pourra l'accepter à sa prochaine connexion."
      : "Voici tes équipes du plus fort au moins fort. Seul l'ordre change : les membres restent dans leur équipe, et ton ordre actuel est gardé en double.";
    $('l-grades').replaceChildren(...r.equipes.map((e, i) => {
      const x = serveur.equipes.find(y => y.id === e.id), n = el('li', {}, el('b', { textContent: i + 1 }),
        el('img', { src: (x ? insigneDe(x) : etat.vignettes.grenade1).image, alt: '' }), el('span', {}, e.nom,
          el('small', { textContent: [e.avant !== i + 1 && `Avant : place ${e.avant}`, !e.connu && 'Grade non reconnu, à vérifier'].filter(Boolean).join('. ') })));
      n.style.setProperty('--p', Math.min(e.niveau, 4)); return n;
    }));
    $('g-ranger').hidden = $('g-garder').hidden = !r.a_ranger || serveur.lecture;
    $('g-revenir').hidden = !r.copie || serveur.lecture;
    if (!$('d-grades').open) $('d-grades').showModal();
  } catch (e) { dire(e.message, true); }
}
async function changerOrdre(choix, fait) {
  const serveur = g, boutons = ['g-ranger', 'g-garder', 'g-revenir'].map($);
  boutons.forEach(b => b.disabled = true);
  try {
    const avant = JSON.stringify(serveur.equipes), r = await api(`serveurs/${serveur.id}/ordre`, 'POST', { choix });
    serveur.ordre = false; $('d-grades').close();
    if (choix !== 'garder') { passe.push(avant); serveur.equipes = r.equipes; dessiner(); apercuBientot(); }
    dire(fait);
  } catch (e) { $('n-grades').textContent = e.message; }
  boutons.forEach(b => b.disabled = false);
}
$('grades').onclick = ouvrirGrades;
$('g-ranger').onclick = () => changerOrdre('ranger', "Grades remis dans l'ordre");
$('g-garder').onclick = () => changerOrdre('garder', 'Ton ordre est gardé');
$('g-revenir').onclick = () => changerOrdre('revenir', "L'ordre d'avant est remis");

document.querySelectorAll('[data-ferme]').forEach(b => b.onclick = () => b.closest('dialog').close());
document.querySelectorAll('dialog').forEach(d => d.onclick = ev => { if (ev.target === d) d.close(); });

$('nouvelle').onclick = () => creer(null);
$('cherche').oninput = $('libres').onchange = listeMembres;
$('annuler').onclick = () => { g.equipes = JSON.parse(passe.pop()); dessiner(); enregistrer(); };
document.addEventListener('keydown', ev => {
  if ((ev.ctrlKey || ev.metaKey) && ev.key === 'z' && !/INPUT/.test(ev.target.tagName) && passe.length) { ev.preventDefault(); $('annuler').click(); }
});
// ---- aperçu en direct
let numero = 0, minuteurApercu = null;
function apercuBientot() { clearTimeout(minuteurApercu); minuteurApercu = setTimeout(rafraichirApercu, 500); }
async function rafraichirApercu() {
  const n = ++numero, serveur = g;
  $('planches').classList.add('charge');
  if (!$('planches').querySelector('img')) $('planches').replaceChildren(el('div', { className: 'chargement' }, orbe()));
  try {
    const r = await api(`serveurs/${serveur.id}/apercu`);
    if (n !== numero || serveur !== g) return;
    $('planches').replaceChildren(...r.planches.map((src, i) => el('img', { src, alt: `Planche ${i + 1}` })));
    if (!r.planches.length) $('planches').append(el('p', { className: 'vide', textContent: "L'organigramme apparaîtra ici dès ta première équipe" }));
  } catch (e) { if (n === numero) $('planches').replaceChildren(el('p', { className: 'vide', textContent: e.message })); }
  if (n === numero) $('planches').classList.remove('charge');
}
$('voir').onclick = () => $('discord').classList.add('ouvert');
$('replier').onclick = () => $('discord').classList.remove('ouvert');
$('titre-image').onchange = () => { g.titre = $('titre-image').value.trim(); enregistrer(); };
$('salon').onchange = boutonPublier;
function boutonPublier() {
  $('publier').textContent = !g.salon ? 'Publier' : g.salon === $('salon').value ? 'Mettre à jour' : 'Déplacer ici';
}
$('publier').onclick = async () => {
  $('publier').disabled = true; dire('Envoi dans Discord…');
  try {
    if (minuteur) envoyer();
    await envoi;
    g.salon = (await api(`serveurs/${g.id}/publier`, 'POST', { salon: $('salon').value })).salon;
    dire('Publié dans Discord');
  } catch (e) { dire(e.message, true); }
  $('publier').disabled = false; boutonPublier();
};
async function reglerPromos() {
  const serveur = g, voulu = $('promos').checked ? $('salon-promos').value : null;
  $('promos').disabled = $('salon-promos').disabled = true;
  try {
    if (minuteur) envoyer(); // les changements déjà faits comptent comme point de départ
    await envoi;
    serveur.annonces = (await api(`serveurs/${serveur.id}/annonces`, 'PUT', { salon: voulu })).annonces;
    dire(serveur.annonces ? 'Annonces de promotion activées' : 'Annonces de promotion coupées');
  } catch (e) { dire(e.message, true); }
  $('promos').disabled = $('salon-promos').disabled = false;
  if (serveur === g) afficherPromos();
}
function afficherPromos() {
  $('promos').checked = !!g.annonces; $('promos-detail').hidden = !g.annonces;
  $('salon-promos').value = g.annonces || g.salon || g.salons[0]?.id || '';
}
$('promos').onchange = $('salon-promos').onchange = reglerPromos;
function choisirServeur(id) {
  g = etat.serveurs.find(s => s.id === id); g.index = {}; passe = [];
  document.body.classList.toggle('lecture', g.lecture);
  $('titre-image').readOnly = g.lecture;
  const quand = g.modif && new Date(g.modif.le * 1000).toLocaleString('fr-FR', { dateStyle: 'long', timeStyle: 'short' });
  const modif = quand ? `Dernière modification le ${quand}${g.modif.par ? ` par ${g.modif.par}` : ''}` : '';
  $('bandeau').textContent = [g.autre ? 'Lecture seule, tu ne gères pas ce serveur' : g.pause && 'Le bot est en pause sur ce serveur, rien ne peut être modifié', modif].filter(Boolean).join('. ');
  $('bandeau').hidden = !$('bandeau').textContent;
  $('formulaires').href = `/formulaires?serveur=${g.id}${location.hash}`;
  $('titre').textContent = g.nom; document.title = `Équipes de ${g.nom}`;
  $('icone').src = g.icone || etat.bots.find(b => b.code === etat.bot)?.logo || '/s/logo.png';
  $('titre-image').value = g.titre; $('titre-image').placeholder = g.nom;
  $('salon').replaceChildren(...g.salons.map(s => el('option', { value: s.id, textContent: '# ' + s.nom })));
  if (g.salon) $('salon').value = g.salon;
  $('salon-promos').replaceChildren(...[...$('salon').children].map(o => o.cloneNode(true)));
  afficherPromos();
  $('planches').replaceChildren();
  boutonPublier(); dessiner(); rafraichirApercu();
  if (g.ordre && !g.lecture) ouvrirGrades(); // proposé à la connexion, jusqu'à ce que le gérant réponde
  dire(g.lecture ? (g.salon ? 'Publié dans Discord' : 'Pas encore publié') : g.salon ? 'À jour' : '');
}
$('sortir').onclick = async () => { if (minuteur) envoyer(); await envoi; await api('deconnexion', 'POST').catch(() => {}); location.href = '/'; };
addEventListener('beforeunload', ev => { if (minuteur) ev.preventDefault(); });
// ---- choix du bot, tout en haut
function allerBot(code, serveur) {
  const q = new URLSearchParams();
  if (code !== 'gendarmerie') q.set('bot', code);
  if (serveur) q.set('serveur', serveur);
  const vers = '/' + (String(q) && '?' + q) + location.hash;
  if (vers === location.pathname + location.search + location.hash) location.reload();
  else location.href = vers;
}
async function quitterVers(code, serveur) { if (minuteur) envoyer(); await envoi; allerBot(code, serveur); }
const logoBot = b => el('img', { src: b.logo, alt: '' });
function montrerBots() {
  document.body.dataset.bot = etat.bot;
  const onglet = b => {
    const n = el('button', { className: 'onglet', title: `Bot ${b.nom}`, onclick: () => b.code === etat.bot || quitterVers(b.code, b.serveurs.find(s => s.id === g?.id)?.id) },
      logoBot(b), el('span', { textContent: b.nom }));
    n.setAttribute('aria-pressed', b.code === etat.bot);
    return n;
  };
  // Seulement les bots que la personne utilise déjà ; les autres s'ajoutent avec le plus.
  $('bots').replaceChildren(...etat.bots.filter(b => b.code === etat.bot || b.serveurs.length).map(onglet),
    el('button', { className: 'plus', textContent: '+', title: 'Ajouter un bot', 'aria-label': 'Ajouter un bot', onclick: () => ouvrirBots() }));
  return etat.bots.find(b => b.code === etat.bot);
}
let veille = null;
function finVeille() { clearInterval(veille); veille = null; }
function ouvrirBots(bot) {
  finVeille();
  $('n-bots').textContent = '';
  $('b-bots').hidden = !bot;
  $('t-bots').textContent = bot ? `Ajouter le bot ${bot.nom}` : 'Ajouter un bot';
  if (bot) choisirLieu(bot);
  else $('l-bots').replaceChildren(...etat.bots.map(b => {
    const n = b.serveurs.length, detail = b.souci || (n ? `Déjà sur ${n > 1 ? `${n} de tes serveurs` : b.serveurs[0].nom}` : 'Pas encore sur tes serveurs');
    return el('button', { className: 'choix-bot', disabled: !b.pret, onclick: () => ouvrirBots(b) },
      logoBot(b), el('span', {}, el('b', { textContent: b.nom }), el('small', { textContent: detail })));
  }));
  if (!$('d-bots').open) $('d-bots').showModal();
}
function choisirLieu(bot) {
  const la = g && bot.serveurs.find(s => s.id === g.id), lieux = [];
  const lien = serveur => bot.invitation + (serveur ? `&guild_id=${serveur}&disable_guild_select=true` : '');
  // Un vrai lien et pas window.open : sur téléphone, le navigateur intégré de Discord bloque les nouvelles fenêtres.
  const tel = matchMedia('(pointer: coarse)').matches;
  const lieu = (titre, detail, action, href) => lieux.push(el(href ? 'a' : 'button', { className: 'choix-bot', onclick: action, ...(href && { href, rel: 'noopener', target: tel ? '_self' : '_blank' }) },
    el('span', {}, el('b', { textContent: titre }), el('small', { textContent: detail }))));
  if (la) lieu(g.nom, 'Le bot y est déjà, ouvrir ses équipes', () => quitterVers(bot.code, g.id));
  else if (g && !g.autre) lieu(`Sur ${g.nom}`, 'Le serveur affiché en ce moment', () => guetter(bot, lien(g.id)), lien(g.id));
  lieu(g ? 'Sur un autre serveur' : 'Choisir un serveur', 'Tu le choisis dans la fenêtre de Discord', () => guetter(bot, lien()), lien());
  $('l-bots').replaceChildren(...lieux);
}
function guetter(bot, lien) {
  const avant = new Set(bot.serveurs.map(s => s.id));
  const copier = el('button', { className: 'btn', textContent: 'Copier le lien', onclick: async () => {
    try { await navigator.clipboard.writeText(lien); copier.textContent = 'Lien copié'; }
    catch { copier.replaceWith(el('input', { className: 'champ', readOnly: true, value: lien, onfocus: ev => ev.target.select() })); }
  } });
  $('n-bots').replaceChildren('Termine dans la fenêtre de Discord, cette page suivra toute seule.', el('br'),
    "Rien ne s'ouvre ? Copie le lien et colle-le dans ton navigateur.", copier);
  finVeille();
  const fin = Date.now() + 10 * 60e3;
  veille = setInterval(async () => {
    if (Date.now() > fin) return finVeille();
    const r = await api('bots').catch(() => null);
    const neuf = veille && r?.bots.find(b => b.code === bot.code)?.serveurs.find(s => !avant.has(s.id));
    if (neuf) { finVeille(); quitterVers(bot.code, neuf.id); }
  }, 3000);
}
$('d-bots').addEventListener('close', finVeille);
// Sur téléphone, on revient de Discord avec « retour » : la page gardée en mémoire serait périmée.
addEventListener('pageshow', ev => { if (ev.persisted) location.reload(); });
$('bots-retour').onclick = () => ouvrirBots();
async function lancer() {
  try {
    etat = await api('etat');
  } catch (e) {
    if (e.code === 401 && !cle) return location.replace('/connexion'); // session terminée
    // Bot qui redémarre, coupure ou site trop lent : on réessaie tout seul. Seul un vrai refus (4xx) s'arrête là.
    const encore = !e.code || e.code >= 500;
    $('charge').lastElementChild.textContent = encore ? 'Le bot redémarre, la page va s\'ouvrir toute seule…' : e.message;
    $('charge').firstElementChild.hidden = !encore;
    if (encore) setTimeout(lancer, 3000);
    return;
  }
  $('sortir').hidden = !etat.en_ligne;
  $('admin').hidden = !etat.admin; $('admin').href = '/admin' + (quelBot && `?bot=${quelBot}`) + location.hash;
  for (const s of etat.serveurs) { s.autre = s.lecture; s.lecture ||= s.pause; }
  const ici = montrerBots();
  // Un gérant des pompiers seulement arrive directement sur son bot.
  if (!quelBot && !etat.serveurs.length && !etat.bannis.length) {
    const autre = etat.bots.find(b => b.code !== etat.bot && b.serveurs.length);
    if (autre) return allerBot(autre.code);
  }
  $('formulaires').hidden = ici && !ici.complet;
  $('inviter2').onclick = () => ouvrirBots(ici);
  if (ici) $('t-rien').textContent = `Ajoute d'abord le bot ${ici.nom} à ton serveur`;
  document.body.classList.remove('attente');
  const phrase = b => `Le ${new Date(b.le * 1000).toLocaleDateString('fr-FR', { dateStyle: 'long' })}, le créateur du bot l'a banni de ce serveur.\nRaison : ${b.raison}`;
  if (!etat.serveurs.length) {
    const b = etat.bannis, un = b.length === 1;
    if (b.length) {
      $('t-rien').textContent = un ? `Le bot est banni de ${b[0].nom}` : 'Le bot est banni de tes serveurs';
      $('p-rien').textContent = b.map(x => (un ? '' : x.nom + '\n') + phrase(x)).join('\n\n');
      $('inviter2').hidden = true;
    }
    document.body.classList.add('aucun'); return dire('');
  }
  if (etat.bannis.length) {
    $('l-ban').replaceChildren(...etat.bannis.map(b => el('div', {}, el('b', { textContent: b.nom }), el('p', { textContent: phrase(b) }))));
    setTimeout(() => $('d-ban').showModal()); // après les fenêtres ouvertes par le serveur choisi
  }
  if (etat.serveurs.length > 1) {
    $('titre').hidden = true; $('serveur').hidden = false;
    const choix = s => el('option', { value: s.id, textContent: s.nom });
    const avancement = s => `${s.nom} (${s.equipes.length ? `${s.equipes.length} équipe${s.equipes.length > 1 ? 's' : ''}` : 'vide'})`;
    const miens = etat.serveurs.filter(s => !s.autre), autres = etat.serveurs.filter(s => s.autre);
    autres.sort((a, b) => (b.modif?.le || 0) - (a.modif?.le || 0) || b.equipes.length - a.equipes.length);
    if (!autres.length) $('serveur').append(...miens.map(choix));
    else for (const [label, liste] of [['Mes serveurs', miens], ['Autres serveurs', autres]]) if (liste.length)
      $('serveur').append(el('optgroup', { label }, ...liste.map(s => el('option', { value: s.id, textContent: avancement(s) }))));
    $('serveur').onchange = async () => { if (minuteur) envoyer(); await envoi; choisirServeur($('serveur').value); };
  }
  const voulu = new URLSearchParams(location.search).get('serveur');
  const premier = etat.serveurs.find(s => s.id === voulu) || etat.serveurs.find(s => !s.autre && s.equipes.length) || etat.serveurs.find(s => !s.autre) || etat.serveurs.find(s => s.equipes.length) || etat.serveurs[0];
  $('serveur').value = premier.id; choisirServeur(premier.id);
}
lancer();
