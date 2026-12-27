"""Validação compartilhada pelo gerador local e pelo GitHub Actions."""
import datetime as dt
import json
from pathlib import Path
import sys
import unicodedata
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

CAMPOS = dict(destaques='id tipo titulo', liga='nome nomeCompleto sobre', membros='id nome',
              orientadores='id nome', parceiros='id nome', eventos='id tema',
              congressos='id nome', artigos='id titulo categoria',
              galeria='id titulo albumFotos')
CATEGORIAS = 'epidemiologico revisaoNarrativa relatoCaso dadosPrimarios prontuario revisaoSistematica metaAnalise'.split()
LINKS = 'url logo foto instagram inscricao albumFotos capaFoto link imagem'.split()


def link_valido(valor):
    if not isinstance(valor, str):
        return False
    texto = valor.strip()
    try:
        partes = urlsplit(texto)
        return (partes.scheme in ('http', 'https') and bool(partes.hostname)
                and not any(c.isspace() for c in texto))
    except ValueError:
        return False


def validar(pasta, hoje=None):
    hoje = hoje or dt.datetime.now(ZoneInfo('America/Belem')).date()
    erros, avisos, titulos = [], [], set()
    for nome, campos in CAMPOS.items():
        try:
            doc = json.loads((pasta / (nome + '.json')).read_text(encoding='utf8'))
            if type(doc['schemaVersion']) is not int or doc['schemaVersion'] != 1:
                raise ValueError('schemaVersion deve ser 1')
            valor = doc['conteudo']
            if nome == 'membros':
                if not isinstance(valor, dict) or not all(isinstance(v, list) for v in valor.values()):
                    raise ValueError('esperado objeto com listas de membros')
                valor = [p for lista in valor.values() for p in lista]
            if nome == 'liga':
                if not isinstance(valor, dict):
                    raise ValueError('esperado objeto')
                grupos = [(nome, [valor], campos), ('filiacoes', valor.get('filiacoes', []), 'sigla')]
            else:
                grupos = [(nome, valor, campos)]
        except (OSError, KeyError, ValueError, TypeError) as exc:
            erros.append(f'{nome}: {exc}')
            continue
        for grupo, itens, obrigatorios in grupos:
            if not isinstance(itens, list):
                erros.append(f'{grupo}: esperada lista')
                continue
            vistos = set()
            for i, item in enumerate(itens):
                ref = f'{grupo}[{i}]'
                if not isinstance(item, dict):
                    erros.append(f'{ref}: esperado objeto')
                    continue
                for chave in obrigatorios.split():
                    if not isinstance(item.get(chave), str) or not item[chave].strip():
                        erros.append(f'{ref}: falta {chave}')
                ident = str(item.get('id', item.get('sigla', ''))).strip()
                if ident in vistos:
                    erros.append(f'{ref}: identificador repetido {ident}')
                vistos.add(ident)
                ref += ' ' + ident
                for chave in LINKS:
                    if item.get(chave) not in (None, '') and not link_valido(item[chave]):
                        erros.append(f'{ref}: {chave} deve usar http ou https com host válido')
                datas = {}
                for chave in ('data', 'dataInicio', 'dataFim', 'prazoSubmissao', 'inicio', 'fim'):
                    if item.get(chave) is None:
                        continue
                    try:
                        dia = dt.date.fromisoformat(item[chave])
                        if dia.isoformat() != item[chave]:
                            raise ValueError()
                        datas[chave] = dia
                    except (ValueError, TypeError):
                        erros.append(f'{ref}: {chave} inválida')
                for a, b in [('dataInicio', 'dataFim'), ('inicio', 'fim')]:
                    if a in datas and b in datas and datas[a] > datas[b]:
                        erros.append(f'{ref}: {b} anterior a {a}')
                if nome == 'eventos':
                    dia = datas.get('data')
                    if not dia:
                        avisos.append(f'{ref}: sem data')
                    elif dia.weekday() >= 5:
                        avisos.append(ref + ': ' + ('sábado', 'domingo')[dia.weekday()-5])
                    if item.get('hora') is not None:
                        try:
                            if dt.datetime.strptime(item['hora'], '%H:%M').strftime('%H:%M') != item['hora']:
                                raise ValueError()
                        except (ValueError, TypeError):
                            erros.append(f'{ref}: hora inválida')
                if nome == 'congressos':
                    if datas.get('prazoSubmissao', hoje) < hoje:
                        avisos.append(f'{ref}: prazo encerrado')
                    if datas.get('dataFim', datas.get('dataInicio', hoje)) < hoje:
                        avisos.append(f'{ref}: congresso realizado')
                if nome == 'destaques':
                    if item.get('tipo') not in ('aviso', 'oportunidade', 'leitura'):
                        erros.append(f'{ref}: tipo inválido')
                    if item.get('resumo') is not None and not isinstance(item['resumo'], str):
                        erros.append(f'{ref}: resumo inválido')
                if nome == 'artigos':
                    if item.get('categoria') not in CATEGORIAS:
                        erros.append(f'{ref}: categoria inválida')
                    titulo = unicodedata.normalize('NFD', str(item.get('titulo')).casefold().strip())
                    chave = ''.join(c for c in titulo if not unicodedata.combining(c))
                    if chave in titulos:
                        avisos.append(f'{ref}: título repetido')
                    titulos.add(chave)
    return erros, avisos


def conferir(pasta):
    erros, avisos = validar(pasta)
    for aviso in avisos:
        print('Aviso:', aviso)
    if erros:
        raise SystemExit('\n'.join('Erro: ' + erro for erro in erros))
    print('Conteúdo válido')


if __name__ == '__main__':
    raiz = Path(__file__).resolve().parents[1]
    seed = raiz / 'LanneuContentKit/Sources/LanneuContentKit/Seed'
    conferir(Path(sys.argv[1]) if len(sys.argv) > 1 else seed)
