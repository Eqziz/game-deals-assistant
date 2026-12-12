"use strict";

const copy = {
  privacy: ["Конфиденциальность", "Privacy policy"],
  terms: ["Условия использования", "Terms of use"],
  skip: ["К содержанию", "Skip to content"],
  login: ["Войти через Google", "Sign in with Google"],
  logout: ["Выйти", "Sign out"],
  catalog: ["Каталог", "Catalog"],
  favorites: ["Избранное", "Favorites"],
  library: ["Библиотека", "Library"],
  profiles: ["Мои профили", "My profiles"],
  connect: ["Подключить", "Connect"],
  reconnect: ["Переподключить", "Reconnect"],
  verify: ["Подтвердить", "Verify"],
  verifyRequired: ["Требует подтверждения", "Verification required"],
  connected: ["Подключено", "Connected"],
  disconnected: ["Не подключено", "Not connected"],
  providerUnavailable: ["Подключение временно недоступно", "Connection currently unavailable"],
  connectionFailed: ["Подключение не завершено. Попробуйте ещё раз.", "Connection was not completed. Please try again."],
  connectionSuccess: ["Игровой профиль подключён и синхронизирован", "Gaming profile connected and synced"],
  partial: ["Временно недоступны", "Temporarily unavailable"],
  pageEmpty: ["На этой странице подходящих предложений нет.", "No matching deals on this page."],
  unlink: ["Отвязать", "Unlink"],
  deals: ["Скидки на игры", "Game deals"],
  region: ["Регион и валюта", "Region & currency"],
  close: ["Закрыть", "Dismiss"],
  search: ["Поиск по названию", "Search games by title"],
  store: ["Магазин", "Store"],
  allStores: ["Все магазины", "All stores"],
  filters: ["Фильтры", "Filters"],
  find: ["Найти", "Search"],
  min: ["Скидка от, %", "Min. discount, %"],
  max: ["Скидка до, %", "Max. discount, %"],
  hideOwned: ["Скрыть купленные", "Hide owned games"],
  reset: ["Сбросить", "Reset filters"],
  all: ["Все скидки", "All deals"],
  under5: ["До $5", "Up to $5"],
  free: ["Бесплатно", "Free"],
  sort: ["Сортировка", "Sort"],
  byDiscount: ["По скидке", "Highest discount"],
  low: ["Сначала дешевле", "Lowest price"],
  high: ["Сначала дороже", "Highest price"],
  rating: ["По рейтингу", "Deal rating"],
  byTitle: ["По названию", "Title"],
  byStore: ["По магазину", "Store"],
  more: ["Показать ещё", "Load more"],
  librarySearch: ["Поиск в библиотеке", "Search library"],
  platform: ["Платформа", "Platform"],
  platforms: ["Все платформы", "All platforms"],
  syncNow: ["Синхронизировать", "Sync library"],
  syncing: ["Синхронизация с игровыми платформами…", "Syncing with gaming platforms…"],
  librarySynced: ["Библиотека синхронизирована", "Library synchronized"],
  lastSync: ["Обновлено", "Last synced"],
  syncedGames: ["Игр", "Games"],
  linkedPlatforms: ["Платформ", "Platforms"],
  connectToSync: [
    "Подключите игровые профили, чтобы игры со всех платформ появлялись и обновлялись здесь автоматически.",
    "Connect your gaming profiles so games across your platforms appear and sync here automatically.",
  ],
  platformNotConnected: [
    "Эта платформа ещё не подключена. Привяжите профиль, чтобы видеть игры здесь.",
    "This platform isn’t connected yet. Link your profile to see its games here.",
  ],
  syncErrorPrivacy: [
    "Библиотека скрыта настройками приватности профиля.",
    "Game library is hidden by profile privacy settings.",
  ],
  syncErrorAuth: [
    "Доступ истёк. Переподключите профиль для синхронизации.",
    "Authorization expired. Reconnect this profile to sync.",
  ],
  syncErrorUnavailable: [
    "Платформа временно недоступна.",
    "Platform is temporarily unavailable.",
  ],
  target: ["Желаемая цена", "Target price"],
  targetUSD: ["Желаемая цена, USD", "Target price, USD"],
  cancel: ["Отмена", "Cancel"],
  save: ["Сохранить", "Save"],
  profileDialogTitle: ["Подключить игровой профиль", "Connect gaming profile"],
  profileIdentifier: ["Ник, ID или ссылка на профиль", "Username, ID, or profile URL"],
  profileHint: [
    "Укажите ваш ник, ID или ссылку на публичный профиль на этой площадке.",
    "Enter your username, ID, or public profile URL on this platform.",
  ],
  saveFavorite: ["В избранное", "Save favorite"],
  removeFavorite: ["Убрать из избранного", "Remove favorite"],
  remove: ["Удалить", "Remove"],
  open: ["В магазин", "Visit store"],
  guest: [
    "Войдите, чтобы открыть этот раздел.",
    "Sign in to open this section.",
  ],
  busy: ["Загрузка…", "Loading…"],
  failed: ["Не удалось загрузить данные.", "Couldn’t load this data."],
  actionFailed: [
    "Не удалось выполнить действие. Попробуйте ещё раз.",
    "The action failed. Please try again.",
  ],
  retry: ["Повторить", "Try again"],
  emptyDeals: [
    "По этим фильтрам скидок не найдено.",
    "No deals match these filters.",
  ],
  emptyFav: [
    "Здесь появятся игры, которые вы сохраните в каталоге.",
    "Games you save in the catalog will appear here.",
  ],
  emptyLib: [
    "На подключённых платформах пока не найдено игр.",
    "No games found on your connected platforms yet.",
  ],
  noMatch: ["Игры не найдены.", "No matching games."],
  count: ["Предложений", "Deals"],
  owned: ["В библиотеке", "Owned"],
  currentPrice: ["Текущая цена", "Current price"],
  reached: ["Цена достигнута", "Target reached"],
  saved: ["Сохранено", "Saved"],
  removed: ["Удалено", "Removed"],
  imported: ["Синхронизировано игр", "Games synced"],
  hours: ["ч", "hrs"],
  other: ["Другая", "Other"],
  unavailable: [
    "Вход через Google временно недоступен.",
    "Google sign-in is temporarily unavailable.",
  ],
  authFailed: [
    "Вход не завершён. Попробуйте ещё раз.",
    "Sign-in wasn’t completed. Please try again.",
  ],
  invalidRange: [
    "Минимальная скидка должна быть не больше максимальной.",
    "Minimum discount must be less than or equal to maximum discount.",
  ],
  unavailableDeal: [
    "Предложение больше недоступно.",
    "This deal is no longer available.",
  ],
  session: [
    "Сессия завершена. Войдите снова.",
    "Your session has ended. Please sign in again.",
  ],
  serviceError: [
    "Сервис сейчас недоступен. Попробуйте позже.",
    "Service is currently unavailable. Please try again later.",
  ],
  untitled: ["Без названия", "Untitled"],
  lang: ["Switch to English", "Переключить на русский"],
  priceUnavailable: ["Цена недоступна", "Price unavailable"],
  historicalLow: ["Исторический минимум", "Historical low"],
  falseDiscount: ["Ложная скидка", "Inflated base price"],
  falseDiscountHint: [
    "Базовая цена была повышена перед скидкой",
    "Base price was raised before the discount",
  ],
  priceHistory: ["История цен", "Price history"],
  singlePointNotice: [
    "Зафиксирована только одна точка наблюдения — динамика цен ещё не накоплена.",
    "Only one price observation recorded — no trend history yet.",
  ],
  noHistoryPoints: [
    "История цен для этого товара и региона пока не накоплена.",
    "No price history recorded for this item and region yet.",
  ],
  observedAt: ["Наблюдение", "Observed"],
  regularPrice: ["Обычная цена", "Regular price"],
  finalPrice: ["Итоговая цена", "Final price"],
  discountLabel: ["Скидка", "Discount"],
  untilNow: ["сейчас", "current"],
  targetCannotSaveMissing: [
    "Нельзя сохранить или отслеживать игру без цены.",
    "Cannot save or track a game without a price.",
  ],
  telegramTitle: ["Уведомления в Telegram", "Telegram alerts"],
  telegramHint: [
    "Получайте уведомления в Telegram, когда цена игры из избранного опустится ниже желаемой.",
    "Get notified in Telegram when a favorite game drops below your target price.",
  ],
  telegramConnect: ["Подключить Telegram", "Connect Telegram"],
  telegramCheckLink: ["Проверить привязку", "Check link"],
  telegramRunCheck: ["Проверить цены сейчас", "Check prices now"],
  telegramOpenBot: ["Открыть бота в Telegram", "Open Telegram bot"],
  telegramCommandHint: [
    "Отправьте боту команду:",
    "Send this command to the bot:",
  ],
  telegramWebhookActive: [
    "Отправьте /start боту в Telegram — привязка завершится автоматически через webhook.",
    "Send /start to the Telegram bot — linking completes automatically via webhook.",
  ],
  telegramNotLinkedYet: [
    "Привязка ещё не подтверждена. Отправьте команду боту и проверьте снова.",
    "Link not confirmed yet. Send the command to the bot and check again.",
  ],
  telegramCheckedSummary: ["Проверка цен завершена", "Price check complete"],
  telegramCheckedCount: ["Проверено", "Checked"],
  telegramSentCount: ["Отправлено", "Sent"],
  telegramStaleCount: ["Отменено (устарела)", "Cancelled (stale)"],
};

const $ = (id) => document.getElementById(id);
const read = (storage, key) => {
  try {
    return storage.getItem(key);
  } catch {
    return null;
  }
};
const write = (storage, key, value) => {
  try {
    if (value === null) storage.removeItem(key);
    else storage.setItem(key, value);
  } catch {
    /* Storage may be disabled. */
  }
};
const REGION_CURRENCY = { US: "USD", KZ: "KZT" };
const normalizeRegion = (val) => (val === "KZ" ? "KZ" : "US");

let language = read(localStorage, "language") === "en" ? "en" : "ru";
const t = (key) => copy[key][language === "ru" ? 0 : 1];
const price = (number, currency = state?.currency || "USD") => {
  if (number == null || number === "" || Number.isNaN(Number(number))) {
    return t("priceUnavailable");
  }
  return new Intl.NumberFormat(language, {
    style: "currency",
    currency: currency || "USD",
    currencyDisplay: "narrowSymbol",
  }).format(Number(number));
};

const platforms = {
  steam: "Steam",
  gog: "GOG",
  epic: "Epic Games",
  xbox: "Xbox",
  battlenet: "Battle.net",
  itch: "itch.io",
  ea: "EA",
  ubisoft: "Ubisoft Connect",
  playstation: "PlayStation Network",
  nintendo: "Nintendo Switch",
};

const icons = {
  favorite: "M6 3.5h12v17L12 17l-6 3.5z",
  target:
    "M12 3v2m0 14v2M3 12h2m14 0h2M19 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0z M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0z",
  remove: "M4 7h16M9 7V4h6v3m-9 0 1 13h10l1-13M10 10v7m4-7v7",
};

const platformIcons = {
  "": [
    "M4 4h6v6H4z",
    "M14 4h6v6h-6z",
    "M4 14h6v6H4z",
    "M14 14h6v6h-6z",
  ],
  steam: [
    "M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2z",
    "M15 9a3 3 0 1 1-3-3 3 3 0 0 1 3 3z",
    "M3 13l5.2 2.2a2.5 2.5 0 1 0 3.3-1.2L13 11",
  ],
  gog: [
    "M12 3a9 9 0 1 0 9 9 9 9 0 0 0-9-9z",
    "M8.5 12a3.5 3.5 0 0 1 6-2.4",
    "M15.5 12a3.5 3.5 0 0 1-6 2.4",
  ],
  epic: [
    "M5 3h14v13l-7 5-7-5V3z",
    "M9 8h6M9 12h5M9 15h6",
  ],
  xbox: [
    "M12 3a9 9 0 1 0 9 9 9 9 0 0 0-9-9z",
    "M7.5 7.5l9 9M16.5 7.5l-9 9",
  ],
  battlenet: [
    "M12 12m-2.5 0a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0",
    "M4 12c2.5-5 13.5-5 16 0",
    "M12 4c5 2.5 5 13.5 0 16",
    "M20 12c-2.5 5-13.5 5-16 0",
  ],
  itch: [
    "M4 7l2-3h12l2 3v3a2 2 0 0 1-4 0 2 2 0 0 1-4 0 2 2 0 0 1-4 0 2 2 0 0 1-4 0V7z",
    "M6 12v7h12v-7",
    "M9 15h6",
  ],
  ea: [
    "M12 3a9 9 0 1 0 9 9 9 9 0 0 0-9-9z",
    "M7 10h4M7 12.5h3M7 15h4M13 15l2.5-5 2.5 5",
  ],
  ubisoft: [
    "M12 3a9 9 0 1 0 9 9",
    "M12 7a5 5 0 1 0 5 5 3 3 0 0 0-3-3 2 2 0 1 0 2 2",
  ],
  playstation: [
    "M12 4v16",
    "M12 4l5 2v6l-5-1.5",
    "M4 16l6-2M20 16l-6-2M7 18.5l10-3",
  ],
  nintendo: [
    "M4 6a3 3 0 0 1 3-3h3v18H7a3 3 0 0 1-3-3V6z",
    "M14 3h3a3 3 0 0 1 3 3v12a3 3 0 0 1-3 3h-3V3z",
    "M7 8.5v.1M17 14.5v.1",
  ],
};

function platformSvg(platform) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.7");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const paths = platformIcons[platform] || platformIcons[""];
  for (const d of paths) {
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

function platformLabel(platform) {
  return Object.hasOwn(platforms, platform)
    ? platforms[platform]
    : platform === "other"
      ? t("other")
      : platform;
}

function formatTimestamp(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(language, {
    dateStyle: "short",
    timeStyle: "short",
  }).format(date);
}

function syncErrorText(code) {
  if (code === "privacy") return t("syncErrorPrivacy");
  if (code === "auth_expired") return t("syncErrorAuth");
  if (code) return t("syncErrorUnavailable");
  return "";
}

function node(tag, cls, content) {
  const element = document.createElement(tag);
  if (cls) element.className = cls;
  if (content != null) element.textContent = content;
  return element;
}

function button(label, callback, icon) {
  const btn = node("button", "", icon ? null : label);
  btn.type = "button";
  btn.addEventListener("click", callback);
  if (icon) {
    btn.title = label;
    btn.setAttribute("aria-label", label);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.7");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute("d", icons[icon]);
    svg.append(path);
    btn.append(svg);
  }
  return btn;
}

function safeURL(raw) {
  if (typeof raw !== "string") return null;
  try {
    const url = new URL(raw);
    return ["http:", "https:"].includes(url.protocol) &&
      !url.username &&
      !url.password
      ? url.href
      : null;
  } catch {
    return null;
  }
}

const initialRegion = normalizeRegion(read(localStorage, "region"));
const state = {
  me: null,
  authStatus: "loading",
  tab: "deals",
  region: initialRegion,
  currency: REGION_CURRENCY[initialRegion],
  deals: [],
  next: null,
  load: "loading",
  append: false,
  preset: "all",
  query: null,
  favorites: [],
  library: [],
  accounts: [],
  providers: [],
  providerStatus: "idle",
  telegram: null,
  telegramStatus: "idle",
  telegramLink: null,
  telegramFeedback: "",
  telegramError: false,
  pages: new Map(),
  requestPage: 0,
  favoriteStatus: "idle",
  libraryStatus: "idle",
  accountStatus: "idle",
  libraryPlatform: "",
  syncing: false,
};

let requestId = 0,
  personalVersion = 0,
  requestController,
  searchTimer,
  toastTimer,
  dialogDeal,
  targetOpener,
  dialogPlatform,
  profileOpener,
  historyOpener;

const AUTO_SYNC_STALE_MS = 60_000;
const AUTO_SYNC_POLL_MS = 300_000;

const personalRequests = { favorites: 0, library: 0, accounts: 0, providers: 0, telegram: 0 };
const personalResources = {
  favorites: ["/api/favorites", "favoriteStatus"],
  library: ["/api/owned-games", "libraryStatus"],
  accounts: ["/api/accounts", "accountStatus"],
  providers: ["/api/accounts/providers", "providerStatus"],
  telegram: ["/api/notifications/telegram", "telegramStatus"],
};

function toMinorUnits(value) {
  if (value == null || value === "") return null;
  const num = Number(value);
  if (!Number.isFinite(num) || num < 0) return null;
  return Math.round(num * 100);
}

function dealRegion(deal) {
  return normalizeRegion(deal?.region || state.region);
}

function dealCurrency(deal) {
  return deal?.currency || REGION_CURRENCY[dealRegion(deal)] || state.currency || "USD";
}

function dealSaleMinor(deal) {
  if (deal?.sale_price_minor != null) return Number(deal.sale_price_minor);
  if (deal?.sale_price != null && deal.sale_price !== "") return toMinorUnits(deal.sale_price);
  return null;
}

function dealNormalMinor(deal) {
  if (deal?.normal_price_minor != null) return Number(deal.normal_price_minor);
  if (deal?.normal_price != null && deal.normal_price !== "") return toMinorUnits(deal.normal_price);
  return null;
}

function dealSaleMajor(deal) {
  if (deal?.sale_price_minor != null) return Number(deal.sale_price_minor) / 100;
  if (deal?.sale_price != null && deal.sale_price !== "") return Number(deal.sale_price);
  return null;
}

function dealNormalMajor(deal) {
  if (deal?.normal_price_minor != null) return Number(deal.normal_price_minor) / 100;
  if (deal?.normal_price != null && deal.normal_price !== "") return Number(deal.normal_price);
  return null;
}

function isMissingSalePrice(deal) {
  return (
    deal?.sale_price_minor == null &&
    (deal?.sale_price == null || deal.sale_price === "")
  );
}

function isFreeDeal(deal) {
  return (
    !isMissingSalePrice(deal) &&
    (deal?.sale_price_minor === 0 || Number(deal?.sale_price) === 0)
  );
}

function matchesFavorite(fav, deal) {
  if (!fav || !deal || fav.deal_url !== deal.deal_url) return false;
  const favRegion = normalizeRegion(fav.region || state.region);
  const favCurrency = fav.currency || REGION_CURRENCY[favRegion];
  return favRegion === dealRegion(deal) && favCurrency === dealCurrency(deal);
}

function updateRegionLabels() {
  const regEl = $("region");
  if (regEl) {
    regEl.value = state.region;
    regEl.setAttribute("aria-label", t("region"));
  }
  const under5Btn = document.querySelector('[data-preset="under5"]');
  if (under5Btn) {
    if (state.currency === "KZT") {
      under5Btn.textContent = language === "ru" ? "До 2 500 ₸" : "Up to 2 500 ₸";
    } else {
      under5Btn.textContent = t("under5");
    }
  }
  const targetLabel = $("targetCurrencyLabel");
  if (targetLabel) {
    const activeCurrency = dialogDeal ? dealCurrency(dialogDeal) : state.currency;
    targetLabel.textContent =
      (language === "ru" ? "Желаемая цена, " : "Target price, ") + activeCurrency;
  }
}

function message(box, key, action, callback) {
  const div = node("div", "empty");
  div.append(node("p", "", t(key)));
  if (action) div.append(button(t(action), callback));
  box.replaceChildren(div);
}

function toast(key) {
  clearTimeout(toastTimer);
  $("toast").textContent = t(key);
  toastTimer = setTimeout(() => $("toast").replaceChildren(), 3500);
}

function notice(key) {
  $("notice").hidden = !key;
  $("notice").dataset.key = key || "";
  $("notice").querySelector("span").textContent = key ? t(key) : "";
}

async function api(path, method = "GET", body, signal) {
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
    signal,
    cache: "no-store",
  });
  if (response.status === 401) {
    clearPersonal();
    state.authStatus = "ready";
    renderPersonal();
    renderAccount();
    renderDeals();
    notice("session");
  }
  if (!response.ok) throw new Error(String(response.status));
  return response.status === 204 ? null : response.json();
}

function renderLibraryTabs() {
  const container = $("libraryTabs");
  if (!container) return;
  container.setAttribute("aria-label", t("platform"));

  const counts = new Map();
  for (const game of state.library) {
    counts.set(game.platform, (counts.get(game.platform) || 0) + 1);
  }
  const orderedPlatforms = [
    "",
    ...new Set([
      ...Object.keys(platforms),
      ...state.providers.map((p) => p.platform),
      ...state.accounts.map((a) => a.platform),
      ...state.library.map((g) => g.platform),
    ]),
  ];

  if (state.libraryPlatform && !orderedPlatforms.includes(state.libraryPlatform)) {
    state.libraryPlatform = "";
  }

  container.replaceChildren(
    ...orderedPlatforms.map((platform) => {
      const selected = state.libraryPlatform === platform;
      const btn = node("button", "platform-tab");
      btn.type = "button";
      btn.setAttribute("role", "tab");
      btn.setAttribute("aria-selected", String(selected));
      btn.dataset.platform = platform;
      const count = platform === "" ? state.library.length : counts.get(platform) || 0;
      const label = platform === "" ? t("platforms") : platformLabel(platform);
      btn.append(
        platformSvg(platform),
        node("span", "", label),
        node("span", "tab-count", String(count)),
      );
      btn.addEventListener("click", () => {
        state.libraryPlatform = platform;
        renderPersonal();
      });
      return btn;
    }),
  );
}

function applyLanguage() {
  document.documentElement.lang = language;
  document
    .querySelectorAll("[data-t]")
    .forEach((el) => (el.textContent = t(el.dataset.t)));
  document
    .querySelectorAll("[data-placeholder]")
    .forEach((el) => (el.placeholder = t(el.dataset.placeholder)));
  updateRegionLabels();
  $("language").textContent = language === "ru" ? "EN" : "RU";
  $("language").setAttribute("aria-label", t("lang"));
  if ($("notice").dataset.key) notice($("notice").dataset.key);
  renderAccount();
  renderDeals();
  renderPersonal();
}

function setTab() {
  if (["#sync", "#profile"].includes(location.hash))
    history.replaceState(null, "", "#profiles");
  const hash = location.hash.slice(1);
  state.tab = ["favorites", "library", "profiles"].includes(hash)
    ? hash
    : "deals";
  document
    .querySelectorAll("main > section")
    .forEach((el) => (el.hidden = el.id !== state.tab));
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#" + state.tab) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  document.title = t(state.tab) + " · Game Deals Assistant";
  if (state.tab === "library" && state.me && state.accountStatus === "ready") {
    maybeAutoSyncLibraries();
  }
}

function renderAccount() {
  $("account").textContent = t(state.me ? "logout" : "login");
  $("account").disabled = state.authStatus === "loading";
  $("identity").textContent = state.me?.name || state.me?.email || "";
}

function clearPersonal() {
  personalVersion++;
  state.me = null;
  state.favorites = [];
  state.library = [];
  state.accounts = [];
  state.syncing = false;
  state.favoriteStatus = state.libraryStatus = state.accountStatus = "idle";
  state.telegram = null;
  state.telegramStatus = "idle";
  state.telegramLink = null;
  state.telegramFeedback = "";
  state.telegramError = false;
  $("profileRows").replaceChildren();
  $("telegramCard")?.replaceChildren();
  $("librarySyncMeta").replaceChildren();
  state.providers = [];
  state.providerStatus = "idle";
  state.deals.forEach((d) => {
    d.is_favorite = false;
    d.owned = false;
  });
  $("owned").checked = false;
  if ($("priceDialog").open) $("priceDialog").close();
  document.querySelectorAll(".feedback").forEach((el) => el.replaceChildren());
}

function syncDealOwnershipFromLibrary() {
  const keys = new Set(
    state.library.map(
      (g) => `${g.platform}:${String(g.platform_game_id || "").toLowerCase()}`,
    ),
  );
  const titles = new Set(
    state.library
      .map((g) => String(g.title || "").trim().toLowerCase())
      .filter(Boolean),
  );
  for (const deal of state.deals) {
    const storeName = String(deal.store_name || "").toLowerCase();
    const source = String(deal.source || "");
    const platform =
      storeName.includes("steam") || source === "steam"
        ? "steam"
        : storeName.includes("gog") || source === "gog"
          ? "gog"
          : storeName.includes("epic") || source === "epic"
            ? "epic"
            : storeName.includes("xbox") || source === "xbox"
              ? "xbox"
              : storeName.includes("playstation") || source === "playstation"
                ? "playstation"
                : storeName.includes("nintendo") || source === "nintendo"
                  ? "nintendo"
                  : storeName.includes("ubisoft") || source === "ubisoft"
                    ? "ubisoft"
                    : storeName.includes("battle.net") || source === "battlenet"
                      ? "battlenet"
                      : storeName.includes("itch") || source === "itch"
                        ? "itch"
                        : storeName === "ea" || source === "ea"
                          ? "ea"
                          : "unknown";
    const pid = String(
      deal.platform_game_id || deal.steam_app_id || "",
    ).toLowerCase();
    const steamId = String(deal.steam_app_id || "").toLowerCase();
    const title = String(deal.title || "").trim().toLowerCase();
    deal.owned = Boolean(
      (pid && keys.has(`${platform}:${pid}`)) ||
        (steamId && keys.has(`steam:${steamId}`)) ||
        (title && titles.has(title)),
    );
  }
}

function login(deal, action) {
  write(
    sessionStorage,
    "returnToDeal",
    JSON.stringify({
      tab: state.tab,
      url: deal?.deal_url,
      title: deal?.title,
      action,
      filters: values(),
      region: state.region,
      sort: $("sort").value,
      preset: state.preset,
      time: Date.now(),
    }),
  );
  location.assign(
    "/auth/login?" + new URLSearchParams({ next: "/#" + state.tab }),
  );
}

async function identify() {
  try {
    const response = await api("/api/me");
    state.me = response.authenticated ? response.user : null;
    state.authStatus = "ready";
  } catch {
    state.authStatus = "error";
  }
  renderAccount();
  renderPersonal();
}

async function loadPersonal(kind) {
  if (!state.me) return;
  const version = personalVersion;
  const request = ++personalRequests[kind];
  const [path, status] = personalResources[kind];
  state[status] = "loading";
  renderPersonal();
  try {
    const data = await api(path);
    if (version !== personalVersion || request !== personalRequests[kind])
      return;
    if (kind === "telegram") {
      state.telegram =
        data && !Array.isArray(data) ? data : { connected: false };
    } else {
      state[kind] = data;
    }
    state[status] = "ready";
    if (kind === "favorites") {
      state.deals.forEach((d) => {
        d.is_favorite = data.some((f) => matchesFavorite(f, d));
      });
    }
    if (kind === "library" || kind === "accounts") {
      syncDealOwnershipFromLibrary();
    }
  } catch {
    if (version !== personalVersion || request !== personalRequests[kind])
      return;
    state[status] = "error";
  }
  renderPersonal();
  renderDeals();
}

function hasStaleConnectedAccounts() {
  const verified = state.accounts.filter((a) => a.verified_at);
  if (!verified.length) return false;
  const now = Date.now();
  return verified.some((a) => {
    if (a.sync_error === "auth_expired" || a.sync_error === "privacy") {
      return false;
    }
    if (!a.last_synced_at) return true;
    const syncedTime = Date.parse(a.last_synced_at);
    return Number.isNaN(syncedTime) || now - syncedTime >= AUTO_SYNC_STALE_MS;
  });
}

async function syncAllLibraries(force = false) {
  if (!state.me || state.syncing) return;
  const verified = state.accounts.filter((a) => a.verified_at);
  if (!verified.length) {
    if (force) location.hash = "profiles";
    return;
  }
  if (!force && !hasStaleConnectedAccounts()) return;

  const version = personalVersion;
  const previousSignature = state.library
    .map((g) => `${g.platform}:${g.platform_game_id}:${g.playtime_minutes}`)
    .join("|");

  state.syncing = true;
  renderPersonal();
  try {
    await api("/api/library/sync", "POST", {
      if_stale_seconds: force ? 0 : Math.floor(AUTO_SYNC_STALE_MS / 1000),
    });
    if (version !== personalVersion) return;
    await Promise.all([loadPersonal("accounts"), loadPersonal("library")]);
    const nextSignature = state.library
      .map((g) => `${g.platform}:${g.platform_game_id}:${g.playtime_minutes}`)
      .join("|");
    if (previousSignature !== nextSignature && $("owned").checked) {
      await loadDeals();
    } else {
      syncDealOwnershipFromLibrary();
      renderDeals();
    }
    if (force) toast("librarySynced");
  } catch {
    if (version === personalVersion && force && state.me) {
      toast("actionFailed");
    }
  } finally {
    if (version === personalVersion) {
      state.syncing = false;
      renderPersonal();
    }
  }
}

function maybeAutoSyncLibraries() {
  if (
    state.me &&
    !state.syncing &&
    state.accountStatus === "ready" &&
    hasStaleConnectedAccounts()
  ) {
    syncAllLibraries(false);
  }
}

function gate(box) {
  if (state.authStatus === "loading") message(box, "busy");
  else if (state.authStatus === "error")
    message(box, "failed", "retry", bootstrap);
  else message(box, "guest", "login", () => login());
}

function values() {
  return {
    title: $("query").value.trim(),
    store: $("store").value,
    min: $("min").value,
    max: $("max").value,
    owned: $("owned").checked,
  };
}

function validFilters() {
  $("max").setCustomValidity(
    Number($("min").value) > Number($("max").value) ? t("invalidRange") : "",
  );
  if (!$("filters").checkValidity()) {
    setAdvanced(true);
    $("filters").reportValidity();
    return false;
  }
  return true;
}

function setAdvanced(open) {
  $("advanced").hidden = !open;
  $("toggleFilters").setAttribute("aria-expanded", String(open));
}

function showPreset(preset) {
  state.preset = preset;
  document
    .querySelectorAll("[data-preset]")
    .forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.preset === preset)),
    );
}

function queryParams() {
  const v = values();
  const params = new URLSearchParams({
    min_discount: v.min,
    max_discount: v.max,
    page_size: 60,
    hide_owned: String(Boolean(state.me && v.owned)),
    region: state.region,
    currency: state.currency,
  });
  if (v.title) params.set("title", v.title);
  if (v.store) params.set("store_id", v.store);
  if (state.preset === "free") params.set("free_only", "true");
  if (state.preset === "under5") {
    params.set("max_price", state.currency === "KZT" ? "2500" : "5");
  }
  return params;
}

async function loadDeals(append = false, retryPage = null) {
  clearTimeout(searchTimer);
  const fresh = !append && retryPage === null;
  if (
    !fresh &&
    (state.load === "loading" || (retryPage === null && state.next == null))
  )
    return;
  if (fresh && !validFilters()) return;
  const token = ++requestId;
  requestController?.abort();
  requestController = new AbortController();
  if (fresh) {
    state.pages.clear();
    state.deals = [];
    state.next = null;
    state.query = queryParams().toString();
  }
  state.load = "loading";
  state.append = !fresh;
  const params = new URLSearchParams(state.query);
  const page = retryPage ?? (append ? state.next : 0);
  state.requestPage = page;
  params.set("page", page);
  renderDeals();
  try {
    const data = await api(
      "/api/deals?" + params,
      "GET",
      undefined,
      requestController.signal,
    );
    if (token !== requestId) return;
    state.pages.set(page, data);
    const urls = new Set();
    state.deals = [];
    for (const batch of state.pages.values()) {
      for (const deal of batch.deals) {
        if (!deal.deal_url || !urls.has(deal.deal_url)) state.deals.push(deal);
        urls.add(deal.deal_url);
      }
    }
    const lastPage = Math.max(...state.pages.keys());
    const nextPage = state.pages.get(lastPage).next_page;
    state.next =
      Number.isInteger(nextPage) && nextPage > lastPage ? nextPage : null;
    state.load = "ready";
  } catch {
    if (token !== requestId) return;
    state.load = "error";
  }
  renderDeals();
}

function sortedDeals() {
  const sort = $("sort").value;
  const numeric = {
    savings: ["savings", -1],
    rating: ["deal_rating", -1],
  };
  return [...state.deals].sort((a, b) => {
    if (sort === "low" || sort === "high") {
      const av = dealSaleMajor(a);
      const bv = dealSaleMajor(b);
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return (sort === "low" ? 1 : -1) * (av - bv);
    }
    if (numeric[sort]) {
      const [key, order] = numeric[sort];
      const av = a[key] == null ? null : Number(a[key]);
      const bv = b[key] == null ? null : Number(b[key]);
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return order * (av - bv);
    }
    const key = sort === "store" ? "store_name" : "title";
    return String(a[key] || "").localeCompare(String(b[key] || ""), language);
  });
}

function artwork(deal) {
  const cover = node(
    "div",
    "cover",
    (deal.title || "—").slice(0, 1).toUpperCase(),
  );
  cover.setAttribute("aria-hidden", "true");
  const src = safeURL(deal.thumb);
  if (src) {
    const img = node("img");
    img.alt = "";
    img.loading = "lazy";
    img.decoding = "async";
    img.addEventListener(
      "error",
      () =>
        (cover.textContent = (deal.title || "—").slice(0, 1).toUpperCase()),
      { once: true },
    );
    img.src = src;
    cover.replaceChildren(img);
  }
  return cover;
}

function favoriteBody(deal, targetVal) {
  const region = dealRegion(deal);
  const currency = dealCurrency(deal);
  const saleMajor = dealSaleMajor(deal);
  const normalMajor = dealNormalMajor(deal) ?? saleMajor;
  const saleMinor = dealSaleMinor(deal);
  const normalMinor = dealNormalMinor(deal) ?? saleMinor;
  return {
    title: deal.title,
    store_name: deal.store_name,
    deal_url: deal.deal_url,
    sale_price: saleMajor,
    normal_price: normalMajor,
    savings: deal.savings ?? 0,
    target_price: targetVal,
    region,
    currency,
    store_id: deal.store_id || null,
    platform_game_id: deal.platform_game_id || deal.steam_app_id || null,
    sale_price_minor: saleMinor,
    normal_price_minor: normalMinor,
    target_price_minor: toMinorUnits(targetVal),
  };
}

async function favoriteAction(deal, btn, saved) {
  if (!state.me) {
    login(deal, "favorite");
    return;
  }
  if (!saved && isMissingSalePrice(deal)) {
    toast("targetCannotSaveMissing");
    return;
  }
  btn.disabled = true;
  try {
    if (saved)
      await api("/api/favorites/delete-by-url", "POST", {
        deal_url: deal.deal_url,
        region: dealRegion(deal),
        currency: dealCurrency(deal),
      });
    else await api("/api/favorites", "POST", favoriteBody(deal, null));
    deal.is_favorite = !saved;
    await loadPersonal("favorites");
    toast(saved ? "removed" : "saved");
    focusAction(deal, "favorite");
  } catch {
    if (state.me) toast("actionFailed");
  } finally {
    btn.disabled = false;
  }
}

function target(deal, opener) {
  if (!state.me) {
    login(deal, "target");
    return;
  }
  if (isMissingSalePrice(deal)) {
    toast("targetCannotSaveMissing");
    return;
  }
  dialogDeal = deal;
  targetOpener = opener;
  const currency = dealCurrency(deal);
  const saleMajor = dealSaleMajor(deal);
  updateRegionLabels();
  $("targetGame").textContent = deal.title;
  $("currentPrice").textContent =
    t("currentPrice") + " · " + price(saleMajor, currency);
  const existing = state.favorites.find((f) => matchesFavorite(f, deal));
  const existingTarget =
    existing?.target_price_minor != null
      ? Number(existing.target_price_minor) / 100
      : existing?.target_price;
  $("targetPrice").value = Number(
    existingTarget ?? Math.max(0, Number(saleMajor) * 0.8),
  ).toFixed(2);
  $("priceForm").querySelector(".feedback").replaceChildren();
  $("priceDialog").showModal();
  $("targetPrice").focus();
  $("targetPrice").select();
}

function falseDiscountDetailText(details, currency) {
  if (!details) return t("falseDiscountHint");
  const prevMinor =
    details.previous_regular_price_minor ?? details.prior_regular_price_minor;
  const currMinor = details.current_regular_price_minor;
  const prev =
    prevMinor != null ? prevMinor / 100 : details.previous_regular_price;
  const curr =
    currMinor != null ? currMinor / 100 : details.current_regular_price;
  if (prev != null && curr != null) {
    return `${t("falseDiscountHint")}: ${price(prev, currency)} → ${price(curr, currency)}`;
  }
  return t("falseDiscountHint");
}

function formatShortDate(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(language, {
    month: "short",
    day: "numeric",
  }).format(date);
}

function buildPriceChartSvg(points, currency) {
  const ordered = [...points]
    .map((p) => ({
      ...p,
      tFrom: Date.parse(p.valid_from || p.observed_at),
      tTo: p.valid_to ? Date.parse(p.valid_to) : null,
      finalVal:
        p.final_price_minor != null
          ? Number(p.final_price_minor) / 100
          : p.final_price != null
            ? Number(p.final_price)
            : null,
      regVal:
        p.regular_price_minor != null
          ? Number(p.regular_price_minor) / 100
          : p.regular_price != null
            ? Number(p.regular_price)
            : null,
    }))
    .filter((p) => !Number.isNaN(p.tFrom) && p.finalVal != null)
    .sort((a, b) => a.tFrom - b.tFrom);

  if (ordered.length < 2) return null;

  const tStart = ordered[0].tFrom;
  const lastPoint = ordered[ordered.length - 1];
  const rawEnd = Math.max(
    lastPoint.tTo || Date.now(),
    lastPoint.tFrom,
  );
  const tSpan = rawEnd > tStart ? rawEnd - tStart : 1;

  const allVals = ordered.flatMap((p) =>
    p.regVal != null ? [p.finalVal, p.regVal] : [p.finalVal],
  );
  let minP = Math.min(...allVals);
  let maxP = Math.max(...allVals);
  if (maxP === minP) {
    const pad = Math.max(1, minP * 0.1);
    minP = Math.max(0, minP - pad);
    maxP = maxP + pad;
  }

  const width = 560,
    height = 200,
    padL = 68,
    padR = 16,
    padT = 16,
    padB = 30,
    plotW = width - padL - padR,
    plotH = height - padT - padB;

  const xFor = (ms) =>
    rawEnd > tStart
      ? padL + ((ms - tStart) / tSpan) * plotW
      : padL + (ms / Math.max(1, ordered.length - 1)) * plotW;
  const yFor = (val) => padT + ((maxP - val) / (maxP - minP)) * plotH;

  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "price-chart");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", t("priceHistory"));

  // Grid lines and Y labels
  for (const [val, y] of [
    [maxP, padT],
    [minP, padT + plotH],
  ]) {
    const line = document.createElementNS(ns, "line");
    line.setAttribute("x1", String(padL));
    line.setAttribute("x2", String(width - padR));
    line.setAttribute("y1", String(y));
    line.setAttribute("y2", String(y));
    line.setAttribute("class", "chart-grid");
    svg.append(line);

    const lbl = document.createElementNS(ns, "text");
    lbl.setAttribute("x", String(padL - 6));
    lbl.setAttribute("y", String(y + 4));
    lbl.setAttribute("text-anchor", "end");
    lbl.setAttribute("class", "chart-label");
    lbl.textContent = price(val, currency);
    svg.append(lbl);
  }

  // Regular price dashed step line if distinct from final price
  const hasDistinctReg = ordered.some(
    (p) => p.regVal != null && p.regVal !== p.finalVal,
  );
  if (hasDistinctReg) {
    let regD = "";
    ordered.forEach((p, idx) => {
      if (p.regVal == null) return;
      const x0 =
        rawEnd > tStart ? xFor(p.tFrom) : padL + (idx / ordered.length) * plotW;
      const x1 =
        idx + 1 < ordered.length
          ? rawEnd > tStart
            ? xFor(ordered[idx + 1].tFrom)
            : padL + ((idx + 1) / ordered.length) * plotW
          : padL + plotW;
      const y = yFor(p.regVal);
      regD += regD
        ? ` L ${x0.toFixed(1)} ${y.toFixed(1)} H ${x1.toFixed(1)}`
        : `M ${x0.toFixed(1)} ${y.toFixed(1)} H ${x1.toFixed(1)}`;
    });
    if (regD) {
      const regPath = document.createElementNS(ns, "path");
      regPath.setAttribute("d", regD);
      regPath.setAttribute("class", "chart-regular");
      svg.append(regPath);
    }
  }

  // Final price step line
  let d = "";
  ordered.forEach((p, idx) => {
    const x0 =
      rawEnd > tStart ? xFor(p.tFrom) : padL + (idx / ordered.length) * plotW;
    const x1 =
      idx + 1 < ordered.length
        ? rawEnd > tStart
          ? xFor(ordered[idx + 1].tFrom)
          : padL + ((idx + 1) / ordered.length) * plotW
        : padL + plotW;
    const y = yFor(p.finalVal);
    d +=
      idx === 0
        ? `M ${x0.toFixed(1)} ${y.toFixed(1)} H ${x1.toFixed(1)}`
        : ` V ${y.toFixed(1)} H ${x1.toFixed(1)}`;
  });

  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", d);
  path.setAttribute("class", "chart-line");
  svg.append(path);

  ordered.forEach((p, idx) => {
    const cx =
      rawEnd > tStart ? xFor(p.tFrom) : padL + (idx / ordered.length) * plotW;
    const cy = yFor(p.finalVal);
    const dot = document.createElementNS(ns, "circle");
    dot.setAttribute("cx", cx.toFixed(1));
    dot.setAttribute("cy", cy.toFixed(1));
    dot.setAttribute("r", "3.5");
    dot.setAttribute("class", "chart-dot");
    const tip = document.createElementNS(ns, "title");
    tip.textContent = `${price(p.finalVal, currency)} · ${formatTimestamp(p.valid_from)}`;
    dot.append(tip);
    svg.append(dot);
  });

  // X axis labels
  const xStartLbl = document.createElementNS(ns, "text");
  xStartLbl.setAttribute("x", String(padL));
  xStartLbl.setAttribute("y", String(height - 8));
  xStartLbl.setAttribute("class", "chart-label");
  xStartLbl.textContent = formatShortDate(ordered[0].valid_from);
  svg.append(xStartLbl);

  const xEndLbl = document.createElementNS(ns, "text");
  xEndLbl.setAttribute("x", String(width - padR));
  xEndLbl.setAttribute("y", String(height - 8));
  xEndLbl.setAttribute("text-anchor", "end");
  xEndLbl.setAttribute("class", "chart-label");
  xEndLbl.textContent = formatShortDate(
    lastPoint.valid_to || lastPoint.observed_at || lastPoint.valid_from,
  );
  svg.append(xEndLbl);

  return svg;
}

function renderHistoryBody(data, deal) {
  const box = $("historyBody");
  const points = Array.isArray(data?.points) ? data.points : [];
  const pointCount = data?.point_count ?? points.length;
  const currency = data?.currency || dealCurrency(deal);
  const singlePoint = Boolean(data?.single_point || pointCount === 1);
  const frag = document.createDocumentFragment();

  if (pointCount === 0 || !points.length) {
    frag.append(node("p", "meta", t("noHistoryPoints")));
    box.replaceChildren(frag);
    return;
  }

  const badges = node("div", "badges");
  if (data?.is_historical_low) {
    badges.append(node("span", "badge badge-low", t("historicalLow")));
  }
  if (data?.false_discount) {
    const fd = node("span", "badge badge-false-discount", t("falseDiscount"));
    fd.title = falseDiscountDetailText(data.false_discount_details, currency);
    badges.append(fd);
  }
  if (badges.childElementCount) frag.append(badges);

  if (data?.false_discount) {
    frag.append(
      node(
        "p",
        "meta false-discount-note",
        falseDiscountDetailText(data.false_discount_details, currency),
      ),
    );
  }

  if (singlePoint) {
    // Strictly render ONLY the single price and date without any SVG chart or trend line
    const pt = points[0];
    const finalMajor =
      pt.final_price_minor != null
        ? Number(pt.final_price_minor) / 100
        : pt.final_price;
    const regMajor =
      pt.regular_price_minor != null
        ? Number(pt.regular_price_minor) / 100
        : pt.regular_price;
    frag.append(node("p", "history-single-notice", t("singlePointNotice")));
    const card = node("div", "history-single-card");
    const priceText =
      finalMajor === 0 ? t("free") : price(finalMajor, currency);
    card.append(node("strong", "", priceText));
    if (regMajor != null && finalMajor != null && regMajor > finalMajor) {
      card.append(node("del", "", price(regMajor, currency)));
    }
    card.append(
      node(
        "p",
        "meta",
        `${t("observedAt")}: ${formatTimestamp(pt.valid_from || pt.observed_at)}`,
      ),
    );
    frag.append(card);
    box.replaceChildren(frag);
    return;
  }

  // Multi-point (pointCount >= 2): historical low summary + real inline SVG step chart + interval list
  const lowMajor =
    data?.historical_low_minor != null
      ? Number(data.historical_low_minor) / 100
      : data?.historical_low;
  if (lowMajor != null) {
    frag.append(
      node(
        "p",
        "meta",
        `${t("historicalLow")}: ${lowMajor === 0 ? t("free") : price(lowMajor, currency)}`,
      ),
    );
  }

  const svg = buildPriceChartSvg(points, currency);
  if (svg) frag.append(svg);

  const list = node("ul", "history-list");
  for (const pt of [...points].reverse()) {
    const item = node("li", "history-item");
    const finalMajor =
      pt.final_price_minor != null
        ? Number(pt.final_price_minor) / 100
        : pt.final_price;
    const regMajor =
      pt.regular_price_minor != null
        ? Number(pt.regular_price_minor) / 100
        : pt.regular_price;
    const range = `${formatTimestamp(pt.valid_from)} — ${
      pt.valid_to ? formatTimestamp(pt.valid_to) : t("untilNow")
    }`;
    const priceLabel =
      finalMajor === 0 ? t("free") : price(finalMajor, currency);
    const details = [priceLabel];
    if (regMajor != null && finalMajor != null && regMajor > finalMajor) {
      details.push(`${t("regularPrice")}: ${price(regMajor, currency)}`);
    }
    if (Number(pt.discount_percent) > 0) {
      details.push(`−${Math.round(Number(pt.discount_percent))}%`);
    }
    item.append(
      node("span", "history-range", range),
      node("strong", "", details.join(" · ")),
    );
    list.append(item);
  }
  frag.append(list);
  box.replaceChildren(frag);
}

async function openHistory(deal, opener) {
  historyOpener = opener;
  const reg = dealRegion(deal);
  const cur = dealCurrency(deal);
  $("historyGameTitle").textContent = `${deal.title || t("untitled")} · ${reg} / ${cur}`;
  $("historyBody").replaceChildren(node("p", "meta", t("busy")));
  $("historyDialog").showModal();
  try {
    const params = new URLSearchParams({ region: reg, currency: cur });
    let url;
    if (deal.product_id) {
      url = `/api/products/${encodeURIComponent(deal.product_id)}/price-history?${params}`;
    } else {
      if (deal.store_id) params.set("store_id", deal.store_id);
      const extId = deal.platform_game_id || deal.steam_app_id;
      if (extId) params.set("external_id", extId);
      if (deal.deal_url) params.set("deal_url", deal.deal_url);
      url = `/api/price-history?${params}`;
    }
    const data = await api(url);
    renderHistoryBody(data, deal);
  } catch {
    $("historyBody").replaceChildren(node("p", "feedback error", t("failed")));
  }
}

function dealRow(deal, favorite = false) {
  const row = node("article", "row" + (favorite ? " compact" : ""));
  row.dataset.url = deal.deal_url || "";
  if (!favorite) row.append(artwork(deal));
  const info = node("div");
  info.append(node("h3", "", deal.title || t("untitled")));
  const meta = [deal.store_name];
  if (deal.owned) meta.push(t("owned"));
  if (Number(deal.steam_rating_percent) > 0)
    meta.push("Steam " + deal.steam_rating_percent + "%");
  if (Number(deal.metacritic_score) > 0)
    meta.push("Metacritic " + deal.metacritic_score);
  info.append(node("p", "meta", meta.filter(Boolean).join(" · ")));

  const currency = dealCurrency(deal);
  const saleMajor = dealSaleMajor(deal);
  const normalMajor = dealNormalMajor(deal);
  const missingPrice = isMissingSalePrice(deal);

  if (deal.is_historical_low || deal.false_discount) {
    const badges = node("div", "badges");
    if (deal.is_historical_low) {
      badges.append(node("span", "badge badge-low", t("historicalLow")));
    }
    if (deal.false_discount) {
      const fd = node("span", "badge badge-false-discount", t("falseDiscount"));
      fd.title = falseDiscountDetailText(deal.false_discount_details, currency);
      badges.append(fd);
    }
    info.append(badges);
    if (deal.false_discount && deal.false_discount_details) {
      info.append(
        node(
          "p",
          "meta false-discount-note",
          falseDiscountDetailText(deal.false_discount_details, currency),
        ),
      );
    }
  }

  const targetMajor =
    deal.target_price_minor != null
      ? Number(deal.target_price_minor) / 100
      : deal.target_price != null
        ? Number(deal.target_price)
        : null;
  if (favorite && targetMajor != null) {
    const reached = saleMajor != null && saleMajor <= targetMajor;
    info.append(
      node(
        "p",
        "target-info",
        t(reached ? "reached" : "target") + " · " + price(targetMajor, currency),
      ),
    );
  }

  const prices = node("div", "price");
  if (Number(deal.savings) > 0 && !missingPrice)
    prices.append(
      node("span", "discount", "−" + Math.round(deal.savings) + "%"),
    );
  if (normalMajor != null && saleMajor != null && normalMajor > saleMajor)
    prices.append(node("del", "", price(normalMajor, currency)));
  prices.append(
    node(
      "strong",
      missingPrice ? "price-unavailable" : "",
      missingPrice
        ? t("priceUnavailable")
        : isFreeDeal(deal)
          ? t("free")
          : price(saleMajor, currency),
    ),
  );
  const actions = node("div", "actions"),
    url = safeURL(deal.deal_url);
  if (url) {
    const link = node("a", "button", t("open"));
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    actions.append(link);
    const saved =
      favorite ||
      (state.me &&
        (deal.is_favorite ||
          state.favorites.some((f) => matchesFavorite(f, deal))));
    const fav = button(
      t(saved ? "removeFavorite" : "saveFavorite") + " · " + deal.title,
      () => favoriteAction(deal, fav, saved),
      "favorite",
    );
    fav.dataset.action = "favorite";
    fav.setAttribute("aria-pressed", String(Boolean(saved)));
    const alert = button(
      t("target") + " · " + deal.title,
      () => target(deal, alert),
      "target",
    );
    alert.dataset.action = "target";
    const hist = button(t("priceHistory"), () => openHistory(deal, hist));
    hist.dataset.action = "history";
    hist.className = "history-btn";
    actions.append(fav, alert, hist);
  } else if (favorite) {
    const hist = button(t("priceHistory"), () => openHistory(deal, hist));
    hist.dataset.action = "history";
    hist.className = "history-btn";
    const remove = button(
      t("removeFavorite"),
      () => removeFavorite(deal.id, remove),
      "remove",
    );
    actions.append(hist, remove);
  }
  row.append(info, prices, actions);
  return row;
}

function renderDeals() {
  $("count").textContent =
    state.load === "loading" && !state.append
      ? t("busy")
      : state.load === "error" && !state.deals.length
        ? ""
        : t("count") + " · " + state.deals.length;
  $("dealRows").replaceChildren(...sortedDeals().map((d) => dealRow(d)));
  const box = $("dealStatus");
  box.replaceChildren();
  if (state.load === "loading" && state.append) message(box, "busy");
  else if (state.load === "error")
    message(box, "failed", "retry", () => loadDeals(false, state.requestPage));
  else if (state.load === "ready") {
    const missing = [...state.pages].filter(
      ([, data]) => data.unavailable_stores?.length,
    );
    if (missing.length) {
      const stores = [
        ...new Set(missing.flatMap(([, data]) => data.unavailable_stores)),
      ];
      const names = stores.map(
        (id) =>
          [...$("store").options].find((o) => o.value === id)?.textContent ||
          id,
      );
      const warning = node("div", "empty");
      warning.append(
        node("p", "", t("partial") + " · " + names.join(", ")),
        button(t("retry"), () => loadDeals(false, missing[0][0])),
      );
      box.append(warning);
    } else if (!state.deals.length) {
      if (state.next != null) message(box, "pageEmpty");
      else message(box, "emptyDeals", "reset", resetFilters);
    }
  }
  $("more").hidden = state.next == null || state.load !== "ready";
}

async function removeFavorite(id, btn) {
  btn.disabled = true;
  try {
    await api("/api/favorites/" + encodeURIComponent(id), "DELETE");
    await loadPersonal("favorites");
    toast("removed");
  } catch {
    if (state.me) toast("actionFailed");
  } finally {
    btn.disabled = false;
  }
}

async function unlinkProfile(account, control) {
  control.disabled = true;
  try {
    await api("/api/accounts/" + account.id, "DELETE");
    await Promise.all([
      loadPersonal("accounts"),
      loadPersonal("library"),
      $("owned").checked ? loadDeals() : Promise.resolve(),
    ]);
    syncDealOwnershipFromLibrary();
    renderDeals();
    toast("removed");
  } catch {
    if (state.me) toast("actionFailed");
  } finally {
    control.disabled = false;
  }
}

async function connectProfile(provider, control) {
  const platform = provider.platform;
  if (provider.mode === "profile") {
    dialogPlatform = platform;
    profileOpener = control;
    $("profilePlatformName").textContent = platformLabel(platform);
    const existing = state.accounts.find((a) => a.platform === platform);
    $("profileIdentifier").value = existing?.display_name || existing?.platform_user_id || "";
    $("profileForm").querySelector(".feedback").replaceChildren();
    $("profileDialog").showModal();
    $("profileIdentifier").focus();
    $("profileIdentifier").select();
    return;
  }
  control.disabled = true;
  try {
    const data = await api(
      "/api/accounts/" + encodeURIComponent(platform) + "/connect",
      "POST",
    );
    const url = safeURL(data.url);
    if (!url || !url.startsWith("https://"))
      throw new Error("Invalid provider URL");
    location.assign(url);
  } catch {
    control.disabled = false;
    if (state.me) toast("connectionFailed");
  }
}

async function syncPlatformProfile(platform, control, feedback) {
  control.disabled = true;
  feedback.classList.remove("error");
  feedback.textContent = t("syncing");
  try {
    const result = await api(
      "/api/accounts/" + encodeURIComponent(platform) + "/sync",
      "POST",
    );
    await Promise.all([
      loadPersonal("accounts"),
      loadPersonal("library"),
      $("owned").checked ? loadDeals() : Promise.resolve(),
    ]);
    syncDealOwnershipFromLibrary();
    renderDeals();
    toast("librarySynced");
    const msg = $("syncResult-" + platform);
    if (msg) msg.textContent = t("imported") + " · " + result.games_count;
  } catch {
    await loadPersonal("accounts");
    if (state.me) {
      const updated = state.accounts.find((a) => a.platform === platform);
      const errText = syncErrorText(updated?.sync_error) || t("actionFailed");
      const msg = $("syncResult-" + platform) || feedback;
      msg.classList.add("error");
      msg.textContent = errText;
    }
  } finally {
    control.disabled = false;
  }
}

function renderProfiles() {
  const box = $("profileRows");
  const statuses = [state.accountStatus, state.providerStatus];
  if (statuses.includes("error")) {
    message(box, "failed", "retry", () =>
      Promise.all([loadPersonal("accounts"), loadPersonal("providers")]),
    );
    return;
  }
  if (!statuses.every((status) => status === "ready")) {
    message(box, "busy");
    return;
  }
  const providers = new Map(
    state.providers.map((provider) => [provider.platform, provider]),
  );
  for (const account of state.accounts) {
    if (!providers.has(account.platform))
      providers.set(account.platform, {
        platform: account.platform,
        available: false,
        library_sync_available: false,
      });
  }
  box.replaceChildren(
    ...Array.from(providers.values(), (provider) => {
      const platform = provider.platform;
      const account = state.accounts.find((a) => a.platform === platform);
      const verified = Boolean(account?.verified_at);
      const row = node("article", "provider-row");
      row.dataset.platform = platform;
      const info = node("div");
      const titleRow = node("div", "provider-title");
      titleRow.append(platformSvg(platform), node("h3", "", platformLabel(platform)));
      info.append(titleRow);

      const status = verified
        ? "connected"
        : account
          ? "verifyRequired"
          : provider.available
            ? "disconnected"
            : "providerUnavailable";
      info.append(node("p", verified ? "target-info" : "meta", t(status)));

      if (account) {
        const details = [account.display_name || account.platform_user_id];
        if (verified && Number.isInteger(account.games_count)) {
          details.push(t("syncedGames") + ": " + account.games_count);
        }
        const stamp = formatTimestamp(account.last_synced_at);
        if (stamp) details.push(t("lastSync") + " " + stamp);
        info.append(node("p", "meta", details.filter(Boolean).join(" · ")));
      }

      const feedback = node("p", "feedback");
      feedback.id = "syncResult-" + platform;
      feedback.setAttribute("role", "status");
      if (account?.sync_error) {
        feedback.classList.add("error");
        feedback.textContent = syncErrorText(account.sync_error);
      }

      const actions = node("div", "actions");
      const needsReconnect = account?.sync_error === "auth_expired";
      if ((!verified || needsReconnect) && provider.available) {
        const labelKey = needsReconnect
          ? "reconnect"
          : account
            ? "verify"
            : "connect";
        const connect = button(t(labelKey), () =>
          connectProfile(provider, connect),
        );
        actions.append(connect);
      } else if (!verified && account) {
        info.append(node("p", "meta", t("providerUnavailable")));
      }

      const canSync = Boolean(
        verified &&
          (provider.library_sync_available ?? provider.library_import_available ?? platform === "steam"),
      );
      if (canSync) {
        const syncBtn = button(t("syncNow"), () =>
          syncPlatformProfile(platform, syncBtn, feedback),
        );
        actions.append(syncBtn);
        info.append(feedback);
      } else if (account?.sync_error) {
        info.append(feedback);
      }

      if (account) {
        const unlink = button(t("unlink"), () => unlinkProfile(account, unlink));
        actions.append(unlink);
      }
      row.append(info, actions);
      return row;
    }),
  );
}

function renderLibrarySummary() {
  const meta = $("librarySyncMeta");
  const syncBtn = $("syncLibrary");
  const verified = state.accounts.filter((a) => a.verified_at);
  syncBtn.disabled = state.syncing || state.libraryStatus === "loading";

  if (!state.me) {
    meta.replaceChildren();
    return;
  }
  if (state.syncing) {
    meta.textContent = t("syncing");
    return;
  }
  if (!verified.length) {
    meta.replaceChildren();
    return;
  }
  const parts = [
    t("syncedGames") + ": " + state.library.length,
    t("linkedPlatforms") + ": " + verified.length,
  ];
  const timestamps = verified
    .map((a) => (a.last_synced_at ? Date.parse(a.last_synced_at) : NaN))
    .filter((ms) => !Number.isNaN(ms));
  if (timestamps.length) {
    const latest = new Date(Math.max(...timestamps)).toISOString();
    parts.push(t("lastSync") + ": " + formatTimestamp(latest));
  }
  meta.textContent = parts.join(" · ");
}

async function requestTelegramLink(btn) {
  btn.disabled = true;
  state.telegramFeedback = "";
  state.telegramError = false;
  try {
    state.telegramLink = await api("/api/notifications/telegram/link", "POST");
  } catch {
    state.telegramFeedback = t("actionFailed");
    state.telegramError = true;
  } finally {
    btn.disabled = false;
    renderTelegramCard();
  }
}

async function checkTelegramLink(btn) {
  btn.disabled = true;
  state.telegramFeedback = "";
  state.telegramError = false;
  try {
    const res = await api("/api/notifications/telegram/check-link", "POST");
    if (res?.connected) {
      state.telegram = res;
      state.telegramLink = null;
      toast("connectionSuccess");
    } else if (res?.detail === "webhook_active") {
      state.telegramFeedback = t("telegramWebhookActive");
    } else {
      state.telegramFeedback = t("telegramNotLinkedYet");
    }
  } catch {
    state.telegramFeedback = t("actionFailed");
    state.telegramError = true;
  } finally {
    btn.disabled = false;
    renderTelegramCard();
  }
}

async function runTelegramAlertCheck(btn) {
  btn.disabled = true;
  state.telegramFeedback = "";
  state.telegramError = false;
  try {
    const res = await api("/api/alerts/check", "POST");
    const parts = [t("telegramCheckedSummary")];
    if (res && typeof res.checked === "number") {
      parts.push(`${t("telegramCheckedCount")}: ${res.checked}`);
    }
    if (res && typeof res.sent === "number") {
      parts.push(`${t("telegramSentCount")}: ${res.sent}`);
    }
    if (res && typeof res.cancelled_stale === "number" && res.cancelled_stale > 0) {
      parts.push(`${t("telegramStaleCount")}: ${res.cancelled_stale}`);
    }
    state.telegramFeedback = parts.join(" · ");
  } catch {
    state.telegramFeedback = t("actionFailed");
    state.telegramError = true;
  } finally {
    btn.disabled = false;
    renderTelegramCard();
  }
}

async function unlinkTelegram(btn) {
  btn.disabled = true;
  state.telegramFeedback = "";
  state.telegramError = false;
  try {
    await api("/api/notifications/telegram", "DELETE");
    state.telegramLink = null;
    state.telegram = { connected: false };
    toast("removed");
  } catch {
    state.telegramFeedback = t("actionFailed");
    state.telegramError = true;
  } finally {
    btn.disabled = false;
    renderTelegramCard();
  }
}

function renderTelegramCard() {
  const card = $("telegramCard");
  if (!card) return;
  if (!state.me) {
    card.replaceChildren();
    return;
  }
  const tg = state.telegram;
  const connected = Boolean(tg?.connected);
  const info = node("div", "telegram-info");
  info.append(
    node("h3", "", t("telegramTitle")),
    node("p", "meta", t("telegramHint")),
  );

  if (state.telegramStatus === "loading") {
    info.append(node("p", "meta", t("busy")));
    card.replaceChildren(info);
    return;
  }

  if (connected) {
    const label = tg.username
      ? `${t("connected")} · @${tg.username}`
      : t("connected");
    info.append(node("p", "target-info", label));
    if (tg.connected_at) {
      info.append(
        node("p", "meta", `${t("lastSync")}: ${formatTimestamp(tg.connected_at)}`),
      );
    }
  } else {
    info.append(node("p", "meta", t("disconnected")));
  }

  if (!connected && state.telegramLink?.token) {
    const box = node("div", "telegram-link-box");
    const deep = safeURL(state.telegramLink.deep_link);
    if (deep) {
      const link = node("a", "button", t("telegramOpenBot"));
      link.href = deep;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      box.append(link);
    }
    const cmdWrap = node("p", "meta", t("telegramCommandHint") + " ");
    const code = node("code", "telegram-command", `/start ${state.telegramLink.token}`);
    cmdWrap.append(code);
    box.append(cmdWrap);
    info.append(box);
  }

  if (state.telegramFeedback) {
    const fb = node(
      "p",
      "feedback" + (state.telegramError ? " error" : ""),
      state.telegramFeedback,
    );
    fb.setAttribute("role", "status");
    info.append(fb);
  }

  const actions = node("div", "actions telegram-actions");
  if (connected) {
    const checkAlertsBtn = button(t("telegramRunCheck"), () =>
      runTelegramAlertCheck(checkAlertsBtn),
    );
    checkAlertsBtn.dataset.action = "telegram-check-alerts";
    const unlinkBtn = button(t("unlink"), () => unlinkTelegram(unlinkBtn));
    unlinkBtn.dataset.action = "telegram-unlink";
    actions.append(checkAlertsBtn, unlinkBtn);
  } else {
    const connectBtn = button(t("telegramConnect"), () =>
      requestTelegramLink(connectBtn),
    );
    connectBtn.dataset.action = "telegram-connect";
    actions.append(connectBtn);
    if (state.telegramLink?.token) {
      const verifyBtn = button(t("telegramCheckLink"), () =>
        checkTelegramLink(verifyBtn),
      );
      verifyBtn.dataset.action = "telegram-check-link";
      actions.append(verifyBtn);
    }
  }
  card.replaceChildren(info, actions);
}

function renderPersonal() {
  document
    .querySelectorAll(".personal")
    .forEach((el) => (el.hidden = !state.me));
  if (!state.me) {
    for (const id of ["favoriteRows", "libraryRows", "syncGate"]) gate($(id));
    renderTelegramCard();
    return;
  }
  $("syncGate").replaceChildren();
  renderTelegramCard();
  renderProfiles();
  renderLibraryTabs();
  renderLibrarySummary();

  // Favorites
  const favBox = $("favoriteRows");
  if (state.favoriteStatus === "loading" || state.favoriteStatus === "idle") {
    message(favBox, "busy");
  } else if (state.favoriteStatus === "error") {
    message(favBox, "failed", "retry", () => loadPersonal("favorites"));
  } else if (state.favorites.length) {
    favBox.replaceChildren(...state.favorites.map((d) => dealRow(d, true)));
  } else {
    message(favBox, "emptyFav", "catalog", () => (location.hash = "deals"));
  }

  // Multi-platform synchronized library
  const libBox = $("libraryRows");
  if (
    (state.libraryStatus === "loading" || state.libraryStatus === "idle") &&
    !state.library.length
  ) {
    message(libBox, state.syncing ? "syncing" : "busy");
    return;
  }
  if (state.libraryStatus === "error") {
    message(libBox, "failed", "retry", () => loadPersonal("library"));
    return;
  }

  const verifiedAccounts = state.accounts.filter((a) => a.verified_at);
  const platform = state.libraryPlatform;
  const title = $("librarySearch").value.trim().toLocaleLowerCase();
  const games = state.library.filter(
    (g) =>
      (!platform || g.platform === platform) &&
      (!title || String(g.title).toLocaleLowerCase().includes(title)),
  );
  if (!games.length) {
    if (platform) {
      const platformConnected = verifiedAccounts.some((a) => a.platform === platform);
      if (!platformConnected) {
        message(
          libBox,
          "platformNotConnected",
          "profiles",
          () => (location.hash = "profiles"),
        );
      } else if (state.library.some((g) => g.platform === platform)) {
        message(libBox, "noMatch");
      } else if (state.syncing) {
        message(libBox, "syncing");
      } else {
        message(libBox, "emptyLib", "syncNow", () => syncAllLibraries(true));
      }
      return;
    }
    if (state.accountStatus === "ready" && !verifiedAccounts.length && !state.library.length) {
      message(
        libBox,
        "connectToSync",
        "profiles",
        () => (location.hash = "profiles"),
      );
    } else if (state.library.length) {
      message(libBox, "noMatch");
    } else if (state.syncing) {
      message(libBox, "syncing");
    } else {
      message(libBox, "emptyLib", "syncNow", () => syncAllLibraries(true));
    }
    return;
  }

  libBox.replaceChildren(
    ...games.map((game) => {
      const row = node("article", "row compact library-row");
      const info = node("div");
      info.append(
        node("h3", "", game.title),
        node(
          "p",
          "meta",
          [platformLabel(game.platform), game.platform_game_id]
            .filter(Boolean)
            .join(" · "),
        ),
      );
      const hours = Number(game.playtime_minutes) / 60;
      row.append(
        info,
        node(
          "span",
          "meta",
          hours
            ? hours.toLocaleString(language, { maximumFractionDigits: 1 }) +
                " " +
                t("hours")
            : "",
        ),
      );
      return row;
    }),
  );
}

function resetFilters() {
  $("filters").reset();
  $("region").value = state.region;
  $("max").setCustomValidity("");
  $("sort").value = "savings";
  showPreset("all");
  updateRegionLabels();
  loadDeals();
}

function focusAction(deal, action) {
  const rows = $(
    state.tab === "favorites" ? "favoriteRows" : "dealRows",
  ).children;
  const row = [...rows].find((r) => r.dataset.url === deal.deal_url);
  const btn = row?.querySelector('[data-action="' + action + '"]');
  btn?.focus();
  return btn;
}

async function loadStores() {
  try {
    const data = await api("/api/stores");
    for (const s of data.all) {
      const id = String(s.store_id);
      if (![...$("store").options].some((o) => o.value === id)) {
        $("store").add(new Option(s.store_name, id));
      }
    }
  } catch {
    /* Search remains available with the built-in sources. */
  }
}

function resumeLogin() {
  let pending;
  try {
    pending = JSON.parse(read(sessionStorage, "returnToDeal"));
  } catch {
    return null;
  }
  write(sessionStorage, "returnToDeal", null);
  if (!pending || Date.now() - pending.time > 1800000) return null;
  if (pending.region) {
    state.region = normalizeRegion(pending.region);
    state.currency = REGION_CURRENCY[state.region];
    write(localStorage, "region", state.region);
    updateRegionLabels();
  }
  if (pending.filters) {
    const v = pending.filters;
    $("query").value = v.title || "";
    $("min").value = v.min ?? 10;
    $("max").value = v.max ?? 100;
    $("store").value = [...$("store").options].some((o) => o.value === v.store)
      ? v.store
      : "";
    $("owned").checked = Boolean(v.owned && state.me);
    $("sort").value = pending.sort || "savings";
    showPreset(pending.preset);
  }
  if (["deals", "favorites", "library", "profiles", "sync"].includes(pending.tab))
    location.hash = pending.tab;
  setTab();
  return pending;
}

async function bootstrap() {
  const stores = loadStores();
  await identify();
  const pending = resumeLogin();
  await Promise.all([
    loadDeals(),
    state.me && loadPersonal("favorites"),
    state.me && loadPersonal("library"),
    state.me && loadPersonal("accounts"),
    state.me && loadPersonal("providers"),
    state.me && loadPersonal("telegram"),
  ]);
  if (state.me) {
    maybeAutoSyncLibraries();
  }
  if (pending?.url && state.me) {
    let deal = state.deals.find((d) => d.deal_url === pending.url);
    if (!deal && pending.title && state.load === "ready") {
      $("query").value = pending.title;
      await loadDeals();
      deal = state.deals.find((d) => d.deal_url === pending.url);
    }
    if (deal) {
      const btn = focusAction(deal, pending.action);
      if (pending.action === "target" && btn) target(deal, btn);
    } else if (state.load === "ready") notice("unavailableDeal");
  }
  await stores;
}

async function accountAction() {
  if (!state.me) {
    login();
    return;
  }
  $("account").disabled = true;
  try {
    await api("/auth/logout", "POST");
    clearPersonal();
    renderPersonal();
    renderAccount();
    await loadDeals();
  } catch {
    toast("actionFailed");
  } finally {
    renderAccount();
  }
}

$("syncLibrary").addEventListener("click", () => syncAllLibraries(true));
$("account").addEventListener("click", accountAction);
$("language").addEventListener("click", () => {
  language = language === "ru" ? "en" : "ru";
  write(localStorage, "language", language);
  applyLanguage();
  setTab();
});
$("notice")
  .querySelector("button")
  .addEventListener("click", () => notice(null));
$("filters").addEventListener("submit", (e) => {
  e.preventDefault();
  loadDeals();
});
$("filters").addEventListener("input", () => $("max").setCustomValidity(""));
$("query").addEventListener("input", () => {
  requestController?.abort();
  requestId++;
  state.next = null;
  state.deals = [];
  state.load = "loading";
  renderDeals();
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => loadDeals(), 300);
});
$("toggleFilters").addEventListener("click", () =>
  setAdvanced($("advanced").hidden),
);
$("reset").addEventListener("click", resetFilters);
$("more").addEventListener("click", () => loadDeals(true));
$("sort").addEventListener("change", renderDeals);
$("store").addEventListener("change", () => loadDeals());
$("region").addEventListener("change", () => {
  state.region = normalizeRegion($("region").value);
  state.currency = REGION_CURRENCY[state.region];
  write(localStorage, "region", state.region);
  updateRegionLabels();
  loadDeals();
});
$("owned").addEventListener("change", () => {
  if (!state.me && $("owned").checked) {
    login();
    return;
  }
  loadDeals();
});
for (const el of [$("min"), $("max")])
  el.addEventListener("input", () => showPreset(""));
document.querySelectorAll("[data-preset]").forEach((btn) =>
  btn.addEventListener("click", () => {
    const preset = btn.dataset.preset;
    showPreset(preset);
    $("min").value =
      preset === "free" ? 0 : ["75", "90"].includes(preset) ? preset : 10;
    $("max").value = 100;
    loadDeals();
  }),
);
$("librarySearch").addEventListener("input", renderPersonal);
$("cancel").addEventListener("click", () => $("priceDialog").close());
$("priceDialog").addEventListener("close", () => {
  if (targetOpener?.isConnected) targetOpener.focus();
  else if (dialogDeal) focusAction(dialogDeal, "target");
});
$("priceForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = $("priceForm").querySelector("button.primary");
  btn.disabled = true;
  try {
    await api(
      "/api/favorites",
      "POST",
      favoriteBody(dialogDeal, Number($("targetPrice").value)),
    );
    await loadPersonal("favorites");
    $("priceDialog").close();
    toast("saved");
  } catch {
    $("priceForm").querySelector(".feedback").textContent = t("actionFailed");
  } finally {
    btn.disabled = false;
  }
});

$("cancelProfile").addEventListener("click", () => $("profileDialog").close());
$("profileDialog").addEventListener("close", () => {
  if (profileOpener?.isConnected) profileOpener.focus();
});
$("closeHistory").addEventListener("click", () => $("historyDialog").close());
$("historyDialog").addEventListener("close", () => {
  if (historyOpener?.isConnected) historyOpener.focus();
});
$("profileForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!dialogPlatform) return;
  const btn = $("profileForm").querySelector("button.primary");
  const feedback = $("profileForm").querySelector(".feedback");
  btn.disabled = true;
  feedback.replaceChildren();
  try {
    await api(
      "/api/accounts/" + encodeURIComponent(dialogPlatform) + "/profile",
      "POST",
      { identifier: $("profileIdentifier").value.trim() },
    );
    await Promise.all([
      loadPersonal("accounts"),
      loadPersonal("library"),
      $("owned").checked ? loadDeals() : Promise.resolve(),
    ]);
    syncDealOwnershipFromLibrary();
    renderDeals();
    $("profileDialog").close();
    toast("connectionSuccess");
  } catch {
    feedback.classList.add("error");
    feedback.textContent = t("connectionFailed");
  } finally {
    btn.disabled = false;
  }
});
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    maybeAutoSyncLibraries();
  }
});
setInterval(() => {
  if (document.visibilityState === "visible") {
    maybeAutoSyncLibraries();
  }
}, AUTO_SYNC_POLL_MS);

window.addEventListener("hashchange", setTab);
applyLanguage();
setTab();
const address = new URL(location.href);
if (address.searchParams.has("auth_error")) {
  notice(
    address.searchParams.get("auth_error") === "unavailable"
      ? "unavailable"
      : "authFailed",
  );
  address.searchParams.delete("auth_error");
  history.replaceState(null, "", address);
}
if (address.searchParams.has("account_result")) {
  const connected = address.searchParams.get("account_result") === "connected";
  if (connected) toast("connectionSuccess");
  else notice("connectionFailed");
  address.searchParams.delete("account_result");
  address.hash = "profiles";
  history.replaceState(null, "", address);
  setTab();
}
bootstrap();
