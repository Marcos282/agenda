import re
from html import escape, unescape

from .content import sanitize
from .models import Article, SlugHistory, unique_slug


LIMITS = {
    'title': 200, 'subtitle': 250, 'slug': 180, 'summary': 750,
    'seo_title': 100, 'description': 200, 'keyword': 160, 'ai_alt': 250,
}
BLOCKS = ('p', 'h2', 'h3', 'li')


def render_preview(fields, blocks):
    if not isinstance(blocks, list) or not 5 <= len(blocks) <= 150:
        raise ValueError
    parts = []
    tags = []
    for block in blocks:
        if not isinstance(block, dict) or set(block) != {'tag', 'text'}:
            raise ValueError
        tag, text = block['tag'], block['text']
        if tag not in BLOCKS or not isinstance(text, str) or not text.strip():
            raise ValueError
        if len(text) > 3000 or re.match(r'^\s*#', text):
            raise ValueError
        if tag == 'li' and tags[-1:] != ['li']:
            parts.append('<ul>')
        elif tag != 'li' and tags[-1:] == ['li']:
            parts.append('</ul>')
        tags.append(tag)
        parts.append(f'<{tag}>{escape(text.strip())}</{tag}>')
    if (tags[0] != 'p' or tags[-1] != 'p' or 'h2' not in tags or 'h3' not in tags
            or tags.index('h3') < tags.index('h2')):
        raise ValueError
    body = sanitize(''.join(parts))
    for value in [*fields.values(), body.text]:
        if '\x00' in value or re.search(r'<[^>]*>', unescape(value)):
            raise ValueError
    if not 800 <= len(re.findall(r"\b\w+(?:[-’']\w+)*\b", body.text)) <= 1500 or len(body.html) > 100000:
        raise ValueError
    fields['slug'] = unique_slug(
        Article, fields['slug'],
        reserved=lambda slug: slug in ('feed', 'categoria') or SlugHistory.objects.filter(slug=slug).exists(),
    )
    return {**fields, 'content': body.html}
