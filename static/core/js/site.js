(function () {
  const navToggle = document.querySelector('[data-nav-toggle]');
  const nav = document.querySelector('[data-site-nav]');
  if (navToggle && nav) navToggle.addEventListener('click', function () { nav.classList.toggle('is-open'); });

  const slider = document.querySelector('[data-hero-slider]');
  if (slider) {
    const slides = Array.from(slider.querySelectorAll('.hero-slide'));
    const dotsWrap = slider.querySelector('[data-hero-dots]');
    let index = 0;
    const dots = slides.map(function (_, i) {
      const dot = document.createElement('button');
      dot.className = 'hero-dot' + (i === 0 ? ' is-active' : '');
      dot.type = 'button';
      dot.setAttribute('aria-label', 'Show slide ' + (i + 1));
      dot.addEventListener('click', function () { show(i); });
      dotsWrap.appendChild(dot);
      return dot;
    });
    function show(next) {
      slides[index].classList.remove('is-active'); dots[index].classList.remove('is-active');
      index = next; slides[index].classList.add('is-active'); dots[index].classList.add('is-active');
    }
    if (slides.length > 1) setInterval(function () { show((index + 1) % slides.length); }, 6500);
  }

  const chatPanel = document.querySelector('[data-chat-panel]');
  if (chatPanel) {
    const form = chatPanel.querySelector('[data-chat-form]');
    const input = chatPanel.querySelector('[data-chat-input]');
    const log = chatPanel.querySelector('[data-chat-log]');
    const endpoint = chatPanel.dataset.endpoint;
    const csrf = form.querySelector('[name=csrfmiddlewaretoken]').value;
    function addBubble(text, type) {
      const bubble = document.createElement('div');
      bubble.className = type === 'user' ? 'user-bubble' : 'bot-bubble';
      bubble.textContent = text; log.appendChild(bubble); log.scrollTop = log.scrollHeight; return bubble;
    }
    form.addEventListener('submit', async function (event) {
      event.preventDefault();
      const message = input.value.trim();
      if (!message) return;
      addBubble(message, 'user'); input.value = '';
      const pending = addBubble('Thinking...', 'bot');
      try {
        const response = await fetch(endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf }, body: JSON.stringify({ message: message }) });
        const data = await response.json();
        pending.textContent = data.reply || data.error || 'Sorry, I could not answer that right now.';
      } catch (error) {
        pending.textContent = 'The helpdesk is temporarily unavailable. Please try again or contact the council team.';
      }
    });
  }
})();

