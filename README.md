# Bank Account Management System (CQRS + Event Sourcing)

## 📌 Overview

This project implements a **Bank Account Management System** using advanced architectural patterns:

* **Event Sourcing** – Stores all changes as immutable events
* **CQRS (Command Query Responsibility Segregation)** – Separates write and read operations

The system ensures **auditability, scalability, and data integrity**, similar to real-world financial systems.

---

## 🚀 Features

### 🔹 Event Sourcing

* All state changes stored in `events` table
* Full transaction history available
* Supports time-travel queries

### 🔹 CQRS Architecture

* **Command APIs** → Write operations
* **Query APIs** → Read operations from projections

### 🔹 Projections (Read Models)

* `account_summaries` → current account state
* `transaction_history` → transaction logs

### 🔹 Snapshotting

* Snapshot created after every **50 events**
* Improves performance by avoiding full event replay

### 🔹 Admin Features

* Rebuild projections from events
* Projection status monitoring

---

## 🛠️ Tech Stack

* **Backend**: Flask (Python)
* **Database**: PostgreSQL
* **Containerization**: Docker & Docker Compose

---

## ⚙️ Setup Instructions

### 1. Clone Repository

```bash
git clone https://github.com/Swetha-svvv/bank-cqrs-project.git
cd bank-cqrs
```

### 2. Create Environment File

```bash
copy .env.example .env
```

### 3. Run Application

```bash
docker-compose up --build
```

### 4. Verify Health

Open in browser:

```
http://localhost:8080/health
```

Expected:

```json
{"status": "ok"}
```

---

## 🗄️ Database Schema

### Tables:

* `events` → Event store
* `snapshots` → Snapshot storage
* `account_summaries` → Read model
* `transaction_history` → Read model

---

## 📡 API Endpoints

### 🔹 Command APIs (Write)

#### Create Account

```
POST /api/accounts
```

#### Deposit Money

```
POST /api/accounts/{accountId}/deposit
```

#### Withdraw Money

```
POST /api/accounts/{accountId}/withdraw
```

#### Close Account

```
POST /api/accounts/{accountId}/close
```

---

### 🔹 Query APIs (Read)

#### Get Account Details

```
GET /api/accounts/{accountId}
```

#### Get Event Stream

```
GET /api/accounts/{accountId}/events
```

#### Time Travel Balance

```
GET /api/accounts/{accountId}/balance-at/{timestamp}
```

#### Transaction History (Pagination)

```
GET /api/accounts/{accountId}/transactions?page=1&pageSize=10
```

---

### 🔹 Admin APIs

#### Rebuild Projections

```
POST /api/projections/rebuild
```

#### Projection Status

```
GET /api/projections/status
```

---

## 🧪 Testing

Use **Postman** to test APIs:

1. Create account
2. Deposit money
3. Withdraw money
4. Check balance
5. Test rebuild projections
6. Test snapshot creation

---

## 🧠 Key Concepts

### Event Sourcing

Stores all changes as events instead of current state.

### CQRS

Separates:

* Commands → write operations
* Queries → read operations

### Snapshotting

Stores state after multiple events to improve performance.

---

## 📂 Project Structure

```
bank-cqrs/
│
├── app/
│   └── app.py
├── seeds/
│   └── init.sql
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
├── submission.json
└── README.md
```

## 🎯 Conclusion

This project demonstrates a **production-level backend system** using:

* Event Sourcing
* CQRS
* Docker-based deployment

It ensures **high reliability, auditability, and scalability**, making it suitable for financial applications.

---
