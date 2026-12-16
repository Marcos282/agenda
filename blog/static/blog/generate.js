document.addEventListener('DOMContentLoaded', () => {
  const panel = document.getElementById('article-generation');
  const form = panel.closest('form');
  const topic = form.elements.suggestion;
  const button = panel.querySelector('button');
  const progress = panel.querySelector('progress');
  const status = panel.querySelector('[role=status]');
  const content = form.elements.content;
  const canvas = content.closest('[data-blog-editor]').querySelector('[data-editor-canvas]');
  const names = ['title', 'subtitle', 'slug', 'summary', 'content', 'seo_title', 'description', 'keyword', 'ai_alt'];
  const values = () => names.map(name => form.elements[name].value);
  topic.closest('.form-row').append(panel);
  panel.hidden = false;
  document.getElementById('generation-unavailable').hidden = true;
  if (form.elements.preview_job.value) button.textContent = 'Gerar novamente com IA';

  async function request(url, options = {}) {
    const response = await fetch(url, {...options, signal: AbortSignal.timeout(options.method === 'POST' ? 150000 : 20000)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'IA indisponível.');
    return {pending: response.status === 202, data};
  }

  button.addEventListener('click', async () => {
    if (!content.hidden || !canvas) {
      status.textContent = 'O editor visual não carregou. Confira os arquivos estáticos do blog.';
      return;
    }
    const suggestion = topic.value;
    if (!suggestion) {
      status.textContent = 'Selecione um assunto disponível para gerar o conteúdo.';
      return;
    }
    const subject = topic.selectedOptions[0].textContent.trim();
    const before = values();
    if ((form.elements.preview_job.value || before.some(value => value.trim())) &&
        !window.confirm('Substituir o texto, o slug, os dados de SEO e a sugestão de capa por uma nova versão?')) return;
    button.disabled = true;
    progress.hidden = false;
    status.textContent = 'Gerando conteúdo com inteligência artificial...';
    try {
      const {data} = await request(button.dataset.url, {
        method: 'POST',
        body: new URLSearchParams({suggestion, csrfmiddlewaretoken: form.elements.csrfmiddlewaretoken.value}),
      });
      const deadline = Date.now() + 300000;
      while (Date.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 2500));
        const result = await request(data.url);
        if (result.pending) continue;
        const {fields, job} = result.data;
        if (String(result.data.suggestion) !== suggestion ||
            names.some(name => typeof fields[name] !== 'string' || !fields[name].trim())) {
          throw new Error('A resposta está incompleta ou pertence a outro assunto.');
        }
        if (topic.value !== suggestion || values().some((value, i) => value !== before[i])) {
          status.textContent = 'O formulário mudou durante a geração. Suas alterações foram mantidas.';
          return;
        }
        // O editor envia o HTML da área visível ao salvar, inclusive em versões antigas.
        canvas.innerHTML = fields.content;
        canvas.dispatchEvent(new Event('input', {bubbles: true}));
        for (const name of names) {
          if (name !== 'content') form.elements[name].value = fields[name];
        }
        form.elements.preview_job.value = job;
        button.textContent = 'Gerar novamente com IA';
        status.textContent = `Conteúdo gerado para “${subject}”. Revise os campos antes de salvar.`;
        return;
      }
      throw new Error('A geração demorou demais.');
    } catch (error) {
      const message = error.constructor === Error && error.message ? error.message : 'A IA está indisponível no momento.';
      status.textContent = message + ' Seus dados foram mantidos. Você pode continuar manualmente.';
    } finally {
      progress.hidden = true;
      button.disabled = false;
    }
  });
});
