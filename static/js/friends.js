(() => {
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    if (!csrfMeta) return;

    const panel = document.getElementById("friendsPanel");
    const list = document.getElementById("friendsList");
    const message = document.getElementById("friendsMessage");
    const showOnline = document.getElementById("showOnlineStatus");
    const chatDialog = document.getElementById("friendChatDialog");
    const chatTitle = document.getElementById("friendChatTitle");
    const chatStatus = document.getElementById("friendChatStatus");
    const chatMessages = document.getElementById("friendChatMessages");
    const chatForm = document.getElementById("friendChatForm");
    const chatInput = document.getElementById("friendChatInput");
    const chatSend = document.getElementById("friendChatSend");
    let activeFriendId = null;
    let activeFriendName = "";
    let lastMessageId = 0;
    let chatPollInterval = null;
    let chatGeneration = 0;
    let chatRequestInProgress = false;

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

    function formatMessageTime(value) {
        const date = new Date(value.includes("T") ? value : `${value}Z`);
        if (Number.isNaN(date.getTime())) return "";
        return date.toLocaleTimeString("en-IN", {
            hour: "numeric",
            minute: "2-digit"
        });
    }

    function appendChatMessage(messageData) {
        const article = document.createElement("article");
        article.className = `friend-message ${messageData.mine ? "mine" : ""}`;

        const sender = document.createElement("span");
        sender.className = "friend-message-sender";
        sender.textContent = messageData.mine ? "You" : activeFriendName;

        const text = document.createElement("p");
        text.textContent = messageData.content;

        const time = document.createElement("time");
        time.dateTime = messageData.created_at;
        time.textContent = formatMessageTime(messageData.created_at);

        article.append(sender, text, time);
        chatMessages.append(article);
    }

    async function loadChatMessages(reset = false) {
        if (!chatDialog?.open || activeFriendId === null) return;
        if (chatRequestInProgress && !reset) return;

        const friendId = activeFriendId;
        const generation = chatGeneration;
        chatRequestInProgress = true;
        if (reset) {
            chatStatus.textContent = "Loading messages…";
            chatStatus.classList.remove("error");
        }

        try {
            const cursor = reset ? "" : `?after_id=${lastMessageId}`;
            const result = await request(
                `/api/friends/${encodeURIComponent(friendId)}/messages${cursor}`
            );
            if (
                generation !== chatGeneration ||
                friendId !== activeFriendId ||
                !chatDialog.open
            ) {
                return;
            }

            if (reset) {
                chatMessages.replaceChildren();
                lastMessageId = 0;
                if (!result.messages.length) {
                    const empty = document.createElement("p");
                    empty.className = "friends-empty";
                    empty.textContent = "No messages yet. Say hello!";
                    chatMessages.append(empty);
                }
            }

            result.messages.forEach((item) => {
                if (item.id <= lastMessageId) return;
                const empty = chatMessages.querySelector(".friends-empty");
                if (empty) empty.remove();
                appendChatMessage(item);
                lastMessageId = item.id;
            });
            if (result.messages.length) {
                chatMessages.scrollTop = chatMessages.scrollHeight;
            }
            chatStatus.textContent =
                "Messages are visible only to you and your friend.";
            chatStatus.classList.remove("error");
        } catch (error) {
            if (generation === chatGeneration) {
                chatStatus.textContent = error.message;
                chatStatus.classList.add("error");
            }
        } finally {
            if (generation === chatGeneration) {
                chatRequestInProgress = false;
            }
        }
    }

    function openChat(friendId, friendName) {
        if (!chatDialog) return;
        activeFriendId = friendId;
        activeFriendName = friendName;
        lastMessageId = 0;
        chatGeneration += 1;
        chatRequestInProgress = false;
        chatTitle.textContent = friendName;
        chatMessages.replaceChildren();
        chatDialog.showModal();
        loadChatMessages(true);
        chatPollInterval = window.setInterval(() => {
            if (document.visibilityState === "visible") loadChatMessages();
        }, 3000);
        chatInput.focus();
    }

    document.getElementById("friendChatClose")?.addEventListener(
        "click",
        () => chatDialog.close()
    );
    chatDialog?.addEventListener("click", (event) => {
        if (event.target === chatDialog) chatDialog.close();
    });
    chatDialog?.addEventListener("close", () => {
        if (chatPollInterval) {
            window.clearInterval(chatPollInterval);
            chatPollInterval = null;
        }
        activeFriendId = null;
        chatGeneration += 1;
        chatRequestInProgress = false;
    });

    chatForm?.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (activeFriendId === null) return;
        const content = chatInput.value.trim();
        if (!content) return;

        const friendId = activeFriendId;
        chatSend.disabled = true;
        chatInput.disabled = true;
        chatStatus.textContent = "";
        chatStatus.classList.remove("error");
        try {
            await request(
                `/api/friends/${encodeURIComponent(friendId)}/messages`,
                "POST",
                {content}
            );
            chatInput.value = "";
            await loadChatMessages();
        } catch (error) {
            chatStatus.textContent = error.message;
            chatStatus.classList.add("error");
        } finally {
            chatSend.disabled = false;
            chatInput.disabled = false;
            if (chatDialog.open && activeFriendId === friendId) {
                chatInput.focus();
            }
        }
    });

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
                        <button class="friend-name" type="button"
                                data-chat-friend="${friend.id}"
                                data-chat-name="${escapeHTML(friend.full_name)}">
                            ${escapeHTML(friend.full_name)}
                        </button>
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
        const chatButton = event.target.closest("[data-chat-friend]");
        if (chatButton) {
            openChat(
                chatButton.dataset.chatFriend,
                chatButton.dataset.chatName
            );
            return;
        }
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
