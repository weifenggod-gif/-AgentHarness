/* ================= 状态 ================= */
const S = {
  theme: "light", autoLoop: false, model: "未配置", busy: false,
  sessions: [], currentId: null, plugins: [], attachments: [],
  settingsPage: "general", pluginForm: null, renameTarget: null, ctxTarget: null,
};

const THEME_LABELS = {
  light: "浅色", dark: "深色", nord: "北欧",
  sepia: "暖褐", forest: "森林", sky: "天空",
};

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
            '"': "&quot;", "'": "&#39;" }[m]));

/* ================= 网络 ================= */
async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" }, ...opts,
  });
  if (!res.ok) {
    let msg = String(res.status);
    try { const j = await res.json(); msg = j.error || msg; } catch (e) {}
    throw new Error(msg);
  }
  return res.json();
}

/* ================= Toast ================= */
let toastTimer = null;
function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2200);
}

/* ================= 主题 ================= */
function applyTheme(name) {
  S.theme = name;
  document.documentElement.setAttribute("data-theme", name);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    const c = getComputedStyle(document.documentElement)
      .getPropertyValue("--bg-sidebar").trim();
    if (c) meta.setAttribute("content", c);
  }
}

function themeVar(themeName, vars) {
  const tmp = document.createElement("div");
  tmp.setAttribute("data-theme", themeName);
  tmp.style.cssText = "position:absolute;left:-9999px;";
  document.body.appendChild(tmp);
  const cs = getComputedStyle(tmp);
  const out = vars.map((v) => cs.getPropertyValue(v).trim());
  tmp.remove();
  return out;
}

/* ================= 抽屉 ================= */
function openDrawer() {
  $("sidebar").classList.add("open");
  $("scrim").classList.add("show");
}
function closeDrawer() {
  $("sidebar").classList.remove("open");
  $("scrim").classList.remove("show");
}

/* ================= 会话 ================= */
async function loadSessions() {
  try {
    const d = await api("/api/sessions");
    S.sessions = d.sessions || [];
    S.currentId = d.current_id;
    renderSessions();
  } catch (e) { console.warn("载入会话失败", e); }
}

function renderSessions() {
  const box = $("session-list");
  box.innerHTML = "";
  const list = [...S.sessions].sort(
    (a, b) => (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0) || b.updated - a.updated);
  list.forEach((s) => {
    const el = document.createElement("div");
    el.className = "session-item" + (s.id === S.currentId ? " active" : "");
    el.innerHTML = '<span class="title">' + (s.pinned ? "📌 " : "") +
      esc(s.title) + '</span><span class="more">⋯</span>';
    el.querySelector(".title").onclick = () => switchSession(s.id);
    el.querySelector(".more").onclick = (e) => {
      e.stopPropagation();
      showCtxMenu(e, s.id);
    };
    el.oncontextmenu = (e) => { e.preventDefault(); showCtxMenu(e, s.id); };
    box.appendChild(el);
  });
}

async function switchSession(id) {
  if (S.busy) return toast("正在执行，请先停止");
  try {
    await api("/api/switch", { method: "POST", body: JSON.stringify({ id }) });
    S.currentId = id;
    renderSessions();
    await loadHistory();
    closeDrawer();
  } catch (e) { toast("切换失败：" + e.message); }
}

async function createNewSession() {
  if (S.busy) return toast("正在执行，请先停止");
  try {
    await api("/api/new", { method: "POST", body: "{}" });
    await loadSessions();
    await loadHistory();
    S.attachments = [];
    renderAttachments();
    closeDrawer();
  } catch (e) { toast("创建失败：" + e.message); }
}

/* ---- 会话右键菜单 ---- */
function showCtxMenu(ev, sid) {
  S.ctxTarget = sid;
  const m = $("ctx-menu");
  const s = S.sessions.find((x) => x.id === sid) || {};
  m.querySelector('[data-act="pin"]').textContent = s.pinned ? "取消置顶" : "置顶";
  m.style.left = Math.min(ev.clientX, window.innerWidth - 172) + "px";
  m.style.top = Math.min(ev.clientY, window.innerHeight - 215) + "px";
  m.classList.add("show");
}
function hideCtxMenu() { $("ctx-menu").classList.remove("show"); }

async function ctxPin() {
  const sid = S.ctxTarget; hideCtxMenu();
  try {
    await api("/api/sessions/pin",
      { method: "POST", body: JSON.stringify({ id: sid }) });
    await loadSessions();
  } catch (e) { toast("操作失败：" + e.message); }
}

function ctxRename() {
  const sid = S.ctxTarget; hideCtxMenu();
  const s = S.sessions.find((x) => x.id === sid) || {};
  S.renameTarget = sid;
  $("rename-input").value = s.title || "";
  $("rename-modal").classList.add("show");
  setTimeout(() => $("rename-input").select(), 60);
}

async function doRename() {
  const title = $("rename-input").value.trim();
  if (!title) return toast("标题不能为空");
  try {
    await api("/api/sessions/rename",
      { method: "POST", body: JSON.stringify({ id: S.renameTarget, title }) });
    $("rename-modal").classList.remove("show");
    await loadSessions();
    toast("已重命名");
  } catch (e) { toast("重命名失败：" + e.message); }
}

function ctxExport() {
  const sid = S.ctxTarget; hideCtxMenu();
  window.location.href = "/api/sessions/export?id=" + encodeURIComponent(sid);
}

async function ctxDelete() {
  const sid = S.ctxTarget; hideCtxMenu();
  const s = S.sessions.find((x) => x.id === sid) || {};
  if (!confirm("确定删除「" + (s.title || "该对话") + "」？此操作不可恢复。")) return;
  try {
    await api("/api/sessions/delete",
      { method: "POST", body: JSON.stringify({ id: sid }) });
    await loadSessions();
    await loadHistory();
    toast("已删除");
  } catch (e) { toast("删除失败：" + e.message); }
}

/* ================= 消息渲染 ================= */
function showWelcome(show) {
  const w = $("welcome-screen");
  if (w) w.style.display = show ? "flex" : "none";
}
function clearChat() {
  $("chat-inner").querySelectorAll(".msg").forEach((n) => n.remove());
}

function renderMarkdown(text) {
  const raw = String(text ?? "");
  let html;
  if (window.marked && typeof window.marked.parse === "function") {
    try {
      // ⭐️ XSS 防御：marked 默认放行 HTML，禁用内联 HTML 与危险链接协议
      html = window.marked.parse(raw, { breaks: true });
      html = sanitizeHtml(html);
    } catch (e) {
      html = esc(raw).replace(/\n/g, "<br>");
    }
  } else {
    html = esc(raw).replace(/\n/g, "<br>");
  }
  return html;
}

/* ⭐️ 极简 HTML 清洗：去掉脚本/内联事件/危险协议 */
function sanitizeHtml(html) {
  const tpl = document.createElement("template");
  tpl.innerHTML = html;

  const BAD_TAGS = new Set(["script", "iframe", "object", "embed",
                            "link", "meta", "style", "form"]);
  tpl.content.querySelectorAll("*").forEach((el) => {
    const tag = el.tagName.toLowerCase();
    if (BAD_TAGS.has(tag)) {
      el.remove();
      return;
    }
    // 剥离所有 on* 事件属性
    for (const attr of Array.from(el.attributes)) {
      const name = attr.name.toLowerCase();
      const val = (attr.value || "").replace(/\s+/g, "").toLowerCase();
      if (name.startsWith("on")) {
        el.removeAttribute(attr.name);
        continue;
      }
      if ((name === "href" || name === "src" || name === "xlink:href") &&
          (val.startsWith("javascript:") || val.startsWith("data:text/html"))) {
        el.removeAttribute(attr.name);
      }
    }
    // 外链统一新窗口打开
    if (tag === "a" && el.getAttribute("href")) {
      el.setAttribute("target", "_blank");
      el.setAttribute("rel", "noopener noreferrer");
    }
  });
  return tpl.innerHTML;
}

/* ⭐️ 极简语法高亮（无依赖，覆盖常见语言关键字） */
const HL_KEYWORDS = new Set([
  "def", "class", "return", "if", "elif", "else", "for", "while", "try",
  "except", "finally", "with", "as", "import", "from", "in", "not", "and",
  "or", "is", "None", "True", "False", "lambda", "yield", "pass", "break",
  "continue", "raise", "assert", "global", "nonlocal", "async", "await",
  "const", "let", "var", "function", "new", "this", "typeof", "instanceof",
  "void", "null", "undefined", "switch", "case", "default", "do", "throw",
  "catch", "extends", "super", "public", "private", "static", "struct",
  "int", "float", "str", "bool", "list", "dict", "set", "tuple",
]);

function highlightCode(el) {
  el.querySelectorAll("pre code").forEach((code) => {
    if (code.dataset.hl) return;
    code.dataset.hl = "1";

    // ⭐️ 单遍扫描：注释/字符串/数字/关键字在同一个正则里匹配，
    //    由回调决定上色方式，避免多趟替换互相污染。
    const RE = new RegExp(
      "(#[^\\n]*|//[^\\n]*)" +          // 1 注释
      "|(&quot;[^\\n]*?&quot;|&#39;[^\\n]*?&#39;)" +   // 2 字符串
      "|\\b(\\d+(?:\\.\\d+)?)\\b" +  // 3 数字
      "|\\b([A-Za-z_]\\w*)\\b",         // 4 关键字
      "g");

    const out = esc(code.textContent).replace(RE, (m, com, str, num, word) => {
      if (com) return '<span class="hl-com">' + com + "</span>";
      if (str) return '<span class="hl-str">' + str + "</span>";
      if (num) return '<span class="hl-num">' + num + "</span>";
      if (word && HL_KEYWORDS.has(word)) {
        return '<span class="hl-kw">' + word + "</span>";
      }
      return m;
    });

    code.innerHTML = out;
  });
}

function addMessage(role, text, images, kind) {
  showWelcome(false);
  const inner = $("chat-inner");
  const isUser = role === "user" || role === "你";
  const wrap = document.createElement("div");
  wrap.className = "msg " + (isUser ? "user" : "ai");

  // ⭐️ 按事件类型区分气泡：执行=等宽、终端=深底、系统=浅黄
  const K = kind || "";
  if (!isUser) {
    if (K === "执行") wrap.classList.add("k-run");
    else if (K === "结果") wrap.classList.add("k-out");
    else if (K === "系统") wrap.classList.add("k-sys");
    else if (K === "用量" || K === "用量合计") wrap.classList.add("k-usage");
  }

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = renderMarkdown(text);
  highlightCode(bubble);
  wrap.appendChild(bubble);
  inner.appendChild(wrap);

  (images || []).forEach((src) => {
    const img = document.createElement("img");
    img.src = src;
    img.onload = scrollToBottom;
    wrap.appendChild(img);
  });

  if (!isUser) {
    const tools = document.createElement("div");
    tools.className = "msg-tools";
    const copy = document.createElement("button");
    copy.textContent = "复制";
    copy.onclick = () => {
      const t = bubble.innerText;
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(t)
          .then(() => toast("已复制"))
          .catch(() => legacyCopy(t));
      } else {
        legacyCopy(t);
      }
    };
    tools.appendChild(copy);
    wrap.appendChild(tools);
  }

  scrollToBottom();
  return wrap;
}

/* ⭐️ 局域网 http 下 navigator.clipboard 不可用，用 execCommand 兜底 */
function legacyCopy(text) {
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, ta.value.length);
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    toast(ok ? "已复制" : "复制失败，请手动选中");
  } catch (e) {
    toast("复制失败：" + e.message);
  }
}

function scrollToBottom() {
  const sc = $("chat-scroll");
  requestAnimationFrame(() => { sc.scrollTop = sc.scrollHeight; });
}

async function loadHistory() {
  try {
    const msgs = await api("/api/history");
    clearChat();
    if (!Array.isArray(msgs) || !msgs.length) { showWelcome(true); return; }
    showWelcome(false);
    msgs.forEach((m) => {
      const who = (m.role === "用户" || m.role === "你") ? "user" : "ai";
      addMessage(who, m.content);
    });
    scrollToBottom();
  } catch (e) { console.warn("载入历史失败", e); }
}

/* ================= 附件 ================= */
function renderAttachments() {
  const strip = $("attach-strip");
  strip.innerHTML = "";
  if (!S.attachments.length) { strip.classList.remove("show"); return; }
  strip.classList.add("show");
  S.attachments.forEach((a, i) => {
    const chip = document.createElement("div");
    chip.className = "attach-chip";
    if (a.kind === "image" && a.b64) {
      const t = document.createElement("img");
      t.className = "thumb";
      t.src = "data:image/" + (a.mime || "png") + ";base64," + a.b64;
      chip.appendChild(t);
    }
    const nm = document.createElement("span");
    nm.className = "nm";
    nm.textContent = a.name;
    chip.appendChild(nm);
    const rm = document.createElement("span");
    rm.className = "rm";
    rm.textContent = "\u00d7";
    rm.onclick = () => {
      S.attachments.splice(i, 1);
      renderAttachments();
    };
    chip.appendChild(rm);
    strip.appendChild(chip);
  });
}

async function uploadFiles(files, wantImage) {
  for (const f of files) {
    const fd = new FormData();
    fd.append("file", f);
    try {
      const r = await fetch("/api/upload", { method: "POST", body: fd });
      const d = await r.json();
      if (!r.ok) { toast(d.error || "上传失败"); continue; }
      if (wantImage && d.kind !== "image") {
        toast("不是图片：" + d.name); continue;
      }
      S.attachments.push(d);
      renderAttachments();
    } catch (e) { toast("上传失败：" + e.message); }
  }
}

/* ================= 发送 / 停止 ================= */
async function sendMessage() {
  const ta = $("chat-input");
  const text = ta.value.trim();
  if ((!text && !S.attachments.length) || S.busy) return;

  const imgs = S.attachments.filter((a) => a.kind === "image")
    .map((a) => "data:image/" + (a.mime || "png") + ";base64," + a.b64);
  const payload = S.attachments.slice();

  ta.value = "";
  autoResize(ta);
  S.attachments = [];
  renderAttachments();

  addMessage("user", text || "（仅附件）", imgs);

  // ⭐️ 新任务开始，token 计数归零
  lastUsageTotal = 0;
  const up = $("usage-total");
  if (up) up.textContent = "0";

  const pending = addMessage("ai", "");
  pending.querySelector(".bubble").innerHTML =
    '<span class="typing"><i></i><i></i><i></i></span>';
  setBusy(true);
  try {
    await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ text, attachments: payload }),
    });
    startPolling();
  } catch (e) {
    pending.querySelector(".bubble").textContent = "\u274c " + e.message;
    setBusy(false);
  }
}

async function stopAgent() {
  try {
    await api("/api/stop", { method: "POST", body: "{}" });
    toast("已请求停止");
  } catch (e) { toast("停止失败：" + e.message); }
}

function autoResize(ta) {
  ta.style.height = "auto";
  ta.style.height = Math.min(ta.scrollHeight, 168) + "px";
}

function setBusy(b) {
  S.busy = b;
  const btn = $("send-btn");
  const stop = $("stop-btn");
  btn.disabled = b;
  btn.textContent = b ? "运行中" : "发送";
  if (stop) stop.classList.toggle("show", b);
  const hint = $("status-hint");
  if (hint) {
    hint.textContent = b ? "猫猫正在工作…" : "Enter 发送 · Shift+Enter 换行";
  }
}

/* ================= 轮询 ================= */
let pollTimer = null;
function startPolling() {
  if (pollTimer) return;
  pollTimer = setInterval(pollOnce, 700);
}
function stopPolling() { clearInterval(pollTimer); pollTimer = null; }

async function pollOnce() {
  try {
    const d = await api("/api/poll");
    const evs = d.events || [];
    if (evs.length) {
      const bubbles = document.querySelectorAll(".msg.ai .bubble");
      const last = bubbles[bubbles.length - 1];
      if (last && last.querySelector(".typing")) last.innerHTML = "";

      evs.forEach((ev) => {
        const kind = ev.kind || "";
        // ⭐️ 用量事件用专门的气泡渲染
        if (kind === "用量") {
          renderUsageEvent(ev.payload, false);
          return;
        }
        if (kind === "用量合计") {
          renderUsageEvent(ev.payload, true);
          return;
        }
        addMessage("ai", ev.payload, null, kind);
      });
    }
    if (!d.busy && S.busy) {
      setBusy(false);
      stopPolling();
      await loadSessions();
      await refreshStatus();
    }
  } catch (e) { /* 静默 */ }
}

/* ⭐️ token 用量事件渲染 */
let lastUsageTotal = 0;

function fmtNum(n) {
  return Number(n || 0).toLocaleString("en-US");
}

function renderUsageEvent(p, isTotal) {
  if (!p || typeof p !== "object") return;

  if (isTotal) {
    const t = Number(p.total || 0);
    lastUsageTotal = t;
    const el = $("usage-total");
    if (el) el.textContent = fmtNum(t);
    if (!t) return;
    const msg = "💰 本次任务共调用 **" + (p.calls || 0) + "** 次，消耗 **" +
      fmtNum(t) + "** tokens（输入 " + fmtNum(p.prompt) +
      " · 输出 " + fmtNum(p.completion) + "）";
    addMessage("ai", msg, null, "用量合计");
    return;
  }

  const total = Number(p.total_tokens || 0);
  if (!total) return;
  if (p.cumulative) {
    lastUsageTotal = Number(p.cumulative.total || 0);
    const el = $("usage-total");
    if (el) el.textContent = fmtNum(lastUsageTotal);
  }
  const msg = "第 " + (p.round || 1) + " 轮 · 输入 " + fmtNum(p.prompt_tokens) +
    " · 输出 " + fmtNum(p.completion_tokens) + " · 小计 " + fmtNum(total);
  addMessage("ai", msg, null, "用量");
}

/* ================= 状态栏 ================= */
async function refreshStatus() {
  try {
    const d = await api("/api/status");
    S.model = d.model || "未配置";
    S.autoLoop = !!d.auto_loop;
    $("pill-mode").textContent = S.autoLoop ? "持续任务" : "单次任务";
    $("pill-model").textContent = S.model;
    if (d.theme_mode && d.theme_mode !== S.theme) applyTheme(d.theme_mode);
  } catch (e) { /* 静默 */ }
}

async function toggleLoop() {
  try {
    const d = await api("/api/config/theme", {
      method: "POST", body: JSON.stringify({ auto_loop: !S.autoLoop }),
    });
    S.autoLoop = !!d.auto_loop;
    $("pill-mode").textContent = S.autoLoop ? "持续任务" : "单次任务";
    toast(S.autoLoop ? "已切换到持续任务" : "已切换到单次任务");
  } catch (e) { toast("切换失败：" + e.message); }
}

/* ================= 设置 ================= */
function openSettings() {
  $("settings-modal").classList.add("show");
  renderSettingsNav();
  renderSettingsPage(S.settingsPage);
  closeDrawer();
}
function closeSettings() { $("settings-modal").classList.remove("show"); }

function renderSettingsNav() {
  const nav = $("settings-nav");
  nav.innerHTML = "";
  [["general", "通用"], ["model", "模型"], ["prompt", "提示词"],
   ["plugins", "插件"], ["about", "关于"]].forEach((pair) => {
    const id = pair[0], label = pair[1];
    const b = document.createElement("button");
    b.className = "nav-item" + (S.settingsPage === id ? " active" : "");
    b.textContent = label;
    b.onclick = () => {
      S.settingsPage = id;
      renderSettingsNav();
      renderSettingsPage(id);
    };
    nav.appendChild(b);
  });
}

function renderSettingsPage(id) {
  if (id === "general") return renderGeneral();
  if (id === "model") return renderModel();
  if (id === "prompt") return renderPrompt();
  if (id === "plugins") return renderPlugins();
  return renderAbout();
}

function renderGeneral() {
  const cards = Object.keys(THEME_LABELS).map((t) => {
    const vals = themeVar(t, ["--primary", "--bg-sidebar", "--bg-main"]);
    const dots = vals.map((c) => '<i style="background:' +
      (c || "#ccc") + '"></i>').join("");
    return '<div class="theme-card' + (t === S.theme ? " active" : "") +
      '" data-t="' + t + '"><div class="theme-dots">' + dots + "</div>" +
      THEME_LABELS[t] + "</div>";
  }).join("");

  $("settings-content").innerHTML =
    '<div class="field"><label class="f-label">界面主题</label>' +
    '<div class="theme-grid" id="theme-grid">' + cards + "</div></div>" +
    '<div class="field"><label class="f-label">任务模式</label>' +
    '<div class="plugin-row"><div class="info">' +
    '<div class="pname">持续任务</div>' +
    '<div class="pmeta">开启后 Agent 会持续执行直到任务完成</div></div>' +
    '<label class="switch"><input type="checkbox" id="sw-loop"' +
    (S.autoLoop ? " checked" : "") + '><span class="track"></span></label></div></div>';

  $("theme-grid").querySelectorAll(".theme-card").forEach((c) => {
    c.onclick = async () => {
      const t = c.dataset.t;
      applyTheme(t);
      try {
        await api("/api/config/theme",
          { method: "POST", body: JSON.stringify({ theme_mode: t }) });
        toast("主题已切换为" + (THEME_LABELS[t] || t));
      } catch (e) { toast("主题保存失败：" + e.message); }
      renderGeneral();
    };
  });

  $("sw-loop").onchange = async (e) => {
    const want = e.target.checked;
    S.autoLoop = want;
    $("pill-mode").textContent = want ? "持续任务" : "单次任务";
    try {
      await api("/api/config/theme",
        { method: "POST", body: JSON.stringify({ auto_loop: want }) });
    } catch (err) {
      e.target.checked = !want;
      S.autoLoop = !want;
      $("pill-mode").textContent = S.autoLoop ? "持续任务" : "单次任务";
      toast("保存失败：" + err.message);
    }
  };
}

function renderAbout() {
  $("settings-content").innerHTML =
    '<div class="field"><label class="f-label">猫猫 Agent · Web 控制台</label>' +
    '<div class="f-hint">本地 Windows 自动化助手。<br>' +
    '与桌面端共享同一份配置与会话，改动即时生效。<br><br>' +
    '若桌面端因插件故障无法启动，可在这里停用出问题的插件，再重启程序。' +
    '插件清单与参数保存在主目录的 plugins.json 与 config.json。</div></div>';
}

/* ================= 模型 / API 配置 ================= */
let apiState = { profiles: [], currentIndex: 0, providerTypes: ["openai_compat"] };

async function renderModel() {
  const box = $("settings-content");
  box.innerHTML = '<div class="f-hint">正在载入…</div>';
  try {
    const d = await api("/api/api-profiles");
    apiState.profiles = d.profiles || [];
    apiState.currentIndex = d.current_index || 0;
    apiState.providerTypes = d.provider_types || ["openai_compat"];
  } catch (e) {
    box.innerHTML = '<div class="f-hint">载入失败：' + esc(e.message) + "</div>";
    return;
  }
  drawModel();
}

function drawModel() {
  const box = $("settings-content");
  box.innerHTML = "";

  const tip = document.createElement("div");
  tip.className = "f-hint";
  tip.style.marginBottom = "12px";
  tip.innerHTML = "选择一份配置作为当前使用的模型。" +
    "API Key 保存后不再回显，留空表示沿用原值。";
  box.appendChild(tip);

  apiState.profiles.forEach((p, i) => {
    const active = i === apiState.currentIndex;
    const card = document.createElement("div");
    card.className = "api-card" + (active ? " active" : "");

    const types = apiState.providerTypes.map((t) =>
      '<option value="' + esc(t) + '"' +
      (t === p.provider_type ? " selected" : "") + ">" + esc(t) + "</option>"
    ).join("");

    card.innerHTML =
      '<div class="api-head">' +
        '<span class="api-name">' + esc(p.name || "未命名") + "</span>" +
        (active ? '<span class="api-badge">使用中</span>' : "") +
      "</div>" +
      '<div class="field"><label class="f-label">名称</label>' +
        '<input type="text" data-k="name" value="' + esc(p.name) + '"></div>' +
      '<div class="field"><label class="f-label">Provider 类型</label>' +
        '<select data-k="provider_type">' + types + "</select></div>" +
      '<div class="field"><label class="f-label">Base URL</label>' +
        '<input type="text" data-k="base_url" value="' + esc(p.base_url) +
        '" placeholder="https://api.deepseek.com/v1"></div>' +
      '<div class="field"><label class="f-label">API Key</label>' +
        '<input type="password" data-k="api_key" value="" placeholder="' +
        esc(p.has_key ? "已设置（" + p.api_key_masked + "），留空则不修改"
                      : "未设置，请输入") + '" autocomplete="off"></div>' +
      '<div class="field"><label class="f-label">模型名</label>' +
        '<input type="text" data-k="model" value="' + esc(p.model) +
        '" placeholder="deepseek-chat"></div>' +
      '<div class="api-actions">' +
        (active ? "" : '<button class="btn ghost" data-a="use">启用此项</button>') +
        (apiState.profiles.length > 1
          ? '<button class="btn ghost danger" data-a="del">删除</button>' : "") +
      "</div>";

    card.querySelectorAll("input, select").forEach((el) => {
      el.oninput = el.onchange = () => {
        apiState.profiles[i][el.dataset.k] = el.value;
        if (el.dataset.k === "name") {
          card.querySelector(".api-name").textContent = el.value || "未命名";
        }
      };
    });

    const useBtn = card.querySelector('[data-a="use"]');
    if (useBtn) useBtn.onclick = () => {
      apiState.currentIndex = i;
      drawModel();
    };
    const delBtn = card.querySelector('[data-a="del"]');
    if (delBtn) delBtn.onclick = () => {
      if (!confirm("删除配置「" + (p.name || "未命名") + "」？")) return;
      apiState.profiles.splice(i, 1);
      if (apiState.currentIndex >= apiState.profiles.length) {
        apiState.currentIndex = 0;
      }
      drawModel();
    };

    box.appendChild(card);
  });

  const bar = document.createElement("div");
  bar.className = "prompt-actions";
  bar.innerHTML =
    '<button class="btn ghost" id="btn-api-add">＋ 新增配置</button>' +
    '<span class="f-hint" style="flex:1"></span>' +
    '<button class="btn primary" id="btn-api-save">保存</button>';
  box.appendChild(bar);

  $("btn-api-add").onclick = () => {
    apiState.profiles.push({
      name: "新配置", provider_type: "openai_compat",
      base_url: "https://api.deepseek.com/v1",
      api_key: "", model: "deepseek-chat",
      has_key: false, api_key_masked: "",
    });
    apiState.currentIndex = apiState.profiles.length - 1;
    drawModel();
  };

  $("btn-api-save").onclick = saveApiProfiles;
}

async function saveApiProfiles() {
  const btn = $("btn-api-save");
  btn.disabled = true;
  btn.textContent = "保存中…";
  try {
    await api("/api/api-profiles", {
      method: "POST",
      body: JSON.stringify({
        profiles: apiState.profiles,
        current_index: apiState.currentIndex,
      }),
    });
    toast("模型配置已保存");
    await refreshStatus();
    await renderModel();
  } catch (e) {
    toast("保存失败：" + e.message);
    btn.disabled = false;
    btn.textContent = "保存";
  }
}

/* ================= 系统提示词 ================= */
let promptCache = { system: "", protocol: "", defaults: null };

async function renderPrompt() {
  const box = $("settings-content");
  box.innerHTML = '<div class="f-hint">正在载入…</div>';
  try {
    const d = await api("/api/prompt");
    promptCache = d;
  } catch (e) {
    box.innerHTML = '<div class="f-hint">载入失败：' + esc(e.message) + "</div>";
    return;
  }

  box.innerHTML =
    '<div class="field"><label class="f-label">系统提示词</label>' +
    '<div class="f-hint">定义猫猫的身份与行为准则，保存后新对话立即使用。' +
    '支持 {BASE_DIR}、{LIBS_DIR} 等占位符。</div>' +
    '<textarea id="prompt-system" class="code-area" rows="10" ' +
    'placeholder="输入系统提示词…"></textarea></div>' +

    '<div class="field"><label class="f-label">任务规约</label>' +
    '<div class="f-hint">核心操作策略，写入 kb/PROTOCOL.md。</div>' +
    '<textarea id="prompt-protocol" class="code-area" rows="10" ' +
    'placeholder="输入任务规约…"></textarea></div>' +

    '<div class="prompt-actions">' +
    '<button class="btn ghost" id="btn-prompt-reset">恢复出厂默认</button>' +
    '<span class="f-hint" style="flex:1"></span>' +
    '<button class="btn primary" id="btn-prompt-save">保存</button></div>';

  $("prompt-system").value = promptCache.system || "";
  $("prompt-protocol").value = promptCache.protocol || "";

  $("btn-prompt-save").onclick = savePrompt;

  $("btn-prompt-reset").onclick = () => {
    const defs = promptCache.defaults || {};
    if (!confirm("将覆盖当前提示词与规约，确定吗？")) return;
    $("prompt-system").value = defs.system || "";
    $("prompt-protocol").value = defs.protocol || "";
    toast("已填入默认内容，记得点保存");
  };
}

async function savePrompt() {
  const sys = $("prompt-system").value;
  const pro = $("prompt-protocol").value;
  const btn = $("btn-prompt-save");
  btn.disabled = true;
  btn.textContent = "保存中…";
  try {
    await api("/api/prompt", {
      method: "POST",
      body: JSON.stringify({ system: sys, protocol: pro }),
    });
    promptCache.system = sys;
    promptCache.protocol = pro;
    toast("提示词已保存");
  } catch (e) {
    toast("保存失败：" + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "保存";
  }
}

/* ================= 插件管理 ================= */
async function renderPlugins() {
  const box = $("settings-content");
  box.innerHTML = '<div class="f-hint">正在载入插件…</div>';
  try {
    const d = await api("/api/plugins");
    S.plugins = d.plugins || [];
  } catch (e) {
    box.innerHTML = '<div class="f-hint">载入失败：' + esc(e.message) + "</div>";
    return;
  }
  if (!S.plugins.length) {
    box.innerHTML = '<div class="f-hint">没有已注册的插件。</div>';
    return;
  }
  box.innerHTML = "";
  S.plugins.forEach((p) => {
    const row = document.createElement("div");
    row.className = "plugin-row";
    const n = (p.settings || []).length;
    row.innerHTML =
      '<div class="info"><div class="pname">' + esc(p.title || p.id) + "</div>" +
      '<div class="pmeta">' + esc(p.id) + " · " + n + " 项参数</div></div>" +
      (n ? '<button class="btn ghost btn-cfg">配置</button>' : "") +
      '<label class="switch"><input type="checkbox"' +
      (p.enabled ? " checked" : "") + '><span class="track"></span></label>';

    const sw = row.querySelector("input[type=checkbox]");
    sw.onchange = async (e) => {
      const on = e.target.checked;
      sw.disabled = true;
      try {
        const r = await api("/api/plugins/toggle",
          { method: "POST", body: JSON.stringify({ id: p.id, enabled: on }) });
        p.enabled = on;
        toast((r.need_restart || []).length
          ? "已保存，重启程序后生效"
          : (on ? "插件已启用" : "插件已停用"));
      } catch (err) {
        sw.checked = !on;
        toast("操作失败：" + err.message);
      } finally { sw.disabled = false; }
    };

    const cfg = row.querySelector(".btn-cfg");
    if (cfg) cfg.onclick = () => openPluginForm(p);
    box.appendChild(row);
  });
}

/* ================= 插件参数表单 ================= */
function openPluginForm(p) {
  $("plugin-modal-title").textContent = "参数配置 · " + (p.title || p.id);
  const form = $("plugin-form");
  form.innerHTML = "";
  S.pluginForm = { id: p.id, values: {} };

  const schema = p.settings || [];
  if (!schema.length) {
    form.innerHTML = '<div class="f-hint">该插件没有可配置参数。</div>';
    $("plugin-modal").classList.add("show");
    return;
  }

  schema.forEach((f) => {
    const wrap = document.createElement("div");
    wrap.className = "field";
    const cur = f.value;

    if (f.type === "bool") {
      wrap.innerHTML = '<label class="f-label">' + esc(f.label) + "</label>" +
        '<label class="switch"><input type="checkbox"' +
        (cur ? " checked" : "") + '><span class="track"></span></label>';
      const cb = wrap.querySelector("input");
      S.pluginForm.values[f.key] = !!cur;
      cb.onchange = () => {
        S.pluginForm.values[f.key] = cb.checked;
      };

    } else if (f.type === "choice" && (f.options || []).length) {
      const opts = f.options.map((o) =>
        '<option value="' + esc(o.value) + '"' +
        (o.value === cur ? " selected" : "") + ">" +
        esc(o.label || o.value) + "</option>").join("");
      wrap.innerHTML = '<label class="f-label">' + esc(f.label) +
        "</label><select>" + opts + "</select>";
      const sel = wrap.querySelector("select");
      S.pluginForm.values[f.key] = cur;
      sel.onchange = () => {
        S.pluginForm.values[f.key] = sel.value;
      };

    } else {
      const isNum = f.type === "int" || f.type === "float";
      const step = f.type === "float" ? ' step="0.01"' : ' step="1"';
      const val = (cur === null || cur === undefined) ? "" : cur;
      wrap.innerHTML = '<label class="f-label">' + esc(f.label) + "</label>" +
        '<input type="' + (isNum ? "number" : "text") + '"' +
        (isNum ? step : "") + ' value="' + esc(val) + '">';
      const inp = wrap.querySelector("input");
      S.pluginForm.values[f.key] = cur;
      inp.oninput = () => {
        S.pluginForm.values[f.key] = inp.value;
      };
    }

    form.appendChild(wrap);
    if (f.hint) {
      const h = document.createElement("div");
      h.className = "f-hint";
      h.textContent = f.hint;
      form.appendChild(h);
    }
  });

  $("plugin-modal").classList.add("show");
}

function closePluginForm() {
  $("plugin-modal").classList.remove("show");
  S.pluginForm = null;
}

async function savePluginForm() {
  const pf = S.pluginForm;
  if (!pf) return;
  const btn = $("btn-plugin-save");
  btn.disabled = true;
  try {
    await api("/api/plugins/settings",
      { method: "POST", body: JSON.stringify({ id: pf.id, values: pf.values }) });
    toast("参数已保存");
    closePluginForm();
    if (S.settingsPage === "plugins") renderPlugins();
    refreshStatus();
  } catch (e) {
    toast("保存失败：" + e.message);
  } finally { btn.disabled = false; }
}

/* ================= 初始化 ================= */
function bindEvents() {
  $("btn-new").onclick = createNewSession;
  $("btn-topnew").onclick = createNewSession;
  $("btn-settings").onclick = openSettings;
  $("btn-settings-close").onclick = closeSettings;
  $("btn-plugin-close").onclick = closePluginForm;
  $("btn-plugin-cancel").onclick = closePluginForm;
  $("btn-plugin-save").onclick = savePluginForm;

  $("btn-drawer").onclick = openDrawer;
  $("btn-drawer-close").onclick = closeDrawer;
  $("scrim").onclick = () => { closeDrawer(); hideCtxMenu(); };

  $("pill-mode").onclick = toggleLoop;
  $("pill-model").onclick = openSettings;

  $("btn-img").onclick = () => $("file-img").click();
  $("btn-file").onclick = () => $("file-any").click();
  $("file-img").onchange = (e) => {
    uploadFiles(Array.from(e.target.files), true);
    e.target.value = "";
  };
  $("file-any").onchange = (e) => {
    uploadFiles(Array.from(e.target.files), false);
    e.target.value = "";
  };

  $("stop-btn").onclick = stopAgent;
  $("send-btn").onclick = sendMessage;

  const ta = $("chat-input");
  const card = document.querySelector(".composer-card");
  ta.addEventListener("focus", () => card.classList.add("focus"));
  ta.addEventListener("blur", () => card.classList.remove("focus"));
  ta.addEventListener("input", () => autoResize(ta));
  ta.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      sendMessage();
    }
  });
  ta.addEventListener("paste", (e) => {
    const items = Array.from((e.clipboardData && e.clipboardData.items) || []);
    const files = items.filter((i) => i.kind === "file")
      .map((i) => i.getAsFile()).filter(Boolean);
    if (files.length) {
      e.preventDefault();
      uploadFiles(files, false);
    }
  });

  document.querySelectorAll("#ctx-menu [data-act]").forEach((b) => {
    b.onclick = () => {
      const act = b.dataset.act;
      if (act === "pin") ctxPin();
      else if (act === "rename") ctxRename();
      else if (act === "export") ctxExport();
      else if (act === "delete") ctxDelete();
    };
  });

  $("btn-rename-ok").onclick = doRename;
  $("btn-rename-cancel").onclick = () =>
    $("rename-modal").classList.remove("show");
  $("btn-rename-close").onclick = () =>
    $("rename-modal").classList.remove("show");
  $("rename-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") doRename();
  });

  ["settings-modal", "plugin-modal", "rename-modal"].forEach((id) => {
    $(id).addEventListener("mousedown", (e) => {
      if (e.target.id !== id) return;
      if (id === "settings-modal") closeSettings();
      else if (id === "plugin-modal") closePluginForm();
      else $(id).classList.remove("show");
    });
  });

  document.addEventListener("click", (e) => {
    if (!e.target.closest("#ctx-menu") && !e.target.closest(".more")) {
      hideCtxMenu();
    }
  });
  document.addEventListener("scroll", hideCtxMenu, true);

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if ($("plugin-modal").classList.contains("show")) {
      return closePluginForm();
    }
    if ($("rename-modal").classList.contains("show")) {
      return $("rename-modal").classList.remove("show");
    }
    if ($("settings-modal").classList.contains("show")) {
      return closeSettings();
    }
    hideCtxMenu();
    closeDrawer();
  });

  window.addEventListener("resize", () => {
    autoResize(ta);
    hideCtxMenu();
  });
}

async function boot() {
  const hideMask = () => {
    const m = $("loading-mask");
    if (m) m.classList.add("hide");
  };
  try {
    bindEvents();
  } catch (e) {
    console.error("bindEvents 失败", e);
    hideMask();
    return;
  }
  // 每一步独立兜底，任何一步失败都不阻断后续与遮罩隐藏
  try { await refreshStatus(); } catch (e) { console.warn("refreshStatus", e); }
  try { applyTheme(S.theme); } catch (e) { console.warn("applyTheme", e); }
  try { await loadSessions(); } catch (e) { console.warn("loadSessions", e); }
  try { await loadHistory(); } catch (e) { console.warn("loadHistory", e); }
  try {
    const d = await api("/api/poll");
    if (d.busy) { setBusy(true); startPolling(); }
  } catch (e) {}
  hideMask();
}

// 全局兜底：任何未捕获错误都强制隐藏遮罩，避免白屏
window.addEventListener("error", (ev) => {
  console.error("全局错误", ev.error || ev.message);
  const m = document.getElementById("loading-mask");
  if (m) m.classList.add("hide");
});
window.addEventListener("unhandledrejection", (ev) => {
  console.error("未处理的 Promise 拒绝", ev.reason);
  const m = document.getElementById("loading-mask");
  if (m) m.classList.add("hide");
});

document.addEventListener("DOMContentLoaded", boot);
