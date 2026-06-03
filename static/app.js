/* ── State ──────────────────────────────────────────────────────────────── */
let authToken = null;
let currentUser = null;
let loanAmount = 100000;

/* ── Init ───────────────────────────────────────────────────────────────── */
window.addEventListener('DOMContentLoaded', async () => {
  loadDemoTokens();
  const savedToken = sessionStorage.getItem('loan_token');
  if (savedToken) {
    authToken = savedToken;
    await loadUserAndSwitch();
  }
});

async function loadDemoTokens() {
  try {
    const res = await fetch('/api/demo-tokens');
    const tokens = await res.json();
    const container = document.getElementById('demo-tokens');
    tokens.forEach(t => {
      const btn = document.createElement('button');
      btn.className = 'demo-token-btn';
      btn.innerHTML = `<span class="token-name">${t.name}</span><br/><span class="token-sub">${t.employment} · ${t.token}</span>`;
      btn.onclick = () => {
        document.getElementById('token-input').value = t.token;
      };
      container.appendChild(btn);
    });
  } catch (_) {}
}

/* ── Auth ───────────────────────────────────────────────────────────────── */
async function login() {
  const token = document.getElementById('token-input').value.trim();
  const errEl = document.getElementById('login-error');
  errEl.classList.add('hidden');
  if (!token) { showError('Please enter a token', errEl); return; }

  document.getElementById('login-btn').textContent = 'Signing in…';
  try {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
    });
    if (!res.ok) { const d = await res.json(); throw new Error(d.detail || 'Invalid token'); }
    const data = await res.json();
    authToken = token;
    currentUser = data;
    sessionStorage.setItem('loan_token', token);
    await loadUserAndSwitch();
  } catch (e) {
    showError(e.message, errEl);
    document.getElementById('login-btn').textContent = 'Continue →';
  }
}

async function loadUserAndSwitch() {
  try {
    const res = await fetch('/api/profile', { headers: authHeader() });
    if (!res.ok) { logout(); return; }
    currentUser = await res.json();
    populateSidebar(currentUser);
    showScreen('app-screen');
  } catch (_) { logout(); }
}

function logout() {
  authToken = null;
  currentUser = null;
  sessionStorage.removeItem('loan_token');
  showScreen('login-screen');
}

/* ── Profile ────────────────────────────────────────────────────────────── */
function populateSidebar(user) {
  document.getElementById('sidebar-name').textContent = user.name;
  document.getElementById('sidebar-employment').textContent =
    user.profile.employment_type?.replace(/_/g, ' ') || '';
  document.getElementById('p-income').value = user.profile.monthly_income || '';
  document.getElementById('p-employment').value = user.profile.employment_type || 'salaried';
  document.getElementById('p-existing-emi').value = user.profile.existing_emi || '';
  document.getElementById('p-credit').value = user.profile.credit_score || '';
  document.getElementById('p-has-loan').value = user.profile.has_existing_loan ? 'true' : 'false';
}

async function saveProfile() {
  const body = {
    monthly_income: parseFloat(document.getElementById('p-income').value) || null,
    employment_type: document.getElementById('p-employment').value,
    existing_emi: parseFloat(document.getElementById('p-existing-emi').value) || 0,
    credit_score: parseInt(document.getElementById('p-credit').value) || null,
    has_existing_loan: document.getElementById('p-has-loan').value === 'true',
  };
  const msgEl = document.getElementById('profile-msg');
  try {
    const res = await fetch('/api/profile', {
      method: 'PUT',
      headers: { ...authHeader(), 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error('Update failed');
    const data = await res.json();
    currentUser.profile = data.profile;
    document.getElementById('sidebar-employment').textContent =
      data.profile.employment_type?.replace(/_/g, ' ') || '';
    msgEl.textContent = '✓ Profile updated';
    msgEl.classList.remove('hidden');
    setTimeout(() => msgEl.classList.add('hidden'), 2500);
  } catch (e) {
    msgEl.textContent = '✗ ' + e.message;
    msgEl.style.color = '#fc8181';
    msgEl.classList.remove('hidden');
  }
}

/* ── EMI Calculator (sidebar) ───────────────────────────────────────────── */
async function calculateEMI() {
  const amount = parseFloat(document.getElementById('calc-amount').value);
  const rate = parseFloat(document.getElementById('calc-rate').value);
  const tenure = parseInt(document.getElementById('calc-tenure').value);
  const resultEl = document.getElementById('emi-result');

  if (!amount || !rate || !tenure) { alert('Fill all calculator fields'); return; }
  try {
    const res = await fetch('/api/calculate/emi', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ principal: amount, annual_rate: rate, tenure_months: tenure, processing_fee_pct: 2.0 }),
    });
    const d = await res.json();
    resultEl.innerHTML = `
      <div class="emi-row"><span class="emi-label">Monthly EMI</span><span class="emi-val">${d.formatted.emi}</span></div>
      <div class="emi-row"><span class="emi-label">Total Repayment</span><span class="emi-val">${d.formatted.total_repayment}</span></div>
      <div class="emi-row"><span class="emi-label">Total Interest</span><span class="emi-val">${d.formatted.total_interest}</span></div>
      <div class="emi-row"><span class="emi-label">Processing Fee</span><span class="emi-val">${d.formatted.processing_fee}</span></div>
    `;
    resultEl.classList.remove('hidden');
  } catch (e) { alert('Calculation error: ' + e.message); }
}

/* ── Chat ───────────────────────────────────────────────────────────────── */
function setLoanAmount(val) {
  loanAmount = parseFloat(val) || 100000;
}

function handleKey(e) {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
}

async function sendMessage() {
  const input = document.getElementById('chat-input');
  const text = input.value.trim();
  if (!text) return;

  appendMessage('user', text);
  input.value = '';
  autoResizeTextarea(input);
  setSending(true);

  const typingId = appendTyping();
  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { ...authHeader(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, loan_amount: loanAmount }),
    });
    removeTyping(typingId);
    if (!res.ok) {
      const err = await res.json();
      appendMessage('assistant', '⚠️ Error: ' + (err.detail || 'Something went wrong.'));
    } else {
      const data = await res.json();
      appendMessage('assistant', data.reply);
    }
  } catch (e) {
    removeTyping(typingId);
    appendMessage('assistant', '⚠️ Network error. Please try again.');
  }
  setSending(false);
}

async function clearHistory() {
  if (!confirm('Clear chat history?')) return;
  await fetch('/api/chat/history', { method: 'DELETE', headers: authHeader() });
  const msgs = document.getElementById('chat-messages');
  msgs.innerHTML = '';
  appendMessage('assistant', '🗑 Chat cleared. How can I help you with your loan?');
}

/* ── DOM Helpers ────────────────────────────────────────────────────────── */
function appendMessage(role, content) {
  const msgs = document.getElementById('chat-messages');
  const div = document.createElement('div');
  div.className = `msg ${role}`;
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.textContent = content;
  div.appendChild(bubble);
  msgs.appendChild(div);
  msgs.scrollTop = msgs.scrollHeight;
  return div;
}

let _typingCounter = 0;
function appendTyping() {
  const id = 'typing-' + (++_typingCounter);
  const msgs = document.getElementById('chat-messages');
  const div = document.createElement('div');
  div.className = 'msg assistant typing';
  div.id = id;
  div.innerHTML = '<div class="bubble">Advisor is thinking…</div>';
  msgs.appendChild(div);
  msgs.scrollTop = msgs.scrollHeight;
  return id;
}
function removeTyping(id) {
  document.getElementById(id)?.remove();
}

function setSending(sending) {
  const btn = document.getElementById('send-btn');
  const input = document.getElementById('chat-input');
  btn.disabled = sending;
  input.disabled = sending;
}

function autoResizeTextarea(el) {
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 120) + 'px';
}
document.addEventListener('DOMContentLoaded', () => {
  const ta = document.getElementById('chat-input');
  if (ta) ta.addEventListener('input', () => autoResizeTextarea(ta));
});

function showScreen(id) {
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
  document.getElementById(id).classList.add('active');
}

function showError(msg, el) {
  el.textContent = msg;
  el.classList.remove('hidden');
}

function authHeader() {
  return authToken ? { Authorization: `Bearer ${authToken}` } : {};
}
