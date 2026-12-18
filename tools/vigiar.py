#!/usr/bin/env python3
"""Vigia do catálogo: confere, sem alterar nada, se os links e as licenças do data.json
continuam valendo.

Roda sem argumentos, de qualquer pasta (acha a raiz do repositório pelo próprio caminho
do arquivo). Usa o token do GitHub se houver na variável GITHUB_TOKEN ou GH_TOKEN; sem
token funciona, mas o limite da API é baixo e o vigia avisa quando o atinge.

O que confere:
  - Itens com repositório no GitHub: se o repositório ainda existe, se foi renomeado ou
    movido, se foi arquivado e, nos itens com licença verificada, se a licença que o
    GitHub detecta ainda é a registrada.
  - Itens com outro endereço: se a página ainda abre. Só 404 e 410 contam como link
    quebrado; qualquer outra falha (bloqueio, tempo esgotado, 403, 429, erro de rede)
    fica como "inconclusiva", para não dar alarme falso.

O que não faz: não muda data.json nem nenhum arquivo do catálogo. Quem decide e edita é
uma pessoa. A licença só é comparada nos itens do GitHub; bases de dados hospedadas em
outros sites (Zenodo, Kaggle, Mendeley) têm o link conferido, mas a licença não.

Achados que uma pessoa já viu e decidiu manter (por exemplo, um repositório arquivado que
continua útil) ficam em tools/vigia/conhecidos.json e deixam de ser relatados.

Saída: pasta vigia_saida/ (fora do git) com relatorio.json e relatorio.md; se houver
problemas, cria também o arquivo vigia_saida/ha_problemas, que o workflow usa para abrir
ou atualizar uma issue. Variáveis opcionais: VIGIA_SO_GITHUB=1 (pula os sites que não são
do GitHub), VIGIA_FALHAR=1 (termina com código 1 se houver problemas).
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / 'vigia_saida'
TOKEN = os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN')
SO_GITHUB = os.environ.get('VIGIA_SO_GITHUB') == '1'
UA = 'umi-vigia (+https://github.com/projetoindustrial/umi)'
PROBLEMAS = ('repo_inexistente', 'link_quebrado', 'renomeado', 'arquivado', 'licenca_mudou')


class LimiteAPI(Exception):
    pass


def gh(caminho):
    """GET na API do GitHub; devolve (status, json). Tenta de novo uma vez se der erro de rede."""
    cab = {'Accept': 'application/vnd.github+json', 'User-Agent': UA}
    if TOKEN:
        cab['Authorization'] = 'Bearer ' + TOKEN
    for tentativa in (0, 1):
        try:
            with urllib.request.urlopen(urllib.request.Request('https://api.github.com' + caminho, headers=cab), timeout=25) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and e.headers.get('X-RateLimit-Remaining') == '0':
                raise LimiteAPI()
            if e.code >= 500 and tentativa == 0:
                time.sleep(2)
                continue
            return e.code, {}
        except Exception:
            if tentativa == 0:
                time.sleep(2)
                continue
            return 0, {}
    return 0, {}


def status_http(url):
    """'ok', 'quebrado' (404/410) ou 'inconclusivo' (qualquer outra coisa)."""
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,*/*'})
        with urllib.request.urlopen(req, timeout=20) as r:
            return 'ok' if r.status < 400 else 'inconclusivo'
    except urllib.error.HTTPError as e:
        return 'quebrado' if e.code in (404, 410) else 'inconclusivo'
    except Exception:
        return 'inconclusivo'


def norm_lic(s):
    """Normaliza o nome de uma licença para comparar: minúsculas, hífens, sem -or-later/-only."""
    s = (s or '').strip().lower().replace(' ', '-')
    return re.sub(r'(-or-later|-only|\+)$', '', s)


def familia_e_versao(s):
    """'bsd-3-clause' -> ('bsd', '3'); 'gpl-3.0' -> ('gpl', '3'); 'mit' -> ('mit', '')."""
    n = norm_lic(s)
    fam = re.sub(r'-?\d[\d.]*(-clause)?$', '', n)
    v = re.search(r'\d[\d.]*', n)
    return fam, (v.group(0).rstrip('.0') if v else '')


def licenca_diferente(registrada, detectada):
    """Só chama de diferente se a família mudou ou se as duas trazem versão e as versões diferem
    (assim 'BSD' registrado e 'BSD-3-Clause' detectado não dá alarme)."""
    fr, vr = familia_e_versao(registrada)
    fd, vd = familia_e_versao(detectada)
    if fr != fd:
        return True
    return bool(vr and vd and vr != vd)


def licenca_registrada(x):
    return norm_lic(x['l'].split(' (')[0])


def repo_do_item(x):
    m = re.match(r'https?://(?:www\.)?github\.com/([^/\s#?;]+)/([^/\s#?;]+)', x.get('u') or '')
    return (m.group(1), re.sub(r'\.git$', '', m.group(2))) if m else None


def checar_github(x, dono, repo):
    ach = []
    s, j = gh('/repos/%s/%s' % (dono, repo))
    if s == 404:
        return [('repo_inexistente', 'o repositório %s/%s não existe (404)' % (dono, repo))]
    if s != 200:
        return [('inconclusivo', 'a API respondeu %s' % s)]
    if j.get('full_name', '').lower() != ('%s/%s' % (dono, repo)).lower():
        ach.append(('renomeado', 'agora é %s (%s)' % (j['full_name'], j['html_url'])))
    if j.get('archived'):
        ach.append(('arquivado', 'o repositório foi arquivado'))
    sl, lj = gh('/repos/%s/license' % j['full_name'])
    spdx = ((lj.get('license') or {}).get('spdx_id') or '') if sl == 200 else ''
    if x['lc'] == 'verificada' and sl in (200, 404):
        if sl == 404:
            ach.append(('licenca_nao_detectada', 'registrada como %s; o GitHub não detecta arquivo de licença (pode ter sido lida em outro lugar)' % x['l'].split(' (')[0]))
        elif spdx and spdx != 'NOASSERTION' and licenca_diferente(x['l'].split(' (')[0], spdx):
            ach.append(('licenca_mudou', 'estava como %s e o GitHub detecta %s' % (x['l'].split(' (')[0], spdx)))
    elif x['lc'] in ('a_confirmar', 'triagem', 'nao_localizada', 'sem_fonte') and spdx and spdx != 'NOASSERTION':
        ach.append(('licenca_disponivel', 'o GitHub detecta %s; o catálogo ainda não tem a licença verificada' % spdx))
    return ach


# sites que devolvem 404 a robôs, confirmado abrindo a página no navegador (FDA, 18/12/2026)
BLOQUEIA_ROBO_COM_404 = {'www.fda.gov'}


def checar_item(x):
    if repo_do_item(x):
        try:
            return checar_github(x, *repo_do_item(x))
        except LimiteAPI:
            return [('limite_api', 'o limite da API do GitHub foi atingido')]
    if SO_GITHUB:
        return []
    r = status_http(x['u'])
    if r == 'quebrado' and urllib.parse.urlparse(x['u']).hostname in BLOQUEIA_ROBO_COM_404:
        r = 'inconclusivo'  # esses sites respondem 404 a robôs mesmo com a página no ar
    if r == 'quebrado':
        return [('link_quebrado', 'a página respondeu 404/410')]
    if r == 'inconclusivo':
        return [('inconclusivo', 'não foi possível confirmar (bloqueio, tempo esgotado ou erro de rede)')]
    if x['us'] == 'proposta':
        return [('proposta_abre', 'o endereço proposto abre; pode virar link conferido depois de olhar a página')]
    return []


def carregar_conhecidos():
    """Achados já vistos por uma pessoa (tools/vigia/conhecidos.json) não voltam a ser relatados,
    para a issue semanal não repetir o que já se sabe."""
    f = RAIZ / 'tools' / 'vigia' / 'conhecidos.json'
    try:
        return {(c['i'], c['tipo']) for c in json.loads(f.read_text(encoding='utf-8'))}
    except Exception:
        return set()


def montar_md(rel):
    t = ['# Vigia do UMI: %s' % rel['data'], '',
         'Itens vistos: %(itens)d | com endereço: %(com_endereco)d | problemas: %(problemas)d | informativos: %(informativos)d | inconclusivos: %(inconclusivos)d' % rel['resumo'], '']
    nomes = {'repo_inexistente': 'Repositório que não existe mais', 'link_quebrado': 'Link quebrado (404/410)', 'renomeado': 'Repositório renomeado ou movido',
             'arquivado': 'Repositório arquivado', 'licenca_mudou': 'Licença diferente da registrada',
             'licenca_disponivel': 'Licença detectada num item ainda não verificado', 'licenca_nao_detectada': 'Licença verificada que o GitHub não detecta', 'proposta_abre': 'Link proposto que abre',
             'limite_api': 'Limite da API atingido (resultado parcial)'}
    for tipo, titulo in nomes.items():
        L = [a for a in rel['achados'] if a['tipo'] == tipo]
        if L:
            t += ['## %s (%d)' % (titulo, len(L)), ''] + ['- %s %s: %s' % (a['i'], a['n'], a['detalhe']) for a in L] + ['']
    if not any(a['tipo'] in nomes for a in rel['achados']):
        t += ['Nada a relatar.', '']
    t += ['Este relatório não altera o catálogo; a decisão e a edição do `data.json` são de uma pessoa (e, depois, `python3 tools/sincronizar.py`).']
    return '\n'.join(t) + '\n'


def main():
    D = json.loads((RAIZ / 'data.json').read_text(encoding='utf-8'))
    itens = [x for x in D if x.get('u')]
    achados = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for x, res in zip(itens, ex.map(checar_item, itens)):
            for tipo, det in res:
                achados.append({'i': x['i'], 'n': x['n'], 'tipo': tipo, 'detalhe': det, 'u': x['u']})
    conhecidos = carregar_conhecidos()
    achados = [a for a in achados if (a['i'], a['tipo']) not in conhecidos]
    achados.sort(key=lambda a: (a['tipo'], a['i']))
    inc = sum(1 for a in achados if a['tipo'] == 'inconclusivo')
    prob = sum(1 for a in achados if a['tipo'] in PROBLEMAS)
    info = sum(1 for a in achados if a['tipo'] not in PROBLEMAS and a['tipo'] != 'inconclusivo')
    rel = {'data': datetime.date.today().isoformat(), 'resumo': {'itens': len(D), 'com_endereco': len(itens), 'problemas': prob, 'informativos': info, 'inconclusivos': inc}, 'achados': achados}
    SAIDA.mkdir(exist_ok=True)
    (SAIDA / 'relatorio.json').write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding='utf-8')
    (SAIDA / 'relatorio.md').write_text(montar_md(rel), encoding='utf-8')
    marcador = SAIDA / 'ha_problemas'
    if prob:
        marcador.write_text(str(prob), encoding='utf-8')
    elif marcador.exists():
        marcador.unlink()
    print('Vigia %s: %d itens, %d com endereço | problemas %d | informativos %d | inconclusivos %d' % (rel['data'], len(D), len(itens), prob, info, inc))
    print('Relatório em', SAIDA / 'relatorio.md')
    if prob and os.environ.get('VIGIA_FALHAR') == '1':
        sys.exit(1)


if __name__ == '__main__':
    main()
