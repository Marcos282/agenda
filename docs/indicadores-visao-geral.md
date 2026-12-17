# Indicadores do Tá Combinado

## Visão geral

O administrador acessa `/painel/indicadores/visao-geral/`. O endereço anterior, `/painel/indicadores/`, redireciona para essa página. O navegador consulta `GET /painel/indicadores/visao-geral/dados/` quando um filtro muda. O retorno inclui os resumos atual e anterior, as quatro datas, a evolução, os dez serviços mais procurados e as contagens por dia da semana e hora. Nenhum nome ou telefone de cliente é enviado.

A página e a consulta usam `admin_tenant_required` e `never_cache`. O middleware resolve o estabelecimento pelo host e ativa seu fuso. Os campos de seleção consultam apenas registros do estabelecimento, inclusive inativos para consultas históricas. Parâmetros de tenant não participam da seleção. Um filtro inválido retorna HTTP 400.

## Filtros e comparação

- `periodo` aceita `hoje`, `ontem`, `7`, `30` (padrão), `mes`, `anterior`, `ano` ou `personalizado`. As janelas de 7 e 30 dias incluem hoje. Mês e ano atuais vão até hoje. O mês anterior abrange o mês civil completo.
- `inicio` e `fim` usam AAAA-MM-DD e são inclusivos no período personalizado. A consulta considera o início do atendimento desde a meia-noite local até a meia-noite seguinte ao último dia, exclusiva.
- `profissional` e `servico` recebem IDs opcionais e cumulativos. O botão de limpeza restaura os últimos 30 dias.
- A comparação usa os dias imediatamente anteriores, em igual quantidade. A variação é a diferença dividida pelo valor anterior. Sem valor anterior positivo ou com um dos valores indisponíveis, não se calcula a variação. A queda dos cancelamentos é favorável.

## Interpretação

O total inclui todos os registros. Um realizado tem status CONFIRMADO e conclusão explícita em `conclusao_confirmada_em`. A passagem do horário e avaliações automáticas de reputação não comprovam comparecimento. A rosca separa esses realizados dos demais confirmados, cancelados e ausentes. Não há status pendente no modelo atual.

O faturamento estimado soma `Agendamento.valor` dos realizados. O preço atual do catálogo não altera o resultado. Os pagamentos do projeto se referem ao acesso à plataforma. Não há conciliação financeira dos serviços. Sem realizados, a soma é zero e o ticket médio exibe “Dados indisponíveis”.

A identificação de clientes segue o agrupamento do painel pelo WhatsApp atual do contato ou da conta. Na ausência de telefone, a chave inclui o tipo de registro e o ID. Um telefone compartilhado pode reunir pessoas diferentes. Alterações cadastrais podem mudar o agrupamento histórico. Cada pessoa atendida nos filtros conta uma vez. Havendo conclusão anterior ao período em qualquer serviço ou profissional da loja, conta como recorrente. Caso contrário, conta como nova.

A ocupação divide o tempo de interseção das reservas confirmadas com os intervalos ativos pelo tempo total desses intervalos por profissional. Horários sem abertura, pausas entre intervalos e janelas desativadas ficam de fora. Cancelamentos e faltas não entram. Com serviço selecionado, a capacidade inclui profissionais com vínculo cadastrado para esse serviço, inclusive vínculos hoje inativos. A agenda não traz versões históricas desses vínculos ou da disponibilidade. Edições podem afetar o resultado passado. Sem capacidade registrada, a ocupação exibe “Dados indisponíveis”.

A evolução agrupa em horas para um dia, dias até 31 dias, semanas iniciadas na segunda-feira até 120 dias e meses acima disso. Os extremos podem ser parciais. O ranking agrupa realizados pelo ID de serviço e exibe o nome atual. O movimento semanal e o mapa de calor contam o início das reservas confirmadas, incluindo as realizadas.

## Implementação e desempenho

- `painel/indicadores.py` reúne catálogo e views. `indicadores_filtros.py` valida os parâmetros. `indicadores_resumo.py` faz as agregações com o ORM.
- `painel/templates/painel/indicadores/` contém a página base, o menu, os cards e a visão geral. Os scripts em `painel/static/painel/` usam Fetch, AbortController, ResizeObserver e Apache ECharts 6.0.0 local. A distribuição inclui LICENSE e NOTICE.
- O PostgreSQL agrega valores, clientes e séries. A ocupação percorre horários ordenados com filas por profissional. As restrições de exclusão impedem sobreposições por profissional. O volume de consultas independe da quantidade de profissionais e reservas. O teste com 2.400 reservas e disponibilidade em um dos períodos usa dez consultas para o resumo completo, excluídos autenticação e formulário.
- Os índices atuais incluem `ag_cliente_inicio_idx` e `disp_tenant_prof_data_idx`. Ambos começam pelo tenant. Como o índice de agendamento intercala cliente antes de início, em lojas maiores vale medir com EXPLAIN ANALYZE se um índice adicional em (tenant_id, inicio) reduz leituras. Não houve alteração de esquema ou migration nesta etapa.

## Verificação

Com PostgreSQL de teste e Chrome local, execute a partir da raiz do projeto.

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test painel.test_indicadores painel.test_visao_geral painel.test_visao_geral_browser painel.test_agenda_ajax painel.test_agenda_lote painel.test_manual_integration painel.test_agenda_reputacao
```
