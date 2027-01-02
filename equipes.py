"""Équipes d'un serveur : une liste rangée de haut en bas, chaque équipe pouvant être
placée sous une autre, plus les insignes créés pour ce serveur."""
import re

import insignes

MAX_EQUIPES = 25  # limite d'un menu déroulant Discord
IDENT = r"[a-z0-9]{1,32}"


def ranger(liste):
    """Remet la liste dans l'ordre d'affichage et calcule la profondeur de chaque équipe."""
    enfants = {}
    for e in liste:
        enfants.setdefault(e["parent"], []).append(e)
    res, pile = [], [(e, 0) for e in reversed(enfants.get(None, []))]
    while pile:
        e, p = pile.pop()
        res.append((e, p))
        pile += [(x, p + 1) for x in reversed(enfants.get(e["id"], []))]
    return res


def photo(liste):
    """Qui est dans quelle équipe, pour comparer plus tard."""
    return {e["id"]: list(e["membres"]) for e in liste}


def promotions(avant, liste):
    """Membres montés en grade depuis la photo `avant` : [(membre, ancienne équipe, nouvelle)].

    Monter, c'est rejoindre une équipe plus haute dans l'arbre. Si rien n'est emboîté, c'est
    l'ordre de la liste qui compte. Déplacer ou renommer une équipe ne promeut personne."""
    rangees = ranger(liste)
    plat = all(p == 0 for _, p in rangees)
    rang = {e["id"]: (i if plat else p) for i, (e, p) in enumerate(rangees)}
    index = {e["id"]: e for e, _ in rangees}
    anciennes, actuelles = {}, {}
    for ident, membres in avant.items():
        for m in membres if ident in rang else ():
            anciennes.setdefault(m, []).append(ident)
    for e, _ in rangees:
        for m in e["membres"]:
            actuelles.setdefault(m, []).append(e["id"])
    res = []
    for m, siennes in actuelles.items():
        if m not in anciennes:
            continue  # première équipe : une arrivée, pas une promotion
        haut, avant_haut = min(siennes, key=rang.get), min(anciennes[m], key=rang.get)
        if haut not in anciennes[m] and rang[haut] < rang[avant_haut]:
            res.append((m, index[avant_haut], index[haut]))
    return sorted(res, key=lambda r: rang[r[2]["id"]])


def valider(brut, service="gendarmerie"):
    """Vérifie les équipes envoyées par le site. Lève ValueError avec un message lisible."""
    if not isinstance(brut, list):
        raise ValueError("Format inattendu")
    if len(brut) > MAX_EQUIPES:
        raise ValueError(f"{MAX_EQUIPES} équipes au maximum")
    propres, ids = [], set()
    for e in brut:
        if not isinstance(e, dict):
            raise ValueError("Format inattendu")
        ident, parent, insigne = e.get("id"), e.get("parent"), e.get("insigne") or ""
        membres = e.get("membres")
        if not isinstance(ident, str) or not re.fullmatch(IDENT, ident) or ident in ids:
            raise ValueError("Identifiant d'équipe invalide")
        if parent is not None and not isinstance(parent, str):
            raise ValueError("Équipe parente introuvable")
        if not isinstance(insigne, str) or insigne and insigne not in insignes.COLLECTIONS[service][0] \
                and not re.fullmatch("p:" + IDENT, insigne):
            raise ValueError("Insigne inconnu")
        if not isinstance(membres, list) or len(membres) > 1000 or not all(
                isinstance(m, str) and re.fullmatch(r"\d{15,21}", m) for m in membres):
            raise ValueError("Liste de membres invalide")
        ids.add(ident)
        nom = " ".join(str(e.get("nom") or "").split())[:60] or "Sans nom"
        propres.append({"id": ident, "nom": nom, "parent": parent, "insigne": insigne,
                        "membres": list(dict.fromkeys(membres))})
    if any(e["parent"] is not None and e["parent"] not in ids for e in propres):
        raise ValueError("Équipe parente introuvable")
    rangees = [e for e, _ in ranger(propres)]
    if len(rangees) != len(propres):
        raise ValueError("Une équipe ne peut pas être sous elle-même")
    return rangees


def valider_persos(brut):
    if not isinstance(brut, list):
        raise ValueError("Format inattendu")
    if len(brut) > insignes.MAX_PERSOS:
        raise ValueError(f"{insignes.MAX_PERSOS} insignes personnels au maximum")
    res, ids = [], set()
    for p in brut:
        ident = p.get("id") if isinstance(p, dict) else None
        if not isinstance(ident, str) or not re.fullmatch(IDENT, ident) or ident in ids:
            raise ValueError("Insigne invalide")
        ids.add(ident)
        res.append({"id": ident, "nom": " ".join(str(p.get("nom") or "").split())[:40] or "Sans nom",
                    "modele": insignes.valider(p.get("modele"))})
    return res
