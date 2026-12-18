FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CASE_SAMPLE_PDF=/entrada/Case_IA_Tabela_de_Precos_Exemplo.pdf

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app \
    && install -d -o app -g app /app/data /entrada

WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app.py agente_llm.py consulta.py engine.py main.py mcp_server.py test_case.py ./
COPY static/ static/
COPY templates/ templates/
COPY tests/ tests/

USER app
EXPOSE 8000
CMD ["waitress-serve", "--listen=0.0.0.0:8000", "--call", "app:create_app"]
