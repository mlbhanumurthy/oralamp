"""Create missing application tables in the already-provisioned database."""
import re
from pathlib import Path

import pymysql

from config import Config


def main():
    schema_path = Path(__file__).resolve().parents[1] / "database" / "oralamp.sql"
    schema = schema_path.read_text(encoding="utf-8")
    schema = re.sub(r"(?im)^\s*CREATE DATABASE IF NOT EXISTS[^;]*;\s*$", "", schema)
    schema = re.sub(r"(?im)^\s*USE\s+oralamp\s*;\s*$", "", schema)
    statements = [statement.strip() for statement in schema.split(";") if statement.strip()]

    connection = pymysql.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        database=Config.DB_NAME,
        charset=Config.DB_CHARSET,
        autocommit=True,
    )
    try:
        with connection.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
