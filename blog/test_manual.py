import json
from datetime import datetime, timedelta
from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from usuarios.models import User

from .ai import enqueue, process_one
from .content import sanitize
from .editorial import EDITORIAL_ZONE, publish_due, transition
from .models import AIJob, Article, Category, Configuration, Cover, Suggestion
from .preview import render_preview
from .tests import HOST, SITE, sample_article


class ContentSafetyTests(SimpleTestCase):
    def test_preview_rejects_markup_and_out_of_range_word_counts(self):
        for text in ('a ' * 750, 'a ' * 1499, '<script>alert(1)</script>', '&lt;h1&gt;'):
            with self.subTest(sample=text[:10]), self.assertRaises(ValueError):
                blocks = [{'tag': 'p', 'text': 'Introdução'}, {'tag': 'h2', 'text': 'Agenda'},
                          {'tag': 'h3', 'text': 'Exemplo'}, {'tag': 'p', 'text': text},
                          {'tag': 'p', 'text': 'Conclusão' if text.startswith('a ') else 'a ' * 850}]
                render_preview({'slug': 'agenda'}, blocks)

    def test_only_editorial_markup_and_authorized_image_reference_are_rendered(self):
        stored = sanitize(
            '<h3>Introdução</h3><h2>Introdução</h2><p><b>Texto</b></p>'
            '<ol><li>Primeiro</li></ol><script>alert(1)</script>'
            '<a href="java&#115;cript:alert(1)">abuso</a><a href="//externo.test">externo</a>'
            '<a href="/registro">Cadastro</a><img src="https://externo.test/pixel">'
            '<img data-image-id="123" alt="Descrição" src="/media/a" onerror="alert(1)">',
            image_url=lambda pk: f'/blog/artigo/imagem/{pk}.webp', anchors=True,
        )
        self.assertEqual(stored.images, {123})
        self.assertEqual([entry['anchor'] for entry in stored.headings], ['secao-introducao', 'secao-introducao-2'])
        for fragment in ('<strong>Texto</strong>', '<ol><li>Primeiro</li></ol>', 'href="/registro"',
                         'alt="Descrição"', 'src="/blog/artigo/imagem/123.webp"'):
            self.assertIn(fragment, stored.html)
        for fragment in ('alert', 'externo.test', 'javascript', '/media/a', 'onerror'):
            self.assertNotIn(fragment, stored.html)


@SITE
class ManualWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = User.objects.create_superuser('manual@example.test', 'SenhaSegura-Edição2026')
        cls.category = Category.objects.create(name='Rotina manual')

    def setUp(self):
        self.client.force_login(self.editor)

    def article_form(self, **changes):
        return {
            'title': 'Guia manual: como organizar horários', 'slug': '',
            'category': self.category.pk, 'summary': 'Uma rotina manual.',
            'content': '<h2>Introdução</h2><p>Use uma <strong>agenda</strong>.</p><ul><li>Abra horários.</li></ul>',
            'seo_title': 'Guia manual de agenda', 'description': 'Organize a agenda do estabelecimento.',
            'keyword': 'agenda', 'author': 'Equipe Tá Combinado', 'cta_text': 'Abra sua agenda.',
            'cta_label': 'Começar', 'cta_destination': 'registro', '_save': 'Salvar', **changes,
        }

    def preview_topic(self):
        config = Configuration.current()
        config.ai_enabled = True
        config.input_rate = config.output_rate = Decimal('1')
        config.save()
        return Suggestion.objects.create(title='Agenda', category=self.category, status=Suggestion.Status.APPROVED,
                                         summary='Organização', keyword='agenda', audience='Gestores', intent='Guia')

    def test_preview_only_fills_form_until_manual_save(self):
        topic = self.preview_topic()
        add = reverse('admin:blog_article_add')
        page = self.client.get(add, **HOST)
        self.assertContains(page, '✨ Gerar conteúdo com IA', count=1)
        self.assertContains(page, 'name="ai_alt"')
        endpoint = reverse('admin:blog_article_generate')
        payload = {'suggestion': topic.pk}
        result = self.client.post(endpoint, payload, **HOST)
        self.assertEqual(result.status_code, 202)
        url = result.json()['url']
        self.assertEqual(self.client.post(endpoint, payload, **HOST).status_code, 400)
        self.assertEqual(self.client.get(url, **HOST).status_code, 202)
        blocks = [{'tag': tag, 'text': text} for tag, text in [
            ('p', 'Introdução'), ('h2', 'Organização'), ('h3', 'Exemplo'),
            ('p', 'Agende um horário. ' * 140), ('li', 'Abra a agenda'), ('li', 'Confira os horários'),
            ('p', 'Confirme a reserva. ' * 140), ('p', 'Conclusão'),
        ]]
        generated = dict(title='Agenda', subtitle='Uma rotina simples', slug='Organize horários',
                         summary='Resumo', content=blocks, seo_title='Agenda online', description='Descrição',
                         keyword='agenda, reservas', ai_alt='Pessoa organizando uma agenda')
        with patch('blog.ai.response_text', return_value=(generated, {})) as provider:
            self.assertTrue(process_one())
        prompt = json.loads(provider.call_args.args[0]['input'])
        self.assertEqual(prompt['assunto'], topic.title)
        self.assertEqual(prompt['resumo'], topic.summary)
        self.assertEqual(prompt['intencao'], topic.intent)
        data = self.client.get(url, **HOST).json()
        self.assertEqual(data['suggestion'], topic.pk)
        fields = data['fields']
        self.assertEqual(fields['slug'], 'organize-horarios')
        self.assertIn('<h2>Organização</h2><h3>Exemplo</h3>', fields['content'])
        self.assertIn('<ul><li>', fields['content'])
        self.assertFalse(Article.objects.filter(suggestion=topic).exists())
        form = self.article_form(**fields, suggestion=topic.pk, preview_job=data['job'])
        self.assertEqual(self.client.post(add, form, **HOST).status_code, 302)
        article = Article.objects.get(suggestion=topic)
        self.assertEqual(article.origin, Article.Origin.AI)
        self.assertEqual(article.status, Article.Status.DRAFT)
        self.assertEqual(article.content_format, Article.Format.HTML)
        self.assertIsNone(article.scheduled_for)
        self.assertEqual(article.subtitle, fields['subtitle'])

    def test_preview_requires_admin_csrf_and_rejects_rejected_topic(self):
        endpoint = reverse('admin:blog_article_generate')
        topic = self.preview_topic()
        payload = {'suggestion': topic.pk}
        self.assertEqual(self.client.get(endpoint, **HOST).status_code, 405)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.editor)
        self.assertEqual(client.post(endpoint, payload, **HOST).status_code, 403)
        self.assertEqual(Client().post(endpoint, payload, **HOST).status_code, 302)
        topic.status = Suggestion.Status.REJECTED
        topic.save()
        self.assertEqual(self.client.post(endpoint, payload, **HOST).status_code, 400)
        self.assertFalse(AIJob.objects.filter(suggestion=topic).exists())

    @override_settings(DEBUG=True)
    def test_local_preview_processes_suggested_topic_without_timer(self):
        config = Configuration.current()
        config.ai_enabled = True
        config.save()
        topic = Suggestion.objects.create(title='Atendimento por horário', category=self.category)
        other = enqueue(AIJob.Kind.SUGGEST, self.editor, count=5)
        blocks = [{'tag': tag, 'text': text} for tag, text in [
            ('p', 'Introdução'), ('h2', 'Organização'), ('h3', 'Exemplo'),
            ('p', 'Agende um horário. ' * 140), ('p', 'Confirme a reserva. ' * 140),
        ]]
        generated = dict(title=topic.title, subtitle='Rotina', slug='horario', summary='Resumo',
                         content=blocks, seo_title='Agenda', description='Descrição',
                         keyword='agenda', ai_alt='Pessoa agendando')
        with patch('blog.ai.response_text', return_value=(generated, {'output_tokens': 1000})) as provider:
            response = self.client.post(reverse('admin:blog_article_generate'), {'suggestion': topic.pk}, **HOST)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(provider.call_args.args[0]['model'], 'gpt-5.4-mini')
        result = self.client.get(response.json()['url'], **HOST).json()
        self.assertIn('<h2>Organização</h2>', result['fields']['content'])
        page = self.client.get(reverse('admin:blog_article_add'), {'preview': result['job']}, **HOST)
        self.assertContains(page, '&lt;h2&gt;Organização&lt;/h2&gt;')
        self.assertContains(page, f'name="preview_job" value="{result["job"]}"')
        self.assertEqual(AIJob.objects.get(pk=result['job']).estimated_cost, Decimal('0.0045'))
        topic.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(topic.status, Suggestion.Status.SUGGESTED)
        self.assertEqual(other.status, AIJob.Status.QUEUED)
        self.assertFalse(Article.objects.filter(suggestion=topic).exists())
        self.assertEqual(Configuration.current().output_rate, 0)

    def test_expired_preview_is_not_sent_to_provider(self):
        job = enqueue(AIJob.Kind.PREVIEW, self.editor, suggestion=self.preview_topic())
        AIJob.objects.filter(pk=job.pk).update(created_at=timezone.now() - timedelta(minutes=4))
        with patch('blog.ai.request_openai') as api:
            self.assertFalse(process_one())
            api.assert_not_called()
        job.refresh_from_db()
        self.assertEqual(job.status, AIJob.Status.FAILED)

    def test_invalid_preview_cannot_create_article(self):
        topic = self.preview_topic()
        job = enqueue(AIJob.Kind.PREVIEW, self.editor, suggestion=topic)
        with patch('blog.ai.response_text', return_value=({'content': '<script>bad()</script>'}, {})):
            self.assertTrue(process_one())
        job.refresh_from_db()
        self.assertEqual(job.status, AIJob.Status.FAILED)
        self.assertFalse(Article.objects.filter(suggestion=topic).exists())

    def test_entirely_manual_admin_flow_with_openai_disabled(self):
        self.assertFalse(Configuration.current().ai_enabled)
        example = BytesIO()
        Image.new('RGB', (160, 90), 'red').save(example, 'PNG')
        suggestion_url = reverse('admin:blog_suggestion_add')
        with TemporaryDirectory() as directory, patch('blog.ai.request_openai') as api:
            storage = FileSystemStorage(location=directory)
            with patch.object(Cover._meta.get_field('image'), 'storage', storage), patch('blog.views.private_storage', return_value=storage):
                self.assertEqual(self.client.post(suggestion_url, {
                    'title': 'Ideia escrita à mão', 'category': self.category.pk, 'summary': 'Introdução.',
                    'keyword': 'agenda', 'audience': 'Gestores', 'intent': 'Informativa',
                }, **HOST).status_code, 302)
                self.assertTrue(Suggestion.objects.filter(title='Ideia escrita à mão', status=Suggestion.Status.SUGGESTED).exists())
                cover_add = reverse('admin:blog_cover_add')
                for alt in ('Capa escolhida', 'Imagem no texto'):
                    upload = SimpleUploadedFile('imagem.png', example.getvalue(), content_type='image/png')
                    response = self.client.post(cover_add, {'image': upload, 'alt': alt}, **HOST)
                    self.assertEqual(response.status_code, 302, getattr(response, 'context', None))
                cover = Cover.objects.get(alt='Capa escolhida')
                inline = Cover.objects.get(alt='Imagem no texto')
                cover_list = reverse('admin:blog_cover_changelist')
                self.assertEqual(self.client.post(cover_list, {'action': 'approve', '_selected_action': cover.pk, 'index': 0}, **HOST).status_code, 302)

                add = reverse('admin:blog_article_add')
                self.assertContains(self.client.get(add, **HOST), 'Inserir imagem')
                data = self.article_form(cover=cover.pk)
                data['content'] += f'<img data-image-id="{inline.pk}" alt="Descrição escrita à mão" onerror="alert(1)">'
                response = self.client.post(add, data, **HOST)
                self.assertEqual(response.status_code, 302, getattr(response, 'context', None))
                post = Article.objects.get(title=data['title'])
                self.assertEqual(post.slug, 'guia-manual-como-organizar-horarios')
                self.assertEqual(post.origin, Article.Origin.MANUAL)
                self.assertEqual(post.content_format, Article.Format.HTML)
                inline_url = reverse('blog:inline_image', args=[post.slug, inline.pk])
                self.assertEqual(self.client.get(inline_url, **HOST).status_code, 404)
                preview = self.client.get(reverse('admin:blog_preview', args=[post.pk]), **HOST)
                self.assertContains(preview, '<strong>agenda</strong>')
                editorial = reverse('admin:blog_editorial', args=[post.pk])
                for action in ('review', 'reject', 'approve', 'publish'):
                    self.assertEqual(self.client.post(editorial, {'operation': action, 'confirm': 'yes'}, **HOST).status_code, 302)
                public = self.client.get(post.get_absolute_url(), **HOST)
                self.assertContains(public, 'alt="Descrição escrita à mão"')
                self.assertNotContains(public, 'onerror')
                self.assertEqual(self.client.get(inline_url, **HOST)['Content-Type'], 'image/webp')
                self.assertEqual(self.client.get(reverse('blog:inline_image', args=[post.slug, cover.pk]), **HOST).status_code, 404)
                data['slug'] = 'agenda-editada-manualmente'
                data['content'] += '<p><a href="/registro">Cadastro</a>.</p>'
                update = self.client.post(reverse('admin:blog_article_change', args=[post.pk]), data, **HOST)
                self.assertEqual(update.status_code, 302, getattr(update, 'context', None))
                self.assertEqual(self.client.get(post.get_absolute_url(), **HOST).status_code, 301)
                self.assertEqual(self.client.post(editorial, {'operation': 'archive', 'confirm': 'yes'}, **HOST).status_code, 302)
                self.assertEqual(self.client.get(inline_url, **HOST).status_code, 404)
            api.assert_not_called()

    def test_approval_explains_pending_cover_and_points_to_the_approval_button(self):
        cover = Cover.objects.create(image='capa.webp', alt='Capa preenchida')
        post = sample_article(self.category, cover, description='')
        editorial = reverse('admin:blog_editorial', args=[post.pk])
        cover_page = reverse('admin:blog_cover_change', args=[cover.pk])
        approve_cover = reverse('admin:blog_cover_approve', args=[cover.pk])
        response = self.client.post(
            editorial, {'operation': 'approve', 'confirm': 'yes'}, follow=True, **HOST,
        )
        self.assertContains(response, 'Preencha e salve: Meta description.')
        self.assertContains(response, 'A capa selecionada ainda está pendente.')
        self.assertContains(response, f'href="{cover_page}"')
        self.assertContains(self.client.get(cover_page, **HOST), 'Aprovar imagem')
        self.assertEqual(self.client.get(approve_cover, **HOST).status_code, 405)
        self.assertRedirects(self.client.post(approve_cover, **HOST), cover_page)
        cover.refresh_from_db()
        self.assertIsNotNone(cover.approved_at)
        post.description = 'Descrição completa.'
        post.save()
        self.assertEqual(self.client.post(editorial, {'operation': 'approve', 'confirm': 'yes'}, **HOST).status_code, 302)
        post.refresh_from_db()
        self.assertEqual(post.status, Article.Status.APPROVED)

    def test_manual_shortcut_approves_and_publishes_in_one_confirmed_action(self):
        cover = Cover.objects.create(image='capa.webp', alt='Capa aprovada', approved_at=timezone.now())
        post = sample_article(self.category, cover)
        editorial = reverse('admin:blog_editorial', args=[post.pk])
        change = reverse('admin:blog_article_change', args=[post.pk])
        self.assertContains(self.client.get(change, **HOST), f'{editorial}?operation=approve_publish')
        self.assertContains(self.client.get(editorial + '?operation=approve_publish', **HOST), 'aprova a versão salva')
        self.assertEqual(self.client.post(editorial, {'operation': 'approve_publish'}, **HOST).status_code, 403)
        post.refresh_from_db()
        self.assertEqual(post.status, Article.Status.DRAFT)
        self.assertEqual(self.client.post(
            editorial, {'operation': 'approve_publish', 'confirm': 'yes'}, **HOST,
        ).status_code, 302)
        post.refresh_from_db()
        self.assertEqual(post.status, Article.Status.PUBLISHED)
        self.assertEqual(post.approved_by, self.editor)
        self.assertIsNone(post.scheduled_for)
        self.assertContains(self.client.get(post.get_absolute_url(), **HOST), post.title)

    def test_local_category_draft_can_be_published_with_ai_disabled(self):
        category = Category.objects.get(slug='gestao-de-barbearias')
        cover = Cover.objects.create(image='capa.webp', alt='Capa aprovada', approved_at=timezone.now())
        article = sample_article(category, cover, title='Organize sua barbearia', content='')
        edit = reverse('admin:blog_article_change', args=[article.pk])
        action = reverse('admin:blog_editorial', args=[article.pk])
        self.assertFalse(Configuration.current().ai_enabled)
        self.assertContains(self.client.get(edit, **HOST), 'Gerar rascunho sem IA')
        with patch('blog.ai.request_openai') as api:
            self.assertEqual(self.client.post(action, {'operation': 'generate_draft', 'confirm': 'yes'}, **HOST).status_code, 302)
            article.refresh_from_db()
            self.assertIn('Planeje o tempo de cadeira', article.content)
            self.assertEqual(article.origin, Article.Origin.MANUAL)
            original = article.content
            response = self.client.post(action, {'operation': 'generate_draft', 'confirm': 'yes'}, follow=True, **HOST)
            self.assertContains(response, 'O artigo já tem conteúdo.')
            article.refresh_from_db()
            self.assertEqual(article.content, original)
            self.assertEqual(self.client.post(action, {'operation': 'approve_publish', 'confirm': 'yes'}, **HOST).status_code, 302)
            self.assertContains(self.client.get(article.get_absolute_url(), **HOST), 'Planeje o tempo de cadeira')
            api.assert_not_called()

    def test_generation_shortcut_uses_the_saved_category(self):
        article = sample_article(self.category)
        edit = reverse('admin:blog_article_change', args=[article.pk])
        action = reverse('admin:blog_editorial', args=[article.pk])
        self.assertContains(self.client.get(edit, **HOST), 'Gerar conteúdo da categoria')
        response = self.client.get(action + '?operation=article', **HOST)
        self.assertContains(response, self.category.name)
        self.assertContains(response, 'A IA está desativada.')
        self.client.post(action, {'operation': 'article', 'confirm': 'yes'}, **HOST)
        self.assertFalse(AIJob.objects.filter(article=article).exists())

        config = Configuration.current()
        config.ai_enabled = True
        config.input_rate = config.output_rate = Decimal('1')
        config.save()
        self.assertEqual(self.client.post(action, {'operation': 'article', 'confirm': 'yes'}, **HOST).status_code, 302)
        output = {'title': 'Nova proposta', 'slug': 'nova-proposta', 'summary': 'Resumo',
                  'content': 'Novo texto', 'seo_title': 'Novo título', 'description': 'Descrição',
                  'keyword': 'agenda', 'alt': 'Agenda', 'links': '/', 'cta_text': 'Crie sua agenda.'}
        with patch('blog.ai.response_text', return_value=(output, {})) as api:
            self.assertTrue(process_one())
        sent = json.loads(api.call_args.args[0]['input'])
        self.assertEqual(sent['categoria'], self.category.name)
        self.assertEqual(sent['titulo'], article.title)
        job = AIJob.objects.get(article=article)
        self.assertEqual(job.result['content'], 'Novo texto')
        article.refresh_from_db()
        self.assertNotEqual(article.content, 'Novo texto')
        self.assertEqual(article.status, Article.Status.DRAFT)

    def test_admin_links_a_suggestion_to_only_one_article(self):
        subject = Suggestion.objects.create(
            title='Agendar manualmente', category=self.category, summary='Organização de horários.',
            keyword='agenda', audience='Gestores', intent='Informativa',
        )
        article = sample_article(self.category)
        change = reverse('admin:blog_article_change', args=[article.pk])
        self.assertContains(self.client.get(change, **HOST), 'Assunto de origem')
        data = self.article_form(title=article.title, slug=article.slug, suggestion=subject.pk)
        self.assertEqual(self.client.post(change, data, **HOST).status_code, 302)
        article.refresh_from_db()
        self.assertEqual(article.suggestion, subject)
        duplicate = self.client.post(
            reverse('admin:blog_article_add'), self.article_form(suggestion=subject.pk), **HOST,
        )
        self.assertIn('suggestion', duplicate.context['adminform'].form.errors)
        self.assertEqual(Article.objects.filter(suggestion=subject).count(), 1)

    def test_openai_errors_keep_content_and_enable_retry(self):
        config = Configuration.current()
        config.ai_enabled = True
        config.input_rate = config.output_rate = Decimal('1')
        config.save()
        post = sample_article(self.category)
        original = post.content
        failures = (
            (HTTPError('https://api.openai.com', 401, 'Unauthorized', {}, BytesIO(b'{}')), 'recusou a chave'),
            (HTTPError('https://api.openai.com', 429, 'Quota', {},
                       BytesIO(b'{"error":{"code":"insufficient_quota"}}')), 'insuficientes'),
            (URLError('offline'), 'conexão com a OpenAI falhou'),
        )
        failed = enqueue(AIJob.Kind.REWRITE, self.editor, article=post)
        for failure, message in failures:
            with self.subTest(message=message), patch.dict('os.environ', {'OPENAI_API_KEY': 'fake'}), patch('blog.ai.urlopen', side_effect=failure):
                self.assertTrue(process_one())
                failed.refresh_from_db()
                self.assertEqual(failed.status, AIJob.Status.FAILED)
                self.assertIn(message, failed.error)
                post.refresh_from_db()
                self.assertEqual(post.content, original)
                self.assertEqual(post.origin, Article.Origin.MANUAL)
                change = self.client.get(reverse('admin:blog_aijob_change', args=[failed.pk]), **HOST)
                self.assertContains(change, 'Tentar novamente')
                self.assertContains(change, message)
                retry = reverse('admin:blog_ai_retry', args=[failed.pk])
                self.assertEqual(self.client.get(retry, **HOST).status_code, 405)
                self.assertEqual(self.client.post(retry, **HOST).status_code, 302)
                failed = AIJob.objects.get(article=post, status=AIJob.Status.QUEUED)

        config.ai_enabled = False
        config.save()
        self.assertFalse(process_one())
        self.assertContains(self.client.get(reverse('admin:blog_article_change', args=[post.pk]), **HOST),
                            'Ver erro e tentar novamente')
        updated = self.client.post(reverse('admin:blog_article_change', args=[post.pk]),
                                   self.article_form(slug=post.slug), **HOST)
        self.assertEqual(updated.status_code, 302)

    def test_publication_after_several_days_with_ai_unavailable(self):
        config = Configuration.current()
        config.ai_enabled = False
        config.save()
        day = datetime(2026, 12, 20, 19, tzinfo=EDITORIAL_ZONE)
        cover = Cover.objects.create(image='cover.webp', alt='Capa manual', approved_at=timezone.now())
        with patch('blog.editorial.local_now', wraps=lambda now=None: now or day - timedelta(days=3, hours=1)), patch(
            'blog.ai.request_openai', side_effect=AssertionError('Publicação não deve chamar a OpenAI'),
        ) as api:
            posts = [sample_article(self.category, cover) for _ in range(2)]
            for post in posts:
                transition(post.pk, 'approve_next', self.editor)
            self.assertIn('publicado', publish_due(day))
            self.assertEqual(publish_due(day + timedelta(minutes=1)), 'publicação diária já realizada')
            self.assertIn('publicado', publish_due(day + timedelta(days=1)))
            api.assert_not_called()
        self.assertEqual(Article.objects.filter(pk__in=[post.pk for post in posts], status=Article.Status.PUBLISHED).count(), 2)

    def test_origin_changes_only_when_proposal_applied_or_generated_article_edited(self):
        post = sample_article(self.category, origin=Article.Origin.AI)
        unchanged = self.client.post(reverse('admin:blog_article_change', args=[post.pk]), self.article_form(
            title=post.title, slug=post.slug, summary=post.summary, content='<h2>Preparação</h2><p>Organize o atendimento.</p>',
            seo_title=post.seo_title, description=post.description, keyword=post.keyword, author=post.author,
            cta_text=post.cta_text, cta_label=post.cta_label,
        ), **HOST)
        self.assertEqual(unchanged.status_code, 302)
        post.refresh_from_db()
        self.assertEqual(post.origin, Article.Origin.AI)
        self.assertEqual(post.content_format, Article.Format.TEXT)
        manual = sample_article(self.category)
        proposal = AIJob.objects.create(kind=AIJob.Kind.TITLE, status=AIJob.Status.DONE, article=manual,
                                        result={'title': 'Uma proposta para a agenda'})
        self.assertEqual(self.client.post(reverse('admin:blog_ai_apply', args=[proposal.pk]), {'confirm': 'yes'}, **HOST).status_code, 302)
        manual.refresh_from_db()
        self.assertEqual(manual.origin, Article.Origin.MIXED)
