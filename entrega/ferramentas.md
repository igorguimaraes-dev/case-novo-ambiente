# Ferramentas usadas

- **Python 3.12 e pdfplumber** para ler o texto posicionado e reconstruir as opções da tabela.
- **PDFium e RapidOCR com ONNX Runtime** para renderizar e reconhecer a página digitalizada com um modelo de visão local.
- **Python e OpenPyXL** para aplicar correções e vigências, detectar anomalias e exportar um XLSX com evidências.
- **Flask, HTML, CSS, JavaScript e SQLite** para importar o PDF, comparar os preços com a fonte e registrar a revisão localmente.
- **Docker, Docker Compose, Waitress e GNU Make** para iniciar o aplicativo em um ambiente reproduzível e manter os registros em um volume local.
- **pytest e Playwright** para verificar regras de preço e percorrer o fluxo no navegador.
- **LangChain e OpenRouter** para buscar dados do lote e gerar respostas no chat. **MCP Python SDK** expõe consultas de leitura. As avaliações automatizadas verificam a recuperação de valores e referências.
- **ReportLab** para gerar o material de apresentação em PDF.

O OCR e a extração rodam localmente. Regras explícitas determinam o preço aplicável, e o analista registra a confirmação de valores sinalizados. Somente a geração de respostas do agente usa o OpenRouter e requer internet e uma chave de API.
