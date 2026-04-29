import json
import os
import time

import pika
import psycopg2
import pymysql

MYSQL_HOST = os.getenv("MYSQL_HOST", "mysql")
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "noah_webstore")

POSTGRES_HOST = os.getenv("POSTGRES_HOST", "postgres")
POSTGRES_DATABASE = os.getenv("POSTGRES_DATABASE", "noah_finance")
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
ORDER_QUEUE = os.getenv("ORDER_QUEUE", "order_queue")
PROCESSING_DELAY = float(os.getenv("PROCESSING_DELAY", "1.5"))


def retry(operation, attempts=30, delay=2):
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except Exception as exc:
            last_error = exc
            print(f"[WARN] Retry {attempt}/{attempts}: {exc}", flush=True)
            time.sleep(delay)
    raise last_error


def get_mysql_connection():
    return pymysql.connect(
        host=MYSQL_HOST,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DATABASE,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


def get_postgres_connection():
    return psycopg2.connect(
        host=POSTGRES_HOST,
        database=POSTGRES_DATABASE,
        user=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
    )


def ensure_postgres_tables():
    conn = retry(get_postgres_connection)
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS public.transactions (
            id SERIAL PRIMARY KEY,
            order_id INT NOT NULL,
            user_id INT NOT NULL,
            product_id INT NOT NULL,
            quantity INT NOT NULL,
            total_price DECIMAL(10,2) NOT NULL,
            status VARCHAR(50) DEFAULT 'PAID',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_transactions_order_id ON public.transactions(order_id);"
    )
    conn.commit()
    cursor.close()
    conn.close()


def process_order(ch, method, properties, body):
    try:
        print(f"[INFO] Received message: {body}", flush=True)
        data = json.loads(body)

        order_id = int(data["order_id"])
        user_id = int(data["user_id"])
        product_id = int(data["product_id"])
        quantity = int(data["quantity"])
        total_price = float(data["total_price"])

        time.sleep(PROCESSING_DELAY)

        pg_conn = retry(get_postgres_connection)
        pg_cursor = pg_conn.cursor()
        pg_cursor.execute(
            """
            INSERT INTO public.transactions
                (order_id, user_id, product_id, quantity, total_price, status)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (order_id) DO UPDATE SET
                user_id = EXCLUDED.user_id,
                product_id = EXCLUDED.product_id,
                quantity = EXCLUDED.quantity,
                total_price = EXCLUDED.total_price,
                status = EXCLUDED.status
            """,
            (order_id, user_id, product_id, quantity, total_price, "PAID"),
        )
        pg_conn.commit()
        pg_cursor.close()
        pg_conn.close()

        my_conn = retry(get_mysql_connection)
        my_cursor = my_conn.cursor()
        my_cursor.execute(
            "UPDATE orders SET status = %s WHERE id = %s",
            ("COMPLETED", order_id),
        )
        my_conn.commit()
        my_cursor.close()
        my_conn.close()

        ch.basic_ack(delivery_tag=method.delivery_tag)
        print(f"[INFO] Order {order_id} processed successfully", flush=True)

    except Exception as exc:
        print(f"[ERROR] Cannot process message: {exc}", flush=True)
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
        time.sleep(2)


def main():
    ensure_postgres_tables()

    connection = retry(
        lambda: pika.BlockingConnection(
            pika.ConnectionParameters(host=RABBITMQ_HOST)
        )
    )
    channel = connection.channel()

    channel.queue_declare(queue=ORDER_QUEUE, durable=True)
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=ORDER_QUEUE, on_message_callback=process_order)

    print("[INFO] Worker is waiting for messages...", flush=True)
    channel.start_consuming()


if __name__ == "__main__":
    main()
