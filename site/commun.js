// Partagé par les pages /demande, /rapport, /formulaires et /admin.
const $ = id => document.getElementById(id);
const cle = location.hash.slice(1); // seulement quand le site tourne sur un PC
const quelBot = new URLSearchParams(location.search).get('bot') || ''; // vide : gendarmerie
const LOGO = quelBot === 'pompiers' ? '/s/logo-pompiers.png' : '/s/logo.png';
if (quelBot) document.body.dataset.bot = quelBot;
function el(balise, props = {}, ...enfants) {
  const n = document.createElement(balise);
  for (const [k, v] of Object.entries(props)) k in n && k !== 'list' ? n[k] = v : n.setAttribute(k, v);
  n.append(...enfants.filter(e => e != null && e !== false));
  return n;
}
// À la place d'AbortSignal.timeout, inconnu des iPhone avant iOS 16.
function delai(ms) { const c = new AbortController(); setTimeout(() => c.abort(), ms); return c.signal; }
async function api(chemin, methode = 'GET', corps) {
  let r;
  try {
    r = await fetch('/api/' + chemin, { method: methode, signal: methode === 'GET' ? delai(20e3) : undefined, body: corps && JSON.stringify(corps),
      headers: { 'X-Cle': cle, 'X-Demande': '1', 'X-Bot': quelBot, 'Content-Type': 'application/json' } });
  } catch { throw Object.assign(Error('Le site ne répond plus, réessaie dans un instant'), { code: 0 }); }
  if (r.ok && r.headers.get('Content-Type').startsWith('image/')) return r.blob();
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(Error(d.erreur || 'Erreur du bot'), { code: r.status });
  return d;
}
// Bot qui redémarre, coupure ou site trop lent : la page réessaie toute seule.
const encore = e => e.code === 0 || e.code >= 500;
// Écran de chargement : un texte l'affiche avec l'orbe, sans texte il disparaît.
function charge(texte) { $('charge').hidden = !texte; if (texte) $('charge').lastElementChild.textContent = texte; }
const REDEMARRE = "Le bot redémarre, la page va s'ouvrir toute seule…";
const connexion = () => '/connexion?vers=' + encodeURIComponent(location.pathname.replace(/^\/demande?(?=\/|$)/i, '/demande') + location.search);
const quand = s => new Date(s * 1000).toLocaleString('fr-FR', { dateStyle: 'long', timeStyle: 'short' });
// Une question, avec son numéro s'il y en a un.
function champ(q, n) {
  const id = 'q-' + q.id, max = q.max || (q.type === 'long' ? 2000 : 200), la = new Date();
  const local = new Date(la - la.getTimezoneOffset() * 6e4).toISOString(); // date et heure du jour, déjà remplies
  const special = { date: { type: 'date', value: q.defaut || local.slice(0, 10) }, heure: { type: 'time', value: q.defaut || local.slice(11, 16) }, nombre: { type: 'number', value: q.defaut || '', min: 0, max, step: 1, inputMode: 'numeric' } }[q.type];
  const intitule = [(n ? n + '. ' : '') + q.titre, !q.requis && el('small', { textContent: 'Facultatif' })];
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
