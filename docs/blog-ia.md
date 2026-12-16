# Blog Inteligente do Tá Combinado

O blog é uma aplicação Django institucional com dados próprios no PostgreSQL. As páginas reutilizam a folha de estilos do manual. A administração ocorre no Django Admin da plataforma, acessível a superusuários ativos, staff e sem estabelecimento associado.

## Modelos e rotas

| Modelo | Finalidade |
| --- | --- |
| Category | Categoria editável com slug estável. |
| Suggestion | Proposta revisável com assunto, categoria, resumo, palavra-chave, público e intenção. |
| Article | Conteúdo, metadados, aprovação, calendário e métricas locais. |
| Cover | Imagem normalizada e aprovada separadamente na biblioteca. |
| SlugHistory | Redirecionamento 301 dos endereços antigos de artigos publicados. |
| Configuration | Horário, modelo, limites e tarifas de referência. |
| AIJob | Fila e histórico de uso, resultado, custo estimado e erro. |
| PublicationLog | Histórico editorial e registro exclusivo da publicação automática diária. |

O endereço `/blog/` lista e pesquisa artigos, `/blog/categoria/<slug>/` mostra uma categoria, `/blog/<slug>/` mostra um artigo e `/blog/feed/` serve o RSS. O sitemap acrescenta os artigos publicados e suas categorias às rotas institucionais existentes. O blog vazio e as páginas de busca usam `noindex`. As prévias e as capas pendentes usam rotas protegidas pelo Admin.

## Processo editorial

1. Em **Admin → Blog → Sugestões de assuntos**, edite e aprove os assuntos que deseja enviar à fila para geração.
2. Em **Artigos**, escreva ou revise o rascunho no editor visual. A barra formata parágrafos, subtítulos, negrito, itálico, listas e links. Selecione as imagens da biblioteca e escreva o texto alternativo ao inseri-las. O servidor sanitiza o HTML ao salvar e ao exibir. Conteúdo antigo em texto continua disponível no mesmo editor.
3. Em **Biblioteca de imagens**, envie uma capa JPEG, PNG ou WebP de até 12 MB e 24 megapixels. O servidor converte para WebP de 1200 × 675 e remove metadados. Confira crédito, fonte, direito de uso e texto alternativo. Aprove a imagem separadamente e selecione-a no artigo. Uma substituição usa uma nova entrada na biblioteca.
4. Abra **Visualizar artigo** e revise o texto e a imagem. Para saúde, odontologia e podologia, confira especialmente as afirmações clínicas. Propostas de IA para artigos existentes ficam no histórico até aplicação humana.
5. Em **Fluxo editorial e IA**, aprove e escolha a próxima data livre ou selecione uma data. Use **Publicar agora** na edição para publicar imediatamente. Se o artigo ainda estiver em revisão ou rascunho, a confirmação aprova a versão salva e a publica em uma ação. A capa precisa estar aprovada.
6. Use o **Calendário editorial** para reagendar. Alterações relevantes em artigos aprovados ou agendados devolvem o artigo à revisão e liberam a data. Artigos publicados podem ser editados manualmente. A troca de slug preserva o endereço anterior com 301 enquanto o artigo estiver público.

As migrações incluem 12 categorias, 20 assuntos sugeridos e o primeiro rascunho, **Como ganhar dinheiro cortando cabelo**, ainda sem capa, aprovação ou data.

## Prévia ao adicionar um artigo

Em `/admin/blog/article/add/`, selecione um assunto sugerido ou aprovado sem artigo vinculado e clique em **✨ Gerar conteúdo com IA**. O botão envia somente o identificador do assunto e o token CSRF. O assunto não muda de status. O formulário consulta a tarefa do administrador autenticado. Em produção, o worker processa a prévia. A fila descarta prévias que aguardaram mais de três minutos para iniciar. O navegador espera até cinco minutos.

Em desenvolvimento com `DEBUG=True`, o próprio POST processa somente a prévia solicitada, sem depender do timer. Com o modelo inicial `gpt-5-mini` e ambas as tarifas zeradas, a prévia local usa `gpt-5.4-mini` e estima US$ 0,75 por milhão de tokens de entrada e US$ 4,50 por milhão de saída, conforme [preços do modelo](https://developers.openai.com/api/docs/models/gpt-5.4-mini). O orçamento e o limite diário continuam ativos. Essa escolha não altera as configurações salvas. Em produção, configure um modelo disponível para a chave, preencha as tarifas e ative o worker.

No histórico de IA, o solicitante pode reabrir uma prévia concluída em **Abrir prévia no formulário** enquanto o assunto ainda estiver disponível. Essa ação não consome créditos.

Revise título, subtítulo, slug, resumo, corpo, título SEO, meta descrição, palavras-chave e descrição sugerida para a capa. A sugestão é textual. Selecione a imagem separadamente na biblioteca. O corpo tem de 800 a 1.500 palavras. O servidor aceita blocos de parágrafo, H2, H3 e itens de lista, escapa o texto e sanitiza o HTML. O título do artigo continua sendo o único H1.

**Gerar novamente com IA** pede confirmação. Alterações nos campos de destino durante a espera impedem a substituição. A tarefa fica no histórico de uso. Somente **Salvar** cria o rascunho e o fluxo de aprovação e publicação continua igual.

Para implantar, pare o worker antigo antes de habilitar o novo formulário, aplique `python manage.py migrate` e `python manage.py collectstatic --noinput`, reinicie o serviço web e use a mesma versão do código no worker `combinado-blog-ia`. A migração 0005 acrescenta o subtítulo opcional e o tipo de tarefa de prévia. A geração depende da configuração de IA descrita a seguir.

## OpenAI e custos

Na edição de um artigo salvo, use **Gerar conteúdo da categoria**. A fila usa o título e a categoria do artigo para orientar o texto. A proposta fica no **Histórico de utilização da IA** para revisão antes de ser aplicada.

O worker usa a [Responses API com saída estruturada](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses) e a [API de imagens](https://developers.openai.com/api/reference/resources/images/methods/generate). A geração usa a fila PostgreSQL e roda fora do Gunicorn. Nenhuma resposta publica conteúdo.

- Defina `OPENAI_API_KEY` no ambiente do servidor ou no `.env` já carregado pelo Django. Mantenha a credencial privada.
- `OPENAI_IMAGE_MODEL` reaproveita a configuração de geração de imagens existente. O modelo precisa aceitar uma imagem horizontal de 1536 × 1024 e retorno em Base64.
- Em **Configurações**, indique o modelo de texto, as tarifas por milhão de tokens e o custo de referência de cada imagem, em USD. Configure o limite diário, o orçamento mensal e a quantidade de sugestões. A IA e as imagens começam desativadas.
- O worker reserva custo antes da chamada e registra o consumo quando a API informa tokens. O custo é uma estimativa interna. Configure as tarifas do projeto e confira a fatura do provedor. Uma tarefa pode ficar em espera por limite, orçamento ou tarifa ausente.
- Erros ficam no histórico e aparecem na edição do artigo associado. **Tentar novamente** cria uma tarefa separada e preserva a anterior e o texto do artigo. Uma tarefa interrompida marca erro após a expiração e exige nova tentativa manual.
- `PLATFORM_PUBLIC_URL` continua a definir a origem HTTPS para as URLs canônicas e o sitemap.

## Fluxo manual e origem

Crie sugestões e artigos diretamente no Admin com a IA desativada. Para começar por um modelo local da categoria, salve o artigo com o conteúdo vazio e use **Gerar rascunho sem IA**. Deixar o slug em branco na criação gera um endereço único a partir do título. Você pode editar o slug, a categoria, os metadados e a chamada para ação antes ou depois da publicação, seguindo as regras editoriais. O histórico de falhas da OpenAI fornece uma nova tentativa sem alterar o rascunho. O editor permanece disponível durante a falha. As imagens inseridas no corpo só são servidas publicamente quando fazem parte de um artigo publicado.

A origem é interna e somente leitura. Um artigo manual começa como **Criado manualmente**. Uma geração de texto da fila começa como **Gerado por inteligência artificial**. Uma revisão humana do texto gerado ou a aplicação de uma proposta de IA a um artigo existente marca **Produção mista**. A migração recupera origens anteriores quando há registro correspondente na fila ou no histórico administrativo. A origem não altera a aprovação nem a publicação.

O serviço `combinado-blog` depende apenas do Django e do PostgreSQL. Ele não faz chamadas à OpenAI. O worker separado `combinado-blog-ia` pode permanecer desligado durante todo o fluxo editorial.

## Comandos e systemd no Ubuntu

O publicador verifica o calendário a cada minuto. Usa `America/Sao_Paulo` e publica a partir das 19h por padrão. Se houver indisponibilidade, pode recuperar um artigo vencido após o horário do dia corrente. Bloqueios no PostgreSQL e um registro único por data limitam a uma publicação automática por dia. Publicações manuais explícitas são registradas à parte.

Use a mesma conta, configuração Django e banco do Gunicorn. Conceda acesso ao volume `private-blog-media/` e mantenha-o fora do diretório servido diretamente pelo Nginx. Em implantações com mais de um host, compartilhe o volume entre web e worker. Revise os caminhos das unidades antes de instalá-las.

~~~sh
python manage.py publicar_artigos
python manage.py processar_ia_blog
python manage.py test blog usuarios.test_seo

mkdir -p ~/.config/systemd/user
install -m 644 scripts/systemd/combinado-blog.{service,timer} ~/.config/systemd/user/
install -m 644 scripts/systemd/combinado-blog-ia.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now combinado-blog.timer
systemctl --user enable --now combinado-blog-ia.timer
systemctl --user list-timers 'combinado-blog*'
journalctl --user -u combinado-blog.service -u combinado-blog-ia.service
~~~

Cada verificação automática registra resultado no journal. As publicações efetivas, as ações editoriais e os bloqueios ficam no **Histórico de publicações**.

## Analytics

O blog reutiliza a tag institucional e emite `blog_article_view`, `blog_cta_click`, `blog_share_whatsapp`, `blog_category_view` e `blog_signup_click`. Os eventos enviam apenas o identificador público do artigo ou da categoria. O JavaScript do blog respeita Do Not Track e Global Privacy Control. A prévia administrativa fica fora do rastreamento. O painel usa contadores agregados locais. Cliques em cadastro medem interesse, e a conclusão do cadastro permanece nas métricas do fluxo existente.

## Implantação, testes e rollback

1. Faça backup do banco e do armazenamento privado. Instale o código pelo fluxo de publicação do projeto.
2. Rode `python manage.py migrate --plan`, `python manage.py migrate` e `python manage.py collectstatic --noinput`. As migrações são `blog.0001_initial`, `blog.0002_editorial_initial` `blog.0003_first_draft` e `blog.0004_article_content_format_article_origin_and_more`.
3. Reinicie o Gunicorn e valide o Admin, as páginas públicas, o RSS, o sitemap e os subdomínios. Ative os timers e configure as tarifas antes de ligar a IA.
4. Para rollback, desative os timers com `systemctl --user disable --now combinado-blog.timer combinado-blog-ia.timer`, volte o código e reinicie o Gunicorn. Preserve as tabelas e as imagens para recuperar os artigos. Se precisar voltar a uma revisão anterior ao editor visual, mantenha um backup do HTML. Essa revisão exibe apenas conteúdo em texto simples. Reverter as migrações de esquema remove dados do blog e exige backup e autorização.

Os testes cobrem dados iniciais, slug, permissões, isolamento, aprovação, capa, agendamento, limite diário, concorrência PostgreSQL, chave inválida, quota insuficiente e conexão indisponível simuladas, repetição manual, publicação durante indisponibilidade da IA, sitemap, RSS, rotas, redirecionamentos, XSS e CSRF.
