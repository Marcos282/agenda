(() => {
  const menu = document.querySelector('[data-whatsapp-status]');
  if (!menu) return;

  const buttons = [menu, ...document.querySelectorAll('[data-whatsapp-link]')];
  const badges = document.querySelectorAll('[data-whatsapp-badge]');
  const number = document.querySelector('[data-whatsapp-number]');
  const error = document.querySelector('[data-whatsapp-error]');
  const url = new URL(menu.dataset.whatsappStatus, location.href);
  if (badges.length) url.searchParams.set('details', '1');

  const labels = {
    checking: 'Verificando conexão',
    open: 'Conectado',
    close: 'Desconectado',
    connecting: 'Conectando',
    unknown: 'Status indisponível',
  };

  function displayButtons(state) {
    const label = labels[state];
    for (const button of buttons) {
      button.dataset.state = state;
      button.title = 'WhatsApp — ' + label;
      button.setAttribute('aria-label', button.textContent.trim() + ' — ' + label);
    }
  }

  function display({state, kind, number: phone}) {
    displayButtons(state);
    for (const badge of badges) {
      badge.dataset.state = state;
      badge.classList.remove('online', 'offline', 'pending', 'unknown');
      badge.classList.add(kind);
      badge.querySelector('span').textContent = labels[state];
    }
    if (number) {
      number.textContent = phone || ({
        open: 'Número não informado pela API.',
        unknown: 'Indisponível no momento.',
      }[state] || 'Nenhum número conectado.');
    }
    if (error) error.hidden = state !== 'unknown';
  }

  let pending = false;
  async function refresh() {
    if (document.hidden || pending) return;
    pending = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 20000);
    try {
      const response = await fetch(url, {signal: controller.signal, redirect: 'error'});
      if (!response.ok) throw new Error();
      display(await response.json());
    } catch {
      display({state: 'unknown', kind: 'unknown'});
    } finally {
      clearTimeout(timeout);
      pending = false;
    }
  }

  if (badges.length) {
    // A página de configuração já recebeu a conexão atual do servidor.
    displayButtons(badges[0].dataset.state);
  } else {
    displayButtons('checking');
    refresh();
  }
  setInterval(refresh, 30000);
  document.addEventListener('visibilitychange', refresh);
})();
