from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .decorators import admin_tenant_required
from .indicadores_filtros import FiltrosIndicadores
from .indicadores_resumo import visao_geral

INDICADORES = {
    'visao_geral': 'Visão geral',
    'agendamentos': 'Agendamentos',
    'clientes': 'Clientes',
    'profissionais': 'Profissionais',
    'servicos': 'Serviços',
    'faturamento': 'Faturamento',
    'cancelamentos': 'Cancelamentos',
    'ocupacao_da_agenda': 'Ocupação da agenda',
}


@admin_tenant_required
@never_cache
@require_GET
def pagina(request, indicador):
    if indicador == "visao_geral":
        return render(request, "painel/indicadores/visao_geral.html", {
            "titulo": INDICADORES[indicador], "form": FiltrosIndicadores(request.tenant),
        })
    return render(request, 'painel/indicadores/pagina.html', {
        'titulo': INDICADORES[indicador],
    })


@admin_tenant_required
@never_cache
@require_GET
def dados_visao_geral(request):
    parametros = request.GET.copy()
    parametros.setdefault('periodo', '30')
    form = FiltrosIndicadores(request.tenant, parametros)
    if not form.is_valid():
        return JsonResponse({'erro': next(iter(form.errors.values()))[0]}, status=400)
    filtros = form.cleaned_data
    return JsonResponse(visao_geral(request.tenant, filtros['limites'],
                                   filtros['profissional'], filtros['servico']))
