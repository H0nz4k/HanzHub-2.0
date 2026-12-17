'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const station = $('radio-station');
  if (!station || station.dataset.bound) return;
  station.dataset.bound = '1';
  const audio = $('radio-audio');
  const play = $('radio-play');
  const stop = $('radio-stop');
  const status = $('radio-status');
  const now = $('radio-now');
  const presetsPath = '/api/radio/presets';
  let stations = [];
  let generation = 0;
  let attempt = 0;
  let requested = false;
  let audible = false;
  let pending = null;
  const selected = () => stations.find(item => item.id === station.value);
  const logos = new Map();

  // Keep the existing host template, including its FM/SDR editor and audio controls.
  const row = document.createElement('div');
  row.className = 'radio-current';
  now.before(row);
  const picture = document.createElement('div');
  picture.className = 'radio-art';
  const cover = new Image();
  cover.alt = '';
  cover.hidden = true;
  picture.append(cover);
  const details = document.createElement('div');
  const badge = new Image();
  badge.alt = '';
  badge.hidden = true;
  const artist = document.createElement('p');
  artist.className = 'radio-artist';
  const source = document.createElement('a');
  source.textContent = 'Apple Music';
  source.hidden = true;
  source.rel = 'noopener noreferrer';
  source.target = '_blank';
  details.append(status, now, artist, source);
  row.append(picture, details);
  const choices = document.createElement('div');
  choices.className = 'radio-choices';
  choices.setAttribute('role', 'group');
  choices.setAttribute('aria-label', 'Stanice');

  function imageURL(data) {
    return typeof data === 'string' && data.length <= 128000 && /^\/9j\/[a-zA-Z0-9+/]*={0,2}$/.test(data)
      ? 'data:image/jpeg;base64,' + data : '';
  }

  function showImage(image, url) {
    if (url === image.getAttribute('src')) return;
    image.hidden = true;
    image.removeAttribute('src');
    if (!url) return;
    image.onload = () => { if (image.getAttribute('src') === url) image.hidden = false; };
    image.onerror = () => {
      if (image.getAttribute('src') !== url) return;
      image.hidden = true;
      const fallback = logos.get(station.value);
      if (image === cover && fallback && fallback !== url) showImage(image, fallback);
    };
    image.src = url;
  }

  function renderMetadata(info, fallback) {
    const track = info.title && info.song && info.artist;
    const logo = imageURL(info.logo);
    if (logo) logos.set(station.value, logo);
    const art = info.title && imageURL(info.cover);
    const logoURL = logos.get(station.value);
    showImage(cover, art || logoURL);
    showImage(badge, art && logoURL);
    cover.alt = art ? 'Obal skladby ' + (info.song || info.title) : 'Logo ' + (selected()?.name || '');
    const primary = (track ? info.song : info.title) || fallback;
    if (now.textContent !== primary) now.textContent = primary;
    artist.textContent = track ? info.artist : '';
    artist.hidden = !track;
    source.hidden = !(art && typeof info.artwork_link === 'string' && info.artwork_link.startsWith('https://music.apple.com/'));
    if (source.hidden) source.removeAttribute('href');
    else source.href = info.artwork_link;
  }

  async function request(path, options) {
    const reply = await fetch(path, {cache: 'no-store', signal: AbortSignal.timeout(6000), ...options});
    const data = await reply.json();
    if (!reply.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Požadavek se nepodařilo ověřit.');
    return data;
  }

  async function refreshTitle() {
    if (!audible || pending || document.hidden) return;
    const turn = generation;
    const controller = new AbortController();
    pending = controller;
    const timer = setTimeout(() => controller.abort(), 5500);
    let info = {};
    try {
      const params = new URLSearchParams({station: station.value, stream: attempt});
      info = await request('/api/radio/title?' + params, {signal: controller.signal});
    } catch {
      // Only artwork and text expire. Audio continues independently.
    } finally {
      clearTimeout(timer);
      if (pending === controller) pending = null;
    }
    if (turn === generation && audible) renderMetadata(info || {}, 'Bez názvu skladby');
  }

  function clearTitle(text) {
    generation++;
    pending?.abort();
    pending = null;
    audible = false;
    renderMetadata({}, text);
  }

  function selectStation() {
    status.replaceChildren(badge, selected()?.name || '');
    for (const button of choices.children) {
      button.setAttribute('aria-pressed', String(button.value === station.value));
    }
  }

  function reset() {
    requested = false;
    clearTitle('Přehrávání je zastavené');
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    stop.disabled = true;
    selectStation();
  }

  function connect() {
    const item = selected();
    const url = item?.urls[attempt];
    if (!url) {
      reset();
      now.textContent = 'Stream se nepodařilo přehrát';
      return;
    }
    clearTitle('Připojuji ke streamu…');
    selectStation();
    audio.src = url;
    const turn = generation;
    audio.play().catch(error => {
      if (error.name === 'NotAllowedError' && requested && turn === generation) now.textContent = 'Spusť přehrávání ovladačem zvuku';
    });
  }

  request('/api/radio/stations').then(config => {
    stations = config.stations || [];
    for (const item of stations) station.add(new Option(item.name, item.id));
    if (!stations.length) throw Error();
    if (stations.length <= 5) {
      for (const item of stations) {
        const button = document.createElement('button');
        button.type = 'button';
        button.value = item.id;
        button.textContent = item.name;
        button.className = 'button';
        button.onclick = () => {
          if (station.value === item.id) return;
          station.value = item.id;
          station.dispatchEvent(new Event('change'));
        };
        choices.append(button);
      }
      station.before(choices);
      station.hidden = true;
      document.querySelector('label[for="radio-station"]').hidden = true;
    }
    let volume = null;
    try { volume = localStorage.getItem('hanzhub-radio-volume'); } catch {}
    audio.volume = volume !== null && Number.isFinite(Number(volume))
      ? Math.min(1, Math.max(0, Number(volume))) : (config.volume ?? 40) / 100;
    audio.addEventListener('volumechange', () => {
      try { localStorage.setItem('hanzhub-radio-volume', String(audio.volume)); } catch {}
    });
    play.disabled = station.disabled = false;
    reset();
  }).catch(() => { status.textContent = 'Stanice nejsou dostupné.'; });

  play.onclick = () => {
    requested = true;
    attempt = 0;
    stop.disabled = false;
    connect();
  };
  stop.onclick = reset;
  station.onchange = () => requested ? play.click() : reset();
  audio.addEventListener('error', () => { if (requested) { attempt++; connect(); } });
  audio.addEventListener('playing', () => {
    if (!requested) return;
    audible = true;
    now.textContent = 'Načítám název skladby…';
    refreshTitle();
  });
  audio.addEventListener('pause', () => { if (requested && audio.paused) clearTitle('Přehrávání je pozastavené'); });
  audio.addEventListener('waiting', () => { if (requested) clearTitle('Čekám na stream…'); });
  audio.addEventListener('ended', () => { if (requested) reset(); });
  setInterval(refreshTitle, 4000);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && audible) {
      clearTitle('Načítám název skladby…');
      audible = true;
    } else refreshTitle();
  });

  const form = $('radio-preset-form');
  const name = $('radio-preset-name');
  const frequency = $('radio-preset-freq');
  const mode = $('radio-preset-mode');
  const message = $('radio-preset-status');
  let editing = null;
  function edit(row = null) {
    editing = row;
    form.hidden = false;
    name.value = row?.name || '';
    frequency.value = row ? String(row.carrier_freq_hz / 1e6) : '';
    mode.querySelector('option[data-original]')?.remove();
    const modulation = row?.modulation || 'wfm';
    if (![...mode.options].some(option => option.value === modulation)) {
      const option = new Option(modulation.toUpperCase(), modulation);
      option.dataset.original = '';
      mode.add(option);
    }
    mode.value = modulation;
    name.focus();
  }
  async function readPresets() {
    const data = await request(presetsPath);
    $('radio-presets').replaceChildren(...data.map(row => {
      const li = document.createElement('li');
      const button = document.createElement('button');
      button.className = 'button';
      button.type = 'button';
      button.onclick = () => edit(row);
      const title = document.createElement('strong');
      title.textContent = row.name;
      const info = document.createElement('small');
      info.textContent = (row.carrier_freq_hz / 1e6).toLocaleString('cs', {maximumFractionDigits: 6}) +
        ' MHz · ' + row.modulation.toUpperCase();
      button.append(title, info);
      li.append(button);
      return li;
    }));
    return data;
  }
  $('radio-presets-jump').onclick = () => {
    $('radio-fm').scrollIntoView({block: 'start'});
    $('radio-fm').focus({preventScroll: true});
  };
  $('radio-preset-new').onclick = () => edit();
  $('radio-preset-cancel').onclick = () => {
    form.hidden = true;
    $('radio-preset-new').focus();
  };
  form.onsubmit = async event => {
    event.preventDefault();
    const submit = form.querySelector('[type=submit]');
    const previous = editing;
    const payload = {
      name: name.value.trim(), carrier_freq_hz: Math.round(frequency.valueAsNumber * 1e6),
      modulation: mode.value,
    };
    if (!previous) payload.band = mode.value === 'wfm' ? 'broadcast-fm' : 'unknown';
    submit.disabled = true;
    message.textContent = 'Ukládám…';
    try {
      const saved = await request(presetsPath + (previous ? '/' + previous.id : ''), {
        method: previous ? 'PATCH' : 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload),
      });
      const rows = await readPresets();
      if (!rows.some(row => row.id === saved.id && row.name === payload.name &&
          row.carrier_freq_hz === payload.carrier_freq_hz && row.modulation === payload.modulation)) {
        throw Error('Uložení se nepodařilo ověřit v seznamu.');
      }
      form.hidden = true;
      message.textContent = 'Předvolba uložena.';
    } catch (error) {
      message.textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  };
  readPresets().then(rows => { message.textContent = rows.length ? '' : 'Žádná uložená předvolba.'; })
    .catch(error => { message.textContent = error.message; });
})();
