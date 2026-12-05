# Superset with the Athena driver (PyAthena). The official image ships
# without database drivers.
FROM apache/superset:6.1.0

USER root
RUN if command -v uv > /dev/null; then \
      uv pip install --no-cache --python /app/.venv/bin/python "pyathena[pandas]>=3,<4"; \
    else \
      /app/.venv/bin/python -m ensurepip && \
      /app/.venv/bin/python -m pip install --no-cache-dir "pyathena[pandas]>=3,<4"; \
    fi
USER superset
