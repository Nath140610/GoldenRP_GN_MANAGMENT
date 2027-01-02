"""Range les équipes du grade le plus fort au moins fort, d'après leur nom.

Les noms sont écrits à la main sur Discord : les petites fautes (« Gendrarme »,
« corp d'armer ») ne doivent pas empêcher de reconnaître un grade."""
import difflib
import re
import unicodedata

import equipes

# Mots reconnus malgré une faute. Certains sont là pour ne pas être pris pour leur voisin :
# sans « brigade », une brigade deviendrait un brigadier.
MOTS = ("directeur general generaux armee corps division colonel lieutenant commandant commandement "
        "escadron capitaine aspirant major adjudant adjoint marechal logis gendarme gendarmerie "
        "brigadier brigade eleve stagiaire recrue responsable volontaire inspecteur").split()

RANGS = [  # du plus précis au plus général ; le plus petit nombre est le plus haut grade
    (r"directeur (de |des |du )?general", 0), ("directeur", 5), ("inspecteur general", 8),
    (r"secretaire general", 115), (r"general d armee", 10), (r"corps d armee", 20),
    (r"general de division", 30), ("etat major", 48), ("general|generaux", 40),
    ("lieutenant colonel", 60), ("colonel", 50), ("commandement", 65),
    (r"commandant|chef d escadron", 70), ("capitaine", 80), ("sous lieutenant", 100),
    ("lieutenant", 90), ("aspirant", 105), ("major", 120), ("adjudant chef", 130),
    ("adjudant", 140), (r"marechal des logis chef|mdl chef|mdc", 150),
    (r"marechal des logis|mdl", 160), (r"gendarme adjoint|volontaire|gav", 200),
    (r"eleve|stagiaire|recrue|essai", 220), ("chef|responsable|gerant", 110),
    ("brigadier chef", 203), ("brigadier", 206), (r"gign|agign|psig|eri|intervention", 170),
    ("gendarme", 180),
]
INCONNU = 190  # sans grade reconnu : après les gendarmes, avant les élèves


MOTS_SP = ("controleur general colonel lieutenant commandant capitaine adjudant sergent caporal caporaux sapeur "
           "pompier equipier equipe recrue stagiaire centre garde groupe classe chef adjoint responsable infirmier").split()
RANGS_SP = [
    (r"directeur|chef de (?:centre|corps|caserne)", 5), ("controleur|general", 40), ("colonel hors classe", 49),
    ("lieutenant colonel", 60), ("colonel", 50), ("commandant", 70), ("capitaine", 80),
    ("lieutenants? hors classe", 88), ("lieutenants? (?:2|2e|2eme|deuxieme) classe", 92), ("lieutenants?", 90),
    ("adjudants? chefs?", 130), ("adjudants?", 140), ("sergents? chefs?", 150), ("sergents?", 160),
    ("caporal chef|caporaux chefs?", 170), ("caporal|caporaux", 180),
    (r"jsp|jeunes?|recrues?|stagiaires?|eleves?|essai", 220),
    (r"sapeurs? (?:pompiers? )?(?:de )?(?:1|1re|1ere|premiere) classe", 200), ("sapeurs?|equipiers?", 205),
    ("chefs? de (?:groupe|garde)", 115), ("responsable|gerant", 110),
]
TABLES = {"gendarmerie": (MOTS, RANGS), "pompiers": (MOTS_SP, RANGS_SP)}


def simplifier(nom, connus=MOTS):
    n = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", nom).lower())
    n = "".join(c for c in n if not unicodedata.combining(c))
    mots = []
    for mot in re.sub(r"[^a-z0-9]+", " ", n).split():
        proche = difflib.get_close_matches(mot, connus, 1, .8) if len(mot) >= 4 else []
        mots.append(proche[0] if proche else mot)
    return " ".join(mots)


def rang(nom, service="gendarmerie"):
    """Position du grade, ou None si le nom n'en contient aucun."""
    connus, rangs = TABLES[service]
    n = f" {simplifier(nom, connus)} "
    for motif, r in rangs:
        if re.search(f" (?:{motif}) ", n):
            second = r < 200 and re.search(" (?:adjoint|second|assistant) ", n)
            return r + 1 if second else r
    return None


def ordonner(liste, service="gendarmerie"):
    """Nouvelle liste, rangée par grade. Chaque équipe reste sous la même équipe : seul l'ordre
    entre voisines change, et deux grades égaux gardent leur ordre."""
    def cle(e):
        r = rang(e["nom"], service)
        return INCONNU if r is None else r
    return [e for e, _ in equipes.ranger(sorted(liste, key=cle))]


def a_ranger(liste, service="gendarmerie"):
    """Vrai si au moins deux grades sont reconnus et que l'ordre actuel n'est pas le bon."""
    connus = sum(rang(e["nom"], service) is not None for e in liste)
    return connus > 1 and ids(ordonner(liste, service)) != ids(e for e, _ in equipes.ranger(liste))


def ids(liste):
    return [e["id"] for e in liste]


def revenir(liste, ordre):
    """Remet l'ordre d'avant ; les équipes créées depuis passent à la fin."""
    place = {i: n for n, i in enumerate(ordre)}
    return [e for e, _ in equipes.ranger(sorted(liste, key=lambda e: place.get(e["id"], len(place))))]
