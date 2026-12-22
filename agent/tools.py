
from datetime import date

from agent.config import (
    DB_PATH,
    CURRENT_DATE,
    REFUND_PAYMENT_THRESHOLD,
    REFUND_PROGRESS_THRESHOLD,
    CERTIFICATE_PROGRESS_THRESHOLD,
)
from agent.database import get_connection
from agent.security import normalize_email, check_order_access


def list_orders(email, db_path=DB_PATH):
    email = normalize_email(email)

    if email is None:
        return {"error": "email_required"}

    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                o.id,
                c.title AS course_title,
                o.amount,
                o.status,
                o.created_at,
                o.progress_pct
            FROM orders o
            JOIN customers u ON o.customer_id = u.id
            JOIN courses c ON o.course_id = c.id
            WHERE LOWER(u.email) = ?
            ORDER BY o.created_at DESC
            """,
            (email,),
        ).fetchall()

        return {
            "orders": [dict(row) for row in rows]
        }


def get_order(order_id, email, db_path=DB_PATH):
    with get_connection(db_path) as conn:
        order = check_order_access(
            conn, order_id, email
        )

        if order is None:
            return {"error": "order_not_found"}

        return {"order": order}


def check_refund(order_id, email, db_path=DB_PATH):
    with get_connection(db_path) as conn:
        order = check_order_access(
            conn, order_id, email
        )

        if order is None:
            return {"error": "order_not_found"}

        existing = conn.execute(
            """
            SELECT amount, created_at
            FROM refunds
            WHERE order_id = ?
            """,
            (order_id,),
        ).fetchone()

        if existing or order["status"] == "refunded":
            return {
                "eligible": False,
                "reason": "already_refunded",
                "refund": dict(existing) if existing else None,
            }

        if order["status"] != "paid":
            return {
                "eligible": False,
                "reason": "order_not_paid",
            }

        start_date = date.fromisoformat(
            order["start_date"][:10]
        )

        payment_date = date.fromisoformat(
            order["created_at"][:10]
        )

        if start_date > CURRENT_DATE:
            eligible = True
            reason = "course_not_started"

        elif payment_date < REFUND_PAYMENT_THRESHOLD:
            eligible = False
            reason = "payment_date_too_early"

        elif order["progress_pct"] >= REFUND_PROGRESS_THRESHOLD:
            eligible = False
            reason = "progress_limit_exceeded"

        else:
            eligible = True
            reason = "refund_conditions_met"

        return {
            "order_id": order_id,
            "eligible": eligible,
            "reason": reason,
            "amount": order["amount"] if eligible else 0,
            "confirmation_required": eligible,
        }


def check_certificate(order_id, email, db_path=DB_PATH):
    with get_connection(db_path) as conn:
        order = check_order_access(
            conn, order_id, email
        )

        if order is None:
            return {"error": "order_not_found"}

        existing = conn.execute(
            """
            SELECT id, created_at
            FROM certificates
            WHERE order_id = ?
            """,
            (order_id,),
        ).fetchone()

        if existing:
            return {
                "eligible": False,
                "reason": "already_issued",
                "certificate": dict(existing),
            }

        if order["status"] != "paid":
            return {
                "eligible": False,
                "reason": "order_not_paid",
            }

        eligible = (
            order["progress_pct"]
            >= CERTIFICATE_PROGRESS_THRESHOLD
        )

        return {
            "order_id": order_id,
            "eligible": eligible,
            "progress_pct": order["progress_pct"],
            "required_progress_pct": CERTIFICATE_PROGRESS_THRESHOLD,
            "reason": (
                "certificate_conditions_met"
                if eligible
                else "insufficient_progress"
            ),
        }

def execute_refund(
    order_id,
    email,
    confirmed=False,
    db_path=DB_PATH,
):
    if confirmed is not True:
        return {"error": "confirmation_required"}

    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")

        order = check_order_access(
            conn, order_id, email
        )

        if order is None:
            return {"error": "order_not_found"}

        result = check_refund(
            order_id, email, db_path
        )

        if not result.get("eligible"):
            return result

        conn.execute(
            """
            INSERT INTO refunds
                (order_id, amount, created_at, reason)
            VALUES (?, ?, ?, ?)
            """,
            (
                order_id,
                order["amount"],
                CURRENT_DATE.isoformat(),
                "Customer request",
            ),
        )

        conn.execute(
            """
            UPDATE orders
            SET status = 'refunded'
            WHERE id = ?
            """,
            (order_id,),
        )

        return {
            "success": True,
            "order_id": order_id,
            "amount": order["amount"],
            "status": "refunded",
            "payment_method": "original_card",
            "processing_time": "5-10 business days",
        }


def issue_certificate(order_id, email, db_path=DB_PATH):
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")

        order = check_order_access(
            conn, order_id, email
        )

        if order is None:
            return {"error": "order_not_found"}

        result = check_certificate(
            order_id, email, db_path
        )

        if not result.get("eligible"):
            return result

        cursor = conn.execute(
            """
            INSERT INTO certificates
                (order_id, created_at)
            VALUES (?, ?)
            """,
            (
                order_id,
                CURRENT_DATE.isoformat(),
            ),
        )

        return {
            "success": True,
            "order_id": order_id,
            "certificate_id": cursor.lastrowid,
            "created_at": CURRENT_DATE.isoformat(),
        }

def tool_schema(name, description, properties):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        },
    }


ORDER_ID = {
    "type": "string",
    "description": "Номер заказа, например A-102",
}

TOOL_SCHEMAS = [
    tool_schema(
        "list_orders",
        "Получить список заказов текущего покупателя",
        {},
    ),
    tool_schema(
        "get_order",
        "Получить информацию о конкретном заказе",
        {"order_id": ORDER_ID},
    ),
    tool_schema(
        "check_refund",
        "Проверить возможность и сумму возврата",
        {"order_id": ORDER_ID},
    ),
    tool_schema(
        "request_refund",
        "Запросить подтверждение возврата у покупателя",
        {"order_id": ORDER_ID},
    ),
    tool_schema(
        "check_certificate",
        "Проверить возможность выдачи сертификата",
        {"order_id": ORDER_ID},
    ),
    tool_schema(
        "issue_certificate",
        "Оформить сертификат по запросу покупателя",
        {"order_id": ORDER_ID},
    ),
    tool_schema(
        "search_knowledge",
        "Найти информацию о курсах и правилах магазина",
        {
            "query": {
                "type": "string",
                "description": "Поисковый запрос",
            },
        },
    ),
]
