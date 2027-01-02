const morceaux = location.pathname.split('/').filter(Boolean); // demande / serveur / formulaire
const rapport = morceaux[0] === 'rapport';
const chemin = rapport ? `rapport/${morceaux[1]}` : morceaux.length === 3 ? `demande/${morceaux[1]}/${morceaux[2]}` : null;
const montrer = (...n) => $('contenu').replaceChildren(...n.filter(Boolean));
const message = (titre, texte, ...suite) => el('section', { className: 'message' }, el('h2', { textContent: titre }), texte && el('p', { textContent: texte }), ...suite);

function champ(q, n) {
  const id = 'q-' + q.id, max = q.max || (q.type === 'long' ? 2000 : 200), la = new Date();
  const local = new Date(la - la.getTimezoneOffset() * 6e4).toISOString(); // date et heure du jour, déjà remplies
  const special = { date: { type: 'date', value: local.slice(0, 10) }, heure: { type: 'time', value: local.slice(11, 16) }, nombre: { type: 'number', min: 0, max, step: 1, inputMode: 'numeric' } }[q.type];
  const intitule = [`${n}. ${q.titre}`, !q.requis && el('small', { textContent: 'Facultatif' })];
  if (special) return el('div', { className: 'question' }, el('label', { htmlFor: id }, ...intitule.filter(Boolean)),
    el('input', { id, name: q.id, required: q.requis, className: 'champ petit', ...special }));
  if (q.type === 'court' || q.type === 'long') return el('div', { className: 'question' },
    el('label', { htmlFor: id }, ...intitule.filter(Boolean)),
    el(q.type === 'long' ? 'textarea' : 'input', { id, name: q.id, maxLength: max, required: q.requis, value: q.defaut || '', className: 'champ', autocomplete: 'off' }));
  const unique = q.type === 'choix';
  return el('fieldset', { className: 'question' }, el('legend', {}, ...intitule.filter(Boolean)),
    !unique && el('p', { className: 'indice', textContent: 'Plusieurs réponses possibles' }),
    ...q.options.map(o => el('label', { className: 'option' },
      el('input', { type: unique ? 'radio' : 'checkbox', name: q.id, value: o, required: unique && q.requis }), el('span', { textContent: o }))));
}
// Compte les sorties de page (autre onglet, autre application) à partir de la première réponse : avant,
// on peut aller chercher son pseudo. Gardé dans l'onglet pour qu'un rechargement ne remette pas à zéro.
function guetterSorties(form, avis) {
  const place = 'sorties:' + chemin;
  let s;
  try { s = JSON.parse(sessionStorage.getItem(place)); } catch {}
  s = s || { debut: false, fois: 0, secondes: 0, parti: 0 };
  const noter = () => { try { sessionStorage.setItem(place, JSON.stringify(s)); } catch {} };
  const revenir = () => {
    const absent = s.parti ? Math.round((Date.now() - s.parti) / 1000) : 0;
    s.parti = 0;
    if (absent >= 2) { s.fois++; s.secondes += absent; } // moins : un rechargement ou un faux mouvement
    noter();
    if (s.fois) { avis.textContent = `Tu as quitté la page ${s.fois} fois, le staff le verra. Reste ici jusqu'à l'envoi.`; avis.classList.add('vu'); }
  };
  const suivre = () => {
    if (!form.isConnected) return document.removeEventListener('visibilitychange', suivre);
    if (!document.hidden) return revenir();
    if (s.debut) { s.parti = Date.now(); noter(); }
  };
  document.addEventListener('visibilitychange', suivre);
  form.addEventListener('input', ev => { if (ev.target.id !== 'pseudo' && !s.debut) { s.debut = true; noter(); } });
  revenir();
  return { bilan: () => ({ fois: s.fois, secondes: s.secondes }), oublier: () => {
    document.removeEventListener('visibilitychange', suivre);
    try { sessionStorage.removeItem(place); } catch {}
  } };
}
function formulaire(f) {
  const erreur = el('p', { className: 'erreur', role: 'alert' });
  const bouton = el('button', { className: 'btn fort grand', textContent: rapport ? 'Envoyer le rapport' : 'Envoyer ma demande' });
  // Sans connexion, le pseudo suffit : le bot retrouve la personne sur le serveur.
  const pseudo = !rapport && !f.membre && el('div', { className: 'question' }, el('label', { htmlFor: 'pseudo', textContent: 'Ton pseudo Discord' }),
    el('p', { className: 'indice', id: 'aide-pseudo', textContent: 'La réponse du staff arrivera en message privé sur ce compte.' }),
    el('input', { id: 'pseudo', name: 'pseudo', className: 'champ', required: true, maxLength: 100, autocomplete: 'off', autocapitalize: 'none', spellcheck: false, 'aria-describedby': 'aide-pseudo' }));
  const avis = f.surveiller && el('p', { className: 'avis', role: 'status', textContent: "Dès ta première réponse, reste sur cette page. Si tu la quittes, le staff le verra et tu auras moins de chances d'être pris." });
  const form = el('form', {}, avis, pseudo, ...f.questions.flatMap((q, i) => [q.section && el('h2', { className: 'partie', textContent: q.section }), champ(q, i + 1)]), erreur, bouton);
  const suivi = avis && guetterSorties(form, avis);
  form.onsubmit = async ev => {
    ev.preventDefault();
    const d = new FormData(form), reponses = {};
    for (const q of f.questions) reponses[q.id] = q.type === 'cases' ? d.getAll(q.id) : d.get(q.id) || '';
    bouton.disabled = true; erreur.textContent = '';
    try {
      const r = await api(chemin, 'POST', { reponses, pseudo: d.get('pseudo') || '', sorties: suivi ? suivi.bilan() : null });
      if (suivi) suivi.oublier();
      montrer(rapport ? message('Rapport envoyé', `Voici ce qui est parti dans Discord. ${r.prive ? 'Si tu t\'es trompé, le bot t\'a envoyé un message privé pour le supprimer.' : 'Si tu t\'es trompé, préviens le staff : tes messages privés sont fermés.'}`, el('img', { className: 'recu', src: r.image, alt: 'Ton rapport' }),
        el('button', { className: 'btn', textContent: 'Faire un autre rapport', onclick: ouvrir })) : message('Demande envoyée', 'Le staff va la lire. Tu recevras la réponse en message privé Discord' + (f.membre ? ', et tu pourras aussi la voir sur cette page.' : '. Laisse tes messages privés ouverts sur le serveur.')));
      scrollTo(0, 0);
    } catch (e) { erreur.textContent = e.message; bouton.disabled = false; }
  };
  return form;
}
async function ouvrir() {
  try {
    if (!chemin) {
      const { formulaires } = await api('demande');
      $('titre').textContent = 'Demandes';
      return montrer(formulaires.length ? el('div', { className: 'liens' }, ...formulaires.map(f => el('a', { href: f.lien },
        el('img', { src: f.icone || LOGO, alt: '' }), el('span', {}, el('b', { textContent: f.titre }), el('small', { textContent: f.serveur })))))
        : message('Aucun formulaire ouvert', "Tes serveurs Discord n'ont pas de demande ouverte en ce moment."));
    }
    const f = await api(chemin), d = f.derniere;
    $('titre').textContent = document.title = f.titre; $('lieu').textContent = f.serveur;
    $('icone').src = f.icone || LOGO;
    if (f.style) document.body.dataset.style = f.style;
    if (d?.statut === 'attente') return montrer(message('Ta demande est en attente', `Envoyée le ${quand(d.cree)}. Tu recevras la réponse en message privé Discord.`));
    const avant = d && el('section', { className: 'message ' + d.statut },
      el('h2', { textContent: d.statut === 'acceptee' ? 'Ta dernière demande est acceptée' : 'Ta dernière demande est refusée' }),
      d.motif && el('p', { textContent: d.motif }));
    if (!f.ouvert) return montrer(avant, message(rapport ? 'Les rapports sont fermés' : 'Les demandes sont fermées', 'Reviens plus tard, le staff peut les rouvrir.'),
      !f.membre && el('p', { className: 'indice' }, el('a', { href: connexion(), textContent: 'Connecte-toi pour voir la réponse à ta demande' })));
    montrer(avant, f.texte && el('p', { className: 'intro', textContent: f.texte }),
      el('p', { className: 'indice', textContent: `${f.membre ? `Tu réponds en tant que ${f.membre}. ` : ''}${rapport ? 'Ton rapport sera posté en image dans le Discord.' : 'Seul le staff du serveur lira tes réponses.'}` }), formulaire(f),
      !f.membre && el('p', { className: 'indice suite' }, 'Tu as déjà fait une demande ? ', el('a', { href: connexion(), textContent: 'Connecte-toi pour voir la réponse' })));
  } catch (e) {
    if (e.code === 401) return montrer(message(rapport ? 'Connecte-toi pour faire un rapport' : 'Connecte-toi pour voir tes formulaires', 'Le site ne lit que ton identité Discord.',
      el('a', { className: 'btn fort grand', href: connexion(), textContent: 'Se connecter avec Discord' })));
    if (encore(e)) {
      setTimeout(ouvrir, 3000);
      return montrer(el('div', { className: 'chargement', role: 'status' }, orbe(), el('p', { textContent: REDEMARRE })));
    }
    montrer(message('Impossible d\'ouvrir la page', e.message, el('button', { className: 'btn', textContent: 'Réessayer', onclick: () => location.reload() })));
  }
}
ouvrir();
