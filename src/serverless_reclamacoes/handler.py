"""Função Lambda: lê o CSV que chegou no S3, agrega e grava o resumo (S3 + DynamoDB)."""

from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import PurePosixPath
from urllib.parse import unquote_plus

import boto3

from .nucleo import agregar

PREFIXO_ENTRADA = "entrada/"
PREFIXO_SAIDA = "resumo/"


def _para_dynamo(valor):
    """DynamoDB não aceita float: converte para Decimal."""
    if isinstance(valor, float):
        return Decimal(str(valor))
    return valor


def processar(s3, tabela, bucket: str, chave: str) -> int:
    """Processa um objeto; devolve quantas empresas foram gravadas."""
    for rotulo, valor in (("bucket", bucket), ("chave", chave)):
        if not isinstance(valor, str):  # antes de chamar o S3: o erro apontava só um `removeprefix` depois
            msg = f"{rotulo} precisa ser str, não {type(valor).__name__}"
            raise TypeError(msg)
    bruto = s3.get_object(Bucket=bucket, Key=chave)["Body"].read()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError as erro:  # CSV salvo em Latin-1/Windows-1252 pelo Excel
        msg = f"{chave} não está em UTF-8 (salve o CSV como UTF-8): {erro.reason} na posição {erro.start}"
        raise ValueError(msg) from erro
    resumo = agregar(texto)
    nome = str(PurePosixPath(chave.removeprefix(PREFIXO_ENTRADA)).with_suffix(""))  # "v1.0/x" não vira "v1"
    s3.put_object(
        Bucket=bucket,
        Key=f"{PREFIXO_SAIDA}{nome}.json",
        Body=json.dumps(resumo, ensure_ascii=False, indent=2).encode("utf-8"),
        ContentType="application/json",
    )
    with tabela.batch_writer() as lote:
        for empresa, dados in resumo.items():
            item = {"empresa": empresa, "arquivo": nome}
            for campo, valor in dados.items():
                if valor is not None:
                    item[campo] = _para_dynamo(valor)
            lote.put_item(Item=item)
    return len(resumo)


def handler(event, context=None):
    registros = event.get("Records") if isinstance(event, dict) else None
    if not isinstance(registros, list):  # evento de teste do console ({}) ou formato inesperado: nada a fazer
        return {"empresas": 0}
    s3 = boto3.client("s3")
    tabela = boto3.resource("dynamodb").Table(os.environ["TABELA"])
    gravadas = 0
    for registro in registros:
        bucket = registro["s3"]["bucket"]["name"]
        chave = unquote_plus(registro["s3"]["object"]["key"])
        if not chave.startswith(PREFIXO_ENTRADA):  # evita laço: o resumo não dispara de novo
            continue
        if chave.endswith("/"):  # "pasta" criada no console do S3: objeto vazio, não é CSV
            continue
        gravadas += processar(s3, tabela, bucket, chave)
    return {"empresas": gravadas}
