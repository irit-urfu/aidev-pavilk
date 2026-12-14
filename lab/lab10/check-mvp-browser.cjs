const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {randomUUID} = require("node:crypto");
const {once} = require("node:events");
const net = require("node:net");
const path = require("node:path");
const {setTimeout: delay} = require("node:timers/promises");
const {chromium, firefox} = require(process.env.LAB10_PLAYWRIGHT || "playwright");

const password = "smoke-" + randomUUID();
const text = (p, t) => p.getByText(t, {exact: true});
const link = (p, t) => p.getByRole("link", {name: t, exact: true});
const button = (p, t) => p.getByRole("button", {name: t, exact: true});
const heading = (p, t) => p.getByRole("heading", {name: t, exact: true});
const contents = (p) => p.locator("[data-workspace-content]");

async function signup(p, name) {
    await p.getByLabel("Почта").fill(randomUUID() + "@example.test");
    await p.getByLabel("Пароль").fill(password);
    await p.getByLabel("Имя").fill(name);
    await button(p, "Зарегистрироваться").click();
}

async function addPlace(p, title, amount) {
    await link(p, "Добавить место").click();
    await p.getByLabel("Название").fill(title);
    if (amount !== null) await p.getByLabel(/Цена за человека/).fill(String(amount));
    await button(p, "Сохранить").click();
    await contents(p).getByRole("link", {name: title, exact: true}).waitFor();
}

async function go(p, label) {
    await p.locator(".workspace-tabs").getByRole("link", {name: label, exact: true}).click();
}

async function run(engine, options, name, origin) {
    const browser = await engine.launch(options);
    async function page() {
        const context = await browser.newContext({viewport: {width: 360, height: 820}, ignoreHTTPSErrors: true});
        const page = await context.newPage();
        page.setDefaultTimeout(9000);
        return page;
    }
    try {
        const owner = await page();
        await owner.goto(origin + "/?mode=register");
        await signup(owner, "Анна");
        const newTripPath = await link(owner, "Новая поездка").getAttribute("href");
        let releaseFormScript;
        const scriptHeld = new Promise(resolve => { releaseFormScript = resolve; });
        await owner.route("**/static/trips/form.js", async route => {
            await scriptHeld;
            await route.continue();
        });
        try {
            await owner.goto(new URL(newTripPath, origin).href, {waitUntil: "commit"});
            const save = button(owner, "Сохранить");
            await save.waitFor({state: "visible"});
            assert.equal(await save.isDisabled(), true, "TRIP_SUBMIT_MUST_WAIT_FOR_JS");
        } finally {
            releaseFormScript();
        }
        await owner.waitForLoadState("domcontentloaded");
        await owner.unroute("**/static/trips/form.js");
        await owner.getByLabel("Название").fill("Казань");
        await owner.getByLabel("Дата начала").fill("2026-12-01");
        await owner.getByLabel("Дата окончания").fill("2026-12-05");
        const firstSave = owner.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/v1/trips");


        await button(owner, "Сохранить").click();
        const result = await firstSave;
        assert.ok(result.ok(), "Create trip HTTP " + result.status());
        await link(owner, "Казань").click();
        const trip = owner.url();
        await contents(owner).getByText("Мест пока нет — добавьте первое", {exact: true}).waitFor();
        await go(owner, "Участники");
        const response = owner.waitForResponse((r) => r.url().endsWith("/invitation") && r.ok());
        await button(owner, "Скопировать ссылку").click();
        const {invite_url: invite} = await (await response).json();
        await text(owner, "Ссылка скопирована").waitFor();
        const member = await page();
        await member.goto(invite);
        await link(member, "Зарегистрироваться").click();
        await signup(member, "Борис");
        await member.waitForURL(trip);
        await text(member, "Список не зафиксирован").waitFor(); // UNFIXED_STATUS
        const vera = await page();
        await vera.goto(invite);
        await link(vera, "Зарегистрироваться").click();
        await signup(vera, "Вера");
        await vera.waitForURL(trip);

        await go(owner, "Места");
        await link(owner, "Добавить место").click();
        await button(owner, "Сохранить").click();
        await text(owner, "Укажите название").waitFor();
        await owner.getByLabel("Название").fill("Кремль");
        await owner.getByLabel(/Цена за человека/).fill("500");
        await button(owner, "Сохранить").click();
        await contents(owner).getByRole("link", {name: "Кремль", exact: true}).waitFor();
        await addPlace(member, "Музей ИЗО", 1000);
        await addPlace(vera, "Кафе", null);
        await owner.reload();
        await contents(owner).getByRole("link", {name: "Кафе", exact: true}).waitFor();
        await contents(owner).getByRole("link", {name: "Кафе", exact: true}).click();
        await heading(owner, "Кафе").waitFor();
        assert.equal(await contents(owner).getByText("Без цены", {exact: true}).count(), 0, "EMPTY_PRICE_CARD");
        await member.goto(trip);
        await addPlace(member, "Бесплатно", 0);
        await contents(member).getByRole("link", {name: "Бесплатно", exact: true}).click();
        await heading(member, "Бесплатно").waitFor();
        assert.equal(await contents(member).getByText("0 ₽", {exact: true}).count(), 1, "ZERO_PRICE_CARD");
        await button(member, "Удалить").click();
        await member.getByRole("dialog").getByRole("button", {name: "Удалить", exact: true}).click();
        await member.waitForURL(trip);
        await go(owner, "Стоимость");
        await contents(owner).getByText(/На группу: 4\s500 ₽/).waitFor();
        await text(owner, "Мест без цены: 1").waitFor();

        await member.goto(trip);
        await contents(member).getByRole("link", {name: "Музей ИЗО", exact: true}).click();
        await link(member, "Изменить").click();
        await member.getByLabel(/Цена за человека/).fill("800");
        await button(member, "Сохранить").click();
        await text(member, "800 ₽").waitFor();
        await button(member, "Удалить").click();
        await button(member, "Отмена").click();
        await heading(member, "Музей ИЗО").waitFor();
        await owner.reload();
        await contents(owner).getByText(/На группу: 3\s900 ₽/).waitFor();

        await go(owner, "Голосование");
        await link(owner, "Запустить голосование").click();
        await owner.getByRole("checkbox", {name: "Кремль"}).check();
        await owner.getByRole("checkbox", {name: "Музей ИЗО"}).check();
        await button(owner, "Запустить голосование").click();
        await link(owner, "Результаты").waitFor();
        await go(member, "Голосование");
        const kremlinVote = member.locator(".workspace-line").filter({has: heading(member, "Кремль")});
        let votes = 0;
        await member.route("**/my-vote", async (route) => {
            votes++;
            const response = await route.fetch();
            assert.equal(response.status(), 200);
            return route.abort();
        });
        await kremlinVote.getByRole("button", {name: "За: 0", exact: true}).click();
        await kremlinVote.locator('button[aria-pressed="true"]').waitFor();
        assert.equal(votes, 1);
        await member.unroute("**/my-vote");
        await kremlinVote.getByRole("button", {name: "Против: 0", exact: true}).click();
        await kremlinVote.getByRole("button", {name: "Против: 1", exact: true}).waitFor();
        await kremlinVote.getByRole("button", {name: "За: 0", exact: true}).click();
        await kremlinVote.getByRole("button", {name: "За: 1", exact: true}).waitFor();

        await owner.reload();
        await link(owner, "Результаты").click();
        await text(owner, "За: 1 · Против: 0").waitFor();
        await text(owner, "Кто голосовал").click();
        await text(owner, "Борис — за").waitFor();
        await button(owner, "Завершить голосование").click();
        await text(owner, "Голосование завершено").waitFor();
        await go(owner, "Места");
        await link(owner, "Зафиксировать список").click();
        const recommended = owner.getByRole("checkbox", {name: /Кремль/});
        await recommended.waitFor();
        assert.equal(await recommended.isChecked(), true);
        await owner.getByRole("checkbox", {name: /Кафе/}).check();
        await button(owner, "Зафиксировать").click();
        await text(owner, "Список зафиксирован").waitFor();
        await go(owner, "Стоимость");
        await contents(owner).getByText(/На группу: 1\s500 ₽/).waitFor();
        await go(vera, "Участники");
        await button(vera, "Выйти из поездки").click();
        await vera.getByRole("dialog").getByRole("button", {name: "Выйти", exact: true}).click();
        await vera.waitForURL(origin + "/trips");
        await owner.reload();
        await contents(owner).getByText(/На группу: 1\s000 ₽/).waitFor();
        await go(owner, "Места");
        await link(owner, "Зафиксированный список").click();
        const unfix = owner.waitForResponse(r => r.request().method() === "DELETE" && new URL(r.url()).pathname.endsWith("/fixation"));
        await button(owner, "Снять фиксацию").click();
        const unfixResult = await unfix;
        assert.ok(unfixResult.ok(), "Unfix HTTP " + unfixResult.status());
        await owner.waitForURL(trip);
        await link(owner, "Зафиксировать список").waitFor();
        await go(owner, "Стоимость");
        await contents(owner).getByText(/На группу: 2\s600 ₽/).waitFor();
        assert.equal(await owner.evaluate(() => document.documentElement.scrollWidth), 360);

        await go(owner, "Места");
        await link(owner, "Редактировать поездку").click();
        await button(owner, "Удалить поездку").click();
        await button(owner, "Отмена").click();
        assert.equal(await owner.getByLabel("Название").inputValue(), "Казань");
        await button(owner, "Удалить поездку").click();
        await owner.getByRole("dialog").getByRole("button", {name: "Удалить", exact: true}).click();
        await owner.waitForURL(origin + "/trips");
        await text(owner, "У вас пока нет поездок").waitFor();
        await member.goto(trip);
        await heading(member, "У вас нет доступа к поездке").waitFor();
        assert.equal((await vera.goto(invite)).status(), 404);
        await heading(vera, "Поездка не найдена").waitFor();
        console.log(`OK ${name} ${browser.version()}: С-1–С-7, 360 px, голос после сбоя, пересчёт в другом сеансе, каскад`);
    } finally {
        await browser.close();
    }
}

async function main() {
    let origin = process.env.LAB10_EXISTING_ORIGIN;
    let server, stop;
    if (!origin) {
        const socket = net.createServer().listen(0, "127.0.0.1");
        await once(socket, "listening");
        origin = "http://127.0.0.1:" + socket.address().port;
        await new Promise((resolve) => socket.close(resolve));
        const python = path.join(process.cwd(), ".venv", "Scripts", "python.exe");
        server = spawn(python, ["manage.py", "runserver", origin.slice(7), "--noreload"], {
            windowsHide: true, stdio: "ignore",
        });
        stop = once(server, "exit");
    }
    try {
        let ready = false;
        for (let i = 0; i < 45 && !ready; i++) {
            try { ready = (await fetch(origin)).ok; } catch { /* Startup. */ }
            if (!ready) await delay(150);
        }
        assert.ok(ready, "Workspace is not reachable");
        await run(chromium, {channel: "chrome"}, "Chrome", origin);
        await run(firefox, {}, "Firefox", origin);
    } finally {
        if (server) {
            server.kill();
            await stop;
        }
    }
}

main().catch((error) => {
    console.error(String(error.stack ?? error).replace(/[A-Za-z0-9_-]{43}(?=[/?&"\s]|$)/g, "[redacted]"));
    process.exitCode = 1;
});
