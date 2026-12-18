# Diagrama UML de sequência

O diagrama mostra a importação do PDF, a decisão humana, a exportação e a consulta opcional ao Agente IA.

```mermaid
sequenceDiagram
    actor Analista
    participant Web as Frontend
    participant API as Backend Flask
    participant Leitor as Extração e regras
    participant DB as SQLite
    participant IA as OpenRouter
    participant XLSX as Excel

    Analista->>Web: Usar PDF do case
    Web->>API: Enviar solicitação de importação
    API->>Leitor: Ler o PDF e reconstruir variações
    alt Página com texto
        Leitor->>Leitor: Extrair texto e posição
    else Página digitalizada
        Leitor->>Leitor: Renderizar e aplicar OCR
    end
    Leitor-->>API: Variações, alertas e evidências
    API->>DB: Guardar PDF e lote identificado por hash
    API-->>Web: Abrir revisão da tabela
    Web-->>Analista: Mostrar preços, exceções e acesso à fonte

    opt Retorno à página inicial
        Analista->>Web: Abrir a Central de Preços
        Web->>API: Consultar importações
        API->>DB: Ler lotes e revisões atuais
        API-->>Web: Resumo e até três exceções por lote
        Web-->>Analista: Exibir as exceções do último lote ou oferecer o Excel se concluído
    end

    opt Variação que precisa de conferência
        Analista->>Web: Abrir item pela fila ou pela revisão
        Web->>API: Solicitar PDF ou recorte
        API->>DB: Ler a fonte original
        API-->>Web: Retornar PDF ou recorte
        Analista->>Web: Registrar decisão, responsável e observação
        Web->>API: Enviar conferência ou pendência
        API->>DB: Gravar revisão e eventual preço informado
        API-->>Web: Atualizar estado, preço e histórico
    end

    opt Pergunta ao Agente IA
        Analista->>Web: Selecionar pergunta do lote
        Web->>API: Solicitar resposta com o lote selecionado
        API->>DB: Recuperar somente dados e trechos desse lote
        API->>IA: Enviar pergunta e contexto recuperado
        alt Resposta válida
            IA-->>API: Resposta em linguagem natural
        else Limite ou indisponibilidade
            API->>API: Apresentar os dados recuperados quando disponíveis
        end
        API-->>Web: Resposta e referências ao PDF
    end

    Analista->>Web: Exportar Excel
    Web->>API: Solicitar arquivo para a data escolhida
    API->>DB: Ler lote, preços revisados e histórico
    API->>XLSX: Gerar planilha com controle e alterações
    XLSX-->>API: Arquivo XLSX
    API-->>Web: Retornar planilha com estado das revisões
    Web-->>Analista: Baixar planilha
```

Na apresentação, mostre o OCR na leitura da página 5. Para demonstrar a decisão humana, abra **JAT-02 · Grade 2** com a página 2 e registre a pendência ou conferência antes da exportação.
