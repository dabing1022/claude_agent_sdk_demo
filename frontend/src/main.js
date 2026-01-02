import "./style.css";

const API_BASE = "http://localhost:8000";

const app = document.querySelector("#app");

app.innerHTML = `
  <main class="chat-container">
    <header class="chat-header">
      <div class="logo">
        <span class="logo-icon">◈</span>
        <span class="logo-text">Claude Agent</span>
      </div>
      <div class="badge">Calculator Tools</div>
    </header>

    <div class="messages" id="messages">
      <div class="message assistant">
        <div class="avatar">◈</div>
        <div class="bubble">
          你好！我是配备了计算器工具的 Claude Agent。你可以让我帮你做数学计算，比如：
          <ul>
            <li>计算 (12 + 8) × 3</li>
            <li>100 除以 25 等于多少？</li>
            <li>帮我算一下 15.5 + 24.5，然后乘以 2</li>
          </ul>
        </div>
      </div>
    </div>

    <form class="input-area" id="chat-form">
      <div class="input-wrapper">
        <textarea 
          id="user-input" 
          placeholder="输入你的消息..." 
          rows="1"
          autofocus
        ></textarea>
        <button type="submit" id="send-btn" title="发送">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z"/>
          </svg>
        </button>
      </div>
    </form>
  </main>
`;

const messagesContainer = document.getElementById("messages");
const chatForm = document.getElementById("chat-form");
const userInput = document.getElementById("user-input");
const sendBtn = document.getElementById("send-btn");

// Auto-resize textarea
userInput.addEventListener("input", () => {
  userInput.style.height = "auto";
  userInput.style.height = Math.min(userInput.scrollHeight, 150) + "px";
});

// Handle Enter key (Shift+Enter for new line)
userInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    chatForm.dispatchEvent(new Event("submit"));
  }
});

function createMessageElement(role, content = "") {
  const div = document.createElement("div");
  div.className = `message ${role}`;

  if (role === "user") {
    div.innerHTML = `
      <div class="bubble">${escapeHtml(content)}</div>
      <div class="avatar">你</div>
    `;
  } else {
    div.innerHTML = `
      <div class="avatar">◈</div>
      <div class="bubble"></div>
    `;
  }

  return div;
}

function createToolUseElement(name, input) {
  const div = document.createElement("div");
  div.className = "tool-use";
  div.innerHTML = `
    <span class="tool-icon">⚙</span>
    <span class="tool-name">${escapeHtml(name)}</span>
    <span class="tool-input">${escapeHtml(JSON.stringify(input))}</span>
  `;
  return div;
}

function createToolResultElement(name, result) {
  const div = document.createElement("div");
  div.className = "tool-result";
  div.innerHTML = `
    <span class="tool-icon">✓</span>
    <span class="tool-name">${escapeHtml(name)}</span>
    <span class="tool-output">${escapeHtml(result)}</span>
  `;
  return div;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function scrollToBottom() {
  messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

async function sendMessage(message) {
  // Add user message
  const userMsg = createMessageElement("user", message);
  messagesContainer.appendChild(userMsg);
  scrollToBottom();

  // Create assistant message container
  const assistantMsg = createMessageElement("assistant");
  messagesContainer.appendChild(assistantMsg);
  const bubble = assistantMsg.querySelector(".bubble");
  bubble.innerHTML = '<span class="typing-indicator">●●●</span>';
  scrollToBottom();

  // Create a text container for streaming text
  let textContainer = null;
  let textContent = "";
  let hasContent = false;

  function ensureTextContainer() {
    if (!textContainer) {
      textContainer = document.createElement("div");
      textContainer.className = "text-content";
      bubble.appendChild(textContainer);
    }
    return textContainer;
  }

  try {
    const response = await fetch(`${API_BASE}/api/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ message }),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      const chunk = decoder.decode(value, { stream: true });
      const lines = chunk.split("\n");

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          const data = line.slice(6);

          if (data === "[DONE]") {
            continue;
          }

          try {
            const event = JSON.parse(data);

            // Clear typing indicator on first content
            if (!hasContent) {
              bubble.innerHTML = "";
              hasContent = true;
              textContainer = null;
            }

            if (event.type === "text_delta") {
              const container = ensureTextContainer();
              textContent += event.content;
              container.innerHTML = formatMarkdown(textContent);
              scrollToBottom();
            } else if (event.type === "tool_use") {
              // Reset text container for new section
              textContainer = null;
              textContent = "";
              const toolEl = createToolUseElement(event.name, event.input);
              bubble.appendChild(toolEl);
              scrollToBottom();
            } else if (event.type === "tool_result") {
              const resultEl = createToolResultElement(event.name, event.result);
              bubble.appendChild(resultEl);
              scrollToBottom();
            }
          } catch (e) {
            // Skip invalid JSON
          }
        }
      }
    }

    if (!hasContent) {
      bubble.innerHTML = '<span class="error">没有收到响应</span>';
    }
  } catch (error) {
    bubble.innerHTML = `<span class="error">连接失败: ${escapeHtml(error.message)}</span>`;
  }

  scrollToBottom();
}

function formatMarkdown(text) {
  // Basic markdown formatting
  return text
    .replace(/\n/g, "<br>")
    .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*(.*?)\*/g, "<em>$1</em>")
    .replace(/`(.*?)`/g, "<code>$1</code>");
}

chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();

  const message = userInput.value.trim();
  if (!message) return;

  // Disable input
  userInput.value = "";
  userInput.style.height = "auto";
  userInput.disabled = true;
  sendBtn.disabled = true;

  await sendMessage(message);

  // Re-enable input
  userInput.disabled = false;
  sendBtn.disabled = false;
  userInput.focus();
});
