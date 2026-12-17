from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect, sync_playwright

from agenda.models import Agendamento
from agenda.test_booking import BookingFixture
from usuarios.models import User


@override_settings(DEBUG=True, TENANT_BASE_DOMAIN='localhost', ALLOWED_HOSTS=['localhost', '.localhost'],
                   DEV_PUBLIC_HOST='', DEV_TENANT_SUBDOMAIN='', SESSION_COOKIE_SECURE=False)
class VisaoGeralBrowserTests(BookingFixture, StaticLiveServerTestCase):
    def test_dashboard(self):
        self.setup_booking()
        admin = User.objects.create_user('visao@example.test', tenant=self.tenant, tipo='ADMIN')
        self.client.force_login(admin)
        agora = timezone.now()
        Agendamento.objects.bulk_create([Agendamento(
            tenant=self.tenant, cliente=self.user, profissional=self.prof, oferta=self.offer,
            inicio=agora - timedelta(days=3), fim=agora - timedelta(days=3) + timedelta(minutes=40),
            duracao_minutos=40, valor=40, conclusao_confirmada_em=agora,
        )])
        root = self.live_server_url.replace('localhost', 'marcos.localhost')
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
            context = browser.new_context()
            context.add_cookies([{'name': settings.SESSION_COOKIE_NAME,
                                  'value': self.client.cookies[settings.SESSION_COOKIE_NAME].value,
                                  'domain': 'marcos.localhost', 'path': '/'}])
            context.route('**/*', lambda route: route.continue_()
                          if urlsplit(route.request.url).hostname == 'marcos.localhost' else route.abort())
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(root + reverse('painel:indicadores:visao_geral'))
            expect(page.locator('[data-grafico] canvas')).to_have_count(5)
            expect(page.locator('[data-metrica=total] strong')).to_have_text('1')
            for width in (1280, 768, 390, 320):
                page.set_viewport_size({'width': width, 'height': 900})
                page.wait_for_function('Array.from(document.querySelectorAll("canvas")).every(c => c.clientWidth === c.closest("[data-grafico]").clientWidth)')
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
            page.select_option('#id_periodo', 'hoje')
            expect(page.locator('#aviso-indicadores')).to_contain_text('Nenhum agendamento')
            page.select_option('#id_periodo', 'personalizado')
            expect(page.locator('#id_inicio')).to_be_visible()
            page.get_by_text('Limpar filtros').click()
            expect(page.locator('[data-grafico] canvas')).to_have_count(5)
            self.assertEqual(errors, [])
            browser.close()
