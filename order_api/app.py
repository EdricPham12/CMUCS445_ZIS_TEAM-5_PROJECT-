import json
import os
import time

import pika
import pymysql
from flask import Flask, jsonify, request

app = Flask(__name__)

MYSQL_HOST = os.getenv("MYSQL_HOST", "mysql")
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "noah_webstore")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
ORDER_QUEUE = os.getenv("ORDER_QUEUE", "order_queue")


def retry(operation, attempts=20, delay=2):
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


def get_rabbitmq_channel():
    connection = retry(
        lambda: pika.BlockingConnection(
            pika.ConnectionParameters(host=RABBITMQ_HOST)
        )
    )
    channel = connection.channel()
    channel.queue_declare(queue=ORDER_QUEUE, durable=True)
    return connection, channel


@app.get("/health")
def health():
    return {"status": "ok", "service": "order-api"}


@app.route("/api/orders", methods=["GET"])
@app.route("/orders", methods=["GET"])
def list_orders():
    conn = retry(get_mysql_connection)
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, user_id, product_id, quantity, total_price, status, created_at
        FROM orders
        ORDER BY id DESC
        LIMIT 20
        """
    )
    orders = cursor.fetchall()
    cursor.close()
    conn.close()
    return jsonify({"orders": orders})


@app.route("/api/orders", methods=["POST"])
@app.route("/orders", methods=["POST"])
def create_order():
    data = request.get_json(silent=True) or {}

    user_id = data.get("user_id")
    product_id = data.get("product_id")
    quantity = data.get("quantity")

    if user_id is None or product_id is None or quantity is None:
        return jsonify({"error": "Missing required fields"}), 400

    try:
        user_id = int(user_id)
        product_id = int(product_id)
        quantity = int(quantity)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid numeric fields"}), 400

    if quantity <= 0:
        return jsonify({"error": "Quantity must be greater than 0"}), 400

    conn = retry(get_mysql_connection)
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT price FROM products WHERE id = %s", (product_id,))
        product = cursor.fetchone()

        if product is None:
            return jsonify({"error": "Product not found"}), 404

        total_price = product["price"] * quantity

        cursor.execute(
            """
            INSERT INTO orders (user_id, product_id, quantity, total_price, status)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (user_id, product_id, quantity, total_price, "PENDING"),
        )
        conn.commit()
        order_id = cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

    message = {
        "order_id": order_id,
        "user_id": user_id,
        "product_id": product_id,
        "quantity": quantity,
        "total_price": float(total_price),
    }

    rabbit_conn, channel = get_rabbitmq_channel()
    try:
        channel.basic_publish(
            exchange="",
            routing_key=ORDER_QUEUE,
            body=json.dumps(message),
            properties=pika.BasicProperties(delivery_mode=2),
        )
    finally:
        rabbit_conn.close()

    return jsonify({"message": "Order received", "order_id": order_id, "status": "PENDING"}), 202


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
