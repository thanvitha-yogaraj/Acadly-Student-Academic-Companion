
document.addEventListener("DOMContentLoaded", function () {

    const bell = document.getElementById("notificationBell");
    const overlay = document.getElementById("notificationOverlay");
    const closeButton = document.getElementById("closeNotifications");
    const list = document.getElementById("notificationList");
    const badge = document.getElementById("notificationBadge");
    const tabs = document.querySelectorAll(".notification-tab");
    const markAllButton = document.getElementById("markAllNotificationsRead");
    const config = document.getElementById("notificationConfig");

    const csrfInput = document.querySelector(
        "#notificationCsrfForm input[name='csrfmiddlewaretoken']"
    );

    if (!bell || !overlay || !list || !config) {
        console.error("Acadly notification elements are missing.");
        return;
    }

    const listUrl = config.dataset.listUrl;
    const readUrlTemplate = config.dataset.readUrl;
    const readAllUrl = config.dataset.readAllUrl;
    const csrfToken = csrfInput ? csrfInput.value : "";

    let notifications = [];
    let currentFilter = "all";

    // UPDATE UNREAD BADGE
    function updateBadge(count) {
        const total = Number(count) || 0;

        if (badge) {
            badge.textContent = total > 99 ? "99+" : total;
            badge.hidden = total === 0;
        }
    }

    // ESCAPE HTML FOR SAFETY
    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, function (char) {
            return {
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#039;"
            }[char];
        });
    }

    // NOTIFICATION ICON
    function getIcon(category) {

        if (category === "attendance") {
            return "✓";
        }

        if (category === "test_marks") {
            return "✎";
        }

        return "●";
    }

    // RENDER NOTIFICATIONS
    function renderNotifications() {

        const filtered = notifications.filter(function (item) {
            return currentFilter === "all" ||
                item.category === currentFilter;
        });

        if (filtered.length === 0) {

            list.innerHTML = `
                <div class="notification-empty">
                    <div class="notification-empty-icon">🔔</div>
                    <h3>You're all caught up!</h3>
                    <p>No notifications in this category yet.</p>
                </div>
            `;

            updateMarkAllButton();
            return;
        }

        list.innerHTML = filtered.map(function (item) {

            const unreadClass = item.is_read ? "" : "unread";

            return `
                <article
                    class="notification-item ${unreadClass}"
                    data-category="${escapeHTML(item.category)}"
                    data-id="${Number(item.id)}">

                    <div class="notification-item-icon">
                        ${getIcon(item.category)}
                    </div>

                    <div class="notification-item-content">

                        <h3>${escapeHTML(item.title)}</h3>

                        <p>${escapeHTML(item.message)}</p>

                        <small>${escapeHTML(item.created_at)}</small>

                    </div>

                    ${item.is_read ? "" :
                        '<span class="notification-unread-dot"></span>'}

                </article>
            `;

        }).join("");

        updateMarkAllButton();
    }

    // UPDATE MARK ALL BUTTON
    function updateMarkAllButton() {

        if (!markAllButton) {
            return;
        }

        const hasUnread = notifications.some(function (item) {
            return !item.is_read;
        });

        markAllButton.disabled = !hasUnread;
    }

    // LOAD NOTIFICATIONS FROM DJANGO
    async function loadNotifications() {

        list.innerHTML = `
            <div class="notification-loading">
                Loading your notifications...
            </div>
        `;

        try {

            const response = await fetch(listUrl, {
                method: "GET",
                headers: {
                    "X-Requested-With": "XMLHttpRequest"
                },
                credentials: "same-origin"
            });

            if (!response.ok) {
                throw new Error("Unable to load notifications.");
            }

            const data = await response.json();

            notifications = data.notifications || [];

            updateBadge(data.unread_count);
            renderNotifications();

        } catch (error) {

            list.innerHTML = `
                <div class="notification-error">
                    Unable to load notifications. Please try again.
                </div>
            `;

            console.error("Acadly notification error:", error);
        }
    }

    // OPEN POPUP
    function openPopup() {

        overlay.hidden = false;

        bell.setAttribute("aria-expanded", "true");

        document.body.style.overflow = "hidden";

        loadNotifications();
    }

    // CLOSE POPUP
    function closePopup() {

        overlay.hidden = true;

        bell.setAttribute("aria-expanded", "false");

        document.body.style.overflow = "";
    }

    // BELL CLICK
    bell.addEventListener("click", openPopup);

    // CLOSE BUTTON
    if (closeButton) {
        closeButton.addEventListener("click", closePopup);
    }

    // CLOSE WHEN CLICKING OUTSIDE MODAL
    overlay.addEventListener("click", function (event) {

        if (event.target === overlay) {
            closePopup();
        }

    });

    // CLOSE USING ESCAPE KEY
    document.addEventListener("keydown", function (event) {

        if (event.key === "Escape" && !overlay.hidden) {
            closePopup();
        }

    });

    // NOTIFICATION FILTER TABS
    tabs.forEach(function (tab) {

        tab.addEventListener("click", function () {

            tabs.forEach(function (item) {
                item.classList.remove("active");
            });

            tab.classList.add("active");

            currentFilter = tab.dataset.filter;

            renderNotifications();

        });

    });

    // MARK INDIVIDUAL NOTIFICATION AS READ
    list.addEventListener("click", async function (event) {

        const notification = event.target.closest(".notification-item");

        if (!notification) {
            return;
        }

        const notificationId = notification.dataset.id;

        const selected = notifications.find(function (item) {
            return String(item.id) === String(notificationId);
        });

        if (!selected || selected.is_read) {
            return;
        }

        const readUrl = readUrlTemplate.replace(
                   /0\/?$/,
                 notificationId + "/"
        );

        try {

            const response = await fetch(readUrl, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "X-CSRFToken": csrfToken,
                    "X-Requested-With": "XMLHttpRequest"
                }
            });

            if (!response.ok) {
                throw new Error("Unable to update notification.");
            }

            selected.is_read = true;

            const unreadCount = notifications.filter(function (item) {
                return !item.is_read;
            }).length;

            updateBadge(unreadCount);

            renderNotifications();

        } catch (error) {

            console.error("Acadly notification update error:", error);

        }

    });

    // MARK ALL NOTIFICATIONS AS READ
    if (markAllButton) {

        markAllButton.addEventListener("click", async function () {

            try {

                const response = await fetch(readAllUrl, {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "X-CSRFToken": csrfToken,
                        "X-Requested-With": "XMLHttpRequest"
                    }
                });

                if (!response.ok) {
                    throw new Error("Unable to mark notifications as read.");
                }

                notifications.forEach(function (item) {
                    item.is_read = true;
                });

                updateBadge(0);

                renderNotifications();

            } catch (error) {

                console.error("Acadly mark all read error:", error);

            }

        });

    }

    // INITIAL NOTIFICATION LOAD
    loadNotifications();

    // REFRESH UNREAD COUNT EVERY 30 SECONDS
    setInterval(loadNotifications, 30000);

});
