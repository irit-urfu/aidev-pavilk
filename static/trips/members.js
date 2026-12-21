"use strict";

const membersPage = document.querySelector("[data-members]");
if (membersPage) {
    const heading = membersPage.querySelector("[data-members-heading]");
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
    let revision = 0;

    function goToSignIn() {
        window.location.replace(membersPage.dataset.entry + "?reason=auth");
    }

    function openConfirmation(command, title) {
        pending = command;
        needsRead = false;
        dialogTitle.textContent = title;
        confirm.textContent = command.label;
        confirm.disabled = false;
        cancel.disabled = false;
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
        heading.hidden = false;
        list.hidden = false;
        actions.hidden = false;
        if (hint) hint.hidden = members.length !== 1;
    }

    async function readMembers() {
        const response = await fetch(membersPage.dataset.api, {cache: "no-store"});
        if (response.status === 401) {
            return {signedOut: true};
        }
        if (response.status === 403) {
            const {error} = await response.json();
            return {denied: error.message};
        }
        if (!response.ok) throw new Error("Could not load trip members");
        return response.json();
    }

    function clearMemberData() {
        heading.hidden = true;
        list.replaceChildren();
        list.hidden = true;
        actions.hidden = true;
        if (hint) hint.hidden = true;
        if (dialog.open) dialog.close();
    }

    function hideMemberData(message, canRetry) {
        clearMemberData();
        loadMessage.textContent = message;
        retryLoad.hidden = !canRetry;
        loadError.hidden = false;
    }

    async function loadMembers() {
        const current = ++revision;
        loading.hidden = false;
        loadError.hidden = true;
        try {
            const result = await readMembers();
            if (current !== revision) return;
            if (result.signedOut) {
                clearMemberData();
                goToSignIn();
            } else if (result.denied) {
                hideMemberData(result.denied, false);
            } else {
                showMembers(result.members);
            }
        } catch {
            if (current === revision) hideMemberData("Не удалось загрузить. Проверьте интернет", true);
        } finally {
            if (current === revision) loading.hidden = true;
        }
    }

    async function reconcileCommand(command, current) {
        try {
            const result = await readMembers();
            if (current !== revision) return;
            needsRead = false;
            if (result.signedOut) {
                clearMemberData();
                goToSignIn();
                return;
            }
            if (result.denied) {
                if (!command.target) window.location.replace(membersPage.dataset.tripListUrl);
                else hideMemberData(result.denied, false);
                return;
            }
            showMembers(result.members);
            if (command.target && !result.members.some((member) => member.user_id === command.target)) {
                dialog.close();
            } else {
                showMessage(dialogError, saveError);
            }
        } catch {
            if (current === revision) {
                needsRead = true;
                showMessage(dialogError, saveError);
            }
        }
    }

    confirm.addEventListener("click", async () => {
        if (!pending || confirm.disabled) return;
        const command = pending;
        const current = ++revision;
        confirm.disabled = true;
        cancel.disabled = true;
        showMessage(dialogError, "");
        try {
            if (needsRead) {
                await reconcileCommand(command, current);
                return;
            }
            const response = await postJson(command.url);
            if (current !== revision) return;
            if (response.status === 401) {
                clearMemberData();
                goToSignIn();
            } else if (response.ok) {
                if (command.target) {
                    const {members} = await response.json();
                    if (current !== revision) return;
                    showMembers(members);
                } else {
                    clearMemberData();
                    window.location.replace(membersPage.dataset.tripListUrl);
                }
                dialog.close();
            } else {
                if (response.status >= 500) throw new Error("Could not save membership");
                const {error} = await response.json();
                if (current !== revision) return;
                if (error.code === "TRIP_ACCESS_DENIED") {
                    hideMemberData(error.message, false);
                } else {
                    showMessage(dialogError, error.message);
                }
            }
        } catch {
            if (current === revision) await reconcileCommand(command, current);
        } finally {
            if (current === revision) {
                confirm.textContent = needsRead ? "Повторить" : command.label;
                confirm.disabled = false;
                cancel.disabled = false;
            }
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
    window.addEventListener("pagehide", (event) => {
        if (event.persisted) {
            revision++;
            clearMemberData();
        }
    });
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) loadMembers();
    });
    loadMembers();
}
