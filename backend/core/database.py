import os
import pymysql
from typing import Dict, Iterator, List, Optional
import logging


class CompressorDatabase:
    """Class for managing connection and reading compressor data"""

    def __init__(
        self,
        host: str,
        user: str,
        password: str,
        database: str,
        port: int,
        table: str = "compressor_data",
    ):
        self.host = host
        self.user = user
        self.password = password
        self.database = database
        self.port = port
        self.table = table
        self.connection = None
        self.cursor = None
        self._data: List[Dict] = []
        self.index = 0

        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger("CompressorDB")

    def connect(self) -> bool:
        """Establish connection to the database"""
        try:
            self.connection = pymysql.connect(
                host=self.host,
                user=self.user,
                password=self.password,
                database=self.database,
                port=self.port,
                cursorclass=pymysql.cursors.DictCursor,
            )
            self.cursor = self.connection.cursor()
            self.logger.info("Successfully connected to the database")
            return True
        except pymysql.Error as e:
            self.logger.error(f"Error connecting to the database: {str(e)}")
            return False

    def load_data(self, query: str = None, batch_size: Optional[int] = None) -> bool:
        """
        Load data from the table in batches to avoid unbounded memory use.
        Default query is LIMIT 100; callers needing full replay should use
        iter_records() instead of materializing everything.
        """
        if not self.connection:
            self.logger.error("You must connect to the database first")
            return False

        chunk = batch_size or int(os.getenv("STREAM_BATCH_SIZE", "500"))
        base_query = f"SELECT * FROM {self.table} ORDER BY Time ASC LIMIT 100"
        sql = query or base_query
        try:
            self.cursor.execute(sql)
            self._data = []
            while True:
                rows = self.cursor.fetchmany(chunk)
                if not rows:
                    break
                self._data.extend(rows)
            self.logger.info(f"Successfully loaded {len(self._data)} records (batch={chunk})")
            return True
        except pymysql.Error as e:
            self.logger.error(f"Error reading data: {str(e)}")
            return False

    def iter_records(
        self, query: Optional[str] = None, batch_size: Optional[int] = None
    ) -> Iterator[Dict]:
        """Server-side style iteration using fetchmany without keeping full result."""
        if not self.connection:
            raise RuntimeError("You must connect to the database first")
        chunk = batch_size or int(os.getenv("STREAM_BATCH_SIZE", "500"))
        sql = query or f"SELECT * FROM {self.table} ORDER BY Time ASC"
        self.cursor.execute(sql)
        while True:
            rows = self.cursor.fetchmany(chunk)
            if not rows:
                break
            for row in rows:
                yield row

    def get_next_record(self) -> Optional[Dict]:
        """Get the next record"""
        if self.index < len(self._data):
            record = self._data[self.index]
            self.index += 1
            return record
        return None

    def reset_cursor(self) -> None:
        """Reset record cursor position"""
        self.index = 0

    @property
    def total_records(self) -> int:
        """Get total number of loaded records"""
        return len(self._data)

    def close(self) -> None:
        """Close the database connection"""
        if self.connection:
            self.connection.close()
            self.logger.info("Database connection closed")


def get_db_connection():
    """Create a raw pymysql connection from environment variables."""
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_DATABASE"),
        port=int(os.getenv("DB_PORT", "3306")),
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )
