"use strict";

const csrfToken = document.querySelector('meta[name="csrf-token"]').content;
const saveError = "Не удалось сохранить действие. Проверьте интернет";

function sendJson(url, method, data) {
    return fetch(url, {
        method,
        headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
        body: data === undefined ? undefined : JSON.stringify(data),
    });
}

function postJson(url, data) {
    return sendJson(url, "POST", data);
}

function showMessage(element, message) {
    element.textContent = message;
    element.hidden = !message;
}

function limitCharacters(input) {
    const limit = Number(input.dataset.characterLimit);
    const truncate = () => {
        const characters = Array.from(input.value);
        if (characters.length > limit) input.value = characters.slice(0, limit).join("");
    };

    input.addEventListener("beforeinput", (event) => {
        if (event.isComposing || event.data === null) return;
        const replacement = input.value.slice(0, input.selectionStart) + event.data
            + input.value.slice(input.selectionEnd);
        if (Array.from(replacement).length > limit) event.preventDefault();
    });
    input.addEventListener("input", (event) => {
        if (!event.isComposing) truncate();
    });
    input.addEventListener("compositionend", truncate);
}

for (const input of document.querySelectorAll("[data-character-limit]")) {
    limitCharacters(input);
}

const form = document.querySelector("[data-account-form]");
if (form) {
    const errorNotice = document.querySelector("[data-form-error]");
    const sessionLink = document.querySelector("[data-session-link]");
    const button = form.querySelector("button[type=submit]");
    const inputs = [...form.querySelectorAll("input")];

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (button.disabled) return;
        button.disabled = true;
        showMessage(errorNotice, "");
        sessionLink.hidden = true;
        for (const input of inputs) {
            input.removeAttribute("aria-invalid");
            showMessage(document.getElementById(input.getAttribute("aria-describedby")), "");
        }

        let navigating = false;
        try {
            const response = await postJson(form.action, Object.fromEntries(new FormData(form)));
            if (response.ok) {
                navigating = true;
                window.location.assign(form.dataset.destination);
                return;
            }
            if (response.status >= 500) throw new Error("Server error");

            const {error} = await response.json();
            const messages = error.fields ?? (error.code === "EMAIL_TAKEN" ? {email: error.message} : {});
            let firstInvalid;
            for (const [field, message] of Object.entries(messages)) {
                const input = form.elements.namedItem(field);
                if (!input) continue;
                input.setAttribute("aria-invalid", "true");
                showMessage(document.getElementById(input.getAttribute("aria-describedby")), message);
                firstInvalid ??= input;
            }
            if (firstInvalid) firstInvalid.focus();
            else showMessage(errorNotice, error.message);
        } catch {
            showMessage(errorNotice, saveError);
            // Let the user check whether a session was established before retrying.
            sessionLink.hidden = false;
        } finally {
            if (!navigating) {
                form.elements.password.value = "";
                button.disabled = false;
            }
        }
    });
}

const tripList = document.querySelector("[data-trip-list]");
let refreshTripList;
if (tripList) {
    const loading = tripList.querySelector("[data-trip-loading]");
    const empty = tripList.querySelector("[data-trip-empty]");
    const error = tripList.querySelector("[data-trip-error]");
    const state = loading.parentElement;
    const items = tripList.querySelector("[data-trip-items]");
    const search = tripList.querySelector("[data-trip-search]");
    const searchInput = search.querySelector("input");
    const noMatch = tripList.querySelector("[data-trip-no-match]");
    const signedOut = tripList.dataset.entry + "?reason=auth";

    function tripItem(trip) {
        const item = document.createElement("li");
        item.className = "card";
        const owner = trip.role === "owner";
        const tripPath = `/trips/${encodeURIComponent(trip.id)}`;
        const title = document.createElement("a");
        title.href = tripPath;
        title.textContent = trip.title;
        const role = document.createElement("span");
        role.className = "trip-role";
        role.textContent = owner ? "Владелец" : "Участник";
        item.append(title, role);
        const dates = [trip.start_date, trip.end_date].filter(Boolean);
        if (dates.length) {
            const period = document.createElement("p");
            period.textContent = dates.map((date) => date.split("-").reverse().join(".")).join(" – ");
            item.append(period);
        }
        return item;
    }

    let trips = [];

    function renderTrips() {
        const query = searchInput.value.trim().toLowerCase();
        const matches = trips.filter(trip => trip.title.toLowerCase().includes(query));
        items.replaceChildren(...matches.map(tripItem));
        empty.hidden = trips.length !== 0;
        noMatch.hidden = trips.length === 0 || matches.length !== 0;
        state.hidden = matches.length !== 0;
        items.hidden = matches.length === 0;
        search.hidden = trips.length === 0;
    }

    async function readTrips() {
        state.hidden = false;
        items.hidden = true;
        error.hidden = true;
        empty.hidden = true;
        noMatch.hidden = true;
        search.hidden = true;
        loading.hidden = false;
        try {
            const response = await fetch(tripList.dataset.tripList);
            if (response.status === 401) {
                window.location.replace(signedOut);
                return;
            }
            if (!response.ok) throw new Error("Server error");
            const data = await response.json();
            trips = data.trips;
            renderTrips();
        } catch {
            error.hidden = false;
        } finally {
            loading.hidden = true;
        }
    }

    searchInput.addEventListener("input", renderTrips);
    tripList.querySelector("[data-trip-retry]").addEventListener("click", readTrips);
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) readTrips();
    });
    refreshTripList = readTrips;
    readTrips();
}

const logout = document.querySelector("[data-logout]");
if (logout) {
    const logoutError = document.querySelector("[data-logout-error]");
    logout.addEventListener("click", async () => {
        logout.disabled = true;
        showMessage(logoutError, "");
        try {
            const response = await postJson(logout.dataset.logout);
            if (!response.ok) throw new Error("Server error");
            window.location.replace(logout.dataset.entry);
        } catch {
            showMessage(logoutError, saveError);
            logout.disabled = false;
            await refreshTripList?.();
        }
    });
}
