from django.urls import path
from django.views.decorators.http import require_safe

from . import views

app_name = 'blog'
urlpatterns = [
    path('', views.listing, name='index'),
    path('feed/', require_safe(views.BlogFeed()), name='feed'),
    path('categoria/<slug:slug>/', views.listing, name='category'),
    path('<slug:slug>/imagem/<int:image_id>.webp', views.inline_image, name='inline_image'),
    path('<slug:slug>/capa.webp', views.cover, name='cover'),
    path('<slug:slug>/evento/', views.event, name='event'),
    path('<slug:slug>/', views.article, name='article'),
]
