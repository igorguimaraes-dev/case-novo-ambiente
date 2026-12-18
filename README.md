# Novo Ambiente | Conferência de tabelas de preço

Protótipo local que lê o PDF do case, aplica condições comerciais explícitas e gera um Excel rastreável. A interface permite consultar a fonte e registrar a decisão do analista.

## Iniciar com Docker e Make

Você precisa de Docker com Compose v2, GNU Make e acesso ao repositório no GitHub. No Windows, abra o Docker Desktop no modo de contêineres Linux.

```bash
git clone https://github.com/igorguimaraes-dev/case-novo-ambiente.git
cd case-novo-ambiente
make init
```

Abra <http://127.0.0.1:8000> e use **Nova importação** para selecionar o PDF do case. Para habilitar **Usar PDF do case** e executar os testes, coloque o arquivo original em `entrada/Case_IA_Tabela_de_Precos_Exemplo.pdf`. Se a interface já estiver aberta, recarregue a página. O Compose monta `entrada/` em modo somente leitura. Os arquivos ali ficam fora do Git e da imagem.

| Comando | Ação |
|---|---|
| `make init` ou `make up` | Constrói a imagem, inicia o serviço e aguarda a verificação de saúde |
| `make status` | Mostra o estado do contêiner |
| `make logs` | Acompanha os logs do aplicativo |
| `make test` | Executa os testes com o PDF original em `entrada/` |
| `make down` | Encerra o serviço e preserva o volume SQLite |

Sem GNU Make, inicie com `docker compose up --build --detach --wait` e prepare o modelo com `docker compose exec -T app python agente_llm.py`. Encerre com `docker compose down`. Se a porta 8000 estiver ocupada, no PowerShell, use `$env:PORT = '8001'` antes de executar `make init` e abra <http://127.0.0.1:8001>.

O Compose disponibiliza a interface apenas no computador local. O volume nomeado `lotes` guarda as importações e revisões entre reinicializações.

## Executar diretamente no Windows

Com Python 3.12, execute na pasta do projeto.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Abra <http://127.0.0.1:8000> e selecione **Nova importação** para enviar o PDF recebido no case. Na execução direta, salve o arquivo original na raiz do projeto para usar o botão de exemplo e executar os testes. Mantenha o servidor aberto durante a demonstração.

## Roteiro de demonstração

As telas têm endereços próprios. `/` abre a central, `/importacoes` abre o histórico e `/importacoes/nova` abre o envio de PDF. A revisão usa um endereço como `/lotes/tabela-27/revisao`, com sufixo para outras importações com o mesmo número. Os links antigos continuam funcionando. O endereço preserva o item selecionado, o filtro e a data quando definidos e pode ser aberto em outro navegador que acesse a mesma instância.

1. Na central de importações, clique em **Continuar revisão** para abrir o último lote. A primeira pendência, quando houver, aparece no painel lateral. Consulte a página 2 do PDF do case e registre a decisão sobre a Grade 2 do Sofá Jatobá.
2. Pesquise **CAM-01** e abra **Couro**. Compare os dois recortes destacados no PDF, um da tabela original na página 2 e outro da errata na página 4. Use **Abrir PDF** para consultar a página completa.
3. Pesquise **ALE-65** e altere a data do pedido de 31/01/2027 para 01/02/2027 para ver o fim da promoção.
4. Exporte a prévia em Excel. Volte a **Importações** para reabrir o lote e consultar as decisões registradas.

O aplicativo guarda as revisões em SQLite. Se a variação estiver sem preço, tiver um alerta ou estiver pendente, edite **Preço aplicável (R$)**, indique o responsável e explique a origem na observação. A opção **Marcar conferido** aplica o preço ao lote e à planilha. **Registrar pendência** guarda o valor informado na revisão para conferência. Se limpar o campo e salvar, o preço volta ao valor extraído ou fica em branco quando o PDF veio sem preço. A evidência original permanece na aba **Revisão**. Reimportar o mesmo conteúdo reutiliza o lote identificado pelo hash.

## Gerar a planilha pela linha de comando

```powershell
.\.venv\Scripts\python.exe main.py --pdf Case_IA_Tabela_de_Precos_Exemplo.pdf --data 2027-01-04 --saida entrega/precos.xlsx
.\.venv\Scripts\python.exe -m pytest -q
```

A aba **Preços** contém produto, variação, preço aplicável e situação de revisão. **Revisão** guarda evidências e decisões. **Controle** informa a data usada, os métodos por página e as condições comerciais. O valor suspeito permanece acompanhado de pendência. A decisão de conferência fica registrada, sem sobrescrever o preço de origem.

O painel **Qualidade do lote** e a aba **Controle** do Excel mostram páginas lidas, variações extraídas, variações recuperadas por OCR e pendências resolvidas. Uma pendência resolvida é um item anteriormente sinalizado ou marcado como pendente cuja decisão atual é **Conferido**. Os indicadores são calculados a partir da Tabela 27 e das revisões registradas.

O link **Dashboard**, no cabeçalho da revisão, mostra soma, média, menor e maior preço aplicável na data selecionada. As barras verticais comparam os oito produtos com maior soma de preços ou maior quantidade de variações, conforme o modo escolhido. A tabela abaixo mostra os totais de todos os produtos. A soma considera uma vez o preço aplicável de cada variação, sem quantidade de compra. No gráfico de pizza, uma variação pendente aparece apenas em **Para revisar**, ainda que esteja sem preço.

Na tela de revisão, **Alterações** mostra cada edição salva no lote, com o responsável, o horário e os campos antes e depois. Pelo histórico de importações, acesse **Histórico de alterações** para consultar todos os lotes que têm registros. As duas telas agrupam os registros por tabela e, dentro dela, por produto. Os grupos começam fechados. A planilha exportada inclui a aba **Alterações** com os registros do lote selecionado. O histórico de preço usa a vigência inicial da tabela como referência, preservando a comparação ao mudar a data do pedido.

## Consulta com evidências, MCP e avaliações

Na página inicial, clique em **Agente IA** para conversar sobre o último lote importado ou selecionar outro lote disponível. Cada lote tem sua própria conversa enquanto a página estiver aberta. O agente usa as três trocas mais recentes para interpretar perguntas de continuação e consulta como fonte os dados do lote selecionado. Para consultar outra tabela, selecione a importação correspondente. A seção **Avaliação da consulta** roda os casos de recuperação de dados da Tabela 27. No **Dashboard**, o chat consulta o lote aberto. Para perguntas sobre preço, o nome do produto, o código ou a variação ajudam a identificar o item. Depois de uma consulta que identifique uma única variação, é possível continuar com **E em 01/02/2027?**. Datas na pergunta têm precedência sobre a data selecionada.

O chat usa RAG com **LangChain**. A busca trabalha com os trechos do PDF e os dados extraídos que estão no SQLite para o lote selecionado. Ela prioriza códigos, nomes e acabamentos e recupera condições comerciais quando solicitadas. O aplicativo calcula preços e totais com as revisões salvas e passa os dados relevantes, a pergunta e o contexto da conversa para o **Qwen3 1.7B** no **Ollama** local. As referências incluem links para o PDF. A soma dos preços considera uma vez o valor aplicável de cada variação com preço na data consultada. [Retriever do LangChain](https://reference.langchain.com/python/langchain-core/retrievers/BaseRetriever) · [API de chat do Ollama](https://docs.ollama.com/api/chat)

`make init` prepara o modelo no volume `modelos`. A primeira execução precisa de conexão para baixar a imagem e o modelo de cerca de 1,4 GB. Depois do download, a conversa funciona localmente, sem chave ou cobrança por chamada. O aplicativo usa `CASE_ANSWER_MODEL` para escolher o modelo e `CASE_OLLAMA_URL` para localizar o Ollama. No Docker, o serviço fica na rede interna do projeto. Na execução direta, inicie o Ollama localmente e baixe o modelo com `ollama pull qwen3:1.7b`. [Qwen3 1.7B no catálogo do Ollama](https://ollama.com/library/qwen3:1.7b)

### Cliente MCP

Com o app rodando, configure seu cliente para iniciar este comando na raiz do projeto e usar o transporte por entrada e saída padrão.

```text
docker compose exec -T app python mcp_server.py
```

As ferramentas de leitura são `listar_lotes`, para obter o identificador, e `consultar_variacoes`, que recebe `lote_id`, `pergunta` e uma `data` opcional no formato AAAA-MM-DD. Os links dos resultados são relativos à origem do aplicativo, normalmente `http://127.0.0.1:8000`. [Documentação do MCP Python SDK](https://py.sdk.modelcontextprotocol.io/v1/)

### Evals

**Executar avaliação**, no painel inicial do agente, roda seis verificações de recuperação sobre os dados originais da Tabela 27. Suas revisões ficam preservadas. No terminal, `make eval` inclui também testes de integração MCP e do contrato com o modelo, com o PDF original em `entrada/` e um banco temporário. O chat usa o modelo local para a redação das respostas.

## Implementação e escopo

`engine.py` extrai texto posicionado com pdfplumber e usa PDFium e RapidOCR para as tabelas digitalizadas. Aplica erratas e datas com regras em Python. Os cálculos usam centavos inteiros após conversão decimal. OpenPyXL escreve o arquivo final. `app.py` serve a interface HTML, CSS e JavaScript e persiste lotes e decisões no SQLite. A execução funciona localmente com dependências instaladas.

O extrator cobre os layouts observados no PDF fornecido. Páginas não reconhecidas, OCR vazio ou erratas incompatíveis deixam o lote incompleto. O preço é unitário em reais sem IPI, descontos e frete. A regra COM aparece nas condições gerais, sem criar variantes adicionais. O fluxo de revisão registra uma decisão por ocorrência e mantém o histórico no banco local. A liberação em ERP fica fora do protótipo.

- [Mockup aprovado](docs/escopo-front-v2.png)
- [Planejamento](docs/superpowers/plans/2026-12-17-case-novo-ambiente.md)
- [Requisitos e arquitetura](docs/superpowers/plans/requisitos-e-arquitetura.md)
- [Resumo das ferramentas](entrega/ferramentas.md)

A interface usa como referência a [loja oficial da Novo Ambiente](https://www.novoambiente.com/). O logotipo vem do cabeçalho oficial, e a foto da Linha Nave vem do Journal Novo Ambiente, com crédito na tela inicial. As fontes Lato e Tajawal e suas licenças estão em `static/fonts/`.

A planilha e a apresentação são arquivos de entrega separados. Para reconstruir a apresentação localmente, instale `reportlab` e rode `python entrega/gerar_apresentacao.py`.
