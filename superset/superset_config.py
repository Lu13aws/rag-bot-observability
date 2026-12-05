"""Superset configuration for the local demo (not for production).

- Metadata database: SQLite in the Docker volume (single user, local only).
- Secret key from the git-ignored superset/.env.
- Query results are cached for one hour, so dashboards stay current
  (NFR-01) and repeated views do not re-query Athena.
"""
import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
SQLALCHEMY_DATABASE_URI = "sqlite:////app/superset_home/superset.db?check_same_thread=false"

DATA_CACHE_CONFIG = {
    "CACHE_TYPE": "SimpleCache",
    "CACHE_DEFAULT_TIMEOUT": 3600,
}

# No example dashboards and datasets.
SUPERSET_LOAD_EXAMPLES = False

# Debugging: SUPERSET_LOG_QUERIES=1 in superset/.env prints every SQL query
# sent to Athena to the container log.
if os.environ.get("SUPERSET_LOG_QUERIES") == "1":
    def QUERY_LOGGER(database, query, schema=None, *args, **kwargs):  # noqa: N802
        print(f"QUERY_LOG {' '.join(str(query).split())}", flush=True)
