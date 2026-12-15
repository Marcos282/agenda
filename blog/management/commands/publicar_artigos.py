import logging

from django.core.management.base import BaseCommand

from blog.editorial import publish_due

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Verifica e executa a publicação automática diária do blog.'

    def handle(self, *args, **options):
        try:
            self.stdout.write(publish_due())
        except Exception:
            logger.exception('Erro ao verificar a publicação do blog')
            raise
