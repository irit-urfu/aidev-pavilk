"use strict";

const membersPage = document.querySelector("[data-members]");
if (membersPage) {
    const list = membersPage.querySelector("[data-members-list]");
    const loading = membersPage.querySelector("[data-members-loading]");
    const loadError = membersPage.querySelector("[data-members-load-error]");
    const loadMessage = membersPage.querySelector("[data-members-load-message]");
    const retryLoad = membersPage.querySelector("[data-members-retry]");
    const actions = membersPage.querySelector("[data-members-actions]");
    const hint = membersPage.querySelector("[data-member-hint]");
    const dialog = membersPage.querySelector("[data-member-dialog]");
    const dialogTitle = dialog.querySelector("[data-member-dialog-title]");
    const dialogError = dialog.querySelector("[data-member-dialog-error]");
    const confirm = dialog.querySelector("[data-member-confirm]");
    const cancel = dialog.querySelector("[data-member-cancel]");
    const copy = membersPage.querySelector("[data-copy-invitation]");
    const copyMessage = membersPage.querySelector("[data-copy-message]");
    const owner = membersPage.dataset.role === "owner";
    let pending;
    let needsRead = false;
    let copyTimer;

    function goToSignIn() {
        window.location.replace(membersPage.dataset.entry + "?reason=auth");
    }

    function openConfirmation(command, title) {
        pending = command;
        needsRead = false;
        dialogTitle.textContent = title;
        confirm.textContent = command.label;
        showMessage(dialogError, "");
        dialog.showModal();
    }

    function showMembers(members) {
        const rows = members.map((member) => {
            const row = document.createElement("li");
            const name = document.createElement("span");
            name.textContent = member.name;
            row.append(name);
            if (member.role === "owner") {
                const role = document.createElement("span");
                role.className = "trip-role";
                role.textContent = "Владелец";
                row.append(role);
            } else if (owner) {
                const button = document.createElement("button");
                button.type = "button";
                button.textContent = "Исключить";
                button.addEventListener("click", () => openConfirmation({
                    url: `${membersPage.dataset.api}/${encodeURIComponent(member.user_id)}/exclude`,
                    label: "Исключить",
                    target: member.user_id,
                }, `Исключить «${member.name}» из поездки «${membersPage.dataset.tripTitle}»?`));
                row.append(button);
            }
            return row;
        });
        list.replaceChildren(...rows);
        list.hidden = false;
        actions.hidden = false;
        if (hint) hint.hidden = members.length !== 1;
    }

    async function readMembers() {
        const response = await fetch(membersPage.dataset.api, {cache: "no-store"});
        if (response.status === 401) {
            goToSignIn();
            return {signedOut: true};
        }
        if (response.status === 403) {
            const {error} = await response.json();
            return {denied: error.message};
        }
        if (!response.ok) throw new Error("Could not load trip members");
        return response.json();
    }

    function hideMemberData(message, canRetry) {
        list.replaceChildren();
        list.hidden = true;
        actions.hidden = true;
        if (hint) hint.hidden = true;
        loadMessage.textContent = message;
        retryLoad.hidden = !canRetry;
        loadError.hidden = false;
    }

    async function loadMembers() {
        loading.hidden = false;
        loadError.hidden = true;
        try {
            const result = await readMembers();
            if (result.denied) hideMemberData(result.denied, false);
            else if (!result.signedOut) showMembers(result.members);
        } catch {
            hideMemberData("Не удалось загрузить. Проверьте интернет", true);
        } finally {
            loading.hidden = true;
        }
    }

    async function reconcileCommand() {
        try {
            const result = await readMembers();
            if (result.signedOut) return true;
            if (result.denied) {
                dialog.close();
                if (!pending.target) window.location.replace(membersPage.dataset.tripListUrl);
                else hideMemberData(result.denied, false);
                return true;
            }
            showMembers(result.members);
            if (pending.target && !result.members.some((member) => member.user_id === pending.target)) {
                dialog.close();
            } else {
                showMessage(dialogError, saveError);
            }
            return true;
        } catch {
            showMessage(dialogError, saveError);
            return false;
        }
    }

    confirm.addEventListener("click", async () => {
        if (!pending || confirm.disabled) return;
        confirm.disabled = true;
        cancel.disabled = true;
        showMessage(dialogError, "");
        try {
            if (needsRead) {
                needsRead = !(await reconcileCommand());
                return;
            }
            const response = await postJson(pending.url);
            if (response.status === 401) {
                goToSignIn();
            } else if (response.ok) {
                if (pending.target) {
                    const {members} = await response.json();
                    showMembers(members);
                } else {
                    window.location.replace(membersPage.dataset.tripListUrl);
                }
                dialog.close();
            } else {
                if (response.status >= 500) throw new Error("Could not save membership");
                const {error} = await response.json();
                if (error.code === "TRIP_ACCESS_DENIED") {
                    dialog.close();
                    hideMemberData(error.message, false);
                } else {
                    showMessage(dialogError, error.message);
                }
            }
        } catch {
            needsRead = !(await reconcileCommand());
        } finally {
            confirm.textContent = needsRead ? "Повторить" : pending.label;
            confirm.disabled = false;
            cancel.disabled = false;
        }
    });
    cancel.addEventListener("click", () => dialog.close());
    dialog.addEventListener("cancel", (event) => {
        if (confirm.disabled) event.preventDefault();
    });
    membersPage.querySelector("[data-leave]")?.addEventListener("click", () => {
        openConfirmation(
            {url: membersPage.dataset.leaveUrl, label: "Выйти"},
            `Выйти из поездки «${membersPage.dataset.tripTitle}»? Ваши места останутся в поездке.`,
        );
    });
    copy?.addEventListener("click", async () => {
        copy.disabled = true;
        clearTimeout(copyTimer);
        showMessage(copyMessage, "");
        copyMessage.classList.remove("error");
        try {
            const response = await fetch(membersPage.dataset.invitationUrl, {cache: "no-store"});
            if (response.status === 401) {
                goToSignIn();
                return;
            }
            if (!response.ok) {
                const {error} = await response.json();
                copyMessage.classList.add("error");
                showMessage(copyMessage, error.message);
                return;
            }
            const {invite_url: inviteUrl} = await response.json();
            await navigator.clipboard.writeText(inviteUrl);
            showMessage(copyMessage, "Ссылка скопирована");
            copyTimer = setTimeout(() => showMessage(copyMessage, ""), 2000);
        } catch {
            copyMessage.classList.add("error");
            showMessage(copyMessage, "Не удалось скопировать ссылку");
        } finally {
            copy.disabled = false;
        }
    });

    retryLoad.addEventListener("click", loadMembers);
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) loadMembers();
    });
    loadMembers();
}
