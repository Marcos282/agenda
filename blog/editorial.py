from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Article, Configuration, PublicationLog

EDITORIAL_ZONE = ZoneInfo('America/Sao_Paulo')


def local_now(now=None):
    return timezone.localtime(now or timezone.now(), EDITORIAL_ZONE)


def slot_time(day, config):
    return datetime.combine(day, config.publication_time, tzinfo=EDITORIAL_ZONE)


@transaction.atomic
def transition(article_id, action, user, day=None):
    if not (user.is_active and user.is_staff and user.is_superuser and user.tenant_id is None):
        raise ValidationError('Ação exclusiva da administração institucional.')
    if action not in ('approve', 'approve_next', 'approve_date', 'schedule', 'publish', 'approve_publish', 'cancel', 'review', 'reject', 'archive'):
        raise ValidationError('Ação editorial desconhecida.')
    config = Configuration.current(lock=True)
    article = Article.objects.select_for_update().get(pk=article_id)
    now = local_now()
    statuses = Article.Status
    if action in ('approve', 'approve_next', 'approve_date', 'approve_publish'):
        if article.status not in (statuses.DRAFT, statuses.REVIEW, statuses.REJECTED, statuses.APPROVED, statuses.SCHEDULED):
            raise ValidationError('Este artigo não está no fluxo de aprovação.')
        require_ready(article)
        article.approved_at, article.approved_by = now, user
        article.status = statuses.APPROVED
        article.scheduled_for = None
    if action in ('approve_next', 'approve_date', 'schedule'):
        require_ready(article)
        if article.status not in (statuses.APPROVED, statuses.SCHEDULED) or not article.approved_at:
            raise ValidationError('Aprove o artigo antes de agendar.')
        earliest = now.date() + timedelta(days=now >= slot_time(now.date(), config))
        taken = set(Article.objects.exclude(pk=article.pk).filter(scheduled_for__gte=earliest)
                    .values_list('scheduled_for', flat=True))
        taken.update(PublicationLog.objects.filter(daily_slot__gte=earliest).values_list('daily_slot', flat=True))
        if action == 'approve_date' and day is None:
            raise ValidationError('Informe a data de publicação.')
        if day is None:
            day = earliest
            while day in taken:
                day += timedelta(days=1)
        if day < earliest or day in taken:
            raise ValidationError('Escolha uma data futura disponível no calendário.')
        article.status, article.scheduled_for = statuses.SCHEDULED, day
    elif action in ('publish', 'approve_publish'):
        require_ready(article)
        if article.status not in (statuses.APPROVED, statuses.SCHEDULED) or not article.approved_at:
            raise ValidationError('Aprove o artigo antes de publicar.')
        publish(article, now)
    elif action == 'cancel':
        if article.status != statuses.SCHEDULED:
            raise ValidationError('O artigo não está agendado.')
        article.status, article.scheduled_for = statuses.APPROVED, None
    elif action in ('review', 'reject', 'archive'):
        if article.status == statuses.PUBLISHED and action != 'archive':
            raise ValidationError('Arquive o artigo publicado para retirá-lo do site.')
        article.status = {'review': statuses.REVIEW, 'reject': statuses.REJECTED, 'archive': statuses.ARCHIVED}[action]
        article.approved_at = article.approved_by = article.scheduled_for = None
    article.save()
    PublicationLog.objects.create(article=article, action=action, detail=f'Administrador #{user.pk}')
    return article


def require_ready(article):
    issues = article.publication_issues()
    if issues:
        raise ValidationError(issues)


def publish(article, now):
    article.status = Article.Status.PUBLISHED
    article.scheduled_for = None
    article.published_at = now


@transaction.atomic
def publish_due(now=None):
    config = Configuration.current(lock=True)
    now = local_now(now)
    day = now.date()
    if now < slot_time(day, config):
        return 'antes do horário'
    if PublicationLog.objects.filter(daily_slot=day).exists():
        return 'publicação diária já realizada'

    due = Article.objects.select_for_update().filter(
        status=Article.Status.SCHEDULED, approved_at__isnull=False, scheduled_for__lte=day,
    ).order_by('scheduled_for', 'pk')
    for article in due:
        issues = article.publication_issues()
        if issues:
            PublicationLog.objects.create(article=article, action='bloqueado', detail=' '.join(issues)[:250])
            article.status = Article.Status.REVIEW
            article.approved_at = article.approved_by = article.scheduled_for = None
            article.save()
            continue
        publish(article, now)
        article.save()
        PublicationLog.objects.create(article=article, action='automatico', daily_slot=day)
        return f'artigo {article.pk} publicado'
    return 'sem artigo elegível'
