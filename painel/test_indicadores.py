from django.test import TestCase, override_settings
from django.urls import reverse

from tenants.models import Tenant
from usuarios.models import User

from .indicadores import INDICADORES


@override_settings(TENANT_BASE_DOMAIN='localhost')
class IndicadoresTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        tenant = Tenant.objects.create(nome='Loja', subdomain='loja')
        Tenant.objects.create(nome='Outra', subdomain='outra')
        cls.admin = User.objects.create_user('admin@example.test', tenant=tenant, tipo='ADMIN')
        cls.cliente = User.objects.create_user('cliente@example.test', tenant=tenant)

    def test_menu_e_paginas(self):
        self.client.force_login(self.admin)
        self.client.defaults['HTTP_HOST'] = 'loja.localhost'
        inicio = self.client.get(reverse('painel:inicio'))
        self.assertContains(inicio, 'id="indicadores-menu" hidden')
        self.assertEqual(len(INDICADORES), 8)
        for chave, titulo in INDICADORES.items():
            with self.subTest(chave=chave):
                url = reverse(f'painel:indicadores:{chave}')
                self.assertTrue(url.startswith('/painel/indicadores/'))
                self.assertContains(inicio, f'href="{url}"')
                pagina = self.client.get(url)
                self.assertContains(pagina, f'<h1>{titulo}</h1>')
                self.assertContains(pagina, 'aria-expanded="true"')
                self.assertContains(pagina, 'aria-current="page"', count=1)
                self.assertEqual(b'echarts.min.js' in pagina.content, chave == 'visao_geral')
                self.assertEqual(self.client.post(url).status_code, 405)

    def test_acesso_restrito(self):
        url = reverse('painel:indicadores:faturamento')
        self.client.defaults['HTTP_HOST'] = 'loja.localhost'
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(url).status_code, 302)
        profissional = User.objects.create_user("prof@example.test", tenant=self.admin.tenant, tipo="PROFISSIONAL")
        self.client.force_login(profissional)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url, HTTP_HOST='outra.localhost').status_code, 403)
