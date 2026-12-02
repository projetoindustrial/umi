#!/usr/bin/env python3
"""Sincroniza os arquivos derivados do catálogo com o data.json.

Roda sem argumentos, de qualquer pasta (acha a raiz do repositório pelo próprio
caminho do arquivo; funciona também no Pydroid/Termux).

O que faz, nesta ordem:
  1. regenera dados/catalogo.csv e dados/catalogo.jsonl a partir do data.json;
  2. reescreve, nas páginas estáticas (catalogo/*.html) e no llms-full.txt, o texto
     da licença e o estado da licença dos itens que não batem com o data.json;
  3. atualiza as contagens de "licença verificada na fonte" e a data "Dados de ..."
     em index.html (bloco sem JavaScript), llms.txt e llms-full.txt;
  4. confere tudo de novo e mostra quantas divergências restam (código de saída 1
     se sobrar alguma).

A data "Dados de ..." é a maior data de leitura de licença (campo ld) do data.json,
para o resultado não mudar de um dia para o outro sem mudança nos dados.

Não mexe em: sw.js (depois de mudar dados, subir a versão do cache lá), fichas.json,
chains.json, fontes.json, cadeias.html e cobertura.html.
"""
import csv
import glob
import html
import io
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COLS = ['i', 'n', 'e', 't', 'tc', 'd', 'l', 'lc', 'ld', 'u', 'us', 'un', 'c', 'nc', 'a', 'r', 'al', 'cp', 'sc']


def esc(s):
    return html.escape(s, quote=True)


def ler(p):
    return (RAIZ / p).read_text(encoding='utf-8')


def gravar(p, texto, newline=None):
    """grava só se o conteúdo mudou; devolve True se mudou"""
    f = RAIZ / p
    novo = texto.encode('utf-8')
    if f.exists() and f.read_bytes() == novo:
        return False
    f.write_bytes(novo)
    return True


def carregar():
    return json.loads(ler('data.json'))


def paginas():
    return sorted(glob.glob(str(RAIZ / 'catalogo' / '*.html')))


def estado_atual():
    """lê o que as páginas estáticas e o llms-full dizem hoje, por item"""
    H, L = {}, {}
    for f in paginas():
        h = Path(f).read_text(encoding='utf-8')
        for m in re.finditer(r'<article id="(UMI-\d+)">(.*?)</article>', h, re.S):
            a = m.group(2)
            l = re.search(r'<dt>Licença \(texto da planilha\)</dt><dd>(.*?)</dd>', a, re.S)
            e = re.search(r'<dt>Estado da licença</dt><dd>(.*?)</dd>', a, re.S)
            H[m.group(1)] = (l.group(1) if l else None, e.group(1) if e else None)
    t = ler('llms-full.txt')
    for m in re.finditer(r'## (UMI-\d+) ·.*?\nEixo:.*?Licença: (.*?) \[([^\]]*)\] \| Link:', t, re.S):
        L[m.group(1)] = (m.group(2), m.group(3))
    return H, L


def modelos(D, H, L):
    """texto-modelo de cada estado de licença, tirado de itens que já batem com os dados"""
    th, tl = {}, {}
    for x in D:
        i = x['i']
        if i in H and H[i][0] == esc(x['l']) and H[i][1]:
            th.setdefault(x['lc'], re.sub(r'\(lida em [^)]*\)', '(lida em {ld})', H[i][1]))
        if i in L and L[i][0] == x['l']:
            tl.setdefault(x['lc'], L[i][1])
    return th, tl


def estado(x, th):
    t = th[x['lc']]
    ld = x.get('ld')
    return t.replace('{ld}', ld) if ld else t.replace(' (lida em {ld})', '').replace('{ld}', '')


def divergencias(D=None):
    D = D or carregar()
    H, L = estado_atual()
    th, tl = modelos(D, H, L)
    ruins = []
    for x in D:
        i = x['i']
        if i not in H or (x['l'] and H[i][0] != esc(x['l'])) or H[i][1] != estado(x, th):
            ruins.append(i)
        if i not in L or (x['l'] and L[i][0] != x['l']) or L[i][1] != tl[x['lc']]:
            ruins.append(i + '(llms)')
    return ruins


def csv_e_jsonl(D):
    s = io.StringIO()
    w = csv.writer(s, lineterminator='\r\n')
    w.writerow(COLS)
    for x in D:
        w.writerow([json.dumps(x[k], ensure_ascii=False) if isinstance(x.get(k), list) else x.get(k, '') for k in COLS])
    j = ''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in D)
    return s.getvalue(), j


def data_dos_dados(D):
    ds = []
    for x in D:
        m = re.fullmatch(r'(\d\d)/(\d\d)/(\d{4})', x.get('ld') or '')
        if m:
            ds.append((m.group(3), m.group(2), m.group(1)))
    if not ds:
        return None
    a, m, d = max(ds)
    return f'{d}/{m}/{a}'


def sincronizar():
    D = carregar()
    mudou = []
    c, j = csv_e_jsonl(D)
    for p, t in (('dados/catalogo.csv', c), ('dados/catalogo.jsonl', j)):
        if gravar(p, t):
            mudou.append(p)
    H, L = estado_atual()
    th, tl = modelos(D, H, L)
    sem = {x['lc'] for x in D if x['lc'] not in th or x['lc'] not in tl}
    if sem:
        sys.exit('Sem texto-modelo para o estado de licença: %s (nenhum item atual usa esse estado nas páginas)' % sorted(sem))
    m = {x['i']: x for x in D}
    itens = 0
    for f in paginas():
        h0 = Path(f).read_text(encoding='utf-8')

        def art(mm):
            nonlocal itens
            i = mm.group(1)
            x = m[i]
            a = mm.group(2)
            a2 = re.sub(r'(<dt>Licença \(texto da planilha\)</dt><dd>).*?(</dd>)',
                        lambda q: q.group(1) + esc(x['l']) + q.group(2), a, flags=re.S)
            a2 = re.sub(r'(<dt>Estado da licença</dt><dd>).*?(</dd>)',
                        lambda q: q.group(1) + estado(x, th) + q.group(2), a2, flags=re.S)
            if a2 != a:
                itens += 1
            return '<article id="%s">%s</article>' % (i, a2)

        h1 = re.sub(r'<article id="(UMI-\d+)">(.*?)</article>', art, h0, flags=re.S)
        if h1 != h0:
            gravar(str(Path(f).relative_to(RAIZ)), h1)
            mudou.append(str(Path(f).relative_to(RAIZ)))
    t = ler('llms-full.txt')

    def bloco(mm):
        x = m[mm.group(1)]
        return mm.group(0).replace('Licença: %s [%s]' % (mm.group(2), mm.group(3)),
                                   'Licença: %s [%s]' % (x['l'], tl[x['lc']]), 1)

    t = re.sub(r'## (UMI-\d+) ·.*?\nEixo:.*?Licença: (.*?) \[([^\]]*)\] \| Link:', bloco, t, flags=re.S)
    nv = sum(1 for x in D if x['lc'] == 'verificada')
    data = data_dos_dados(D)

    def contagens(s):
        s = re.sub(r'(verificada na fonte em )\d+', r'\g<1>%d' % nv, s)
        s = re.sub(r'(verificada na fonte"? \()\d+( itens\))', r'\g<1>%d\2' % nv, s)
        if data:
            s = re.sub(r'Dados de \d\d/\d\d/\d{4}', 'Dados de ' + data, s)
        return s

    for p, s in (('llms-full.txt', contagens(t)), ('index.html', contagens(ler('index.html'))), ('llms.txt', contagens(ler('llms.txt')))):
        if gravar(p, s):
            mudou.append(p)
    return D, mudou, itens, nv, data


def main():
    antes = divergencias()
    D, mudou, itens, nv, data = sincronizar()
    depois = divergencias(D)
    print('Divergências antes: %d | itens reescritos nas páginas: %d | licença verificada na fonte: %d | dados de %s' % (len(antes), itens, nv, data))
    print('Arquivos alterados:', ', '.join(mudou) if mudou else 'nenhum (já estava em dia)')
    print('Divergências depois: %d' % len(depois))
    if depois:
        print('Restam:', ', '.join(depois[:20]))
        sys.exit(1)


if __name__ == '__main__':
    main()
