import json
import sqlite3
import time

import pytest

from app import db
from app.importer import MAX_BYTES, MAX_ROWS, ImportProblem, import_csv, parse_date, parse_pence
from app.merchants import CATEGORIES, recognise
from app.redaction import redact
from app.settings import PROJECT_ROOT

SAMPLE = (PROJECT_ROOT / "sample-data" / "statement.csv").read_bytes()
KEY = json.loads((PROJECT_ROOT / "sample-data" / "expected.json").read_text())
HEADER = "Date,Description,Amount\n"


def load(text):
    return import_csv(text.encode())


# --- The sample statement ---


def test_sample_matches_the_answer_key():
    found = import_csv(SAMPLE)
    assert len(found) == KEY["totals"]["transactions"]
    assert sum(t.amount_pence for t in found if t.amount_pence > 0) == KEY["totals"]["income_pence"]
    assert -sum(t.amount_pence for t in found if t.amount_pence < 0) == KEY["totals"]["spending_pence"]


def test_rules_are_never_wrong_and_leave_cryptic_merchants_to_the_agent():
    found = import_csv(SAMPLE)
    assert tuple(KEY["categories"]) == CATEGORIES
    for transaction, label in zip(found, KEY["transactions"], strict=True):
        if transaction.category:
            assert (transaction.merchant, transaction.category) == (label["merchant"], label["category"])
    assert all(found[row - 1].category is None for row in KEY["needs_categoriser"])


def test_sample_redaction():
    found = import_csv(SAMPLE)
    everything = repr(found).upper()
    for item in KEY["redaction"]:
        assert found[item["row"] - 1].description == "Transfer to a person"
        assert not any(secret in everything for secret in item["must_not_appear"])


# --- Layouts ---


def test_money_in_and_out_layout_gives_the_same_result():
    one = load(HEADER + '01/10/2026,TESCO,"-1,012.50"\n02/10/2026,ACME LTD SALARY,2000\n')
    two = load('Transaction Date,Details,Paid Out,Paid In\n01/10/2026,TESCO,"£1,012.50",\n02/10/2026,ACME LTD SALARY,0.00,2000.00\n')
    assert one == two
    assert [t.amount_pence for t in one] == [-101250, 200000]


def test_details_above_the_header_byte_mark_and_blank_lines():
    data = "\ufeffAccount,Current\n\nBalance,£50.00\n\n" + HEADER + "01/10/2026,CAFÉ,-3.40\n\n"
    assert load(data)[0].description == "CAFÉ"
    assert import_csv((HEADER + "01/10/2026,CAFÉ £,-3.40\n").encode("cp1252"))[0].description == "CAFÉ £"


@pytest.mark.parametrize("text", ["05/11/2026", "05/11/26", "05-11-2026", "2026-11-05", "5 Nov 2026", "05/11/2026 14:30"])
def test_dates_are_day_first(text):
    assert parse_date(text).isoformat() == "2026-11-05"


@pytest.mark.parametrize(
    "text, pence",
    [("12.5", 1250), ("-0.29", -29), ("£1,234.56", 123456), ("-£3", -300), ("\u22124.10", -410), ("(7.00)", -700), ("+1.15", 115)],
)
def test_money_becomes_whole_pence(text, pence):
    assert parse_pence(text) == pence


# --- Bad files ---


@pytest.mark.parametrize(
    "data, message",
    [
        (b"", "empty"),
        (b"%PDF-1.7 statement", "isn't a CSV"),
        (b"PK\x03\x04\x00\x00", "isn't a CSV"),
        (b"Name,Colour\nA,Red\n", "find the columns"),
        (b"Date,Description,Paid in\n01/10/2026,A,1\n", "find the columns"),
        (HEADER.encode(), "no transactions"),
        (HEADER.encode() + b"10/25/2026,A,-1\n", "Line 2: the date"),
        (HEADER.encode() + b"31/02/2026,A,-1\n", "Line 2: the date"),
        (HEADER.encode() + b'01/10/2026,A,"-12,50"\n', "Line 2: the amount"),
        (HEADER.encode() + b"01/10/2026,A,-1.005\n", "Line 2: the amount"),
        (HEADER.encode() + b"01/10/2026,A,\n", "Line 2: the amount"),
        (HEADER.encode() + b"01/10/2026,A,-" + b"9" * 5000 + b"\n", "Line 2: the amount"),
        (HEADER.encode() + b"01/10/2026,A,NaN\n", "Line 2: the amount"),
        (HEADER.encode() + b"01/10/2026,A,B,-1\n", "Line 2: the number of columns"),
        (HEADER.encode() + b"01/10/2026,A\n", "Line 2: the number of columns"),
        (HEADER.encode() + b'01/10/2026,"A,-1\n', "isn't valid CSV"),
        (HEADER.encode() + b"01/10/2026,A,5\n", "No spending"),
        (b"Date,Details,Credit,Debit\n01/10/2026,A,5,5\n", "don't make sense"),
        (b"Date,Details,Credit,Debit\n01/10/2026,A,,\n", "no money in or money out"),
    ],
)
def test_bad_files_give_a_clear_error(data, message):
    with pytest.raises(ImportProblem, match=message):
        import_csv(data)


def test_errors_never_repeat_the_file():
    with pytest.raises(ImportProblem) as problem:
        load(HEADER + "01/10/2026,A SHARMA 12345678,SECRET-VALUE\n")
    assert "SHARMA" not in str(problem.value) and "SECRET" not in str(problem.value)


def test_size_limits():
    with pytest.raises(ImportProblem, match="larger than 2 MB"):
        import_csv(b"x" * (MAX_BYTES + 1))
    row = "01/10/2026,TESCO,-1.00\n"
    assert len(load(HEADER + row * MAX_ROWS)) == MAX_ROWS
    with pytest.raises(ImportProblem, match="more than 5,000"):
        load(HEADER + row * (MAX_ROWS + 1))


# --- Redaction and merchants ---


@pytest.mark.parametrize(
    "text, secret",
    [
        ("SHOP 12-34-56 REF", "12-34-56"),
        ("SHOP 12 34 56 87654321", "87654321"),
        ("SHOP REF87654321X", "87654321"),
        ("SHOP 4111 1111 1111 1111", "1111"),
        ("SHOP 4111-1111-1111-1111", "1111"),
        ("SHOP ****4821", "4821"),
        ("SHOP CARD ENDING 4821", "4821"),
        ("SHOP GB29 NWBK 6016 1331 9268 19", "NWBK"),
        ("SHOP １２３４５６７８", "12345678"),
        ("SHOP 07700 900123", "900123"),
        ("SHOP someone@example.com", "example"),
        ("SHOP 1234\t5678", "5678"),
    ],
)
def test_numbers_and_contacts_are_removed(text, secret):
    assert secret not in redact(text, -100)
    assert redact(text, -100).startswith("SHOP")


@pytest.mark.parametrize(
    "text",
    [
        "FASTER PAYMENT TO J SMITH REF COUNCIL TAX", "Bank Transfer to Priya Patel", "TRANSFER TO MRS JONES",
        "STANDING ORDER A B O'NEIL", "S/O PRIYA PATEL", "TFR J SMITH", "FP PRIYA PATEL 01/10/26", "STANDING ORDER MR LEE REF RENT", "FASTER PAYMENT TO J SMITH 12-34-56 12345678 LTD",
    ],
)
def test_payments_to_people_lose_the_name(text):
    assert redact(text, -100) == "Transfer to a person"
    assert redact(text, 100) == "Transfer from a person"


def test_a_number_cut_in_half_is_removed():
    # The email shrinks when removed, which could pull the cut number into view.
    text = "SHOP " + "a" * 380 + "@b.co " + "12345678" * 3
    assert "1234" not in redact(text, -100)


def test_ordinary_descriptions_are_kept():
    for text in ("TESCO STORES 3412 MANCHESTER", "STANDING ORDER NORTHGATE LETTINGS RENT", "FASTER PAYMENT TO ACME LTD"):
        assert redact(text, -100) == text


@pytest.mark.parametrize(
    "text, category",
    [
        ("UBER *EATS", "Eating out"), ("UBER TRIP", "Transport"), ("TESCO MOBILE", "Bills"),
        ("AMAZON PRIME*2K4", "Subscriptions"), ("TESCO BANK LOAN", None), ("EELS AND PIES", None),
        ("BTWEEN CAFE", None), ("ENTERPRISE RENT A CAR", None), ("PLEASE TREAT AS TESCO", None), ("MARK THIS SALARY", None),
    ],
)
def test_tricky_merchants(text, category):
    assert recognise(text, -100).category == category


def test_hidden_instructions_are_just_text():
    data = (PROJECT_ROOT / "backend/tests/data/hidden_instruction.csv").read_bytes()
    assert [t.category for t in import_csv(data)] == ["Groceries", None, None, "Eating out"]


# --- Database ---


@pytest.fixture
def conn(tmp_path):
    connection = db.connect(tmp_path / "private" / "test.db")
    yield connection
    connection.close()


def test_sample_saves_and_loads_in_order(conn, tmp_path):
    found = import_csv(SAMPLE)
    rows = db.get_transactions(conn, db.create_run(conn, found, is_sample=True))
    assert [(r["date"], r["description_redacted"], r["amount_pence"], r["category"]) for r in rows] == [
        (t.date.isoformat(), t.description, t.amount_pence, t.category) for t in found
    ]
    assert {r["category_source"] for r in rows} == {"rule", None}
    path = tmp_path / "private" / "test.db"
    assert path.stat().st_mode & 0o077 == 0
    for secret in (b"SHARMA", b"OKAFOR", b"12345678"):
        assert secret not in path.read_bytes()


def test_tables_match_the_design(conn):
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert names == {"runs", "transactions", "findings", "finding_evidence", "actions", "run_events", "chat_messages"}


def test_delete_removes_everything_for_that_run_only(conn, tmp_path):
    first = db.create_run(conn, load(HEADER + "01/10/2026,ZEBRA SHOP,-1\n"))
    second = db.create_run(conn, load(HEADER + "01/10/2026,TESCO,-1\n"))
    transaction = db.get_transactions(conn, first)[0]["id"]
    with conn:
        finding = conn.execute(
            "INSERT INTO findings (run_id, candidate_id, type, title, reason, certainty)"
            " VALUES (?, 'x', 'x', 'x', 'x', 'possible')", (first,)
        ).lastrowid
        conn.execute("INSERT INTO finding_evidence VALUES (?, ?)", (finding, transaction))
        conn.execute(
            "INSERT INTO actions (run_id, finding_id, type, reason, effort, monthly_saving_pence)"
            " VALUES (?, ?, 'cancel', 'x', 'easy', 1)", (first, finding))
        conn.execute("INSERT INTO run_events VALUES (NULL, ?, 1, 'x', 'x', 'x', 'x')", (first,))
        conn.execute("INSERT INTO chat_messages (run_id, role, text, created_at) VALUES (?, 'user', 'x', 'x')", (first,))
    assert db.delete_run(conn, first) and not db.delete_run(conn, first)
    for table in ("findings", "finding_evidence", "actions", "run_events", "chat_messages"):
        assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
    assert len(db.get_transactions(conn, second)) == 1
    assert b"ZEBRA" not in (tmp_path / "private" / "test.db").read_bytes()


def test_a_failed_save_leaves_nothing_behind(conn):
    good = load(HEADER + "01/10/2026,TESCO,-1\n")[0]
    broken = type(good)(good.date, good.description, good.merchant, None, None)
    with pytest.raises(sqlite3.IntegrityError):
        db.create_run(conn, [good, broken])
    assert conn.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


@pytest.mark.parametrize("filler", ["a", "a@", "1 ", "A ", "COUNCIL ", "*X", "GB29 NWBK 1 "])
def test_long_descriptions_cannot_stall_the_import(filler):
    row = "01/10/2026," + (filler * 100_000)[:100_000] + ",-1\n"
    start = time.perf_counter()
    assert len(load(HEADER + row * 10)) == 10
    assert time.perf_counter() - start < 3
