# MySQL

- Service definition and credentials: root `docker-compose.yml` and local `.env`.
- Initialization SQL: `mysql/init/init.sql`, mounted into `/docker-entrypoint-initdb.d` on first database initialization.
- Persistent database files: Docker named volume `mysql_data`; not a source-code folder.
- Import pipeline: `scripts/import_to_db.py` and the `db-importer` Compose service.
