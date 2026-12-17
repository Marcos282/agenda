from django import template

from painel.indicadores import INDICADORES

register = template.Library()


@register.inclusion_tag('painel/indicadores/menu.html')
def menu_indicadores(request):
    return {
        'itens': INDICADORES.items(),
        'atual': request.resolver_match.kwargs.get('indicador'),
    }
