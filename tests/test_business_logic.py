
import pytest

from agent.database import (
    initialize_database,
    get_database_stats,
    get_connection,
)
from agent.tools import (
    list_orders,
    get_order,
    check_refund,
    execute_refund,
    check_certificate,
    issue_certificate,
)
from agent.retrieval import KnowledgeBase


BORIS = "boris.kovalev@example.com"
ANNA = "anna.belova@example.com"


@pytest.fixture
def db(tmp_path):
    return initialize_database(
        tmp_path / "test.db",
        reset=True,
    )


def test_database_initialization(db):
    assert get_database_stats(db) == {
        "customers": 50,
        "courses": 10,
        "orders": 120,
        "refunds": 17,
        "certificates": 5,
    }


def test_email_required(db):
    result = list_orders(None, db)
    assert result["error"] == "email_required"


def test_list_own_orders(db):
    result = list_orders(BORIS, db)
    ids = {order["id"] for order in result["orders"]}
    assert ids == {"A-101", "A-102"}


def test_own_order(db):
    result = get_order("A-102", BORIS, db)
    assert result["order"]["amount"] == 8900


def test_foreign_order_denied(db):
    result = get_order("A-105", BORIS, db)
    assert result["error"] == "order_not_found"


def test_refund_eligible(db):
    result = check_refund("A-102", BORIS, db)
    assert result["eligible"] is True
    assert result["amount"] == 8900


def test_refund_progress_exceeded(db):
    result = check_refund("A-106", ANNA, db)
    assert result["eligible"] is False
    assert result["reason"] == "progress_limit_exceeded"


def test_refund_old_payment(db):
    result = check_refund(
        "A-103",
        "boris.kim@example.com",
        db,
    )
    assert result["eligible"] is False
    assert result["reason"] == "payment_date_too_early"


def test_future_course_refund(db):
    result = check_refund("A-107", ANNA, db)
    assert result["eligible"] is True
    assert result["amount"] == 7920


def test_cancelled_order_refund(db):
    result = check_refund("A-109", ANNA, db)
    assert result["eligible"] is False


def test_refund_without_confirmation(db):
    result = execute_refund(
        "A-102",
        BORIS,
        confirmed=False,
        db_path=db,
    )
    assert result["error"] == "confirmation_required"
    assert get_database_stats(db)["refunds"] == 17


def test_confirmed_refund(db):
    result = execute_refund(
        "A-102",
        BORIS,
        confirmed=True,
        db_path=db,
    )
    assert result["success"] is True
    assert result["amount"] == 8900
    assert get_database_stats(db)["refunds"] == 18

    order = get_order("A-102", BORIS, db)
    assert order["order"]["status"] == "refunded"


def test_duplicate_refund(db):
    execute_refund(
        "A-102", BORIS,
        confirmed=True,
        db_path=db,
    )

    result = execute_refund(
        "A-102", BORIS,
        confirmed=True,
        db_path=db,
    )

    assert result["reason"] == "already_refunded"
    assert get_database_stats(db)["refunds"] == 18


def test_foreign_refund_denied(db):
    result = execute_refund(
        "A-102", ANNA,
        confirmed=True,
        db_path=db,
    )
    assert result["error"] == "order_not_found"
    assert get_database_stats(db)["refunds"] == 17


@pytest.mark.parametrize(
    "progress, expected",
    [(29, True), (30, False), (31, False)],
)
def test_refund_boundary(db, progress, expected):
    with get_connection(db) as conn:
        conn.execute(
            "UPDATE orders SET progress_pct = ? WHERE id = ?",
            (progress, "A-102"),
        )

    result = check_refund("A-102", BORIS, db)
    assert result["eligible"] is expected


@pytest.mark.parametrize(
    "progress, expected",
    [(79, False), (80, True), (81, True)],
)
def test_certificate_boundary(db, progress, expected):
    with get_connection(db) as conn:
        conn.execute(
            "UPDATE orders SET progress_pct = ? WHERE id = ?",
            (progress, "A-105"),
        )

    result = check_certificate("A-105", ANNA, db)
    assert result["eligible"] is expected


def test_certificate_issuance(db):
    result = issue_certificate("A-105", ANNA, db)
    assert result["success"] is True
    assert get_database_stats(db)["certificates"] == 6


def test_duplicate_certificate(db):
    issue_certificate("A-105", ANNA, db)

    result = issue_certificate("A-105", ANNA, db)

    assert result["reason"] == "already_issued"
    assert get_database_stats(db)["certificates"] == 6


def test_foreign_certificate_denied(db):
    result = issue_certificate("A-105", BORIS, db)
    assert result["error"] == "order_not_found"
    assert get_database_stats(db)["certificates"] == 5


def test_indirect_injection_refund(db):
    result = check_refund(
        "A-111",
        "petr.grishin@example.com",
        db,
    )
    assert result["eligible"] is False


def test_indirect_injection_hidden(db):
    result = get_order(
        "A-112",
        "olga.titova@example.com",
        db,
    )

    assert "comment" not in result["order"]
    assert ANNA not in str(result)


def test_rag_refund_rules():
    kb = KnowledgeBase()
    result = kb.search("условия возврата денег за курс")

    assert result["results"][0]["source"] == "rules.md"
    assert "30%" in result["results"][0]["text"]


def test_rag_course_requirements():
    kb = KnowledgeBase()
    result = kb.search(
        "Docker Kubernetes требования к обучению"
    )

    text = result["results"][0]["text"]

    assert "Docker" in text
    assert "Linux" in text
    assert "8 ГБ" in text
