from django.core.exceptions import ValidationError
from django.db import transaction

from .content import sanitize
from .models import Article, Configuration

CATEGORY_GUIDES = {
    'beleza-e-estetica': ('Organize o atendimento', 'Descreva o serviço, combine a duração e separe tempo entre clientes para preparar a sala e os materiais.'),
    'cortes-masculinos': ('Alinhe o corte antes de começar', 'Compare referências com o cliente. Combine o comprimento na lateral e no topo e explique como manter o acabamento na rotina.'),
    'cortes-femininos': ('Combine comprimento e manutenção', 'Mostre referências compatíveis com a textura do cabelo e confirme com a cliente quanto será retirado e como ela pretende finalizar o corte.'),
    'moda-e-estilo': ('Adapte as referências à rotina', 'Escolha referências compatíveis com o tempo de manutenção e as ocasiões do dia a dia. Explique o que muda entre as opções.'),
    'empreendedorismo': ('Teste os números antes de investir', 'Liste os custos fixos e os gastos por atendimento. Compare a receita esperada com a capacidade real de agenda antes de assumir novos compromissos.'),
    'gestao-de-barbearias': ('Planeje o tempo de cadeira', 'Cadastre tempos separados para corte, barba e combo. Compare faltas e vagas por turno antes de alterar a disponibilidade da equipe.'),
    'gestao-de-saloes-de-beleza': ('Distribua os horários da equipe', 'Separe os tempos de cada serviço. Confira a disponibilidade de bancadas e lavatórios antes de abrir horários que dependam do mesmo espaço.'),
    'marketing-e-vendas': ('Crie um caminho claro para a reserva', 'Mostre o serviço, informe como reservar e acompanhe os pedidos que chegam por cada canal antes de investir mais em divulgação.'),
    'tendencias': ('Verifique a tendência na prática', 'Compare referências recentes e observe o que seus clientes já pedem. Teste uma novidade com um público pequeno antes de ampliar a oferta.'),
    'podologia': ('Organize a agenda de atendimento', 'Separe tempo para a preparação da sala e para registrar retornos. Compartilhe horários disponíveis e preserve a privacidade dos clientes nas mensagens.'),
    'tecnologia-e-agendamento': ('Teste o caminho do cliente', 'Publique os serviços com duração e horários livres. Abra o link pelo celular e faça uma reserva de teste para conferir a experiência e a confirmação.'),
    'atendimento-e-fidelizacao-de-clientes': ('Combine o próximo contato', 'Confirme o que foi acordado e ofereça um caminho simples para retorno ou remarcação. Registre dúvidas recorrentes para melhorar as orientações.'),
}


@transaction.atomic
def generate_draft(article_id):
    Configuration.current(lock=True)
    article = Article.objects.select_for_update().get(pk=article_id)
    if article.status not in (Article.Status.DRAFT, Article.Status.REVIEW):
        raise ValidationError('Use o modelo em um artigo em rascunho ou em revisão.')
    existing = sanitize(article.content) if article.content_format == Article.Format.HTML else None
    has_content = bool(existing.text or existing.images) if existing else bool(article.content.strip())
    if has_content:
        raise ValidationError('O artigo já tem conteúdo. Crie um rascunho vazio para usar o modelo.')
    heading, example = CATEGORY_GUIDES.get(article.category.slug, (
        'Comece por uma ação que possa acompanhar',
        'Escolha um ponto da rotina para melhorar, registre a situação atual e combine com a equipe um teste que caiba em uma semana.',
    ))
    article.content = (
        f'Em {article.category.name.lower()}, vale começar com uma mudança que caiba na rotina e que possa ser avaliada depois. '
        f'Use “{article.title}” como ponto de partida para escolher o que revisar.\n\n'
        f'## {heading}\n\n{example}\n\n'
        '## Confira o resultado\n\n'
        'Ao fim da semana, compare o que mudou com a situação inicial. Registre uma dificuldade que ainda aparece '
        'e escolha o próximo ajuste com base no que você observou.'
    )
    article.content_format = Article.Format.TEXT
    article.save()
