"""Formulaires prêts à l'emploi, ajoutés une seule fois au serveur de la gendarmerie.
Le staff peut ensuite les modifier ou les supprimer comme les autres."""


def _questions(*lignes):
    """Une ligne = (type, intitulé) ou (type, intitulé, titre de la partie qu'elle ouvre)."""
    return [{"id": f"q{n}", "type": l[0], "titre": l[1], "requis": True,
             **({"section": l[2]} if len(l) > 2 else {})} for n, l in enumerate(lignes, 1)]


GENDARMERIE = {
    "id": "gendarmerie", "titre": "Gendarmerie nationale", "texte": "Bonjour, voici le questionnaire.",
    "questions": _questions(
        ("court", "Quelle est la devise de la Gendarmerie nationale ?"),
        ("court", "Que signifie COB ?"),
        ("court", "Quel ministère assure la tutelle de la Gendarmerie nationale ?"),
        ("court", "Qui commande une brigade de gendarmerie ?"),
        ("court", "Que signifie OPJ ?"),
        ("court", "Quel est le numéro d'urgence de la gendarmerie et de la police ?"),
        ("long", "Quelle est la mission principale d'un gendarme ?"),
        ("court", "Que signifie PSIG ?"),
        ("court", "Quelle institution dirige la Gendarmerie nationale ?"),
        ("long", "Quel comportement doit adopter un gendarme envers un citoyen ?"),
        ("court", "Que signifie DGGN ?"),
        ("long", "Quel est le rôle de la gendarmerie départementale ?"),
        ("court", "Que signifie BMO ?"),
        ("long", "Que doit faire un gendarme face à une infraction ?"),
        ("long", "Quel est le rôle du procureur de la République ?"),
        ("court", "Que signifie GAV ?"),
        ("long", "Quelle est la mission du GIGN ?"),
        ("long", "Que doit faire un gendarme s'il constate une situation de danger ?"),
        ("long", "Pourquoi le secret professionnel est-il important ?"),
        ("long", "Pourquoi souhaitez-vous rejoindre la Gendarmerie nationale ?"))}

GIGN = {
    "id": "gign", "titre": "GIGN", "texte": "Questionnaire de recrutement RP",
    "questions": _questions(
        ("court", "Nom et prénom de votre personnage", "Informations personnelles"),
        ("court", "Âge de votre personnage"),
        ("long", "Avez-vous déjà eu des sanctions disciplinaires ?"),
        ("long", "Pourquoi souhaitez-vous rejoindre le GIGN ?", "Motivation"),
        ("long", "Qu'est-ce qui vous attire dans cette unité ?"),
        ("long", "Quelles sont vos qualités qui pourraient être utiles au GIGN ?"),
        ("long", "Quels sont vos défauts et comment comptez-vous les améliorer ?"),
        ("long", "Pourquoi devrions-nous vous choisir plutôt qu'un autre candidat ?"),
        ("long", "Que représente pour vous le travail en équipe ?"),
        ("court", "Que signifie le sigle GIGN ?", "Connaissances et comportement"),
        ("long", "Quel est le rôle principal du GIGN ?"),
        ("long", "Quelle différence faites-vous entre la gendarmerie classique et le GIGN ?"),
        ("long", "Comment réagissez-vous face à un supérieur hiérarchique qui vous donne un ordre ?"),
        ("long", "Que signifie pour vous la discipline militaire ?"),
        ("long", "Pourquoi la communication est-elle importante dans une unité d'intervention ?"),
        ("long", "Lors d'une intervention, un collègue ne respecte pas les consignes. Comment réagissez-vous ?",
         "Mise en situation RP"),
        ("long", "Vous êtes en intervention et la situation devient stressante. Comment gardez-vous votre "
                 "sang-froid ?"))}

PRETS = (GENDARMERIE, GIGN)
