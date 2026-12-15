import argparse
import hashlib
import json
import logging
import os
import uuid
from urllib.parse import quote_plus

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# --- 1. Setup Logging and Configuration ---
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

load_dotenv()

DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_DATABASE = os.getenv("DB_DATABASE")
DB_PORT = os.getenv("DB_PORT", "3306")

CSV_FILE_PATH = "datasets/MASTER_DATASET.csv"
TABLE_NAME = "compressor_data"


def _engine():
    encoded_password = quote_plus(DB_PASSWORD)
    connection_str = (
        f"mysql+pymysql://{DB_USER}:{encoded_password}"
        f"@{DB_HOST}:{DB_PORT}/{DB_DATABASE}"
    )
    return create_engine(connection_str)


def _ensure_schema(engine):
    """Do not drop existing tables; schema comes from init/init.sql."""
    with engine.begin() as conn:
        exists = conn.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema=:db AND table_name=:tbl"
            ),
            {"db": DB_DATABASE, "tbl": TABLE_NAME},
        ).scalar()
        if not exists:
            raise RuntimeError(
                f"Table {TABLE_NAME} does not exist. Run MySQL init.sql first; "
                "import refuses to create/replace schema."
            )


def _record_provenance(engine, batch_id: str, rows: int, mode: str):
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO data_provenance
                    (record_id, source_system, source_mode, ingestion_batch_id, content_hash, metadata)
                    VALUES (:rid, :src, :mode, :batch, :hash, :meta)
                    ON DUPLICATE KEY UPDATE
                      ingestion_batch_id=VALUES(ingestion_batch_id),
                      content_hash=VALUES(content_hash),
                      metadata=VALUES(metadata),
                      ingested_at=CURRENT_TIMESTAMP
                    """
                ),
                {
                    "rid": f"import:{batch_id}",
                    "src": "import_to_db",
                    "mode": mode,
                    "batch": batch_id,
                    "hash": hashlib.sha256(batch_id.encode()).hexdigest(),
                    "meta": json.dumps({"rows": rows, "csv": CSV_FILE_PATH}),
                },
            )
    except Exception as e:
        logger.warning("Could not write provenance row (table may be missing): %s", e)


def load_data_to_db(force_replace: bool = False, upsert: bool = True):
    """
    Idempotent-friendly CSV import.
    Default: append/upsert without dropping tables.
    --force-replace: destructive replace (explicit opt-in only).
    """
    if not all([DB_USER, DB_PASSWORD, DB_HOST, DB_DATABASE]):
        logger.critical(
            "❌ Database credentials are not fully set in the .env file. Exiting."
        )
        return

    batch_id = str(uuid.uuid4())
    try:
        logger.info(f"Reading data from '{CSV_FILE_PATH}'...")
        chunk_iter = pd.read_csv(CSV_FILE_PATH, chunksize=10000)
        engine = _engine()

        if force_replace:
            logger.warning(
                "FORCE REPLACE enabled — table will be dropped/recreated. "
                "Constraints/indexes from init.sql will be lost until re-applied."
            )
        else:
            _ensure_schema(engine)

        total = 0
        is_first_chunk = True
        for chunk in chunk_iter:
            if force_replace:
                strategy = "replace" if is_first_chunk else "append"
                chunk.to_sql(TABLE_NAME, con=engine, if_exists=strategy, index=False)
            elif upsert and "Time" in chunk.columns:
                # Staging + upsert preserves PK/indexes on target table
                staging = f"stg_{TABLE_NAME}"
                chunk.to_sql(staging, con=engine, if_exists="replace", index=False)
                cols = list(chunk.columns)
                col_list = ", ".join(f"`{c}`" for c in cols)
                updates = ", ".join(
                    f"`{c}`=VALUES(`{c}`)" for c in cols if c != "Time"
                )
                sql = (
                    f"INSERT INTO `{TABLE_NAME}` ({col_list}) "
                    f"SELECT {col_list} FROM `{staging}` "
                    f"ON DUPLICATE KEY UPDATE {updates}"
                )
                with engine.begin() as conn:
                    conn.execute(text(sql))
                    conn.execute(text(f"DROP TABLE IF EXISTS `{staging}`"))
            else:
                chunk.to_sql(TABLE_NAME, con=engine, if_exists="append", index=False)

            is_first_chunk = False
            total += len(chunk)
            logger.info(f"Loaded a chunk of {len(chunk)} rows (total={total}).")

        _record_provenance(
            engine,
            batch_id,
            total,
            "force_replace" if force_replace else "upsert",
        )
        logger.info("\n✅ Data loaded successfully into the database!")

    except FileNotFoundError:
        logger.error(f"❌ ERROR: The file '{CSV_FILE_PATH}' was not found.")
    except Exception as e:
        logger.error(f"❌ An error occurred: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Idempotent CSV → MySQL importer")
    parser.add_argument(
        "--force-replace",
        action="store_true",
        help="Drop/recreate table via pandas if_exists=replace (destructive)",
    )
    parser.add_argument(
        "--no-upsert",
        action="store_true",
        help="Append only without staging upsert",
    )
    args = parser.parse_args()
    load_data_to_db(force_replace=args.force_replace, upsert=not args.no_upsert)
