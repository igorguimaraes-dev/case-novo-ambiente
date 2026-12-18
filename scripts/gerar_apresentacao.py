"""Rebuild the interview deck. Requires ReportLab."""
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.pdfgen import canvas

OUTPUT = Path(__file__).resolve().parents[1] / "entrega" / "case.pdf"
W, H = 960, 540
INK = HexColor("#161615")
MUTED = HexColor("#575757")
ACCENT = HexColor("#a21012")
LINE = HexColor("#e1e1e1")
PALE = HexColor("#f7efee")


def paragraph(pdf, text, x, top, width, size=18, color=INK, bold=False):
    style = ParagraphStyle("text", fontName="Helvetica-Bold" if bold else "Helvetica",
                           fontSize=size, leading=size * 1.25, textColor=color, alignment=TA_LEFT)
    block = Paragraph(text, style)
    _, height = block.wrap(width, H)
    block.drawOn(pdf, x, top - height)
    return top - height


def base(pdf, number, title, subtitle, minutes):
    pdf.setFillColor(white)
    pdf.rect(0, 0, W, H, fill=1, stroke=0)
    paragraph(pdf, "NOVO AMBIENTE / CASE PRÁTICO", 50, 502, 600, 12, ACCENT, True)
    paragraph(pdf, title, 50, 464, 860, 34, INK, True)
    paragraph(pdf, subtitle, 50, 407, 860, 16, MUTED)
    pdf.setStrokeColor(LINE)
    pdf.line(50, 49, 910, 49)
    paragraph(pdf, minutes, 50, 36, 730, 10, MUTED)
    paragraph(pdf, f"{number:02d} / 07", 855, 36, 55, 10, MUTED)


def rows(pdf, entries, top=345, interval=62):
    for index, (title, description) in enumerate(entries):
        y = top - index * interval
        paragraph(pdf, title, 50, y, 205, 16, INK, True)
        paragraph(pdf, description, 265, y, 633, 16, MUTED)
        pdf.setStrokeColor(LINE)
        pdf.line(50, y - interval + 12, 910, y - interval + 12)


def build():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(OUTPUT), pagesize=(W, H))
    pdf.setTitle("Novo Ambiente | Revisão de tabelas de preço")

    base(pdf, 1, "Do PDF ao preço conferido",
         "A errata altera em R$ 450 o preço em couro da Poltrona Cambará.", "0–2 min · Contexto")
    for x, label, amount in [(50, "Impresso na página 2", "R$ 7.490,00"),
                             (492, "Corrigido na página 4", "R$ 7.940,00")]:
        pdf.setFillColor(PALE)
        pdf.roundRect(x, 205, 418, 136, 8, fill=1, stroke=0)
        paragraph(pdf, label, x + 23, 315, 370, 18, MUTED)
        paragraph(pdf, amount, x + 23, 275, 370, 34, INK, True)
    paragraph(pdf, "O protótipo recupera os dois valores e mostra a regra que determinou o preço aplicável.", 50, 148, 840, 20)
    pdf.showPage()

    base(pdf, 2, "Discovery com quem executa o processo",
         "O e-mail descreve recebimento mensal de PDFs, conferência e digitação manual.", "2–4 min · Processo atual")
    rows(pdf, [("Cadastro", "Observar um lote normal e um lote com exceção. Identificar a chave da variação e onde ocorre retrabalho."),
               ("Compras", "Pedir exemplos de reenvio, vigência e erratas. Entender quem confirma preços suspeitos."),
               ("Comercial", "Confirmar qual data define o preço e como tratar promoção, impostos e itens sob consulta."),
               ("TI e gestão", "Mapear a importação, a aprovação, o prazo por lote e o impacto de um erro.")])
    pdf.showPage()

    base(pdf, 3, "Como medir o resultado",
         "Comparar a operação manual e a assistida com os mesmos PDFs e um gabarito revisado.", "4–6 min · Indicadores")
    rows(pdf, [("Esforço humano", "Minutos por 100 variações, incluindo conferência, correção e nova digitação."),
               ("Cobertura", "Variações recuperadas sobre as esperadas. Contar também omissões e duplicatas."),
               ("Exatidão", "Indicador por chave, valor, situação e vigência. Medir antes e depois da revisão."),
               ("Prazo e custo", "Tempo entre recebimento e aprovação. Estimar economia só depois da linha de base.")])
    pdf.showPage()

    base(pdf, 4, "Onde entram a IA e a conferência",
         "Da leitura do documento à decisão registrada com evidência.", "6–9 min · Desenho da solução")
    rows(pdf, [("IA na entrada", "O RapidOCR reconhece as tabelas digitalizadas da página 5. Nas demais páginas úteis, a automação lê o texto do PDF."),
               ("Regras comerciais", "A aplicação associa produto e variação, aplica erratas e vigência e sinaliza exceções com acesso à fonte."),
               ("IA na consulta", "O Agente IA usa o OpenRouter e os dados do lote selecionado para responder com referência ao PDF."),
               ("Conferência humana", "O analista consulta a evidência, registra responsável e observação e confirma o preço ou mantém a pendência.")])
    pdf.showPage()

    base(pdf, 5, "Demonstração da conferência",
         "Percurso no aplicativo com o PDF do case e a data inicial da Tabela 27.", "9–14 min · Demonstração")
    rows(pdf, [("Usar PDF do case", "Importar a Tabela 27 e abrir a revisão com as 104 variações."),
               ("Fila de conferência", "Na página inicial, abrir a pendência do JAT-02, Grade 2. Conferir R$ 1.389,00 na página 2 e registrar a decisão."),
               ("Evidência e histórico", "Comparar o valor original com a errata de CAM-01 e abrir Alterações para ver o antes e o depois."),
               ("Exportar Excel", "Mostrar as abas Preços, Revisão, Controle e Alterações. O app sinaliza a prévia quando há pendências.")])
    pdf.showPage()

    base(pdf, 6, "O que foi verificado no exemplo",
         "A planilha gerada contém 104 variações em quatro páginas de produtos.", "14–16 min · Validação")
    rows(pdf, [("Cobertura por página", "45 na página 2, 30 na página 3, 22 na página 4 e 7 recuperadas por OCR na página 5."),
               ("Preços ausentes", "Dois traços na fonte e dois itens sob consulta. Permanecem sem valor numérico."),
               ("Datas comerciais", "ALE-65 em Freijó retorna ao preço regular em 01/02. QUA-45 Travertino sai de linha após 31/03."),
               ("Limite da avaliação", "O teste cobre este documento e seus layouts. A base de fornecedores precisa de amostragem própria.")])
    pdf.showPage()

    base(pdf, 7, "Do protótipo ao piloto",
         "Começar com fornecedores representativos e comparar cada lote com o processo atual.", "16–18 min · Piloto    /    18–20 min · Perguntas")
    rows(pdf, [("Amostra", "Incluir diferentes layouts, digitalizações, períodos e erratas."),
               ("Conferência", "Revisar todas as pendências e uma amostra dos demais itens. Medir o esforço total."),
               ("Expansão", "Definir o limite de erros críticos e o prazo-alvo com o gestor antes de ampliar."),
               ("Integração", "Validar chaves e regras de aprovação com cadastro e TI antes de conectar ao ERP.")])
    pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    build()
