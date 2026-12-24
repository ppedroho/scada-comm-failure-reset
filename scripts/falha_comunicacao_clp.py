
"""
Verifica a tag booleana 'CommFailureLatched' (Comunicacao/CLP/
Control Word) em todas as estacoes e lista quais estao em 1 (True).

Alvo: Ignition 8.1 / Jython 2.7 - Script Console, Gateway Event ou botao
Perspective. NAO roda com o Python 3.14 local - depende do modulo `system`,
que so existe dentro da JVM do Ignition.

Caminho validado (STN-0001):
  [example_provider]Sites/Region/Stations/<CODIGO>/Comunicacao/CLP/
  Control Word/CommFailureLatched
"""

import os
import system


# ---------------------------------------------------------------------------
# Configuracao
# ---------------------------------------------------------------------------

PROVIDER = "example_provider"
BASE = "Sites/Region/Stations"
SUBCAMINHO = "Comms/PLC/ControlWord/CommFailureLatched"

# Prefixo usado para reconhecer pastas de estacao dentro de Estacoes/,
# ignorando qualquer outra coisa que exista ali (UDTs de referencia etc.).
PREFIXO_CODIGO = "STN-"

NOME_SAIDA = "falha_comunicacao_clp.csv"

logger = system.util.getLogger("tagreset.scan")


# ---------------------------------------------------------------------------
# Leitura
# ---------------------------------------------------------------------------

def listar_estacoes():
    """Codigos de pasta em Estacoes/ (ex.: STN-0001), sem assumir range fixo."""
    caminho = "[%s]%s" % (PROVIDER, BASE)
    res = system.tag.browse(caminho)
    nomes = [str(r["name"]) for r in res.getResults()]
    return sorted([n for n in nomes if n.upper().startswith(PREFIXO_CODIGO)])


def path_tag(codigo):
    return "[%s]%s/%s/%s" % (PROVIDER, BASE, codigo, SUBCAMINHO)


def _valor(qv):
    """Valor de um QualifiedValue, ou None se a qualidade for ruim."""
    if qv is None or not qv.quality.isGood():
        return None
    return qv.value


def checar_falha_comunicacao():
    """Le a tag em todas as estacoes numa unica chamada em lote.

    Devolve lista de dicts {codigo, valor, qualidade}.
    """
    codigos = listar_estacoes()
    paths = [path_tag(c) for c in codigos]

    valores = system.tag.readBlocking(paths)

    linhas = []
    for codigo, qv in zip(codigos, valores):
        linhas.append({
            "codigo": codigo,
            "valor": _valor(qv),
            "qualidade": str(qv.quality) if qv is not None else "N/A",
        })
    return linhas


def estacoes_com_falha(linhas=None):
    """So as estacoes com a tag em 1/True."""
    linhas = linhas if linhas is not None else checar_falha_comunicacao()
    return [l for l in linhas if l["valor"] in (True, 1)]


# ---------------------------------------------------------------------------
# Exportacao
# ---------------------------------------------------------------------------

def dir_usuario():
    """Home do usuario que roda a JVM (Designer ou Gateway)."""
    try:
        from java.lang import System as JSystem
        home = JSystem.getProperty("user.home")
        if home:
            return home
    except Exception, e:
        logger.debug("user.home indisponivel: %s" % e)
    return os.path.expanduser("~")


def exportar_csv(caminho=None):
    caminho = caminho or os.path.join(dir_usuario(), "resultados", NOME_SAIDA)

    linhas = checar_falha_comunicacao()
    cabecalho = ["codigo", "valor", "qualidade"]
    dados = [[l["codigo"], l["valor"], l["qualidade"]] for l in linhas]
    ds = system.dataset.toDataSet(cabecalho, dados)

    pasta = os.path.dirname(caminho)
    if pasta and not os.path.exists(pasta):
        os.makedirs(pasta)
    system.file.writeFile(caminho, system.dataset.toCSV(ds, True, False))

    logger.info("Exportado %d estacoes (%d com falha de comunicacao)" % (
        len(linhas), len(estacoes_com_falha(linhas))))
    return caminho


# ---------------------------------------------------------------------------
# Execucao direta no Script Console
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    linhas = checar_falha_comunicacao()
    com_falha = estacoes_com_falha(linhas)
    ruins = [l for l in linhas if l["qualidade"] != "Good"]

    print "Base: [%s]%s" % (PROVIDER, BASE)
    print "Estacoes verificadas: %d" % len(linhas)
    print "Com falha de comunicacao (valor=1): %d" % len(com_falha)
    print

    for l in com_falha:
        print "  %s" % l["codigo"]

    if ruins:
        print
        print "Qualidade ruim / tag nao encontrada: %d" % len(ruins)
        for l in ruins[:20]:
            print "  %-14s qualidade=%s" % (l["codigo"], l["qualidade"])
        if len(ruins) > 20:
            print "  ... e mais %d" % (len(ruins) - 20)
