import argparse
import csv
import random
from pathlib import Path


def generate_inventory(path: Path, rows: int, invalid_rows: int):
    path.parent.mkdir(parents=True, exist_ok=True)

    product_ids = list(range(100, 300))
    invalid_positions = set(random.sample(range(rows), min(invalid_rows, rows)))

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["product_id", "quantity"])
        writer.writeheader()

        for index in range(rows):
            product_id = random.choice(product_ids)

            if index in invalid_positions:
                dirty_kind = random.choice(["negative", "missing", "bad_format", "unknown_product"])
                if dirty_kind == "negative":
                    writer.writerow({"product_id": product_id, "quantity": -random.randint(1, 50)})
                elif dirty_kind == "missing":
                    writer.writerow({"product_id": product_id, "quantity": ""})
                elif dirty_kind == "bad_format":
                    writer.writerow({"product_id": product_id, "quantity": "abc"})
                else:
                    writer.writerow({"product_id": 99999, "quantity": random.randint(0, 500)})
                continue

            writer.writerow({"product_id": product_id, "quantity": random.randint(0, 500)})


def main():
    parser = argparse.ArgumentParser(description="Generate legacy inventory.csv for Module 1.")
    parser.add_argument("--rows", type=int, default=500)
    parser.add_argument("--invalid", type=int, default=5)
    parser.add_argument("--output", default="input/inventory.csv")
    args = parser.parse_args()

    output = Path(args.output)
    generate_inventory(output, args.rows, args.invalid)
    print(f"Generated {output} with {args.rows} rows and {min(args.invalid, args.rows)} dirty rows")


if __name__ == "__main__":
    main()
