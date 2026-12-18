# Novo Ambiente | Central de Preços

Protótipo do case de Analista de IA e Automação de Processos. Importa a Tabela 27 em PDF, recupera produtos, variações e preços, direciona exceções à conferência humana e exporta um Excel rastreável.

## Demonstração em vídeo

[Assistir ou baixar o MP4 narrado em português (1 min 25 s)](docs/demo/demonstracao.mp4)

![Demonstração da importação e da conferência de uma pendência na Tabela 27](docs/demo/fluxo.gif)

O vídeo percorre a importação do PDF, a fila de conferência, a errata, o Agente IA e a exportação da prévia do Excel. A gravação usa o PDF fictício do case e um banco temporário.

<details>
<summary>Ver imagens do aplicativo</summary>

| Página inicial e fila de conferência | Revisão com evidência do PDF |
|---|---|
| ![Página inicial com a fila de conferência do último lote](docs/demo/01-pagina-inicial.png) | ![Variação do Sofá Jatobá sinalizada, com o trecho da página 2](docs/demo/02-conferencia.png) |
| **Dashboard do lote** | **Agente IA com referência à fonte** |
| ![Dashboard com indicadores da Tabela 27](docs/demo/03-dashboard.png) | ![Agente IA respondendo sobre o frete e apontando para o PDF](docs/demo/04-agente.png) |

</details>

## Iniciar com Docker

Use Docker Desktop com Compose v2 e GNU Make. Na raiz do projeto, coloque o PDF recebido em `entrada/Case_IA_Tabela_de_Precos_Exemplo.pdf` e execute o comando abaixo.

```bash
make up
```

Abra o endereço que `make up` exibe ao final. Por padrão, é [http://127.0.0.1:8000](http://127.0.0.1:8000/). **Usar PDF do case** importa o arquivo de exemplo quando ele estiver na pasta `entrada/`. Para enviar um arquivo manualmente, abra **Importações** e selecione **Nova importação**.

O chat é opcional. Para habilitá-lo, copie [.env.example](.env.example) para `.env` e preencha `OPENROUTER_API_KEY` com a sua chave. O modelo padrão é o GLM 5.3 gratuito pelo OpenRouter. O app usa a internet para as perguntas do agente e envia os trechos necessários do lote selecionado. O arquivo `.env` é ignorado pelo Git. Os PDFs de entrada são montados em modo somente leitura.

| Comando | Ação |
|---|---|
| `make up` ou `make init` | Constrói a imagem, inicia o app e aguarda a verificação de saúde |
| `make status` | Mostra o estado do contêiner |
| `make logs` | Acompanha os logs do app |
| `make test` | Roda os testes com o PDF em `entrada/` |
| `make eval` | Valida recuperação, fontes, tratamento do OpenRouter e MCP |
| `make down` | Encerra o app e preserva os lotes e as revisões no volume SQLite |

Sem GNU Make, use `docker compose up --build --detach --wait --remove-orphans` e `docker compose down`. Para usar outra porta, ajuste `PORT` no `.env`.

## Demonstrar o fluxo

1. Clique em **Usar PDF do case**. O protótipo importa as **104 variações**, incluindo **7 recuperadas por OCR** na página 5.
2. Na página inicial, a **Fila de conferência** mostra até três exceções do último lote, com prioridade para pendências. Cada ação abre a variação correspondente, e **Ver todas** reúne as pendências e os itens sem preço em uma única lista. Abra **JAT-02 · Grade 2**. O aplicativo sinaliza o preço de **R$ 1.389,00** abaixo da Grade 1 e mostra a fonte na página 2. O analista registra a pendência ou confirma um valor com responsável e observação.
3. Pesquise **CAM-01 · Couro** e compare o preço impresso de **R$ 7.490,00** com o corrigido para **R$ 7.940,00** pela errata na página 4.
4. Abra **Alterações** para conferir o antes e o depois. Exporte o Excel com as abas **Preços**, **Revisão**, **Controle** e **Alterações**. O botão sinaliza a exportação como prévia quando há pendências ou problemas de extração. Ao concluir o lote, a fila da página inicial também oferece **Exportar Excel**.
5. No **Agente IA**, selecione uma pergunta, como **Variações** ou **Frete**. O RAG busca somente no lote selecionado e a resposta traz acesso à fonte. Se o provedor estiver indisponível, as perguntas do menu podem ser respondidas com os dados recuperados do lote.

## Executar com Python no Windows

Execute os comandos na raiz do projeto com Python 3.12.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m backend.app
```

Para habilitar o agente na execução direta, defina `OPENROUTER_API_KEY` no ambiente do processo. O SQLite fica em `data/lotes.sqlite` por padrão. `CASE_DB_PATH` e `CASE_SAMPLE_PDF` permitem configurar caminhos alternativos.

### Gerar o Excel de referência e rodar os testes

```powershell
.\.venv\Scripts\python.exe -m backend.cli --pdf entrada/Case_IA_Tabela_de_Precos_Exemplo.pdf --data 2027-01-04 --saida entrega/precos.xlsx
.\.venv\Scripts\python.exe -m pytest -q
```

A linha de comando gera a planilha diretamente do PDF. Para exportar valores revisados e o histórico das decisões, use a exportação do lote na interface.

### Usar o MCP

Configure o cliente para executar o comando abaixo com transporte por entrada e saída padrão.

```text
docker compose exec -T app python -m backend.mcp_server
```

As ferramentas **listar_lotes** e **consultar_variacoes** são de leitura. Os links retornados são relativos à origem da aplicação. O MCP e os testes automatizados funcionam sem chamadas reais ao OpenRouter.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| [backend/](backend/) | Flask, extração, OCR, regras, persistência, RAG, CLI e MCP |
| [frontend/](frontend/) | Templates HTML, JavaScript, CSS, fontes e imagens da interface |
| [tests/](tests/) | Testes do fluxo e gabarito de preços impressos |
| [entrada/](entrada/) | PDF original do case, fornecido localmente |
| [docs/](docs/) | Discovery, arquitetura e sequência UML |
| [scripts/](scripts/) | Gerador da apresentação |
| [entrega/](entrega/) | Planilha, apresentação e resumo das ferramentas |

## Documentação e entrega

- [Discovery e indicadores](docs/discovery.md)
- [Arquitetura, escopo e verificação](docs/arquitetura.md)
- [Diagrama UML de sequência](docs/sequencia.md)
- [Resumo das ferramentas](entrega/ferramentas.md)

A apresentação e a planilha são artefatos locais. Para reconstruir `entrega/case.pdf`, instale `reportlab` e rode `python scripts/gerar_apresentacao.py`. Use o link do repositório como referência ao código no formulário do case.
