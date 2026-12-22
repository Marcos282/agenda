from types import SimpleNamespace

from django import forms
from django.contrib import messages
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from painel.decorators import admin_tenant_required
from .models import Configuracao, Lembrete, Confirmacao, LembreteRetorno, RetornoResposta
from .services import message_values
from . import evolution
from .webhooks import ensure_webhook, WebhookSetupError


class ConfiguracaoForm(forms.ModelForm):
    class Meta:
        model = Configuracao
        fields = ['lembretes_ativos', 'antecedencia_minutos', 'mensagem_lembrete']
        widgets = {'mensagem_lembrete': forms.Textarea(attrs={'rows': 6}), 'antecedencia_minutos': forms.NumberInput(attrs={'min': 1, 'max': 10080})}
        help_texts = {'antecedencia_minutos': '120 minutos = 2 horas. De 1 minuto a 7 dias.'}


class ConfirmacaoForm(forms.ModelForm):
    class Meta:
        model = Configuracao
        fields = ['confirmacoes_ativas', 'mensagem_confirmacao']
        widgets = {'mensagem_confirmacao': forms.Textarea(attrs={'rows': 6})}


class RetornoForm(forms.ModelForm):
    class Meta:
        model = Configuracao
        fields = ['retornos_ativos', 'mensagem_retorno']
        widgets = {'mensagem_retorno': forms.Textarea(attrs={'rows': 4})}


class RespostaForm(forms.ModelForm):
    class Meta:
        model = Configuracao
        fields = ['confirmar_presenca_whatsapp', 'cancelar_whatsapp', 'cancelamento_antecedencia_minutos']


def _connection_key(tenant):
    return f'whatsapp:connection:v2:{tenant.pk}'


def _connection(tenant, *, fresh=False):
    key = _connection_key(tenant)
    cached = None if fresh else cache.get(key)
    if cached is not None:
        return cached

    info = {'state': 'close'}
    if evolution.configured():
        try:
            info = evolution.connection_info(tenant, scoped=True)
        except evolution.EvolutionError:
            info = {'state': 'unknown'}

    state = info['state']
    if state in ('closed', 'missing'):
        state = 'close'
    labels = {
        'open': ('online', 'Conectado'),
        'close': ('offline', 'Desconectado'),
        'connecting': ('pending', 'Conectando'),
        'unknown': ('unknown', 'Status indisponível'),
    }
    if not isinstance(state, str) or state not in labels:
        state = 'unknown'
    kind, label = labels[state]
    connection = {
        'state': state, 'kind': kind, 'label': label,
        'number': info.get('number', '') if state == 'open' else '',
    }
    cache.set(key, connection, timeout=25)
    return connection


@admin_tenant_required
@require_http_methods(['GET'])
@never_cache
def status_whatsapp(request):
    connection = _connection(request.tenant)
    if request.GET.get('details') == '1':
        return JsonResponse(connection)
    return JsonResponse({'state': connection['state']})


@admin_tenant_required
@require_http_methods(['GET', 'POST'])
def configuracao_whatsapp(request):
    config, _ = Configuracao.objects.get_or_create(tenant=request.tenant)
    form = ConfiguracaoForm(instance=config)
    confirmacao_form = ConfirmacaoForm(instance=config)
    retorno_form = RetornoForm(instance=config)
    resposta_form = RespostaForm(instance=config)
    qr, status = '', ''
    setup_receiving = False
    receiving = None
    if request.method == 'POST':
        action = request.POST.get('acao')
        if action == 'salvar_respostas':
            resposta_form = RespostaForm(request.POST, instance=config)
            if resposta_form.is_valid():
                resposta_form.save()
                messages.success(request, 'Configuração das respostas por WhatsApp salva.')
                return redirect('painel:whatsapp')
        elif action == 'salvar_retorno':
            retorno_form = RetornoForm(request.POST, instance=config)
            if retorno_form.is_valid():
                retorno_form.save()
                messages.success(request, 'Configuração do lembrete de retorno salva.')
                return redirect('painel:whatsapp')
        elif action == 'salvar_confirmacao':
            confirmacao_form = ConfirmacaoForm(request.POST, instance=config)
            if confirmacao_form.is_valid():
                confirmacao_form.save()
                messages.success(request, 'Mensagem de boas-vindas salva.')
                return redirect('painel:whatsapp')
        elif action == 'salvar':
            form = ConfiguracaoForm(request.POST, instance=config)
            if form.is_valid():
                form.save()
                messages.success(request, 'Configurações do WhatsApp salvas.')
                return redirect('painel:whatsapp')
        elif action in {'conectar', 'verificar', 'desconectar', 'configurar_recebimento'}:
            try:
                if action == 'conectar':
                    qr = evolution.connect(request.tenant)
                    setup_receiving = True
                    status = 'Escaneie o QR code e depois verifique a conexão.' if qr else 'QR code ainda indisponível. Verifique a conexão ou gere novamente.'
                elif action == 'desconectar':
                    evolution.request('DELETE', '/instance/logout/' + evolution.instance(request.tenant))
                    status = 'WhatsApp desconectado.'
                else:
                    setup_receiving = True

            except evolution.EvolutionError as exc:
                messages.error(request, str(exc))
    connection = _connection(request.tenant, fresh=True)
    if connection['state'] == 'open':
        qr = ''
        status = ''
    if setup_receiving:
        try:
            ensure_webhook(request.tenant, request=request)
        except WebhookSetupError as exc:
            receiving = {'ready': False, 'message': str(exc)}
        except evolution.EvolutionError:
            receiving = {'ready': False, 'message': 'Não foi possível preparar o recebimento das respostas. Sua conexão foi preservada. Tente novamente em instantes.'}
        else:
            receiving = {'ready': True, 'message': 'Recebimento de respostas configurado.'}
    example = SimpleNamespace(tenant_id=request.tenant.pk, inicio=timezone.now(),
                              cliente_nome='Maria', servico_nome='Serviço escolhido',
                              profissional_nome='Profissional escolhido')
    return render(request, 'whatsapp/configuracao.html', {
        'receiving': receiving,
        'resposta_form': resposta_form,
        'respostas_envios': RetornoResposta.objects.filter(resposta__tenant=request.tenant)
            .select_related('resposta__lembrete__agendamento').order_by('-pk')[:20],
        'retorno_form': retorno_form,
        'retornos': Paginator(LembreteRetorno.objects.filter(agendamento__tenant=request.tenant)
            .select_related('agendamento').order_by('-criado_em', '-pk'), 10
        ).get_page(request.GET.get('retornos_page')),
        'preview_values': message_values(request.tenant, example),
        'confirmacoes': Paginator(Confirmacao.objects.filter(agendamento__tenant=request.tenant)
            .select_related('agendamento').order_by('-criado_em', '-pk'), 10
        ).get_page(request.GET.get('confirmacoes_page')),
        'connection': connection, 'form': form, 'confirmacao_form': confirmacao_form, 'qr': qr, 'status': status, 'api_configurada': evolution.configured(),
        'envios': Paginator(
            Lembrete.objects.filter(agendamento__tenant=request.tenant)
            .select_related('agendamento').order_by('-criado_em', '-pk'), 10,
        ).get_page(request.GET.get('page')),
    })
