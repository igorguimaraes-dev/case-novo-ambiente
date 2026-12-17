# Novo Ambiente | Requisitos e arquitetura de software

[Voltar ao planejamento](2026-12-17-case-novo-ambiente.md) · [Consultar o PDF](../../../Case_IA_Tabela_de_Precos_Exemplo.pdf)

**Proposta para revisão.** O e-mail pede uma planilha com produto, variação e preço. O PDF mostra que, para determinar esse preço, precisamos responder a três perguntas. Qual é a variação exata? Qual condição vale na data do pedido? Existe evidência suficiente para usar o valor?

## 1. Delimitação do problema

| Fonte | O que sabemos | Consequência para o projeto |
|---|---|---|
| E-mail | Recebimento mensal de PDFs em formatos variados, conferência e digitação manuais | Medir esforço e erros atuais. Demonstrar extração do arquivo fornecido |
| PDF nº 27 | Há preços por grade, acabamento, vigência, correções e uma imagem | Separar leitura do documento da decisão comercial |
| Hipótese a validar | Uma equipe de cadastro prepara preços para outro sistema | Entregar Excel no protótipo e investigar o contrato de importação antes de integrar |
| Informação ausente | Volume mensal, SLA, sistema de destino, aprovador e tolerância a erros | Evitar prometer economia, capacidade ou autonomia sem dados |

**História principal** — Como responsável pelo cadastro, quero receber uma linha por variação com o preço aplicável, sua origem e eventuais pendências para conferir o lote sem redigitar a tabela.

**Resultado de negócio a validar** — Reduzir minutos de trabalho humano por 100 variações mantendo controle de erros de preço. Comparar lotes equivalentes, incluindo retrabalho e tempo de revisão.

## 2. Perguntas que mudam o desenho

Os papéis abaixo são interlocutores sugeridos. Identificar quem exerce cada função na empresa.

| Prioridade e interlocutor | Pergunta ou evidência a pedir | Decisão afetada | Premissa para o exemplo |
|---|---|---|---|
| Alta · Cadastro | Pode mostrar um cadastro pronto e duas variações com o mesmo código? | Chave única e colunas de saída | Código + configuração + revestimento ou acabamento, dentro da versão do fornecedor |
| Alta · Comercial | Precisam do preço de tabela ou do preço final de venda? Qual data rege o pedido? | Cálculo, impostos e vigência | Preço unitário sem IPI na data do pedido, inicialmente 04/01/2027 |
| Alta · Compras | Traço significa indisponível? Como confirmar divergência sem errata? | Estados e autorização para alterar preço | Conservar o símbolo e deixar preço vazio. Solicitar confirmação em caso de dúvida |
| Alta · Gestor | Uma pendência impede o lote inteiro ou apenas a variação? Quem libera? | Fluxo de aprovação e segregação de funções | Excel preliminar com pendências visíveis, sem publicação automática |
| Alta · Cadastro e TI | Como distinguem reenvio, correção e nova edição? Existe histórico? | Deduplicação, versionamento e reversão | Identificar conteúdo por hash e edição. Preservar originais |
| Média · Compras | COM também vale para cadeiras com tecido? Como arredondar o adicional? | Geração de variantes derivadas | Registrar a regra na aba Controle e aguardar confirmação |
| Média · Operação | Quantos documentos, páginas, layouts e picos há por mês? | Processamento individual ou fila de lotes | Um arquivo local por execução |
| Média · TI | Quais dados podem sair do ambiente? Qual o prazo de retenção? | Uso de serviços externos, logs e armazenamento | Processar localmente e evitar conteúdo comercial nos logs |

**Como conduzir a entrevista** — Pedir que a pessoa refaça a última atualização com uma errata. Registrar quem recebeu, quais telas consultou, onde copiou valores, quanto tempo esperou, o que rejeitou e como comprovou a aprovação. Devolver o fluxo desenhado à pessoa para correção. Registrar cada decisão com responsável, data e evidência.

## 3. Requisitos e critérios de aceite

RF01 é a entrega funcional explícita. RF02 a RF06 são requisitos derivados do documento e controles propostos para demonstrar qualidade. Os números esperados são referências manuais para este PDF.

| ID | Comportamento esperado | Evidência de aceite |
|---|---|---|
| RF01 | Ler o PDF original e gerar XLSX com Produto, Variação e Preço | Abrir a planilha e verificar que valores monetários são numéricos e filtráveis |
| RF02 | Identificar páginas de texto, imagem e falhas de leitura | Contabilizar as cinco páginas, incluindo as duas tabelas da página 5. OCR vazio deve gerar aviso de lote incompleto |
| RF03 | Reconstruir agrupamentos e opções comerciais | IPE-03 herda Sofá Ipê. SAL-01 gera seis opções distintas. Conferir o conjunto de chaves contra gabarito independente |
| RF04 | Aplicar correções e condições temporais explícitas | CAM-01 couro mostra R$ 7.940,00 com referência às páginas 2 e 4. Validar as datas da seção 4 |
| RF05 | Distinguir ausência de valor, consulta e anomalia | Dois traços e dois registros sob consulta ficam sem preço. JAT-02 Grade 2 permanece sinalizado com o valor impresso |
| RF06 | Rastrear a transformação e apresentar pendências | A partir de uma linha, localizar página, trecho, valor original, regra aplicada e motivo da revisão |

### Requisitos de qualidade propostos

| Atributo | Verificação |
|---|---|
| Integridade | Comparar chaves e campos com gabarito feito fora do programa. Exigir zero omissões, duplicatas ou divergências inexplicadas no exemplo. Totais iguais podem esconder trocas de coluna |
| Reprodutibilidade | Mesmo arquivo, versão das regras, dependências e data devem produzir os mesmos registros comerciais em duas execuções |
| Precisão monetária | Converter texto brasileiro em decimal com duas casas. Testar R$ 2.350 e R$ 2.350,00 como equivalentes |
| Resiliência | Simular PDF ilegível, página sem leitura e layout desconhecido. Exibir motivo e página quando identificável. Nunca indicar sucesso completo nessas condições |
| Privacidade | Com modelos instalados, testar a execução sem rede. Excluir documentos de fornecedores e segredos do repositório público |
| Desempenho | Medir duração por página e tempo humano por lote. Fixar meta somente depois de medir o processo atual |
| Manutenção | Trocar o leitor de OCR por uma saída simulada sem modificar os testes de preço e vigência |

## 4. Regras comerciais e exemplos de decisão

| Entrada | Resultado esperado | Quem decide |
|---|---|---|
| CAM-01 couro, valor impresso R$ 7.490,00 | Preço corrigido R$ 7.940,00 e histórico dos dois valores | Regra explícita da errata, conferida pelo analista |
| JAT-02 Grade 2, R$ 1.389,00 | Preservar a leitura e marcar “Confirmar com fornecedor”. Não inferir dígito ausente | Compras obtém confirmação documentada |
| ALE-65 Freijó em 31/01 e 01/02/2027 | R$ 1.390,00 e R$ 1.650,00, respectivamente | Condição promocional da página 4 |
| QUA-45 Travertino em 31/03 e 01/04/2027 | R$ 2.350,00 no primeiro dia. No segundo, preço aplicável vazio e situação “Fora de linha”. Demais acabamentos continuam independentes | Correção da página 4 |
| Pedido de 03/01/2027 | Informar que a tabela nº 27 ainda não vale. Solicitar a edição anterior | Vigência da página 1 |
| Duas correções incompatíveis para a mesma chave e período | Expor as duas fontes e bloquear a decisão automática | Responsável comercial |

**Distinção essencial** — A confiança do OCR mede a leitura dos caracteres. Um preço pode estar perfeitamente legível e comercialmente errado. Por isso, uma leitura confiável de JAT-02 ainda exige análise. Uma errata inequívoca como a de CAM-01 permite aplicar a correção e explicar a decisão.

## 5. Arquitetura recomendada

Adotar uma aplicação local modular em um único processo. A divisão mais importante fica entre **interpretar o documento** e **decidir qual preço se aplica**. Assim, uma mudança de layout afeta o leitor correspondente, enquanto o cálculo da vigência continua testável com dados simples.

```mermaid
flowchart TD
    A[PDF e data do pedido] --> B[Identificar documento e páginas]
    B --> C[Texto e coordenadas]
    B --> D[OCR local nas regiões sem texto útil]
    C --> E[Reconstruir linhas e opções por layout]
    D --> E
    E --> F[Itens e evidências de origem]
    F --> G[Aplicar erratas e vigências]
    G --> H[Validar cobertura, chaves e anomalias]
    H --> I[Excel com Preços, Revisão e Controle]
    I --> J[Conferência humana]
    J --> K[Registrar decisão ou solicitar esclarecimento]
```

| Componente | Responsabilidade | Limite |
|---|---|---|
| main.py | Coordenar execução, data, entrada, saída e diagnóstico | Não contém regras de preço |
| leitura.py | Extrair texto, posição, página, método e confiança quando disponível | Não decidir preço comercial |
| extracao.py | Reconhecer matriz, blocos e lançamentos. Associar produto, opção, preço bruto e notas | Encaminhar layouts desconhecidos à revisão |
| modelos.py | Definir documento, evidência, variação, condição e pendência | Independente das bibliotecas de PDF e Excel |
| regras.py | Resolver vigências, correções e alertas com dados normalizados | Nunca inventar preço ausente |
| excel.py | Escrever valores, filtros, estados e evidências | Não recalcular regras na apresentação |

### Dados mínimos e rastreabilidade

- **Documento** — fornecedor, número da tabela, início de vigência, nome do arquivo e hash.
- **Variação** — código, produto, configuração, medidas, grade, revestimento e acabamento. Campos não aplicáveis podem ficar vazios. Validar a chave definitiva com o cadastro.
- **Condição de preço** — valor impresso, preço regular, preço aplicável, moeda, intervalo de validade e motivo da alteração. Uma variação pode ter várias condições e apenas um preço aplicável na data consultada.
- **Evidência** — documento, página, trecho, coordenadas e método de leitura. Uma correção referencia tanto o preço original quanto a errata.
- **Revisão** — motivo, estado, decisão, responsável, data e justificativa. No protótipo, campos para preenchimento humano. Um histórico inviolável exigiria controle adicional em produção.

**Estados independentes** — Separar a situação comercial da situação de revisão. Por exemplo, “Sob consulta” pode estar corretamente extraído e conferido. Já um preço numérico pode estar pendente. Se faltar uma página, marcar o lote inteiro como incompleto mesmo que todas as linhas recuperadas pareçam válidas.

### Decisões de escopo

| Escolha para três dias | Justificativa | Quando rever |
|---|---|---|
| Texto nativo e OCR seletivo | Quatro páginas têm texto extraível e a quinta exige leitura visual | Se novos documentos tiverem regiões mistas, medir cobertura por região |
| Regras explícitas para preço e IA na leitura | Reproduzir cada cálculo e mostrar sua fonte | Testar modelo multimodal em layouts inéditos com gabarito, custo e privacidade avaliados |
| Aplicação local e Excel | Atende ao formulário e facilita demonstração offline | Introduzir banco, fila e interface de aprovação se volume, concorrência ou auditoria exigirem |
| Adaptadores por layout | Permitem testar os formatos observados separadamente | Comparar custo de manutenção com alternativas quando houver mais fornecedores |

## 6. Próximo passo depois da aprovação

Construir primeiro uma demonstração pequena de ponta a ponta com a página 5 e a correção de CAM-01. Ela testa cedo a leitura mais incerta e a regra de maior valor explicativo. Em seguida, ampliar para todas as páginas e executar a conferência integral prevista no plano.

**Para a entrevista** — Aproveitar este anexo em dois slides. No primeiro, mostrar como as perguntas de discovery mudam a chave, a vigência e a aprovação. No segundo, usar o diagrama e dois exemplos de decisão, CAM-01 e JAT-02. Manter o catálogo de requisitos como apoio para perguntas técnicas.
