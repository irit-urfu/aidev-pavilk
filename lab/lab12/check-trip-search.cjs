const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');

const SEARCH_LABEL = 'Поиск по названию';
const EMPTY_TRIPS = 'У вас пока нет поездок';
const EMPTY_RESULTS = 'По вашему запросу ничего не найдено';
const TRIPS_API = '/api/v1/trips';
const TIMEOUT = 5000;
const VIEWPORT = { width: 360, height: 800 };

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

async function openHome(context) {
  const response = await context.request.get('/', { maxRedirects: 0 });
  assert.ok(response.status() >= 200 && response.status() < 400, `GET /: ${response.status()}`);
}

async function csrfHeaders(context, origin) {
  const token = (await context.cookies(origin)).find((cookie) => cookie.name === 'csrftoken');
  assert.ok(token?.value, 'Приложение выдало CSRF cookie csrftoken');
  return { 'X-CSRFToken': token.value, Origin: origin };
}

async function register(context, origin, email) {
  await openHome(context);
  const response = await context.request.post('/api/v1/account/register', {
    data: { email, password: `Test!${randomUUID()}`, name: 'Пользователь ДЗ 12' },
    headers: await csrfHeaders(context, origin),
    maxRedirects: 0,
  });
  assert.equal(response.status(), 201, 'Регистрация тестового аккаунта');
  await openHome(context);
}

async function createTrip(context, origin, title) {
  const response = await context.request.post(TRIPS_API, {
    data: { title },
    headers: await csrfHeaders(context, origin),
    maxRedirects: 0,
  });
  assert.equal(response.status(), 201, `Создание поездки «${title}»`);
  assert.equal((await response.json()).title, title, 'API вернул созданную поездку');
}

async function tripTitles(context) {
  const response = await context.request.get(TRIPS_API, { maxRedirects: 0 });
  assert.equal(response.status(), 200, 'API вернул список поездок');
  return (await response.json()).trips.map(({ title }) => title);
}

async function openTrips(context) {
  const page = await context.newPage();
  page.setDefaultTimeout(TIMEOUT);
  const response = await page.goto('/trips');
  assert.equal(response?.status(), 200, 'Страница поездок открылась');
  await page.getByText('Мои поездки', { exact: true }).first().waitFor({ state: 'visible' });
  return page;
}

function searchField(page) {
  return page.getByLabel(SEARCH_LABEL, { exact: true });
}

function tripCard(page, title) {
  return page.getByRole('link', { name: title });
}

async function expectCards(page, fixtureLinks, expectedTitles) {
  for (const [index, title] of expectedTitles.entries()) {
    await fixtureLinks.nth(index).and(tripCard(page, title)).waitFor({ state: 'visible' });
  }
  assert.equal(await fixtureLinks.count(), expectedTitles.length, 'Число видимых тестовых карточек');
}

async function expectNoHorizontalScroll(page) {
  const { viewportWidth, contentWidth } = await page.evaluate(() => ({
    viewportWidth: document.documentElement.clientWidth,
    contentWidth: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
  }));
  assert.equal(page.viewportSize().width, 360, 'Ширина viewport');
  assert.ok(contentWidth <= viewportWidth, `Горизонтальная прокрутка: ${contentWidth} > ${viewportWidth}`);
}

async function focusWithTab(page, field) {
  for (let step = 0; step < 60; step++) {
    await page.keyboard.press('Tab');
    if (await field.evaluate((element) => element === document.activeElement)) return;
  }
  assert.fail('До поля «Поиск по названию» можно дойти клавишей Tab');
}

async function clearWithKeyboard(page) {
  await page.keyboard.press('Home');
  await page.keyboard.press('Shift+End');
  await page.keyboard.press('Backspace');
}

async function expectNoSearchRequests(requests) {
  // Give a deferred request time to appear while each query is still active.
  await new Promise((resolve) => setTimeout(resolve, 750));
  assert.deepEqual(requests, [], 'Поиск работает без новых запросов к приложению');
}

async function checkTripSearch(browser, origin) {
  const contextOptions = { baseURL: origin, viewport: VIEWPORT };
  const owner = await browser.newContext(contextOptions);
  const other = await browser.newContext(contextOptions);
  const tag = randomUUID().slice(0, 12);
  const firstMatch = `Альфа ${tag} МАРшрут Север`;
  const nearMatch = `Бета ${tag} Маркер`;
  const archive = `Гамма ${tag} Архив`;
  const lastMatch = `Дельта ${tag} маршРУТ Юг`;
  const foreign = `Эпсилон ${tag} Маршрут Восток`;
  const fullList = [lastMatch, archive, nearMatch, firstMatch];
  const matches = [lastMatch, firstMatch];

  await register(owner, origin, `lab12-owner-${tag}@example.com`);
  await register(other, origin, `lab12-other-${tag}@example.com`);
  assert.deepEqual(await tripTitles(other), [], 'В новом аккаунте нет поездок');

  const emptyPage = await openTrips(other);
  await emptyPage.getByText(EMPTY_TRIPS, { exact: true }).waitFor({ state: 'visible' });
  assert.equal(await searchField(emptyPage).isVisible(), false, 'Поиск скрыт, пока поездок нет');
  await emptyPage.close();

  await createTrip(other, origin, foreign);
  assert.deepEqual(await tripTitles(other), [foreign], 'Чужая совпадающая поездка создана');
  for (const title of [...fullList].reverse()) await createTrip(owner, origin, title);
  assert.deepEqual(await tripTitles(owner), fullList, 'API возвращает свои поездки, новые сверху');

  const page = await openTrips(owner);
  const fixtureLinks = page.getByRole('link', { name: new RegExp(tag) });
  await expectCards(page, fixtureLinks, fullList);
  assert.equal(await tripCard(page, foreign).isVisible(), false, 'Чужой поездки нет в исходном списке');
  console.log('Два аккаунта заведены. Проверены пустой список и четыре карточки основного аккаунта.');

  const search = searchField(page);
  const visibleSearch = await search.waitFor({ state: 'visible', timeout: TIMEOUT }).then(
    () => true,
    (error) => {
      if (error.name === 'TimeoutError') return false;
      throw error;
    },
  );
  assert.ok(visibleSearch, 'В непустом списке доступно поле «Поиск по названию»');
  await expectNoHorizontalScroll(page);

  const requests = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    const appRequest = url.pathname.startsWith('/api/') ||
      ['document', 'fetch', 'xhr'].includes(request.resourceType());
    if (url.origin === origin && appRequest) requests.push(`${request.method()} ${url.pathname}${url.search}`);
  });

  await focusWithTab(page, search);
  await page.keyboard.type('  мАр');
  await expectCards(page, fixtureLinks, [lastMatch, nearMatch, firstMatch]);
  await expectNoSearchRequests(requests);

  await page.keyboard.type('ШрУт  ');
  assert.equal(await search.inputValue(), '  мАрШрУт  ', 'Введён запрос со смешанным регистром и пробелами');
  await expectCards(page, fixtureLinks, matches);
  assert.equal(await tripCard(page, foreign).isVisible(), false, 'Поиск не показывает чужую поездку');
  await expectNoHorizontalScroll(page);
  await expectNoSearchRequests(requests);

  await clearWithKeyboard(page);
  await page.keyboard.type('неизвестное название');
  const noResults = page.getByText(EMPTY_RESULTS, { exact: true });
  await noResults.waitFor({ state: 'visible' });
  await expectCards(page, fixtureLinks, []);
  assert.equal(await page.getByText(EMPTY_TRIPS, { exact: true }).isVisible(), false, 'Показано состояние поиска');
  assert.equal(await search.isEditable(), true, 'Поле остаётся доступным при нуле результатов');
  assert.equal(await search.evaluate((element) => element === document.activeElement), true, 'Фокус остаётся в поле');
  await expectNoHorizontalScroll(page);
  await expectNoSearchRequests(requests);

  await clearWithKeyboard(page);
  assert.equal(await search.inputValue(), '', 'Поле очищено клавишами');
  await expectCards(page, fixtureLinks, fullList);
  await noResults.waitFor({ state: 'hidden' });
  await expectNoHorizontalScroll(page);
  await expectNoSearchRequests(requests);
}

async function main() {
  const origin = localOrigin();
  const browserName = process.env.LAB12_BROWSER || 'chromium';
  assert.ok(['chromium', 'firefox'].includes(browserName), 'LAB12_BROWSER должен быть chromium или firefox');
  const playwright = require(process.env.LAB12_PLAYWRIGHT || 'playwright');
  const browser = await playwright[browserName].launch(browserName === 'chromium' ? { channel: 'chrome' } : {});
  try {
    await checkTripSearch(browser, origin);
    console.log('Проверки поиска поездок ДЗ 12 пройдены.');
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
