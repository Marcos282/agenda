const graficosPainel = (() => {
    const observer = new ResizeObserver(entries => {
        for (const {target} of entries) {
            echarts.getInstanceByDom(target)?.resize();
        }
    });
    function renderizar(elemento, opcoes) {
        const anterior = echarts.getInstanceByDom(elemento);
        if (!opcoes) {
            anterior?.dispose();
            observer.unobserve(elemento);
            elemento.textContent = 'Sem dados para este gráfico.';
            return;
        }
        if (!anterior) elemento.replaceChildren();
        const grafico = anterior || echarts.init(elemento, null, {locale: 'PT-br'});
        grafico.setOption({animationDuration: 350, aria: {enabled: true}, ...opcoes}, true);
        observer.observe(elemento);
    }
    const dados = document.getElementById('indicadores-opcoes');
    if (dados) {
        const opcoes = JSON.parse(dados.textContent);
        document.querySelectorAll('[data-grafico]').forEach(el => renderizar(el, opcoes[el.dataset.grafico]));
    }
    return {renderizar};
})();
