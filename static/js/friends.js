(() => {
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    if (!csrfMeta) return;

    const panel = document.getElementById("friendsPanel");
    const list = document.getElementById("friendsList");
    const message = document.getElementById("friendsMessage");
    const showOnline = document.getElementById("showOnlineStatus");

    function setMessage(text, isError = false) {
        if (message) {
            message.textContent = text;
            message.classList.toggle("error", isError);
        } else if (isError) {
            console.error(text);
        }
    }

    async function request(url, method = "GET", payload) {
        const options = {method, headers: {}};
        if (method !== "GET") {
            options.headers["X-CSRF-Token"] = csrfMeta.content;
        }
        if (payload !== undefined) {
            options.headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(payload);
        }

        const response = await fetch(url, options);
        const body = await response.json();
        if (!response.ok) {
            throw new Error(body.error || "Unable to update Friends.");
        }
        return body;
    }

    function formatLastSeen(value) {
        const date = new Date(value.includes("T") ? value : `${value}Z`);
        if (Number.isNaN(date.getTime())) return "Offline";
        return `Last seen ${date.toLocaleString("en-IN", {
            day: "numeric",
            month: "short",
            hour: "numeric",
            minute: "2-digit"
        })}`;
    }

    function renderFriends(data) {
        if (!panel || !list) return;
        showOnline.checked = data.show_online;
        document.getElementById("friendsCount").textContent =
            `${data.friends.length} ${data.friends.length === 1 ? "friend" : "friends"}`;

        if (!data.friends.length) {
            list.innerHTML = '<p class="friends-empty">No friends yet. Add one by email to see when they are around.</p>';
            return;
        }

        list.innerHTML = data.friends.map((friend) => {
            let status = "Status hidden";
            if (friend.presence_visible) {
                status = friend.online
                    ? "Online now"
                    : friend.last_seen
                        ? formatLastSeen(friend.last_seen)
                        : "Offline";
            }
            return `
                <article class="friend-row ${friend.online ? "online" : ""}">
                    <span class="friend-avatar" aria-hidden="true">
                        ${escapeHTML(friend.full_name.trim().charAt(0).toUpperCase())}
                    </span>
                    <div class="friend-details">
                        <h3 class="friend-name">${escapeHTML(friend.full_name)}</h3>
                        <p class="friend-presence">
                            <span class="presence-dot" aria-hidden="true"></span>
                            ${escapeHTML(status)}
                        </p>
                    </div>
                    <button class="friend-remove" type="button"
                            data-remove-friend="${friend.id}">
                        Remove
                    </button>
                </article>
            `;
        }).join("");
    }

    async function loadFriends() {
        if (!panel) return;
        try {
            renderFriends(await request("/api/friends"));
        } catch (error) {
            setMessage(error.message, true);
        }
    }

    async function heartbeat() {
        try {
            await request("/api/friends/presence/heartbeat", "POST");
            if (panel) await loadFriends();
        } catch (error) {
            setMessage(error.message, true);
        }
    }

    document.getElementById("friendAddForm")?.addEventListener(
        "submit",
        async (event) => {
            event.preventDefault();
            const input = document.getElementById("friendEmail");
            const button = document.getElementById("friendAddButton");
            button.disabled = true;
            setMessage("");
            try {
                const result = await request("/api/friends", "POST", {
                    email: input.value
                });
                input.value = "";
                setMessage(result.message);
                await loadFriends();
            } catch (error) {
                setMessage(error.message, true);
            } finally {
                button.disabled = false;
                input.focus();
            }
        }
    );

    showOnline?.addEventListener("change", async () => {
        const previousValue = !showOnline.checked;
        showOnline.disabled = true;
        setMessage("");
        try {
            await request("/api/friends/presence", "PATCH", {
                show_online: showOnline.checked
            });
            setMessage(showOnline.checked
                ? "Your online status is visible to friends."
                : "Your online status and last seen are hidden.");
            await loadFriends();
        } catch (error) {
            showOnline.checked = previousValue;
            setMessage(error.message, true);
        } finally {
            showOnline.disabled = false;
        }
    });

    list?.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-remove-friend]");
        if (!button) return;
        button.disabled = true;
        setMessage("");
        try {
            const result = await request(
                `/api/friends/${encodeURIComponent(button.dataset.removeFriend)}`,
                "DELETE"
            );
            setMessage(result.message);
            await loadFriends();
        } catch (error) {
            setMessage(error.message, true);
            button.disabled = false;
        }
    });

    function escapeHTML(value) {
        return String(value).replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[char]);
    }

    heartbeat();
    window.setInterval(() => {
        if (document.visibilityState === "visible") heartbeat();
    }, 30000);
    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") heartbeat();
    });
})();
