const chatWindow = document.getElementById('chat-window');
const chatForm = document.getElementById('chat-form');
const chatInput = document.getElementById('chat-input');
const modelNameInput = document.getElementById('model-name');
const serverList = document.getElementById('server-list');
const toolSelect = document.getElementById('tool-select');
const toolArguments = document.getElementById('tool-arguments');
const toolResponse = document.getElementById('tool-response');
const mcpStatus = document.getElementById('mcp-status');
const callToolButton = document.getElementById('call-tool');

let chatHistory = [];
let selectedServer = null;

function appendMessage(role, content) {
  const bubble = document.createElement('div');
  bubble.className = `message ${role}`;
  bubble.textContent = content;
  chatWindow.appendChild(bubble);
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

async function sendChat(event) {
  event.preventDefault();
  const message = chatInput.value.trim();
  if (!message) return;

  appendMessage('user', message);
  chatHistory.push({ role: 'user', content: message });
  chatInput.value = '';

  try {
    const response = await fetch('/api/chat/gemini', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message,
        history: chatHistory,
        model: modelNameInput.value.trim() || undefined,
      }),
    });

    if (!response.ok) {
      const detail = await response.json();
      throw new Error(detail.detail || 'Unexpected error');
    }

    const payload = await response.json();
    const reply = payload.reply || '[No text returned]';
    appendMessage('model', reply);
    chatHistory.push({ role: 'model', content: reply });
  } catch (error) {
    appendMessage('model', `Error: ${error.message}`);
  }
}

async function fetchServers() {
  mcpStatus.textContent = 'Loading MCP server registry…';
  mcpStatus.className = 'loading';
  try {
    const response = await fetch('/api/mcp/servers');
    if (!response.ok) {
      throw new Error('Unable to load MCP server registry');
    }
    const servers = await response.json();
    renderServerList(servers);
    if (servers.length === 0) {
      mcpStatus.textContent = 'No MCP servers configured. Check your configuration file.';
      mcpStatus.className = 'error';
    } else {
      mcpStatus.textContent = `Loaded ${servers.length} MCP server${servers.length > 1 ? 's' : ''}.`;
      mcpStatus.className = 'success';
    }
  } catch (error) {
    mcpStatus.textContent = `Error: ${error.message}`;
    mcpStatus.className = 'error';
  }
}

function renderServerList(servers) {
  serverList.innerHTML = '';
  let defaultServer = null;
  servers.forEach((server, index) => {
    const item = document.createElement('li');
    item.textContent = `${server.label} (${server.name})`;
    item.title = server.description || server.url;
    item.dataset.serverName = server.name;
    item.addEventListener('click', () => selectServer(server));
    if (index === 0) {
      defaultServer = server;
    }
    serverList.appendChild(item);
  });

  if (defaultServer) {
    selectServer(defaultServer);
  }
}

async function selectServer(server) {
  selectedServer = server;
  [...serverList.children].forEach((item) => {
    item.classList.toggle('active', item.dataset.serverName === server.name);
  });

  toolSelect.innerHTML = '';
  toolResponse.textContent = '';
  mcpStatus.textContent = `Fetching tools from ${server.label}…`;
  mcpStatus.className = 'loading';
  try {
    const response = await fetch(`/api/mcp/${encodeURIComponent(server.name)}/tools`);
    if (!response.ok) {
      const detail = await response.json();
      throw new Error(detail.detail || 'Unable to list tools');
    }
    const tools = await response.json();
    if (tools.length === 0) {
      toolSelect.innerHTML = '<option>No tools exposed</option>';
    } else {
      for (const tool of tools) {
        const option = document.createElement('option');
        option.value = tool.name;
        option.textContent = tool.name;
        option.dataset.description = tool.description || '';
        toolSelect.appendChild(option);
      }
    }
    mcpStatus.textContent = `Connected to ${server.label}.`;
    mcpStatus.className = 'success';
  } catch (error) {
    mcpStatus.textContent = `Error: ${error.message}`;
    mcpStatus.className = 'error';
  }
}

async function callTool() {
  if (!selectedServer) {
    mcpStatus.textContent = 'Please choose an MCP server first.';
    mcpStatus.className = 'error';
    return;
  }
  const toolName = toolSelect.value;
  if (!toolName) {
    mcpStatus.textContent = 'Select a tool to invoke.';
    mcpStatus.className = 'error';
    return;
  }

  let argumentsPayload = {};
  const rawArguments = toolArguments.value.trim();
  if (rawArguments) {
    try {
      argumentsPayload = JSON.parse(rawArguments);
    } catch (error) {
      mcpStatus.textContent = 'Tool arguments must be valid JSON.';
      mcpStatus.className = 'error';
      return;
    }
  }

  mcpStatus.textContent = `Calling ${toolName} on ${selectedServer.label}…`;
  mcpStatus.className = 'loading';

  try {
    const response = await fetch(`/api/mcp/${encodeURIComponent(selectedServer.name)}/call`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tool: toolName, arguments: argumentsPayload }),
    });

    if (!response.ok) {
      const detail = await response.json();
      throw new Error(detail.detail || 'Unable to call tool');
    }

    const data = await response.json();
    toolResponse.textContent = JSON.stringify(data.content, null, 2);
    mcpStatus.textContent = 'Tool invocation completed.';
    mcpStatus.className = 'success';
  } catch (error) {
    toolResponse.textContent = '';
    mcpStatus.textContent = `Error: ${error.message}`;
    mcpStatus.className = 'error';
  }
}

chatForm.addEventListener('submit', sendChat);
callToolButton.addEventListener('click', callTool);

fetchServers().catch((error) => {
  mcpStatus.textContent = `Error: ${error.message}`;
  mcpStatus.className = 'error';
});
