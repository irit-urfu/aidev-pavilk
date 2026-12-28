const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');

const TRIPS_API = '/api/v1/trips';
const SEARCH_LABEL = 'Поиск по названию';
const TIMEOUT = 5000;

function localOrigin() {
  assert.ok(process.env.LAB12_ORIGIN, 'Укажите LAB12_ORIGIN для локального приложения');
  const url = new URL(process.env.LAB12_ORIGIN);
  assert.ok(
    ['http:', 'https:'].includes(url.protocol) &&
      ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) &&
      url.pathname === '/' && !url.search && !url.hash && !url.username && !url.password,
    'LAB12_ORIGIN должен быть HTTP(S)-адресом на loopback без пути и параметров',
  );
  return url.origin;
}

async function csrfHeaders(context, origin) {
  const response = await context.request.get('/', { maxRedirects: 0 });
  assert.ok(response.status() >= 200 && response.status() < 400, `GET /: ${response.status()}`);
  const token = (await context.cookies(origin)).find((cookie) => cookie.name === 'csrftoken');
  assert.ok(token?.value, 'Приложение выдало CSRF cookie csrftoken');
  return { 'X-CSRFToken': token.value, Origin: origin };
}

async function createFixtures(context, origin, tag, titles) {
  const registration = await context.request.post('/api/v1/account/register', {
    data: {
      email: `lab12-unicode-${tag}@example.com`,
      password: `Test!${randomUUID()}`,
      name: 'Пользователь ДЗ 12',
    },
    headers: await csrfHeaders(context, origin),
    maxRedirects: 0,
  });
  assert.equal(registration.status(), 201, 'Регистрация тестового аккаунта');

  const headers = await csrfHeaders(context, origin);
  for (const title of titles) {
    const response = await context.request.post(TRIPS_API, {
      data: { title }, headers, maxRedirects: 0,
    });
    assert.equal(response.status(), 201, `Создание поездки «${title}»`);
    assert.equal((await response.json()).title, title, 'API вернул созданную поездку');
  }
}

function tripCard(page, title) {
  return page.getByRole('link', { name: title });
}

async function matches(page, fixturePattern, expectedTitles, description) {
  const fixtureLinks = page.getByRole('link', { name: fixturePattern });
  for (const [index, title] of expectedTitles.entries()) {
    const card = fixtureLinks.nth(index).and(tripCard(page, title));
    const visible = await card.waitFor({ state: 'visible' }).then(
      () => true,
      (error) => {
        if (error.name === 'TimeoutError') return false;
        throw error;
      },
    );
    assert.ok(visible, `${description}. Ожидалась карточка «${title}» на позиции ${index + 1}`);
  }
  assert.equal(await fixtureLinks.count(), expectedTitles.length, description);
}

async function checkDelayedList(context, origin, fixturePattern, fullList) {
  const page = await context.newPage();
  page.setDefaultTimeout(TIMEOUT);
  let markRequestStarted;
  let releaseRequest;
  const requestStarted = new Promise((resolve) => { markRequestStarted = resolve; });
  const requestReleased = new Promise((resolve) => { releaseRequest = resolve; });

  await page.route(
    (url) => url.origin === origin && url.pathname.replace(/\/$/, '') === TRIPS_API,
    async (route) => {
      if (route.request().method() === 'GET') {
        markRequestStarted('request');
        await requestReleased;
      }
      await route.continue();
    },
  );

  try {
    const response = await page.goto('/trips', { waitUntil: 'commit' });
    assert.equal(response?.status(), 200, 'Страница поездок открылась');
    const initialCard = tripCard(page, fullList[0]);
    const first = await Promise.race([
      requestStarted,
      initialCard.waitFor({ state: 'visible' }).then(() => 'card'),
    ]);
    if (first === 'card') {
      console.log('Проверка задержки пропущена: карточки появились до браузерного GET списка.');
      return;
    }

    assert.equal(await initialCard.isVisible(), false, 'Список ждёт ответа на GET поездок');
    releaseRequest();
    await matches(page, fixturePattern, fullList, 'Поездки появились после задержанного ответа');

    const search = page.getByLabel(SEARCH_LABEL, { exact: true });
    await search.fill('Σ');
    await matches(page, fixturePattern, ['ΟΣ'], 'Поиск доступен после задержанного ответа');
    console.log('Поиск проверен после задержки браузерного GET списка.');
  } finally {
    releaseRequest();
    await page.close();
  }
}

async function checkUnicodeSearch(browser, origin) {
  const context = await browser.newContext({ baseURL: origin, viewport: { width: 360, height: 800 } });
  const tag = randomUUID().slice(0, 12);
  const greek = 'ΟΣ';
  const literal = `Карта ${tag} (.)`;
  const similar = `Карта ${tag} (x)`;
  const fixturePattern = new RegExp(`${greek}|${tag}`);
  const fullList = [similar, literal, greek];
  await createFixtures(context, origin, tag, [...fullList].reverse());

  const page = await context.newPage();
  page.setDefaultTimeout(TIMEOUT);
  const response = await page.goto('/trips');
  assert.equal(response?.status(), 200, 'Страница поездок открылась');
  await matches(page, fixturePattern, fullList, 'На странице видны три исходные карточки');
  console.log('Аккаунт создан. Три исходные карточки видны.');

  const search = page.getByLabel(SEARCH_LABEL, { exact: true });
  await search.fill('Σ');
  await matches(page, fixturePattern, [greek], 'Запрос «Σ» находит название «ΟΣ» без учёта регистра');

  await search.fill('(');
  await matches(page, fixturePattern, [similar, literal], 'Открывающая скобка трактуется буквально');
  await search.fill('.');
  await matches(page, fixturePattern, [literal], 'Точка трактуется буквально');
  await search.fill('(.)');
  await matches(page, fixturePattern, [literal], 'Запрос «(.)» ищется как буквальная подстрока');

  const card = tripCard(page, literal);
  const href = await card.getAttribute('href');
  assert.ok(href, 'Найденная карточка содержит ссылку');
  const target = new URL(href, page.url());
  assert.equal(target.origin, origin, 'Карточка ведёт на страницу локального приложения');
  assert.notEqual(target.pathname, new URL(page.url()).pathname, 'Карточка ведёт со списка на страницу поездки');
  await Promise.all([
    page.waitForURL((url) => url.origin === target.origin && url.pathname === target.pathname),
    card.click(),
  ]);

  await checkDelayedList(context, origin, fixturePattern, fullList);
}

async function main() {
  const origin = localOrigin();
  const browserName = process.env.LAB12_BROWSER || 'chromium';
  assert.ok(['chromium', 'firefox'].includes(browserName), 'LAB12_BROWSER должен быть chromium или firefox');
  const playwright = require(process.env.LAB12_PLAYWRIGHT || 'playwright');
  const browser = await playwright[browserName].launch(browserName === 'chromium' ? { channel: 'chrome' } : {});
  try {
    await checkUnicodeSearch(browser, origin);
    console.log('Проверки Unicode-поиска поездок ДЗ 12 пройдены.');
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
