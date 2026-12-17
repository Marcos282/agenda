from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from agenda.models import Agendamento, Disponibilidade
from agenda.test_booking import BookingFixture
from catalogo.models import Servico
from profissionais.models import Profissional
from usuarios.models import ContatoCliente, User

from .indicadores_resumo import visao_geral


@override_settings(TENANT_BASE_DOMAIN='localhost', DEV_PUBLIC_HOST='', DEV_TENANT_SUBDOMAIN='')
class VisaoGeralTests(BookingFixture, TestCase):
    def setUp(self):
        self.setup_booking()
        self.admin = User.objects.create_user('painel@example.test', tenant=self.tenant, tipo='ADMIN')
        self.client.force_login(self.admin)
        self.client.defaults['HTTP_HOST'] = 'marcos.localhost'
        self.url = reverse('painel:indicadores:dados_visao_geral')
        self.inicio = datetime(2025, 2, 3, tzinfo=ZoneInfo(self.tenant.timezone))
        self.params = dict(periodo='personalizado', inicio='2025-02-03', fim='2025-02-03')

    def reserva(self, hora, **kwargs):
        inicio = self.inicio + timedelta(hours=hora)
        dados = dict(tenant=self.tenant, cliente=self.user, profissional=self.prof, oferta=self.offer,
                     inicio=inicio, fim=inicio + timedelta(hours=1), duracao_minutos=60,
                     valor=Decimal('35.50'), conclusao_confirmada_em=inicio + timedelta(hours=1))
        dados.update(kwargs)
        return Agendamento(**dados)

    def test_vazio_e_periodos(self):
        for periodo in ('hoje', 'ontem', '7', '30', 'mes', 'anterior', 'ano'):
            dados = self.client.get(self.url, {'periodo': periodo}).json()
            self.assertEqual(dados['atual']['total'], 0)
            self.assertIsNone(dados['atual']['ticket'])
            self.assertIsNone(dados['atual']['ocupacao'])
        self.assertEqual(len(self.client.get(self.url).json()['evolucao']), 30)
        for fim in ('', '2025-02-02', 'erro'):
            self.assertEqual(self.client.get(self.url, dict(self.params, fim=fim)).status_code, 400)

    def disponibilidade(self):
        Disponibilidade.objects.bulk_create([
            Disponibilidade(tenant=self.tenant, profissional=self.prof, data=self.inicio.date(),
                            hora_inicio=time(de), hora_fim=time(ate))
            for de, ate in [(9, 11), (12, 14)]
        ])

    def test_resultados(self):
        self.disponibilidade()
        Agendamento.objects.bulk_create([
            self.reserva(-1), self.reserva(9), self.reserva(10, cliente=self.second, valor=20),
            self.reserva(11, conclusao_confirmada_em=None),
            self.reserva(12, status='CANCELADO', cancelado_em=self.inicio, conclusao_confirmada_em=None),
            self.reserva(13, status='NAO_COMPARECEU', nao_compareceu_em=self.inicio, conclusao_confirmada_em=None),
        ])
        resposta = self.client.get(self.url, self.params)
        self.assertIn('no-store', resposta.headers['Cache-Control'])
        dados = resposta.json()
        self.assertEqual(dados['atual'], dict(total=5, realizados=2, cancelados=1, faltas=1,
                                             novos=1, recorrentes=1, faturamento='55.50',
                                             ticket='27.75', ocupacao=50))
        self.assertEqual(dados['anterior']['novos'], 1)
        self.assertEqual(dados['servicos'], [{'nome': 'Corte', 'total': 2}])
        self.assertEqual(dados['evolucao'][12], ['12h', 1, 0, 1])
        self.assertEqual(len(dados['movimento']), 3)
        self.assertTrue(all(m['dia'] == 1 for m in dados['movimento']))

    def test_filtros_e_isolamento(self):
        Agendamento.objects.bulk_create([self.reserva(9)])
        for chave, modelo, local in [('profissional', Profissional, self.prof), ('servico', Servico, self.service)]:
            outro = modelo.objects.create(tenant=self.other, nome='Externo')
            interno = modelo.objects.create(tenant=self.tenant, nome='Interno')
            for pk, total in [(interno.pk, 0), (local.pk, 1)]:
                dados = self.client.get(self.url, {**self.params, chave: pk}).json()
                self.assertEqual(dados['atual']['total'], total)
            self.assertEqual(self.client.get(self.url, {**self.params, chave: outro.pk}).status_code, 400)
        filtros = dict(self.params, profissional=self.prof.pk, servico=self.service.pk, tenant=self.other.pk)
        self.assertEqual(self.client.get(self.url, filtros).json()['atual']['total'], 1)
        self.assertEqual(self.client.post(self.url).status_code, 405)
        self.assertEqual(self.client.get(self.url, HTTP_HOST='wanessa.localhost').status_code, 403)
        admin = User.objects.create_user('outro@example.test', tenant=self.other, tipo='ADMIN')
        self.client.force_login(admin)
        self.assertEqual(self.client.get(self.url, self.params, HTTP_HOST='wanessa.localhost').json()['atual']['total'], 0)
        self.client.force_login(User.objects.create_user('pro@example.test', tenant=self.tenant, tipo='PROFISSIONAL'))
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_volume(self):
        self.disponibilidade()
        Agendamento.objects.bulk_create([self.reserva(h) for h in range(2400)])
        limites = [self.inicio + timedelta(days=d) for d in (-100, 0, 100)]
        with timezone.override(self.inicio.tzinfo), self.assertNumQueries(10):
            dados = visao_geral(self.tenant, limites, None, None)
        self.assertEqual(dados['atual']['realizados'], 2400)
        self.assertEqual(dados['atual']['novos'], 1)
        self.assertEqual(len(dados['movimento']), 168)

    def test_contato_sem_conta_e_historico(self):
        contato = ContatoCliente.objects.create(tenant=self.tenant, nome='Cliente', whatsapp=self.user.whatsapp)
        Agendamento.objects.bulk_create([
            self.reserva(-10), self.reserva(10, cliente=None, contato=contato),
            self.reserva(11, cliente=None, contato=contato),
        ])
        dados = self.client.get(self.url, self.params).json()['atual']
        self.assertEqual((dados['novos'], dados['recorrentes']), (0, 1))

    def test_fuso_e_virada_do_mes(self):
        self.tenant.timezone = 'America/Manaus'
        self.tenant.save(update_fields=['timezone'])
        # 00h de São Paulo ainda é 23h do dia anterior em Manaus.
        self.inicio = self.inicio.replace(day=1)
        Agendamento.objects.bulk_create([self.reserva(0), self.reserva(1)])
        params = dict(self.params, inicio='2024-12-01', fim='2025-04-30')
        dados = self.client.get(self.url, params).json()
        self.assertEqual(dados['evolucao'][1:3], [['01/2025', 1, 1, 0], ['02/2025', 1, 1, 0]])
        self.assertEqual(sorted(m['hora'] for m in dados['movimento']), [0, 23])
