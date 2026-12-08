# tools/

## sincronizar.py

Mantém os arquivos derivados do catálogo em dia com o `data.json`. Não pede argumentos (roda direto, inclusive no Pydroid/Termux) e funciona de qualquer pasta.

Quando usar: depois de mudar licença, estado ou texto de itens no `data.json`.

O que faz:

1. Regenera `dados/catalogo.csv` e `dados/catalogo.jsonl`.
2. Reescreve nas páginas `catalogo/*.html` e no `llms-full.txt`, para cada item, nome, descrição, link (com o aviso de estado do link), nota sobre o link, relações (complementa, usado em sequência com, alternativas), licença e estado da licença; remove os itens que saíram do `data.json`; refaz a lista JSON-LD de cada página e as contagens por eixo.
3. Atualiza o total de itens, a contagem de "licença verificada na fonte" e a data "Dados de ..." em `index.html` (bloco sem JavaScript), `llms.txt`, `llms-full.txt` e `catalogo/index.html`. A data é a maior data de leitura de licença (`ld`) do `data.json`.
4. Confere o resultado e imprime quantas divergências restam (saída com código 1 se sobrar alguma).

É idempotente: rodar de novo sem mudar os dados não altera nenhum arquivo.

Limites conhecidos:

- Não cria itens novos nas páginas estáticas: se o `data.json` tiver um item que não está nelas, para e avisa. Remover itens, mudar campos e criar relações ou nota de link, ela faz.
- Só trata os campos listados acima. Mudanças em tipo, técnica/área ou marcas de um item não são reescritas nas páginas.
- Não mexe em `sw.js`. Depois de mudar dados, a versão do cache (`const V=...`) precisa subir à mão.
- Não mexe em `fichas.json`, `potencial.json`, `chains.json`, `fontes.json`, `cadeias.html` nem `cobertura.html`. Se um item removido aparecer nas cadeias ou nas fichas, isso é ajustado à mão.
- Foi escrito a partir do formato atual das páginas estáticas (o gerador original não está neste repositório) e conferido contra os arquivos do `main` de 05/12/2026, onde achou 0 divergências.
