# test_analysis.py — tests de la Release 2 (pandas).
# Cada test tiene su resultado esperado escrito a mano a partir de los CSV de data/.
# Ejecutar desde la carpeta budget-manager (con el entorno virtual activado):
#   PYTHONPATH=src python tests/test_analysis.py

from pathlib import Path

import pandas as pd

from budget_manager import analysis

PROJECT = Path(__file__).parent.parent
VALID_FILE = PROJECT / "data" / "sample_valid.csv"
INVALID_FILE = PROJECT / "data" / "sample_invalid.csv"
TMP = PROJECT / "tests" / "tmp"  # archivos temporales de los tests (en .gitignore)


def load_valid(path):
    df = analysis.load_csv(path)
    analysis.check_columns(df)
    valid, invalid = analysis.split_valid_invalid(df)
    return valid, invalid


# --- 1. Resumen normal ---
def test_overview_normal_summary():
    valid, invalid = load_valid(VALID_FILE)
    assert len(valid) == 22
    assert len(invalid) == 0
    result = analysis.overview(valid)
    eur = result[result["currency"] == "EUR"].iloc[0]
    usd = result[result["currency"] == "USD"].iloc[0]
    # EUR: ingresos 3 x 2000 + 200 = 6200; gastos 1100 + 1140 + 1200 = 3440
    assert eur["transactions"] == 18
    assert eur["total_income"] == 6200.0
    assert eur["total_expenses"] == 3440.0
    assert eur["balance"] == 2760.0
    # USD va aparte: nunca se suma con EUR
    assert usd["total_income"] == 500.0
    assert usd["total_expenses"] == 300.0
    assert usd["balance"] == 200.0


def test_monthly_summary():
    valid, _ = load_valid(VALID_FILE)
    result = analysis.monthly_summary(valid)
    eur = result[result["currency"] == "EUR"]
    assert eur["month"].tolist() == ["2026-09", "2026-10", "2026-11"]
    assert eur["income"].tolist() == [2000.0, 2200.0, 2000.0]
    assert eur["expenses"].tolist() == [1100.0, 1140.0, 1200.0]
    assert eur["balance"].tolist() == [900.0, 1060.0, 800.0]


def test_category_ranking_and_percentages():
    valid, _ = load_valid(VALID_FILE)
    ranking = analysis.category_ranking(valid)
    eur = ranking[ranking["currency"] == "EUR"]
    assert eur["category"].tolist() == ["housing", "food", "leisure", "transport", "health"]
    assert eur["total_expenses"].tolist() == [2400.0, 480.0, 370.0, 140.0, 50.0]
    # Denominador = total de gastos en EUR (3440): 2400 / 3440 * 100 = 69.77
    assert eur["share_pct"].tolist() == [69.77, 13.95, 10.76, 4.07, 1.45]
    usd = ranking[ranking["currency"] == "USD"]
    assert usd["currency_total_expenses"].tolist() == [300.0, 300.0, 300.0]
    assert usd["share_pct"].tolist() == [50.0, 33.33, 16.67]


# --- 2. Filtro ---
def test_filter_month_and_category():
    valid, _ = load_valid(VALID_FILE)
    october_food = analysis.filter_transactions(valid, month="2026-10", category="food")
    assert october_food["id"].tolist() == ["T009"]
    assert october_food["amount"].sum() == 150.0
    all_food = analysis.filter_transactions(valid, category="Food")  # mayúscula: se acepta
    assert all_food["id"].tolist() == ["T003", "T006", "T009", "T016", "T021"]  # 4 EUR + 1 USD
    totals = analysis.overview(all_food)
    assert totals["total_expenses"].tolist() == [480.0, 50.0]  # EUR, USD


def test_filter_rejects_bad_month():
    valid, _ = load_valid(VALID_FILE)
    try:
        analysis.filter_transactions(valid, month="10-2026")
        assert False, "month '10-2026' should be rejected"
    except ValueError as error:
        assert str(error) == "month must be in format YYYY-MM, e.g. 2026-10 (got '10-2026')"


# --- 3. Casos límite ---
def test_only_income_gives_na_percentage():
    valid, _ = load_valid(VALID_FILE)
    only_income = valid[valid["kind"] == "income"]
    ranking = analysis.category_ranking(only_income)
    assert ranking["category"].tolist() == ["(no expenses)", "(no expenses)"]
    assert ranking["currency_total_expenses"].tolist() == [0.0, 0.0]
    assert ranking["share_pct"].isna().all()  # se muestra y se exporta como "N/A"


def test_header_only_file_is_empty_dataset():
    TMP.mkdir(exist_ok=True)
    path = TMP / "header_only.csv"
    path.write_text("id,date,kind,category,amount,currency\n", encoding="utf-8")
    df = analysis.load_csv(path)
    analysis.check_columns(df)
    try:
        analysis.check_not_empty(df)
        assert False, "a file with only the header should be reported as empty"
    except ValueError as error:
        assert str(error) == "Dataset is empty: the file has a header but no transactions"


# --- 4. Datos inválidos ---
def test_invalid_rows_and_reasons():
    valid, invalid = load_valid(INVALID_FILE)
    assert valid["id"].tolist() == ["T101", "T102", "T113"]
    assert invalid["row"].tolist() == [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
    reasons = dict(zip(invalid["row"], invalid["reason"]))
    assert reasons[5] == "date must be a real date in format YYYY-MM-DD (got '2026-13-45')"
    assert reasons[6] == "amount must be a number (got 'abc')"
    assert reasons[9] == "amount must be a finite number (got 'inf')"
    assert reasons[12] == "currency must be one of EUR, USD (got 'GBP')"
    assert reasons[14] == "date is missing"


def test_duplicate_id_keeps_first_row():
    valid, invalid = load_valid(INVALID_FILE)
    kept = valid[valid["id"] == "T102"]
    assert kept["row"].tolist() == [3]          # la primera aparición se queda
    assert kept["amount"].tolist() == [35.5]
    rejected = invalid[invalid["id"] == "T102"]
    assert rejected["row"].tolist() == [4]      # la segunda es inválida
    assert rejected["reason"].tolist() == ["duplicate id 'T102' (only its first row is kept)"]


def test_missing_columns_are_reported():
    TMP.mkdir(exist_ok=True)
    path = TMP / "missing_columns.csv"
    path.write_text("id,fecha,amount\nT001,2026-09-01,10\n", encoding="utf-8")
    df = analysis.load_csv(path)
    try:
        analysis.check_columns(df)
        assert False, "missing columns should be reported"
    except ValueError as error:
        assert str(error).startswith("Missing columns: date, kind, category, currency.")


def test_missing_file_is_reported():
    try:
        analysis.load_csv(PROJECT / "data" / "does_not_exist.csv")
        assert False, "a missing file should be reported"
    except FileNotFoundError as error:
        assert "File not found" in str(error)


# --- 5. Exportar y volver a leer ---
def test_export_and_read_back():
    original_bytes = VALID_FILE.read_bytes()
    valid, invalid = load_valid(VALID_FILE)
    out = TMP / "export"
    written = analysis.export_reports(valid, invalid, out, VALID_FILE)
    assert [p.name for p in written] == ["monthly_summary.csv", "category_ranking.csv", "invalid_rows.csv"]

    monthly = pd.read_csv(out / "monthly_summary.csv")
    assert monthly.columns.tolist() == ["currency", "month", "transactions", "income", "expenses", "balance"]
    assert monthly["balance"].tolist() == [900.0, 1060.0, 800.0, 350.0, -150.0]

    ranking = pd.read_csv(out / "category_ranking.csv")
    assert ranking.columns.tolist() == ["currency", "category", "total_expenses", "currency_total_expenses", "share_pct"]
    assert ranking["share_pct"].tolist() == analysis.category_ranking(valid)["share_pct"].tolist()

    assert VALID_FILE.read_bytes() == original_bytes  # el original no se ha tocado


def test_export_refuses_to_overwrite_input():
    TMP.mkdir(exist_ok=True)
    folder = TMP / "same_name"
    folder.mkdir(exist_ok=True)
    input_file = folder / "monthly_summary.csv"
    input_file.write_text(VALID_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    before = input_file.read_bytes()
    valid, invalid = load_valid(input_file)
    try:
        analysis.export_reports(valid, invalid, folder, input_file)
        assert False, "export should refuse to overwrite the input file"
    except ValueError as error:
        assert "Refusing to overwrite the input file" in str(error)
    assert input_file.read_bytes() == before


if __name__ == "__main__":
    test_overview_normal_summary()
    test_monthly_summary()
    test_category_ranking_and_percentages()
    test_filter_month_and_category()
    test_filter_rejects_bad_month()
    test_only_income_gives_na_percentage()
    test_header_only_file_is_empty_dataset()
    test_invalid_rows_and_reasons()
    test_duplicate_id_keeps_first_row()
    test_missing_columns_are_reported()
    test_missing_file_is_reported()
    test_export_and_read_back()
    test_export_refuses_to_overwrite_input()
    print("All 13 analysis tests passed")
