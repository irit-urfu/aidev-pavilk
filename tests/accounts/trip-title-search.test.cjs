const assert = require("node:assert/strict");
const {execFileSync} = require("node:child_process");
const {readFileSync} = require("node:fs");
const {setImmediate: settle} = require("node:timers/promises");
const {test} = require("node:test");
const {JSDOM} = require(process.env.LAB11_JSDOM || "jsdom");

const html = execFileSync(process.env.LAB11_PYTHON || "python3", [
    "-c",
    "import django; django.setup(); from django.template.loader import render_to_string; print(render_to_string('accounts/trips.html'))",
], {
    encoding: "utf8",
    env: {
        ...process.env,
        DJANGO_SETTINGS_MODULE: "config.settings",
        TRIP_PLANNER_SECRET_KEY: "local-template-test",
        TRIP_PLANNER_DEBUG: "1",
    },
});
const script = readFileSync("static/accounts/account.js", "utf8");
const trips = [
    {id: "1", title: "Тбилиси", role: "owner"},
    {id: "2", title: "Казань на выходные", role: "participant"},
    {id: "3", title: "Летняя Казань", role: "owner"},
];

async function mount(t, responses) {
    const dom = new JSDOM(html, {url: "http://localhost:8766/", runScripts: "outside-only"});
    const {document, Event} = dom.window;
    let requests = 0;
    t.after(() => dom.window.close());
    dom.window.fetch = async () => {
        const response = responses[requests++];
        assert.ok(response, "Unexpected request to the trip list API");
        return response;
    };
    dom.window.eval(script);
    await settle();
    return {
        document,
        requests: () => requests,
        titles() {
            const list = document.querySelector("[data-trip-items]");
            if (list.hidden) return [];
            return [...list.querySelectorAll("li:not([hidden]) a")].map(link => link.textContent);
        },
        enter(query) {
            const field = [...document.querySelectorAll("input")].find(input =>
                [...input.labels].some(label => label.textContent.trim() === "Поиск по названию")
            );
            assert.ok(field, "На странице «Мои поездки» доступно поле «Поиск по названию»");
            field.value = query;
            field.dispatchEvent(new Event("input", {bubbles: true}));
        },
    };
}

const success = trips => ({ok: true, status: 200, json: async () => ({trips})});

test("поиск по части названия игнорирует регистр и пробелы без повторного запроса", async t => {
    const page = await mount(t, [success(trips)]);
    assert.equal(page.titles().length, 3);
    page.enter("  каЗ  ");
    await settle();
    assert.deepEqual(page.titles(), ["Казань на выходные", "Летняя Казань"]);
    assert.equal(page.requests(), 1);
});

test("очистка и запрос только из пробелов возвращают исходный порядок", async t => {
    const page = await mount(t, [success(trips)]);
    for (const query of ["   ", ""]) {
        page.enter("Тбилиси");
        await settle();
        assert.deepEqual(page.titles(), ["Тбилиси"]);
        page.enter(query);
        await settle();
        assert.deepEqual(page.titles(), trips.map(trip => trip.title));
    }
});

test("отсутствие совпадений показывает отдельное сообщение", async t => {
    const page = await mount(t, [success(trips)]);
    page.enter("Прага");
    await settle();
    assert.deepEqual(page.titles(), []);
    const message = [...page.document.querySelectorAll("p, [role=status]")].find(
        element => element.textContent.trim() === "По вашему запросу ничего не найдено"
    );
    assert.ok(message);
    assert.equal(message.closest("[hidden]"), null);
    assert.equal(page.document.querySelector("[data-trip-empty]").hidden, true);
});

test("пустой исходный список сохраняет прежнее состояние", async t => {
    const page = await mount(t, [success([])]);
    assert.equal(page.document.querySelector("[data-trip-empty]").closest("[hidden]"), null);
    assert.deepEqual(page.titles(), []);
});

test("после ошибки загрузки можно повторить запрос и получить поездки", async t => {
    const page = await mount(t, [{ok: false, status: 503}, success(trips)]);
    assert.equal(page.document.querySelector("[data-trip-error]").closest("[hidden]"), null);
    page.document.querySelector("[data-trip-retry]").click();
    await settle();
    assert.equal(page.document.querySelector("[data-trip-error]").hidden, true);
    assert.deepEqual(page.titles(), trips.map(trip => trip.title));
    assert.equal(page.requests(), 2);
});
