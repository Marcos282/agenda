document.addEventListener('DOMContentLoaded', () => {
  function isSafeLink(value) {
    if (!value || /[\s\\\u0000-\u001f\u007f]/.test(value) || value.startsWith('//')) return false;
    if (value.startsWith('/') || value.startsWith('#')) return true;
    try {
      const url = new URL(value);
      return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password;
    } catch {
      return false;
    }
  }

  for (const widget of document.querySelectorAll('[data-blog-editor]')) {
    const textarea = widget.querySelector('textarea');
    const canvas = widget.querySelector('[data-editor-canvas]');
    const controls = widget.querySelector('[data-editor-controls]');
    const library = widget.querySelector('[data-editor-library]');
    canvas.innerHTML = textarea.value;
    controls.hidden = false;
    textarea.hidden = true;
    let remembered = null;
    let selectedImage = null;

    function update() {
      const copy = canvas.cloneNode(true);
      copy.querySelectorAll('[data-selected]').forEach(image => image.removeAttribute('data-selected'));
      textarea.value = copy.innerHTML;
    }

    function remember() {
      const selection = window.getSelection();
      if (selection.rangeCount && canvas.contains(selection.getRangeAt(0).commonAncestorContainer)) {
        remembered = selection.getRangeAt(0).cloneRange();
      }
    }

    function restore() {
      canvas.focus();
      const selection = window.getSelection();
      const range = remembered || document.createRange();
      if (!remembered || !canvas.contains(range.commonAncestorContainer)) {
        range.selectNodeContents(canvas);
        range.collapse(false);
      }
      selection.removeAllRanges();
      selection.addRange(range);
      return range;
    }

    canvas.addEventListener('input', event => {
      if (!event.isTrusted) remembered = selectedImage = null;
      update();
    });
    canvas.addEventListener('blur', remember);
    canvas.addEventListener('paste', event => {
      event.preventDefault();
      document.execCommand('insertText', false, event.clipboardData.getData('text/plain'));
      update();
    });
    canvas.addEventListener('drop', event => event.preventDefault());
    widget.closest('form').addEventListener('submit', update);
    document.addEventListener('selectionchange', remember);

    canvas.addEventListener('click', event => {
      selectedImage?.removeAttribute('data-selected');
      selectedImage = event.target.closest('img[data-image-id]');
      selectedImage?.setAttribute('data-selected', '');
    });

    controls.addEventListener('click', event => {
      const button = event.target.closest('button');
      if (!button) return;
      if (button.matches('[data-editor-image]')) {
        const choice = library.selectedOptions[0];
        if (!choice.value) return;
        const alt = window.prompt('Descreva a imagem para quem não pode vê-la.', choice.textContent.trim());
        if (!alt?.trim()) return;
        const image = document.createElement('img');
        image.dataset.imageId = choice.value;
        image.src = choice.dataset.url;
        image.alt = alt.trim();
        restore();
        document.execCommand('insertHTML', false, image.outerHTML);
      } else if (button.matches('[data-editor-alt]')) {
        if (!selectedImage || !canvas.contains(selectedImage)) {
          window.alert('Selecione uma imagem no texto antes de editar a descrição.');
          return;
        }
        const alt = window.prompt('Descrição da imagem', selectedImage.alt);
        if (alt?.trim()) selectedImage.alt = alt.trim();
      } else if (button.dataset.command) {
        let value = button.dataset.value || null;
        if (button.dataset.command === 'createLink') {
          value = window.prompt('Endereço do link', 'https://')?.trim();
          if (!value) return;
          if (!isSafeLink(value)) {
            window.alert('Informe um endereço HTTP, HTTPS ou um link interno.');
            return;
          }
        }
        restore();
        document.execCommand(button.dataset.command, false, value);
      }
      remember();
      update();
    });
  }
});
