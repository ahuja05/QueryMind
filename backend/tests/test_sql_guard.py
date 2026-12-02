import pytest

from app.services.sql_guard import SQLGuardError, validate_sql

T = {"sales"}
S = "u1"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM sales",
        "select city, sum(revenue) from sales group by city order by 2 desc limit 5;",
        "WITH m AS (SELECT DATE_TRUNC('month', order_date) AS m, SUM(revenue) AS r FROM sales GROUP BY 1) SELECT * FROM m",
        "SELECT city, RANK() OVER (ORDER BY SUM(revenue) DESC) FROM sales GROUP BY city",
        "SELECT * FROM u1.sales",
        "SELECT city FROM sales UNION SELECT category FROM sales",
        "SELECT * FROM sales WHERE product ILIKE '%phone%'",
    ],
)
def test_allows_safe_selects(sql):
    assert validate_sql(sql, T, S)


@pytest.mark.parametrize(
    "sql,fragment",
    [
        ("DROP TABLE sales", "Only SELECT"),
        ("DELETE FROM sales", "Only SELECT"),
        ("UPDATE sales SET revenue = 0", "Only SELECT"),
        ("INSERT INTO sales VALUES (1)", "Only SELECT"),
        ("SELECT 1; DROP TABLE sales", "single statement"),
        ("SELECT * INTO copy_tbl FROM sales", "not allowed"),
        ("SELECT * FROM public.users", "own tables"),
        ("SELECT * FROM u2.sales", "own tables"),
        ("SELECT * FROM users", "Unknown table"),
        ("SELECT * FROM pg_catalog.pg_user", "own tables"),
        ("SELECT pg_sleep(10)", "not allowed"),
        ("SELECT pg_read_file('/etc/passwd')", "not allowed"),
        ("SELECT * FROM sales FOR UPDATE", "not allowed"),
        ("", "Empty"),
    ],
)
def test_rejects_unsafe(sql, fragment):
    with pytest.raises(SQLGuardError) as e:
        validate_sql(sql, T, S)
    assert fragment.lower() in str(e.value).lower()
