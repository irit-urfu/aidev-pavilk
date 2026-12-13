"use strict";

const invitation = document.querySelector("[data-invitation]");
if (invitation) {
    const loading = invitation.querySelector("[data-invitation-loading]");
    const notice = invitation.querySelector("[data-invitation-error]");
    const actions = invitation.querySelector("[data-invitation-actions]");
    const retry = invitation.querySelector("[data-invitation-retry]");
    let needsRead = false;
    let navigating = false;

    function showInvitationError(message, canRetry) {
        showMessage(notice, message);
        actions.hidden = false;
        retry.hidden = !canRetry;
    }

    function openTrip(path) {
        navigating = true;
        window.location.replace(path);
    }

    async function reconcileInvitation() {
        try {
            const response = await fetch(window.location.pathname, {cache: "no-store"});
            const target = new URL(response.url);
            if (response.redirected && target.origin === window.location.origin
                && target.pathname.startsWith(invitation.dataset.trips + "/")
                && target.pathname.endsWith("/members")) {
                openTrip(target.pathname);
                return true;
            }
            if (response.status === 404) {
                showInvitationError("Поездка не найдена", false);
                return true;
            }
            return response.ok;
        } catch {
            return false;
        }
    }

    async function joinInvitation() {
        retry.disabled = true;
        loading.hidden = false;
        actions.hidden = true;
        showMessage(notice, "");
        try {
            if (needsRead) {
                needsRead = !(await reconcileInvitation());
                if (!navigating && actions.hidden) showInvitationError(saveError, true);
                return;
            }
            const response = await postJson(invitation.dataset.join);
            if (response.ok) {
                const {trip_id: tripId} = await response.json();
                openTrip(`${invitation.dataset.trips}/${encodeURIComponent(tripId)}/members`);
                return;
            }
            if (response.status === 401) {
                openTrip(invitation.dataset.signIn);
                return;
            }
            if (response.status >= 500) throw new Error("Could not join the trip");
            const {error} = await response.json();
            showInvitationError(error.message, false);
        } catch {
            needsRead = !(await reconcileInvitation());
            if (!navigating && actions.hidden) showInvitationError(saveError, true);
        } finally {
            loading.hidden = true;
            retry.disabled = false;
        }
    }

    retry.addEventListener("click", joinInvitation);
    joinInvitation();
}
