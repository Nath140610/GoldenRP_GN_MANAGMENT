const morceaux = location.pathname.split('/').filter(Boolean); // demande / serveur / formulaire
const chemin = morceaux.length === 3 ? `demande/${morceaux[1]}/${morceaux[2]}` : null;
const montrer = (...n) => $('contenu').replaceChildren(...n.filter(Boolean));
const message = (titre, texte, ...suite) => el('section', { className: 'message' }, el('h2', { textContent: titre }), texte && el('p', { textContent: texte }), ...suite);

function champ(q, n) {
  const id = 'q-' + q.id, max = q.type === 'long' ? 2000 : 200;
  const intitule = [`${n}. ${q.titre}`, !q.requis && el('small', { textContent: 'Facultatif' })];
  if (q.type === 'court' || q.type === 'long') return el('div', { className: 'question' },
    el('label', { htmlFor: id }, ...intitule.filter(Boolean)),
    el(q.type === 'long' ? 'textarea' : 'input', { id, name: q.id, maxLength: max, required: q.requis, className: 'champ', autocomplete: 'off' }));
  const unique = q.type === 'choix';
  return el('fieldset', { className: 'question' }, el('legend', {}, ...intitule.filter(Boolean)),
    !unique && el('p', { className: 'indice', textContent: 'Plusieurs réponses possibles' }),
    ...q.options.map(o => el('label', { className: 'option' },
      el('input', { type: unique ? 'radio' : 'checkbox', name: q.id, value: o, required: unique && q.requis }), el('span', { textContent: o }))));
}
function formulaire(f) {
  const erreur = el('p', { className: 'erreur', role: 'alert' });
  const bouton = el('button', { className: 'btn fort grand', textContent: 'Envoyer ma demande' });
  const form = el('form', {}, ...f.questions.map((q, i) => champ(q, i + 1)), erreur, bouton);
  form.onsubmit = async ev => {
    ev.preventDefault();
    const d = new FormData(form), reponses = {};
    for (const q of f.questions) reponses[q.id] = q.type === 'cases' ? d.getAll(q.id) : d.get(q.id) || '';
    bouton.disabled = true; erreur.textContent = '';
    try {
      await api(chemin, 'POST', { reponses });
      montrer(message('Demande envoyée', 'Le staff va la lire. Tu recevras la réponse en message privé Discord, et tu pourras aussi la voir sur cette page.'));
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
        el('img', { src: f.icone || '/s/logo.png', alt: '' }), el('span', {}, el('b', { textContent: f.titre }), el('small', { textContent: f.serveur })))))
        : message('Aucun formulaire ouvert', "Tes serveurs Discord n'ont pas de demande ouverte en ce moment."));
    }
    const f = await api(chemin), d = f.derniere;
    $('titre').textContent = document.title = f.titre; $('lieu').textContent = f.serveur;
    $('icone').src = f.icone || '/s/logo.png';
    if (d?.statut === 'attente') return montrer(message('Ta demande est en attente', `Envoyée le ${quand(d.cree)}. Tu recevras la réponse en message privé Discord.`));
    const avant = d && el('section', { className: 'message ' + d.statut },
      el('h2', { textContent: d.statut === 'acceptee' ? 'Ta dernière demande est acceptée' : 'Ta dernière demande est refusée' }),
      d.motif && el('p', { textContent: d.motif }));
    if (!f.ouvert) return montrer(avant, message('Les demandes sont fermées', 'Reviens plus tard, le staff peut les rouvrir.'));
    montrer(avant, f.texte && el('p', { className: 'intro', textContent: f.texte }),
      el('p', { className: 'indice', textContent: `Tu réponds en tant que ${f.membre}. Seul le staff du serveur lira tes réponses.` }), formulaire(f));
  } catch (e) {
    if (e.code === 401) return montrer(message('Connecte-toi pour répondre', 'Le staff saura ainsi qui fait la demande. Le site ne lit que ton identité Discord.',
      el('a', { className: 'btn fort grand', href: connexion(), textContent: 'Se connecter avec Discord' })));
    montrer(message('Impossible d\'ouvrir la demande', e.message, el('button', { className: 'btn', textContent: 'Réessayer', onclick: () => location.reload() })));
  }
}
ouvrir();
