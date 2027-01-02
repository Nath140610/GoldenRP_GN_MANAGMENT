const morceaux = location.pathname.split('/').filter(Boolean); // demande / serveur / formulaire
const chemin = morceaux.length === 3 ? `demande/${morceaux[1]}/${morceaux[2]}` : null;
const montrer = (...n) => $('contenu').replaceChildren(...n.filter(Boolean));
const message = (titre, texte, ...suite) => el('section', { className: 'message' }, el('h2', { textContent: titre }), texte && el('p', { textContent: texte }), ...suite);

// Compte les sorties de page (autre onglet, autre application) à partir de la première réponse : avant,
// on peut aller chercher son pseudo. Gardé dans l'onglet pour qu'un rechargement ne remette pas à zéro.
// Les captures et les textes sélectionnés comptent dès l'ouverture, questions comprises.
function guetterSorties(form, avis) {
  const place = 'sorties:' + chemin;
  let s;
  try { s = JSON.parse(sessionStorage.getItem(place)); } catch {}
  s = { debut: false, fois: 0, secondes: 0, parti: 0, captures: 0, selections: 0, ...s };
  const noter = () => { try { sessionStorage.setItem(place, JSON.stringify(s)); } catch {} };
  const revenir = () => {
    const absent = s.parti ? Math.round((Date.now() - s.parti) / 1000) : 0;
    s.parti = 0;
    if (absent >= 2) { s.fois++; s.secondes += absent; } // moins : un rechargement ou un faux mouvement
    noter();
    dire();
  };
  const dire = () => {
    const vu = [s.fois && `quitté la page ${s.fois} fois`, s.captures && `fait ${s.captures} capture${s.captures > 1 ? 's' : ''} d'écran`,
      s.selections && `sélectionné du texte ${s.selections} fois`].filter(Boolean);
    if (!vu.length) return;
    const fin = vu.pop();
    avis.textContent = `Tu as ${vu.length ? vu.join(', ') + ' et ' : ''}${fin}, le staff le verra. Reste ici jusqu'à l'envoi.`; avis.classList.add('vu');
  };
  const suivre = () => {
    if (!form.isConnected) return document.removeEventListener('visibilitychange', suivre);
    if (!document.hidden) return revenir();
    if (s.debut) { s.parti = Date.now(); noter(); }
  };
  // Le navigateur ne dit jamais qu'une capture a lieu : on reconnaît les touches qui la déclenchent.
  // Windows + Maj + S n'arrive pas jusqu'à la page, mais l'outil lui prend la main juste après Windows + Maj.
  let derniere = 0, raccourci = 0, attente, choisi = '';
  const capture = () => { if (Date.now() - derniere < 1500) return; derniere = Date.now(); s.captures++; noter(); dire(); };
  const touche = ev => {
    if (ev.key === 'PrintScreen') return capture();
    if (ev.type !== 'keydown' || !ev.shiftKey || !ev.metaKey) return;
    if (/^Digit[3-6]$/.test(ev.code) || ev.key.toLowerCase() === 's') return capture();
    raccourci = /^(Shift|Meta|OS)$/.test(ev.key) ? Date.now() : 0; // une autre touche : c'est un autre raccourci
  };
  const perdu = () => { if (Date.now() - raccourci < 1500) capture(); raccourci = 0; };
  // Un texte de la page, pas celui que la personne écrit. Trois lettres ou moins : un doigt maladroit.
  const selection = () => {
    clearTimeout(attente);
    attente = setTimeout(() => {
      const a = document.activeElement, t = a && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName) && a.type !== 'radio' && a.type !== 'checkbox' ? '' : String(getSelection()).trim();
      if (t.length < 4) { choisi = ''; return; }
      // Agrandir ou réduire la même sélection ne compte qu'une fois.
      if (!choisi || !(t.includes(choisi) || choisi.includes(t))) { s.selections++; noter(); dire(); }
      choisi = t;
    }, 500);
  };
  const ecoutes = [[document, 'keydown', touche], [document, 'keyup', touche], [window, 'blur', perdu], [document, 'selectionchange', selection]];
  ecoutes.forEach(([n, nom, f]) => n.addEventListener(nom, f));
  document.addEventListener('visibilitychange', suivre);
  form.addEventListener('input', ev => { if (ev.target.id !== 'pseudo' && !s.debut) { s.debut = true; noter(); } });
  revenir();
  return { bilan: () => ({ fois: s.fois, secondes: s.secondes, captures: s.captures, selections: s.selections }), oublier: () => {
    clearTimeout(attente); ecoutes.forEach(([n, nom, f]) => n.removeEventListener(nom, f));
    document.removeEventListener('visibilitychange', suivre);
    try { sessionStorage.removeItem(place); } catch {}
  } };
}
function formulaire(f) {
  const erreur = el('p', { className: 'erreur', role: 'alert' });
  const bouton = el('button', { className: 'btn fort grand', textContent: 'Envoyer ma demande' });
  // Sans connexion, le pseudo suffit : le bot retrouve la personne sur le serveur.
  const pseudo = !f.membre && el('div', { className: 'question' }, el('label', { htmlFor: 'pseudo', textContent: 'Ton pseudo Discord' }),
    el('p', { className: 'indice', id: 'aide-pseudo', textContent: 'La réponse du staff arrivera en message privé sur ce compte.' }),
    el('input', { id: 'pseudo', name: 'pseudo', className: 'champ', required: true, maxLength: 100, autocomplete: 'off', autocapitalize: 'none', spellcheck: false, 'aria-describedby': 'aide-pseudo' }));
  const avis = f.surveiller && el('p', { className: 'avis', role: 'status', textContent: "Reste sur cette page, sans capture d'écran ni texte sélectionné. Sinon le staff le verra et tu auras moins de chances d'être pris." });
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
      montrer(message('Demande envoyée', 'Le staff va la lire. Tu recevras la réponse en message privé Discord' + (f.membre ? ', et tu pourras aussi la voir sur cette page.' : '. Laisse tes messages privés ouverts sur le serveur.')));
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
    if (!f.ouvert) return montrer(avant, message('Les demandes sont fermées', 'Reviens plus tard, le staff peut les rouvrir.'),
      !f.membre && el('p', { className: 'indice' }, el('a', { href: connexion(), textContent: 'Connecte-toi pour voir la réponse à ta demande' })));
    montrer(avant, f.texte && el('p', { className: 'intro', textContent: f.texte }),
      el('p', { className: 'indice', textContent: `${f.membre ? `Tu réponds en tant que ${f.membre}. ` : ''}Seul le staff du serveur lira tes réponses.` }), formulaire(f),
      !f.membre && el('p', { className: 'indice suite' }, 'Tu as déjà fait une demande ? ', el('a', { href: connexion(), textContent: 'Connecte-toi pour voir la réponse' })));
  } catch (e) {
    if (e.code === 401) return montrer(message('Connecte-toi pour voir tes formulaires', 'Le site ne lit que ton identité Discord.',
      el('a', { className: 'btn fort grand', href: connexion(), textContent: 'Se connecter avec Discord' })));
    if (encore(e)) {
      setTimeout(ouvrir, 3000);
      return montrer(el('div', { className: 'chargement', role: 'status' }, orbe(), el('p', { textContent: REDEMARRE })));
    }
    montrer(message('Impossible d\'ouvrir la page', e.message, el('button', { className: 'btn', textContent: 'Réessayer', onclick: () => location.reload() })));
  }
}
ouvrir();
