{% load static %}
const CACHE_VERSION = 'tebi-llg-offline-v20260719a';
const APP_SHELL_CACHE = CACHE_VERSION + '-shell';
const RUNTIME_CACHE = CACHE_VERSION + '-runtime';
const QUEUE_DB = 'tebi-llg-offline-sync';
const QUEUE_STORE = 'requests';
const OFFLINE_URL = "{% url 'core:offline' %}";
const HEALTH_URL = "{% url 'core:healthz' %}";
const APP_SHELL = [
  OFFLINE_URL,
  "{% url 'core:home' %}",
  "{% static 'core/css/site.css' %}",
  "{% static 'core/js/site.js' %}?v=20260719offline",
  "{% static 'core/img/logo.jpeg' %}",
  "{% static 'core/site.webmanifest' %}"
];
const QUEUEABLE_POST_PATHS = [
  '/members/api/mobile/census/records/'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(APP_SHELL_CACHE)
      .then(function (cache) { return cache.addAll(APP_SHELL); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (keys) {
        return Promise.all(keys.filter(function (key) {
          return key.indexOf('tebi-llg-offline-v') === 0 && key.indexOf(CACHE_VERSION) !== 0;
        }).map(function (key) { return caches.delete(key); }));
      })
      .then(function () { return self.clients.claim(); })
      .then(flushQueuedRequests)
  );
});

self.addEventListener('fetch', function (event) {
  const request = event.request;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.method === 'POST' && QUEUEABLE_POST_PATHS.indexOf(url.pathname) !== -1) {
    event.respondWith(networkOrQueue(request));
    return;
  }

  if (request.method !== 'GET') return;

  if (request.mode === 'navigate') {
    event.respondWith(networkFirstPage(request));
    return;
  }

  if (url.pathname.indexOf('/static/') === 0 || url.pathname === '/core/site.webmanifest') {
    event.respondWith(cacheFirst(request));
    return;
  }

  if (url.pathname === HEALTH_URL) {
    event.respondWith(fetch(request));
  }
});

self.addEventListener('sync', function (event) {
  if (event.tag === 'tebi-llg-sync-queue') {
    event.waitUntil(flushQueuedRequests());
  }
});

self.addEventListener('message', function (event) {
  if (!event.data || event.data.type !== 'FLUSH_SYNC_QUEUE') return;
  event.waitUntil(flushQueuedRequests().then(function (result) {
    if (event.source) event.source.postMessage({ type: 'SYNC_QUEUE_FLUSHED', result: result });
  }));
});

function networkFirstPage(request) {
  return fetch(request)
    .then(function (response) {
      return response;
    })
    .catch(function () {
      return caches.match(request).then(function (cached) {
        return cached || caches.match(OFFLINE_URL);
      });
    });
}

function cacheFirst(request) {
  return caches.match(request).then(function (cached) {
    if (cached) return cached;
    return fetch(request).then(function (response) {
      const copy = response.clone();
      caches.open(RUNTIME_CACHE).then(function (cache) { cache.put(request, copy); });
      return response;
    });
  });
}

function networkOrQueue(request) {
  return fetch(request.clone()).catch(function () {
    return queueRequest(request).then(function () {
      if (self.registration.sync) {
        self.registration.sync.register('tebi-llg-sync-queue');
      }
      return new Response(JSON.stringify({
        queued: true,
        offline: true,
        detail: 'Request stored locally and will sync when the platform is reachable.'
      }), {
        status: 202,
        headers: { 'Content-Type': 'application/json' }
      });
    });
  });
}

function openQueueDb() {
  return new Promise(function (resolve, reject) {
    const request = indexedDB.open(QUEUE_DB, 1);
    request.onupgradeneeded = function () {
      request.result.createObjectStore(QUEUE_STORE, { keyPath: 'id', autoIncrement: true });
    };
    request.onsuccess = function () { resolve(request.result); };
    request.onerror = function () { reject(request.error); };
  });
}

function queueRequest(request) {
  return request.clone().text().then(function (body) {
    const headers = {};
    request.headers.forEach(function (value, key) { headers[key] = value; });
    return openQueueDb().then(function (db) {
      return new Promise(function (resolve, reject) {
        const tx = db.transaction(QUEUE_STORE, 'readwrite');
        tx.objectStore(QUEUE_STORE).add({
          url: request.url,
          method: request.method,
          headers: headers,
          body: body,
          createdAt: new Date().toISOString()
        });
        tx.oncomplete = resolve;
        tx.onerror = function () { reject(tx.error); };
      });
    });
  });
}

function readQueuedRequests() {
  return openQueueDb().then(function (db) {
    return new Promise(function (resolve, reject) {
      const tx = db.transaction(QUEUE_STORE, 'readonly');
      const request = tx.objectStore(QUEUE_STORE).getAll();
      request.onsuccess = function () { resolve(request.result || []); };
      request.onerror = function () { reject(request.error); };
    });
  });
}

function deleteQueuedRequest(id) {
  return openQueueDb().then(function (db) {
    return new Promise(function (resolve, reject) {
      const tx = db.transaction(QUEUE_STORE, 'readwrite');
      tx.objectStore(QUEUE_STORE).delete(id);
      tx.oncomplete = resolve;
      tx.onerror = function () { reject(tx.error); };
    });
  });
}

function flushQueuedRequests() {
  return readQueuedRequests().then(function (items) {
    let synced = 0;
    return items.reduce(function (chain, item) {
      return chain.then(function () {
        return fetch(item.url, {
          method: item.method,
          headers: item.headers,
          body: item.body,
          credentials: 'same-origin'
        }).then(function (response) {
          if (!response.ok) throw new Error('Sync failed with status ' + response.status);
          synced += 1;
          return deleteQueuedRequest(item.id);
        }).catch(function () {
          return null;
        });
      });
    }, Promise.resolve()).then(function () {
      return { total: items.length, synced: synced, remaining: items.length - synced };
    });
  });
}
