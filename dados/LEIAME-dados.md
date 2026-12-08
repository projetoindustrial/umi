# Dados abertos — Bancada Industrial

- `catalogo.csv` — uma linha por item, colunas: i, n, e, t, tc, d, l, lc, ld, u, us, un, c, nc, a, r, al, cp, sc.
- `catalogo.jsonl` — os mesmos itens, um objeto JSON por linha.

Gerados a partir do `data.json` do próprio site pelo `tools/sincronizar.py` (ver `tools/LEIAME.md`). Confira licença e atualidade na fonte antes de reutilizar.

## Estado do link (coluna `us`)

- `ok`: o endereço foi aberto e existe.
- `proposta`: endereço proposto por busca externa, ainda não aberto.
- `sem`: link não localizado; o item não tem endereço no catálogo.
- `justificada`: item sem página própria.

## Itens removidos e links corrigidos

`itens_removidos.json` guarda, com a data, os itens retirados do catálogo na higiene de links de 05/12/2026 (o endereço do GitHub citado não existia e nenhuma busca achou projeto correspondente), os itens que ficaram sem endereço por o repositório oficial não ter sido confirmado e os links corrigidos. Cada item removido está inteiro no arquivo, para poder ser restaurado.
