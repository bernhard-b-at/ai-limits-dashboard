function resolveLanguage(code) {
  const parts = String(code).toLowerCase().replace(/_/g, '-').split('-');
  if (parts[0] === 'zh') {
    if (parts.includes('hans')) return 'zh-Hans';
    if (parts.includes('hant')) return 'zh-Hant';
    return parts.slice(1).some(part => ['hant', 'tw', 'hk', 'mo'].includes(part)) ? 'zh-Hant' : 'zh-Hans';
  }
  const primary = Object.prototype.hasOwnProperty.call(languageData.aliases, parts[0])
    ? languageData.aliases[parts[0]] : parts[0];
  return Object.prototype.hasOwnProperty.call(languageData.messages, primary) ? primary : null;
}

let activeLanguage = 'en';
let languageRequest = 0;
let currentPreference = 'auto';

function tr(key) {
  return languageData.messages[activeLanguage][key] || languageData.messages.en[key] || key;
}

function localizedStatus(value) {
  const raw = String(value || '').trim();
  const low = raw.toLowerCase();
  const isDe = (activeLanguage || '').startsWith('de');
  const exact = ({
    'No token': isDe ? 'Nicht verbunden' : 'Not connected',
    'No OAuth token': isDe ? 'Nicht verbunden' : 'Not connected',
    'No API key': isDe ? 'Nicht verbunden' : 'Not connected',
    'No limit data': tr('no_data'),
    'No data': tr('no_data'),
    'Session polling disabled': tr('disabled'),
    'Claude is disabled in provider selection': tr('disabled'),
    'kein Token': isDe ? 'Nicht verbunden' : 'Not connected',
    'kein OAuth-Token': isDe ? 'Nicht verbunden' : 'Not connected',
    'kein API-Key': isDe ? 'Nicht verbunden' : 'Not connected',
    'Keine Limitdaten': tr('no_data'),
    'Keine Daten': tr('no_data'),
    'Sessionabfrage deaktiviert': tr('disabled'),
    'Claude ist in der Anbieterauswahl deaktiviert': tr('disabled'),
  })[raw];
  if (exact) return exact;
  if (!raw) return tr('no_data');
  if (low.includes('cli token expired')) {
    return isDe ? 'CLI öffnen (Token abgelaufen)' : 'Open CLI to refresh token';
  }
  if (low.includes('429') || low.includes('rate limit') || low.includes('cooldown')) {
    return isDe ? 'Rate-Limit · wartet…' : 'Rate limit · waiting…';
  }
  if (low.includes('401') || low.includes('403') || low.includes('400') || low.includes('refresh:') || low.includes('invalid_grant') || low.includes('expired')) {
    return isDe ? 'Neu einloggen' : 'Sign in again';
  }
  if (/http\s*5\d\d|500|502|503|504/.test(low)) {
    return isDe ? 'Server gestört · Retry' : 'Provider outage · retrying';
  }
  if (low.includes('timeout') || low.includes('urlerror') || low.includes('timed out') || low.includes('reset') || low.includes('connection')) {
    return isDe ? 'Keine Verbindung' : 'Connection lost';
  }
  return raw;
}

function providerName(provider) {
  if (provider.gpt_account === 'private') return tr('gpt_private');
  if (provider.gpt_account === 'work') return tr('gpt_work');
  return provider.name;
}

function preferenceForBrowser() {
  return (navigator.languages || [navigator.language]).map(resolveLanguage).find(Boolean) || 'en';
}

function applyLanguage(preference) {
  currentPreference = preference || 'auto';
  const code = currentPreference === 'auto' ? preferenceForBrowser() : resolveLanguage(currentPreference) || 'en';
  activeLanguage = code;
  document.documentElement.lang = code;
  document.documentElement.dir = languageData.rtl.includes(code) ? 'rtl' : 'ltr';
  document.querySelectorAll('[data-text]').forEach(el => { el.textContent = tr(el.dataset.text); });
  document.querySelectorAll('[data-label]').forEach(el => { el.setAttribute('aria-label', tr(el.dataset.label)); });
  const picker = document.getElementById('languagePicker');
  if (!picker.options.length) {
    picker.add(new Option(tr('auto'), 'auto'));
    for (const [value, label] of Object.entries(languageData.names)) picker.add(new Option(label, value));
  }
  picker.options[0].text = tr('auto');
  picker.value = currentPreference;
}

function syncLanguage(config) {
  let localPref = null;
  try { localPref = localStorage.getItem('aiLimitsLang'); } catch {}
  const target = localPref || (config && config.language) || 'auto';
  if (!languageRequest && target !== currentPreference) applyLanguage(target);
}

async function connectLanguagePicker(refresh) {
  let initialPref = 'auto';
  try { initialPref = localStorage.getItem('aiLimitsLang') || 'auto'; } catch {}
  applyLanguage(initialPref);
  document.getElementById('languagePicker').addEventListener('change', async event => {
    const previous = currentPreference;
    const language = event.target.value;
    const picker = event.target;
    picker.disabled = true;
    languageRequest++;
    applyLanguage(language);
    try { localStorage.setItem('aiLimitsLang', language); } catch {}
    const feedback = document.getElementById('languageFeedback');
    feedback.textContent = '';
    try {
      const response = await fetch('/api/config', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({language}),
      });
      if (!response.ok && response.status !== 403 && response.status !== 405) {
        throw new Error('Language could not be saved');
      }
    } catch {
      try { localStorage.setItem('aiLimitsLang', previous); } catch {}
      applyLanguage(previous);
      feedback.textContent = tr('save_failed');
    } finally {
      languageRequest--;
      picker.disabled = false;
      refresh();
    }
  });
}
