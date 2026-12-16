import re
from datetime import time
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from .content import sanitize


def private_storage():
    return FileSystemStorage(location=Path(settings.BASE_DIR) / 'private-blog-media')


def cover_path(instance, filename):
    return f'covers/{uuid4().hex}.webp'


def unique_slug(model, title, reserved=None):
    base = slugify(title.replace('_', '-'))[:165].strip('-') or 'artigo'
    candidate = base
    number = 2
    while model.objects.filter(slug=candidate).exists() or (reserved and reserved(candidate)):
        candidate = f'{base}-{number}'
        number += 1
    return candidate


class Configuration(models.Model):
    publication_time = models.TimeField('Horário de publicação', default=time(19))
    ai_enabled = models.BooleanField('Ativar IA', default=False)
    image_enabled = models.BooleanField('Ativar geração de imagens', default=False)
    model_name = models.CharField('Modelo de texto', max_length=80, default='gpt-5-mini')
    daily_limit = models.PositiveSmallIntegerField('Gerações por dia', default=15)
    monthly_budget = models.DecimalField('Limite mensal em USD', max_digits=9, decimal_places=4, default=10)
    input_rate = models.DecimalField('USD por milhão de tokens de entrada', max_digits=9, decimal_places=4, default=0)
    output_rate = models.DecimalField('USD por milhão de tokens de saída', max_digits=9, decimal_places=4, default=0)
    image_rate = models.DecimalField('Custo estimado por imagem em USD', max_digits=9, decimal_places=4, default=0)
    suggestion_count = models.PositiveSmallIntegerField('Quantidade padrão de sugestões', default=5, choices=((5, 5), (10, 10), (30, 30)))
    article_words = models.PositiveSmallIntegerField('Palavras por artigo', default=1100, validators=[MinValueValidator(800), MaxValueValidator(1500)])

    class Meta:
        verbose_name_plural = 'Configurações'

    def __str__(self):
        return 'Configurações do blog'

    @classmethod
    def current(cls, *, lock=False):
        queryset = cls.objects.select_for_update() if lock else cls.objects
        return queryset.get_or_create(pk=1)[0]

    def clean(self):
        if min(self.monthly_budget, self.input_rate, self.output_rate, self.image_rate) < 0:
            raise ValidationError('Os valores de custo devem ser iguais ou superiores a zero.')


class Category(models.Model):
    name = models.CharField('Nome', max_length=120, unique=True)
    slug = models.SlugField(max_length=180, unique=True, blank=True)

    class Meta:
        ordering = ('name',)
        verbose_name_plural = 'Categorias'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(type(self), self.name)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('blog:category', args=[self.slug])


class Suggestion(models.Model):
    class Status(models.TextChoices):
        SUGGESTED = 'suggested', 'Sugerido'
        APPROVED = 'approved', 'Aprovado'
        REJECTED = 'rejected', 'Rejeitado'

    title = models.CharField('Título sugerido', max_length=200)
    category = models.ForeignKey(Category, verbose_name='Categoria', on_delete=models.PROTECT)
    summary = models.TextField('Resumo da proposta')
    keyword = models.CharField('Palavra-chave principal', max_length=160)
    audience = models.CharField('Público-alvo', max_length=160)
    intent = models.CharField('Intenção de pesquisa', max_length=160)
    status = models.CharField(max_length=12, choices=Status, default=Status.SUGGESTED)
    created_at = models.DateTimeField('Data de criação', auto_now_add=True)

    class Meta:
        ordering = ('-created_at', '-pk')
        verbose_name_plural = 'Sugestões de assuntos'

    def __str__(self):
        return self.title


class Cover(models.Model):
    image = models.ImageField('Imagem', upload_to=cover_path, storage=private_storage)
    alt = models.CharField('Texto alternativo', max_length=250)
    credit = models.CharField('Crédito', max_length=180, blank=True)
    source = models.URLField('Fonte', blank=True)
    created_at = models.DateTimeField('Data de envio', auto_now_add=True)
    approved_at = models.DateTimeField('Imagem aprovada em', null=True, blank=True)

    class Meta:
        verbose_name_plural = 'Biblioteca de imagens'

    def __str__(self):
        return self.alt

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            fields = ('image', 'alt', 'credit', 'source')
            if any(getattr(previous, key) != getattr(self, key) for key in fields):
                raise ValidationError('Cadastre uma nova imagem para substituir a versão existente.')
        super().save(*args, **kwargs)


class Article(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Rascunho'
        REVIEW = 'review', 'Em revisão'
        APPROVED = 'approved', 'Aprovado'
        SCHEDULED = 'scheduled', 'Agendado'
        PUBLISHED = 'published', 'Publicado'
        REJECTED = 'rejected', 'Rejeitado'
        ARCHIVED = 'archived', 'Arquivado'

    class Origin(models.TextChoices):
        MANUAL = 'manual', 'Criado manualmente'
        AI = 'ai', 'Gerado por inteligência artificial'
        MIXED = 'mixed', 'Produção mista'

    class Format(models.TextChoices):
        TEXT = 'text', 'Texto'
        HTML = 'html', 'Editor visual'

    EDITORIAL_FIELDS = (
        'title', 'subtitle', 'slug', 'category_id', 'summary', 'content', 'content_format', 'cover_id', 'seo_title',
        'description', 'keyword', 'author', 'cta_text', 'cta_label', 'cta_destination',
    )
    title = models.CharField('Título', max_length=200)
    subtitle = models.CharField('Subtítulo', max_length=250, blank=True)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    category = models.ForeignKey(Category, verbose_name='Categoria', on_delete=models.PROTECT)
    suggestion = models.OneToOneField(Suggestion, on_delete=models.PROTECT, null=True, blank=True)
    summary = models.TextField('Resumo', blank=True)
    content = models.TextField('Conteúdo', blank=True)
    content_format = models.CharField(max_length=4, choices=Format, default=Format.TEXT)
    origin = models.CharField('Origem do conteúdo', max_length=6, choices=Origin, default=Origin.MANUAL)
    cover = models.ForeignKey(Cover, verbose_name='Imagem de capa', on_delete=models.PROTECT, null=True, blank=True)
    seo_title = models.CharField('Título SEO', max_length=100, blank=True)
    description = models.CharField('Meta description', max_length=200, blank=True)
    keyword = models.CharField('Palavra-chave principal', max_length=160, blank=True)
    author = models.CharField('Autor', max_length=120, default='Equipe Tá Combinado')
    cta_text = models.TextField('Texto da chamada', default='Organize seus horários e receba reservas online com o Tá Combinado.')
    cta_label = models.CharField('Texto do botão', max_length=100, default='Experimente 30 dias grátis')
    cta_destination = models.CharField('Destino do botão', max_length=12, choices=(('home', 'Conheça a plataforma'), ('registro', 'Cadastro')), default='registro')
    status = models.CharField(max_length=12, choices=Status, default=Status.DRAFT, db_index=True)
    created_at = models.DateTimeField('Criado em', auto_now_add=True)
    updated_at = models.DateTimeField('Atualizado em', auto_now=True)
    approved_at = models.DateTimeField('Aprovado em', null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    scheduled_for = models.DateField('Data programada', null=True, blank=True, unique=True)
    published_at = models.DateTimeField('Publicado em', null=True, blank=True, db_index=True)
    views = models.PositiveBigIntegerField('Visualizações', default=0)
    clicks = models.PositiveBigIntegerField('Cliques', default=0)
    ai_alt = models.CharField('Descrição sugerida para a imagem', max_length=250, blank=True)
    ai_links = models.TextField('Links internos sugeridos', blank=True)

    class Meta:
        ordering = ('-published_at', '-pk')
        verbose_name_plural = 'Artigos'

    def __str__(self):
        return self.title

    @classmethod
    def public(cls):
        return cls.objects.filter(
            status=cls.Status.PUBLISHED, published_at__lte=timezone.now(),
            approved_at__isnull=False, cover__approved_at__isnull=False,
        )

    def get_absolute_url(self):
        return reverse('blog:article', args=[self.slug])

    @property
    def plain_content(self):
        return sanitize(self.content).text if self.content_format == self.Format.HTML else self.content

    @property
    def reading_minutes(self):
        return max(1, (len(self.plain_content.split()) + 199) // 200)

    def clean(self):
        if not self.slug:
            return
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', self.slug):
            raise ValidationError({'slug': 'Use apenas letras minúsculas, números e hífens.'})
        if self.slug in ('feed', 'categoria') or SlugHistory.objects.filter(slug=self.slug).exclude(article_id=self.pk).exists():
            raise ValidationError({'slug': 'Este endereço está reservado.'})

    def publication_issues(self):
        required = (
            ('Título', self.title), ('Resumo', self.summary), ('Meta description', self.description),
            ('Conteúdo', self.plain_content), ('Autor', self.author),
            ('Texto do botão', self.cta_label), ('Texto da chamada', self.cta_text),
        )
        missing = [label for label, value in required if not value.strip()]
        issues = [f'Preencha e salve: {", ".join(missing)}.'] if missing else []
        if not self.cover_id:
            issues.append('Selecione uma imagem de capa e salve o artigo.')
        else:
            if not self.cover.alt.strip():
                issues.append('A capa selecionada precisa de texto alternativo.')
            if not self.cover.approved_at:
                issues.append('A capa selecionada ainda está pendente. Abra a imagem na biblioteca e clique em Aprovar imagem.')
        return issues

    def ready(self):
        return not self.publication_issues()

    @transaction.atomic
    def save(self, *args, **kwargs):
        Configuration.current(lock=True)
        old = type(self).objects.filter(pk=self.pk).first() if self.pk else None
        if not self.slug:
            self.slug = unique_slug(
                type(self), self.title,
                reserved=lambda slug: slug in ('feed', 'categoria') or SlugHistory.objects.filter(slug=slug).exists(),
            )
        if old:
            kwargs['update_fields'] = [
                field.name for field in self._meta.concrete_fields
                if not field.primary_key and field.name not in ('views', 'clicks', 'created_at')
            ]
        self.clean()
        if self.content_format == self.Format.HTML:
            self.content = sanitize(self.content).html
        if old:
            changed = any(getattr(old, field) != getattr(self, field) for field in self.EDITORIAL_FIELDS)
            if changed and old.status in (self.Status.APPROVED, self.Status.SCHEDULED):
                self.status = self.Status.REVIEW
                self.approved_at = self.approved_by_id = self.scheduled_for = None
            if old.published_at and old.slug != self.slug:
                SlugHistory.objects.filter(slug=self.slug, article=self).delete()
                SlugHistory.objects.create(slug=old.slug, article=self)
            if old.status == self.Status.PUBLISHED and self.status == self.Status.PUBLISHED and not self.ready():
                raise ValidationError('Um artigo publicado precisa manter conteúdo e capa aprovados.')
        super().save(*args, **kwargs)


class SlugHistory(models.Model):
    slug = models.SlugField(max_length=180, unique=True)
    article = models.ForeignKey(Article, on_delete=models.CASCADE)


class PublicationLog(models.Model):
    article = models.ForeignKey(Article, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    daily_slot = models.DateField(null=True, blank=True, unique=True)
    action = models.CharField(max_length=24)
    detail = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ('-created_at', '-pk')
        verbose_name_plural = 'Histórico de publicações'


class AIJob(models.Model):
    class Kind(models.TextChoices):
        SUGGEST = 'suggestions', 'Gerar sugestões'
        PREVIEW = 'preview', 'Prévia no formulário de artigo'
        ARTICLE = 'article', 'Gerar artigo'
        REWRITE = 'rewrite', 'Reescrever artigo'
        TITLE = 'title', 'Melhorar título'
        SEO = 'seo', 'Melhorar SEO'
        SUMMARY = 'summary', 'Gerar resumo'
        COVER = 'cover', 'Gerar capa'

    class Status(models.TextChoices):
        QUEUED = 'queued', 'Na fila'
        RUNNING = 'running', 'Em execução'
        DONE = 'done', 'Concluído'
        FAILED = 'failed', 'Falhou'

    kind = models.CharField(max_length=16, choices=Kind)
    status = models.CharField(max_length=12, choices=Status, default=Status.QUEUED, db_index=True)
    suggestion = models.ForeignKey(Suggestion, on_delete=models.PROTECT, null=True, blank=True)
    article = models.ForeignKey(Article, on_delete=models.PROTECT, null=True, blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    count = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    model_name = models.CharField(max_length=80, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    estimated_cost = models.DecimalField(max_digits=12, decimal_places=6, default=0)
    result = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ('-created_at', '-pk')
        verbose_name_plural = 'Histórico de utilização da IA'
