// Staff : la carte des interventions et le casier judiciaire, à partir des mêmes rapports.
const MOIS_COURTS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
const jourCourt = r => { const [a, m, j] = r.date.split('-'); return `${+j} ${MOIS_COURTS[m - 1]} ${a}`; };
const euros = n => `${n.toLocaleString('fr-FR')} €`;
const sujet = r => r.contrevenant || r.nature || 'Intervention';
const sansAccents = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const pluriel = (n, mot) => `${n.toLocaleString('fr-FR')} ${mot}${n > 1 ? 's' : ''}`;
// « Tony Marchetti » s'affiche plutôt que « marchetti tony » ou « TONY MARCHETTI ».
const majuscules = t => (t || '').split(/\s+/).filter(Boolean).every(m => m[0] !== m[0].toLowerCase() && (m.length < 3 || m !== m.toUpperCase()));
let periode = 0;

function ligneRapport(r, ouvrir, titre = sujet(r)) {
  return el('button', { className: 'ligne', onclick: ouvrir }, el('span', {}, el('b', { textContent: titre }),
    el('small', { textContent: `${jourCourt(r)}, ${r.nom}` })), r.amende ? el('em', { textContent: euros(r.amende) }) : '');
}
// Un rapport en entier. Le récit et l'image sont demandés au moment de l'ouvrir.
function ficheRapport(s, r, { retour, texte, perdu, carte }) {
  const faits = el('dd', { textContent: 'Chargement…' }), image = el('a', { className: 'papier', target: '_blank', rel: 'noopener', hidden: true });
  const lien = el('a', { className: 'btn', target: '_blank', rel: 'noopener', textContent: 'Ouvrir dans Discord', hidden: true });
  const ligne = (nom, valeur) => valeur ? [el('dt', { textContent: nom }), el('dd', { textContent: valeur })] : [];
  api(`${base()}rapports/${r.message}`).then(x => {
    faits.textContent = x.faits || 'Rien de plus'; image.href = lien.href = x.lien; lien.hidden = false;
    if (x.image) { image.append(el('img', { src: x.image, alt: `Rapport ${r.numero}` })); image.hidden = false; }
  }).catch(e => {
    if (!faits.isConnected) return;
    dire(e.message, true); faits.textContent = '';
    if (e.code === 404) { s.rapports = s.rapports.filter(x => x !== r); perdu(); }
  });
  return el('article', { className: 'rapport-lu' }, el('button', { className: 'btn doux retour', onclick: retour }, dessin(ICONES.retour), texte),
    el('h2', { textContent: sujet(r) }),
    el('dl', {}, ...ligne('Quand', `${jourCourt(r)} à ${r.heure.replace(':', ' h ')}`), ...ligne('Où', `Secteur ${secteur(r.point, s.carte)}${r.lieu ? `, ${r.lieu}` : ''}`),
      ...ligne('Amende', r.amende ? euros(r.amende) : r.contrevenant ? 'Aucune' : ''), ...ligne('Victimes', r.victimes),
      ...ligne('Fait par', r.nom + (r.matricule ? `, matricule ${r.matricule}` : '')), el('dt', { textContent: "Ce qu'il s'est passé" }), faits),
    image, el('div', { className: 'boutons' }, lien, carte && el('button', { className: 'btn', textContent: 'Voir sur la carte', onclick: carte })));
}
function rienEncore(s, casier) {
  $('detail').replaceChildren(el('div', { className: 'accueil' }, el('h2', { textContent: s.ouvert ? 'Aucun rapport pour le moment' : "Ajoute d'abord le bouton des rapports" }),
    el('p', { textContent: s.ouvert ? `Dès qu'un membre envoie un rapport, il apparaît ici. Les rapports d'avant cette page n'y sont pas.` : `Les rapports envoyés avec ce bouton rempliront ${casier ? 'le casier' : 'la carte'} tout seuls.` }),
    !s.ouvert && el('button', { className: 'btn fort', textContent: 'Aller aux rapports', onclick: () => montrer('rapports') })));
}

// ---- la carte : chaque point est un rapport, plus un secteur en a, plus il est orange
function voirCarte(s, choisi) {
  if (!s.rapports.length) { document.body.classList.add('seul'); return rienEncore(s); }
  let vus = [], zone = '', points = new Map(), ouvert = null;
  const cases = el('div', { className: 'cases-carte' }), semis = el('div', { className: 'semis' }), bulle = el('div', { className: 'bulle', hidden: true });
  const total = el('p', { className: 'sous', role: 'status' });
  const proche = (p, rayon) => {
    const a = c.pixels(p); let mieux = null, d = rayon;
    for (const r of points.keys()) { const b = c.pixels(r.point), e = Math.hypot(a.x - b.x, a.y - b.y); if (e < d) { d = e; mieux = r; } }
    return mieux;
  };
  const c = creerCarte({ nom: 'Carte des interventions. La liste à côté contient les mêmes rapports.', dessus: [bulle], touche: p => {
    const r = proche(p, 22);
    if (r) return ouvrir(r);
    const z = secteur(p, s.carte); zone = zone === z ? '' : z; fermer();
  } });
  c.monde.append(cases, semis);
  c.carte.addEventListener('pointermove', ev => {
    const r = ev.pointerType === 'mouse' && !ev.buttons && !ev.target.closest('.zooms') && proche(c.endroit(c.ici(ev)), 14);
    bulle.hidden = !r; c.carte.style.cursor = r ? 'pointer' : '';
    if (!r) return;
    bulle.replaceChildren(el('b', { textContent: sujet(r) }), `${jourCourt(r)}, ${r.nom}`);
    const p = c.pixels(r.point), g = p.x > c.carte.clientWidth / 2, b = p.y > c.carte.clientHeight / 2;
    bulle.style.transform = `translate(${p.x + (g ? -12 : 12)}px, ${p.y + (b ? -12 : 12)}px) translate(${g ? -100 : 0}%, ${b ? -100 : 0}%)`;
  });
  c.carte.addEventListener('pointerleave', () => { bulle.hidden = true; });
  c.carte.onkeydown = ev => { if (ev.key === 'Escape') { zone = ''; fermer(); } };

  const nombres = () => { const n = {}; for (const r of vus) { const z = secteur(r.point, s.carte); n[z] = (n[z] || 0) + 1; } return Object.entries(n).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])); };
  function peindre() {
    const depuis = new Date(Date.now() - periode * 864e5).toISOString().slice(0, 10);
    vus = periode ? s.rapports.filter(r => r.date >= depuis) : s.rapports;
    const n = nombres(), max = n.length ? n[0][1] : 1;
    cases.replaceChildren(...n.map(([z, x]) => {
      const i = el('i', { className: z === zone ? 'choisi' : '' }, el('span', { textContent: x }));
      i.style.cssText = `left:${s.carte.colonnes.indexOf(z[0]) * 100 / s.carte.colonnes.length}%;top:${(z.slice(1) - 1) * 100 / s.carte.rangees}%;--force:${.1 + .45 * x / max}`;
      return i;
    }));
    points = new Map(vus.map(r => { const i = el('i'); i.style.left = r.point.x * 100 + '%'; i.style.top = r.point.y * 100 + '%'; return [r, i]; }));
    semis.replaceChildren(...points.values());
    total.textContent = !vus.length ? 'Aucune intervention sur cette période' : `${pluriel(vus.length, 'intervention')}. Secteur le plus actif : ${n[0][0]}, avec ${pluriel(n[0][1], 'rapport')}.`
      + (s.coupe ? ` Seuls les ${s.rapports.length.toLocaleString('fr-FR')} rapports les plus récents sont affichés.` : '');
  }
  function lister() {
    const n = nombres(), liste = zone ? vus.filter(r => secteur(r.point, s.carte) === zone) : vus;
    $('volet').replaceChildren(
      el('div', { className: 'segments' }, ...[[7, '7 jours'], [30, '30 jours'], [0, 'Tout']].map(([j, nom]) => {
        const b = el('button', { textContent: nom, onclick: () => { periode = j; zone = ''; fermer(); } }); b.setAttribute('aria-pressed', j === periode); return b;
      })),
      n.length ? el('h3', { textContent: 'Secteurs les plus actifs' }) : '',
      ...n.slice(0, 5).map(([z, x]) => {
        const b = el('button', { className: 'chaud', onclick: () => { zone = zone === z ? '' : z; fermer(); if (zone) c.viser({ x: (s.carte.colonnes.indexOf(z[0]) + .5) / s.carte.colonnes.length, y: (z.slice(1) - .5) / s.carte.rangees }, 2.6); } },
          el('b', { textContent: z }), el('i'), el('span', { textContent: x }));
        b.children[1].style.setProperty('--part', x / n[0][1]); b.setAttribute('aria-pressed', z === zone); return b;
      }),
      el('h3', { textContent: zone ? `Rapports du secteur ${zone}` : 'Derniers rapports' }),
      zone ? el('button', { className: 'btn', textContent: 'Voir tous les secteurs', onclick: () => { zone = ''; fermer(); } }) : '',
      ...liste.slice(0, 60).map(r => ligneRapport(r, () => ouvrir(r, true))),
      !liste.length ? el('p', { className: 'vide', textContent: 'Aucun rapport sur cette période' }) : liste.length > 60 ? el('p', { className: 'vide', textContent: `Les 60 plus récents sur ${liste.length}` }) : '');
  }
  const marquer = r => { points.get(ouvert)?.classList.remove('choisi'); ouvert = r; points.get(r)?.classList.add('choisi'); semis.classList.toggle('un', !!r); };
  function fermer() { ouvert = null; semis.classList.remove('un'); peindre(); lister(); }
  function ouvrir(r, aller) {
    marquer(r); bulle.hidden = true;
    const fiche = ficheRapport(s, r, { retour: fermer, texte: 'Tous les rapports', perdu: () => s.rapports.length ? fermer() : voirCarte(s) });
    $('volet').replaceChildren(fiche); $('volet').scrollTop = 0;
    animer(fiche, [{ opacity: 0, transform: 'translateX(-12px)' }, { opacity: 1, transform: 'none' }], { duration: 320 });
    if (aller || c.zoom < 2) c.viser(r.point, Math.max(c.zoom, 2.6));
  }
  $('detail').replaceChildren(el('div', { className: 'barre' }, el('h2', { textContent: 'Carte des interventions' })), total, c.carte);
  peindre(); lister(); c.poser();
  [...semis.children].slice(0, 60).forEach((n, i) => animer(n, [{ opacity: 0 }, { opacity: 1 }], { duration: 300, delay: Math.min(i * 12, 360) }));
  if (choisi) ouvrir(choisi, true);
}

// ---- le casier : une fiche par personne. « Tony Marchetti » et « marchetti tony » sont la même.
function voirCasier(s, cle) {
  if (!s.rapports.length) { document.body.classList.add('seul'); return rienEncore(s, true); }
  const gens = new Map();
  for (const r of s.rapports) {
    const k = sansAccents(r.contrevenant || '').split(/[^\p{L}\p{N}]+/u).filter(Boolean).sort().join(' ') || '?';
    const p = gens.get(k) || gens.set(k, { cle: k, nom: r.contrevenant, rapports: [], total: 0 }).get(k);
    if (majuscules(r.contrevenant) && !majuscules(p.nom)) p.nom = r.contrevenant;
    p.rapports.push(r); p.total += r.amende || 0;
  }
  const tous = [...gens.values()].sort((a, b) => b.rapports.length - a.rapports.length || b.total - a.total);
  const champ = el('input', { className: 'champ', type: 'search', placeholder: 'Nom du joueur', 'aria-label': 'Chercher un joueur', autocomplete: 'off', spellcheck: false });
  const liste = el('div', { className: 'liste' });
  let choisi = tous.find(p => p.cle === cle) || (innerWidth > 860 ? tous[0] : null);
  const filtrer = () => {
    const mots = sansAccents(champ.value).split(/\s+/).filter(Boolean), vus = tous.filter(p => mots.every(m => sansAccents(p.nom).includes(m)));
    liste.replaceChildren(...vus.slice(0, 80).map(p => {
      const b = el('button', { className: 'ligne', onclick: () => { choisi = p; filtrer(); fiche(p); if (innerWidth <= 860) $('detail').scrollIntoView({ block: 'start' }); } },
        el('span', {}, el('b', { textContent: p.nom }), el('small', { textContent: pluriel(p.rapports.length, 'rapport') })), el('em', { textContent: p.total ? euros(p.total) : '' }));
      b.setAttribute('aria-pressed', p === choisi); return b;
    }), !vus.length ? el('p', { className: 'vide', textContent: 'Casier vierge : aucun rapport à ce nom' }) : vus.length > 80 ? el('p', { className: 'vide', textContent: `Et ${vus.length - 80} autres, écris un nom` }) : '');
    return vus;
  };
  function fiche(p) {
    const chiffre = (nom, v) => el('div', {}, el('dt', { textContent: nom }), el('dd', { textContent: v }));
    const page = el('div', { className: 'casier' }, el('h2', { textContent: p.nom }),
      el('dl', { className: 'chiffres' }, chiffre('Rapports', p.rapports.length), chiffre('Amendes', euros(p.total)), chiffre('Dernier rapport', jourCourt(p.rapports[0]))),
      el('h3', { textContent: 'Ses rapports' }),
      ...p.rapports.map(r => ligneRapport(r, () => {
        const lu = ficheRapport(s, r, { retour: () => fiche(p), texte: 'Retour au casier', perdu: () => montrer('casier'), carte: () => montrer('carte', r.message) });
        $('detail').replaceChildren(lu); animer(lu, [{ opacity: 0, transform: 'translateX(12px)' }, { opacity: 1, transform: 'none' }], { duration: 320 });
      }, `Secteur ${secteur(r.point, s.carte)}${r.lieu ? `, ${r.lieu}` : ''}`)),
      s.coupe && el('p', { className: 'vide', textContent: `Calculé sur les ${s.rapports.length.toLocaleString('fr-FR')} rapports les plus récents du serveur` }));
    $('detail').replaceChildren(page);
    animer(page, [{ opacity: 0 }, { opacity: 1 }], { duration: 220 });
  }
  champ.oninput = () => { const vus = filtrer(); if (champ.value.trim() && vus.length && !vus.includes(choisi) && innerWidth > 860) { choisi = vus[0]; filtrer(); fiche(choisi); } };
  $('volet').replaceChildren(champ, liste); filtrer();
  choisi ? fiche(choisi) : $('detail').replaceChildren();
}
