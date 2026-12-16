# Prévia de compartilhamento da página inicial

Em `usuarios/seo.py`, `platform_metadata()` monta a URL absoluta do JPEG com
`PLATFORM_PUBLIC_URL` e o caminho estático do Django. Em produção, o resultado é
[TaCombinadoAgendamentoFacilotimizada.jpg](https://tacombinado.net/static/TaCombinadoAgendamentoFacilotimizada.jpg).

O template `usuarios/templates/usuarios/seo_head.html` usa o bloco existente de
Open Graph e Twitter para exibir um cartão grande. Só a página inicial institucional
fornece o tipo JPEG e as dimensões de 1672 × 941 pixels. As páginas de segmento
continuam usando as próprias fotos e textos alternativos. Título, descrição,
canonical, JSON-LD e conteúdo visual permanecem iguais.

## Publicação e validação

1. Inclua `usuarios/static/TaCombinadoAgendamentoFacilotimizada.jpg` no deploy.
   Execute `python manage.py collectstatic --noinput` e recarregue a aplicação.
   O Django recria a cópia em `staticfiles/` mesmo após uma coleta com `--clear`.
2. Confira o HTML de https://tacombinado.net/ e o acesso público ao JPEG.
   O teste `python manage.py test usuarios.test_seo` compara as dimensões
   declaradas com o arquivo e verifica a unicidade das tags da prévia.
3. Solicite nova leitura no [depurador do Facebook](https://developers.facebook.com/tools/debug/)
   se a prévia antiga continuar em cache. Confira também um novo envio no WhatsApp.

Na verificação pública, `robots.txt` permitiu acesso geral. A página e a imagem
responderam com HTTP 200 sem `X-Robots-Tag` para os identificadores
`facebookexternalhit/1.1`, `Facebot`, `meta-externalagent/1.1` e `WhatsApp/2.0`.
Essas requisições não verificam filtros por IP de origem da Meta.
