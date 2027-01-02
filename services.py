"""Les services gérés par le site : un bot Discord par service, une seule page pour tous.

Pour en ajouter un : une entrée ici, ses insignes dans insignes.py, ses grades dans grades.py."""
from dataclasses import dataclass

import rendu


@dataclass(frozen=True)
class Service:
    code: str
    nom: str
    variable: str  # variable d'environnement qui contient le token
    table: str  # les réglages de chaque bot sont séparés, même sur un serveur commun
    commande: str
    theme: rendu.Theme
    complet: bool  # mandats et matricules, en plus des équipes, formulaires et rapports
    logo: str
    exemple: str  # aide affichée quand il n'y a encore aucune équipe
    embleme: str
    defaut: str  # insigne affiché à défaut


GENDARMERIE = Service("gendarmerie", "Gendarmerie", "DISCORD_TOKEN", "serveurs", "hierarchie",
                      rendu.GENDARMERIE, True, "logo.png",
                      "Par exemple « Général », puis « Colonel » en dessous.", "grenade", "grenade1")
POMPIERS = Service("pompiers", "Pompiers", "DISCORD_TOKEN_POMPIERS", "serveurs_pompiers", "pompiers",
                   rendu.POMPIERS, False, "logo-pompiers.png",
                   "Par exemple « Capitaine », puis « Adjudant » en dessous.", "flamme", "sp-caserne")
SERVICES = {s.code: s for s in (GENDARMERIE, POMPIERS)}
