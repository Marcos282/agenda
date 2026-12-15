from django.db import migrations

TITLE = 'Como ganhar dinheiro cortando cabelo'
CONTENT = """Ganhar dinheiro cortando cabelo começa por entender quanto cada atendimento custa e quantos horários cabem numa semana de trabalho. A partir daí, você consegue definir preços, divulgar o serviço e acompanhar o que sobra no fim do mês.

## Calcule o custo de cada atendimento

Liste os gastos que variam com o corte, como lâminas, produtos e a taxa do meio de pagamento. Some uma parte dos custos fixos, como aluguel, energia e manutenção das ferramentas. Para distribuir esses custos, use uma estimativa realista dos atendimentos que você conclui num mês comum.

Inclua o tempo total ocupado. Um corte de quarenta minutos pode precisar de mais alguns minutos para preparar a cadeira, limpar as ferramentas e receber o pagamento. Esse intervalo reduz o número de clientes que você consegue atender e precisa aparecer nas contas.

## Escolha um preço que pague seu trabalho

Imagine um corte com R$ 8 em materiais e taxas, mais R$ 12 de custos fixos por horário. Se você cobrar R$ 50, sobram R$ 30 antes de remunerar seu trabalho e considerar outros gastos ou tributos. Os números são ilustrativos. Faça a mesma conta com seus valores e compare cortes que ocupam tempos diferentes.

Estime quanto você precisa retirar para viver e reserve uma parte da receita para manutenção e períodos mais fracos. Se a conta depender de uma agenda lotada todos os dias, teste um cenário com horários livres antes de decidir quanto cobrar.

## Dê aos clientes um caminho simples para reservar

Mostre no perfil profissional quais serviços você faz, onde atende e como marcar um horário. Fotos do seu próprio trabalho, publicadas com autorização quando identificam o cliente, ajudam a pessoa a entender o resultado que pode esperar.

Deixe um link de agendamento no perfil e compartilhe quando alguém perguntar pela disponibilidade. Descreva os serviços com nomes que o cliente entende e informe preço e duração. Ao final do atendimento, explique como reservar a próxima visita.

## Acompanhe ocupação e retorno

Durante algumas semanas, registre cortes concluídos, horários livres, cancelamentos e receita. Faça a revisão por turno para descobrir se a agenda cheia de sábado está escondendo uma terça-feira com pouca procura.

Quando perceber vagas recorrentes, divulgue esses horários e acompanhe se geraram visitas. Antes de oferecer descontos, calcule quanto sobra no preço reduzido e veja se a medida atrai clientes que realmente voltam.

## Comece com uma mudança por semana

Escolha uma ação que caiba na sua rotina. Você pode revisar a duração do serviço mais procurado, publicar a agenda ou convidar clientes a marcar o próximo corte. Use os dados do mês para decidir o próximo ajuste. Assim, o preço e os horários passam a refletir a rotina real da cadeira.
"""


def seed(apps, schema_editor):
    article = apps.get_model('blog', 'Article')
    suggestion = apps.get_model('blog', 'Suggestion')
    db = schema_editor.connection.alias
    subject = suggestion.objects.using(db).get(title=TITLE)
    article.objects.using(db).get_or_create(suggestion_id=subject.pk, defaults={
        'category_id': subject.category_id, 'title': TITLE, 'slug': 'como-ganhar-dinheiro-cortando-cabelo',
        'summary': 'Calcule preços, preencha horários e acompanhe o que sobra de cada corte para organizar a renda como barbeiro.',
        'content': CONTENT, 'status': 'draft', 'seo_title': 'Como ganhar dinheiro cortando cabelo | Tá Combinado',
        'description': 'Aprenda a calcular o preço do corte, organizar a agenda e acompanhar sua receita como barbeiro.',
        'keyword': subject.keyword, 'cta_text': 'Organize sua agenda de cortes e ofereça reservas online aos seus clientes com o Tá Combinado.',
    })


class Migration(migrations.Migration):
    dependencies = [('blog', '0002_editorial_initial')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
