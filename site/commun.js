// Partagé par les pages /demande et /formulaires.
const $ = id => document.getElementById(id);
const cle = location.hash.slice(1); // seulement quand le site tourne sur un PC
const quelBot = new URLSearchParams(location.search).get('bot') || ''; // vide : gendarmerie
function el(balise, props = {}, ...enfants) {
  const n = document.createElement(balise);
  for (const [k, v] of Object.entries(props)) k in n && k !== 'list' ? n[k] = v : n.setAttribute(k, v);
  n.append(...enfants.filter(e => e != null && e !== false));
  return n;
}
async function api(chemin, methode = 'GET', corps) {
  let r;
  try {
    r = await fetch('/api/' + chemin, { method: methode, body: corps && JSON.stringify(corps),
      headers: { 'X-Cle': cle, 'X-Demande': '1', 'X-Bot': quelBot, 'Content-Type': 'application/json' } });
  } catch { throw Error('Le site ne répond plus, réessaie dans un instant'); }
  if (r.ok && r.headers.get('Content-Type').startsWith('image/')) return r.blob();
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(Error(d.erreur || 'Erreur du bot'), { code: r.status });
  return d;
}
const connexion = () => '/connexion?vers=' + encodeURIComponent(location.pathname.replace(/^\/demande?(?=\/|$)/i, '/demande') + location.search);
const quand = s => new Date(s * 1000).toLocaleString('fr-FR', { dateStyle: 'long', timeStyle: 'short' });
