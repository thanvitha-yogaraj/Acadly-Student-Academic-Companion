
if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
        navigator.serviceWorker.register("/service-worker.js")
            .then(function (registration) {
                console.log(
                    "Acadly service worker registered:",
                    registration.scope
                );
            })
            .catch(function (error) {
                console.error(
                    "Acadly service worker registration failed:",
                    error
                );
            });
    });
}
