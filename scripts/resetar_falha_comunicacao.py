"""
Zera (escreve 0) a tag booleana 'CommFailureLatched'
(Comms/PLC/Control Word) numa lista de estacoes.

Alvo: Ignition 8.1 / Jython 2.7 - Script Console. NAO roda com o Python 3.14
local - depende do modulo `system`.

Le o valor ANTES de escrever e le de novo DEPOIS - cada estacao fica com um
antes/depois registrado, nao so um "escrito com sucesso".

Tag e do tipo 'derived' (confirmado via system.tag.getConfiguration em
STN-0001): getter le o bit 11 de .../Internal/Buffer/CW_1_2,
setter escreve de volta em CW_1_2 com o bit setado/limpo. writeBlocking na
tag derivada aciona o setter sozinho - nao precisa mexer em CW_1_2 na mao.

TESTE: ESTACOES abaixo esta configurado so com STN-0001. Trocar pela lista
final so depois de validar aqui.

Roda o arquivo direto e ESCREVE DE VERDADE - sem dry-run.
"""

import system
from java.lang import Thread as _JThread

PROVIDER = "example_provider"
BASE = "Sites/Region/Stations"
SUBCAMINHO = "Comms/PLC/ControlWord/CommFailureLatched"

# Sem lista operacional no repositorio: passe os codigos de estacao
# explicitamente (ex.: resetar(["STN-0001", "STN-0002"], dry_run=False)).
ESTACOES = ["STN-0001", "STN-0002"]

# dataType confirmado Boolean (getConfiguration). 0 == False no Python, mantido
# como 0 so por consistencia com o resto do projeto (ver falha_comunicacao_clp.py).
VALOR_ALVO = 0

# CW_1_2 (fonte da tag derivada) e valueSource=opc, ligado a um registrador
# real do CLP (holding register) - a escrita chega no dispositivo de verdade, nao fica
# so em memoria do Ignition. Se o CLP recalcula o bit em vez de trava-lo,
# writeBlocking pode "pegar" por um instante e o CLP reafirma o valor no
# proximo ciclo - por isso a checagem de persistencia depois de escrever.
ESPERA_PERSISTENCIA_SEG = 10

logger = system.util.getLogger("tagreset.comm_failure")


def path_tag(codigo):
    return "[%s]%s/%s/%s" % (PROVIDER, BASE, codigo, SUBCAMINHO)


def _valor(qv):
    """Valor de um QualifiedValue, ou None se a qualidade for ruim."""
    if qv is None or not qv.quality.isGood():
        return None
    return qv.value


def resetar(codigos=None, valor=VALOR_ALVO, dry_run=True):
    """Le o valor atual e, se dry_run=False, escreve `valor` e le de novo.

    Devolve lista de dicts {codigo, antes, depois, escreveu, motivo}.
    """
    codigos = codigos or ESTACOES
    paths = [path_tag(c) for c in codigos]

    try:
        antes = system.tag.readBlocking(paths)
    except Exception, e:
        logger.error("Falha na leitura em lote de %d estacoes: %s" % (len(codigos), e))
        return [{"codigo": c, "antes": None, "depois": None, "escreveu": False,
                 "motivo": "falha na leitura em lote: %s" % e} for c in codigos]

    resultados = []
    for codigo, path, qv_antes in zip(codigos, paths, antes):
        valor_antes = _valor(qv_antes)

        if not qv_antes.quality.isGood():
            logger.warn("%s: tag com qualidade ruim (%s) - pulando escrita" % (
                codigo, qv_antes.quality))
            resultados.append({"codigo": codigo, "antes": valor_antes,
                                "depois": None, "escreveu": False,
                                "motivo": "qualidade ruim - tag nao encontrada ou sem comunicacao"})
            continue

        if valor_antes == valor:
            resultados.append({"codigo": codigo, "antes": valor_antes,
                                "depois": valor_antes, "escreveu": False,
                                "motivo": "ja estava no valor alvo"})
            continue

        if dry_run:
            resultados.append({"codigo": codigo, "antes": valor_antes,
                                "depois": valor_antes, "escreveu": False,
                                "motivo": "dry-run: nada escrito"})
            continue

        try:
            qs = system.tag.writeBlocking([path], [valor])
            qv_depois = system.tag.readBlocking([path])[0]
            valor_depois = _valor(qv_depois)
            resultados.append({
                "codigo": codigo,
                "antes": valor_antes,
                "depois": valor_depois,
                "escreveu": bool(qs[0].isGood()) if qs else False,
                "motivo": None,
            })
            logger.info("%s: %s -> %s" % (codigo, valor_antes, valor_depois))
        except Exception, e:
            logger.error("%s: falha ao escrever/reler - %s" % (codigo, e))
            resultados.append({"codigo": codigo, "antes": valor_antes,
                                "depois": None, "escreveu": False,
                                "motivo": "erro na escrita: %s" % e})

    return resultados


def verificar_persistencia(codigos=None, valor=VALOR_ALVO, espera_seg=ESPERA_PERSISTENCIA_SEG,
                           dry_run=True):
    """Escreve (via resetar) e confere de novo apos espera_seg segundos.

    Detecta se o CLP reafirma o bit em vez de manter o valor escrito - ou
    seja, se o bit e recalculado pelo CLP a cada ciclo em vez de ser uma
    trava que so o CLP limpa quando surge uma falha nova.

    Devolve a mesma lista de resetar(), com duas chaves a mais nos itens
    que foram escritos: 'depois_espera' e 'reverteu' (True = voltou a
    divergir do valor alvo apos a espera).
    """
    resultados = resetar(codigos, valor, dry_run)

    escritos = [r for r in resultados if r["escreveu"]]
    if not escritos:
        return resultados

    _JThread.sleep(espera_seg * 1000)

    paths = [path_tag(r["codigo"]) for r in escritos]
    try:
        releituras = system.tag.readBlocking(paths)
    except Exception, e:
        logger.error("Falha ao reler apos espera de persistencia: %s" % e)
        for r in escritos:
            r["depois_espera"] = None
            r["reverteu"] = None
        return resultados

    for r, qv in zip(escritos, releituras):
        valor_espera = _valor(qv)
        r["depois_espera"] = valor_espera
        r["reverteu"] = (valor_espera != valor)
        if r["reverteu"]:
            logger.warn("%s: valor voltou para %s apos %ds - bit pode ser "
                        "recalculado pelo CLP, nao travado" % (
                            r["codigo"], valor_espera, espera_seg))

    return resultados


if __name__ == "__main__":
    print "Estacoes: %s" % ", ".join(ESTACOES)
    print "Valor alvo: %s" % VALOR_ALVO
    print "Espera para checar persistencia: %ds" % ESPERA_PERSISTENCIA_SEG
    print

    for r in verificar_persistencia():
        linha = "  %-14s antes=%-8s depois=%-8s escreveu=%-5s" % (
            r["codigo"], r["antes"], r["depois"], r["escreveu"])
        if "depois_espera" in r:
            linha += " depois_espera=%-8s reverteu=%-5s" % (
                r["depois_espera"], r["reverteu"])
        linha += " %s" % (r["motivo"] or "")
        print linha
