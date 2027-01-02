"""Dessine le tableau d'effectifs et la fiche (Pillow, aucun accès à Discord).

Principe : une bande bleu nuit où chaque équipe porte son galon argenté sur un patch,
comme sur la tenue d'intervention actuelle, à côté d'une feuille blanche.
"""
import io
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

import insignes

FEUILLE = (255, 255, 255)
ENCRE = (17, 27, 48)
SECOND = (91, 102, 122)
FILET = (222, 227, 234)
DRAP = (19, 30, 56)
CIEL = (122, 178, 226)
BLEU = (28, 92, 166)
ROUGE = (216, 48, 58)
CLAIR = (168, 184, 212)
LOGOS = Path(__file__).parent / "logo"
ECUSSON = LOGOS / "logo.png"


@dataclass(frozen=True)
class Theme:
    """Les couleurs d'un service. Le reste du dessin est commun."""
    drap: tuple = DRAP
    trait: tuple = CIEL  # liaisons entre équipes
    accent: tuple = BLEU  # grade, sur fond blanc
    clair: tuple = CLAIR  # texte secondaire, sur le drap
    bandes: tuple = ((46, 10, CIEL), (22, 8, FEUILLE), (14, 0, ROUGE))
    ecusson: Path = ECUSSON
    viseur: tuple | None = None  # réticule en filigrane derrière les bandes


GENDARMERIE = Theme()
# Rouge engin, et la bande jaune, argent, jaune de la tenue de feu.
POMPIERS = Theme((168, 24, 32), (168, 24, 32), (168, 24, 32), (255, 214, 210),
                 ((20, 5, (226, 234, 40)), (46, 5, (226, 230, 234)), (20, 0, (226, 234, 40))),
                 LOGOS / "pompiers.png")
# Noir d'intervention, acier et or du brevet, avec un réticule.
GIGN = Theme((16, 18, 20), (74, 80, 88), (74, 80, 88), (168, 174, 182),
             ((46, 10, (74, 80, 88)), (14, 8, (230, 232, 234)), (12, 0, (198, 160, 88))),
             LOGOS / "gign.png", (46, 51, 57))
POLICE = Theme((27, 60, 158), (27, 60, 158), (27, 60, 158), (198, 212, 246),
               ((52, 12, FEUILLE), (28, 0, ROUGE)), LOGOS / "police.png")
# Les styles qu'on peut donner à un formulaire : nom, thème, couleur du liseré dans Discord.
STYLES = {"gendarmerie": ("Gendarmerie", GENDARMERIE, CIEL), "gign": ("GIGN", GIGN, (198, 160, 88)),
          "police": ("Police nationale", POLICE, (52, 92, 214)), "pompiers": ("Pompiers", POMPIERS, (216, 48, 58))}

E = 2  # suréchantillonnage : on dessine en double puis on réduit


@dataclass
class Membre:
    nom: str
    avatar: bytes | None = None


@dataclass
class Equipe:
    nom: str
    membres: list = field(default_factory=list)
    insigne: dict | None = None  # modèle ; déduit du nom à défaut
    profondeur: int = 0
    parent: int | None = None  # position de l'équipe au-dessus


# ---------------------------------------------------------------- texte

def propre(texte):
    """Retire les emojis et polices fantaisie que la police ne sait pas afficher."""
    texte = unicodedata.normalize("NFKC", texte)
    garde = "".join(c for c in texte
                    if ord(c) < 0x2500 and unicodedata.category(c)[0] in "LNPZM")
    return " ".join(garde.split()).strip("-|・·•: ") or "Sans nom"


def police(taille, mot="", gras=True):
    return ImageFont.truetype(str(insignes.police_pour(mot, gras)), int(taille * E))


def ecrire(d, xy, mot, taille, couleur, ancre="lm", gras=True):
    d.text((xy[0] * E, xy[1] * E), mot, font=police(taille, mot, gras), fill=couleur, anchor=ancre)


def largeur(mot, taille, gras=True):
    return police(taille, mot, gras).getlength(mot) / E


def tronque(mot, taille, place, gras=True):
    if largeur(mot, taille, gras) <= place:
        return mot
    while mot and largeur(mot + "…", taille, gras) > place:
        mot = mot[:-1]
    return mot.rstrip() + "…"


def lignes(phrase, taille, place, maxi, gras=True):
    res, reste = [], phrase.split()
    while reste and len(res) < maxi:
        ligne = reste.pop(0)
        while reste and largeur(f"{ligne} {reste[0]}", taille, gras) <= place:
            ligne += " " + reste.pop(0)
        res.append(ligne)
    if reste:
        res[-1] += " " + " ".join(reste)
    return [tronque(l, taille, place, gras) for l in res]


def couper(texte, mesure, place):
    """Retour à la ligne sans rien perdre : coupe aussi les mots plus longs que la place."""
    res = []
    for par in texte.split("\n"):
        courante = ""
        for mot in par.split():
            while mesure(mot) > place:
                n = len(mot)
                while n > 1 and mesure(mot[:n]) > place:
                    n -= 1
                if courante:
                    res.append(courante)
                    courante = ""
                res.append(mot[:n])
                mot = mot[n:]
            essai = f"{courante} {mot}".strip()
            if mesure(essai) > place:
                res.append(courante)
                courante = mot
            else:
                courante = essai
        res.append(courante)
    return res


def pluriel(n, mot):
    return f"{n} {mot}{'s' if n > 1 else ''}"


# ---------------------------------------------------------------- décor

def tissu(img, x0, y0, x1, y1, th=GENDARMERIE):
    """Couleur du service à trame légère, comme un tissu technique."""
    motif = Image.new("RGB", (8, 8), th.drap)
    for x in range(8):
        for y in range(8):
            if (x // 4 + y // 4) % 2:
                motif.putpixel((x, y), tuple(c + 4 for c in th.drap))
    ligne = Image.new("RGB", ((x1 - x0) * E, 8))
    for x in range(0, ligne.width, 8):
        ligne.paste(motif, (x, 0))
    for y in range(y0 * E, y1 * E, 8):
        img.paste(ligne.crop((0, 0, ligne.width, min(8, y1 * E - y))), (x0 * E, y))


def bandes(img, x, y0, y1, ech=1.0, th=GENDARMERIE):
    """Marquage de véhicule : trois bandes inclinées, coupées net en haut et en bas."""
    d, pente = ImageDraw.Draw(img), (y1 - y0) * .42
    for ep, vide, c in th.bandes:
        ep, vide = ep * ech, vide * ech
        d.polygon([(a * E, b * E) for a, b in ((x + pente, y0), (x + pente + ep, y0), (x + ep, y1),
                                               (x, y1))], fill=c)
        x += ep + vide


def patch(img, modele, cx, cy, cote, force=1.0):
    p = insignes.dessiner(modele, cote * E)
    ombre = Image.new("RGBA", (p.width + 40, p.height + 40), (0, 0, 0, 0))
    ombre.paste((6, 11, 24, 170), (20, 26), p.getchannel("A"))
    ombre = ombre.filter(ImageFilter.GaussianBlur(7))
    if force < 1:
        p.putalpha(p.getchannel("A").point(lambda v: int(v * force)))
        ombre.putalpha(ombre.getchannel("A").point(lambda v: int(v * force)))
    x, y = int(cx * E - p.width / 2), int(cy * E - p.height / 2)
    img.paste(ombre, (x - 20, y - 20), ombre)
    img.paste(p, (x, y), p)


# ---------------------------------------------------------------- portraits

def ouvrir(contenu, t):
    if not contenu:
        return None
    try:
        im = Image.open(io.BytesIO(contenu)).convert("RGBA")
        fond = Image.new("RGBA", im.size, (232, 234, 238, 255))
        return ImageOps.fit(Image.alpha_composite(fond, im).convert("RGB"), (t, t), Image.LANCZOS)
    except OSError:
        return None


def portrait(img, contenu, nom, x, y, cote):
    """Photo d'identité à coins à peine arrondis ; initiales si l'image manque."""
    t = int(cote * E)
    im = ouvrir(contenu, t)
    if im is None:
        im = Image.new("RGB", (t, t), (226, 229, 234))
        initiales = "".join(m[0] for m in propre(nom).split()[:2]).upper()
        ImageDraw.Draw(im).text((t / 2, t / 2), initiales, font=police(cote * 0.38, initiales),
                                fill=(110, 119, 138), anchor="mm")
    masque = Image.new("L", (t, t), 0)
    ImageDraw.Draw(masque).rounded_rectangle((0, 0, t - 1, t - 1), 8 * E, fill=255)
    img.paste(im, (int(x * E), int(y * E)), masque)


def ecusson(img, icone, cx, cy, diam, th=GENDARMERIE):
    """Logo du serveur cousu sur la manche ; celui du bot à défaut."""
    t = int(diam * E)
    im = ouvrir(icone, t) or ouvrir(th.ecusson.read_bytes(), t)
    if im is None:
        return
    masque = Image.new("L", (t * 2, t * 2), 0)
    ImageDraw.Draw(masque).ellipse((0, 0, t * 2 - 1, t * 2 - 1), fill=255)
    masque = masque.resize((t, t), Image.LANCZOS)
    x, y = int(cx * E - t / 2), int(cy * E - t / 2)
    img.paste((8, 14, 30), (x + 2, y + 6),
              masque.filter(ImageFilter.GaussianBlur(6)).point(lambda v: int(v * 0.7)))
    img.paste(im, (x, y), masque)


def exporter(img, l, h):
    sortie = io.BytesIO()
    img.resize((l, h), Image.LANCZOS).save(sortie, "PNG", compress_level=6)
    sortie.seek(0)
    return sortie


# ---------------------------------------------------------------- tableau d'effectifs

L, BANDE, MARGE = 1160, 190, 44
X_NOM, X_MEMBRES = 226, 552
COTE, PAS, PAR_LIGNE, MAX_LIGNES = 122, 142, 4, 4
ENTETE, CRAN = 232, 28
MAX_PLANCHES = 9  # Discord accepte 10 fichiers par message


def organigramme(equipes, icone=None, nom_serveur="", total=0, titre="", th=GENDARMERIE):
    """Renvoie une ou plusieurs planches larges : Discord rétrécit les images trop hautes."""
    rangs = []
    for e in equipes:
        visibles = e.membres[:PAR_LIGNE * MAX_LIGNES]
        noms = [lignes(propre(m.nom), 27, PAS - 10, 2, False) for m in visibles]
        etages = [noms[i:i + PAR_LIGNE] for i in range(0, len(noms), PAR_LIGNE)]
        hauteurs = [COTE + 12 + 30 * max(len(n) for n in et) for et in etages]
        x = X_NOM + min(e.profondeur, 4) * CRAN
        nom = lignes(propre(e.nom), 44, X_MEMBRES - 18 - x, 3)
        h = max(sum(hauteurs) + 18 * max(0, len(hauteurs) - 1), 48 * len(nom) + 40, 140)
        rangs.append((e, nom, visibles, noms, hauteurs, x, h + 56))

    # Une planche par tranche ; on allonge les tranches s'il y en a trop.
    limite = 960
    while True:
        pages, haut = [[]], ENTETE
        for i, r in enumerate(rangs):
            if pages[-1] and haut + r[6] > limite:
                pages.append([])
                haut = 0
            pages[-1].append((i, r))
            haut += r[6]
        if len(pages) <= MAX_PLANCHES:
            break
        limite += 200

    planches = []
    for num, page in enumerate(pages):
        base = 0 if num else ENTETE
        H = base + sum(r[6] for _, r in page)
        img = Image.new("RGB", (L * E, H * E), FEUILLE)
        tissu(img, 0, 0, BANDE, H, th)
        d = ImageDraw.Draw(img)
        droite = L - MARGE
        if not num:
            tissu(img, 0, 0, L, ENTETE - 24, th)
            bandes(img, 898, 0, ENTETE - 24, th=th)
            ecusson(img, icone, BANDE / 2 + 6, (ENTETE - 24) / 2, 132, th)
            gros = propre(titre) if titre else propre(nom_serveur)
            petit = pluriel(total, "membre")
            if titre:
                petit = f"{propre(nom_serveur)}, {petit}"
            taille = 70
            while taille > 46 and largeur(gros, taille) > 660:
                taille -= 4
            ecrire(d, (X_NOM, 88), tronque(gros, taille, 660), taille, FEUILLE)
            ecrire(d, (X_NOM, 146), tronque(petit, 34, 640, False), 34, th.clair, gras=False)

        ancres, y = {}, base
        for k, (i, r) in enumerate(page):
            ancres[i] = y + 28 + (COTE / 2 if r[2] else (r[6] - 56) / 2)
            if k:
                d.rectangle((X_NOM * E, y * E, droite * E, y * E + 2), fill=FILET)
            y += r[6]

        # Liaisons : un trait descend de chaque équipe vers celles placées en dessous.
        presents = [i for i, _ in page]
        for i, r in enumerate(rangs):
            parent = r[0].parent
            if parent is None or r[5] == rangs[parent][5] or parent > presents[-1] or i < presents[0]:
                continue
            xp = rangs[parent][5] + 8
            depart = ancres[parent] + 48 * len(rangs[parent][1]) / 2 + 28 if parent in ancres else 0
            arrivee = ancres.get(i, H)
            pts = [(xp, depart), (xp, arrivee)] + ([(r[5] - 8, arrivee)] if i in ancres else [])
            d.line([(a * E, b * E) for a, b in pts], fill=th.trait, width=4 * E)

        y = base
        for i, (e, nom, visibles, noms, hauteurs, x, h) in page:
            plein = bool(e.membres)
            modele = e.insigne or insignes.trouver("", e.nom)
            patch(img, modele, BANDE / 2, y + h / 2, 138, 1.0 if plein else 0.45)
            yy = max(ancres[i] - (48 * len(nom) + 34) / 2 + 24, y + 44)
            for ligne in nom:
                ecrire(d, (x, yy), ligne, 44, ENCRE if plein else SECOND)
                yy += 48
            ecrire(d, (x, yy - 3), pluriel(len(e.membres), "membre") if plein else "Vacant", 30,
                   SECOND, gras=False)
            cache, ym = len(e.membres) - len(visibles), y + 28
            for et, haut_etage in enumerate(hauteurs):
                for c, j in enumerate(range(et * PAR_LIGNE,
                                            min(len(visibles), (et + 1) * PAR_LIGNE))):
                    xm = X_MEMBRES + c * PAS
                    if cache and j == len(visibles) - 1:
                        d.rounded_rectangle((xm * E, ym * E, (xm + COTE) * E, (ym + COTE) * E),
                                            8 * E, fill=ENCRE)
                        ecrire(d, (xm + COTE / 2, ym + COTE / 2), f"+{cache + 1}", 44, FEUILLE, "mm")
                        continue
                    portrait(img, visibles[j].avatar, visibles[j].nom, xm, ym, COTE)
                    for q, ligne in enumerate(noms[j]):
                        ecrire(d, (xm + COTE / 2, ym + COTE + 23 + q * 30), ligne, 27, ENCRE, "mm",
                               False)
                ym += haut_etage + 18
            y += h
        planches.append(exporter(img, L, H))
    return planches


# ---------------------------------------------------------------- promotions

@dataclass
class Promu:
    nom: str
    ancien: str
    nouveau: str
    insigne: dict
    avatar: bytes | None = None


PROMUS_PAR_IMAGE = 5


def reticule(img, cx, cy, r, couleur):
    d = ImageDraw.Draw(img)
    for rayon in (r, r * .55):
        d.ellipse([(c + s * rayon) * E for s in (-1, 1) for c in (cx, cy)], outline=couleur, width=3 * E)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        d.line([(c + k * v) * E for k in (r * .3, r * 1.3) for c, v in ((cx, dx), (cy, dy))],
               fill=couleur, width=3 * E)


def en_tete(img, h, icone, gros, petit, th=GENDARMERIE):
    """Bandeau du service : écusson, titre et marquage."""
    tissu(img, 0, 0, L, h, th)
    if th.viseur:
        reticule(img, 985, h / 2, 148, th.viseur)
    bandes(img, 898, 0, h, th=th)
    ecusson(img, icone, BANDE / 2 + 6, h / 2, 132, th)
    d, gros, taille = ImageDraw.Draw(img), propre(gros), 70
    while taille > 46 and largeur(gros, taille) > 660:
        taille -= 4
    ecrire(d, (X_NOM, h / 2 - 16), tronque(gros, taille, 660), taille, FEUILLE)
    ecrire(d, (X_NOM, h / 2 + 42), tronque(propre(petit), 34, 640, False), 34, th.clair, gras=False)


def bandeau(titre, nom_serveur, icone=None, th=GENDARMERIE):
    """Image du message qui porte le bouton d'un formulaire."""
    img = Image.new("RGB", (L * E, 208 * E), th.drap)
    en_tete(img, 208, icone, titre, nom_serveur, th)
    return exporter(img, L, 208)


def promotion(promus, icone=None, nom_serveur="", th=GENDARMERIE):
    """Une image annonçant de un à cinq promus."""
    entete, rang = 208, 252
    h = entete + rang * len(promus)
    img = Image.new("RGB", (L * E, h * E), FEUILLE)
    tissu(img, 0, entete, BANDE, h, th)
    en_tete(img, entete, icone, "Promotions" if len(promus) > 1 else "Promotion", nom_serveur, th)
    d = ImageDraw.Draw(img)
    cote, x = 180, X_NOM + 180 + 36
    place = L - MARGE - x
    for i, p in enumerate(promus):
        y = entete + i * rang
        if i:
            d.rectangle((X_NOM * E, y * E, (L - MARGE) * E, y * E + 2), fill=FILET)
        patch(img, p.insigne, BANDE / 2, y + rang / 2, 138)
        portrait(img, p.avatar, p.nom, X_NOM, y + (rang - cote) / 2, cote)
        ecrire(d, (x, y + 72), tronque(propre(p.nom), 58, place), 58, ENCRE)
        ecrire(d, (x, y + 132), tronque(propre(p.nouveau), 42, place), 42, th.accent)
        ecrire(d, (x, y + 184), tronque(f"Auparavant {propre(p.ancien)}", 31, place, False), 31,
               SECOND, gras=False)
    return exporter(img, L, h)


# ---------------------------------------------------------------- rapport d'intervention

def rapport(r, numero, auteur, avatar=None, insigne=None, icone=None, nom_serveur="", grade="",
            th=GENDARMERIE):
    """`r` : un rapport vérifié, date et heure déjà mises en forme. Celui des pompiers a une `nature`
    et des `victimes` ; celui de la gendarmerie un `contrevenant`, une `amende` et un `matricule`."""
    x, dr, entete, secours = X_NOM, L - MARGE, 208, "nature" in r
    place, aside = dr - x, 0 if secours else 270
    sujet = r["nature"] if secours else r["contrevenant"]
    gros = 58 if len(sujet) <= 32 else 44  # un nom très long doit rester entier
    nom = couper(propre(sujet), lambda t: largeur(t, gros), place - (aside + 30 if aside else 0))
    lieu = lignes(propre(r["lieu"]), 38, place - 500, 3) if r["lieu"] else ["Non précisé"]
    suite = [("Victimes", r["victimes"] or "Aucune"), ("Déroulement", r["faits"])] if secours else [
        ("Les faits", r["faits"])]
    y_date = entete + 128 + 62 * len(nom)
    y_pied, blocs = y_date + 122 + 42 * len(lieu), []
    for titre, texte in suite:
        if texte:
            corps = []
            for par in texte.split("\n"):
                corps += couper(propre(par), lambda t: largeur(t, 32, False), place) if par.strip() else [""]
            blocs.append((y_pied, titre, corps))
            y_pied += 92 + 42 * len(corps)
    h = y_pied + 214
    img = Image.new("RGB", (L * E, h * E), FEUILLE)
    tissu(img, 0, entete, BANDE, h, th)
    en_tete(img, entete, icone, "Rapport", nom_serveur, th)
    if insigne:
        patch(img, insigne, BANDE / 2, entete + 124, 138)
    d = ImageDraw.Draw(img)

    def filet(y, c=FILET, ep=2):
        d.rectangle((x * E, y * E, dr * E, y * E + ep), fill=c)

    ecrire(d, (x, entete + 50), "Intervention" if secours else "Personne sanctionnée", 29, SECOND, gras=False)
    for i, l in enumerate(nom):
        ecrire(d, (x, entete + 102 + i * 62), l, gros, ENCRE)
    if not secours:
        ecrire(d, (dr, entete + 50), "Amende", 29, SECOND, "rm", False)
        montant = f"{r['amende']:,}".replace(",", "\u00a0") + "\u00a0€" if r["amende"] else "Aucune"
        taille = 58 if r["amende"] else 42
        while largeur(montant, taille) > aside:
            taille -= 2
        ecrire(d, (dr, entete + 102), montant, taille, ROUGE if r["amende"] else SECOND, "rm")
    filet(y_date)
    for champ, valeur, decal in (("Date", [r["date"]], 0), ("Heure", [r["heure"]], 345), ("Lieu", lieu, 500)):
        ecrire(d, (x + decal, y_date + 38), champ, 29, SECOND, gras=False)
        for i, l in enumerate(valeur):
            ecrire(d, (x + decal, y_date + 84 + i * 42), l, 38, ENCRE)
    for y, titre, corps in blocs:
        filet(y)
        ecrire(d, (x, y + 38), titre, 29, SECOND, gras=False)
        for i, l in enumerate(corps):
            ecrire(d, (x, y + 84 + i * 42), l, 32, ENCRE, gras=False)
    filet(y_pied, ENCRE, 4 * E - 1)
    portrait(img, avatar, auteur, x, y_pied + 32, 104)
    xt, sous = x + 128, propre(grade) if secours else f"Matricule {propre(r['matricule'])}"
    ecrire(d, (xt, y_pied + 50), "Rédigé par", 29, SECOND, gras=False)
    ecrire(d, (xt, y_pied + 90), tronque(propre(auteur), 42, 480), 42, ENCRE)
    ecrire(d, (xt, y_pied + 130), tronque(sous, 31, 480, False), 31, th.accent, gras=False)
    ecrire(d, (dr, y_pied + 50), "Numéro", 29, SECOND, "rm", False)
    ecrire(d, (dr, y_pied + 90), numero, 42, ENCRE, "rm")
    ecrire(d, (x, h - 34), "Document fictif, réservé au jeu de rôle", 26, SECOND, gras=False)
    return exporter(img, L, h)


# ---------------------------------------------------------------- fiche

def carte(nom, equipe, modele, superieur, matricule, arrivee, avatar=None, unite="", icone=None,
          th=GENDARMERIE):
    l, h, m = 1160, 640, 270
    img = Image.new("RGB", (l * E, h * E), FEUILLE)
    tissu(img, 0, 0, m, h, th)
    ecusson(img, icone, m / 2, 112, 132, th)
    if modele:
        patch(img, modele, m / 2, 356, 210)
    # Marquage au bas de la bande, coupé à sa largeur.
    pied = Image.new("RGB", (m * E, 92 * E), th.drap)
    tissu(pied, 0, 0, m, 92, th)
    bandes(pied, 66, 0, 92, .9, th)
    img.paste(pied, (0, (h - 92) * E))
    d = ImageDraw.Draw(img)
    x, dr = m + 52, l - 52
    portrait(img, avatar, nom, dr - 250, 52, 250)
    place = dr - 250 - 36 - x
    ecrire(d, (x, 74), tronque(propre(unite), 31, place, False), 31, SECOND, gras=False)
    y = 146
    for ligne in lignes(propre(nom), 70, place, 2):
        ecrire(d, (x, y), ligne, 70, ENCRE)
        y += 72
    ecrire(d, (x, y + 2), tronque(propre(equipe), 42, place), 42, th.accent if modele else SECOND)
    d.rectangle((x * E, 366 * E, dr * E, 370 * E - 1), fill=ENCRE)
    champs = [("Matricule", matricule), ("Arrivée", arrivee), ("Sous les ordres de", superieur)]
    for (champ, valeur), decal in zip(champs, (0, 180, 450)):
        xx = x + decal
        ecrire(d, (xx, 416), champ, 29, SECOND, gras=False)
        taille = 42 if largeur(valeur, 42) <= dr - xx else 36
        for j, ligne in enumerate(lignes(valeur, taille, dr - xx, 2)):
            ecrire(d, (xx, 464 + j * 42), ligne, taille, ENCRE)
    ecrire(d, (x, 588), "Document fictif, réservé au jeu de rôle", 26, SECOND, gras=False)
    return exporter(img, l, h)
