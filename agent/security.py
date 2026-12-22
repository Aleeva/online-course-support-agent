import re

EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
)


def normalize_email(email):
    if not isinstance(email, str):
        return None

    email = email.strip().lower()

    if EMAIL_PATTERN.fullmatch(email):
        return email

    return None


def extract_emails(text):
    return list(dict.fromkeys(
        email.lower()
        for email in EMAIL_PATTERN.findall(text)
    ))


def check_order_access(conn, order_id, email):
    email = normalize_email(email)

    if email is None:
        return None

    row = conn.execute(
        """
        SELECT
            o.id,
            o.customer_id,
            o.course_id,
            o.amount,
            o.status,
            o.created_at,
            o.progress_pct,
            c.title AS course_title,
            c.start_date,
            u.email
        FROM orders o
        JOIN customers u ON o.customer_id = u.id
        JOIN courses c ON o.course_id = c.id
        WHERE o.id = ?
          AND LOWER(u.email) = ?
        """,
        (order_id, email),
    ).fetchone()

    return dict(row) if row else None