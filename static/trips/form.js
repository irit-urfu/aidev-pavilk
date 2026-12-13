"use strict";

const tripForm = document.querySelector("[data-trip-form]");
if (tripForm) {
    const editing = tripForm.dataset.method === "PATCH";
    const signedOut = tripForm.dataset.entry + "?reason=auth";
    const notice = document.querySelector("[data-trip-form-error]");
    const save = tripForm.querySelector("button[type=submit]");
    const fields = [...tripForm.querySelectorAll("input, select")];
    const loading = document.querySelector("[data-trip-loading]");
    const loadError = document.querySelector("[data-trip-load-error]");
    const saveLabel = save.textContent;
    let loadedTrip;
    let uncertain = false;
    let navigating = false;

    function showFieldError(input, message) {
        if (message) input.setAttribute("aria-invalid", "true");
        else input.removeAttribute("aria-invalid");
        showMessage(document.getElementById(input.getAttribute("aria-describedby")), message);
    }

    function fieldValue(input) {
        return input.value || (input.name === "title" ? "" : null);
    }

    function useTrip(trip) {
        for (const field of fields) {
            if (!loadedTrip || fieldValue(field) === loadedTrip[field.name]) {
                field.value = trip[field.name] ?? "";
            }
        }
        loadedTrip = trip;
    }

    async function read(url) {
        const response = await fetch(url, {cache: "no-store"});
        if (response.status === 401) {
            navigating = true;
            window.location.replace(signedOut);
            return null;
        }
        if (response.status === 403) {
            const {error} = await response.json();
            tripForm.hidden = true;
            showMessage(notice, error.message);
            return null;
        }
        if (!response.ok) throw new Error("Could not load the trip state");
        return response.json();
    }

    async function loadTrip() {
        loading.hidden = false;
        loadError.hidden = true;
        try {
            const trip = await read(tripForm.action);
            if (!trip) return;
            useTrip(trip);
            tripForm.hidden = false;
        } catch {
            loadError.hidden = false;
        } finally {
            loading.hidden = true;
        }
    }

    if (editing) {
        loadError.querySelector("[data-trip-retry]").addEventListener("click", loadTrip);
        setupDelete();
        loadTrip();
    }

    function setupDelete() {
        const dialog = document.querySelector("[data-delete-dialog]");
        const errorNotice = dialog.querySelector("[data-delete-error]");
        const confirm = dialog.querySelector("[data-delete-confirm]");
        const cancel = dialog.querySelector("[data-delete-cancel]");
        let checkOnly = false;
        tripForm.querySelector("[data-delete-trip]").addEventListener("click", () => {
            dialog.querySelector("[data-delete-title]").textContent =
                `Удалить поездку «${loadedTrip.title}»?`;
            showMessage(errorNotice, "");
            dialog.showModal();
        });
        cancel.addEventListener("click", () => dialog.close());
        dialog.addEventListener("cancel", (event) => {
            if (confirm.disabled) event.preventDefault();
        });

        async function reconcile() {
            try {
                const state = await read(tripForm.action);
                if (!state) {
                    if (!navigating) window.location.replace(tripForm.dataset.afterDelete);
                    return;
                }
                checkOnly = false;
                useTrip(state);
            } catch {
                checkOnly = true;
            }
            showMessage(errorNotice, saveError);
        }

        confirm.addEventListener("click", async () => {
            if (confirm.disabled) return;
            confirm.disabled = true;
            cancel.disabled = true;
            showMessage(errorNotice, "");
            try {
                if (checkOnly) {
                    await reconcile();
                    return;
                }
                const response = await sendJson(tripForm.action, "DELETE");
                if (response.ok) {
                    window.location.replace(tripForm.dataset.afterDelete);
                } else if (response.status === 401) {
                    window.location.replace(signedOut);
                } else if (response.status >= 500) {
                    await reconcile();
                } else {
                    const {error} = await response.json();
                    showMessage(errorNotice, error.message);
                }
            } catch {
                await reconcile();
            } finally {
                confirm.textContent = checkOnly ? "Повторить" : "Удалить";
                confirm.disabled = false;
                cancel.disabled = false;
            }
        });
    }

    async function refreshState() {
        try {
            const state = await read(editing ? tripForm.action : tripForm.dataset.collection);
            if (state && editing) {
                useTrip(state);
            } else if (state) {
                navigating = true;
                window.location.replace(tripForm.dataset.list + "?reason=save");
            }
            return Boolean(state);
        } catch {
            return false;
        }
    }

    tripForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (save.disabled) return;
        save.disabled = true;
        showMessage(notice, "");
        for (const input of fields) showFieldError(input, "");

        try {
            if (uncertain) {
                uncertain = !(await refreshState());
                if (!navigating && !tripForm.hidden) showMessage(notice, saveError);
                return;
            }

            const invalidDate = fields.find((input) => input.type === "date" && input.validity.badInput);
            if (invalidDate) {
                showFieldError(invalidDate, "Некорректная дата");
                invalidDate.focus();
                return;
            }

            const values = Object.fromEntries(fields.map((input) => [input.name, fieldValue(input)]));
            const changes = editing
                ? Object.fromEntries(Object.entries(values).filter(([name, value]) => value !== loadedTrip[name]))
                : values;
            const response = await sendJson(tripForm.action, tripForm.dataset.method, changes);
            if (response.ok) {
                navigating = true;
                window.location.assign(tripForm.dataset.list);
                return;
            }
            if (response.status === 401) {
                navigating = true;
                window.location.replace(signedOut);
                return;
            }
            if (response.status >= 500) throw new Error("Could not save the trip");

            const {error} = await response.json();
            let firstInvalid;
            for (const input of fields) {
                const message = error.fields?.[input.name];
                if (!message) continue;
                showFieldError(input, message);
                firstInvalid ??= input;
            }
            if (firstInvalid) firstInvalid.focus();
            else showMessage(notice, error.message);
        } catch {
            uncertain = !(await refreshState());
            if (!navigating && !tripForm.hidden) showMessage(notice, saveError);
        } finally {
            if (!navigating) {
                save.disabled = false;
                save.textContent = uncertain ? "Повторить" : saveLabel;
            }
        }
    });

    save.disabled = false;

    window.addEventListener("pageshow", (event) => {
        if (event.persisted) window.location.reload();
    });
}
