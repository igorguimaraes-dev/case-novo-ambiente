# Novo Ambiente | Plano de execução do case de IA e automação

**Para aprovação de Igor · 17/12/2026 · Somente planejamento**

**Anexo para decisão** — [Requisitos, regras de negócio e arquitetura de software](requisitos-e-arquitetura.md)

**Objetivo** — Transformar a tabela do fornecedor em uma planilha conferível e demonstrar ao gestor como reduzir digitação sem deixar passar um preço incorreto.

**Arquitetura proposta** — Ler texto e posições quando disponíveis. Usar reconhecimento óptico de caracteres (OCR) nas páginas digitalizadas, aplicar regras comerciais explícitas e encaminhar dúvidas a uma pessoa antes de liberar o lote.

**Tecnologias propostas** — Python 3.12, pdfplumber, pypdfium2, RapidOCR com ONNX Runtime local, Decimal, openpyxl e pytest. Apresentação em PowerPoint com cópia em PDF. Validar a instalação do OCR no primeiro dia.

**Referências** — E-mail “Case prático - Analista de IA e Automação de Processos | Novo Ambiente” e [PDF fornecido](../../../Case_IA_Tabela_de_Precos_Exemplo.pdf). Para execução assistida após aprovação, usar `superpowers:executing-plans` ou `superpowers:subagent-driven-development` e acompanhar as tarefas pelas caixas abaixo.

## 1. Compromissos da entrega

O prazo informado é de **até três dias a partir do recebimento do e-mail**. Se recebido em 17/12 às 11h22, adotar 20/12 às 11h22 como limite de planejamento e concluir até 19/12 às 18h, horário de Brasília. Confirmar a data de recebimento e eventual limite anterior no formulário.

| Pedido do recrutador | Evidência que vamos preparar | Critério de aceite |
|---|---|---|
| Como fazer o discovery | Slides 2 e 3 com entrevistas, fluxo atual e indicadores | Distinguir fatos, hipóteses e dados a coletar |
| Desenho da solução | Slide 4 com fluxo, responsáveis e tratamento de falhas | Mostrar onde a IA atua e quem autoriza o uso dos preços |
| Protótipo e planilha | Código reproduzível e `entrega/precos.xlsx` | Ler o PDF original inteiro e rastrear cada variação até a fonte |
| Material de apresentação | `entrega/case.pdf` e original editável `case.pptx` | Caber em 20 minutos, com demonstração e alternativa offline |
| Link do código ou fluxo | Repositório com README, dependências, testes e instruções | Acesso verificado com as permissões do avaliador |
| Resumo das ferramentas | `entrega/ferramentas.md` para colar no formulário | Identificar ferramentas efetivamente usadas, função, limites e uso de IA |

**Escopo recomendado** — Entregar um programa local executável por comando para os formatos observados. Reservar integração com ERP, caixa de entrada, painel web e suporte generalizado a novos fornecedores para um piloto posterior. Publicação e envio dependem de autorização específica.

## 2. O que o PDF exige

A Oficina Modelo Móveis apresenta a tabela fictícia nº 27, que substitui a nº 26 a partir de **04/01/2027**. O risco principal é associar um número legível ao produto, acabamento ou período errado.

| Página | Estrutura observada | Controle previsto |
|---|---|---|
| 1 | Condições, vigência, índice e grades | Extrair metadados e separar percentuais de preços |
| 2 | Nove códigos com cinco opções cada | 45 combinações, incluindo células sem valor numérico |
| 3 | Seis códigos e continuação do Sofá Ipê | 30 combinações, preservando o produto de IPE-03 e IPE-04 |
| 4 | Blocos em colunas, acabamentos, promoção e errata | 22 combinações, sendo 6 Basalto, 6 Sálvia, 3 Quartzo, 4 Alecrim e 3 Ardósia |
| 5 | Imagem com duas tabelas de lançamentos | 7 combinações, sendo 5 JUC-01 e 2 CAL-01 |

**Referência manual preliminar** — 104 combinações, com 100 valores numéricos impressos, dois traços e dois casos sob consulta. A promoção ocupa uma linha com dois campos de preço. A errata atualiza a mesma combinação. Validar essa contagem em uma segunda conferência independente. Usá-la apenas nos testes do exemplo, nunca para preencher a saída ou forçar o total.

### Cinco riscos prioritários para a revisão

1. **Preço suspeito.** JAT-02, Grade 2, traz R$ 1.389,00 entre R$ 12.950,00 e R$ 15.210,00. Preservar o valor, bloquear a liberação do item e pedir confirmação ao fornecedor. Nenhuma estimativa substitui o impresso.
2. **Correção fora da página.** CAM-01 em couro passa de R$ 7.490,00 para R$ 7.940,00 pela errata da página 4. Exibir o corrigido e registrar as duas evidências.
3. **Datas comerciais.** ALE-65 Freijó custa R$ 1.390,00 até 31/01/2027 e volta a R$ 1.650,00 em 01/02. QUA-45 Travertino custa R$ 2.350,00 e aceita pedidos até 31/03/2027 inclusive. Limitar a descontinuação a esse acabamento.
4. **Perda de contexto.** Vincular os módulos da página 3 ao Sofá Ipê. Na página 4, preservar madeira e revestimento da Cadeira Sálvia juntos. Impedir que a leitura misture colunas.
5. **Omissão silenciosa.** Detectar a página digitalizada pelo conteúdo e conferir as duas tabelas. Preservar “—” e “sob consulta” como estados distintos, com preço em branco. Confirmar o significado do traço no discovery.

## 3. Discovery proposto

**Fluxo conhecido pelo e-mail** — Chegam PDFs mensais com formatos diferentes e alguém confere e digita os preços. Os demais passos, sistemas e responsáveis precisam ser validados. Na entrevista, apresentar o roteiro como proposta de investigação.

| Quem ouvir | Pergunta que orienta a conversa | Evidência a solicitar |
|---|---|---|
| Pessoa que cadastra e confere | Pode mostrar a última atualização, inclusive o que precisou refazer? | Observar um lote comum e um com exceções, cronometrando cada etapa |
| Compras e relacionamento com fornecedores | Como identificam a versão válida e resolvem divergências? | Tabelas sucessivas, erratas e exemplos de confirmações |
| Comercial e responsável por preços | Qual preço entra no orçamento em cada data? Quem aprova exceções? | Regras de desconto, margem, impostos, COM e promoções |
| TI e responsável pelo cadastro | Qual chave identifica uma variação e como reverter um lote? | Modelo de importação, histórico, permissões e ambiente de testes |
| Gestor da operação | Qual erro tem maior impacto e qual prazo é aceitável? | Metas de prazo, volume e histórico de incidentes |

- [ ] Mapear recebimento, validação da versão, digitação, revisão, aprovação e publicação com responsáveis e tempos de espera. Confirmar a sequência com quem opera.
- [ ] Solicitar amostra de três ciclos mensais, se disponível, incluindo fornecedores de alto volume, formatos distintos, digitalizações e correções.
- [ ] Comparar processo manual e assistido nos mesmos documentos, com gabarito revisado por outra pessoa. Separar tempo de máquina, tempo humano e espera pelo fornecedor.

| Indicador | Como medir | Decisão apoiada |
|---|---|---|
| Volume e esforço | PDFs, páginas, variações e minutos ativos por fornecedor por mês | Escolher fornecedores para o piloto |
| Prazo total | Mediana e percentil 90 entre recebimento e aprovação | Identificar filas e atrasos |
| Cobertura | Combinações esperadas encontradas ÷ combinações do gabarito | Detectar omissões, inclusive opções sem preço |
| Exatidão | Combinações com chave, valor, estado e vigência corretos ÷ total esperado | Medir qualidade antes e depois da revisão |
| Exceções e retrabalho | Linhas sinalizadas ÷ extraídas e minutos gastos em correções | Dimensionar a conferência |
| Ganho mensal líquido | Horas humanas poupadas × custo por hora, descontando operação e manutenção | Decidir se vale ampliar |

Não apresentar economia ou acurácia como resultado antes da medição. Contar também linhas extras e duplicadas. Um documento fictício permite testar a lógica, mas não estimar desempenho em toda a carteira.

## 4. Solução e responsabilidades

```text
PDF → identificar arquivo, versão e vigência → classificar cada página
   ├─ texto disponível → extrair palavras, colunas e posições
   └─ imagem → renderizar → OCR local → conferir posição e leitura
                         ↓
   montar variações → aplicar erratas → validar → gerar Excel preliminar
                         ↓
   analista confere exceções e evidências → compras esclarece dúvidas
                         ↓
   responsável aprova lote → publicação controlada em etapa futura
```

**Papel da IA.** O OCR usa modelos de visão para reconhecer texto na imagem. Validar o benefício comparando o que a leitura textual recupera na página 5 com a leitura assistida. Para layouts inéditos, avaliar futuramente um modelo multimodal que proponha campos com evidência de origem. Medir ganho, custo e exposição de dados antes de adotá-lo.

**Papel das regras.** Identificar as tabelas por cabeçalhos, agrupar coordenadas por linha e coluna, normalizar moeda brasileira com precisão decimal e associar correções por código e opção. Sinalizar quedas entre grades como indício para revisão. Não codificar listas de preços nem substituir a extração por transcrição.

**Papel humano.** No exemplo, conferir todas as linhas contra o PDF. Em piloto, revisar todas as exceções e uma amostra das demais, dimensionada pelo risco. Registrar decisão, responsável, data, justificativa e valor anterior. Falha de OCR, layout desconhecido ou divergência de contagem deve marcar o lote como incompleto. Permitir diagnóstico e impedir liberação automática.

### Planilha proposta

- **Preços** — Uma linha por código e variação. Começar com Produto, Variação e Preço (R$). Acrescentar código, medidas, situação, início de vigência, fim aplicável, preço regular, fim da promoção e página. Usar filtros, cabeçalho congelado, datas e valores numéricos formatados.
- **Revisão** — Chave, motivo, trecho original, preço impresso, proposta, página de origem, decisão e responsável. Destacar pendências com texto e cor.
- **Controle** — Arquivo, hash, versão, data de referência, condições comerciais, método e totais por página. Explicar o significado de cada situação.

**Convenção proposta** — Usar a data inicial da tabela como referência da demonstração. Calcular o preço conforme a data do pedido informada. Manter preço unitário em reais sem IPI, frete ou desconto. Registrar COM como regra de Grade 1 acrescida de 8%, sem gerar combinações adicionais até confirmar aplicabilidade. Os 10% extras referem-se à quantidade de tecido.

## 5. Plano de execução após aprovação

| Período | Prioridade | Marco verificável |
|---|---|---|
| Dia 1 | Conferir formulário, criar gabarito, testar OCR e desenhar fluxo | Duas tabelas da página 5 recuperadas ou falhas identificadas cedo |
| Dia 2 | Extrair demais páginas, aplicar regras, gerar e conferir Excel | Execução completa e diferenças explicadas |
| Dia 3 | Revisão independente, material, ensaio, links e entrega autorizada | Pacote conferido antes do prazo interno |

Em cada etapa técnica, criar o teste primeiro, observar a falha esperada, implementar, repetir o teste e registrar a alteração em commit local se houver repositório. Manter o gabarito separado do programa.

### A. Preparar ambiente e referência

- [ ] Criar `README.md`, `requirements.txt` com versões testadas e `tests/referencia.csv` com chaves, valores, estados e páginas conferidos manualmente.
- [ ] Em `tests/test_leitura.py`, testar a identificação das quatro páginas de texto e da página em imagem. Executar `python -m pytest tests/test_leitura.py -v`.
- [ ] Implementar `ler_paginas(pdf: Path) -> list[Pagina]` em `src/leitura.py`. Definir em `src/modelos.py` as estruturas Pagina, Item e Lote com evidências de origem.
- [ ] Validar o OCR com JUC-01 em couro a R$ 7.350,00 e CAL-01 em Freijó e Travertino a R$ 3.780,00 e R$ 4.250,00. Se houver falhas, ajustar inclinação, recortar as regiões e repetir. Exigir revisão se a dúvida persistir.

### B. Reconstruir produtos e variações

- [ ] Em `tests/test_extracao.py`, testar os totais 45, 30, 22 e 7, a continuação de Ipê, os seis acabamentos combinados de SAL-01 e os quatro campos sem número.
- [ ] Implementar `extrair(paginas: list[Pagina]) -> Lote` em `src/extracao.py`. Manter texto bruto, coordenadas, condições e correções junto às evidências.
- [ ] Rodar `python -m pytest tests/test_extracao.py -v`. Comparar conjuntos de chaves com a referência e exigir ausência de faltas, extras e duplicatas.

### C. Aplicar regras e revisar

- [ ] Em `tests/test_regras.py`, cobrir JAT-02, CAM-01, ALE-65 em 31/01 e 01/02, QUA-45 em 31/03 e 01/04 e pedido anterior à vigência. Testar também errata sem correspondência e OCR vazio.
- [ ] Implementar `validar(lote: Lote, data_pedido: date) -> Lote` em `src/regras.py`. Preservar o original, registrar a regra aplicada e bloquear uso fora da validade.
- [ ] Rodar `python -m pytest tests/test_regras.py -v`. Confirmar que alertas permanecem visíveis mesmo quando o valor é numérico.

### D. Gerar e validar a entrega

- [ ] Em `tests/test_entrega.py`, testar geração e reabertura do XLSX, tipos das células, abas, contagens e equivalência dos registros em duas execuções iguais.
- [ ] Implementar `exportar(lote: Lote, destino: Path) -> None` em `src/excel.py` e a linha de comando em `main.py`.
- [ ] Em ambiente limpo, seguir os comandos previstos no README.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe main.py --pdf Case_IA_Tabela_de_Precos_Exemplo.pdf --data 2027-01-04 --saida entrega/precos.xlsx
```

- [ ] Exigir testes aprovados e nenhuma divergência inexplicada frente ao gabarito. Alterar um preço em uma amostra sintética e verificar que a saída acompanha o dado de entrada.
- [ ] Abrir o Excel, filtrar pendências e conferir visualmente as 104 combinações previstas. Documentar qualquer intervenção manual e reproduzi-la por registro de revisão separado.

## 6. Apresentação ao gestor

**Abertura sugerida** — “Na página 2, a Poltrona Cambará em couro custa R$ 7.490. Na página 4, o fornecedor corrige para R$ 7.940. Como garantir que os R$ 450 de diferença cheguem ao cadastro?”

| Minutos | Slide | O que mostrar |
|---|---|---|
| 0–2 | 1. O risco comercial | Recortes do preço e da errata |
| 2–4 | 2. Processo atual | Fatos do e-mail, fluxo a validar e pessoas a ouvir |
| 4–6 | 3. Como medir | Amostra, tempo humano, cobertura, erros e custo |
| 6–9 | 4. Solução | Fluxo com OCR, regras, revisão e aprovação |
| 9–14 | 5. Demonstração | Executar o comando, mostrar lançamentos, filtrar CAM-01 e contrastar com JAT-02 pendente |
| 14–16 | 6. Qualidade | Mostrar resultados medidos, testes de datas e limitações |
| 16–18 | 7. Próximo passo | Propor piloto em paralelo ao processo atual e critérios de expansão |
| 18–20 | Perguntas | Reservar dois minutos e ter o Excel pronto caso a execução falhe |

**Critério proposto para expansão** — Comparar o piloto com a linha de base. Exigir rastreabilidade, ausência de erro crítico liberado na amostra e redução comprovada de esforço. Definir com o gestor o prazo-alvo e o tamanho da amostra antes de iniciar.

## 7. Conferência antes do envio

- [ ] Verificar no link do teste os formatos, limites de tamanho, prazo e campos obrigatórios.
- [ ] Ensaiar com cronômetro e salvar capturas da demonstração no material de apoio.
- [ ] Revisar legibilidade do PDF da apresentação e abrir a planilha gerada na última execução.
- [ ] Documentar instalação, execução, limitações, uso de IA e instruções para fornecer o PDF localmente. Evitar expor o e-mail, o link individual do teste, segredos ou o PDF em repositório público.
- [ ] Com autorização, disponibilizar o código, testar o link e enviar pelo formulário a planilha, a apresentação, o link e o resumo das ferramentas. Guardar o comprovante.

**Decisão para aprovação** — Recomendo priorizar extração local, OCR na página digitalizada e conferência pelo Excel. A demonstração deve provar três capacidades com o próprio documento — recuperar um lançamento, aplicar uma correção explícita e saber quando pedir validação humana.
