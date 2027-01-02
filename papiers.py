"""Papiers de service : le mandat rempli par le staff et le rapport d'intervention rempli par
n'importe quel membre. Ici, la vérification de ce qui arrive du site et le dessin des feuilles."""
import io
import math
import random
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

import insignes
import rendu
from formulaires import ligne, paragraphe

TYPES = {"descente": "Mandat de descente", "perquisition": "Mandat de perquisition",
         "arret": "Mandat d'arrêt", "amener": "Mandat d'amener", "recherche": "Mandat de recherche"}
MESURES = {"force": "Entrer de force dans les lieux", "fouille": "Fouiller les personnes présentes",
           "saisie": "Saisir armes, stupéfiants et argent", "interpeller": "Interpeller les suspects",
           "vehicules": "Fouiller et saisir les véhicules"}
MOIS = ("janvier février mars avril mai juin juillet août septembre octobre novembre décembre").split()

# Les questions du rapport de chaque service, au même format que celles des formulaires.
RAPPORTS = {"gendarmerie": [
    {"id": "date", "type": "date", "titre": "Date", "requis": True},
    {"id": "heure", "type": "heure", "titre": "Heure", "requis": True},
    {"id": "matricule", "type": "court", "titre": "Ton matricule", "requis": True, "max": 20},
    {"id": "contrevenant", "type": "court", "titre": "Nom de la personne sanctionnée", "requis": True, "max": 60},
    {"id": "amende", "type": "nombre", "titre": "Montant de l'amende, en euros", "requis": False,
     "max": 999999999},
    {"id": "lieu", "type": "court", "titre": "Précision sur le lieu", "requis": False, "max": 60},
    {"id": "faits", "type": "long", "titre": "Ce qu'il s'est passé", "requis": False, "max": 900},
], "pompiers": [
    {"id": "date", "type": "date", "titre": "Date", "requis": True},
    {"id": "heure", "type": "heure", "titre": "Heure", "requis": True},
    {"id": "nature", "type": "court", "titre": "Type d'intervention", "requis": True, "max": 60},
    {"id": "lieu", "type": "court", "titre": "Précision sur le lieu", "requis": False, "max": 60},
    {"id": "victimes", "type": "court", "titre": "Victimes et leur état", "requis": False, "max": 160},
    {"id": "faits", "type": "long", "titre": "Ce qu'il s'est passé", "requis": True, "max": 900},
]}
# La carte du jeu, découpée en secteurs comme un plan : A à J en largeur, 1 à 6 en hauteur.
CARTE, COLONNES, RANGEES = Path(__file__).parent / "site" / "carte.jpg", "ABCDEFGHIJ", 6


def maintenant():
    """L'heure en France : l'hébergeur vit à l'heure universelle."""
    try:
        zone = ZoneInfo("Europe/Paris")
    except KeyError:  # fuseaux absents de la machine
        zone = timezone(timedelta(hours=1))
    return datetime.now(zone)


def aujourdhui():
    return maintenant().date()


def en_lettres(iso):
    d = date.fromisoformat(iso)
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def jour_heure(brut):
    jour, heure = str(brut.get("date") or ""), str(brut.get("heure") or "")
    try:
        jour = date.fromisoformat(jour).isoformat()
    except ValueError:
        raise ValueError("Choisis une date")
    try:
        heure = datetime.strptime(heure[:5], "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("Choisis une heure")
    return jour, heure


def matricule(texte):
    """Le matricule écrit dans un message, ou None s'il n'y en a pas un seul de clair."""
    texte = re.sub(r"<[^>]*>|https?://\S+", " ", texte)  # mentions, emojis et liens
    trouves = set(re.findall(r"matric\w*[^\d\n]{0,12}([0-9]{1,8})(?![0-9])", texte, re.I))
    if not trouves and len(texte) <= 80:
        trouves = set(re.findall(r"(?<![0-9])[0-9]{1,8}(?![0-9])", texte))
    return trouves.pop() if len(trouves) == 1 else None


def secteur(x, y):
    return f"{COLONNES[min(int(x * len(COLONNES)), len(COLONNES) - 1)]}{min(int(y * RANGEES), RANGEES - 1) + 1}"


def endroit(brut):
    """Le point touché sur la carte, de 0 à 1 dans chaque sens."""
    try:
        x, y = (float(brut[k]) for k in ("x", "y"))
    except (TypeError, KeyError, ValueError):
        raise ValueError("Touche la carte pour montrer où ça s'est passé")
    if not (0 <= x <= 1 and 0 <= y <= 1):  # refuse aussi « nan »
        raise ValueError("Touche la carte pour montrer où ça s'est passé")
    return {"x": round(x, 4), "y": round(y, 4)}


def valider_rapport(brut, service="gendarmerie"):
    if not isinstance(brut, dict):
        raise ValueError("Format inattendu")
    r = {}
    r["date"], r["heure"] = jour_heure(brut)
    r["point"] = endroit(brut.get("point"))
    for q in RAPPORTS[service]:
        if q["type"] in ("court", "long"):
            v = str(brut.get(q["id"]) or "")
            if len(v) > q["max"]:
                raise ValueError(f"Réponse trop longue : {q['titre']}")
            r[q["id"]] = (ligne if q["type"] == "court" else paragraphe)(v, q["max"])
            if q["requis"] and not r[q["id"]]:
                raise ValueError(f"Il manque une réponse : {q['titre']}")
    if service != "gendarmerie":
        return r
    amende = str(brut.get("amende") or "").strip()
    if amende and not (amende.isascii() and amende.isdigit() and int(amende) <= 999999999):
        raise ValueError("Écris le montant de l'amende avec des chiffres seulement")
    r["amende"] = int(amende or 0)
    return r


def valider_mandat(brut, brouillon=False):
    """`brouillon` : pour l'aperçu en direct, les champs vides sont acceptés."""
    if not isinstance(brut, dict) or brut.get("type") not in TYPES:
        raise ValueError("Format inattendu")
    m = {"type": brut["type"]}
    champs = {"cible": ("Écris qui est visé", 70), "lieu": ("Écris le lieu", 90),
              "unite": ("Écris l'unité engagée", 60), "signataire": ("Écris le nom du signataire", 40),
              "fonction": ("Écris la fonction du signataire", 60)}
    for cle, (manque, maxi) in champs.items():
        m[cle] = ligne(brut.get(cle), maxi)
        if not m[cle] and not brouillon:
            raise ValueError(manque)
    m["motif"] = paragraphe(brut.get("motif"), 900)
    if not m["motif"] and not brouillon:
        raise ValueError("Écris le motif")
    try:
        m["date"], m["heure"] = jour_heure(brut)
    except ValueError:
        if not brouillon:
            raise
        m["date"], m["heure"] = "", ""
    mesures = brut.get("mesures")
    m["mesures"] = [k for k in MESURES if isinstance(mesures, list) and k in mesures]
    return m


# ---------------------------------------------------------------- la feuille

L, MARGE = 1240, 118
NOIR, GRIS, TAMPON, REGLE = (28, 28, 32), (96, 96, 102), (38, 52, 132), (190, 188, 180)
POLICES = {"titre": "Tinos-Bold.ttf", "texte": "Tinos-Regular.ttf", "frappe": "Courier-Regular.ttf",
           "frappe-gras": "Courier-Bold.ttf", "signature": "Signature.ttf"}


def lisible(texte):
    """Retire ce qu'aucune de nos polices ne sait dessiner (emojis, polices fantaisie)."""
    texte = unicodedata.normalize("NFKC", texte)
    return "".join(c for c in texte if c == "\n" or ord(c) < 0x2500
                   and unicodedata.category(c)[0] in "LNPZMS").strip()


class Papier:
    """Ce qui rend chaque feuille unique. Les listes ont des longueurs différentes : deux papiers qui
    se suivent ne partagent ni leur table, ni leurs plis, ni leur attache. Le reste est tiré au sort."""
    TEINTES = (251, 250, 246), (248, 244, 231), (243, 234, 211), (240, 239, 234)
    TABLES = "ardoise", "noyer", "cuir", "chene", "tole"
    PLIS = "trois", "froisse", "deux", "coin", "croix", "lettre"
    ATTACHES = "trombone", "trous", "agrafe", "scotch", "rien", "punaise", "trombone"
    TRACES = "cafe", "rien", "gouttes", "jauni", "rien", "pouce", "cafe", "rien", "jauni"

    def __init__(self, graine, n):
        self.alea = a = random.Random(graine)
        decal = random.Random(str(graine).split("|")[0]).randrange(900)  # chaque serveur a sa suite
        self.table, self.pli, self.attache, self.trace = (
            liste[(n + decal) % len(liste)] for liste in (self.TABLES, self.PLIS, self.ATTACHES, self.TRACES))
        un, deux = a.sample(self.TEINTES, 2)
        part = a.random()
        self.teinte = tuple(round(x + (y - x) * part) for x, y in zip(un, deux))
        self.angle = a.choice((-1, 1)) * a.uniform(.5, 1.7)


def papier(serveur, genre, numero):
    """Le même document redonne la même feuille : l'aperçu du mandat est celui qui part."""
    return Papier(f"{serveur}|{genre}|{numero}", int(re.sub(r"\D", "", str(numero))[-9:] or 0))


class Feuille:
    """Une page dessinée à l'échelle `k` : petite pour l'aperçu, pleine taille pour Discord."""

    def __init__(self, hauteur, k, pap):
        self.k, self.h = k, hauteur
        self.img = Image.new("RGB", (round(L * k), round(hauteur * k)), pap.teinte)
        self.d = ImageDraw.Draw(self.img)

    @staticmethod
    def police(genre, taille, mot=""):
        latin = all(ord(c) < 0x180 or 0x2000 <= ord(c) <= 0x206F or c == "€" for c in mot)
        connu = latin and not any(0x100 <= ord(c) < 0x180 and c not in "œŒŸ" for c in mot)
        fichier = insignes.POLICES / POLICES[genre] if connu else insignes.police_pour(mot)
        return ImageFont.truetype(str(fichier), max(1, round(taille)))

    def ecrire(self, x, y, mot, genre, taille, couleur=NOIR, ancre="ls"):
        self.d.text((x * self.k, y * self.k), mot, font=self.police(genre, taille * self.k, mot),
                    fill=couleur, anchor=ancre)

    def trait(self, x0, y0, x1, y1, ep=2, couleur=NOIR):
        self.d.rectangle((x0 * self.k, y0 * self.k, x1 * self.k, max(y0 * self.k, y1 * self.k + ep * self.k - 1)),
                         fill=couleur)


def largeur(mot, genre, taille):
    return Feuille.police(genre, taille, mot).getlength(mot)


def couper(texte, genre, taille, place):
    return rendu.couper(texte, lambda t: largeur(t, genre, taille), place)


def tapuscrit(texte, place):
    """Un long texte tapé à la machine. Des centaines de retours à la ligne feraient une page sans fin."""
    texte = lisible(texte)
    res = couper(texte, "frappe", 27, place)
    return res if len(res) <= 36 else couper(" ".join(texte.split()), "frappe", 27, place)


def encre(masque, couleur, force):
    """Encre de tampon : inégale, avec des manques, comme sur du vrai papier."""
    bruit = Image.effect_noise((max(2, masque.width // 3), max(2, masque.height // 3)), 90)
    bruit = bruit.resize(masque.size, Image.BILINEAR).point(lambda v: min(255, max(0, (v - 40) * 4)))
    nuage = Image.effect_noise((6, 6), 70).resize(masque.size, Image.BICUBIC).point(
        lambda v: min(255, max(110, v + 70)))
    a = ImageChops.multiply(ImageChops.multiply(masque, bruit), nuage).point(lambda v: int(v * force))
    calque = Image.new("RGBA", masque.size, couleur + (0,))
    calque.putalpha(a)
    return calque


def tampon(tour, centre, jour, k):
    """Tampon rond : le nom du serveur sur le tour, la date au milieu."""
    t = round(300 * k)
    m, c = Image.new("L", (t, t), 0), t / 2
    d = ImageDraw.Draw(m)
    for r, ep in ((.49, 5), (.46, 2), (.315, 2)):
        d.ellipse((c - r * t, c - r * t, c + r * t, c + r * t), outline=255, width=max(1, round(ep * k)))
    police, mot = None, tour.upper()
    for taille in range(30, 11, -1):
        police = Feuille.police("titre", taille * k, mot)
        if police.getlength(mot) <= 2 * math.pi * .365 * t * .86:
            break
    espace, rayon = 2 * k, .388 * t
    total = sum(police.getlength(x) + espace for x in mot)
    angle = -total / rayon / 2
    for x in mot:
        pas = (police.getlength(x) + espace) / rayon
        case = Image.new("L", (round(60 * k) + 2,) * 2, 0)
        ImageDraw.Draw(case).text((case.width / 2, case.height / 2), x, font=police, fill=255, anchor="mm")
        case = case.rotate(-math.degrees(angle + pas / 2), Image.BICUBIC)
        px, py = c + rayon * math.sin(angle + pas / 2), c - rayon * math.cos(angle + pas / 2)
        m.paste(255, (round(px - case.width / 2), round(py - case.height / 2)), case)
        angle += pas
    d.text((c, c - 26 * k), centre, font=Feuille.police("titre", 54 * k), fill=255, anchor="mm")
    d.text((c, c + 24 * k), jour, font=Feuille.police("titre", 25 * k), fill=255, anchor="mm")
    return m


def rond(f, icone, ecusson, x, y, diam):
    """Le logo du serveur, imprimé en rond ; celui du bot à défaut."""
    t = round(diam * f.k)
    logo = rendu.ouvrir(icone, t) or rendu.ouvrir(ecusson.read_bytes(), t)
    masque = Image.new("L", (t * 2, t * 2), 0)
    ImageDraw.Draw(masque).ellipse((0, 0, t * 2 - 1, t * 2 - 1), fill=255)
    f.img.paste(logo, (round(x * f.k), round(y * f.k)), masque.resize((t, t), Image.LANCZOS))


def cacheter(f, pap, tour, centre, couleur, x, y, jour=None):
    """Un coup de tampon, jamais posé ni encré pareil."""
    a = pap.alea
    cachet = tampon(tour[:44], centre, (jour or aujourdhui()).strftime("%d.%m.%Y"), f.k).rotate(
        a.uniform(-24, 18), Image.BICUBIC, expand=True)
    calque = encre(cachet, couleur, a.uniform(.66, .9))
    f.img.paste(calque, (round((x + a.uniform(-26, 26)) * f.k), round((y + a.uniform(-18, 18)) * f.k)), calque)


def signer(f, pap, nom, x, y, place):
    """La signature au stylo, centrée sur (x, y)."""
    k, taille = f.k, 150
    while taille > 60 and largeur(nom, "signature", taille) > place:
        taille -= 6
    griffe = Image.new("L", (round((place + 150) * k), round(260 * k)), 0)
    ImageDraw.Draw(griffe).text((griffe.width / 2, griffe.height / 2), nom, fill=255, anchor="mm",
                                font=f.police("signature", taille * k, nom), stroke_width=round(k))
    griffe = griffe.rotate(pap.alea.uniform(2, 8), Image.BICUBIC)
    f.img.paste(pap.alea.choice(((24, 30, 74), (20, 44, 120), (30, 30, 36))),
                (round(x * k - griffe.width / 2), round(y * k - griffe.height / 2)),
                griffe.point(lambda v: int(v * .92)))


# ---------------------------------------------------------------- le mandat

def mandat(m, numero, serveur, icone=None, k=1.0):
    """Le mandat en photo : feuille tapée à la machine, signée et tamponnée, posée sur un bureau."""
    alea, pap = random.Random(numero), papier(serveur, "mandat", numero)
    place = L - 2 * MARGE
    serveur = lisible(serveur) or "Gendarmerie"
    motif = tapuscrit(m["motif"], place)
    lignes = [(nom, couper(lisible(v) or " ", "frappe-gras", 29, place - 260)) for nom, v in (
        ("Visé", m["cible"]), ("Lieu", m["lieu"]),
        ("Date et heure", f"{en_lettres(m['date'])} à {m['heure'].replace(':', ' h ')}" if m["date"] else ""),
        ("Unité engagée", m["unite"]))]
    entree = couper(f"Nous, {lisible(m['signataire']) or '…'}, {lisible(m['fonction']) or '…'}, ordonnons "
                    f"l'exécution du présent mandat dans les conditions suivantes :", "texte", 30, place)
    mesures = [(nom, cle in m["mesures"]) for cle, nom in MESURES.items()]
    corps = (430 + 40 * len(entree) + 30 + sum(38 * len(l) + 26 for _, l in lignes) + 90 + 38 * len(motif)
             + 90 + 44 * len(mesures))
    h = max(1754, corps + 470)
    f = Feuille(h, k, pap)

    # En-tête
    rond(f, icone, rendu.ECUSSON, MARGE, 92, 128)
    f.ecrire(MARGE + 156, 142, "GENDARMERIE", "titre", 40)
    nom = serveur
    while largeur(nom, "texte", 29) > 520:
        nom = nom[:-2].rstrip("…") + "…"
    f.ecrire(MARGE + 156, 180, nom, "texte", 29)
    f.ecrire(MARGE + 156, 214, "Service judiciaire", "texte", 25, GRIS)
    f.ecrire(L - MARGE, 142, f"N° {numero}", "frappe-gras", 30, ancre="rs")
    f.ecrire(L - MARGE, 180, "Exemplaire original", "texte", 25, GRIS, "rs")
    f.trait(MARGE, 252, L - MARGE, 252, 3)
    f.trait(MARGE, 259, L - MARGE, 259, 1)
    f.ecrire(L / 2, 350, TYPES[m["type"]].upper(), "titre", 56, ancre="ms")

    y = 430
    for l in entree:
        f.ecrire(MARGE, y, l, "texte", 30)
        y += 40
    y += 30
    for nom, valeurs in lignes:
        f.ecrire(MARGE, y, nom, "texte", 28, GRIS)
        for v in valeurs:
            # La frappe n'est jamais parfaitement alignée.
            f.ecrire(MARGE + 260 + alea.uniform(-1, 1), y + alea.uniform(-1.5, 1.5), v, "frappe-gras", 29)
            y += 38
        f.trait(MARGE, y - 20, L - MARGE, y - 20, 1, REGLE)
        y += 26
    y += 24
    f.ecrire(MARGE, y, "MOTIF", "titre", 28)
    y += 46
    for l in motif:
        f.ecrire(MARGE + alea.uniform(-1, 1), y, l, "frappe", 27)
        y += 38
    y += 34
    f.ecrire(MARGE, y, "MESURES AUTORISÉES", "titre", 28)
    y += 46
    for nom, oui in mesures:
        x0, y0 = MARGE * k, (y - 22) * k
        f.d.rectangle((x0, y0, x0 + 24 * k, y0 + 24 * k), outline=NOIR, width=max(1, round(2 * k)))
        if oui:
            for a, b in (((-3, 1), (26, 25)), ((27, -2), (-2, 26))):
                f.d.line([(x0 + a[0] * k, y0 + a[1] * k), (x0 + b[0] * k, y0 + b[1] * k)],
                         fill=TAMPON, width=max(2, round(4 * k)))
        f.ecrire(MARGE + 42, y, nom, "texte", 29, NOIR if oui else GRIS)
        y += 44

    # Signature et tampon, toujours au bas de la page
    bas = h - 330
    jour = aujourdhui()
    f.ecrire(L - MARGE - 430, bas, f"Fait le {en_lettres(jour.isoformat())}", "texte", 29)
    f.ecrire(L - MARGE - 430, bas + 38, "Signature et cachet", "texte", 25, GRIS)
    cacheter(f, pap, serveur, "GN", TAMPON, L - MARGE - 790, bas - 50)
    nom = lisible(m["signataire"])
    if nom:
        signer(f, pap, nom, L - MARGE - 230, bas + 154, 470)
        f.ecrire(L - MARGE - 430, bas + 236, nom, "frappe", 24)
    f.trait(MARGE, h - 74, L - MARGE, h - 74, 1, REGLE)
    f.ecrire(MARGE, h - 44, "Document fictif, réservé au jeu de rôle", "texte", 22, GRIS)
    f.ecrire(L - MARGE, h - 44, f"{numero}, page 1 sur 1", "texte", 22, GRIS, "rs")
    return poser(f.img, k, pap)


# ---------------------------------------------------------------- le rapport

CORPS = {"gendarmerie": ("GENDARMERIE", "GN", TAMPON), "pompiers": ("SAPEURS-POMPIERS", "SP", (158, 26, 34))}


def entete_rapport(h, k, pap, service, serveur, icone):
    """Le haut du formulaire, commun aux rapports neufs et aux anciens réimprimés."""
    f, th = Feuille(h, k, pap), rendu.STYLES[service][1]
    rond(f, icone, th.ecusson, MARGE, 78, 128)
    f.ecrire(MARGE + 156, 126, CORPS[service][0], "titre", 40)
    nom = serveur
    while largeur(nom, "texte", 29) > 540:
        nom = nom[:-2].rstrip("…") + "…"
    f.ecrire(MARGE + 156, 168, nom, "texte", 29, GRIS)
    f.ecrire(MARGE, 296, "RAPPORT D'INTERVENTION", "titre", 54)
    y = 326
    for ep, c in ((9, th.drap), *((4, c) for _, _, c in th.bandes if c != rendu.FEUILLE)):
        f.trait(MARGE, y, L - MARGE, y, ep, c)
        y += ep + 3
    return f


def pied_rapport(f, numero=""):
    f.trait(MARGE, f.h - 74, L - MARGE, f.h - 74, 1, REGLE)
    f.ecrire(MARGE, f.h - 44, "Document fictif, réservé au jeu de rôle", "texte", 22, GRIS)
    if numero:
        f.ecrire(L - MARGE, f.h - 44, f"Rapport {numero}", "texte", 22, GRIS, "rs")


def photo(avatar, nom, k, pap):
    """La photo de l'auteur, tirée sur papier brillant."""
    cote, bord = round(204 * k), round(12 * k)
    im = rendu.ouvrir(avatar, cote)
    if im is None:
        im = Image.new("RGB", (cote, cote), (214, 217, 222))
        initiales = "".join(x[0] for x in nom.split()[:2]).upper()
        ImageDraw.Draw(im).text((cote / 2, cote / 2), initiales, fill=(96, 104, 120), anchor="mm",
                                font=Feuille.police("titre", 78 * k, initiales))
    tirage = Image.new("RGBA", (cote + 2 * bord,) * 2, (252, 252, 250, 255))
    tirage.paste(im, (bord, bord))
    return tirage.rotate(pap.alea.choice((-1, 1)) * pap.alea.uniform(1, 5), Image.BICUBIC, expand=True)


PLAN = 320  # hauteur de l'extrait de carte


def plan(f, pap, point, x, y, large):
    """L'extrait de carte imprimé sur le rapport, avec l'endroit entouré au feutre rouge."""
    k, a = f.k, pap.alea
    with Image.open(CARTE) as carte:
        l, h = carte.size
        cw, ch = 860, round(860 * PLAN / large)
        px, py = point["x"] * l, point["y"] * h
        cx, cy = (min(max(p - c / 2, 0), t - c) for p, c, t in ((px, cw, l), (py, ch, h)))
        vue = carte.convert("RGB").crop((round(cx), round(cy), round(cx) + cw, round(cy) + ch))
    t = (round(large * k), round(PLAN * k))
    vue = ImageEnhance.Color(vue.resize(t, Image.LANCZOS)).enhance(.62)  # une imprimante de bureau
    vue = Image.blend(vue, Image.new("RGB", t, pap.teinte), .2)
    d, e = ImageDraw.Draw(vue), t[0] / cw
    for n in range(1, len(COLONNES)):  # les limites des secteurs
        v = (n * l / len(COLONNES) - cx) * e
        d.line((v, 0, v, t[1]), fill=(236, 234, 226), width=max(1, round(k)))
    for n in range(1, RANGEES):
        v = (n * h / RANGEES - cy) * e
        d.line((0, v, t[0], v), fill=(236, 234, 226), width=max(1, round(k)))
    mx, my = (px - cx) * e, (py - cy) * e
    rayon, tour, pts = a.uniform(38, 46) * k, a.uniform(0, 6), []
    for i in range(64):  # un rond fait à la main ne se referme jamais juste
        g = tour + i / 64 * 6.9
        r = rayon * (1 + .07 * math.sin(2 * g + tour) + i / 64 * .12)
        pts.append((mx + math.cos(g) * r, my + math.sin(g) * r * .9))
    d.line(pts, fill=(206, 26, 34), width=max(2, round(6 * k)), joint="curve")
    c = 9 * k
    for s in (-1, 1):
        d.line((mx - c, my - c * s, mx + c, my + c * s), fill=(206, 26, 34), width=max(2, round(5 * k)))
    f.img.paste(vue, (round(x * k), round(y * k)))


def rapport(r, numero, auteur, avatar=None, insigne=None, icone=None, serveur="", grade="",
            service="gendarmerie", k=1.0, a_plat=False):
    """Le rapport en photo : formulaire imprimé, rempli à la machine, avec la photo de son auteur.
    `r` : un rapport vérifié. Celui des pompiers a une `nature` et des `victimes`, celui de la
    gendarmerie un `contrevenant`, une `amende` et un `matricule`."""
    serveur = lisible(serveur) or CORPS[service][0].capitalize()
    auteur = lisible(auteur) or "Sans nom"
    pap, place = papier(serveur, "rapport", numero), L - 2 * MARGE
    alea, montant = pap.alea, f"{r['amende']:,}".replace(",", " ") + " €" if r.get("amende") else "Aucune"
    quand = [("Numéro", numero, .26), ("Date", en_lettres(r["date"]), .46),
             ("Heure", r["heure"].replace(":", " h "), .28)]
    lieu = ("Lieu", ", ".join(x for x in (f"Secteur {secteur(**r['point'])}", r["lieu"]) if x), 1)
    if service == "pompiers":
        grille = [quand, [("Type d'intervention", r["nature"], 1)],
                  [("Victimes", r["victimes"] or "Aucune", 1)], [lieu]]
    else:
        grille = [quand, [("Personne sanctionnée", r["contrevenant"], .68), ("Amende", montant, .32)], [lieu]]
    rangs = []
    for n, rang in enumerate(grille):
        taille = 38 if n == 1 else 29
        cases = []
        for nom, valeur, part in rang:
            # Un montant énorme rétrécit, un nom très long passe à la ligne.
            t = taille
            while nom == "Amende" and t > 20 and largeur(montant, "frappe-gras", t) > part * place - 36:
                t -= 2
            cases.append((nom, couper(lisible(valeur) or " ", "frappe-gras", t, part * place - 36), part, t))
        rangs.append((cases, 62 + max(len(v) * (t + 9) for _, v, _, t in cases)))
    faits = tapuscrit(r["faits"], place) if r["faits"] else []
    faits += [""] * (4 - len(faits))
    h = max(1240, 372 + sum(x for _, x in rangs) + PLAN + 92 + 42 * len(faits) + 420)
    f = entete_rapport(h, k, pap, service, serveur, icone)

    y = haut = 372
    for cases, grand in rangs:
        x = MARGE
        for i, (nom, valeurs, part, t) in enumerate(cases):
            if i:
                f.d.rectangle((x * k, y * k, x * k + max(1, k), (y + grand) * k), fill=GRIS)
            f.ecrire(x + 18, y + 32, nom, "texte", 24, GRIS)
            for j, v in enumerate(valeurs):
                # La frappe n'est jamais parfaitement alignée.
                f.ecrire(x + 18 + alea.uniform(-1.5, 1.5), y + 44 + (j + 1) * (t + 5) + alea.uniform(-1.5, 1.5),
                         v, "frappe-gras", t, (178, 30, 38) if nom == "Amende" and r["amende"] else NOIR)
            x += part * place
        y += grand
        f.trait(MARGE, y, L - MARGE, y, 1, GRIS)
    plan(f, pap, r["point"], MARGE, y, place)
    y += PLAN
    f.d.rectangle((MARGE * k, haut * k, (L - MARGE) * k, y * k), outline=NOIR, width=max(1, round(3 * k)))
    y += 54
    f.ecrire(MARGE, y, "DÉROULEMENT" if service == "pompiers" else "LES FAITS", "titre", 28)
    y += 48
    for l in faits:
        f.trait(MARGE, y + 9, L - MARGE, y + 9, 1, REGLE)
        f.ecrire(MARGE + alea.uniform(-1, 1), y + alea.uniform(-.8, .8), l, "frappe", 27)
        y += 42

    # L'auteur, le tampon et la signature, toujours au bas de la page
    bas = h - 330
    x = MARGE
    if insigne:
        galon = insignes.dessiner(insigne, round(112 * k))
        f.img.paste(galon, (round(MARGE * k), round((bas + 2) * k)), galon)
        x += 134
    f.ecrire(x, bas + 24, "Rédigé par", "texte", 25, GRIS)
    y = bas + 62
    for v in couper(auteur, "frappe-gras", 29, 430 - (x - MARGE))[:2]:
        f.ecrire(x, y, v, "frappe-gras", 29)
        y += 36
    sous = lisible(grade) if service == "pompiers" else f"Matricule {lisible(r['matricule'])}"
    for v in couper(sous, "texte", 27, 430 - (x - MARGE))[:2] if sous else ():
        f.ecrire(x, y, v, "texte", 27)
        y += 32
    f.ecrire(L - MARGE, bas + 24, "Signature et cachet", "texte", 25, GRIS, "rs")
    cacheter(f, pap, serveur, *CORPS[service][1:], MARGE + 400, bas - 50)
    signer(f, pap, auteur, L - MARGE - 190, bas + 130, 380)
    pied_rapport(f, numero)
    if a_plat:
        return f.img
    return poser(f.img, k, pap, photo(avatar, auteur, k, pap))


# Ce qu'on voit sur l'affiche du bouton. Le bas de la feuille, avec la signature, est coupé.
EXEMPLE = {"date": "2027-01-02", "heure": "21:40", "lieu": "", "point": {"x": .47, "y": .52}, "matricule": "",
           "contrevenant": "Nom de la personne", "amende": 750, "nature": "Accident de la route", "victimes": "",
           "faits": "Arrivée sur place à 21 h 40. La route a été fermée dans les deux sens et les témoins ont "
                    "été entendus.\nLes véhicules ont été dégagés, puis la circulation a repris normalement. "
                    "Aucune autre personne n'a été trouvée dans le secteur.\nFin de l'intervention à 22 h 15."}


def affiche(nom_serveur, icone=None, service="gendarmerie"):
    """L'image du bouton « Faire un rapport » : la carte du jeu, un rapport posé dessus, et le
    titre sur le drap du service, coupé par son marquage."""
    th, e, l, h = rendu.STYLES[service][1], rendu.E, rendu.L, 600
    with Image.open(CARTE) as carte:
        fond = carte.convert("RGB").crop((560, 150, 1260, 512)).resize((l * e, h * e), Image.LANCZOS)
    fond = ImageEnhance.Brightness(ImageEnhance.Color(fond).enhance(.7)).enhance(.62)

    k = .74
    logo = icone or th.ecusson.read_bytes()
    page = rapport(EXEMPLE, "2027-0001", "GN", None, None, icone, nom_serveur, "", service, k, True).convert("RGBA")
    pap = papier(nom_serveur, "affiche", "1")
    attacher(page, "trombone", k, pap, 0, photo(logo, "GN", k, pap))
    page = page.rotate(-5, Image.BICUBIC, expand=True)
    x, y = l * e - page.width + 44, 72
    for decal, flou, force in ((26, 30, .6), (6, 6, .5)):
        o = Image.new("L", fond.size, 0)
        o.paste(page.getchannel("A"), (x + decal // 2, y + decal))
        fond.paste((6, 8, 12), (0, 0), o.filter(ImageFilter.GaussianBlur(flou)).point(lambda v: int(v * force)))
    fond.paste(page, (x, y), page)

    drap, masque, bas = Image.new("RGB", fond.size), Image.new("L", fond.size, 0), 430
    rendu.tissu(drap, 0, 0, l, h, th)
    large = sum(ep + vide for ep, vide, _ in th.bandes)
    ImageDraw.Draw(masque).polygon([(0, 0), ((bas + h * .42 + large) * e, 0), ((bas + large) * e, h * e), (0, h * e)],
                                   fill=255)
    rendu.bandes(drap, bas, 0, h, th=th)
    fond.paste((4, 6, 10), (0, 0), masque.filter(ImageFilter.GaussianBlur(16)).point(lambda v: int(v * .5)))
    fond.paste(drap, (0, 0), masque)
    rendu.ecusson(fond, icone, 56 + 56, 118, 112, th)
    d = ImageDraw.Draw(fond)
    rendu.ecrire(d, (56, 268), "Rapport", 74, rendu.FEUILLE)
    rendu.ecrire(d, (56, 340), "d'intervention", 74, rendu.FEUILLE)
    # Le drap se rétrécit vers le bas : le nom du serveur tient sur deux lignes au plus.
    for i, ligne in enumerate(rendu.lignes(rendu.propre(nom_serveur), 31, 415, 2)):
        rendu.ecrire(d, (56, 412 + i * 40), ligne, 31, th.clair, gras=False)
    return rendu.exporter(fond, l, h)


def reimprimer(ancienne, graine, n, auteur, avatar=None, icone=None, serveur="", service="gendarmerie",
               jour=None):
    """Un rapport de l'ancien dessin, passé sur papier. Son texte n'existe que dans l'image : on
    l'imprime tel quel, sans la bande ni l'en-tête de couleur."""
    vieux = Image.open(io.BytesIO(ancienne)).convert("RGB")
    if vieux.width != rendu.L or vieux.height < 480:
        raise ValueError("Ce n'est pas un ancien rapport")
    serveur = lisible(serveur) or CORPS[service][0].capitalize()
    auteur = lisible(auteur) or "Sans nom"
    corps = vieux.crop((rendu.X_NOM, 222, rendu.L - rendu.MARGE + 2, vieux.height - 58))
    large = L - 2 * MARGE
    corps = corps.resize((large, round(corps.height * large / corps.width)), Image.LANCZOS)
    pap = Papier(f"{serveur}|ancien|{graine}", n)
    h = max(1240, 352 + corps.height + 360)
    f = entete_rapport(h, 1.0, pap, service, serveur, icone)
    zone = (MARGE, 352, MARGE + large, 352 + corps.height)
    f.img.paste(ImageChops.multiply(f.img.crop(zone), corps), zone[:2])
    bas = h - 300
    f.ecrire(L - MARGE, bas + 24, "Signature et cachet", "texte", 25, GRIS, "rs")
    cacheter(f, pap, serveur, *CORPS[service][1:], MARGE + 380, bas - 50, jour)
    signer(f, pap, auteur, L - MARGE - 190, bas + 130, 380)
    pied_rapport(f)
    return poser(f.img, 1.0, pap, photo(avatar, auteur, 1.0, pap))


# ---------------------------------------------------------------- la photo de la feuille

def voile(img, masque, force=1.0):
    """Assombrit `img` selon un masque gris : blanc ne change rien."""
    if force < 1:
        masque = masque.point(lambda v: 255 - int((255 - v) * force))
    return ImageChops.multiply(img, Image.merge("RGB", (masque,) * 3))


def bruite(taille, sigma, plus):
    return Image.effect_noise(taille, sigma).point(lambda v: min(255, max(0, v + plus)))


def table(genre, grand, k, alea):
    """Le meuble sous la feuille."""
    l, h = grand
    if genre in ("noyer", "chene"):
        fond = Image.new("RGB", grand, (92, 62, 42) if genre == "noyer" else (176, 138, 96))
        veines = bruite((max(2, l // 400), max(2, round(h / (5 * k)))), 46, 84).resize(grand, Image.BICUBIC)
        fond = voile(fond, veines)
        d = ImageDraw.Draw(fond)
        y = alea.uniform(0, 260) * k
        while y < h:  # joints entre les planches
            d.line((0, y, l, y), fill=(34, 22, 15) if genre == "noyer" else (96, 72, 48), width=max(1, round(3 * k)))
            y += 290 * k
        return voile(fond, bruite(grand, 12, 112))
    if genre == "cuir":
        peau = bruite((round(l / (3 * k)), round(h / (3 * k))), 60, 92).resize(grand, Image.BICUBIC)
        return voile(Image.new("RGB", grand, alea.choice(((38, 66, 54), (84, 36, 34), (34, 46, 78)))), peau)
    if genre == "tole":
        return voile(Image.new("RGB", grand, (132, 138, 144)),
                     bruite((max(2, l // 300), h), 26, 106).resize(grand, Image.BILINEAR))
    return voile(Image.new("RGB", grand, (48, 52, 60)), bruite(grand, 20, 90))


def plier(page, genre, k, alea):
    """Les plis : l'un des côtés prend un peu d'ombre, l'arête marque le papier."""
    l, h = page.size
    dx, dy = {"trois": ((), (1 / 3, 2 / 3)), "deux": ((), (.5,)), "croix": ((.5,), (.5,)),
              "lettre": ((1 / 3, 2 / 3), ())}.get(genre, ((), ()))

    def profil(longueur, plis):
        ombre = Image.new("L", (longueur, 1), 255)
        for pli in plis:
            pli = pli * longueur + alea.uniform(-14, 14) * k
            for p in range(max(0, int(pli - 62 * k)), min(longueur, int(pli + 48 * k) + 1)):
                e = (p - pli) / k
                v = (205 if -1.2 <= e < 1.2 else 255 - int(16 * (1 - e / 46)) if 0 <= e < 46
                     else 255 - int(7 * (1 + e / 60)) if -60 < e < 0 else 255)
                ombre.putpixel((p, 0), min(ombre.getpixel((p, 0)), v))
        return ombre
    if dx:
        page = voile(page, profil(l, dx).resize((l, h)))
    if dy:
        page = voile(page, profil(h, dy).transpose(Image.ROTATE_270).resize((l, h)))
    if genre == "froisse":
        bosses = bruite((9, 12), 60, 96).resize((l, h), Image.BICUBIC).point(lambda v: 232 + v * 23 // 255)
        page = voile(page, bosses)
        aretes = Image.new("L", (l, h), 128)
        d = ImageDraw.Draw(aretes)
        for _ in range(11):  # lignes brisées qui traversent la page
            x, y = alea.uniform(0, l), alea.uniform(0, h)
            cap = alea.uniform(0, 2 * math.pi)
            pts = [(x, y)]
            for _ in range(alea.randint(3, 6)):
                cap += alea.uniform(-.5, .5)
                x, y = x + math.cos(cap) * 190 * k, y + math.sin(cap) * 190 * k
                pts.append((x, y))
            d.line(pts, fill=78, width=max(1, round(3 * k)))
            d.line([(a + 3 * k, b + 3 * k) for a, b in pts], fill=164, width=max(1, round(3 * k)))
        aretes = aretes.filter(ImageFilter.GaussianBlur(1.3 * k))
        page = voile(page, aretes.point(lambda v: min(255, v + 127)))
        clair = aretes.point(lambda v: max(0, v - 128) * 2)
        page = ImageChops.screen(page, Image.merge("RGB", (clair,) * 3))
    return page


def salir(page, genre, k, alea):
    """La vie du papier : café, gouttes, traces de doigt ou bords jaunis. Le texte reste lisible."""
    l, h = page.size
    if genre == "rien":
        return page
    m = Image.new("L", (l, h), 0)
    d = ImageDraw.Draw(m)
    if genre == "cafe":
        r, x, y = alea.uniform(105, 150) * k, alea.choice((.12, .88, .6)) * l, alea.uniform(.3, .97) * h
        debut = alea.uniform(0, 360)
        d.ellipse((x - r, y - r, x + r, y + r), fill=16)
        for ep, force, tour in ((9, 62, 360), (5, 110, alea.uniform(200, 320)), (12, 88, 70)):
            d.arc((x - r, y - r, x + r, y + r), debut, debut + tour, fill=force, width=max(1, round(ep * k)))
        for _ in range(4):
            a, e = alea.uniform(0, 6.28), alea.uniform(3, 9) * k
            gx, gy = x + math.cos(a) * r * 1.25, y + math.sin(a) * r * 1.25
            d.ellipse((gx - e, gy - e, gx + e, gy + e), fill=76)
        m = m.filter(ImageFilter.GaussianBlur(1.6 * k))
        teinte = (112, 66, 26)
    elif genre == "gouttes":
        for _ in range(alea.randint(5, 9)):
            x, y, e = alea.uniform(0, l), alea.uniform(0, h), alea.uniform(6, 30) * k
            d.ellipse((x - e, y - e * .9, x + e, y + e * .9), fill=22, outline=58, width=max(1, round(2 * k)))
        m = m.filter(ImageFilter.GaussianBlur(1.8 * k))
        teinte = (120, 104, 78)
    elif genre == "pouce":
        for _ in range(2):
            x, y = alea.choice((.045, .955)) * l, alea.uniform(.2, .9) * h
            for i in range(7):  # les crêtes du doigt
                a, b = (6 + i * 6) * k, (9 + i * 8) * k
                d.ellipse((x - a, y - b, x + a, y + b), outline=72, width=max(1, round(2.6 * k)))
        m = ImageChops.multiply(m, bruite((l // 4 + 1, h // 4 + 1), 70, 60).resize((l, h))).filter(
            ImageFilter.GaussianBlur(k))
        teinte = (60, 54, 50)
    else:
        m = Image.new("L", (l, h), 120)
        b = round(26 * k)
        m.paste(0, (b, b, l - b, h - b))
        m = m.filter(ImageFilter.GaussianBlur(44 * k))
        m = ImageChops.multiply(m, bruite((8, 12), 60, 90).resize((l, h), Image.BICUBIC))
        teinte = (150, 104, 46)
    sale = ImageChops.multiply(page, Image.new("RGB", (l, h), teinte))
    return Image.composite(sale, page, m)


def trombone(k):
    """Un trombone, dessiné en grand puis réduit."""
    e = 3 * k
    im = Image.new("RGBA", (round(46 * e), round(128 * e)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for c, ep, dec in (((92, 98, 108, 255), 6, 0), ((206, 211, 218, 255), 2.4, -.8)):
        w = max(1, round(ep * e))
        for x0, y0, x1, y1 in ((5, 5, 41, 41), (11, 84, 41, 114), (11, 24, 33, 46)):
            haut = y0 != 84
            d.arc([(v + dec) * e for v in (x0, y0, x1, y1)], 180 if haut else 0, 360 if haut else 180, fill=c, width=w)
        for x, y0, y1 in ((8, 23, 92), (38, 23, 99), (14, 35, 99), (30, 35, 84)):
            d.line([(x + dec) * e, y0 * e, (x + dec) * e, y1 * e], fill=c, width=w)
    return im.resize((round(46 * k), round(128 * k)), Image.LANCZOS)


def attacher(dessus, genre, k, pap, bord, tirage):
    """Ce qui tient la feuille, et la photo s'il y en a une. `dessus` : calque posé sur la page."""
    a, l = pap.alea, dessus.width

    def coller(im, x, y):
        dessus.alpha_composite(im, (max(0, round(x)), max(0, round(y))))
    cx, haut = bord + (MARGE + 560) * k, bord  # sans photo : au milieu du bord, loin du texte
    if tirage:
        x, y = l - bord - 104 * k - tirage.width, bord + 50 * k
        coller(tirage, x, y)
        cx, haut = x + tirage.width / 2 + a.uniform(-50, 50) * k, y
    if genre == "trombone" or (tirage and genre in ("rien", "trous")):
        im = trombone(k).rotate(a.uniform(-9, 9), Image.BICUBIC, expand=True)
        coller(im, cx, haut - 34 * k)
    elif genre == "agrafe":
        im = Image.new("RGBA", (round(58 * k), round(12 * k)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 2 * k, im.width, 9 * k), fill=(112, 118, 126, 255))
        d.rectangle((0, 3 * k, im.width, 5 * k), fill=(224, 228, 233, 255))
        coller(im.rotate(a.uniform(-28, 28), Image.BICUBIC, expand=True), cx, haut + 16 * k)
    elif genre == "scotch":
        im = Image.new("RGBA", (round(150 * k), round(46 * k)), (232, 220, 176, 150))
        d = ImageDraw.Draw(im)
        for i in range(5):  # bouts déchirés en dents de scie
            y = i * im.height / 5
            for x, s in ((0, 1), (im.width, -1)):
                d.polygon([(x, y), (x + s * 7 * k, y + im.height / 10), (x, y + im.height / 5)], fill=(0, 0, 0, 0))
        coller(im.rotate(a.uniform(-9, 9), Image.BICUBIC, expand=True), cx - im.width / 2, haut - 22 * k)
    elif genre == "punaise":
        e = round(40 * k)
        im = Image.new("RGBA", (e * 3, e * 3), (0, 0, 0, 0))
        d, c = ImageDraw.Draw(im), a.choice(((196, 38, 44), (34, 84, 168), (214, 160, 36)))
        d.ellipse((0, 0, e * 3 - 1, e * 3 - 1), fill=tuple(int(v * .72) for v in c) + (255,))
        d.ellipse((e * .35, e * .25, e * 2.6, e * 2.5), fill=c + (255,))
        d.ellipse((e * .8, e * .6, e * 1.4, e * 1.1), fill=(255, 255, 255, 190))
        coller(im.resize((e, e), Image.LANCZOS), cx - e / 2, haut + 8 * k)


def poser(page, k, pap, tirage=None):
    """La feuille a vécu, puis quelqu'un l'a prise en photo sur un meuble."""
    alea, (l, h) = pap.alea, page.size
    page = voile(page, bruite((l, h), 14, 118))
    page = salir(plier(page, pap.pli, k, alea), pap.trace, k, alea)
    lumiere = Image.linear_gradient("L").rotate(alea.choice((0, 90, 180, 270))).resize((l, h)).point(
        lambda v: 236 + v * 19 // 255)
    page = voile(page, lumiere)

    bord = round(58 * k)
    grand = (l + 2 * bord, h + 2 * bord)
    masque = Image.new("L", grand, 0)
    masque.paste(255, (bord, bord, bord + l, bord + h))
    fond = Image.new("RGB", grand, pap.teinte)
    fond.paste(page, (bord, bord))
    d = ImageDraw.Draw(masque)
    if pap.attache == "trous":
        for dy in (-160, 160):
            x, y, r = bord + 46 * k, bord + h / 2 + dy * k, 15 * k
            d.ellipse((x - r, y - r, x + r, y + r), fill=0)
    dessus = Image.new("RGBA", grand, (0, 0, 0, 0))
    if pap.pli == "coin":  # un coin corné, en bas : il ne cache aucun texte
        c, x, y = alea.uniform(58, 78) * k, bord + l, bord + h
        d.polygon([(x - c, y + 1), (x + 1, y - c), (x + 1, y + 1)], fill=0)
        ImageDraw.Draw(dessus).polygon([(x - c, y), (x, y - c), (x - c * .94, y - c * .94)],
                                       fill=tuple(int(v * .9) for v in pap.teinte) + (255,))
    attacher(dessus, pap.attache, k, pap, bord, tirage)
    masque, dessus = (im.rotate(pap.angle, Image.BICUBIC) for im in (masque, dessus))
    fond = fond.rotate(pap.angle, Image.BICUBIC, fillcolor=pap.teinte)
    bureau = table(pap.table, grand, k, alea)
    for decal, flou, force in ((16, 20, .55), (4, 4, .5)):
        o = ImageChops.offset(masque, round(decal * k / 2), round(decal * k)).filter(
            ImageFilter.GaussianBlur(flou * k))
        bureau.paste((8, 9, 12), (0, 0), o.point(lambda v: int(v * force)))
    bureau.paste(fond, (0, 0), masque)
    a = dessus.getchannel("A")
    o = ImageChops.offset(a, round(3 * k), round(5 * k)).filter(ImageFilter.GaussianBlur(4 * k))
    bureau.paste((8, 9, 12), (0, 0), o.point(lambda v: int(v * .42)))
    bureau.paste(dessus, (0, 0), a)
    sortie = io.BytesIO()
    bureau.save(sortie, "JPEG", quality=90, optimize=True)
    sortie.seek(0)
    return sortie
