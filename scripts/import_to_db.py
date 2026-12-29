import os
import logging
import time
from sqlalchemy.exc import OperationalError
import pandas as pd
from sqlalchemy import create_engine, text
from urllib.parse import quote_plus
from dotenv import load_dotenv

# --- 1. Setup Logging and Configuration ---
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Load environment variables from .env file
load_dotenv()

# Read database configuration from environment variables
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_DATABASE = os.getenv("DB_DATABASE")
DB_PORT = os.getenv("DB_PORT", "3306")

# CORRECTED: Point to the new 'data' directory
CSV_FILE_PATH = "datasets/MASTER_DATASET.csv"
TABLE_NAME = "compressor_data"


def load_data_to_db():
    """
    Reads data from a CSV file in chunks and loads it into the specified MySQL table.
    """
    if not all([DB_USER, DB_PASSWORD, DB_HOST, DB_DATABASE]):
        logger.critical(
            "❌ Database credentials are not fully set in the .env file. Exiting."
        )
        raise RuntimeError("Database configuration is incomplete")

    try:
        logger.info(f"Reading data from '{CSV_FILE_PATH}'...")
        chunk_iter = pd.read_csv(CSV_FILE_PATH, chunksize=1000)
        logger.info("Successfully started reading CSV data.")

        encoded_password = quote_plus(DB_PASSWORD)
        connection_str = (
            f"mysql+pymysql://{DB_USER}:{encoded_password}"
            f"@{DB_HOST}:{DB_PORT}/{DB_DATABASE}"
        )
        engine = create_engine(connection_str, pool_pre_ping=True, connect_args={"connect_timeout": 5})
        # MySQL can expose a temporary local server during initial provisioning.
        # Wait for an authenticated SQL query on the final TCP listener.
        for attempt in range(30):
            try:
                with engine.connect() as conn:
                    conn.execute(text("SELECT 1"))
                break
            except OperationalError:
                if attempt == 29:
                    raise
                logger.warning("Database TCP not ready; retrying (%s/30)", attempt + 1)
                time.sleep(10)

        # Protect an already-populated production table from accidental replacement.
        with engine.connect() as conn:
            table_exists = conn.execute(
                text("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = :database AND table_name = :table"),
                {"database": DB_DATABASE, "table": TABLE_NAME},
            ).scalar()
            if table_exists and conn.execute(
                text("SELECT EXISTS(SELECT 1 FROM compressor_data LIMIT 1)")
            ).scalar():
                logger.info(
                    f"Table '{TABLE_NAME}' already exists; skipping import to preserve existing data."
                )
                return

        logger.info(f"Loading data into table '{TABLE_NAME}'... This may take a while.")

        is_first_chunk = True
        for chunk in chunk_iter:
            if_exists_strategy = "replace" if is_first_chunk else "append"
            chunk.to_sql(
                TABLE_NAME, con=engine, if_exists=if_exists_strategy, index=False
            )
            is_first_chunk = False
            logger.info(f"Loaded a chunk of {len(chunk)} rows.")

        logger.info("\n✅ Data loaded successfully into the database!")

    except FileNotFoundError:
        logger.error(f"❌ ERROR: The file '{CSV_FILE_PATH}' was not found.")
        raise
    except Exception as e:
        logger.error(f"❌ An error occurred: {e}")
        raise


if __name__ == "__main__":
    load_data_to_db()
