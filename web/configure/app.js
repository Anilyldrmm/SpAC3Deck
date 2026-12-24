// web/configure/app.js
const TOKEN = new URLSearchParams(window.location.search).get("token");

const CATEGORY_ICONS = {
  "Uygulama & Oyun": "gamepad-2", "Ses (Voicemeeter)": "sliders-horizontal", "Discord": "headset",
  "Medya": "music", "Soundboard": "audio-lines", "Makro": "workflow", "Genel": "settings",
  "Işıklar (WiZ)": "lightbulb",
};
const CATEGORIES = ["Uygulama & Oyun", "Ses (Voicemeeter)", "Discord", "Medya", "Soundboard", "Işıklar (WiZ)", "Makro", "Genel"];

function iconifyUrl(name) {
  return `https://api.iconify.design/lucide/${name}.svg?color=%23d6d6da`;
}

const ACTION_DEFS = {
  steam_launch: { label: "Steam Oyunu", icon: iconifyUrl("gamepad-2"), category: "Uygulama & Oyun", defaultParams: () => ({ appid: "" }) },
  launch_app: { label: "Uygulama Aç", icon: iconifyUrl("rocket"), category: "Uygulama & Oyun", defaultParams: () => ({ path: "" }) },
  open_url: { label: "Web Sitesi Aç", icon: iconifyUrl("globe"), category: "Uygulama & Oyun", defaultParams: () => ({ url: "", browser: "default" }) },
  voicemeeter_mute: { label: "Mikrofon Sustur", icon: iconifyUrl("mic-off"), category: "Ses (Voicemeeter)", defaultParams: () => ({ strip_index: 0 }) },
  voicemeeter_gain: { label: "Giriş Seviyesi", icon: iconifyUrl("volume-2"), category: "Ses (Voicemeeter)", defaultParams: () => ({ strip_index: 0, default_value: 0 }) },
  voicemeeter_route: { label: "Ses Yönlendirme", icon: iconifyUrl("shuffle"), category: "Ses (Voicemeeter)", defaultParams: () => ({ strip_index: 0, bus: "A1" }) },
  voicemeeter_bus_mute: { label: "Çıkış Sustur", icon: iconifyUrl("volume-x"), category: "Ses (Voicemeeter)", defaultParams: () => ({ bus_index: 0 }) },
  voicemeeter_bus_gain: { label: "Çıkış Seviyesi", icon: iconifyUrl("sliders-horizontal"), category: "Ses (Voicemeeter)", defaultParams: () => ({ bus_index: 0, default_value: 0 }) },
  discord_screenshare: { label: "Ekran Paylaş", icon: iconifyUrl("screen-share"), category: "Discord", defaultParams: () => ({ monitor_index: 0 }) },
  discord_stop_share: { label: "Yayını Durdur", icon: iconifyUrl("screen-share-off"), category: "Discord", defaultParams: () => ({}) },
  discord_stream_sound: { label: "Yayın Sesi", icon: iconifyUrl("speaker"), category: "Discord", defaultParams: () => ({}) },
  discord_mic_toggle: { label: "Mikrofon Aç/Kapat", icon: iconifyUrl("mic-off"), category: "Discord", action: "hotkey", defaultParams: () => ({ keys: [] }) },
  discord_deafen_toggle: { label: "Sağırlaştır Aç/Kapat", icon: iconifyUrl("headphone-off"), category: "Discord", action: "hotkey", defaultParams: () => ({ keys: [] }) },
  discord_camera_toggle: { label: "Kamera Aç/Kapat", icon: iconifyUrl("video-off"), category: "Discord", defaultParams: () => ({}) },
  discord_join_channel: { label: "Ses Kanalına Katıl", icon: iconifyUrl("log-in"), category: "Discord", defaultParams: () => ({ guild_id: "", channel_id: "" }) },
  discord_leave_channel: { label: "Bağlantıyı Kes", icon: iconifyUrl("log-out"), category: "Discord", defaultParams: () => ({}) },
  media_play_pause: { label: "Oynat/Duraklat", icon: iconifyUrl("play"), category: "Medya", action: "hotkey", defaultParams: () => ({ keys: ["play/pause media"] }) },
  media_next: { label: "Sonraki Parça", icon: iconifyUrl("skip-forward"), category: "Medya", action: "hotkey", defaultParams: () => ({ keys: ["next track"] }) },
  media_prev: { label: "Önceki Parça", icon: iconifyUrl("skip-back"), category: "Medya", action: "hotkey", defaultParams: () => ({ keys: ["previous track"] }) },
  media_mute: { label: "Sesi Kapat", icon: iconifyUrl("volume-x"), category: "Medya", action: "hotkey", defaultParams: () => ({ keys: ["volume mute"] }) },
  media_volume_up: { label: "Ses Artır", icon: iconifyUrl("volume-2"), category: "Medya", action: "hotkey", defaultParams: () => ({ keys: ["volume up"] }) },
  media_volume_down: { label: "Ses Azalt", icon: iconifyUrl("volume-1"), category: "Medya", action: "hotkey", defaultParams: () => ({ keys: ["volume down"] }) },
  play_sound: { label: "Ses Efekti Çal", icon: iconifyUrl("disc"), category: "Soundboard", defaultParams: () => ({ file: "" }) },
  wiz_toggle: { label: "Işıkları Aç/Kapat", icon: iconifyUrl("lightbulb"), category: "Işıklar (WiZ)", defaultParams: () => ({}) },
  wiz_brightness: { label: "Işık Parlaklığı", icon: iconifyUrl("sun"), category: "Işıklar (WiZ)", defaultParams: () => ({ dimming: 50 }) },
  macro: { label: "Kombinasyon", icon: iconifyUrl("workflow"), category: "Makro", defaultParams: () => ({ steps: [] }) },
  hotkey: { label: "Kısayol Tuşu", icon: iconifyUrl("keyboard"), category: "Genel", defaultParams: () => ({ keys: [] }) },
  hotkey_hold: { label: "Bas-Tut Tuşu", icon: iconifyUrl("timer"), category: "Genel", defaultParams: () => ({ keys: [] }) },
};

const ICON_CHOICES = [
  "star", "flag", "bookmark", "zap", "heart", "circle", "square", "triangle",
  "hexagon", "sparkles", "target", "flame", "snowflake", "sun", "moon",
  "bell", "thumbs-up", "music", "camera", "settings",
].map(iconifyUrl);

const MODIFIER_KEYS = { Control: "ctrl", Shift: "shift", Alt: "alt", Meta: "meta" };

let config = { pages: [] };
let currentPageIndex = 0;
let selectedButtonId = null;
let sources = { voicemeeterStrips: [], voicemeeterBuses: [], monitors: [], steamGames: [], sounds: [] };
let saveTimer = null;

function currentPage() {
  return config.pages[currentPageIndex] || null;
}

function findSelectedButton() {
  const page = currentPage();
  return page ? page.buttons.find((b) => b.id === selectedButtonId) || null : null;
}

// --- loading ---

async function fetchSourceSafe(path) {
  try {
    const response = await fetch(`${path}?token=${encodeURIComponent(TOKEN)}`);
    if (!response.ok) return [];
    return await response.json();
  } catch (e) {
    return [];
  }
}

async function loadSources() {
  const [voicemeeterStrips, voicemeeterBuses, monitors, steamGames, sounds] = await Promise.all([
    fetchSourceSafe("/api/sources/voicemeeter-strips"),
    fetchSourceSafe("/api/sources/voicemeeter-buses"),
    fetchSourceSafe("/api/sources/monitors"),
    fetchSourceSafe("/api/sources/steam-games"),
    fetchSourceSafe("/api/sources/sounds"),
  ]);
  const apps = await fetchSourceSafe("/api/sources/apps");
  const wizBulbs = await fetchSourceSafe("/api/sources/wiz-bulbs");
  sources = { voicemeeterStrips, voicemeeterBuses, monitors, steamGames, sounds, apps, wizBulbs };
}

async function loadConfig() {
  const response = await fetch(`/api/config?token=${encodeURIComponent(TOKEN)}`);
  config = await response.json();
  if (!config.pages.length) config.pages.push({ name: "Genel", buttons: [] });
  if (currentPageIndex >= config.pages.length) currentPageIndex = 0;
  lastSnapshot = snapshotConfig();
  renderTabs();
  renderGrid();
  updateHistoryButtons();
}

// --- saving ---

function setSaveIndicator(state) {
  const el = document.getElementById("save-indicator");
  el.className = state;
  el.textContent = state === "saving" ? "Kaydediliyor…" : state === "error" ? "Kaydedilemedi" : "Kaydedildi";
}

function scheduleSave() {
  if (!isRestoringHistory && !historyPending) {
    pushHistoryCheckpoint();
    historyPending = true;
  }
  setSaveIndicator("saving");
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveConfig, 300);
}

async function saveConfig() {
  try {
    const response = await fetch(`/api/config?token=${encodeURIComponent(TOKEN)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(config),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    setSaveIndicator("idle");
    if (!isRestoringHistory) {
      lastSnapshot = snapshotConfig();
      historyPending = false;
    }
  } catch (e) {
    setSaveIndicator("error");
  }
}

// --- undo / redo ---

const MAX_HISTORY = 20;
let undoStack = [];
let redoStack = [];
let lastSnapshot = null;
let historyPending = false;
let isRestoringHistory = false;
let buttonClipboard = null;

function snapshotConfig() {
  return JSON.parse(JSON.stringify(config));
}

function pushHistoryCheckpoint() {
  if (!lastSnapshot) return;
  undoStack.push(lastSnapshot);
  if (undoStack.length > MAX_HISTORY) undoStack.shift();
  redoStack = [];
  updateHistoryButtons();
}

function applyConfigSnapshot(snapshot) {
  isRestoringHistory = true;
  config = JSON.parse(JSON.stringify(snapshot));
  if (!config.pages.length) config.pages.push({ name: "Genel", buttons: [] });
  if (currentPageIndex >= config.pages.length) currentPageIndex = 0;
  closeInspector();
  renderTabs();
  renderGrid();
  scheduleSave();
  lastSnapshot = snapshotConfig();
  isRestoringHistory = false;
}

function undo() {
  if (!undoStack.length) return;
  const previous = undoStack.pop();
  redoStack.push(lastSnapshot);
  applyConfigSnapshot(previous);
  updateHistoryButtons();
}

function redo() {
  if (!redoStack.length) return;
  const next = redoStack.pop();
  undoStack.push(lastSnapshot);
  applyConfigSnapshot(next);
  updateHistoryButtons();
}

function updateHistoryButtons() {
  document.getElementById("undo-btn").disabled = undoStack.length === 0;
  document.getElementById("redo-btn").disabled = redoStack.length === 0;
}

document.getElementById("undo-btn").addEventListener("click", undo);
document.getElementById("redo-btn").addEventListener("click", redo);

document.addEventListener("keydown", (event) => {
  if (!(event.ctrlKey || event.metaKey)) return;
  if (event.key.toLowerCase() !== "z") return;
  const activeTag = document.activeElement ? document.activeElement.tagName : "";
  if (activeTag === "INPUT" || activeTag === "TEXTAREA") return;
  if (document.querySelector(".hotkey-capture.listening")) return;
  event.preventDefault();
  if (event.shiftKey) redo();
  else undo();
});

// --- tabs / pages ---

function renderTabs() {
  const tabsEl = document.getElementById("page-tabs");
  tabsEl.innerHTML = "";
  config.pages.forEach((page, index) => {
    const tab = document.createElement("div");
    tab.className = "page-tab" + (index === currentPageIndex ? " active" : "");
    tab.draggable = true;
    tab.addEventListener("dragstart", (event) => {
      event.dataTransfer.setData("application/x-macrodeck-page-move", String(index));
      event.dataTransfer.effectAllowed = "move";
    });
    tab.addEventListener("dragover", (event) => {
      event.preventDefault();
      tab.classList.add("drag-over");
    });
    tab.addEventListener("dragleave", () => tab.classList.remove("drag-over"));
    tab.addEventListener("drop", (event) => {
      event.preventDefault();
      tab.classList.remove("drag-over");
      const fromRaw = event.dataTransfer.getData("application/x-macrodeck-page-move");
      if (fromRaw === "") return;
      const fromIndex = parseInt(fromRaw, 10);
      if (fromIndex === index) return;
      const [moved] = config.pages.splice(fromIndex, 1);
      const adjustedTarget = fromIndex < index ? index - 1 : index;
      config.pages.splice(adjustedTarget, 0, moved);
      if (currentPageIndex === fromIndex) currentPageIndex = adjustedTarget;
      else if (fromIndex < currentPageIndex && adjustedTarget >= currentPageIndex) currentPageIndex -= 1;
      else if (fromIndex > currentPageIndex && adjustedTarget <= currentPageIndex) currentPageIndex += 1;
      renderTabs();
      renderGrid();
      scheduleSave();
    });

    const nameEl = document.createElement("span");
    nameEl.className = "page-tab-name";
    nameEl.textContent = page.name;
    nameEl.title = "Yeniden adlandırmak için çift tıkla";
    nameEl.addEventListener("click", () => {
      currentPageIndex = index;
      closeInspector();
      renderTabs();
      renderGrid();
    });
    // tab surukleyerek siralanabildigi (draggable=true) icin cift tiklama
    // sirasindaki en ufak fare hareketi bazi tarayicilarda surukleme baslatma
    // olarak algilanip dblclick'i yutabiliyor - bu yuzden guvenilir, tek
    // tiklamalik ayri bir kalem butonu asil rename yolu; dblclick sadece
    // masaustunde ekstra kisayol olarak kalsin diye korunuyor.
    const startRename = (event) => {
      event.stopPropagation();
      const input = document.createElement("input");
      input.type = "text";
      input.className = "page-tab-rename";
      input.value = page.name;
      const commit = () => {
        const newName = input.value.trim();
        if (newName) page.name = newName;
        renderTabs();
        scheduleSave();
      };
      input.addEventListener("blur", commit);
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") input.blur();
        if (e.key === "Escape") { input.value = page.name; input.blur(); }
      });
      tab.replaceChild(input, nameEl);
      input.focus();
      input.select();
    };
    nameEl.addEventListener("dblclick", startRename);

    tab.appendChild(nameEl);

    const renameBtn = document.createElement("button");
    renameBtn.type = "button";
    renameBtn.className = "page-tab-rename-btn";
    renameBtn.textContent = "✎";
    renameBtn.title = "Sayfayı yeniden adlandır";
    renameBtn.draggable = false;
    renameBtn.addEventListener("click", startRename);
    tab.appendChild(renameBtn);

    if (config.pages.length > 1) {
      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "page-tab-remove";
      removeBtn.textContent = "×";
      removeBtn.title = "Sayfayı sil";
      removeBtn.addEventListener("click", (event) => {
        event.stopPropagation();
        config.pages.splice(index, 1);
        if (currentPageIndex >= config.pages.length) currentPageIndex = config.pages.length - 1;
        closeInspector();
        renderTabs();
        renderGrid();
        scheduleSave();
      });
      tab.appendChild(removeBtn);
    }

    tabsEl.appendChild(tab);
  });
}

document.getElementById("add-page").addEventListener("click", () => {
  config.pages.push({ name: `Sayfa ${config.pages.length + 1}`, buttons: [] });
  currentPageIndex = config.pages.length - 1;
  renderTabs();
  renderGrid();
  scheduleSave();
});

// --- grid ---

// Steam kapagi magaza header'indan kutuphane kapagina gecti; eski gorsel
// tarayici onbelleginde kalmasin diye URL'yi degistiren surum parametresi
const STEAM_ICON_REV = 2;

function iconSrc(icon) {
  if (icon.startsWith("/api/icon/")) {
    const rev = icon.startsWith("/api/icon/steam/") ? `v=${STEAM_ICON_REV}&` : "";
    return `${icon}${icon.includes("?") ? "&" : "?"}${rev}token=${encodeURIComponent(TOKEN)}`;
  }
  return icon;
}

function renderIconInto(el, icon) {
  el.innerHTML = "";
  if (icon && (icon.startsWith("/api/icon/") || icon.startsWith("http"))) {
    const img = document.createElement("img");
    img.src = iconSrc(icon);
    el.appendChild(img);
  } else {
    el.textContent = icon || "";
  }
}

// Ozel yuklenen gorsel / Steam kapagi: StreamDeck gibi kutunun tamamini kaplasin.
// Lucide cizgi-ikonlar (varsayilanlar) ise kucuk simge olarak kalir.
function isFullBleedIcon(icon) {
  return Boolean(icon) && (icon.startsWith("/api/icon/custom/") || icon.startsWith("/api/icon/steam/"));
}

function renderGrid() {
  const gridEl = document.getElementById("button-grid");
  gridEl.innerHTML = "";
  const page = currentPage();
  if (!page) return;

  // telefondaki izgarayla ayni sutun/satir: bos slotlar da cizilir ki
  // butonlarin telefonda hangi hucreye dusecegi birebir gorulsun
  const cols = config.grid_columns || 5;
  const rows = config.grid_rows || 3;
  gridEl.style.gridTemplateColumns = `repeat(${cols}, 96px)`;
  const slotCount = Math.max(cols * rows, page.buttons.length + 1);

  page.buttons.forEach((button, index) => {
    const cell = renderCell(button, index);
    // telefonda ekrana sigmayip asagi kaydirmayla ulasilan butonlar
    if (index >= cols * rows) cell.classList.add("overflow");
    gridEl.appendChild(cell);
  });
  for (let slot = page.buttons.length; slot < slotCount; slot += 1) {
    const cell = renderEmptyCell(page.buttons.length);
    if (slot > page.buttons.length) cell.classList.add("placeholder");
    gridEl.appendChild(cell);
  }
}

function renderCell(button, index) {
  const cell = document.createElement("div");
  cell.className = "grid-cell filled" + (button.id === selectedButtonId ? " selected" : "");
  if (isFullBleedIcon(button.icon)) cell.classList.add("has-image");
  cell.draggable = true;

  const iconEl = document.createElement("div");
  iconEl.className = "icon";
  renderIconInto(iconEl, button.icon);

  const labelEl = document.createElement("div");
  labelEl.className = "label";
  labelEl.textContent = button.label;

  const removeBtn = document.createElement("button");
  removeBtn.className = "remove-btn";
  removeBtn.type = "button";
  removeBtn.textContent = "×";
  removeBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    removeButtonAt(index);
  });

  cell.append(iconEl, labelEl, removeBtn);
  cell.addEventListener("click", () => selectButton(button.id));

  cell.addEventListener("dragstart", (event) => {
    event.dataTransfer.setData("application/x-macrodeck-move", String(index));
    event.dataTransfer.effectAllowed = "move";
  });
  cell.addEventListener("dragover", (event) => {
    event.preventDefault();
    cell.classList.add("drag-over");
  });
  cell.addEventListener("dragleave", () => cell.classList.remove("drag-over"));
  cell.addEventListener("drop", (event) => {
    event.preventDefault();
    cell.classList.remove("drag-over");
    handleDrop(event, index);
  });

  return cell;
}

function renderEmptyCell(insertIndex) {
  const cell = document.createElement("div");
  cell.className = "grid-cell empty";
  cell.textContent = "+";
  if (buttonClipboard) {
    cell.classList.add("has-clipboard");
    cell.title = "Tıkla: kopyalanan butonu yapıştır";
  }
  cell.addEventListener("click", () => {
    if (!buttonClipboard) return;
    const page = currentPage();
    if (!page) return;
    const button = { ...JSON.parse(JSON.stringify(buttonClipboard)), id: `btn-${Date.now()}` };
    page.buttons.splice(insertIndex, 0, button);
    selectButton(button.id);
    renderGrid();
    scheduleSave();
  });
  cell.addEventListener("dragover", (event) => {
    event.preventDefault();
    cell.classList.add("drag-over");
  });
  cell.addEventListener("dragleave", () => cell.classList.remove("drag-over"));
  cell.addEventListener("drop", (event) => {
    event.preventDefault();
    cell.classList.remove("drag-over");
    handleDrop(event, insertIndex);
  });
  return cell;
}

function handleDrop(event, targetIndex) {
  const page = currentPage();
  if (!page) return;

  const actionType = event.dataTransfer.getData("application/x-macrodeck-action");
  if (actionType && ACTION_DEFS[actionType]) {
    const def = ACTION_DEFS[actionType];
    const button = {
      id: `btn-${Date.now()}`,
      label: def.label,
      icon: def.icon,
      action: def.action || actionType,
      params: def.defaultParams(),
    };
    page.buttons.splice(targetIndex, 0, button);
    selectButton(button.id);
    renderGrid();
    scheduleSave();
    return;
  }

  const moveFromRaw = event.dataTransfer.getData("application/x-macrodeck-move");
  if (moveFromRaw !== "") {
    const fromIndex = parseInt(moveFromRaw, 10);
    if (fromIndex === targetIndex) return;
    const [moved] = page.buttons.splice(fromIndex, 1);
    const adjustedTarget = fromIndex < targetIndex ? targetIndex - 1 : targetIndex;
    page.buttons.splice(adjustedTarget, 0, moved);
    renderGrid();
    scheduleSave();
  }
}

function removeButtonAt(index) {
  const page = currentPage();
  if (!page) return;
  const [removed] = page.buttons.splice(index, 1);
  if (removed && removed.id === selectedButtonId) closeInspector();
  renderGrid();
  scheduleSave();
}

// --- action library ---

function renderLibrary(filterText = "") {
  const libEl = document.getElementById("action-library");
  libEl.innerHTML = "";
  const term = filterText.trim().toLowerCase();

  CATEGORIES.forEach((category) => {
    const entries = Object.entries(ACTION_DEFS).filter(
      ([, def]) => def.category === category && (!term || def.label.toLowerCase().includes(term))
    );
    if (!entries.length) return;

    const heading = document.createElement("h3");
    heading.className = "library-category";
    const headingLogo = document.createElement("img");
    headingLogo.className = "library-category-logo";
    headingLogo.src = iconSrc(iconifyUrl(CATEGORY_ICONS[category] || "folder"));
    headingLogo.alt = "";
    const headingText = document.createElement("span");
    headingText.textContent = category;
    heading.append(headingLogo, headingText);
    libEl.appendChild(heading);

    entries.forEach(([actionType, def]) => {
      const card = document.createElement("div");
      card.className = "action-card";
      card.draggable = true;

      const iconEl = document.createElement("span");
      iconEl.className = "icon";
      renderIconInto(iconEl, def.icon);
      const labelEl = document.createElement("span");
      labelEl.textContent = def.label;
      card.append(iconEl, labelEl);

      card.addEventListener("dragstart", (event) => {
        event.dataTransfer.setData("application/x-macrodeck-action", actionType);
        event.dataTransfer.effectAllowed = "copy";
        card.classList.add("dragging");
      });
      card.addEventListener("dragend", () => card.classList.remove("dragging"));

      libEl.appendChild(card);
    });
  });
}

// --- inspector ---

function selectButton(buttonId) {
  selectedButtonId = buttonId;
  renderGrid();
  renderInspector();
}

function closeInspector() {
  selectedButtonId = null;
  document.getElementById("inspector").hidden = true;
}

function makeTextField(labelText, value, onChange) {
  const row = document.createElement("div");
  row.className = "field-row";
  const label = document.createElement("label");
  label.textContent = labelText;
  const input = document.createElement("input");
  input.type = "text";
  input.value = value;
  input.addEventListener("input", () => onChange(input.value));
  row.append(label, input);
  return row;
}

function makeSelectField(labelText, options, currentValue, onChange) {
  const row = document.createElement("div");
  row.className = "field-row";
  const label = document.createElement("label");
  label.textContent = labelText;
  const select = document.createElement("select");
  options.forEach((opt) => {
    const optionEl = document.createElement("option");
    optionEl.value = opt.value;
    optionEl.textContent = opt.label;
    optionEl.selected = String(opt.value) === String(currentValue);
    select.appendChild(optionEl);
  });
  select.addEventListener("change", () => onChange(select.value));
  row.append(label, select);
  return row;
}

async function uploadCustomIcon(file) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`/api/icon/upload?token=${encodeURIComponent(TOKEN)}`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const data = await response.json();
  return data.icon;
}

async function uploadSound(file) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`/api/sound/upload?token=${encodeURIComponent(TOKEN)}`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return await response.json();
}

function makeSoundField(params, setParam) {
  const row = document.createElement("div");
  row.className = "field-row";
  const label = document.createElement("label");
  label.textContent = "Ses Dosyası";

  const column = document.createElement("div");

  const select = document.createElement("select");
  const renderOptions = () => {
    select.innerHTML = "";
    const options = [{ file: "", label: "Seç…" }, ...sources.sounds];
    options.forEach((s) => {
      const optionEl = document.createElement("option");
      optionEl.value = s.file;
      optionEl.textContent = s.label;
      optionEl.selected = s.file === (params.file || "");
      select.appendChild(optionEl);
    });
  };
  renderOptions();
  select.addEventListener("change", () => setParam("file", select.value));

  const uploadBtn = document.createElement("button");
  uploadBtn.type = "button";
  uploadBtn.className = "upload-icon-btn";
  uploadBtn.textContent = "Ses Dosyası Yükle (WAV)";

  const fileInput = document.createElement("input");
  fileInput.type = "file";
  fileInput.accept = "audio/wav";
  fileInput.hidden = true;
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files[0];
    if (!file) return;
    try {
      const uploaded = await uploadSound(file);
      sources.sounds.push({ file: uploaded.file, label: uploaded.label });
      setParam("file", uploaded.file);
      renderOptions();
      select.value = uploaded.file;
    } catch (e) {
      uploadBtn.textContent = "Yükleme başarısız, tekrar dene";
    }
  });
  uploadBtn.addEventListener("click", () => fileInput.click());

  column.append(select, uploadBtn, fileInput);
  row.append(label, column);
  return row;
}

const MACRO_STEP_ACTIONS = Object.keys(ACTION_DEFS).filter(
  (key) => !["voicemeeter_gain", "voicemeeter_bus_gain", "hotkey_hold", "macro"].includes(key)
);

function makeMacroField(button, params, setParam) {
  const wrap = document.createElement("div");
  wrap.className = "macro-editor";

  const steps = params.steps || [];

  const renderSteps = () => {
    wrap.innerHTML = "";
    steps.forEach((step, index) => {
      wrap.appendChild(renderMacroStep(step, index));
    });

    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.className = "upload-icon-btn";
    addBtn.textContent = "+ Adım Ekle";
    addBtn.addEventListener("click", () => {
      const defKey = MACRO_STEP_ACTIONS[0];
      const def = ACTION_DEFS[defKey];
      steps.push({ defKey, action: def.action || defKey, params: def.defaultParams(), delay_ms: 0 });
      setParam("steps", steps);
      renderSteps();
    });
    wrap.appendChild(addBtn);
  };

  function renderMacroStep(step, index) {
    const stepRow = document.createElement("div");
    stepRow.className = "macro-step";

    const header = document.createElement("div");
    header.className = "macro-step-header";

    const actionSelect = document.createElement("select");
    MACRO_STEP_ACTIONS.forEach((defKey) => {
      const optionEl = document.createElement("option");
      optionEl.value = defKey;
      optionEl.textContent = ACTION_DEFS[defKey].label;
      optionEl.selected = defKey === (step.defKey || step.action);
      actionSelect.appendChild(optionEl);
    });
    actionSelect.addEventListener("change", () => {
      const def = ACTION_DEFS[actionSelect.value];
      step.defKey = actionSelect.value;
      step.action = def.action || step.defKey;
      step.params = def.defaultParams();
      setParam("steps", steps);
      renderSteps();
    });

    const delayInput = document.createElement("input");
    delayInput.type = "text";
    delayInput.inputMode = "numeric";
    delayInput.placeholder = "gecikme (ms)";
    delayInput.value = step.delay_ms || 0;
    delayInput.addEventListener("change", () => {
      const parsed = parseInt(delayInput.value, 10);
      step.delay_ms = Number.isFinite(parsed) ? Math.max(0, parsed) : 0;
      setParam("steps", steps);
    });

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "inspector-delete";
    removeBtn.textContent = "Sil";
    removeBtn.addEventListener("click", () => {
      steps.splice(index, 1);
      setParam("steps", steps);
      renderSteps();
    });

    header.append(actionSelect, delayInput, removeBtn);
    stepRow.appendChild(header);

    // adimin kendi params formu (mevcut makeActionParamsFields'i sahte bir buton uzerinden reuse eder)
    const fakeButton = { action: step.action, params: step.params, icon: "", label: "" };
    const stepSetParam = (key, value) => {
      step.params = { ...step.params, [key]: value };
      setParam("steps", steps);
    };
    stepRow.appendChild(makeActionParamsFieldsFor(fakeButton, stepSetParam));

    return stepRow;
  }

  renderSteps();
  return wrap;
}

function makeIconField(button) {
  const row = document.createElement("div");
  row.className = "field-row icon-field-row";
  const label = document.createElement("label");
  label.textContent = "İkon";

  const column = document.createElement("div");

  const grid = document.createElement("div");
  grid.className = "icon-grid";
  ICON_CHOICES.forEach((iconUrl) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = button.icon === iconUrl ? "active" : "";
    const img = document.createElement("img");
    img.src = iconUrl;
    btn.appendChild(img);
    btn.addEventListener("click", () => {
      button.icon = iconUrl;
      renderGrid();
      renderInspector();
      scheduleSave();
    });
    grid.appendChild(btn);
  });

  const uploadBtn = document.createElement("button");
  uploadBtn.type = "button";
  uploadBtn.className = "upload-icon-btn";
  uploadBtn.textContent = "Özel Görsel Yükle";

  const fileInput = document.createElement("input");
  fileInput.type = "file";
  fileInput.accept = "image/png,image/jpeg,image/webp,image/gif";
  fileInput.hidden = true;
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files[0];
    if (!file) return;
    try {
      button.icon = await uploadCustomIcon(file);
      renderGrid();
      renderInspector();
      scheduleSave();
    } catch (e) {
      uploadBtn.textContent = "Yükleme başarısız, tekrar dene";
    }
  });
  uploadBtn.addEventListener("click", () => fileInput.click());

  column.append(grid, uploadBtn, fileInput);

  const isCustomIcon = button.icon && (button.icon.startsWith("/api/icon/custom/") || button.icon.startsWith("/api/icon/steam/"));
  if (isCustomIcon) {
    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "upload-icon-btn";
    removeBtn.textContent = "Özel Görseli Kaldır";
    removeBtn.addEventListener("click", () => {
      button.icon = ACTION_DEFS[button.action]?.icon || ICON_CHOICES[0];
      renderGrid();
      renderInspector();
      scheduleSave();
    });
    column.appendChild(removeBtn);
  }

  row.append(label, column);
  return row;
}

function makeHotkeyField(params, setParam) {
  const row = document.createElement("div");
  row.className = "field-row";
  const label = document.createElement("label");
  label.textContent = "Tuşlar";

  const captureBtn = document.createElement("button");
  captureBtn.type = "button";
  captureBtn.className = "hotkey-capture";
  captureBtn.textContent = (params.keys || []).length ? params.keys.join("+") : "Tıkla, tuşlara bas";

  let listening = false;
  let pressed = [];

  function onKeyDown(event) {
    event.preventDefault();
    const key = MODIFIER_KEYS[event.key] || event.key.toLowerCase();
    if (!pressed.includes(key)) pressed.push(key);
    captureBtn.textContent = pressed.join("+");
  }

  function onKeyUp() {
    if (pressed.length === 0) return;
    setParam("keys", pressed);
    stopListening();
  }

  function stopListening() {
    listening = false;
    captureBtn.classList.remove("listening");
    document.removeEventListener("keydown", onKeyDown);
    document.removeEventListener("keyup", onKeyUp);
  }

  captureBtn.addEventListener("click", () => {
    if (listening) {
      stopListening();
      return;
    }
    listening = true;
    pressed = [];
    captureBtn.classList.add("listening");
    captureBtn.textContent = "Tuşlara bas…";
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("keyup", onKeyUp);
  });

  row.append(label, captureBtn);
  return row;
}

function makeStripField(params, setParam) {
  const options = sources.voicemeeterStrips.length
    ? sources.voicemeeterStrips.map((s) => ({ value: s.index, label: s.label }))
    : [{ value: params.strip_index ?? 0, label: `Strip ${params.strip_index ?? 0}` }];
  return makeSelectField("Voicemeeter Strip", options, params.strip_index ?? 0, (val) =>
    setParam("strip_index", parseInt(val, 10))
  );
}

function makeRouteBusField(params, setParam) {
  const row = document.createElement("div");
  row.className = "field-row";
  const label = document.createElement("label");
  label.textContent = "Hedef Bus";
  const group = document.createElement("div");
  group.className = "bus-group";
  ["A1", "A2", "A3", "B1", "B2", "B3"].forEach((bus) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = bus;
    btn.className = params.bus === bus ? "active" : "";
    btn.addEventListener("click", () => {
      setParam("bus", bus);
      renderInspector();
    });
    group.appendChild(btn);
  });
  row.append(label, group);
  return row;
}

function makeVoicemeeterBusField(params, setParam) {
  const options = sources.voicemeeterBuses.length
    ? sources.voicemeeterBuses.map((b) => ({ value: b.index, label: b.label }))
    : [{ value: params.bus_index ?? 0, label: `Bus ${params.bus_index ?? 0}` }];
  return makeSelectField("Voicemeeter Bus", options, params.bus_index ?? 0, (val) =>
    setParam("bus_index", parseInt(val, 10))
  );
}

function makeDefaultValueField(params, setParam) {
  const row = document.createElement("div");
  row.className = "field-row";
  const label = document.createElement("label");
  label.textContent = "Varsayılan (dB)";
  const input = document.createElement("input");
  input.type = "text";
  input.inputMode = "decimal";
  input.value = params.default_value ?? 0;
  input.addEventListener("change", () => {
    const parsed = parseFloat(input.value);
    setParam("default_value", Number.isFinite(parsed) ? parsed : 0);
  });
  row.append(label, input);
  return row;
}

// WiZ: tek ampul ya da hepsi; params.bulbs bos = tumu
function makeWizBulbField(params, setParam) {
  const options = [{ value: "", label: "Tümü" }].concat(
    (sources.wizBulbs || []).map((b) => ({ value: b.ip, label: b.room ? `${b.name} (${b.room})` : b.name }))
  );
  return makeSelectField("Işık", options, (params.bulbs || [])[0] || "", (val) => setParam("bulbs", val ? [val] : []));
}

function makeMonitorField(params, setParam) {
  const options = sources.monitors.length
    ? sources.monitors.map((m) => ({ value: m.index, label: m.label }))
    : [{ value: params.monitor_index ?? 0, label: `Ekran ${(params.monitor_index ?? 0) + 1}` }];
  return makeSelectField("Ekran", options, params.monitor_index ?? 0, (val) =>
    setParam("monitor_index", parseInt(val, 10))
  );
}

// Uygulama Aç: Başlat menüsünden seç, ya da dosya gezgini, ya da yolu elle yaz
function makeAppPicker(button, params, setParam) {
  const wrap = document.createElement("div");
  const pathRow = makeTextField("Dosya Yolu", params.path || "", (val) => setParam("path", val));
  const pathInput = pathRow.querySelector("input");
  const apply = (name, path) => {
    pathInput.value = path;
    setParam("path", path);
    const label = (button.label || "").trim();
    if (name && (!label || label === ACTION_DEFS.launch_app.label)) {
      button.label = name;
      renderGrid();
    }
  };
  const apps = sources.apps || [];
  if (apps.length) {
    const options = [{ value: "", label: "Yüklü uygulamalardan seç…" }, ...apps.map((a, i) => ({ value: i, label: a.name }))];
    const current = apps.findIndex((a) => a.path === params.path);
    wrap.appendChild(
      makeSelectField("Uygulama", options, current >= 0 ? current : "", (val) => {
        if (val !== "") apply(apps[Number(val)].name, apps[Number(val)].path);
      })
    );
  }
  wrap.appendChild(pathRow);
  if (window.pywebview && window.pywebview.api && window.pywebview.api.pick_file) {
    const browse = document.createElement("button");
    browse.type = "button";
    browse.textContent = "Dosya seç…";
    browse.addEventListener("click", async () => {
      const picked = await window.pywebview.api.pick_file();
      if (picked) apply(picked.split("\\").pop().replace(/\.[^.]+$/, ""), picked);
    });
    wrap.appendChild(browse);
  }
  return wrap;
}

function makeSteamField(button, params, setParam) {
  if (!sources.steamGames.length) {
    return makeTextField("Steam AppID", params.appid || "", (val) => setParam("appid", val));
  }
  const options = [{ value: "", label: "Seç…" }, ...sources.steamGames.map((g) => ({ value: g.appid, label: g.name }))];
  return makeSelectField("Steam Oyunu", options, params.appid || "", (val) => {
    const previousGame = sources.steamGames.find((g) => g.appid === button.params.appid);
    setParam("appid", val);
    if (val) {
      // etiket bos, varsayilan ya da onceki oyunun adiysa yeni oyunun adini yaz;
      // kullanicinin elle verdigi ozel etikete dokunma
      const game = sources.steamGames.find((g) => g.appid === val);
      const label = (button.label || "").trim();
      const isAutoLabel =
        !label || label === ACTION_DEFS.steam_launch.label || (previousGame && label === previousGame.name);
      if (game && isAutoLabel) button.label = game.name;
      button.icon = `/api/icon/steam/${val}`;
      renderGrid();
      renderInspector();
    }
  });
}

function makeActionParamsFields(button) {
  const setParam = (key, value) => {
    button.params = { ...button.params, [key]: value };
    scheduleSave();
  };
  return makeActionParamsFieldsFor(button, setParam);
}

function makeActionParamsFieldsFor(button, setParam) {
  const container = document.createElement("div");
  const params = button.params || {};

  switch (button.action) {
    case "hotkey":
    case "hotkey_hold":
      container.appendChild(makeHotkeyField(params, setParam));
      break;
    case "steam_launch":
      container.appendChild(makeSteamField(button, params, setParam));
      break;
    case "voicemeeter_mute":
      container.appendChild(makeStripField(params, setParam));
      break;
    case "voicemeeter_gain":
      container.appendChild(makeStripField(params, setParam));
      container.appendChild(makeDefaultValueField(params, setParam));
      break;
    case "voicemeeter_route":
      container.appendChild(makeStripField(params, setParam));
      container.appendChild(makeRouteBusField(params, setParam));
      break;
    case "voicemeeter_bus_mute":
      container.appendChild(makeVoicemeeterBusField(params, setParam));
      break;
    case "voicemeeter_bus_gain":
      container.appendChild(makeVoicemeeterBusField(params, setParam));
      container.appendChild(makeDefaultValueField(params, setParam));
      break;
    case "discord_screenshare":
      container.appendChild(makeMonitorField(params, setParam));
      break;
    case "discord_stream_sound":
    case "discord_stop_share":
    case "discord_leave_channel":
    case "discord_camera_toggle":
      break;
    case "wiz_toggle":
      container.appendChild(makeWizBulbField(params, setParam));
      break;
    case "wiz_brightness":
      container.appendChild(makeWizBulbField(params, setParam));
      container.appendChild(makeTextField("Parlaklık (10-100)", String(params.dimming ?? 50), (val) => setParam("dimming", parseInt(val, 10) || 50)));
      break;
    case "discord_join_channel":
      container.appendChild(makeTextField("Sunucu (Guild) ID", params.guild_id || "", (val) => setParam("guild_id", val)));
      container.appendChild(makeTextField("Kanal ID", params.channel_id || "", (val) => setParam("channel_id", val)));
      break;
    case "launch_app":
      container.appendChild(makeAppPicker(button, params, setParam));
      break;
    case "open_url":
      container.appendChild(makeTextField("URL", params.url || "", (val) => setParam("url", val)));
      container.appendChild(
        makeSelectField(
          "Tarayıcı",
          [
            { value: "default", label: "Varsayılan" },
            { value: "chrome", label: "Chrome" },
            { value: "edge", label: "Edge" },
            { value: "firefox", label: "Firefox" },
          ],
          params.browser || "default",
          (val) => setParam("browser", val)
        )
      );
      break;
    case "play_sound":
      container.appendChild(makeSoundField(params, setParam));
      break;
    case "macro":
      container.appendChild(makeMacroField(button, params, setParam));
      break;
  }
  return container;
}

function renderInspector() {
  const button = findSelectedButton();
  const inspectorEl = document.getElementById("inspector");
  if (!button) {
    inspectorEl.hidden = true;
    return;
  }
  inspectorEl.hidden = false;
  inspectorEl.innerHTML = "";

  const title = document.createElement("h3");
  title.textContent = ACTION_DEFS[button.action]?.label || button.action;
  inspectorEl.appendChild(title);

  inspectorEl.appendChild(
    makeTextField("Etiket", button.label, (val) => {
      button.label = val;
      renderGrid();
      scheduleSave();
    })
  );
  inspectorEl.appendChild(makeIconField(button));
  inspectorEl.appendChild(makeActionParamsFields(button));

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "inspector-copy";
  copyBtn.textContent = "📋 Kopyala";
  copyBtn.addEventListener("click", () => {
    buttonClipboard = JSON.parse(JSON.stringify(button));
    renderGrid();
  });
  inspectorEl.appendChild(copyBtn);

  const deleteBtn = document.createElement("button");
  deleteBtn.type = "button";
  deleteBtn.className = "inspector-delete";
  deleteBtn.textContent = "Butonu Sil";
  deleteBtn.addEventListener("click", () => {
    const page = currentPage();
    if (!page) return;
    const idx = page.buttons.findIndex((b) => b.id === button.id);
    if (idx !== -1) removeButtonAt(idx);
  });
  inspectorEl.appendChild(deleteBtn);
}

// --- QR popover ---

function closeOtherPopovers(exceptId) {
  ["qr-popover", "bridge-popover", "history-popover", "settings-popover", "files-popover"].forEach((id) => {
    if (id !== exceptId) document.getElementById(id).hidden = true;
  });
}

document.getElementById("qr-toggle").addEventListener("click", () => {
  const popover = document.getElementById("qr-popover");
  closeOtherPopovers("qr-popover");
  popover.hidden = !popover.hidden;
  if (!popover.hidden) {
    document.getElementById("qr").src = `/api/qr?token=${encodeURIComponent(TOKEN)}`;
  }
});

// --- bridge token popover ---

let bridgeTokenCache = null;

function setBridgeDots(state) {
  // state: "connected" | "disconnected" | null (bilinmiyor)
  [document.getElementById("bridge-dot"), document.getElementById("bridge-status-dot")].forEach((dot) => {
    dot.classList.remove("connected", "disconnected");
    if (state) dot.classList.add(state);
  });
}

async function refreshBridgeStatus() {
  try {
    const response = await fetch(`/api/bridge-token?token=${encodeURIComponent(TOKEN)}`);
    if (!response.ok) throw new Error();
    const data = await response.json();
    bridgeTokenCache = data.bridge_token;
    setBridgeDots(data.bridge_connected ? "connected" : "disconnected");
    return data;
  } catch (e) {
    setBridgeDots(null);
    return null;
  }
}

refreshBridgeStatus();
setInterval(refreshBridgeStatus, 5000);

document.getElementById("bridge-toggle").addEventListener("click", async () => {
  const popover = document.getElementById("bridge-popover");
  closeOtherPopovers("bridge-popover");
  popover.hidden = !popover.hidden;
  if (popover.hidden) return;

  const statusEl = document.getElementById("bridge-status");
  const tokenEl = document.getElementById("bridge-token-display");
  statusEl.textContent = "Yükleniyor…";
  const data = await refreshBridgeStatus();
  if (!data) {
    statusEl.textContent = "Yüklenemedi";
    return;
  }
  statusEl.textContent = data.bridge_connected
    ? "✅ BetterDiscord plugin bağlı"
    : "⚠️ Bağlı değil — plugin ayarlarında token'ı kontrol et";
  tokenEl.textContent = data.bridge_token;
});

// --- history / backup popover ---

function formatBackupTimestamp(unixSeconds) {
  const date = new Date(unixSeconds * 1000);
  return date.toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

async function loadBackupList() {
  const listEl = document.getElementById("backup-list");
  listEl.innerHTML = "";
  const loading = document.createElement("p");
  loading.className = "backup-empty";
  loading.textContent = "Yükleniyor…";
  listEl.appendChild(loading);
  try {
    const response = await fetch(`/api/backups?token=${encodeURIComponent(TOKEN)}`);
    if (!response.ok) throw new Error();
    const backups = await response.json();
    listEl.innerHTML = "";
    if (!backups.length) {
      const empty = document.createElement("p");
      empty.className = "backup-empty";
      empty.textContent = "Henüz kayıtlı sürüm yok.";
      listEl.appendChild(empty);
      return;
    }
    backups.forEach((backup) => {
      const row = document.createElement("div");
      row.className = "backup-item";
      const dateEl = document.createElement("span");
      dateEl.textContent = formatBackupTimestamp(backup.modified);
      const restoreBtn = document.createElement("button");
      restoreBtn.type = "button";
      restoreBtn.textContent = "Bu sürüme dön";
      restoreBtn.addEventListener("click", () => restoreBackupVersion(backup.filename));
      row.append(dateEl, restoreBtn);
      listEl.appendChild(row);
    });
  } catch (e) {
    listEl.innerHTML = "";
    const errEl = document.createElement("p");
    errEl.className = "backup-empty";
    errEl.textContent = "Yüklenemedi";
    listEl.appendChild(errEl);
  }
}

async function restoreBackupVersion(filename) {
  if (!confirm("Bu sürüme dönülsün mü? Mevcut hali de otomatik yedeklenecek.")) return;
  try {
    const response = await fetch(`/api/backups/${encodeURIComponent(filename)}/restore?token=${encodeURIComponent(TOKEN)}`, {
      method: "POST",
    });
    if (!response.ok) throw new Error();
    undoStack = [];
    redoStack = [];
    closeInspector();
    await loadConfig();
    await loadBackupList();
  } catch (e) {
    alert("Geri yükleme başarısız oldu.");
  }
}

document.getElementById("history-toggle").addEventListener("click", async () => {
  const popover = document.getElementById("history-popover");
  closeOtherPopovers("history-popover");
  popover.hidden = !popover.hidden;
  if (popover.hidden) return;
  updateHistoryButtons();
  await loadBackupList();
});

// --- settings popover ---

document.getElementById("settings-toggle").addEventListener("click", async () => {
  const popover = document.getElementById("settings-popover");
  closeOtherPopovers("settings-popover");
  popover.hidden = !popover.hidden;
  if (popover.hidden) return;

  const checkbox = document.getElementById("autostart-checkbox");
  const note = document.getElementById("autostart-note");
  try {
    const response = await fetch(`/api/settings/autostart?token=${encodeURIComponent(TOKEN)}`);
    if (!response.ok) throw new Error();
    const data = await response.json();
    checkbox.checked = data.enabled;
    checkbox.disabled = !data.supported;
    note.textContent = data.supported ? "" : "Bu ayar sadece paketlenmiş (.exe) sürümde kullanılabilir.";
  } catch (e) {
    note.textContent = "Yüklenemedi";
  }

  document.getElementById("grid-columns-input").value = config.grid_columns ?? 5;
  document.getElementById("grid-rows-input").value = config.grid_rows ?? 3;
  document.getElementById("stack-pages-checkbox").checked = Boolean(config.stack_pages);

  renderMediaKeysSettings();
});

// --- medya tuşları (klavye knob/volume) ayarları ---

const MEDIA_KEYS_TARGET_TYPE_LABELS = { strip: "Giriş (Strip)", bus: "Çıkış (Bus)" };

function renderMediaKeysSettings() {
  const mediaKeys = config.media_keys ?? (config.media_keys = {
    enabled: false,
    target_type: "strip",
    target_index: 0,
    step_db: 3.0,
    up_keys: [],
    down_keys: [],
    mute_keys: [],
    osd_enabled: true,
    osd_x: null,
    osd_y: null,
  });

  document.getElementById("media-keys-enabled-checkbox").checked = mediaKeys.enabled;
  document.getElementById("osd-enabled-checkbox").checked = mediaKeys.osd_enabled !== false;
  renderOsdPlacementButton();
  document.getElementById("media-keys-step-input").value = mediaKeys.step_db;
  renderMediaKeysCaptureButton("media-keys-up-capture", mediaKeys.up_keys, "Volume Up (varsayılan)");
  renderMediaKeysCaptureButton("media-keys-down-capture", mediaKeys.down_keys, "Volume Down (varsayılan)");
  renderMediaKeysCaptureButton("media-keys-mute-capture", mediaKeys.mute_keys, "Volume Mute (varsayılan)");

  const typeSelect = document.getElementById("media-keys-target-type");
  typeSelect.innerHTML = "";
  Object.entries(MEDIA_KEYS_TARGET_TYPE_LABELS).forEach(([value, label]) => {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = label;
    opt.selected = value === mediaKeys.target_type;
    typeSelect.appendChild(opt);
  });

  renderMediaKeysTargetIndexOptions();
}

function renderMediaKeysTargetIndexOptions() {
  const mediaKeys = config.media_keys;
  const indexSelect = document.getElementById("media-keys-target-index");
  const channels = mediaKeys.target_type === "bus" ? sources.voicemeeterBuses : sources.voicemeeterStrips;
  const options = channels.length
    ? channels
    : [{ index: mediaKeys.target_index ?? 0, label: `#${mediaKeys.target_index ?? 0}` }];

  indexSelect.innerHTML = "";
  options.forEach((channel) => {
    const opt = document.createElement("option");
    opt.value = channel.index;
    opt.textContent = channel.label;
    opt.selected = channel.index === mediaKeys.target_index;
    indexSelect.appendChild(opt);
  });
}

function renderMediaKeysCaptureButton(buttonId, keys, placeholder) {
  const btn = document.getElementById(buttonId);
  if (!btn.dataset.wired) {
    wireMediaKeysCaptureButton(btn);
    btn.dataset.wired = "1";
  }
  btn.textContent = keys && keys.length ? keys.join("+") : placeholder;
}

const MEDIA_KEYS_CAPTURE_FIELDS = {
  "media-keys-up-capture": "up_keys",
  "media-keys-down-capture": "down_keys",
  "media-keys-mute-capture": "mute_keys",
};

function wireMediaKeysCaptureButton(btn) {
  const field = MEDIA_KEYS_CAPTURE_FIELDS[btn.id];
  let listening = false;
  let pressed = [];

  function onKeyDown(event) {
    event.preventDefault();
    const key = MODIFIER_KEYS[event.key] || event.key.toLowerCase();
    if (!pressed.includes(key)) pressed.push(key);
    btn.textContent = pressed.join("+");
  }

  function onKeyUp() {
    if (pressed.length === 0) return;
    config.media_keys[field] = pressed;
    stopListening();
    scheduleSave();
  }

  function stopListening() {
    listening = false;
    btn.classList.remove("listening");
    document.removeEventListener("keydown", onKeyDown);
    document.removeEventListener("keyup", onKeyUp);
  }

  btn.addEventListener("click", () => {
    if (listening) {
      stopListening();
      return;
    }
    listening = true;
    pressed = [];
    btn.classList.add("listening");
    btn.textContent = "Tuşlara bas…";
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("keyup", onKeyUp);
  });
}

["media-keys-up-clear", "media-keys-down-clear", "media-keys-mute-clear"].forEach((clearBtnId) => {
  const captureBtnId = clearBtnId.replace("-clear", "-capture");
  document.getElementById(clearBtnId).addEventListener("click", () => {
    config.media_keys[MEDIA_KEYS_CAPTURE_FIELDS[captureBtnId]] = [];
    renderMediaKeysSettings();
    scheduleSave();
  });
});

document.getElementById("media-keys-enabled-checkbox").addEventListener("change", (event) => {
  config.media_keys.enabled = event.target.checked;
  scheduleSave();
});

document.getElementById("media-keys-target-type").addEventListener("change", (event) => {
  config.media_keys.target_type = event.target.value;
  renderMediaKeysTargetIndexOptions();
  config.media_keys.target_index = parseInt(document.getElementById("media-keys-target-index").value, 10) || 0;
  scheduleSave();
});

document.getElementById("media-keys-target-index").addEventListener("change", (event) => {
  config.media_keys.target_index = parseInt(event.target.value, 10);
  scheduleSave();
});

document.getElementById("media-keys-step-input").addEventListener("change", (event) => {
  const step = parseFloat(event.target.value);
  if (Number.isFinite(step) && step > 0) config.media_keys.step_db = step;
  scheduleSave();
});

// --- ekran üstü ses göstergesi (OSD) ---

// Yerleştirme modunun tek doğruluk kaynağı sunucudan dönen `active` alanı:
// istek başarısız olursa mod sunucuda ne durumdaysa öyle kalır, buton da onu
// yansıtır (yoksa moddan çıkmak iki tık sürer).
let osdPlacementActive = false;

function renderOsdPositionHint(message) {
  const hint = document.getElementById("osd-position-hint");
  if (message) {
    hint.textContent = message;
    return;
  }
  if (osdPlacementActive) {
    hint.textContent = "Göstergeyi istediğin ekrana sürükle, sonra Konumu kaydet'e bas.";
    return;
  }
  const mediaKeys = config.media_keys ?? {};
  hint.textContent =
    mediaKeys.osd_x === null || mediaKeys.osd_x === undefined
      ? "Varsayılan konum: ana ekranın alt ortası."
      : `Konum: X ${mediaKeys.osd_x}, Y ${mediaKeys.osd_y}`;
}

function renderOsdPlacementButton(message) {
  const button = document.getElementById("osd-placement-btn");
  const enabled = (config.media_keys ?? {}).osd_enabled !== false;
  button.textContent = osdPlacementActive ? "Konumu kaydet" : "Konumu ayarla";
  button.classList.toggle("active", osdPlacementActive);
  // gösterge kapalıyken yerleştirme modu kartı ekrana getirmesin
  button.disabled = !enabled && !osdPlacementActive;
  renderOsdPositionHint(message);
}

document.getElementById("osd-enabled-checkbox").addEventListener("change", (event) => {
  config.media_keys.osd_enabled = event.target.checked;
  renderOsdPlacementButton();
  scheduleSave();
});

async function setOsdPlacement(active) {
  const response = await fetch(`/api/osd/placement?token=${encodeURIComponent(TOKEN)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ active }),
  });
  if (!response.ok) throw new Error(`placement isteği başarısız: ${response.status}`);
  return response.json();
}

document.getElementById("osd-placement-btn").addEventListener("click", async () => {
  const button = document.getElementById("osd-placement-btn");
  const leaving = osdPlacementActive;
  button.disabled = true;
  try {
    const result = await setOsdPlacement(!leaving);
    osdPlacementActive = Boolean(result.active);
    if (leaving) {
      config.media_keys.osd_x = result.x;
      config.media_keys.osd_y = result.y;
      renderOsdPlacementButton();
      scheduleSave();
    } else {
      renderOsdPlacementButton();
    }
  } catch (error) {
    console.error(error);
    renderOsdPlacementButton(
      leaving
        ? "Yerleştirme modu kapatılamadı, tekrar dene."
        : "Gösterge şu an kullanılamıyor (MacroDeck'i yeniden başlatmayı dene)."
    );
  } finally {
    button.disabled = false;
  }
});

// Configurator penceresi yerleştirme modunda kapatılırsa kart ekranda fare
// olayı alan halde kalır ve odağı çalar - kapanışta modu bırak. (Sunucuda
// ayrıca bir zaman aşımı var, bu ilk savunma.)
window.addEventListener("beforeunload", () => {
  if (!osdPlacementActive) return;
  const url = `/api/osd/placement?token=${encodeURIComponent(TOKEN)}`;
  const payload = JSON.stringify({ active: false });
  if (navigator.sendBeacon) {
    navigator.sendBeacon(url, new Blob([payload], { type: "application/json" }));
    return;
  }
  fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: payload, keepalive: true });
});

function updateGridSize() {
  const columns = parseInt(document.getElementById("grid-columns-input").value, 10);
  const rows = parseInt(document.getElementById("grid-rows-input").value, 10);
  if (Number.isFinite(columns) && columns >= 1) config.grid_columns = columns;
  if (Number.isFinite(rows) && rows >= 1) config.grid_rows = rows;
  renderGrid();
  scheduleSave();
}

// pywebview cercevesiz pencere: kontrol dugmeleri sadece uygulama icinde gorunur
window.addEventListener("pywebviewready", () => {
  const box = document.getElementById("win-controls");
  box.hidden = false;
  box.querySelectorAll("button").forEach((b) =>
    b.addEventListener("click", () => window.pywebview.api[b.dataset.win]())
  );
});

document.getElementById("stack-pages-checkbox").addEventListener("change", (event) => {
  config.stack_pages = event.target.checked;
  scheduleSave();
});

document.getElementById("grid-columns-input").addEventListener("change", updateGridSize);
document.getElementById("grid-rows-input").addEventListener("change", updateGridSize);

document.getElementById("autostart-checkbox").addEventListener("change", async (event) => {
  const note = document.getElementById("autostart-note");
  try {
    const response = await fetch(`/api/settings/autostart?token=${encodeURIComponent(TOKEN)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: event.target.checked }),
    });
    if (!response.ok) throw new Error();
  } catch (e) {
    event.target.checked = !event.target.checked;
    note.textContent = "Kaydedilemedi";
  }
});

// --- init ---

// --- disari tiklayinca kapat ---

document.addEventListener("click", (event) => {
  // event.target degil composedPath() kullanilir: bir hucreye tiklamak
  // selectButton() -> renderGrid() zinciriyle o hucreyi ayni click'in
  // bubble fazi bitmeden DOM'dan sokup yerine yenisini koyuyor. target
  // artik agactan kopmus oluyor, contains() bu yuzden yanlislikla "disari
  // tiklandi" sanip paneli az once actigi gibi hemen kapatiyordu.
  // composedPath() dispatch basinda sabitlenir, sonraki DOM mutasyonundan
  // etkilenmez.
  const path = event.composedPath();

  ["qr-popover", "bridge-popover", "history-popover", "settings-popover", "files-popover"].forEach((id) => {
    const popover = document.getElementById(id);
    if (popover.hidden) return;
    const toggle = document.getElementById(id.replace("-popover", "-toggle"));
    if (path.includes(popover) || (toggle && path.includes(toggle))) return;
    popover.hidden = true;
  });

  const inspectorEl = document.getElementById("inspector");
  if (!inspectorEl.hidden) {
    const gridEl = document.getElementById("button-grid");
    if (!path.includes(inspectorEl) && !path.includes(gridEl)) {
      closeInspector();
    }
  }
});

document.getElementById("pin-display").textContent = `PIN: ${TOKEN}`;
fetch(`/api/version?token=${encodeURIComponent(TOKEN)}`)
  .then((response) => (response.ok ? response.json() : null))
  .then((data) => {
    if (data) document.getElementById("app-version").textContent = `v${data.version}`;
  })
  .catch(() => {});
document.getElementById("library-search").addEventListener("input", (event) => {
  renderLibrary(event.target.value);
});
renderLibrary();
loadConfig();
loadSources();


// --- Dosya aktarımı: pencereye sürükle-bırak ---

const fmtSize = (n) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

function fileApi(path, options) {
  const sep = path.includes("?") ? "&" : "?";
  return fetch(`${path}${sep}token=${encodeURIComponent(TOKEN)}`, options);
}

function renderFileList(listId, files, base) {
  const ul = document.getElementById(listId);
  const isInbox = listId === "inbox-list";
  ul.replaceChildren();
  if (!files.length) {
    const li = document.createElement("li");
    li.className = "hint";
    li.textContent = "Boş";
    ul.appendChild(li);
    return;
  }
  files.forEach((f) => {
    const li = document.createElement("li");
    const name = document.createElement(isInbox ? "a" : "span");
    name.textContent = `${f.name} · ${fmtSize(f.size)}`;
    if (isInbox) name.href = `${base}/${encodeURIComponent(f.name)}?token=${encodeURIComponent(TOKEN)}`;
    const del = document.createElement("button");
    del.type = "button";
    del.textContent = "×";
    del.title = "Sil";
    del.addEventListener("click", async () => {
      await fileApi(`${isInbox ? "/api/inbox" : "/api/outbox"}/${encodeURIComponent(f.name)}`, { method: "DELETE" });
      refreshFiles();
    });
    li.append(name, del);
    ul.appendChild(li);
  });
}

async function refreshFiles() {
  try {
    const [out, inn] = await Promise.all([
      fileApi("/api/files").then((r) => r.json()),
      fileApi("/api/inbox").then((r) => r.json()),
    ]);
    renderFileList("outbox-list", out.files, "/api/files");
    renderFileList("inbox-list", inn.files, "/api/inbox");
  } catch (e) {
    /* liste yüklenemedi: panel yeniden açılınca tekrar dener */
  }
}

async function sendDropped(files) {
  const text = document.getElementById("drop-text");
  for (const file of files) {
    text.textContent = `Gönderiliyor: ${file.name}`;
    const res = await fileApi(`/api/outbox/upload?name=${encodeURIComponent(file.name)}`, { method: "POST", body: file });
    if (!res.ok) text.textContent = `Gönderilemedi: ${file.name}`;
  }
  if (text.textContent.startsWith("Gönderiliyor")) text.textContent = "Dosyaları buraya sürükle";
  refreshFiles();
}

window.addEventListener("pywebviewready", () => {
  const btn = document.getElementById("open-inbox");
  btn.hidden = false;
  btn.addEventListener("click", () => window.pywebview.api.open_files_folder("Gelen"));
});

document.getElementById("files-toggle").addEventListener("click", () => {
  const popover = document.getElementById("files-popover");
  closeOtherPopovers("files-popover");
  popover.hidden = !popover.hidden;
  if (!popover.hidden) refreshFiles();
});

// pencerenin herhangi bir yerine bırakılan dosya telefona gider; panel açılır
["dragenter", "dragover"].forEach((type) =>
  window.addEventListener(type, (e) => {
    if (!e.dataTransfer || !Array.from(e.dataTransfer.types).includes("Files")) return;
    e.preventDefault();
    document.getElementById("files-popover").hidden = false;
    document.getElementById("drop-zone").classList.add("over");
  })
);
window.addEventListener("dragleave", (e) => {
  if (e.relatedTarget === null) document.getElementById("drop-zone").classList.remove("over");
});
window.addEventListener("drop", (e) => {
  if (!e.dataTransfer || !e.dataTransfer.files.length) return;
  e.preventDefault();
  document.getElementById("drop-zone").classList.remove("over");
  sendDropped(Array.from(e.dataTransfer.files));
});
