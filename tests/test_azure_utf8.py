import pytest

from serverless_reclamacoes.azure import resumir_blob


def test_blob_em_latin1_levanta_valueerror_com_o_nome_do_arquivo():
    # antes: UnicodeDecodeError cru ("'utf-8' codec can't decode byte 0xe7"), sem dizer qual blob
    conteudo = "empresa,assunto,estado,nota\nAção,cobrança,SP,5\n".encode("latin-1")
    with pytest.raises(ValueError, match=r"entrada/x\.csv não está em UTF-8"):
        resumir_blob("entrada/x.csv", conteudo)


def test_blob_em_utf8_continua_funcionando():
    conteudo = "empresa,assunto,estado,nota\nAção,cobrança,SP,5\n".encode()
    nome, saida = resumir_blob("entrada/x.csv", conteudo)
    assert nome == "x.json"
    assert "Ação" in saida
