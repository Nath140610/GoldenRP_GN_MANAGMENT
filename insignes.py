"""Insignes : une bibliothèque prête à l'emploi et un modèle pour composer les siens.

Un modèle assemble un patch (forme, fond), un grade, un emblème et un texte. Les insignes
de la bibliothèque et ceux créés sur le site passent par le même dessin.
"""
import base64
import hashlib
import io
import json
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

POLICES = Path(__file__).parent / "polices"
FORMES = {"rect": "Rectangle", "ecu": "Écu", "rond": "Rond", "hexa": "Hexagone"}
GALONS = {"aucun": "Aucun", "barre": "Galons", "panache": "Galons alternés",
          "chevron": "Chevrons", "etoile": "Étoiles", "bicolore": "Galons argent et or"}
EMBLEMES = {
    "aucun": "Aucun", "grenade": "Grenade", "bouclier": "Bouclier", "viseur": "Viseur",
    "parachute": "Parachute", "ailes": "Ailes", "helico": "Hélicoptère", "drone": "Drone",
    "moto": "Moto", "volant": "Volant", "ancre": "Ancre", "bateau": "Bateau",
    "montagne": "Montagne", "patte": "Patte", "loupe": "Loupe", "empreinte": "Empreinte",
    "menottes": "Menottes", "balance": "Balance", "croix": "Croix", "radio": "Radio",
    "eclair": "Éclair", "outil": "Clé", "livre": "Livre", "laurier": "Laurier",
    "flamme": "Flamme", "casque": "Casque", "camion": "Camion", "echelle": "Échelle",
    "goutte": "Goutte", "sapin": "Sapin", "flacon": "Flacon", "mousqueton": "Mousqueton",
}
FOND, FIL, OR = "#22314f", "#e8edf4", "#e6c25c"
MAX_PERSOS, MAX_IMAGE = 40, 400_000


def modele(galon="aucun", nombre=1, embleme="aucun", texte="", forme="rect", fond=FOND, fil=FIL):
    return {"forme": forme, "fond": fond, "fil": fil, "galon": galon, "nombre": nombre,
            "embleme": embleme, "texte": texte}


# code : (nom, famille, modèle)
BIBLIOTHEQUE = {
    "etoile5": ("Général d'armée", "Officiers généraux", modele("etoile", 5)),
    "etoile4": ("Général de corps d'armée", "Officiers généraux", modele("etoile", 4)),
    "etoile3": ("Général de division", "Officiers généraux", modele("etoile", 3)),
    "etoile2": ("Général de brigade", "Officiers généraux", modele("etoile", 2)),
    "barre5": ("Colonel", "Officiers", modele("barre", 5)),
    "panache5": ("Lieutenant-colonel", "Officiers", modele("panache", 5)),
    "barre4": ("Commandant", "Officiers", modele("barre", 4)),
    "barre3": ("Capitaine", "Officiers", modele("barre", 3)),
    "barre2": ("Lieutenant", "Officiers", modele("barre", 2)),
    "barre1": ("Sous-lieutenant", "Officiers", modele("barre", 1)),
    "major": ("Major", "Sous-officiers", modele("barre", 1, "grenade")),
    "adjudantchef": ("Adjudant-chef", "Sous-officiers", modele("barre", 1, fil="#e3c06c")),
    "adjudant": ("Adjudant", "Sous-officiers", modele("panache", 1)),
    "chevron3": ("Maréchal des logis-chef", "Sous-officiers", modele("chevron", 3)),
    "chevron2": ("Maréchal des logis", "Sous-officiers", modele("chevron", 2)),
    "chevron1": ("Gendarme", "Sous-officiers", modele("chevron", 1)),
    "eleve": ("Élève", "Sous-officiers", modele(texte="ÉLÈVE")),
    "grenade1": ("Unité", "Unités", modele(embleme="grenade")),
    "intervention": ("Intervention", "Unités", modele(embleme="viseur", forme="ecu", fond="#14171d")),
    "parachute": ("Parachutistes", "Unités", modele(embleme="parachute", forme="ecu", fond="#14171d")),
    "mobile": ("Gendarmerie mobile", "Unités", modele(embleme="bouclier", fil="#e3c06c")),
    "moto": ("Motocyclistes", "Unités", modele(embleme="moto", forme="ecu", fond="#1f5c99")),
    "autoroute": ("Autoroute", "Unités", modele(embleme="volant", forme="ecu", fond="#1f5c99")),
    "cyno": ("Cynophile", "Unités", modele(embleme="patte", forme="ecu", fond="#3a4a3a")),
    "helico": ("Section aérienne", "Unités", modele(embleme="helico", forme="rond", fond="#1f5c99")),
    "ailes": ("Pilotes", "Unités", modele(embleme="ailes")),
    "drone": ("Drones", "Unités", modele(embleme="drone", forme="rond")),
    "maritime": ("Maritime", "Unités", modele(embleme="ancre", forme="ecu", fond="#123a5e")),
    "fluvial": ("Brigade nautique", "Unités", modele(embleme="bateau", forme="ecu", fond="#123a5e")),
    "montagne": ("Montagne", "Unités", modele(embleme="montagne", forme="ecu", fond="#2d5573")),
    "recherche": ("Recherches", "Spécialités", modele(embleme="loupe", forme="hexa")),
    "tic": ("Identification criminelle", "Spécialités", modele(embleme="empreinte", forme="hexa")),
    "judiciaire": ("Police judiciaire", "Spécialités", modele(embleme="menottes", forme="hexa")),
    "justice": ("Justice", "Spécialités", modele(embleme="balance", forme="hexa")),
    "secours": ("Secours", "Spécialités", modele(embleme="croix", forme="rond", fond="#a8242c",
                                                fil="#ffffff")),
    "radio": ("Transmissions", "Spécialités", modele(embleme="radio", forme="hexa")),
    "cyber": ("Cyber", "Spécialités", modele(embleme="eclair", forme="hexa")),
    "logistique": ("Logistique", "Spécialités", modele(embleme="outil", forme="hexa")),
    "formation": ("Formation", "Spécialités", modele(embleme="livre", forme="hexa")),
    "honneur": ("Honneur", "Spécialités", modele(embleme="laurier", forme="rond", fil="#e3c06c")),
}

REGLES = [  # du plus précis au plus général
    ("directeur general", "etoile5"), ("general d armee", "etoile5"), ("corps d armee", "etoile4"),
    ("general de division", "etoile3"), ("general", "etoile2"),
    ("lieutenant colonel", "panache5"), ("colonel", "barre5"), ("commandant", "barre4"),
    ("chef d escadron", "barre4"), ("capitaine", "barre3"), ("sous lieutenant", "barre1"),
    ("lieutenant", "barre2"), ("aspirant", "barre1"), ("major", "major"),
    ("adjudant chef", "adjudantchef"), ("adjudant", "adjudant"),
    ("marechal des logis chef", "chevron3"), ("mdl chef", "chevron3"), ("mdc", "chevron3"),
    ("marechal des logis", "chevron2"), ("mdl", "chevron2"),
    ("eleves?", "eleve"), ("essai", "eleve"), ("recrues?", "eleve"), ("stagiaires?", "eleve"),
    ("gign|psig|intervention|agign", "intervention"), ("para|parachutistes?", "parachute"),
    ("mobiles?|pgm|escadron", "mobile"), ("motos?|motards?|motocyclistes?|bmo", "moto"),
    ("autoroutes?|routiere|peloton autoroute|pa", "autoroute"),
    ("cyno|cynophiles?|k9|maitre chien", "cyno"), ("helico|helicopteres?|aerienne?|sag", "helico"),
    ("pilotes?|air", "ailes"), ("drones?", "drone"), ("maritime", "maritime"),
    ("nautique|fluviale?", "fluvial"), ("montagne|pghm", "montagne"),
    ("recherches?|br|sr|enquetes?|enqueteurs?", "recherche"),
    ("tic|identification|scientifique|ircgn", "tic"), ("judiciaire|pj", "judiciaire"),
    ("justice|juges?|procureurs?", "justice"), ("medical|medecins?|secours|sante", "secours"),
    ("radio|transmissions?|corg|dispatch", "radio"), ("cyber|informatique", "cyber"),
    ("logistique|mecaniciens?|atelier", "logistique"),
    ("formation|formateurs?|instructeurs?|ecole", "formation"),
    ("brigadier chef", "chevron2"), ("brigadier", "chevron1"), ("gendarmes?", "chevron1"),
]


# ---------------------------------------------------------------- pompiers

def _sp(galon="aucun", nombre=1, embleme="aucun", texte="", forme="rect", fond="#1b2232", fil=FIL):
    return modele(galon, nombre, embleme, texte, forme, fond, fil)


LAINE, FEU, FLUO = "#ee3b43", "#a81820", "#e2ea28"
BIBLIOTHEQUE_SP = {
    "sp-controleur": ("Contrôleur général", "Officiers", _sp("etoile", 2)),
    "sp-colonel": ("Colonel", "Officiers", _sp("barre", 5)),
    "sp-ltcolonel": ("Lieutenant-colonel", "Officiers", _sp("bicolore", 5)),
    "sp-commandant": ("Commandant", "Officiers", _sp("barre", 4)),
    "sp-capitaine": ("Capitaine", "Officiers", _sp("barre", 3)),
    "sp-lieutenant": ("Lieutenant", "Officiers", _sp("barre", 2)),
    "sp-adjudantchef": ("Adjudant-chef", "Sous-officiers", _sp("barre", 1, fil=OR)),
    "sp-adjudant": ("Adjudant", "Sous-officiers", _sp("panache", 1)),
    "sp-sergentchef": ("Sergent-chef", "Sous-officiers", _sp("chevron", 2)),
    "sp-sergent": ("Sergent", "Sous-officiers", _sp("chevron", 1)),
    "sp-caporalchef": ("Caporal-chef", "Équipiers", _sp("chevron", 3, fil=LAINE)),
    "sp-caporal": ("Caporal", "Équipiers", _sp("chevron", 2, fil=LAINE)),
    "sp-sapeur": ("Sapeur", "Équipiers", _sp("chevron", 1, fil=LAINE)),
    "sp-recrue": ("Recrue", "Équipiers", _sp(texte="RECRUE")),
    "sp-jsp": ("Jeunes sapeurs-pompiers", "Équipiers", _sp(texte="JSP")),
    "sp-caserne": ("Caserne", "Unités", _sp(embleme="casque", forme="ecu")),
    "sp-incendie": ("Incendie", "Unités", _sp(embleme="flamme", forme="ecu", fil=FLUO)),
    "sp-engins": ("Engins", "Unités", _sp(embleme="camion", forme="ecu", fond=FEU, fil="#ffffff")),
    "sp-echelle": ("Échelle", "Unités", _sp(embleme="echelle", forme="ecu")),
    "sp-secours": ("Secours aux personnes", "Unités", _sp(embleme="croix", forme="rond", fond=FEU, fil="#ffffff")),
    "sp-foret": ("Feux de forêt", "Unités", _sp(embleme="sapin", forme="ecu", fond="#2f4a38")),
    "sp-plongeurs": ("Plongeurs", "Spécialités", _sp(embleme="goutte", forme="rond", fond="#123a5e")),
    "sp-chimie": ("Risque chimique", "Spécialités", _sp(embleme="flacon", forme="hexa", fil=FLUO)),
    "sp-grimp": ("Milieu périlleux", "Spécialités", _sp(embleme="mousqueton", forme="hexa")),
    "sp-cyno": ("Cynophile", "Spécialités", _sp(embleme="patte", forme="ecu")),
    "sp-helico": ("Hélicoptère", "Spécialités", _sp(embleme="helico", forme="rond")),
    "sp-appels": ("Centre d'appels", "Spécialités", _sp(embleme="radio", forme="hexa")),
    "sp-atelier": ("Atelier", "Spécialités", _sp(embleme="outil", forme="hexa")),
    "sp-formation": ("Formation", "Spécialités", _sp(embleme="livre", forme="hexa")),
    "sp-honneur": ("Honneur", "Spécialités", _sp(embleme="laurier", forme="rond", fil=OR)),
}
REGLES_SP = [  # du plus précis au plus général
    ("controleur general|controleur|general|directeur", "sp-controleur"),
    ("lieutenant colonel", "sp-ltcolonel"), ("colonel", "sp-colonel"), ("commandant", "sp-commandant"),
    ("capitaine", "sp-capitaine"), ("lieutenants?", "sp-lieutenant"),
    ("adjudants? chefs?", "sp-adjudantchef"), ("adjudants?", "sp-adjudant"),
    ("sergents? chefs?", "sp-sergentchef"), ("sergents?", "sp-sergent"),
    ("caporal chef|caporaux chefs?", "sp-caporalchef"), ("caporal|caporaux", "sp-caporal"),
    ("jsp|jeunes?", "sp-jsp"), ("recrues?|stagiaires?|eleves?|essai|apprenants?", "sp-recrue"),
    ("grimp|perilleux|montagne|smpm", "sp-grimp"), ("plongeurs?|plongee|nautique|sav|aquatique", "sp-plongeurs"),
    ("chimiques?|radiologiques?|rch|rad|nrbc", "sp-chimie"), ("forets?|fdf|ccf", "sp-foret"),
    ("cyno|cynophiles?|maitre chien", "sp-cyno"), ("helico|helicopteres?|dragon", "sp-helico"),
    ("echelles?|epa|epc|bea", "sp-echelle"),
    ("vsav|ambulances?|ambulanciers?|secours|secouristes?|medical|medecins?|infirmiers?|sante|sssm|ssuap|suap|samu",
     "sp-secours"),
    ("codis|cta|appels|radio|transmissions?|dispatch|operateurs?|stationnaires?", "sp-appels"),
    ("atelier|mecaniciens?|logistique", "sp-atelier"), ("formation|formateurs?|instructeurs?|ecole", "sp-formation"),
    ("fpt|engins?|conducteurs?|vehicules?|camions?", "sp-engins"), ("incendie|feux?|binomes?|attaque", "sp-incendie"),
    ("sapeurs?|pompiers?|equipiers?", "sp-sapeur"),
]
# Par service : la bibliothèque, les règles qui devinent l'insigne, et celui pris à défaut.
COLLECTIONS = {"gendarmerie": (BIBLIOTHEQUE, REGLES, "grenade1"),
               "pompiers": (BIBLIOTHEQUE_SP, REGLES_SP, "sp-caserne")}


def deduire(nom, service="gendarmerie"):
    """Choisit un insigne d'après le nom de l'équipe."""
    _, regles, defaut = COLLECTIONS[service]
    n = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", nom).lower())
    n = "".join(c for c in n if not unicodedata.combining(c))
    n = " " + re.sub(r"[^a-z0-9]+", " ", n).strip() + " "
    for motif, code in regles:
        if re.search(rf" (?:{motif}) ", n):
            return code
    return defaut


def trouver(code, nom, persos=(), service="gendarmerie"):
    """Modèle à dessiner pour une équipe : son insigne, ou celui déduit de son nom."""
    if code.startswith("p:"):
        for p in persos:
            if p["id"] == code[2:]:
                return p["modele"]
        code = ""
    biblio = COLLECTIONS[service][0]
    return biblio[code if code in biblio else deduire(nom, service)][2]


# ---------------------------------------------------------------- vérification

def valider(brut):
    """Nettoie un modèle reçu du site. Lève ValueError si quelque chose cloche."""
    if not isinstance(brut, dict):
        raise ValueError("Insigne invalide")
    propre = modele()
    for cle, choix in (("forme", FORMES), ("galon", GALONS), ("embleme", EMBLEMES)):
        v = brut.get(cle, propre[cle])
        if not isinstance(v, str) or v not in choix:
            raise ValueError("Insigne invalide")
        propre[cle] = v
    for cle in ("fond", "fil"):
        v = brut.get(cle, propre[cle])
        if not isinstance(v, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("Couleur invalide")
        propre[cle] = v.lower()
    n = brut.get("nombre", 1)
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 5:
        raise ValueError("Nombre de galons invalide")
    propre["nombre"] = n
    propre["texte"] = " ".join(str(brut.get("texte") or "").split())[:8]
    if brut.get("image"):
        propre["image"] = image_propre(brut["image"])
    return propre


def image_propre(donnee):
    """Relit l'image envoyée et la réenregistre en petit PNG carré."""
    m = re.fullmatch(r"data:image/(?:png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", str(donnee))
    if not m or len(donnee) > MAX_IMAGE:
        raise ValueError("Image refusée : PNG, JPG ou WebP de 300 Ko au maximum")
    try:
        im = Image.open(io.BytesIO(base64.b64decode(m[1])), formats=("PNG", "JPEG", "WEBP"))
        if im.width * im.height > 4_000_000:
            raise ValueError("Image trop grande")
        im = ImageOps.fit(im.convert("RGBA"), (256, 256), Image.LANCZOS)
    except (OSError, SyntaxError):
        raise ValueError("Image illisible")
    sortie = io.BytesIO()
    im.save(sortie, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(sortie.getvalue()).decode()


# ---------------------------------------------------------------- dessin

FLAMME = ("M78 146C52 138 22 120 14 84C30 96 44 96 50 88C36 66 40 40 58 22C58 44 68 56 80 56"
          "C80 34 88 16 106 0C106 22 124 34 124 58C134 54 142 42 142 24C160 42 164 66 150 90"
          "C158 98 172 96 186 84C180 120 148 138 122 146Z")
ECU = "M0 0C20 0 80 0 100 0C100 20 100 40 100 56C100 82 76 98 50 110C24 98 0 82 0 56C0 40 0 20 0 0Z"


def contour(chemin):
    """Tracé SVG (M et C absolus) vers une liste de points."""
    pts = []
    for op, args in re.findall(r"([MC])([^MCZ]*)", chemin):
        n = [float(v) for v in args.split()]
        if op == "M":
            pts.append((n[0], n[1]))
        else:
            x0, y0 = pts[-1]
            for k in range(1, 25):
                t = k / 24
                a, b, c, e = (1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3
                pts.append((a*x0 + b*n[0] + c*n[2] + e*n[4], a*y0 + b*n[1] + c*n[3] + e*n[5]))
    return pts


class Crayon:
    """Dessine dans un masque avec des coordonnées de 0 à 100."""

    def __init__(self, d, x, y, cote):
        self.d, self.x, self.y, self.s = d, x, y, cote / 100

    def p(self, pts):
        return [(self.x + a * self.s, self.y + b * self.s) for a, b in pts]

    def poly(self, *pts, vide=False):
        self.d.polygon(self.p(pts), fill=0 if vide else 255)

    def disque(self, cx, cy, r, ry=None, vide=False):
        ry = ry or r
        self.d.ellipse([v for q in self.p([(cx - r, cy - ry), (cx + r, cy + ry)]) for v in q],
                       fill=0 if vide else 255)

    def anneau(self, cx, cy, r, ep):
        self.arc(cx, cy, r, 0, 360, ep)

    def arc(self, cx, cy, r, a, b, ep, bouts=False):
        pts = [(cx + r * math.cos(math.radians(a + (b - a) * k / 60)),
                cy + r * math.sin(math.radians(a + (b - a) * k / 60))) for k in range(61)]
        self.trait(*pts, ep=ep, bouts=bouts)

    def trait(self, *pts, ep=7, bouts=True, vide=False):
        c = 0 if vide else 255
        q, e = self.p(pts), ep * self.s
        self.d.line(q, fill=c, width=max(1, round(e)), joint="curve")
        for x, y in (q if bouts else ()):
            self.d.ellipse((x - e / 2, y - e / 2, x + e / 2, y + e / 2), fill=c)

    def ovale(self, cx, cy, rx, ry, angle, vide=False):
        a = math.radians(angle)
        pts = []
        for k in range(48):
            u, v = rx * math.cos(k * math.pi / 24), ry * math.sin(k * math.pi / 24)
            pts.append((cx + u * math.cos(a) - v * math.sin(a), cy + u * math.sin(a) + v * math.cos(a)))
        self.poly(*pts, vide=vide)


def embleme(c, nom):
    if nom == "grenade":
        c.poly(*[(8 + x * .42, y * .42) for x, y in contour(FLAMME)])
        c.disque(50, 81, 18)
    elif nom == "bouclier":
        c.poly(*[(14 + x * .72, 6 + y * .8) for x, y in contour(ECU)])
        c.poly(*[(22 + x * .56, 14 + y * .62) for x, y in contour(ECU)], vide=True)
        c.poly(*[(29 + x * .42, 21 + y * .47) for x, y in contour(ECU)])
    elif nom == "viseur":
        c.anneau(50, 50, 32, 7)
        for x, y in ((0, -1), (0, 1), (1, 0), (-1, 0)):
            c.trait((50 + x * 18, 50 + y * 18), (50 + x * 46, 50 + y * 46), ep=7)
        c.disque(50, 50, 6)
    elif nom == "parachute":
        c.d.pieslice([v for q in c.p([(8, 6), (92, 90)]) for v in q], 180, 360, fill=255)
        for x in (22, 50, 78):
            c.disque(x, 49, 14.5, 7, vide=True)
        for x in (10, 36, 64, 90):
            c.trait((x, 47), (50, 84), ep=3.5)
        c.disque(50, 87, 8)
    elif nom == "ailes":
        for s in (-1, 1):
            for k, long in enumerate((42, 33, 23)):
                y = 38 + k * 13
                c.poly((50 + s * 13, y), (50 + s * (13 + long * .8), y - 8), (50 + s * (8 + long), y - 6),
                       (50 + s * (6 + long * .8), y + 5), (50 + s * 13, y + 9))
        c.poly(*[(41 + x * .18, 30 + y * .4) for x, y in contour(ECU)])
    elif nom == "helico":
        c.trait((14, 22), (86, 22), ep=6)
        c.trait((50, 22), (50, 36), ep=6, bouts=False)
        c.disque(58, 50, 27, 18)
        c.poly((40, 40), (8, 40), (8, 47), (40, 58))
        c.trait((8, 30), (8, 56), ep=6)
        c.poly((62, 39), (74, 42), (81, 51), (62, 51), vide=True)
        c.trait((36, 80), (82, 80), ep=6)
        for x in (48, 68):
            c.trait((x, 64), (x, 80), ep=5, bouts=False)
    elif nom == "drone":
        c.trait((24, 28), (76, 72), ep=8)
        c.trait((76, 28), (24, 72), ep=8)
        for x, y in ((22, 26), (78, 26), (22, 74), (78, 74)):
            c.disque(x, y, 17, vide=True)
            c.anneau(x, y, 15, 5.5)
            c.disque(x, y, 4)
        c.poly((38, 38), (62, 38), (62, 62), (38, 62))
    elif nom == "moto":
        for x in (21, 79):
            c.anneau(x, 66, 16, 7)
        c.trait((21, 66), (40, 46), (62, 46), (50, 66), (21, 66), ep=6)
        c.trait((79, 66), (66, 32), (54, 30), ep=6)
        c.poly((24, 38), (46, 40), (64, 40), (60, 50), (34, 50))
    elif nom == "volant":
        c.anneau(50, 50, 39, 10)
        c.trait((14, 46), (86, 46), ep=10, bouts=False)
        c.trait((50, 50), (50, 88), ep=10, bouts=False)
        c.disque(50, 50, 13)
    elif nom == "ancre":
        c.anneau(50, 16, 9, 6)
        c.trait((50, 26), (50, 90), ep=8)
        c.trait((32, 36), (68, 36), ep=7)
        c.arc(50, 54, 34, 12, 168, 8)
        c.poly((90, 46), (92, 68), (72, 62))
        c.poly((10, 46), (8, 68), (28, 62))
    elif nom == "bateau":
        c.poly((6, 60), (94, 60), (78, 82), (20, 82))
        c.poly((28, 38), (62, 38), (74, 55), (28, 55))
        c.trait((44, 38), (44, 18), ep=6)
        c.poly((34, 43), (42, 43), (42, 50), (34, 50), vide=True)
        c.poly((48, 43), (59, 43), (63, 50), (48, 50), vide=True)
    elif nom == "montagne":
        c.poly((2, 84), (38, 18), (56, 50), (66, 34), (98, 84))
        c.poly((38, 30), (47, 47), (41, 43), (37, 50), (32, 43), (28, 48), vide=True)
    elif nom == "patte":
        c.ovale(50, 68, 24, 19, 0)
        for x, y, a in ((18, 46, -25), (38, 24, -8), (62, 24, 8), (82, 46, 25)):
            c.ovale(x, y, 10, 14.5, a)
    elif nom == "loupe":
        c.anneau(41, 41, 28, 10)
        c.trait((64, 64), (88, 88), ep=14)
    elif nom == "empreinte":
        for r, a, b in ((40, 195, 350), (30, 160, 380), (20, 150, 372), (10, 170, 370)):
            c.arc(50, 48, r, a, b, 5.5, bouts=True)
        c.trait((21, 58), (26, 78), ep=5.5)
        c.trait((32, 57), (38, 88), ep=5.5)
        c.trait((41, 51), (52, 92), ep=5.5)
        c.trait((60, 51), (66, 86), ep=5.5)
        c.trait((70, 51), (78, 74), ep=5.5)
    elif nom == "menottes":
        c.anneau(27, 60, 20, 9)
        c.anneau(73, 60, 20, 9)
        c.trait((36, 36), (45, 26), (55, 26), (64, 36), ep=6)
        c.disque(27, 38, 8)
        c.disque(73, 38, 8)
    elif nom == "balance":
        c.trait((50, 14), (50, 86), ep=7)
        c.trait((18, 26), (82, 26), ep=6)
        c.trait((32, 88), (68, 88), ep=7)
        for x in (18, 82):
            c.trait((x, 26), (x - 14, 56), ep=3.5)
            c.trait((x, 26), (x + 14, 56), ep=3.5)
            c.d.pieslice([v for q in c.p([(x - 17, 40), (x + 17, 72)]) for v in q], 0, 180, fill=255)
    elif nom == "croix":
        c.poly((36, 10), (64, 10), (64, 36), (90, 36), (90, 64), (64, 64), (64, 90), (36, 90),
               (36, 64), (10, 64), (10, 36), (36, 36))
    elif nom == "radio":
        c.trait((50, 42), (50, 90), ep=8)
        c.disque(50, 38, 9)
        for r in (22, 38):
            c.arc(50, 38, r, -42, 42, 7, bouts=True)
            c.arc(50, 38, r, 138, 222, 7, bouts=True)
    elif nom == "eclair":
        c.poly((60, 4), (20, 56), (46, 56), (38, 96), (80, 40), (54, 40))
    elif nom == "outil":
        c.trait((36, 64), (70, 30), ep=15, bouts=False)
        c.disque(72, 28, 21)
        c.poly((66, 34), (78, 4), (98, 6), (98, 24), vide=True)
        c.disque(28, 72, 18)
        c.disque(28, 72, 7, vide=True)
    elif nom == "livre":
        c.poly((6, 22), (28, 18), (47, 28), (47, 84), (28, 74), (6, 78))
        c.poly((94, 22), (72, 18), (53, 28), (53, 84), (72, 74), (94, 78))
    elif nom == "laurier":
        for s in (-1, 1):
            c.arc(50, 44, 36, 90 if s > 0 else 90, -40 if s > 0 else 220, 4)
            for k in range(6):
                a = math.radians(74 - k * 22)
                for ecart, bias in ((8, 38), (-8, -38)):
                    r = 36 + ecart
                    c.ovale(50 + s * r * math.cos(a), 44 + r * math.sin(a), 9.5, 4.4,
                            s * (math.degrees(a) - 90 + bias))

    elif nom == "flamme":
        c.poly(*contour(
            "M50 98C26 98 12 82 12 62C12 46 22 38 28 24C34 30 36 36 36 42C46 34 52 20 48 2C68 12 78 28 76 44"
            "C80 42 82 38 82 32C88 42 90 52 90 62C90 82 74 98 50 98Z"))
        c.poly(*contour("M51 88C40 88 33 81 33 72C33 62 42 58 46 46C58 54 69 62 69 73C69 82 62 88 51 88Z"), vide=True)
    elif nom == "casque":
        c.poly(*contour("M10 62C10 32 28 14 50 14C72 14 90 32 90 62C90 64 90 66 90 68C70 68 30 68 10 68C10 66 10 64 10 62Z"))
        c.poly((42, 6), (58, 6), (60, 42), (40, 42))
        c.trait((36, 20), (38, 46), (62, 46), (64, 20), ep=4, vide=True, bouts=False)
        c.poly(*contour("M18 74C40 74 60 74 82 74C82 88 72 94 50 94C28 94 18 88 18 74Z"))
    elif nom == "echelle":
        for s in (-16, 16):
            c.trait((62 + s, 6), (38 + s, 94), ep=8)
        for k in range(5):
            y = 18 + k * 16
            x = 62 - (y - 6) * 24 / 88
            c.trait((x - 16, y), (x + 16, y), ep=7, bouts=False)
    elif nom == "goutte":
        c.poly(*contour("M50 4C60 24 82 44 82 64C82 84 68 96 50 96C32 96 18 84 18 64C18 44 40 24 50 4Z"))
        c.d.arc([v for q in c.p([(32, 46), (68, 82)]) for v in q], 20, 85, fill=0, width=max(1, int(6 * c.s)))
    elif nom == "sapin":
        c.poly((50, 4), (72, 34), (62, 34), (82, 60), (70, 60), (92, 84), (8, 84), (30, 60), (18, 60), (38, 34), (28, 34))
        c.poly((43, 84), (57, 84), (57, 97), (43, 97))
    elif nom == "camion":
        c.poly((4, 36), (60, 36), (60, 72), (4, 72))
        c.poly((63, 36), (82, 36), (96, 54), (96, 72), (63, 72))
        c.poly((70, 42), (79, 42), (87, 54), (70, 54), vide=True)
        c.trait((8, 27), (58, 27), ep=5)
        c.trait((8, 17), (58, 17), ep=5)
        for x in (12, 24, 36, 48):
            c.trait((x + 2, 17), (x + 2, 27), ep=4, bouts=False)
        for x in (22, 78):
            c.disque(x, 73, 14, vide=True)
            c.disque(x, 73, 10)
    elif nom == "flacon":
        c.poly((38, 8), (62, 8), (62, 40), (88, 86), (82, 94), (18, 94), (12, 86), (38, 40))
        c.poly((45, 15), (55, 15), (55, 42), (65, 60), (35, 60), (45, 42), vide=True)
        c.trait((32, 8), (68, 8), ep=7)
    elif nom == "mousqueton":
        c.trait((34, 20), (34, 74), ep=10)
        c.arc(50, 74, 16, 0, 180, 10)
        c.arc(50, 24, 16, 180, 360, 10)
        c.trait((66, 24), (66, 34), ep=10)
        c.trait((66, 48), (66, 74), ep=10)


def etoile(c, cx, cy, r):
    c.poly(*[(cx + (r if k % 2 == 0 else r * .42) * math.sin(k * math.pi / 5),
              cy - (r if k % 2 == 0 else r * .42) * math.cos(k * math.pi / 5)) for k in range(10)])


def hauteur_galon(genre, n, petit):
    if genre in ("barre", "panache", "bicolore", "pairs"):
        ep, vide = (9, 6) if petit else (12, 8)
        return n * ep + (n - 1) * vide
    if genre == "chevron":
        return (15 + 10 + (n - 1) * 15) if petit else (26 + 14 + (n - 1) * 23)
    if genre == "etoile":
        return 24 if petit else {1: 60, 2: 48, 3: 84, 4: 92, 5: 88}[n]
    return 0


def galon(c, genre, n, cy, petit, larg):
    """Trace le grade centré en hauteur sur cy, dans la largeur donnée."""
    h = hauteur_galon(genre, n, petit)
    haut, g, dr = cy - h / 2, 50 - larg / 2, 50 + larg / 2
    if genre in ("barre", "panache", "bicolore", "pairs"):
        ep, vide = (9, 6) if petit else (12, 8)
        for i in range(n):
            if genre == "pairs" and not i % 2:  # seulement les galons or d'un grade bicolore
                continue
            y = haut + i * (ep + vide)
            c.poly((g, y), (dr, y), (dr, y + ep), (g, y + ep))
            if genre == "panache" and (i % 2 or n == 1):
                m = ep * .3
                c.poly((g + m, y + m), (dr - m, y + m), (dr - m, y + ep - m), (g + m, y + ep - m),
                       vide=True)
    elif genre == "chevron":
        fl, ep, pas = (15, 10, 15) if petit else (26, 14, 23)
        for i in range(n):
            y = haut + i * pas
            c.poly((g, y + fl), (50, y), (dr, y + fl), (dr, y + fl + ep), (50, y + ep), (g, y + fl + ep))
    elif genre == "etoile":
        if petit:
            pas = min(26, larg / n)
            for i in range(n):
                etoile(c, 50 + (i - (n - 1) / 2) * pas, cy + 1, min(12, pas / 2))
        else:
            places = {1: [(0, 0)], 2: [(-1, 0), (1, 0)], 3: [(0, -.8), (-1, .8), (1, .8)],
                      4: [(0, -1.15), (-1.1, 0), (1.1, 0), (0, 1.15)],
                      5: [(-1.1, -1), (1.1, -1), (0, 0), (-1.1, 1), (1.1, 1)]}[n]
            r = {1: 32, 2: 19, 3: 21, 4: 18, 5: 18}[n]
            ecart = 19 if n == 2 else 26
            for px, py in places:
                etoile(c, 50 + px * ecart, cy + 2 + py * 27, r)


def couleur(hexa):
    return tuple(int(hexa[i:i + 2], 16) for i in (1, 3, 5))


def melange(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def dessiner(m, taille):
    """Image RGBA carrée de l'insigne."""
    return _dessiner(json.dumps(m, sort_keys=True), int(taille)).copy()


@lru_cache(maxsize=256)
def _dessiner(texte_modele, taille):
    m = json.loads(texte_modele)
    T = taille * 3
    u = T / 100

    def patch(retrait):
        """Silhouette du patch, rentrée de `retrait` unités."""
        masque = Image.new("L", (T, T), 0)
        d, r = ImageDraw.Draw(masque), retrait
        if m["forme"] == "rect":
            d.rounded_rectangle(((3 + r) * u, (6 + r) * u, (97 - r) * u, (94 - r) * u),
                                max(1, (7 - r) * u), fill=255)
        elif m["forme"] == "rond":
            d.ellipse(((3 + r) * u, (3 + r) * u, (97 - r) * u, (97 - r) * u), fill=255)
        elif m["forme"] == "hexa":
            R = 49 - r * 1.1
            d.polygon([((50 + R * .94 * math.sin(k * math.pi / 3)) * u,
                        (50 - R * math.cos(k * math.pi / 3)) * u) for k in range(6)], fill=255)
        else:
            k = 1 - r / 47
            d.polygon([((50 + (x - 50) * .9 * k) * u, (50 + (y - 52) * .87 * k) * u)
                       for x, y in contour(ECU)], fill=255)
        return masque

    fond, fil = couleur(m["fond"]), couleur(m["fil"])
    img = Image.new("RGBA", (T, T), (0, 0, 0, 0))
    if m.get("image"):
        brut = Image.open(io.BytesIO(base64.b64decode(m["image"].split(",", 1)[1])))
        plein = Image.new("RGBA", (T, T), fond + (255,))
        plein.alpha_composite(brut.convert("RGBA").resize((T, T), Image.LANCZOS))
        img.paste(plein, (0, 0), patch(0))
        return img.resize((taille, taille), Image.LANCZOS)

    # Patch : bord cousu, puis le fond.
    img.paste(melange(fond, fil, .34) + (255,), (0, 0), patch(0))
    img.paste(melange(fond, (0, 0, 0), .28) + (255,), (0, 0), patch(1.6))
    img.paste(fond + (255,), (0, 0), patch(2.8))

    masque, dore = Image.new("L", (T, T), 0), None
    haut, bas, larg = {"rect": (17, 83, 68), "rond": (18, 82, 60), "hexa": (19, 81, 58),
                       "ecu": (15, 76, 62)}[m["forme"]]
    a_emb, a_gal = m["embleme"] != "aucun", m["galon"] != "aucun"
    seul = a_emb + a_gal + bool(m["texte"]) == 1
    h_gal = hauteur_galon(m["galon"], m["nombre"], not seul)
    h_txt = (30 if seul else 17) if m["texte"] else 0
    ecarts = 5 * (a_emb + a_gal + bool(m["texte"]) - 1)
    libre = bas - haut
    h_emb = min(62, max(30, libre - h_gal - h_txt - ecarts)) if a_emb else 0
    # Trop d'éléments pour la forme : on réduit l'ensemble autour de son centre.
    total = h_emb + h_gal + h_txt + ecarts
    k = min(1, libre / total) if total > 0 else 1
    y = (haut + bas) / 2 - total * k / 2
    if a_emb:
        embleme(Crayon(ImageDraw.Draw(masque), (50 - h_emb * k / 2) * u, y * u, h_emb * k * u),
                m["embleme"])
        y += (h_emb + 5) * k
    if a_gal:
        c = Crayon(ImageDraw.Draw(masque), (50 - 50 * k) * u, (y + h_gal * k / 2 - 50 * k) * u, T * k)
        place = larg / k * (1 if seul else .8)
        galon(c, m["galon"], m["nombre"], 50, not seul, place)
        if m["galon"] == "bicolore":
            dore = Image.new("L", (T, T), 0)
            c.d = ImageDraw.Draw(dore)
            galon(c, "pairs", m["nombre"], 50, not seul, place)
        y += (h_gal + 5) * k
    if m["texte"]:
        t, place = h_txt * k * 1.25, larg * u * (.72 if m["forme"] == "ecu" and not seul else 1.05)
        chemin = str(police_pour(m["texte"]))
        f = ImageFont.truetype(chemin, int(t * u))
        while f.getlength(m["texte"]) > place and t > 6:
            t *= .94
            f = ImageFont.truetype(chemin, int(t * u))
        ImageDraw.Draw(masque).text((T / 2, (y + h_txt * k / 2) * u), m["texte"], font=f, fill=255,
                                    anchor="mm")
    ombre = Image.new("L", (T, T), 0)
    ombre.paste(masque, (0, int(1.3 * u)))
    img.paste(melange(fond, (0, 0, 0), .45) + (255,), (0, 0), ombre)
    img.paste(fil + (255,), (0, 0), masque)
    if dore:
        img.paste(couleur(OR) + (255,), (0, 0), dore)
    return img.resize((taille, taille), Image.LANCZOS)


def police_pour(texte, gras=True):
    """Barlow pour l'alphabet latin, Noto Sans pour le grec et le cyrillique."""
    if any(ord(c) > 0x24F and not 0x2000 <= ord(c) <= 0x206F and c != "€" for c in texte):
        return POLICES / "NotoSans-Bold.ttf"
    return POLICES / ("Barlow-SemiBold.ttf" if gras else "Barlow-Medium.ttf")


def en_png(m, taille=160):
    cle = json.dumps([m, taille], sort_keys=True)
    if taille > 160:  # aperçu de l'atelier : change à chaque geste
        return _png(cle)
    return prets().get(hashlib.sha1(cle.encode()).hexdigest()) or _png_garde(cle)


def _png(cle):
    m, taille = json.loads(cle)
    sortie = io.BytesIO()
    dessiner(m, taille).save(sortie, "PNG")
    return "data:image/png;base64," + base64.b64encode(sortie.getvalue()).decode()


_png_garde = lru_cache(64)(_png)

# Les insignes fournis sont dessinés d'avance : sur Render gratuit, tout redessiner au
# démarrage bloquait la première page plus de 10 s. Après un changement de ce fichier,
# relancer « python insignes.py » ; en attendant, ils sont simplement redessinés.
PRETS = Path(__file__).parent / "insignes.json"


def empreinte():
    return hashlib.sha1(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


@lru_cache(1)
def prets():
    try:
        d = json.loads(PRETS.read_text(encoding="utf-8"))
        return d["images"] if d["empreinte"] == empreinte() else {}
    except (OSError, ValueError, KeyError):
        return {}


def preparer():
    lots = [(m, 160) for lib, *_ in COLLECTIONS.values() for _, _, m in lib.values()]
    lots += [(modele(embleme=c), 96) for c in EMBLEMES]
    cles = [json.dumps([m, t], sort_keys=True) for m, t in lots]
    images = {hashlib.sha1(c.encode()).hexdigest(): _png(c) for c in cles}
    PRETS.write_text(json.dumps({"empreinte": empreinte(), "images": images}, indent=0), encoding="utf-8")


if __name__ == "__main__":
    preparer()
