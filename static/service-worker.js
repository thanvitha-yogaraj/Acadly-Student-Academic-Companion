
const CACHE_NAME = "acadly-v1";

self.addEventListener("install", function (event) {
    self.skipWaiting();
});

self.addEventListener("activate", function (event) {
    event.waitUntil(
        Promise.all([
            self.clients.claim(),
            caches.keys().then(function (keys) {
                return Promise.all(
                    keys
                        .filter(function (key) {
                            return key !== CACHE_NAME;
                        })
                        .map(function (key) {
                            return caches.delete(key);
                        })
                );
            })
        ])
    );
});

self.addEventListener("push", function (event) {
    let data = {};

    if (event.data) {
        try {
            data = event.data.json();
        } catch (error) {
            data = {
                title: "Acadly",
                body: event.data.text()
            };
        }
    }

    const title = data.title || "Acadly";
    const options = {
        body: data.body || "You have a new academic update.",
        icon: "/static/pwa/icon-192.png",
        badge: "/static/pwa/icon-192.png",
        data: {
            url: data.url || "/"
        }
    };

    event.waitUntil(
        self.registration.showNotification(title, options)
    );
});

self.addEventListener("notificationclick", function (event) {
    event.notification.close();

    const targetUrl = event.notification.data.url || "/";

    event.waitUntil(
        self.clients.matchAll({
            type: "window",
            includeUncontrolled: true
        }).then(function (clients) {
            for (const client of clients) {
                if ("focus" in client) {
                    return client.focus().then(function () {
                        return client.navigate(targetUrl);
                    });
                }
            }

            return self.clients.openWindow(targetUrl);
        })
    );
});

