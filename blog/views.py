import re
from urllib.parse import urlencode

from django.contrib.syndication.views import Feed
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.text import slugify
from django.views.decorators.http import require_POST, require_safe

from usuarios.seo import breadcrumbs_metadata, page_metadata, platform_url

from .content import sanitize
from .models import Article, Category, Cover, SlugHistory, private_storage


def institutional(request):
    if request.tenant is not None:
        raise Http404


def canonical(path):
    return platform_url().rstrip('/') + path


@require_safe
def listing(request, slug=None):
    institutional(request)
    public = Article.public().select_related('category', 'cover')
    categories = Category.objects.filter(article__in=public).distinct()
    category = get_object_or_404(categories, slug=slug) if slug else None
    query = request.GET.get('q', '').strip()[:120]
    articles = public.filter(category=category) if category else public
    if query:
        articles = articles.filter(Q(title__icontains=query) | Q(summary__icontains=query) | Q(keyword__icontains=query))
    page = Paginator(articles, 12).get_page(request.GET.get('page'))
    path = category.get_absolute_url() if category else reverse('blog:index')
    url = canonical(path)
    if page.number > 1 and not query:
        url += '?' + urlencode({'page': page.number})
    title = f'{category.name} | Blog Tá Combinado' if category else 'Blog Tá Combinado | Gestão e agendamento online'
    if page.number > 1:
        title = f'{title} · Página {page.number}'
    description = (f'Artigos sobre {category.name.lower()} para profissionais e gestores de negócios de atendimento.'
                   if category else 'Guias de gestão, agendamento, divulgação e fidelização para barbearias, salões e outros negócios.')
    crumbs = [('Início', reverse('home')), ('Blog', reverse('blog:index'))]
    if category:
        crumbs.append((category.name, path))
    response = render(request, 'blog/index.html', {
        'page': page, 'query': query, 'category': category, 'categories': categories,
        'featured': page.object_list[0] if not category and not query and page.number == 1 and page.object_list else None,
        'popular': public.filter(views__gt=0).order_by('-views', '-published_at')[:3],
        'search_parameters': urlencode({'q': query}) + '&' if query else '',
        'breadcrumbs': crumbs,
        **page_metadata(title, description, url, breadcrumbs_metadata(crumbs)),
    })
    if query or not page.object_list:
        response['X-Robots-Tag'] = 'noindex, follow'
    return response


def content_blocks(content):
    blocks, used = [], set()
    paragraph = []

    def flush():
        if paragraph:
            blocks.append({'text': ' '.join(paragraph)})
            paragraph.clear()

    for line in content.splitlines():
        match = re.fullmatch(r'(#{2,3})\s+(.+)', line.strip())
        if match:
            flush()
            level, text = len(match[1]), match[2]
            if level == 3 and not any(block.get('level') == 2 for block in blocks):
                level = 2
            unique = base = slugify(text) or 'secao'
            suffix = 2
            while unique in used:
                unique = f'{base}-{suffix}'
                suffix += 1
            used.add(unique)
            blocks.append({'level': level, 'text': text, 'anchor': unique})
        elif line.strip():
            paragraph.append(line.strip())
        else:
            flush()
    flush()
    return blocks


def article_response(request, article, preview=False):
    path = article.get_absolute_url()
    url = canonical(path)
    crumbs = [('Início', reverse('home')), ('Blog', reverse('blog:index')),
              (article.category.name, article.category.get_absolute_url()), (article.title, path)]
    photo = None
    if article.cover_id:
        photo = (reverse('admin:blog_cover_file', args=[article.cover_id]) if preview
                 else reverse('blog:cover', args=[article.slug]))
    breadcrumb = breadcrumbs_metadata(crumbs)
    breadcrumb.pop('@context')
    posting = {
        '@type': 'BlogPosting', 'headline': article.title, 'description': article.description,
        'mainEntityOfPage': url, 'url': url, 'inLanguage': 'pt-BR',
        'author': {'@type': 'Organization' if article.author == 'Equipe Tá Combinado' else 'Person', 'name': article.author},
        'publisher': {'@type': 'Organization', 'name': 'Tá Combinado', 'url': platform_url()},
        'datePublished': article.published_at.isoformat() if article.published_at else None,
        'dateModified': article.updated_at.isoformat(),
    }
    if photo and not preview:
        posting['image'] = canonical(photo)
    rendered_content = None
    blocks = []
    if article.content_format == Article.Format.HTML:
        def image_url(image_id):
            if preview:
                return reverse('admin:blog_cover_file', args=[image_id])
            return reverse('blog:inline_image', args=[article.slug, image_id])

        sanitized = sanitize(article.content, image_url=image_url, anchors=True)
        rendered_content = mark_safe(sanitized.html)
        headings = sanitized.headings
    else:
        blocks = content_blocks(article.content)
        headings = [block for block in blocks if block.get('level')]
    response = render(request, 'blog/article.html', {
        'article': article, 'blocks': blocks, 'rendered_content': rendered_content, 'preview': preview, 'cover_url': photo,
        'outline': headings if len(headings) >= 4 or (article.reading_minutes >= 4 and len(headings) >= 2) else [],
        'related': Article.public().select_related('category').filter(category=article.category).exclude(pk=article.pk)[:3],
        'breadcrumbs': crumbs,
        'share_whatsapp': 'https://wa.me/?' + urlencode({'text': f'{article.title} {url}'}),
        'share_facebook': 'https://www.facebook.com/sharer/sharer.php?' + urlencode({'u': url}),
        'seo_type': 'article', 'seo_image': canonical(photo) if photo and not preview else None,
        'segment_photo_alt': article.cover.alt if photo else '',
        **page_metadata(article.seo_title or f'{article.title} | Tá Combinado',
                        article.description or article.summary, url,
                        None if preview else {'@context': 'https://schema.org', '@graph': [posting, breadcrumb]}),
    })
    if preview:
        response['X-Robots-Tag'] = 'noindex, nofollow'
        response['Cache-Control'] = 'private, no-store'
    return response


@require_safe
def article(request, slug):
    institutional(request)
    public = Article.public().select_related('category', 'cover')
    post = public.filter(slug=slug).first()
    if post is None:
        old = get_object_or_404(SlugHistory.objects.select_related('article'), slug=slug, article__in=public)
        return redirect(old.article, permanent=True)
    return article_response(request, post)


def cover_file(cover):
    try:
        file = private_storage().open(cover.image.name, 'rb')
    except (FileNotFoundError, ValueError) as error:
        raise Http404 from error
    return FileResponse(file, content_type='image/webp')


@require_safe
def cover(request, slug):
    institutional(request)
    post = get_object_or_404(Article.public().select_related('cover'), slug=slug, cover__isnull=False)
    response = cover_file(post.cover)
    response['Cache-Control'] = 'public, max-age=300'
    return response


@require_safe
def inline_image(request, slug, image_id):
    institutional(request)
    post = get_object_or_404(Article.public().only('content', 'content_format'), slug=slug)
    if post.content_format != Article.Format.HTML or image_id not in sanitize(post.content).images:
        raise Http404
    return cover_file(get_object_or_404(Cover, pk=image_id))


@require_POST
def event(request, slug):
    institutional(request)
    field = {'view': 'views', 'cta': 'clicks'}.get(request.POST.get('event'))
    if field is None:
        return HttpResponse(status=400)
    updated = Article.public().filter(slug=slug).update(**{field: F(field) + 1})
    return HttpResponse(status=204 if updated else 404)


class BlogFeed(Feed):
    title = 'Blog Tá Combinado'
    description = 'Dicas de gestão, marketing e agendamento para profissionais de atendimento.'

    def get_object(self, request):
        institutional(request)
        return True

    def link(self):
        return reverse('blog:index')

    def items(self):
        return Article.public().select_related('category')[:20]

    def item_description(self, item):
        from django.utils.html import escape
        return escape(item.summary)

    def item_pubdate(self, item):
        return item.published_at

    def feed_url(self):
        return canonical(reverse('blog:feed'))
