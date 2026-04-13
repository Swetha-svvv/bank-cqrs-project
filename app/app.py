from flask import Flask, request, jsonify
import os
import psycopg2
import uuid
import json
from datetime import datetime

app = Flask(__name__)

DATABASE_URL = os.environ.get("DATABASE_URL")


def get_db_connection():
    return psycopg2.connect(DATABASE_URL)


# 🔹 HEALTH CHECK
@app.route('/health')
def health():
    return {"status": "ok"}


# 🔹 HELPER: LOAD EVENTS
def load_events(account_id):
    conn = get_db_connection()
    cur = conn.cursor()
    
    cur.execute("""
        SELECT event_type, event_data
        FROM events
        WHERE aggregate_id = %s
        ORDER BY event_number ASC
    """, (account_id,))
    
    rows = cur.fetchall()
    conn.close()
    
    return rows


# 🔹 HELPER: CALCULATE BALANCE
def get_balance(account_id):
    events = load_events(account_id)
    balance = 0
    status = "OPEN"

    for event_type, data in events:
        if event_type == "AccountCreated":
            balance = data.get("initialBalance", 0)
        elif event_type == "MoneyDeposited":
            balance += data["amount"]
        elif event_type == "MoneyWithdrawn":
            balance -= data["amount"]
        elif event_type == "AccountClosed":
            status = "CLOSED"

    return balance, status


# 🔹 HELPER: GET NEXT EVENT NUMBER
def get_next_event_number(account_id):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT COALESCE(MAX(event_number), 0) FROM events
        WHERE aggregate_id = %s
    """, (account_id,))
    
    last = cur.fetchone()[0]
    conn.close()

    return last + 1


# 🔹 HELPER: SAVE EVENT
def save_event(account_id, event_type, data):
    conn = get_db_connection()
    cur = conn.cursor()

    event_id = str(uuid.uuid4())
    event_number = get_next_event_number(account_id)

    cur.execute("""
        INSERT INTO events (
            event_id, aggregate_id, aggregate_type,
            event_type, event_data, event_number
        )
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (
        event_id,
        account_id,
        "BankAccount",
        event_type,
        json.dumps(data),
        event_number
    ))

    conn.commit()

    # update projection
    update_projection(account_id, event_type, data)

    # 🔥 check snapshot condition
    if event_number % 50 == 0:
        create_snapshot(account_id)

    conn.close()

def create_snapshot(account_id):
    # 🔹 get current state
    balance, status = get_balance(account_id)

    conn = get_db_connection()
    cur = conn.cursor()

    snapshot_id = str(uuid.uuid4())

    # 🔹 get last event number
    cur.execute("""
        SELECT MAX(event_number)
        FROM events
        WHERE aggregate_id = %s
    """, (account_id,))

    last_event_number = cur.fetchone()[0]

    snapshot_data = {
        "balance": balance,
        "status": status
    }

    # 🔹 insert/update snapshot
    cur.execute("""
        INSERT INTO snapshots (
            snapshot_id, aggregate_id, snapshot_data, last_event_number
        )
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (aggregate_id)
        DO UPDATE SET
            snapshot_data = EXCLUDED.snapshot_data,
            last_event_number = EXCLUDED.last_event_number
    """, (
        snapshot_id,
        account_id,
        json.dumps(snapshot_data),
        last_event_number
    ))

    conn.commit()
    conn.close()

def update_projection(account_id, event_type, data):
    conn = get_db_connection()
    cur = conn.cursor()

    if event_type == "AccountCreated":
        cur.execute("""
            INSERT INTO account_summaries (
                account_id, owner_name, balance, currency, status, version
            ) VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            account_id,
            data["ownerName"],
            data["initialBalance"],
            data["currency"],
            "OPEN",
            1
        ))

    elif event_type == "MoneyDeposited":
        cur.execute("""
            UPDATE account_summaries
            SET balance = balance + %s, version = version + 1
            WHERE account_id = %s
        """, (data["amount"], account_id))

        cur.execute("""
            INSERT INTO transaction_history (
                transaction_id, account_id, type, amount, description, timestamp
            ) VALUES (%s, %s, %s, %s, %s, NOW())
        """, (
            data["transactionId"],
            account_id,
            "DEPOSIT",
            data["amount"],
            data.get("description", "")
        ))

    elif event_type == "MoneyWithdrawn":
        cur.execute("""
            UPDATE account_summaries
            SET balance = balance - %s, version = version + 1
            WHERE account_id = %s
        """, (data["amount"], account_id))

        cur.execute("""
            INSERT INTO transaction_history (
                transaction_id, account_id, type, amount, description, timestamp
            ) VALUES (%s, %s, %s, %s, %s, NOW())
        """, (
            data["transactionId"],
            account_id,
            "WITHDRAW",
            data["amount"],
            data.get("description", "")
        ))

    elif event_type == "AccountClosed":
        cur.execute("""
            UPDATE account_summaries
            SET status = 'CLOSED', version = version + 1
            WHERE account_id = %s
        """, (account_id,))

    conn.commit()
    conn.close()

# 🔹 COMMAND: CREATE ACCOUNT
@app.route('/api/accounts', methods=['POST'])
def create_account():
    data = request.json

    account_id = data.get("accountId")
    owner = data.get("ownerName")
    initial_balance = data.get("initialBalance", 0)
    currency = data.get("currency", "USD")

    if not account_id or not owner:
        return {"error": "Invalid data"}, 400

    # check if exists
    events = load_events(account_id)
    if events:
        return {"error": "Account exists"}, 409

    save_event(account_id, "AccountCreated", {
        "ownerName": owner,
        "initialBalance": initial_balance,
        "currency": currency
    })

    return {"message": "Account created"}, 202


# 🔹 COMMAND: DEPOSIT
@app.route('/api/accounts/<account_id>/deposit', methods=['POST'])
def deposit(account_id):
    data = request.json
    amount = data.get("amount")

    if not amount or amount <= 0:
        return {"error": "Invalid amount"}, 400

    events = load_events(account_id)
    if not events:
        return {"error": "Account not found"}, 404

    balance, status = get_balance(account_id)

    if status == "CLOSED":
        return {"error": "Account closed"}, 409

    save_event(account_id, "MoneyDeposited", {
        "amount": amount,
        "description": data.get("description", ""),
        "transactionId": data.get("transactionId")
    })

    return {"message": "Deposited"}, 202


# 🔹 COMMAND: WITHDRAW
@app.route('/api/accounts/<account_id>/withdraw', methods=['POST'])
def withdraw(account_id):
    data = request.json
    amount = data.get("amount")

    if not amount or amount <= 0:
        return {"error": "Invalid amount"}, 400

    events = load_events(account_id)
    if not events:
        return {"error": "Account not found"}, 404

    balance, status = get_balance(account_id)

    if status == "CLOSED":
        return {"error": "Account closed"}, 409

    if balance < amount:
        return {"error": "Insufficient funds"}, 409

    save_event(account_id, "MoneyWithdrawn", {
        "amount": amount,
        "description": data.get("description", ""),
        "transactionId": data.get("transactionId")
    })

    return {"message": "Withdrawn"}, 202


# 🔹 COMMAND: CLOSE ACCOUNT
@app.route('/api/accounts/<account_id>/close', methods=['POST'])
def close_account(account_id):
    events = load_events(account_id)

    if not events:
        return {"error": "Account not found"}, 404

    balance, status = get_balance(account_id)

    if balance != 0:
        return {"error": "Balance must be zero"}, 409

    save_event(account_id, "AccountClosed", {
        "reason": request.json.get("reason", "")
    })

    return {"message": "Account closed"}, 202


@app.route('/api/accounts/<account_id>', methods=['GET'])
def get_account(account_id):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT account_id, owner_name, balance, currency, status
        FROM account_summaries
        WHERE account_id = %s
    """, (account_id,))

    row = cur.fetchone()
    conn.close()

    if not row:
        return {"error": "Account not found"}, 404

    return {
        "accountId": row[0],
        "ownerName": row[1],
        "balance": float(row[2]),
        "currency": row[3],
        "status": row[4]
    }, 200

@app.route('/api/accounts/<account_id>/events', methods=['GET'])
def get_events(account_id):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT event_id, event_type, event_number, event_data, timestamp
        FROM events
        WHERE aggregate_id = %s
        ORDER BY event_number ASC
    """, (account_id,))

    rows = cur.fetchall()
    conn.close()

    result = []
    for r in rows:
        result.append({
            "eventId": str(r[0]),
            "eventType": r[1],
            "eventNumber": r[2],
            "data": r[3],
            "timestamp": r[4].isoformat()
        })

    return result, 200

from datetime import datetime

@app.route('/api/accounts/<account_id>/balance-at/<timestamp>', methods=['GET'])
def balance_at(account_id, timestamp):
    try:
        ts = datetime.fromisoformat(timestamp)
    except:
        return {"error": "Invalid timestamp"}, 400

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT event_type, event_data
        FROM events
        WHERE aggregate_id = %s AND timestamp <= %s
        ORDER BY event_number ASC
    """, (account_id, ts))

    rows = cur.fetchall()
    conn.close()

    balance = 0

    for event_type, data in rows:
        if event_type == "AccountCreated":
            balance = data.get("initialBalance", 0)
        elif event_type == "MoneyDeposited":
            balance += data["amount"]
        elif event_type == "MoneyWithdrawn":
            balance -= data["amount"]

    return {
        "accountId": account_id,
        "balanceAt": balance,
        "timestamp": ts.isoformat()
    }, 200

@app.route('/api/accounts/<account_id>/transactions', methods=['GET'])
def get_transactions(account_id):
    page = int(request.args.get("page", 1))
    page_size = int(request.args.get("pageSize", 10))

    offset = (page - 1) * page_size

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT COUNT(*) FROM transaction_history
        WHERE account_id = %s
    """, (account_id,))
    total = cur.fetchone()[0]

    cur.execute("""
        SELECT transaction_id, type, amount, description, timestamp
        FROM transaction_history
        WHERE account_id = %s
        ORDER BY timestamp ASC
        LIMIT %s OFFSET %s
    """, (account_id, page_size, offset))

    rows = cur.fetchall()
    conn.close()

    items = []
    for r in rows:
        items.append({
            "transactionId": r[0],
            "type": r[1],
            "amount": float(r[2]),
            "description": r[3],
            "timestamp": r[4].isoformat()
        })

    return {
        "currentPage": page,
        "pageSize": page_size,
        "totalPages": (total + page_size - 1) // page_size,
        "totalCount": total,
        "items": items
    }, 200

@app.route('/api/projections/rebuild', methods=['POST'])
def rebuild_projections():
    conn = get_db_connection()
    cur = conn.cursor()

    # 🔥 Clear projections
    cur.execute("DELETE FROM account_summaries")
    cur.execute("DELETE FROM transaction_history")

    # 🔥 Load all events
    cur.execute("""
        SELECT aggregate_id, event_type, event_data
        FROM events
        ORDER BY event_number ASC
    """)

    rows = cur.fetchall()

    # 🔥 Rebuild projections
    for account_id, event_type, data in rows:
        update_projection(account_id, event_type, data)

    conn.commit()
    conn.close()

    return {"message": "Projection rebuild initiated."}, 202

@app.route('/api/projections/status', methods=['GET'])
def projection_status():
    conn = get_db_connection()
    cur = conn.cursor()

    # total events
    cur.execute("SELECT COUNT(*) FROM events")
    total_events = cur.fetchone()[0]

    # last processed (approx using account summaries version)
    cur.execute("SELECT COALESCE(SUM(version),0) FROM account_summaries")
    processed = cur.fetchone()[0]

    conn.close()

    return {
        "totalEventsInStore": total_events,
        "projections": [
            {
                "name": "AccountSummaries",
                "lastProcessedEventNumberGlobal": processed,
                "lag": total_events - processed
            },
            {
                "name": "TransactionHistory",
                "lastProcessedEventNumberGlobal": processed,
                "lag": total_events - processed
            }
        ]
    }, 200

if __name__ == '__main__':
    port = int(os.environ.get("API_PORT", 8080))
    app.run(host='0.0.0.0', port=port)