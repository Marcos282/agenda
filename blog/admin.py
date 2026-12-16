import calendar
from datetime import date, timedelta

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from barbe.admin import site

from . import ai
from .editorial import local_now, slot_time, transition
from .draft_templates import generate_draft
from .forms import ArticleForm
from .images import normalize_cover
from .models import AIJob, Article, Category, Configuration, Cover, PublicationLog, Suggestion
from .views import article_response, cover_file


def admin_link(name, *args):
    return reverse(f'admin:blog_{name}', args=args)


def screen(request, template, title, **context):
    return TemplateResponse(request, f'blog/admin_{template}.html',
                            {**site.each_context(request), 'title': title, **context})


class NoDeleteAdmin(admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False


class ReadOnlyAdmin(NoDeleteAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Category, site=site)
class CategoryAdmin(NoDeleteAdmin):
    list_display = ('name', 'slug')
    search_fields = ('name',)
    readonly_fields = ('slug',)


@admin.register(Configuration, site=site)
class ConfigurationAdmin(NoDeleteAdmin):
    def has_add_permission(self, request):
        return False


class CoverForm(forms.ModelForm):
    def clean_image(self):
        image = self.cleaned_data['image']
        if not self.instance.pk:
            return normalize_cover(image)
        return image


@admin.register(Cover, site=site)
class CoverAdmin(NoDeleteAdmin):
    form = CoverForm
    list_display = ('alt', 'credit', 'approved_at', 'preview')
    search_fields = ('alt', 'credit')
    readonly_fields = ('created_at', 'approved_at', 'preview')
    actions = ('approve',)
    change_form_template = 'blog/admin_cover_change.html'

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, 'image', 'alt', 'credit', 'source') if obj else self.readonly_fields

    @admin.display(description='Capa')
    def preview(self, obj):
        if obj.pk:
            url = admin_link('cover_file', obj.pk)
            return format_html('<a href="{}"><img src="{}" width="240" alt="{}"></a>', url, url, obj.alt)
        return 'Envie a imagem para visualizar.'

    def get_urls(self):
        wrapper = self.admin_site.admin_view
        return [
            path('<int:pk>/arquivo/', wrapper(require_safe(self.file)), name='blog_cover_file'),
            path('<int:pk>/aprovar/', wrapper(require_POST(self.approve_one)), name='blog_cover_approve'),
        ] + super().get_urls()

    def approve_one(self, request, pk):
        queryset = self.get_queryset(request).filter(pk=pk)
        if not queryset.exists():
            raise Http404
        self.approve(request, queryset)
        self.message_user(request, 'Imagem aprovada. Volte ao artigo para aprová-lo.')
        return redirect(admin_link('cover_change', pk))

    def file(self, request, pk):
        response = cover_file(get_object_or_404(Cover, pk=pk))
        response['X-Robots-Tag'] = 'noindex, nofollow'
        response['Cache-Control'] = 'private, no-store'
        return response

    @admin.action(description='Aprovar imagens selecionadas')
    def approve(self, request, queryset):
        now = local_now()
        for cover in queryset.filter(approved_at__isnull=True):
            cover.approved_at = now
            cover.save(update_fields=['approved_at'])
            self.log_change(request, cover, 'Imagem aprovada.')


@admin.register(Suggestion, site=site)
class SuggestionAdmin(NoDeleteAdmin):
    list_display = ('title', 'category', 'summary', 'keyword', 'audience', 'intent', 'status', 'created_at')
    list_filter = ('status', 'category')
    search_fields = ('title', 'keyword', 'summary')
    readonly_fields = ('status', 'created_at')
    ordering = ('pk',)
    change_list_template = 'blog/admin_suggestions.html'
    actions = ('approve', 'reject', 'generate')

    def get_urls(self):
        protected = self.admin_site.admin_view(require_http_methods(('GET', 'POST'))(self.generate_suggestions))
        return [path('gerar/', protected, name='blog_suggestion_generate')] + super().get_urls()

    def generate_suggestions(self, request):
        counts = (5, 10, 30)
        config = Configuration.current()
        if request.method == 'POST':
            count = next((value for value in counts if str(value) == request.POST.get('count')), None)
            if not count:
                raise Http404
            try:
                ai.enqueue(AIJob.Kind.SUGGEST, request.user, count=count)
                self.message_user(request, 'Geração colocada na fila.')
            except ValidationError as error:
                self.message_user(request, error.messages[0], messages.ERROR)
            return redirect(admin_link('suggestion_changelist'))
        selected = next((value for value in counts if str(value) == request.GET.get('count')), None)
        return screen(request, 'generate', 'Confirmar geração de sugestões',
                      counts=(selected,) if selected else counts, default=config.suggestion_count)

    def change_status(self, request, queryset, status):
        for suggestion in queryset:
            suggestion.status = status
            suggestion.save(update_fields=['status'])
            self.log_change(request, suggestion, suggestion.get_status_display())

    @admin.action(description='Aprovar assuntos selecionados')
    def approve(self, request, queryset):
        self.change_status(request, queryset, Suggestion.Status.APPROVED)

    @admin.action(description='Rejeitar assuntos selecionados')
    def reject(self, request, queryset):
        self.change_status(request, queryset, Suggestion.Status.REJECTED)

    @admin.action(description='Gerar artigos selecionados com IA')
    def generate(self, request, queryset):
        if not request.POST.get('confirm_generation'):
            return screen(request, 'bulk', 'Confirmar geração de artigos', subjects=queryset, action='generate')
        queued = 0
        for item in queryset:
            try:
                ai.enqueue(AIJob.Kind.ARTICLE, request.user, suggestion=item)
                self.log_change(request, item, 'Geração de artigo enfileirada.')
                queued += 1
            except ValidationError as error:
                self.message_user(request, f'{item.title}: {error.messages[0]}', messages.WARNING)
        self.message_user(request, f'{queued} tarefa(s) adicionada(s) à fila.')


ARTICLE_ACTIONS = (
    ('generate_draft', 'Gerar rascunho sem IA'),
    ('review', 'Enviar para revisão'), ('approve', 'Aprovar sem agendar'),
    ('approve_next', 'Aprovar e agendar na próxima data disponível'),
    ('approve_date', 'Aprovar e agendar na data escolhida'), ('schedule', 'Agendar ou reagendar'),
    ('cancel', 'Cancelar agendamento'), ('publish', 'Publicar agora'),
    ('approve_publish', 'Aprovar e publicar agora'), ('reject', 'Rejeitar'), ('archive', 'Arquivar'),
)
ARTICLE_AI = tuple((value, label) for value, label in AIJob.Kind.choices if value not in (AIJob.Kind.SUGGEST, AIJob.Kind.PREVIEW))


@admin.register(Article, site=site)
class ArticleAdmin(NoDeleteAdmin):
    form = ArticleForm
    list_display = ('title', 'category', 'origin', 'status', 'scheduled_for', 'published_at', 'views', 'clicks')
    search_fields = ('title', 'keyword', 'summary')
    list_filter = ('status', 'category', 'origin')
    autocomplete_fields = ('cover', 'category', 'suggestion')
    readonly_fields = ('origin', 'status', 'approved_at', 'approved_by', 'scheduled_for',
                       'published_at', 'created_at', 'updated_at', 'views', 'clicks', 'ai_links', 'cover_preview')
    exclude = ('content_format',)
    change_form_template = 'blog/admin_article_change.html'
    list_select_related = ('category',)

    @admin.display(description='Prévia da capa selecionada')
    def cover_preview(self, obj):
        if obj.cover_id:
            return format_html(
                '<a href="{}" target="_blank" rel="noopener"><img src="{}" width="240" alt="{}"><br>{}</a>',
                admin_link('cover_change', obj.cover_id), admin_link('cover_file', obj.cover_id), obj.cover.alt,
                'Capa aprovada · Abrir imagem' if obj.cover.approved_at else 'Capa pendente · Abrir para aprovar',
            )
        return 'Selecione uma imagem da biblioteca.'

    def preview_content(self, request, pk=None):
        if not self.has_add_permission(request):
            raise PermissionDenied
        if pk is None:
            subject = request.POST.get('suggestion', '')
            if not subject.isascii() or not subject.isdigit() or len(subject) > 18:
                return JsonResponse({'error': 'Selecione um assunto disponível.'}, status=400)
            try:
                job = ai.enqueue(AIJob.Kind.PREVIEW, request.user, suggestion=Suggestion(pk=int(subject)))
            except Suggestion.DoesNotExist:
                return JsonResponse({'error': 'Assunto indisponível.'}, status=400)
            except ValidationError as error:
                return JsonResponse({'error': error.messages[0]}, status=400)
            if settings.DEBUG:
                # Runserver local sem o timer do worker. Nunca consuma outras tarefas.
                if not ai.process_one(preview_id=job.pk):
                    AIJob.objects.filter(pk=job.pk, status=AIJob.Status.QUEUED).update(
                        status=AIJob.Status.FAILED, finished_at=local_now(),
                        error='IA ocupada ou limite de uso atingido. Confira o orçamento e tente novamente.',
                    )
            return JsonResponse({'url': admin_link('article_preview_status', job.pk)}, status=202)
        job = get_object_or_404(AIJob, pk=pk, requested_by=request.user, kind=AIJob.Kind.PREVIEW)
        if job.status == AIJob.Status.FAILED:
            return JsonResponse({'error': job.error}, status=422)
        if job.status != AIJob.Status.DONE:
            return JsonResponse({}, status=202)
        return JsonResponse({'fields': job.result, 'job': job.pk, 'suggestion': job.suggestion_id})

    def save_model(self, request, obj, form, change):
        preview_id = request.POST.get('preview_job', '')
        if not change and obj.suggestion_id and preview_id.isascii() and preview_id.isdigit() and len(preview_id) <= 18:
            job = AIJob.objects.filter(pk=int(preview_id), kind=AIJob.Kind.PREVIEW, requested_by=request.user,
                                       suggestion_id=obj.suggestion_id, status=AIJob.Status.DONE).first()
            if job:
                edited = any(getattr(obj, key) != value for key, value in job.result.items())
                obj.origin = Article.Origin.MIXED if edited else Article.Origin.AI
        if change and obj.origin == Article.Origin.AI:
            previous = Article.objects.get(pk=obj.pk)
            if any(getattr(previous, field) != getattr(obj, field) for field in (
                'title', 'subtitle', 'summary', 'content', 'seo_title', 'description', 'keyword', 'author', 'cta_text',
            )):
                obj.origin = Article.Origin.MIXED
        super().save_model(request, obj, form, change)

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        initial.pop('content', None)
        preview = initial.pop('preview', '')
        if preview.isdecimal() and len(preview) <= 18:
            job = AIJob.objects.filter(pk=int(preview), requested_by=request.user, kind=AIJob.Kind.PREVIEW,
                                       status=AIJob.Status.DONE, suggestion__article__isnull=True,
                                       suggestion__status__in=ai.PREVIEW_STATUSES).first()
            if job:
                initial.update(job.result, suggestion=job.suggestion_id, category=job.suggestion.category_id)
                request.article_preview_id = job.pk
        return initial

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        context['preview_job'] = getattr(request, 'article_preview_id', '')
        if obj:
            context['failed_job'] = AIJob.objects.filter(article=obj, status=AIJob.Status.FAILED).first()
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_object(self, request, object_id, from_field=None):
        if request.method == 'POST' and transaction.get_connection().in_atomic_block:
            Configuration.current(lock=True)
        return super().get_object(request, object_id, from_field)

    def get_urls(self):
        wrapper = self.admin_site.admin_view
        return [
            path('gerar-previa/', wrapper(require_POST(self.preview_content)), name='blog_article_generate'),
            path('gerar-previa/<int:pk>/', wrapper(require_safe(self.preview_content)), name='blog_article_preview_status'),
            path('visao-geral/', wrapper(require_safe(self.overview)), name='blog_overview'),
            path('calendario/', wrapper(require_safe(self.calendar_view)), name='blog_calendar'),
            path('<int:pk>/visualizar/', wrapper(require_safe(self.preview)), name='blog_preview'),
            path('<int:pk>/editorial/', wrapper(require_http_methods(('GET', 'POST'))(self.editorial)), name='blog_editorial'),
        ] + super().get_urls()

    def preview(self, request, pk):
        return article_response(request, get_object_or_404(Article.objects.select_related('cover', 'category'), pk=pk), preview=True)

    def editorial(self, request, pk):
        article = get_object_or_404(Article, pk=pk)
        operations = dict(ARTICLE_ACTIONS + ARTICLE_AI)
        action = request.POST.get('operation', request.GET.get('operation'))
        if request.method == 'POST':
            if action not in operations or request.POST.get('confirm') != 'yes':
                raise PermissionDenied
            try:
                if action in dict(ARTICLE_AI):
                    ai.enqueue(action, request.user, article=article)
                elif action == 'generate_draft':
                    generate_draft(pk)
                else:
                    day = date.fromisoformat(request.POST['day']) if request.POST.get('day') else None
                    transition(pk, action, request.user, day)
                self.log_change(request, article, operations[action])
                self.message_user(request, 'Ação registrada.')
            except (ValidationError, ValueError) as error:
                details = error.messages if isinstance(error, ValidationError) else ['Informe uma data válida.']
                for message in details:
                    self.message_user(request, message, messages.ERROR)
                return redirect(f'{admin_link("editorial", pk)}?operation={action}')
            return redirect(admin_link('article_change', article.pk))
        generation_enabled = Configuration.current().ai_enabled if action == AIJob.Kind.ARTICLE else False
        return screen(request, 'editorial', 'Fluxo editorial', article=article, operation=action,
                      generation_enabled=generation_enabled,
                      label=operations.get(action), editorial=ARTICLE_ACTIONS, ai_actions=ARTICLE_AI,
                      day=request.GET.get('day', ''), publication_issues=article.publication_issues())

    def overview(self, request):
        articles = Article.objects.all()
        today = local_now().date()
        ready_dates = set(articles.filter(status=Article.Status.SCHEDULED, scheduled_for__gte=today)
                          .values_list('scheduled_for', flat=True))
        totals = articles.aggregate(views=Sum('views'), clicks=Sum('clicks'))
        usage = AIJob.objects.aggregate(input=Sum('input_tokens'), output=Sum('output_tokens'), cost=Sum('estimated_cost'))
        counts = {row['status']: row['count'] for row in articles.values('status').annotate(count=Count('id'))}
        config = Configuration.current()
        next_post = articles.filter(status=Article.Status.SCHEDULED).order_by('scheduled_for').first()
        return screen(request, 'overview', 'Visão geral do blog',
                      counters=[(label, counts.get(key, 0)) for key, label in Article.Status.choices
                                if key in ('published', 'approved', 'review', 'scheduled')],
                      suggestions=Suggestion.objects.filter(status=Suggestion.Status.SUGGESTED).count(),
                      prepared=len(ready_dates), warning=any(today + timedelta(days=offset) not in ready_dates
                                                             for offset in range(1, 8)),
                      next_post=next_post, next_time=config.publication_time, totals=totals,
                      popular=Article.public().filter(views__gt=0).order_by('-views')[:10], usage=usage)

    def calendar_view(self, request):
        today = local_now().date()
        try:
            first = date.fromisoformat(f'{request.GET["month"]}-01') if 'month' in request.GET else today.replace(day=1)
            if not 1901 <= first.year <= 9998:
                raise ValueError
        except ValueError:
            raise Http404 from None
        previous = (first - timedelta(days=1)).replace(day=1)
        following = (first + timedelta(days=32)).replace(day=1)
        articles = Article.objects.filter(
            models_calendar_query(first, following),
        ).order_by('scheduled_for', 'published_at')
        entries = {}
        for article in articles:
            day = article.scheduled_for or local_now(article.published_at).date()
            entries.setdefault(day, []).append(article)
        weeks = [[{'date': day, 'items': entries.get(day, ()), 'in_month': day.month == first.month} for day in week]
                 for week in calendar.Calendar().monthdatescalendar(first.year, first.month)]
        waiting = Article.objects.filter(status__in=(Article.Status.DRAFT, Article.Status.REVIEW))
        upcoming = Article.objects.filter(status=Article.Status.SCHEDULED).order_by('scheduled_for')[:10]
        return screen(request, 'calendar', 'Calendário editorial', weeks=weeks, month=first,
                      previous=previous, following=following, today=today, pending=waiting[:25], upcoming=upcoming)


def models_calendar_query(first, following):
    from django.db.models import Q
    config = Configuration.current()
    start = slot_time(first, config).replace(hour=0, minute=0, second=0, microsecond=0)
    end = slot_time(following, config).replace(hour=0, minute=0, second=0, microsecond=0)
    return (Q(scheduled_for__gte=first, scheduled_for__lt=following) |
            Q(status=Article.Status.PUBLISHED, published_at__gte=start, published_at__lt=end))


@admin.register(PublicationLog, site=site)
class PublicationLogAdmin(ReadOnlyAdmin):
    list_display = ('created_at', 'article', 'action', 'daily_slot', 'detail')
    list_filter = ('action',)


@admin.register(AIJob, site=site)
class AIJobAdmin(ReadOnlyAdmin):
    list_display = ('created_at', 'kind', 'status', 'model_name', 'input_tokens', 'output_tokens', 'estimated_cost')
    list_filter = ('kind', 'status')
    readonly_fields = ('apply_link',)
    change_form_template = 'blog/admin_ai_change.html'

    @admin.display(description='Sugestão para o artigo')
    def apply_link(self, obj):
        if obj.pk and obj.kind == AIJob.Kind.PREVIEW and obj.status == AIJob.Status.DONE:
            return format_html('<a href="{}?preview={}">Abrir prévia no formulário</a>', admin_link('article_add'), obj.pk)
        if obj.pk and obj.article_id and obj.status == AIJob.Status.DONE and obj.kind != AIJob.Kind.COVER:
            return format_html('<a href="{}">Revisar e aplicar ao rascunho</a>', admin_link('ai_apply', obj.pk))
        if obj.pk and obj.kind == AIJob.Kind.COVER and obj.result.get('cover'):
            return format_html('<a href="{}">Abrir capa para revisão</a>', admin_link('cover_change', obj.result['cover']))
        return '—'

    def get_urls(self):
        wrapper = self.admin_site.admin_view
        return [
            path('<int:pk>/aplicar/', wrapper(require_http_methods(('GET', 'POST'))(self.apply)), name='blog_ai_apply'),
            path('<int:pk>/tentar-novamente/', wrapper(require_POST(self.retry)), name='blog_ai_retry'),
        ] + super().get_urls()

    def retry(self, request, pk):
        previous = get_object_or_404(AIJob, pk=pk, status=AIJob.Status.FAILED)
        if previous.kind == AIJob.Kind.PREVIEW:
            return redirect(admin_link('article_add') + f'?suggestion={previous.suggestion_id}')
        try:
            queued = ai.enqueue(previous.kind, request.user, article=previous.article,
                                suggestion=previous.suggestion, count=previous.count)
        except ValidationError as error:
            self.message_user(request, error.messages[0], messages.WARNING)
            return redirect(admin_link('aijob_change', previous.pk))
        self.log_change(request, previous, f'Nova tentativa enfileirada na solicitação #{queued.pk}.')
        self.message_user(request, 'Nova tentativa enfileirada. O conteúdo do artigo foi preservado.')
        return redirect(admin_link('aijob_change', queued.pk))

    def apply(self, request, pk):
        job = get_object_or_404(AIJob, pk=pk, status=AIJob.Status.DONE, article__isnull=False)
        allowed = {'title', 'summary', 'content', 'seo_title', 'description', 'keyword', 'cta_text', 'alt', 'links'}
        values = {key: value for key, value in job.result.items() if key in allowed and isinstance(value, str)}
        if not values:
            raise Http404
        if request.method == 'POST':
            with transaction.atomic():
                Configuration.current(lock=True)
                article = Article.objects.select_for_update().get(pk=job.article_id)
                if article.status in (Article.Status.PUBLISHED, Article.Status.ARCHIVED) or request.POST.get('confirm') != 'yes':
                    raise PermissionDenied
                for field, value in values.items():
                    setattr(article, {'alt': 'ai_alt', 'links': 'ai_links'}.get(field, field), value)
                if 'content' in values:
                    article.content_format = Article.Format.TEXT
                article.origin = Article.Origin.MIXED
                article.full_clean()
                article.save()
                self.log_change(request, job, f'Proposta aplicada ao artigo #{article.pk}.')
            return redirect(admin_link('article_change', article.pk))
        return screen(request, 'apply', 'Revisar proposta da IA', job=job, values=values)
