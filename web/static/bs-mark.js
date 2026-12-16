// The link remains a native home link, including on touch screens.
(() => {
  for (const link of document.querySelectorAll('.bs-mark')) {
    const canvas = link.querySelector('canvas');
    if (!canvas) continue;
    const img = document.createElement('img');
    img.src = '/static/blackstar-mark.svg';
    img.alt = '';
    img.width = 46;
    img.height = 46;
    img.draggable = false;
    canvas.replaceWith(img);
  }
})();
