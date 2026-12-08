# cli.py — HABLAR con el usuario: argparse para leer comandos, print para mostrar.
# Aquí NO van cálculos: se llama a services.py y storage.py (Release 1)
# y a analysis.py (Release 2, pandas).
#
# Ejemplos (desde la carpeta budget-manager, con el entorno virtual activado):
#   Release 1:
#     PYTHONPATH=src python -m budget_manager.cli add expense food 18.50
#     PYTHONPATH=src python -m budget_manager.cli list
#     PYTHONPATH=src python -m budget_manager.cli report
#   Release 2:
#     PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv analyse
#     PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv analyse --month 2026-10 --category food
#     PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv export --out-dir results
#
# Códigos de salida: 0 = todo bien, 1 = error (dato inválido, archivo con problemas...).

import argparse
import sys
from datetime import date

from budget_manager import analysis, services, storage

# Nombres de los comandos en constantes, para no escribirlos mal en dos sitios.
COMMAND_ADD = "add"
COMMAND_LIST = "list"
COMMAND_REPORT = "report"
COMMAND_ANALYSE = "analyse"
COMMAND_EXPORT = "export"
DEFAULT_FILE = "data/transactions.csv"
DEFAULT_OUT_DIR = "results"


def build_parser():
    parser = argparse.ArgumentParser(description="Personal budget manager")
    parser.add_argument("--file", default=DEFAULT_FILE, help="CSV file to use")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser(COMMAND_ADD, help="add a transaction")
    add.add_argument("kind", help="expense or income")
    add.add_argument("category", help="food, transport, housing, leisure, health, salary, other")
    add.add_argument("amount", help="positive number, e.g. 18.50")
    add.add_argument("--date", default=date.today().isoformat(), help="YYYY-MM-DD (default: today)")
    add.add_argument("--currency", default="EUR", help="EUR or USD")

    commands.add_parser(COMMAND_LIST, help="show all transactions")
    commands.add_parser(COMMAND_REPORT, help="show totals and balance")

    analyse = commands.add_parser(COMMAND_ANALYSE, help="data quality check and pandas summaries")
    analyse.add_argument("--month", help="only this year-month, e.g. 2026-10")
    analyse.add_argument("--category", help="only this category, e.g. food")

    export = commands.add_parser(COMMAND_EXPORT, help="export monthly summary and category ranking as CSV")
    export.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help="folder for the CSV files (default: results)")
    export.add_argument("--month", help="only this year-month, e.g. 2026-10")
    export.add_argument("--category", help="only this category, e.g. food")
    return parser


# ---------- Release 1: Python puro ----------

def show_list(transactions):
    if not transactions:
        print("No transactions yet.")
    for t in transactions:
        print(t)  # Usa Transaction.__str__


def show_report(transactions):
    if not transactions:
        print("No transactions yet.")
    # Un bloque por moneda: nunca se suman EUR y USD.
    # {...} es un set: cada moneda aparece una sola vez; sorted la ordena.
    for currency in sorted({t.currency for t in transactions}):
        same_currency = [t for t in transactions if t.currency == currency]
        print(f"== {currency} ==")
        print(f"Income:   {services.total_income(same_currency):>9.2f} {currency}")
        print(f"Expenses: {services.total_expenses(same_currency):>9.2f} {currency}")
        print(f"Balance:  {services.balance(same_currency):>9.2f} {currency}")
        by_category = services.expenses_by_category(same_currency)
        if by_category:
            print("Expenses by category:")
            for category, amount in by_category.items():
                print(f"  {category:<10} {amount:>9.2f}")


def run_release_1(args):
    transactions, errors = storage.load_transactions(args.file)

    # Avisar de las filas que no se han podido cargar (por el canal de errores).
    for error in errors:
        print(f"Skipped {error}", file=sys.stderr)

    if args.command == COMMAND_ADD:
        if errors:
            # Si guardáramos ahora, las filas malas desaparecerían del archivo sin avisar.
            print("Cannot add: fix the rows above in the file first.", file=sys.stderr)
            sys.exit(1)
        try:
            new = services.add_transaction(transactions, args.date, args.kind,
                                           args.category, args.amount, args.currency)
        except ValueError as error:
            print(f"Error: {error}", file=sys.stderr)
            sys.exit(1)
        storage.save_transactions(args.file, transactions)
        print(f"Added {new}")

    elif args.command == COMMAND_LIST:
        show_list(transactions)

    elif args.command == COMMAND_REPORT:
        show_report(transactions)


# ---------- Release 2: pandas ----------

def show_table(title, table):
    print(f"\n== {title} ==")
    if len(table) == 0:
        print("(no rows)")
    else:
        # na_rep="N/A": un % que no se puede calcular se muestra como N/A.
        print(table.to_string(index=False, na_rep="N/A", float_format="{:.2f}".format))


def describe_filter(args):
    parts = []
    if args.month:
        parts.append(f"month={args.month}")
    if args.category:
        parts.append(f"category={args.category}")
    return ", ".join(parts)


def run_analyse(args, valid, invalid):
    # Primero el filtro: si --month o --category están mal, el error sale antes que nada.
    selected = analysis.filter_transactions(valid, args.month, args.category)

    print(f"File: {args.file}")
    print(f"Data quality: {len(valid)} valid rows, {len(invalid)} invalid rows")
    for _, row in invalid.iterrows():
        print(f"  Row {row['row']} (id '{row['id']}'): {row['reason']}")
    if len(valid) == 0:
        print("No valid transactions to analyse.", file=sys.stderr)
        sys.exit(1)

    if args.month or args.category:
        show_table(f"Filtered transactions ({describe_filter(args)})",
                   selected.drop(columns=["row", "month"]))
        if len(selected) == 0:
            print("No transactions match this filter.")
            return

    show_table("Overview (per currency)", analysis.overview(selected))
    show_table("Monthly summary (per currency)", analysis.monthly_summary(selected))
    show_table("Expense ranking by category (per currency)", analysis.category_ranking(selected))
    print("share_pct = total_expenses / currency_total_expenses * 100 "
          "(denominator: total expenses of the same currency; N/A when it is 0)")


def run_export(args, valid, invalid):
    selected = analysis.filter_transactions(valid, args.month, args.category)
    written = analysis.export_reports(selected, invalid, args.out_dir, args.file)
    if args.month or args.category:
        print(f"Filter: {describe_filter(args)} ({len(selected)} transactions)")
    for path in written:
        print(f"Exported {path}")


def run_release_2(args):
    try:
        df = analysis.load_csv(args.file)
        analysis.check_columns(df)
        analysis.check_not_empty(df)
        valid, invalid = analysis.split_valid_invalid(df)
        if args.command == COMMAND_ANALYSE:
            run_analyse(args, valid, invalid)
        else:
            run_export(args, valid, invalid)
    except (FileNotFoundError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)


def main():
    args = build_parser().parse_args()
    if args.command in (COMMAND_ANALYSE, COMMAND_EXPORT):
        run_release_2(args)
    else:
        run_release_1(args)


if __name__ == "__main__":
    main()
