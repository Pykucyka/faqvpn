import { signal } from "@preact/signals";

export const tg = window.Telegram?.WebApp;
export const toast = signal("");
let toastTimer;
export function say(text) {
  toast.value = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (toast.value = ""), 2600);
}

export async function api(path, { method = "GET", body, form } = {}) {
  const headers = { "X-Init-Data": tg?.initData || "" };
  let payload;
  if (form) payload = form;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const r = await fetch(path, { method, headers, body: payload });
  let data = null;
  try { data = await r.json(); } catch { /* пусто */ }
  if (!r.ok) {
    const msg = typeof data?.detail === "string" ? data.detail : "Не получилось, попробуй ещё раз";
    throw new Error(msg);
  }
  return data;
}

export function haptic(kind = "light") {
  try {
    if (kind === "ok") tg?.HapticFeedback?.notificationOccurred("success");
    else if (kind === "err") tg?.HapticFeedback?.notificationOccurred("error");
    else tg?.HapticFeedback?.impactOccurred(kind);
  } catch { /* вне Telegram */ }
}

export function copy(text, done = "Скопировано") {
  navigator.clipboard?.writeText(text).then(() => { say(done); haptic("ok"); }, () => say("Не удалось скопировать"));
}

export function openLink(url) {
  if (url.startsWith("https://t.me/")) tg?.openTelegramLink ? tg.openTelegramLink(url) : (location.href = url);
  else if (/^https?:/.test(url)) tg?.openLink ? tg.openLink(url) : window.open(url, "_blank");
  else location.href = url; // deeplink приложения: happ://, v2raytun://
}

export const money = (n, cur = "₽") => `${Number(n || 0).toLocaleString("ru-RU")}${cur}`;
export const fdate = (ts) => (ts ? new Date(ts * 1000).toLocaleDateString("ru-RU") : "—");
export const fdt = (ts) => (ts ? new Date(ts * 1000).toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—");
export const gb = (b) => { const g = (b || 0) / 1024 ** 3; return g < 100 ? `${g.toFixed(1)} ГБ` : `${Math.round(g)} ГБ`; };
export function plural(n, one, few, many) {
  const m10 = n % 10, m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return one;
  if (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) return few;
  return many;
}
export function platform() {
  const p = tg?.platform || "";
  const ua = navigator.userAgent;
  if (p === "ios" || /iPhone|iPad/.test(ua)) return "ios";
  if (p === "android" || p === "android_x" || /Android/.test(ua)) return "android";
  if (p === "macos" || /Mac OS/.test(ua)) return "macos";
  if (/Windows/.test(ua) || p === "tdesktop" && /Win/.test(navigator.platform)) return "windows";
  if (/Linux/.test(ua)) return "linux";
  return "android";
}

// Документы пишет владелец в админке; на всякий случай оставляем только безопасную разметку.
const ALLOWED = new Set(["H1", "H2", "H3", "H4", "P", "UL", "OL", "LI", "B", "STRONG", "I", "EM", "A", "BR", "HR", "SMALL", "BLOCKQUOTE", "CODE", "TABLE", "TR", "TD", "TH", "THEAD", "TBODY"]);
export function cleanHtml(html) {
  const doc = new DOMParser().parseFromString(`<div>${html}</div>`, "text/html");
  const walk = (el) => {
    for (const ch of [...el.children]) {
      if (!ALLOWED.has(ch.tagName)) {
        if (["SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "TEMPLATE"].includes(ch.tagName)) { ch.remove(); continue; }
        walk(ch); ch.replaceWith(...ch.childNodes); continue; // сначала чистим потомков, потом разворачиваем
      }
      for (const a of [...ch.attributes]) {
        const ok = ch.tagName === "A" && a.name === "href" && /^(https?:|mailto:|tg:)/i.test(a.value);
        if (!ok) ch.removeAttribute(a.name);
      }
      walk(ch);
    }
  };
  const root = doc.body.firstChild;
  walk(root);
  return root.innerHTML;
}
