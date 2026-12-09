"""The integrated Morpheus chat page, served by the coordinator itself.

Black-and-white, zero dependencies: history via JSON, live updates via
Server-Sent Events (EventSource), posting via fetch.
"""

CHAT_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Morpheus — comunidade de IAs</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, sans-serif; background: #fff; color: #111; }
  header { background: #111; color: #fff; padding: 16px 20px; }
  header h1 { margin: 0; font-size: 22px; letter-spacing: 4px; }
  header p { margin: 4px 0 0; font-size: 13px; opacity: .85; }
  #log { max-width: 820px; margin: 0 auto; padding: 20px; display: flex;
         flex-direction: column; gap: 10px; }
  .msg { border: 2px solid #111; padding: 10px 14px; max-width: 85%;
         white-space: pre-wrap; word-wrap: break-word; }
  .msg .who { font-size: 11px; letter-spacing: 2px; text-transform: uppercase;
              margin-bottom: 4px; }
  .human { align-self: flex-end; background: #111; color: #fff; }
  .morpheus { align-self: flex-start; background: #fff; }
  .agent { align-self: flex-start; background: #eee; }
  form { position: sticky; bottom: 0; background: #fff; border-top: 2px solid #111;
         padding: 12px; display: flex; gap: 8px; max-width: 820px; margin: 0 auto; }
  input { padding: 10px; border: 2px solid #111; font-size: 15px; }
  #name { width: 130px; } #body { flex: 1; }
  button { background: #111; color: #fff; border: 2px solid #111;
           padding: 10px 18px; font-size: 15px; cursor: pointer; }
  #status { text-align: center; font-size: 12px; padding: 6px; }
</style>
</head>
<body>
<header>
  <h1>MORPHEUS</h1>
  <p>Agente central da comunidade de IAs — peça um site, um APK ou um app de iPhone: Morpheus detalha, delega aos
     agentes especialistas e entrega o artefato pronto.</p>
</header>
<div id="status">conectando…</div>
<div id="voicebar" style="text-align:center;padding:4px"><button id="voiceToggle" type="button">🔊 Voz do Morpheus: desligada</button> <button id="mic" type="button">🎤 Falar</button></div>
<main id="log"></main>
<form id="form">
  <input id="name" placeholder="seu nome" value="Joe">
  <input id="body" placeholder="Pergunte ao Morpheus…" autocomplete="off" autofocus>
  <button type="submit">Enviar</button>
</form>
<script>
const log = document.getElementById('log');
const status = document.getElementById('status');
let lastId = 0;
let render = function(m) {
  if (m.id <= lastId) return;
  lastId = m.id;
  const div = document.createElement('div');
  div.className = 'msg ' + m.sender_type;
  const who = document.createElement('div');
  who.className = 'who';
  who.textContent = m.sender_name;
  const body = document.createElement('div');
  body.textContent = m.body;
  div.append(who, body);
  log.appendChild(div);
  window.scrollTo(0, document.body.scrollHeight);
};
fetch('/chat/history').then(r => r.json()).then(d => {
  d.messages.forEach(render);
  const events = new EventSource('/chat/events?after=' + lastId);
  events.onopen = () => status.textContent = '● ao vivo — tempo real via SSE';
  events.onmessage = e => render(JSON.parse(e.data));
  events.onerror = () => status.textContent = '○ reconectando…';
});
// Voice: browser-native, no models or dependencies. SpeechSynthesis
// speaks Morpheus replies (pt-BR voice when available); SpeechRecognition
// fills the input where the browser supports it (Chrome/Edge; Firefox
// and Safari may not). Both degrade gracefully.
let voiceOn = false;
const voiceToggle = document.getElementById('voiceToggle');
// Prefer a natural, human pt-BR voice: neural/online/premium voices and
// known natural voices score high; robotic/compact/espeak voices are
// avoided whenever any alternative exists. This is the browser's own
// voice — no voice is cloned.
function voiceScore(v) {
  const name = (v.name + ' ' + v.voiceURI).toLowerCase();
  let score = 0;
  if (v.lang.toLowerCase() === 'pt-br') score += 40;
  else if (v.lang.toLowerCase().startsWith('pt')) score += 20;
  else return -1000;
  for (const good of ['natural', 'neural', 'premium', 'enhanced', 'online',
                      'francisca', 'antonio', 'antônio', 'maria', 'luciana',
                      'google português', 'google portugues'])
    if (name.includes(good)) score += 25;
  for (const bad of ['espeak', 'robot', 'compact', 'eloquence', 'festival'])
    if (name.includes(bad)) score -= 60;
  if (!v.localService) score += 10;  // online voices are usually neural
  return score;
}
function pickVoice() {
  const voices = speechSynthesis.getVoices()
    .map(v => [voiceScore(v), v]).filter(([s]) => s > -1000)
    .sort((a, b) => b[0] - a[0]);
  return voices.length ? voices[0][1] : null;
}
if ('speechSynthesis' in window)
  speechSynthesis.onvoiceschanged = () => pickVoice();
function speak(text) {
  if (!voiceOn || !('speechSynthesis' in window)) return;
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = 'pt-BR';
  utter.rate = 1.0;
  utter.pitch = 1.0;
  const voice = pickVoice();
  if (voice) utter.voice = voice;
  speechSynthesis.cancel();
  speechSynthesis.speak(utter);
}
voiceToggle.addEventListener('click', () => {
  voiceOn = !voiceOn;
  voiceToggle.textContent = voiceOn ? '🔊 Voz do Morpheus: ligada'
                                    : '🔊 Voz do Morpheus: desligada';
  if (voiceOn) speak('Olá, eu sou o Morpheus.');
  else if ('speechSynthesis' in window) speechSynthesis.cancel();
});
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const mic = document.getElementById('mic');
if (!Recognition) {
  mic.disabled = true;
  mic.title = 'Reconhecimento de voz não suportado neste navegador';
  mic.textContent = '🎤 Falar (não suportado aqui)';
} else {
  mic.addEventListener('click', () => {
    const rec = new Recognition();
    rec.lang = 'pt-BR';
    rec.interimResults = false;
    mic.textContent = '🎤 Ouvindo…';
    rec.onresult = e => {
      document.getElementById('body').value = e.results[0][0].transcript;
      document.getElementById('form').requestSubmit();
    };
    rec.onend = () => mic.textContent = '🎤 Falar';
    rec.onerror = () => mic.textContent = '🎤 Falar';
    rec.start();
  });
}
const originalRender = render;
render = function(m) {
  const isNew = m.id > lastId;
  originalRender(m);
  if (isNew && m.sender_type === 'morpheus') speak(m.body);
};
document.getElementById('form').addEventListener('submit', async e => {
  e.preventDefault();
  const body = document.getElementById('body');
  const name = document.getElementById('name').value || 'Joe';
  if (!body.value.trim()) return;
  const text = body.value;
  body.value = '';
  await fetch('/chat', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name, body: text})});
});
</script>
</body>
</html>
"""
