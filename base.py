"""Stockage des serveurs : Supabase (ou tout autre Postgres) si DATABASE_URL est défini,
sinon un simple fichier donnees.json pour essayer sur son PC."""
import asyncio
import json
import os
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

FICHIER = Path(__file__).parent / "donnees.json"
# Schéma à part : il cohabite avec un autre projet, et l'API publique de Supabase,
# qui n'expose que le schéma « public », ne peut pas le lire.
CREATION = """
create schema if not exists hierarchie_gn;
create table if not exists hierarchie_gn.serveurs (
    id bigint primary key,
    donnees jsonb not null,
    maj timestamptz not null default now()
);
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
        self.pool = None
        self.verrou = asyncio.Lock()

    async def ouvrir(self):
        if not self.url:
            if FICHIER.exists():
                self.donnees = json.loads(FICHIER.read_text(encoding="utf-8"))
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
                temp = FICHIER.with_suffix(".tmp")
                temp.write_text(json.dumps(self.donnees, indent=2, ensure_ascii=False),
                                encoding="utf-8")
                temp.replace(FICHIER)
                return
            import asyncpg
            for essai in range(3):
                try:
                    await self.pool.execute(
                        "insert into hierarchie_gn.serveurs (id, donnees) values ($1, $2::jsonb) "
                        "on conflict (id) do update set donnees = excluded.donnees, maj = now()",
                        int(guild_id), texte)
                    return
                except (OSError, asyncpg.PostgresConnectionError, asyncpg.InterfaceError,
                        asyncio.TimeoutError):
                    if essai == 2:
                        raise
                    await asyncio.sleep(1 + essai)
