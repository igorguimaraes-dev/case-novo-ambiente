from collections import defaultdict
from datetime import date
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from contextlib import closing

import pytest
from openpyxl import load_workbook
from PIL import Image

from backend.app import create_app
from backend.consulta import EVAL_CASES, consult
from backend.engine import SAMPLE, extract, priced, workbook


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
    for line in Path(__file__).with_name("precos-impressos.tsv").read_text(encoding="utf-8").splitlines():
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
    queue = record["review_queue"]
    assert len(queue) == min(3, pending + missing_prices)
    if pending:
        assert (queue[0]["code"], queue[0]["pending"], queue[0]["reason"]) == ("JAT-02", True, "Preço abaixo da Grade 1")
        assert all(not item["pending"] for item in queue[1:])


def test_review_queue_does_not_repeat_a_pending_variation_without_price(batch, consultation_database):
    _, client = consultation_database
    item = next(row for row in priced(batch) if row["price"] is None)
    decision = dict(decision="Pendente", author="Analista", note="Aguardando preço do fornecedor")
    assert client.post(f"/api/lotes/{batch['sha256']}/revisao/{item['id']}", json=decision).status_code == 200
    queue = client.get("/api/lotes").json[0]["review_queue"]
    assert [entry["pending"] for entry in queue] == [True, True, False]
    assert [entry["id"] for entry in queue].count(item["id"]) == 1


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


@pytest.fixture
def consultation_database(batch, tmp_path):
    database = tmp_path / "consulta.sqlite"
    app = create_app(database)
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)",
                   (batch["sha256"], SAMPLE.read_bytes(), json.dumps(dict(batch, filename=SAMPLE.name)), "2027-01-04"))
    return database, app.test_client()


@pytest.mark.parametrize(("question", "expected", "refs", "phrases"), [case[1:] for case in EVAL_CASES])
def test_consulta_eval(batch, consultation_database, question, expected, refs, phrases):
    database, _ = consultation_database
    result = consult(database, batch["sha256"], question)
    assert [item["price"] for item in result["items"]] == expected
    assert [[source["page"] for source in item["sources"]] for item in result["items"]] == refs
    assert all(phrase in result["answer"] for phrase in phrases)
    assert result["mode"] == "local"


def test_consulta_eval_mcp_uses_same_source(batch, consultation_database):
    import asyncio
    import os
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    database, _ = consultation_database

    async def run():
        server = StdioServerParameters(command=sys.executable, args=["-m", "backend.mcp_server"],
                                       env=dict(os.environ, CASE_DB_PATH=str(database)))
        async with stdio_client(server) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                tools = await session.list_tools()
                assert {tool.name for tool in tools.tools} == {"listar_lotes", "consultar_variacoes"}
                assert all(tool.annotations.readOnlyHint for tool in tools.tools)
                lots = await session.call_tool("listar_lotes", {})
                assert lots.structuredContent["result"][0]["id"] == batch["sha256"]
                result = await session.call_tool("consultar_variacoes", {
                    "lote_id": batch["sha256"], "pergunta": "CAM-01 couro",
                })
                assert not result.isError
                assert result.structuredContent["items"][0]["price"] == 794000

    asyncio.run(run())


def test_consulta_eval_chat_model_can_answer_open_question_and_rejects_unknown_prices(batch, consultation_database, monkeypatch):
    _, client = consultation_database
    url = f"/api/lotes/{batch['sha256']}/perguntar"

    def respond(messages, schema, name, max_tokens, timeout):
        if "sobre_lote" in schema["properties"]:
            return {"sobre_lote": True, "consulta": messages[-1]["content"].splitlines()[-1].removeprefix("Mensagem atual: ")}
        facts_line, history_line, question_line = messages[-1]["content"].splitlines()
        assert question_line == "Mensagem atual: Me dê informações da tabela 27"
        assert json.loads(history_line.removeprefix("Conversa anterior: ")) == [
            {"pergunta": "Qual é o fornecedor?", "resposta": "Oficina Modelo Móveis."},
        ]
        facts = json.loads(facts_line.removeprefix("Dados do lote: "))
        assert facts["tabela"] == "27" and facts["total_de_variacoes"] == 104
        assert facts["vigente_a_partir_de"] == "04/01/2027"
        assert "itens" not in facts
        return {"answer": "A tabela possui 104 variações.", "refs": []}

    monkeypatch.setattr("backend.agente_llm.openrouter_completion", respond)
    request = {"pergunta": "Me dê informações da tabela 27", "historico": ["OLA", {
        "pergunta": "Qual é o fornecedor?", "resposta": "Oficina Modelo Móveis.",
    }]}
    result = client.post(url, json=request)
    assert result.status_code == 200
    assert result.json["mode"] == "openrouter" and result.json["answer"] == "A tabela possui 104 variações."
    assert result.json["sources"][0]["pdf"].endswith("/pdf")
    def unsupported_price(messages, schema, name, max_tokens, timeout):
        if "sobre_lote" in schema["properties"]:
            return {"sobre_lote": True, "consulta": messages[-1]["content"].splitlines()[-1].removeprefix("Mensagem atual: ")}
        return {"answer": "O preço é R$ 999.999.999,00.", "refs": []}

    monkeypatch.setattr("backend.agente_llm.openrouter_completion", unsupported_price)
    assert client.post(url, json=request).status_code == 503


def test_consulta_eval_chat_greeting_uses_model_without_loading_catalog(batch, consultation_database, monkeypatch):
    _, client = consultation_database

    def respond(messages, schema, name, max_tokens, timeout):
        assert name == "resposta_do_lote" and timeout == 65
        assert messages[-1]["content"].splitlines() == [
            "Dados do lote: {}", "Conversa anterior: []", "Mensagem atual: OLA",
        ]
        return {"answer": "Oi! Como posso ajudar com o lote?", "refs": []}

    monkeypatch.setattr("backend.agente_llm.openrouter_completion", respond)
    url = f"/api/lotes/{batch['sha256']}/perguntar"
    result = client.post(url, json={"pergunta": "OLA"})
    assert result.status_code == 200
    assert result.json["mode"] == "openrouter" and result.json["answer"] == "Oi! Como posso ajudar com o lote?"
    assert result.json["sources"] == []


def test_consulta_eval_openrouter_free_fallback_uses_only_free_models(monkeypatch):
    from io import BytesIO
    from backend.agente_llm import openrouter_completion

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "z-ai/glm-5.3:free")

    def complete(request, timeout):
        payload = json.loads(request.data)
        assert payload["models"] == ["z-ai/glm-5.3:free", "nvidia/nemotron-3.5-super-vl:free", "openrouter/free"]
        return BytesIO(json.dumps({"model": payload["models"][1], "choices": [{"message": {"content": '{"answer":"Olá"}'}}]}).encode())

    monkeypatch.setattr("backend.agente_llm.urlopen", complete)
    assert openrouter_completion([], {}, "test", 100, 5)["_modelo"] == "nvidia/nemotron-3.5-super-vl:free"


def test_consulta_eval_openrouter_quota_still_returns_a_local_summary(batch, consultation_database, monkeypatch):
    from io import BytesIO
    from urllib.error import HTTPError

    _, client = consultation_database
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    calls = []

    def rate_limited(request, timeout):
        calls.append(json.loads(request.data)["response_format"]["json_schema"]["name"])
        body = BytesIO(b'{"error":{"metadata":{"limit_source":"openrouter_free_tier_per_day"}}}')
        raise HTTPError(request.full_url, 429, "Rate limited", {}, body)

    monkeypatch.setattr("backend.agente_llm.urlopen", rate_limited)
    url = f"/api/lotes/{batch['sha256']}/perguntar"
    result = client.post(url, json={"pergunta": "me de um resumo da tabela 27"})
    assert result.status_code == 200 and result.json["mode"] == "resumo_local"
    assert "104 variações" in result.json["answer"]
    assert result.json["sources"][0]["pdf"].endswith("/pdf")
    assert calls == ["resposta_do_lote"]
    result = client.post(url, json={"pergunta": "quais tecidos existem no lote?"})
    assert result.status_code == 503 and "A conta atingiu a cota gratuita" in result.json["error"]


def test_consulta_eval_openrouter_invalid_completion_still_returns_a_local_summary(batch, consultation_database, monkeypatch):
    from io import BytesIO

    _, client = consultation_database
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr("backend.agente_llm.urlopen", lambda *args, **kwargs: BytesIO(b'{"choices":[{"message":{"content":""}}]}'))
    result = client.post(f"/api/lotes/{batch['sha256']}/perguntar", json={"pergunta": "Resumo da tabela 27"})
    assert result.status_code == 200 and result.json["mode"] == "resumo_local"
    assert "104 variações" in result.json["answer"]


def test_consulta_eval_openrouter_invalid_completion_still_lists_variations(batch, consultation_database, monkeypatch):
    from io import BytesIO

    _, client = consultation_database
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    calls = []

    def complete(request, timeout):
        calls.append(json.loads(request.data)["response_format"]["json_schema"]["name"])
        content = '```json\n{"answer":"Lista de 14 produtos.","refs":[]}\n```' if len(calls) == 1 else ""
        return BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

    monkeypatch.setattr("backend.agente_llm.urlopen", complete)
    url = f"/api/lotes/{batch['sha256']}/perguntar"
    products = client.post(url, json={"pergunta": "produtos"})
    assert products.status_code == 200 and products.json["mode"] == "openrouter"
    result = client.post(url, json={"pergunta": "quais sao as variações?", "historico": [
        {"pergunta": "produtos", "resposta": products.json["answer"]},
    ]})
    assert result.status_code == 200 and result.json["mode"] == "resumo_local"
    assert "104 variações" in result.json["answer"] and "Sofá Jatobá ·" in result.json["answer"]
    assert result.json["sources"][0]["pdf"].endswith("/pdf")
    assert calls == ["resposta_do_lote", "resposta_do_lote"]


def test_consulta_eval_question_menu_uses_selected_lot_when_openrouter_is_busy(batch, consultation_database, monkeypatch):
    from backend.agente_llm import PRESET_QUESTIONS, OpenRouterBusy

    _, client = consultation_database

    def unavailable(messages, schema, name, max_tokens, timeout):
        assert name == "resposta_do_lote"
        raise OpenRouterBusy("Serviço indisponível.")

    monkeypatch.setattr("backend.agente_llm.openrouter_completion", unavailable)
    assert client.get("/").text.count("data-lot-question=") == len(PRESET_QUESTIONS) == 10
    url = f"/api/lotes/{batch['sha256']}/perguntar"
    for question in PRESET_QUESTIONS:
        response = client.post(url, json={"pergunta": question})
        assert response.status_code == 200, question
        assert response.json["mode"] == "resumo_local"
        assert response.json["sources"] or response.json["items"]


def test_consulta_eval_chat_keeps_other_tables_out_of_context(batch, consultation_database, monkeypatch):
    _, client = consultation_database

    def respond(messages, schema, name, max_tokens, timeout):
        assert messages[-1]["content"].splitlines()[:2] == [
            'Dados do lote: {"tabela_selecionada":"27"}', "Conversa anterior: []",
        ]
        return {"answer": "A tabela selecionada é a 27.", "refs": []}

    monkeypatch.setattr("backend.agente_llm.openrouter_completion", respond)
    response = client.post(f"/api/lotes/{batch['sha256']}/perguntar", json={
        "pergunta": "Quais são os preços da tabela nº 99?",
        "historico": [{"pergunta": "Qual é o preço da Banqueta Alecrim?", "resposta": "R$ 1.390,00"}],
    })
    assert response.status_code == 200
    assert response.json["items"] == response.json["sources"] == []


def test_consulta_eval_chat_blocks_off_topic_generation(batch, consultation_database, monkeypatch):
    _, client = consultation_database

    def classify(messages, schema, name, max_tokens, timeout):
        assert name == "consulta_do_lote"
        return {"sobre_lote": False, "consulta": ""}

    monkeypatch.setattr("backend.agente_llm.openrouter_completion", classify)
    response = client.post(f"/api/lotes/{batch['sha256']}/perguntar", json={"pergunta": "Qual a capital da França?"})
    assert response.status_code == 200
    assert response.json["mode"] == "limite_do_lote"
    assert response.json["items"] == response.json["sources"] == []


@pytest.mark.parametrize(("question", "fact"), [
    ("me de infos sobre a tabela 27", "total_de_variacoes"),
    ("quantidade de produtos e total de valores", "totais_da_tabela"),
    ("produtos", "nomes_dos_produtos"),
    ("valores", "faixa_de_precos"),
    ("preços", "faixa_de_precos"),
    ("quais os preços da tabela 27?", "faixa_de_precos"),
    ("E como fica o frete para outras cidades?", "condicoes_recuperadas"),
    ("quais variaçoesw", "quantidade_de_variacoes"),
])
def test_consulta_eval_chat_retrieves_facts_for_natural_questions(batch, consultation_database, monkeypatch, question, fact):
    _, client = consultation_database

    def respond(messages, schema, name, max_tokens, timeout):
        if name == "consulta_do_lote":
            query = "quais variações do lote" if question == "quais variaçoesw" else question
            return {"sobre_lote": True, "consulta": query}
        assert "answer" in schema["properties"]
        facts_line = messages[-1]["content"].splitlines()[0]
        facts = json.loads(facts_line.removeprefix("Dados do lote: "))
        if fact == "nomes_dos_produtos":
            assert facts["quantidade_de_produtos"] == 14
        else:
            assert facts[fact]
        if fact == "totais_da_tabela":
            assert facts["quantidade_de_produtos"] == 14 and facts[fact][0]["soma_dos_precos_unitarios"].startswith("R$")
        if fact == "condicoes_recuperadas":
            assert any("frete é cotado à parte" in line for line in facts[fact])
        if fact == "faixa_de_precos":
            period, = facts[fact]
            assert period["menor_preco"].startswith("R$") and period["maior_preco"].startswith("R$")
        return {"answer": "Encontrei no lote.", "refs": []}

    monkeypatch.setattr("backend.agente_llm.openrouter_completion", respond)
    response = client.post(f"/api/lotes/{batch['sha256']}/perguntar", json={"pergunta": question})
    assert response.status_code == 200 and response.json["mode"] == "openrouter"
    if fact == "nomes_dos_produtos":
        assert "Sofá Jatobá" in response.json["answer"]
    if fact == "condicoes_recuperadas":
        assert response.json["sources"][0]["page"] == 1
    if fact == "faixa_de_precos":
        assert len(response.json["items"]) == 2
        assert response.json["items"][0]["price"] < response.json["items"][1]["price"]
    if fact == "quantidade_de_variacoes":
        assert "Sofá Jatobá ·" in response.json["answer"]


def test_consulta_eval_uses_reviewed_price_and_preserves_unpriced_source(batch, consultation_database):
    database, client = consultation_database
    url = f"/api/lotes/{batch['sha256']}"
    item = next(row for row in batch["items"] if (row["code"], row["option"]) == ("IPE-01", "Couro"))
    assert client.post(f"{url}/revisao/{item['id']}", json={
        "decision": "Conferido", "author": "Analista", "note": "Preço confirmado", "manual_price": "1.000,00",
    }).status_code == 200
    response = consult(database, batch["sha256"], "Quanto custa o IPE-01 em couro?")
    assert response["items"][0]["price"] == 100000
    assert "Preço manual" in response["answer"] and "PDF trazia sob consulta" in response["answer"]


def test_consulta_eval_from_home_uses_original_table_without_overwriting_reviews(batch, consultation_database):
    _, client = consultation_database
    latest = client.get("/").text
    assert 'id="open-agent"' in latest and 'id="run-eval"' in latest
    url = f"/api/lotes/{batch['sha256']}"
    flagged = next(row for row in priced(batch) if row["pending"])
    assert client.post(f"{url}/revisao/{flagged['id']}", json={
        "author": "Analista", "note": "Preço confirmado", "decision": "Conferido", "manual_price": "13.890,00",
    }).status_code == 200
    before = client.get(url).json
    response = client.post(url + "/avaliar")
    assert response.status_code == 200
    result = response.json
    assert result["passed"] == result["total"] == 6
    assert result["cases"][3]["actual"] == [138900]
    assert client.get(url).json == before


def test_readable_review_urls_keep_legacy_links_and_distinguish_imports(batch, tmp_path):
    database = tmp_path / "links.sqlite"
    create_app(database)
    with closing(sqlite3.connect(database)) as db, db:
        for identifier, created in (("hash-a", "2027-01-04"), ("hash-b", "2027-01-05")):
            document = dict(batch, sha256=identifier, filename=SAMPLE.name)
            db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)", (identifier, b"", json.dumps(document), created))
    client = create_app(database).test_client()
    rows = client.get("/api/lotes").json
    assert [row["review_url"] for row in rows] == ["/lotes/tabela-27-2/revisao", "/lotes/tabela-27/revisao"]
    old = client.get("/lotes/hash-a/revisao?filtro=dashboard&item=6")
    assert old.status_code == 302
    assert old.location == "/lotes/tabela-27/revisao?filtro=dashboard&item=6"
    assert 'data-lot-id="hash-a"' in client.get(old.location).text
    assert 'data-lot-id="hash-b"' in client.get("/lotes/tabela-27-2/revisao").text
    assert client.delete("/api/lotes/hash-a").status_code == 200
    assert client.get("/lotes/tabela-27/revisao").status_code == 404
    assert client.get("/lotes/tabela-27-2/revisao").status_code == 200


def test_consulta_eval_followup_keeps_selected_item_and_rejects_unknown_product(batch, consultation_database):
    database, client = consultation_database
    initial = consult(database, batch["sha256"], "Quanto custa ALE-65 Freijó em 31/01/2027?")
    assert initial["items"][0]["price"] == 139000
    context_id = initial["items"][0]["id"]
    followup = consult(database, batch["sha256"], "E em 01/02/2027?", context_item=context_id)
    assert followup["items"][0]["id"] == context_id
    assert followup["items"][0]["price"] == 165000
    outside = consult(database, batch["sha256"], "E a Cadeira Inexistente?", context_item=context_id)
    assert outside["items"] == []
    assert client.post("/api/lotes/inexistente/perguntar",
                       json={"pergunta": "E em 01/02/2027?", "contexto": context_id}).status_code == 404
