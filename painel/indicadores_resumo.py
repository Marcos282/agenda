from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import CharField, Count, F, Q, Sum, Value
from django.db.models.functions import (
    Cast, Coalesce, Concat, ExtractHour, ExtractIsoWeekDay, NullIf, TruncDay,
    TruncHour, TruncMonth, TruncWeek,
)
from django.utils import timezone

from agenda.models import Agendamento, Disponibilidade
from catalogo.models import ProfissionalServico

VALIDO = Q(status=Agendamento.Status.CONFIRMADO)
REALIZADO = VALIDO & Q(conclusao_confirmada_em__isnull=False)
CANCELADO = Q(status=Agendamento.Status.CANCELADO)


def clientes(tenant, reservas, inicio):
    # Mesma chave de agrupamento da lista de clientes, sem expor telefones no JSON.
    identidade = Coalesce(
        NullIf('cliente__whatsapp', Value('')), NullIf('contato__whatsapp', Value('')),
        Concat(Value('contato-'), Cast('contato_id', CharField()), Value('-usuario-'), Cast('cliente_id', CharField())),
    )
    historico = Agendamento.objects.for_tenant(tenant).filter(
        REALIZADO, inicio__lt=inicio,
    ).order_by().annotate(pessoa=identidade).values('pessoa')
    contagens = reservas.filter(REALIZADO).annotate(pessoa=identidade).aggregate(
        distintos=Count('pessoa', distinct=True),
        recorrentes=Count('pessoa', distinct=True, filter=Q(pessoa__in=historico)),
    )
    return contagens['distintos'] - contagens['recorrentes'], contagens['recorrentes']


def ocupacao(tenant, reservas, inicio, fim, profissional, servico):
    periodos = Disponibilidade.objects.for_tenant(tenant).ativos().filter(
        data__gte=inicio.date(), data__lt=fim.date(),
    )
    if profissional:
        periodos = periodos.filter(profissional=profissional)
    if servico:
        habilitados = ProfissionalServico.objects.for_tenant(tenant).filter(servico=servico)
        periodos = periodos.filter(profissional_id__in=habilitados.values('profissional_id'))

    janelas = defaultdict(deque)
    disponivel = ocupado = timedelta()
    tz = timezone.get_current_timezone()
    for pk, data, de, ate in periodos.values_list(
        'profissional_id', 'data', 'hora_inicio', 'hora_fim',
    ).iterator():
        a, b = (datetime.combine(data, h, tz).astimezone(UTC) for h in (de, ate))
        janelas[pk].append((a, b))
        disponivel += b - a
    if not disponivel:
        return None

    # Os dois conjuntos têm exclusão de sobreposição por profissional no PostgreSQL.
    horarios = reservas.filter(VALIDO).order_by('inicio').values_list('profissional_id', 'inicio', 'fim')
    for pk, a, b in horarios.iterator():
        fila = janelas[pk]
        while fila and fila[0][1] <= a:
            fila.popleft()
        for esquerda, direita in fila:
            if esquerda >= b:
                break
            ocupado += min(b, direita) - max(a, esquerda)
    return round(100 * ocupado / disponivel, 2)


def resumo(tenant, base, inicio, fim, profissional, servico):
    reservas = base.filter(inicio__gte=inicio, inicio__lt=fim)
    valores = reservas.aggregate(
        total=Count('pk'), realizados=Count('pk', filter=REALIZADO),
        cancelados=Count('pk', filter=CANCELADO),
        faltas=Count('pk', filter=Q(status=Agendamento.Status.NAO_COMPARECEU)),
        faturamento=Sum('valor', filter=REALIZADO, default=Decimal('0')),
    )
    valores['novos'], valores['recorrentes'] = clientes(tenant, reservas, inicio)
    valores['ticket'] = ((valores['faturamento'] / valores['realizados']).quantize(
        Decimal('0.01'), rounding=ROUND_HALF_UP) if valores['realizados'] else None)
    valores['ocupacao'] = ocupacao(tenant, reservas, inicio, fim, profissional, servico)
    return valores


def evolucao(reservas, inicio, fim):
    dias = (fim.date() - inicio.date()).days
    if dias == 1:
        truncar, formato, passo = TruncHour, '%Hh', timedelta(hours=1)
    elif dias <= 31:
        truncar, formato, passo = TruncDay, '%d/%m', timedelta(days=1)
    elif dias <= 120:
        truncar, formato, passo = TruncWeek, '%d/%m', timedelta(days=7)
        inicio -= timedelta(days=inicio.weekday())
    else:
        truncar, formato, passo = TruncMonth, '%m/%Y', None
        inicio = inicio.replace(day=1)
    blocos = reservas.annotate(bloco=truncar('inicio')).values('bloco').annotate(
        total=Count('pk'), realizados=Count('pk', filter=REALIZADO), cancelados=Count('pk', filter=CANCELADO),
    )
    indice = {item['bloco']: item for item in blocos}
    pontos = []
    while inicio < fim:
        item = indice.get(inicio, {})
        pontos.append([inicio.strftime(formato), item.get('total', 0),
                       item.get('realizados', 0), item.get('cancelados', 0)])
        if passo:
            inicio += passo
        else:
            inicio = (inicio + timedelta(days=32)).replace(day=1)
    return pontos


def visao_geral(tenant, limites, profissional, servico):
    anterior, inicio, fim = limites
    base = Agendamento.objects.for_tenant(tenant)
    if profissional:
        base = base.filter(profissional=profissional)
    if servico:
        base = base.filter(oferta__servico=servico)
    atual = resumo(tenant, base, inicio, fim, profissional, servico)
    passado = resumo(tenant, base, anterior, inicio, profissional, servico)
    reservas = base.filter(inicio__gte=inicio, inicio__lt=fim)
    ranking = reservas.filter(REALIZADO, oferta__tenant=tenant, oferta__servico__tenant=tenant).values(
        nome=F('oferta__servico__nome'), codigo=F('oferta__servico_id'),
    ).annotate(total=Count('pk')).order_by('-total', 'nome', 'codigo')[:10]
    movimento = reservas.filter(VALIDO).values(
        dia=ExtractIsoWeekDay('inicio'), hora=ExtractHour('inicio'),
    ).annotate(total=Count('pk'))
    return {
        'atual': atual, 'anterior': passado,
        'datas': [d.strftime('%d/%m/%Y') for d in (anterior, inicio - timedelta(days=1),
                                                  inicio, fim - timedelta(days=1))],
        'evolucao': evolucao(reservas, inicio, fim),
        'servicos': [{'nome': r['nome'], 'total': r['total']} for r in ranking],
        'movimento': list(movimento),
    }
