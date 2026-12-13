"use strict";

const workspace = document.querySelector("[data-workspace]");
if (workspace) {
    const {api, base, list, edit, entry, role} = workspace.dataset;
    const query = new URLSearchParams(window.location.search);
    const screen = query.get("view") || "places";
    const resource = query.get("id") || "";
    const owner = role === "owner";
    const content = workspace.querySelector("[data-workspace-content]");
    const heading = workspace.querySelector("[data-workspace-header]");
    const loading = workspace.querySelector("[data-workspace-loading]");
    const notice = workspace.querySelector("[data-workspace-alert]");
    const retry = workspace.querySelector("[data-workspace-retry]");
    const number = new Intl.NumberFormat("ru-RU");
    const dateFormat = new Intl.DateTimeFormat("ru-RU", {day: "numeric", month: "long", timeZone: "UTC"});
    const symbols = {RUB: "₽", USD: "$", EUR: "€"};
    let epoch = 0;
    let trip;

    function item(tag, text, attributes = {}) {
        const node = document.createElement(tag);
        if (text !== undefined) node.textContent = text;
        for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
        return node;
    }

    function link(text, href, primary = false) {
        return item("a", text, primary ? {href, class: "primary-link"} : {href});
    }

    function button(text, action, options = {}) {
        const node = item("button", text, {type: "button", ...options});
        node.addEventListener("click", () => action(node));
        return node;
    }

    function panel(...children) {
        const node = item("section", undefined, {class: "card workspace-body"});
        node.append(...children);
        return node;
    }

    function row(...children) {
        const node = item("div", undefined, {class: "workspace-line"});
        node.append(...children);
        return node;
    }

    function page(view, id) {
        const params = new URLSearchParams({view});
        if (id) params.set("id", id);
        return base + "?" + params;
    }

    const money = (amount, currency = trip.currency) => number.format(amount) + " " + symbols[currency];
    const price = (place) => place.price === null ? "Без цены" : money(place.price);
    const date = (value) => value.split("-").reverse().join(".");

    async function request(path, method = "GET", body) {
        const response = method === "GET"
            ? await fetch(path, {cache: "no-store"})
            : await sendJson(path, method, body);
        if (response.status === 204) return null;
        if (response.status >= 500) throw new Error("Server failed");
        const data = await response.json();
        if (!response.ok) throw Object.assign(new Error(data.error.message), data.error);
        return data;
    }

    function redirected(error) {
        if (error.code === "AUTH_REQUIRED") window.location.replace(entry + "?reason=auth");
        else if (error.code !== "TRIP_ACCESS_DENIED") return false;
        heading.hidden = true;
        content.replaceChildren(link("К моим поездкам", list));
        showMessage(notice, error.message);
        return true;
    }

    async function change(control, path, method, values, success, showError, recovery = load) {
        if (control.disabled) return;
        const current = ++epoch;
        control.disabled = true;
        showMessage(notice, "");
        retry.hidden = true;
        try {
            const result = await request(path, method, values);
            if (current === epoch) await success(result);
        } catch (error) {
            if (current !== epoch || redirected(error)) return;
            if (error.code) {
                if (!showError?.(error)) showMessage(notice, error.message);
            } else {
                await recovery();
                showMessage(notice, saveError);
            }
        } finally {
            control.disabled = false;
        }
    }

    function confirmation(title, label, action) {
        const dialog = item("dialog", undefined, {class: "card workspace-dialog", "aria-label": title});
        const cancel = button("Отмена", () => dialog.close());
        const confirm = button(label, async (control) => {
            cancel.disabled = true;
            try {
                await action(control);
            } finally {
                cancel.disabled = false;
            }
        }, {class: "primary"});
        dialog.append(item("h2", title), row(cancel, confirm));
        dialog.addEventListener("cancel", (event) => {
            if (confirm.disabled) event.preventDefault();
        });
        dialog.addEventListener("close", () => dialog.remove(), {once: true});
        content.append(dialog);
        dialog.showModal();
        return dialog;
    }

    function showTrip(data) {
        trip = data;
        heading.hidden = false;
        heading.querySelector("[data-trip-title]").textContent = trip.title;
        const dates = [trip.start_date, trip.end_date].filter(Boolean).map(date).join(" – ");
        heading.querySelector("[data-trip-summary]").textContent = [dates, trip.destination].filter(Boolean).join(" · ");
        const fixation = heading.querySelector("[data-workspace-fixed]");
        fixation.textContent = trip.is_fixed ? "Список зафиксирован" : "Список не зафиксирован";
        fixation.classList.toggle("notice", trip.is_fixed);
        const tab = ["start", "results", "polls"].includes(screen) ? "polls" : screen === "cost" ? "cost" : "places";
        heading.querySelector(`[data-workspace-tab="${tab}"]`).setAttribute("aria-current", "page");
    }

    async function placeList() {
        const {places, cost} = await request(api + "/places");
        const tools = row(
            link("На человека: " + money(cost.per_person), page("cost")),
            link("Добавить место", page("add"), true),
        );
        if (owner) tools.append(
            link("Редактировать поездку", edit),
            link(trip.is_fixed ? "Зафиксированный список" : "Зафиксировать список", page("fixation")),
        );
        const cards = item("div", undefined, {class: "workspace-stack"});
        cards.append(panel(tools));
        if (!places.length) cards.append(panel(item("p", "Мест пока нет — добавьте первое")));
        for (const place of places) {
            const name = link(place.title, page("place", place.id));
            const card = panel(row(name, item("span", price(place), {class: "workspace-price"})),
                item("p", "Добавил(а): " + place.author_name, {class: "workspace-meta"}));
            if (place.in_fixed_list) card.append(item("span", "В списке", {class: "workspace-mark"}));
            cards.append(card);
        }
        return cards;
    }

    async function placeCard() {
        const path = api + "/places/" + encodeURIComponent(resource);
        const place = await request(path);
        const card = panel(link("К местам", base), item("h2", place.title));
        if (place.description) card.append(item("p", place.description, {class: "workspace-description"}));
        if (place.price !== null) card.append(item("p", price(place)));
        card.append(item("p", "Добавил(а): " + place.author_name));
        card.append(item("p", date(place.created_at.slice(0, 10))));
        if (place.can_edit) {
            card.append(row(link("Изменить", page("edit-place", place.id)), button("Удалить", () => {
                const dialog = confirmation(`Удалить место «${place.title}»?`, "Удалить", (control) =>
                    change(control, path, "DELETE", undefined, () => window.location.assign(base),
                        (error) => { dialog.close(); showMessage(notice, error.message); return true; }));
            })));
        }
        return card;
    }

    async function placeForm() {
        const editing = screen === "edit-place";
        const detail = api + "/places/" + encodeURIComponent(resource);
        const existing = editing ? await request(detail) : {};
        const form = item("form", undefined, {novalidate: ""});
        const refs = {};
        for (const [key, label, type] of [
            ["title", "Название", "text"], ["description", "Описание", "textarea"],
            ["price", `Цена за человека, ${symbols[trip.currency]}`, "text"],
        ]) {
            const id = "place-" + key;
            const field = item("div", undefined, {class: "field"});
            const input = item(type === "textarea" ? "textarea" : "input", undefined,
                {id, name: key, "aria-describedby": id + "-error"});
            if (key === "title") input.required = true;
            if (key === "price") input.inputMode = "numeric";
            if (key === "description") input.rows = 4;
            input.value = existing[key] ?? "";
            const error = item("p", "", {id: id + "-error", class: "error", hidden: ""});
            refs[key] = {input, error};
            field.append(item("label", label, {for: id}), input, error);
            form.append(field);
        }
        const save = item("button", "Сохранить", {type: "submit", class: "primary"});
        form.append(save);
        form.addEventListener("submit", (event) => {
            event.preventDefault();
            for (const {input, error} of Object.values(refs)) {
                input.removeAttribute("aria-invalid");
                showMessage(error, "");
            }
            const typedPrice = refs.price.input.value.trim();
            const values = {
                title: refs.title.input.value,
                description: refs.description.input.value || null,
                price: typedPrice ? (/^\d{1,8}$/.test(typedPrice) ? Number(typedPrice) : typedPrice) : null,
            };
            change(save, editing ? detail : api + "/places", editing ? "PATCH" : "POST", values,
                ({place}) => window.location.assign(editing ? page("place", place.id) : base),
                (failure) => {
                    let first;
                    for (const [key, message] of Object.entries(failure.fields ?? {})) {
                        if (!refs[key]) continue;
                        const {input, error} = refs[key];
                        input.setAttribute("aria-invalid", "true");
                        showMessage(error, message);
                        first ??= input;
                    }
                    first?.focus();
                    return Boolean(first);
                }, async () => {
                    if (editing) return load();
                    content.replaceChildren(link("К местам", base));
                    try { await request(api + "/places"); } catch { /* The next action opens a fresh list. */ }
                });
        });
        return panel(link("К местам", editing ? page("place", resource) : base),
            item("h2", editing ? "Редактировать место" : "Добавить место"), form);
    }

    async function costPanel() {
        const cost = await request(api + "/cost");
        const summary = panel(item("h2", "Стоимость"),
            item("p", "На человека: " + money(cost.per_person, cost.currency)),
            item("p", "На группу: " + money(cost.per_group, cost.currency)),
            item("p", "Участников: " + cost.participant_count),
            item("p", "Считаем: " + (cost.basis === "fixed" ? "по зафиксированному списку" : "по всем местам")));
        if (cost.unpriced_count) summary.append(item("p", "Мест без цены: " + cost.unpriced_count));
        if (!cost.places.length) summary.append(item("p", "Мест пока нет — добавьте первое"));
        else {
            const entries = item("ul");
            for (const place of cost.places) entries.append(item("li", place.title + " · " + price(place)));
            summary.append(entries);
        }
        return summary;
    }

    function showPoll(poll, canStart) {
        const card = panel(item("h2", "Голосование"));
        if (!poll) card.append(item("p", "Голосований ещё не было"));
        else {
            const description = poll.status === "active"
                ? "Идёт · запущено " + dateFormat.format(new Date(poll.started_at))
                : "Голосование завершено";
            card.append(row(item("p", description), link("Результаты", page("results", poll.id))));
            if (trip.is_fixed) card.append(item("p", "Список зафиксирован — голоса менять нельзя"));
            if (!poll.places.length) card.append(item("p", "В голосовании не осталось мест"));
            for (const place of poll.places) {
                const path = api + "/polls/" + poll.id + "/places/" + place.place_id + "/my-vote";
                const voteButton = (choice, label, count) => {
                    const control = button(label + ": " + count, (clicked) =>
                        change(clicked, path, "PUT", {choice: place.my_choice === choice ? null : choice}, load),
                    {"aria-pressed": String(place.my_choice === choice)});
                    control.disabled = !poll.can_vote;
                    return control;
                };
                card.append(row(item("h3", place.title), row(
                    voteButton("for", "За", place.for_count),
                    voteButton("against", "Против", place.against_count),
                )));
            }
        }
        if (canStart) card.append(link("Запустить голосование", page("start"), true));
        return card;
    }

    async function pollsPanel() {
        const {poll, can_start: canStart} = await request(api + "/polls/latest");
        return showPoll(poll, canStart);
    }

    function selection(places, selected, locked) {
        const rows = item("div", undefined, {class: "workspace-stack"});
        for (const place of places) {
            const label = item("label");
            const box = item("input", undefined, {type: "checkbox", value: place.id});
            box.checked = selected.includes(place.id);
            box.disabled = locked;
            const totals = place.vote_totals;
            label.append(box, place.title + (totals ? ` · За: ${totals.for_count} · Против: ${totals.against_count}` : ""));
            rows.append(label);
        }
        return {
            rows,
            selectedIds: () => Array.from(rows.querySelectorAll("input:checked"), (box) => box.value),
        };
    }

    async function startPanel() {
        const card = panel(link("К голосованию", page("polls")), item("h2", "Запустить голосование"));
        if (!owner) {
            card.append(item("p", "Это может сделать только владелец поездки"));
            return card;
        }
        if (trip.is_fixed) {
            card.append(item("p", "Список зафиксирован — новое голосование запустить нельзя"));
            return card;
        }
        const {poll} = await request(api + "/polls/latest");
        if (poll?.status === "active") {
            card.append(item("p", "Голосование уже идёт"), link("Результаты", page("results", poll.id)));
            return card;
        }
        const {places} = await request(api + "/places");
        if (!places.length) {
            card.append(item("p", "Мест пока нет — добавьте первое"), link("К местам", base));
            return card;
        }
        const options = selection(places, [], false);
        card.append(options.rows, button("Запустить голосование", (clicked) => change(
            clicked, api + "/polls", "POST", {place_ids: options.selectedIds()},
            () => window.location.assign(page("polls")),
        ), {class: "primary"}));
        return card;
    }

    async function resultsPanel() {
        const path = api + "/polls/" + encodeURIComponent(resource);
        const {poll, voters_by_place: voters} = await request(path + "/results");
        const card = panel(link("К голосованию", page("polls")), item("h2", "Результаты"));
        if (poll.status === "closed") card.append(item("p", "Голосование завершено"));
        if (!poll.places.length) card.append(item("p", "В голосовании не осталось мест"));
        for (const place of poll.places) {
            card.append(item("h3", place.title), item("p", `За: ${place.for_count} · Против: ${place.against_count}`));
            const votes = voters[place.place_id];
            if (votes?.length) {
                const details = item("details");
                const people = item("ul");
                for (const vote of votes) people.append(item("li", vote.name + " — " + (vote.choice === "for" ? "за" : "против")));
                details.append(item("summary", "Кто голосовал"), people);
                card.append(details);
            }
        }
        if (poll.can_close) card.append(button("Завершить голосование", (clicked) =>
            change(clicked, path + "/close", "POST", undefined, load), {class: "primary"}));
        return card;
    }

    async function fixationPanel() {
        const path = api + "/fixation";
        const data = await request(path);
        const card = panel(link("К местам", base), item("h2", data.is_fixed ? "Зафиксированный список" : "Зафиксировать список"));
        if (!data.places.length) {
            card.append(item("p", "Мест пока нет — добавьте первое"));
            return card;
        }
        const options = selection(data.places, data.is_fixed ? data.fixed_ids : data.suggested_ids, data.is_fixed);
        if (!data.is_fixed) card.append(item("p", data.places.some((place) => place.vote_totals)
            ? "Отмечены места, где «за» больше, чем «против». Решение за вами."
            : "Голосований ещё не было. Отметьте места для списка"));
        card.append(options.rows);
        card.append(button(data.is_fixed ? "Снять фиксацию" : "Зафиксировать", (clicked) => change(
            clicked, path, data.is_fixed ? "DELETE" : "PUT",
            data.is_fixed ? undefined : {place_ids: options.selectedIds()},
            () => window.location.assign(base),
        ), {class: "primary"}));
        return card;
    }

    const screens = new Map([
        ["places", placeList], ["place", placeCard], ["add", placeForm], ["edit-place", placeForm],
        ["cost", costPanel], ["polls", pollsPanel], ["start", startPanel],
        ["results", resultsPanel], ["fixation", fixationPanel],
    ]);

    async function load() {
        const current = ++epoch;
        content.replaceChildren();
        retry.hidden = true;
        loading.hidden = false;
        showMessage(notice, "");
        try {
            const data = await request(api);
            if (current !== epoch) return;
            showTrip(data);
            const body = await (screens.get(screen) ?? placeList)();
            if (current === epoch) content.replaceChildren(body);
        } catch (error) {
            if (current !== epoch || redirected(error)) return;
            showMessage(notice, error.code ? error.message : "Не удалось загрузить. Проверьте интернет");
            retry.hidden = Boolean(error.code);
            if (error.code) content.replaceChildren(link("К местам", base));
        } finally {
            if (current === epoch) loading.hidden = true;
        }
    }

    retry.addEventListener("click", load);
    window.addEventListener("pagehide", (event) => {
        if (event.persisted) {
            epoch++;
            heading.hidden = true;
            content.replaceChildren();
        }
    });
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) load();
    });
    load();
}
