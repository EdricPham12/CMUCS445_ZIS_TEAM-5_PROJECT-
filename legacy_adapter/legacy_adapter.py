import csv
import logging
import os
import shutil
import time
from datetime import datetime

import mysql.connector
from mysql.connector import Error

INPUT_DIR = os.getenv("INPUT_DIR", "/app/input")
PROCESSED_DIR = os.getenv("PROCESSED_DIR", "/app/processed")
FILE_NAME = os.getenv("FILE_NAME", "inventory.csv")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "5"))

MYSQL_HOST = os.getenv("MYSQL_HOST", "mysql")
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "noah_webstore")

logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(asctime)s - %(message)s",
)


def retry_connection(max_retries=30, delay=2):
    for attempt in range(1, max_retries + 1):
        try:
            conn = mysql.connector.connect(
                host=MYSQL_HOST,
                user=MYSQL_USER,
                password=MYSQL_PASSWORD,
                database=MYSQL_DATABASE,
            )
            if conn.is_connected():
                logging.info("Connected to MySQL.")
                return conn
        except Error as exc:
            logging.warning("Retry %s/%s: MySQL not ready (%s)", attempt, max_retries, exc)
            time.sleep(delay)

    raise RuntimeError("Cannot connect to MySQL")


def validate_row(row):
    try:
        product_id = int(row.get("product_id", ""))
        quantity = int(row.get("quantity", ""))
    except (TypeError, ValueError):
        return None, None, False, "invalid format"

    if quantity < 0:
        return product_id, quantity, False, "negative quantity"

    return product_id, quantity, True, "valid"


def process_file(file_path):
    conn = retry_connection()
    cursor = conn.cursor()
    processed = 0
    skipped = 0

    try:
        with open(file_path, "r", newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)

            if not reader.fieldnames or "product_id" not in reader.fieldnames or "quantity" not in reader.fieldnames:
                logging.warning("Skipped file %s because required columns are missing", file_path)
                return processed, skipped

            for row in reader:
                product_id, quantity, valid, reason = validate_row(row)

                if not valid:
                    skipped += 1
                    logging.warning("Skipped row %s (%s)", row, reason)
                    continue

                try:
                    cursor.execute(
                        "UPDATE products SET stock = %s WHERE id = %s",
                        (quantity, product_id),
                    )
                    if cursor.rowcount == 0:
                        skipped += 1
                        logging.warning("Skipped row %s (product not found)", row)
                    else:
                        processed += 1
                except Exception as exc:
                    skipped += 1
                    logging.warning("DB error %s: %s", row, exc)

        conn.commit()
        logging.info("Processed %s records. Skipped %s invalid records.", processed, skipped)
        return processed, skipped
    finally:
        cursor.close()
        conn.close()


def move_file(file_path):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base, ext = os.path.splitext(FILE_NAME)
    dest = os.path.join(PROCESSED_DIR, f"{base}_{timestamp}{ext or '.csv'}")
    shutil.move(file_path, dest)
    logging.info("Moved to %s", dest)


def main():
    os.makedirs(INPUT_DIR, exist_ok=True)
    os.makedirs(PROCESSED_DIR, exist_ok=True)

    logging.info("Legacy Adapter started...")

    while True:
        file_path = os.path.join(INPUT_DIR, FILE_NAME)

        if os.path.exists(file_path):
            logging.info("Found %s", FILE_NAME)
            process_file(file_path)
            move_file(file_path)
        else:
            logging.info("Waiting for file...")

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
