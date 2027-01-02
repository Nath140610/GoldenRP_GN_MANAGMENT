"""Site de configuration.

En ligne (Render) : connexion avec Discord, et chacun ne voit que les serveurs où il a la
permission « Gérer le serveur ». Le propriétaire du bot peut aussi consulter les autres, sans
rien pouvoir y modifier. Sur un PC, sans DISCORD_CLIENT_SECRET : le site n'écoute que
sur 127.0.0.1 et demande une clé tirée au hasard à chaque lancement.
"""
import asyncio
import base64
import contextvars
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import aiohttp
import discord
from aiohttp import web
from PIL import Image

import equipes
import formulaires
import grades
import insignes
import papiers
import rendu
import services

DOSSIER = Path(__file__).parent
SITE, POLICES = DOSSIER / "site", DOSSIER / "polices"
DISCORD = "https://discord.com/api/v10"
DUREE = 7 * 24 * 3600
JOURS = 90  # profondeur des statistiques
CSP = ("default-src 'self'; img-src 'self' data: blob: https://cdn.discordapp.com; "
       "style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; "
       "form-action 'self'; frame-ancestors 'none'")
STATIQUES = {
    "rapport.js": SITE / "rapport.js", "rapport.css": SITE / "rapport.css", "carte.webp": SITE / "carte.webp",
    "carte.js": SITE / "carte.js", "carte.css": SITE / "carte.css", "suivi.js": SITE / "suivi.js",
    "admin.js": SITE / "admin.js", "demande.js": SITE / "demande.js", "formulaires.js": SITE / "formulaires.js",
    "commun.js": SITE / "commun.js", "orbe.js": SITE / "orbe.js", "pages.css": SITE / "pages.css",
    "app.js": SITE / "app.js", "style.css": SITE / "style.css", "exemple.webp": SITE / "exemple.webp",
    "logo.png": rendu.ECUSSON, "logo-pompiers.png": rendu.POMPIERS.ecusson,
    "logo-gign.png": rendu.GIGN.ecusson, "logo-police.png": rendu.POLICE.ecusson, "exemple-pompiers.webp": SITE / "exemple-pompiers.webp", "barlow-500.woff2": POLICES / "barlow-500.woff2",
    "barlow-600.woff2": POLICES / "barlow-600.woff2",
}

LOGOS = {"gendarmerie": "logo.png", "gign": "logo-gign.png", "police": "logo-police.png",
         "pompiers": "logo-pompiers.png"}

# Le bot visé par la requête en cours : chaque requête a son propre contexte.
MOTEUR = contextvars.ContextVar("moteur")
# Ce que seuls les services complets proposent.
JPEG = b"\xff\xd8"  # premiers octets d'une photo
PAPIERS = re.compile(r"/mandat(/|$)")
# Répondre à un formulaire ne demande pas de se connecter : le pseudo Discord suffit.
PUBLIC = re.compile(r"/api/demande/\d{1,21}/[a-z0-9]{1,32}|/api/rapport/\d{1,21}(/(membres|code|verifier|oublier))?")
LIMITE_TRAFIC = 5 * 10 ** 9  # envois compris chaque mois dans l'offre gratuite de Render
MAX_RAPPORTS = 3000  # les plus récents, pour la carte et le casier
ESSAIS, FENETRE = 12, 600  # envois sans connexion acceptés par adresse, sur dix minutes
# Le code reçu en message privé : sa durée, les essais permis, et combien un membre peut en recevoir par heure.
VIE_CODE, ESSAIS_CODE, CODES_HEURE = 600, 5, 5
DUREE_AGENT = 180 * 24 * 3600  # ensuite, le site reconnaît la personne sans rien demander


def en_base64(octets):
    genre = "jpeg" if octets[:2] == JPEG else "webp" if octets[8:12] == b"WEBP" else "png"
    return f"data:image/{genre};base64," + base64.b64encode(octets).decode()


def alleger(octets, large=960):
    """La même image pour une page web : cinq à dix fois moins lourde que celle envoyée dans Discord."""
    with Image.open(io.BytesIO(octets)) as im:
        im = im.convert("RGB")
        if im.width > large:
            im = im.resize((large, round(im.height * large / im.width)), Image.LANCZOS)
        sortie = io.BytesIO()
        im.save(sortie, "WEBP", quality=78, method=2)
        return sortie.getvalue()


def envoye():
    """Octets envoyés sur Internet depuis le démarrage de la machine. None hors de Linux."""
    try:
        lignes = Path("/proc/net/dev").read_text().splitlines()[2:]
        return sum(int(l.split(":")[1].split()[8]) for l in lignes if l.split(":")[0].strip() != "lo")
    except (OSError, ValueError, IndexError):
        return None


class Site:
    """Un seul site pour tous les bots.

    `principal` est le bot de gendarmerie, qui sert aussi à se connecter. `moteur` est celui que
    la page a choisi : guilds, get_guild, base, programmer, publier, planches, etc."""

    def __init__(self, moteur):
        self.moteurs = {}
        self.soucis = {}  # pourquoi un bot ne démarre pas, montré au propriétaire
        self.brancher(moteur)
        self.secret = os.environ.get("DISCORD_CLIENT_SECRET", "").strip()
        self.en_ligne = bool(self.secret)
        self.port = int(os.environ.get("PORT") or 8420)
        self.cle = secrets.token_urlsafe(24)
        self.url = (os.environ.get("URL_SITE") or os.environ.get("RENDER_EXTERNAL_URL")
                    or f"http://localhost:{self.port}").rstrip("/")
        self.signature = hashlib.sha256(b"session:" + self.secret.encode()).digest()
        self.dessins = asyncio.Semaphore(2)
        self.fixe = {}
        self.octets = envoye()  # déjà comptés
        self.compteur = None
        self.envois = {}  # envois récents sans connexion, par adresse
        self.codes_mp = {}  # ticket du navigateur -> code envoyé en message privé
        self.demandes_code = {}  # membre -> heures des codes reçus
        self.visites = set()  # visites en cours d'enregistrement

    def brancher(self, bot):
        bot.site = self
        self.moteurs[bot.service.code] = bot
        return bot

    @property
    def principal(self):
        return self.moteurs["gendarmerie"]

    @property
    def moteur(self):
        return MOTEUR.get(None) or self.principal

    @staticmethod
    def suffixe(service, **options):
        """La fin d'une adresse : le bot visé, sauf pour la gendarmerie qui est celui par défaut."""
        if service is not services.GENDARMERIE:
            options = {"bot": service.code, **options}
        return "?" + urlencode(options) if options else ""

    def adresse_de(self, service):
        if service is services.GENDARMERIE:
            return self.adresse
        base, diese, cle = self.adresse.partition("#")
        return f"{base.rstrip('/')}/?bot={service.code}{diese}{cle}"

    @property
    def adresse(self):
        # Après le #, la clé reste dans le navigateur et n'apparaît dans aucun journal.
        return self.url if self.en_ligne else f"http://127.0.0.1:{self.port}/#{self.cle}"

    async def demarrer(self):
        app = web.Application(middlewares=[self.garde], client_max_size=6 * 1024 * 1024)
        app.add_routes([
            web.get("/", self.accueil), web.get("/sante", self.sante),
            web.get("/admin", self.page_admin),
            web.get("/api/admin", self.statistiques),
            web.post("/api/admin/{id}", self.administrer),
            web.get("/formulaires", self.page_staff),
            *(web.get(c, self.page_demande) for c in (
                "/demande", "/demande/{id}/{f}", "/demand", "/DEMANDE", "/DEMAND")),
            web.get("/rapport/{id}", self.page_rapport),
            web.get("/api/rapport/{id}", self.voir_rapport),
            web.post("/api/rapport/{id}", self.deposer_rapport),
            web.get("/api/rapport/{id}/membres", self.membres_rapport),
            web.post("/api/rapport/{id}/code", self.demander_code),
            web.post("/api/rapport/{id}/verifier", self.verifier_code),
            web.post("/api/rapport/{id}/oublier", self.oublier_agent),
            web.put("/api/serveurs/{id}/rapport", self.regler_rapport),
            web.get("/api/serveurs/{id}/rapports", self.lister_rapports),
            web.get("/api/serveurs/{id}/rapports/{m}", self.ouvrir_rapport),
            web.delete("/api/serveurs/{id}/rapport", self.retirer_rapport),
            web.put("/api/serveurs/{id}/groupe", self.regler_groupe),
            web.delete("/api/serveurs/{id}/groupe", self.retirer_groupe),
            web.post("/api/serveurs/{id}/mandat", self.envoyer_mandat),
            web.post("/api/serveurs/{id}/mandat/apercu", self.apercu_mandat),
            web.get("/api/demande", self.mes_formulaires),
            web.get("/api/demande/{id}/{f}", self.voir_formulaire),
            web.post("/api/demande/{id}/{f}", self.deposer),
            web.get("/api/serveurs", self.mes_serveurs),
            web.get("/api/serveurs/{id}/formulaires", self.lister_formulaires),
            web.put("/api/serveurs/{id}/formulaires/{f}", self.enregistrer_formulaire),
            web.delete("/api/serveurs/{id}/formulaires/{f}", self.supprimer_formulaire),
            web.post("/api/serveurs/{id}/formulaires/{f}/publier", self.publier_formulaire),
            web.get("/api/serveurs/{id}/demandes", self.lister_demandes),
            web.post("/api/serveurs/{id}/demandes/{d}", self.trancher),
            web.get("/s/{fichier}", self.statique),
            web.get("/connexion", self.connexion), web.get("/retour", self.retour),
            web.post("/api/deconnexion", self.deconnexion),
            web.get("/api/etat", self.etat), web.get("/api/bots", self.lister_bots),
            web.post("/api/insigne", self.essai_insigne),
            web.put("/api/serveurs/{id}", self.enregistrer),
            web.put("/api/serveurs/{id}/insignes", self.enregistrer_persos),
            web.get("/api/serveurs/{id}/ordre", self.voir_ordre),
            web.post("/api/serveurs/{id}/ordre", self.changer_ordre),
            web.put("/api/serveurs/{id}/annonces", self.enregistrer_annonces),
            web.post("/api/serveurs/{id}/publier", self.publier),
            web.get("/api/serveurs/{id}/apercu", self.apercu),
        ])
        self.compteur = asyncio.create_task(self.suivre_trafic())
        self.lanceur = web.AppRunner(app, access_log=None)
        await self.lanceur.setup()
        hote = "0.0.0.0" if self.en_ligne else "127.0.0.1"
        try:
            await web.TCPSite(self.lanceur, hote, self.port).start()
        except OSError:
            if self.en_ligne:
                raise
            site = web.TCPSite(self.lanceur, hote, 0)  # port déjà pris sur ce PC
            await site.start()
            self.port = site._server.sockets[0].getsockname()[1]

    async def compter(self):
        """Ajoute au total du mois ce qui est parti depuis le dernier passage."""
        n = envoye()
        if n is None or self.octets is None or n <= self.octets:
            return
        avant, self.octets = self.octets, n
        try:
            await self.principal.base.ajouter_trafic(n - avant)
        except Exception as e:
            self.octets = avant  # repris au prochain passage
            print(f"Consommation non enregistrée : {type(e).__name__} {e}")

    async def suivre_trafic(self):
        while True:
            await asyncio.sleep(300)
            await self.compter()

    async def arreter(self):
        if self.compteur:
            self.compteur.cancel()
            await self.compter()
        await self.lanceur.cleanup()
        if self.visites:
            await asyncio.wait(self.visites, timeout=5)

    # ------------------------------------------------------------ accès

    @web.middleware
    async def garde(self, request, handler):
        if not self.en_ligne and request.host != f"127.0.0.1:{self.port}":
            raise web.HTTPForbidden()
        MOTEUR.set(self.moteurs.get(request.headers.get("X-Bot", "")) or self.principal)
        if request.path.startswith("/api/"):
            request["uid"] = self.identite(request)
            if request["uid"] is None and not PUBLIC.fullmatch(request.path):
                return web.json_response({"erreur": "Reconnecte-toi"}, status=401)
            # Un autre site ne peut pas ajouter cet en-tête : cela bloque les requêtes forgées.
            if request.method != "GET" and request.headers.get("X-Demande") != "1":
                raise web.HTTPForbidden()
        try:
            if PAPIERS.search(request.path) and not self.moteur.service.complet:
                raise ValueError("Ce bot ne gère pas les mandats")
            reponse = await handler(request)
        except ValueError as e:
            reponse = web.json_response({"erreur": str(e)}, status=400)
        if request.path == "/api/etat" or request.path.startswith("/api/serveurs"):
            # Sans attendre la base : si elle est lente, la page s'affiche quand même.
            tache = asyncio.create_task(self.noter_visite(request["uid"]))
            self.visites.add(tache)
            tache.add_done_callback(self.visites.discard)
        reponse.headers.setdefault("Cache-Control", "no-store")
        reponse.headers["Content-Security-Policy"] = CSP
        reponse.headers["X-Content-Type-Options"] = "nosniff"
        reponse.headers["Referrer-Policy"] = "no-referrer"
        if self.url.startswith("https://"):
            reponse.headers["Strict-Transport-Security"] = "max-age=31536000"
        return reponse

    async def noter_visite(self, uid):
        """Seulement pour ceux qui gèrent un serveur, pas pour un membre qui remplit un formulaire."""
        if not uid or not any(self.autorise(g, uid) for b in self.moteurs.values() for g in b.guilds):
            return
        try:
            await self.principal.base.visiter(uid)
        except Exception as e:  # une panne de statistiques ne doit pas bloquer le site
            print(f"Visite non enregistrée : {type(e).__name__} {e}")

    def signer(self, contenu):
        corps = base64.urlsafe_b64encode(json.dumps(contenu).encode()).decode()
        return corps + "." + hmac.new(self.signature, corps.encode(), "sha256").hexdigest()

    def lire(self, jeton):
        corps, _, marque = (jeton or "").partition(".")
        attendu = hmac.new(self.signature, corps.encode(), "sha256").hexdigest()
        if not hmac.compare_digest(marque.encode(), attendu.encode()):
            return None
        contenu = json.loads(base64.urlsafe_b64decode(corps))
        return contenu if contenu["fin"] > time.time() else None

    def identite(self, requete):
        """0 pour le propriétaire du PC en mode local, l'identifiant Discord en ligne, sinon None."""
        if not self.en_ligne:
            juste = hmac.compare_digest(requete.headers.get("X-Cle", "").encode(), self.cle.encode())
            return 0 if juste else None
        session = self.lire(requete.cookies.get("session"))
        return int(session["uid"]) if session and session.get("uid") else None

    def autorise(self, guild, uid):
        if uid == 0 and not self.en_ligne:
            return True
        membre = guild.get_member(uid)
        return bool(membre and membre.guild_permissions.manage_guild)

    def proprietaire(self, uid):
        """Le compte Discord qui possède l'application du bot, tel que Discord l'indique."""
        app = self.principal.application
        if not self.en_ligne or not app:
            return False
        return uid == (app.team.owner_id if app.team else app.owner.id)

    def admin(self, uid):
        return self.proprietaire(uid) or (uid == 0 and not self.en_ligne)

    def cookie(self, reponse, nom, valeur, duree):
        reponse.set_cookie(nom, valeur, max_age=duree, httponly=True, samesite="Lax",
                           secure=self.url.startswith("https://"), path="/")

    async def connexion(self, requete):
        if not self.en_ligne:
            raise web.HTTPFound("/")
        etat = secrets.token_urlsafe(24)
        reponse = web.HTTPFound("https://discord.com/oauth2/authorize?" + urlencode({
            "client_id": self.principal.application_id, "response_type": "code", "scope": "identify",
            "redirect_uri": self.url + "/retour", "state": etat, "prompt": "none"}))
        # Après la connexion, on revient à la page demandée, si c'est bien une des nôtres.
        vers = requete.query.get("vers", "")
        if not re.fullmatch(r"/\?bot=[a-z]{1,20}|/demande(/\d{1,21}/[a-z0-9]{1,32})?(\?bot=[a-z]{1,20})?|"
                            r"/rapport/\d{1,21}(\?bot=[a-z]{1,20})?|/admin|"
                            r"/formulaires(\?(bot=[a-z]{1,20})?&?(serveur=\d{1,21})?)?", vers):
            vers = "/"
        self.cookie(reponse, "etat", self.signer({"etat": etat, "vers": vers, "fin": time.time() + 600}), 600)
        return reponse

    async def retour(self, requete):
        if not self.en_ligne:
            raise web.HTTPFound("/")
        attendu = self.lire(requete.cookies.get("etat"))
        if not attendu or not hmac.compare_digest(attendu.get("etat", "").encode(),
                                                  requete.query.get("state", "").encode()):
            raise web.HTTPFound("/#erreur")
        code = requete.query.get("code")
        if not code:
            raise web.HTTPFound("/#erreur")
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
                async with s.post(DISCORD + "/oauth2/token", data={
                        "grant_type": "authorization_code", "code": code,
                        "redirect_uri": self.url + "/retour"},
                        auth=aiohttp.BasicAuth(str(self.principal.application_id), self.secret)) as r:
                    r.raise_for_status()
                    acces = (await r.json())["access_token"]
                async with s.get(DISCORD + "/users/@me",
                                 headers={"Authorization": f"Bearer {acces}"}) as r:
                    r.raise_for_status()
                    uid = (await r.json())["id"]
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError) as e:
            print(f"Connexion Discord refusée : {type(e).__name__} {getattr(e, 'status', '')}")
            raise web.HTTPFound("/#erreur")
        reponse = web.HTTPFound(attendu.get("vers", "/"))
        self.cookie(reponse, "session", self.signer({"uid": uid, "fin": time.time() + DUREE}), DUREE)
        reponse.del_cookie("etat", path="/")
        return reponse

    async def deconnexion(self, _):
        reponse = web.json_response({})
        reponse.del_cookie("session", path="/")
        return reponse

    # ------------------------------------------------------------ pages

    async def sante(self, _):
        return web.json_response({"bot": self.principal.is_ready(), **{
            c: b.is_ready() for c, b in self.moteurs.items() if b is not self.principal}})

    async def accueil(self, requete):
        connecte = not self.en_ligne or self.identite(requete) is not None
        if not connecte and requete.query.get("bot") == "pompiers":
            page = (SITE / "connexion.html").read_text(encoding="utf-8")
            for avant, apres in (('href="/connexion"', 'href="/connexion?vers=/%3Fbot%3Dpompiers"'),
                                 ('class="connexion"', 'class="connexion pompiers"'), ('alt="GN"', 'alt="SP"'),
                                 ("/s/logo.png", "/s/logo-pompiers.png"), ("/s/exemple.webp", "/s/exemple-pompiers.webp"),
                                 ("Effectifs de gendarmerie", "Effectifs de pompiers"),
                                 ("de ta gendarmerie", "de ta caserne")):
                page = page.replace(avant, apres)
            return web.Response(text=page, content_type="text/html")
        return web.FileResponse(SITE / ("index.html" if connecte else "connexion.html"))

    async def page_staff(self, requete):
        return web.FileResponse(SITE / "formulaires.html")

    async def page_admin(self, requete):
        if self.en_ligne:
            uid = self.identite(requete)
            if uid is None:
                raise web.HTTPFound("/connexion?vers=/admin")
            if not self.admin(uid):
                raise web.HTTPNotFound()
        return web.FileResponse(SITE / "admin.html")

    async def page_demande(self, requete):
        return web.FileResponse(SITE / "demande.html")

    async def page_rapport(self, requete):
        return web.FileResponse(SITE / "rapport.html")

    async def statique(self, requete):
        fichier = STATIQUES.get(requete.match_info["fichier"])
        if not fichier:
            raise web.HTTPNotFound()
        duree = "public, max-age=604800" if fichier.suffix in (".woff2", ".webp", ".png") else "no-cache"
        return web.FileResponse(fichier, headers={"Cache-Control": duree})

    # ------------------------------------------------------------ API

    def serveur(self, requete, lecture=False):
        ident = requete.match_info["id"]
        guild = self.moteur.get_guild(int(ident)) if ident.isdigit() else None
        permis = guild and (self.autorise(guild, requete["uid"])
                            or lecture and self.proprietaire(requete["uid"]))
        if not permis:
            raise ValueError("Serveur introuvable, ou tu n'as pas le droit de le gérer")
        if requete.method != "GET" and self.moteur.en_pause(guild):
            raise ValueError("Le bot est en pause sur ce serveur")
        return guild

    async def corps(self, requete):
        try:
            donnees = await requete.json()
        except ValueError:
            raise ValueError("Format inattendu")
        if not isinstance(donnees, dict):
            raise ValueError("Format inattendu")
        return donnees

    def bibliotheque(self):
        """Tout ce qui ne change pas : insignes fournis et vignettes des emblèmes."""
        s = self.moteur.service
        if s.code not in self.fixe:
            self.fixe[s.code] = {
                "vignettes": {c: {"nom": n, "famille": f, "modele": m, "image": insignes.en_png(m)}
                              for c, (n, f, m) in insignes.COLLECTIONS[s.code][0].items()},
                "formes": insignes.FORMES, "galons": insignes.GALONS,
                "emblemes": {c: {"nom": n, "image": insignes.en_png(insignes.modele(embleme=c), 96)}
                             for c, n in insignes.EMBLEMES.items()},
                "embleme": s.embleme, "defaut": s.defaut, "exemple": s.exemple}
        return self.fixe[s.code]

    def codes(self, c):
        service = self.moteur.service.code
        connus = {"p:" + p["id"] for p in c.get("persos", [])}
        res = {}
        for e in c.get("equipes", []):
            code = e["insigne"]
            valable = code in insignes.COLLECTIONS[service][0] or code in connus
            res[e["id"]] = code if valable else insignes.deduire(e["nom"], service)
        return res

    @staticmethod
    def persos(c):
        return [{**p, "image": insignes.en_png(p["modele"])} for p in c.get("persos", [])]

    def bots(self, uid):
        """Les bots qu'on peut ajouter, et les serveurs de cette personne où chacun est déjà."""
        res, admin = [], self.admin(uid)
        for s in services.SERVICES.values():
            b = self.moteurs.get(s.code)
            pret = bool(b and b.is_ready())
            if not pret and not admin:  # un bot pas encore allumé ne regarde que son propriétaire
                continue
            souci = None if pret else self.soucis.get(s.code) or (
                "Le bot démarre" if b else f"Il manque {s.variable} dans Render")
            res.append({
                "code": s.code, "nom": s.nom, "logo": "/s/" + s.logo, "complet": s.complet, "pret": pret,
                "souci": souci, "invitation": b.invitation if pret else None,
                "serveurs": [{"id": str(g.id), "nom": g.name}
                             for g in sorted(b.guilds, key=lambda g: g.name.lower())
                             if self.autorise(g, uid) and not b.ban(g.id)] if pret else []})
        return res

    async def lister_bots(self, requete):
        return web.json_response({"bots": self.bots(requete["uid"])})

    async def etat(self, requete):
        souci = self.soucis.get(self.moteur.service.code)
        if souci and not self.moteur.is_ready():
            raise ValueError(souci if self.admin(requete["uid"]) else "Ce bot est arrêté pour le moment")
        if not self.moteur.is_ready():
            return web.json_response({"erreur": "Le bot démarre"}, status=503)
        serveurs, proprio = [], self.proprietaire(requete["uid"])
        for g in sorted(self.moteur.guilds, key=lambda g: g.name.lower()):
            lecture = not self.autorise(g, requete["uid"])
            if self.moteur.ban(g.id):  # le bot est en train d'en partir
                continue
            if lecture and not proprio:
                continue
            c = self.moteur.base.conf(g.id)
            places = {m for e in c.get("equipes", []) for m in e["membres"]}
            serveurs.append({
                "id": str(g.id), "nom": g.name, "lecture": lecture,
                "pause": self.moteur.en_pause(g),
                # Proposé une seule fois : dès que le gérant a répondu, on ne redemande plus.
                "ordre": not c.get("ordre_vu") and grades.a_ranger(c.get("equipes", []), self.moteur.service.code),
                "modif": self.derniere(g, c) if proprio else None,
                "icone": g.icon.replace(size=128, static_format="png").url if g.icon else None,
                "titre": c.get("titre", ""),
                "salon": str(c["salon"]) if c.get("message") else None,
                "annonces": str(c["annonces"]) if g.get_channel(c.get("annonces") or 0) else None,
                "salons": [{"id": str(s.id), "nom": s.name} for s in g.text_channels
                           if not lecture and s.permissions_for(g.me).send_messages
                           and s.permissions_for(g.me).attach_files],
                "membres": [{"id": str(m.id), "nom": m.display_name, "pseudo": m.name,
                             "avatar": m.display_avatar.replace(size=64).url}
                            for m in sorted(g.members, key=lambda m: m.display_name.lower())
                            # En lecture seule, on n'envoie que les membres déjà placés.
                            if not m.bot and (not lecture or str(m.id) in places)],
                "equipes": c.get("equipes", []), "codes": self.codes(c), "persos": self.persos(c)})
        bannis = [{"nom": c["ban"]["nom"], "raison": c["ban"]["raison"], "le": c["ban"]["le"]}
                  for c in self.moteur.base.donnees.values()
                  if c.get("ban") and str(requete["uid"]) in c["ban"]["gerants"]]
        fixe = await asyncio.to_thread(self.bibliotheque)
        return web.json_response({"serveurs": serveurs, "bannis": bannis, "max": equipes.MAX_EQUIPES,
                                  "admin": self.admin(requete["uid"]),
                                  "bot": self.moteur.service.code, "bots": self.bots(requete["uid"]),
                                  "en_ligne": self.en_ligne, "invitation": self.moteur.invitation,
                                  **fixe})

    @staticmethod
    def signe(c, uid):
        if uid:
            c["modif"] = {"par": str(uid), "le": int(time.time())}

    @staticmethod
    def derniere(guild, c):
        if not c.get("modif"):
            return None
        membre = guild.get_member(int(c["modif"]["par"]))
        return {"le": c["modif"]["le"], "par": membre.display_name if membre else None}

    async def enregistrer(self, requete):
        guild, corps = self.serveur(requete), await self.corps(requete)
        liste = equipes.valider(corps.get("equipes"), self.moteur.service.code)
        c = self.moteur.base.conf(guild.id)
        c["equipes"] = liste
        c["titre"] = " ".join(str(corps.get("titre") or "").split())[:60]
        self.signe(c, requete["uid"])
        await self.moteur.base.sauver(guild.id)
        self.moteur.programmer(guild)
        self.moteur.surveiller(guild)
        return web.json_response({"codes": self.codes(c)})

    async def voir_ordre(self, requete):
        """L'ordre proposé, du grade le plus fort au moins fort. Rien n'est modifié."""
        guild = self.serveur(requete, lecture=True)
        c = self.moteur.base.conf(guild.id)
        liste, service = c.get("equipes", []), self.moteur.service.code
        avant = {e["id"]: i for i, (e, _) in enumerate(equipes.ranger(liste), 1)}
        return web.json_response({
            "a_ranger": grades.a_ranger(liste, service), "copie": bool(c.get("ordre_avant")),
            "equipes": [{"id": e["id"], "nom": e["nom"], "niveau": p, "avant": avant[e["id"]],
                         "connu": grades.rang(e["nom"], service) is not None}
                        for e, p in equipes.ranger(grades.ordonner(liste, service))]})

    async def changer_ordre(self, requete):
        guild, choix = self.serveur(requete), (await self.corps(requete)).get("choix")
        c = self.moteur.base.conf(guild.id)
        liste = c.get("equipes", [])
        if choix == "ranger":
            c["ordre_avant"] = grades.ids(liste)  # le double, pour pouvoir revenir en arrière
            c["equipes"] = grades.ordonner(liste, self.moteur.service.code)
        elif choix == "revenir":
            if not c.get("ordre_avant"):
                raise ValueError("Aucun ordre d'avant à remettre")
            c["equipes"] = grades.revenir(liste, c.pop("ordre_avant"))
        elif choix != "garder":
            raise ValueError("Format inattendu")
        c["ordre_vu"] = True
        if choix != "garder":
            self.signe(c, requete["uid"])
        await self.moteur.base.sauver(guild.id)
        if choix != "garder":
            self.moteur.programmer(guild)
            self.moteur.surveiller(guild)
        return web.json_response({"equipes": c.get("equipes", [])})

    async def enregistrer_persos(self, requete):
        guild, corps = self.serveur(requete), await self.corps(requete)
        liste = await asyncio.to_thread(equipes.valider_persos, corps.get("persos"))
        c = self.moteur.base.conf(guild.id)
        c["persos"] = liste
        self.signe(c, requete["uid"])
        await self.moteur.base.sauver(guild.id)
        self.moteur.programmer(guild)
        return web.json_response({"persos": await asyncio.to_thread(self.persos, c),
                                  "codes": self.codes(c)})

    async def enregistrer_annonces(self, requete):
        """Active les annonces de promotion dans un salon, ou les coupe si `salon` est vide."""
        guild, corps = self.serveur(requete), await self.corps(requete)
        c, choix = self.moteur.base.conf(guild.id), str(corps.get("salon") or "")
        if choix:
            salon = self.salon(guild, choix)
            droits = salon.permissions_for(guild.me)
            if not (droits.view_channel and droits.send_messages and droits.attach_files):
                raise ValueError("Le bot n'a pas le droit d'écrire dans ce salon")
            if not c.get("annonces"):  # on part des équipes actuelles, sans annoncer le passé
                c["vus"] = equipes.photo(c.get("equipes", []))
            c["annonces"] = salon.id
        else:
            c.pop("annonces", None)
            c.pop("vus", None)
        self.signe(c, requete["uid"])
        await self.moteur.base.sauver(guild.id)
        self.moteur.surveiller(guild)
        return web.json_response({"annonces": choix or None})

    @staticmethod
    def salon(guild, ident):
        salon = guild.get_channel(int(ident)) if ident.isdigit() else None
        if not isinstance(salon, discord.TextChannel):
            raise ValueError("Choisis un salon")
        return salon

    # ------------------------------------------------------------ formulaires, côté membre

    @staticmethod
    def icone(guild):
        return guild.icon.replace(size=128, static_format="png").url if guild.icon else None

    def formulaire(self, requete, guild):
        for f in self.moteur.base.conf(guild.id).get("formulaires", []):
            if f["id"] == requete.match_info["f"]:
                return f
        raise ValueError("Ce formulaire n'existe plus")

    def visiteur(self, requete):
        """Le serveur, et le membre s'il est connecté. Sans connexion, le membre vaut None."""
        if not self.moteur.is_ready():
            raise ValueError("Le bot démarre, réessaie dans quelques secondes")
        guild = self.moteur.get_guild(int(requete.match_info["id"]))
        if not guild:
            raise ValueError("Ce formulaire n'existe plus")
        return guild, guild.get_member(requete["uid"]) if requete["uid"] else None

    def freiner(self, requete, genre="envoi", essais=ESSAIS):
        """Sans connexion, limite les envois d'une même adresse. Cloudflare, devant Render, la donne."""
        h, t = requete.headers, time.time()
        qui = h.get("CF-Connecting-IP") or h.get("X-Forwarded-For", "").split(",")[0] or requete.remote
        qui = genre, qui
        self.envois = {k: v for k, v in self.envois.items() if t - v[-1] < FENETRE}
        recents = [x for x in self.envois.get(qui, []) if t - x < FENETRE]
        if len(recents) >= essais:
            raise ValueError("Trop d'essais, réessaie dans dix minutes")
        self.envois[qui] = [*recents, t]

    async def mes_formulaires(self, requete):
        res = []
        for b in self.moteurs.values():
            for g in b.guilds if b.is_ready() else ():
                if not g.get_member(requete["uid"]) or b.en_pause(g):
                    continue
                c = b.base.conf(g.id)
                groupe = c.get("groupe", {}).get("formulaires", [])
                res += [{"serveur": g.name, "icone": self.icone(g), "titre": f["titre"],
                         "lien": f"/demande/{g.id}/{f['id']}{self.suffixe(b.service)}"}
                        for f in c.get("formulaires", [])
                        if f["ouvert"] and (f.get("message") or f["id"] in groupe)]
                if c.get("rapport", {}).get("message"):
                    res.append({"serveur": g.name, "icone": self.icone(g), "titre": c["rapport"]["titre"],
                                "lien": f"/rapport/{g.id}{self.suffixe(b.service)}"})
        return web.json_response({"formulaires": res})

    async def voir_formulaire(self, requete):
        guild, membre = self.visiteur(requete)
        f = self.formulaire(requete, guild)
        # Une réponse du staff n'est montrée qu'à la personne connectée, jamais sur un simple pseudo.
        d = membre and await self.moteur.base.derniere(guild.id, f["id"], membre.id)
        ouvert = f["ouvert"] and not self.moteur.en_pause(guild)
        service = self.moteur.service
        style = formulaires.style(f, service.code)
        return web.json_response({
            "serveur": guild.name, "style": style,
            "icone": (self.icone(guild) or "/s/" + service.logo) if style == service.code
            else "/s/" + LOGOS[style],
            "membre": membre.display_name if membre else None, "titre": f["titre"], "texte": f["texte"],
            "ouvert": ouvert, "surveiller": f.get("surveiller", True), "questions": f["questions"] if ouvert else [],
            "derniere": d and {k: d.get(k) for k in ("statut", "motif", "cree")}})

    async def deposer(self, requete):
        guild, membre = self.visiteur(requete)
        f = self.formulaire(requete, guild)
        if not f["ouvert"] or self.moteur.en_pause(guild):
            raise ValueError("Les demandes sont fermées pour le moment")
        corps, connecte = await self.corps(requete), membre is not None
        reponses = formulaires.repondre(f, corps.get("reponses"))
        if not connecte:
            self.freiner(requete)
            membre = formulaires.chercher_membre(guild.members, corps.get("pseudo"))
        d = await self.moteur.base.derniere(guild.id, f["id"], membre.id)
        if d and d["statut"] != "attente" and time.time() - d["cree"] < 600:
            raise ValueError("Attends dix minutes entre deux demandes")
        sorties = formulaires.sorties(corps.get("sorties")) if f.get("surveiller", True) else None
        await self.moteur.base.deposer(guild.id, f["id"], membre.id, {
            "titre": f["titre"], "nom": membre.display_name, "reponses": reponses,
            "connecte": connecte,
            "sorties": sorties})
        await self.moteur.signaler_demande(guild, f, membre, formulaires.suspect(sorties))
        return web.json_response({})

    # ------------------------------------------------------------ rapports et mandats

    def agent(self, requete):
        """Le serveur, et qui remplit le rapport : reconnu par son code, ou à défaut par sa connexion.
        Cette preuve ne sert qu'aux rapports, elle n'ouvre jamais les pages du staff."""
        guild, membre = self.visiteur(requete)
        jeton = self.lire(requete.cookies.get("agent")) or {}
        return guild, jeton.get("agent") and guild.get_member(int(jeton["agent"])) or membre

    def rapport_permis(self, guild):
        if not self.moteur.rapport_ouvert(guild):
            raise ValueError("Les rapports sont fermés pour le moment")

    async def voir_rapport(self, requete):
        guild, membre = self.agent(requete)
        ouvert, service = bool(self.moteur.rapport_ouvert(guild)), self.moteur.service
        defauts = {}
        if ouvert and membre:
            defauts = {"matricule": await self.moteur.matricule(guild, membre) or "",
                       **self.moteur.brouillons.get((guild.id, membre.id), {})}
        return web.json_response({
            "serveur": guild.name, "icone": self.icone(guild) or "/s/" + service.logo, "style": service.code,
            "ouvert": ouvert, "membre": membre and self.portrait(membre), "defauts": defauts,
            "questions": papiers.RAPPORTS[service.code] if ouvert else [],
            "carte": {"colonnes": papiers.COLONNES, "rangees": papiers.RANGEES}})

    @staticmethod
    def portrait(m):
        return {"id": str(m.id), "nom": m.display_name, "avatar": m.display_avatar.replace(size=64).url}

    async def membres_rapport(self, requete):
        """La liste où chacun se choisit. Seulement quand les rapports sont ouverts, sans les noms d'utilisateur."""
        guild, _ = self.visiteur(requete)
        self.rapport_permis(guild)
        self.freiner(requete, "membres", 60)
        return web.json_response({"membres": [self.portrait(m) for m in sorted(
            guild.members, key=lambda m: m.display_name.casefold()) if not m.bot]})

    async def demander_code(self, requete):
        guild, _ = self.visiteur(requete)
        self.rapport_permis(guild)
        ident, t = str((await self.corps(requete)).get("membre") or ""), time.time()
        membre = guild.get_member(int(ident)) if re.fullmatch(r"[0-9]{1,21}", ident) else None
        if not membre or membre.bot:
            raise ValueError("Cette personne n'est plus sur le serveur")
        self.freiner(requete, "code")
        # Personne ne doit pouvoir inonder quelqu'un de messages en cliquant sur son nom.
        self.demandes_code = {k: v for k, v in self.demandes_code.items() if t - v[-1] < 3600}
        recents = [x for x in self.demandes_code.get(membre.id, []) if t - x < 3600]
        if recents and t - recents[-1] < 45:
            raise ValueError("Un code vient de partir, regarde tes messages privés")
        if len(recents) >= CODES_HEURE:
            raise ValueError("Trop de codes demandés pour cette personne, réessaie dans une heure")
        self.demandes_code[membre.id] = [*recents, t]
        code, ticket = f"{secrets.randbelow(10 ** 6):06d}", secrets.token_urlsafe(24)
        try:
            await self.moteur.envoyer_code(guild, membre, code)
        except ValueError:
            self.demandes_code[membre.id] = recents or [0]  # rien n'est parti : on peut réessayer
            raise
        self.codes_mp = {k: v for k, v in self.codes_mp.items() if v["fin"] > t}
        self.codes_mp[ticket] = {"qui": membre.id, "serveur": guild.id, "code": code, "fin": t + VIE_CODE, "essais": 0}
        return web.json_response({"ticket": ticket})

    async def verifier_code(self, requete):
        guild, _ = self.visiteur(requete)
        corps = await self.corps(requete)
        ticket, code = str(corps.get("ticket") or ""), re.sub(r"\s", "", str(corps.get("code") or ""))
        attendu = self.codes_mp.get(ticket)
        if not attendu or attendu["fin"] < time.time() or attendu["serveur"] != guild.id:
            raise ValueError("Ce code n'est plus valable, demandes-en un autre")
        attendu["essais"] += 1
        if not hmac.compare_digest(code.encode(), attendu["code"].encode()):
            if attendu["essais"] >= ESSAIS_CODE:
                del self.codes_mp[ticket]
                raise ValueError("Trop d'essais, demande un autre code")
            raise ValueError("Ce n'est pas le bon code")
        del self.codes_mp[ticket]
        membre = guild.get_member(attendu["qui"])
        if not membre:
            raise ValueError("Cette personne n'est plus sur le serveur")
        reponse = web.json_response({})
        self.cookie(reponse, "agent", self.signer({"agent": str(membre.id), "fin": time.time() + DUREE_AGENT}),
                    DUREE_AGENT)
        return reponse

    async def oublier_agent(self, _):
        reponse = web.json_response({})
        reponse.del_cookie("agent", path="/")
        return reponse

    async def deposer_rapport(self, requete):
        guild, membre = self.agent(requete)
        if not membre:
            return web.json_response({"erreur": "Dis d'abord qui tu es"}, status=401)
        image, _, prive = await self.moteur.deposer_rapport(
            guild, membre, (await self.corps(requete)).get("reponses"))
        return web.json_response({"image": en_base64(await asyncio.to_thread(alleger, image)), "prive": prive})

    def salon_ouvert(self, guild, ident):
        salon = self.salon(guild, str(ident or ""))
        if not self.peut_ecrire(guild, salon):
            raise ValueError(f"Le bot n'a pas le droit d'écrire dans #{salon.name}")
        return salon

    async def regler_rapport(self, requete):
        """Choisit où arrivent les rapports et poste le bouton, ou le déplace."""
        guild, corps = self.serveur(requete), await self.corps(requete)
        bouton, arrivee = (self.salon_ouvert(guild, corps.get(k)) for k in ("salon", "arrivee"))
        if not self.en_ligne:
            raise ValueError("Le bouton ne marche qu'avec le site en ligne")
        c = self.moteur.base.conf(guild.id)
        r = {"id": "rapport", "titre": "Rapport d'intervention", "texte": "", "ouvert": True,
             **c.get("rapport", {}), "arrivee": arrivee.id}
        await self.envoyer_formulaire(guild, r, bouton)
        c["rapport"] = r
        self.signe(c, requete["uid"])
        await self.moteur.base.sauver(guild.id)
        return web.json_response(self.reglage_rapport(c))

    async def retirer_rapport(self, requete):
        guild = self.serveur(requete)
        c = self.moteur.base.conf(guild.id)
        r = c.pop("rapport", None)
        if r:
            self.signe(c, requete["uid"])
            await self.moteur.base.sauver(guild.id)
            await self.moteur.retirer_formulaire(guild, r)
        return web.json_response({})

    @staticmethod
    def reglage_rapport(c):
        r = c.get("rapport")
        return r and {"salon": str(r["salon"]), "arrivee": str(r["arrivee"])}

    async def apercu_mandat(self, requete):
        guild = self.serveur(requete)
        m = papiers.valider_mandat(await self.corps(requete), brouillon=True)
        icone = await self.moteur.image(guild.icon)
        async with self.dessins:
            image = await asyncio.to_thread(papiers.mandat, m, self.moteur.numero(guild, "mandat"),
                                            guild.name, icone, .5)
        return web.Response(body=await asyncio.to_thread(alleger, image.getvalue()), content_type="image/webp")

    async def envoyer_mandat(self, requete):
        guild, corps = self.serveur(requete), await self.corps(requete)
        m, salon = papiers.valider_mandat(corps), self.salon_ouvert(guild, corps.get("salon"))
        try:
            async with self.dessins:
                await self.moteur.envoyer_mandat(guild, salon, m)
        except discord.HTTPException as e:
            raise ValueError(f"Discord a refusé l'envoi : {e.text or e.status}")
        return web.json_response({"salon": salon.name})

    # ------------------------------------------------------------ plusieurs formulaires, un message

    async def regler_groupe(self, requete):
        guild, corps = self.serveur(requete), await self.corps(requete)
        c, salon = self.moteur.base.conf(guild.id), self.salon_ouvert(guild, corps.get("salon"))
        if not self.en_ligne:
            raise ValueError("Le bouton ne marche qu'avec le site en ligne")
        g = {**c.get("groupe", {}), **formulaires.valider_groupe(corps, c.get("formulaires", []))}
        await self.envoyer_formulaire(guild, g, salon)
        c["groupe"] = g
        self.signe(c, requete["uid"])
        await self.moteur.base.sauver(guild.id)
        return web.json_response(self.reglage_groupe(c))

    async def retirer_groupe(self, requete):
        guild = self.serveur(requete)
        c = self.moteur.base.conf(guild.id)
        g = c.pop("groupe", None)
        if g:
            self.signe(c, requete["uid"])
            await self.moteur.base.sauver(guild.id)
            await self.moteur.retirer_formulaire(guild, g)
        return web.json_response({})

    @staticmethod
    def reglage_groupe(c):
        g = c.get("groupe")
        return g and {**{k: g[k] for k in ("titre", "texte", "formulaires")}, "salon": str(g["salon"])}

    async def suivre_groupe(self, guild, ident):
        """Le message groupé suit un formulaire renommé, fermé ou supprimé."""
        c = self.moteur.base.conf(guild.id)
        g, salon = c.get("groupe"), guild.get_channel(c.get("groupe", {}).get("salon") or 0)
        if not g or ident not in g["formulaires"]:
            return
        g["formulaires"] = [f["id"] for i in g["formulaires"] for f in c["formulaires"] if f["id"] == i]
        if not g["formulaires"]:
            del c["groupe"]
        await self.moteur.base.sauver(guild.id)
        if not g["formulaires"]:
            await self.moteur.retirer_formulaire(guild, g)
        elif salon:
            await self.envoyer_formulaire(guild, g, salon)

    # ------------------------------------------------------------ formulaires, côté staff

    async def mes_serveurs(self, requete):
        """Seulement les serveurs que la personne gère : les réponses restent entre eux et leur staff."""
        if not self.moteur.is_ready():
            return web.json_response({"erreur": "Le bot démarre"}, status=503)
        s = self.moteur.service
        return web.json_response({"en_ligne": self.en_ligne, "bot": s.code, "logo": "/s/" + s.logo,
                                  "complet": s.complet, "serveurs": [
            {"id": str(g.id), "nom": g.name, "icone": self.icone(g)}
            for g in sorted(self.moteur.guilds, key=lambda g: g.name.lower())
            if self.autorise(g, requete["uid"])]})

    @staticmethod
    def pour_site(f):
        return {**f, "surveiller": f.get("surveiller", True), "alerte": str(f["alerte"]) if f.get("alerte") else None,
                "salon": str(f["salon"]) if f.get("message") else None, "message": None}

    def peut_ecrire(self, guild, salon):
        d = salon.permissions_for(guild.me)
        return d.view_channel and d.send_messages and d.attach_files

    async def lister_formulaires(self, requete):
        guild = self.serveur(requete)
        staff = guild.get_member(requete["uid"])
        return web.json_response({
            "rapport": self.reglage_rapport(self.moteur.base.conf(guild.id)),
            "groupe": self.reglage_groupe(self.moteur.base.conf(guild.id)),
            "mandat": {"types": papiers.TYPES, "mesures": papiers.MESURES,
                       "signataire": staff.display_name[:40] if staff else ""},
            "styles": {code: s[0] for code, s in rendu.STYLES.items()},
            "formulaires": [self.pour_site(f)
                            for f in self.moteur.base.conf(guild.id).get("formulaires", [])],
            "salons": [{"id": str(s.id), "nom": s.name} for s in guild.text_channels
                       if self.peut_ecrire(guild, s)]})

    async def enregistrer_formulaire(self, requete):
        guild = self.serveur(requete)
        f = formulaires.valider(await self.corps(requete), requete.match_info["f"])
        if f["alerte"]:
            self.salon(guild, str(f["alerte"]))
        c = self.moteur.base.conf(guild.id)
        liste = c.setdefault("formulaires", [])
        ancien = next((x for x in liste if x["id"] == f["id"]), None)
        if ancien:
            ancien.update(f)
            f = ancien
        elif len(liste) >= formulaires.MAX_FORMULAIRES:
            raise ValueError(f"{formulaires.MAX_FORMULAIRES} formulaires au maximum")
        else:
            liste.append(f)
        self.signe(c, requete["uid"])
        await self.moteur.base.sauver(guild.id)
        salon = guild.get_channel(f.get("salon") or 0)
        if f.get("message") and salon:  # le message déjà posté suit les changements
            await self.envoyer_formulaire(guild, f, salon)
        await self.suivre_groupe(guild, f["id"])
        return web.json_response(self.pour_site(f))

    async def envoyer_formulaire(self, guild, f, salon):
        try:
            await self.moteur.publier_formulaire(guild, f, salon)
        except discord.Forbidden:
            raise ValueError("Le bot n'a pas le droit d'écrire dans ce salon")
        except discord.HTTPException as e:
            raise ValueError(f"Discord a refusé l'envoi : {e.text or e.status}")

    async def publier_formulaire(self, requete):
        guild, corps = self.serveur(requete), await self.corps(requete)
        f = self.formulaire(requete, guild)
        if not self.en_ligne:
            raise ValueError("Le bouton ne marche qu'avec le site en ligne")
        await self.envoyer_formulaire(guild, f, self.salon(guild, str(corps.get("salon") or "")))
        return web.json_response(self.pour_site(f))

    async def supprimer_formulaire(self, requete):
        guild = self.serveur(requete)
        f, c = self.formulaire(requete, guild), self.moteur.base.conf(guild.id)
        c["formulaires"].remove(f)
        self.signe(c, requete["uid"])
        await self.moteur.base.sauver(guild.id)
        await self.moteur.retirer_formulaire(guild, f)
        await self.suivre_groupe(guild, f["id"])
        return web.json_response({})

    # Carte des interventions et casier judiciaire : pour le staff seulement

    async def lister_rapports(self, requete):
        guild = self.serveur(requete)
        rapports = await self.moteur.base.rapports(guild.id, MAX_RAPPORTS + 1)
        for r in rapports:
            m = guild.get_member(r["auteur"])
            r["nom"] = m.display_name if m else r.get("nom") or "Inconnu"
            for k in ("message", "salon", "auteur"):  # trop grands pour les nombres du navigateur
                r[k] = str(r[k])
        return web.json_response({
            "rapports": rapports[:MAX_RAPPORTS], "coupe": len(rapports) > MAX_RAPPORTS,
            "ouvert": bool(self.moteur.base.conf(guild.id).get("rapport")),
            "carte": {"colonnes": papiers.COLONNES, "rangees": papiers.RANGEES}})

    async def ouvrir_rapport(self, requete):
        guild, m = self.serveur(requete), requete.match_info["m"]
        r = await self.moteur.base.rapports(guild.id, 1, int(m)) if re.fullmatch(r"[0-9]{1,19}", m) and int(m) < 2 ** 63 else []
        if not r:
            raise ValueError("Ce rapport n'existe plus")
        r = r[0]
        try:
            image = await self.moteur.image_rapport(guild, r["salon"], r["message"])
        except LookupError:
            await self.moteur.oublier_rapports(guild.id, {r["message"]})
            return web.json_response({"erreur": "Ce rapport a été supprimé dans Discord"}, status=404)
        return web.json_response({"faits": r.get("faits", ""), "image": image,
                                  "lien": f"https://discord.com/channels/{guild.id}/{r['salon']}/{r['message']}"})

    async def lister_demandes(self, requete):
        guild, statut = self.serveur(requete), requete.query.get("statut", "attente")
        if statut not in formulaires.STATUTS:
            raise ValueError("Format inattendu")
        demandes = await self.moteur.base.lister(guild.id, statut)
        for d in demandes:
            m = guild.get_member(d["auteur"])
            d["auteur"] = str(d["auteur"])
            d["parti"] = m is None
            d["pseudo"] = m.name if m else None
            d["avatar"] = m.display_avatar.replace(size=128).url if m else None
        return web.json_response({"demandes": demandes,
                                  "nombres": await self.moteur.base.compter(guild.id)})

    async def trancher(self, requete):
        guild, corps = self.serveur(requete), await self.corps(requete)
        ident, statut = requete.match_info["d"], corps.get("statut")
        if statut not in ("acceptee", "refusee") or not re.fullmatch(r"\d{1,15}", ident):
            raise ValueError("Format inattendu")
        staff = guild.get_member(requete["uid"])
        d = await self.moteur.base.trancher(guild.id, int(ident), statut, {
            "motif": formulaires.paragraphe(corps.get("motif"), 500),
            "par": staff.display_name if staff else None, "le": int(time.time())})
        if not d:
            raise ValueError("Quelqu'un du staff a déjà répondu à cette demande")
        return web.json_response({"prevenu": await self.moteur.annoncer_decision(guild, d)})

    # ------------------------------------------------------------ administration

    async def statistiques(self, requete):
        """Réservé au propriétaire du bot. Des demandes, il ne voit que le nombre."""
        if not self.admin(requete["uid"]):
            raise web.HTTPNotFound()
        if not self.moteur.is_ready():
            return web.json_response({"erreur": "Le bot démarre"}, status=503)
        base, debut = self.moteur.base, datetime.now(timezone.utc) - timedelta(days=JOURS)
        gerants = {g.id: [m for m in g.members if not m.bot and self.autorise(g, m.id)]
                   for g in self.moteur.guilds}
        await self.compter()
        mesures, (statuts, recues), trafic, visites = await asyncio.gather(
            base.mesures(JOURS), base.bilan_demandes(JOURS), self.principal.base.trafic_du_mois(),
            base.visites({m.id for l in gerants.values() for m in l}, JOURS))
        serveurs = []
        for g in self.moteur.guilds:
            if self.moteur.ban(g.id):
                continue
            c, humains = base.conf(g.id), [m for m in g.members if not m.bot]
            presents = {str(m.id) for m in humains}
            arrivees = {}
            for m in humains:
                if m.joined_at and m.joined_at >= debut:
                    jour = m.joined_at.astimezone(timezone.utc).date().isoformat()
                    arrivees[jour] = arrivees.get(jour, 0) + 1
            salon = g.get_channel(c.get("salon") or 0) if c.get("message") else None
            serveurs.append({
                "id": str(g.id), "nom": g.name, "icone": self.icone(g), "membres": len(humains),
                "bots": len(g.members) - len(humains),
                "proprietaire": g.owner.display_name if g.owner else None,
                "cree": int(g.created_at.timestamp()),
                "ajoute": int(g.me.joined_at.timestamp()) if g.me and g.me.joined_at else None,
                "equipes": len(c.get("equipes", [])),
                "places": len({m for e in c.get("equipes", []) for m in e["membres"]} & presents),
                "insignes": len(c.get("persos", [])), "salon": salon.name if salon else None,
                "annonces": bool(c.get("annonces")), "formulaires": len(c.get("formulaires", [])),
                "numeros": c.get("numeros", {}),
                "matricules": {"total": len(self.moteur.matricules), "souci": self.moteur.souci_matricules}
                if self.moteur.salon_matricules(g) else None,
                "modif": self.derniere(g, c), "pause": self.moteur.en_pause(g),
                "mesures": mesures.get(g.id, {}), "arrivees": arrivees,
                "gerants": self.gerants(g, c, gerants[g.id], visites),
                "demandes": statuts.get(g.id, {}), "recues": recues.get(g.id, {})})
        serveurs.sort(key=lambda s: -s["membres"])
        bannis = [{"id": i, **{k: c["ban"][k] for k in ("nom", "raison", "le")}}
                  for i, c in base.donnees.items() if c.get("ban")]
        return web.json_response({"trafic": {"octets": trafic, "limite": LIMITE_TRAFIC, "mesure": self.octets is not None},
                                  "serveurs": serveurs, "bannis": sorted(bannis, key=lambda b: -b["le"]),
                                  "jour": datetime.now(timezone.utc).date().isoformat(),
                                  "bot": self.moteur.service.code, "bots": self.bots(requete["uid"])})

    @staticmethod
    def gerants(guild, c, membres, visites):
        """Qui peut gérer ce serveur sur le site, et quand il y est venu."""
        res, modif = [], c.get("modif") or {}
        for m in membres:
            v = visites.get(m.id, [])
            # Une modification prouve aussi un passage, même d'avant le suivi des visites.
            vu = max([v[0][1]] if v else [], default=0)
            if modif.get("par") == str(m.id):
                vu = max(vu, modif["le"])
            res.append({"nom": m.display_name, "avatar": m.display_avatar.replace(size=64).url,
                        "proprietaire": bool(guild.owner and guild.owner.id == m.id),
                        "vu": vu or None, "visites": v[:50]})
        return sorted(res, key=lambda r: (-(r["vu"] or 0), not r["proprietaire"], r["nom"].lower()))

    async def administrer(self, requete):
        if not self.admin(requete["uid"]):
            raise web.HTTPNotFound()
        corps = await self.corps(requete)
        ident, action = requete.match_info["id"], corps.get("action")
        if action == "debannir":
            if not self.moteur.ban(ident):
                raise ValueError("Ce serveur n'est pas banni")
            self.moteur.base.conf(ident).pop("ban")
            await self.moteur.base.sauver(ident)
            return web.json_response({})
        guild = self.moteur.get_guild(int(ident)) if ident.isdigit() else None
        if guild is None:
            raise ValueError("Le bot n'est plus sur ce serveur")
        c = self.moteur.base.conf(guild.id)
        if action in ("pause", "reprendre"):
            c["pause"] = action == "pause"
            await self.moteur.base.sauver(guild.id)
            self.moteur.surveiller(guild)  # en pause, coupe aussi une annonce en attente
            self.moteur.programmer(guild)
        elif action == "actualiser":
            if not c.get("message") or self.moteur.en_pause(guild):
                raise ValueError("Aucun organigramme actif à actualiser sur ce serveur")
            try:
                await self.moteur.rafraichir(guild)
            except discord.HTTPException as e:
                raise ValueError(f"Discord a refusé : {e.text or e.status}")
            if not c.get("message"):
                raise ValueError("Le message a été supprimé dans Discord, il faut le republier")
        elif action == "quitter":
            await self.partir(guild)
        elif action == "bannir":
            raison = formulaires.paragraphe(str(corps.get("raison") or ""), 300)
            if not raison:
                raise ValueError("Écris la raison du bannissement")
            # Une fois parti, le bot ne saura plus qui gère ce serveur : on le note maintenant.
            gerants = {str(m.id) for m in guild.members if not m.bot and self.autorise(guild, m.id)}
            if guild.owner:
                gerants.add(str(guild.owner.id))
            c["ban"] = {"raison": raison, "le": int(time.time()), "nom": guild.name,
                        "gerants": sorted(gerants)}
            try:
                await self.moteur.base.sauver(guild.id)
                await self.partir(guild)
            except Exception:
                c.pop("ban")  # le bot est toujours là : rien ne change
                await self.moteur.base.sauver(guild.id)
                raise
            self.moteur.surveiller(guild)
        else:
            raise ValueError("Format inattendu")
        return web.json_response({})

    async def partir(self, guild):
        try:
            await guild.leave()
        except discord.HTTPException as e:
            raise ValueError(f"Discord a refusé : {e.text or e.status}")
        for _ in range(20):  # Discord confirme le départ un instant plus tard
            if not self.moteur.get_guild(guild.id):
                break
            await asyncio.sleep(.2)

    async def essai_insigne(self, requete):
        corps = await self.corps(requete)

        def dessin():
            m = insignes.valider(corps.get("modele"))
            return {"modele": m, "image": insignes.en_png(m, 320)}
        async with self.dessins:
            return web.json_response(await asyncio.to_thread(dessin))

    async def publier(self, requete):
        guild, corps = self.serveur(requete), await self.corps(requete)
        salon = self.salon(guild, str(corps.get("salon") or ""))
        if not self.moteur.base.conf(guild.id).get("equipes"):
            raise ValueError("Crée d'abord une équipe")
        try:
            await self.moteur.publier(guild, salon)
        except discord.Forbidden:
            raise ValueError("Le bot n'a pas le droit d'écrire dans ce salon")
        except discord.HTTPException as e:
            raise ValueError(f"Discord a refusé l'envoi : {e.text or e.status}")
        return web.json_response({"salon": str(salon.id)})

    async def apercu(self, requete):
        guild = self.serveur(requete, lecture=True)
        if not self.moteur.base.conf(guild.id).get("equipes"):
            return web.json_response({"planches": []})
        async with self.dessins:
            planches = await self.moteur.planches(guild)
        return web.json_response({"planches": [en_base64(await asyncio.to_thread(alleger, p.read(), 1160)) for p in planches]})
