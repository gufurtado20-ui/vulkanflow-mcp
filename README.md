# VulkanFlow MCP Server

Servidor MCP (Model Context Protocol) que expõe toda a API REST do VulkanFlow como tools invocáveis por agentes LLM (Claude Code, Claude Desktop, Cursor, etc).

Permite gerenciar agentes, canais, conversas, intenções, webhooks e analytics direto do chat — incluindo testar fluxos com imagem e áudio sem precisar passar pelo WhatsApp.

## Instalação rápida (recomendada — usuário final)

```bash
curl -fsSL https://raw.githubusercontent.com/gufurtado20-ui/vulkanflow-mcp/main/install.sh | bash
```

O script: clona o repo, faz `pip install -r requirements.txt`, e te mostra o JSON pra colar no config do Claude Desktop / Cursor.

## Requisitos

- Python 3.10+
- API token: gerado em https://vulkanflow.com.br/settings (seção "API Tokens"), escopo `FULL`
- `fastmcp` e `httpx` (em `requirements.txt`)

## Configuração

O servidor lê a URL da API e o token via variáveis de ambiente:

| Var | Default | Descrição |
|---|---|---|
| `AGENTFLOW_API_URL` | `https://vulkanflow.com.br` | URL base do backend (prod). Pra dev local: `http://localhost:8002` |
| `AGENTFLOW_API_TOKEN` | _(vazio — obrigatório)_ | Token `afk_*` do workspace. Gerado em **Settings → API Tokens** ou via `POST /api/workspaces/:id/api-tokens`. Pro MCP local usar `FULL`; pra cliente externo prefira `DISPATCH_ONLY` (ver abaixo) |

## Escopo dos tokens (`afk_*`)

Cada token tem um `scope` que limita o que ele pode fazer:

| Scope | Pra que serve | Pode chamar |
|---|---|---|
| `FULL` (default) | Automação interna sua, MCP local, scripts admin | Todos os endpoints da API REST do workspace |
| `DISPATCH_ONLY` | Cliente externo / n8n / Make / webhook que só dispara mensagem | Apenas `POST /api/messages/dispatch` e `GET /api/messages/channels`. Qualquer outra rota retorna `403 TOKEN_SCOPE_FORBIDDEN` |

**Regra de ouro**: pra integrar com sistema de terceiro / cliente final, **sempre** crie token `DISPATCH_ONLY`. Se vazar, o estrago é só "spam até estourar saldo". Com `FULL` o atacante pode deletar agentes, mudar prompts, drenar tudo.

**Como criar via API:**
```bash
curl -X POST https://vulkanflow.com.br/api/workspaces/<WORKSPACE_ID>/api-tokens \
  -H "Authorization: Bearer <JWT_HUMANO>" \
  -H "Content-Type: application/json" \
  -d '{"name":"n8n-broadcast-jessika","scope":"DISPATCH_ONLY"}'
```

Pelo painel: **Settings → API Tokens → Criar token** — o seletor de escopo aparece com "Dispatch-only" pré-marcado.

Independente do escopo, **nenhum** token `afk_*` pode chamar rotas administrativas (`PUT /api/settings/*`, `/api/admin/*`). Isso é só pra admin humano da plataforma com email em `ADMIN_EMAILS`.

## Registro no Claude Code

```bash
claude mcp add agentflow python3 /root/agentflow-prod/mcp/server.py
```

Confirmar:

```bash
claude mcp list
# agentflow: python3 /root/agentflow-prod/mcp/server.py - ✓ Connected
```

As tools aparecem como `mcp__agentflow__<nome>` na próxima sessão.

## Descoberta

Duas tools `meta` permitem explorar o que está disponível sem precisar decorar nomes:

```python
# Listar todas as tools com tag "debug"
await agentflow_search(query="", tags=["debug"])

# Buscar tools que falam sobre imagem
await agentflow_search(query="image")

# Ver parâmetros detalhados
await agentflow_get_schema(tools=["send_image_to_agent", "replay_last_turn"])
```

## Catálogo de tools (57 no total)

### `agents` — CRUD e configuração
| Tool | O que faz |
|---|---|
| `list_agents(status?, template?, page?, limit?)` | Lista agentes com filtros |
| `get_agent(agent_id)` | Detalhes completos (intents, webhooks, canais) |
| `create_agent(name, template, job_*, system_prompt?, ...)` | Cria agente novo |
| `update_agent(agent_id, updates)` | Atualiza campos arbitrários |
| `update_agent_prompt(agent_id, system_prompt)` | Shortcut: só o system prompt |
| `update_agent_training(agent_id, training_context)` | Shortcut: só a base de conhecimento |
| `delete_agent(agent_id)` | Remove agente (cascata) |
| `activate_agent(agent_id)` / `pause_agent(agent_id)` | Toggle status |
| `clone_agent(agent_id)` | Clona com intents e webhooks |
| `list_prompt_versions(agent_id)` | Histórico de versões do prompt |
| `create_prompt_version(agent_id, system_prompt, set_active?)` | Salva nova versão |

### `channels` — canais de comunicação
| Tool | O que faz |
|---|---|
| `list_channels()` | Lista canais (config com secrets redacted) |
| `create_channel(type_, provider, identifier, config, ...)` | Cria canal (WhatsApp/IG/Widget) |
| `update_channel(channel_id, updates)` | Atualiza campos |
| `delete_channel(channel_id)` | Remove canal |
| `set_audio_transcribe(channel_id, enabled)` | Toggle transcrição Groq Whisper |
| `set_image_vision(channel_id, enabled)` | Toggle Claude vision em imagens |

### `chat` — conversas e operação
| Tool | O que faz |
|---|---|
| `list_conversations(agent_id?, status?, limit?)` | Lista conversas |
| `list_messages(conversation_id)` | Mensagens de uma conversa |
| `send_message_to_agent(agent_id, message, conversation_id?)` | **Testa o agente com texto** |
| `send_image_to_agent(agent_id, image_path, caption?, conversation_id?)` | **Testa vision** (lê imagem local, envia base64) |
| `send_audio_to_agent(agent_id, audio_path, conversation_id?)` | **Testa transcrição** (envia ogg/mp3) |
| `create_conversation(agent_id)` | Cria conversa vazia |
| `delete_conversation(conversation_id)` | Deleta conversa e mensagens |
| `clear_conversation_messages(conversation_id)` | Mantém a conversa, limpa mensagens |
| `human_reply(conversation_id, message)` | Envia como operador humano |
| `reactivate_conversation(conversation_id)` | Reabre conversa fechada |
| `assume_conversation(conversation_id)` | Marca como controle humano |

### `intents` — gatilhos e webhooks
| Tool | O que faz |
|---|---|
| `list_intents(agent_id)` | Lista intenções do agente |
| `create_intent(agent_id, name, keywords?, instructions?, trigger_on_types?, ...)` | Cria intent (por keyword, tipo de mensagem ou tag `[TAG]`) |
| `update_intent(intent_id, updates)` | Atualiza campos |
| `delete_intent(intent_id)` | Remove intent |
| `test_intent(agent_id, message)` | Simula qual intent dispararia |
| `list_intent_logs(intent_id, limit?)` | Histórico de disparos |

### `webhooks`
| Tool | O que faz |
|---|---|
| `list_webhooks(agent_id)` | Lista webhooks do agente |
| `create_webhook(agent_id, name, url, method?, headers?, intent_id?, ...)` | Cria webhook |
| `update_webhook(webhook_id, updates)` | Atualiza |
| `delete_webhook(webhook_id)` | Remove |
| `test_webhook(webhook_id, payload?)` | Dispara com payload de teste |

### `messages` — disparo externo (Claude + Z-API)
| Tool | O que faz |
|---|---|
| `list_dispatch_channels()` | Lista os canais Z-API ACTIVE do workspace (id, label, identifier, agentId, agentName) — pra escolher qual usar no `dispatch_message`. |
| `dispatch_message(phone, context, vars?, type_?, media_url?, file_name?, channel_id?, randomize?)` | Gera mensagem única via Claude haiku-4-5 e dispara via Z-API. 1 crédito flat por chamada. Pensado pra n8n e automações externas (cliente itera com delay próprio). Sobre escolha de canal Z-API: ver subseção abaixo. |

**Como o canal Z-API é escolhido:**

| Cenário | Comportamento |
|---|---|
| `channel_id` informado | Usa esse canal (precisa ser ACTIVE e pertencer ao workspace) |
| 0 canais ACTIVE | `NO_ZAPI_CHANNEL` (404) |
| 1 canal ACTIVE | Usa ele |
| 2+ canais ACTIVE, `randomize=false` | `MULTIPLE_CHANNELS_AMBIGUOUS` (400) — resposta inclui `detail.availableChannels` com os IDs/labels disponíveis |
| 2+ canais ACTIVE, `randomize=true` | Sorteia aleatoriamente entre os ACTIVE — distribui carga, reduz risco de ban Z-API |

### `analytics`
| Tool | O que faz |
|---|---|
| `get_dashboard()` | Métricas globais |
| `get_agent_analytics(agent_id, days?)` | Uso por agente (tokens, mensagens, cache hits) |
| `get_agent_cost(agent_id, days?)` | Custo Claude estimado |
| `get_agent_conversations(agent_id, days?)` | Volume e duração de conversas |

### `claude` — testes diretos
| Tool | O que faz |
|---|---|
| `test_prompt(system_prompt, message, model?, temperature?, max_tokens?)` | **Testa prompt sem criar agente/conversa** |
| `list_claude_models()` | Modelos disponíveis (ID, context window, vision) |

### `settings`
| Tool | O que faz |
|---|---|
| `get_settings()` | Config global da plataforma |
| `update_api_key(api_key)` | Atualiza chave Anthropic |
| `update_default_model(model)` | Altera modelo padrão |
| `update_n8n_config(base_url?, webhook_secret?)` | Config n8n |

### `debug` — power tools
| Tool | O que faz |
|---|---|
| `inspect_conversation(conversation_id)` | Visão combinada: mensagens + notas de intent |
| `replay_last_turn(conversation_id)` | Apaga última resposta do assistant e reenvia a última mensagem do user (ideal pra testar prompt novo) |
| `find_agent_by_name(name_fragment)` | Busca agente por nome parcial |

### `meta` — descoberta
| Tool | O que faz |
|---|---|
| `agentflow_search(query?, tags?)` | Lista tools relevantes |
| `agentflow_get_schema(tools)` | Schema detalhado por tool |

## Exemplos práticos

**Iterar em um prompt novo:**
```python
# 1. Testa sem persistir
r = await test_prompt(
  system_prompt="Você é o João, suporte de ativação da Bee...",
  message="meu ID é 12345, sou de Santos"
)
print(r["content"])

# 2. Se gostou, salva como versão ativa do agente
joao = (await find_agent_by_name("João"))[0]
await create_prompt_version(
  agent_id=joao["id"],
  system_prompt="Você é o João, suporte de ativação da Bee...",
  set_active=True
)
```

**Testar uma imagem de print de entrega:**
```python
joao = (await find_agent_by_name("João"))[0]
resposta = await send_image_to_agent(
  agent_id=joao["id"],
  image_path="/root/prints/entrega_finalizada.jpg",
  caption="essa entrega foi concluída?"
)
print(resposta["message"]["content"])
```

**Replay de turno após ajustar o prompt:**
```python
# Supondo uma conversa que já existe
conv_id = "cmod57yt00001kr89obrjttjo"

# Ajusta o prompt
await update_agent_prompt(agent_id=joao["id"], system_prompt="<novo prompt>")

# Reenvia a última mensagem do usuário com o novo prompt ativo
await replay_last_turn(conv_id)
```

**Disparo personalizado em massa (cliente itera 1 por 1):**
```python
# 1. Descobre os canais Z-API ATIVOS do workspace
channels = (await list_dispatch_channels())["data"]
# → [{id, label, identifier, agentId, agentName}, ...]

# 2. Decide: 1 canal fixo OU distribuir entre todos (anti-ban)
target_channel = channels[0]["id"]   # opção A: um canal fixo
# (opção B: usa randomize=True abaixo e omite channel_id)

recipients = [
  {"phone": "5511999111111", "vars": {"nome": "Renata", "produto": "Comunidade Selva Reset"}},
  {"phone": "5511999222222", "vars": {"nome": "Mari", "produto": "Comunidade Selva Reset"}},
]

base_context = (
  "Lembrar {{nome}} que o trial de 7 dias da {{produto}} expira hoje à noite. "
  "Tom acolhedor, sem soar comercial, breve. Convidar a continuar."
)

for r in recipients:
    out = await dispatch_message(
        phone=r["phone"],
        context=base_context,
        vars=r["vars"],
        type_="TEXT",
        channel_id=target_channel,   # opção A
        # randomize=True,            # opção B: sorteia canal a cada disparo
    )
    print(out["generatedText"], "→", out["messageId"], "saldo:", out["balanceAfter"])
    # Em produção, n8n controla o delay entre disparos.
```

Cada chamada cobra **1 crédito** do workspace cujo token `afk_*` autenticou a requisição. Erros possíveis: `INSUFFICIENT_CREDITS` (sem saldo), `NO_ZAPI_CHANNEL` (workspace sem canal Z-API ACTIVE), `MULTIPLE_CHANNELS_AMBIGUOUS` (2+ canais ATIVOS sem `channel_id` nem `randomize`), `LLM_GENERATION_FAILED`, `ZAPI_SEND_FAILED`. Erros de LLM/Z-API **não cobram** crédito.

**Debug de intent que não dispara:**
```python
# Quais intents disparariam pra essa mensagem?
await test_intent(agent_id=joao["id"], message="quero alterar meu pix")

# Histórico de disparos reais
intents = await list_intents(agent_id=joao["id"])
for i in intents:
  logs = await list_intent_logs(intent_id=i["id"], limit=10)
  print(i["name"], [l["triggered"] for l in logs])
```

## Arquitetura

```
Claude Code / Desktop / Cursor
         │
         │ stdio (JSON-RPC)
         ▼
  server.py (FastMCP)
         │
         │ HTTP (httpx)
         ▼
 AgentFlow backend (:8000)
         │
         ├─→ Postgres (agentes, conversas, msgs)
         ├─→ Redis (queue, dedup)
         ├─→ Claude API (Anthropic)
         ├─→ Groq API (transcription)
         └─→ uploads/images (vision)
```

Cada tool é um wrapper fino sobre um endpoint HTTP. O servidor MCP não mantém estado próprio — toda verdade vive no Postgres.

## Error handling

Toda chamada HTTP que retorna 4xx/5xx propaga como `RuntimeError("AgentFlow API {status} on {method} {path}: {body}")`. O cliente MCP (Claude Code) mostra essa mensagem direto.

## Adicionar uma tool nova

1. Abra `server.py`
2. Adicione a função decorada com `@_tool(tags=["..."])`
3. Docstring de 1 linha vira a descrição no search
4. Reinicie o Claude Code (ou `claude mcp restart agentflow`)

Exemplo:

```python
@_tool(tags=["agents"])
async def get_agent_channels(agent_id: str) -> list[dict]:
    """List all channels routing to a given agent."""
    return await _req("GET", f"/api/agents/{agent_id}/channels")
```

## Troubleshooting

**`✓ Connected` mas tools não aparecem**
Reinicie o Claude Code. O MCP é carregado uma vez no startup.

**`AgentFlow API 401` em todas as chamadas**
Auth dev mode está desligado. Verifique `backend/src/server.ts` — deve ter `addHook('onRequest')` injetando userId.

**`AgentFlow API 400` ao enviar DELETE**
Bug antigo do header `Content-Type: application/json` em DELETE sem body. Já corrigido no `frontend/src/lib/api.ts` — se aparecer via outro cliente, não envie `Content-Type` em requests sem body.

**Timeout em `send_image_to_agent`**
Imagem pesada + rede lenta. Timeout padrão é 60s. Pra imagens >5MB, redimensione antes.

## Versão

- **v2** (atual) — 55 tools, tags, search, schema, media support
- **v1** (`server.py.v1.bak`) — 22 tools básicas, sem discovery

## Licença

Interno — AgentFlow.
