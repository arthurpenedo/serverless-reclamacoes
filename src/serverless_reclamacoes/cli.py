"""CLI local: roda a mesma regra do Lambda sobre um CSV, sem precisar de conta AWS."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .nucleo import agregar


def main(argv=None) -> int:
    """Devolve 0 se deu certo e 2 se o arquivo não pôde ser lido (mesmo código dos outros projetos)."""
    p = argparse.ArgumentParser(prog="serverless-reclamacoes", description=__doc__)
    p.add_argument("--version", action="version", version=f"serverless-reclamacoes {__version__}")
    p.add_argument("csv", type=Path, help="arquivo CSV (empresa,assunto,estado,nota)")
    args = p.parse_args(argv)
    if args.csv.is_dir():
        print(f"erro: {args.csv} é uma pasta; informe um arquivo .csv", file=sys.stderr)
        return 2
    try:
        resumo = agregar(args.csv.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError:
        print(f"erro: {args.csv.name} não está em UTF-8 (salve o CSV como UTF-8)", file=sys.stderr)
        return 2
    except (OSError, ValueError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    if not resumo:
        print(f"aviso: {args.csv.name} não tem nenhuma linha de dados (só cabeçalho?)", file=sys.stderr)
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
