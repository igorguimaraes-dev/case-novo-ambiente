from collections import defaultdict
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import load_workbook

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
    assert result.sheetnames == ["Preços", "Revisão", "Controle"]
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
