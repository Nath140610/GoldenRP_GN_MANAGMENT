"""Bot Discord : effectifs façon gendarmerie, organisés sur un site en glisser-déposer.

    python bot.py            lance le bot et le site (demande le token la première fois)
    python bot.py --token    redemande le token
    python bot.py --apercu   dessine un exemple sans se connecter à Discord

En ligne, tout se règle par variables d'environnement : voir README.md.
"""
import asyncio
import io
import json
import os
import re
import signal
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

import discord
from discord import app_commands, ui

import equipes
import formulaires
import insignes
import papiers
import rendu
import services
from base import Base
from site_web import Site

DOSSIER = Path(__file__).parent
FICHIER_ENV = DOSSIER / ".env"
PORTAIL = "https://discord.com/developers/applications"
DELAI_ANNONCE = 60  # le temps de corriger une erreur avant l'annonce
# Salon où les membres de « Gendarme national golden rp » écrivent leur matricule. Un identifiant
# de salon est unique dans Discord : les autres serveurs ne sont donc pas concernés.
SALON_MATRICULES = 1588190848540086406
MUET = discord.AllowedMentions.none()
PAUSE_RAPPORTS = 2  # secondes entre deux anciens rapports refaits
DESSIN = 4  # à augmenter pour refaire les messages des formulaires déjà postés


# ---------------------------------------------------------------- premier lancement

def saisir_token():
    """Saisie masquée par des étoiles, pour voir que le collage a marché."""
    print("Colle le token du bot (Ctrl+V ou clic droit), puis Entrée :")
    if os.name != "nt" or not sys.stdin.isatty():
        import getpass
        return getpass.getpass("> ").strip()
    import msvcrt
    print("> ", end="", flush=True)
    saisie = ""
    while True:
        c = msvcrt.getwch()
        if c in "\r\n":
            print()
            return saisie.strip()
        if c == "\x03":
            raise KeyboardInterrupt
        if c in "\x00\xe0":
            msvcrt.getwch()  # flèches et touches de fonction
        elif c == "\b":
            if saisie:
                saisie = saisie[:-1]
                print("\b \b", end="", flush=True)
        elif c == "\x16":
            print("\nCtrl+V ne marche pas dans cette fenêtre, utilise le clic droit.\n> "
                  + "*" * len(saisie), end="", flush=True)
        elif c.isprintable():
            saisie += c
            print("*", end="", flush=True)


def application(token):
    """Renvoie la fiche de l'application, ou None si Discord refuse le token."""
    requete = urllib.request.Request(
        "https://discord.com/api/v10/applications/@me",
        headers={"Authorization": f"Bot {token}",
                 "User-Agent": "DiscordBot (https://discord.com, 1.0)"})
    try:
        with urllib.request.urlopen(requete, timeout=15) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return None
        raise
    except UnicodeError:
        return None


def lire_token(variable="DISCORD_TOKEN"):
    if FICHIER_ENV.exists():
        for ligne in FICHIER_ENV.read_text(encoding="utf-8").splitlines():
            if ligne.startswith(variable + "="):
                return ligne.partition("=")[2].strip()
    return ""


def token_environnement(variable):
    """Accepte aussi la ligne entière copiée depuis .env, avec ou sans guillemets."""
    colle = os.environ.get(variable, "").strip()
    return colle.removeprefix(variable + "=").strip().strip("\"'")


def preparer():
    """Obtient un token valide et vérifie l'accès à la liste des membres."""
    if os.environ.get("DISCORD_TOKEN"):
        return token_environnement("DISCORD_TOKEN")
    if not sys.stdin.isatty() and not lire_token():
        sys.exit("DISCORD_TOKEN n'est pas défini.")
    token = "" if "--token" in sys.argv else lire_token()
    if not token:
        print("\nPremier lancement : il me faut le token du bot.")
        print(f"  1. Ouvre {PORTAIL}")
        print("  2. Choisis ton application, puis l'onglet « Bot »")
        print("  3. Clique sur « Reset Token » et copie-le\n")
    while True:
        token = token or saisir_token()
        app = application(token) if token else None
        if app:
            break
        print("Discord refuse ce token. Vérifie que tu l'as copié en entier.\n")
        token = ""
    autres = [l for l in FICHIER_ENV.read_text(encoding="utf-8").splitlines()
              if l and not l.startswith("DISCORD_TOKEN=")] if FICHIER_ENV.exists() else []
    FICHIER_ENV.write_text("\n".join([f"DISCORD_TOKEN={token}", *autres]) + "\n", encoding="utf-8")

    # Bits 14 et 15 : accès aux membres (complet, ou limité pour les petits bots).
    while not app.get("flags", 0) & (1 << 14 | 1 << 15):
        print("\nIl manque une autorisation : « Server Members Intent ».")
        print(f"Active-la et enregistre ici : {PORTAIL}/{app['id']}/bot")
        input("Appuie sur Entrée quand c'est fait. ")
        app = application(token) or app
    return token


# ---------------------------------------------------------------- équipes

class Equipe:
    """Une équipe enregistrée, avec ses membres encore présents sur le serveur."""

    def __init__(self, guild, brut, profondeur, persos, service):
        self.id, self.nom, self.parent_id = brut["id"], brut["nom"], brut["parent"]
        self.insigne = insignes.trouver(brut["insigne"], brut["nom"], persos, service)
        self.profondeur = profondeur
        self.membres = [m for m in (guild.get_member(int(i)) for i in brut["membres"]) if m]
        self.parent = None


def equipes_de(bot, guild):
    c = bot.base.conf(guild.id)
    liste = [Equipe(guild, e, p, c.get("persos", []), bot.service.code)
             for e, p in equipes.ranger(c.get("equipes", []))]
    index = {e.id: e for e in liste}
    for e in liste:
        e.parent = index.get(e.parent_id)
    return liste


def suivis(bot, guild):
    return {int(m) for e in bot.base.conf(guild.id).get("equipes", []) for m in e["membres"]}


def pluriel(n, mot):
    return f"{n} {mot}{'s' if n > 1 else ''}"


# ---------------------------------------------------------------- bot

class Bot(discord.Client):
    def __init__(self, base, service=services.GENDARMERIE):
        intents = discord.Intents.none()
        intents.guilds = True
        intents.members = True
        intents.guild_messages = True  # pour savoir qu'un rapport a été supprimé ; jamais le contenu
        super().__init__(intents=intents, allowed_mentions=MUET, max_messages=None)
        self.tree = app_commands.CommandTree(self)
        self.tree.add_command(commandes(service.commande))
        self.service = service
        self.avatars = {}
        self.attente = {}
        self.annonces = {}
        self.releve = None
        self.verrous = {}
        self.refonte = None  # passage des anciens rapports sur papier
        self.rapports = {}  # dernier rapport de chaque membre, contre les envois en rafale
        self.brouillons = {}  # rapports supprimés par leur auteur, pour les corriger sans tout réécrire
        self.deposes = {}  # message -> contenu des derniers rapports, si leur auteur veut en refaire un
        self.matricules = {}  # membre -> matricule, relu dans le salon
        self.dernier_lu = None
        self.souci_matricules = None
        self.verrou_matricules = asyncio.Lock()
        self.limite = asyncio.Semaphore(8)
        self.base = base
        self.site = None  # posé par principal()
        self.pret = False

    @property
    def invitation(self):
        return discord.utils.oauth_url(
            self.application_id, scopes=("bot", "applications.commands"),
            permissions=discord.Permissions(view_channel=True, send_messages=True,
                                            attach_files=True, read_message_history=True))

    async def setup_hook(self):
        await self.tree.sync()

    async def ouvrir_site(self, adresse=None):
        await asyncio.to_thread(webbrowser.open, adresse or self.site.adresse)

    async def on_ready(self):
        print(f"{self.service.nom}, connecté : {self.user} sur {pluriel(len(self.guilds), 'serveur')}.")
        print(f"Pour l'inviter : {self.invitation}")
        print(f"Pour organiser les équipes : {self.site.adresse_de(self.service)}", flush=True)
        await self.ajouter_prets()
        for g in list(self.guilds):
            if self.ban(g.id):  # réinvité pendant que le bot était arrêté
                await self.refuser(g)
                continue
            self.programmer(g)
            self.surveiller(g)  # une annonce restée en attente avant un redémarrage
        await self.refaire_messages()
        if not self.refonte:  # à part : le bot répond pendant ce temps
            self.refonte = asyncio.create_task(self.refaire_rapports())
        if not self.releve:
            self.releve = asyncio.create_task(self.relever())
        if not self.pret and not self.site.en_ligne and self.service is services.GENDARMERIE:  # pas à chaque reconnexion
            await self.ouvrir_site()
        self.pret = True

    async def ajouter_prets(self):
        """Les questionnaires Gendarmerie et GIGN, sur le serveur « Gendarme national golden rp »."""
        for g in self.guilds:
            if self.salon_matricules(g) and formulaires.ajouter_prets(self.base.conf(g.id)):
                try:
                    await self.base.sauver(g.id)
                except Exception as e:  # gardés en mémoire, enregistrés au prochain changement
                    print(f"Formulaires prêts non enregistrés : {type(e).__name__} {e}")

    # Statistiques : le nombre de membres de chaque serveur, noté toutes les heures.

    async def relever(self):
        while True:
            try:
                await self.base.mesurer({g.id: sum(not m.bot for m in g.members)
                                         for g in self.guilds if not g.unavailable and g.chunked})
                await self.base.oublier_visites(90)
            except Exception as e:  # une panne de la base ne doit pas arrêter le relevé
                print(f"Statistiques non enregistrées : {type(e).__name__} {e}")
            await self.lire_matricules(tout=True)  # reprend aussi les messages modifiés ou supprimés
            await asyncio.sleep(3600)

    async def close(self):
        if self.releve:
            self.releve.cancel()
        await super().close()

    def en_pause(self, guild):
        """Le propriétaire du bot a suspendu ce serveur depuis la page d'administration."""
        c = self.base.conf(guild.id)
        return bool(c.get("pause") or c.get("ban"))

    # Serveurs bannis : le bot en part, et repart aussitôt si on le réinvite.

    def ban(self, guild_id):
        return self.base.donnees.get(str(guild_id), {}).get("ban")

    async def refuser(self, guild):
        try:
            await guild.leave()
        except discord.HTTPException as e:
            print(f"Impossible de quitter un serveur banni : {e}")

    async def on_guild_join(self, guild):
        if self.ban(guild.id):
            await self.refuser(guild)

    # Matricules : chacun écrit le sien dans un salon, son dernier message compte.

    def salon_matricules(self, guild):
        return guild.get_channel(SALON_MATRICULES) if self.service.complet else None

    async def lire_matricules(self, tout=False):
        salon = next((s for s in map(self.salon_matricules, self.guilds) if s), None)
        if not salon:
            return
        async with self.verrou_matricules:
            tout = tout or self.dernier_lu is None or bool(self.souci_matricules)
            try:
                options = {"limit": 3000} if tout else {
                    "limit": 200, "after": discord.Object(self.dernier_lu)}
                messages = [m async for m in salon.history(**options)]
            except (discord.HTTPException, AttributeError, OSError) as e:
                self.souci_matricules = "Le bot n'a pas accès au salon des matricules"
                print(f"Matricules non lus : {type(e).__name__} {e}")
                return
            messages = sorted((m for m in messages if not m.author.bot), key=lambda m: m.id)
            lus = {} if tout else dict(self.matricules)
            for m in messages:
                numero = papiers.matricule(m.content)
                if numero:
                    lus[m.author.id] = numero
            if tout:
                # Sans l'autorisation du portail, Discord envoie les messages sans leur texte.
                self.souci_matricules = ("Discord cache le texte des messages : active « Message "
                                         "Content Intent » dans le portail du bot"
                                         if messages and not any(m.content for m in messages) else None)
            if messages:
                self.dernier_lu = max(messages[-1].id, self.dernier_lu or 0)
            self.matricules = lus

    async def matricule(self, guild, membre):
        """Le matricule de ce membre, ou None. Ne fait jamais attendre plus d'une seconde et demie."""
        donne = self.base.conf(guild.id).get("matricules", {}).get(str(membre.id))  # à son dernier rapport
        if not self.salon_matricules(guild):
            return donne
        try:
            await asyncio.wait_for(self.lire_matricules(), 1.5)
        except asyncio.TimeoutError:
            pass  # on garde ce qui est déjà connu : Discord n'attend que trois secondes
        return self.matricules.get(membre.id) or donne

    async def image(self, asset):
        """Télécharge un avatar ; l'URL change avec l'image, donc le cache reste juste."""
        if asset is None:
            return None
        url = asset.replace(size=256, static_format="png", format="png").url
        if url not in self.avatars:
            try:
                async with self.limite:
                    self.avatars[url] = await self.http.get_from_cdn(url)
            except (discord.HTTPException, OSError):
                return None
            if len(self.avatars) > 500:
                self.avatars.pop(next(iter(self.avatars)))
        return self.avatars.get(url)

    # Mise à jour automatique du panneau, regroupée sur 5 secondes.

    def programmer(self, guild):
        if not self.base.conf(guild.id).get("message") or self.en_pause(guild):
            return
        ancienne = self.attente.get(guild.id)
        if ancienne:
            ancienne.cancel()
        self.attente[guild.id] = asyncio.create_task(self.plus_tard(guild))

    async def plus_tard(self, guild):
        await asyncio.sleep(5)
        # La suite n'est plus annulable : un nouveau changement relancera une tâche.
        self.attente.pop(guild.id, None)
        try:
            await self.rafraichir(guild)
        except discord.HTTPException as e:
            print(f"Panneau non mis à jour sur {guild.name} : {e}")

    async def rafraichir(self, guild):
        async with self.verrous.setdefault(guild.id, asyncio.Lock()):
            c = self.base.conf(guild.id)
            salon = guild.get_channel(c.get("salon") or 0)
            if not salon or not c.get("message") or not c.get("equipes"):
                return
            vue, fichiers = await construire(self, guild)
            try:
                await salon.get_partial_message(c["message"]).edit(
                    view=vue, attachments=fichiers)
            except discord.NotFound:
                c.pop("message", None)  # panneau supprimé à la main
                await self.base.sauver(guild.id)

    async def publier(self, guild, salon):
        """Met à jour le panneau du salon, ou le déplace s'il était ailleurs."""
        c = self.base.conf(guild.id)
        if c.get("message") and c.get("salon") == salon.id:
            await self.rafraichir(guild)
            if c.get("message"):
                return
        async with self.verrous.setdefault(guild.id, asyncio.Lock()):
            vue, fichiers = await construire(self, guild)
            message = await salon.send(view=vue, files=fichiers)
            ancien, ancien_salon = c.get("message"), guild.get_channel(c.get("salon") or 0)
            c["salon"], c["message"] = salon.id, message.id
            await self.base.sauver(guild.id)
            if ancien and ancien_salon:
                try:
                    await ancien_salon.get_partial_message(ancien).delete()
                except discord.HTTPException:
                    pass  # déjà supprimé

    # Annonces de promotion : une fois les changements terminés, on compare les équipes
    # à la dernière photo enregistrée. Un déplacement annulé à temps n'annonce donc rien.

    def surveiller(self, guild):
        ancienne = self.annonces.pop(guild.id, None)
        if ancienne:
            ancienne.cancel()
        if self.base.conf(guild.id).get("annonces") and not self.en_pause(guild):
            self.annonces[guild.id] = asyncio.create_task(self.annoncer_plus_tard(guild))

    async def annoncer_plus_tard(self, guild):
        await asyncio.sleep(DELAI_ANNONCE)
        self.annonces.pop(guild.id, None)
        try:
            async with self.verrous.setdefault(("annonces", guild.id), asyncio.Lock()):
                await self.annoncer(guild)
        except discord.HTTPException as e:
            print(f"Promotions non annoncées sur {guild.name} : {e}")

    async def annoncer(self, guild):
        c = self.base.conf(guild.id)
        if not c.get("annonces"):
            return
        liste = c.get("equipes", [])
        avant, photo = c.get("vus", {}), equipes.photo(liste)
        if photo == avant:
            return
        promus = [(guild.get_member(int(m)), a, n) for m, a, n in equipes.promotions(avant, liste)]
        promus = [p for p in promus if p[0]]
        salon = guild.get_channel(c["annonces"])
        if promus and salon:
            try:
                await self.envoyer_promotions(guild, salon, promus, c.get("persos", []))
            except (discord.Forbidden, discord.NotFound) as e:
                print(f"Salon des promotions inaccessible sur {guild.name} : {e}")
        c["vus"] = photo
        await self.base.sauver(guild.id)

    async def envoyer_promotions(self, guild, salon, promus, persos):
        montres = promus[:8 * rendu.PROMUS_PAR_IMAGE]
        avatars = await asyncio.gather(*(self.image(m.display_avatar) for m, _, _ in montres))
        cartes = [rendu.Promu(m.display_name, a["nom"], n["nom"],
                              insignes.trouver(n["insigne"], n["nom"], persos, self.service.code), image)
                  for (m, a, n), image in zip(montres, avatars)]
        icone, fichiers, galeries = await self.image(guild.icon), [], []
        for i in range(0, len(cartes), rendu.PROMUS_PAR_IMAGE):
            groupe = cartes[i:i + rendu.PROMUS_PAR_IMAGE]
            nom = f"promotion-{len(fichiers) + 1}.png"
            fichiers.append(discord.File(
                await asyncio.to_thread(rendu.promotion, groupe, icone, guild.name, self.service.theme), nom))
            galeries.append(ui.MediaGallery(discord.MediaGalleryItem(
                f"attachment://{nom}", description=", ".join(
                    f"{p.nom} passe {p.nouveau}" for p in groupe)[:256])))
        texte = "Félicitations à " + mentions([m for m, _, _ in promus], 3000)
        await salon.send(view=page(*galeries, ui.TextDisplay(texte)), files=fichiers)

    # Formulaires de demande

    def lien_formulaire(self, guild, f):
        return f"{self.site.url}/demande/{guild.id}/{f['id']}{self.site.suffixe(self.service)}"

    async def banniere(self, guild, f, nom):
        """L'image d'un formulaire à son style, et la couleur qui va avec."""
        code = formulaires.style(f, self.service.code)
        _, theme, couleur = rendu.STYLES[code]
        # Le logo du serveur reste sur le style du bot ; une autre unité porte son propre écusson.
        icone = await self.image(guild.icon) if code == self.service.code else None
        if f.get("arrivee"):  # le rapport
            image = await asyncio.to_thread(papiers.affiche, guild.name, await self.image(guild.icon), self.service.code)
        else:
            image = await asyncio.to_thread(rendu.bandeau, f["titre"], guild.name, icone, theme)
        return (ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{nom}", description=f["titre"])),
                discord.File(image, nom), discord.Colour.from_rgb(*couleur))

    async def message_formulaire(self, guild, f):
        """La vue et les images du message. `f` : un formulaire, le rapport ou le message groupé."""
        galerie, fichier, couleur = await self.banniere(guild, f, "formulaire.png")
        elements, fichiers, suite = [galerie], [fichier], []
        if f["texte"]:
            elements.append(ui.TextDisplay(f["texte"]))
        if "formulaires" in f:  # plusieurs formulaires : chacun sa bannière, et son bouton dessous
            connus = {x["id"]: x for x in self.base.conf(guild.id).get("formulaires", [])}
            for n, x in enumerate([connus[i] for i in f["formulaires"] if i in connus], 1):
                g, image, teinte = await self.banniere(guild, x, f"formulaire-{n}.png")
                fichiers.append(image)
                bouton = ui.ActionRow(ui.Button(label="Faire une demande", url=self.lien_formulaire(guild, x)))
                suite.append(ui.Container(g, bouton if x["ouvert"] else ui.TextDisplay("Fermé pour le moment"),
                                          accent_colour=teinte))
        elif not f["ouvert"]:
            elements.append(ui.TextDisplay("Les demandes sont fermées pour le moment."))
        # Le rapport a son propre salon d'arrivée, un formulaire n'en a jamais.
        elif f.get("arrivee"):
            elements.append(ui.TextDisplay(
                "Choisis ton nom, montre l'endroit sur la carte et raconte l'intervention.\n"
                "-# Pas besoin de te connecter : le bot t'envoie un code en message privé."))
            elements.append(ui.ActionRow(ui.Button(label="Faire un rapport", url=self.lien_rapport(guild))))
        else:
            elements.append(ui.ActionRow(ui.Button(label="Faire une demande",
                                                   url=self.lien_formulaire(guild, f))))
        vue = ui.LayoutView(timeout=None)
        for c in (ui.Container(*elements, accent_colour=couleur), *suite):
            vue.add_item(c)
        return vue, fichiers

    async def publier_formulaire(self, guild, f, salon, reposter=True):
        """Poste le message du formulaire, ou met à jour celui déjà présent dans ce salon."""
        async with self.verrous.setdefault(("formulaire", guild.id, f["id"]), asyncio.Lock()):
            vue, fichiers = await self.message_formulaire(guild, f)
            ancien = guild.get_channel(f.get("salon") or 0)
            if f.get("message") and ancien and ancien.id == salon.id:
                try:
                    await salon.get_partial_message(f["message"]).edit(view=vue, attachments=fichiers)
                    return
                except discord.NotFound:  # message supprimé à la main : on en poste un neuf
                    if not reposter:
                        return
                    for x in fichiers:
                        x.reset()
            message = await salon.send(view=vue, files=fichiers)
            await self.retirer_formulaire(guild, f)
            f["salon"], f["message"] = salon.id, message.id
            await self.base.sauver(guild.id)

    async def refaire_messages(self):
        """Après un changement de dessin, refait une fois les messages déjà postés. Ils gardent leur
        place, leur salon et leurs réglages ; ceux que le staff a supprimés ne reviennent pas."""
        for g in list(self.guilds):
            c = self.base.conf(g.id)
            postes = [f for f in (*c.get("formulaires", []), c.get("groupe"), c.get("rapport")) if f and f.get("message")]
            if c.get("dessin") == DESSIN or not postes or self.en_pause(g):
                continue
            try:
                for f in postes:
                    salon = g.get_channel(f["salon"])
                    if salon:
                        await self.publier_formulaire(g, f, salon, reposter=False)
                c["dessin"] = DESSIN
                await self.base.sauver(g.id)
                print(f"Messages refaits sur {g.name} : {len(postes)}")
            except Exception as e:  # réessayé au prochain démarrage
                print(f"Formulaires non refaits sur {g.name} : {type(e).__name__} {e}")

    async def retirer_formulaire(self, guild, f):
        salon = guild.get_channel(f.get("salon") or 0)
        if salon and f.get("message"):
            try:
                await salon.get_partial_message(f["message"]).delete()
            except discord.HTTPException:
                pass  # déjà supprimé

    async def signaler_demande(self, guild, f, membre, suspect=""):
        """Prévient le staff, sans montrer les réponses dans Discord."""
        salon = guild.get_channel(f.get("alerte") or 0)
        if not salon:
            return
        try:
            await salon.send(view=page(
                ui.TextDisplay(f"**Nouvelle demande : {f['titre']}**\nDe {membre.mention}"
                               + (f"\n**Suspicion de triche** : {suspect}" if suspect else "")),
                ui.ActionRow(ui.Button(label="Voir la demande",
                                       url=f"{self.site.url}/formulaires"
                                           f"{self.site.suffixe(self.service, serveur=guild.id)}"))))
        except discord.HTTPException as e:
            print(f"Staff non prévenu sur {guild.name} : {e}")

    async def annoncer_decision(self, guild, demande):
        """Envoie la réponse en message privé. Renvoie False si la personne les a fermés."""
        membre = guild.get_member(demande["auteur"])
        if not membre:
            return False
        oui = demande["statut"] == "acceptee"
        texte = (f"## Demande {'acceptée' if oui else 'refusée'}\n"
                 f"{demande['titre']}, sur {guild.name}")
        if demande.get("motif"):
            texte += f"\n\n{demande['motif']}"
        try:
            await membre.send(view=page(ui.TextDisplay(texte)))
            return True
        except discord.HTTPException:
            return False

    # Papiers : mandats du staff et rapports des membres, numérotés par serveur

    def numero(self, guild, genre):
        n = self.base.conf(guild.id).get("numeros", {}).get(genre, 0) + 1
        return f"{papiers.aujourdhui().year}-{n:04d}"

    async def envoyer_papier(self, guild, salon, genre, dessin, titre, *suite):
        """Dessine et poste un papier. Le numéro n'est pris que si l'envoi réussit."""
        async with self.verrous.setdefault((genre, guild.id), asyncio.Lock()):
            numero = self.numero(guild, genre)
            image = await asyncio.to_thread(dessin, numero)
            octets, nom = image.getvalue(), f"{genre}.jpg"
            message = await salon.send(file=discord.File(image, nom), view=page(
                ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{nom}", description=titre[:256])),
                *suite))
            numeros = self.base.conf(guild.id).setdefault("numeros", {})
            numeros[genre] = numeros.get(genre, 0) + 1
            await self.base.sauver(guild.id)
            return octets, message.id, numero

    async def envoyer_mandat(self, guild, salon, m):
        icone = await self.image(guild.icon)
        await self.envoyer_papier(
            guild, salon, "mandat", lambda n: papiers.mandat(m, n, guild.name, icone),
            f"{papiers.TYPES[m['type']]} visant {m['cible']}")

    async def envoyer_code(self, guild, membre, code):
        """Le code qui prouve que la personne devant le site est bien ce membre."""
        try:
            await membre.send(view=page(ui.TextDisplay(
                f"## {code[:3]} {code[3:]}\nC'est ton code pour faire un rapport sur {guild.name}. Il marche dix minutes.\n"
                "Tu n'as rien demandé ? Ignore ce message et ne donne ce code à personne.")))
        except discord.Forbidden:
            raise ValueError("Le bot ne peut pas t'écrire. Dans Discord, ouvre le menu du serveur, puis "
                             "Paramètres de confidentialité, et active les messages privés")
        except discord.HTTPException:
            raise ValueError("Discord n'a pas envoyé le message, réessaie dans un instant")

    def rapport_ouvert(self, guild):
        r = self.base.conf(guild.id).get("rapport")
        return r if r and not self.en_pause(guild) else None

    async def deposer_rapport(self, guild, membre, brut):
        """Vérifie et poste un rapport, puis donne à son auteur de quoi
        le supprimer. Renvoie l'image, l'adresse du message et si le message privé est arrivé."""
        reglage = self.rapport_ouvert(guild)
        if not reglage:
            raise ValueError("Les rapports sont fermés pour le moment")
        r = papiers.valider_rapport(brut, self.service.code)
        salon = guild.get_channel(reglage["arrivee"])
        if not salon:
            raise ValueError("Le salon des rapports n'existe plus, préviens le staff")
        qui, avant = (guild.id, membre.id), time.time()
        if avant - self.rapports.get(qui, 0) < 30:
            raise ValueError("Attends trente secondes entre deux rapports")
        self.rapports = {k: t for k, t in self.rapports.items() if avant - t < 30}
        self.rapports[qui] = avant
        if r.get("matricule"):  # plus besoin de le redemander ; enregistré avec le numéro du rapport
            self.base.conf(guild.id).setdefault("matricules", {})[str(membre.id)] = r["matricule"]
        try:
            async with self.site.dessins:
                octets, message, numero = await self.envoyer_rapport(guild, salon, membre, r)
        except Exception as e:
            self.rapports.pop(qui, None)  # rien n'est parti : la personne peut réessayer
            if isinstance(e, discord.HTTPException):
                raise ValueError("Discord a refusé l'envoi dans le salon des rapports, préviens le staff")
            raise
        try:
            await self.base.garder_rapport(guild.id, salon.id, message, membre.id, numero,
                                           {**r, "nom": membre.display_name})
        except Exception as e:  # le rapport est posté : il manquera seulement sur la carte
            print(f"Rapport non gardé sur {guild.name} : {type(e).__name__} {e}")
        adresse = f"{guild.id}:{salon.id}:{message}"
        garder(self.deposes, message, r)
        self.brouillons.pop(qui, None)
        try:
            await membre.send(file=discord.File(io.BytesIO(octets), "rapport.jpg"),
                              view=vue_rapport(adresse, f"## Rapport envoyé\nSur {guild.name}"))
        except Exception as e:  # messages privés fermés : le rapport, lui, est bien parti
            if not isinstance(e, discord.Forbidden):
                print(f"Message privé non envoyé : {type(e).__name__} {e}")
            return octets, adresse, False
        return octets, adresse, True

    async def supprimer_rapport(self, inter, suite, adresse):
        """Les boutons du message privé. Seul l'auteur le reçoit, et Discord garantit l'identifiant du bouton."""
        serveur, salon, message = (int(x) for x in adresse.split(":"))
        nom = nom_image(image_de(inter.message)) or "rapport.jpg"  # « .png » avant les rapports sur papier
        if suite != "oui":
            await inter.response.edit_message(view=vue_rapport(adresse, *(
                ("## Supprimer ce rapport ?\nIl disparaîtra du Discord pour tout le monde.", True)
                if suite == "demande" else ("## Rapport envoyé",)), nom=nom))
            return
        await inter.response.defer()
        guild, texte = self.get_guild(serveur), None
        lieu = guild and guild.get_channel(salon)
        if guild:
            try:
                if lieu:
                    await lieu.get_partial_message(message).delete()
            except discord.NotFound:
                pass  # déjà supprimé, par un double clic ou par le staff
            except discord.HTTPException as e:
                print(f"Rapport non supprimé sur {guild.name} : {e}")
                texte = "## Le rapport n'a pas pu être supprimé\nRéessaie, ou préviens le staff."
        else:
            texte = "## Le rapport n'a pas pu être supprimé\nLe bot n'est plus sur ce serveur."
        if texte:
            await inter.edit_original_response(view=vue_rapport(adresse, texte, True, nom))
            return
        await self.oublier_rapports(serveur, {message})
        qui = (serveur, inter.user.id)
        self.rapports.pop(qui, None)  # il peut en refaire un tout de suite
        ancien = self.deposes.pop(message, None)
        if ancien:
            garder(self.brouillons, qui, ancien)
        await inter.edit_original_response(attachments=[], view=page(
            ui.TextDisplay("## Rapport supprimé" + ("\nCe que tu avais écrit est gardé." if ancien else "")),
            ui.ActionRow(ui.Button(label="Refaire le rapport", url=self.lien_rapport(guild)))))

    async def envoyer_rapport(self, guild, salon, membre, r):
        siennes = [e for e in equipes_de(self, guild) if membre in e.membres]
        avatar, icone = await asyncio.gather(self.image(membre.display_avatar), self.image(guild.icon))
        return await self.envoyer_papier(
            guild, salon, "rapport",
            lambda n: papiers.rapport(r, n, membre.display_name, avatar,
                                      siennes[0].insigne if siennes else None, icone, guild.name,
                                      siennes[0].nom if siennes else "", self.service.code),
            f"Rapport de {membre.display_name} : {r.get('contrevenant') or r.get('nature')}",
            ui.TextDisplay(f"Rapport de {membre.mention}"))

    async def refaire_rapports(self):
        """Passe une fois sur papier les rapports de l'ancien dessin. Chaque message est modifié sur
        place : rien n'est supprimé, et le bouton de suppression de l'auteur marche toujours."""
        for g in list(self.guilds):
            c = self.base.conf(g.id)
            salon = g.get_channel(c.get("rapport", {}).get("arrivee") or 0)
            if c.get("papier") == 2 or not salon or self.en_pause(g):
                continue
            try:
                miens = [m async for m in salon.history(limit=2000) if m.author.id == self.user.id]
                anciens = [m for m in miens if nom_image(image_de(m)) == "rapport.png"]
                icone, rates = await self.image(g.icon), 0
                for n, m in enumerate(reversed(anciens)):
                    try:
                        await self.refaire_rapport(g, m, n, icone)
                    except (discord.NotFound, ValueError):  # supprimé entre-temps, ou autre image
                        continue
                    except Exception as e:
                        rates += 1
                        print(f"Rapport {m.id} non refait : {type(e).__name__} {e}")
                    await asyncio.sleep(PAUSE_RAPPORTS)
                print(f"Rapports refaits sur {g.name} : {len(anciens) - rates} sur {len(anciens)}, "
                      f"{len(miens)} messages du bot dans le salon")
                if not rates:
                    c["papier"] = 2
                    await self.base.sauver(g.id)
            except Exception as e:  # réessayé au prochain démarrage
                print(f"Rapports non refaits sur {g.name} : {type(e).__name__} {e}")

    async def refaire_rapport(self, guild, message, n, icone):
        media = image_de(message)
        texte = next(x.content for x in composants(message) if isinstance(x, discord.TextDisplay))
        qui = int(re.search(r"<@!?(\d+)>", texte)[1])
        auteur = guild.get_member(qui) or await self.fetch_user(qui)
        ancienne, avatar = await asyncio.gather(self.http.get_from_cdn(media.url), self.image(auteur.display_avatar))
        async with self.site.dessins:
            image = await asyncio.to_thread(
                papiers.reimprimer, ancienne, message.id, n, auteur.display_name, avatar, icone, guild.name,
                self.service.code, message.created_at.date())
        await message.edit(attachments=[discord.File(image, "rapport.jpg")], allowed_mentions=MUET, view=page(
            ui.MediaGallery(discord.MediaGalleryItem("attachment://rapport.jpg",
                                                     description=f"Rapport de {auteur.display_name}"[:256])),
            ui.TextDisplay(texte)))

    async def planches(self, guild):
        liste = equipes_de(self, guild)
        uniques = list({m.id: m for e in liste for m in e.membres}.values())
        images = await asyncio.gather(*(self.image(m.display_avatar) for m in uniques))
        avatars = {m.id: i for m, i in zip(uniques, images)}
        place = {e.id: i for i, e in enumerate(liste)}
        dessin = [rendu.Equipe(e.nom, [rendu.Membre(m.display_name, avatars[m.id])
                                       for m in e.membres],
                               e.insigne, e.profondeur, place.get(e.parent_id)) for e in liste]
        return await asyncio.to_thread(rendu.organigramme, dessin, await self.image(guild.icon),
                                       guild.name, len(uniques),
                                       self.base.conf(guild.id).get("titre", ""), self.service.theme)

    async def on_member_update(self, avant, apres):
        if apres.id in suivis(self, apres.guild) and (
                avant.display_name != apres.display_name
                or avant.display_avatar != apres.display_avatar):
            self.programmer(apres.guild)

    async def on_user_update(self, avant, apres):
        for guild in apres.mutual_guilds:
            if apres.id in suivis(self, guild):
                self.programmer(guild)

    async def on_member_remove(self, membre):
        if membre.id in suivis(self, membre.guild):
            self.programmer(membre.guild)

    # Un rapport supprimé dans Discord par le staff quitte aussi la carte et le casier.

    async def oublier_rapports(self, serveur, messages):
        try:
            await self.base.oublier_rapports(serveur, set(messages))
        except Exception as e:  # retiré plus tard, quand quelqu'un l'ouvrira
            print(f"Rapport non oublié : {type(e).__name__} {e}")

    async def on_raw_message_delete(self, x):
        if x.guild_id and x.channel_id == (self.base.conf(x.guild_id).get("rapport") or {}).get("arrivee"):
            await self.oublier_rapports(x.guild_id, {x.message_id})

    async def on_raw_bulk_message_delete(self, x):
        if x.guild_id and x.channel_id == (self.base.conf(x.guild_id).get("rapport") or {}).get("arrivee"):
            await self.oublier_rapports(x.guild_id, x.message_ids)

    async def image_rapport(self, guild, salon, message):
        """L'adresse de l'image du rapport, None si on ne peut pas la lire. LookupError : supprimé."""
        lieu = guild.get_channel(salon)
        if not lieu:
            return None
        try:
            media = image_de(await lieu.fetch_message(message))
        except discord.NotFound:
            raise LookupError
        except discord.HTTPException:
            return None
        return media.url if media else None

    def lien_rapport(self, guild):
        return f"{self.site.url}/rapport/{guild.id}{self.site.suffixe(self.service)}"

    # Les boutons sont reconnus par leur identifiant : ils survivent aux redémarrages.

    async def on_interaction(self, inter):
        if inter.type is not discord.InteractionType.component:
            return
        action = (inter.data or {}).get("custom_id", "")
        # Ces deux boutons marchent aussi en message privé, où il n'y a pas de serveur.
        if action.startswith("gn:retrait:"):
            _, _, suite, adresse = action.split(":", 3)
            return await self.supprimer_rapport(inter, suite, adresse)
        if action.partition(":")[2].partition(":")[0] == "rapport":
            guild = inter.guild or self.get_guild(int(action.split(":")[2]))
            if not guild:
                await inter.response.send_message("Le bot n'est plus sur ce serveur.", ephemeral=True)
            else:  # un bouton posté avant que le rapport passe sur le site
                await inter.response.send_message(ephemeral=True, view=page(
                    ui.TextDisplay("Le rapport se remplit maintenant sur le site."),
                    ui.ActionRow(ui.Button(label="Faire un rapport", url=self.lien_rapport(guild)))))
            return
        if not inter.guild:
            return
        valeurs = (inter.data or {}).get("values", [])
        if action == "gn:equipe":
            await inter.response.send_message(view=vue_equipe(self, inter.guild), ephemeral=True)
        elif action == "gn:moi":
            await envoyer_fiche(inter, inter.user)
        elif action == "gn:pole" and valeurs:
            await inter.response.send_message(view=vue_une(self, inter.guild, valeurs[0]), ephemeral=True)
        elif action == "gn:fiche" and valeurs:
            membre = inter.guild.get_member(int(valeurs[0]))
            if membre:
                await envoyer_fiche(inter, membre)
            else:
                await inter.response.send_message("Cette personne n'est plus sur le serveur.",
                                                  ephemeral=True)


# ---------------------------------------------------------------- messages

def page(*elements):
    vue = ui.LayoutView(timeout=None)
    vue.add_item(ui.Container(*elements))
    return vue


def garder(memoire, cle, valeur):
    """Range une valeur dans une petite mémoire, où les plus anciennes laissent la place."""
    memoire.pop(cle, None)
    if len(memoire) >= 500:
        memoire.pop(next(iter(memoire)))
    memoire[cle] = valeur


def composants(message):
    """Tous les éléments d'un message, même rangés dans un cadre."""
    pile = list(getattr(message, "components", None) or ())
    while pile:
        x = pile.pop(0)
        yield x
        pile[:0] = getattr(x, "children", None) or ()


def image_de(message):
    return next((x.items[0].media for x in composants(message)
                 if isinstance(x, discord.MediaGalleryComponent) and x.items), None)


def nom_image(media):
    return media.url.split("?")[0].rsplit("/", 1)[-1] if media else ""


def vue_rapport(adresse, texte, confirmer=False, nom="rapport.jpg"):
    """Le reçu d'un rapport, avec de quoi le supprimer. `adresse` : serveur:salon:message.
    `nom` : l'image déjà dans le message."""
    bouton = lambda nom, suite, style: ui.Button(label=nom, style=style, custom_id=f"gn:retrait:{suite}:{adresse}")
    rouge, gris = discord.ButtonStyle.danger, discord.ButtonStyle.secondary
    return page(
        ui.TextDisplay(texte if confirmer else f"{texte}\nTu t'es trompé ? Tu peux le supprimer."),
        ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{nom}")),
        ui.ActionRow(*((bouton("Oui, supprimer", "oui", rouge), bouton("Garder", "garder", gris)) if confirmer
                       else (bouton("Supprimer le rapport", "demande", rouge),))))


def mentions(membres, limite):
    """Liste de mentions qui ne dépasse jamais la limite de texte."""
    texte = ""
    for i, m in enumerate(membres):
        ajout = (", " if texte else "") + m.mention
        if len(texte) + len(ajout) > limite:
            return f"{texte} et {len(membres) - i} de plus"
        texte += ajout
    return texte or "*Vacant*"


async def construire(bot, guild):
    liste = equipes_de(bot, guild)
    planches = await bot.planches(guild)
    fichiers = [discord.File(p, f"effectifs-{i}.png") for i, p in enumerate(planches, 1)]
    # Une galerie par planche : chaque image prend toute la largeur du message.
    galeries = [ui.MediaGallery(discord.MediaGalleryItem(
        f"attachment://{f.filename}",
        description=f"Effectifs de {guild.name}, planche {i} sur {len(fichiers)}"[:256]))
        for i, f in enumerate(fichiers, 1)]
    choix = ui.Select(custom_id="gn:pole", placeholder="Voir une équipe", options=[
        discord.SelectOption(label=e.nom[:100], value=e.id,
                             description=pluriel(len(e.membres), "membre") if e.membres else "Vacant")
        for e in liste])
    vue = page(
        *galeries,
        ui.Separator(visible=False),
        ui.ActionRow(
            ui.Button(label="Tous les membres", custom_id="gn:equipe",
                      style=discord.ButtonStyle.primary),
            ui.Button(label="Ma fiche", custom_id="gn:moi")),
        ui.ActionRow(choix),
        ui.ActionRow(ui.UserSelect(custom_id="gn:fiche", placeholder="Voir la fiche d'un membre")),
    )
    return vue, fichiers


def vue_equipe(bot, guild):
    liste = equipes_de(bot, guild)
    if not liste:
        return page(ui.TextDisplay("Aucune équipe pour le moment."))
    # Discord limite un message à 4000 caractères au total.
    place = max(3700 // len(liste) - 90, 45)
    texte = "\n\n".join(f"**{e.nom}**\n{mentions(e.membres, place)}" for e in liste)
    return page(ui.TextDisplay("## Tous les membres\n" + texte[:3900]))


def vue_une(bot, guild, ident):
    liste = equipes_de(bot, guild)
    e = next((e for e in liste if e.id == ident), None)
    if not e:
        return page(ui.TextDisplay("Cette équipe n'existe plus."))
    details = [pluriel(len(e.membres), "membre")]
    if e.parent:
        details.append(f"Sous les ordres de **{e.parent.nom}**")
    dessous = [x.nom for x in liste if x.parent is e]
    if dessous:
        details.append("Dirige " + ", ".join(f"**{n}**" for n in dessous)[:900])
    return page(ui.TextDisplay(f"## {e.nom}\n" + "\n".join(details)),
                ui.Separator(), ui.TextDisplay(mentions(e.membres, 2500)))


async def envoyer_fiche(inter, membre):
    await inter.response.defer(ephemeral=True, thinking=True)
    bot = inter.client
    siennes = [e for e in equipes_de(bot, inter.guild) if membre in e.membres]
    equipe = siennes[0] if siennes else None
    chef = equipe.parent if equipe else None
    arrivee = membre.joined_at.strftime("%d/%m/%Y") if membre.joined_at else "Inconnue"
    png = await asyncio.to_thread(
        rendu.carte, membre.display_name, equipe.nom if equipe else "Sans équipe",
        equipe.insigne if equipe else None, rendu.propre(chef.nom) if chef else "Personne",
        await bot.matricule(inter.guild, membre) or str(membre.id)[-6:], arrivee, await bot.image(membre.display_avatar),
        inter.guild.name, await bot.image(inter.guild.icon), bot.service.theme)
    texte = [membre.mention]
    if chef and chef.membres:
        texte.append(f"Supérieur direct : {mentions(chef.membres, 800)}")
    if len(siennes) > 1:
        texte.append("Aussi dans : " + ", ".join(e.nom for e in siennes[1:]))
    await inter.followup.send(
        view=page(ui.MediaGallery(discord.MediaGalleryItem("attachment://carte.png")),
                  ui.TextDisplay("\n".join(texte))),
        file=discord.File(png, "carte.png"), ephemeral=True)


# ---------------------------------------------------------------- commandes

def commandes(nom):
    """Le groupe de commandes d'un bot : chacun a son nom, pour deux bots sur un même serveur."""
    groupe = app_commands.Group(
        name=nom, description="Organigramme du serveur", guild_only=True,
        default_permissions=discord.Permissions(manage_guild=True))
    groupe.command(name="configurer", description="Ouvrir le site pour organiser les équipes")(configurer)
    groupe.command(name="publier", description="Publier les effectifs dans ce salon")(publier)
    return groupe


async def configurer(inter: discord.Interaction):
    client = inter.client
    adresse = client.site.adresse_de(client.service)
    if client.site.en_ligne:
        vue = ui.View()
        vue.add_item(ui.Button(label="Ouvrir le site", url=adresse))
        await inter.response.send_message("Connecte-toi avec Discord pour organiser les équipes.",
                                          view=vue, ephemeral=True)
        return
    # Le site tourne sur le PC du bot : seul son propriétaire peut l'ouvrir.
    app = client.application
    proprios = {m.id for m in app.team.members} if app.team else {app.owner.id}
    if inter.user.id not in proprios:
        await inter.response.send_message(
            "Le site s'ouvre sur le PC qui fait tourner le bot : demande à son propriétaire.",
            ephemeral=True)
        return
    await inter.response.send_message(
        f"Le site s'ouvre sur le PC du bot. Sinon, copie ce lien dessus :\n<{adresse}>",
        ephemeral=True)
    await client.ouvrir_site(adresse)


async def publier(inter: discord.Interaction):
    client = inter.client
    if client.en_pause(inter.guild):
        await inter.response.send_message("Le bot est en pause sur ce serveur.", ephemeral=True)
        return
    if not client.base.conf(inter.guild.id).get("equipes"):
        await inter.response.send_message(f"Crée d'abord une équipe avec `/{client.service.commande} configurer`.",
                                          ephemeral=True)
        return
    await inter.response.defer(ephemeral=True, thinking=True)
    try:
        await client.publier(inter.guild, inter.channel)
    except discord.Forbidden:
        await inter.followup.send("Je n'ai pas le droit d'écrire ou d'envoyer des images ici.")
        return
    await inter.followup.send("Effectifs publiés. Le message suit les changements du site.")


# ---------------------------------------------------------------- démarrage

def apercu():
    noms = ["Alex Martin", "Sam Robert", "Lou Petit", "Noa Durand", "Eden Leroy", "Max Moreau",
            "Charlie Simon", "Jo Laurent", "Ange Michel"]
    schema = [("Général de gendarmerie", 1, 0, None), ("Colonel GIGN", 1, 1, 0),
              ("Lieutenant GIGN", 2, 2, 1), ("Membre GIGN", 4, 3, 2),
              ("Capitaine de brigade", 1, 1, 0), ("Gendarme", 9, 2, 4), ("Élève", 0, 2, 4)]
    liste = [rendu.Equipe(n, [rendu.Membre(x) for x in noms[:k]], None, p, parent)
             for n, k, p, parent in schema]
    sortie = DOSSIER / "apercu"
    sortie.mkdir(exist_ok=True)
    for i, planche in enumerate(rendu.organigramme(liste, None, "Gendarmerie Golden RP", 14), 1):
        (sortie / f"effectifs-{i}.png").write_bytes(planche.read())
    (sortie / "carte.png").write_bytes(
        rendu.carte("Alex Martin", "Colonel GIGN", insignes.trouver("barre5", ""), "Général de gendarmerie", "482913",
                    "14/03/2026", unite="Gendarmerie Golden RP").read())
    print(f"Aperçus créés dans {sortie}")


async def faire_tourner(site, bot, token):
    """Garde un bot connecté. Une limite temporaire de Discord n'arrête ni le site ni l'autre bot."""
    attente = 30
    while True:
        try:
            await bot.start(token)
            return
        except discord.HTTPException as e:
            if isinstance(e, discord.LoginFailure) or e.status not in (429, 500, 502, 503, 504):
                raise
            # Adresse partagée temporairement limitée par Discord : on patiente.
            print(f"Discord indisponible ({e.status}), nouvel essai dans {attente} s", flush=True)
            await bot.close()
            await asyncio.sleep(attente)
            attente = min(attente * 2, 900)
            # Un client fermé ne se rouvre pas : on en prend un neuf, le site continue.
            bot = site.brancher(Bot(bot.base, bot.service))


async def second_bot(site, base, service, token):
    """Un bot en plus. S'il ne démarre pas, la raison s'affiche sur le site et l'autre continue."""
    while True:
        bot = None
        try:
            bot = site.brancher(Bot(await base.annexe(service.table), service))
            await faire_tourner(site, bot, token)
            return
        except discord.LoginFailure:
            souci, encore = f"Discord refuse le token, vérifie {service.variable}", False
        except discord.PrivilegedIntentsRequired:
            souci, encore = "Active « Server Members Intent » dans le portail Discord, onglet Bot", True
        except Exception as e:
            souci, encore = f"Le bot ne démarre pas ({type(e).__name__})", True
            print(f"{service.nom} : {type(e).__name__} {e}", flush=True)
        print(f"{service.nom} : {souci}", flush=True)
        site.soucis[service.code] = souci
        if bot:
            await site.moteurs[service.code].close()
        if not encore:
            return
        await asyncio.sleep(60)  # l'autorisation manquante a pu être activée entre-temps


async def principal(token):
    """Lance le site puis les bots. Le site répond même si Discord tarde à accepter la connexion."""
    boucle = asyncio.get_running_loop()
    tache = asyncio.current_task()
    if os.name != "nt":  # Render envoie SIGTERM avant d'arrêter le service
        boucle.add_signal_handler(signal.SIGTERM, tache.cancel)
    base = Base()
    await base.ouvrir()
    site = Site(Bot(base))
    await site.demarrer()
    autres = []
    for service in services.SERVICES.values():
        if service is not services.GENDARMERIE:
            jeton = token_environnement(service.variable) or lire_token(service.variable)
            if jeton:
                autres.append(asyncio.create_task(second_bot(site, base, service, jeton)))
    try:
        await faire_tourner(site, site.principal, token)
    finally:
        for t in autres:
            t.cancel()
        await asyncio.gather(*autres, return_exceptions=True)
        for bot in site.moteurs.values():
            await bot.close()
        await site.arreter()
        await base.fermer()


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)  # chaque ligne arrive tout de suite dans le journal
    if "--apercu" in sys.argv:
        apercu()
        sys.exit()
    try:
        asyncio.run(principal(preparer()))
    except (KeyboardInterrupt, EOFError, asyncio.CancelledError):
        print("\nArrêt.")
    except urllib.error.URLError as e:
        sys.exit(f"Impossible de joindre Discord : {e}")
    except discord.LoginFailure:
        sys.exit("Discord refuse ce token. Vérifie DISCORD_TOKEN, ou lance « bot.py --token ».")
    except discord.PrivilegedIntentsRequired:
        sys.exit(f"Active « Server Members Intent » dans l'onglet Bot : {PORTAIL}")
