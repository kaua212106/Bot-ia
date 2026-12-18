"""
=====================================================================
 GERADOR E EDITOR DE BOTS PARA DISCORD  (usa a API pública do AI Horde)
=====================================================================
 No canal "criar-bot":
   1) Mensagem de texto            -> cria um bot novo (bot_gerado.py)
   2) Mensagem + arquivo anexado   -> ajusta o arquivo conforme o pedido
                                      (adicionar / remover / corrigir)
                                      e devolve "<nome>_ajustado.<ext>"

 Instalação:
     pip install discord.py requests

 Execução (o token vem de variável de ambiente, nunca do código):
     export DISCORD_TOKEN="seu_token"   &&  python bot_gerador_v3.py
=====================================================================
"""

# ---------------------------------------------------------------
# 1) IMPORTS
# ---------------------------------------------------------------
import ast
import asyncio
import io
import logging
import os
import re
import sys
import time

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

# Cabeçalhos exigidos pela API
HORDE_HEADERS = {
    "apikey": HORDE_API_KEY,
    "Client-Agent": "discord-bot-generator:3.0:anonymous",
    "Content-Type": "application/json",
}

# Modelos desejados (palavras-chave para achar o nome exato no Horde)
MODEL_KEYWORDS = ["Llama-3-8B-Instruct", "MythoMax-L2-13B"]

# Canal onde o bot funciona
CANAL_PERMITIDO = "criar-bot"

# Parâmetros de geração
MAX_LENGTH = 1024          # tokens por rodada de geração
CTX_MIN = 2048             # contexto mínimo pedido ao worker
CTX_MAX = 8192             # contexto máximo que o bot tenta usar
TEMPERATURE = 0.5
MAX_RODADAS = 4            # se a resposta for cortada, continua até N rodadas

# Limites para edição de arquivos
EXTENSOES_PERMITIDAS = (".py", ".txt", ".js", ".ts", ".json", ".html", ".css", ".yml", ".yaml", ".sh")
MAX_BYTES_ANEXO = 20_000   # tamanho máximo do anexo
MAX_CHARS_ARQUIVO = 6000   # tamanho máximo do conteúdo (~150 linhas)

# Tempos (segundos)
POLL_INTERVAL = 4          # intervalo entre consultas de status
EDIT_INTERVAL = 3          # intervalo mínimo entre edições da mensagem (evita rate limit)
MAX_WAIT_SECONDS = 1200    # tempo máximo total (20 min)
HTTP_TIMEOUT = 30          # timeout das requisições HTTP

# Nome do arquivo de saída ao CRIAR um bot
ARQUIVO_SAIDA = "bot_gerado.py"

# Etapas mostradas ao usuário (criar / editar)
ETAPAS_CRIAR = [
    "📥 Pedido recebido",
    "📡 Conectando ao AI Horde",
    "⏳ Fila e geração do código",
    "✅ Resposta recebida e processando",
    "📄 Arquivo criado com sucesso",
]
ETAPAS_EDITAR = [
    "📥 Pedido e arquivo recebidos",
    "📡 Conectando ao AI Horde",
    "⏳ Fila e ajuste do arquivo",
    "✅ Resposta recebida e processando",
    "📄 Arquivo ajustado com sucesso",
]

# Linguagem usada na cerca de código, por extensão
LINGUAGENS = {
    ".py": "python", ".js": "javascript", ".ts": "typescript", ".json": "json",
    ".html": "html", ".css": "css", ".yml": "yaml", ".yaml": "yaml",
    ".sh": "bash", ".txt": "",
}

# Logs no console
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("gerador-de-bots")

# ---------------------------------------------------------------
# 3) CONTROLE DE CONCORRÊNCIA
# ---------------------------------------------------------------
usuarios_ativos: set[int] = set()   # um pedido por vez por usuário
lock_arquivo = asyncio.Lock()       # protege a escrita/envio do arquivo bot_gerado.py


# ---------------------------------------------------------------
# 4) ERRO PERSONALIZADO
# ---------------------------------------------------------------
class HordeError(Exception):
    """Erro amigável (mostrado ao usuário)."""

    def __init__(self, mensagem: str, sem_worker: bool = False):
        super().__init__(mensagem)
        self.sem_worker = sem_worker  # True quando nenhum worker online atende o pedido


# ---------------------------------------------------------------
# 5) FUNÇÕES AUXILIARES (formatação, prompts, código)
# ---------------------------------------------------------------
def formatar_tempo(segundos: float) -> str:
    """Converte segundos em mm:ss."""
    segundos = int(max(0, segundos))
    return f"{segundos // 60:02d}:{segundos % 60:02d}"


def barra_progresso(percentual: float, tamanho: int = 20) -> str:
    """Gera uma barra visual, ex.: [██████░░░░░░░░░░░░░░] 30%"""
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


def extrair_codigo(texto: str) -> str:
    """Extrai o código da resposta. O prompt já abre o bloco de código, então o
    texto é o código até a primeira cerca ``` (que fecha o bloco)."""
    t = texto.lstrip("\n")
    # Se o modelo repetiu a cerca de abertura, descarta essa primeira linha
    if t.lstrip().startswith("```"):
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


def verificar_sintaxe(codigo: str):
    """Para código Python: devolve None se OK, ou uma descrição do erro de sintaxe."""
    try:
        ast.parse(codigo)
        return None
    except SyntaxError as e:
        return f"linha {e.lineno}: {e.msg}"


def tamanho_em_b(nome: str):
    """Extrai o tamanho do modelo em bilhões de parâmetros a partir do nome (ou None)."""
    achados = re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*[bB](?![a-zA-Z])", nome)
    return max(float(x) for x in achados) if achados else None


def calcular_contexto(prompt: str, max_length: int) -> int:
    """Calcula o contexto necessário (tokens) para prompt + resposta."""
    estimativa = int(len(prompt) / 3) + max_length + 64
    if int(len(prompt) / 3) + 256 > CTX_MAX:
        raise HordeError("O arquivo é grande demais para os modelos do AI Horde. "
                         "Envie um trecho menor.")
    ctx = ((estimativa + 1023) // 1024) * 1024
    return max(CTX_MIN, min(ctx, CTX_MAX))


# ---------------------------------------------------------------
# 6) FUNÇÕES DE REDE (requests é bloqueante -> rodam em thread)
# ---------------------------------------------------------------
def _mensagem_erro_http(resp: requests.Response) -> str:
    """Extrai uma mensagem legível de uma resposta HTTP com erro."""
    try:
        corpo = resp.json()
        msg = corpo.get("message") or str(corpo)
    except ValueError:
        msg = resp.text[:200]
    return f"HTTP {resp.status_code}: {msg}"


def horde_modelos_online() -> list[dict]:
    """Lista os modelos de texto que têm workers ONLINE agora (count > 0)."""
    try:
        resp = requests.get(HORDE_MODELS_URL, headers=HORDE_HEADERS, timeout=HTTP_TIMEOUT)
        if resp.status_code == 200:
            return [m for m in resp.json() if m.get("count", 0) > 0]
    except Exception as e:  # não é fatal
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
    """Tenta primeiro os modelos desejados que estão online; se não houver worker,
    tenta outros modelos online (preferindo os maiores) e, por último, qualquer worker.
    Devolve (job_id, max_length_usado)."""
    online = horde_modelos_online()
    nomes = [m for m in online]

    # Modelos pedidos pelo usuário que estão online
    preferidos = [m["name"].strip() for m in sorted(nomes, key=lambda m: -m.get("count", 0))
                  if any(k.lower() in m["name"].lower() for k in MODEL_KEYWORDS)]

    # Demais modelos: prefere os de instrução/código e os maiores (>= 7B)
    pref_codigo = ("instruct", "qwen", "coder", "llama", "gemma")

    def _ordem(m):
        nome = m.get("name", "").lower()
        tam = tamanho_em_b(nome)
        pequeno = tam is not None and tam < 7
        return (not any(p in nome for p in pref_codigo), pequeno, -m.get("count", 0))

    alternativos = [m["name"].strip() for m in sorted(nomes, key=_ordem)]

    tentativas = []
    if preferidos:
        tentativas.append((preferidos, MAX_LENGTH))
        tentativas.append((preferidos, 512))
    elif not online:
        tentativas.append((list(MODEL_KEYWORDS), MAX_LENGTH))  # não conseguiu listar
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
    """Tenta cancelar a tarefa (melhor esforço; ignora erros)."""
    try:
        requests.delete(HORDE_STATUS_URL + job_id, headers=HORDE_HEADERS, timeout=HTTP_TIMEOUT)
    except Exception:
        pass


# ---------------------------------------------------------------
# 7) PAINEL DE PROGRESSO (edita sempre a mesma mensagem)
# ---------------------------------------------------------------
class Progresso:
    """Mantém o estado do progresso e edita a mensagem no Discord."""

    def __init__(self, mensagem: discord.Message, pedido: str, titulo: str, etapas: list[str]):
        self.mensagem = mensagem
        self.titulo = titulo
        self.etapas = etapas
        self.pedido = pedido if len(pedido) <= 80 else pedido[:77] + "..."
        self.inicio = time.monotonic()
        self.etapa = 0          # índice da etapa atual (len(etapas) = tudo concluído)
        self.percentual = 0.0
        self.detalhe = ""
        self.ultima_edicao = 0.0

    def tempo_decorrido(self) -> float:
        return time.monotonic() - self.inicio

    def renderizar(self, final: bool = False) -> str:
        """Monta o texto da mensagem de progresso."""
        linhas = [f"{self.titulo}", f"📝 Pedido: *{self.pedido}*", ""]
        for i, nome in enumerate(self.etapas):
            if i < self.etapa:
                marca = "✔️"
            elif i == self.etapa:
                marca = "➡️"
            else:
                marca = "▫️"
            linhas.append(f"{marca} {nome}")
        linhas.append("")
        linhas.append(f"`{barra_progresso(self.percentual)}`")
        if self.detalhe:
            linhas.append(self.detalhe)
        if final:
            linhas.append(f"⏱️ Tempo total de geração: **{formatar_tempo(self.tempo_decorrido())}**")
        else:
            linhas.append(f"⏱️ Tempo decorrido: **{formatar_tempo(self.tempo_decorrido())}**")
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
            await self.mensagem.edit(
                content=(
                    f"{self.titulo}\n"
                    f"📝 Pedido: *{self.pedido}*\n\n"
                    f"❌ **Erro:** {texto}\n"
                    f"`{barra_progresso(self.percentual)}`\n"
                    f"⏱️ Tempo decorrido: **{formatar_tempo(self.tempo_decorrido())}**\n"
                    "Tente novamente em instantes."
                )[:2000]
            )
        except discord.HTTPException as e:
            log.warning("Falha ao mostrar erro: %s", e)


def estimar_percentual(decorrido: float, espera_restante: float, base: float, span: float) -> float:
    """Estimativa visual dentro da faixa [base, base+span] desta rodada."""
    total_estimado = decorrido + max(espera_restante, 0)
    if total_estimado <= 0:
        return base
    return base + span * (decorrido / total_estimado)


# ---------------------------------------------------------------
# 8) GERAÇÃO NO HORDE (com acompanhamento e continuação)
# ---------------------------------------------------------------
async def aguardar_job(prog: Progresso, job_id: str, base: float, span: float, rotulo: str) -> dict:
    """Acompanha a tarefa até terminar, atualizando o progresso. Devolve os dados finais."""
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


async def gerar_texto(prog: Progresso, prompt_base: str):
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
            return acumulado, modelo_usado, False  # rodada extra vazia: usa o que já tem

        modelo_usado = geracoes[0].get("model", modelo_usado)
        acumulado += texto
        await prog.atualizar(percentual=base + span, forcar=True)

        # Completo se o bloco de código foi fechado ou se o modelo parou sozinho
        # (resposta bem menor que o limite de tokens da rodada)
        if bloco_fechado(acumulado) or len(texto) < max_len * 2:
            return acumulado, modelo_usado, True

    return acumulado, modelo_usado, False  # chegou ao limite de rodadas: pode estar cortado


# ---------------------------------------------------------------
# 9) FLUXO PRINCIPAL: CRIAR BOT NOVO OU EDITAR ARQUIVO
# ---------------------------------------------------------------
async def processar(message: discord.Message, pedido: str, anexo: discord.Attachment = None):
    """Cria um bot novo (sem anexo) ou ajusta o arquivo anexado."""
    editando = anexo is not None
    titulo = "🛠️ **Editor de Arquivos**" if editando else "🤖 **Gerador de Bots**"
    etapas = ETAPAS_EDITAR if editando else ETAPAS_CRIAR

    msg_progresso = await message.reply("📥 Pedido recebido...", mention_author=False)
    prog = Progresso(msg_progresso, pedido, titulo, etapas)
    await prog.atualizar(etapa=0, percentual=5, forcar=True,
                         detalhe="📥 Pedido e arquivo recebidos!" if editando else "📥 Pedido recebido!")

    try:
        # --- Preparação do prompt ---
        if editando:
            nome_original = anexo.filename
            extensao = os.path.splitext(nome_original)[1].lower()
            bruto = await anexo.read()
            conteudo = bruto.decode("utf-8", errors="replace").replace("\r\n", "\n").strip("\n")
            if not conteudo.strip():
                raise HordeError("O arquivo anexado está vazio.")
            if len(conteudo) > MAX_CHARS_ARQUIVO:
                raise HordeError(f"O arquivo tem {len(conteudo)} caracteres; o limite é {MAX_CHARS_ARQUIVO} "
                                 "(~150 linhas). Envie um trecho menor ou divida o arquivo.")
            if "```" in conteudo:
                raise HordeError("O arquivo contém ``` e não pode ser processado com segurança.")
            linguagem = LINGUAGENS.get(extensao, "")
            prompt = montar_prompt_editar(pedido, nome_original, conteudo, linguagem)
        else:
            prompt = montar_prompt_criar(pedido)

        # --- Conexão e geração ---
        await prog.atualizar(etapa=1, percentual=10, forcar=True, detalhe="📡 Conectando ao AI Horde...")
        texto, modelo_usado, completo = await gerar_texto(prog, prompt)

        # --- Processamento da resposta ---
        await prog.atualizar(
            etapa=3, percentual=90, forcar=True,
            detalhe=f"✅ Resposta recebida (modelo: `{modelo_usado}`). Processando...",
        )
        codigo = extrair_codigo(texto)
        if len(codigo.strip()) < 20:
            raise HordeError("O resultado veio vazio ou curto demais.")

        # --- Avisos de qualidade ---
        avisos = []
        if not any(k.lower() in modelo_usado.lower() for k in MODEL_KEYWORDS):
            avisos.append(f"ℹ️ Os modelos pedidos estavam offline; usei `{modelo_usado}`.")
        if not completo:
            avisos.append("⚠️ A resposta pode ter sido cortada (limite de tamanho). Confira o final do arquivo.")
        if not editando or extensao == ".py":
            erro_sintaxe = verificar_sintaxe(codigo)
            if erro_sintaxe:
                avisos.append(f"⚠️ Erro de sintaxe Python no resultado ({erro_sintaxe}). "
                              "Tente de novo ou peça de forma mais simples.")
        if editando and len(codigo) < 0.6 * len(conteudo):
            avisos.append("⚠️ O resultado ficou bem menor que o original; o modelo pode ter omitido partes.")
        texto_avisos = ("\n" + "\n".join(avisos)) if avisos else ""

        # --- Envio do arquivo ---
        if editando:
            stem, ext = os.path.splitext(nome_original)
            nome_saida = f"{stem}_ajustado{ext}"
            arquivo = discord.File(io.BytesIO(codigo.encode("utf-8")), filename=nome_saida)
            await prog.atualizar(etapa=len(etapas), percentual=100, forcar=True, final=True,
                                 detalhe=f"📄 Arquivo `{nome_saida}` ajustado com sucesso!")
            await message.reply(
                content=(f"{message.author.mention} arquivo ajustado! 🎉\n"
                         f"🧠 Modelo: `{modelo_usado}` | ⏱️ Tempo total: **{formatar_tempo(prog.tempo_decorrido())}**\n"
                         f"⚠️ Revise as mudanças antes de usar.{texto_avisos}")[:2000],
                file=arquivo,
                mention_author=False,
            )
        else:
            async with lock_arquivo:
                with open(ARQUIVO_SAIDA, "w", encoding="utf-8") as f:
                    f.write(codigo)
                await prog.atualizar(etapa=len(etapas), percentual=100, forcar=True, final=True,
                                     detalhe=f"📄 Arquivo `{ARQUIVO_SAIDA}` criado com sucesso!")
                await message.reply(
                    content=(f"{message.author.mention} seu bot está pronto! 🎉\n"
                             f"🧠 Modelo: `{modelo_usado}` | ⏱️ Tempo total: **{formatar_tempo(prog.tempo_decorrido())}**\n"
                             "⚠️ Revise o código antes de usar e defina `DISCORD_TOKEN` no ambiente."
                             f"{texto_avisos}")[:2000],
                    file=discord.File(ARQUIVO_SAIDA, filename=ARQUIVO_SAIDA),
                    mention_author=False,
                )

    except HordeError as e:
        log.error("Erro: %s", e)
        await prog.erro(str(e))
    except discord.HTTPException as e:
        log.error("Erro do Discord: %s", e)
        await prog.erro(f"Falha ao enviar para o Discord: {e}")
    except Exception as e:  # qualquer outro erro: nunca derruba o bot
        log.exception("Erro inesperado")
        await prog.erro(f"Erro inesperado: {type(e).__name__}: {e}")


# ---------------------------------------------------------------
# 10) CONFIGURAÇÃO DO BOT (intents + commands.Bot)
# ---------------------------------------------------------------
intents = discord.Intents.default()
intents.message_content = True   # necessário para ler o texto das mensagens

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)


@bot.event
async def on_ready():
    """Executa quando o bot conecta ao Discord."""
    log.info("Bot online como %s (ID: %s)", bot.user, bot.user.id)
    log.info("Funcionando apenas no canal #%s", CANAL_PERMITIDO)


@bot.event
async def on_message(message: discord.Message):
    """Trata cada mensagem recebida."""
    # Nunca responde a bots (inclui ele mesmo)
    if message.author.bot:
        return

    # Ignora mensagens fora de servidores (DMs)
    if message.guild is None:
        return

    # Fora do canal permitido: só processa comandos normais (se existirem)
    if getattr(message.channel, "name", "").lower() != CANAL_PERMITIDO:
        await bot.process_commands(message)
        return

    pedido = message.content.strip()
    anexo = message.attachments[0] if message.attachments else None

    # --- Validações ---
    if anexo is not None:
        ext = os.path.splitext(anexo.filename)[1].lower()
        if ext not in EXTENSOES_PERMITIDAS:
            await message.reply(
                f"📎 Não aceito arquivos `{ext or 'sem extensão'}`. "
                f"Formatos aceitos: {', '.join(EXTENSOES_PERMITIDAS)}",
                mention_author=False,
            )
            return
        if anexo.size > MAX_BYTES_ANEXO:
            await message.reply(
                f"📎 Arquivo grande demais ({anexo.size} bytes). Limite: {MAX_BYTES_ANEXO} bytes.",
                mention_author=False,
            )
            return
        if len(pedido) < 5:
            await message.reply(
                "✍️ Escreva na mensagem o que quer **adicionar, remover ou corrigir** no arquivo.",
                mention_author=False,
            )
            return
    elif len(pedido) < 5:
        await message.reply(
            "✍️ Descreva o bot que você quer criar (mínimo de 5 caracteres), "
            "ou anexe um arquivo e diga o que ajustar.",
            mention_author=False,
        )
        return

    # Um pedido por vez por usuário
    if message.author.id in usuarios_ativos:
        await message.reply("⏳ Você já tem um pedido em andamento. Aguarde terminar.",
                            mention_author=False)
        return

    usuarios_ativos.add(message.author.id)
    try:
        await processar(message, pedido, anexo)
    except Exception:
        log.exception("Falha não tratada em processar")
    finally:
        usuarios_ativos.discard(message.author.id)


# ---------------------------------------------------------------
# 11) INICIALIZAÇÃO
# ---------------------------------------------------------------
if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("❌ Variável de ambiente DISCORD_TOKEN não encontrada.")
        print("   Defina-a antes de rodar, por exemplo:")
        print('   export DISCORD_TOKEN="seu_token"')
        sys.exit(1)

    try:
        bot.run(DISCORD_TOKEN)
    except discord.LoginFailure:
        print("❌ Token inválido. Verifique o valor de DISCORD_TOKEN.")
        sys.exit(1)
    except discord.PrivilegedIntentsRequired:
        print("❌ Ative o 'Message Content Intent' no Discord Developer Portal.")
        sys.exit(1)
