"""Local review interface and persistence."""
import json
from contextlib import closing
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
import sqlite3
from threading import Lock
from urllib.parse import urlencode

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, url_for
from pdfplumber.utils.exceptions import PdfminerException

from .agente_llm import PRESET_QUESTIONS, ModelUnavailable, answer_with_model
from .consulta import DEFAULT_DB, evaluate_questions
from .engine import (SAMPLE, extract, highlighted_excerpt, manual_price_cents, page_image, priced,
                    quality_summary, recover_source_locations, revision_changes, variation_key, workbook)


def create_app(database=None):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    app = Flask(__name__, template_folder=str(frontend / "templates"),
                static_folder=str(frontend / "static"), static_url_path="/static")
    app.jinja_env.globals["lot_questions"] = PRESET_QUESTIONS
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
    path = Path(database or DEFAULT_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    ocr_lock = Lock()

    @app.context_processor
    def agent_sample_availability():
        return {"has_sample": SAMPLE.is_file()}

    def connect():
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        return closing(db)

    def allocate_slug(db, identifier, table):
        existing = db.execute("SELECT slug FROM lot_links WHERE batch=?", (identifier,)).fetchone()
        if existing:
            return existing["slug"]
        base = f"tabela-{table}"
        slug = base
        suffix = 2
        while not db.execute("INSERT OR IGNORE INTO lot_links VALUES (?, ?)", (identifier, slug)).rowcount:
            slug = f"{base}-{suffix}"
            suffix += 1
        return slug

    with connect() as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS batches (
                id TEXT PRIMARY KEY, raw BLOB NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reviews (
                batch TEXT NOT NULL, item INTEGER NOT NULL, decision TEXT NOT NULL,
                note TEXT NOT NULL, author TEXT NOT NULL, at TEXT NOT NULL, manual_price INTEGER
            );
            CREATE INDEX IF NOT EXISTS reviews_by_batch ON reviews(batch, item);
            CREATE TABLE IF NOT EXISTS lot_links (batch TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE);
        """)
        db.execute("BEGIN IMMEDIATE")
        if "manual_price" not in {column["name"] for column in db.execute("PRAGMA table_info(reviews)")}:
            db.execute("ALTER TABLE reviews ADD COLUMN manual_price INTEGER")
        existing = db.execute("""
            SELECT b.id, b.payload FROM batches b LEFT JOIN lot_links l ON l.batch=b.id
            WHERE l.slug IS NULL ORDER BY b.created, b.rowid
        """).fetchall()
        for record in existing:
            batch = json.loads(record["payload"])
            if "table" in batch:
                allocate_slug(db, record["id"], batch["table"])

    def review_link(record):
        return url_for("review_page", identifier=record["slug"] or record["id"])

    def load_batch(identifier):
        with connect() as db:
            row = db.execute("""
                SELECT b.*, l.slug FROM batches b LEFT JOIN lot_links l ON l.batch=b.id WHERE b.id=?
            """, (identifier,)).fetchone()
            if row is None:
                abort(404, "Importação não encontrada.")
            decisions = [dict(event) for event in db.execute(
                "SELECT item, decision, note, author, at, manual_price FROM reviews WHERE batch=? ORDER BY rowid",
                (identifier,),
            )]
            review = {event["item"]: {key: value for key, value in event.items() if key != "item"}
                      for event in decisions}
        batch = json.loads(row["payload"])
        batch["imported_at"] = row["created"]
        batch["review_url"] = review_link(row)
        return batch, row["raw"], review, decisions

    def requested_date():
        raw = request.args.get("data")
        try:
            return date.fromisoformat(raw) if raw else None
        except ValueError:
            abort(400, "Data inválida.")

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def explain(error):
        message = "O arquivo deve ter até 20 MB." if error.code == 413 else error.description
        if error.code == 404 and not request.path.startswith("/api/"):
            return render_template("index.html", view="error", message=message), 404
        return jsonify(error=message), error.code

    @app.get("/")
    def index():
        return render_template("index.html", view="home")

    @app.get("/importacoes")
    def imports_page():
        return render_template("index.html", view="history")

    @app.get("/importacoes/alteracoes")
    def audit_page():
        return render_template("index.html", view="audit")

    @app.get("/importacoes/nova")
    def new_import_page():
        return render_template("index.html", view="upload")

    @app.get("/lotes/<identifier>/revisao")
    def review_page(identifier):
        with connect() as db:
            record = db.execute("""
                SELECT b.id, b.payload, l.slug FROM batches b LEFT JOIN lot_links l ON l.batch=b.id
                WHERE l.slug=? OR b.id=?
            """, (identifier, identifier)).fetchone()
        if record is None:
            abort(404, "Importação não encontrada.")
        if record["slug"] and record["slug"] != identifier:
            query = urlencode(list(request.args.items(multi=True)))
            return redirect(review_link(record) + ("?" + query if query else ""))
        batch = json.loads(record["payload"])
        return render_template("index.html", view="review", lot_id=record["id"],
                               lot_slug=identifier, table=batch["table"])

    @app.get("/healthz")
    def health():
        with connect() as db:
            db.execute("SELECT 1 FROM batches LIMIT 1").fetchone()
        return jsonify(status="ok")

    @app.get("/api/lotes")
    def history():
        with connect() as db:
            records = db.execute("""
                SELECT b.id, b.payload, b.created, l.slug FROM batches b LEFT JOIN lot_links l ON l.batch=b.id
                ORDER BY b.created DESC, b.rowid DESC
            """).fetchall()
            latest_reviews = db.execute("""
                SELECT r.* FROM reviews r
                JOIN (SELECT MAX(rowid) AS id FROM reviews GROUP BY batch, item) latest
                ON r.rowid = latest.id
            """).fetchall()
        reviews = {}
        for review in latest_reviews:
            reviews.setdefault(review["batch"], {})[review["item"]] = dict(review)
        result = []
        for record in records:
            batch = json.loads(record["payload"])
            items = priced(batch, reviews=reviews.get(record["id"]))
            pending_items = [item for item in items if item["pending"]]
            missing_items = [item for item in items if item["price"] is None]
            pending, missing_prices = len(pending_items), len(missing_items)
            review_queue = pending_items + [item for item in missing_items if not item["pending"]]
            incomplete = bool(batch["issues"]) or not items
            if incomplete:
                status = "incomplete"
            elif pending:
                status = "pending"
            elif missing_prices:
                status = "missing"
            else:
                status = "complete"
            result.append(dict(id=record["id"], supplier=batch["supplier"], table=batch["table"],
                               filename=batch["filename"], created=record["created"],
                               review_url=review_link(record),
                               start=batch["start"], total=len(items),
                               pending=pending, missing_prices=missing_prices, status=status,
                               review_queue=[dict(id=item["id"], code=item["code"], product=item["product"],
                                                  variation=item["variation"], pending=item["pending"],
                                                  reason=(item["alert"] or "Conferência pendente") if item["pending"]
                                                  else item["commercial"])
                                             for item in review_queue[:3]],
                               reviewed=sum(not item["pending"] and item["review"].get("decision") == "Conferido"
                                            for item in items),
                               incomplete=incomplete))
        return jsonify(result)

    @app.get("/api/alteracoes")
    def all_changes():
        with connect() as db:
            db.execute("BEGIN")
            records = db.execute("""
                SELECT b.id, b.payload, b.created, l.slug FROM batches b LEFT JOIN lot_links l ON l.batch=b.id
                WHERE EXISTS (SELECT 1 FROM reviews r WHERE r.batch = b.id)
                ORDER BY b.created DESC, b.rowid DESC
            """).fetchall()
            history_by_lot = {}
            for event in db.execute("SELECT * FROM reviews ORDER BY rowid"):
                history_by_lot.setdefault(event["batch"], []).append(dict(event))
        result = []
        for record in records:
            batch = json.loads(record["payload"])
            changes = revision_changes(batch, history_by_lot.get(record["id"], []))
            if changes:
                result.append(dict(sha256=record["id"], table=batch["table"], supplier=batch["supplier"],
                                   start=batch["start"], filename=batch["filename"],
                                   imported_at=record["created"], review_url=review_link(record), changes=changes))
        return jsonify(result)

    @app.post("/api/lotes")
    def upload():
        file = request.files.get("pdf")
        if file and file.filename:
            raw, filename = file.read(), file.filename.replace("\\", "/").rsplit("/", 1)[-1]
        elif request.form.get("example") == "1" and SAMPLE.exists():
            raw, filename = SAMPLE.read_bytes(), SAMPLE.name
        else:
            abort(400, "Selecione um arquivo PDF.")
        if not raw.startswith(b"%PDF-"):
            abort(400, "O arquivo selecionado não é um PDF válido.")
        try:
            with ocr_lock:
                batch = extract(raw)
        except (ValueError, PdfminerException) as error:
            abort(400, str(error) if isinstance(error, ValueError) else "PDF ilegível ou protegido.")
        batch["filename"] = filename
        with connect() as db, db:
            db.execute("INSERT OR IGNORE INTO batches VALUES (?, ?, ?, ?)",
                       (batch["sha256"], raw, json.dumps(batch, ensure_ascii=False),
                        datetime.now(timezone.utc).isoformat(timespec="seconds")))
            slug = allocate_slug(db, batch["sha256"], batch["table"])
        return jsonify(id=batch["sha256"], review_url=url_for("review_page", identifier=slug)), 201

    @app.get("/api/lotes/<identifier>")
    def detail(identifier):
        batch, _, review, decisions = load_batch(identifier)
        rows = priced(batch, requested_date(), review)
        return jsonify(dict(batch, items=rows, quality=quality_summary(batch, rows, decisions),
                            changes=revision_changes(batch, decisions)))

    @app.post("/api/lotes/<identifier>/perguntar")
    def ask_table(identifier):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Informe a pergunta em formato JSON.")
        question = data.get("pergunta")
        try:
            result = answer_with_model(path, identifier, question, data.get("data"),
                                       data.get("contexto"), data.get("historico"))
        except LookupError as error:
            abort(404, str(error))
        except ValueError as error:
            abort(400, str(error))
        except ModelUnavailable as error:
            return jsonify(error=str(error)), 503
        return jsonify(result)

    @app.post("/api/lotes/<identifier>/avaliar")
    def evaluate_table(identifier):
        batch, _, _, _ = load_batch(identifier)
        try:
            return jsonify(evaluate_questions(batch))
        except ValueError as error:
            abort(400, str(error))

    @app.delete("/api/lotes/<identifier>")
    def delete_batch(identifier):
        with connect() as db, db:
            deleted = db.execute("DELETE FROM batches WHERE id=?", (identifier,))
            if not deleted.rowcount:
                abort(404, "Importação não encontrada.")
            db.execute("DELETE FROM reviews WHERE batch=?", (identifier,))
        return jsonify(deleted=True)

    @app.post("/api/lotes/<identifier>/revisao/<int:item_id>")
    def save_review(identifier, item_id):
        batch, _, reviews, _ = load_batch(identifier)
        item = next((item for item in priced(batch, reviews=reviews) if item["id"] == item_id), None)
        if item is None:
            abort(404, "Variação não encontrada.")
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Informe a decisão de revisão.")
        decision, note, author = (data.get(key) for key in ("decision", "note", "author"))
        if (decision not in ("Conferido", "Pendente") or not isinstance(note, str)
                or not isinstance(author, str) or not author.strip()
                or len(author) > 80 or len(note) > 1000 or not note.strip()):
            abort(400, "Informe o responsável e a observação para registrar a decisão.")
        has_manual = "manual_price" in data
        manual = data.get("manual_price")
        if has_manual and not item["editable_price"]:
            abort(400, "Marque a variação como pendente antes de editar um preço já extraído sem alertas.")
        if manual is not None:
            try:
                manual = manual_price_cents(manual)
            except ValueError as error:
                abort(400, str(error))
            if manual == item["source_price"]:
                manual = None
        with connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM batches WHERE id=?", (identifier,)).fetchone() is None:
                abort(404, "Importação não encontrada.")
            if not has_manual:
                previous = db.execute(
                    "SELECT manual_price FROM reviews WHERE batch=? AND item=? ORDER BY rowid DESC LIMIT 1",
                    (identifier, item_id),
                ).fetchone()
                manual = previous["manual_price"] if previous else None
            db.execute("""INSERT INTO reviews (batch, item, decision, note, author, at, manual_price)
                          VALUES (?, ?, ?, ?, ?, ?, ?)""",
                       (identifier, item_id, decision, note.strip(), author.strip(),
                        datetime.now(timezone.utc).isoformat(timespec="seconds"), manual))
        return jsonify(saved=True)

    @app.get("/api/lotes/<identifier>/pdf")
    def original(identifier):
        batch, raw, _, _ = load_batch(identifier)
        return send_file(BytesIO(raw), mimetype="application/pdf", download_name=batch["filename"])

    @app.get("/api/lotes/<identifier>/pagina/<int:number>")
    def evidence(identifier, number):
        batch, raw, _, _ = load_batch(identifier)
        if not 1 <= number <= len(batch["pages"]):
            abort(404, "Página não encontrada.")
        image = BytesIO()
        page_image(raw, number).save(image, format="PNG")
        image.seek(0)
        return send_file(image, mimetype="image/png", max_age=300)

    @app.get("/api/lotes/<identifier>/recorte/<int:item_id>/<kind>")
    def source_excerpt(identifier, item_id, kind):
        batch, raw, _, _ = load_batch(identifier)
        item = next((row for row in batch["items"] if row["id"] == item_id), None)
        if not item or kind not in ("original", "regra"):
            abort(404, "Trecho não localizado.")
        if kind == "regra" and "rule_page" not in item:
            abort(404, "Trecho não localizado.")
        key = "source_bounds" if kind == "original" else "rule_bounds"
        location = item.get(key)
        if location is None:
            try:
                with ocr_lock:
                    location = recover_source_locations(raw).get(variation_key(item), {}).get(key)
            except (ValueError, PdfminerException):
                pass
        if location is None:
            abort(404, "Trecho não localizado.")
        number = item["page"] if kind == "original" else item["rule_page"]
        image = BytesIO()
        highlighted_excerpt(raw, number, location).save(image, format="PNG")
        image.seek(0)
        return send_file(image, mimetype="image/png", max_age=300)

    @app.get("/api/lotes/<identifier>/excel")
    def excel(identifier):
        batch, _, review, decisions = load_batch(identifier)
        return send_file(BytesIO(workbook(batch, requested_date(), review, decisions)),
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                         as_attachment=True, download_name=f"tabela-{batch['table']}-previa.xlsx")

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=8000, threaded=True)
