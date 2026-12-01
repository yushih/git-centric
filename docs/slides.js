// Every slide occupies the same grid cell. Inactive slides size the frame
// while remaining invisible and unavailable to keyboard or screen readers.
for (const deck of document.querySelectorAll('.deck')) {
  const viewport = deck.querySelector('.slides');
  const slides = Array.from(viewport.children);
  const counter = document.createElement('span');
  counter.setAttribute('role', 'status');
  deck.nextElementSibling.append(counter);
  let index = 0;

  function show(page) {
    index = page;
    slides.forEach((slide, i) => { slide.inert = i !== index; });
    previous.disabled = index === 0;
    next.disabled = index === slides.length - 1;
    counter.textContent = `Slide ${index + 1} / ${slides.length}`;
  }

  function turn(direction) {
    const page = index + direction;
    if (page < 0 || page >= slides.length) return false;
    show(page);
    return true;
  }

  function addButton(direction, label, symbol) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = direction < 0 ? 'prev' : 'next';
    button.setAttribute('aria-label', label);
    button.textContent = symbol;
    button.addEventListener('click', () => turn(direction));
    deck.append(button);
    return button;
  }

  const previous = addButton(-1, 'Previous slide', '←');
  const next = addButton(1, 'Next slide', '→');
  show(0);

  // Treat a trackpad gesture and its momentum as one turn. A fresh
  // outward gesture at either end can scroll the surrounding page.
  let lastTurn = -Infinity;
  deck.addEventListener('wheel', event => {
    if (event.ctrlKey || !event.deltaY) return;
    if (event.timeStamp - lastTurn < 160 || turn(Math.sign(event.deltaY))) {
      event.preventDefault();
      lastTurn = event.timeStamp;
    }
  }, { passive: false });

  let startY;
  let consumed;
  deck.addEventListener('touchstart', event => {
    startY = event.touches.length === 1 ? event.touches[0].clientY : undefined;
    consumed = false;
  }, { passive: true });
  deck.addEventListener('touchmove', event => {
    if (startY === undefined || event.touches.length !== 1) return;
    const distance = startY - event.touches[0].clientY;
    const direction = Math.sign(distance);
    if (consumed || (direction && slides[index + direction])) {
      event.preventDefault();
      if (!consumed && Math.abs(distance) >= 36) consumed = turn(direction);
    }
  }, { passive: false });

  viewport.addEventListener('keydown', event => {
    const direction = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 }[event.key];
    if (direction && turn(direction)) event.preventDefault();
  });

  const hash = '#' + deck.closest('.detail').id;
  document.querySelector(`.choices a[href="${hash}"]`).addEventListener('click', () => show(0));
  window.addEventListener('hashchange', () => {
    if (location.hash === hash) show(0);
  });
}
