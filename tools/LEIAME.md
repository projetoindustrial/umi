# tools/

## sincronizar.py

Mantém os arquivos derivados do catálogo em dia com o `data.json`. Não pede argumentos (roda direto, inclusive no Pydroid/Termux) e funciona de qualquer pasta.

Quando usar: depois de mudar licença, estado ou texto de itens no `data.json`.

O que faz:

1. Regenera `dados/catalogo.csv` e `dados/catalogo.jsonl`.
2. Reescreve o texto e o estado da licença nas páginas `catalogo/*.html` e no `llms-full.txt` quando não batem com o `data.json`.
3. Atualiza a contagem de "licença verificada na fonte" e a data "Dados de ..." em `index.html` (bloco sem JavaScript), `llms.txt` e `llms-full.txt`. A data é a maior data de leitura de licença (`ld`) do `data.json`.
4. Confere o resultado e imprime quantas divergências restam (saída com código 1 se sobrar alguma).

É idempotente: rodar de novo sem mudar os dados não altera nenhum arquivo.

Limites conhecidos:

- Só trata licença e estado da licença. Mudanças em outros campos dos itens (nome, descrição, eixo) não são reescritas nas páginas estáticas.
- Aproveita o texto-modelo de cada estado que já existe nas páginas; se um estado novo de licença aparecer e nenhum item o usar nas páginas, o script para e avisa.
- Não mexe em `sw.js`. Depois de mudar dados, a versão do cache (`const V=...`) precisa subir à mão.
- Não mexe em `fichas.json`, `chains.json`, `fontes.json`, `cadeias.html` nem `cobertura.html`.
- Foi escrito a partir do formato atual das páginas estáticas (o gerador original não está neste repositório) e conferido contra o `main` de 01/12/2026, onde achou 0 divergências.
