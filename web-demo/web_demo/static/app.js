// web-demo/web_demo/static/app.js
const log = document.getElementById('log');
const form = document.getElementById('f');
const inp = document.getElementById('inp');

function bubble(cls, text) {
  const el = document.createElement('div');
  el.className = 'msg ' + cls;
  el.textContent = text;
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
  return el;
}

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const message = inp.value.trim();
  if (!message) return;
  bubble('user', message);
  inp.value = '';

  const resp = await fetch('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message }),
  });
  if (resp.status === 401) { location.href = '/login'; return; }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let answer = null;
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split('\n\n');
    buffer = frames.pop();
    for (const frame of frames) {
      const line = frame.replace(/^data: /, '').trim();
      if (!line) continue;
      const ev = JSON.parse(line);
      if (ev.type === 'token') {
        if (!answer) answer = bubble('assistant', '');
        answer.textContent += ev.text;
        log.scrollTop = log.scrollHeight;
      } else if (ev.type === 'tool') {
        if (ev.status === 'start') bubble('tool', '⚙️ ejecutando ' + ev.name + '…');
      } else if (ev.type === 'done') {
        answer = null;
      }
    }
  }
});
