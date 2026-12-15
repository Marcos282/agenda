from django.db import migrations
from django.utils.text import slugify

CATEGORIES = (
    'Beleza e estética', 'Cortes masculinos', 'Cortes femininos', 'Moda e estilo',
    'Empreendedorismo', 'Gestão de barbearias', 'Gestão de salões de beleza',
    'Marketing e vendas', 'Tendências', 'Podologia', 'Tecnologia e agendamento',
    'Atendimento e fidelização de clientes',
)
SUBJECTS = (
    ('Como ganhar dinheiro cortando cabelo', 4, 'preço e renda com corte de cabelo'),
    ('Como montar uma barbearia com pouco dinheiro', 5, 'montar barbearia com orçamento limitado'),
    ('Como conseguir mais clientes para sua barbearia', 7, 'conseguir clientes para barbearia'),
    ('Tendências de cortes masculinos para 2027', 1, 'cortes masculinos 2027'),
    ('Tendências de cortes femininos para 2027', 2, 'cortes femininos 2027'),
    ('Como aumentar o faturamento de um salão de beleza', 6, 'faturamento de salão'),
    ('Como calcular o preço de um corte de cabelo', 5, 'preço de corte de cabelo'),
    ('Como fidelizar clientes na barbearia', 11, 'fidelizar clientes na barbearia'),
    ('Como divulgar seu salão pelo Instagram', 7, 'divulgar salão no Instagram'),
    ('Como reduzir faltas nos agendamentos', 10, 'reduzir faltas em agendamentos'),
    ('Como organizar os horários de um salão de beleza', 6, 'organizar horários do salão'),
    ('Como conquistar clientes utilizando o WhatsApp', 7, 'conquistar clientes no WhatsApp'),
    ('Como montar um salão de beleza em casa', 6, 'salão de beleza em casa'),
    ('Como ganhar dinheiro trabalhando com estética', 0, 'renda com estética'),
    ('Como profissionalizar seu atendimento', 11, 'profissionalizar atendimento'),
    ('Como transformar clientes ocasionais em clientes fiéis', 11, 'clientes fiéis'),
    ('Como administrar uma barbearia com vários profissionais', 5, 'gestão de equipe de barbearia'),
    ('Como aumentar o ticket médio de uma barbearia', 5, 'ticket médio da barbearia'),
    ('Vantagens do agendamento online para profissionais da beleza', 10, 'agendamento online para beleza'),
    ('Como organizar uma agenda de atendimento para podólogos', 9, 'agenda para podólogos'),
)


def seed(apps, schema_editor):
    category_model = apps.get_model('blog', 'Category')
    suggestion = apps.get_model('blog', 'Suggestion')
    config = apps.get_model('blog', 'Configuration')
    db = schema_editor.connection.alias
    config.objects.using(db).get_or_create(pk=1)
    categories = [
        category_model.objects.using(db).get_or_create(slug=slugify(name), defaults={'name': name})[0]
        for name in CATEGORIES
    ]
    for title, category, keyword in SUBJECTS:
        suggestion.objects.using(db).get_or_create(title=title, defaults={
            'category_id': categories[category].pk, 'keyword': keyword,
            'summary': f'Guia prático sobre {keyword} com orientações aplicáveis à rotina de atendimento.',
            'audience': 'Profissionais e gestores de beleza e atendimento',
            'intent': 'Informativa', 'status': 'suggested',
        })


class Migration(migrations.Migration):
    dependencies = [('blog', '0001_initial')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
