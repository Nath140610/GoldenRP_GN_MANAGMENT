"""Formulaires de demande : le staff compose les questions sur le site, le bot poste un bouton
dans un salon, les membres répondent sur /demande et le staff accepte ou refuse."""
import re

IDENT = r"[a-z0-9]{1,32}"
TYPES = ("court", "long", "choix", "cases")
MAX_FORMULAIRES, MAX_QUESTIONS, MAX_OPTIONS = 10, 20, 12
LONGUEURS = {"court": 200, "long": 2000}
STATUTS = {"attente": "En attente", "acceptee": "Acceptée", "refusee": "Refusée"}


def ligne(brut, maxi):
    return " ".join(str(brut or "").split())[:maxi]


def paragraphe(brut, maxi):
    lignes = [" ".join(l.split()) for l in str(brut or "").splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lignes)).strip()[:maxi]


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
        questions.append(propre)
    titre = ligne(brut.get("titre"), 60)
    if not titre:
        raise ValueError("Donne un nom au formulaire")
    alerte = str(brut.get("alerte") or "")
    return {"id": ident, "titre": titre, "texte": paragraphe(brut.get("texte"), 1500),
            "ouvert": bool(brut.get("ouvert")), "questions": questions,
            "alerte": int(alerte) if alerte.isdigit() else None}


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
