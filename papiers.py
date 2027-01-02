"""Papiers de service : le mandat rempli par le staff et le rapport d'intervention rempli par
n'importe quel membre. Ici, la vérification de ce qui arrive du site et le dessin du mandat."""
import io
import math
import random
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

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
    {"id": "lieu", "type": "court", "titre": "Lieu", "requis": False, "max": 80},
    {"id": "faits", "type": "long", "titre": "Ce qu'il s'est passé", "requis": False, "max": 900},
], "pompiers": [
    {"id": "date", "type": "date", "titre": "Date", "requis": True},
    {"id": "heure", "type": "heure", "titre": "Heure", "requis": True},
    {"id": "nature", "type": "court", "titre": "Type d'intervention", "requis": True, "max": 60},
    {"id": "lieu", "type": "court", "titre": "Lieu", "requis": True, "max": 80},
    {"id": "victimes", "type": "court", "titre": "Victimes et leur état", "requis": False, "max": 160},
    {"id": "faits", "type": "long", "titre": "Ce qu'il s'est passé", "requis": True, "max": 900},
]}
# Les mêmes dans la fenêtre Discord, limitée à cinq champs : clé, nom, aide, requis, longueur, grand champ.
FENETRES = {"gendarmerie": (
    ("quand", "Date et heure", None, True, 30, False),
    ("matricule", "Ton matricule", None, True, 20, False),
    ("contrevenant", "Nom de la personne sanctionnée", None, True, 60, False),
    ("amende", "Montant de l'amende", "Laisse vide s'il n'y en a pas", False, 15, False),
    ("faits", "Lieu et faits", "Facultatif", False, 900, True),
), "pompiers": (
    ("quand", "Date et heure", None, True, 30, False),
    ("nature", "Type d'intervention", "Incendie, accident, secours à une personne", True, 60, False),
    ("lieu", "Lieu", None, True, 80, False),
    ("victimes", "Victimes et leur état", "Laisse vide s'il n'y en a pas", False, 160, False),
    ("faits", "Ce qu'il s'est passé", None, True, 900, True),
)}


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


def depuis_discord(saisie):
    """Une fenêtre Discord n'a que du texte : on y lit la date, l'heure et le montant."""
    r = dict(saisie)
    lu = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})\D+(\d{1,2})\s*[:hH]\s*(\d{2})",
                      saisie["quand"].strip(), re.ASCII)
    if not lu:
        raise ValueError("Écris la date et l'heure comme ceci : 25/09/2027 21:40")
    j, mois, an, h, mn = (int(x) for x in lu.groups())
    try:
        d = datetime(an + 2000 if an < 100 else an, mois, j, h, mn)
    except ValueError:
        raise ValueError("Cette date ou cette heure n'existe pas")
    r["date"], r["heure"] = d.date().isoformat(), d.strftime("%H:%M")
    if "amende" in saisie:
        amende = re.sub(r"[\s€]", "", saisie["amende"]).lower()
        r["amende"] = "" if amende in ("aucune", "non", "rien") else amende
    return r


def vers_discord(r):
    """L'inverse : un rapport déjà vérifié, prêt à être corrigé dans la fenêtre Discord."""
    quand = f"{date.fromisoformat(r['date']):%d/%m/%Y} {r['heure']}"
    if "nature" in r:  # pompiers : chaque question a son champ
        return {"quand": quand, **{k: r[k] for k in ("nature", "lieu", "victimes", "faits")}}
    return {"quand": quand, "matricule": r["matricule"],
            "contrevenant": r["contrevenant"], "amende": str(r["amende"] or ""),
            "faits": "\n".join(x for x in (r["lieu"], r["faits"]) if x)[:900]}


def valider_rapport(brut, service="gendarmerie"):
    if not isinstance(brut, dict):
        raise ValueError("Format inattendu")
    r = {}
    r["date"], r["heure"] = jour_heure(brut)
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


# ---------------------------------------------------------------- le mandat, sur papier

L, MARGE = 1240, 118
PAPIER, NOIR, GRIS, TAMPON = (247, 245, 238), (28, 28, 32), (96, 96, 102), (38, 52, 132)
POLICES = {"titre": "Tinos-Bold.ttf", "texte": "Tinos-Regular.ttf", "frappe": "Courier-Regular.ttf",
           "frappe-gras": "Courier-Bold.ttf", "signature": "Signature.ttf"}


def lisible(texte):
    """Retire ce qu'aucune de nos polices ne sait dessiner (emojis, polices fantaisie)."""
    texte = unicodedata.normalize("NFKC", texte)
    return "".join(c for c in texte if c == "\n" or ord(c) < 0x2500
                   and unicodedata.category(c)[0] in "LNPZMS").strip()


class Feuille:
    """Une page dessinée à l'échelle `k` : petite pour l'aperçu, pleine taille pour Discord."""

    def __init__(self, hauteur, k):
        self.k, self.h = k, hauteur
        self.img = Image.new("RGB", (round(L * k), round(hauteur * k)), PAPIER)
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


def encre(masque, couleur, force, graine):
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


def mandat(m, numero, serveur, icone=None, k=1.0):
    """Le mandat en photo : feuille tapée à la machine, signée et tamponnée, posée sur un bureau."""
    alea = random.Random(numero)
    place = L - 2 * MARGE
    serveur = lisible(serveur) or "Gendarmerie"
    motif = couper(lisible(m["motif"]) or " ", "frappe", 27, place)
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
    f = Feuille(h, k)

    # En-tête
    t = round(128 * k)
    logo = rendu.ouvrir(icone, t) or rendu.ouvrir(rendu.ECUSSON.read_bytes(), t)
    rond = Image.new("L", (t * 2, t * 2), 0)
    ImageDraw.Draw(rond).ellipse((0, 0, t * 2 - 1, t * 2 - 1), fill=255)
    f.img.paste(logo, (round(MARGE * k), round(92 * k)), rond.resize((t, t), Image.LANCZOS))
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
        f.trait(MARGE, y - 20, L - MARGE, y - 20, 1, (190, 188, 180))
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
    cachet = tampon(serveur[:44], "GN", jour.strftime("%d.%m.%Y"), k).rotate(
        alea.uniform(-16, -7), Image.BICUBIC, expand=True)
    f.img.paste(*(lambda c: (c, (round((L - MARGE - 790) * k), round((bas - 50) * k)), c))(
        encre(cachet, TAMPON, .8, numero)))
    nom = lisible(m["signataire"])
    if nom:
        taille = 150
        while taille > 60 and largeur(nom, "signature", taille) > 470:
            taille -= 6
        griffe = Image.new("L", (round(620 * k), round(260 * k)), 0)
        ImageDraw.Draw(griffe).text((griffe.width / 2, griffe.height / 2), nom, fill=255, anchor="mm",
                                    font=f.police("signature", taille * k, nom), stroke_width=round(k))
        griffe = griffe.rotate(5, Image.BICUBIC)
        f.img.paste((24, 30, 74), (round((L - MARGE - 540) * k), round((bas + 24) * k)),
                    griffe.point(lambda v: int(v * .92)))
        f.ecrire(L - MARGE - 430, bas + 236, nom, "frappe", 24)
    f.trait(MARGE, h - 74, L - MARGE, h - 74, 1, (190, 188, 180))
    f.ecrire(MARGE, h - 44, "Document fictif, réservé au jeu de rôle", "texte", 22, GRIS)
    f.ecrire(L - MARGE, h - 44, f"{numero}, page 1 sur 1", "texte", 22, GRIS, "rs")
    return poser(f.img, k, alea)


def poser(page, k, alea):
    """Grain, plis et ombre : la feuille a été pliée en trois puis posée sur un bureau."""
    l, h = page.size
    grain = Image.effect_noise((l, h), 14).point(lambda v: min(255, v + 118))
    page = ImageChops.multiply(page, Image.merge("RGB", (grain,) * 3))
    ombre = Image.new("L", (1, h), 255)
    for pli in (h / 3, 2 * h / 3):
        pli += alea.uniform(-8, 8) * k
        for y in range(h):
            e = (y - pli) / k
            if -1.2 <= e < 1.2:
                v = 205
            elif 0 <= e < 46:
                v = 255 - int(16 * (1 - e / 46))
            elif -60 < e < 0:
                v = 255 - int(7 * (1 + e / 60))
            else:
                continue
            ombre.putpixel((0, y), min(ombre.getpixel((0, y)), v))
    ombre = ombre.resize((l, h))
    page = ImageChops.multiply(page, Image.merge("RGB", (ombre,) * 3))

    bord, angle = round(58 * k), alea.choice((-1, 1)) * alea.uniform(.5, 1.0)
    grand = (l + 2 * bord, h + 2 * bord)
    masque = Image.new("L", grand, 0)
    masque.paste(255, (bord, bord, bord + l, bord + h))
    fond = Image.new("RGB", grand, PAPIER)
    fond.paste(page, (bord, bord))
    masque, fond = masque.rotate(angle, Image.BICUBIC), fond.rotate(angle, Image.BICUBIC, fillcolor=PAPIER)
    bureau = Image.new("RGB", grand, (40, 43, 50))
    bureau = ImageChops.multiply(bureau, Image.merge("RGB", (Image.effect_noise(grand, 20).point(
        lambda v: min(255, v + 90)),) * 3))
    for decal, flou, force in ((16, 20, .55), (4, 4, .5)):
        o = ImageChops.offset(masque, round(decal * k / 2), round(decal * k)).filter(
            ImageFilter.GaussianBlur(flou * k))
        bureau.paste((8, 9, 12), (0, 0), o.point(lambda v: int(v * force)))
    bureau.paste(fond, (0, 0), masque)
    sortie = io.BytesIO()
    bureau.save(sortie, "JPEG", quality=90, optimize=True)
    sortie.seek(0)
    return sortie
