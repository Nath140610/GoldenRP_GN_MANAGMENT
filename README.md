# GoldenRP GN Management

Bot Discord pour un serveur de jeu de rôle gendarmerie. Tu organises les équipes sur un site, en
glisser-déposer, et le bot publie l'organigramme en grand dans un salon. L'image se met à jour
toute seule quand une équipe, un pseudo ou un avatar change.

![Exemple d'organigramme](site/exemple.webp)

- Équipes placées les unes sous les autres, 25 au maximum
- 40 insignes fournis, choisis automatiquement d'après le nom de l'équipe
- Atelier pour composer tes insignes (forme, couleurs, emblème, grade, texte) ou importer une image
- Fiche individuelle pour chaque membre, depuis un bouton dans Discord

Projet de jeu de rôle, sans lien avec la Gendarmerie nationale.

## Mettre en ligne : Supabase et Render

### 1. La base Supabase

Un projet existant convient : le bot range ses données dans un espace à part, `hierarchie_gn`, et ne
touche à rien d'autre. Les tables se créent toutes seules.

1. Dans ton projet Supabase, clique sur **Connect**.
2. Choisis **Session pooler** (port 5432). La connexion directe ne marche pas depuis Render : elle est
   en IPv6.
3. Copie l'adresse. Le mot de passe de la base se met à part, dans `DATABASE_PASSWORD` : remplace juste
   `[YOUR-DATABASE-PASSWORD]` par `x` dans l'adresse.

### 2. Render

1. **New > Blueprint**, puis choisis ce dépôt.
2. Render demande quatre valeurs :

| Variable | Où la trouver |
| --- | --- |
| `DISCORD_TOKEN` | Portail Discord, onglet **Bot** |
| `DISCORD_CLIENT_SECRET` | Portail Discord, onglet **OAuth2**, « Client Secret » |
| `DATABASE_URL` | L'adresse Supabase de l'étape 1 |
| `DATABASE_PASSWORD` | Le mot de passe de la base Supabase |

3. Une fois le service lancé, note son adresse, du type `https://goldenrp-gn.onrender.com`.

### 3. Le portail Discord

1. Onglet **OAuth2 > Redirects** : ajoute l'adresse du site suivie de `/retour`, par exemple
   `https://goldenrp-gn.onrender.com/retour`.
2. Onglet **Bot** : active **Server Members Intent**.

Ouvre ensuite le site, connecte-toi avec Discord et clique sur **Inviter le bot**. Seules les personnes
qui ont la permission « Gérer le serveur » peuvent modifier un serveur. Le propriétaire du bot voit en plus tous les autres serveurs, en lecture seule.

### À savoir

- L'offre gratuite de Render met le service en veille après 15 minutes sans visite : le bot passe alors
  hors ligne. Pour qu'il reste allumé, prends l'offre **Starter**.
- Un projet Supabase gratuit est mis en pause après une semaine sans activité. Il se réactive depuis
  son tableau de bord.
- Ne lance pas le bot sur ton PC et sur Render en même temps : il répondrait deux fois.

## Le bot des pompiers

Un deuxième bot, sur le même site et le même Render. Il gère les équipes, avec ses grades, ses insignes et ses
couleurs, les formulaires de demande et les rapports d'intervention ; pas encore les mandats.

1. Portail Discord : crée une application, puis onglet **Bot**, active **Server Members Intent** et copie le token.
2. Render, **Environment** : ajoute `DISCORD_TOKEN_POMPIERS` avec ce token.

Rien d'autre à remplir : l'identifiant de l'application est lu tout seul, et la connexion au site passe par le bot
de gendarmerie. Sur le site, le **+** en haut ajoute un bot au serveur affiché ou à un autre. Les deux bots peuvent
être sur le même serveur : leurs équipes, formulaires et demandes restent séparés. Dans Discord, ses commandes sont `/pompiers configurer` et
`/pompiers publier`. Si son token manque ou est refusé, le bot de gendarmerie continue normalement.

## Lancer sur un PC

Double-clique sur `Lancer.bat`. Le token est demandé la première fois et gardé dans `.env`, qui n'est
jamais envoyé sur GitHub. Le site s'ouvre dans le navigateur, et sans `DATABASE_URL` les données vont
dans `donnees.json`.

## Annonces de promotion

Sur le site, coche **Annoncer les promotions** et choisis un salon. Quand un membre passe dans une équipe
plus haute, le bot poste une image une minute après le dernier changement. Une arrivée, une rétrogradation
ou un passage au même niveau n'est pas annoncé.

## Formulaires de demande

Bouton **Formulaires** du site. Le staff compose les questions (texte court, texte long, QCM à une ou
plusieurs réponses, titres de partie), puis envoie le bouton dans un salon. Pour répondre, il suffit d'écrire son
pseudo Discord, sans se connecter : la personne doit être sur le serveur, et le staff voit que le pseudo n'est pas
vérifié. Le staff accepte ou refuse, et la personne reçoit la réponse en message privé. Les réponses ne sont visibles
que par ceux qui ont « Gérer le serveur » sur ce serveur.

La page prévient la personne de ne pas la quitter. À partir de sa première réponse, le nombre de sorties (autre onglet,
autre application) et leur durée sont montrés au staff avec la demande. C'est un indice, pas une preuve : un deuxième
appareil ne se voit pas. Une capture d'écran faite au clavier sur ordinateur, ou du texte de la page sélectionné, affiche
« Suspicion de triche » au staff, sur le site et dans le message d'alerte. Les captures faites sur téléphone sont
invisibles pour un site. Une case du formulaire coupe ce suivi.

L'onglet **Message groupé** réunit plusieurs formulaires dans un seul message Discord, avec un bouton pour chacun. Il
se met à jour quand un formulaire change de nom, ferme ou est supprimé.

Chaque formulaire a un style (Gendarmerie, GIGN, Police nationale, Pompiers) pour sa bannière Discord et sa page,
deviné d'après son nom ou choisi par le staff.

Les questionnaires Gendarmerie et GIGN de `modeles.py` sont ajoutés une seule fois au serveur de la gendarmerie.

## Ordre des grades

Si les équipes d'un serveur ne vont pas du grade le plus fort au moins fort, le site propose à son gérant
de les ranger quand il se connecte. Il voit le nouvel ordre avant d'accepter, et l'ancien est gardé pour
revenir en arrière. Le bouton **Ranger par grade** ouvre la même fenêtre à tout moment.

## Mandats et rapports

Dans **Formulaires**, l'onglet **Mandats** permet au staff de remplir un mandat (descente, perquisition,
arrêt, amener, recherche). Chaque mandat et chaque rapport a sa propre feuille : plis, taches, attache, tampon et table changent à chaque fois.
Le papier se dessine en direct, puis le bot l'envoie dans le salon choisi.

L'onglet **Rapports** poste un bouton « Faire un rapport » qui ouvre le site, sans connexion à Discord. La
première fois, le membre choisit son nom dans la liste du serveur et tape le code à six chiffres que le bot lui
envoie en message privé (dix minutes, cinq essais, cinq codes par heure). Le site le reconnaît ensuite pendant
six mois sur cet appareil ; « Changer » l'oublie. Cette preuve ne sert qu'aux rapports, jamais aux pages du staff.

Il touche ensuite l'endroit sur la carte (`site/carte.jpg`), donne la date, l'heure, son matricule, la personne
sanctionnée, l'amende et les faits. Le rapport arrive en image dans le salon choisi par le staff, avec l'extrait
de carte et l'endroit entouré. Pour changer de carte, remplacer l'image par une autre de mêmes proportions.
Chez les pompiers, il demande plutôt le type d'intervention, le lieu, les victimes et ce qu'il s'est passé.
L'auteur reçoit une copie en message privé, avec un bouton pour supprimer son rapport s'il s'est trompé, puis un autre
pour le refaire.

L'onglet **Carte** montre au staff chaque rapport sur la carte du jeu : plus un secteur a de rapports, plus il est
orange, et un point ouvre le rapport. L'onglet **Casier judiciaire** (gendarmerie) cherche une personne et donne ses
rapports et le total de ses amendes. Un rapport supprimé dans Discord en disparaît aussi. Les rapports envoyés avant
cette page n'y sont pas. La carte du site est `site/carte.webp`, celle des images `site/carte.jpg`.

## Administration

Le propriétaire du bot, tel que Discord le connaît, a un bouton **Admin** sur le site. Il y voit les
membres, les gains, les arrivées et les demandes de chaque serveur, et peut mettre le bot en pause ou le
retirer d'un serveur. Il y voit les données envoyées ce mois-ci par l'hébergement, face aux 5 Go compris dans
l'offre gratuite de Render (estimation mesurée par le serveur ; le chiffre exact est sur Render). Il voit aussi quand les gérants de chaque serveur sont
venus sur le site (90 jours gardés). Personne d'autre ne peut ouvrir cette page. Le nombre de membres est noté chaque
jour à partir de l'installation de cette version : Discord ne donne pas l'historique d'avant.

## Commandes Discord

- `/hierarchie configurer` : ouvre le site
- `/hierarchie publier` : publie l'organigramme dans le salon

## Polices

[Barlow](https://github.com/jpt/barlow) et Noto Sans, sous licence SIL Open Font (`polices/`).

## Serveurs bannis et matricules

Depuis la page d'administration, le propriétaire du bot peut bannir un serveur en écrivant une raison : le
bot le quitte, repart si on le réinvite, et les gérants voient la raison sur le site. « Débannir » annule tout,
les équipes sont gardées.

Le matricule du rapport se remplit tout seul à partir du salon `SALON_MATRICULES` de `bot.py` : le dernier
message de chacun contenant un seul nombre compte. Il faut activer « Message Content Intent » dans le portail
Discord, onglet Bot, et que le bot puisse lire ce salon et son historique.
