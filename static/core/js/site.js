(function () {
  const navToggle = document.querySelector('[data-nav-toggle]');
  const nav = document.querySelector('[data-site-nav]');
  const header = document.querySelector('.site-header');

  function setNavOpen(isOpen) {
    if (!navToggle || !nav) return;
    nav.classList.toggle('is-open', isOpen);
    navToggle.setAttribute('aria-expanded', String(isOpen));
    document.body.classList.toggle('no-scroll', isOpen);
    if (!isOpen) {
      nav.querySelectorAll('details[open]').forEach(function (group) {
        group.removeAttribute('open');
      });
    }
  }

  if (navToggle && nav) {
    navToggle.setAttribute('aria-expanded', 'false');
    navToggle.addEventListener('click', function () {
      setNavOpen(!nav.classList.contains('is-open'));
    });
    nav.addEventListener('click', function (event) {
      if (event.target.closest('a')) setNavOpen(false);
    });
    document.addEventListener('click', function (event) {
      if (!nav.classList.contains('is-open')) return;
      if (header && header.contains(event.target)) return;
      setNavOpen(false);
    });
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') setNavOpen(false);
    });
  }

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
      if (i === 0) dot.setAttribute('aria-current', 'true');
      dot.addEventListener('click', function () { show(i); });
      dotsWrap.appendChild(dot);
      return dot;
    });

    function show(next) {
      slides[index].classList.remove('is-active');
      dots[index].classList.remove('is-active');
      dots[index].removeAttribute('aria-current');
      index = next;
      slides[index].classList.add('is-active');
      dots[index].classList.add('is-active');
      dots[index].setAttribute('aria-current', 'true');
    }

    if (slides.length > 1) setInterval(function () { show((index + 1) % slides.length); }, 6500);
  }

  const lazyVideos = Array.from(document.querySelectorAll('video.lazy-video'));
  function loadVideo(video) {
    if (video.dataset.videoLoaded === 'true') return;
    video.querySelectorAll('source[data-src]').forEach(function (source) {
      source.src = source.dataset.src;
      source.removeAttribute('data-src');
    });
    video.dataset.videoLoaded = 'true';
    video.load();
  }

  if (lazyVideos.length) {
    if ('IntersectionObserver' in window) {
      const observer = new IntersectionObserver(function (entries, obs) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          loadVideo(entry.target);
          obs.unobserve(entry.target);
        });
      }, { rootMargin: '320px' });
      lazyVideos.forEach(function (video) { observer.observe(video); });
    } else {
      lazyVideos.forEach(loadVideo);
    }
  }

  function initChatPanel(chatPanel) {
    const form = chatPanel.querySelector('[data-chat-form]');
    const input = chatPanel.querySelector('[data-chat-input]');
    const log = chatPanel.querySelector('[data-chat-log]');
    const endpoint = chatPanel.dataset.endpoint;
    if (!form || !input || !log || !endpoint) return;
    const csrfInput = form.querySelector('[name=csrfmiddlewaretoken]');
    if (!csrfInput) return;
    const csrf = csrfInput.value;

    function addBubble(text, type) {
      const bubble = document.createElement('div');
      bubble.className = type === 'user' ? 'user-bubble' : 'bot-bubble';
      bubble.textContent = text;
      log.appendChild(bubble);
      log.scrollTop = log.scrollHeight;
      return bubble;
    }

    form.addEventListener('submit', async function (event) {
      event.preventDefault();
      const message = input.value.trim();
      if (!message) return;
      addBubble(message, 'user');
      input.value = '';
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

  document.querySelectorAll('[data-chat-panel]').forEach(initChatPanel);

  const floatingChat = document.querySelector('[data-floating-chat]');
  if (floatingChat) {
    const toggle = floatingChat.querySelector('[data-floating-chat-toggle]');
    const panel = floatingChat.querySelector('[data-floating-chat-panel]');
    const close = floatingChat.querySelector('[data-floating-chat-close]');
    const input = floatingChat.querySelector('[data-chat-input]');
    const dragHandles = Array.from(floatingChat.querySelectorAll('[data-floating-chat-drag-handle]'));
    let dragState = null;
    let suppressToggleClick = false;

    function setFloatingChatOpen(isOpen) {
      if (!toggle || !panel) return;
      panel.hidden = !isOpen;
      floatingChat.classList.toggle('is-open', isOpen);
      toggle.setAttribute('aria-expanded', String(isOpen));
      if (isOpen && input) setTimeout(function () { input.focus(); }, 50);
    }

    function updateFloatingDock() {
      const rect = floatingChat.getBoundingClientRect();
      const centerX = rect.left + rect.width / 2;
      const centerY = rect.top + rect.height / 2;
      floatingChat.classList.toggle('dock-left', centerX < window.innerWidth / 2);
      floatingChat.classList.toggle('dock-below', centerY < window.innerHeight / 2);
    }

    function setFloatingPosition(left, top) {
      const rect = floatingChat.getBoundingClientRect();
      const margin = 10;
      const width = rect.width || 80;
      const height = rect.height || 56;
      const maxLeft = Math.max(margin, window.innerWidth - width - margin);
      const maxTop = Math.max(margin, window.innerHeight - height - margin);
      const nextLeft = Math.min(Math.max(left, margin), maxLeft);
      const nextTop = Math.min(Math.max(top, margin), maxTop);
      floatingChat.style.left = nextLeft + 'px';
      floatingChat.style.top = nextTop + 'px';
      floatingChat.style.right = 'auto';
      floatingChat.style.bottom = 'auto';
      updateFloatingDock();
      try {
        window.localStorage.setItem('floatingHelpdeskPosition', JSON.stringify({ left: nextLeft, top: nextTop }));
      } catch (error) {
        return;
      }
    }

    function endFloatingDrag() {
      if (!dragState) return;
      if (dragState.moved) suppressToggleClick = true;
      dragState = null;
      floatingChat.classList.remove('is-dragging');
      document.removeEventListener('pointermove', moveFloatingDrag);
      document.removeEventListener('pointerup', endFloatingDrag);
      window.setTimeout(function () { suppressToggleClick = false; }, 120);
    }

    function moveFloatingDrag(event) {
      if (!dragState) return;
      const dx = event.clientX - dragState.startX;
      const dy = event.clientY - dragState.startY;
      if (Math.abs(dx) + Math.abs(dy) > 4) {
        dragState.moved = true;
        event.preventDefault();
        setFloatingPosition(dragState.left + dx, dragState.top + dy);
      }
    }

    function startFloatingDrag(event) {
      if (event.button !== undefined && event.button !== 0) return;
      if (event.target.closest('[data-floating-chat-close], input, textarea, select, a')) return;
      const rect = floatingChat.getBoundingClientRect();
      dragState = {
        startX: event.clientX,
        startY: event.clientY,
        left: rect.left,
        top: rect.top,
        moved: false
      };
      floatingChat.classList.add('is-dragging');
      document.addEventListener('pointermove', moveFloatingDrag);
      document.addEventListener('pointerup', endFloatingDrag);
    }

    if (toggle && panel) {
      try {
        const savedPosition = JSON.parse(window.localStorage.getItem('floatingHelpdeskPosition') || 'null');
        if (savedPosition && Number.isFinite(savedPosition.left) && Number.isFinite(savedPosition.top)) {
          setFloatingPosition(savedPosition.left, savedPosition.top);
        } else {
          updateFloatingDock();
        }
      } catch (error) {
        updateFloatingDock();
      }
      setFloatingChatOpen(false);
      toggle.addEventListener('click', function (event) {
        if (suppressToggleClick) {
          event.preventDefault();
          suppressToggleClick = false;
          return;
        }
        setFloatingChatOpen(panel.hidden);
      });
      dragHandles.forEach(function (handle) {
        handle.addEventListener('pointerdown', startFloatingDrag);
      });
      if (close) {
        close.addEventListener('click', function () {
          setFloatingChatOpen(false);
          toggle.focus();
        });
      }
      document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && !panel.hidden) {
          setFloatingChatOpen(false);
          toggle.focus();
        }
      });
      window.addEventListener('resize', function () {
        const rect = floatingChat.getBoundingClientRect();
        setFloatingPosition(rect.left, rect.top);
      });
    }
  }

  const connectivityBanner = document.querySelector('[data-connectivity-banner]');
  const connectivityTitle = document.querySelector('[data-connectivity-title]');
  const connectivityDetail = document.querySelector('[data-connectivity-detail]');
  const connectivitySync = document.querySelector('[data-connectivity-sync]');
  const serviceWorkerUrl = document.body.dataset.serviceWorkerUrl || '/service-worker.js';
  const platformHealthUrl = document.body.dataset.platformHealthUrl || '/healthz/';
  let platformWasReachable = true;

  function setPlatformMode(mode, detail) {
    document.body.classList.remove('platform-online', 'platform-lan-only', 'platform-offline');
    document.body.classList.add('platform-' + mode);
    if (!connectivityBanner || !connectivityTitle || !connectivityDetail) return;
    connectivityBanner.classList.toggle('is-visible', mode !== 'online');
    if (mode === 'online') {
      connectivityTitle.textContent = 'Platform ready';
      connectivityDetail.textContent = detail || 'LAN or online server is reachable.';
    } else if (mode === 'lan-only') {
      connectivityTitle.textContent = 'LAN mode active';
      connectivityDetail.textContent = detail || 'Internet may be unavailable, but the local Tebi LLG server is reachable.';
    } else {
      connectivityTitle.textContent = 'Offline mode active';
      connectivityDetail.textContent = detail || 'The local server is not reachable. Cached pages remain available.';
    }
  }

  async function flushOfflineQueue() {
    if (!navigator.serviceWorker || !navigator.serviceWorker.controller) return;
    navigator.serviceWorker.controller.postMessage({ type: 'FLUSH_SYNC_QUEUE' });
  }

  async function checkPlatformConnectivity() {
    const internetLikelyAvailable = navigator.onLine;
    let platformReachable = false;
    try {
      const response = await fetch(platformHealthUrl, {
        cache: 'no-store',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      platformReachable = response.ok;
    } catch (error) {
      platformReachable = false;
    }

    if (platformReachable) {
      setPlatformMode(internetLikelyAvailable ? 'online' : 'lan-only');
      if (!platformWasReachable) flushOfflineQueue();
      platformWasReachable = true;
    } else {
      setPlatformMode('offline');
      platformWasReachable = false;
    }
    if (connectivitySync) {
      connectivitySync.hidden = !platformReachable;
    }
  }

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register(serviceWorkerUrl).then(function () {
        checkPlatformConnectivity();
      }).catch(function () {
        checkPlatformConnectivity();
      });
    });
    navigator.serviceWorker.addEventListener('message', function (event) {
      if (!event.data || event.data.type !== 'SYNC_QUEUE_FLUSHED' || !connectivityDetail) return;
      const result = event.data.result || {};
      if (result.synced) {
        connectivityDetail.textContent = 'Synced ' + result.synced + ' queued request(s).';
        if (connectivityBanner) connectivityBanner.classList.add('is-visible');
        window.setTimeout(function () {
          if (document.body.classList.contains('platform-online') && connectivityBanner) {
            connectivityBanner.classList.remove('is-visible');
          }
        }, 4200);
      }
    });
  } else {
    checkPlatformConnectivity();
  }

  if (connectivitySync) {
    connectivitySync.addEventListener('click', flushOfflineQueue);
  }
  window.addEventListener('online', checkPlatformConnectivity);
  window.addEventListener('offline', checkPlatformConnectivity);
  window.setInterval(checkPlatformConnectivity, 30000);
})();
