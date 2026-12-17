"""Local review interface and persistence."""
import json
from contextlib import closing
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
import sqlite3
from threading import Lock

from flask import Flask, abort, jsonify, render_template, request, send_file
from pdfplumber.utils.exceptions import PdfminerException

from engine import SAMPLE, extract, page_image, priced, workbook


def create_app(database=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
    path = Path(database or (Path(__file__).parent / "data" / "lotes.sqlite"))
    path.parent.mkdir(parents=True, exist_ok=True)
    ocr_lock = Lock()

    def connect():
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        return closing(db)

    with connect() as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS batches (
                id TEXT PRIMARY KEY, raw BLOB NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reviews (
                batch TEXT NOT NULL, item INTEGER NOT NULL, decision TEXT NOT NULL,
                note TEXT NOT NULL, author TEXT NOT NULL, at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS reviews_by_batch ON reviews(batch, item);
        """)

    def load_batch(identifier):
        with connect() as db:
            row = db.execute("SELECT * FROM batches WHERE id=?", (identifier,)).fetchone()
            if row is None:
                abort(404, "Importação não encontrada.")
            decisions = db.execute(
                "SELECT * FROM reviews WHERE batch=? ORDER BY rowid", (identifier,)
            )
            review = {r["item"]: {k: r[k] for k in ("decision", "note", "author", "at")}
                      for r in decisions}
        return json.loads(row["payload"]), row["raw"], review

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
        return jsonify(error=message), error.code

    @app.get("/")
    def index():
        return render_template("index.html", has_sample=SAMPLE.is_file())

    @app.get("/healthz")
    def health():
        with connect() as db:
            db.execute("SELECT 1 FROM batches LIMIT 1").fetchone()
        return jsonify(status="ok")

    @app.get("/api/lotes")
    def history():
        with connect() as db:
            records = db.execute("SELECT id, payload, created FROM batches ORDER BY created DESC").fetchall()
        result = []
        for record in records:
            batch = json.loads(record["payload"])
            result.append(dict(id=record["id"], supplier=batch["supplier"], table=batch["table"],
                               filename=batch["filename"], created=record["created"]))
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
        return jsonify(id=batch["sha256"]), 201

    @app.get("/api/lotes/<identifier>")
    def detail(identifier):
        batch, _, review = load_batch(identifier)
        return jsonify(dict(batch, items=priced(batch, requested_date(), review)))

    @app.post("/api/lotes/<identifier>/revisao/<int:item_id>")
    def save_review(identifier, item_id):
        batch, _, _ = load_batch(identifier)
        if not any(item["id"] == item_id for item in batch["items"]):
            abort(404, "Variação não encontrada.")
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Informe a decisão de revisão.")
        decision, note, author = (data.get(key) for key in ("decision", "note", "author"))
        if (decision not in ("Conferido", "Pendente") or not isinstance(note, str)
                or not isinstance(author, str) or not author.strip()
                or len(author) > 80 or len(note) > 1000 or not note.strip()):
            abort(400, "Informe o responsável e a observação para registrar a decisão.")
        with connect() as db, db:
            db.execute("INSERT INTO reviews VALUES (?, ?, ?, ?, ?, ?)",
                       (identifier, item_id, decision, note.strip(), author.strip(),
                        datetime.now(timezone.utc).isoformat(timespec="seconds")))
        return jsonify(saved=True)

    @app.get("/api/lotes/<identifier>/pdf")
    def original(identifier):
        batch, raw, _ = load_batch(identifier)
        return send_file(BytesIO(raw), mimetype="application/pdf", download_name=batch["filename"])

    @app.get("/api/lotes/<identifier>/pagina/<int:number>")
    def evidence(identifier, number):
        batch, raw, _ = load_batch(identifier)
        if not 1 <= number <= len(batch["pages"]):
            abort(404, "Página não encontrada.")
        image = BytesIO()
        page_image(raw, number).save(image, format="PNG")
        image.seek(0)
        return send_file(image, mimetype="image/png", max_age=300)

    @app.get("/api/lotes/<identifier>/excel")
    def excel(identifier):
        batch, _, review = load_batch(identifier)
        return send_file(BytesIO(workbook(batch, requested_date(), review)),
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                         as_attachment=True, download_name=f"tabela-{batch['table']}-previa.xlsx")

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=8000, threaded=True)
