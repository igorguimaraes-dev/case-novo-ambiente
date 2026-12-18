# Discovery do processo

O case descreve tabelas mensais de fornecedores em PDF, com formatos diferentes, que são conferidas e digitadas manualmente. O sistema de cadastro, os responsáveis pela aprovação e o tempo gasto em cada etapa são informações a levantar com a operação.

## Quem entrevistar

| Pessoa ou equipe | O que investigar | Evidência a pedir |
|---|---|---|
| Cadastro e conferência | Como identifica produto e variação? Onde ocorre retrabalho? | Observar uma importação comum e outra com exceções |
| Compras | Como distingue reenvio, errata e nova versão? Quem confirma um preço suspeito? | PDFs sucessivos e confirmações de fornecedor |
| Comercial e precificação | Qual data define o preço? Como trata promoção, IPI, frete, COM e itens sob consulta? | Regras comerciais e pedidos de exemplo |
| TI e responsável pelo cadastro | Quais campos e formatos o cadastro aceita? Como rastrear ou reverter uma atualização? | Planilha padrão, regras de acesso e histórico |
| Gestão da operação | Quanto custa um erro? Que prazo e nível de conferência são aceitáveis? | Metas, volumes e incidentes anteriores |

Pedir que a pessoa refaça uma atualização recente com errata. Registrar responsáveis, etapas, esperas e evidências de aprovação. Revisar o fluxo com quem opera. Se houver dados disponíveis, usar três ciclos mensais e incluir diferentes formatos, digitalizações, fornecedores de alto volume e exceções.

## O que medir

| Indicador | Medição |
|---|---|
| Volume | PDFs, páginas e variações por fornecedor e por mês |
| Esforço humano | Minutos ativos por 100 variações, incluindo revisão e correções |
| Prazo | Mediana e percentil 90 do recebimento à aprovação, separando a espera pelo fornecedor |
| Cobertura | Variações recuperadas divididas pelas esperadas no gabarito, com contagem de extras e duplicatas |
| Exatidão | Chave, preço, situação e vigência conferidos antes e depois da revisão humana |
| Retrabalho | Frequência de exceções, correções e minutos para resolvê-las |

Comparar o fluxo manual e o assistido com os mesmos documentos e um gabarito conferido por outra pessoa. O PDF fictício valida o protótipo para o case. A estimativa de economia e qualidade na operação real depende da linha de base e da amostra do piloto.

## Decisões a validar no piloto

- Aprovar a chave de cadastro e os registros que exigem dupla conferência.
- Definir se uma exceção trava somente a variação ou o lote inteiro.
- Separar regras de preço da edição do fornecedor e definir o período de retenção.
- Medir tempo e qualidade com PDFs representativos antes de integrar ao ERP.

Veja como essas decisões aparecem no protótipo em [Arquitetura](arquitetura.md).
