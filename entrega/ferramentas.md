# Ferramentas usadas

- **Python 3.12 e pdfplumber** para ler o texto posicionado e reconstruir as opções da tabela.
- **PDFium e RapidOCR com ONNX Runtime** para renderizar e reconhecer a página digitalizada com um modelo de visão local.
- **Python e OpenPyXL** para aplicar correções e vigências, detectar anomalias e exportar um XLSX com evidências.
- **Flask, HTML, CSS, JavaScript e SQLite** para importar o PDF, comparar os preços com a fonte e registrar a revisão localmente.
- **Docker, Docker Compose, Waitress e GNU Make** para iniciar o aplicativo em um ambiente reproduzível e manter os registros em um volume local.
- **pytest e Playwright** para verificar regras de preço e percorrer o fluxo no navegador.
- **SQLite e MCP Python SDK** para consultar a tabela e recuperar preços, vigências e referências ao PDF. As avaliações automatizadas validam os resultados. A geração de texto com a API da OpenAI é opcional.
- **ReportLab** para gerar o material de apresentação em PDF.

O OCR reconhece os caracteres. Regras explícitas determinam qual preço se aplica, e a pessoa responsável registra a decisão quando o valor precisa ser confirmado. A execução roda localmente após a instalação das dependências.
