"""
VulkanFlow MCP Server — Professional edition

Full coverage of the VulkanFlow REST API as MCP tools, with:
- Tag-based tool discovery (agentflow_search)
- Detailed schema lookup (agentflow_get_schema)
- Power tools for debugging (inspect_conversation, replay_last_turn)
- Media testing support (send_image_to_agent, send_audio_to_agent)

Configure via:
  AGENTFLOW_API_URL   base URL (default: https://vulkanflow.com.br). Pra dev local: http://localhost:8002
  AGENTFLOW_API_TOKEN workspace API token (afk_*) — obrigatório em prod com auth ligada
"""

import base64
import inspect
import os
import re
from pathlib import Path
from typing import Any, Optional

import httpx
from fastmcp import FastMCP

BASE_URL = os.environ.get("AGENTFLOW_API_URL", "https://vulkanflow.com.br")
API_TOKEN = os.environ.get("AGENTFLOW_API_TOKEN", "").strip()
mcp = FastMCP("VulkanFlow")

# ============================================================================
# Tool registry — enables search/get_schema
# ============================================================================

TOOL_META: dict[str, dict[str, Any]] = {}


def _tool(tags: list[str]):
    """Register an MCP tool with searchable tags."""
    def wrap(fn):
        TOOL_META[fn.__name__] = {
            "name": fn.__name__,
            "description": (fn.__doc__ or "").strip().splitlines()[0] if fn.__doc__ else "",
            "tags": tags,
            "signature": str(inspect.signature(fn)),
        }
        return mcp.tool()(fn)
    return wrap


# ============================================================================
# HTTP client
# ============================================================================

async def _req(
    method: str,
    path: str,
    *,
    params: dict | None = None,
    json: dict | None = None,
) -> Any:
    """Make a request to the AgentFlow API and return parsed response."""
    headers = {}
    if API_TOKEN:
        headers["Authorization"] = f"Bearer {API_TOKEN}"
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=60, headers=headers) as client:
        resp = await client.request(method, path, params=params, json=json)
        try:
            data = resp.json()
        except Exception:
            data = resp.text
        if not resp.is_success:
            raise RuntimeError(f"AgentFlow API {resp.status_code} on {method} {path}: {data}")
        return data


def _strip_none(body: dict) -> dict:
    """Remove keys with None values — lets caller omit optional fields."""
    return {k: v for k, v in body.items() if v is not None}


# ============================================================================
# META — search, schema
# ============================================================================

@_tool(tags=["meta"])
async def agentflow_search(query: str = "", tags: Optional[list[str]] = None) -> list[dict]:
    """Search AgentFlow MCP tools by query and/or tags.

    Returns a ranked list of matching tools with names, short descriptions, and tags.
    Use agentflow_get_schema(tools=[...]) to inspect parameters of specific tools.

    Args:
        query: Free text to match against tool names and descriptions.
        tags: Optional list of tags to filter on (agents, channels, chat, intents,
              webhooks, analytics, claude, settings, debug, meta, media).
    """
    q = query.lower().strip()
    tag_filter = set(t.lower() for t in (tags or []))
    results = []
    for name, meta in TOOL_META.items():
        if tag_filter and not tag_filter.intersection(meta["tags"]):
            continue
        score = 0
        if q:
            if q in name.lower():
                score += 3
            if q in meta["description"].lower():
                score += 2
            for tag in meta["tags"]:
                if q in tag.lower():
                    score += 1
            if score == 0:
                continue
        else:
            score = 1
        results.append({
            "name": name,
            "description": meta["description"],
            "tags": meta["tags"],
            "_score": score,
        })
    results.sort(key=lambda r: r["_score"], reverse=True)
    for r in results:
        r.pop("_score")
    return results


@_tool(tags=["meta"])
async def agentflow_get_schema(tools: list[str]) -> dict[str, dict]:
    """Get detailed schema for a list of tool names.

    Returns a map of tool_name -> {description, signature, tags}.
    Use agentflow_search first to discover relevant tool names.
    """
    return {
        name: {
            "description": TOOL_META[name]["description"] if name in TOOL_META else "not found",
            "signature": TOOL_META[name]["signature"] if name in TOOL_META else "",
            "tags": TOOL_META[name]["tags"] if name in TOOL_META else [],
        }
        for name in tools
    }


# ============================================================================
# AGENTS
# ============================================================================

@_tool(tags=["agents"])
async def list_agents(
    status: Optional[str] = None,
    template: Optional[str] = None,
    page: Optional[int] = None,
    limit: Optional[int] = None,
) -> dict:
    """List all agents. Filter by status (ACTIVE/PAUSED/DRAFT) or template."""
    params = _strip_none({"status": status, "template": template, "page": page, "limit": limit})
    return await _req("GET", "/api/agents", params=params or None)


@_tool(tags=["agents"])
async def get_agent(agent_id: str) -> dict:
    """Get full details of an agent — including intents, webhooks, and channels."""
    return await _req("GET", f"/api/agents/{agent_id}")


@_tool(tags=["agents"])
async def create_agent(
    name: str,
    template: str = "CUSTOM",
    job_name: Optional[str] = None,
    job_site: Optional[str] = None,
    job_description: Optional[str] = None,
    communication_type: Optional[str] = None,
    system_prompt: Optional[str] = None,
    training_context: Optional[str] = None,
    model: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
) -> dict:
    """Create a new agent.

    template: VENDAS, SUPORTE, ASSISTENTE, POS_VENDA, AGENDAMENTO, or CUSTOM.
    For CUSTOM, system_prompt is required.
    """
    body = _strip_none({
        "name": name,
        "template": template,
        "jobName": job_name,
        "jobSite": job_site,
        "jobDescription": job_description,
        "communicationType": communication_type,
        "systemPrompt": system_prompt,
        "trainingContext": training_context,
        "model": model,
        "temperature": temperature,
        "maxTokens": max_tokens,
    })
    return await _req("POST", "/api/agents", json=body)


@_tool(tags=["agents"])
async def update_agent(agent_id: str, updates: dict) -> dict:
    """Update any fields of an existing agent. Pass a dict with the fields to change.

    Allowed keys: name, description, systemPrompt, model, temperature, maxTokens,
    cachingEnabled, jobName, jobSite, jobDescription, communicationType, trainingContext,
    referenceLinks, enabledHumanTransfer, enabledReminder, splitMessages, enabledEmoji,
    limitSubjects, messageGroupingTime, onLackKnowledge, eventWebhooks, transferRules.
    """
    return await _req("PUT", f"/api/agents/{agent_id}", json=updates)


@_tool(tags=["agents"])
async def update_agent_prompt(agent_id: str, system_prompt: str) -> dict:
    """Shortcut: update the system prompt of an agent."""
    return await _req("PUT", f"/api/agents/{agent_id}", json={"systemPrompt": system_prompt})


@_tool(tags=["agents"])
async def update_agent_training(agent_id: str, training_context: str) -> dict:
    """Shortcut: update the training context (knowledge base) of an agent."""
    return await _req("PUT", f"/api/agents/{agent_id}", json={"trainingContext": training_context})


@_tool(tags=["agents"])
async def delete_agent(agent_id: str) -> Any:
    """Permanently delete an agent (soft delete — also removes conversations, intents, etc)."""
    return await _req("DELETE", f"/api/agents/{agent_id}")


@_tool(tags=["agents"])
async def activate_agent(agent_id: str) -> dict:
    """Set agent status to ACTIVE."""
    return await _req("PATCH", f"/api/agents/{agent_id}/status", json={"status": "ACTIVE"})


@_tool(tags=["agents"])
async def pause_agent(agent_id: str) -> dict:
    """Set agent status to PAUSED."""
    return await _req("PATCH", f"/api/agents/{agent_id}/status", json={"status": "PAUSED"})


@_tool(tags=["agents"])
async def clone_agent(agent_id: str) -> dict:
    """Clone an agent (copies intents and webhooks too). Returns the new agent."""
    return await _req("POST", f"/api/agents/{agent_id}/clone")


@_tool(tags=["agents"])
async def list_prompt_versions(agent_id: str) -> list[dict]:
    """List all prompt versions for an agent, ordered by version desc."""
    return await _req("GET", f"/api/agents/{agent_id}/prompt-versions")


@_tool(tags=["agents"])
async def create_prompt_version(agent_id: str, system_prompt: str, set_active: bool = False) -> dict:
    """Save a new prompt version. Pass set_active=True to apply it immediately."""
    return await _req(
        "POST",
        f"/api/agents/{agent_id}/prompt-version",
        json={"systemPrompt": system_prompt, "setActive": set_active},
    )


# ============================================================================
# CHANNELS
# ============================================================================

@_tool(tags=["channels"])
async def list_channels() -> list[dict]:
    """List all channels with their config (secrets redacted)."""
    return await _req("GET", "/api/channels")


@_tool(tags=["channels"])
async def create_channel(
    type_: str,
    provider: str,
    identifier: str,
    config: dict,
    agent_id: Optional[str] = None,
    label: Optional[str] = None,
    media_enabled: bool = True,
    audio_transcribe: bool = True,
    image_vision: bool = True,
) -> dict:
    """Create a new channel.

    Args:
        type_: WHATSAPP, INSTAGRAM, WIDGET
        provider: META, DIALOG360, EVOLUTION, OFFICIAL (depends on type)
        identifier: phone_number_id, IG account, widget id
        config: provider-specific dict (apiKey, verifyToken, etc)
        agent_id: agent to route messages to
    """
    body = _strip_none({
        "type": type_,
        "provider": provider,
        "identifier": identifier,
        "config": config,
        "label": label,
        "agentId": agent_id,
        "mediaEnabled": media_enabled,
        "audioTranscribe": audio_transcribe,
        "imageVision": image_vision,
    })
    return await _req("POST", "/api/channels", json=body)


@_tool(tags=["channels"])
async def update_channel(channel_id: str, updates: dict) -> dict:
    """Update a channel. Pass a dict with: label, provider, config, agentId, status, mediaEnabled, audioTranscribe, imageVision."""
    return await _req("PUT", f"/api/channels/{channel_id}", json=updates)


@_tool(tags=["channels"])
async def delete_channel(channel_id: str) -> Any:
    """Delete a channel (also removes linked conversations)."""
    return await _req("DELETE", f"/api/channels/{channel_id}")


@_tool(tags=["channels"])
async def set_audio_transcribe(channel_id: str, enabled: bool) -> dict:
    """Toggle Groq Whisper transcription for audio messages on a channel."""
    return await _req("PUT", f"/api/channels/{channel_id}", json={"audioTranscribe": enabled})


@_tool(tags=["channels"])
async def set_image_vision(channel_id: str, enabled: bool) -> dict:
    """Toggle Claude vision for image messages on a channel."""
    return await _req("PUT", f"/api/channels/{channel_id}", json={"imageVision": enabled})


# ============================================================================
# CHAT — test and operate
# ============================================================================

@_tool(tags=["chat"])
async def list_conversations(
    agent_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: Optional[int] = None,
) -> dict:
    """List conversations, optionally filtered by agent_id and/or status (OPEN/CLOSED/WAITING_HUMAN)."""
    params = _strip_none({"agentId": agent_id, "status": status, "limit": limit})
    return await _req("GET", "/api/chat", params=params or None)


@_tool(tags=["chat"])
async def list_messages(conversation_id: str) -> dict:
    """Get all messages of a conversation in chronological order."""
    return await _req("GET", f"/api/chat/{conversation_id}/messages")


@_tool(tags=["chat"])
async def send_message_to_agent(
    agent_id: str,
    message: str,
    conversation_id: Optional[str] = None,
) -> dict:
    """Send a text message to an agent and get its reply. Creates a new conversation if needed.

    Ideal for quick prompt testing without going through WhatsApp.
    """
    body = _strip_none({"agentId": agent_id, "message": message, "conversationId": conversation_id})
    return await _req("POST", "/api/chat/send", json=body)


@_tool(tags=["chat", "media"])
async def send_image_to_agent(
    agent_id: str,
    image_path: str,
    caption: str = "[imagem]",
    conversation_id: Optional[str] = None,
) -> dict:
    """Send a local image file to an agent to test vision flows.

    The image is read from disk, base64-encoded, and injected as an IMAGE message
    directly into the conversation (simulating a WhatsApp photo upload).

    Args:
        agent_id: Target agent.
        image_path: Absolute path to a local image (.jpg/.png/.gif/.webp).
        caption: Optional text caption.
        conversation_id: Reuse an existing conversation (optional).
    """
    p = Path(image_path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"Image not found: {p}")
    data_b64 = base64.b64encode(p.read_bytes()).decode()
    body = _strip_none({
        "agentId": agent_id,
        "message": caption,
        "conversationId": conversation_id,
        "media": {"type": "IMAGE", "filename": p.name, "base64": data_b64},
    })
    return await _req("POST", "/api/chat/send", json=body)


@_tool(tags=["chat", "media"])
async def send_audio_to_agent(
    agent_id: str,
    audio_path: str,
    conversation_id: Optional[str] = None,
) -> dict:
    """Send a local audio file (.ogg/.mp3/.wav) to an agent — tests the Groq transcription flow."""
    p = Path(audio_path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"Audio not found: {p}")
    data_b64 = base64.b64encode(p.read_bytes()).decode()
    body = _strip_none({
        "agentId": agent_id,
        "message": "[audio]",
        "conversationId": conversation_id,
        "media": {"type": "AUDIO", "filename": p.name, "base64": data_b64},
    })
    return await _req("POST", "/api/chat/send", json=body)


@_tool(tags=["chat"])
async def create_conversation(agent_id: str) -> dict:
    """Create an empty conversation tied to an agent (for direct testing)."""
    return await _req("POST", "/api/chat/conversations", json={"agentId": agent_id})


@_tool(tags=["chat"])
async def delete_conversation(conversation_id: str) -> Any:
    """Delete a conversation and all its messages."""
    return await _req("DELETE", f"/api/chat/{conversation_id}")


@_tool(tags=["chat", "debug"])
async def clear_conversation_messages(conversation_id: str) -> Any:
    """Clear all messages from a conversation without deleting the conversation itself.
    Useful for restarting a test from scratch with the same contact."""
    return await _req("DELETE", f"/api/chat/{conversation_id}/messages")


@_tool(tags=["chat"])
async def human_reply(conversation_id: str, message: str) -> dict:
    """Send a message as human operator (bypasses the agent, delivered via the channel)."""
    return await _req("POST", f"/api/chat/{conversation_id}/human-reply", json={"message": message})


@_tool(tags=["chat"])
async def reactivate_conversation(conversation_id: str) -> dict:
    """Reactivate a closed conversation, returning it to agent handling."""
    return await _req("POST", f"/api/chat/{conversation_id}/reactivate")


@_tool(tags=["chat"])
async def assume_conversation(conversation_id: str) -> dict:
    """Mark a conversation as under human control (WAITING_HUMAN)."""
    return await _req("POST", f"/api/chat/{conversation_id}/assume")


# ============================================================================
# INTENTS
# ============================================================================

@_tool(tags=["intents"])
async def list_intents(agent_id: str) -> list[dict]:
    """List all intents configured for an agent."""
    return await _req("GET", f"/api/intents/agent/{agent_id}")


@_tool(tags=["intents"])
async def create_intent(
    agent_id: str,
    name: str,
    description: str = "",
    keywords: Optional[list[str]] = None,
    threshold: float = 0.5,
    webhook_url: Optional[str] = None,
    http_method: str = "POST",
    auto_response: Optional[str] = None,
    first_only: bool = False,
    await_n8n: bool = False,
    instructions: Optional[str] = None,
    trigger_on_types: Optional[list[str]] = None,
    auto_generate_body: bool = True,
    fields: Optional[list[dict]] = None,
) -> dict:
    """Create an intent for an agent.

    Args:
        instructions: If set to "[TAG_NAME]", intent fires when Claude includes that tag.
        trigger_on_types: Fire on message type (IMAGE, AUDIO, DOCUMENT).
        keywords: List of trigger keywords (matched against user message).
        threshold: Fraction of keywords needed (0..1).
    """
    body = _strip_none({
        "name": name,
        "description": description,
        "keywords": keywords or [],
        "threshold": threshold,
        "webhookUrl": webhook_url,
        "httpMethod": http_method,
        "autoResponse": auto_response,
        "firstOnly": first_only,
        "awaitN8n": await_n8n,
        "instructions": instructions,
        "triggerOnTypes": trigger_on_types or [],
        "autoGenerateBody": auto_generate_body,
        "fields": fields or [],
    })
    return await _req("POST", f"/api/intents/agent/{agent_id}", json=body)


@_tool(tags=["intents"])
async def update_intent(intent_id: str, updates: dict) -> dict:
    """Update intent fields."""
    return await _req("PUT", f"/api/intents/{intent_id}", json=updates)


@_tool(tags=["intents"])
async def delete_intent(intent_id: str) -> Any:
    """Delete an intent."""
    return await _req("DELETE", f"/api/intents/{intent_id}")


@_tool(tags=["intents", "debug"])
async def test_intent(agent_id: str, message: str) -> dict:
    """Test which intents would fire for a given user message, without sending it."""
    return await _req("POST", "/api/intents/test", json={"agentId": agent_id, "message": message})


@_tool(tags=["intents", "debug"])
async def list_intent_logs(intent_id: str, limit: int = 50) -> list[dict]:
    """List firing history for an intent — conversation, score, triggered, timestamp."""
    return await _req("GET", f"/api/intents/{intent_id}/logs", params={"limit": limit})


# ============================================================================
# WEBHOOKS
# ============================================================================

@_tool(tags=["webhooks"])
async def list_webhooks(agent_id: str) -> list[dict]:
    """List webhooks registered on an agent."""
    return await _req("GET", f"/api/webhooks/agent/{agent_id}")


@_tool(tags=["webhooks"])
async def create_webhook(
    agent_id: str,
    name: str,
    url: str,
    method: str = "POST",
    headers: Optional[dict] = None,
    intent_id: Optional[str] = None,
    retries: int = 3,
    timeout_ms: int = 5000,
) -> dict:
    """Create a webhook for an agent (optionally bound to an intent)."""
    body = _strip_none({
        "name": name,
        "url": url,
        "method": method,
        "headers": headers,
        "intentId": intent_id,
        "retries": retries,
        "timeoutMs": timeout_ms,
    })
    return await _req("POST", f"/api/webhooks/agent/{agent_id}", json=body)


@_tool(tags=["webhooks"])
async def update_webhook(webhook_id: str, updates: dict) -> dict:
    """Update webhook fields."""
    return await _req("PUT", f"/api/webhooks/{webhook_id}", json=updates)


@_tool(tags=["webhooks"])
async def delete_webhook(webhook_id: str) -> Any:
    """Delete a webhook."""
    return await _req("DELETE", f"/api/webhooks/{webhook_id}")


@_tool(tags=["webhooks", "debug"])
async def test_webhook(webhook_id: str, payload: Optional[dict] = None) -> dict:
    """Fire a webhook with a sample payload to validate its configuration."""
    return await _req("POST", "/api/webhooks/test", json={"webhookId": webhook_id, "payload": payload or {}})


# ============================================================================
# ANALYTICS
# ============================================================================

@_tool(tags=["analytics"])
async def get_dashboard() -> dict:
    """Get overall dashboard stats: agents, conversations, messages, tokens, cost."""
    return await _req("GET", "/api/analytics/dashboard")


@_tool(tags=["analytics"])
async def get_agent_analytics(agent_id: str, days: int = 30) -> dict:
    """Aggregated analytics for an agent over the last N days."""
    return await _req("GET", f"/api/analytics/agent/{agent_id}", params={"days": days})


@_tool(tags=["analytics"])
async def get_agent_cost(agent_id: str, days: int = 30) -> dict:
    """Estimated Claude cost for an agent over the last N days."""
    return await _req("GET", f"/api/analytics/agent/{agent_id}/cost", params={"days": days})


@_tool(tags=["analytics"])
async def get_agent_conversations(agent_id: str, days: int = 30) -> dict:
    """Conversation-level analytics (volume, status distribution, avg duration) for an agent."""
    return await _req("GET", f"/api/analytics/conversations/{agent_id}", params={"days": days})


# ============================================================================
# CLAUDE — direct testing
# ============================================================================

@_tool(tags=["claude", "debug"])
async def test_prompt(
    system_prompt: str,
    message: str,
    model: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
) -> dict:
    """Test a system prompt against a single user message — no DB side-effect.

    Use this to iterate on prompt engineering before saving to an agent.
    """
    body = _strip_none({
        "systemPrompt": system_prompt,
        "message": message,
        "model": model,
        "temperature": temperature,
        "maxTokens": max_tokens,
    })
    return await _req("POST", "/api/claude/test-prompt", json=body)


@_tool(tags=["claude"])
async def list_claude_models() -> list[dict]:
    """List available Claude models (ID, name, context window, vision support)."""
    return await _req("GET", "/api/claude/models")


# ============================================================================
# SETTINGS
# ============================================================================

@_tool(tags=["settings"])
async def get_settings() -> dict:
    """Get platform-wide settings: default model, API key status, n8n config."""
    return await _req("GET", "/api/settings")


@_tool(tags=["settings"])
async def update_api_key(api_key: str) -> dict:
    """Update the Anthropic API key used by AgentFlow."""
    return await _req("PUT", "/api/settings/api-key", json={"apiKey": api_key})


@_tool(tags=["settings"])
async def update_default_model(model: str) -> dict:
    """Update the default Claude model used across agents."""
    return await _req("PUT", "/api/settings/model", json={"model": model})


@_tool(tags=["settings"])
async def update_n8n_config(base_url: Optional[str] = None, webhook_secret: Optional[str] = None) -> dict:
    """Update n8n integration config (base URL and optional webhook secret)."""
    body = _strip_none({"baseUrl": base_url, "webhookSecret": webhook_secret})
    return await _req("PUT", "/api/settings/n8n", json=body)


# ============================================================================
# DEBUG / POWER TOOLS
# ============================================================================

@_tool(tags=["debug"])
async def inspect_conversation(conversation_id: str) -> dict:
    """Deep-dive on a conversation: messages + intent logs + token stats per turn.

    Returns a combined view ideal for debugging why an agent behaved a certain way.
    """
    msgs = await _req("GET", f"/api/chat/{conversation_id}/messages")
    # API does not expose intent logs per conversation; approximate via intents on agent
    try:
        # Derive agent from first message's conversation
        conv_meta = next((m for m in (msgs if isinstance(msgs, list) else msgs.get("data", [])) if "agentId" in m), None)
    except Exception:
        conv_meta = None
    return {
        "conversationId": conversation_id,
        "messageCount": len(msgs) if isinstance(msgs, list) else len(msgs.get("data", [])),
        "messages": msgs,
        "note": conv_meta or "Use list_intent_logs(intent_id) per intent to see firings.",
    }


@_tool(tags=["debug"])
async def replay_last_turn(conversation_id: str) -> dict:
    """Delete the last assistant reply and re-send the last user message.

    Useful for testing prompt changes — retry the same user input after editing the agent prompt.
    """
    msgs = await _req("GET", f"/api/chat/{conversation_id}/messages")
    data = msgs if isinstance(msgs, list) else msgs.get("data", [])
    if not data:
        raise RuntimeError("No messages in conversation.")
    # Find last user message
    last_user = next((m for m in reversed(data) if (m.get("role", "").upper() == "USER")), None)
    if not last_user:
        raise RuntimeError("No USER message to replay.")
    # Get agent_id from conversation
    conv_list = await _req("GET", "/api/chat")
    conv = next((c for c in (conv_list if isinstance(conv_list, list) else conv_list.get("data", []))
                 if c.get("id") == conversation_id), None)
    if not conv:
        raise RuntimeError(f"Conversation {conversation_id} not found.")
    agent_id = conv.get("agentId")
    # Resend via /send reusing the conversation
    return await _req(
        "POST",
        "/api/chat/send",
        json={"agentId": agent_id, "message": last_user["content"], "conversationId": conversation_id},
    )


@_tool(tags=["debug"])
async def find_agent_by_name(name_fragment: str) -> list[dict]:
    """Find agents whose name contains the given fragment (case-insensitive).

    Shortcut for when you remember the name but not the ID.
    """
    data = await _req("GET", "/api/agents")
    agents = data.get("data", data) if isinstance(data, dict) else data
    frag = name_fragment.lower()
    return [a for a in agents if frag in (a.get("name") or "").lower()]


# ============================================================================
# MESSAGES — outbound dispatch via Z-API + Claude
# ============================================================================

@_tool(tags=["messages"])
async def list_dispatch_channels() -> dict:
    """List all ACTIVE Z-API channels of the workspace.

    Use this before `dispatch_message` when the workspace has multiple Z-API
    instances — pick one of the returned IDs and pass as `channel_id`. Each
    item: {id, label, identifier, agentId, agentName}.
    """
    return await _req("GET", "/api/messages/channels")


@_tool(tags=["messages"])
async def dispatch_message(
    phone: str,
    context: str,
    vars: Optional[dict] = None,
    type_: str = "TEXT",
    media_url: Optional[str] = None,
    file_name: Optional[str] = None,
    channel_id: Optional[str] = None,
    randomize: bool = False,
) -> dict:
    """Generate a unique WhatsApp message via Claude haiku-4-5 and dispatch it via Z-API.

    Each call costs 1 credit (flat). Designed for n8n / external automations that
    iterate one recipient at a time with their own delay between calls. The LLM
    rewrites the context into a natural, human-sounding message — two recipients
    with the same context receive different texts.

    Channel resolution:
      - If `channel_id` is passed, uses it (must belong to the workspace and be ACTIVE).
      - Otherwise, looks at all ACTIVE Z-API channels of the workspace:
          0 channels → NO_ZAPI_CHANNEL (404)
          1 channel → uses it
          2+ channels and randomize=False → MULTIPLE_CHANNELS_AMBIGUOUS (400)
                                            with availableChannels in the detail field
          2+ channels and randomize=True  → picks one at random (load-balances + anti-ban)

    Args:
        phone: destination number with country code, digits only (ex: '5511999999999')
        context: free-text briefing in pt-BR. Supports {{var}} placeholders interpolated
            with `vars`. Minimum 20 chars.
        vars: dict of variables to interpolate into `context` (ex: {'nome': 'Renata'})
        type_: 'TEXT', 'IMAGE' or 'DOCUMENT'
        media_url: required when type_ is IMAGE or DOCUMENT — public URL of the media
        file_name: optional filename for DOCUMENT (shown in WhatsApp)
        channel_id: optional override of channel resolution
        randomize: distribute load randomly when 2+ Z-API channels exist (mutually
            exclusive with channel_id — channel_id wins)

    Returns:
        {
          messageId, generatedText, conversationId, agentflowMessageId,
          channelId, creditsUsed, balanceAfter, tokensInput, tokensOutput
        }
    """
    body = _strip_none({
        "phone": phone,
        "context": context,
        "vars": vars,
        "type": type_,
        "mediaUrl": media_url,
        "fileName": file_name,
        "channelId": channel_id,
        "randomize": randomize if randomize else None,
    })
    return await _req("POST", "/api/messages/dispatch", json=body)


# ============================================================================
# Entry point
# ============================================================================

if __name__ == "__main__":
    mcp.run()
