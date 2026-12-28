self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open("taskmate-v2").then((cache) =>
            cache.addAll([
                "/static/css/auth.css",
                "/static/css/style.css",
                "/static/css/tasks.css",
                "/static/css/calendar.css",
                "/static/css/translate.css",
                "/static/css/task_chat.css",
                "/static/js/auth.js",
                "/static/js/app.js",
                "/static/js/tasks.js",
                "/static/js/calendar.js",
                "/static/js/translate.js",
                "/static/js/task_chat.js",
                "/static/js/general_chat.js",
                "/static/js/friends.js",
                "/static/manifest.webmanifest",
                "/static/icons/taskmate-icon.svg",
            ])
        )
    );
    self.skipWaiting();
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((keys) =>
            Promise.all(
                keys
                    .filter((key) => key !== "taskmate-v2")
                    .map((key) => caches.delete(key))
            )
        )
    );
    self.clients.claim();
});

self.addEventListener("fetch", (event) => {
    if (event.request.method !== "GET") return;

    if (!event.request.url.includes("/static/")) {
        event.respondWith(fetch(event.request));
        return;
    }

    event.respondWith(
        caches.match(event.request).then((cached) => {
            const network = fetch(event.request)
                .then((response) => {
                    if (
                        response.ok &&
                        event.request.url.startsWith(self.location.origin)
                    ) {
                        const copy = response.clone();
                        caches.open("taskmate-v2").then((cache) =>
                            cache.put(event.request, copy)
                        );
                    }
                    return response;
                })
                .catch(() => cached);

            return cached || network;
        })
    );
});