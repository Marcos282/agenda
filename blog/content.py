import re
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit

from django.utils.text import slugify

ALLOWED = {'p', 'br', 'h2', 'h3', 'strong', 'em', 'ul', 'ol', 'li', 'a', 'img', 'blockquote'}
ALIASES = {'div': 'p', 'b': 'strong', 'i': 'em'}
VOID = {'br', 'img'}
IGNORE = {'script', 'style', 'iframe', 'object', 'embed', 'svg', 'math', 'template'}


def safe_link(value):
    if not value or re.search(r'[\s\\\x00-\x1f\x7f]', value):
        return False
    if value.startswith('#'):
        return True
    if value.startswith('/'):
        return not value.startswith('//')
    try:
        parts = urlsplit(value)
        return parts.scheme in ('https', 'http') and bool(parts.hostname) and parts.username is None
    except ValueError:
        return False


@dataclass
class Sanitized:
    html: str
    text: str
    images: set
    headings: list


@dataclass
class OpenTag:
    original: str
    name: str
    index: int
    label: list = field(default_factory=list)


class ArticleHTML(HTMLParser):
    def __init__(self, image_url=None, anchors=False):
        super().__init__(convert_charrefs=True)
        self.image_url = image_url
        self.anchors = anchors
        self.output = []
        self.text = []
        self.images = set()
        self.headings = []
        self.used_anchors = set()
        self.tags = []
        self.ignored = []

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_starttag(self, tag, attrs):
        if tag in IGNORE:
            if tag != 'embed':
                self.ignored.append(tag)
            return
        if self.ignored:
            return
        name = ALIASES.get(tag, tag)
        if name not in ALLOWED:
            return
        attrs = dict(attrs)
        attribute_text = ''
        if name == 'img':
            image_id = attrs.get('data-image-id') or ''
            alt = (attrs.get('alt') or '').strip()[:250]
            if not re.fullmatch(r'[1-9][0-9]{0,17}', image_id) or not alt:
                return
            image_id = int(image_id)
            self.images.add(image_id)
            attribute_text = f' data-image-id="{image_id}" alt="{escape(alt, quote=True)}"'
            if self.image_url:
                src = escape(self.image_url(image_id), quote=True)
                attribute_text += f' src="{src}" width="1200" height="675" loading="lazy" decoding="async"'
        if name == 'a':
            href = (attrs.get('href') or '').strip()
            if not safe_link(href):
                return
            attribute_text = f' href="{escape(href, quote=True)}"'
        if name == 'h3' and not any(heading['level'] == 2 for heading in self.headings):
            name = 'h2'
        if name not in VOID:
            self.tags.append(OpenTag(tag, name, len(self.output)))
        self.output.append(f'<{name}{attribute_text}>')

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
            return
        for index in range(len(self.tags) - 1, -1, -1):
            if self.tags[index].original == tag:
                self.close_through(index)
                break

    def close_through(self, index):
        while len(self.tags) > index:
            opened = self.tags.pop()
            if opened.name in ('h2', 'h3'):
                title = ''.join(opened.label).strip()
                if title:
                    base = anchor = 'secao-' + (slugify(title)[:120] or 'texto')
                    suffix = 2
                    while anchor in self.used_anchors:
                        anchor = f'{base}-{suffix}'
                        suffix += 1
                    self.used_anchors.add(anchor)
                    self.headings.append({'text': title, 'anchor': anchor, 'level': int(opened.name[1])})
                    if self.anchors:
                        self.output[opened.index] = f'<{opened.name} id="{anchor}">'
            self.output.append(f'</{opened.name}>')

    def handle_data(self, data):
        if self.ignored:
            return
        self.output.append(escape(data, quote=False))
        self.text.append(data)
        for tag in self.tags:
            if tag.name in ('h2', 'h3'):
                tag.label.append(data)

    def parse(self, content):
        self.feed(content)
        self.close()
        self.close_through(0)
        return Sanitized(''.join(self.output), ' '.join(self.text).strip(), self.images, self.headings)


def sanitize(content, *, image_url=None, anchors=False):
    return ArticleHTML(image_url, anchors).parse(content)


def plain_to_html(content):
    chunks = re.split(r'\n\s*\n|(?=^#{2,3}\s)', content, flags=re.M)
    markup = []
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue
        heading = re.match(r'^(#{2,3})\s+([^\n]+)(?:\n(.*))?$', chunk, re.S)
        if heading:
            tag = f'h{len(heading[1])}'
            markup.append(f'<{tag}>{escape(heading[2])}</{tag}>')
            chunk = (heading[3] or '').strip()
        if chunk:
            markup.append(f'<p>{escape(" ".join(chunk.splitlines()))}</p>')
    return ''.join(markup)
