const form = document.getElementById("chat-form");
const input = form.elements.message;
const sendButton = form.querySelector("button");
// 답을 기다리는 동안에는 대화를 바꾸거나 지우지 못하게 함께 막는다.
const busyButtons = [sendButton, document.getElementById("new-chat"), document.getElementById("delete-chat")];
const log = document.getElementById("log");
const waiting = document.getElementById("waiting");
const failure = document.getElementById("failure");

const API = window.API_BASE || "";
const CHAT_ERROR = "답을 받지 못했습니다. 잠시 뒤 다시 보내 주세요.";
// 대화 식별자는 주소(?c=)에 두고, 주소 없이 열었을 때를 위해 마지막 식별자를 브라우저에도 둔다.
let conversationId = new URLSearchParams(location.search).get("c") || localStorage.getItem("lastConversation");

function showFailure(text) {
  failure.textContent = text;
  failure.hidden = !text;
}

function callNote(call) {
  return `[함수 호출: ${call.name} ${call.arguments.start_date} ~ ${call.arguments.end_date}]`;
}

function addMessage(role, content, calls = [], scroll = true) {
  const item = document.createElement("li");
  item.className = role;
  const who = document.createElement("strong");
  who.textContent = role === "user" ? "나" : "AI";
  const text = document.createElement("p");
  text.textContent = content;
  item.append(who, text);
  for (const call of calls) {
    const note = document.createElement("p");
    note.className = "call";
    note.textContent = callNote(call);
    item.append(note);
  }
  log.append(item);
  if (scroll) item.scrollIntoView({ block: "end" });
}

function remember(id) {
  conversationId = id;
  localStorage.setItem("lastConversation", id);
  history.replaceState(null, "", `?c=${id}`);
}

async function loadSummary() {
  const box = document.getElementById("summary");
  try {
    const s = await (await fetch(`${API}/api/summary`)).json();
    box.textContent = `데이터 ${s.period} | ${s.count.toLocaleString()}행 | 일평균 관람객 ${s.daily_mean.toLocaleString()}명 ${s.trend ? ` | 최근 추세 ${s.trend}` : ""}`;
  } catch {
    box.textContent = "데이터 요약을 불러오지 못했습니다.";
  }
}

async function loadConversation() {
  if (!conversationId) return;
  for (const button of busyButtons) button.disabled = true;
  try {
    const response = await fetch(`${API}/api/conversations/${conversationId}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    if (data.messages.length === 0) return;
    remember(conversationId);
    // 다시 불러올 때는 위쪽 요약 띠가 보이게 스크롤하지 않는다.
    for (const row of data.messages) addMessage(row.role, row.content, row.tool_calls, false);
  } catch {
    showFailure("저장한 대화를 불러오지 못했습니다.");
  } finally {
    for (const button of busyButtons) button.disabled = false;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message) return;
  showFailure("");
  addMessage("user", message);
  input.value = "";
  waiting.hidden = false;
  for (const button of busyButtons) button.disabled = true;
  try {
    const response = await fetch(`${API}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, conversation_id: conversationId }),
    });
    const data = await response.json();
    if (!response.ok) {
      showFailure(data.error || CHAT_ERROR);
      input.value = message; // 실패한 질문을 다시 보낼 수 있게 되돌려 둔다
      return;
    }
    remember(data.conversation_id);
    addMessage("assistant", data.answer, data.tool_calls);
  } catch {
    showFailure(CHAT_ERROR);
    input.value = message;
  } finally {
    waiting.hidden = true;
    for (const button of busyButtons) button.disabled = false;
  }
});

function startNewChat() {
  conversationId = null;
  localStorage.removeItem("lastConversation");
  history.replaceState(null, "", location.pathname);
  log.replaceChildren();
  showFailure("");
}

document.getElementById("new-chat").addEventListener("click", startNewChat);

document.getElementById("delete-chat").addEventListener("click", async () => {
  if (!conversationId) return;
  // 지우는 동안 질문을 보내면 지운 대화에 다시 저장되므로 함께 막는다.
  for (const button of busyButtons) button.disabled = true;
  input.disabled = true;
  try {
    const response = await fetch(`${API}/api/conversations/${conversationId}`, { method: "DELETE" });
    if (!response.ok) throw new Error(response.status);
    startNewChat();
  } catch {
    showFailure("대화를 지우지 못했습니다.");
  } finally {
    for (const button of busyButtons) button.disabled = false;
    input.disabled = false;
  }
});

loadSummary();
loadConversation();
