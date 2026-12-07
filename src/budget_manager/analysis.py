# analysis.py — Release 2: análisis de transacciones con pandas.
#
# Aquí NO hay print ni input: las funciones reciben DataFrames y devuelven DataFrames.
# cli.py se encarga de mostrar los resultados.
#
# Orden de uso:
#   1. load_csv           -> leer el archivo (todo como texto)
#   2. check_columns      -> ¿están las 6 columnas?
#   3. check_not_empty    -> ¿hay alguna transacción?
#   4. split_valid_invalid-> separar filas válidas e inválidas (con el motivo)
#   5. filter_transactions-> (opcional) quedarse con un mes y/o una categoría
#   6. overview / monthly_summary / category_ranking -> resúmenes POR MONEDA
#   7. export_reports     -> guardar los resúmenes en CSV

from pathlib import Path

import pandas as pd

from budget_manager.models import FIELDS
from budget_manager.validation import ALLOWED_CATEGORIES, ALLOWED_CURRENCIES, ALLOWED_KINDS


# ---------- 1-3. Cargar y comprobar el archivo ----------

def load_csv(path):
    file = Path(path)
    if not file.exists():
        raise FileNotFoundError(f"File not found: {file}")
    try:
        # dtype=str: todo se lee como texto (lo convertimos nosotros al validar).
        # keep_default_na=False: una celda vacía se lee como "" y no como NaN.
        df = pd.read_csv(file, dtype=str, keep_default_na=False)
    except pd.errors.EmptyDataError:
        raise ValueError(f"File is empty (no header and no rows): {file}")
    return df


def check_columns(df):
    missing = [column for column in FIELDS if column not in df.columns]
    if missing:
        raise ValueError(
            f"Missing columns: {', '.join(missing)}. "
            f"The file must have these columns: {', '.join(FIELDS)}"
        )


def check_not_empty(df):
    if len(df) == 0:
        raise ValueError("Dataset is empty: the file has a header but no transactions")


# ---------- 4. Filas válidas e inválidas ----------

def add_reason(data, mask, messages):
    # Añade un motivo a las filas donde mask es True.
    # messages es una Series con un texto por fila (incluye el valor que estaba mal).
    data.loc[mask, "reason"] = data.loc[mask, "reason"] + messages[mask] + "; "


def split_valid_invalid(df):
    # Copia: el DataFrame original (y el archivo) nunca se modifican.
    data = df[FIELDS].copy()
    data["row"] = data.index + 2  # fila 1 del archivo = cabecera
    data["reason"] = ""

    # Limpieza NO ambigua: espacios de los extremos y mayúsculas/minúsculas.
    for column in FIELDS:
        data[column] = data[column].str.strip()
    data["kind"] = data["kind"].str.lower()
    data["category"] = data["category"].str.lower()
    data["currency"] = data["currency"].str.upper()

    # Regla 0: ninguna celda puede estar vacía.
    for column in FIELDS:
        empty = data[column] == ""
        # Mismo texto para todas las filas: una Series con el mismo valor repetido.
        add_reason(data, empty, pd.Series(column + " is missing", index=data.index))
    # filled["date"] = True en las filas donde la fecha NO está vacía.
    # Así una celda vacía solo da "is missing" y no también "formato incorrecto".
    filled = {column: data[column] != "" for column in FIELDS}

    # Regla 1: id = "T" + 3 dígitos.
    good_id = (
        data["id"].str.startswith("T")
        & (data["id"].str.len() == 4)
        & data["id"].str[1:].str.isdigit()
    )
    add_reason(data, filled["id"] & ~good_id,
               "id must be 'T' followed by 3 digits (got '" + data["id"] + "')")

    # Regla 2: id repetido -> se queda la PRIMERA aparición; las siguientes son inválidas.
    repeated = filled["id"] & data["id"].duplicated(keep="first")
    add_reason(data, repeated,
               "duplicate id '" + data["id"] + "' (only its first row is kept)")

    # Regla 3: fecha con formato YYYY-MM-DD y que exista (2026-13-45 no existe).
    dates = pd.to_datetime(data["date"], format="%Y-%m-%d", errors="coerce")
    add_reason(data, filled["date"] & dates.isna(),
               "date must be a real date in format YYYY-MM-DD (got '" + data["date"] + "')")

    # Reglas 4-6: valores de listas cerradas.
    add_reason(data, filled["kind"] & ~data["kind"].isin(ALLOWED_KINDS),
               "kind must be one of " + ", ".join(ALLOWED_KINDS) + " (got '" + data["kind"] + "')")
    add_reason(data, filled["category"] & ~data["category"].isin(ALLOWED_CATEGORIES),
               "category must be one of " + ", ".join(ALLOWED_CATEGORIES) + " (got '" + data["category"] + "')")
    add_reason(data, filled["currency"] & ~data["currency"].isin(ALLOWED_CURRENCIES),
               "currency must be one of " + ", ".join(ALLOWED_CURRENCIES) + " (got '" + data["currency"] + "')")

    # Regla 7: importe = número, finito y mayor que 0.
    numbers = pd.to_numeric(data["amount"], errors="coerce")  # "abc" -> NaN
    not_a_number = filled["amount"] & numbers.isna()
    not_finite = numbers.isin([float("inf"), float("-inf")])
    not_positive = numbers.notna() & ~not_finite & (numbers <= 0)
    add_reason(data, not_a_number, "amount must be a number (got '" + data["amount"] + "')")
    add_reason(data, not_finite, "amount must be a finite number (got '" + data["amount"] + "')")
    add_reason(data, not_positive, "amount must be > 0 (got '" + data["amount"] + "')")

    # Quitar el último "; " de cada motivo.
    data["reason"] = data["reason"].str.rstrip("; ")

    invalid = data[data["reason"] != ""]
    invalid = invalid[["row"] + FIELDS + ["reason"]].reset_index(drop=True)

    valid = data[data["reason"] == ""].copy()
    valid["amount"] = pd.to_numeric(valid["amount"])
    valid["month"] = valid["date"].str[:7]  # "2026-09-04" -> "2026-09"
    valid = valid[["row"] + FIELDS + ["month"]].reset_index(drop=True)
    return valid, invalid


# ---------- 5. Filtro ----------

def filter_transactions(valid, month=None, category=None):
    result = valid
    if month:
        month = month.strip()
        parsed = pd.to_datetime(month, format="%Y-%m", errors="coerce")
        if len(month) != 7 or pd.isna(parsed):
            raise ValueError(f"month must be in format YYYY-MM, e.g. 2026-10 (got '{month}')")
        result = result[result["month"] == month]
    if category:
        category = category.strip().lower()
        if category not in ALLOWED_CATEGORIES:
            raise ValueError(f"category must be one of {', '.join(ALLOWED_CATEGORIES)} (got '{category}')")
        result = result[result["category"] == category]
    return result.reset_index(drop=True)


# ---------- 6. Resúmenes (siempre por moneda) ----------

def add_income_expense(valid):
    # Dos columnas derivadas: el importe va a "income" o a "expense" según kind.
    data = valid.copy()
    data["income"] = 0.0
    data["expense"] = 0.0
    is_income = data["kind"] == "income"
    is_expense = data["kind"] == "expense"
    data.loc[is_income, "income"] = data.loc[is_income, "amount"]
    data.loc[is_expense, "expense"] = data.loc[is_expense, "amount"]
    return data


def overview(valid):
    data = add_income_expense(valid)
    result = data.groupby("currency", as_index=False).agg(
        transactions=("id", "size"),
        total_income=("income", "sum"),
        total_expenses=("expense", "sum"),
    )
    result["balance"] = result["total_income"] - result["total_expenses"]
    return result.round(2)


def monthly_summary(valid):
    data = add_income_expense(valid)
    result = data.groupby(["currency", "month"], as_index=False).agg(
        transactions=("id", "size"),
        income=("income", "sum"),
        expenses=("expense", "sum"),
    )
    result["balance"] = result["income"] - result["expenses"]
    return result.round(2)


def category_ranking(valid):
    # Ranking de gastos por categoría y % de cada una.
    # Denominador del %: el total de gastos de ESA moneda (no de todas).
    expenses = valid[valid["kind"] == "expense"]
    ranking = expenses.groupby(["currency", "category"], as_index=False).agg(
        total_expenses=("amount", "sum"),
    )
    ranking["currency_total_expenses"] = ranking.groupby("currency")["total_expenses"].transform("sum")
    ranking["share_pct"] = ranking["total_expenses"] / ranking["currency_total_expenses"] * 100

    # Monedas sin ningún gasto: total 0 -> el % no se puede calcular (N/A).
    without_expenses = [c for c in sorted(valid["currency"].unique()) if c not in ranking["currency"].values]
    if without_expenses:
        empty_rows = pd.DataFrame({
            "currency": without_expenses,
            "category": ["(no expenses)"] * len(without_expenses),
            "total_expenses": [0.0] * len(without_expenses),
            "currency_total_expenses": [0.0] * len(without_expenses),
            "share_pct": [float("nan")] * len(without_expenses),  # se muestra como N/A
        })
        ranking = pd.concat([ranking, empty_rows], ignore_index=True)

    # Mayor gasto primero dentro de cada moneda; empate -> orden alfabético.
    ranking = ranking.sort_values(
        ["currency", "total_expenses", "category"], ascending=[True, False, True]
    )
    return ranking.reset_index(drop=True).round(2)


# ---------- 7. Exportar ----------

def export_reports(valid, invalid, out_dir, input_path):
    folder = Path(out_dir)
    reports = {
        "monthly_summary.csv": monthly_summary(valid),
        "category_ranking.csv": category_ranking(valid),
        "invalid_rows.csv": invalid,
    }
    # Primero comprobamos TODAS las rutas: nunca sobrescribir el archivo original.
    original = Path(input_path).resolve()
    for name in reports:
        if (folder / name).resolve() == original:
            raise ValueError(f"Refusing to overwrite the input file: {original}")

    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, table in reports.items():
        path = folder / name
        table.to_csv(path, index=False, na_rep="N/A")
        written.append(path)
    return written
