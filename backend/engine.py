"""Extraction and commercial validation for the layouts in table 27."""
import os
import re
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Lock

import numpy as np
import pdfplumber
import pypdfium2
from PIL import Image, ImageDraw
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from rapidocr_onnxruntime import RapidOCR

CODE = r"[A-Z]{3}-\d{2,3}"
MONEY = r"\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d+,\d{2}"
PRICE = rf"(?:{MONEY}|sob consulta|[—–-])"
DAY = r"\d{2}/\d{2}/\d{4}"
GRADES = ["Grade 1", "Grade 2", "Grade 3", "Grade 4", "Couro"]
SAMPLE_NAME = "Case_IA_Tabela_de_Precos_Exemplo.pdf"
SAMPLE = Path(os.environ.get("CASE_SAMPLE_PDF", Path(__file__).resolve().parents[1] / "entrada" / SAMPLE_NAME))
PDF_RENDER_LOCK = Lock()


def br_date(value):
    return datetime.strptime(value, "%d/%m/%Y").date().isoformat()


def cents(value):
    if not re.fullmatch(MONEY, value):
        return None
    return int(Decimal(value.replace(".", "").replace(",", ".")) * 100)


def manual_price_cents(value):
    if not isinstance(value, str):
        raise ValueError("Informe um preço em reais, como 1.250,00.")
    value = value.strip().removeprefix("R$").strip()
    pattern = r"(?:[0-9]{1,12}|[0-9]{1,3}(?:\.[0-9]{3}){1,3})(?:,[0-9]{1,2})?"
    if not re.fullmatch(pattern, value):
        raise ValueError("Informe um preço em reais, como 1.250,00.")
    return int(Decimal(value.replace(".", "").replace(",", ".")) * 100)


def item(code, product, config, option, raw, page, source, **extra):
    return dict(code=code, product=product, config=config, option=option,
                raw=raw, page=page, source=source, printed=cents(raw), **extra)


def lines(words, tolerance=3):
    rows = []
    for word in sorted(words, key=lambda w: w["top"]):
        if not rows or word["top"] - rows[-1][0]["top"] > tolerance:
            rows.append([])
        rows[-1].append(word)
    return [sorted(row, key=lambda w: w["x0"]) for row in rows]


def joined(row):
    return " ".join(w["text"] for w in row)


def bounds(words, width, height):
    return [float(min(w["x0"] for w in words) / width),
            float(min(w["top"] for w in words) / height),
            float(max(w["x1"] for w in words) / width),
            float(max(w["bottom"] for w in words) / height)]


def located_matches(pattern, words):
    offset = 0
    spans = []
    for word in words:
        end = offset + len(word["text"])
        spans.append((offset, end, word))
        offset = end + 1
    return [(match, [word for start, end, word in spans
                     if start < match.end() and end > match.start()])
            for match in re.finditer(pattern, joined(words))]


def matrix(page, names):
    output = []
    words = page.extract_words()
    header = next(row for row in lines(words) if joined(row).startswith("Código Produto Configuração"))
    starts = {w["text"]: w["x0"] for w in header if w["text"] in ("Produto", "Configuração", "Medidas", "Grade")}
    first_grade = next(w["x0"] for w in header if w["text"] == "Grade")
    for row in lines(words):
        if not re.fullmatch(CODE, row[0]["text"]):
            continue
        code = row[0]["text"]
        group = code.split("-")[0]
        name = joined([w for w in row if starts["Produto"] - 2 <= w["x0"] < starts["Configuração"] - 2])
        if name:
            names[group] = name
        config = joined([w for w in row if starts["Configuração"] - 2 <= w["x0"] < starts["Medidas"] - 2])
        values = located_matches(PRICE, [w for w in row if w["x0"] >= first_grade - 25])
        if len(values) != 5 or group not in names:
            raise ValueError(f"Linha {code} sem cinco opções ou sem produto")
        output.extend(item(code, names[group], config, option, match[0], page.page_number, joined(row),
                           source_bounds=bounds(words, page.width, page.height))
                      for option, (match, words) in zip(GRADES, values, strict=True))
    return output


def blocks(page):
    correction_top = next(w["top"] for w in page.extract_words() if w["text"] == "Correções")
    content_top = next(w["bottom"] for w in page.extract_words() if w["text"] == "Medidas")
    output = []
    for left, right in [(0, page.width / 2), (page.width / 2, page.width)]:
        region = page.crop((left, content_top + 1, right, correction_top - 1))
        product = code = config = None
        promo_end = re.search(rf"Promoção válida para pedidos até ({DAY})", region.extract_text())
        for row in lines(region.extract_words(extra_attrs=["fontname"])):
            label = joined(row)
            identifier = re.fullmatch(rf"({CODE})\s+·\s+(.+)", label)
            entry = re.fullmatch(r"(.+?)\s*\.{2,}\s*(.+)", label)
            if identifier:
                code, config = identifier.groups()
            elif entry and code:
                option, tail = entry.groups()
                values = re.findall(rf"R\$\s*({MONEY})|(sob consulta)", tail)
                raws = [a or b for a, b in values]
                if len(raws) not in (1, 2) or not product or (len(raws) == 2 and not promo_end):
                    raise ValueError(f"Preço ou condição indefinidos em {code}")
                # Promotion rows contain both amounts. Highlight both to preserve the comparison.
                located = located_matches(rf"R\$\s*(?:{MONEY})|sob consulta", row)
                price_words = [word for _, words in located for word in words]
                extra = {"source_bounds": bounds(price_words or row, page.width, page.height)}
                if len(raws) == 2:
                    extra.update(regular=cents(raws[0]), promo_end=br_date(promo_end[1]))
                output.append(item(code, product, config, option.strip().rstrip("*"), raws[-1],
                                   page.page_number, label, **extra))
            elif all("Bold" in w["fontname"] for w in row) and not label.startswith("R$"):
                product, code = label, None
    return output


@lru_cache(maxsize=1)
def ocr_engine():
    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=2)


def page_image(raw, number, scale=1.6):
    with PDF_RENDER_LOCK, pypdfium2.PdfDocument(raw) as document:
        with closing(document[number - 1]) as page:
            return page.render(scale=scale).to_pil().convert("RGB")


def highlighted_excerpt(raw, number, location):
    page = page_image(raw, number, 2.5)
    width, height = page.size
    x0, y0, x1, y1 = (round(value * size) for value, size in zip(location, (width, height, width, height)))
    padding = max(8, round(height * .004))
    marked = (max(0, x0 - padding), max(0, y0 - padding), min(width - 1, x1 + padding), min(height - 1, y1 + padding))
    left = max(0, marked[0] - round(width * .14))
    right = min(width, marked[2] + round(width * .14))
    top = max(0, marked[1] - round(height * .022))
    bottom = min(height, marked[3] + round(height * .022))
    crop = page.crop((left, top, right, bottom)).convert("RGBA")
    overlay = Image.new("RGBA", crop.size)
    draw = ImageDraw.Draw(overlay)
    draw.rectangle((marked[0] - left, marked[1] - top, marked[2] - left, marked[3] - top),
                   fill=(255, 219, 93, 76), outline=(165, 92, 0, 255), width=3)
    return Image.alpha_composite(crop, overlay).convert("RGB")


def scanned(raw, page):
    # The observed launch layout has both tables in the upper third.
    image = page_image(raw, page, 2)
    crop = image.crop((0, 0, image.width, int(image.height * .33)))
    entries, _ = ocr_engine()(np.asarray(crop))
    if not entries:
        raise ValueError("OCR sem texto")
    words = [dict(x0=min(p[0] for p in box), x1=max(p[0] for p in box),
                  top=min(p[1] for p in box), bottom=max(p[1] for p in box),
                  text=value, confidence=confidence)
             for box, value, confidence in entries]
    output = []
    group = None
    # Restore spaces and accents for OCR labels observed in this layout.
    labels = {"PoltronaJucara": "Poltrona Juçara",
              "MesadecentroCalcario": "Mesa de centro Calcário", "Freijo": "Freijó"}
    for row in lines(words, tolerance=17):
        values = [w for w in row if re.fullmatch(MONEY, w["text"])]
        identifier = next((w for w in row if re.fullmatch(CODE, w["text"])), None)
        if identifier:
            pos = row.index(identifier)
            group = identifier["text"], labels.get(row[pos + 1]["text"], row[pos + 1]["text"])
        if not values:
            continue
        if not group:
            raise ValueError("OCR encontrou preço sem código")
        code, product = group
        if len(values) >= 3:
            headers = [w for w in words if re.fullmatch(r"Grade[1-4]|Couro", w["text"])
                       and 10 < identifier["top"] - w["top"] < 85]
            headers.sort(key=lambda w: w["x0"])
            if len(headers) != 5:
                raise ValueError("Cabeçalho de grades incompleto no OCR")
            for option, header in zip(GRADES, headers, strict=True):
                found = [w for w in values if abs(w["x0"] - header["x0"]) < 45]
                if len(found) == 1:
                    value = found[0]
                    output.append(item(code, product, "", option, value["text"], page, joined(row),
                                       confidence=value["confidence"],
                                       source_bounds=bounds([value], image.width, image.height)))
                elif not found:
                    # OCR often discards isolated rules. Check the actual image for a horizontal mark.
                    x = int((header["x0"] + header["x1"]) / 2)
                    y = int(np.median([(w["top"] + w["bottom"]) / 2 for w in values]))
                    patch = np.asarray(crop.crop((x - 30, y - 16, x + 30, y + 16)).convert("L"))
                    yy, xx = np.where(patch < 110)
                    if not len(xx) or np.ptp(xx) < 5 or np.ptp(yy) > 4 or np.ptp(xx) > 22:
                        raise ValueError(f"OCR sem evidência legível para {code} {option}")
                    mark = dict(x0=x - 30 + xx.min(), x1=x - 30 + xx.max() + 1,
                                top=y - 16 + yy.min(), bottom=y - 16 + yy.max() + 1)
                    output.append(item(code, product, "", option, "—", page, "Traço localizado na imagem",
                                       source_bounds=bounds([mark], image.width, image.height)))
                else:
                    raise ValueError(f"OCR retornou mais de um preço para {code} {option}")
        elif len(values) == 1:
            value = values[0]
            index = row.index(value)
            option = row[index - 1]["text"]
            output.append(item(code, product, "", labels.get(option, option), value["text"],
                               page, joined(row), confidence=value["confidence"],
                               source_bounds=bounds([value], image.width, image.height)))
        else:
            raise ValueError("OCR encontrou linha ambígua")
    return output


def corrections(items, note, page):
    issues = []
    lines_by_code = {}
    for row in lines(page.extract_words()):
        header = re.search(rf"\(({CODE})\)", joined(row))
        if header:
            lines_by_code[header[1]] = row
    for line in note.splitlines():
        code = re.search(rf"\(({CODE})\)", line)
        if not code:
            continue
        targets = [i for i in items if i["code"] == code[1] and i["option"].casefold() in line.casefold()]
        if len(targets) != 1 or "rule_source" in targets[0]:
            issues.append(f"Página {page.page_number}: errata ambígua para {code[1]}")
            continue
        target = targets[0]
        amount = re.search(rf"R\$\s*({MONEY})", line)
        deadline = re.search(DAY, line)
        if "sai de linha" in line and deadline:
            target["end"] = br_date(deadline[0])
        elif "volta a valer" in line and deadline and amount:
            if (target.get("promo_end"), target.get("regular")) != (br_date(deadline[0]), cents(amount[1])):
                issues.append(f"Página {page.page_number}: promoção e errata divergem para {code[1]}")
                continue
        elif amount and "está errado" in line:
            target["corrected"] = cents(amount[1])
        else:
            issues.append(f"Página {page.page_number}: regra desconhecida para {code[1]}")
            continue
        target.update(rule_page=page.page_number, rule_source=line.replace("(cid:127) ", ""))
        if code[1] in lines_by_code:
            target["rule_bounds"] = bounds(lines_by_code[code[1]], page.width, page.height)
    return issues


def extract(raw):
    items, issues, sheets, notes = [], [], [], []
    names = {}
    with pdfplumber.open(BytesIO(raw)) as document:
        cover = document.pages[0].extract_text() or ""
        title = re.search(r"^(.+?)\s+TABELA DE PREÇOS Nº\s*(\d+)", cover)
        validity = re.search(rf"Vigência a partir de ({DAY})", cover)
        if not title or not validity:
            raise ValueError("Capa incompatível. Use uma tabela no formato previsto para o case.")
        declared_pages = re.search(r"Página\s+1\s+de\s+(\d+)", cover)
        if declared_pages and int(declared_pages[1]) != len(document.pages):
            issues.append(f"PDF declara {declared_pages[1]} páginas e contém {len(document.pages)}")
        for page in document.pages:
            txt = page.extract_text() or ""
            number = page.page_number
            count = len(items)
            method, read = "Texto", True
            try:
                if number == 1:
                    method = "Condições gerais"
                elif "Código Produto Configuração" in txt:
                    items.extend(matrix(page, names))
                elif "Mesas, cadeiras e aparadores" in txt and "Correções desta edição" in txt:
                    items.extend(blocks(page))
                    notes.append((page, txt.split("Correções desta edição", 1)[1]))
                elif not txt.strip():
                    method = "OCR"
                    items.extend(scanned(raw, number))
                else:
                    raise ValueError("Layout desconhecido")
                if number > 1 and len(items) == count:
                    raise ValueError("Nenhuma variação encontrada")
            except (ValueError, StopIteration, IndexError) as error:
                read = False
                issues.append(f"Página {number}: {str(error) or 'estrutura não reconhecida'}")
            sheets.append(dict(page=number, method=method, count=len(items) - count, read=read))
        for page, note in notes:
            issues.extend(corrections(items, note, page))
    seen = set()
    for index, row in enumerate(items):
        key = row["code"], row["config"], row["option"]
        if key in seen:
            issues.append(f"Variação duplicada: {row['code']} / {row['option']}")
        seen.add(key)
        row["id"] = index
    return dict(supplier=title[1], table=title[2], start=br_date(validity[1]),
                sha256=sha256(raw).hexdigest(), issues=issues, pages=sheets, items=items,
                conditions=cover.split("Grades de tecido")[0].split("Condições gerais")[-1].strip())


def variation_key(item):
    return item["page"], item["code"], item["config"], item["option"]


@lru_cache(maxsize=3)
def recover_source_locations(raw):
    return {variation_key(row): row for row in extract(raw)["items"]}


def confirmed_manual_price(review):
    return review.get("manual_price") if review.get("decision") == "Conferido" else None


def priced(batch, when=None, reviews=None):
    day = (when or date.fromisoformat(batch["start"])).isoformat()
    reviews = reviews or {}
    baselines = {i["code"]: i["printed"] for i in batch["items"] if i["option"] == "Grade 1"}
    result = []
    for row in batch["items"]:
        review = reviews.get(row["id"], {})
        value = row.get("corrected", row["printed"])
        commercial = "Extraído"
        alert = ""
        if value is None:
            commercial = "Sob consulta" if row["raw"] == "sob consulta" else "Traço na fonte"
        if "corrected" in row:
            commercial = "Corrigido"
        if "promo_end" in row:
            if day <= row["promo_end"]:
                commercial = "Promoção"
            else:
                value = row["regular"]
                commercial = "Preço regular"
        baseline = baselines.get(row["code"])
        if row["option"] in GRADES[1:4] and baseline and value is not None and value < baseline:
            alert = "Preço abaixo da Grade 1"
        if row.get("confidence", 1) < .90:
            alert = "Leitura de OCR com baixa confiança"
        source_price = value
        editable = ((row["printed"] is None and row.get("corrected") is None)
                    or bool(alert) or review.get("decision") == "Pendente"
                    or review.get("manual_price") is not None)
        manual_price = confirmed_manual_price(review)
        if editable and manual_price is not None:
            value, commercial = manual_price, "Preço manual"
        if day < batch["start"]:
            value, commercial = None, "Ainda sem vigência"
        elif row.get("end") and day > row["end"]:
            value, commercial = None, "Fora de linha"
        pending = review.get("decision") == "Pendente" or (bool(alert) and not review)
        result.append(dict(row, price=value, commercial=commercial, alert=alert, pending=pending,
                           review=review, editable_price=editable, source_price=source_price,
                           variation=" · ".join(filter(None, [row["config"], row["option"]]))))
    return result


def revision_changes(batch, revisions):
    """Compare consecutive review records at the start of the table's validity."""
    items = {item["id"]: item for item in priced(batch)}
    previous = {}
    changes = []
    for review in revisions:
        item = items.get(review["item"])
        if item is None:
            continue
        manual = confirmed_manual_price(review)
        snapshot = {
            "Preço aplicável": item["price"] if manual is None else manual,
            "Preço proposto": review["manual_price"] if review["decision"] == "Pendente" else None,
            "Decisão": review["decision"],
            "Responsável": review["author"],
            "Observação": review["note"],
        }
        before = previous.get(item["id"], {
            "Preço aplicável": item["price"], "Preço proposto": None,
            "Decisão": "Pendente" if item["pending"] else "A conferir",
            "Responsável": None, "Observação": None,
        })
        fields = [dict(field=field, before=before[field], after=value, money=field.startswith("Preço"))
                  for field, value in snapshot.items() if value != before[field]]
        if fields:
            changes.append(dict(code=item["code"], product=item["product"], variation=item["variation"],
                                author=review["author"], at=review["at"], fields=fields))
        previous[item["id"]] = snapshot
    return list(reversed(changes))


def quality_summary(batch, rows, revisions):
    flagged = {item["id"] for item in priced(batch) if item["pending"]}
    flagged.update(revision["item"] for revision in revisions if revision["decision"] == "Pendente")
    return {
        "pages_read": sum(page.get("read", page["method"] == "Condições gerais" or page["count"] > 0)
                          for page in batch["pages"]),
        "pages_total": len(batch["pages"]),
        "variants": len(rows),
        "ocr_variants": sum(page["count"] for page in batch["pages"] if page["method"] == "OCR"),
        "resolved": sum(item["id"] in flagged and item["review"].get("decision") == "Conferido" for item in rows),
    }


def workbook(batch, when=None, reviews=None, revisions=()):
    book = Workbook()
    prices = book.active
    prices.title = "Preços"
    review = book.create_sheet("Revisão")
    control = book.create_sheet("Controle")
    audit = book.create_sheet("Alterações")
    prices.append(["Produto", "Variação", "Preço (R$)", "Código", "Situação comercial", "Revisão",
                   "Página", "Vigência inicial", "Fim para pedidos", "Preço regular", "Fim da promoção"])
    review.append(["Código", "Variação", "Motivo", "Preço impresso", "Página", "Evidência",
                   "Página da regra", "Regra", "Decisão", "Observação", "Responsável", "Registro",
                   "Preço informado (R$)"])
    day = when or date.fromisoformat(batch["start"])
    rows = priced(batch, day, reviews)
    quality = quality_summary(batch, rows, revisions)
    for i in rows:
        value = None if i["price"] is None else i["price"] / 100
        prices.append([i["product"], i["variation"], value, i["code"], i["commercial"],
                       "Pendente" if i["pending"] else i["review"].get("decision", "A conferir"),
                       i["page"], date.fromisoformat(batch["start"]),
                       date.fromisoformat(i["end"]) if i.get("end") else None,
                       i["regular"] / 100 if "regular" in i else None,
                       date.fromisoformat(i["promo_end"]) if i.get("promo_end") else None])
        prices.cell(prices.max_row, 3).number_format = '"R$" #,##0.00'
        prices.cell(prices.max_row, 10).number_format = '"R$" #,##0.00'
        for col in (8, 9, 11):
            prices.cell(prices.max_row, col).number_format = "dd/mm/yyyy"
        r = i["review"]
        manual = r.get("manual_price")
        review.append([i["code"], i["variation"], i["alert"], i["raw"], i["page"], i["source"],
                       i.get("rule_page"), i.get("rule_source"), r.get("decision"), r.get("note"),
                       r.get("author"), r.get("at"), None if manual is None else manual / 100])
        review.cell(review.max_row, 13).number_format = '"R$" #,##0.00'
    audit.append(["Data e hora (UTC)", "Alterado por", "Código", "Produto", "Variação", "Campo", "Antes", "Depois"])
    for event in revision_changes(batch, revisions):
        for field in event["fields"]:
            before, after = field["before"], field["after"]
            if field["money"]:
                before = None if before is None else before / 100
                after = None if after is None else after / 100
            audit.append([event["at"], event["author"], event["code"], event["product"],
                          event["variation"], field["field"], before, after])
            if field["money"]:
                for column in (7, 8):
                    audit.cell(audit.max_row, column).number_format = '"R$" #,##0.00'
    control.append(["Campo", "Valor"])
    for key, val in [
        ("Fornecedor", batch["supplier"]), ("Tabela", batch["table"]), ("Arquivo", batch.get("filename", SAMPLE.name)),
        ("SHA-256", batch["sha256"]), ("Data de referência", day),
        ("Estado do lote", "Incompleto" if batch["issues"] else "Prévia para conferência"),
        ("Variações", len(rows)), ("Pendências", sum(i["pending"] for i in rows)),
        ("Páginas lidas", f"{quality['pages_read']}/{quality['pages_total']}"),
        ("Variações via OCR", quality["ocr_variants"]), ("Pendências resolvidas", quality["resolved"]),
        ("Sem preço aplicável", sum(i["price"] is None for i in rows)),
        ("Condições da fonte", batch["conditions"]),
    ]:
        control.append([key, val])
    for p in batch["pages"]:
        control.append([f"Página {p['page']}", f"{p['method']} · {p['count']} variações"])
    for issue in batch["issues"]:
        control.append(["Falha", issue])
    for sheet, widths in [(prices, [26, 44, 17, 13, 22, 17, 10, 17, 17, 17, 17]),
                          (review, [13, 39, 31, 17, 10, 64, 17, 64, 18, 44, 19, 26, 23]),
                          (control, [26, 86]), (audit, [28, 22, 13, 26, 40, 22, 48, 48])]:
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for index, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(index)].width = width
        for row in sheet.rows:
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
                if cell.row == 1:
                    cell.fill = PatternFill("solid", fgColor="142746")
                    cell.font = Font(color="FFFFFF", bold=True)
                elif sheet in (control, audit):
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    if cell.column == 2 and isinstance(cell.value, str) and "\n" in cell.value:
                        sheet.row_dimensions[cell.row].height = 135
    data = BytesIO()
    book.save(data)
    return data.getvalue()
