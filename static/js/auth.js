document.querySelectorAll("[data-password-toggle]").forEach((button) => {
    button.addEventListener("click", () => {
        const input = document.getElementById(button.dataset.passwordToggle);
        const showing = input.type === "text";
        input.type = showing ? "password" : "text";
        button.textContent = showing ? "Show" : "Hide";
        button.setAttribute("aria-label", showing ? "Show password" : "Hide password");
    });
});

const form = document.querySelector(".auth-form");
if (form) {
    form.addEventListener("submit", (event) => {
        let valid = true;
        const email = form.querySelector("#email");
        const password = form.querySelector("#password");
        const confirm = form.querySelector("#confirm_password");
        const fullName = form.querySelector("#full_name");
        const terms = form.querySelector('[name="terms"]');

        const setError = (input, message) => {
            if (!input) return;
            const error = document.getElementById(
                input.getAttribute("aria-describedby")
            );
            input.setAttribute("aria-invalid", message ? "true" : "false");
            if (error) error.textContent = message;
            if (message) valid = false;
        };

        if (fullName && fullName.value.trim().length < 2) {
            setError(fullName, "Full name must be at least 2 characters.");
        } else if (fullName) {
            setError(fullName, "");
        }

        if (email) {
            const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value.trim());
            setError(email, emailValid ? "" : "Enter a valid email address.");
        }

        if (password) {
            const passwordValid = password.value.length >= 8;
            setError(password, passwordValid ? "" : "Password must be at least 8 characters.");
        }

        if (confirm) {
            const match = confirm.value && confirm.value === password.value;
            setError(confirm, match ? "" : "Passwords do not match.");
        }

        if (terms && !terms.checked) {
            const error = document.getElementById("terms-error");
            terms.setAttribute("aria-invalid", "true");
            if (error) error.textContent = "Accept the terms to create an account.";
            valid = false;
        } else if (terms) {
            terms.setAttribute("aria-invalid", "false");
            const error = document.getElementById("terms-error");
            if (error) error.textContent = "";
        }

        if (!valid) event.preventDefault();
    });
}

if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
        navigator.serviceWorker.register("/static/sw.js").catch(() => {});
    });
}
