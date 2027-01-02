const JOUR = 864e5, nombre = n => n.toLocaleString('fr-FR'), signe = n => (n > 0 ? '+' : n < 0 ? '−' : '') + nombre(Math.abs(n));
const PERIODES = { mois: 'Ce mois-ci', 30: '30 jours', 90: '90 jours' };
let donnees, periode = '30', choisi = '', tri = 'membres', sens = -1;
function dire(texte, erreur = false) { $('etat').textContent = texte; $('etat').className = erreur ? 'erreur' : ''; }
const court = j => new Date(j + 'T12:00Z').toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', timeZone: 'UTC' });
const long = j => new Date(j + 'T12:00Z').toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
const date = s => new Date(s * 1000).toLocaleDateString('fr-FR', { dateStyle: 'long' });

// ---- calculs : tous les jours de la période, du plus ancien à aujourd'hui
function jours() {
  const fin = Date.parse(donnees.jour), n = periode === 'mois' ? +donnees.jour.slice(8) : +periode;
  return Array.from({ length: n }, (_, i) => new Date(fin - (n - 1 - i) * JOUR).toISOString().slice(0, 10));
}
const somme = (o, js) => js.reduce((t, j) => t + (o[j] || 0), 0);
// Gain net : mesure d'aujourd'hui moins la première mesure connue de la période.
function gain(s, js) {
  const connus = js.filter(j => s.mesures[j] != null);
  const debut = connus.find(j => j !== donnees.jour);
  return debut ? { n: s.membres - s.mesures[debut], debut } : null;
}
const visibles = () => donnees.serveurs.filter(s => !choisi || s.id === choisi);
function courbe(js) {
  // Un jour sans mesure (bot en veille) garde la dernière valeur connue de chaque serveur.
  const liste = visibles(), dernier = {}, points = [];
  for (const s of liste) for (const j of Object.keys(s.mesures)) if (j < js[0]) dernier[s.id] = s.mesures[j];
  for (const j of js) {
    let vu = false;
    for (const s of liste) {
      const v = j === donnees.jour ? s.membres : s.mesures[j];
      if (v != null) { dernier[s.id] = v; vu = true; }
    }
    if (vu) points.push([j, Object.values(dernier).reduce((a, b) => a + b, 0)]);
  }
  return points;
}

// ---- graphiques
function svg(balise, attributs = {}, ...enfants) {
  const n = document.createElementNS('http://www.w3.org/2000/svg', balise);
  for (const [k, v] of Object.entries(attributs)) n.setAttribute(k, v);
  n.append(...enfants); return n;
}
function echelle(min, max, zero) {
  if (zero) min = 0;
  const pas = [1, 2, 5].flatMap(b => [0, 1, 2, 3, 4, 5].map(e => b * 10 ** e)).sort((a, b) => a - b).find(p => (max - min) / p <= 4) || 1e6;
  const bas = Math.max(0, Math.floor(min / pas) * pas), haut = Math.max(Math.ceil(max / pas) * pas, bas + pas), res = [];
  for (let v = bas; v <= haut; v += pas) res.push(v);
  return res;
}
function graphe(cible, js, points, { type, unite, hauteur }) {
  const L = cible.clientWidth, H = hauteur, g = 48, d = 12, h = 12, b = 28;
  const valeurs = points.map(p => p[1]), ticks = echelle(Math.min(...valeurs), Math.max(...valeurs, 1), type === 'barres');
  const [bas, haut] = [ticks[0], ticks.at(-1)], pas = (L - g - d) / (type === 'barres' ? js.length : Math.max(js.length - 1, 1));
  const x = j => g + js.indexOf(j) * pas + (type === 'barres' ? pas / 2 : 0), y = v => H - b - (v - bas) / (haut - bas) * (H - h - b);
  const n = svg('svg', { width: L, height: H, viewBox: `0 0 ${L} ${H}`, role: 'img', 'aria-label': `${unite[1]} par jour, du ${court(js[0])} au ${court(js.at(-1))}` });
  for (const t of ticks) n.append(svg('line', { class: 'grille', x1: g, x2: L - d, y1: y(t), y2: y(t) }), Object.assign(svg('text', { x: g - 10, y: y(t) + 4, 'text-anchor': 'end' }), { textContent: nombre(t) }));
  const reperes = Math.min(js.length, L < 480 ? 3 : 5);
  for (let i = 0; i < reperes; i++) {
    const j = js[Math.round(i * (js.length - 1) / Math.max(reperes - 1, 1))];
    n.append(Object.assign(svg('text', { x: x(j), y: H - 6, 'text-anchor': type === 'barres' || reperes === 1 ? 'middle' : i === 0 ? 'start' : i === reperes - 1 ? 'end' : 'middle' }), { textContent: court(j) }));
  }
  const repere = svg('line', { class: 'viseur', y1: h, y2: H - b, visibility: 'hidden' }), marques = {};
  if (type === 'barres') {
    const l = Math.max(Math.min(pas - 2, 24), 2), r = Math.min(4, l / 2);
    for (const [j, v] of points) if (v) {
      const g0 = x(j) - l / 2, t = y(v), a = y(0), c = Math.min(r, a - t);
      n.append(marques[j] = svg('path', { class: 'barre-g', d: `M${g0} ${a}V${t + c}q0 ${-c} ${c} ${-c}h${l - 2 * c}q${c} 0 ${c} ${c}V${a}z` }));
    }
  } else {
    n.append(repere, svg('path', { class: 'trace', d: points.map(([j, v], i) => `${i ? 'L' : 'M'}${x(j)} ${y(v)}`).join('') }));
    const [j, v] = points.at(-1); n.append(svg('circle', { class: 'point', cx: x(j), cy: y(v), r: 4 }));
  }
  const point = svg('circle', { class: 'point', r: 5, visibility: 'hidden' });
  if (type !== 'barres') n.append(point);
  const quitter = () => { $('bulle').hidden = true; repere.setAttribute('visibility', 'hidden'); point.setAttribute('visibility', 'hidden'); Object.values(marques).forEach(m => m.classList.remove('vive')); };
  n.addEventListener('pointermove', ev => {
    quitter();
    const px = ev.clientX - n.getBoundingClientRect().left;
    const [j, v] = points.reduce((a, c) => Math.abs(x(c[0]) - px) < Math.abs(x(a[0]) - px) ? c : a);
    marques[j]?.classList.add('vive');
    for (const [c, a] of [[repere, { x1: x(j), x2: x(j) }], [point, { cx: x(j), cy: y(v) }]]) { for (const k in a) c.setAttribute(k, a[k]); c.setAttribute('visibility', 'visible'); }
    const bulle = $('bulle');
    bulle.replaceChildren(el('b', { textContent: `${nombre(v)} ${unite[v > 1 ? 1 : 0]}` }), el('span', { textContent: long(j) }));
    bulle.hidden = false;
    bulle.style.left = Math.max(8, Math.min(ev.clientX + 14, innerWidth - bulle.offsetWidth - 8)) + 'px';
    bulle.style.top = Math.max(8, ev.clientY - bulle.offsetHeight - 12) + 'px';
  });
  n.addEventListener('pointerleave', quitter);
  const utiles = points.filter(p => type !== 'barres' || p[1]).reverse();
  cible.replaceChildren(n, el('details', { open: cible.querySelector('details')?.open || false }, el('summary', { textContent: 'Voir les chiffres' }),
    el('table', {}, ...utiles.map(([j, v]) => el('tr', {}, el('td', { textContent: long(j) }), el('td', { textContent: nombre(v) }))))));
}
const vide = (cible, texte) => cible.replaceChildren(el('p', { className: 'vide', textContent: texte }));

// ---- ce que le site et les bots ont envoyé ce mois-ci, face à la limite gratuite de Render
function trafic() {
  const { octets, limite, mesure } = donnees.trafic, part = octets / limite, [an, mois, jour] = donnees.jour.split('-').map(Number);
  const taille = o => o >= 1e9 ? `${nombre(Math.round(o / 1e8) / 10)} Go` : `${nombre(Math.round(o / 1e6))} Mo`;
  const jours = new Date(Date.UTC(an, mois, 0)).getUTCDate(), fin = octets / jour * jours;
  const barre = el('div', { className: 'jauge' + (part >= .8 ? ' haute' : ''), role: 'img', 'aria-label': `${Math.round(part * 100)} % utilisés` });
  barre.style.setProperty('--part', Math.min(part, 1));
  $('trafic').replaceChildren(el('div', { className: 'barre' }, el('h2', { textContent: 'Consommation Render' }),
    el('a', { className: 'btn', href: 'https://dashboard.render.com/billing#included-usage', target: '_blank', rel: 'noopener', textContent: 'Chiffre exact sur Render' })),
    el('p', { className: 'taille' }, el('strong', { textContent: taille(octets) }), ` sur ${taille(limite)} ce mois-ci`), barre,
    el('p', { className: 'sous', textContent: (!mesure ? 'La mesure ne marche que sur Render. ' : jour < 4 ? 'La prévision de fin de mois arrive le 4. ' : `À ce rythme, environ ${taille(fin)} à la fin du mois${fin > limite ? ', donc trop' : ''}. `) + 'Si la limite est dépassée, Render éteint le site et les bots jusqu\'au mois suivant.' }));
}
// ---- page
function dessiner() {
  trafic();
  $('bulle').hidden = true;
  const js = jours(), liste = visibles(), seul = choisi && liste[0];
  for (const b of $('periodes').children) b.setAttribute('aria-pressed', b.value === periode);
  $('choix').value = choisi;
  const gains = liste.map(s => gain(s, js)).filter(Boolean), total = gains.reduce((t, x) => t + x.n, 0);
  const debut = gains.map(x => x.debut).sort()[0];
  const attente = liste.reduce((t, s) => t + (s.demandes.attente || 0), 0);
  const carte = (nom, valeur, detail) => el('div', {}, el('span', { textContent: nom }), el('strong', { textContent: valeur }), el('small', { textContent: detail }));
  $('chiffres').replaceChildren(
    carte('Membres', nombre(liste.reduce((t, s) => t + s.membres, 0)), seul ? `et ${seul.bots} bot${seul.bots > 1 ? 's' : ''}` : `sur ${liste.length} serveur${liste.length > 1 ? 's' : ''}`),
    carte('Gain de membres', gains.length ? signe(total) : 'Bientôt', gains.length ? `depuis le ${court(debut)}` : 'premier calcul demain'),
    carte('Arrivées', nombre(liste.reduce((t, s) => t + somme(s.arrivees, js), 0)), 'toujours présentes'),
    carte('Demandes reçues', nombre(liste.reduce((t, s) => t + somme(s.recues, js), 0)), `${attente} en attente`));
  const points = courbe(js);
  $('note-membres').textContent = points.length > 1 ? 'Sans compter les bots' : '';
  points.length > 1 ? graphe($('g-membres'), js.slice(js.indexOf(points[0][0])), points, { type: 'ligne', unite: ['membre', 'membres'], hauteur: 300 })
    : vide($('g-membres'), "Le suivi commence aujourd'hui. La courbe apparaîtra demain, puis se complétera chaque jour.");
  const parJour = cle => js.map(j => [j, liste.reduce((t, s) => t + (s[cle][j] || 0), 0)]);
  for (const [cible, cle, unite, rien] of [['g-arrivees', 'arrivees', ['arrivée', 'arrivées'], 'Aucune arrivée sur cette période'], ['g-demandes', 'recues', ['demande', 'demandes'], 'Aucune demande sur cette période']]) {
    const p = parJour(cle);
    p.some(x => x[1]) ? graphe($(cible), js, p, { type: 'barres', unite, hauteur: 200 }) : vide($(cible), rien);
  }
  const bilan = { acceptee: 0, refusee: 0 };
  for (const s of liste) for (const k in bilan) bilan[k] += s.demandes[k] || 0;
  $('note-demandes').textContent = `Depuis le début : ${bilan.acceptee} acceptée${bilan.acceptee > 1 ? 's' : ''}, ${bilan.refusee} refusée${bilan.refusee > 1 ? 's' : ''}`;
  fiche(seul); tableau(js);
}
// ---- visites des gérants sur le site
function vu(s) {
  if (!s) return 'Pas encore vu';
  const d = new Date(s * 1000), minuit = new Date().setHours(0, 0, 0, 0), heure = d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  if (Date.now() - d < 5 * 6e4) return 'Il y a moins de 5 min';
  if (d >= minuit) return `Aujourd'hui à ${heure}`;
  if (d >= new Date(minuit).setDate(new Date(minuit).getDate() - 1)) return `Hier à ${heure}`;
  return `${d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: d.getFullYear() === new Date().getFullYear() ? undefined : 'numeric' })} à ${heure}`;
}
const dernierVu = s => Math.max(0, ...s.gerants.map(x => x.vu || 0));
function gerants(s) {
  $('gerants').hidden = !s;
  if (!s) return;
  const duree = (a, b) => b - a < 60 ? "moins d'une minute" : `${Math.round((b - a) / 60)} min`;
  $('gerants').replaceChildren(el('h2', { textContent: 'Gérants sur le site' }),
    el('p', { className: 'sous', textContent: 'Les personnes qui ont la permission « Gérer le serveur ». Les visites sont gardées 90 jours.' }),
    ...s.gerants.map(x => el('div', { className: 'gerant' }, el('img', { src: x.avatar, alt: '' }),
      el('div', {}, el('b', { textContent: x.nom }), x.proprietaire && el('small', { textContent: 'Propriétaire du serveur' })),
      el('span', { className: x.vu ? '' : 'jamais', textContent: vu(x.vu) }),
      x.visites.length && el('details', {}, el('summary', { textContent: `${x.visites.length} visite${x.visites.length > 1 ? 's' : ''}` }),
        el('ul', {}, ...x.visites.map(([a, b]) => el('li', { textContent: `${quand(a)}, ${duree(a, b)}` })))) || '')),
    s.gerants.length ? '' : el('p', { className: 'sous', textContent: 'Aucun gérant trouvé' }));
}
function fiche(s) {
  gerants(s);
  $('fiche').hidden = !s;
  if (!s) return;
  const bouton = (texte, action, fait, danger) => {
    const b = el('button', { className: 'btn' + (danger ? ' danger' : ''), textContent: texte });
    b.onclick = async () => {
      if (danger && b.textContent === texte) { b.textContent = danger; setTimeout(() => { b.textContent = texte; }, 5000); return; }
      b.disabled = true; dire('En cours…');
      try { await api('admin/' + s.id, 'POST', { action }); if (action === 'quitter') choisi = ''; await charger(); dire(fait); }
      catch (e) { dire(e.message, true); b.disabled = false; }
    };
    return b;
  };
  const infos = [['Propriétaire', s.proprietaire || 'Inconnu'], ['Serveur créé le', date(s.cree)], ['Bot ajouté le', s.ajoute ? date(s.ajoute) : 'Inconnu'],
    ['Équipes', s.equipes ? `${s.equipes}, avec ${s.places} membre${s.places > 1 ? 's' : ''} sur ${s.membres}` : 'Aucune'],
    ['Organigramme', s.salon ? `Publié dans #${s.salon}` : 'Pas publié'], ['Insignes créés', s.insignes], ['Annonces de promotion', s.annonces ? 'Activées' : 'Coupées'],
    ['Formulaires', s.formulaires], ['Mandats envoyés', s.numeros.mandat || 0], ['Rapports reçus', s.numeros.rapport || 0], ...(s.matricules ? [['Matricules trouvés', s.matricules.souci || s.matricules.total]] : []), ['Dernière modification', s.modif ? `${quand(s.modif.le)}${s.modif.par ? ` par ${s.modif.par}` : ''}` : 'Inconnue']];
  const raison = el('textarea', { id: 'raison', className: 'champ', maxLength: 300, required: true });
  const valider = el('button', { className: 'btn danger', textContent: 'Bannir' });
  const ban = el('form', { id: 'ban', hidden: true }, el('label', { htmlFor: 'raison', textContent: 'Raison du bannissement' }), raison,
    el('p', { className: 'sous', textContent: 'Le bot quitte le serveur et repart si on le réinvite. Ses gérants voient cette raison sur le site. Leurs équipes sont gardées.' }), valider);
  ban.onsubmit = async ev => {
    ev.preventDefault(); valider.disabled = true; dire('En cours…');
    try { await api('admin/' + s.id, 'POST', { action: 'bannir', raison: raison.value }); choisi = ''; await charger(); dire(`${s.nom} est banni`); }
    catch (e) { dire(e.message, true); valider.disabled = false; }
  };
  $('fiche').replaceChildren(el('h2', { textContent: s.nom }),
    s.pause && el('p', { className: 'alerte', textContent: 'En pause : personne ne peut modifier les équipes ni envoyer de demande.' }) || '',
    el('dl', {}, ...infos.map(([k, v]) => el('div', {}, el('dt', { textContent: k }), el('dd', { textContent: v })))),
    el('div', { className: 'boutons' }, el('a', { className: 'btn', textContent: 'Voir les équipes', href: `/?serveur=${s.id}${quelBot && `&bot=${quelBot}`}${location.hash}` }),
      s.salon && !s.pause && bouton("Actualiser l'image", 'actualiser', 'Organigramme actualisé dans Discord'),
      s.pause ? bouton('Enlever la pause', 'reprendre', 'Le bot est de nouveau actif') : bouton('Mettre en pause', 'pause', 'Le bot est en pause sur ce serveur'),
      bouton('Retirer le bot', 'quitter', 'Le bot a quitté le serveur', 'Confirmer : le bot quitte le serveur'),
      el('button', { className: 'btn danger', textContent: 'Bannir ce serveur', onclick: () => { ban.hidden = !ban.hidden; if (!ban.hidden) raison.focus(); } })), ban);
}
function bannis() {
  $('bannis').hidden = !donnees.bannis.length;
  $('bannis').replaceChildren(el('h2', { textContent: 'Serveurs bannis' }), ...donnees.bannis.map(b => el('div', { className: 'banni' },
    el('div', {}, el('b', { textContent: b.nom }), el('p', { className: 'sous', textContent: `Le ${date(b.le)} : ${b.raison}` })),
    el('button', { className: 'btn', textContent: 'Débannir', onclick: async ev => {
      ev.target.disabled = true;
      try { await api('admin/' + b.id, 'POST', { action: 'debannir' }); await charger(); dire(`${b.nom} n'est plus banni, son gérant peut réinviter le bot`); }
      catch (e) { dire(e.message, true); ev.target.disabled = false; }
    } }))));
}
function tableau(js) {
  const colonnes = { nom: ['Serveur', s => s.nom.toLowerCase()], membres: ['Membres', s => s.membres], gain: ['Gain', s => gain(s, js)?.n ?? -Infinity], arrivees: ['Arrivées', s => somme(s.arrivees, js)],
    equipes: ['Équipes', s => s.equipes], demandes: ['Demandes', s => somme(s.recues, js)], vu: ['Gérant vu', dernierVu], etat: ['État', s => +s.pause] };
  const t = $('serveurs').querySelector('table');
  t.tHead.replaceChildren(el('tr', {}, ...Object.entries(colonnes).map(([k, [nom]]) => el('th', { scope: 'col', 'aria-sort': tri === k ? (sens < 0 ? 'descending' : 'ascending') : 'none' },
    el('button', { textContent: nom, onclick: () => { sens = tri === k ? -sens : k === 'nom' ? 1 : -1; tri = k; tableau(js); } })))));
  const valeur = colonnes[tri][1], ordre = (a, b) => { const x = valeur(a), y = valeur(b); return (x < y ? -1 : x > y ? 1 : 0) * sens; };
  t.tBodies[0].replaceChildren(...[...donnees.serveurs].sort(ordre).map(s => {
    const x = gain(s, js);
    const ligne = el('tr', { onclick: () => { choisir(s.id); scrollTo({ top: 0 }); } }, el('td', {}, el('button', { className: 'nom-s' }, el('img', { src: s.icone || donnees.bots.find(b => b.code === donnees.bot).logo, alt: '' }), s.nom)),
      ...[nombre(s.membres), x ? signe(x.n) : 'Demain', nombre(somme(s.arrivees, js)), s.equipes, nombre(somme(s.recues, js)), vu(dernierVu(s)), s.pause ? 'En pause' : s.salon ? 'Publié' : s.equipes ? 'Commencé' : 'Vide'].map(v => el('td', { textContent: v })));
    if (s.id === choisi) ligne.className = 'choisie';
    return ligne;
  }));
}
function choisir(id) { choisi = id; dire(''); dessiner(); }
async function charger() {
  donnees = await api('admin');
  if (!donnees.serveurs.some(s => s.id === choisi)) choisi = '';
  $('choix').replaceChildren(el('option', { value: '', textContent: 'Tous les serveurs' }), ...donnees.serveurs.map(s => el('option', { value: s.id, textContent: s.nom })));
  document.body.dataset.bot = donnees.bot;
  $('bots').replaceChildren(...donnees.bots.map(b => {
    const n = el('button', { className: 'onglet', title: b.souci || b.nom, disabled: !b.pret,
      onclick: () => { if (b.code !== donnees.bot) location.href = '/admin' + (b.code === 'gendarmerie' ? '' : `?bot=${b.code}`) + location.hash; } },
      el('img', { src: b.logo, alt: '' }), el('span', { textContent: b.nom }));
    n.setAttribute('aria-pressed', b.code === donnees.bot);
    return n;
  }));
  $('page').hidden = false; bannis(); dessiner();
}
$('choix').onchange = () => choisir($('choix').value);
$('periodes').append(...Object.entries(PERIODES).map(([v, t]) => el('button', { value: v, textContent: t, onclick: () => { periode = v; dessiner(); } })));
$('equipes').href = '/' + (quelBot && `?bot=${quelBot}`) + location.hash;
addEventListener('scroll', () => { $('bulle').hidden = true; }, { passive: true });
let largeur = innerWidth, minuteur;
addEventListener('resize', () => { if (innerWidth !== largeur && donnees) { largeur = innerWidth; clearTimeout(minuteur); minuteur = setTimeout(dessiner, 120); } });
(async function lancer() {
  try { await charger(); charge(); }
  catch (e) {
    if (e.code === 401) return location.replace('/connexion?vers=/admin');
    if (!encore(e)) { charge(); return dire(e.message, true); }
    charge(REDEMARRE);
    setTimeout(lancer, 3000);
  }
})();
