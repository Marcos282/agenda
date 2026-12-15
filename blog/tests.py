from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from threading import Barrier
from unittest.mock import patch
from xml.etree import ElementTree

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from tenants.models import Tenant
from usuarios.models import User

from .ai import AIError, enqueue, process_one, response_text
from .editorial import EDITORIAL_ZONE, publish_due, transition
from .images import normalize_cover
from .models import AIJob, Article, Category, Configuration, Cover, PublicationLog, Suggestion

HOST = {'HTTP_HOST': 'tacombinado.net', 'secure': True}
SITE = override_settings(DEBUG=False, TENANT_BASE_DOMAIN='tacombinado.net',
                         ALLOWED_HOSTS=['.tacombinado.net'], PLATFORM_PUBLIC_URL='https://tacombinado.net/')


def sample_article(category, cover=None, **overrides):
    return Article.objects.create(**{
        'title': 'Agenda para você', 'summary': 'Uma descrição de exemplo.', 'content': '## Preparação\n\nOrganize o atendimento.',
        'description': 'Guia prático para receber reservas.', 'category': category, 'cover': cover, **overrides,
    })


@SITE
class BlogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name='Agendas')
        cls.cover = Cover.objects.create(image='test.webp', alt='Agenda profissional', approved_at=timezone.now())
        cls.editor = User.objects.create_superuser('editor@example.test', 'SenhaSegura-Edição2026')
        cls.tenant = Tenant.objects.create(nome='Loja teste', subdomain='loja')

    def approve(self, article, action='approve', day=None):
        return transition(article.pk, action, self.editor, day)

    def publish(self, article):
        self.approve(article)
        return self.approve(article, 'publish')

    def test_seed_and_slug_rules(self):
        self.assertEqual(Suggestion.objects.filter(status=Suggestion.Status.SUGGESTED).count(), 20)
        first = Article.objects.get(title='Como ganhar dinheiro cortando cabelo')
        self.assertEqual(first.status, Article.Status.DRAFT)
        self.assertIsNone(first.published_at)
        self.assertEqual(sample_article(self.category).slug, 'agenda-para-voce')
        self.assertEqual(sample_article(self.category).slug, 'agenda-para-voce-2')
        self.assertEqual(sample_article(self.category, title='Feed').slug, 'feed-2')

    def test_admin_permission_and_tenant_isolation(self):
        dashboard = reverse('admin:blog_overview')
        self.assertEqual(self.client.get(dashboard, **HOST).status_code, 302)
        tenant_editor = User.objects.create_user('staff@example.test', 'Senha-Edição2026', tenant=self.tenant, is_staff=True)
        self.client.force_login(tenant_editor)
        self.assertEqual(self.client.get(dashboard, HTTP_HOST='loja.tacombinado.net', secure=True).status_code, 404)
        self.assertIn(self.client.get(dashboard, **HOST).status_code, (302, 403))
        self.client.logout()
        self.assertEqual(self.client.get(reverse('blog:index'), HTTP_HOST='loja.tacombinado.net', secure=True).status_code, 404)
        self.assertEqual(self.client.get(reverse('blog:feed'), HTTP_HOST='loja.tacombinado.net', secure=True).status_code, 404)
        self.client.force_login(self.editor)
        for name in ('blog_overview', 'blog_calendar', 'blog_suggestion_changelist', 'blog_article_changelist',
                     'blog_cover_changelist', 'blog_configuration_changelist', 'blog_aijob_changelist'):
            self.assertEqual(self.client.get(reverse(f'admin:{name}'), **HOST).status_code, 200, name)
        self.assertContains(self.client.get(reverse('admin:index'), **HOST), 'Calendário editorial')
        for name, model in [('article', Article), ('configuration', Configuration)]:
            self.assertEqual(self.client.get(reverse(f'admin:blog_{name}_change', args=[model.objects.first().pk]), **HOST).status_code, 200)

    def test_approval_and_cover_validation(self):
        article = sample_article(self.category)
        with self.assertRaises(ValidationError):
            self.approve(article)
        with self.assertRaises(ValidationError):
            self.approve(article, 'publish')
        article.cover = self.cover
        article.save()
        with self.assertRaises(ValidationError):
            self.approve(article, 'publish')
        approved = self.approve(article, 'approve_next')
        self.assertEqual(approved.status, Article.Status.SCHEDULED)
        approved.content += '\n\nParágrafo editorial novo.'
        approved.save()
        approved.refresh_from_db()
        self.assertEqual(approved.status, Article.Status.REVIEW)
        self.assertIsNone(approved.approved_at)
        self.assertIsNone(approved.scheduled_for)
        with self.assertRaises(ValidationError):
            self.approve(approved, 'publish')

    def test_manual_publish_requires_post_confirmation_and_csrf(self):
        article = self.approve(sample_article(self.category, self.cover))
        url = reverse('admin:blog_editorial', args=[article.pk])
        self.client.force_login(self.editor)
        self.assertContains(self.client.get(url + '?operation=publish', **HOST), 'Confirmar')
        self.assertEqual(self.client.post(url, {'operation': 'publish'}, **HOST).status_code, 403)
        from django.test import Client
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.editor)
        self.assertEqual(protected.post(url, {'operation': 'publish', 'confirm': 'yes'}, **HOST).status_code, 403)
        article.refresh_from_db()
        self.assertEqual(article.status, Article.Status.APPROVED)
        self.assertEqual(self.client.post(url, {'operation': 'publish', 'confirm': 'yes'}, **HOST).status_code, 302)
        article.refresh_from_db()
        self.assertEqual(article.status, Article.Status.PUBLISHED)

    def test_scheduler_at_local_time_and_after_outage(self):
        start = datetime(2026, 12, 14, 17, tzinfo=EDITORIAL_ZONE)
        with patch('blog.editorial.local_now', wraps=lambda now=None: now or start):
            first = self.approve(sample_article(self.category, self.cover), 'approve_next')
            second = self.approve(sample_article(self.category, self.cover), 'approve_next')
            self.assertEqual(first.scheduled_for, date(2026, 12, 14))
            self.assertEqual(second.scheduled_for, date(2026, 12, 15))
            self.assertEqual(publish_due(start.replace(hour=18, minute=59)), 'antes do horário')
            after_downtime = start.replace(day=16, hour=19)
            self.assertIn('publicado', publish_due(after_downtime))
            self.assertEqual(publish_due(after_downtime + timedelta(minutes=5)), 'publicação diária já realizada')
            first.refresh_from_db()
            second.refresh_from_db()
            self.assertEqual(first.status, Article.Status.PUBLISHED)
            self.assertEqual(second.status, Article.Status.SCHEDULED)
            self.assertEqual(PublicationLog.objects.filter(daily_slot=after_downtime.date()).count(), 1)
            self.assertIn('publicado', publish_due(after_downtime + timedelta(days=1)))

    def test_public_routes_feed_search_history_and_sitemap(self):
        draft = sample_article(self.category, self.cover, title='Congelado')
        article = self.publish(sample_article(self.category, self.cover, content='## Teste\n\n<script>alert(1)</script>'))
        self.assertEqual(self.client.get(draft.get_absolute_url(), **HOST).status_code, 404)
        self.assertEqual(self.client.get(reverse('blog:cover', args=[draft.slug]), **HOST).status_code, 404)
        response = self.client.get(article.get_absolute_url(), **HOST)
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '"@type": "BlogPosting"')
        self.assertContains(response, '<meta property="og:type" content="article">')
        self.assertContains(self.client.get(reverse('blog:index'), **HOST), article.title)
        self.assertContains(self.client.get(self.category.get_absolute_url(), **HOST), article.title)
        self.assertContains(self.client.get(reverse('blog:feed'), **HOST), article.title)
        search = self.client.get(reverse('blog:index'), {'q': 'Congelado'}, **HOST)
        self.assertEqual(search['X-Robots-Tag'], 'noindex, follow')
        self.assertContains(search, 'Nenhum artigo')
        original = article.get_absolute_url()
        article.slug = 'novo-endereco'
        article.save()
        self.assertRedirects(self.client.get(original, **HOST), article.get_absolute_url(), status_code=301)
        sitemap_response = self.client.get(reverse('sitemap'), **HOST)
        sitemap = ElementTree.fromstring(sitemap_response.content)
        locations = [node.text for node in sitemap.iter() if node.tag.endswith('}loc')]
        self.assertIn('https://tacombinado.net' + article.get_absolute_url(), locations)
        self.assertIn('https://tacombinado.net/manual/', locations)
        self.assertNotIn('https://tacombinado.net' + original, locations)
        self.assertNotIn('https://tacombinado.net' + draft.get_absolute_url(), locations)
        self.client.force_login(self.editor)
        preview = self.client.get(reverse('admin:blog_preview', args=[draft.pk]), **HOST)
        self.assertContains(preview, draft.title)
        self.assertEqual(preview['X-Robots-Tag'], 'noindex, nofollow')

    def test_api_failures_and_cost_limit(self):
        config = Configuration.current()
        config.ai_enabled = True
        config.input_rate = config.output_rate = Decimal('1')
        config.daily_limit = 1
        config.save()
        job = enqueue(AIJob.Kind.SUGGEST, self.editor, count=5)
        with patch('blog.ai.request_openai', side_effect=AIError('OpenAI respondeu HTTP 429.')):
            self.assertTrue(process_one())
        job.refresh_from_db()
        self.assertEqual(job.status, AIJob.Status.FAILED)
        self.assertIn('429', job.error)
        self.assertGreater(job.estimated_cost, 0)
        next_job = enqueue(AIJob.Kind.SUGGEST, self.editor, count=10)
        self.assertFalse(process_one())
        next_job.refresh_from_db()
        self.assertEqual(next_job.status, AIJob.Status.QUEUED)
        with patch('blog.ai.request_openai', return_value={'status': 'incomplete'}):
            with self.assertRaises(AIError):
                response_text({})

    def test_structured_generation_creates_only_a_draft(self):
        config = Configuration.current()
        config.ai_enabled = True
        config.input_rate = config.output_rate = Decimal('1')
        config.save()
        topic = Suggestion.objects.create(title='Higiene organizacional', category=self.category,
                                          summary='Rotina de atendimento.', keyword='rotina',
                                          audience='Gestores', intent='Informativa')
        with self.assertRaises(ValidationError):
            enqueue(AIJob.Kind.ARTICLE, self.editor, suggestion=topic)
        topic.status = Suggestion.Status.APPROVED
        topic.save()
        job = enqueue(AIJob.Kind.ARTICLE, self.editor, suggestion=topic)
        output = {'title': 'Como organizar a rotina', 'slug': 'como-organizar-a-rotina',
                  'summary': 'Prepare o início do expediente.', 'content': '## Planeje a semana\n\nReserve intervalos.',
                  'seo_title': 'Organize a rotina', 'description': 'Dicas para organizar a rotina.',
                  'keyword': 'planejamento', 'alt': 'Agenda sobre uma mesa', 'links': '/',
                  'cta_text': 'Receba reservas online.'}
        with patch('blog.ai.response_text', return_value=(output, {'input_tokens': 25, 'output_tokens': 70})) as api:
            self.assertTrue(process_one())
        self.assertEqual(api.call_args.args[0]['text']['format']['type'], 'json_schema')
        article = Article.objects.get(suggestion=topic)
        self.assertEqual(article.status, Article.Status.DRAFT)
        self.assertIsNone(article.cover_id)
        self.assertIsNone(article.approved_at)
        self.assertFalse(Article.public().filter(pk=article.pk).exists())
        job.refresh_from_db()
        self.assertEqual(job.status, AIJob.Status.DONE)
        self.assertEqual(job.output_tokens, 70)

    def test_cover_normalization(self):
        with self.assertRaises(ValidationError):
            normalize_cover(ContentFile(b'<svg/>'))
        output = BytesIO()
        Image.new('RGB', (480, 300), 'red').save(output, 'PNG')
        normalized = normalize_cover(ContentFile(output.getvalue()))
        with Image.open(normalized) as image:
            self.assertEqual(image.format, 'WEBP')
            self.assertEqual(image.size, (1200, 675))


@SITE
class PublishingConcurrencyTests(TransactionTestCase):
    def test_two_workers_produce_one_publication(self):
        category = Category.objects.create(name='Concorrência')
        cover = Cover.objects.create(image='cover.webp', alt='Capa', approved_at=timezone.now())
        now = datetime(2026, 12, 18, 19, tzinfo=EDITORIAL_ZONE)
        Configuration.current()
        for offset in (1, 0):
            sample_article(category, cover, status=Article.Status.SCHEDULED,
                           approved_at=now - timedelta(days=2), scheduled_for=now.date() - timedelta(days=offset))
        barrier = Barrier(2)

        def worker():
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                return publish_due(now)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: worker(), range(2)))
        self.assertEqual(sum('artigo ' in result for result in results), 1)
        self.assertEqual(Article.objects.filter(status=Article.Status.PUBLISHED).count(), 1)
        self.assertEqual(PublicationLog.objects.filter(daily_slot=now.date()).count(), 1)
