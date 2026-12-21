(() => {
  const dialog = document.getElementById('presentation');
  const video = dialog.querySelector('.presentation-video');

  document.querySelector('.presentation-open').addEventListener('click', () => {
    dialog.showModal();
    const player = document.createElement('iframe');
    player.title = 'Apresentação do Tá Combinado';
    player.referrerPolicy = 'strict-origin-when-cross-origin';
    player.allow = 'autoplay; encrypted-media; picture-in-picture';
    player.allowFullscreen = true;
    player.src = 'https://www.youtube.com/embed/AZTKbiY552c?autoplay=1';
    video.replaceChildren(player);
  });

  dialog.querySelector('.presentation-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const bounds = dialog.getBoundingClientRect();
    if (event.clientX < bounds.left || event.clientX > bounds.right ||
        event.clientY < bounds.top || event.clientY > bounds.bottom) {
      dialog.close();
    }
  });
  dialog.addEventListener('close', () => {
    if (!dialog.open) video.replaceChildren();
  });
})();
