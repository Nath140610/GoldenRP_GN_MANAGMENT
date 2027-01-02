const TYPES = { court: 'Texte court', long: 'Texte long', choix: 'QCM, une seule réponse', cases: 'QCM, plusieurs réponses' };
const STATUTS = { attente: 'En attente', acceptee: 'Acceptées', refusee: 'Refusées' };
const VUES = ['demandes', 'formulaires', 'groupe', 'mandats', 'rapports', 'carte', 'casier'];
let styles = {}, serveur, formulaires = [], salons = [], demandes = [], nombres = {}, statut = 'attente', vue = 'demandes';
let f = null, modifie = false, tour = 0;
const neuf = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), o => o.toString(16).padStart(2, '0')).join('');
const base = () => `serveurs/${serveur}/`;
function dire(texte, erreur = false) { $('etat').textContent = texte; $('etat').className = erreur ? 'erreur' : ''; }
// Un second clic confirme : rien d'important ne part sur un clic maladroit.
function confirmer(bouton, texte, action) {
  const avant = bouton.textContent;
  bouton.onclick = () => {
    if (bouton.textContent === texte) return action();
    bouton.textContent = texte;
    setTimeout(() => { bouton.textContent = avant; }, 4000);
  };
  return bouton;
}
const quitter = () => !modifie || confirm('Quitter sans enregistrer ce formulaire ?');
addEventListener('beforeunload', ev => { if (modifie) ev.preventDefault(); });

// ---- demandes
async function chargerDemandes(garder) {
  const n = ++tour;
  const r = await api(`${base()}demandes?statut=${statut}`);
  if (n !== tour || vue !== 'demandes') return;
  demandes = r.demandes; nombres = r.nombres;
  compteur(); listeDemandes(demandes.find(d => d.id === garder) || (innerWidth > 860 ? demandes[0] : null));
}
function compteur() { $('v-demandes').textContent = nombres.attente ? `Demandes (${nombres.attente})` : 'Demandes'; }
function listeDemandes(choisie) {
  $('volet').replaceChildren(
    el('div', { className: 'segments' }, ...Object.entries(STATUTS).map(([s, nom]) => {
      const b = el('button', { textContent: nom, onclick: () => { statut = s; chargerDemandes().catch(e => dire(e.message, true)); } });
      b.setAttribute('aria-pressed', s === statut); return b;
    })),
    ...demandes.map(d => {
      const b = el('button', { className: 'ligne', onclick: () => listeDemandes(d) },
        el('img', { src: d.avatar || LOGO, alt: '' }), el('span', {}, el('b', { textContent: d.nom }), el('small', { textContent: `${d.titre}, ${quand(d.cree)}` }), suspect(d.sorties || {}) && el('small', { className: 'louche', textContent: 'Suspicion de triche' })));
      b.setAttribute('aria-pressed', d === choisie); return b;
    }));
  if (!demandes.length) $('volet').append(el('p', { className: 'vide', textContent: { attente: 'Aucune demande à traiter', acceptee: 'Aucune demande acceptée', refusee: 'Aucune demande refusée' }[statut] }));
  if ((nombres[statut] || 0) > demandes.length) $('volet').append(el('p', { className: 'vide', textContent: `Les ${demandes.length} plus récentes sur ${nombres[statut]}` }));
  choisie ? voirDemande(choisie) : $('detail').replaceChildren();
  if (choisie && innerWidth <= 860) $('detail').scrollIntoView({ block: 'start' });
}
// « 2 captures d'écran et 1 texte sélectionné », ou rien. Les anciennes demandes n'ont pas ces compteurs.
const suspect = ({ captures: c, selections: t } = {}) => [c && `${c} capture${c > 1 ? 's' : ''} d'écran`, t && `${t} texte${t > 1 ? 's' : ''} sélectionné${t > 1 ? 's' : ''}`].filter(Boolean).join(' et ');
const duree = s => s < 60 ? `${s} s` : `${Math.round(s / 60)} min`;
function voirDemande(d) {
  const reponse = r => !r.length ? el('p', { className: 'sans', textContent: 'Pas de réponse' })
    : Array.isArray(r) ? el('ul', {}, ...r.map(x => el('li', { textContent: x }))) : el('p', { textContent: r });
  const motif = el('textarea', { id: 'motif', className: 'champ', maxLength: 500 });
  const trancher = async choix => {
    boutons.forEach(b => b.disabled = true);
    try {
      const r = await api(`${base()}demandes/${d.id}`, 'POST', { statut: choix, motif: motif.value });
      await chargerDemandes();
      dire(`Demande de ${d.nom} ${choix === 'acceptee' ? 'acceptée' : 'refusée'}` + (r.prevenu ? '' : ". Ses messages privés sont fermés, la réponse l'attend sur la page du formulaire"));
    } catch (e) { dire(e.message, true); boutons.forEach(b => b.disabled = false); }
  };
  const boutons = [el('button', { className: 'btn fort', textContent: 'Accepter', onclick: () => trancher('acceptee') }),
    confirmer(el('button', { className: 'btn danger', textContent: 'Refuser' }), 'Confirmer le refus', () => trancher('refusee'))];
  $('detail').replaceChildren(
    el('div', { className: 'personne' }, el('img', { src: d.avatar || LOGO, alt: '' }),
      el('div', {}, el('h2', { textContent: d.nom }), el('p', { textContent: `${d.parti ? "N'est plus sur le serveur" : d.pseudo}. ${d.titre}, le ${quand(d.cree)}` }),
        d.connecte === false && el('p', { textContent: "Envoyée sans connexion : le pseudo a été écrit à la main, il n'est pas vérifié." }))),
    suspect(d.sorties || {}) && el('div', { className: 'avis vu triche' }, el('b', { textContent: 'Suspicion de triche' }),
      el('p', { textContent: `${suspect(d.sorties)} pendant la demande. C'est un indice, pas une preuve.` })) || '',
    d.sorties && el('p', { className: 'avis' + (d.sorties.fois ? ' vu' : ''), textContent: d.sorties.fois ? `A quitté la page ${d.sorties.fois} fois pendant ses réponses, ${duree(d.sorties.secondes)} en tout.` : "N'a pas quitté la page pendant ses réponses." }) || '',
    el('dl', {}, ...d.reponses.flatMap(r => [el('dt', { textContent: r.question }), el('dd', {}, reponse(r.reponse))])),
    d.statut === 'attente'
      ? el('div', { className: 'decision' }, el('label', { className: 'etiquette', htmlFor: 'motif', textContent: 'Message pour la personne, facultatif' }), motif, el('div', { className: 'boutons' }, ...boutons))
      : el('div', { className: 'decision' }, el('p', { textContent: `${d.statut === 'acceptee' ? 'Acceptée' : 'Refusée'}${d.par ? ` par ${d.par}` : ''} le ${quand(d.le)}` }), d.motif && el('p', { className: 'cite', textContent: d.motif })));
}

// ---- formulaires
function listeFormulaires() {
  $('volet').replaceChildren(el('button', { className: 'btn', textContent: 'Nouveau formulaire', onclick: creer }),
    ...formulaires.map(x => {
      const b = el('button', { className: 'ligne', onclick: () => { if (x.id !== f?.id && quitter()) choisir(x); } },
        el('span', {}, el('b', { textContent: x.titre }), el('small', { textContent: !x.salon ? 'Pas encore dans Discord' : x.ouvert ? 'Ouvert' : 'Fermé' })));
      b.setAttribute('aria-pressed', x.id === f?.id); return b;
    }));
}
function creer() {
  if (!quitter()) return;
  choisir({ id: neuf(), titre: 'Recrutement', texte: '', ouvert: true, surveiller: true, alerte: null, salon: null, questions: [
    { id: neuf(), type: 'court', titre: 'Quel est ton nom RP ?', requis: true },
    { id: neuf(), type: 'choix', titre: quelBot === 'pompiers' ? 'As-tu déjà joué pompier ?' : 'As-tu déjà joué gendarme ?', requis: true, options: ['Oui', 'Non'] },
    { id: neuf(), type: 'long', titre: 'Pourquoi veux-tu nous rejoindre ?', requis: true }] });
  toucher();
}
function choisir(x) { f = x && structuredClone(x); modifie = false; dire(''); listeFormulaires(); editer(); }
function toucher() { modifie = true; const b = $('enregistrer'); if (b) b.disabled = false; dire('Pas encore enregistré'); }
function editer() {
  if (!f) return $('detail').replaceChildren(el('div', { className: 'accueil' }, el('h2', { textContent: 'Crée ton premier formulaire' }),
    el('p', { textContent: 'Un recrutement, une absence, une plainte : tu choisis les questions, le bot poste le bouton dans Discord.' }),
    el('button', { className: 'btn fort', textContent: 'Créer un formulaire', onclick: creer })));
  const existe = formulaires.some(x => x.id === f.id);
  const titre = el('input', { className: 'champ', id: 'f-titre', value: f.titre, maxLength: 60, oninput: () => { f.titre = titre.value; toucher(); } });
  const texte = el('textarea', { className: 'champ', id: 'f-texte', value: f.texte, maxLength: 1500, placeholder: 'Les conditions pour postuler, par exemple', oninput: () => { f.texte = texte.value; toucher(); } });
  const ouvert = el('input', { type: 'checkbox', checked: f.ouvert, onchange: () => { f.ouvert = ouvert.checked; toucher(); } });
  const style = el('select', { className: 'champ', id: 'f-style', onchange: () => { f.style = style.value || null; toucher(); } }, el('option', { value: '', textContent: 'Automatique, selon le nom' }), ...Object.entries(styles).map(([v, t]) => el('option', { value: v, textContent: t })));
  style.value = f.style || '';
  const surveiller = el('input', { type: 'checkbox', checked: f.surveiller, onchange: () => { f.surveiller = surveiller.checked; toucher(); } });
  const options = premier => [el('option', { value: '', textContent: premier }), ...salons.map(s => el('option', { value: s.id, textContent: '# ' + s.nom }))];
  const alerte = el('select', { className: 'champ', id: 'f-alerte', onchange: () => { f.alerte = alerte.value || null; toucher(); } }, ...options('Ne pas prévenir'));
  alerte.value = f.alerte || '';
  const salon = el('select', { className: 'champ', id: 'f-salon' }, ...options('Choisir un salon'));
  salon.value = f.salon || '';
  const nomBouton = () => !f.salon ? 'Envoyer le bouton' : f.salon === salon.value ? 'Mettre à jour' : 'Déplacer ici';
  const envoyer = el('button', { className: 'btn', textContent: nomBouton(), onclick: async () => {
    if (!salon.value) return dire('Choisis un salon', true);
    envoyer.disabled = true;
    try {
      if ((modifie || !existe) && !await enregistrer()) return;
      const r = await api(`${base()}formulaires/${f.id}/publier`, 'POST', { salon: salon.value });
      ranger(r); dire('Bouton envoyé dans Discord');
    } catch (e) { dire(e.message, true); } finally { envoyer.disabled = false; }
  } });
  salon.onchange = () => { envoyer.textContent = nomBouton(); };
  $('detail').replaceChildren(
    el('div', { className: 'barre' }, el('h2', { textContent: existe ? 'Modifier le formulaire' : 'Nouveau formulaire' }),
      el('button', { className: 'btn fort', id: 'enregistrer', textContent: 'Enregistrer', disabled: !modifie && existe, onclick: enregistrer })),
    el('div', { className: 'bloc' },
      el('div', {}, el('label', { className: 'etiquette', htmlFor: 'f-titre', textContent: 'Nom' }), titre),
      el('div', {}, el('label', { className: 'etiquette', htmlFor: 'f-texte', textContent: 'Présentation' }), texte),
      el('div', {}, el('label', { className: 'etiquette', htmlFor: 'f-style', textContent: 'Style du bouton et de la page' }), style),
      el('label', { className: 'coche' }, ouvert, el('span', { textContent: 'Les membres peuvent répondre' })),
      el('label', { className: 'coche' }, surveiller, el('span', { textContent: "Signaler au staff les sorties de page, les captures d'écran et le texte sélectionné" }))),
    el('h3', { textContent: 'Questions' }), el('div', { id: 'questions' }),
    el('button', { className: 'btn', textContent: 'Ajouter une question', onclick: () => {
      if (f.questions.length >= 20) return dire('20 questions au maximum', true);
      f.questions.push({ id: neuf(), type: 'court', titre: '', requis: true }); toucher(); questions(f.questions.length - 1);
    } }),
    el('h3', { textContent: 'Dans Discord' }),
    el('div', { className: 'bloc' },
      el('div', {}, el('label', { className: 'etiquette', htmlFor: 'f-alerte', textContent: 'Prévenir le staff à chaque demande dans' }), alerte),
      el('div', {}, el('label', { className: 'etiquette', htmlFor: 'f-salon', textContent: 'Mettre le bouton du formulaire dans' }), el('div', { className: 'envoi' }, salon, envoyer))),
    existe && el('div', { className: 'pied' }, confirmer(el('button', { className: 'btn danger', textContent: 'Supprimer le formulaire' }), 'Confirmer la suppression', supprimer), el('span', { textContent: 'Les demandes déjà reçues sont gardées' })) || '');
  questions();
}
function questions(viser) {
  $('questions').replaceChildren(...f.questions.map((q, i) => {
    const titre = el('input', { className: 'champ', value: q.titre, maxLength: 200, placeholder: 'Ta question', 'aria-label': `Question ${i + 1}`, oninput: () => { q.titre = titre.value; toucher(); } });
    const type = el('select', { className: 'champ', 'aria-label': 'Type de réponse', onchange: () => {
      q.type = type.value;
      if (/choix|cases/.test(q.type)) q.options ||= ['', '']; else delete q.options;
      toucher(); questions();
    } }, ...Object.entries(TYPES).map(([v, t]) => el('option', { value: v, textContent: t })));
    type.value = q.type;
    const requis = el('input', { type: 'checkbox', checked: q.requis, onchange: () => { q.requis = requis.checked; toucher(); } });
    const bouger = d => () => { f.questions.splice(i + d, 0, f.questions.splice(i, 1)[0]); toucher(); questions(); };
    const choix = q.options && el('div', { className: 'reponses' }, ...q.options.map((o, j) => {
      const c = el('input', { className: 'champ', value: o, maxLength: 100, placeholder: `Réponse ${j + 1}`, 'aria-label': `Réponse ${j + 1}`, oninput: () => { q.options[j] = c.value; toucher(); } });
      return el('div', {}, c, el('button', { className: 'btn doux', textContent: 'Retirer', disabled: q.options.length < 3, onclick: () => { q.options.splice(j, 1); toucher(); questions(); } }));
    }), q.options.length < 12 && el('button', { className: 'btn doux', textContent: 'Ajouter une réponse', onclick: () => {
      q.options.push(''); toucher(); questions();
      [...$('questions').children[i].querySelectorAll('.reponses input')].at(-1).focus();
    } }));
    const partie = q.section != null && el('input', { className: 'champ', value: q.section, maxLength: 60, placeholder: 'Titre de la partie', 'aria-label': `Titre de la partie avant la question ${i + 1}`, oninput: () => { q.section = partie.value; toucher(); } });
    return el('div', { className: 'bloc' }, partie, el('div', { className: 'duo' }, titre, type), choix,
      el('div', { className: 'outils' }, el('label', { className: 'coche' }, requis, el('span', { textContent: 'Obligatoire' })),
        el('button', { className: 'btn doux', textContent: partie ? 'Retirer le titre' : 'Titre au-dessus', onclick: () => {
          if (partie) delete q.section; else q.section = '';
          toucher(); questions();
          if (q.section != null) $('questions').children[i].querySelector('input').focus();
        } }),
        el('button', { className: 'btn doux', textContent: 'Monter', disabled: !i, onclick: bouger(-1) }),
        el('button', { className: 'btn doux', textContent: 'Descendre', disabled: i === f.questions.length - 1, onclick: bouger(1) }),
        el('button', { className: 'btn doux', textContent: 'Supprimer', onclick: () => { f.questions.splice(i, 1); toucher(); questions(); } })));
  }));
  if (viser != null) $('questions').children[viser].querySelector('input').focus();
}
function ranger(r) {
  const i = formulaires.findIndex(x => x.id === r.id);
  i < 0 ? formulaires.push(r) : formulaires[i] = r;
  choisir(r);
}
async function enregistrer() {
  $('enregistrer').disabled = true;
  try {
    const r = await api(`${base()}formulaires/${f.id}`, 'PUT', f);
    ranger(r); dire(r.salon ? 'Enregistré, Discord est à jour' : 'Enregistré');
    return true;
  } catch (e) { dire(e.message, true); if ($('enregistrer')) $('enregistrer').disabled = false; return false; }
}
async function supprimer() {
  try {
    await api(`${base()}formulaires/${f.id}`, 'DELETE');
    formulaires = formulaires.filter(x => x.id !== f.id);
    choisir(formulaires[0] || null); dire('Formulaire supprimé');
  } catch (e) { dire(e.message, true); }
}

// ---- mandats : le papier se dessine pendant qu'on le remplit
const ici = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString(); };
const legende = (id, texte, champ) => el('div', {}, el('label', { className: 'etiquette', htmlFor: id, textContent: texte }), Object.assign(champ, { id }));
const choixSalon = valeur => { const s = el('select', { className: 'champ' }, el('option', { value: '', textContent: 'Choisir un salon' }), ...salons.map(x => el('option', { value: x.id, textContent: '# ' + x.nom }))); s.value = valeur || ''; return s; };
const brouillons = {}; // un par serveur, gardé quand on change d'onglet
function mandats(infos) {
  const m = brouillons[serveur] ||= { type: 'descente', cible: '', lieu: '', unite: '', motif: '', signataire: infos.signataire, fonction: '', date: ici().slice(0, 10), heure: ici().slice(11, 16), mesures: [], salon: '' };
  const image = el('img', { alt: 'Aperçu du mandat' }), n = tour;
  let minuteur, occupe = false, encore = false;
  async function apercu() {
    if (occupe) { encore = true; return; }
    occupe = true;
    try {
      const b = await api(base() + 'mandat/apercu', 'POST', m);
      if (n === tour) { const avant = image.src; image.src = URL.createObjectURL(b); if (avant) URL.revokeObjectURL(avant); }
    } catch (e) { if (n === tour) dire(e.message, true); }
    occupe = false;
    if (encore && n === tour) { encore = false; apercu(); }
  }
  const change = () => { clearTimeout(minuteur); minuteur = setTimeout(apercu, 500); };
  const saisie = (cle, props = {}, balise = 'input') => { const c = el(balise, { className: 'champ', autocomplete: 'off', ...props, value: m[cle] }); c.oninput = () => { m[cle] = c.value; change(); }; return c; };
  const type = el('select', { className: 'champ', onchange: () => { m.type = type.value; change(); } }, ...Object.entries(infos.types).map(([v, t]) => el('option', { value: v, textContent: t })));
  type.value = m.type;
  const salon = choixSalon(m.salon); m.salon = salon.value;
  salon.onchange = () => { m.salon = salon.value; };
  const envoyer = el('button', { className: 'btn fort', textContent: 'Envoyer le mandat', onclick: async () => {
    envoyer.disabled = true; dire('Envoi en cours…');
    try { const r = await api(base() + 'mandat', 'POST', m); dire(`Mandat envoyé dans #${r.salon}`); if (n === tour) apercu(); }
    catch (e) { dire(e.message, true); } finally { envoyer.disabled = false; }
  } });
  $('detail').replaceChildren(el('div', { className: 'atelier' },
    el('div', {}, el('h2', { textContent: 'Nouveau mandat' }),
      el('div', { className: 'bloc' }, legende('m-type', 'Type', type),
        legende('m-cible', 'Qui est visé', saisie('cible', { maxLength: 70, placeholder: 'Un gang ou une personne' })), legende('m-lieu', 'Lieu', saisie('lieu', { maxLength: 90 })),
        el('div', { className: 'moities' }, legende('m-date', 'Date', saisie('date', { type: 'date' })), legende('m-heure', 'Heure', saisie('heure', { type: 'time' }))),
        legende('m-unite', 'Unité engagée', saisie('unite', { maxLength: 60, placeholder: 'GIGN, PSIG' })), legende('m-motif', 'Motif', saisie('motif', { maxLength: 900 }, 'textarea'))),
      el('h3', { textContent: 'Mesures autorisées' }),
      el('div', { className: 'bloc' }, ...Object.entries(infos.mesures).map(([k, t]) => {
        const c = el('input', { type: 'checkbox', checked: m.mesures.includes(k), onchange: () => { m.mesures = m.mesures.filter(x => x !== k).concat(c.checked ? k : []); change(); } });
        return el('label', { className: 'coche' }, c, el('span', { textContent: t }));
      })),
      el('h3', { textContent: 'Signature' }),
      el('div', { className: 'bloc' }, legende('m-signataire', 'Nom du signataire', saisie('signataire', { maxLength: 40 })), legende('m-fonction', 'Fonction', saisie('fonction', { maxLength: 60, placeholder: "juge d'instruction" }))),
      el('h3', { textContent: 'Dans Discord' }),
      el('div', { className: 'bloc' }, legende('m-salon', 'Envoyer le mandat dans', salon), envoyer)),
    el('div', { className: 'feuille' }, image)));
  apercu();
}

// ---- rapports : un bouton pour tous, les images arrivent dans le salon choisi
function rapports(reglage) {
  const salon = choixSalon(reglage?.salon), arrivee = choixSalon(reglage?.arrivee);
  const envoyer = el('button', { className: 'btn fort', textContent: reglage ? 'Mettre à jour' : 'Envoyer le bouton', onclick: async () => {
    if (!salon.value || !arrivee.value) return dire('Choisis les deux salons', true);
    envoyer.disabled = true; dire('Envoi en cours…');
    try { rapports(await api(base() + 'rapport', 'PUT', { salon: salon.value, arrivee: arrivee.value })); dire('Le bouton est dans Discord'); }
    catch (e) { dire(e.message, true); envoyer.disabled = false; }
  } });
  const retirer = async () => { try { await api(base() + 'rapport', 'DELETE'); rapports(null); dire('Bouton retiré'); } catch (e) { dire(e.message, true); } };
  $('detail').replaceChildren(el('div', { className: 'barre' }, el('h2', { textContent: "Rapports d'intervention" })),
    el('p', { className: 'explication', textContent: `Tous les membres du serveur peuvent cliquer sur le bouton. Il ouvre le site : ils choisissent leur nom, tapent le code reçu en message privé, touchent la carte à l'endroit de l'intervention et répondent à quelques questions. Le bot poste ensuite le rapport en image.` }),
    el('div', { className: 'bloc' }, legende('r-salon', 'Mettre le bouton dans', salon), legende('r-arrivee', 'Poster les rapports dans', arrivee), el('div', {}, envoyer)),
    reglage ? el('div', { className: 'pied' }, confirmer(el('button', { className: 'btn danger', textContent: 'Retirer le bouton' }), 'Confirmer le retrait', retirer), el('span', { textContent: 'Les rapports déjà postés restent dans Discord' })) : '');
}

// ---- plusieurs formulaires dans un seul message Discord
function groupe(reglage) {
  const g = reglage || { titre: 'Recrutement', texte: '', formulaires: formulaires.map(x => x.id), salon: '' };
  if (!formulaires.length) return $('detail').replaceChildren(el('div', { className: 'accueil' }, el('h2', { textContent: "Crée d'abord un formulaire" }),
    el('p', { textContent: 'Ce message réunit plusieurs formulaires, avec un bouton pour chacun.' }), el('button', { className: 'btn fort', textContent: 'Aller aux formulaires', onclick: () => montrer('formulaires') })));
  const titre = el('input', { className: 'champ', value: g.titre, maxLength: 60 }), texte = el('textarea', { className: 'champ', value: g.texte, maxLength: 1500 });
  const salon = choixSalon(g.salon);
  const ranges = [...g.formulaires.map(i => formulaires.find(x => x.id === i)).filter(Boolean), ...formulaires.filter(x => !g.formulaires.includes(x.id))];
  const coches = ranges.map(x => el('input', { type: 'checkbox', value: x.id, checked: g.formulaires.includes(x.id) }));
  const nom = () => !reglage ? 'Envoyer le message' : reglage.salon === salon.value ? 'Mettre à jour' : 'Déplacer ici';
  const envoyer = el('button', { className: 'btn fort', textContent: nom(), onclick: async () => {
    if (!salon.value) return dire('Choisis un salon', true);
    envoyer.disabled = true; dire('Envoi en cours…');
    const n = tour;
    try {
      const r = await api(base() + 'groupe', 'PUT', { titre: titre.value, texte: texte.value, salon: salon.value, formulaires: coches.filter(c => c.checked).map(c => c.value) });
      if (n === tour) { groupe(r); dire('Le message est dans Discord'); }
    } catch (e) { dire(e.message, true); envoyer.disabled = false; }
  } });
  salon.onchange = () => { envoyer.textContent = nom(); };
  const retirer = async () => { try { await api(base() + 'groupe', 'DELETE'); groupe(null); dire('Message retiré'); } catch (e) { dire(e.message, true); } };
  $('detail').replaceChildren(el('div', { className: 'barre' }, el('h2', { textContent: 'Message groupé' })),
    el('p', { className: 'explication', textContent: 'Un seul message Discord avec plusieurs formulaires, et un bouton pour chacun. Par exemple Gendarmerie, GIGN et Police nationale.' }),
    el('div', { className: 'bloc' }, legende('g-titre', 'Titre', titre), legende('g-texte', 'Présentation, facultatif', texte)),
    el('h3', { textContent: 'Formulaires à mettre dedans' }),
    el('div', { className: 'bloc' }, ...ranges.map((x, i) => el('label', { className: 'coche' }, coches[i], el('span', { textContent: x.ouvert ? x.titre : `${x.titre} (fermé)` })))),
    el('h3', { textContent: 'Dans Discord' }),
    el('div', { className: 'bloc' }, legende('g-salon', 'Mettre le message dans', salon), el('div', {}, envoyer)),
    reglage ? el('div', { className: 'pied' }, confirmer(el('button', { className: 'btn danger', textContent: 'Retirer le message' }), 'Confirmer le retrait', retirer), el('span', { textContent: 'Les formulaires sont gardés' })) : '');
}

// ---- navigation
async function montrer(v, rapport) {
  vue = v; modifie = false; f = null; tour++; dire('');
  document.body.classList.toggle('seul', !['demandes', 'formulaires', 'carte', 'casier'].includes(v)); document.body.classList.toggle('sur-carte', v === 'carte');
  for (const x of VUES) $('v-' + x).setAttribute('aria-pressed', x === v);
  $('volet').replaceChildren(); $('detail').replaceChildren();
  try {
    if (v === 'demandes') return await chargerDemandes();
    const n = tour;
    if (v === 'carte' || v === 'casier') {
      $('detail').replaceChildren(el('p', { className: 'vide', textContent: 'Chargement…' }));
      const s = await api(base() + 'rapports');
      if (n !== tour) return;
      s.rapports.sort((a, b) => (b.date + b.heure).localeCompare(a.date + a.heure));
      return v === 'carte' ? voirCarte(s, rapport && s.rapports.find(x => x.message === rapport)) : voirCasier(s);
    }
    const r = await api(base() + 'formulaires');
    if (n !== tour) return;
    formulaires = r.formulaires; salons = r.salons; styles = r.styles;
    if (v === 'groupe') return groupe(r.groupe);
    if (v === 'mandats') return mandats(r.mandat);
    if (v === 'rapports') return rapports(r.rapport);
    choisir(formulaires[0] || null);
  } catch (e) { dire(e.message, true); }
}
$('v-demandes').onclick = () => quitter() && montrer('demandes');
$('v-formulaires').onclick = () => vue !== 'formulaires' && montrer('formulaires');
for (const v of ['groupe', 'mandats', 'rapports', 'carte', 'casier']) $('v-' + v).onclick = () => vue !== v && quitter() && montrer(v);
async function lancer() {
  let r;
  try { r = await api('serveurs'); }
  catch (e) {
    if (e.code === 401) return location.replace(connexion());
    if (!encore(e)) { charge(); return dire(e.message, true); }
    charge(REDEMARRE);
    setTimeout(lancer, 3000);
    return;
  }
  $('equipes').href = '/' + (quelBot && `?bot=${quelBot}`) + location.hash;
  $('v-mandats').hidden = $('v-casier').hidden = !r.complet;
  if (!r.serveurs.length) {
    charge();
    document.body.classList.add('sans-serveur');
    return $('detail').replaceChildren(el('div', { className: 'accueil' }, el('h2', { textContent: 'Aucun serveur à gérer' }),
      el('p', { textContent: 'Il faut la permission « Gérer le serveur » sur un serveur où le bot est présent.' })));
  }
  $('serveur').replaceChildren(...r.serveurs.map(s => el('option', { value: s.id, textContent: s.nom })));
  const aller = (id, v) => {
    serveur = $('serveur').value = id; nombres = {}; compteur();
    $('icone').src = r.serveurs.find(s => s.id === id).icone || LOGO;
    history.replaceState(null, '', `/formulaires?${quelBot && `bot=${quelBot}&`}serveur=${id}${location.hash}`);
    return montrer(v);
  };
  $('serveur').onchange = () => { quitter() ? aller($('serveur').value, vue) : $('serveur').value = serveur; };
  const voulu = new URLSearchParams(location.search).get('serveur');
  await aller(r.serveurs.some(s => s.id === voulu) ? voulu : r.serveurs[0].id, 'demandes').finally(() => charge());
  // Rien de reçu et aucun formulaire : on commence par en créer un.
  if (!Object.keys(nombres).length && vue === 'demandes' && !(await api(base() + 'formulaires')).formulaires.length) montrer('formulaires');
}
lancer();
