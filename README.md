# scada-comm-failure-reset

Scripts Jython (Ignition 8.1, Script Console) para diagnosticar e resetar uma
tag booleana de falha de comunicação em uma frota de estações remotas.
Os nomes de provider, pastas e estações são exemplos fictícios: ajuste as
constantes do topo de cada arquivo para a sua instalação.

## Contexto

A tag de falha é do tipo `derived`: o getter lê o bit 11 de um Control Word
real do CLP (`.../Internal/Buffer/CW_1_2`) e o setter escreve de volta no mesmo
Control Word. `writeBlocking` na tag derivada já aciona o setter, sem precisar
manipular o Control Word diretamente.

## Scripts

- `scripts/falha_comunicacao_clp.py` varre a frota e classifica cada estação
  pelo estado da tag, antes de qualquer reset. Só lê.
- `scripts/resetar_falha_comunicacao.py` zera a tag numa lista de estações e
  registra o valor antes e depois de cada escrita. **Dry-run por padrão**: só
  escreve com `dry_run=False`. Depois de escrever, confere se o CLP manteve o
  valor ou o recalculou (`verificar_persistencia`).

## Uso

Cole o arquivo no Script Console do Ignition e chame a função de entrada.
Não roda fora do Ignition: depende do módulo `system`.

```python
resetar(["STN-0001", "STN-0002"])                  # só lê e reporta
resetar(["STN-0001", "STN-0002"], dry_run=False)   # escreve de verdade
```

Boa prática usada na operação real: resetar só estações com comunicação
confirmada, e validar numa estação antes de ampliar a lista.
