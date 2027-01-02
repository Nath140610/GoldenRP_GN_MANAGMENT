// Partagé par les pages /demande et /formulaires.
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
