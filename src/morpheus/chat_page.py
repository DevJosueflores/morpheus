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
  <h1 id="personaTitle">MORPHEUS</h1>
  <p>Agente central da comunidade de IAs — peça um site, um APK ou um app de iPhone: Morpheus detalha, delega aos
     agentes especialistas e entrega o artefato pronto.</p>
</header>
<div id="status">conectando…</div>
<div id="voicebar" style="text-align:center;padding:8px;display:flex;flex-wrap:wrap;gap:8px;justify-content:center;align-items:center">
  <label>Persona <select id="personaSelect">
    <option value="morpheus">Morpheus (padrão)</option>
    <option value="lucy">Lucy (voz feminina)</option>
    <option value="custom">Nome personalizado…</option>
  </select></label>
  <input id="personaName" placeholder="nome da persona" style="display:none;width:150px">
  <label>Voz <select id="voiceSelect" style="max-width:280px"></select></label>
  <label>Velocidade <input id="voiceRate" type="range" min="0.5" max="1.5" step="0.05" value="1"></label>
  <label>Tom <input id="voicePitch" type="range" min="0.5" max="1.5" step="0.05" value="1"></label>
  <button id="voicePreview" type="button">▶ Testar voz</button>
  <button id="voiceToggle" type="button">🔊 Voz: desligada</button>
  <button id="mic" type="button">🎤 Falar</button>
</div>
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
  who.textContent = m.sender_type === 'morpheus' ? persona.name : m.sender_name;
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
const personaSelect = document.getElementById('personaSelect');
const personaName = document.getElementById('personaName');
const voiceSelect = document.getElementById('voiceSelect');
const voiceRate = document.getElementById('voiceRate');
const voicePitch = document.getElementById('voicePitch');
// Persona presets: Morpheus is the default central agent; Lucy prefers a
// female voice; custom lets each person name their agent. The choice is
// a display/voice persona — the project and central agent stay Morpheus.
const PERSONAS = {
  morpheus: {name: 'Morpheus', gender: 'any', greeting: 'Olá, eu sou o Morpheus.'},
  lucy: {name: 'Lucy', gender: 'female', greeting: 'Olá, eu sou a Lucy.'},
  custom: {name: 'Morpheus', gender: 'any', greeting: 'Olá!'},
};
let persona = {...PERSONAS.morpheus, key: 'morpheus', voiceURI: '',
               rate: 1, pitch: 1, lang: 'pt-BR'};
try {
  const saved = JSON.parse(localStorage.getItem('morpheus.persona') || 'null');
  if (saved && saved.name) persona = {...persona, ...saved};
} catch (e) {}
function savePersona() {
  persona.rate = parseFloat(voiceRate.value);
  persona.pitch = parseFloat(voicePitch.value);
  persona.voiceURI = voiceSelect.value;
  localStorage.setItem('morpheus.persona', JSON.stringify(persona));
}
function applyPersona() {
  document.getElementById('personaTitle').textContent =
    persona.name.toUpperCase();
  document.title = persona.name + ' — comunidade de IAs';
  document.getElementById('body').placeholder =
    'Pergunte a ' + persona.name + '…';
  personaSelect.value = persona.key || 'morpheus';
  personaName.style.display = persona.key === 'custom' ? '' : 'none';
  if (persona.key === 'custom') personaName.value = persona.name;
  voiceRate.value = persona.rate || 1;
  voicePitch.value = persona.pitch || 1;
  document.querySelectorAll('.msg.morpheus .who').forEach(
    el => el.textContent = persona.name);
}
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
  if (!v.localService) score += 10;
  if (persona.gender === 'female') {
    for (const f of ['female', 'feminina', 'francisca', 'maria', 'luciana',
                     'camila', 'fernanda', 'vitoria', 'vitória'])
      if (name.includes(f)) score += 50;
    for (const m of ['male', 'masculina', 'antonio', 'antônio', 'daniel',
                     'felipe'])
      if (name.includes(m)) score -= 50;
  }
  return score;
}
function sortedVoices() {
  if (!('speechSynthesis' in window)) return [];
  return speechSynthesis.getVoices()
    .map(v => [voiceScore(v), v]).filter(([s]) => s > -1000)
    .sort((a, b) => b[0] - a[0]).map(([, v]) => v);
}
function refreshVoices() {
  const voices = sortedVoices();
  voiceSelect.innerHTML = '';
  for (const v of voices) {
    const opt = document.createElement('option');
    opt.value = v.voiceURI;
    opt.textContent = v.name + ' (' + v.lang + ')';
    voiceSelect.appendChild(opt);
  }
  if (persona.voiceURI &&
      voices.some(v => v.voiceURI === persona.voiceURI))
    voiceSelect.value = persona.voiceURI;
  else if (voices.length) {
    voiceSelect.value = voices[0].voiceURI;
    persona.voiceURI = voices[0].voiceURI;
  }
}
function pickVoice() {
  const voices = sortedVoices();
  return voices.find(v => v.voiceURI === voiceSelect.value) ||
         voices[0] || null;
}
if ('speechSynthesis' in window)
  speechSynthesis.onvoiceschanged = refreshVoices;
function speak(text, force) {
  if ((!voiceOn && !force) || !('speechSynthesis' in window)) return;
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = persona.lang || 'pt-BR';
  utter.rate = parseFloat(voiceRate.value) || 1;
  utter.pitch = parseFloat(voicePitch.value) || 1;
  const voice = pickVoice();
  if (voice) { utter.voice = voice; utter.lang = voice.lang; }
  speechSynthesis.cancel();
  speechSynthesis.speak(utter);
}
personaSelect.addEventListener('change', () => {
  const preset = PERSONAS[personaSelect.value];
  persona = {...persona, ...preset, key: personaSelect.value,
             voiceURI: ''};
  if (persona.key === 'custom' && personaName.value.trim())
    persona.name = personaName.value.trim();
  applyPersona(); refreshVoices(); savePersona();
  speak(persona.greeting, true);
});
personaName.addEventListener('change', () => {
  if (personaName.value.trim()) {
    persona.name = personaName.value.trim();
    persona.greeting = 'Olá, eu sou ' + persona.name + '.';
  }
  applyPersona(); savePersona();
});
voiceSelect.addEventListener('change', () => { savePersona(); });
voiceRate.addEventListener('change', savePersona);
voicePitch.addEventListener('change', savePersona);
document.getElementById('voicePreview').addEventListener('click', () =>
  speak(persona.greeting + ' Esta é a minha voz.', true));
applyPersona();
refreshVoices();
voiceToggle.addEventListener('click', () => {
  voiceOn = !voiceOn;
  voiceToggle.textContent = voiceOn ? '🔊 Voz: ligada' : '🔊 Voz: desligada';
  if (voiceOn) speak(persona.greeting);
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
