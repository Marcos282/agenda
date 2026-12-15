from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError


def normalize_cover(file):
    if file.size > 12 * 1024 * 1024:
        raise ValidationError('A capa deve ter no máximo 12 MB.')
    try:
        file.seek(0)
        with Image.open(file) as source:
            if source.format not in ('PNG', 'JPEG', 'WEBP') or source.width * source.height > 24_000_000:
                raise ValidationError('Envie JPEG, PNG ou WebP com até 24 megapixels.')
            photo = ImageOps.fit(ImageOps.exif_transpose(source).convert('RGB'), (1200, 675), Image.Resampling.LANCZOS)
            output = BytesIO()
            photo.save(output, 'WEBP', quality=83, method=6)
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise ValidationError('Não foi possível ler a imagem de capa.') from error
    return ContentFile(output.getvalue(), name='capa.webp')
