from django.contrib.admin import AdminSite
from django.urls import reverse


class PlatformAdminSite(AdminSite):
    site_header = "Administração da plataforma"

    def has_permission(self, request):
        return (request.tenant is None and request.user.is_active
                and request.user.is_staff and request.user.is_superuser
                and request.user.tenant_id is None)


    def get_app_list(self, request, app_label=None):
        apps = super().get_app_list(request, app_label)
        for app in apps:
            if app['app_label'] != 'blog':
                continue
            app['models'][:0] = [
                {'name': label, 'object_name': name, 'admin_url': reverse(f'admin:blog_{name}')}
                for name, label in (('overview', 'Visão geral'), ('calendar', 'Calendário editorial'))
            ]
        return apps


site = PlatformAdminSite(name='admin')
