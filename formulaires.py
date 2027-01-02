"""Formulaires de demande : le staff compose les questions sur le site, le bot poste un bouton
dans un salon, les membres répondent sur /demande et le staff accepte ou refuse."""
import copy
import re

import modeles
import rendu

IDENT = r"[a-z0-9]{1,32}"
TYPES = ("court", "long", "choix", "cases")
MAX_FORMULAIRES, MAX_QUESTIONS, MAX_OPTIONS = 10, 20, 12
MAX_GROUPE = 9  # une image chacun, plus celle du titre : Discord en accepte dix par message
LONGUEURS = {"court": 200, "long": 2000}
STATUTS = {"attente": "En attente", "acceptee": "Acceptée", "refusee": "Refusée"}


def ligne(brut, maxi):
    return " ".join(str(brut or "").split())[:maxi]


def paragraphe(brut, maxi):
    lignes = [" ".join(l.split()) for l in str(brut or "").splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lignes)).strip()[:maxi]


def style(f, service):
    """Le style choisi par le staff, sinon celui que son nom évoque, sinon celui du bot."""
    if f.get("style") in rendu.STYLES:
        return f["style"]
    for code, mots in (("gign", r"gign"), ("police", r"police|pn"), ("pompiers", r"pompiers?|sapeurs?|sp"),
                       ("gendarmerie", r"gendarme(rie)?s?|gn")):
        if re.search(rf"\b({mots})\b", f["titre"], re.I):
            return code
    return service


def valider(brut, ident):
    """Vérifie un formulaire envoyé par le site. Lève ValueError avec un message lisible."""
    if not isinstance(brut, dict) or not re.fullmatch(IDENT, ident):
        raise ValueError("Format inattendu")
    questions, ids = [], set()
    recues = brut.get("questions")
    if not isinstance(recues, list) or not recues:
        raise ValueError("Ajoute au moins une question")
    if len(recues) > MAX_QUESTIONS:
        raise ValueError(f"{MAX_QUESTIONS} questions au maximum")
    for n, q in enumerate(recues, 1):
        if not isinstance(q, dict) or q.get("type") not in TYPES:
            raise ValueError("Format inattendu")
        if not isinstance(q.get("id"), str) or not re.fullmatch(IDENT, q["id"]) or q["id"] in ids:
            raise ValueError("Format inattendu")
        ids.add(q["id"])
        titre = ligne(q.get("titre"), 200)
        if not titre:
            raise ValueError(f"Écris l'intitulé de la question {n}")
        propre = {"id": q["id"], "type": q["type"], "titre": titre, "requis": bool(q.get("requis"))}
        if q["type"] in ("choix", "cases"):
            options = q.get("options")
            if not isinstance(options, list):
                raise ValueError("Format inattendu")
            options = list(dict.fromkeys(o for o in (ligne(o, 100) for o in options) if o))
            if len(options) < 2:
                raise ValueError(f"La question {n} a besoin d'au moins deux réponses différentes")
            if len(options) > MAX_OPTIONS:
                raise ValueError(f"{MAX_OPTIONS} réponses au maximum à la question {n}")
            propre["options"] = options
        if ligne(q.get("section"), 60):  # titre de la partie qui commence à cette question
            propre["section"] = ligne(q["section"], 60)
        questions.append(propre)
    titre = ligne(brut.get("titre"), 60)
    if not titre:
        raise ValueError("Donne un nom au formulaire")
    alerte = str(brut.get("alerte") or "")
    return {"id": ident, "titre": titre, "texte": paragraphe(brut.get("texte"), 1500),
            "ouvert": bool(brut.get("ouvert")), "questions": questions,
            "surveiller": bool(brut.get("surveiller", True)),
            "style": brut["style"] if brut.get("style") in tuple(rendu.STYLES) else None,
            "alerte": int(alerte) if alerte.isdigit() else None}


def ajouter_prets(c):
    """Ajoute les formulaires prêts à l'emploi, une seule fois. Renvoie True si quelque chose a changé."""
    liste = c.setdefault("formulaires", [])
    neufs = [m for m in modeles.PRETS if all(f["id"] != m["id"] for f in liste)]
    if c.get("prets") or len(liste) + len(neufs) > MAX_FORMULAIRES:
        return False
    c["prets"] = True
    liste += [{**copy.deepcopy(m), "ouvert": True, "alerte": None} for m in neufs]
    return True


def valider_groupe(brut, liste):
    """Le message qui réunit plusieurs formulaires, dans l'ordre choisi par le staff."""
    choisis, connus = brut.get("formulaires"), {f["id"] for f in liste}
    if not isinstance(choisis, list) or not all(isinstance(i, str) for i in choisis):
        raise ValueError("Format inattendu")
    choisis = [i for i in dict.fromkeys(choisis) if i in connus]
    if not choisis:
        raise ValueError("Choisis au moins un formulaire")
    if len(choisis) > MAX_GROUPE:
        raise ValueError(f"{MAX_GROUPE} formulaires au maximum dans un message")
    titre = ligne(brut.get("titre"), 60)
    if not titre:
        raise ValueError("Donne un titre au message")
    return {"id": "groupe", "titre": titre, "texte": paragraphe(brut.get("texte"), 1500),
            "ouvert": True, "formulaires": choisis}


def chercher_membre(membres, pseudo):
    """Retrouve quelqu'un par son pseudo Discord : son nom d'utilisateur d'abord, qui est unique."""
    nom = lambda t: " ".join(str(t or "").split()).removeprefix("@").casefold()
    voulu = nom(pseudo)[:100]
    if not voulu:
        raise ValueError("Écris ton pseudo Discord")
    humains = [m for m in membres if not m.bot]
    trouves = ([m for m in humains if nom(m.name) == voulu]
               or [m for m in humains if voulu in (nom(m.display_name), nom(getattr(m, "global_name", "")))])
    if not trouves:
        raise ValueError("Ce pseudo n'est pas sur le serveur Discord. Vérifie comment il s'écrit, "
                         "ou rejoins d'abord le serveur")
    if len(trouves) > 1:
        raise ValueError("Plusieurs personnes ont ce pseudo. Écris plutôt ton nom d'utilisateur, "
                         "celui en minuscules sur ton profil Discord")
    return trouves[0]


def sorties(brut):
    """Combien de fois la page a été quittée, et combien de secondes en tout, puis les captures d'écran
    et les textes sélectionnés. C'est le navigateur qui le dit : un indice pour le staff, pas une preuve."""
    if not isinstance(brut, dict) or not all(type(brut.get(k)) is int for k in ("fois", "secondes")):
        return None
    return {"fois": min(max(brut["fois"], 0), 999), "secondes": min(max(brut["secondes"], 0), 86400),
            **{k: min(max(brut[k], 0), 999) if type(brut.get(k)) is int else 0 for k in ("captures", "selections")}}


def suspect(s):
    """« 2 captures d'écran et 1 texte sélectionné », ou rien."""
    if not s:
        return ""
    c, t = s.get("captures", 0), s.get("selections", 0)
    return " et ".join([f"{c} capture{'s' if c > 1 else ''} d'écran"] * bool(c)
                       + [f"{t} texte{'s' if t > 1 else ''} sélectionné{'s' if t > 1 else ''}"] * bool(t))


def repondre(formulaire, brut):
    """Vérifie les réponses d'un membre. La question est copiée avec sa réponse : modifier le
    formulaire plus tard ne change pas les demandes déjà reçues."""
    if not isinstance(brut, dict):
        raise ValueError("Format inattendu")
    res = []
    for q in formulaire["questions"]:
        r = brut.get(q["id"])
        if q["type"] == "cases":
            r = r if isinstance(r, list) else []
            r = [o for o in q["options"] if o in r]
        elif q["type"] == "choix":
            r = r if r in q["options"] else ""
        else:
            r = str(r or "")
            if len(r) > LONGUEURS[q["type"]]:
                raise ValueError(f"Réponse trop longue : {q['titre']}")
            r = (ligne if q["type"] == "court" else paragraphe)(r, LONGUEURS[q["type"]])
        if q["requis"] and not r:
            raise ValueError(f"Il manque une réponse : {q['titre']}")
        res.append({"question": q["titre"], "reponse": r})
    return res
