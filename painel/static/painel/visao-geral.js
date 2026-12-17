(() => {
    const form = document.querySelector('#filtros-indicadores');
    const painel = document.querySelector('#visao-geral');
    const aviso = document.querySelector('#aviso-indicadores');
    const repetir = document.querySelector('#repetir');
    const numero = new Intl.NumberFormat('pt-BR', {maximumFractionDigits: 2});
    const moeda = new Intl.NumberFormat('pt-BR', {style: 'currency', currency: 'BRL'});
    const dias = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'];
    const cores = ['#245dab', '#138362', '#c4484e', '#cd851a'];
    let requisicao;

    function formatar(chave, valor) {
        if (valor === null) return 'Dados indisponíveis';
        if (['faturamento', 'ticket'].includes(chave)) return moeda.format(valor);
        return numero.format(valor) + (chave === 'ocupacao' ? '%' : '');
    }

    function cards({atual, anterior}) {
        painel.querySelectorAll('[data-metrica]').forEach(card => {
            const chave = card.dataset.metrica;
            const valor = atual[chave], base = anterior[chave];
            card.querySelector('strong').textContent = formatar(chave, valor);
            card.querySelector('small').textContent = 'Anterior · ' + formatar(chave, base);
            const delta = card.querySelector('b');
            delete delta.dataset.bom;
            if (valor === null || base === null || Number(base) === 0) {
                delta.textContent = 'Sem base para variação';
                return;
            }
            const percentual = 100 * (valor - base) / base;
            if (percentual) delta.dataset.bom = chave === 'cancelados' ? percentual < 0 : percentual > 0;
            const seta = percentual > 0 ? '↑ ' : percentual < 0 ? '↓ ' : '';
            delta.textContent = seta + numero.format(Math.abs(percentual)) + '%';
        });
    }

    function graficos({atual, evolucao, servicos, movimento}) {
        const grid = {left: 8, right: 14, top: 18, bottom: 12, containLabel: true};
        const eixo = {type: 'value', minInterval: 1};
        const tooltip = {trigger: 'axis', confine: true, renderMode: 'richText'};
        function mostrar(id, opcoes) {
            graficosPainel.renderizar(painel.querySelector('[data-grafico="' + id + '"]'),
                opcoes && {color: cores, ...opcoes});
        }
        mostrar('evolucao', atual.total && {
            tooltip, legend: {type: 'scroll'}, grid: {...grid, top: 52},
            xAxis: {type: 'category', data: evolucao.map(p => p[0])}, yAxis: eixo,
            series: ['Total', 'Realizados', 'Cancelamentos'].map((name, i) => ({
                name, type: 'line', data: evolucao.map(p => p[i + 1]), showSymbol: evolucao.length < 16,
            })),
        });
        mostrar('servicos', servicos.length && {
            tooltip, grid: {...grid, right: 45}, xAxis: eixo,
            yAxis: {type: 'category', inverse: true, data: servicos.map(s => s.nome),
                axisLabel: {width: 95, overflow: 'truncate', interval: 0}},
            series: [{type: 'bar', name: 'Realizados', data: servicos.map(s => s.total),
                barMaxWidth: 22, label: {show: true, position: 'right'}}],
        });

        const {total, realizados, cancelados, faltas} = atual;
        const status = [
            {name: 'Confirmados', value: total - realizados - cancelados - faltas},
            {name: 'Realizados', value: realizados},
            {name: 'Cancelados', value: cancelados},
            {name: 'Não compareceu', value: faltas},
        ];
        mostrar('situacao', total && {
            tooltip: {...tooltip, trigger: 'item', formatter: p => p.name + ' · ' + numero.format(p.value)
                + ' (' + numero.format(p.percent) + '%)'},
            legend: {bottom: 0, orient: 'vertical', left: 'center', selectedMode: false,
                formatter: nome => {
                    const {value} = status.find(s => s.name === nome);
                    return nome + '   ' + numero.format(value) + ' · ' + numero.format(value * 100 / total) + '%';
                }},
            series: [{type: 'pie', radius: ['42%', '70%'], center: ['50%', '36%'],
                label: {show: false}, data: status}],
        });

        const semana = dias.map(() => 0);
        const horas = Array.from({length: 24}, (_, i) => String(i).padStart(2, '0') + 'h');
        const mapa = horas.flatMap((_, h) => dias.map((_, d) => [d, h, 0]));
        for (const {dia, hora, total} of movimento) {
            semana[dia - 1] += total;
            mapa[hora * 7 + dia - 1][2] = total;
        }
        const categorias = {type: 'category', data: dias, axisLabel: {interval: 0, fontSize: 10}};
        mostrar('semana', movimento.length && {
            tooltip, grid, xAxis: categorias, yAxis: eixo,
            series: [{type: 'bar', name: 'Agendamentos', data: semana, barMaxWidth: 38}],
        });
        mostrar('horarios', movimento.length && {
            tooltip: {...tooltip, trigger: 'item', formatter: ({data: [d, h, n]}) =>
                dias[d] + ' · ' + horas[h] + ' · Agendamentos: ' + numero.format(n)},
            grid: {...grid, bottom: 52}, xAxis: {...categorias, position: 'top'},
            yAxis: {type: 'category', inverse: true, data: horas, axisLabel: {interval: 0, fontSize: 10}},
            visualMap: {min: 0, max: Math.max(...movimento.map(m => m.total)), orient: 'horizontal',
                left: 'center', bottom: 0, itemHeight: 110, inRange: {color: ['#edf4ff', '#74abe5', '#16498c']}},
            series: [{type: 'heatmap', data: mapa, itemStyle: {borderColor: '#fff', borderWidth: 1}}],
        });
    }

    async function atualizar() {
        requisicao?.abort();
        requisicao = new AbortController();
        const {signal} = requisicao;
        const personalizado = form.elements.periodo.value === 'personalizado';
        form.querySelectorAll('[data-personalizado]').forEach(label => {
            label.hidden = !personalizado;
            const input = label.querySelector('input');
            input.disabled = !personalizado;
            input.required = personalizado;
        });
        repetir.hidden = painel.hidden = true;
        if (!form.checkValidity()) {
            aviso.textContent = 'Selecione as datas de início e fim.';
            return;
        }
        aviso.textContent = 'Carregando indicadores…';
        try {
            const resposta = await fetch(form.action + '?' + new URLSearchParams(new FormData(form)), {signal});
            if (resposta.redirected) throw new Error('sessao');
            const dados = await resposta.json();
            if (signal.aborted) return;
            if (resposta.status === 400) {
                aviso.textContent = dados.erro;
                return;
            }
            if (!resposta.ok) throw new Error();
            const [de, ate, inicio, fim] = dados.datas;
            aviso.textContent = (dados.atual.total ? '' : 'Nenhum agendamento encontrado. ')
                + inicio + ' a ' + fim + ' · Comparação com ' + de + ' a ' + ate;
            painel.hidden = false;
            cards(dados);
            graficos(dados);
        } catch (erro) {
            if (signal.aborted) return;
            painel.hidden = true;
            aviso.textContent = erro.message === 'sessao' ? 'Entre novamente para consultar os indicadores.'
                : 'Não foi possível carregar os indicadores.';
            repetir.hidden = false;
        }
    }
    form.addEventListener('change', atualizar);
    form.addEventListener('submit', e => { e.preventDefault(); atualizar(); });
    form.addEventListener('reset', () => setTimeout(atualizar, 0));
    atualizar();
})();
