(() => {
  const article = document.querySelector('[data-blog-article]');
  const category = document.querySelector('[data-blog-category]');
  const analyticsAllowed = navigator.globalPrivacyControl !== true && navigator.doNotTrack !== '1';

  function analytics(name, data) {
    if (analyticsAllowed && typeof window.gtag === 'function') window.gtag('event', name, data);
  }

  if (category) analytics('blog_category_view', { category_slug: category.dataset.blogCategory });
  if (!article) return;

  const slug = article.dataset.blogArticle;
  const token = article.querySelector('[name=csrfmiddlewaretoken]')?.value;
  function record(event) {
    if (!token || !analyticsAllowed) return;
    const body = new FormData();
    body.set('csrfmiddlewaretoken', token);
    body.set('event', event);
    navigator.sendBeacon(article.dataset.eventUrl, body);
  }

  record('view');
  analytics('blog_article_view', { article_slug: slug });
  article.querySelector('[data-blog-cta]')?.addEventListener('click', event => {
    record('cta');
    analytics('blog_cta_click', { article_slug: slug });
    if (event.currentTarget.dataset.blogCta === 'registro') {
      analytics('blog_signup_click', { article_slug: slug });
    }
  });
  article.querySelector('[data-blog-share]')?.addEventListener('click', () => {
    analytics('blog_share_whatsapp', { article_slug: slug });
  });
  const copy = article.querySelector('[data-blog-copy]');
  copy?.addEventListener('click', async () => {
    const feedback = article.querySelector('[data-blog-copy-status]');
    try {
      await navigator.clipboard.writeText(copy.dataset.blogCopy);
      feedback.textContent = 'Link copiado.';
    } catch {
      feedback.textContent = copy.dataset.blogCopy;
    }
  });
})();
