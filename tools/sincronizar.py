#!/usr/bin/env python3
"""Sincroniza os arquivos derivados do catálogo com o data.json.

Roda sem argumentos, de qualquer pasta (acha a raiz do repositório pelo próprio
caminho do arquivo; funciona também no Pydroid/Termux).

O que faz, nesta ordem:
  1. regenera dados/catalogo.csv e dados/catalogo.jsonl a partir do data.json;
  2. reescreve nas páginas estáticas (catalogo/*.html) e no llms-full.txt, para cada
     item: nome, descrição, link (com o aviso de estado do link), nota sobre o link,
     relações (complementa, usado em sequência com, alternativas), licença e estado
     da licença; remove os itens que saíram do data.json; refaz a lista JSON-LD de
     cada página e as contagens por eixo;
  3. atualiza o total de itens, a contagem de "licença verificada na fonte" e a data
     "Dados de ..." em index.html (bloco sem JavaScript), llms.txt, llms-full.txt e
     catalogo/index.html;
  4. confere tudo de novo e mostra quantas divergências restam (código de saída 1
     se sobrar alguma).

A data "Dados de ..." é a maior data de leitura de licença (campo ld) do data.json,
para o resultado não mudar de um dia para o outro sem mudança nos dados.

Mantém o fim de linha (CRLF ou LF) que o dados/catalogo.csv já tem. Não mexe em: sw.js (depois de mudar dados, subir a versão do cache lá), fichas.json,
potencial.json, chains.json, fontes.json, cadeias.html e cobertura.html. Também não
cria itens novos nas páginas estáticas: se o data.json tiver um item que não está nelas,
a ferramenta para e avisa. Campos de relação e a nota sobre o link, ela cria na ordem
em que aparecem nas páginas.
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
SITE = 'https://projetoindustrial.github.io/umi/'
SUF = {'ok': ' (link conferido)', 'proposta': ' (endereço proposto por busca externa, ainda não aberto)'}
SEM = {'sem': '— (link não localizado)', 'justificada': '— (sem página própria (proposta))'}


def esc(s):
    return html.escape(s, quote=True)


def ler(p):
    return (RAIZ / p).read_text(encoding='utf-8')


def carregar():
    return json.loads(ler('data.json'))


def paginas():
    return sorted(glob.glob(str(RAIZ / 'catalogo' / '*.html')))


def rel(f):
    return str(Path(f).relative_to(RAIZ)).replace('\\', '/')


def link_dd(x):
    u = x.get('u') or ''
    if u:
        if x['us'] not in SUF:
            sys.exit('Estado de link sem texto-modelo para %s: %s' % (x['i'], x['us']))
        return '<a href="%s" rel="noopener">%s</a>%s' % (esc(u), esc(u), SUF[x['us']])
    if x['us'] not in SEM:
        sys.exit('Item sem URL e com estado de link %s: %s' % (x['us'], x['i']))
    return SEM[x['us']]


def link_txt(x):
    u = x.get('u') or ''
    return (u + SUF[x['us']]) if u else SEM[x['us']]


def estado_atual():
    """texto de licença/estado que as páginas e o llms-full têm hoje, por item"""
    H, L = {}, {}
    for f in paginas():
        h = Path(f).read_text(encoding='utf-8')
        for m in re.finditer(r'<article id="(UMI-\d+)">(.*?)</article>', h, re.S):
            a = m.group(2)
            l = re.search(r'<dt>Licença \(texto da planilha\)</dt><dd>(.*?)</dd>', a, re.S)
            e = re.search(r'<dt>Estado da licença</dt><dd>(.*?)</dd>', a, re.S)
            H[m.group(1)] = (l.group(1) if l else None, e.group(1) if e else None)
    for m in re.finditer(r'## (UMI-\d+) ·.*?\nEixo:.*?Licença: (.*?) \[([^\]]*)\] \| Link:', ler('llms-full.txt'), re.S):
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


def csv_e_jsonl(D):
    s = io.StringIO()
    w = csv.writer(s, lineterminator='\r\n')
    w.writerow(COLS)
    for x in D:
        w.writerow([json.dumps(x[k], ensure_ascii=False) if isinstance(x.get(k), list) else x.get(k, '') for k in COLS])
    return s.getvalue(), ''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in D)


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


def calcular():
    """devolve {caminho: texto novo} de todos os arquivos derivados e a lista de itens mexidos"""
    D = carregar()
    m = {x['i']: x for x in D}
    H, L = estado_atual()
    th, tl = modelos(D, H, L)
    sem = {x['lc'] for x in D if x['lc'] not in th or x['lc'] not in tl}
    if sem:
        sys.exit('Sem texto-modelo para o estado de licença: %s' % sorted(sem))
    slug_de = {}
    for f in paginas():
        for i in re.findall(r'<article id="(UMI-\d+)">', ler(rel(f))):
            slug_de[i] = Path(f).stem
    REL = (('cp', 'complementa'), ('sc', 'usado em sequência com'), ('al', 'alternativas'))
    ORDEM = ['Marcas', 'Nota sobre o link', 'alternativas', 'complementa', 'usado em sequência com']

    def dd(a2, rotulo, conteudo, i):
        pat = r'<dt>' + re.escape(rotulo) + r'</dt><dd>.*?</dd>'
        tem = re.search(pat, a2, re.S)
        if conteudo:
            novo = '<dt>%s</dt><dd>%s</dd>' % (rotulo, conteudo)
            if tem:
                return re.sub(pat, lambda q: novo, a2, count=1, flags=re.S)
            seguintes = ORDEM[ORDEM.index(rotulo) + 1:]
            for outro in seguintes:
                achou = re.search(r'<dt>' + re.escape(outro) + r'</dt>', a2)
                if achou:
                    return a2[:achou.start()] + novo + a2[achou.start():]
            return a2.replace('</dl>', novo + '</dl>', 1)
        return re.sub(pat, '', a2, count=1, flags=re.S) if tem else a2

    out = {}
    out['dados/catalogo.csv'], out['dados/catalogo.jsonl'] = csv_e_jsonl(D)
    if b'\r\n' not in (RAIZ / 'dados/catalogo.csv').read_bytes()[:3000]:
        out['dados/catalogo.csv'] = out['dados/catalogo.csv'].replace('\r\n', '\n')  # mantém o fim de linha do arquivo
    mexidos = set()
    presentes = set()
    cont = {}
    for f in paginas():
        p = rel(f)
        h0 = ler(p)

        def art(mm):
            i = mm.group(1)
            a = mm.group(2)
            if i not in m:
                mexidos.add(i)
                return ''
            presentes.add(i)
            x = m[i]
            a2 = re.sub(r'<h3>.*?</h3>', lambda q: '<h3>' + esc('%s · %s' % (i, x['n'])) + '</h3>', a, count=1, flags=re.S)
            desc = '<p>' + esc(x['d']) + '</p>' if x['d'] else ''
            a2 = re.sub(r'(</h3>).*?(<dl>)', lambda q: q.group(1) + desc + q.group(2), a2, count=1, flags=re.S)
            a2 = re.sub(r'(<dt>Licença \(texto da planilha\)</dt><dd>).*?(</dd>)', lambda q: q.group(1) + esc(x['l']) + q.group(2), a2, flags=re.S)
            a2 = re.sub(r'(<dt>Estado da licença</dt><dd>).*?(</dd>)', lambda q: q.group(1) + estado(x, th) + q.group(2), a2, flags=re.S)
            a2 = re.sub(r'(<dt>Link</dt><dd>).*?(</dd>)', lambda q: q.group(1) + link_dd(x) + q.group(2), a2, count=1, flags=re.S)
            for campo, rotulo in REL:
                alvo = [k for k in (x.get(campo) or []) if k in m]
                cont_rel = ', '.join('<a href="%s.html#%s">%s</a>' % (slug_de[k], k, esc('%s %s' % (k, m[k]['n']))) for k in alvo)
                a2 = dd(a2, rotulo, cont_rel, i)
            a2 = dd(a2, 'Nota sobre o link', esc(x['un']) if x.get('un') else '', i)
            if a2 != a:
                mexidos.add(i)
            return '<article id="%s">%s</article>' % (i, a2)

        h1 = re.sub(r'<article id="(UMI-\d+)">(.*?)</article>\n?', lambda mm: (art(mm) + ('\n' if mm.group(0).endswith('\n') else '')) if mm.group(1) in m else (art(mm)), h0, flags=re.S)
        ids = re.findall(r'<article id="(UMI-\d+)">', h1)
        slug = Path(f).stem
        # lista JSON-LD
        def ld(mm):
            j = json.loads(mm.group(1))
            j['numberOfItems'] = len(ids)
            j['itemListElement'] = [{'@type': 'ListItem', 'position': k + 1, 'name': m[i]['n'],
                                     'url': m[i]['u'] or '%scatalogo/%s.html#%s' % (SITE, slug, i)} for k, i in enumerate(ids)]
            return '<script type="application/ld+json">' + json.dumps(j, ensure_ascii=False) + '</script>'
        h1 = re.sub(r'<script type="application/ld\+json">(.*?)</script>', ld, h1, count=1, flags=re.S)
        h1 = re.sub(r'(<p class="mut">)\d+( itens neste eixo\.</p>)', lambda q: q.group(1) + str(len(ids)) + q.group(2), h1, count=1)
        cont[slug] = len(ids)
        out[p] = h1
    faltam = sorted(set(m) - presentes)
    if faltam:
        sys.exit('Itens do data.json que não estão nas páginas estáticas (a ferramenta não cria itens): %s' % ', '.join(faltam[:10]))
    total = len(D)
    eixos = len({x['e'] for x in D})
    nv = sum(1 for x in D if x['lc'] == 'verificada')
    data = data_dos_dados(D)

    def totais(s):
        s = re.sub(r'\d+( itens catalogados)', lambda q: str(total) + q.group(1), s)
        s = re.sub(r'\d+( itens em )\d+( eixos)', lambda q: str(total) + q.group(1) + str(eixos) + q.group(2), s)
        s = re.sub(r'(— )\d+( itens</h2>)', lambda q: q.group(1) + str(total) + q.group(2), s)
        s = re.sub(r'(verificada na fonte em )\d+', r'\g<1>%d' % nv, s)
        s = re.sub(r'(verificada na fonte"? \()\d+( itens\))', r'\g<1>%d\2' % nv, s)
        if data:
            s = re.sub(r'Dados de \d\d/\d\d/\d{4}', 'Dados de ' + data, s)
        return s

    ci = totais(ler('catalogo/index.html'))
    ci = re.sub(r'(<a href="([^"]+)\.html">[^<]*</a> — )\d+( itens</li>)', lambda q: q.group(1) + str(cont.get(q.group(2), 0)) + q.group(3), ci)
    out['catalogo/index.html'] = ci
    # llms-full.txt, bloco a bloco
    t = ler('llms-full.txt')
    partes = re.split(r'(?m)^(?=## UMI-)', t)
    novo = [partes[0]]
    for b in partes[1:]:
        i = re.match(r'## (UMI-\d+) ·', b).group(1)
        if i not in m:
            continue
        x = m[i]
        ln = b.split('\n')
        ln[0] = '## %s · %s' % (i, x['n'])
        ln[1] = re.sub(r'Licença: .*? \[[^\]]*\] \| Link: .*$', lambda q: 'Licença: %s [%s] | Link: %s' % (x['l'], tl[x['lc']], link_txt(x)), ln[1])
        if x['d']:
            ln[2] = x['d']
        novo.append('\n'.join(ln))
    out['llms-full.txt'] = totais(''.join(novo))
    for p in ('index.html', 'llms.txt'):
        out[p] = totais(ler(p))
    return out, sorted(mexidos)


def divergencias():
    out, mexidos = calcular()
    return [p for p, t in out.items() if (RAIZ / p).read_bytes() != t.encode('utf-8')], mexidos


def main():
    antes, mex = divergencias()
    out, mexidos = calcular()
    mudou = []
    for p, t in out.items():
        f = RAIZ / p
        if f.read_bytes() != t.encode('utf-8'):
            f.write_bytes(t.encode('utf-8'))
            mudou.append(p)
    depois, _ = divergencias()
    D = carregar()
    print('Arquivos fora de sincronia antes: %d | itens mexidos nas páginas: %d | total: %d | licença verificada na fonte: %d | dados de %s'
          % (len(antes), len(mexidos), len(D), sum(1 for x in D if x['lc'] == 'verificada'), data_dos_dados(D)))
    print('Arquivos alterados:', ', '.join(mudou) if mudou else 'nenhum (já estava em dia)')
    print('Arquivos fora de sincronia depois: %d' % len(depois))
    if depois:
        print('Restam:', ', '.join(depois[:20]))
        sys.exit(1)


if __name__ == '__main__':
    main()
