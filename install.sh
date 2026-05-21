#!/usr/bin/env bash
# Instala o VulkanFlow MCP Server em ~/.local/share/vulkanflow-mcp
# Uso: curl -fsSL https://raw.githubusercontent.com/gufurtado20-ui/vulkanflow-mcp/main/install.sh | bash
set -euo pipefail

REPO_URL="${VF_MCP_REPO:-https://github.com/gufurtado20-ui/vulkanflow-mcp.git}"
INSTALL_DIR="${HOME}/.local/share/vulkanflow-mcp"

# 1. Pre-checks
command -v python3 >/dev/null 2>&1 || { echo "✗ python3 não encontrado. Instala Python 3.10+ primeiro." >&2; exit 1; }
command -v pip3 >/dev/null 2>&1 || command -v pip >/dev/null 2>&1 || { echo "✗ pip não encontrado. Instala pip primeiro." >&2; exit 1; }
PIP_CMD=$(command -v pip3 || command -v pip)

# 2. Clone / atualizar
if [ -d "$INSTALL_DIR/.git" ]; then
  echo "→ Atualizando $INSTALL_DIR..."
  git -C "$INSTALL_DIR" pull --ff-only --quiet
else
  echo "→ Baixando MCP de $REPO_URL..."
  mkdir -p "$(dirname "$INSTALL_DIR")"
  git clone --depth 1 "$REPO_URL" "$INSTALL_DIR" >/dev/null 2>&1
fi

# 3. Dependências Python (--user evita conflito com system Python)
echo "→ Instalando dependências Python..."
"$PIP_CMD" install --user --quiet -r "$INSTALL_DIR/requirements.txt"

# 4. Sucesso + próximos passos
SERVER_PATH="$INSTALL_DIR/server.py"
echo ""
echo "✓ VulkanFlow MCP instalado em $INSTALL_DIR"
echo ""
echo "Próximos passos:"
echo ""
echo "  1. Gere um API token em https://vulkanflow.com.br/settings"
echo ""
echo "  2. Configure o cliente (Claude Desktop, Cursor, etc.):"
echo ""
echo "     Claude Desktop  → ~/Library/Application\\ Support/Claude/claude_desktop_config.json (macOS)"
echo "                     → %APPDATA%\\Claude\\claude_desktop_config.json (Windows)"
echo "     Cursor          → ~/.cursor/mcp.json"
echo "     Claude Code     → claude mcp add vulkanflow python3 $SERVER_PATH"
echo ""
echo "     JSON pra colar:"
echo ""
cat <<JSON
     {
       "mcpServers": {
         "vulkanflow": {
           "command": "python3",
           "args": ["$SERVER_PATH"],
           "env": {
             "AGENTFLOW_API_TOKEN": "afk_seu_token_aqui",
             "AGENTFLOW_API_URL": "https://vulkanflow.com.br"
           }
         }
       }
     }
JSON
echo ""
echo "  3. Reinicie o cliente. As tools aparecem como mcp__vulkanflow__<nome>."
