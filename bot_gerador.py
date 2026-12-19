# -*- coding: utf-8 -*-
"""Bot unificado: módulo principal (Gerador de Bots) + módulo Palavra do Dia.

As duas funcionalidades ficam separadas por seções: PALAVRA DO DIA e
GERADOR DE BOTS. Ambos usam uma única conexão Discord e um único token.
"""
import asyncio
import copy
import hashlib
import html
import importlib.util
import io
import json
import os
import random
import re
import time
import unicodedata
import zipfile
from datetime import date, datetime, timedelta
from typing import Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones
import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks
import ast
import asyncio
import io
import json
import logging
import os
import re
import sys
import time
import traceback
import zipfile
from dataclasses import dataclass
from datetime import datetime
import discord
import requests
from discord.ext import commands


# ======================== BOT UNIFICADO ========================
intents = discord.Intents.default()
intents.message_content = True

class BotUnificado(commands.Bot):
    async def setup_hook(self):
        self.add_view(PainelView())
        self.add_view(OuvirView())
        self.add_view(OracaoView())
        await self.tree.sync()
        verificar_horario.start()

bot = BotUnificado(command_prefix=PREFIXO, intents=intents, help_command=None)
client = bot
tree = bot.tree

# ----------------------------------------------------------------- CONFIG ---
CANAL_VERSICULO = "palavra-do-dia"
CANAL_CONFIG = "configuração-palavra"
CANAL_ORACAO = "pedidos-de-oração"
ARQUIVO_CONFIG = "config_palavra.json"
DIR_BIBLIAS = "biblias"
DIR_AUDIO = "audio_cache"

AUTO_BAIXAR = True       # baixa a Bíblia local das traduções usadas ao iniciar
MAX_ENVIOS = 12          # máximo de horários por dia
MAX_DATAS = 20           # máximo de datas personalizadas
TOLERANCIA_MIN = 10      # se o bot estava fora do ar, ainda envia até X min depois
MAX_HISTORICO = 300      # versículos lembrados para não repetir
MAX_MSGS = 40            # mensagens lembradas para o botão "Ouvir"
MAX_ORACOES = 300        # pedidos de oração lembrados
MAX_PAGINAS = 6          # máximo de mensagens para um capítulo longo
AUDIO_MAX_CHARS = 15000  # texto máximo lido em um áudio
HEADERS = {"User-Agent": "bot-palavra/3.0"}

PADRAO = {
    "fuso": "America/Sao_Paulo",
    "livro": "todos",              # todos | AT | NT | código de livro (ex: PSA)
    "traducao": "ARA",
    "ativo": True,
    "cargo_id": None,
    "envios": [
        {"id": 1, "hora": "08:00", "livro": None, "traducao": None,
         "ultimo_envio": None}
    ],
    "prox_id": 2,
    "canal_envio_id": None,
    "canal_config_id": None,
    "painel_canal_id": None,
    "painel_msg_id": None,
    # aparência
    "titulo": "📖 Palavra do Dia",
    "saudacao": "",
    "reacao": "🙏",
    "formato": "embed",            # embed | texto
    "evitar_repetir": True,
    "historico": [],
    # áudio
    "audio_modo": "botao",         # desligado | anexo | botao
    "voz": "pt-BR-AntonioNeural",
    "velocidade": 0,               # -30 a +30 (%)
    "audio_ler_ref": True,
    "msgs": {},                    # mensagens com botão "Ouvir"
    # extras
    "modo": "aleatorio",           # aleatorio | plano
    "plano_prox": None,            # ["JHN", 5]
    "thread_auto": False,
    "datas_especiais": True,
    "datas_custom": [],
    "alerta_falha": True,
    "oracao_ativo": True,
    "oracao_canal_id": None,
    "oracoes": {},
}

TRADUCOES = {
    "ARA": "Almeida Revista e Atualizada (1993)",
    "NVIPT": "Nova Versão Internacional",
    "OL": "O Livro",
    "KJV": "King James Version (inglês)",
    "WEB": "World English Bible (inglês)",
}
IDIOMA = {"ARA": "pt", "NVIPT": "pt", "OL": "pt", "KJV": "en", "WEB": "en"}
# nomes antigos (versões anteriores do bot) -> novos
ALIAS_TRAD = {"almeida": "ARA", "kjv": "KJV", "web": "WEB", "bbe": "KJV"}

AUDIO_MODOS = {
    "desligado": "🔇 Desligado",
    "anexo": "📎 Anexar mp3 em cada mensagem",
    "botao": "🔊 Botão «Ouvir» na mensagem",
}
VOZES = {  # voz -> (nome, gênero)
    "pt-BR-AntonioNeural": ("Antônio — Brasil (masculina)", "M"),
    "pt-BR-FranciscaNeural": ("Francisca — Brasil (feminina)", "F"),
    "pt-BR-ThalitaMultilingualNeural": ("Thalita — Brasil (feminina)", "F"),
    "pt-PT-DuarteNeural": ("Duarte — Portugal (masculina)", "M"),
    "pt-PT-RaquelNeural": ("Raquel — Portugal (feminina)", "F"),
}
VOZ_INGLES = {"M": "en-US-GuyNeural", "F": "en-US-JennyNeural"}  # p/ KJV e WEB
VELOCIDADES = [
    (-30, "Muito lenta (-30%)"), (-15, "Lenta (-15%)"), (0, "Normal"),
    (15, "Rápida (+15%)"), (30, "Muito rápida (+30%)"),
]

# código da API -> (nome em português, apelidos extras). A ordem é a da Bíblia.
LIVROS = {
    "GEN": ("Gênesis", []), "EXO": ("Êxodo", []), "LEV": ("Levítico", []),
    "NUM": ("Números", []), "DEU": ("Deuteronômio", []), "JOS": ("Josué", []),
    "JDG": ("Juízes", []), "RUT": ("Rute", []), "1SA": ("1 Samuel", []),
    "2SA": ("2 Samuel", []), "1KI": ("1 Reis", []), "2KI": ("2 Reis", []),
    "1CH": ("1 Crônicas", []), "2CH": ("2 Crônicas", []), "EZR": ("Esdras", []),
    "NEH": ("Neemias", []), "EST": ("Ester", []), "JOB": ("Jó", []),
    "PSA": ("Salmos", ["salmo"]), "PRO": ("Provérbios", []),
    "ECC": ("Eclesiastes", []),
    "SNG": ("Cantares", ["cantico dos canticos", "cantares de salomao"]),
    "ISA": ("Isaías", []), "JER": ("Jeremias", []), "LAM": ("Lamentações", []),
    "EZK": ("Ezequiel", []), "DAN": ("Daniel", []), "HOS": ("Oséias", []),
    "JOL": ("Joel", []), "AMO": ("Amós", []), "OBA": ("Obadias", []),
    "JON": ("Jonas", []), "MIC": ("Miquéias", []), "NAM": ("Naum", []),
    "HAB": ("Habacuque", []), "ZEP": ("Sofonias", []), "HAG": ("Ageu", []),
    "ZEC": ("Zacarias", []), "MAL": ("Malaquias", []),
    "MAT": ("Mateus", []), "MRK": ("Marcos", []), "LUK": ("Lucas", []),
    "JHN": ("João", []), "ACT": ("Atos", ["atos dos apostolos"]),
    "ROM": ("Romanos", []), "1CO": ("1 Coríntios", []),
    "2CO": ("2 Coríntios", []), "GAL": ("Gálatas", []), "EPH": ("Efésios", []),
    "PHP": ("Filipenses", []), "COL": ("Colossenses", []),
    "1TH": ("1 Tessalonicenses", []), "2TH": ("2 Tessalonicenses", []),
    "1TI": ("1 Timóteo", []), "2TI": ("2 Timóteo", []), "TIT": ("Tito", []),
    "PHM": ("Filemom", []), "HEB": ("Hebreus", []), "JAS": ("Tiago", []),
    "1PE": ("1 Pedro", []), "2PE": ("2 Pedro", []), "1JN": ("1 João", []),
    "2JN": ("2 João", []), "3JN": ("3 João", []), "JUD": ("Judas", []),
    "REV": ("Apocalipse", []),
}
ORDEM = list(LIVROS)  # 66 códigos, na ordem da Bíblia
ESCOPOS = {"todos", "AT", "NT"}

# número de capítulos de cada livro
_CAPS = [50, 40, 27, 36, 34, 24, 21, 4, 31, 24, 22, 25, 29, 36, 10, 13, 10, 42,
         150, 31, 12, 8, 66, 52, 5, 48, 12, 14, 3, 9, 1, 4, 7, 3, 3, 3, 2, 14, 4,
         28, 16, 24, 21, 28, 16, 16, 13, 6, 6, 4, 4, 5, 3, 6, 4, 3, 1, 13, 5, 5,
         3, 5, 1, 1, 1, 22]
CAPITULOS = dict(zip(ORDEM, _CAPS))


def normalizar(txt: str) -> str:
    """minúsculas, sem acento e sem espaços/pontuação simples (para comparar nomes)."""
    txt = unicodedata.normalize("NFD", txt.lower())
    txt = "".join(c for c in txt if unicodedata.category(c) != "Mn")
    return re.sub(r"[\s\-_.]+", "", txt)


def simplificar(txt: str) -> str:
    """minúsculas e sem acento, mantendo os espaços (para buscar palavras)."""
    txt = unicodedata.normalize("NFD", txt.lower())
    return "".join(c for c in txt if unicodedata.category(c) != "Mn")


INDICE_LIVROS = {}
for _cod, (_nome, _apelidos) in LIVROS.items():
    INDICE_LIVROS[normalizar(_nome)] = _cod
    for _ap in _apelidos:
        INDICE_LIVROS[normalizar(_ap)] = _cod

ATALHOS_LIVRO = {
    "todos": "todos", "todo": "todos", "aleatorio": "todos",
    "at": "AT", "antigotestamento": "AT",
    "nt": "NT", "novotestamento": "NT",
}


def resolver_livro(texto: str):
    """Aceita código, nome em português ou atalho. Retorna None se não achar."""
    if texto in LIVROS or texto in ESCOPOS:
        return texto
    chave = normalizar(texto)
    return ATALHOS_LIVRO.get(chave) or INDICE_LIVROS.get(chave)


def nome_livro_config(valor: str) -> str:
    if valor == "todos":
        return "Bíblia inteira (aleatório)"
    if valor == "AT":
        return "Antigo Testamento"
    if valor == "NT":
        return "Novo Testamento"
    return LIVROS[valor][0]


def cods_escopo(escopo: str) -> list:
    if escopo == "AT":
        return ORDEM[:39]
    if escopo == "NT":
        return ORDEM[39:]
    if escopo in LIVROS:
        return [escopo]
    return ORDEM


def lista_capitulos(escopo: str) -> list:
    return [(cod, n) for cod in cods_escopo(escopo)
            for n in range(1, CAPITULOS[cod] + 1)]


def parse_hora(valor: str):
    """'8:30', '08:30', '7h30', '20h' -> 'HH:MM' (ou None)."""
    m = re.fullmatch(r"\s*(\d{1,2})\s*(?:[:hH]\s*(\d{1,2})?)?\s*", valor or "")
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    return f"{h:02d}:{mi:02d}"


def fuso_valido(nome: str) -> bool:
    try:
        ZoneInfo(nome)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False


def parse_livro_opcional(txt: Optional[str]):
    """'' / 'padrão' -> (True, None) | livro válido -> (True, cod) | (False, None)."""
    txt = (txt or "").strip()
    if txt == "" or normalizar(txt) == "padrao":
        return True, None
    cod = resolver_livro(txt)
    return (cod is not None), cod


def parse_traducao_opcional(txt: Optional[str]):
    txt = (txt or "").strip()
    if txt == "" or normalizar(txt) == "padrao":
        return True, None
    t = ALIAS_TRAD.get(txt.lower(), txt.upper())
    return (t in TRADUCOES), (t if t in TRADUCOES else None)


def parse_referencia(txt: str):
    """'João 3:16', 'Salmos 23:1-3', 'Salmos 23' -> (cod, cap, ini, fim) ou None."""
    m = re.fullmatch(
        r"\s*(.+?)\s+(\d+)(?:\s*[:.,]\s*(\d+)(?:\s*[-–]\s*(\d+))?)?\s*", txt or "")
    if not m:
        return None
    cod = resolver_livro(m.group(1))
    if cod not in LIVROS:
        return None
    cap = int(m.group(2))
    if not 1 <= cap <= CAPITULOS[cod]:
        return None
    ini = int(m.group(3)) if m.group(3) else None
    fim = int(m.group(4)) if m.group(4) else ini
    if ini is not None and fim is not None and fim < ini:
        ini, fim = fim, ini
    return cod, cap, ini, fim


def parse_dia_mes(txt: str):
    m = re.fullmatch(r"\s*(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*", txt or "")
    if not m:
        return None
    dia, mes = int(m.group(1)), int(m.group(2))
    try:
        date(2024, mes, dia)  # 2024 é bissexto: aceita 29/02
    except ValueError:
        return None
    return dia, mes


def sn(valor: bool) -> str:
    return "Sim" if valor else "Não"


# ---------------------------------------------------------- PERSISTÊNCIA ---
def carregar() -> dict:
    if os.path.exists(ARQUIVO_CONFIG):
        with open(ARQUIVO_CONFIG, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def salvar() -> None:
    tmp = ARQUIVO_CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ARQUIVO_CONFIG)


dados = carregar()


def cfg(guild_id: int) -> dict:
    chave = str(guild_id)
    if chave not in dados:
        dados[chave] = copy.deepcopy(PADRAO)
    c = dados[chave]
    for k, v in PADRAO.items():  # garante chaves novas em configs antigas
        if k not in c:
            c[k] = copy.deepcopy(v)
    if "hora" in c:  # migra config da versão 1 (um horário só)
        c["envios"] = [{
            "id": 1, "hora": c.pop("hora"), "livro": None, "traducao": None,
            "ultimo_envio": c.pop("ultimo_envio", None),
        }]
        c["prox_id"] = 2
    if c["traducao"] in ALIAS_TRAD:  # migra nomes de tradução antigos
        c["traducao"] = ALIAS_TRAD[c["traducao"]]
    for e in c["envios"]:
        if e.get("traducao") in ALIAS_TRAD:
            e["traducao"] = ALIAS_TRAD[e["traducao"]]
    return c


def aparar(d: dict, limite: int) -> None:
    """Mantém só os últimos `limite` itens de um dict."""
    while len(d) > limite:
        d.pop(next(iter(d)))


def marcar_se_passou(c: dict, envio: dict) -> None:
    """Se o horário de hoje já passou, só começa a valer amanhã."""
    try:
        agora = datetime.now(ZoneInfo(c["fuso"]))
    except ZoneInfoNotFoundError:
        return
    h, m = map(int, envio["hora"].split(":"))
    if agora.hour * 60 + agora.minute >= h * 60 + m:
        envio["ultimo_envio"] = agora.date().isoformat()
    else:
        envio["ultimo_envio"] = None


def desc_envio(c: dict, e: dict) -> str:
    if e["livro"]:
        livro = nome_livro_config(e["livro"])
    else:
        livro = f"padrão ({nome_livro_config(c['livro'])})"
    extra = f" • {e['traducao']}" if e["traducao"] else ""
    return f"`{e['hora']}` — {livro}{extra}"


def aplicar_envio(c, hora_txt, livro_txt, traducao_txt, envio=None):
    """Cria ou edita um envio. Retorna (ok, mensagem)."""
    hora = parse_hora(hora_txt)
    if hora is None:
        return False, "⚠️ Horário inválido. Exemplos: `08:00`, `7h30`, `20h`."
    ok, livro = parse_livro_opcional(livro_txt)
    if not ok:
        return False, "⚠️ Não reconheci esse livro. Ex: `Salmos`, `João`, `AT`, `NT`."
    ok, traducao = parse_traducao_opcional(traducao_txt)
    if not ok:
        return False, f"⚠️ Tradução inválida. Opções: {', '.join(TRADUCOES)}."
    if any(e is not envio and e["hora"] == hora for e in c["envios"]):
        return False, f"⚠️ Já existe um envio às **{hora}**."
    if envio is None:
        if len(c["envios"]) >= MAX_ENVIOS:
            return False, f"⚠️ Limite de {MAX_ENVIOS} envios por dia atingido."
        envio = {"id": c["prox_id"]}
        c["prox_id"] += 1
        c["envios"].append(envio)
    envio.update(hora=hora, livro=livro, traducao=traducao)
    marcar_se_passou(c, envio)
    salvar()
    return True, f"⏰ Envio salvo: {desc_envio(c, envio)}"


# ------------------------------------------------- TEXTO: HTML / PASSAGEM ---
def limpar_html(txt: str) -> str:
    """O bolls.life devolve o texto em HTML: tira tags e marcações."""
    txt = re.sub(r"<S>.*?</S>", "", txt, flags=re.I | re.S)
    txt = re.sub(r"<br\s*/?>", " ", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", "", txt)
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


def mk_passagem(traducao: str, cod: str, cap: int, itens: list, tipo: str) -> dict:
    """tipo: versiculo (1 verso) | trecho (vários) | capitulo (inteiro)."""
    return {
        "cod": cod, "livro": LIVROS[cod][0], "capitulo": cap,
        "versos": itens, "tipo": tipo, "traducao": traducao,
        "traducao_nome": TRADUCOES.get(traducao, traducao),
    }


def ref_passagem(p: dict) -> str:
    if p["tipo"] == "capitulo":
        return f"{p['livro']} {p['capitulo']}"
    a, b = p["versos"][0][0], p["versos"][-1][0]
    if a == b:
        return f"{p['livro']} {p['capitulo']}:{a}"
    return f"{p['livro']} {p['capitulo']}:{a}-{b}"


def paginar(linhas: list, limite: int) -> list:
    pags, atual = [], ""
    for linha in linhas:
        linha = linha[:limite]
        if atual and len(atual) + 1 + len(linha) > limite:
            pags.append(atual)
            atual = linha
        else:
            atual = f"{atual}\n{linha}" if atual else linha
    if atual:
        pags.append(atual)
    if len(pags) > MAX_PAGINAS:
        pags = pags[:MAX_PAGINAS]
        pags[-1] += "\n… _(a leitura continua na sua Bíblia)_"
    return pags or ["…"]


# --------------------------------------------------- BÍBLIA LOCAL + API ---
_biblias: dict = {}     # traducao -> {cod: {cap: {ver: texto}}}
_indices: dict = {}     # (traducao, escopo) -> [(cod, cap, ver)]
_cache_cap: dict = {}   # (traducao, cod, cap) -> {ver: texto}  (API)


def caminho_local(traducao: str) -> str:
    return os.path.join(DIR_BIBLIAS, f"{traducao}.json")


def carregar_local(traducao: str):
    """Carrega a Bíblia baixada (ou None se não houver)."""
    if traducao in _biblias:
        return _biblias[traducao]
    caminho = caminho_local(traducao)
    if not os.path.exists(caminho):
        return None
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            bruto = json.load(f)
        _biblias[traducao] = {
            cod: {int(cap): {int(v): t for v, t in vs.items()}
                  for cap, vs in caps.items()}
            for cod, caps in bruto.items()
        }
    except Exception as e:
        print(f"[erro] Bíblia local {traducao} inválida: {type(e).__name__}: {e}")
        return None
    return _biblias[traducao]


def indice_local(traducao: str, escopo: str):
    chave = (traducao, escopo)
    if chave in _indices:
        return _indices[chave]
    b = carregar_local(traducao)
    if not b:
        return None
    lista = [(cod, cap, ver) for cod in cods_escopo(escopo) if cod in b
             for cap, vs in b[cod].items() for ver in vs]
    _indices[chave] = lista
    return lista


def _gravar_local(traducao: str, estrutura: dict) -> None:
    os.makedirs(DIR_BIBLIAS, exist_ok=True)
    caminho = caminho_local(traducao)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(estrutura, f, ensure_ascii=False)
    os.replace(tmp, caminho)


async def baixar_biblia_local(traducao: str):
    """Baixa a tradução inteira. Retorna (ok, mensagem)."""
    if traducao not in TRADUCOES:
        return False, "tradução desconhecida"
    base = f"https://bolls.life/static/translations/{traducao}"
    timeout = aiohttp.ClientTimeout(total=300)
    bruto, erros = None, []
    async with aiohttp.ClientSession(timeout=timeout, headers=HEADERS) as s:
        try:
            async with s.get(base + ".json") as r:
                if r.status != 200:
                    raise RuntimeError(f"HTTP {r.status}")
                bruto = await r.json(content_type=None)
        except Exception as e:
            erros.append(f"json: {type(e).__name__}: {e}")
            try:  # plano B: versão zipada
                async with s.get(base + ".zip") as r:
                    if r.status != 200:
                        raise RuntimeError(f"HTTP {r.status}")
                    conteudo = await r.read()
                with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
                    nome = next(n for n in z.namelist() if n.lower().endswith(".json"))
                    bruto = json.loads(z.read(nome).decode("utf-8"))
            except Exception as e2:
                erros.append(f"zip: {type(e2).__name__}: {e2}")
    if bruto is None:
        return False, " | ".join(erros)[:400]
    if isinstance(bruto, dict):
        bruto = bruto.get("verses") or []
    estrutura, n = {}, 0
    for item in bruto:
        try:
            b = int(item["book"])
            cap = int(item["chapter"])
            ver = int(item["verse"])
            texto = limpar_html(item["text"])
        except (KeyError, ValueError, TypeError):
            continue
        if not (1 <= b <= 66) or not texto:
            continue
        estrutura.setdefault(ORDEM[b - 1], {}).setdefault(str(cap), {})[str(ver)] = texto
        n += 1
    if n < 1000:
        exemplo = str(bruto[0])[:150] if bruto else "vazio"
        return False, f"arquivo em formato inesperado ({n} versículos lidos; exemplo: {exemplo})"
    await asyncio.to_thread(_gravar_local, traducao, estrutura)
    _biblias.pop(traducao, None)
    for chave in [k for k in _indices if k[0] == traducao]:
        _indices.pop(chave, None)
    return True, f"{n} versículos"


def traducoes_em_uso() -> set:
    usadas = {PADRAO["traducao"]}
    for c in dados.values():
        usadas.add(c.get("traducao", PADRAO["traducao"]))
        for e in c.get("envios", []):
            if e.get("traducao"):
                usadas.add(e["traducao"])
    return {t for t in usadas if t in TRADUCOES}


async def baixar_pendentes() -> None:
    for t in sorted(traducoes_em_uso()):
        if os.path.exists(caminho_local(t)):
            continue
        print(f"[info] baixando Bíblia local ({t})...")
        ok, msg = await baixar_biblia_local(t)
        print(f"[info] Bíblia local {t}: {'ok - ' if ok else 'FALHOU - '}{msg}")


def status_local() -> str:
    linhas = []
    for t, nome in TRADUCOES.items():
        p = caminho_local(t)
        if os.path.exists(p):
            linhas.append(f"✅ **{t}** — baixada ({os.path.getsize(p) / 1e6:.1f} MB)")
        else:
            linhas.append(f"❌ **{t}** — não baixada ({nome})")
    return "\n".join(linhas)


def nova_sessao() -> aiohttp.ClientSession:
    return aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=15), headers=HEADERS)


async def _json(sessao: aiohttp.ClientSession, url: str):
    async with sessao.get(url) as r:
        if r.status != 200:
            raise RuntimeError(f"HTTP {r.status} em {url}")
        return await r.json(content_type=None)


async def obter_capitulo(traducao: str, cod: str, cap: int) -> dict:
    """{versículo: texto}. Usa a Bíblia local; senão a API. Levanta exceção se falhar."""
    b = carregar_local(traducao)
    if b and cod in b and cap in b[cod]:
        return b[cod][cap]
    chave = (traducao, cod, cap)
    if chave in _cache_cap:
        return _cache_cap[chave]
    async with nova_sessao() as s:
        j = await _json(
            s, f"https://bolls.life/get-text/{traducao}/{ORDEM.index(cod) + 1}/{cap}/")
    d = {}
    for v in j or []:
        texto = limpar_html(v.get("text", ""))
        if texto:
            d[int(v["verse"])] = texto
    if not d:
        raise RuntimeError(f"capítulo vazio ({cod} {cap})")
    if len(_cache_cap) > 300:
        _cache_cap.clear()
    _cache_cap[chave] = d
    return d


async def buscar_versiculo_api(traducao: str, livro: str):
    """Versículo aleatório pela API. Retorna (dict, None) ou (None, erro)."""
    erros = []
    async with nova_sessao() as s:
        if livro == "todos":
            try:
                j = await _json(s, f"https://bolls.life/get-random-verse/{traducao}/")
                cod = ORDEM[int(j["book"]) - 1]
                texto = limpar_html(j["text"])
                if texto:
                    return {"cod": cod, "cap": int(j["chapter"]),
                            "ver": int(j["verse"]), "texto": texto}, None
            except Exception as e:
                erros.append(f"{type(e).__name__}: {e}")
        cods = cods_escopo(livro)
        for _ in range(3):
            try:
                cod = random.choice(cods)
                cap = random.randint(1, CAPITULOS[cod])
                d = await obter_capitulo(traducao, cod, cap)
                ver = random.choice(list(d))
                return {"cod": cod, "cap": cap, "ver": ver, "texto": d[ver]}, None
            except Exception as e:
                erros.append(f"{type(e).__name__}: {e}")
    print(f"[erro] buscar_versiculo_api: {erros}")
    return None, " | ".join(erros[-3:])[:500]


async def passagem_aleatoria(traducao: str, livro: str):
    """Versículo aleatório. Retorna (passagem, None) ou (None, erro)."""
    lista = indice_local(traducao, livro)
    if lista:
        cod, cap, ver = random.choice(lista)
        texto = carregar_local(traducao)[cod][cap][ver]
        return mk_passagem(traducao, cod, cap, [(ver, texto)], "versiculo"), None
    v, erro = await buscar_versiculo_api(traducao, livro)
    if v is None:
        return None, erro
    return mk_passagem(traducao, v["cod"], v["cap"], [(v["ver"], v["texto"])],
                       "versiculo"), None


async def passagem_ref(traducao: str, cod: str, cap: int,
                       ini: Optional[int] = None, fim: Optional[int] = None) -> dict:
    d = await obter_capitulo(traducao, cod, cap)
    if ini is None:
        return mk_passagem(traducao, cod, cap, sorted(d.items()), "capitulo")
    fim = fim or ini
    itens = [(n, t) for n, t in sorted(d.items()) if ini <= n <= fim]
    if not itens:
        raise RuntimeError(f"versículo não encontrado em {LIVROS[cod][0]} {cap}")
    return mk_passagem(traducao, cod, cap, itens,
                       "versiculo" if len(itens) == 1 else "trecho")


def posicao_plano(c: dict):
    """(índice, lista de capítulos do escopo) da próxima leitura do plano."""
    lista = lista_capitulos(c["livro"])
    prox = tuple(c["plano_prox"]) if c["plano_prox"] else None
    idx = lista.index(prox) if prox in lista else 0
    return idx, lista


async def passagem_plano(c: dict, traducao: str):
    idx, lista = posicao_plano(c)
    cod, cap = lista[idx]
    p = await passagem_ref(traducao, cod, cap)
    p["plano"] = (idx + 1, len(lista))
    return p, idx


async def passagem_tema(traducao: str, tema: str) -> dict:
    """Procura um versículo sobre um tema (busca da API; plano B: busca local)."""
    achados = []
    try:
        async with nova_sessao() as s:
            urls = (
                f"https://bolls.life/v2/find/{traducao}?search={quote(tema)}&limit=15",
                f"https://bolls.life/search/{traducao}/?search={quote(tema)}",
            )
            for url in urls:
                try:
                    j = await _json(s, url)
                except Exception:
                    continue
                res = j.get("results", []) if isinstance(j, dict) else j
                achados = [r for r in res if isinstance(r, dict) and r.get("text")]
                if achados:
                    break
    except Exception as e:
        print(f"[erro] passagem_tema: {type(e).__name__}: {e}")
    curtos = [r for r in achados if len(limpar_html(r["text"])) <= 500]
    if curtos or achados:
        r = random.choice(curtos or achados)
        cod = ORDEM[int(r["book"]) - 1]
        return mk_passagem(traducao, cod, int(r["chapter"]),
                           [(int(r["verse"]), limpar_html(r["text"]))], "versiculo")
    b = carregar_local(traducao)
    if b:
        termos = simplificar(tema).split()
        ocorr = [(cod, cap, ver, t) for cod, caps in b.items()
                 for cap, vs in caps.items() for ver, t in vs.items()
                 if termos and all(x in simplificar(t) for x in termos)]
        if ocorr:
            cod, cap, ver, t = random.choice(ocorr)
            return mk_passagem(traducao, cod, cap, [(ver, t)], "versiculo")
    raise RuntimeError("nenhum versículo encontrado para esse tema")


async def buscar_sem_repetir(c: dict, traducao: str, livro: str):
    tentativas = 8 if c["evitar_repetir"] else 1
    p, erro = None, None
    for _ in range(tentativas):
        p, erro = await passagem_aleatoria(traducao, livro)
        if p is None:
            return None, erro
        if not c["evitar_repetir"] or chave_historico(p) not in c["historico"]:
            break
    return p, None


def chave_historico(p: dict) -> str:
    return f"{p['cod']} {p['capitulo']}:{p['versos'][0][0]}"


# ---------------------------------------------------------- DATAS ESPECIAIS ---
def pascoa(ano: int) -> date:
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = ((h + l - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def enesimo_dia_semana(ano: int, mes: int, dia_semana: int, n: int) -> date:
    """n-ésimo dia da semana do mês (segunda=0 ... domingo=6)."""
    primeiro = date(ano, mes, 1)
    desloc = (dia_semana - primeiro.weekday()) % 7
    return primeiro + timedelta(days=desloc + 7 * (n - 1))


def datas_builtin(ano: int) -> dict:
    p = pascoa(ano)
    return {
        date(ano, 1, 1): ("Ano Novo", "🎆 Feliz Ano Novo!", ("LAM", 3, 22, 23)),
        p - timedelta(days=2): ("Sexta-feira Santa", "✝️ Sexta-feira Santa", ("ISA", 53, 5, 5)),
        p: ("Páscoa", "🕊️ Feliz Páscoa! Ele ressuscitou!", ("MAT", 28, 5, 6)),
        p + timedelta(days=49): ("Pentecostes", "🔥 Feliz Pentecostes!", ("ACT", 2, 1, 4)),
        enesimo_dia_semana(ano, 5, 6, 2): ("Dia das Mães", "💐 Feliz Dia das Mães!", ("PRO", 31, 28, 29)),
        enesimo_dia_semana(ano, 8, 6, 2): ("Dia dos Pais", "👨‍👧 Feliz Dia dos Pais!", ("PRO", 20, 7, 7)),
        enesimo_dia_semana(ano, 11, 3, 4): ("Ação de Graças", "🙏 Dia de Ação de Graças!", ("1TH", 5, 18, 18)),
        enesimo_dia_semana(ano, 12, 6, 2): ("Dia da Bíblia", "📖 Feliz Dia da Bíblia!", ("PSA", 119, 105, 105)),
        date(ano, 12, 25): ("Natal", "🎄 Feliz Natal!", ("LUK", 2, 10, 11)),
    }


def achar_data_especial(c: dict, hoje: date):
    for d in c["datas_custom"]:
        if d["dia"] == hoje.day and d["mes"] == hoje.month:
            ref = parse_referencia(d["ref"]) if d["ref"] else None
            return {"nome": "Data especial", "saudacao": d["mensagem"], "ref": ref}
    if c["datas_especiais"]:
        item = datas_builtin(hoje.year).get(hoje)
        if item:
            nome, saudacao, ref = item
            return {"nome": nome, "saudacao": saudacao, "ref": ref}
    return None


# ------------------------------------------------------------------ ÁUDIO ---
_ultima_limpeza_audio = 0.0


def edge_tts_ok() -> bool:
    return importlib.util.find_spec("edge_tts") is not None


def fmt_vel(v: int) -> str:
    return "normal" if v == 0 else f"{v:+d}%"


def voz_efetiva(c: dict, traducao: str) -> str:
    if IDIOMA.get(traducao, "pt") == "pt":
        return c["voz"]
    genero = VOZES.get(c["voz"], ("", "M"))[1]
    return VOZ_INGLES[genero]


def texto_para_audio(c: dict, p: dict) -> str:
    corpo = " ".join(t for _, t in p["versos"])
    if not (c["audio_ler_ref"] and IDIOMA.get(p["traducao"], "pt") == "pt"):
        return corpo[:AUDIO_MAX_CHARS]
    if p["tipo"] == "capitulo":
        cab = f"{p['livro']}, capítulo {p['capitulo']}."
    else:
        a, b = p["versos"][0][0], p["versos"][-1][0]
        if a == b:
            cab = f"{p['livro']}, capítulo {p['capitulo']}, versículo {a}."
        else:
            cab = f"{p['livro']}, capítulo {p['capitulo']}, versículos {a} a {b}."
    return f"{cab} {corpo}"[:AUDIO_MAX_CHARS]


def limpar_audio_antigo() -> None:
    global _ultima_limpeza_audio
    if time.time() - _ultima_limpeza_audio < 3600:
        return
    _ultima_limpeza_audio = time.time()
    if not os.path.isdir(DIR_AUDIO):
        return
    limite = time.time() - 7 * 86400
    for nome in os.listdir(DIR_AUDIO):
        caminho = os.path.join(DIR_AUDIO, nome)
        try:
            if os.path.getmtime(caminho) < limite:
                os.remove(caminho)
        except OSError:
            pass


async def gerar_audio(texto: str, voz: str, velocidade: int) -> str:
    """Gera (ou reaproveita do cache) o mp3. Retorna o caminho do arquivo."""
    if not edge_tts_ok():
        raise RuntimeError("biblioteca edge-tts não instalada (pip install edge-tts)")
    import edge_tts
    os.makedirs(DIR_AUDIO, exist_ok=True)
    limpar_audio_antigo()
    chave = hashlib.sha1(texto.encode("utf-8")).hexdigest()[:16]
    caminho = os.path.join(DIR_AUDIO, f"{chave}_{voz}_{velocidade}.mp3")
    if os.path.exists(caminho) and os.path.getsize(caminho) > 0:
        return caminho
    tmp = caminho + ".tmp"
    comunicar = edge_tts.Communicate(texto, voz, rate=f"{velocidade:+d}%")
    await asyncio.wait_for(comunicar.save(tmp), timeout=180)
    os.replace(tmp, caminho)
    return caminho


async def audio_de_texto(guild: Optional[discord.Guild], c: dict, texto: str,
                         traducao: str) -> str:
    caminho = await gerar_audio(texto, voz_efetiva(c, traducao), c["velocidade"])
    limite = guild.filesize_limit if guild else 10 * 1024 * 1024
    if os.path.getsize(caminho) > limite:
        raise RuntimeError("o áudio passou do limite de upload do servidor")
    return caminho


# ---------------------------------------------------------------- CANAIS ---
_travas: dict = {}


def _trava(guild_id: int) -> asyncio.Lock:
    return _travas.setdefault(guild_id, asyncio.Lock())


def achar_canal_config(guild: discord.Guild):
    c = cfg(guild.id)
    canal = guild.get_channel(c["canal_config_id"]) if c["canal_config_id"] else None
    if isinstance(canal, discord.TextChannel):
        return canal
    return discord.utils.get(guild.text_channels, name=CANAL_CONFIG)


def categoria_de_referencia(guild: discord.Guild):
    c = cfg(guild.id)
    for canal_id in (c["canal_config_id"], c["canal_envio_id"]):
        canal = guild.get_channel(canal_id) if canal_id else None
        if canal is not None and canal.category is not None:
            return canal.category
    ref = achar_canal_config(guild)
    return ref.category if ref else None


async def obter_canal_envio(guild: discord.Guild) -> discord.TextChannel:
    """Usa o canal salvo; senão o que tem o nome padrão; senão cria um novo."""
    async with _trava(guild.id):
        c = cfg(guild.id)
        canal = guild.get_channel(c["canal_envio_id"]) if c["canal_envio_id"] else None
        if isinstance(canal, discord.TextChannel):
            return canal
        canal = discord.utils.get(guild.text_channels, name=CANAL_VERSICULO)
        if canal is None:
            canal = await guild.create_text_channel(
                CANAL_VERSICULO, category=categoria_de_referencia(guild),
                topic="📖 Um versículo da Bíblia todo dia.",
                reason="Canal criado automaticamente pelo bot da Palavra do Dia")
            print(f"[info] {guild.name}: canal #{CANAL_VERSICULO} criado")
        c["canal_envio_id"] = canal.id
        salvar()
        return canal


async def obter_canal_config(guild: discord.Guild) -> discord.TextChannel:
    async with _trava(guild.id):
        c = cfg(guild.id)
        canal = achar_canal_config(guild)
        if canal is None:
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                guild.me: discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, embed_links=True,
                    read_message_history=True, attach_files=True),
            }
            canal = await guild.create_text_channel(
                CANAL_CONFIG, overwrites=overwrites,
                topic="⚙️ Painel de configuração da Palavra do Dia",
                reason="Canal criado automaticamente pelo bot da Palavra do Dia")
            print(f"[info] {guild.name}: canal #{CANAL_CONFIG} criado")
        c["canal_config_id"] = canal.id
        salvar()
        return canal


async def obter_canal_oracao(guild: discord.Guild) -> discord.TextChannel:
    async with _trava(guild.id):
        c = cfg(guild.id)
        canal = guild.get_channel(c["oracao_canal_id"]) if c["oracao_canal_id"] else None
        if isinstance(canal, discord.TextChannel):
            return canal
        canal = discord.utils.get(guild.text_channels, name=CANAL_ORACAO)
        if canal is None:
            canal = await guild.create_text_channel(
                CANAL_ORACAO, category=categoria_de_referencia(guild),
                topic="🙏 Use /oracao para enviar um pedido de oração.",
                reason="Canal criado automaticamente pelo bot da Palavra do Dia")
            print(f"[info] {guild.name}: canal #{CANAL_ORACAO} criado")
        c["oracao_canal_id"] = canal.id
        salvar()
        return canal


async def garantir_painel(guild: discord.Guild) -> None:
    """Garante que o painel exista (e esteja com o layout mais novo)."""
    canal = await obter_canal_config(guild)
    c = cfg(guild.id)
    msg = None
    if c["painel_msg_id"] and c["painel_canal_id"] == canal.id:
        try:
            msg = await canal.fetch_message(c["painel_msg_id"])
            await msg.edit(embed=embed_painel(guild), view=PainelView())
        except (discord.NotFound, discord.Forbidden):
            msg = None
    if msg is None:
        msg = await canal.send(embed=embed_painel(guild), view=PainelView())
        c["painel_canal_id"] = canal.id
        c["painel_msg_id"] = msg.id
        salvar()


async def preparar_guild(guild: discord.Guild) -> None:
    try:
        await obter_canal_envio(guild)
        await garantir_painel(guild)
    except discord.Forbidden:
        print(f"[aviso] {guild.name}: sem permissão para criar canais/enviar mensagens")
    except Exception as e:
        print(f"[erro] preparar_guild({guild.name}): {type(e).__name__}: {e}")


async def alertar(guild: discord.Guild, msg: str) -> None:
    """Avisa no canal de configuração (se o alerta estiver ligado)."""
    if not cfg(guild.id)["alerta_falha"]:
        return
    canal = achar_canal_config(guild)
    if canal is None:
        return
    try:
        await canal.send(f"⚠️ {msg}", allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException:
        pass


# ----------------------------------------------------------------- ENVIO ---
def montar_mensagens(c: dict, p: dict, mencao: Optional[str] = None,
                     especial: Optional[dict] = None) -> list:
    """Lista de (texto, embed) — um capítulo longo vira várias mensagens."""
    ref = ref_passagem(p)
    modo_embed = c["formato"] == "embed"
    if p.get("plano"):
        titulo = f"📖 Leitura do dia — {ref}"
    else:
        titulo = c["titulo"] + (f" • {especial['nome']}" if especial else "")
    if p["tipo"] == "versiculo":
        linhas = [f"*“{p['versos'][0][1]}”*"]
    else:
        linhas = [f"**{n}** {t}" for n, t in p["versos"]]
    rodape = f"{ref} • {p['traducao_nome']}"
    if p.get("plano"):
        rodape += f" • leitura {p['plano'][0]}/{p['plano'][1]}"
    topo = "\n".join(x for x in (
        mencao, (especial or {}).get("saudacao"), c["saudacao"].strip()) if x)
    paginas = paginar(linhas, 3800 if modo_embed else 1400)
    msgs = []
    for i, pg in enumerate(paginas):
        ultima = i == len(paginas) - 1
        if modo_embed:
            emb = discord.Embed(description=pg, color=discord.Color.gold())
            if i == 0:
                emb.title = titulo
            if ultima:
                emb.set_footer(text=rodape)
            msgs.append(((topo or None) if i == 0 else None, emb))
        else:
            partes = []
            if i == 0:
                if topo:
                    partes.append(topo)
                partes.append(f"**{titulo}**")
            partes.append(pg)
            if ultima:
                partes.append(f"— **{ref}** ({p['traducao_nome']})")
            msgs.append(("\n".join(partes), None))
    return msgs


async def enviar_versiculo(guild: discord.Guild, envio: Optional[dict] = None,
                           especial: Optional[dict] = None, teste: bool = False):
    """Retorna (ok, info): info = menção do canal (ok) ou motivo da falha."""
    c = cfg(guild.id)
    livro = (envio or {}).get("livro") or c["livro"]
    traducao = (envio or {}).get("traducao") or c["traducao"]

    try:
        canal = await obter_canal_envio(guild)
    except discord.Forbidden:
        return False, ("não tenho permissão de **Gerenciar Canais** para criar "
                       f"`#{CANAL_VERSICULO}`.")
    except discord.HTTPException as e:
        return False, f"erro ao localizar/criar o canal: {e}"

    plano_idx = None
    try:
        if especial and especial.get("ref"):
            cod, cap, ini, fim = especial["ref"]
            p = await passagem_ref(traducao, cod, cap, ini, fim)
        elif c["modo"] == "plano":
            p, plano_idx = await passagem_plano(c, traducao)
        else:
            p, erro = await buscar_sem_repetir(c, traducao, livro)
            if p is None:
                return False, f"falha ao buscar o versículo ({erro})"
    except Exception as e:
        return False, f"falha ao buscar o texto ({type(e).__name__}: {e})"

    mencao = f"<@&{c['cargo_id']}>" if c["cargo_id"] else None
    msgs = montar_mensagens(c, p, mencao, especial)

    # áudio
    arquivo, texto_audio = None, None
    if c["audio_modo"] != "desligado":
        texto_audio = texto_para_audio(c, p)
    if c["audio_modo"] == "anexo":
        try:
            caminho = await audio_de_texto(guild, c, texto_audio, p["traducao"])
            arquivo = discord.File(caminho, filename="palavra-do-dia.mp3")
        except Exception as e:
            print(f"[aviso] {guild.name}: áudio não gerado: {type(e).__name__}: {e}")
            await alertar(guild, f"Não consegui gerar o áudio de hoje: {e}")

    # postagem
    primeira = None
    try:
        for i, (texto, emb) in enumerate(msgs):
            kw = {"allowed_mentions": discord.AllowedMentions(
                everyone=False, users=False, roles=True)}
            if texto:
                kw["content"] = texto
            if emb:
                kw["embed"] = emb
            if i == 0:
                if arquivo:
                    kw["file"] = arquivo
                if c["audio_modo"] == "botao":
                    kw["view"] = OuvirView()
            m = await canal.send(**kw)
            if i == 0:
                primeira = m
    except discord.Forbidden:
        return False, f"não tenho permissão para enviar mensagens em {canal.mention}."
    except discord.HTTPException as e:
        return False, f"erro ao enviar a mensagem: {e}"

    if c["audio_modo"] == "botao" and primeira:
        c["msgs"][str(primeira.id)] = {"audio": texto_audio, "trad": p["traducao"]}
        aparar(c["msgs"], MAX_MSGS)
    if c["reacao"] and primeira:
        try:
            await primeira.add_reaction(c["reacao"])
        except discord.HTTPException:
            pass
    if c["thread_auto"] and primeira:
        try:
            await primeira.create_thread(
                name=f"{ref_passagem(p)} — comentários"[:100], auto_archive_duration=1440)
        except discord.HTTPException as e:
            print(f"[aviso] {guild.name}: não consegui criar a thread: {e}")

    if not teste:
        if plano_idx is not None:
            _, lista = posicao_plano(c)
            c["plano_prox"] = list(lista[(plano_idx + 1) % len(lista)])
        elif p["tipo"] == "versiculo" and not especial:
            c["historico"].append(chave_historico(p))
            c["historico"] = c["historico"][-MAX_HISTORICO:]
    salvar()
    return True, canal.mention


# ----------------------------------------------------------------- PAINEL ---
def proxima_leitura(c: dict) -> str:
    idx, lista = posicao_plano(c)
    cod, cap = lista[idx]
    return f"{LIVROS[cod][0]} {cap} ({idx + 1}/{len(lista)})"


def embed_painel(guild: discord.Guild) -> discord.Embed:
    c = cfg(guild.id)
    cargo = f"<@&{c['cargo_id']}>" if c["cargo_id"] else "ninguém"
    canal = (f"<#{c['canal_envio_id']}>" if c["canal_envio_id"]
             else f"#{CANAL_VERSICULO} (automático)")
    envios = sorted(c["envios"], key=lambda e: e["hora"])
    horarios = ("\n".join("⏰ " + desc_envio(c, e) for e in envios)
                or "Nenhum horário — toque em **Horários** e adicione.")
    emb = discord.Embed(
        title="⚙️ Painel da Palavra do Dia",
        description=("Use os botões e menus abaixo para configurar.\n"
                     "Só quem tem **Gerenciar Servidor** pode alterar."),
        color=discord.Color.gold(),
    )
    emb.add_field(name="Envio", value="✅ Ativo" if c["ativo"] else "⏸️ Pausado")
    emb.add_field(name="🌎 Fuso", value=c["fuso"])
    emb.add_field(name="📢 Canal", value=canal)
    emb.add_field(name="📚 Livro padrão", value=nome_livro_config(c["livro"]))
    emb.add_field(name="📜 Tradução padrão",
                  value=TRADUCOES.get(c["traducao"], c["traducao"]))
    emb.add_field(name="🔔 Cargo marcado", value=cargo)
    emb.add_field(name=f"⏰ Horários ({len(envios)}/{MAX_ENVIOS})",
                  value=horarios, inline=False)
    emb.add_field(
        name="🎨 Aparência",
        value=(f"{c['titulo']} • formato {'embed' if c['formato'] == 'embed' else 'texto'}"
               f" • reação {c['reacao'] or '—'}"
               f" • sem repetir: {sn(c['evitar_repetir']).lower()}"),
        inline=False)
    audio = AUDIO_MODOS[c["audio_modo"]]
    if c["audio_modo"] != "desligado":
        nome_voz = VOZES.get(c["voz"], (c["voz"],))[0].split(" — ")[0]
        audio += f" • {nome_voz} • {fmt_vel(c['velocidade'])}"
    emb.add_field(name="🔊 Áudio", value=audio, inline=False)
    if c["modo"] == "plano":
        conteudo = f"📖 plano de leitura (próxima: {proxima_leitura(c)})"
    else:
        conteudo = "🎲 versículos aleatórios"
    emb.add_field(
        name="🧩 Extras",
        value=(f"{conteudo}\n🧵 thread: {sn(c['thread_auto']).lower()} • "
               f"🎉 datas especiais: {sn(c['datas_especiais']).lower()} "
               f"(+{len(c['datas_custom'])} suas) • "
               f"🚨 alerta: {sn(c['alerta_falha']).lower()} • "
               f"🙏 orações: {sn(c['oracao_ativo']).lower()}"),
        inline=False)
    return emb


async def atualizar_painel(guild: discord.Guild) -> None:
    c = cfg(guild.id)
    if not (c["painel_canal_id"] and c["painel_msg_id"]):
        return
    canal = guild.get_channel(c["painel_canal_id"])
    if canal is None:
        return
    try:
        msg = await canal.fetch_message(c["painel_msg_id"])
        await msg.edit(embed=embed_painel(guild))
    except (discord.NotFound, discord.Forbidden):
        pass


async def checar_permissao(interaction: discord.Interaction) -> bool:
    if interaction.user.guild_permissions.manage_guild:
        return True
    await interaction.response.send_message(
        "🚫 Você precisa da permissão **Gerenciar Servidor**.", ephemeral=True)
    return False


# ---- modais -----------------------------------------------------------------
class FusoModal(discord.ui.Modal):
    def __init__(self, atual: str):
        super().__init__(title="Fuso horário")
        self.fuso = discord.ui.TextInput(
            label="Fuso (nome IANA)", placeholder="America/Sao_Paulo",
            default=atual, max_length=50)
        self.add_item(self.fuso)

    async def on_submit(self, interaction: discord.Interaction):
        nome = self.fuso.value.strip()
        if not fuso_valido(nome):
            return await interaction.response.send_message(
                "⚠️ Fuso inválido. Exemplos: `America/Sao_Paulo`, "
                "`America/Manaus`, `Europe/Lisbon`.", ephemeral=True)
        c = cfg(interaction.guild_id)
        c["fuso"] = nome
        for e in c["envios"]:
            marcar_se_passou(c, e)
        salvar()
        await interaction.response.send_message(
            f"🌎 Fuso definido para **{nome}**.", ephemeral=True)
        await atualizar_painel(interaction.guild)


class EnvioModal(discord.ui.Modal):
    def __init__(self, envio: Optional[dict] = None):
        super().__init__(title="Novo envio" if envio is None else "Editar envio")
        self.envio_id = envio["id"] if envio else None
        self.hora = discord.ui.TextInput(
            label="Horário (24h)", placeholder="Ex: 08:30 ou 7h30",
            default=envio["hora"] if envio else None, max_length=5)
        self.livro = discord.ui.TextInput(
            label="Livro (opcional)", required=False, max_length=40,
            placeholder="Vazio = livro padrão. Ex: Salmos, João, NT",
            default=(nome_livro_config(envio["livro"])
                     if envio and envio["livro"] else None))
        self.traducao = discord.ui.TextInput(
            label="Tradução (opcional)", required=False, max_length=15,
            placeholder="Vazio = padrão. ARA, NVIPT, OL, KJV, WEB",
            default=envio["traducao"] if envio and envio["traducao"] else None)
        for item in (self.hora, self.livro, self.traducao):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        c = cfg(interaction.guild_id)
        envio = None
        if self.envio_id is not None:
            envio = next((e for e in c["envios"] if e["id"] == self.envio_id), None)
            if envio is None:
                return await interaction.response.send_message(
                    "⚠️ Esse envio não existe mais.", ephemeral=True)
        ok, msg = aplicar_envio(
            c, self.hora.value, self.livro.value, self.traducao.value, envio)
        await interaction.response.send_message(msg, ephemeral=True)
        if ok:
            await atualizar_painel(interaction.guild)


class AparenciaModal(discord.ui.Modal):
    def __init__(self, c: dict):
        super().__init__(title="Texto da mensagem")
        self.titulo = discord.ui.TextInput(
            label="Título", default=c["titulo"], max_length=80)
        self.saudacao = discord.ui.TextInput(
            label="Saudação (opcional)", required=False, max_length=300,
            style=discord.TextStyle.paragraph, default=c["saudacao"] or None,
            placeholder="Ex: Bom dia, família! 🌅")
        self.reacao = discord.ui.TextInput(
            label="Reação automática (opcional)", required=False, max_length=10,
            default=c["reacao"] or None, placeholder="Ex: 🙏 (vazio = nenhuma)")
        for item in (self.titulo, self.saudacao, self.reacao):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        c = cfg(interaction.guild_id)
        c["titulo"] = self.titulo.value.strip()
        c["saudacao"] = self.saudacao.value.strip()
        c["reacao"] = self.reacao.value.strip()
        salvar()
        await interaction.response.send_message("🎨 Aparência atualizada!", ephemeral=True)
        await atualizar_painel(interaction.guild)


def adicionar_data_custom(c: dict, data_txt: str, ref_txt: str, msg_txt: str):
    dm = parse_dia_mes(data_txt)
    if dm is None:
        return False, "⚠️ Data inválida. Use `dd/mm`, por exemplo `25/12`."
    ref_txt = (ref_txt or "").strip()
    if ref_txt and parse_referencia(ref_txt) is None:
        return False, "⚠️ Referência inválida. Exemplos: `João 3:16`, `Salmos 23:1-3`."
    if len(c["datas_custom"]) >= MAX_DATAS:
        return False, f"⚠️ Limite de {MAX_DATAS} datas personalizadas atingido."
    dia, mes = dm
    c["datas_custom"] = [d for d in c["datas_custom"]
                         if not (d["dia"] == dia and d["mes"] == mes)]
    c["datas_custom"].append({"dia": dia, "mes": mes, "ref": ref_txt,
                              "mensagem": (msg_txt or "").strip()[:300]})
    salvar()
    return True, f"🎉 Data **{dia:02d}/{mes:02d}** salva."


class DataModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="Data personalizada")
        self.data = discord.ui.TextInput(
            label="Dia e mês", placeholder="dd/mm — ex: 25/12", max_length=5)
        self.ref = discord.ui.TextInput(
            label="Versículo (opcional)", required=False, max_length=40,
            placeholder="Ex: Salmos 23:1-3 (vazio = versículo aleatório)")
        self.msg = discord.ui.TextInput(
            label="Mensagem (opcional)", required=False, max_length=300,
            style=discord.TextStyle.paragraph,
            placeholder="Ex: 🎂 Feliz aniversário do nosso servidor!")
        for item in (self.data, self.ref, self.msg):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        ok, msg = adicionar_data_custom(
            cfg(interaction.guild_id), self.data.value, self.ref.value, self.msg.value)
        await interaction.response.send_message(msg, ephemeral=True)
        if ok:
            await atualizar_painel(interaction.guild)


# ---- views efêmeras ---------------------------------------------------------
class SelecaoLivro(discord.ui.Select):
    def __init__(self, placeholder: str, opcoes: list, row: int):
        super().__init__(placeholder=placeholder, options=opcoes, row=row)

    async def callback(self, interaction: discord.Interaction):
        cod = self.values[0]
        c = cfg(interaction.guild_id)
        c["livro"] = cod
        salvar()
        await interaction.response.edit_message(
            content=f"📚 Livro padrão definido: **{nome_livro_config(cod)}**.", view=None)
        await atualizar_painel(interaction.guild)


class LivroView(discord.ui.View):
    """O Discord limita cada menu a 25 opções, então os 66 livros ficam em grupos."""

    GRUPOS = [
        ("📜 AT – Lei e Históricos", 0, 17),
        ("📜 AT – Poéticos e Profetas", 17, 39),
        ("✝️ NT – Evangelhos e Atos", 39, 44),
        ("✝️ NT – Epístolas e Apocalipse", 44, 66),
    ]

    def __init__(self):
        super().__init__(timeout=180)
        escopo = [
            discord.SelectOption(label="Bíblia inteira (aleatório)", value="todos"),
            discord.SelectOption(label="Antigo Testamento", value="AT"),
            discord.SelectOption(label="Novo Testamento", value="NT"),
        ]
        self.add_item(SelecaoLivro("🌍 Escopo: Bíblia inteira, AT ou NT", escopo, 0))
        for i, (titulo, ini, fim) in enumerate(self.GRUPOS, start=1):
            ops = [discord.SelectOption(label=LIVROS[c][0], value=c)
                   for c in ORDEM[ini:fim]]
            self.add_item(SelecaoLivro(titulo, ops, i))


def texto_horarios(c: dict) -> str:
    envios = sorted(c["envios"], key=lambda e: e["hora"])
    linhas = "\n".join("⏰ " + desc_envio(c, e) for e in envios) or "_Nenhum horário ainda._"
    return (f"**Horários de envio ({len(envios)}/{MAX_ENVIOS})** — fuso `{c['fuso']}`\n"
            f"{linhas}")


class HorariosView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        c = cfg(guild_id)
        envios = sorted(c["envios"], key=lambda e: e["hora"])
        add = discord.ui.Button(
            label="Adicionar horário", emoji="➕", style=discord.ButtonStyle.success,
            disabled=len(envios) >= MAX_ENVIOS, row=0)
        add.callback = self.adicionar
        self.add_item(add)
        if envios:
            self.sel = discord.ui.Select(
                placeholder="✏️ Editar ou remover um horário", row=1,
                options=[discord.SelectOption(
                    label=f"{e['hora']} — "
                          f"{nome_livro_config(e['livro']) if e['livro'] else 'livro padrão'}",
                    value=str(e["id"])) for e in envios])
            self.sel.callback = self.escolher
            self.add_item(self.sel)

    async def adicionar(self, interaction: discord.Interaction):
        await interaction.response.send_modal(EnvioModal())

    async def escolher(self, interaction: discord.Interaction):
        c = cfg(interaction.guild_id)
        eid = int(self.sel.values[0])
        envio = next((e for e in c["envios"] if e["id"] == eid), None)
        if envio is None:
            return await interaction.response.edit_message(
                content="⚠️ Esse envio não existe mais.", view=None)
        await interaction.response.edit_message(
            content=f"Envio selecionado:\n⏰ {desc_envio(c, envio)}",
            view=EnvioItemView(eid))


class EnvioItemView(discord.ui.View):
    def __init__(self, envio_id: int):
        super().__init__(timeout=300)
        self.envio_id = envio_id

    @discord.ui.button(label="Editar", emoji="✏️", style=discord.ButtonStyle.primary)
    async def editar(self, interaction: discord.Interaction, _):
        c = cfg(interaction.guild_id)
        envio = next((e for e in c["envios"] if e["id"] == self.envio_id), None)
        if envio is None:
            return await interaction.response.edit_message(
                content="⚠️ Esse envio não existe mais.", view=None)
        await interaction.response.send_modal(EnvioModal(envio))

    @discord.ui.button(label="Remover", emoji="🗑️", style=discord.ButtonStyle.danger)
    async def remover(self, interaction: discord.Interaction, _):
        c = cfg(interaction.guild_id)
        c["envios"] = [e for e in c["envios"] if e["id"] != self.envio_id]
        salvar()
        await interaction.response.edit_message(
            content=texto_horarios(c), view=HorariosView(interaction.guild_id))
        await atualizar_painel(interaction.guild)

    @discord.ui.button(label="Voltar", emoji="⬅️", style=discord.ButtonStyle.secondary)
    async def voltar(self, interaction: discord.Interaction, _):
        c = cfg(interaction.guild_id)
        await interaction.response.edit_message(
            content=texto_horarios(c), view=HorariosView(interaction.guild_id))


class AparenciaView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        c = cfg(guild_id)
        botoes = [
            ("Título, saudação e reação", "✏️", discord.ButtonStyle.primary, self.texto),
            (f"Formato: {'Embed' if c['formato'] == 'embed' else 'Texto simples'}",
             "🖼️", discord.ButtonStyle.secondary, self.formato),
            (f"Evitar repetidos: {sn(c['evitar_repetir'])}",
             "🔁", discord.ButtonStyle.secondary, self.repetir),
            ("Limpar histórico", "🧹", discord.ButtonStyle.secondary, self.limpar),
        ]
        for label, emoji, estilo, cb in botoes:
            b = discord.ui.Button(label=label, emoji=emoji, style=estilo)
            b.callback = cb
            self.add_item(b)

    async def texto(self, interaction: discord.Interaction):
        await interaction.response.send_modal(AparenciaModal(cfg(interaction.guild_id)))

    async def formato(self, interaction: discord.Interaction):
        c = cfg(interaction.guild_id)
        c["formato"] = "texto" if c["formato"] == "embed" else "embed"
        salvar()
        await interaction.response.edit_message(view=AparenciaView(interaction.guild_id))
        await atualizar_painel(interaction.guild)

    async def repetir(self, interaction: discord.Interaction):
        c = cfg(interaction.guild_id)
        c["evitar_repetir"] = not c["evitar_repetir"]
        salvar()
        await interaction.response.edit_message(view=AparenciaView(interaction.guild_id))
        await atualizar_painel(interaction.guild)

    async def limpar(self, interaction: discord.Interaction):
        cfg(interaction.guild_id)["historico"] = []
        salvar()
        await interaction.response.send_message(
            "🧹 Histórico de versículos enviados limpo.", ephemeral=True)


def texto_audio_painel(c: dict) -> str:
    aviso = "" if edge_tts_ok() else (
        "\n⚠️ A biblioteca de voz não está instalada. Rode `pip install edge-tts` "
        "e reinicie o bot.")
    return f"🔊 **Áudio dos versículos**{aviso}"


class AudioView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        c = cfg(guild_id)
        self.s_modo = discord.ui.Select(
            placeholder="Modo do áudio", row=0,
            options=[discord.SelectOption(label=v, value=k, default=(k == c["audio_modo"]))
                     for k, v in AUDIO_MODOS.items()])
        self.s_voz = discord.ui.Select(
            placeholder="Voz", row=1,
            options=[discord.SelectOption(label=v[0], value=k, default=(k == c["voz"]))
                     for k, v in VOZES.items()])
        self.s_vel = discord.ui.Select(
            placeholder="Velocidade", row=2,
            options=[discord.SelectOption(label=lbl, value=str(val),
                                          default=(val == c["velocidade"]))
                     for val, lbl in VELOCIDADES])
        self.s_modo.callback = self.cb_modo
        self.s_voz.callback = self.cb_voz
        self.s_vel.callback = self.cb_vel
        b_ref = discord.ui.Button(
            label=f"Ler a referência: {sn(c['audio_ler_ref'])}", emoji="📖", row=3,
            style=discord.ButtonStyle.secondary)
        b_ref.callback = self.cb_ref
        b_teste = discord.ui.Button(
            label="Testar voz", emoji="▶️", row=3, style=discord.ButtonStyle.success)
        b_teste.callback = self.cb_teste
        for item in (self.s_modo, self.s_voz, self.s_vel, b_ref, b_teste):
            self.add_item(item)

    async def _definir(self, interaction: discord.Interaction, chave: str, valor):
        c = cfg(interaction.guild_id)
        c[chave] = valor
        salvar()
        await interaction.response.edit_message(
            content=texto_audio_painel(c), view=AudioView(interaction.guild_id))
        await atualizar_painel(interaction.guild)

    async def cb_modo(self, interaction: discord.Interaction):
        await self._definir(interaction, "audio_modo", self.s_modo.values[0])

    async def cb_voz(self, interaction: discord.Interaction):
        await self._definir(interaction, "voz", self.s_voz.values[0])

    async def cb_vel(self, interaction: discord.Interaction):
        await self._definir(interaction, "velocidade", int(self.s_vel.values[0]))

    async def cb_ref(self, interaction: discord.Interaction):
        c = cfg(interaction.guild_id)
        await self._definir(interaction, "audio_ler_ref", not c["audio_ler_ref"])

    async def cb_teste(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        c = cfg(interaction.guild_id)
        amostra = "A paz do Senhor! Este é um teste da voz escolhida para a Palavra do Dia."
        try:
            caminho = await audio_de_texto(interaction.guild, c, amostra, "ARA")
            await interaction.followup.send(
                "▶️ Prévia da voz:", file=discord.File(caminho, filename="teste-voz.mp3"),
                ephemeral=True)
        except Exception as e:
            await interaction.followup.send(
                f"❌ Não consegui gerar o áudio: {e}", ephemeral=True)


def texto_extras(c: dict) -> str:
    plano = (f"Próxima leitura do plano: **{proxima_leitura(c)}**"
             if c["modo"] == "plano" else "Plano de leitura desligado.")
    return (f"🧩 **Extras**\n{plano}\n\n**Bíblia local (funciona sem internet):**\n"
            f"{status_local()}")


class ExtrasView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        c = cfg(guild_id)
        itens = [
            (0, f"Modo: {'Plano de leitura' if c['modo'] == 'plano' else 'Aleatório'}",
             "📖", self.cb_modo),
            (0, "Reiniciar plano", "🔄", self.cb_reiniciar),
            (1, f"Thread automática: {sn(c['thread_auto'])}", "🧵", self.cb_thread),
            (1, f"Datas especiais: {sn(c['datas_especiais'])}", "🎉", self.cb_datas),
            (1, f"Alerta de falha: {sn(c['alerta_falha'])}", "🚨", self.cb_alerta),
            (2, f"Pedidos de oração: {sn(c['oracao_ativo'])}", "🙏", self.cb_oracao),
            (2, "Data personalizada", "➕", self.cb_nova_data),
            (2, "Baixar Bíblia local", "📥", self.cb_baixar),
        ]
        for linha, label, emoji, cb in itens:
            b = discord.ui.Button(label=label, emoji=emoji, row=linha,
                                  style=discord.ButtonStyle.secondary)
            b.callback = cb
            self.add_item(b)

    async def _alternar(self, interaction: discord.Interaction, chave: str, valores=None):
        c = cfg(interaction.guild_id)
        if valores:
            c[chave] = valores[1] if c[chave] == valores[0] else valores[0]
        else:
            c[chave] = not c[chave]
        salvar()
        await interaction.response.edit_message(
            content=texto_extras(c), view=ExtrasView(interaction.guild_id))
        await atualizar_painel(interaction.guild)

    async def cb_modo(self, interaction: discord.Interaction):
        await self._alternar(interaction, "modo", ("aleatorio", "plano"))

    async def cb_thread(self, interaction: discord.Interaction):
        await self._alternar(interaction, "thread_auto")

    async def cb_datas(self, interaction: discord.Interaction):
        await self._alternar(interaction, "datas_especiais")

    async def cb_alerta(self, interaction: discord.Interaction):
        await self._alternar(interaction, "alerta_falha")

    async def cb_oracao(self, interaction: discord.Interaction):
        await self._alternar(interaction, "oracao_ativo")

    async def cb_reiniciar(self, interaction: discord.Interaction):
        c = cfg(interaction.guild_id)
        c["plano_prox"] = None
        salvar()
        await interaction.response.send_message(
            f"🔄 Plano reiniciado. Começa em **{proxima_leitura(c)}**.", ephemeral=True)
        await atualizar_painel(interaction.guild)

    async def cb_nova_data(self, interaction: discord.Interaction):
        await interaction.response.send_modal(DataModal())

    async def cb_baixar(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        c = cfg(interaction.guild_id)
        usadas = {c["traducao"]} | {e["traducao"] for e in c["envios"] if e["traducao"]}
        linhas = []
        for t in sorted(usadas):
            ok, msg = await baixar_biblia_local(t)
            linhas.append(f"{'✅' if ok else '❌'} **{t}**: {msg}")
        await interaction.followup.send("\n".join(linhas), ephemeral=True)


# ---- painel fixo (persistente) ----------------------------------------------
class PainelView(discord.ui.View):
    """Continua funcionando depois de reiniciar o bot."""

    def __init__(self):
        super().__init__(timeout=None)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await checar_permissao(interaction)

    @discord.ui.button(label="Horários", emoji="⏰", row=0,
                       style=discord.ButtonStyle.primary, custom_id="palavra:horarios")
    async def btn_horarios(self, interaction: discord.Interaction, _):
        await interaction.response.send_message(
            texto_horarios(cfg(interaction.guild_id)),
            view=HorariosView(interaction.guild_id), ephemeral=True)

    @discord.ui.button(label="Livro", emoji="📚", row=0,
                       style=discord.ButtonStyle.primary, custom_id="palavra:livro")
    async def btn_livro(self, interaction: discord.Interaction, _):
        await interaction.response.send_message(
            "Escolha o escopo **ou** um livro específico (padrão para todos os envios):",
            view=LivroView(), ephemeral=True)

    @discord.ui.button(label="Fuso", emoji="🌎", row=0,
                       style=discord.ButtonStyle.primary, custom_id="palavra:fuso")
    async def btn_fuso(self, interaction: discord.Interaction, _):
        await interaction.response.send_modal(FusoModal(cfg(interaction.guild_id)["fuso"]))

    @discord.ui.button(label="Aparência", emoji="🎨", row=0,
                       style=discord.ButtonStyle.primary, custom_id="palavra:aparencia")
    async def btn_aparencia(self, interaction: discord.Interaction, _):
        await interaction.response.send_message(
            "🎨 **Aparência da mensagem**",
            view=AparenciaView(interaction.guild_id), ephemeral=True)

    @discord.ui.button(label="Áudio", emoji="🔊", row=0,
                       style=discord.ButtonStyle.primary, custom_id="palavra:audio")
    async def btn_audio(self, interaction: discord.Interaction, _):
        await interaction.response.send_message(
            texto_audio_painel(cfg(interaction.guild_id)),
            view=AudioView(interaction.guild_id), ephemeral=True)

    @discord.ui.select(
        placeholder="📜 Tradução padrão", row=1, custom_id="palavra:traducao",
        options=[discord.SelectOption(label=nome, value=cod)
                 for cod, nome in TRADUCOES.items()])
    async def sel_traducao(self, interaction: discord.Interaction, select: discord.ui.Select):
        cfg(interaction.guild_id)["traducao"] = select.values[0]
        salvar()
        await interaction.response.edit_message(
            embed=embed_painel(interaction.guild), view=self)
        if AUTO_BAIXAR and not os.path.exists(caminho_local(select.values[0])):
            asyncio.create_task(baixar_pendentes())

    @discord.ui.select(
        cls=discord.ui.RoleSelect, placeholder="🔔 Cargo a marcar (vazio = ninguém)",
        min_values=0, max_values=1, row=2, custom_id="palavra:cargo")
    async def sel_cargo(self, interaction: discord.Interaction, select: discord.ui.RoleSelect):
        cfg(interaction.guild_id)["cargo_id"] = (
            select.values[0].id if select.values else None)
        salvar()
        await interaction.response.edit_message(
            embed=embed_painel(interaction.guild), view=self)

    @discord.ui.select(
        cls=discord.ui.ChannelSelect, channel_types=[discord.ChannelType.text],
        placeholder="📢 Canal de envio (vazio = palavra-do-dia automático)",
        min_values=0, max_values=1, row=3, custom_id="palavra:canal")
    async def sel_canal(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        cfg(interaction.guild_id)["canal_envio_id"] = (
            select.values[0].id if select.values else None)
        salvar()
        await interaction.response.edit_message(
            embed=embed_painel(interaction.guild), view=self)

    @discord.ui.button(label="Pausar / Ativar", emoji="⏯️", row=4,
                       style=discord.ButtonStyle.secondary, custom_id="palavra:toggle")
    async def btn_toggle(self, interaction: discord.Interaction, _):
        c = cfg(interaction.guild_id)
        c["ativo"] = not c["ativo"]
        salvar()
        await interaction.response.edit_message(
            embed=embed_painel(interaction.guild), view=self)

    @discord.ui.button(label="Enviar agora", emoji="📨", row=4,
                       style=discord.ButtonStyle.success, custom_id="palavra:enviar")
    async def btn_enviar(self, interaction: discord.Interaction, _):
        await interaction.response.defer(ephemeral=True)
        ok, info = await enviar_versiculo(interaction.guild, teste=True)
        await interaction.followup.send(
            f"📨 Enviado em {info}!" if ok else f"❌ Não consegui enviar: {info}",
            ephemeral=True)

    @discord.ui.button(label="Extras", emoji="🧩", row=4,
                       style=discord.ButtonStyle.primary, custom_id="palavra:extras")
    async def btn_extras(self, interaction: discord.Interaction, _):
        await interaction.response.send_message(
            texto_extras(cfg(interaction.guild_id)),
            view=ExtrasView(interaction.guild_id), ephemeral=True)


# ---- botão "Ouvir" (público e persistente) ----------------------------------
_cd_ouvir: dict = {}


class OuvirView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Ouvir", emoji="🔊", style=discord.ButtonStyle.secondary,
                       custom_id="palavra:ouvir")
    async def ouvir(self, interaction: discord.Interaction, _):
        chave = (interaction.guild_id, interaction.user.id)
        agora = time.monotonic()
        if agora - _cd_ouvir.get(chave, 0) < 8:
            return await interaction.response.send_message(
                "⏳ Aguarde alguns segundos para pedir outro áudio.", ephemeral=True)
        _cd_ouvir[chave] = agora
        c = cfg(interaction.guild_id)
        reg = c["msgs"].get(str(interaction.message.id))
        if reg:
            texto, trad = reg["audio"], reg["trad"]
        else:  # mensagem antiga: tenta ler o texto direto da mensagem
            m = interaction.message
            bruto = (m.embeds[0].description if m.embeds and m.embeds[0].description
                     else m.content or "")
            texto, trad = re.sub(r"[*“”_>]", "", bruto).strip(), c["traducao"]
        if not texto:
            return await interaction.response.send_message(
                "😕 Não encontrei o texto desta mensagem.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            caminho = await audio_de_texto(interaction.guild, c, texto, trad)
            await interaction.followup.send(
                file=discord.File(caminho, filename="palavra-do-dia.mp3"), ephemeral=True)
        except Exception as e:
            await interaction.followup.send(
                f"❌ Não consegui gerar o áudio: {e}", ephemeral=True)


# ---- pedidos de oração (público e persistente) ------------------------------
class OracaoView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Estou orando", emoji="🙏", style=discord.ButtonStyle.primary,
                       custom_id="palavra:orando")
    async def orando(self, interaction: discord.Interaction, _):
        c = cfg(interaction.guild_id)
        reg = c["oracoes"].setdefault(
            str(interaction.message.id), {"autor": None, "orando": [], "respondida": False})
        uid = interaction.user.id
        if uid in reg["orando"]:
            reg["orando"].remove(uid)
        else:
            reg["orando"].append(uid)
        aparar(c["oracoes"], MAX_ORACOES)
        salvar()
        emb = interaction.message.embeds[0]
        emb.set_field_at(0, name="🙏 Orando", value=str(len(reg["orando"])), inline=False)
        await interaction.response.edit_message(embed=emb)

    @discord.ui.button(label="Respondida", emoji="✅", style=discord.ButtonStyle.success,
                       custom_id="palavra:respondida")
    async def respondida(self, interaction: discord.Interaction, _):
        c = cfg(interaction.guild_id)
        reg = c["oracoes"].setdefault(
            str(interaction.message.id), {"autor": None, "orando": [], "respondida": False})
        if not (interaction.user.id == reg["autor"]
                or interaction.user.guild_permissions.manage_guild):
            return await interaction.response.send_message(
                "🚫 Só quem fez o pedido (ou a liderança) pode marcar como respondida.",
                ephemeral=True)
        if reg["respondida"]:
            return await interaction.response.send_message(
                "✅ Este pedido já está marcado como respondido.", ephemeral=True)
        reg["respondida"] = True
        salvar()
        emb = interaction.message.embeds[0]
        emb.title = "🙌 Oração respondida!"
        emb.color = discord.Color.green()
        await interaction.response.edit_message(embed=emb)


# ------------------------------------------------------------------- BOT ---
async def palavra_on_ready():
    print(f"Conectado como {bot.user}")
    if client.iniciado:
        return
    client.iniciado = True
    for guild in bot.guilds:
        await preparar_guild(guild)
    if AUTO_BAIXAR:
        asyncio.create_task(baixar_pendentes())
    if not edge_tts_ok():
        print("[aviso] edge-tts não instalado: áudio indisponível (pip install edge-tts)")


@bot.event
async def on_guild_join(guild: discord.Guild):
    await preparar_guild(guild)


@bot.event
async def on_guild_channel_delete(channel):
    """Se apagarem um canal usado pelo bot, ele esquece o id e recria depois."""
    c = cfg(channel.guild.id)
    mudou = False
    if c["canal_envio_id"] == channel.id:
        c["canal_envio_id"] = None
        mudou = True
    if c["oracao_canal_id"] == channel.id:
        c["oracao_canal_id"] = None
        mudou = True
    if c["canal_config_id"] == channel.id:
        c["canal_config_id"] = c["painel_canal_id"] = c["painel_msg_id"] = None
        mudou = True
    if mudou:
        salvar()


_ultima_tentativa: dict = {}
_alertados: set = set()


@tasks.loop(seconds=20)
async def verificar_horario():
    for guild in bot.guilds:
        try:
            c = cfg(guild.id)
            if not c["ativo"] or not c["envios"]:
                continue
            try:
                agora = datetime.now(ZoneInfo(c["fuso"]))
            except ZoneInfoNotFoundError:
                continue
            hoje = agora.date().isoformat()
            minutos = agora.hour * 60 + agora.minute
            primeiro = min(c["envios"], key=lambda e: (e["hora"], e["id"]))
            for e in list(c["envios"]):
                h, m = map(int, e["hora"].split(":"))
                atraso = minutos - (h * 60 + m)
                if not (0 <= atraso <= TOLERANCIA_MIN) or e["ultimo_envio"] == hoje:
                    continue
                chave = (guild.id, e["id"])
                if time.monotonic() - _ultima_tentativa.get(chave, 0) < 60:
                    continue  # espera 1 min entre tentativas que falharam
                _ultima_tentativa[chave] = time.monotonic()
                especial = achar_data_especial(c, agora.date()) if e is primeiro else None
                ok, info = await enviar_versiculo(guild, e, especial)
                if ok:
                    e["ultimo_envio"] = hoje
                    salvar()
                else:
                    print(f"[aviso] {guild.name}: envio das {e['hora']} falhou: {info}")
                    aviso = (guild.id, e["id"], hoje)
                    if aviso not in _alertados:
                        _alertados.add(aviso)
                        await alertar(
                            guild,
                            f"O envio das **{e['hora']}** falhou: {info}\n"
                            f"Vou tentar de novo por até {TOLERANCIA_MIN} minutos.")
        except Exception as ex:
            print(f"[erro] verificar_horario({guild.name}): {type(ex).__name__}: {ex}")
    if len(_alertados) > 500:
        _alertados.clear()


@verificar_horario.before_loop
async def _antes():
    await client.wait_until_ready()


# -------------------------------------------------------- SLASH COMMANDS ---
def restrito(func):
    """Só em servidor, só no canal de configuração, só com Gerenciar Servidor."""

    async def predicado(interaction: discord.Interaction) -> bool:
        if interaction.guild is None:
            raise app_commands.CheckFailure("Use este comando dentro de um servidor.")
        c = cfg(interaction.guild_id)
        if not (interaction.channel_id == c["canal_config_id"]
                or interaction.channel.name == CANAL_CONFIG):
            raise app_commands.CheckFailure(f"Use este comando em #{CANAL_CONFIG}.")
        if not interaction.user.guild_permissions.manage_guild:
            raise app_commands.CheckFailure(
                "Você precisa da permissão Gerenciar Servidor.")
        return True

    func = app_commands.check(predicado)(func)
    func = app_commands.guild_only()(func)
    func = app_commands.default_permissions(manage_guild=True)(func)
    return func


@tree.error
async def on_app_error(interaction: discord.Interaction, erro: app_commands.AppCommandError):
    if isinstance(erro, app_commands.CommandOnCooldown):
        msg = f"⏳ Calma! Tente de novo em {erro.retry_after:.0f}s."
    elif isinstance(erro, app_commands.CheckFailure):
        msg = f"🚫 {erro}"
    else:
        print(f"[erro] {type(erro).__name__}: {erro}")
        msg = "❌ Ocorreu um erro inesperado."
    try:
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)
    except discord.HTTPException:
        pass


async def _responder(interaction: discord.Interaction, msg: str):
    await interaction.response.send_message(msg, ephemeral=True)
    await atualizar_painel(interaction.guild)


@tree.command(name="painel", description="Recria o painel de configuração neste canal")
@restrito
async def painel(interaction: discord.Interaction):
    c = cfg(interaction.guild_id)
    if c["painel_canal_id"] and c["painel_msg_id"]:
        antigo = interaction.guild.get_channel(c["painel_canal_id"])
        if antigo:
            try:
                await (await antigo.fetch_message(c["painel_msg_id"])).delete()
            except (discord.NotFound, discord.Forbidden):
                pass
    await interaction.response.send_message("✅ Painel criado!", ephemeral=True)
    msg = await interaction.channel.send(
        embed=embed_painel(interaction.guild), view=PainelView())
    c["painel_canal_id"] = interaction.channel.id
    c["painel_msg_id"] = msg.id
    salvar()


@tree.command(name="status", description="Mostra a configuração atual")
@restrito
async def status(interaction: discord.Interaction):
    await interaction.response.send_message(
        embed=embed_painel(interaction.guild), ephemeral=True)


# ---- horários ----
@tree.command(name="horarios", description="Lista os horários de envio")
@restrito
async def horarios(interaction: discord.Interaction):
    await interaction.response.send_message(
        texto_horarios(cfg(interaction.guild_id)), ephemeral=True)


async def livro_autocomplete(interaction: discord.Interaction, atual: str):
    n = normalizar(atual)
    opcoes = [
        ("Usar o livro padrão", "padrao"),
        ("Bíblia inteira (aleatório)", "todos"),
        ("Antigo Testamento", "AT"),
        ("Novo Testamento", "NT"),
    ] + [(nome, cod) for cod, (nome, _) in LIVROS.items()]
    return [app_commands.Choice(name=nome, value=cod)
            for nome, cod in opcoes if n in normalizar(nome)][:25]


async def livro_padrao_autocomplete(interaction: discord.Interaction, atual: str):
    return [ch for ch in await livro_autocomplete(interaction, atual)
            if ch.value != "padrao"]


async def envio_autocomplete(interaction: discord.Interaction, atual: str):
    c = cfg(interaction.guild_id)
    envios = sorted(c["envios"], key=lambda e: e["hora"])
    return [app_commands.Choice(
                name=e["hora"] + " — " + (
                    nome_livro_config(e["livro"]) if e["livro"] else "livro padrão"),
                value=str(e["id"]))
            for e in envios if atual in e["hora"]][:25]


TRAD_CHOICES = [app_commands.Choice(name=f"{k} — {v}", value=k)
                for k, v in TRADUCOES.items()]
TRAD_CHOICES_ENVIO = [app_commands.Choice(name="Usar a tradução padrão", value="padrao")] \
    + TRAD_CHOICES


@tree.command(name="horario_add", description="Adiciona um horário de envio")
@app_commands.describe(
    horario="Ex: 08:30, 7h30 ou 20h",
    livro="Livro só deste envio (vazio = padrão)",
    traducao="Tradução só deste envio (vazio = padrão)")
@app_commands.autocomplete(livro=livro_autocomplete)
@app_commands.choices(traducao=TRAD_CHOICES_ENVIO)
@restrito
async def horario_add(interaction: discord.Interaction, horario: str,
                      livro: Optional[str] = None,
                      traducao: Optional[app_commands.Choice[str]] = None):
    c = cfg(interaction.guild_id)
    ok, msg = aplicar_envio(c, horario, livro, traducao.value if traducao else None)
    await _responder(interaction, msg)


@tree.command(name="horario_editar", description="Edita um horário de envio")
@app_commands.describe(
    horario="Qual envio editar",
    novo_horario="Novo horário (opcional)",
    livro="Novo livro (opcional; 'Usar o livro padrão' limpa)",
    traducao="Nova tradução (opcional)")
@app_commands.autocomplete(horario=envio_autocomplete, livro=livro_autocomplete)
@app_commands.choices(traducao=TRAD_CHOICES_ENVIO)
@restrito
async def horario_editar(interaction: discord.Interaction, horario: str,
                         novo_horario: Optional[str] = None,
                         livro: Optional[str] = None,
                         traducao: Optional[app_commands.Choice[str]] = None):
    c = cfg(interaction.guild_id)
    envio = next((e for e in c["envios"] if str(e["id"]) == horario), None)
    if envio is None:
        return await interaction.response.send_message(
            "⚠️ Escolha um envio da lista.", ephemeral=True)
    ok, msg = aplicar_envio(
        c,
        novo_horario or envio["hora"],
        livro if livro is not None else (envio["livro"] or ""),
        traducao.value if traducao else (envio["traducao"] or ""),
        envio)
    await _responder(interaction, msg)


@tree.command(name="horario_remover", description="Remove um horário de envio")
@app_commands.describe(horario="Qual envio remover")
@app_commands.autocomplete(horario=envio_autocomplete)
@restrito
async def horario_remover(interaction: discord.Interaction, horario: str):
    c = cfg(interaction.guild_id)
    antes = len(c["envios"])
    c["envios"] = [e for e in c["envios"] if str(e["id"]) != horario]
    if len(c["envios"]) == antes:
        return await interaction.response.send_message(
            "⚠️ Escolha um envio da lista.", ephemeral=True)
    salvar()
    await _responder(interaction, "🗑️ Horário removido.")


# ---- padrões gerais ----
async def fuso_autocomplete(interaction: discord.Interaction, atual: str):
    atual = atual.lower()
    zonas = [z for z in sorted(available_timezones()) if atual in z.lower()]
    return [app_commands.Choice(name=z, value=z) for z in zonas[:25]]


@tree.command(name="fuso", description="Define o fuso horário")
@app_commands.describe(nome="Ex: America/Sao_Paulo")
@app_commands.autocomplete(nome=fuso_autocomplete)
@restrito
async def fuso(interaction: discord.Interaction, nome: str):
    if not fuso_valido(nome):
        return await interaction.response.send_message(
            "⚠️ Fuso inválido. Escolha uma das opções sugeridas.", ephemeral=True)
    c = cfg(interaction.guild_id)
    c["fuso"] = nome
    for e in c["envios"]:
        marcar_se_passou(c, e)
    salvar()
    await _responder(interaction, f"🌎 Fuso definido para **{nome}**.")


@tree.command(name="livro", description="Livro padrão (ou AT / NT / Bíblia inteira)")
@app_commands.describe(livro="Comece a digitar o nome do livro")
@app_commands.autocomplete(livro=livro_padrao_autocomplete)
@restrito
async def livro(interaction: discord.Interaction, livro: str):
    cod = resolver_livro(livro)
    if cod is None:
        return await interaction.response.send_message(
            "⚠️ Não reconheci esse livro. Escolha uma das opções sugeridas.",
            ephemeral=True)
    cfg(interaction.guild_id)["livro"] = cod
    salvar()
    await _responder(interaction, f"📚 Livro padrão: **{nome_livro_config(cod)}**.")


@tree.command(name="traducao", description="Tradução padrão da Bíblia")
@app_commands.describe(traducao="Tradução desejada")
@app_commands.choices(traducao=TRAD_CHOICES)
@restrito
async def traducao(interaction: discord.Interaction, traducao: app_commands.Choice[str]):
    cfg(interaction.guild_id)["traducao"] = traducao.value
    salvar()
    await _responder(interaction, f"📜 Tradução padrão: **{traducao.name}**.")
    if AUTO_BAIXAR and not os.path.exists(caminho_local(traducao.value)):
        asyncio.create_task(baixar_pendentes())


@tree.command(name="cargo", description="Cargo marcado no envio (vazio = remover)")
@app_commands.describe(cargo="Cargo a marcar")
@restrito
async def cargo(interaction: discord.Interaction, cargo: Optional[discord.Role] = None):
    cfg(interaction.guild_id)["cargo_id"] = cargo.id if cargo else None
    salvar()
    await _responder(
        interaction,
        f"🔔 O cargo **{cargo.name}** será marcado." if cargo
        else "🔕 Nenhum cargo será marcado.")


@tree.command(name="canal",
              description="Canal dos versículos (vazio = canal padrão automático)")
@app_commands.describe(canal="Canal de texto de destino")
@restrito
async def canal(interaction: discord.Interaction,
                canal: Optional[discord.TextChannel] = None):
    await interaction.response.defer(ephemeral=True)
    c = cfg(interaction.guild_id)
    if canal:
        c["canal_envio_id"] = canal.id
        salvar()
        msg = f"📢 Os versículos serão enviados em {canal.mention}."
    else:
        c["canal_envio_id"] = None
        salvar()
        try:
            padrao = await obter_canal_envio(interaction.guild)
            msg = f"📢 Canal padrão: {padrao.mention}."
        except discord.Forbidden:
            msg = "❌ Não tenho permissão de **Gerenciar Canais** para criar o canal."
    await interaction.followup.send(msg, ephemeral=True)
    await atualizar_painel(interaction.guild)


@tree.command(name="aparencia", description="Personaliza a mensagem do versículo")
@app_commands.describe(
    titulo="Título da mensagem",
    saudacao="Texto acima do versículo (use - para apagar)",
    reacao="Emoji adicionado automaticamente (use - para nenhum)",
    formato="Como a mensagem é montada",
    evitar_repetir="Evita repetir versículos já enviados")
@app_commands.choices(formato=[
    app_commands.Choice(name="Embed (caixa colorida)", value="embed"),
    app_commands.Choice(name="Texto simples", value="texto"),
])
@restrito
async def aparencia(interaction: discord.Interaction,
                    titulo: Optional[str] = None,
                    saudacao: Optional[str] = None,
                    reacao: Optional[str] = None,
                    formato: Optional[app_commands.Choice[str]] = None,
                    evitar_repetir: Optional[bool] = None):
    c = cfg(interaction.guild_id)
    if titulo is not None:
        c["titulo"] = titulo[:80]
    if saudacao is not None:
        c["saudacao"] = "" if saudacao.strip() == "-" else saudacao[:300]
    if reacao is not None:
        c["reacao"] = "" if reacao.strip() == "-" else reacao.strip()[:10]
    if formato is not None:
        c["formato"] = formato.value
    if evitar_repetir is not None:
        c["evitar_repetir"] = evitar_repetir
    salvar()
    await _responder(interaction, "🎨 Aparência atualizada!")


@tree.command(name="ativar", description="Liga o envio diário")
@restrito
async def ativar(interaction: discord.Interaction):
    cfg(interaction.guild_id)["ativo"] = True
    salvar()
    await _responder(interaction, "✅ Envio diário **ativado**.")


@tree.command(name="pausar", description="Pausa o envio diário")
@restrito
async def pausar(interaction: discord.Interaction):
    cfg(interaction.guild_id)["ativo"] = False
    salvar()
    await _responder(interaction, "⏸️ Envio diário **pausado**.")


@tree.command(name="enviar", description="Envia um versículo agora (teste)")
@restrito
async def enviar(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    ok, info = await enviar_versiculo(interaction.guild, teste=True)
    await interaction.followup.send(
        f"📨 Enviado em {info}!" if ok else f"❌ Não consegui enviar: {info}",
        ephemeral=True)


# ---- áudio ----
@tree.command(name="audio", description="Configura o áudio dos versículos")
@app_commands.describe(
    modo="Desligado, mp3 anexado ou botão Ouvir",
    voz="Voz usada na leitura",
    velocidade="Velocidade da fala",
    ler_referencia="Ler também 'Salmos, capítulo 23, versículo 1' antes do texto",
    testar="Gera uma prévia da voz")
@app_commands.choices(
    modo=[app_commands.Choice(name=v, value=k) for k, v in AUDIO_MODOS.items()],
    voz=[app_commands.Choice(name=v[0], value=k) for k, v in VOZES.items()],
    velocidade=[app_commands.Choice(name=lbl, value=val) for val, lbl in VELOCIDADES])
@restrito
async def audio(interaction: discord.Interaction,
                modo: Optional[app_commands.Choice[str]] = None,
                voz: Optional[app_commands.Choice[str]] = None,
                velocidade: Optional[app_commands.Choice[int]] = None,
                ler_referencia: Optional[bool] = None,
                testar: Optional[bool] = None):
    await interaction.response.defer(ephemeral=True)
    c = cfg(interaction.guild_id)
    if modo is not None:
        c["audio_modo"] = modo.value
    if voz is not None:
        c["voz"] = voz.value
    if velocidade is not None:
        c["velocidade"] = velocidade.value
    if ler_referencia is not None:
        c["audio_ler_ref"] = ler_referencia
    salvar()
    resumo = texto_audio_painel(c) + f"\nModo: **{AUDIO_MODOS[c['audio_modo']]}**" \
        f" • voz **{VOZES.get(c['voz'], (c['voz'],))[0]}**" \
        f" • velocidade **{fmt_vel(c['velocidade'])}**" \
        f" • ler referência: **{sn(c['audio_ler_ref'])}**"
    if testar:
        try:
            caminho = await audio_de_texto(
                interaction.guild, c,
                "A paz do Senhor! Este é um teste da voz escolhida para a Palavra do Dia.",
                "ARA")
            await interaction.followup.send(
                resumo, file=discord.File(caminho, filename="teste-voz.mp3"),
                ephemeral=True)
        except Exception as e:
            await interaction.followup.send(
                f"{resumo}\n❌ Não consegui gerar a prévia: {e}", ephemeral=True)
    else:
        await interaction.followup.send(resumo, ephemeral=True)
    await atualizar_painel(interaction.guild)


# ---- plano de leitura / extras ----
@tree.command(name="plano", description="Plano de leitura: um capítulo por envio, em ordem")
@app_commands.describe(
    modo="Aleatório (um versículo) ou plano de leitura (um capítulo)",
    iniciar="Onde começar. Ex: João 5 (precisa estar dentro do livro padrão)")
@app_commands.choices(modo=[
    app_commands.Choice(name="🎲 Versículos aleatórios", value="aleatorio"),
    app_commands.Choice(name="📖 Plano de leitura (capítulos)", value="plano"),
])
@restrito
async def plano(interaction: discord.Interaction,
                modo: Optional[app_commands.Choice[str]] = None,
                iniciar: Optional[str] = None):
    c = cfg(interaction.guild_id)
    if iniciar:
        r = parse_referencia(iniciar)
        if r is None or r[2] is not None:
            return await interaction.response.send_message(
                "⚠️ Use um capítulo, por exemplo `João 5` ou `Salmos 119`.", ephemeral=True)
        if (r[0], r[1]) not in lista_capitulos(c["livro"]):
            return await interaction.response.send_message(
                f"⚠️ Esse capítulo está fora do escopo atual "
                f"(**{nome_livro_config(c['livro'])}**). Ajuste com `/livro` antes.",
                ephemeral=True)
        c["plano_prox"] = [r[0], r[1]]
    if modo is not None:
        c["modo"] = modo.value
    salvar()
    await _responder(
        interaction,
        f"📖 Plano de leitura **{'ligado' if c['modo'] == 'plano' else 'desligado'}**. "
        f"Próxima leitura: **{proxima_leitura(c)}**.")


@tree.command(name="biblia_local",
              description="Baixa a Bíblia para funcionar sem depender da internet")
@app_commands.describe(traducao="Tradução a baixar (vazio = mostra o status)")
@app_commands.choices(traducao=TRAD_CHOICES)
@restrito
async def biblia_local(interaction: discord.Interaction,
                       traducao: Optional[app_commands.Choice[str]] = None):
    if traducao is None:
        return await interaction.response.send_message(status_local(), ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    ok, msg = await baixar_biblia_local(traducao.value)
    await interaction.followup.send(
        f"✅ **{traducao.value}** baixada ({msg})." if ok
        else f"❌ Não consegui baixar **{traducao.value}**: {msg}", ephemeral=True)


async def data_autocomplete(interaction: discord.Interaction, atual: str):
    c = cfg(interaction.guild_id)
    return [app_commands.Choice(
                name=f"{d['dia']:02d}/{d['mes']:02d}" + (f" — {d['ref']}" if d["ref"] else ""),
                value=f"{d['dia']}/{d['mes']}")
            for d in c["datas_custom"]][:25]


@tree.command(name="datas", description="Mostra as datas especiais")
@restrito
async def datas(interaction: discord.Interaction):
    c = cfg(interaction.guild_id)
    hoje = datetime.now(ZoneInfo(c["fuso"])).date() if fuso_valido(c["fuso"]) else date.today()
    nativas = sorted(datas_builtin(hoje.year).items())
    linhas = [f"**Datas automáticas ({'ligadas' if c['datas_especiais'] else 'desligadas'}):**"]
    for d, (nome, _, ref) in nativas:
        cod, cap, ini, fim = ref
        refx = f"{LIVROS[cod][0]} {cap}:{ini}" + (f"-{fim}" if fim != ini else "")
        linhas.append(f"`{d.day:02d}/{d.month:02d}` {nome} — {refx}")
    linhas.append("\n**Suas datas:**")
    if c["datas_custom"]:
        for d in c["datas_custom"]:
            extra = f" — {d['ref']}" if d["ref"] else ""
            linhas.append(f"`{d['dia']:02d}/{d['mes']:02d}`{extra} {d['mensagem'][:60]}")
    else:
        linhas.append("_Nenhuma. Use `/data_add`._")
    await interaction.response.send_message("\n".join(linhas)[:1990], ephemeral=True)


@tree.command(name="data_add", description="Adiciona uma data especial sua")
@app_commands.describe(
    data="Dia e mês, ex: 25/12",
    versiculo="Referência opcional, ex: Salmos 23:1-3",
    mensagem="Mensagem opcional, ex: Feliz aniversário do servidor!")
@restrito
async def data_add(interaction: discord.Interaction, data: str,
                   versiculo: Optional[str] = None, mensagem: Optional[str] = None):
    ok, msg = adicionar_data_custom(cfg(interaction.guild_id), data, versiculo, mensagem)
    await _responder(interaction, msg)


@tree.command(name="data_remover", description="Remove uma data especial sua")
@app_commands.describe(data="Qual data remover")
@app_commands.autocomplete(data=data_autocomplete)
@restrito
async def data_remover(interaction: discord.Interaction, data: str):
    c = cfg(interaction.guild_id)
    dm = parse_dia_mes(data)
    antes = len(c["datas_custom"])
    if dm:
        c["datas_custom"] = [d for d in c["datas_custom"]
                             if not (d["dia"] == dm[0] and d["mes"] == dm[1])]
    if len(c["datas_custom"]) == antes:
        return await interaction.response.send_message(
            "⚠️ Escolha uma data da lista.", ephemeral=True)
    salvar()
    await _responder(interaction, "🗑️ Data removida.")


# ---- comandos para todos os membros ----
@tree.command(name="versiculo", description="Receba um versículo agora")
@app_commands.describe(
    referencia="Passagem exata. Ex: João 3:16 ou Salmos 23:1-3",
    livro="Versículo aleatório de um livro (ou AT / NT)",
    tema="Versículo sobre um tema. Ex: esperança, paz, coragem",
    traducao="Tradução (padrão: a do servidor)",
    audio="Anexar o áudio da leitura")
@app_commands.autocomplete(livro=livro_padrao_autocomplete)
@app_commands.choices(traducao=TRAD_CHOICES)
@app_commands.guild_only()
@app_commands.checks.cooldown(1, 20.0, key=lambda i: (i.guild_id, i.user.id))
async def versiculo(interaction: discord.Interaction,
                    referencia: Optional[str] = None,
                    livro: Optional[str] = None,
                    tema: Optional[str] = None,
                    traducao: Optional[app_commands.Choice[str]] = None,
                    audio: Optional[bool] = False):
    c = cfg(interaction.guild_id)
    trad = traducao.value if traducao else c["traducao"]
    await interaction.response.defer()
    try:
        if referencia:
            r = parse_referencia(referencia)
            if r is None:
                raise RuntimeError("não entendi a referência. Ex: `João 3:16` ou `Salmos 23`")
            p = await passagem_ref(trad, *r)
        elif tema:
            p = await passagem_tema(trad, tema.strip())
        else:
            escopo = resolver_livro(livro) if livro else None
            p, erro = await passagem_aleatoria(trad, escopo or c["livro"])
            if p is None:
                raise RuntimeError(erro)
        msgs = montar_mensagens({**c, "saudacao": ""}, p)
        arquivo = None
        aviso = ""
        if audio:
            try:
                caminho = await audio_de_texto(
                    interaction.guild, c, texto_para_audio(c, p), p["traducao"])
                arquivo = discord.File(caminho, filename="versiculo.mp3")
            except Exception as e:
                aviso = f"\n_(áudio indisponível: {e})_"
        for i, (texto, emb) in enumerate(msgs):
            kw = {}
            if texto or (i == 0 and aviso):
                kw["content"] = (texto or "") + (aviso if i == 0 else "")
            if emb:
                kw["embed"] = emb
            if i == 0 and arquivo:
                kw["file"] = arquivo
            await interaction.followup.send(**kw)
    except Exception as e:
        await interaction.edit_original_response(
            content=f"❌ Não consegui buscar o versículo: {e}")


@tree.command(name="oracao", description="Envie um pedido de oração para a comunidade")
@app_commands.describe(pedido="Seu pedido de oração", anonimo="Esconder o seu nome")
@app_commands.guild_only()
@app_commands.checks.cooldown(1, 60.0, key=lambda i: (i.guild_id, i.user.id))
async def oracao(interaction: discord.Interaction,
                 pedido: app_commands.Range[str, 5, 1000],
                 anonimo: Optional[bool] = False):
    c = cfg(interaction.guild_id)
    if not c["oracao_ativo"]:
        return await interaction.response.send_message(
            "🙏 Os pedidos de oração estão desativados neste servidor.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    try:
        canal_oracao = await obter_canal_oracao(interaction.guild)
    except discord.Forbidden:
        return await interaction.followup.send(
            "❌ Não tenho permissão para criar o canal de orações.", ephemeral=True)
    autor = "Anônimo" if anonimo else interaction.user.display_name
    emb = discord.Embed(title="🙏 Pedido de oração", description=pedido,
                        color=discord.Color.blue())
    emb.add_field(name="🙏 Orando", value="0", inline=False)
    emb.set_footer(text=f"Pedido de {autor}")
    msg = await canal_oracao.send(
        embed=emb, view=OracaoView(), allowed_mentions=discord.AllowedMentions.none())
    c["oracoes"][str(msg.id)] = {
        "autor": interaction.user.id, "orando": [], "respondida": False}
    aparar(c["oracoes"], MAX_ORACOES)
    salvar()
    await interaction.followup.send(
        f"🙏 Seu pedido foi enviado em {canal_oracao.mention}.", ephemeral=True)


# ------------------------------------------------------------------ MAIN ---

# Logs no console
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("central-de-bots")

# ---------------------------------------------------------------
# 3) ESTADO GLOBAL
# ---------------------------------------------------------------
usuarios_ativos: set[int] = set()    # um pedido por vez por usuário
lock_arquivo = asyncio.Lock()        # protege a escrita do bot_gerado.py
lock_indice = asyncio.Lock()         # protege o índice da biblioteca
tarefas_em_segundo_plano: set = set()  # evita que tarefas sejam coletadas pelo GC
_ultimo_id_mem = 0                   # último ID usado (reserva se o disco falhar)
modelo_fixo = None                   # modelo escolhido com !modelo (None = automático)
_backup_task = None


# ---------------------------------------------------------------
# 4) ERRO PERSONALIZADO E TIPOS
# ---------------------------------------------------------------
class HordeError(Exception):
    """Erro amigável (mostrado ao usuário)."""

    def __init__(self, mensagem: str, sem_worker: bool = False):
        super().__init__(mensagem)
        self.sem_worker = sem_worker  # True quando nenhum worker online atende o pedido


@dataclass
class Origem:
    """Arquivo de entrada (anexado pelo usuário ou resultado anterior)."""
    nome: str
    conteudo: str


# ---------------------------------------------------------------
# 5) PERSISTÊNCIA: CONFIG E BIBLIOTECA
# ---------------------------------------------------------------
def _ler_json(caminho: str, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def _gravar_json(caminho: str, dados) -> None:
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(tmp, caminho)


def carregar_config() -> None:
    """Carrega o modelo fixo salvo (se houver)."""
    global modelo_fixo
    modelo_fixo = _ler_json(CONFIG_PATH, {}).get("modelo_fixo")


def salvar_config() -> None:
    try:
        _gravar_json(CONFIG_PATH, {"modelo_fixo": modelo_fixo})
    except OSError as e:
        log.warning("Não consegui salvar a config: %s", e)


def palavras_modelo() -> list[str]:
    """Palavras-chave dos modelos desejados (o modelo fixo tem prioridade)."""
    return [modelo_fixo] if modelo_fixo else list(MODEL_KEYWORDS)


async def salvar_na_biblioteca(tipo: str, nome: str, conteudo: bytes, pedido: str,
                               modelo: str, autor) -> dict:
    """Guarda o arquivo com número de versão e registra no índice."""
    global _ultimo_id_mem
    async with lock_indice:
        indice = _ler_json(INDICE_PATH, {"ultimo_id": 0, "itens": []})
        novo_id = max(indice.get("ultimo_id", 0), _ultimo_id_mem) + 1
        _ultimo_id_mem = novo_id
        seguro = re.sub(r"[^\w.\-]", "_", nome)
        arquivo = f"{novo_id:04d}_{seguro}"
        item = {
            "id": novo_id, "tipo": tipo, "nome": nome, "arquivo": arquivo,
            "pedido": pedido[:300], "modelo": modelo, "usuario": str(autor),
            "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "categoria": ("python" if nome.lower().endswith(".py") else "documentacao" if nome.lower().endswith((".md", ".txt")) else "web" if nome.lower().lower().endswith((".html", ".css", ".js", ".ts")) else "outros"),
            "tamanho_bytes": len(conteudo),
        }
        try:
            os.makedirs(BIBLIOTECA_DIR, exist_ok=True)
            with open(os.path.join(BIBLIOTECA_DIR, arquivo), "wb") as f:
                f.write(conteudo)
            indice["ultimo_id"] = novo_id
            indice.setdefault("itens", []).append(item)
            _gravar_json(INDICE_PATH, indice)
        except OSError as e:
            log.warning("Não consegui gravar a biblioteca em disco: %s", e)
            item["arquivo"] = None
    return item


async def sincronizar_ids() -> None:
    """Se o índice local estiver vazio (ex.: disco apagado), descobre o maior ID
    já publicado no canal de histórico para não repetir números."""
    global _ultimo_id_mem
    if _ler_json(INDICE_PATH, {}).get("ultimo_id", 0) > 0:
        return
    maior = 0
    for guild in bot.guilds:
        canal = discord.utils.get(guild.text_channels, name=CANAL_HISTORICO)
        if canal is None:
            continue
        try:
            async for m in canal.history(limit=300):
                if m.author.id == bot.user.id:
                    achou = re.match(r"📦 \*\*#(\d+)\*\*", m.content)
                    if achou:
                        maior = max(maior, int(achou.group(1)))
        except discord.HTTPException:
            pass
    if maior:
        _ultimo_id_mem = maior
        log.info("IDs sincronizados com o canal de histórico (último: #%d)", maior)


async def postar_historico(guild: discord.Guild, item: dict, conteudo: bytes) -> None:
    """Publica o arquivo no canal #historico-ia (backup durável no próprio Discord)."""
    canal = discord.utils.get(guild.text_channels, name=CANAL_HISTORICO)
    if canal is None:
        return
    texto = (f"📦 **#{item['id']}** · {item['tipo']} · `{item['nome']}`\n"
             f"👤 {item['usuario']} · 🧠 `{item['modelo']}` · 📅 {item['data']}\n"
             f"📝 {item['pedido'][:300]}")
    try:
        await canal.send(texto[:2000], file=discord.File(io.BytesIO(conteudo), filename=item["nome"]),
                         allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as e:
        log.warning("Falha ao postar no histórico: %s", e)


async def log_canal(guild: discord.Guild, nome_canal: str, texto: str) -> None:
    """Envia uma linha de log para um canal do servidor (se existir)."""
    canal = discord.utils.get(guild.text_channels, name=nome_canal)
    if canal is None:
        return
    try:
        await canal.send(texto[:2000], allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException:
        pass


# ---------------------------------------------------------------
# 6) PERMISSÕES
# ---------------------------------------------------------------
def eh_dono(membro) -> bool:
    """Dono do servidor, administrador ou quem tem o cargo 'Dono'."""
    if not isinstance(membro, discord.Member):
        return False
    return (membro.guild_permissions.administrator
            or membro.id == membro.guild.owner_id
            or any(r.name == CARGO_DONO for r in membro.roles))


def pode_usar_ia(membro) -> bool:
    """Se o cargo 'Dono' existir, só ele usa a IA. Se não existir, todos podem."""
    if discord.utils.get(membro.guild.roles, name=CARGO_DONO) is None:
        return True
    return eh_dono(membro)


# ---------------------------------------------------------------
# 7) FUNÇÕES AUXILIARES (formatação, prompts, código)
# ---------------------------------------------------------------
def formatar_tempo(segundos: float) -> str:
    segundos = int(max(0, segundos))
    return f"{segundos // 60:02d}:{segundos % 60:02d}"


def barra_progresso(percentual: float, tamanho: int = 20) -> str:
    percentual = max(0, min(100, percentual))
    cheios = int(tamanho * percentual / 100)
    return f"[{'█' * cheios}{'░' * (tamanho - cheios)}] {int(percentual)}%"


def montar_prompt_criar(pedido: str) -> str:
    """Prompt para CRIAR um bot novo. Termina abrindo o bloco de código."""
    return (
        "### System:\n"
        "Você é um programador Python sênior, especialista em discord.py 2.x. "
        "Responda SOMENTE com um único bloco de código Python, sem explicações.\n\n"
        "### Instruction:\n"
        "Crie um bot de Discord COMPLETO e funcional em Python com base no pedido abaixo.\n"
        "Regras obrigatórias:\n"
        "- Use discord.py 2.x e discord.ext.commands\n"
        "- Leia o token com os.getenv('DISCORD_TOKEN') (nunca coloque o token no código)\n"
        "- Ative intents: intents = discord.Intents.default(); intents.message_content = True\n"
        "- Ignore mensagens de outros bots\n"
        "- Inclua imports, comentários explicando cada seção, tratamento de erros e bot.run(token)\n"
        "- Entregue o código completo, sem omitir partes\n\n"
        f"Pedido do usuário: {pedido}\n\n"
        "### Response:\n"
        "```python\n"
    )


def montar_prompt_editar(pedido: str, nome: str, conteudo: str, linguagem: str) -> str:
    """Prompt para EDITAR um arquivo existente. Termina abrindo o bloco de código."""
    return (
        "### System:\n"
        "Você é um programador sênior. Você receberá um arquivo e um pedido de alteração. "
        "Devolva o arquivo COMPLETO já alterado, em um único bloco de código, sem explicações. "
        "Aplique somente as mudanças pedidas e preserve todo o restante exatamente como está. "
        "NUNCA omita partes: não use '...' nem comentários como 'resto do código'.\n\n"
        "### Instruction:\n"
        f"Pedido de alteração: {pedido}\n\n"
        f"Arquivo original ({nome}):\n"
        f"```{linguagem}\n{conteudo}\n```\n\n"
        "### Response:\n"
        f"```{linguagem}\n"
    )


INSTRUCOES_TEXTO = {
    "revisar": ("Faça uma revisão de código. Liste em português, em tópicos curtos, os bugs, riscos de "
                "segurança (ex.: token escrito no código), más práticas e melhorias, citando a linha ou "
                "o trecho quando possível. NÃO reescreva o arquivo."),
    "explicar": ("Explique em português, de forma simples e organizada, o que este arquivo faz, "
                 "seção por seção. NÃO reescreva o arquivo."),
    "documentar": ("Escreva um README.md em português, em Markdown, com: descrição, requisitos, "
                   "instalação, variáveis de ambiente, comandos disponíveis e como executar. "
                   "Baseie-se SOMENTE no arquivo."),
}


def montar_prompt_texto(tarefa: str, nota: str, nome: str, conteudo: str, linguagem: str) -> str:
    """Prompt para tarefas de texto (revisar, explicar, documentar)."""
    extra = f"\nObservação do usuário: {nota}\n" if nota else ""
    return (
        "### System:\n"
        "Você é um engenheiro de software sênior. Responda em português, de forma objetiva.\n\n"
        "### Instruction:\n"
        f"{INSTRUCOES_TEXTO[tarefa]}{extra}\n"
        f"Arquivo ({nome}):\n```{linguagem}\n{conteudo}\n```\n\n"
        "### Response:\n"
    )


def extrair_codigo(texto: str) -> str:
    """Extrai o código da resposta. O prompt já abre o bloco de código, então o
    texto é o código até a primeira cerca ``` (que fecha o bloco)."""
    t = texto.lstrip("\n")
    if t.lstrip().startswith("```"):          # o modelo repetiu a cerca de abertura
        t = t.lstrip()
        t = t.split("\n", 1)[1] if "\n" in t else ""
    return t.split("```")[0].rstrip() + "\n"


def bloco_fechado(texto: str) -> bool:
    """True se o modelo já fechou o bloco de código (resposta completa)."""
    t = texto.lstrip()
    if t.startswith("```"):
        t = t[3:]
        t = t.split("\n", 1)[1] if "\n" in t else ""
    return "```" in t


def limpar_markdown(texto: str) -> str:
    """Remove uma cerca externa ```markdown ... ``` se o modelo embrulhou o README."""
    t = texto.strip()
    if re.match(r"```(?:markdown|md)\s*\n", t):
        t = t.split("\n", 1)[1]
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
    return t.strip() + "\n"


def verificar_sintaxe(codigo: str):
    """Para Python: devolve None se OK, ou uma descrição do erro de sintaxe."""
    try:
        ast.parse(codigo)
        return None
    except SyntaxError as e:
        return f"linha {e.lineno}: {e.msg}"


def tamanho_em_b(nome: str):
    """Tamanho do modelo em bilhões de parâmetros, pelo nome (ou None)."""
    achados = re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*[bB](?![a-zA-Z])", nome)
    return max(float(x) for x in achados) if achados else None


def calcular_contexto(prompt: str, max_length: int) -> int:
    """Contexto necessário (tokens) para prompt + resposta."""
    if int(len(prompt) / 3) + 256 > CTX_MAX:
        raise HordeError("O arquivo é grande demais para os modelos do AI Horde. Envie um trecho menor.")
    estimativa = int(len(prompt) / 3) + max_length + 64
    ctx = ((estimativa + 1023) // 1024) * 1024
    return max(CTX_MIN, min(ctx, CTX_MAX))


def gerar_requirements(codigo: str) -> tuple[list[str], list[str]]:
    """Lê os imports de um .py e devolve (pacotes_pip, nomes_ignorados_da_stdlib)."""
    arvore = ast.parse(codigo)
    stdlib = getattr(sys, "stdlib_module_names", STDLIB_FALLBACK)
    pacotes, std = set(), set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            nomes = [a.name.split(".")[0] for a in no.names]
        elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
            nomes = [no.module.split(".")[0]]
        else:
            continue
        for n in nomes:
            (std if n in stdlib else pacotes).add(n)
    return sorted({MAPA_PACOTES.get(n, n) for n in pacotes}, key=str.lower), sorted(std)


def eh_imagem(anexo: discord.Attachment) -> bool:
    """Identifica imagens aceitas como referência visual."""
    return os.path.splitext(anexo.filename)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif")


def validar_anexo(anexo: discord.Attachment):
    """Valida extensão e tamanho sem confundir imagem com arquivo de texto."""
    ext = os.path.splitext(anexo.filename)[1].lower()
    if ext not in EXTENSOES_PERMITIDAS:
        return (f"📎 Formato `{ext or 'sem extensão'}` não aceito. "
                f"Formatos aceitos: {', '.join(EXTENSOES_PERMITIDAS)}")
    limite = MAX_BYTES_IMAGEM if eh_imagem(anexo) else MAX_BYTES_ANEXO
    if anexo.size > limite:
        return f"📎 Arquivo grande demais ({anexo.size / 1024 / 1024:.2f} MB). Limite para este tipo: {limite / 1024 / 1024:.0f} MB."
    return None


async def preparar_origem(anexo: discord.Attachment) -> Origem:
    """Baixa e valida o conteúdo do anexo. Lança HordeError se não servir."""
    bruto = await anexo.read()
    conteudo = bruto.decode("utf-8", errors="replace").replace("\r\n", "\n").strip("\n")
    if not conteudo.strip():
        raise HordeError("O arquivo anexado está vazio.")
    if len(conteudo) > MAX_CHARS_ARQUIVO:
        raise HordeError(f"O arquivo tem {len(conteudo)} caracteres; o limite é {MAX_CHARS_ARQUIVO} "
                         "(~150 linhas). Envie um trecho menor ou divida o arquivo.")
    if "```" in conteudo:
        raise HordeError("O arquivo contém ``` e não pode ser processado com segurança.")
    return Origem(anexo.filename, conteudo)


# ---------------------------------------------------------------
# 8) FUNÇÕES DE REDE (requests é bloqueante -> rodam em thread)
# ---------------------------------------------------------------
def _horde_interrogar_imagem(bruto: bytes, mime: str) -> str:
    """Envia imagem ao Image Alchemy do Horde e devolve uma legenda textual."""
    import base64
    mime = "image/jpeg"
    encoded = base64.b64encode(bruto).decode("ascii")
    payload = {"source_image": encoded, "forms": ["caption"]}
    try:
        resp = requests.post(HORDE_INTERROGATE_URL, json=payload, headers=HORDE_HEADERS, timeout=HTTP_TIMEOUT)
    except requests.RequestException as e:
        raise HordeError(f"Não consegui enviar a imagem para análise: {e}")
    if resp.status_code not in (200, 202):
        raise HordeError(f"O AI Horde recusou a imagem ({_mensagem_erro_http(resp)}).")
    try:
        job_id = resp.json().get("id")
    except ValueError:
        job_id = None
    if not job_id:
        raise HordeError("O AI Horde não retornou o identificador da análise da imagem.")
    inicio = time.monotonic()
    while time.monotonic() - inicio < MAX_WAIT_SECONDS:
        try:
            status = requests.get(HORDE_INTERROGATE_STATUS_URL + job_id, headers=HORDE_HEADERS, timeout=HTTP_TIMEOUT)
        except requests.RequestException as e:
            raise HordeError(f"Falha ao consultar a análise da imagem: {e}")
        if status.status_code != 200:
            raise HordeError(f"Erro ao consultar análise da imagem ({_mensagem_erro_http(status)}).")
        try:
            dados = status.json()
        except ValueError:
            raise HordeError("Resposta inválida ao analisar a imagem.")
        if dados.get("faulted"):
            raise HordeError("A análise visual falhou no AI Horde. Tente uma imagem JPG ou PNG menor.")
        if dados.get("done"):
            forms = dados.get("forms") or []
            textos = [str(x.get("result", "")).strip() for x in forms if x.get("result")]
            if textos:
                return "\n".join(textos)
            raise HordeError("A análise terminou, mas não retornou uma descrição da imagem.")
        time.sleep(3)
    raise HordeError("A análise da imagem excedeu o tempo limite. Tente novamente.")


async def analisar_imagem(anexo: discord.Attachment) -> str:
    """Baixa e descreve uma imagem usando a função de interrogatório do AI Horde."""
    bruto = await anexo.read()
    if not bruto:
        raise HordeError("A imagem anexada está vazia.")
    ext = os.path.splitext(anexo.filename)[1].lower()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".webp": "image/webp", ".gif": "image/gif"}.get(ext, "image/jpeg")
    # O endpoint aceita base64 simples; o MIME é mantido para validações futuras.
    return await asyncio.to_thread(_horde_interrogar_imagem, bruto, mime)


def _mensagem_erro_http(resp: requests.Response) -> str:
    try:
        corpo = resp.json()
        msg = corpo.get("message") or str(corpo)
    except ValueError:
        msg = resp.text[:200]
    return f"HTTP {resp.status_code}: {msg}"


def horde_modelos_online() -> list[dict]:
    """Modelos de texto com workers ONLINE agora (count > 0)."""
    try:
        resp = requests.get(HORDE_MODELS_URL, headers=HORDE_HEADERS, timeout=HTTP_TIMEOUT)
        if resp.status_code == 200:
            return [m for m in resp.json() if m.get("count", 0) > 0]
    except Exception as e:
        log.warning("Não foi possível listar modelos: %s", e)
    return []


def horde_enviar(prompt: str, modelos, max_length: int) -> str:
    """Envia a tarefa ao Horde e devolve o ID. Lança HordeError em caso de falha."""
    ctx = calcular_contexto(prompt, max_length)
    payload = {
        "prompt": prompt,
        "params": {
            "max_context_length": ctx,
            "max_length": max_length,
            "temperature": TEMPERATURE,
            "top_p": 0.9,
            "rep_pen": 1.1,
            "stop_sequence": ["### Instruction:", "### System:"],
        },
    }
    if modelos:  # None = qualquer worker online
        payload["models"] = modelos
    try:
        resp = requests.post(HORDE_SUBMIT_URL, json=payload, headers=HORDE_HEADERS, timeout=HTTP_TIMEOUT)
    except requests.Timeout:
        raise HordeError("A API do AI Horde demorou demais para responder (timeout).")
    except requests.RequestException as e:
        raise HordeError(f"Não consegui conectar ao AI Horde: {e}")

    if resp.status_code not in (200, 202):
        erro = _mensagem_erro_http(resp)
        sem_worker = resp.status_code == 403 and "worker" in erro.lower()
        raise HordeError(f"O AI Horde recusou o pedido ({erro}).", sem_worker=sem_worker)

    try:
        dados = resp.json()
    except ValueError:
        raise HordeError("O AI Horde devolveu uma resposta inválida (não é JSON).")

    job_id = dados.get("id")
    if not job_id:
        raise HordeError(f"A resposta do AI Horde não trouxe um 'id'. Resposta: {str(dados)[:200]}")
    return job_id


def horde_enviar_com_fallback(prompt: str):
    """Tenta os modelos desejados/fixados que estão online; se não houver worker,
    tenta outros modelos (preferindo os maiores) e por fim qualquer worker.
    Devolve (job_id, max_length_usado)."""
    online = horde_modelos_online()
    palavras = palavras_modelo()

    preferidos = [m["name"].strip() for m in sorted(online, key=lambda m: -m.get("count", 0))
                  if any(k.lower() in m["name"].lower() for k in palavras)]

    pref_codigo = ("instruct", "qwen", "coder", "llama", "gemma")

    def _ordem(m):
        nome = m.get("name", "").lower()
        tam = tamanho_em_b(nome)
        pequeno = tam is not None and tam < 7
        return (not any(p in nome for p in pref_codigo), pequeno, -m.get("count", 0))

    alternativos = [m["name"].strip() for m in sorted(online, key=_ordem)]

    tentativas = []
    if preferidos:
        tentativas.append((preferidos, MAX_LENGTH))
        tentativas.append((preferidos, 512))
    elif not online:
        tentativas.append((list(palavras), MAX_LENGTH))  # não conseguiu listar
    if alternativos:
        tentativas.append((alternativos[:3], 512))
    tentativas.append((None, 512))  # qualquer worker

    ultimo_erro = None
    for modelos, max_len in tentativas:
        try:
            log.info("Enviando ao Horde (modelos=%s, max_length=%s)", modelos, max_len)
            return horde_enviar(prompt, modelos, max_len), max_len
        except HordeError as e:
            if not e.sem_worker:
                raise
            ultimo_erro = e
    raise ultimo_erro or HordeError("Nenhum worker disponível no AI Horde agora.")


def horde_status(job_id: str) -> dict:
    """Consulta o status da tarefa. Lança HordeError em caso de falha."""
    try:
        resp = requests.get(HORDE_STATUS_URL + job_id, headers=HORDE_HEADERS, timeout=HTTP_TIMEOUT)
    except requests.Timeout:
        raise HordeError("Timeout ao consultar o status da tarefa.")
    except requests.RequestException as e:
        raise HordeError(f"Falha de conexão ao consultar o status: {e}")
    if resp.status_code != 200:
        raise HordeError(f"Erro ao consultar o status ({_mensagem_erro_http(resp)}).")
    try:
        return resp.json()
    except ValueError:
        raise HordeError("Resposta de status inválida (não é JSON).")


def horde_cancelar(job_id: str) -> None:
    """Tenta cancelar a tarefa (melhor esforço)."""
    try:
        requests.delete(HORDE_STATUS_URL + job_id, headers=HORDE_HEADERS, timeout=HTTP_TIMEOUT)
    except Exception:
        pass


# ---------------------------------------------------------------
# 9) PAINEL DE PROGRESSO (edita sempre a mesma mensagem)
# ---------------------------------------------------------------
class Progresso:
    """Mantém o estado do progresso e edita a mensagem no Discord."""

    def __init__(self, mensagem: discord.Message, pedido: str, titulo: str, etapas: list[str]):
        self.mensagem = mensagem
        self.titulo = titulo
        self.etapas = etapas
        self.pedido = pedido if len(pedido) <= 80 else pedido[:77] + "..."
        self.inicio = time.monotonic()
        self.etapa = 0
        self.percentual = 0.0
        self.detalhe = ""
        self.ultima_edicao = 0.0

    def tempo_decorrido(self) -> float:
        return time.monotonic() - self.inicio

    def renderizar(self, final: bool = False) -> str:
        linhas = [self.titulo, f"📝 Pedido: *{self.pedido}*", ""]
        for i, nome in enumerate(self.etapas):
            marca = "✔️" if i < self.etapa else ("➡️" if i == self.etapa else "▫️")
            linhas.append(f"{marca} {nome}")
        linhas.append("")
        linhas.append(f"`{barra_progresso(self.percentual)}`")
        if self.detalhe:
            linhas.append(self.detalhe)
        rotulo = "Tempo total de geração" if final else "Tempo decorrido"
        linhas.append(f"⏱️ {rotulo}: **{formatar_tempo(self.tempo_decorrido())}**")
        return "\n".join(linhas)[:2000]

    async def atualizar(self, etapa=None, percentual=None, detalhe=None,
                        forcar: bool = False, final: bool = False):
        """Atualiza o estado e edita a mensagem (com limite de frequência)."""
        if etapa is not None:
            self.etapa = etapa
        if percentual is not None:
            self.percentual = max(self.percentual, percentual)  # a barra nunca recua
        if detalhe is not None:
            self.detalhe = detalhe
        agora = time.monotonic()
        if not forcar and not final and (agora - self.ultima_edicao) < EDIT_INTERVAL:
            return
        self.ultima_edicao = agora
        try:
            await self.mensagem.edit(content=self.renderizar(final=final))
        except discord.HTTPException as e:
            log.warning("Falha ao editar mensagem de progresso: %s", e)

    async def erro(self, texto: str):
        """Mostra uma mensagem de erro na mesma mensagem de progresso."""
        try:
            await self.mensagem.edit(content=(
                f"{self.titulo}\n📝 Pedido: *{self.pedido}*\n\n"
                f"❌ **Erro:** {texto}\n`{barra_progresso(self.percentual)}`\n"
                f"⏱️ Tempo decorrido: **{formatar_tempo(self.tempo_decorrido())}**\n"
                "Tente novamente em instantes.")[:2000])
        except discord.HTTPException as e:
            log.warning("Falha ao mostrar erro: %s", e)


def estimar_percentual(decorrido: float, espera_restante: float, base: float, span: float) -> float:
    total = decorrido + max(espera_restante, 0)
    return base if total <= 0 else base + span * (decorrido / total)


# ---------------------------------------------------------------
# 10) GERAÇÃO NO HORDE (acompanhamento, continuação e autocorreção)
# ---------------------------------------------------------------
async def aguardar_job(prog: Progresso, job_id: str, base: float, span: float, rotulo: str) -> dict:
    """Acompanha a tarefa até terminar, atualizando o progresso."""
    inicio_rodada = time.monotonic()
    while True:
        if prog.tempo_decorrido() > MAX_WAIT_SECONDS:
            raise HordeError("Tempo limite excedido. A fila do AI Horde pode estar cheia.")
        dados = await asyncio.to_thread(horde_status, job_id)
        if dados.get("faulted"):
            raise HordeError("A tarefa falhou no AI Horde (faulted).")
        if dados.get("is_possible") is False:
            raise HordeError("Nenhum worker disponível para esse pedido no momento.")
        if dados.get("done"):
            return dados

        posicao = dados.get("queue_position", 0)
        espera = dados.get("wait_time", 0)
        if dados.get("processing", 0) > 0:
            detalhe = f"⚙️ Gerando{rotulo}... (espera estimada: ~{formatar_tempo(espera)})"
        else:
            detalhe = (f"⏳ Posição na fila: **{posicao}** | "
                       f"Espera estimada: **~{formatar_tempo(espera)}**{rotulo}")
        pct = estimar_percentual(time.monotonic() - inicio_rodada, espera, base, span)
        await prog.atualizar(etapa=2, percentual=pct, detalhe=detalhe)
        await asyncio.sleep(POLL_INTERVAL)


async def gerar_texto(prog: Progresso, prompt_base: str, modo_codigo: bool = True):
    """Envia o prompt ao Horde e, se a resposta for cortada, CONTINUA em novas rodadas.
    Devolve (texto_acumulado, modelo_usado, completo)."""
    acumulado = ""
    modelo_usado = "desconhecido"

    for rodada in range(MAX_RODADAS):
        base = 15 + 70 * rodada / MAX_RODADAS
        span = 70 / MAX_RODADAS
        rotulo = f" (parte {rodada + 1})" if rodada > 0 else ""

        job_id, max_len = await asyncio.to_thread(horde_enviar_com_fallback, prompt_base + acumulado)
        log.info("Tarefa criada no Horde: %s (rodada %d)", job_id, rodada + 1)
        if rodada == 0:
            await prog.atualizar(etapa=2, percentual=15, forcar=True,
                                 detalhe="⏳ Pedido enviado! Aguardando na fila...")
        try:
            dados = await aguardar_job(prog, job_id, base, span, rotulo)
        except BaseException:
            await asyncio.to_thread(horde_cancelar, job_id)  # não deixa tarefa pendurada
            raise

        geracoes = dados.get("generations") or []
        texto = geracoes[0].get("text", "") if geracoes else ""
        if not texto.strip():
            if rodada == 0:
                raise HordeError("O AI Horde terminou, mas não devolveu nenhum texto.")
            return acumulado, modelo_usado, False

        modelo_usado = geracoes[0].get("model", modelo_usado)
        acumulado += texto
        await prog.atualizar(percentual=base + span, forcar=True)

        # Completo se o bloco de código foi fechado ou se o modelo parou sozinho
        if (modo_codigo and bloco_fechado(acumulado)) or len(texto) < max_len * 2:
            return acumulado, modelo_usado, True

    return acumulado, modelo_usado, False  # limite de rodadas: pode estar cortado


async def autocorrigir(prog: Progresso, codigo: str, nome: str):
    """Se o Python tiver erro de sintaxe, devolve o erro ao modelo e pede a correção.
    Devolve (codigo, erro_restante, tentativas)."""
    erro = verificar_sintaxe(codigo)
    tentativas = 0
    while erro and tentativas < MAX_CORRECOES and len(codigo) <= MAX_CHARS_ARQUIVO:
        tentativas += 1
        await prog.atualizar(etapa=2, forcar=True,
                             detalhe=f"🩹 Corrigindo erro de sintaxe ({erro}) — tentativa {tentativas}/{MAX_CORRECOES}...")
        pedido = f"Corrija SOMENTE este erro de sintaxe Python: {erro}. Não altere mais nada."
        texto, _, _ = await gerar_texto(prog, montar_prompt_editar(pedido, nome, codigo, "python"), True)
        novo = extrair_codigo(texto)
        if len(novo.strip()) < 20:
            break
        codigo = novo
        erro = verificar_sintaxe(codigo)
    return codigo, erro, tentativas


# ---------------------------------------------------------------
# 11) BOTÕES NA RESPOSTA (gerar de novo / ajustar / salvar)
# ---------------------------------------------------------------
class AjusteModal(discord.ui.Modal, title="✏️ Ajustar arquivo"):
    """Janela que pergunta o que ajustar no arquivo gerado."""
    instrucao = discord.ui.TextInput(
        label="O que adicionar, remover ou corrigir?",
        style=discord.TextStyle.paragraph, max_length=500,
    )

    def __init__(self, view_pai: "ResultadoView"):
        super().__init__()
        self.view_pai = view_pai

    async def on_submit(self, interaction: discord.Interaction):
        v = self.view_pai
        await interaction.response.send_message(
            "✏️ Pedido de ajuste recebido! Acompanhe a barra de progresso.", ephemeral=True)
        origem = Origem(v.nome_saida, v.conteudo.decode("utf-8", errors="replace"))
        agendar(iniciar(v.message, interaction.user, "editar", str(self.instrucao), origem=origem))


class ResultadoView(discord.ui.View):
    """Botões anexados à mensagem final."""

    def __init__(self, autor, tarefa: str, pedido: str, origem, nome_saida: str,
                 conteudo: bytes, permitir_ajuste: bool):
        super().__init__(timeout=TIMEOUT_BOTOES)
        self.autor = autor
        self.tarefa = tarefa
        self.pedido = pedido
        self.origem = origem
        self.nome_saida = nome_saida
        self.conteudo = conteudo
        self.message = None
        if not permitir_ajuste:
            self.remove_item(self.btn_ajustar)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.autor.id or eh_dono(interaction.user):
            return True
        await interaction.response.send_message(
            "🔒 Só quem fez o pedido (ou o Dono) pode usar estes botões.", ephemeral=True)
        return False

    @discord.ui.button(label="Gerar de novo", emoji="🔄", style=discord.ButtonStyle.secondary)
    async def btn_regerar(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🔄 Gerando de novo...", ephemeral=True)
        agendar(iniciar(self.message, interaction.user, self.tarefa, self.pedido, origem=self.origem))

    @discord.ui.button(label="Ajustar", emoji="✏️", style=discord.ButtonStyle.primary)
    async def btn_ajustar(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AjusteModal(self))

    @discord.ui.button(label="Salvar em #codigos-prontos", emoji="📦", style=discord.ButtonStyle.success)
    async def btn_salvar(self, interaction: discord.Interaction, button: discord.ui.Button):
        canal = discord.utils.get(interaction.guild.text_channels, name=CANAL_CODIGOS)
        if canal is None:
            await interaction.response.send_message(
                f"❌ O canal #{CANAL_CODIGOS} não existe. Use `!configurar-servidor`.", ephemeral=True)
            return
        try:
            await canal.send(
                f"📦 `{self.nome_saida}` salvo por {interaction.user.display_name} em "
                f"{datetime.now().strftime('%d/%m/%Y %H:%M')}\n📝 {self.pedido[:300]}",
                file=discord.File(io.BytesIO(self.conteudo), filename=self.nome_saida),
                allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as e:
            await interaction.response.send_message(f"❌ Não consegui salvar: {e}", ephemeral=True)
            return
        button.disabled = True
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(f"📦 Salvo em {canal.mention}!", ephemeral=True)

    async def on_timeout(self):
        """Desativa os botões quando o tempo acaba."""
        for item in self.children:
            item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


def agendar(corotina) -> None:
    """Roda uma corrotina em segundo plano, guardando a referência."""
    tarefa = asyncio.create_task(corotina)
    tarefas_em_segundo_plano.add(tarefa)
    tarefa.add_done_callback(tarefas_em_segundo_plano.discard)


# ---------------------------------------------------------------
# 12) FLUXO PRINCIPAL
# ---------------------------------------------------------------
async def iniciar(ref: discord.Message, autor, tarefa: str, pedido: str,
                  anexo=None, origem=None) -> None:
    """Garante um pedido por vez por usuário e executa o processamento."""
    if autor.id in usuarios_ativos:
        await ref.reply("⏳ Você já tem um pedido em andamento. Aguarde terminar.", mention_author=False)
        return
    usuarios_ativos.add(autor.id)
    try:
        await processar(ref, autor, tarefa, pedido, anexo, origem)
    except Exception:
        log.exception("Falha não tratada em processar")
    finally:
        usuarios_ativos.discard(autor.id)


async def processar(ref: discord.Message, autor, tarefa: str, pedido: str,
                    anexo=None, origem=None) -> None:
    """tarefa: criar | editar | revisar | explicar | documentar"""
    cfg = TAREFAS[tarefa]
    guild = ref.guild
    modo_codigo = tarefa in ("criar", "editar")
    nome_exib = anexo.filename if anexo is not None else (origem.nome if origem else "")
    exibicao = pedido or f"{tarefa} {nome_exib}".strip()

    msg_progresso = await ref.reply("📥 Pedido recebido...", mention_author=False)
    prog = Progresso(msg_progresso, exibicao, cfg["titulo"], cfg["etapas"])
    await prog.atualizar(etapa=0, percentual=5, forcar=True, detalhe="📥 Recebido!")

    try:
        # --- Preparação do prompt ---
        extensao, linguagem = ".py", "python"
        if tarefa != "criar":
            if origem is None:
                if anexo is None:
                    raise HordeError("Nenhum arquivo foi anexado.")
                origem = await preparar_origem(anexo)
            extensao = os.path.splitext(origem.nome)[1].lower()
            linguagem = LINGUAGENS.get(extensao, "")

        if tarefa == "criar":
            if anexo is not None and eh_imagem(anexo):
                await prog.atualizar(etapa=1, percentual=12, forcar=True,
                                     detalhe="🖼️ Analisando a imagem de referência...")
                descricao_visual = await analisar_imagem(anexo)
                pedido = (pedido + "\n\nREFERÊNCIA VISUAL (descrição automática da imagem anexada):\n" + descricao_visual).strip()
            prompt = montar_prompt_criar(pedido)
        elif tarefa == "editar":
            prompt = montar_prompt_editar(pedido, origem.nome, origem.conteudo, linguagem)
        else:
            prompt = montar_prompt_texto(tarefa, pedido, origem.nome, origem.conteudo, linguagem)

        # --- Conexão e geração ---
        await prog.atualizar(etapa=1, percentual=10, forcar=True, detalhe="📡 Conectando ao AI Horde...")
        texto, modelo, completo = await gerar_texto(prog, prompt, modo_codigo)
        await prog.atualizar(etapa=3, percentual=90, forcar=True,
                             detalhe=f"✅ Resposta recebida (modelo: `{modelo}`). Processando...")

        avisos = []
        if not any(k.lower() in modelo.lower() for k in palavras_modelo()):
            avisos.append(f"ℹ️ O modelo pedido/escolhido estava offline; usei `{modelo}`.")
        if not completo:
            avisos.append("⚠️ A resposta pode ter sido cortada (limite de tamanho). Confira o final.")

        # =========== Tarefas que geram ARQUIVO DE CÓDIGO (criar / editar) ===========
        if modo_codigo:
            codigo = extrair_codigo(texto)
            if len(codigo.strip()) < 20:
                raise HordeError("O resultado veio vazio ou curto demais.")
            if tarefa == "criar":
                nome_saida, tipo = ARQUIVO_SAIDA, "criado"
            else:
                stem, ext = os.path.splitext(origem.nome)
                nome_saida, tipo = f"{stem}_ajustado{ext}", "ajustado"

            if tarefa == "criar" or extensao == ".py":
                codigo, erro_sintaxe, n_corr = await autocorrigir(prog, codigo, nome_saida)
                await prog.atualizar(etapa=3, percentual=95, forcar=True, detalhe="✅ Finalizando...")
                if erro_sintaxe:
                    avisos.append(f"⚠️ Ainda há erro de sintaxe Python ({erro_sintaxe}). "
                                  "Use 🔄 ou ✏️ para tentar de novo.")
                elif n_corr:
                    avisos.append(f"🩹 Corrigi automaticamente um erro de sintaxe ({n_corr} tentativa(s)).")
            if tarefa == "editar" and len(codigo) < 0.6 * len(origem.conteudo):
                avisos.append("⚠️ O resultado ficou bem menor que o original; confira se nada foi omitido.")

            dados_arquivo = codigo.encode("utf-8")
            if tarefa == "criar":
                async with lock_arquivo:
                    with open(ARQUIVO_SAIDA, "w", encoding="utf-8") as f:
                        f.write(codigo)
            await entregar_arquivo(ref, autor, guild, prog, tarefa, pedido, origem, nome_saida,
                                   dados_arquivo, tipo, modelo, avisos, permitir_ajuste=True)

        # =========== README ===========
        elif tarefa == "documentar":
            readme = limpar_markdown(texto)
            if len(readme.strip()) < 20:
                raise HordeError("O README veio vazio ou curto demais.")
            await entregar_arquivo(ref, autor, guild, prog, tarefa, pedido, origem, "README.md",
                                   readme.encode("utf-8"), "documentado", modelo, avisos,
                                   permitir_ajuste=False)

        # =========== Revisar / Explicar (resposta em texto) ===========
        else:
            resposta = texto.strip()
            if len(resposta) < 10:
                raise HordeError("A resposta veio vazia.")
            await prog.atualizar(etapa=len(cfg["etapas"]), percentual=100, forcar=True, final=True,
                                 detalhe="📄 Resultado pronto!")
            rotulo = "🔎 Revisão" if tarefa == "revisar" else "📖 Explicação"
            cabecalho = f"{autor.mention} {rotulo} de `{origem.nome}` · 🧠 `{modelo}`\n\n"
            rodape = ("\n" + "\n".join(avisos)) if avisos else ""
            if len(cabecalho) + len(resposta) + len(rodape) <= 1900:
                await ref.reply(cabecalho + resposta + rodape, mention_author=False)
            else:
                arq = discord.File(io.BytesIO(resposta.encode("utf-8")),
                                   filename=f"{tarefa}_{os.path.splitext(origem.nome)[0]}.md")
                await ref.reply(cabecalho + "O resultado ficou longo; está no arquivo anexo." + rodape,
                                file=arq, mention_author=False)
            await log_canal(guild, CANAL_LOGS,
                            f"✅ **{tarefa}** · {autor} · `{modelo}` · {formatar_tempo(prog.tempo_decorrido())} · `{origem.nome}`")

    except HordeError as e:
        log.error("Erro: %s", e)
        await prog.erro(str(e))
        await log_canal(guild, CANAL_ERROS, f"❌ **{tarefa}** · {autor} · {e}")
    except discord.HTTPException as e:
        log.error("Erro do Discord: %s", e)
        await prog.erro(f"Falha ao enviar para o Discord: {e}")
        await log_canal(guild, CANAL_ERROS, f"❌ **{tarefa}** · {autor} · Discord: {e}")
    except Exception as e:  # qualquer outro erro: nunca derruba o bot
        log.exception("Erro inesperado")
        await prog.erro(f"Erro inesperado: {type(e).__name__}: {e}")
        await log_canal(guild, CANAL_ERROS,
                        f"❌ **{tarefa}** · {autor}\n```{traceback.format_exc()[-1500:]}```")


async def entregar_arquivo(ref, autor, guild, prog: Progresso, tarefa: str, pedido: str, origem,
                           nome_saida: str, dados: bytes, tipo: str, modelo: str,
                           avisos: list, permitir_ajuste: bool) -> None:
    """Salva na biblioteca, publica no histórico e responde com o arquivo e os botões."""
    item = await salvar_na_biblioteca(tipo, nome_saida, dados, pedido or tarefa, modelo, autor)
    await postar_historico(guild, item, dados)

    etapas = TAREFAS[tarefa]["etapas"]
    await prog.atualizar(etapa=len(etapas), percentual=100, forcar=True, final=True,
                         detalhe=f"📄 Arquivo `{nome_saida}` pronto! (biblioteca #{item['id']})")

    titulos = {"criado": "seu bot está pronto", "ajustado": "arquivo ajustado",
               "documentado": "README pronto"}
    texto_avisos = ("\n" + "\n".join(avisos)) if avisos else ""
    conteudo_msg = (
        f"{autor.mention} {titulos[tipo]}! 🎉\n"
        f"🧠 Modelo: `{modelo}` | ⏱️ **{formatar_tempo(prog.tempo_decorrido())}** | "
        f"📦 Biblioteca: **#{item['id']}**\n"
        f"⚠️ Revise antes de usar e defina `DISCORD_TOKEN` no ambiente.{texto_avisos}"
    )[:2000]

    view = ResultadoView(autor, tarefa, pedido, origem, nome_saida, dados, permitir_ajuste)
    msg_final = await ref.reply(
        content=conteudo_msg,
        file=discord.File(io.BytesIO(dados), filename=nome_saida),
        view=view, mention_author=False)
    view.message = msg_final

    await log_canal(guild, CANAL_LOGS,
                    f"✅ **{tarefa}** #{item['id']} · {autor} · `{modelo}` · "
                    f"{formatar_tempo(prog.tempo_decorrido())} · `{nome_saida}`")


# ---------------------------------------------------------------
# 13) DETECTOR DE TOKEN VAZADO
# ---------------------------------------------------------------
async def contem_token(message: discord.Message) -> bool:
    """Procura token do Discord no texto e nos anexos pequenos de texto/código."""
    if TOKEN_REGEX.search(message.content):
        return True
    for a in message.attachments:
        ext = os.path.splitext(a.filename)[1].lower()
        if ext in EXTENSOES_PERMITIDAS and a.size <= MAX_BYTES_ANEXO:
            try:
                bruto = await a.read()
            except discord.HTTPException:
                continue
            if TOKEN_REGEX.search(bruto.decode("utf-8", errors="ignore")):
                return True
    return False


async def tratar_token_vazado(message: discord.Message) -> None:
    """Apaga a mensagem e avisa para resetar o token (nunca repete o token)."""
    apagou = True
    try:
        await message.delete()
    except (discord.Forbidden, discord.NotFound):
        apagou = False
    aviso = (f"🚨 {message.author.mention} sua mensagem parecia conter um **token do Discord**"
             f"{' e foi apagada' if apagou else ' (não tenho permissão para apagá-la; apague você mesmo)'}. "
             "Se for um token real, **resete agora**: Developer Portal → seu app → Bot → Reset Token.")
    try:
        await message.channel.send(aviso, delete_after=300)
    except discord.HTTPException:
        pass
    await log_canal(message.guild, CANAL_LOGS,
                    f"🚨 Possível token vazado por {message.author} em #{message.channel.name} "
                    f"({'apagado' if apagou else 'NÃO apagado'})")


# ---------------------------------------------------------------
# 14) BOT, EVENTOS E COMANDOS
# ---------------------------------------------------------------
async def gerador_on_ready():
    global _backup_task
    carregar_config()
    await sincronizar_ids()
    if _backup_task is None or _backup_task.done():
        _backup_task = asyncio.create_task(rotina_backup_automatico())
    log.info("Bot online como %s (ID: %s) | modelo fixo: %s", bot.user, bot.user.id, modelo_fixo or "automático")


@bot.event
async def on_message(message: discord.Message):
    # Nunca responde a bots (inclui ele mesmo) nem a DMs
    if message.author.bot or message.guild is None:
        return

    # 1) Detector de token em qualquer canal
    if await contem_token(message):
        await tratar_token_vazado(message)
        return

    # 2) Comandos com prefixo, em qualquer canal
    if message.content.startswith(PREFIXO):
        await bot.process_commands(message)
        return

    # 3) Só o canal #criar-bot aciona a IA
    if getattr(message.channel, "name", "").lower() != CANAL_CRIAR:
        return

    # 4) Restrição ao cargo Dono (se o cargo existir)
    if not pode_usar_ia(message.author):
        await message.reply(f"🔒 Só o cargo **{CARGO_DONO}** pode usar a IA neste servidor.",
                            mention_author=False, delete_after=10)
        return

    pedido = message.content.strip()
    anexo = message.attachments[0] if message.attachments else None

    if anexo is not None:
        erro = validar_anexo(anexo)
        if erro:
            await message.reply(erro, mention_author=False)
            return
        if len(pedido) < 5:
            await message.reply("✍️ Escreva o que deseja criar ou alterar usando o anexo como referência.",
                                mention_author=False)
            return
        if eh_imagem(anexo):
            await iniciar(message, message.author, "criar", pedido, anexo=anexo)
        else:
            await iniciar(message, message.author, "editar", pedido, anexo=anexo)
    else:
        if len(pedido) < 5:
            await message.reply("✍️ Descreva o bot que quer criar (mínimo de 5 caracteres), "
                                "ou anexe um arquivo e diga o que ajustar.", mention_author=False)
            return
        await iniciar(message, message.author, "criar", pedido)


@bot.event
async def on_command_error(ctx: commands.Context, error):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.reply(f"Faltou um argumento. Veja `{PREFIXO}ajuda`.", mention_author=False)
    elif isinstance(error, commands.CheckFailure):
        await ctx.reply("🔒 Você não tem permissão para esse comando (ou local errado).", mention_author=False)
    else:
        log.error("Erro no comando %s: %s", ctx.command, error)
        await ctx.reply(f"❌ Erro no comando: {type(error).__name__}", mention_author=False)


def somente_dono():
    async def verificar(ctx):
        return ctx.guild is not None and eh_dono(ctx.author)
    return commands.check(verificar)


async def comando_ia(ctx: commands.Context, tarefa: str, nota: str) -> None:
    """Parte comum de !revisar / !explicar / !documentar."""
    if getattr(ctx.channel, "name", "").lower() != CANAL_CRIAR:
        await ctx.reply(f"Use este comando no canal #{CANAL_CRIAR}.", mention_author=False)
        return
    if not pode_usar_ia(ctx.author):
        await ctx.reply(f"🔒 Só o cargo **{CARGO_DONO}** pode usar a IA.", mention_author=False)
        return
    if not ctx.message.attachments:
        await ctx.reply(f"📎 Anexe um arquivo junto com o comando `{PREFIXO}{tarefa}`.", mention_author=False)
        return
    anexo = ctx.message.attachments[0]
    erro = validar_anexo(anexo)
    if erro:
        await ctx.reply(erro, mention_author=False)
        return
    if eh_imagem(anexo):
        await ctx.reply("🖼️ Para usar uma imagem como referência, envie-a diretamente no canal #criar-bot com a descrição do que deseja criar. Os comandos de revisão/explicação/documentação precisam de um arquivo de texto ou código.", mention_author=False)
        return
    await iniciar(ctx.message, ctx.author, tarefa, nota, anexo=anexo)


@bot.command(name="revisar")
async def cmd_revisar(ctx, *, nota: str = ""):
    """Revisa o arquivo anexado (bugs, segurança, melhorias) sem alterá-lo."""
    await comando_ia(ctx, "revisar", nota)


@bot.command(name="explicar")
async def cmd_explicar(ctx, *, nota: str = ""):
    """Explica o que o arquivo anexado faz."""
    await comando_ia(ctx, "explicar", nota)


@bot.command(name="documentar")
async def cmd_documentar(ctx, *, nota: str = ""):
    """Gera um README.md para o arquivo anexado."""
    await comando_ia(ctx, "documentar", nota)


@bot.command(name="requirements")
@somente_dono()
async def cmd_requirements(ctx):
    """Gera o requirements.txt lendo os imports de um .py (sem usar IA)."""
    if not ctx.message.attachments:
        await ctx.reply("📎 Anexe um arquivo `.py` junto com o comando.", mention_author=False)
        return
    anexo = ctx.message.attachments[0]
    if not anexo.filename.lower().endswith(".py"):
        await ctx.reply("📎 Preciso de um arquivo `.py`.", mention_author=False)
        return
    if anexo.size > 20 * 1024 * 1024:
        await ctx.reply("📎 Arquivo grande demais.", mention_author=False)
        return
    codigo = (await anexo.read()).decode("utf-8", errors="replace")
    try:
        pacotes, _ = gerar_requirements(codigo)
    except SyntaxError as e:
        await ctx.reply(f"❌ O arquivo tem erro de sintaxe (linha {e.lineno}): {e.msg}", mention_author=False)
        return
    if not pacotes:
        await ctx.reply("✅ Nenhuma dependência externa encontrada (só biblioteca padrão).", mention_author=False)
        return
    conteudo = "\n".join(pacotes) + "\n"
    await ctx.reply(
        "📦 Dependências encontradas. Confira se algum item é um arquivo seu (módulo local) e remova:\n"
        f"```\n{conteudo}```",
        file=discord.File(io.BytesIO(conteudo.encode()), filename="requirements.txt"),
        mention_author=False)


@bot.command(name="biblioteca")
@somente_dono()
async def cmd_biblioteca(ctx, *, busca: str = ""):
    """Lista os últimos itens da biblioteca (ou filtra por texto)."""
    itens = _ler_json(INDICE_PATH, {"itens": []}).get("itens", [])
    if busca:
        b = busca.lower()
        itens = [i for i in itens if b in i["nome"].lower() or b in i["pedido"].lower()
                 or b in i["tipo"].lower()]
    if not itens:
        await ctx.reply("📭 Nada encontrado na biblioteca.", mention_author=False)
        return
    linhas = [f"`#{i['id']}` {i['tipo']} · `{i['nome']}` · {i['data']} · {i['pedido'][:50]}"
              for i in itens[-10:]][::-1]
    await ctx.reply("📚 **Biblioteca** (mais recentes primeiro)\n" + "\n".join(linhas)
                    + f"\n\nUse `{PREFIXO}baixar <id>` para receber o arquivo.", mention_author=False)


@bot.command(name="baixar")
@somente_dono()
async def cmd_baixar(ctx, numero: int):
    """Reenvia um arquivo da biblioteca pelo número."""
    itens = _ler_json(INDICE_PATH, {"itens": []}).get("itens", [])
    item = next((i for i in itens if i["id"] == numero), None)
    if item and item.get("arquivo"):
        caminho = os.path.join(BIBLIOTECA_DIR, item["arquivo"])
        if os.path.exists(caminho):
            await ctx.reply(f"📦 **#{numero}** · {item['tipo']} · `{item['nome']}`",
                            file=discord.File(caminho, filename=item["nome"]), mention_author=False)
            return
    # Plano B: procura o arquivo no canal de histórico
    canal = discord.utils.get(ctx.guild.text_channels, name=CANAL_HISTORICO)
    if canal is not None:
        async for m in canal.history(limit=500):
            if m.author.id == bot.user.id and m.content.startswith(f"📦 **#{numero}**") and m.attachments:
                arq = await m.attachments[0].to_file()
                await ctx.reply(f"📦 **#{numero}** (recuperado do #{CANAL_HISTORICO})",
                                file=arq, mention_author=False)
                return
    await ctx.reply(f"❌ Não encontrei o item #{numero}.", mention_author=False)


@bot.command(name="modelo")
@somente_dono()
async def cmd_modelo(ctx, *, nome: str = ""):
    """Sem argumento: lista modelos online. Com nome: fixa. 'auto': volta ao automático."""
    global modelo_fixo
    online = await asyncio.to_thread(horde_modelos_online)
    if nome.lower() in ("auto", "padrao", "padrão", "reset"):
        modelo_fixo = None
        salvar_config()
        await ctx.reply("🤖 Modelo voltou para o modo **automático**.", mention_author=False)
        return
    if not nome:
        top = sorted(online, key=lambda m: -m.get("count", 0))[:15]
        linhas = [f"`{m.get('count')}` workers · {m['name'].strip()}" for m in top]
        atual = modelo_fixo or "automático"
        await ctx.reply(f"🧠 **Modelo atual:** {atual}\n**Online agora:**\n" + "\n".join(linhas)
                        + f"\n\nUse `{PREFIXO}modelo <parte do nome>` para fixar.", mention_author=False)
        return
    achados = [m for m in online if nome.lower() in m["name"].lower()]
    if not achados:
        await ctx.reply(f"❌ Nenhum modelo online contém `{nome}`. Veja a lista com `{PREFIXO}modelo`.",
                        mention_author=False)
        return
    modelo_fixo = nome.strip()
    salvar_config()
    await ctx.reply(f"✅ Modelo fixado: **{modelo_fixo}** ({len(achados)} correspondência(s) online). "
                    f"Se ficar offline, uso outro automaticamente. `{PREFIXO}modelo auto` desfaz.",
                    mention_author=False)


TEXTO_AJUDA = (
    "📖 **Como usar**\n"
    f"• **#{CANAL_CRIAR}**: texto = cria um bot · texto + código = ajusta · texto + imagem = usa como referência\n"
    f"• `{PREFIXO}revisar` · `{PREFIXO}explicar` · `{PREFIXO}documentar` (com arquivo anexado, no #{CANAL_CRIAR})\n"
    f"• `{PREFIXO}requirements` (anexe um .py) · `{PREFIXO}biblioteca [busca]` · `{PREFIXO}baixar <id>`\n"
    f"• `{PREFIXO}modelo` (lista) · `{PREFIXO}modelo <nome>` (fixa) · `{PREFIXO}modelo auto`\n"
    f"• `{PREFIXO}configurar-servidor` (administrador): cria categorias, canais e cargos\n"
    "• `!status` (painel) · `!projeto criar/listar/remover` · `!tarefa add/listar/concluir/remover`\n"
    "• `!backup` (backup ZIP) · `!auditar` (anexe um .py para auditoria estática)\n"
    "• Botões na resposta: 🔄 gerar de novo · ✏️ ajustar · 📦 salvar\n"
    "🖼️ Imagens PNG/JPG/WEBP/GIF podem ser usadas como referência visual (análise via AI Horde).\n"
    "📎 Limites do bot: até 8 MB para arquivos e 5 MB para imagens; o limite do Discord também se aplica.\n"
    "🛡️ Se alguém colar um token do Discord, a mensagem é apagada automaticamente."
)


@bot.command(name="ajuda")
async def cmd_ajuda(ctx):
    await ctx.reply(TEXTO_AJUDA, mention_author=False)


@bot.command(name="configurar-servidor")
@commands.guild_only()
@commands.has_permissions(administrator=True)
async def cmd_configurar(ctx):
    """Cria (sem duplicar) categorias, canais e cargos do servidor."""
    guild = ctx.guild
    criados = []
    try:
        dono = discord.utils.get(guild.roles, name=CARGO_DONO)
        if dono is None:
            dono = await guild.create_role(name=CARGO_DONO, colour=discord.Colour.gold(), hoist=True,
                                           reason="Configuração do servidor")
            criados.append(f"cargo {CARGO_DONO}")
        if discord.utils.get(guild.roles, name=CARGO_BOTS) is None:
            await guild.create_role(name=CARGO_BOTS, colour=discord.Colour.blurple(),
                                    reason="Configuração do servidor")
            criados.append(f"cargo {CARGO_BOTS}")
        try:
            await ctx.author.add_roles(dono, reason="Configuração do servidor")
        except discord.HTTPException:
            pass

        for nome_cat, privada, canais in ESTRUTURA_SERVIDOR:
            overwrites = {}
            if privada:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(view_channel=False),
                    dono: discord.PermissionOverwrite(view_channel=True),
                    guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True),
                }
            extra = {"overwrites": overwrites} if overwrites else {}
            categoria = discord.utils.get(guild.categories, name=nome_cat)
            if categoria is None:
                categoria = await guild.create_category(nome_cat, **extra)
                criados.append(f"categoria {nome_cat}")
            for nome_canal, topico in canais:
                if discord.utils.get(guild.text_channels, name=nome_canal) is None:
                    await guild.create_text_channel(nome_canal, category=categoria, topic=topico, **extra)
                    criados.append(f"#{nome_canal}")

        # Publica o guia uma única vez
        guia = discord.utils.get(guild.text_channels, name=CANAL_GUIA)
        if guia is not None:
            ja_tem = False
            async for m in guia.history(limit=10):
                if m.author.id == bot.user.id:
                    ja_tem = True
                    break
            if not ja_tem:
                await guia.send(TEXTO_AJUDA)
    except discord.Forbidden:
        await ctx.reply("❌ Preciso das permissões **Gerenciar canais** e **Gerenciar cargos** "
                        "(e meu cargo precisa estar acima do cargo Dono).", mention_author=False)
        return

    if criados:
        await ctx.reply("✅ Servidor configurado! Criei: " + ", ".join(criados)[:1700], mention_author=False)
    else:
        await ctx.reply("✅ Tudo já estava configurado, nada a criar.", mention_author=False)


# ---------------------------------------------------------------
# 15) GESTÃO DE PROJETOS, TAREFAS, BACKUPS E AUDITORIA
# ---------------------------------------------------------------
def _carregar_lista(caminho: str) -> list:
    dados = _ler_json(caminho, [])
    return dados if isinstance(dados, list) else []


def _salvar_lista(caminho: str, dados: list) -> None:
    os.makedirs(DADOS_DIR, exist_ok=True)
    _gravar_json(caminho, dados)


def _texto_seguro(valor: str, limite: int = 120) -> str:
    return re.sub(r"\s+", " ", valor).strip()[:limite]


def criar_backup() -> str:
    """Cria um backup ZIP consistente dos dados persistentes do bot."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    nome = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    destino = os.path.join(BACKUP_DIR, nome)
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for base, dirs, files in os.walk(DADOS_DIR):
            dirs[:] = [d for d in dirs if os.path.abspath(os.path.join(base, d)) != os.path.abspath(BACKUP_DIR)]
            for arquivo in files:
                caminho = os.path.join(base, arquivo)
                if os.path.abspath(caminho) == os.path.abspath(destino) or arquivo.endswith('.tmp'):
                    continue
                zf.write(caminho, os.path.relpath(caminho, DADOS_DIR))
    # Retém os 10 backups mais recentes para evitar crescimento ilimitado.
    backups = sorted((os.path.join(BACKUP_DIR, f) for f in os.listdir(BACKUP_DIR) if f.endswith('.zip')), key=os.path.getmtime)
    for antigo in backups[:-10]:
        try:
            os.remove(antigo)
        except OSError:
            log.warning("Não foi possível remover backup antigo: %s", antigo)
    return destino


async def rotina_backup_automatico():
    """Gera backup diário sem bloquear o loop do Discord."""
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            caminho = await asyncio.to_thread(criar_backup)
            log.info("Backup automático criado: %s", os.path.basename(caminho))
            for guild in bot.guilds:
                await log_canal(guild, CANAL_LOGS, f"💾 Backup automático concluído: `{os.path.basename(caminho)}`")
        except Exception:
            log.exception("Falha no backup automático")
        await asyncio.sleep(BACKUP_INTERVAL)


@bot.command(name="status", aliases=["painel"])
@somente_dono()
async def cmd_status(ctx):
    """Mostra saúde, latência, uso de armazenamento e estado do gerador."""
    indice = _ler_json(INDICE_PATH, {"itens": []})
    itens = indice.get("itens", [])
    projetos = _carregar_lista(PROJETOS_PATH)
    tarefas = _carregar_lista(TAREFAS_PATH)
    bytes_dados = 0
    if os.path.isdir(DADOS_DIR):
        for base, _, arquivos in os.walk(DADOS_DIR):
            for nome in arquivos:
                try:
                    bytes_dados += os.path.getsize(os.path.join(base, nome))
                except OSError:
                    pass
    try:
        modelos_online = await asyncio.to_thread(horde_modelos_online)
        workers_online = sum(int(m.get("count", 0) or 0) for m in modelos_online)
        horde = f"🟢 {len(modelos_online)} modelos / {workers_online} workers" if workers_online else "🟠 sem workers detectados"
    except Exception:
        horde = "⚪ indisponível no momento"
    embed = discord.Embed(title="🖥️ Central de Bots · Status", color=discord.Colour.blurple(), timestamp=discord.utils.utcnow())
    embed.add_field(name="Discord", value=f"🟢 Online\nLatência: `{round(bot.latency * 1000)} ms`", inline=True)
    embed.add_field(name="IA", value=f"Modelo: `{modelo_fixo or 'automático'}`\nAI Horde: {horde}", inline=True)
    embed.add_field(name="Biblioteca", value=f"{len(itens)} arquivos\n{bytes_dados / 1024 / 1024:.2f} MB", inline=True)
    embed.add_field(name="Organização", value=f"📁 {len(projetos)} projetos\n📋 {len([t for t in tarefas if not t.get('concluida')])} tarefas abertas", inline=True)
    embed.add_field(name="Fila", value=f"{len(usuarios_ativos)} usuário(s) processando\n{len(tarefas_em_segundo_plano)} tarefa(s) em segundo plano", inline=True)
    embed.set_footer(text="Os backups automáticos são gerados a cada 24 horas; mantenha DADOS_DIR em disco persistente.")
    await ctx.reply(embed=embed, mention_author=False)


@bot.command(name="projeto")
@somente_dono()
async def cmd_projeto(ctx, acao: str = "listar", *, nome: str = ""):
    """Gerencia projetos: !projeto criar <nome> | listar | remover <nome>."""
    acao = acao.lower()
    projetos = _carregar_lista(PROJETOS_PATH)
    if acao in ("listar", "lista"):
        if not projetos:
            await ctx.reply("📭 Nenhum projeto cadastrado. Crie com `!projeto criar Nome do projeto`.", mention_author=False)
            return
        linhas = [f"`#{p['id']}` **{p['nome']}** · {p.get('criado', '?')}" for p in projetos[-25:]]
        await ctx.reply("📁 **Projetos cadastrados**\n" + "\n".join(linhas), mention_author=False)
        return
    if acao in ("criar", "novo"):
        nome = _texto_seguro(nome)
        if len(nome) < 2:
            await ctx.reply("Informe um nome. Ex.: `!projeto criar Bot de partidas`", mention_author=False)
            return
        if any(p['nome'].casefold() == nome.casefold() for p in projetos):
            await ctx.reply("Já existe um projeto com esse nome.", mention_author=False)
            return
        novo_id = max([p.get('id', 0) for p in projetos] + [0]) + 1
        projetos.append({"id": novo_id, "nome": nome, "criado": datetime.now().strftime("%d/%m/%Y %H:%M"), "guild_id": ctx.guild.id})
        _salvar_lista(PROJETOS_PATH, projetos)
        await ctx.reply(f"✅ Projeto **{nome}** criado com ID `#{novo_id}`.", mention_author=False)
        return
    if acao in ("remover", "excluir"):
        alvo = nome.strip()
        projeto = next((p for p in projetos if str(p.get('id')) == alvo or p['nome'].casefold() == alvo.casefold()), None)
        if not projeto:
            await ctx.reply("Projeto não encontrado. Use `!projeto listar`.", mention_author=False)
            return
        projetos.remove(projeto)
        _salvar_lista(PROJETOS_PATH, projetos)
        await ctx.reply(f"🗑️ Projeto **{projeto['nome']}** removido. As tarefas não foram apagadas.", mention_author=False)
        return
    await ctx.reply("Uso: `!projeto criar <nome>`, `!projeto listar` ou `!projeto remover <nome/ID>`.", mention_author=False)


@bot.command(name="tarefa")
@somente_dono()
async def cmd_tarefa(ctx, acao: str = "listar", *, descricao: str = ""):
    """Gerencia tarefas: add <texto> | listar | concluir <id> | remover <id>."""
    acao = acao.lower()
    tarefas = _carregar_lista(TAREFAS_PATH)
    if acao in ("listar", "lista"):
        if not tarefas:
            await ctx.reply("📭 Nenhuma tarefa. Adicione com `!tarefa add <descrição>`.", mention_author=False)
            return
        linhas = [f"{'✅' if t.get('concluida') else '▫️'} `#{t['id']}` {t['descricao']}" for t in tarefas[-30:]]
        await ctx.reply("📋 **Quadro de tarefas**\n" + "\n".join(linhas), mention_author=False)
        return
    if acao in ("add", "adicionar", "nova"):
        descricao = _texto_seguro(descricao, 240)
        if len(descricao) < 3:
            await ctx.reply("Informe a descrição. Ex.: `!tarefa add Corrigir comando de salas`", mention_author=False)
            return
        novo_id = max([t.get('id', 0) for t in tarefas] + [0]) + 1
        tarefas.append({"id": novo_id, "descricao": descricao, "concluida": False, "criada": datetime.now().isoformat(timespec="minutes"), "autor_id": ctx.author.id})
        _salvar_lista(TAREFAS_PATH, tarefas)
        await ctx.reply(f"✅ Tarefa `#{novo_id}` adicionada.", mention_author=False)
        return
    if acao in ("concluir", "feito", "done", "remover", "excluir"):
        try:
            numero = int(descricao.strip().lstrip('#'))
        except ValueError:
            await ctx.reply("Informe o ID numérico da tarefa.", mention_author=False)
            return
        tarefa = next((t for t in tarefas if t.get('id') == numero), None)
        if not tarefa:
            await ctx.reply("Tarefa não encontrada.", mention_author=False)
            return
        if acao in ("remover", "excluir"):
            tarefas.remove(tarefa)
            msg = f"🗑️ Tarefa `#{numero}` removida."
        else:
            tarefa['concluida'] = True
            tarefa['concluida_em'] = datetime.now().isoformat(timespec="minutes")
            msg = f"✅ Tarefa `#{numero}` concluída."
        _salvar_lista(TAREFAS_PATH, tarefas)
        await ctx.reply(msg, mention_author=False)
        return
    await ctx.reply("Uso: `!tarefa add <texto>`, `!tarefa listar`, `!tarefa concluir <id>` ou `!tarefa remover <id>`.", mention_author=False)


@bot.command(name="backup")
@somente_dono()
async def cmd_backup(ctx):
    """Gera e entrega um backup ZIP da biblioteca e configurações."""
    aviso = await ctx.reply("💾 Preparando backup dos dados...", mention_author=False)
    try:
        caminho = await asyncio.to_thread(criar_backup)
        await aviso.edit(content="✅ Backup pronto. Guarde este arquivo em outro local para ter uma cópia externa.")
        await ctx.reply(file=discord.File(caminho, filename=os.path.basename(caminho)), mention_author=False)
    except Exception as e:
        log.exception("Falha ao gerar backup manual")
        await aviso.edit(content=f"❌ Não consegui gerar o backup: `{type(e).__name__}`.")


@bot.command(name="auditar")
@somente_dono()
async def cmd_auditar(ctx):
    """Faz uma auditoria estática básica de um arquivo Python anexado; nunca executa o arquivo."""
    anexo = next((a for a in ctx.message.attachments if a.filename.lower().endswith('.py')), None)
    if anexo is None:
        await ctx.reply("📎 Anexe um arquivo `.py` junto com `!auditar`.", mention_author=False)
        return
    if anexo.size > MAX_BYTES_ANEXO:
        await ctx.reply("Arquivo acima do limite de auditoria.", mention_author=False)
        return
    codigo = (await anexo.read()).decode('utf-8', errors='replace')
    achados = []
    try:
        arvore = ast.parse(codigo)
    except SyntaxError as e:
        await ctx.reply(f"❌ Erro de sintaxe na linha {e.lineno}: {e.msg}", mention_author=False)
        return
    for no in ast.walk(arvore):
        if isinstance(no, ast.Call):
            nome = no.func.id if isinstance(no.func, ast.Name) else (no.func.attr if isinstance(no.func, ast.Attribute) else "")
            if nome in ("eval", "exec"):
                achados.append(f"Linha {no.lineno}: uso de `{nome}()` — risco de execução dinâmica.")
            if nome == "Popen" and any(k.arg == "shell" and isinstance(k.value, ast.Constant) and k.value.value is True for k in no.keywords):
                achados.append(f"Linha {no.lineno}: subprocess com `shell=True` — revise a entrada recebida.")
        if isinstance(no, (ast.Assign, ast.AnnAssign)):
            valor = no.value
            if isinstance(valor, ast.Constant) and isinstance(valor.value, str) and TOKEN_REGEX.search(valor.value):
                achados.append(f"Linha {getattr(no, 'lineno', '?')}: possível token escrito diretamente no código.")
    if not achados:
        achados.append("Nenhum dos padrões de risco básicos foi encontrado. Isso não garante que o código seja seguro.")
    resposta = f"🛡️ **Auditoria estática de `{anexo.filename}`**\n" + "\n".join(f"• {x}" for x in achados[:25])
    await ctx.reply(resposta[:1900], mention_author=False)


# ---------------------------------------------------------------
# 16) INICIALIZAÇÃO
# ---------------------------------------------------------------

@bot.event
async def on_ready():
    await palavra_on_ready()
    await gerador_on_ready()

# ======================== INICIALIZAÇÃO ========================
if __name__ == "__main__":
    if not DISCORD_TOKEN:
        raise SystemExit("Defina DISCORD_TOKEN nas variáveis de ambiente.")
    os.makedirs(BIBLIOTECA_DIR, exist_ok=True)
    bot.run(DISCORD_TOKEN)
