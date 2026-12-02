import pandas as pd

from app.services.charts import choose_chart
from app.services.ingestion import clean_column_names, prepare_dataframe, read_file


def test_clean_column_names():
    assert clean_column_names(["Order ID", "Order Date", "order date", "2024 Sales", "user", ""]) == [
        "order_id", "order_date", "order_date_2", "c_2024_sales", "user_col", "col",
    ]


def test_type_inference():
    csv = (
        "Date,Amount,Qty,City,Returned,Zip\n"
        "2024-01-05,\"$1,200.50\",3,Pune,yes,01234\n"
        "2024-02-10,99.99,1,Delhi,no,04567\n"
        "2024-03-15,,2,Pune,No,09999\n"
    ).encode()
    df, cols = prepare_dataframe(read_file(csv, "x.csv"))
    types = {c["name"]: c["type"] for c in cols}
    assert types == {
        "date": "date", "amount": "float", "qty": "integer", "city": "text", "returned": "boolean", "zip": "text",
    }
    assert df["amount"].iloc[0] == 1200.50
    assert pd.isna(df["amount"].iloc[2])


def test_semicolon_csv():
    df = read_file(b"a;b\n1;2\n3;4\n", "x.csv")
    assert list(df.columns) == ["a", "b"]


def test_choose_chart():
    assert choose_chart(["city", "total"], [["Pune", 10], ["Delhi", 5], ["Agra", 2]])["type"] == "pie"
    assert choose_chart(["month", "total"], [["2024-01-01", 1], ["2024-02-01", 2]])["type"] == "line"
    assert choose_chart(["total"], [[42]])["type"] == "kpi"
