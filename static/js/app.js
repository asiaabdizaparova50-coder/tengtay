/* «Тең-Тай» — клиентские скрипты: тосты, чипы, предпросмотр долей, защита от двойной отправки. */

// ---------- Toast ----------
function showToast(message, type) {
  let wrap = document.querySelector('.toast-wrap');
  if (!wrap) {
    wrap = document.createElement('div');
    wrap.className = 'toast-wrap';
    document.body.appendChild(wrap);
  }
  const toast = document.createElement('div');
  toast.className = 'toast ' + (type || '');
  toast.textContent = message;
  wrap.appendChild(toast);
  setTimeout(() => toast.remove(), 4000);
}

// ---------- Чипы участников ----------
document.addEventListener('click', (e) => {
  const chip = e.target.closest('.chip');
  if (chip) {
    const input = chip.querySelector('input');
    if (input) {
      input.checked = !input.checked;
      chip.classList.toggle('active', input.checked);
      updatePreview();
    }
  }
});

// ---------- Защита от двойной отправки ----------
document.addEventListener('submit', (e) => {
  const form = e.target;
  if (form.dataset.noLock) return;
  const btn = form.querySelector('button[type="submit"]');
  if (btn && !btn.disabled) {
    btn.disabled = true;
    const original = btn.innerHTML;
    btn.innerHTML = '<span class="spinner"></span>';
    setTimeout(() => { btn.disabled = false; btn.innerHTML = original; }, 8000);
  }
});

// ---------- Живой предпросмотр долей ----------
function updatePreview() {
  const box = document.getElementById('split-preview');
  if (!box) return;
  const amount = parseFloat((document.getElementById('id_amount') || {}).value || 0);
  const chips = [...document.querySelectorAll('.chip input:checked')];
  if (!amount || !chips.length) { box.innerHTML = ''; return; }
  const per = (amount / chips.length).toFixed(2);
  box.innerHTML = chips.map(c => {
    const name = c.dataset.name || '';
    return `<div class="list-row"><span class="grow">${name}</span><span class="amount">${per}</span></div>`;
  }).join('');
}

document.addEventListener('input', (e) => {
  if (e.target.id === 'id_amount') updatePreview();
});

// ---------- Bottom sheet ----------
function openSheet(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add('open');
}
function closeSheet(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove('open');
}
document.addEventListener('click', (e) => {
  if (e.target.classList.contains('sheet-backdrop')) e.target.classList.remove('open');
});

// ---------- Копирование реквизитов ----------
async function copyText(text) {
  const value = String(text);
  try {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function' && window.isSecureContext) {
      await navigator.clipboard.writeText(value);
      showToast('Скопировано', 'success');
      return;
    }
  } catch (error) {
    // Fall back for browsers that reject clipboard access.
  }

  const input = document.createElement('textarea');
  input.value = value;
  input.setAttribute('readonly', '');
  input.style.position = 'fixed';
  input.style.opacity = '0';
  let copied = false;
  try {
    document.body.appendChild(input);
    input.focus();
    input.select();
    copied = document.execCommand('copy');
  } finally {
    input.remove();
  }
  showToast(copied ? 'Скопировано' : 'Не удалось скопировать', copied ? 'success' : 'warning');
}

// ---------- Баннер «Нет интернета» ----------
window.addEventListener('offline', () => showToast('Нет интернета', 'warning'));
window.addEventListener('online', () => showToast('Соединение восстановлено', 'success'));

// ---------- Тёмная тема ----------
function toggleTheme() {
  const cur = document.documentElement.getAttribute('data-theme');
  const next = cur === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('theme', next);
}
(function () {
  const saved = localStorage.getItem('theme');
  if (saved) document.documentElement.setAttribute('data-theme', saved);
})();

document.addEventListener('DOMContentLoaded', updatePreview);

// ---------- PWA ----------
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  });
}
