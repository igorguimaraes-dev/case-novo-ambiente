from collections import defaultdict
from datetime import date
from io import BytesIO
import json
from pathlib import Path
import sqlite3

import pytest
from openpyxl import load_workbook
from PIL import Image

from app import create_app
from engine import SAMPLE, extract, priced, workbook


@pytest.fixture(scope="module")
def batch():
    if not SAMPLE.is_file():
        pytest.fail("Forneça o PDF original na pasta indicada no README.", pytrace=False)
    return extract(SAMPLE.read_bytes())


def test_document_coverage(batch):
    assert batch["issues"] == []
    assert [sum(i["page"] == p for i in batch["items"]) for p in range(1, 6)] == [0, 45, 30, 22, 7]
    items = {(i["code"], i["option"]): i for i in priced(batch)}
    assert len(items) == 104
    assert sum(i["price"] is None for i in items.values()) == 4
    assert items["IPE-03", "Grade 1"]["product"] == "Sofá Ipê"
    assert items["JUC-01", "Couro"]["price"] == 735000
    assert items["JUC-01", "Grade 4"]["commercial"] == "Traço na fonte"
    assert items["CAL-01", "Travertino"]["price"] == 425000
    assert sum(code == "SAL-01" for code, _ in items) == 6


def test_price_rules(batch):
    def item(code, option, when=None):
        return next(i for i in priced(batch, when) if (i["code"], i["option"]) == (code, option))

    corrected = item("CAM-01", "Couro")
    assert (corrected["printed"], corrected["price"], corrected["rule_page"]) == (749000, 794000, 4)
    anomaly = item("JAT-02", "Grade 2")
    assert anomaly["price"] == 138900 and anomaly["pending"]
    assert item("ALE-65", "Freijó", date(2027, 1, 31))["price"] == 139000
    assert item("ALE-65", "Freijó", date(2027, 2, 1))["price"] == 165000
    assert item("QUA-45", "Travertino", date(2027, 3, 31))["price"] == 235000
    assert item("QUA-45", "Travertino", date(2027, 4, 1))["price"] is None
    assert all(i["price"] is None for i in priced(batch, date(2027, 1, 3)))


def test_workbook(batch):
    result = load_workbook(BytesIO(workbook(batch)))
    assert result.sheetnames == ["Preços", "Revisão", "Controle", "Alterações"]
    assert result["Alterações"].max_row == 1
    prices = result["Preços"]
    assert prices.max_row == 105
    assert prices["C2"].data_type == "n"
    assert prices.auto_filter.ref


def test_all_printed_prices_against_manual_reference(batch):
    expected = {}
    for line in Path("tests/precos-impressos.tsv").read_text(encoding="utf-8").splitlines():
        code, values = line.split("\t")
        expected[code] = [None if value == "-" else int(value) * 100 for value in values.split()]
    actual = defaultdict(list)
    for item in batch["items"]:
        actual[item["code"]].append(item["printed"])
    assert actual == expected


def test_pages_support_direct_navigation_and_missing_lots(tmp_path):
    client = create_app(tmp_path / "lotes.sqlite").test_client()
    for path, view in (("/", "home"), ("/importacoes", "history"), ("/importacoes/nova", "upload"),
                       ("/importacoes/alteracoes", "audit")):
        page = client.get(path)
        assert page.status_code == 200
        assert f'data-view="{view}"' in page.text
    page = client.get("/lotes/inexistente/revisao")
    assert page.status_code == 404 and 'data-view="error"' in page.text
    assert client.get("/api/lotes/inexistente").json["error"] == "Importação não encontrada."


def test_manual_price_for_missing_source_survives_restart_and_exports(batch, tmp_path):
    database = tmp_path / "lotes.sqlite"
    with sqlite3.connect(database) as db:
        db.execute("""CREATE TABLE reviews (
            batch TEXT NOT NULL, item INTEGER NOT NULL, decision TEXT NOT NULL,
            note TEXT NOT NULL, author TEXT NOT NULL, at TEXT NOT NULL
        )""")
    client = create_app(database).test_client()
    batch_id = batch["sha256"]
    missing = next(row for row in batch["items"] if row["code"] == "CAM-01" and row["option"] == "Grade 4")
    with sqlite3.connect(database) as db:
        db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)", (batch_id, b"", json.dumps(batch), "2027-01-04"))
        db.execute("INSERT INTO reviews (batch, item, decision, note, author, at) VALUES (?, ?, ?, ?, ?, ?)",
                   (batch_id, missing["id"], "Conferido", "Sem valor no PDF", "Igor", "2027-01-04"))
    url = f"/api/lotes/{batch_id}"
    item_url = f"{url}/revisao/{missing['id']}"
    assert client.get(url).json["items"][missing["id"]]["review"]["note"] == "Sem valor no PDF"
    decision = dict(decision="Pendente", author="Igor", note="Cotação do fornecedor", manual_price="4.980,50")
    assert client.post(item_url, json=decision).status_code == 200
    proposal = client.get(url).json["items"][missing["id"]]
    assert proposal["price"] is None and proposal["review"]["manual_price"] == 498050
    assert client.post(item_url, json=dict(decision, manual_price="-1,00")).status_code == 400
    assert client.post(f"{url}/revisao/0", json=decision).status_code == 400
    assert client.post(item_url, json=dict(decision, decision="Conferido", manual_price="R$\u00a04.980,50")).status_code == 200

    client = create_app(database).test_client()
    result = client.get(url).json["items"][missing["id"]]
    assert result["price"] == 498050 and result["printed"] is None
    assert result["commercial"] == "Preço manual"
    assert client.get(url + "?data=2027-01-03").json["items"][missing["id"]]["price"] is None
    book = load_workbook(BytesIO(client.get(url + "/excel").data))
    excel_row = missing["id"] + 2
    assert book["Preços"].cell(excel_row, 3).value == 4980.5
    assert book["Revisão"].cell(excel_row, 4).value == missing["raw"]
    assert book["Revisão"].cell(excel_row, 13).value == 4980.5
    assert client.post(item_url, json=dict(decision, decision="Conferido", manual_price=None)).status_code == 200
    assert client.get(url).json["items"][missing["id"]]["price"] is None


@pytest.mark.parametrize(
    ("status", "resolve_alerts", "fill_prices", "incomplete", "pending", "missing_prices"),
    [
        ("pending", False, False, False, 1, 4),
        ("missing", True, False, False, 0, 4),
        ("complete", True, True, False, 0, 0),
        ("incomplete", True, True, True, 0, 0),
    ],
)
def test_lot_status_counters(batch, tmp_path, status, resolve_alerts, fill_prices,
                             incomplete, pending, missing_prices):
    database = tmp_path / "lotes.sqlite"
    client = create_app(database).test_client()
    test_batch = dict(batch, filename=SAMPLE.name, issues=["Página ilegível"] if incomplete else [])
    with sqlite3.connect(database) as db:
        db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)",
                   (batch["sha256"], b"", json.dumps(test_batch), "2027-01-04"))
    decision = dict(decision="Conferido", author="Analista", note="Conferência de teste")
    for row in priced(batch):
        review_url = f"/api/lotes/{batch['sha256']}/revisao/{row['id']}"
        if resolve_alerts and row["pending"]:
            assert client.post(review_url, json=decision).status_code == 200
        if fill_prices and row["price"] is None:
            assert client.post(review_url, json=dict(decision, manual_price="3.000,00")).status_code == 200
    record = client.get("/api/lotes").json[0]
    assert (record["status"], record["pending"], record["missing_prices"]) == (status, pending, missing_prices)
    assert record["total"] == 104


def test_delete_lot_removes_only_its_pdf_and_reviews(tmp_path):
    database = tmp_path / "lotes.sqlite"
    client = create_app(database).test_client()
    with sqlite3.connect(database) as db:
        for identifier in ("lote-a", "lote-b"):
            db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)", (identifier, b"%PDF-", "{}", "2027-01-04"))
            db.execute("INSERT INTO reviews (batch, item, decision, note, author, at) VALUES (?, ?, ?, ?, ?, ?)",
                       (identifier, 1, "Conferido", "Conferência de teste", "Analista", "2027-01-04"))
    assert client.delete("/api/lotes/lote-a").json == {"deleted": True}
    assert client.get("/lotes/lote-a/revisao").status_code == 404
    assert client.get("/api/lotes/lote-a/pdf").status_code == 404
    assert client.delete("/api/lotes/lote-a").status_code == 404
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT id, raw FROM batches").fetchall() == [("lote-b", b"%PDF-")]
        assert db.execute("SELECT batch FROM reviews").fetchall() == [("lote-b",)]


def test_price_alert_allows_manual_correction_without_overwriting_source(batch, tmp_path):
    database = tmp_path / "lotes.sqlite"
    client = create_app(database).test_client()
    identifier = batch["sha256"]
    with sqlite3.connect(database) as db:
        db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)", (identifier, b"", json.dumps(batch), "2027-01-04"))

    item = next(row for row in priced(batch) if (row["code"], row["option"]) == ("JAT-02", "Grade 2"))
    assert item["editable_price"] and item["source_price"] == 138900
    lot_url = f"/api/lotes/{identifier}"
    item_url = f"{lot_url}/revisao/{item['id']}"
    review = dict(author="Analista", note="Cotação revisada do fornecedor", manual_price="13.890,00")

    assert client.post(item_url, json=dict(review, decision="Pendente")).status_code == 200
    assert client.get(lot_url).json["items"][item["id"]]["price"] == 138900
    assert client.post(item_url, json=dict(review, decision="Conferido")).status_code == 200
    corrected = client.get(lot_url).json["items"][item["id"]]
    assert (corrected["price"], corrected["printed"], corrected["commercial"]) == (1389000, 138900, "Preço manual")
    assert corrected["editable_price"] and not corrected["pending"]
    excel = load_workbook(BytesIO(client.get(lot_url + "/excel").data))
    number = item["id"] + 2
    assert excel["Preços"].cell(number, 3).value == 13890
    assert excel["Revisão"].cell(number, 4).value == item["raw"]
    assert excel["Revisão"].cell(number, 13).value == 13890

    assert client.post(item_url, json=dict(review, decision="Conferido", manual_price="R$ 1.389,00")).status_code == 200
    restored = client.get(lot_url).json["items"][item["id"]]
    assert restored["price"] == 138900 and restored["review"]["manual_price"] is None

    ordinary_url = f"{lot_url}/revisao/0"
    assert client.post(ordinary_url, json=dict(review, decision="Conferido")).status_code == 400
    assert client.post(ordinary_url, json=dict(author="Analista", note="Revisar preço", decision="Pendente")).status_code == 200
    assert client.get(lot_url).json["items"][0]["editable_price"]
    assert client.post(ordinary_url, json=dict(review, decision="Conferido")).status_code == 200
    assert client.get(lot_url).json["items"][0]["price"] == 1389000


def test_lot_audit_compares_each_saved_revision_and_exports_it(batch, tmp_path):
    database = tmp_path / "lotes.sqlite"
    client = create_app(database).test_client()
    identifier = batch["sha256"]
    with sqlite3.connect(database) as db:
        for lot in (identifier, "outro-lote"):
            db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)",
                       (lot, b"", json.dumps(batch), "2027-01-04"))
    url = f"/api/lotes/{identifier}"
    item = next(row for row in priced(batch) if (row["code"], row["option"]) == ("JAT-02", "Grade 2"))
    item_url = f"{url}/revisao/{item['id']}"
    first = dict(decision="Pendente", author="Igor", note="Aguardando confirmação", manual_price="13.800,00")
    second = dict(decision="Conferido", author="Ana", note="Fornecedor confirmou", manual_price="13.890,00")
    for review in (first, second, second):
        assert client.post(item_url, json=review).status_code == 200
    history = client.get(url).json["changes"]
    assert [event["author"] for event in history] == ["Ana", "Igor"]
    assert all(event["at"] and event["code"] == "JAT-02" for event in history)
    fields = {row["field"]: (row["before"], row["after"]) for row in history[0]["fields"]}
    assert fields == {
        "Preço aplicável": (138900, 1389000),
        "Preço proposto": (1380000, None),
        "Decisão": ("Pendente", "Conferido"),
        "Responsável": ("Igor", "Ana"),
        "Observação": ("Aguardando confirmação", "Fornecedor confirmou"),
    }
    assert client.get("/api/lotes/outro-lote").json["changes"] == []
    assert client.get(url + "?data=2027-01-03").json["changes"] == history
    audit = load_workbook(BytesIO(client.get(url + "/excel").data))["Alterações"]
    assert audit["B2"].value == "Ana"
    assert audit["F2"].value == "Preço aplicável"
    assert (audit["G2"].value, audit["H2"].value) == (1389, 13890)
    assert audit["G2"].data_type == audit["H2"].data_type == "n"


def test_global_audit_separates_revisions_from_different_tables(batch, tmp_path):
    database = tmp_path / "lotes.sqlite"
    client = create_app(database).test_client()
    with sqlite3.connect(database) as db:
        for table in ("27", "28", "29"):
            batch_id = "lote-" + table
            document = dict(batch, sha256=batch_id, table=table, filename=f"tabela-{table}.pdf")
            db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)",
                       (batch_id, b"", json.dumps(document), f"2027-01-{table}T12:00:00+00:00"))
    for table, reviewer in (("27", "Ana"), ("28", "Igor")):
        response = client.post(f"/api/lotes/lote-{table}/revisao/0",
                               json=dict(decision="Conferido", author=reviewer, note="Conferência"))
        assert response.status_code == 200
    batches = client.get("/api/alteracoes").json
    assert [(lot["table"], lot["filename"], lot["changes"][0]["author"]) for lot in batches] == [
        ("28", "tabela-28.pdf", "Igor"), ("27", "tabela-27.pdf", "Ana"),
    ]
    assert all(lot["changes"][0]["product"] == "Sofá Jatobá" for lot in batches)
    assert client.get("/api/lotes/lote-27").json["changes"] == batches[1]["changes"]


def test_source_excerpt_for_table_errata_and_ocr_in_existing_lot(batch, tmp_path):
    database = tmp_path / "lotes.sqlite"
    client = create_app(database).test_client()
    stored_items = [{key: value for key, value in item.items() if not key.endswith("_bounds")}
                    for item in batch["items"]]
    legacy = dict(batch, items=stored_items, filename=SAMPLE.name)
    with sqlite3.connect(database) as db:
        db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)",
                   (batch["sha256"], SAMPLE.read_bytes(), json.dumps(legacy), "2027-01-04"))
    corrected = next(row for row in batch["items"] if (row["code"], row["option"]) == ("CAM-01", "Couro"))
    ocr = next(row for row in batch["items"] if (row["code"], row["option"]) == ("JUC-01", "Grade 4"))
    url = f"/api/lotes/{batch['sha256']}/recorte"
    for item, kind in ((corrected, "original"), (corrected, "regra"), (ocr, "original")):
        response = client.get(f"{url}/{item['id']}/{kind}")
        assert response.status_code == 200
        assert response.mimetype == "image/png"
        crop = Image.open(BytesIO(response.data))
        assert crop.height < 350
        assert any(color == (165, 92, 0) for _, color in crop.getcolors(crop.width * crop.height))
    assert client.get(f"{url}/{ocr['id']}/regra").status_code == 404


def test_quality_summary_counts_ocr_and_only_resolved_pending_items(batch, tmp_path):
    database = tmp_path / "lotes.sqlite"
    client = create_app(database).test_client()
    with sqlite3.connect(database) as db:
        db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)",
                   (batch["sha256"], b"", json.dumps(batch), "2027-01-04"))
    url = f"/api/lotes/{batch['sha256']}"
    expected = dict(pages_read=5, pages_total=5, variants=104, ocr_variants=7, resolved=0)
    assert client.get(url).json["quality"] == expected
    flagged = next(row for row in priced(batch) if row["pending"])
    decision = dict(decision="Conferido", author="Analista", note="Confirmado")
    for item_id in (flagged["id"], 0):
        assert client.post(f"{url}/revisao/{item_id}", json=decision).status_code == 200
    assert client.get(url).json["quality"] == dict(expected, resolved=1)
    control = load_workbook(BytesIO(client.get(url + "/excel").data))["Controle"]
    metrics = dict(control.values)
    assert (metrics["Páginas lidas"], metrics["Variações via OCR"], metrics["Pendências resolvidas"]) == ("5/5", 7, 1)
    assert client.post(f"{url}/revisao/{flagged['id']}", json=dict(decision, decision="Pendente")).status_code == 200
    assert client.get(url).json["quality"]["resolved"] == 0
