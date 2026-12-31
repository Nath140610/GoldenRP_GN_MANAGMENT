"""Stockage des serveurs : Supabase (ou tout autre Postgres) si DATABASE_URL est défini,
sinon un simple fichier donnees.json pour essayer sur son PC."""
import asyncio
import json
import os
import time
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

FICHIER = Path(__file__).parent / "donnees.json"
FICHIER_DEMANDES = FICHIER.with_name("demandes.json")
# Schéma à part : il cohabite avec un autre projet, et l'API publique de Supabase,
# qui n'expose que le schéma « public », ne peut pas le lire.
CREATION = """
create schema if not exists hierarchie_gn;
create table if not exists hierarchie_gn.serveurs (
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
create index if not exists demandes_liste on hierarchie_gn.demandes (serveur, statut, id desc);
create unique index if not exists demandes_une_en_attente
    on hierarchie_gn.demandes (serveur, formulaire, auteur) where statut = 'attente';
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
        self.pool = None
        self.verrou = asyncio.Lock()

    async def ouvrir(self):
        if not self.url:
            if FICHIER.exists():
                self.donnees = json.loads(FICHIER.read_text(encoding="utf-8"))
            if FICHIER_DEMANDES.exists():
                self.demandes_locales = json.loads(FICHIER_DEMANDES.read_text(encoding="utf-8"))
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
        lignes = await self.pool.fetch("select id, donnees from hierarchie_gn.serveurs")
        self.donnees = {str(l["id"]): json.loads(l["donnees"]) for l in lignes}

    async def fermer(self):
        if self.pool:
            await self.pool.close()

    def conf(self, guild_id):
        return self.donnees.setdefault(str(guild_id), {})

    async def sauver(self, guild_id):
        async with self.verrou:  # les écritures gardent leur ordre
            texte = json.dumps(self.conf(guild_id), ensure_ascii=False)
            if not self.pool:
                self.ecrire(FICHIER, self.donnees)
                return
            await self.sql(
                "insert into hierarchie_gn.serveurs (id, donnees) values ($1, $2::jsonb) "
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
                    "insert into hierarchie_gn.demandes (serveur, formulaire, auteur, donnees) "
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
        self.ecrire(FICHIER_DEMANDES, self.demandes_locales)
        return ident

    async def lister(self, serveur, statut, limite=100):
        if self.pool:
            l = await self.sql(f"select {self.COLONNES} from hierarchie_gn.demandes "
                               "where serveur = $1 and statut = $2 order by id desc limit $3",
                               serveur, statut, limite)
        else:
            l = [x for x in reversed(self.demandes_locales)
                 if x["serveur"] == serveur and x["statut"] == statut][:limite]
        return [self.demande(x) for x in l]

    async def compter(self, serveur):
        if self.pool:
            l = await self.sql("select statut, count(*) n from hierarchie_gn.demandes "
                               "where serveur = $1 group by statut", serveur)
            return {x["statut"]: x["n"] for x in l}
        res = {}
        for x in self.demandes_locales:
            if x["serveur"] == serveur:
                res[x["statut"]] = res.get(x["statut"], 0) + 1
        return res

    async def derniere(self, serveur, formulaire, auteur):
        if self.pool:
            l = await self.sql(f"select {self.COLONNES} from hierarchie_gn.demandes where serveur = $1 "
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
                "update hierarchie_gn.demandes set statut = $3, donnees = donnees || $4::jsonb "
                f"where serveur = $1 and id = $2 and statut = 'attente' returning {self.COLONNES}",
                serveur, ident, statut, json.dumps(decision, ensure_ascii=False))
        else:
            l = [x for x in self.demandes_locales if x["serveur"] == serveur and x["id"] == ident
                 and x["statut"] == "attente"]
            for x in l:
                x["statut"] = statut
                x["donnees"].update(decision)
            self.ecrire(FICHIER_DEMANDES, self.demandes_locales)
        return self.demande(l[0]) if l else None
