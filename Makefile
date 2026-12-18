.DEFAULT_GOAL := help
.PHONY: help init up down logs status build test eval modelo

help:
	@echo "make init    Constroi e inicia o aplicativo"
	@echo "make up      Inicia ou atualiza o aplicativo"
	@echo "make build   Constroi a imagem Docker"
	@echo "make status  Mostra o estado do container"
	@echo "make logs    Acompanha os logs"
	@echo "make test    Testa com o PDF do case em entrada/"
	@echo "make eval    Valida consultas, evidencias e MCP com o PDF do case"
	@echo "make modelo  Prepara o modelo local do agente"
	@echo "make down    Encerra o aplicativo e preserva o volume"

init: up

up:
	docker compose up --build --detach --wait
	docker compose exec -T app python agente_llm.py

modelo:
	docker compose exec -T app python agente_llm.py

build:
	docker compose build

down:
	docker compose down

logs:
	docker compose logs --follow app

status:
	docker compose ps

test:
	docker compose run --build --rm app python -m pytest -q -p no:cacheprovider

eval:
	docker compose run --build --rm app python -m pytest -q -p no:cacheprovider -k consulta_eval
