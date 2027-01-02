"""Stockage des serveurs : Supabase (ou tout autre Postgres) si DATABASE_URL est défini,
sinon un simple fichier donnees.json pour essayer sur son PC."""
import asyncio
import copy
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

FICHIER = Path(__file__).parent / "donnees.json"
FICHIER_DEMANDES = FICHIER.with_name("demandes.json")
FICHIER_RAPPORTS = FICHIER.with_name("rapports.json")
FICHIER_MESURES = FICHIER.with_name("mesures.json")
FICHIER_VISITES = FICHIER.with_name("visites.json")
PAUSE_VISITE = 30 * 60  # au-delà, revenir sur le site compte comme une nouvelle visite
# Schéma à part : il cohabite avec un autre projet, et l'API publique de Supabase,
# qui n'expose que le schéma « public », ne peut pas le lire.
CREATION = """
create schema if not exists hierarchie_gn;
create table if not exists hierarchie_gn.serveurs (
    id bigint primary key,
    donnees jsonb not null,
    maj timestamptz not null default now()
);
create table if not exists hierarchie_gn.serveurs_pompiers (
    id bigint primary key,
    donnees jsonb not null,
    maj timestamptz not null default now()
);
create table if not exists hierarchie_gn.demandes (
    id bigint generated always as identity primary key,
    serveur bigint not null,
    formulaire text not null,
    auteur bigint not null,
    statut text not null default 'attente',
    donnees jsonb not null,
    cree timestamptz not null default now()
);
create table if not exists hierarchie_gn.demandes_pompiers (
    id bigint generated always as identity primary key,
    serveur bigint not null,
    formulaire text not null,
    auteur bigint not null,
    statut text not null default 'attente',
    donnees jsonb not null,
    cree timestamptz not null default now()
);
create table if not exists hierarchie_gn.mesures (
    serveur bigint not null,
    jour date not null,
    membres integer not null,
    primary key (serveur, jour)
);
create table if not exists hierarchie_gn.trafic (
    jour date primary key,
    octets bigint not null
);
-- Avant ce compteur : le chiffre lu chez Render le 2 janvier 2027.
insert into hierarchie_gn.trafic values ('2027-01-02', 226000000) on conflict do nothing;
create table if not exists hierarchie_gn.visites (
    membre bigint not null,
    debut bigint not null,
    fin bigint not null,
    primary key (membre, debut)
);
create table if not exists hierarchie_gn.rapports (
    message bigint primary key,
    serveur bigint not null,
    salon bigint not null,
    auteur bigint not null,
    numero text not null,
    donnees jsonb not null,
    cree timestamptz not null default now()
);
create index if not exists rapports_liste on hierarchie_gn.rapports (serveur, cree desc);
create table if not exists hierarchie_gn.rapports_pompiers (
    message bigint primary key,
    serveur bigint not null,
    salon bigint not null,
    auteur bigint not null,
    numero text not null,
    donnees jsonb not null,
    cree timestamptz not null default now()
);
create index if not exists rapports_pompiers_liste on hierarchie_gn.rapports_pompiers (serveur, cree desc);
create index if not exists demandes_liste on hierarchie_gn.demandes (serveur, statut, id desc);
create unique index if not exists demandes_une_en_attente
    on hierarchie_gn.demandes (serveur, formulaire, auteur) where statut = 'attente';
create index if not exists demandes_pompiers_liste on hierarchie_gn.demandes_pompiers (serveur, statut, id desc);
create unique index if not exists demandes_pompiers_une_en_attente
    on hierarchie_gn.demandes_pompiers (serveur, formulaire, auteur) where statut = 'attente';
"""


def adresse_propre(url, passe=""):
    """Ne garde que sslmode : les autres options d'URL ne sont pas comprises par asyncpg.
    Un mot de passe donné à part remplace celui de l'adresse, quels que soient ses caractères."""
    u = urlsplit(url.strip())
    if passe.strip():
        acces, _, hote = u.netloc.rpartition("@")
        u = u._replace(netloc=f"{acces.partition(':')[0]}:{quote(passe.strip(), safe='')}@{hote}")
    options = [(k, v) for k, v in parse_qsl(u.query) if k == "sslmode"]
    local = u.hostname in ("localhost", "127.0.0.1", None)
    if not options and not local:
        options = [("sslmode", "require")]
    return urlunsplit((u.scheme, u.netloc, u.path, urlencode(options), ""))


class Base:
    def __init__(self, url=None):
        self.url = url if url is not None else os.environ.get("DATABASE_URL", "")
        self.donnees = {}
        self.demandes_locales = []  # sans base de données seulement
        self.mesures_locales = {}
        self.trafic_local = {}
        self.visites_locales = []  # [membre, début, fin], en secondes
        self.vues = {}  # dernière visite de chacun, pour ne pas écrire à chaque clic
        self.verrou_visites = asyncio.Lock()
        self.pool = None
        self.verrou = asyncio.Lock()
        self.table, self.fichier = "serveurs", None
        self.demandes, self.fichier_demandes = "demandes", FICHIER_DEMANDES
        self.table_rapports, self.fichier_rapports = "rapports", FICHIER_RAPPORTS
        self.rapports_locaux = []

    async def ouvrir(self):
        if not self.url:
            if FICHIER.exists():
                self.donnees = json.loads(FICHIER.read_text(encoding="utf-8"))
            if self.fichier_demandes.exists():
                self.demandes_locales = json.loads(self.fichier_demandes.read_text(encoding="utf-8"))
            self.lire_rapports()
            if FICHIER_MESURES.exists():
                self.mesures_locales = json.loads(FICHIER_MESURES.read_text(encoding="utf-8"))
            if FICHIER_VISITES.exists():
                self.visites_locales = json.loads(FICHIER_VISITES.read_text(encoding="utf-8"))
            return
        import asyncpg
        # Sans cache de requêtes : obligatoire avec le « pooler » de Supabase.
        self.pool = await asyncpg.create_pool(
            adresse_propre(self.url, os.environ.get("DATABASE_PASSWORD", "")), min_size=0, max_size=3, statement_cache_size=0,
            max_inactive_connection_lifetime=60, command_timeout=20, timeout=20)
        try:
            await self.pool.execute(CREATION)
        except asyncpg.InvalidPasswordError:
            raise SystemExit("Supabase refuse le mot de passe : vérifie DATABASE_PASSWORD.")
        await self.charger()

    async def charger(self):
        lignes = await self.sql(f"select id, donnees from hierarchie_gn.{self.table}")
        self.donnees = {str(l["id"]): json.loads(l["donnees"]) for l in lignes}

    async def annexe(self, table):
        """Les réglages d'un autre bot : même connexion, mais une table ou un fichier à part."""
        autre = copy.copy(self)
        autre.table, autre.fichier = table, FICHIER.with_name(f"{FICHIER.stem}-{table}.json")
        autre.donnees, autre.verrou = {}, asyncio.Lock()
        autre.demandes = table.replace("serveurs", "demandes")
        autre.fichier_demandes = FICHIER_DEMANDES.with_name(f"{FICHIER_DEMANDES.stem}-{table}.json")
        autre.demandes_locales = []
        autre.table_rapports, autre.rapports_locaux = table.replace("serveurs", "rapports"), []
        autre.fichier_rapports = FICHIER_RAPPORTS.with_name(f"{FICHIER_RAPPORTS.stem}-{table}.json")
        if not self.pool:
            autre.lire_rapports()
        if self.pool:
            await autre.charger()
        elif autre.fichier.exists():
            autre.donnees = json.loads(autre.fichier.read_text(encoding="utf-8"))
        if not self.pool and autre.fichier_demandes.exists():
            autre.demandes_locales = json.loads(autre.fichier_demandes.read_text(encoding="utf-8"))
        return autre

    async def fermer(self):
        if self.pool:
            await self.pool.close()

    def conf(self, guild_id):
        return self.donnees.setdefault(str(guild_id), {})

    async def sauver(self, guild_id):
        async with self.verrou:  # les écritures gardent leur ordre
            texte = json.dumps(self.conf(guild_id), ensure_ascii=False)
            if not self.pool:
                self.ecrire(self.fichier or FICHIER, self.donnees)
                return
            await self.sql(
                f"insert into hierarchie_gn.{self.table} (id, donnees) values ($1, $2::jsonb) "
                "on conflict (id) do update set donnees = excluded.donnees, maj = now()",
                int(guild_id), texte)

    @staticmethod
    def ecrire(fichier, contenu):
        temp = fichier.with_suffix(".tmp")
        temp.write_text(json.dumps(contenu, indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(fichier)

    async def sql(self, requete, *valeurs):
        """Exécute une requête, en réessayant si la connexion a été coupée."""
        import asyncpg
        for essai in range(3):
            try:
                return await self.pool.fetch(requete, *valeurs)
            except (OSError, asyncpg.PostgresConnectionError, asyncpg.InterfaceError,
                    asyncio.TimeoutError):
                if essai == 2:
                    raise
                await asyncio.sleep(1 + essai)

    # ------------------------------------------------------------ statistiques

    async def mesurer(self, nombres):
        """Garde le nombre de membres du jour : {serveur: membres}. La dernière mesure gagne."""
        if not nombres:
            return
        jour = datetime.now(timezone.utc).date()
        if self.pool:
            await self.sql(
                "insert into hierarchie_gn.mesures (serveur, jour, membres) "
                "select s, $1, n from unnest($2::bigint[], $3::int[]) t(s, n) "
                "on conflict (serveur, jour) do update set membres = excluded.membres",
                jour, list(nombres), list(nombres.values()))
            return
        for serveur, n in nombres.items():
            self.mesures_locales.setdefault(str(serveur), {})[jour.isoformat()] = n
        self.ecrire(FICHIER_MESURES, self.mesures_locales)

    async def mesures(self, jours):
        """{serveur: {jour: membres}} sur la période."""
        debut, res = datetime.now(timezone.utc).date() - timedelta(days=jours), {}
        if self.pool:
            for l in await self.sql("select serveur, jour, membres from hierarchie_gn.mesures "
                                    "where jour >= $1 order by jour", debut):
                res.setdefault(l["serveur"], {})[l["jour"].isoformat()] = l["membres"]
            return res
        return {int(s): {j: n for j, n in sorted(v.items()) if j >= debut.isoformat()}
                for s, v in self.mesures_locales.items()}

    # Ce que le serveur a envoyé sur Internet : l'hébergeur gratuit en limite la quantité par mois.

    async def ajouter_trafic(self, octets):
        jour = datetime.now(timezone.utc).date()
        if self.pool:
            await self.sql("insert into hierarchie_gn.trafic as t values ($1, $2) "
                           "on conflict (jour) do update set octets = t.octets + excluded.octets", jour, octets)
        else:
            self.trafic_local[jour] = self.trafic_local.get(jour, 0) + octets

    async def trafic_du_mois(self):
        debut = datetime.now(timezone.utc).date().replace(day=1)
        if self.pool:
            l = await self.sql("select coalesce(sum(octets), 0)::bigint n from hierarchie_gn.trafic where jour >= $1", debut)
            return l[0]["n"]
        return sum(n for j, n in self.trafic_local.items() if j >= debut)

    async def bilan_demandes(self, jours):
        """Des nombres seulement, jamais les réponses : ({serveur: {statut: n}}, {serveur: {jour: n}})."""
        debut, statuts, recues = datetime.now(timezone.utc).date() - timedelta(days=jours), {}, {}
        if self.pool:
            lignes = await self.sql(
                "select serveur, statut, (cree at time zone 'utc')::date jour, count(*)::int n "
                f"from hierarchie_gn.{self.demandes} group by 1, 2, 3")
        else:
            lignes = [{"serveur": x["serveur"], "statut": x["statut"], "n": 1,
                       "jour": datetime.fromtimestamp(x["cree"], timezone.utc).date()}
                      for x in self.demandes_locales]
        for l in lignes:
            s = statuts.setdefault(l["serveur"], {})
            s[l["statut"]] = s.get(l["statut"], 0) + l["n"]
            if l["jour"] >= debut:
                r, j = recues.setdefault(l["serveur"], {}), l["jour"].isoformat()
                r[j] = r.get(j, 0) + l["n"]
        return statuts, recues

    # Visites des gérants sur le site : début et fin, jamais ce qu'ils ont fait.

    async def visiter(self, membre, t=None):
        t = int(t or time.time())
        async with self.verrou_visites:
            d = self.vues.get(membre)
            if not d:  # premier passage depuis le démarrage du bot
                d = max(((a, b) for a, b in (await self.visites([membre], 2)).get(membre, [])), default=None)
            if d and t - d[1] < 60:
                self.vues[membre] = d
                return
            suite = d and t - d[1] < PAUSE_VISITE
            debut = d[0] if suite else t
            if self.pool:
                await self.sql("insert into hierarchie_gn.visites (membre, debut, fin) values ($1, $2, $3) "
                               "on conflict (membre, debut) do update set fin = excluded.fin", membre, debut, t)
            else:
                self.visites_locales = [v for v in self.visites_locales if v[:2] != [membre, debut]]
                self.visites_locales.append([membre, debut, t])
                self.ecrire(FICHIER_VISITES, self.visites_locales)
            self.vues[membre] = (debut, t)

    async def visites(self, membres, jours):
        """{membre: [(début, fin)]}, de la plus récente à la plus ancienne."""
        depuis, res = int(time.time()) - jours * 86400, {}
        if self.pool:
            lignes = [tuple(l) for l in await self.sql(
                "select membre, debut, fin from hierarchie_gn.visites "
                "where membre = any($1::bigint[]) and fin >= $2", list(membres), depuis)]
        else:
            voulus = set(membres)
            lignes = [v for v in self.visites_locales if v[0] in voulus and v[2] >= depuis]
        for m, debut, fin in sorted(lignes, key=lambda v: -v[1]):
            res.setdefault(m, []).append((debut, fin))
        return res

    async def oublier_visites(self, jours):
        depuis = int(time.time()) - jours * 86400
        if self.pool:
            await self.sql("delete from hierarchie_gn.visites where fin < $1", depuis)
        else:
            self.visites_locales = [v for v in self.visites_locales if v[2] >= depuis]

    # ------------------------------------------------------------ rapports d'intervention

    def lire_rapports(self):
        if self.fichier_rapports.exists():
            self.rapports_locaux = json.loads(self.fichier_rapports.read_text(encoding="utf-8"))

    async def garder_rapport(self, serveur, salon, message, auteur, numero, donnees):
        if self.pool:
            await self.sql(
                f"insert into hierarchie_gn.{self.table_rapports} (message, serveur, salon, auteur, numero, donnees) "
                "values ($1, $2, $3, $4, $5, $6::jsonb) on conflict (message) do nothing",
                message, serveur, salon, auteur, numero, json.dumps(donnees, ensure_ascii=False))
            return
        self.rapports_locaux.append({"message": message, "serveur": serveur, "salon": salon, "auteur": auteur,
                                     "numero": numero, "donnees": donnees, "cree": int(time.time())})
        self.ecrire(self.fichier_rapports, self.rapports_locaux)

    async def oublier_rapports(self, serveur, messages):
        """Un rapport supprimé dans Discord disparaît aussi de la carte et du casier."""
        if self.pool:
            await self.sql(f"delete from hierarchie_gn.{self.table_rapports} "
                           "where serveur = $1 and message = any($2::bigint[])", serveur, list(messages))
            return
        reste = [x for x in self.rapports_locaux if x["serveur"] != serveur or x["message"] not in messages]
        if len(reste) != len(self.rapports_locaux):
            self.rapports_locaux = reste
            self.ecrire(self.fichier_rapports, reste)

    async def rapports(self, serveur, limite, message=None):
        """Les plus récents d'abord, sans le récit, ou un seul rapport en entier."""
        if self.pool:
            quoi, filtre = ("donnees", "message = $2 and $3 > 0") if message else ("donnees - 'faits' donnees", "$2::bigint is null")
            l = await self.sql(
                f"select message, salon, auteur, numero, {quoi}, extract(epoch from cree)::bigint cree "
                f"from hierarchie_gn.{self.table_rapports} where serveur = $1 and {filtre} "
                "order by cree desc, message desc limit $3", serveur, message, limite)
        else:
            l = [x for x in reversed(self.rapports_locaux)
                 if x["serveur"] == serveur and message in (None, x["message"])][:limite]
        res = []
        for x in l:
            d = x["donnees"] if isinstance(x["donnees"], dict) else json.loads(x["donnees"])
            res.append({**{k: v for k, v in d.items() if message or k != "faits"},
                        **{k: x[k] for k in ("message", "salon", "auteur", "numero", "cree")}})
        return res

    # ------------------------------------------------------------ demandes

    COLONNES = "id, serveur, formulaire, auteur, statut, donnees, extract(epoch from cree)::bigint cree"

    @staticmethod
    def demande(l):
        donnees = l["donnees"] if isinstance(l["donnees"], dict) else json.loads(l["donnees"])
        return {"id": l["id"], "formulaire": l["formulaire"], "auteur": l["auteur"],
                "statut": l["statut"], "cree": l["cree"], **donnees}

    async def deposer(self, serveur, formulaire, auteur, donnees):
        """Une seule demande en attente par personne et par formulaire : la base le garantit."""
        double = ValueError("Tu as déjà une demande en attente")
        if self.pool:
            import asyncpg
            try:
                l = await self.sql(
                    f"insert into hierarchie_gn.{self.demandes} (serveur, formulaire, auteur, donnees) "
                    "values ($1, $2, $3, $4::jsonb) returning id",
                    serveur, formulaire, auteur, json.dumps(donnees, ensure_ascii=False))
            except asyncpg.UniqueViolationError:
                raise double
            return l[0]["id"]
        d = {"serveur": serveur, "formulaire": formulaire, "auteur": auteur, "statut": "attente"}
        if any(all(x[k] == v for k, v in d.items()) for x in self.demandes_locales):
            raise double
        ident = max((x["id"] for x in self.demandes_locales), default=0) + 1
        self.demandes_locales.append({"id": ident, **d, "donnees": donnees, "cree": int(time.time())})
        self.ecrire(self.fichier_demandes, self.demandes_locales)
        return ident

    async def lister(self, serveur, statut, limite=100):
        if self.pool:
            l = await self.sql(f"select {self.COLONNES} from hierarchie_gn.{self.demandes} "
                               "where serveur = $1 and statut = $2 order by id desc limit $3",
                               serveur, statut, limite)
        else:
            l = [x for x in reversed(self.demandes_locales)
                 if x["serveur"] == serveur and x["statut"] == statut][:limite]
        return [self.demande(x) for x in l]

    async def compter(self, serveur):
        if self.pool:
            l = await self.sql(f"select statut, count(*) n from hierarchie_gn.{self.demandes} "
                               "where serveur = $1 group by statut", serveur)
            return {x["statut"]: x["n"] for x in l}
        res = {}
        for x in self.demandes_locales:
            if x["serveur"] == serveur:
                res[x["statut"]] = res.get(x["statut"], 0) + 1
        return res

    async def derniere(self, serveur, formulaire, auteur):
        if self.pool:
            l = await self.sql(f"select {self.COLONNES} from hierarchie_gn.{self.demandes} where serveur = $1 "
                               "and formulaire = $2 and auteur = $3 order by id desc limit 1",
                               serveur, formulaire, auteur)
        else:
            l = [x for x in reversed(self.demandes_locales) if x["serveur"] == serveur
                 and x["formulaire"] == formulaire and x["auteur"] == auteur][:1]
        return self.demande(l[0]) if l else None

    async def trancher(self, serveur, ident, statut, decision):
        """Enregistre la décision, ou renvoie None si un autre membre du staff a déjà répondu."""
        if self.pool:
            l = await self.sql(
                f"update hierarchie_gn.{self.demandes} set statut = $3, donnees = donnees || $4::jsonb "
                f"where serveur = $1 and id = $2 and statut = 'attente' returning {self.COLONNES}",
                serveur, ident, statut, json.dumps(decision, ensure_ascii=False))
        else:
            l = [x for x in self.demandes_locales if x["serveur"] == serveur and x["id"] == ident
                 and x["statut"] == "attente"]
            for x in l:
                x["statut"] = statut
                x["donnees"].update(decision)
            self.ecrire(self.fichier_demandes, self.demandes_locales)
        return self.demande(l[0]) if l else None
