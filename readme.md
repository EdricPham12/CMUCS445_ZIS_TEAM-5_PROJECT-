# NOAH Project - Integrated Run Guide

Project duoc gop thanh 1 stack chung voi 4 module:

- Module 1: Legacy Adapter doc `input/inventory.csv`, cap nhat ton kho MySQL, roi chuyen file sang `processed/`.
- Module 2: Order API ghi order `PENDING`, publish RabbitMQ `order_queue`; Worker consume, ghi PostgreSQL va cap nhat MySQL `COMPLETED`.
- Module 3: Report Service + Dashboard tong hop du lieu MySQL/PostgreSQL.
- Module 4: Kong Gateway bao ve API bang `apikey: noah-secret-key`, rate limit 10 request/phut.

## Luu y quan trong

- File compose chinh de chay va demo: `docker-compose.yml`.
- `order-api` va `report-service` khong expose truc tiep ra host, phai goi qua Kong (`http://localhost:8000`).
- Du lieu MySQL duoc init tu: `database/init.sql`.
- Thong nhat config MySQL: user `root`, password `root`, database `noah_webstore`.

## 1) Chay he thong

Mo terminal tai thu muc project:

```powershell
cd "C:\Users\ACER\Downloads\noah-project-main aa\noah-project-main (1)\noah-project-main (1)\noah-project-main"
docker compose up -d --build
docker compose ps
```

Dung he thong:

```powershell
docker compose down
```

Khoi tao lai tu dau (xoa volumes):

```powershell
docker compose down -v
docker compose up -d --build
```

## 2) Test Module 1

Tao file test:

```csv
product_id,quantity
100,50
101,-5
102,abc
103,75
```

Luu vao `input/inventory.csv`, sau do xem log:

```powershell
docker compose logs -f legacy-adapter
```

Pass khi:

- `input/` rong sau khi xu ly.
- Co file `processed/inventory_<timestamp>.csv`.
- Log co dang `Processed 2 records. Skipped 2 invalid records.`

## 3) Test Module 2

### Buoc 1: Tao order qua Kong

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/orders" `
  -Headers @{apikey='noah-secret-key'} `
  -ContentType "application/json" `
  -Body '{"user_id":2,"product_id":102,"quantity":1}'
```

Ky vong: API tra `202`, status ban dau `PENDING`.

### Buoc 2: Kiem tra worker consume message

```powershell
docker compose logs -f order-worker
```

Ky vong log co `Received message` va `processed successfully`.

### Buoc 3: Kiem tra PostgreSQL

```powershell
docker compose exec postgres psql -U postgres -d noah_finance -c "SELECT order_id,user_id,product_id,quantity,total_price,status FROM public.transactions ORDER BY id DESC LIMIT 10;"
```

Ky vong: co dong moi voi `status = PAID`.

### Buoc 4: Kiem tra MySQL

```powershell
docker compose exec mysql mysql -uroot -proot -D noah_webstore -e "SELECT id,user_id,product_id,quantity,total_price,status FROM orders ORDER BY id DESC LIMIT 10;"
```

Ky vong: order duoc cap nhat `COMPLETED`.

## 4) Test Module 3

Goi API report qua Kong:

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/report" -Headers @{apikey='noah-secret-key'}
Invoke-RestMethod -Uri "http://localhost:8000/api/summary" -Headers @{apikey='noah-secret-key'}
```

Mo dashboard:

```text
http://localhost:8501
```

## 5) Test Module 4 (bao mat)

Khong co API key:

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/report"
```

Ky vong: `401 Unauthorized`.

Co API key:

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/report" -Headers @{apikey='noah-secret-key'}
```

Ky vong: request thanh cong.
