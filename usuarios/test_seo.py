import json
import re
from xml.etree import ElementTree

from PIL import Image

from django.contrib.staticfiles import finders
from django.test import TestCase, override_settings
from django.urls import reverse

from .seo_segments import LEGACY_NICHES, NICHE_PAGES, NICHE_PHOTOS


@override_settings(
    DEBUG=False, TENANT_BASE_DOMAIN='tacombinado.net', ALLOWED_HOSTS=['tacombinado.net'],
    PLATFORM_PUBLIC_URL='https://tacombinado.net/',
)
class InstitutionalSEOTests(TestCase):
    def test_home_social_preview(self):
        asset = 'TaCombinadoAgendamentoFacilotimizada.jpg'
        url = f'https://tacombinado.net/static/{asset}'
        response = self.client.get('/', HTTP_HOST='tacombinado.net', secure=True)
        head = response.content.decode().split('</head>')[0]
        with Image.open(finders.find(asset)) as image:
            self.assertEqual(image.format, 'JPEG')
            expected = {
                'og:image': url, 'og:image:secure_url': url, 'og:image:type': 'image/jpeg',
                'og:image:width': str(image.width), 'og:image:height': str(image.height),
                'og:image:alt': 'Tá Combinado - Sistema de Agendamento Online',
                'twitter:card': 'summary_large_image', 'twitter:image': url,
            }
        for key, value in expected.items():
            attr = 'property' if key.startswith('og:') else 'name'
            self.assertEqual(head.count(f'{attr}="{key}"'), 1, key)
            self.assertIn(f'<meta {attr}="{key}" content="{value}">', head)

    def test_indexable_pages_have_unique_metadata_shared_with_social_cards(self):
        seen_titles, seen_descriptions = set(), set()
        pages = ['home', 'manual', 'politica_privacidade', *NICHE_PAGES]
        for name in pages:
            with self.subTest(name=name):
                path = reverse(name)
                response = self.client.get(path, HTTP_HOST='tacombinado.net', secure=True)
                self.assertEqual(response.status_code, 200)
                self.assertNotIn('X-Robots-Tag', response)
                self.assertNotRegex(response.content.decode(), r'<meta name="robots"[^>]*noindex')
                self.assertContains(response, f'<link rel="canonical" href="https://tacombinado.net{path}">', count=1)
                html = response.content.decode()
                title = re.search(r'<title>(.*?)</title>', html)[1]
                description = re.search(r'<meta name="description" content="([^"]+)">', html)[1]
                self.assertNotIn(title, seen_titles)
                self.assertNotIn(description, seen_descriptions)
                seen_titles.add(title)
                seen_descriptions.add(description)
                self.assertEqual(len(re.findall(r'<h1[\s>]', html)), 1)
                self.assertContains(response, f'<meta property="og:title" content="{title}">')
                self.assertContains(response, f'<meta name="twitter:description" content="{description}">')
                if name == 'politica_privacidade':
                    continue
                schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html)[1])
                if name in NICHE_PAGES:
                    self.assertEqual(schema['@type'], 'BreadcrumbList')
                    self.assertContains(response, f'<h1>{NICHE_PAGES[name]["title"]}</h1>')
                    self.assertContains(response, f'href="{reverse("registro")}"')
                    photo, alt = NICHE_PHOTOS[name]
                    asset = f'usuarios/nichos/{photo}'
                    self.assertIsNotNone(finders.find(asset))
                    for other in NICHE_PAGES.keys() - {name}:
                        self.assertContains(response, f'href="{reverse(other)}"')
                    self.assertContains(response, f'alt="{alt}"')
                    self.assertContains(response, f'<meta property="og:image" content="https://tacombinado.net/static/{asset}">')
                elif name == 'home':
                    self.assertContains(response, '<title>Sistema de Agendamento para Barbearia e WhatsApp | Tá Combinado</title>')
                    self.assertContains(response, '<h1>Sistema de agendamento online para <span>barbearias, salões de beleza e clínicas.</span></h1>', html=True)
                    self.assertContains(response, '<p>Organize sua agenda, reduza faltas com lembretes pelo WhatsApp e permita que seus clientes agendem horários online, 24 horas por dia.</p>', html=True)
                    self.assertContains(response, f'<meta property="og:description" content="{description}">')
                    self.assertContains(response, 'Sistema de Agendamento Online para Barbearias e Profissionais')
                    self.assertEqual({entry['@type'] for entry in schema['@graph']},
                                     {'Organization', 'WebSite', 'SoftwareApplication'})
                    for key in NICHE_PAGES:
                        self.assertContains(response, f'href="{reverse(key)}"')
                else:
                    self.assertEqual(schema['@type'], 'WebPage')

    def test_institutional_sitemap_and_robots(self):
        response = self.client.get(reverse('sitemap'), HTTP_HOST='tacombinado.net', secure=True)
        root = ElementTree.fromstring(response.content)
        namespace = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
        paths = [reverse(name) for name in ('home', 'manual', 'politica_privacidade')]
        paths.extend(reverse(name) for name in NICHE_PAGES)
        self.assertCountEqual(
            [node.text for node in root.iter(namespace + 'loc')],
            [f'https://tacombinado.net{path}' for path in paths],
        )
        robots = self.client.get(reverse('robots'), HTTP_HOST='tacombinado.net', secure=True)
        self.assertContains(robots, 'Sitemap: https://tacombinado.net/sitemap.xml')
        panel = self.client.get(reverse('painel:inicio'), HTTP_HOST='tacombinado.net', secure=True)
        self.assertEqual(panel['X-Robots-Tag'], 'noindex, nofollow')
        with override_settings(DEBUG=True):
            dev_robots = self.client.get(reverse('robots'), HTTP_HOST='tacombinado.net', secure=True)
            self.assertContains(dev_robots, 'Disallow: /')

    def test_legacy_niches_redirect_permanently(self):
        for legacy, replacement in LEGACY_NICHES.items():
            with self.subTest(legacy=legacy):
                response = self.client.get(reverse(legacy), HTTP_HOST='tacombinado.net', secure=True)
                self.assertRedirects(response, reverse(replacement), status_code=301)

    def test_home_and_crawler_endpoints_support_head(self):
        for route in ('home', 'robots', 'sitemap'):
            with self.subTest(route=route):
                url = reverse(route)
                head = self.client.head(url, HTTP_HOST='tacombinado.net', secure=True)
                get = self.client.get(url, HTTP_HOST='tacombinado.net', secure=True)
                self.assertEqual(head.status_code, 200)
                self.assertEqual(head['Content-Type'], get['Content-Type'])
                self.assertEqual(head.content, b'')
