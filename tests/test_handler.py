import json
from decimal import Decimal
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from serverless_reclamacoes.handler import handler, processar

EXEMPLO = Path(__file__).parent.parent / "dados" / "exemplo.csv"
BUCKET = "reclamacoes-teste"


@pytest.fixture
def nuvem(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "teste")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "teste")
    monkeypatch.setenv("TABELA", "resumo")
    with mock_aws():
        s3 = boto3.client("s3")
        s3.create_bucket(Bucket=BUCKET)
        dynamo = boto3.resource("dynamodb")
        dynamo.create_table(
            TableName="resumo",
            KeySchema=[
                {"AttributeName": "empresa", "KeyType": "HASH"},
                {"AttributeName": "arquivo", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "empresa", "AttributeType": "S"},
                {"AttributeName": "arquivo", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        yield s3, dynamo.Table("resumo")


def evento(chave):
    return {"Records": [{"s3": {"bucket": {"name": BUCKET}, "object": {"key": chave}}}]}


@pytest.mark.parametrize("evt", [{}, None, [], "texto", {"Records": None}, {"Records": "x"}])
def test_evento_sem_registros_validos_nao_quebra(nuvem, evt):
    assert handler(evt) == {"empresas": 0}


def test_handler_grava_s3_e_dynamo(nuvem):
    s3, tabela = nuvem
    s3.put_object(Bucket=BUCKET, Key="entrada/out-2026.csv", Body=EXEMPLO.read_bytes())
    assert handler(evento("entrada/out-2026.csv")) == {"empresas": 3}
    saida = json.loads(s3.get_object(Bucket=BUCKET, Key="resumo/out-2026.json")["Body"].read())
    assert saida["Telecom Beta"]["nota_media"] == 4.0
    item = tabela.get_item(Key={"empresa": "Banco Alfa", "arquivo": "out-2026"})["Item"]
    assert item["reclamacoes"] == 3
    assert item["nota_media"] == Decimal("2.33")


def test_chave_com_espaco_codificada(nuvem):
    s3, _ = nuvem
    s3.put_object(Bucket=BUCKET, Key="entrada/mes 10.csv", Body=EXEMPLO.read_bytes())
    assert handler(evento("entrada/mes+10.csv")) == {"empresas": 3}


def test_ponto_na_pasta_nao_corta_o_nome_do_resumo(nuvem):
    s3, _ = nuvem
    s3.put_object(Bucket=BUCKET, Key="entrada/v1.0/dados", Body=EXEMPLO.read_bytes())
    assert handler(evento("entrada/v1.0/dados")) == {"empresas": 3}
    s3.get_object(Bucket=BUCKET, Key="resumo/v1.0/dados.json")  # antes gravava em resumo/v1.json


def test_resumo_nao_dispara_de_novo(nuvem):
    s3, _ = nuvem
    s3.put_object(Bucket=BUCKET, Key="resumo/x.json", Body=b"{}")
    assert handler(evento("resumo/x.json")) == {"empresas": 0}


def test_pasta_criada_no_console_e_ignorada(nuvem):
    s3, _ = nuvem
    s3.put_object(Bucket=BUCKET, Key="entrada/", Body=b"")
    assert handler(evento("entrada/")) == {"empresas": 0}


def test_csv_com_bom_do_excel(nuvem):
    s3, _ = nuvem
    s3.put_object(Bucket=BUCKET, Key="entrada/bom.csv", Body=b"\xef\xbb\xbf" + EXEMPLO.read_bytes())
    assert handler(evento("entrada/bom.csv")) == {"empresas": 3}


@pytest.mark.parametrize(
    ("bucket", "chave", "campo"),
    [(None, "entrada/a.csv", "bucket"), ("b", None, "chave"), ("b", 5, "chave")],
)
def test_processar_com_bucket_ou_chave_de_tipo_errado_levanta_typeerror(bucket, chave, campo):
    # falha antes de tocar no S3: os argumentos None nem chegam a ser usados
    with pytest.raises(TypeError, match=f"{campo} precisa ser str"):
        processar(None, None, bucket, chave)


def test_csv_em_latin1_levanta_valueerror_com_a_chave_e_nao_grava_nada(nuvem):
    # antes: UnicodeDecodeError cru, sem dizer qual objeto do S3 estava errado
    s3, tabela = nuvem
    corpo = "empresa,assunto,estado,nota\nAção,cobrança,SP,5\n".encode("latin-1")
    s3.put_object(Bucket=BUCKET, Key="entrada/latin.csv", Body=corpo)
    with pytest.raises(ValueError, match=r"entrada/latin\.csv não está em UTF-8"):
        handler(evento("entrada/latin.csv"))
    assert "Contents" not in s3.list_objects_v2(Bucket=BUCKET, Prefix="resumo/")
    assert tabela.scan()["Items"] == []
