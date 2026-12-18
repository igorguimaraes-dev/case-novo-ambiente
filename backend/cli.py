"""Generate the spreadsheet directly from a PDF."""
import argparse
from datetime import date
from pathlib import Path

from .engine import extract, workbook


def main():
    parser = argparse.ArgumentParser(description="Extrair tabela de preços do fornecedor")
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--data", type=date.fromisoformat)
    parser.add_argument("--saida", type=Path, required=True)
    args = parser.parse_args()
    batch = extract(args.pdf.read_bytes())
    batch["filename"] = args.pdf.name
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_bytes(workbook(batch, args.data))
    print(f"{len(batch['items'])} variações · {args.saida}")
    for issue in batch["issues"]:
        print(issue)
    return bool(batch["issues"])


if __name__ == "__main__":
    raise SystemExit(main())
