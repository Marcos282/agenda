from datetime import datetime, time, timedelta

from django import forms
from django.utils import timezone

from catalogo.models import Servico
from profissionais.models import Profissional


class FiltrosIndicadores(forms.Form):
    periodo = forms.ChoiceField(label='Período', initial='30', choices=[
        ('hoje', 'Hoje'), ('ontem', 'Ontem'), ('7', 'Últimos 7 dias'),
        ('30', 'Últimos 30 dias'), ('mes', 'Este mês'), ('anterior', 'Mês anterior'),
        ('ano', 'Este ano'), ('personalizado', 'Período personalizado'),
    ])
    inicio = forms.DateField(required=False, label='De', widget=forms.DateInput(attrs={'type': 'date'}))
    fim = forms.DateField(required=False, label='Até', widget=forms.DateInput(attrs={'type': 'date'}))
    profissional = forms.ModelChoiceField(queryset=None, required=False, empty_label='Todos')
    servico = forms.ModelChoiceField(queryset=None, required=False, label='Serviço', empty_label='Todos')

    def __init__(self, tenant, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo, model in [('profissional', Profissional), ('servico', Servico)]:
            self.fields[campo].queryset = model.objects.for_tenant(tenant).order_by('nome', 'pk')

    def clean(self):
        dados = super().clean()
        if self.errors:
            return dados
        hoje = timezone.localdate()
        dia = timedelta(days=1)
        periodo = dados['periodo']
        fim = hoje
        if periodo == 'personalizado':
            inicio, fim = dados['inicio'], dados['fim']
            if not inicio or not fim or fim < inicio:
                raise forms.ValidationError('Informe um período válido, com início até a data final.')
        elif periodo == 'anterior':
            fim = hoje.replace(day=1) - dia
            inicio = fim.replace(day=1)
        elif periodo == 'mes':
            inicio = hoje.replace(day=1)
        elif periodo == 'ano':
            inicio = hoje.replace(month=1, day=1)
        elif periodo == 'ontem':
            inicio = fim = hoje - dia
        elif periodo == 'hoje':
            inicio = hoje
        else:
            inicio = hoje - (int(periodo) - 1) * dia

        try:
            limite = fim + dia
            anterior = inicio - (limite - inicio)
            if anterior.year < 2 or limite.year >= 9999:
                raise OverflowError
        except OverflowError:
            raise forms.ValidationError('Datas fora do intervalo permitido.')
        dados['limites'] = tuple(timezone.make_aware(datetime.combine(d, time.min))
                                 for d in (anterior, inicio, limite))
        return dados
