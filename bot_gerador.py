"""
=====================================================================
 CENTRAL DE BOTS PARA DISCORD  (IA via API pública do AI Horde)
=====================================================================
 No canal "criar-bot":
   - Texto                       -> cria um bot novo
   - Texto + arquivo anexado     -> ajusta o arquivo (adicionar/remover/corrigir)
   - !revisar / !explicar / !documentar  (com arquivo anexado)

 Em qualquer canal (cargo Dono):
   - !requirements (anexe um .py)   - !biblioteca [busca]   - !baixar <id>
   - !modelo [nome|auto]            - !ajuda
 Administrador:
   - !configurar-servidor  (cria categorias, canais e cargos)

 Recursos: biblioteca versionada, histórico no Discord, botões na resposta
 (gerar de novo / ajustar / salvar), autocorreção de sintaxe, detector de
 token vazado, logs em canais, modelo fixo, acesso restrito ao cargo Dono.

 Permissões necessárias do bot no servidor: Ver canais, Enviar mensagens,
 Anexar arquivos, Ler histórico, Gerenciar mensagens (apagar tokens),
 Gerenciar canais e Gerenciar cargos (só para !configurar-servidor).
 Ative "Message Content Intent" no Discord Developer Portal.

 Instalação:   pip install discord.py requests
 Execução:     DISCORD_TOKEN="seu_token" python bot_gerador_v4.py
 (Opcional)    DADOS_DIR=/caminho/persistente  -> onde ficam biblioteca e config
=====================================================================
"""

# ---------------------------------------------------------------
# 1) IMPORTS
# ---------------------------------------------------------------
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
from dataclasses import dataclass
from datetime import datetime

import discord
import requests
from discord.ext import commands

# ---------------------------------------------------------------
# 2) CONFIGURAÇÕES
# ---------------------------------------------------------------
# Token do Discord: SOMENTE por variável de ambiente
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

# Chave do AI Horde (pode ser sobrescrita pela variável AI_HORDE_API_KEY)
HORDE_API_KEY = os.getenv("AI_HORDE_API_KEY", "aKVVVooo9m6-gb8y3NVleg")

# URLs da API pública do AI Horde
HORDE_BASE_URL = "https://aihorde.net/api/v2"
HORDE_SUBMIT_URL = f"{HORDE_BASE_URL}/generate/text/async"
HORDE_STATUS_URL = f"{HORDE_BASE_URL}/generate/text/status/"  # + id
HORDE_MODELS_URL = f"{HORDE_BASE_URL}/status/models?type=text"

HORDE_HEADERS = {
    "apikey": HORDE_API_KEY,
    "Client-Agent": "discord-bot-generator:4.0:anonymous",
    "Content-Type": "application/json",
}

# Modelos desejados (palavras-chave para achar o nome exato no Horde)
MODEL_KEYWORDS = ["Llama-3-8B-Instruct", "MythoMax-L2-13B"]

# Nomes de canais e cargos do servidor
CANAL_CRIAR = "criar-bot"
CANAL_HISTORICO = "historico-ia"
CANAL_CODIGOS = "codigos-prontos"
CANAL_LOGS = "logs-do-bot"
CANAL_ERROS = "erros-do-bot"
CANAL_GUIA = "guia-do-servidor"
CARGO_DONO = "Dono"
CARGO_BOTS = "Bots"

PREFIXO = "!"

# Parâmetros de geração
MAX_LENGTH = 1024          # tokens por rodada de geração
CTX_MIN = 2048             # contexto mínimo pedido ao worker
CTX_MAX = 8192             # contexto máximo que o bot tenta usar
TEMPERATURE = 0.5
MAX_RODADAS = 4            # se a resposta for cortada, continua até N rodadas
MAX_CORRECOES = 2          # tentativas de autocorreção de sintaxe Python

# Limites para arquivos anexados
EXTENSOES_PERMITIDAS = (".py", ".txt", ".js", ".ts", ".png", ".jpg", ".json", ".html", ".css", ".yml", ".yaml", ".sh")
MAX_BYTES_ANEXO = 20_000
MAX_CHARS_ARQUIVO = 6000   # ~150 linhas

# Tempos (segundos)
POLL_INTERVAL = 4
EDIT_INTERVAL = 3
MAX_WAIT_SECONDS = 1500
HTTP_TIMEOUT = 30
TIMEOUT_BOTOES = 3600      # os botões de resposta funcionam por 1 hora

# Arquivos e pastas de dados
ARQUIVO_SAIDA = "bot_gerado.py"
DADOS_DIR = os.getenv("DADOS_DIR", "dados")
BIBLIOTECA_DIR = os.path.join(DADOS_DIR, "biblioteca")
INDICE_PATH = os.path.join(DADOS_DIR, "indice.json")
CONFIG_PATH = os.path.join(DADOS_DIR, "config.json")

# Linguagem usada na cerca de código, por extensão
LINGUAGENS = {
    ".py": "python", ".js": "javascript", ".ts": "typescript", ".json": "json",
    ".html": "html", ".css": "css", ".yml": "yaml", ".yaml": "yaml",
    ".sh": "bash", ".txt": "",
}

# Etapas mostradas ao usuário
ETAPAS_CRIAR = [
    "📥 Pedido recebido", "📡 Conectando ao AI Horde", "⏳ Fila e geração do código",
    "✅ Resposta recebida e processando", "📄 Arquivo criado com sucesso",
]
ETAPAS_EDITAR = [
    "📥 Pedido e arquivo recebidos", "📡 Conectando ao AI Horde", "⏳ Fila e ajuste do arquivo",
    "✅ Resposta recebida e processando", "📄 Arquivo ajustado com sucesso",
]
ETAPAS_ANALISE = [
    "📥 Arquivo recebido", "📡 Conectando ao AI Horde", "⏳ Fila e análise",
    "✅ Resposta recebida e processando", "📄 Resultado pronto",
]
TAREFAS = {
    "criar": {"titulo": "🤖 **Gerador de Bots**", "etapas": ETAPAS_CRIAR},
    "editar": {"titulo": "🛠️ **Editor de Arquivos**", "etapas": ETAPAS_EDITAR},
    "revisar": {"titulo": "🔎 **Revisão de Código**", "etapas": ETAPAS_ANALISE},
    "explicar": {"titulo": "📖 **Explicação de Código**", "etapas": ETAPAS_ANALISE},
    "documentar": {"titulo": "📝 **Documentação (README)**", "etapas": ETAPAS_ANALISE},
}

# Estrutura do servidor criada por !configurar-servidor
# (categoria, privada?, [(canal, descrição), ...])
ESTRUTURA_SERVIDOR = [
    ("📌 INÍCIO", False, [
        (CANAL_GUIA, "Como usar cada canal e comando"),
        ("novidades", "Changelog dos seus bots"),
    ]),
    ("🤖 IA", False, [
        (CANAL_CRIAR, "Texto = cria bot | Texto + arquivo = ajusta o arquivo"),
        (CANAL_HISTORICO, "Biblioteca: tudo que a IA gerou, com número de versão"),
    ]),
    ("🧪 LABORATÓRIO", False, [
        ("teste-bots", "Teste seus bots aqui"),
        ("teste-comandos", "Teste de comandos e respostas"),
        ("bugs-e-erros", "Erros encontrados e como foram resolvidos"),
    ]),
    ("📦 BIBLIOTECA", False, [
        (CANAL_CODIGOS, "Versões que funcionam (botão 📦 nas respostas)"),
        ("snippets", "Trechos de código reutilizáveis"),
        ("templates", "Esqueletos de bot"),
    ]),
    ("📋 PROJETOS", False, [
        ("ideias", "Ideias de bots e funções"),
        ("tarefas", "O que falta fazer"),
        ("docs-e-links", "Documentações e links úteis"),
    ]),
    ("🔒 ADMIN", True, [
        (CANAL_LOGS, "Registro de tudo que o bot fez"),
        (CANAL_ERROS, "Erros do bot (para depuração)"),
    ]),
]

# Padrão de token do Discord (ex.: MTk4...XXXX.YYYYYY.ZZZZ...)
TOKEN_REGEX = re.compile(r"[MNO][A-Za-z\d_-]{23,27}\.[A-Za-z\d_-]{6,7}\.[A-Za-z\d_-]{27,38}")

# Nome do import -> nome do pacote no pip (para !requirements)
MAPA_PACOTES = {
    "discord": "discord.py", "yaml": "PyYAML", "PIL": "Pillow", "cv2": "opencv-python",
    "bs4": "beautifulsoup4", "dotenv": "python-dotenv", "sklearn": "scikit-learn",
    "dateutil": "python-dateutil", "serial": "pyserial", "Crypto": "pycryptodome",
    "jwt": "PyJWT", "telegram": "python-telegram-bot", "googleapiclient": "google-api-python-client",
}
STDLIB_FALLBACK = {
    "os", "sys", "re", "json", "time", "asyncio", "logging", "random", "math", "datetime",
    "collections", "itertools", "functools", "typing", "pathlib", "io", "string", "subprocess",
    "threading", "traceback", "dataclasses", "enum", "uuid", "hashlib", "base64", "urllib",
    "http", "sqlite3", "csv", "shutil", "tempfile", "copy", "inspect", "contextlib", "abc",
    "ast", "signal", "socket", "ssl", "statistics", "textwrap", "zipfile", "glob", "platform",
    "queue", "unittest", "argparse", "configparser", "decimal", "fractions", "heapq", "bisect",
    "pickle", "secrets", "zoneinfo", "operator", "weakref", "warnings", "importlib", "__future__",
}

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


def validar_anexo(anexo: discord.Attachment):
    """Devolve uma mensagem de erro se o anexo não for aceito, ou None se estiver OK."""
    ext = os.path.splitext(anexo.filename)[1].lower()
    if ext not in EXTENSOES_PERMITIDAS:
        return (f"📎 Não aceito arquivos `{ext or 'sem extensão'}`. "
                f"Formatos aceitos: {', '.join(EXTENSOES_PERMITIDAS)}")
    if anexo.size > MAX_BYTES_ANEXO:
        return f"📎 Arquivo grande demais ({anexo.size} bytes). Limite: {MAX_BYTES_ANEXO} bytes."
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
intents = discord.Intents.default()
intents.message_content = True   # necessário para ler o texto das mensagens

bot = commands.Bot(command_prefix=PREFIXO, intents=intents, help_command=None)


@bot.event
async def on_ready():
    carregar_config()
    await sincronizar_ids()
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
            await message.reply("✍️ Escreva na mensagem o que quer **adicionar, remover ou corrigir** "
                                "no arquivo (ou use `!revisar`, `!explicar`, `!documentar`).",
                                mention_author=False)
            return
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
    if anexo.size > MAX_BYTES_ANEXO * 5:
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
    f"• **#{CANAL_CRIAR}**: texto = cria um bot · texto + arquivo anexado = ajusta o arquivo\n"
    f"• `{PREFIXO}revisar` · `{PREFIXO}explicar` · `{PREFIXO}documentar` (com arquivo anexado, no #{CANAL_CRIAR})\n"
    f"• `{PREFIXO}requirements` (anexe um .py) · `{PREFIXO}biblioteca [busca]` · `{PREFIXO}baixar <id>`\n"
    f"• `{PREFIXO}modelo` (lista) · `{PREFIXO}modelo <nome>` (fixa) · `{PREFIXO}modelo auto`\n"
    f"• `{PREFIXO}configurar-servidor` (administrador): cria categorias, canais e cargos\n"
    "• Botões na resposta: 🔄 gerar de novo · ✏️ ajustar · 📦 salvar\n"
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
# 15) INICIALIZAÇÃO
# ---------------------------------------------------------------
if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("❌ Variável de ambiente DISCORD_TOKEN não encontrada.")
        print('   Defina-a antes de rodar, por exemplo: export DISCORD_TOKEN="seu_token"')
        sys.exit(1)

    os.makedirs(BIBLIOTECA_DIR, exist_ok=True)
    try:
        bot.run(DISCORD_TOKEN)
    except discord.LoginFailure:
        print("❌ Token inválido. Verifique o valor de DISCORD_TOKEN.")
        sys.exit(1)
    except discord.PrivilegedIntentsRequired:
        print("❌ Ative o 'Message Content Intent' no Discord Developer Portal.")
        sys.exit(1)
