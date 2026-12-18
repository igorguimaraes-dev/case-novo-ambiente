# Arquitetura do protótipo

## Componentes

| Componente | Responsabilidade |
|---|---|
| [Frontend](../frontend/) | Importação, revisão com evidência, dashboard, histórico e menu do Agente IA |
| [API Flask](../backend/app.py) | Receber o PDF, abrir lotes, registrar decisões e servir a exportação |
| [Extração e regras](../backend/engine.py) | Ler texto com posição, acionar PDFium e RapidOCR nas páginas digitalizadas e aplicar regras comerciais |
| [SQLite e consultas](../backend/consulta.py) | Ler dados e revisões do lote e fornecer evidência para a conferência e o MCP |
| [Agente IA](../backend/agente_llm.py) | Recuperar dados do lote com LangChain e usar o OpenRouter para redigir respostas |
| [MCP de leitura](../backend/mcp_server.py) | Listar lotes e consultar variações por entrada e saída padrão |

A importação guarda o PDF original, o conteúdo extraído e o hash do arquivo. O hash evita duplicar o mesmo PDF. Os preços são calculados em centavos, com vigência, erratas e promoções explícitas. As decisões humanas são registradas separadamente e mantêm o original disponível para conferência.

## IA e conferência na experiência do app

1. **Importação.** O OCR reconhece texto nas páginas sem camada textual utilizável. O leitor reconstrói as variações e o motor de regras calcula o preço aplicável. Uma página incompatível ou sem evidência pode deixar o lote incompleto.
2. **Revisão.** Na página inicial, a **Fila de conferência** usa o estado atual do último lote e destaca até três variações, priorizando pendências sobre os demais itens sem preço. A fila abre diretamente a variação na revisão, e **Ver todas** mostra as duas categorias sem repetir itens. A revisão apresenta a página, o trecho e, quando aplicável, a regra comercial. O analista registra responsável, observação e decisão. O preço manual passa a valer após **Marcar conferido**.
3. **Consulta.** O Agente IA usa o contexto do lote selecionado e o menu de perguntas. A geração pode enviar trechos recuperados e contexto recente ao OpenRouter. Em caso de indisponibilidade, as opções do menu recuperam os dados do lote diretamente.
4. **Exportação.** O Excel contém preços e estado da revisão, evidências, controle da extração e histórico. A interface distingue prévia quando há pendências ou problemas. Com o último lote concluído, a página inicial oferece o download na fila. A publicação em ERP é uma etapa futura de integração.

## Evidências no PDF do case

| Cenário | Comportamento demonstrado |
|---|---|
| 104 variações na Tabela 27 | 45 na página 2, 30 na página 3, 22 na página 4 e 7 via OCR na página 5 |
| CAM-01 em couro | R$ 7.490,00 impresso e R$ 7.940,00 aplicável pela errata |
| JAT-02 Grade 2 | R$ 1.389,00 preservado e sinalizado para confirmação humana |
| ALE-65 em Freijó | R$ 1.390,00 até 31/01/2027 e R$ 1.650,00 em 01/02/2027 |
| QUA-45 em Travertino | R$ 2.350,00 até 31/03/2027 e estado **Fora de linha** em 01/04/2027 |
| Preços ausentes | Dois traços e dois casos sob consulta permanecem distintos e com valor numérico vazio |

A extração cobre os layouts observados na Tabela 27. O preço é unitário, sem IPI, desconto ou frete. A condição COM é preservada no documento sem gerar variações derivadas. A avaliação de novos fornecedores exige amostragem e um gabarito próprio.

- [Diagrama de sequência](sequencia.md)
- [Discovery do processo](discovery.md)
- [Como executar e validar](../README.md)
