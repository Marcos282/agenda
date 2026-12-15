from django.core.management.base import BaseCommand

from blog.ai import process_one


class Command(BaseCommand):
    help = 'Processa uma solicitação pendente de IA no blog.'

    def handle(self, *args, **options):
        self.stdout.write('Tarefa processada.' if process_one() else 'Sem tarefa disponível dentro dos limites.')
