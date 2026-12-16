from django import forms
from django.core.exceptions import ValidationError
from django.urls import reverse

from .content import plain_to_html, sanitize
from .models import Article, Cover


def editor_image_url(image_id):
    return reverse('admin:blog_cover_file', args=[image_id])


class VisualEditor(forms.Textarea):
    template_name = 'blog/editor_widget.html'

    class Media:
        css = {'all': ('blog/editor.css',)}
        js = ('blog/editor.js',)

    def get_context(self, name, value, attrs):
        markup = sanitize(value or '', image_url=editor_image_url).html
        context = super().get_context(name, markup, attrs)
        context['library_images'] = [
            {'id': image.pk, 'alt': image.alt, 'url': editor_image_url(image.pk)}
            for image in Cover.objects.order_by('-pk').only('alt')
        ]
        return context


class ArticleForm(forms.ModelForm):
    content = forms.CharField(label='Conteúdo', required=False, widget=VisualEditor,
                              max_length=100_000, strip=False,
                              help_text='Use a barra de formatação. Envie imagens à biblioteca antes de inseri-las no texto.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'suggestion' in self.fields:
            self.fields['suggestion'].label = 'Assunto de origem'
            self.fields['suggestion'].help_text = 'Opcional. Cada assunto pode ser vinculado a um artigo.'
        self.original_content = self.instance.content
        self.original_format = self.instance.content_format
        if self.original_format == Article.Format.TEXT and (self.instance.pk or not self.initial.get('content')):
            self.initial['content'] = plain_to_html(self.original_content)

    def clean_slug(self):
        slug = self.cleaned_data['slug']
        if self.instance.pk and self.instance.published_at and not slug:
            raise ValidationError('Informe um slug para o artigo publicado.')
        return slug

    def clean_content(self):
        cleaned = sanitize(self.cleaned_data['content'])
        if len(cleaned.images) > 30:
            raise ValidationError('Insira até 30 imagens da biblioteca por artigo.')
        if Cover.objects.filter(pk__in=cleaned.images).count() != len(cleaned.images):
            raise ValidationError('Uma imagem do conteúdo não foi encontrada na biblioteca.')
        if cleaned.html == sanitize(self.initial.get('content', '')).html and (self.instance.pk or not cleaned.html):
            self.instance.content_format = self.original_format
            return self.original_content
        self.instance.content_format = Article.Format.HTML
        return cleaned.html

    def clean(self):
        values = super().clean()
        if self.instance.status == Article.Status.PUBLISHED:
            required = ('title', 'summary', 'description', 'author', 'cta_label', 'cta_text')
            content = values.get('content', '')
            if self.instance.content_format == Article.Format.HTML:
                content = sanitize(content).text
            if not content.strip() or any(not (values.get(field) or '').strip() for field in required):
                raise ValidationError('Mantenha os campos editoriais de um artigo publicado.')
            cover = values.get('cover')
            if not cover or not cover.approved_at:
                raise ValidationError('A capa do artigo publicado precisa estar aprovada.')
        return values
