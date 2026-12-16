import json
from urllib.parse import urljoin, urlsplit
from xml.sax.saxutils import escape

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.http import require_safe
from tenants.pricing import monthly_price

from .seo_segments import LEGACY_NICHES, NICHE_PAGES, NICHE_PHOTOS


def platform_url():
    value = settings.PLATFORM_PUBLIC_URL
    parsed = urlsplit(value)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username
            or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
        raise ImproperlyConfigured('PLATFORM_PUBLIC_URL deve ser a URL HTTPS da plataforma, sem caminho ou parâmetros.')
    return value.rstrip('/') + '/'


def page_metadata(title, description, url, data=None):
    return {
        'seo_title': title, 'seo_description': description, 'seo_url': url,
        'seo_json': json.dumps(data, ensure_ascii=False).replace('<', '\\u003c') if data else '',
    }


def institutional_url(name, **kwargs):
    return platform_url().rstrip('/') + reverse(name, kwargs=kwargs)


def platform_metadata():
    url = platform_url()
    title = 'Sistema de Agendamento para Barbearia e WhatsApp | Tá Combinado'
    description = (
        'Sistema de agendamento online para barbearias, barbeiros, salões de beleza, dentistas, podólogas e clínicas. '
        'Agendamento com WhatsApp, confirmações automáticas e agenda online.'
    )
    data = {
        '@context': 'https://schema.org',
        '@graph': [
            {'@type': 'Organization', '@id': url + '#organization', 'name': 'Tá Combinado', 'url': url},
            {'@type': 'WebSite', '@id': url + '#website', 'name': 'Tá Combinado',
             'url': url, 'inLanguage': 'pt-BR', 'publisher': {'@id': url + '#organization'}},
            {'@type': 'SoftwareApplication', 'name': 'Tá Combinado', 'url': url,
             'applicationCategory': 'BusinessApplication', 'operatingSystem': 'Web',
             'description': description,
             'offers': [
                 {'@type': 'Offer', 'name': 'Plano Profissional', 'price': f'{monthly_price():.2f}',
                  'priceCurrency': 'BRL', 'description': 'Acesso por 30 dias com profissionais e agendas ilimitados.'},
             ]},
        ],
    }
    return {
        **page_metadata(title, description, url, data),
        'seo_image': urljoin(url, static('TaCombinadoAgendamentoFacilotimizada.jpg')),
        'seo_image_alt': 'Tá Combinado - Sistema de Agendamento Online',
        'seo_image_type': 'image/jpeg',
        'seo_image_width': 1672,
        'seo_image_height': 941,
    }


def breadcrumbs_metadata(breadcrumbs):
    root = platform_url().rstrip('/')
    return {
        '@context': 'https://schema.org',
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': index, 'name': label, 'item': root + path}
            for index, (label, path) in enumerate(breadcrumbs, start=1)
        ],
    }


def niche_links():
    return [(slug, content['label']) for slug, content in NICHE_PAGES.items()]


@require_safe
def segment_page(request, slug):
    if request.tenant is not None:
        raise Http404
    if slug in LEGACY_NICHES:
        return redirect(LEGACY_NICHES[slug], permanent=True)
    content = NICHE_PAGES[slug]
    title = f"{content['title']} | Tá Combinado"
    url = institutional_url(slug)
    breadcrumbs = [('Início', reverse('home')), (content['label'], reverse(slug))]
    photo, alt = NICHE_PHOTOS[slug]
    photo_url = static(f'usuarios/nichos/{photo}')
    return render(request, 'usuarios/seo_segment.html', {
        'segment': content,
        'segment_photo': photo_url,
        'segment_photo_alt': alt,
        'seo_image_alt': alt,
        'seo_image': urljoin(platform_url(), photo_url),
        'breadcrumbs': breadcrumbs,
        'segment_links': [(route, label) for route, label in niche_links() if route != slug],
        **page_metadata(title, content['description'], url, breadcrumbs_metadata(breadcrumbs)),
    })


@require_safe
def privacy_page(request):
    return render(request, 'usuarios/politica_privacidade.html', {
        'institutional_home': platform_url(),
        **page_metadata(
            'Política de Privacidade · Tá Combinado',
            'Saiba como o Tá Combinado trata dados pessoais, protege informações e recebe solicitações relacionadas à privacidade.',
            institutional_url('politica_privacidade'),
        ),
    })


def tenant_metadata(*, tenant, profissional=None, address=''):
    root = f'https://{tenant.subdomain}.{settings.STORE_BASE_DOMAIN}'
    path = reverse('home_profissional', args=[profissional.pk]) if profissional else reverse('home')
    url = root + path
    name = f'{profissional.nome} — {tenant.nome}' if profissional else tenant.nome
    title = f'{name} | Serviços e agendamento online'
    description = f'Conheça os serviços de {name} e agende seu horário online.'
    if address:
        description += f' Endereço: {address}.'
    business = {'@type': 'Organization', '@id': root + '/#estabelecimento', 'name': tenant.nome, 'url': root + '/'}
    if address:
        business['address'] = address
    data = {'@context': 'https://schema.org', '@graph': [
        business,
        {'@type': 'WebPage', '@id': url + '#pagina', 'name': title, 'description': description,
         'url': url, 'inLanguage': 'pt-BR', 'about': {'@id': business['@id']}},
    ]}
    return {'seo_title': title, 'seo_description': description, 'seo_url': url,
            'seo_json': json.dumps(data, ensure_ascii=False).replace('<', '\\u003c')}


@require_safe
def robots(request):
    if settings.DEBUG:
        text = 'User-agent: *\nDisallow: /\n'
    elif request.tenant is None:
        text = f'User-agent: *\nAllow: /\nSitemap: {platform_url()}sitemap.xml\n'
    else:
        text = f'User-agent: *\nAllow: /\nSitemap: https://{request.tenant.subdomain}.{settings.STORE_BASE_DOMAIN}/sitemap.xml\n'
    return HttpResponse(text, content_type='text/plain; charset=utf-8')


@require_safe
def sitemap(request):
    location = ''
    if not settings.DEBUG and request.tenant is None:
        pages = ['home', 'manual', 'politica_privacidade', *NICHE_PAGES]
        from blog.models import Article, Category

        urls = [institutional_url(name) for name in pages]
        published = Article.public()
        if published.exists():
            urls.append(institutional_url('blog:index'))
            blog_categories = Category.objects.filter(article__in=published).distinct()
            urls.extend(institutional_url('blog:category', slug=slug)
                        for slug in blog_categories.values_list('slug', flat=True))
            urls.extend(institutional_url('blog:article', slug=slug)
                        for slug in published.values_list('slug', flat=True))
        location = ''.join(f'<url><loc>{escape(url)}</loc></url>' for url in urls)
    elif not settings.DEBUG and request.tenant is not None:
        from profissionais.models import Profissional
        root = f'https://{request.tenant.subdomain}.{settings.STORE_BASE_DOMAIN}'
        paths = [reverse('home')]
        paths.extend(reverse('home_profissional', args=[pk]) for pk in
                     Profissional.objects.for_tenant(request.tenant).ativos().values_list('pk', flat=True)[:49999])
        location = ''.join(f'<url><loc>{escape(root + path)}</loc></url>' for path in paths)
    return HttpResponse(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + location + '</urlset>',
        content_type='application/xml',
    )


class SearchIndexMiddleware:
    private_prefixes = (
        '/painel/', '/admin/', '/login/', '/logout/', '/conta/', '/registro',
        '/cadastro/', '/agendamentos/', '/pagamentos/', '/integracoes/',
        '/lembrar-senha/', '/redefinir-senha/', '/senha-redefinida/',
        '/teste', '/testezap', '/whatsapp/',
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        filtered_search = bool(request.GET.get('q')) and (request.path_info == '/' or request.path_info.startswith('/profissional/'))
        if settings.DEBUG or request.path_info.startswith(self.private_prefixes):
            response['X-Robots-Tag'] = 'noindex, nofollow'
        elif filtered_search:
            response['X-Robots-Tag'] = 'noindex, follow'
        return response
