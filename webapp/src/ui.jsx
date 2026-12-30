import { useEffect } from "preact/hooks";
import { toast, tg } from "./api.js";

const P = { fill: "none", stroke: "currentColor", "stroke-width": 1.7, "stroke-linecap": "round", "stroke-linejoin": "round" };
const paths = {
  bolt: "M13 3 5 14h6l-1 7 8-11h-6l1-7z",
  plug: "M9 3v5M15 3v5M7 8h10v3a5 5 0 0 1-10 0V8zM12 16v5",
  gift: "M4 11h16v9H4zM3 7h18v4H3zM12 7v13M12 7S10.5 3 8 4s0 3 4 3zm0 0s1.5-4 4-3 0 3-4 3z",
  ticket: "M4 7h16v3a2 2 0 0 0 0 4v3H4v-3a2 2 0 0 0 0-4zM14 7v10",
  users: "M16 19v-1a4 4 0 0 0-8 0v1M12 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM20 19v-1a3 3 0 0 0-2-2.8M17 5.2a3 3 0 0 1 0 5.6",
  phone: "M8 3h8a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM11 18h2",
  wrench: "M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17v3h3l5.3-5.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.5-.5-.5-2.5z",
  signal: "M4 20v-4M9 20v-8M14 20v-12M19 20V4",
  receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6",
  chat: "M4 5h16v11H8l-4 4z",
  doc: "M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5",
  wallet: "M4 7h15a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4zM4 7l11-3v3M16 13h1",
  chev: "M9 6l6 6-6 6",
  back: "M15 6l-6 6 6 6",
  copy: "M8 8h11v11H8zM5 16V5h11",
  qr: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2zM18 14h2M14 18h2",
  check: "M5 12l4 4 10-10",
  x: "M6 6l12 12M18 6 6 18",
  plus: "M12 5v14M5 12h14",
  up: "M12 19V5M6 11l6-6 6 6",
  down: "M12 5v14M6 13l6 6 6-6",
  trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
  send: "M4 12 20 4l-6 16-3-7z",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  chart: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  cart: "M3 4h2l2 12h11l2-8H6M9 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2zM18 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2z",
  dots: "M5 12h.01M12 12h.01M19 12h.01",
  server: "M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01",
  megaphone: "M3 11v2a1 1 0 0 0 1 1h3l6 4V6L7 10H4a1 1 0 0 0-1 1zM17 9a4 4 0 0 1 0 6",
  palette: "M12 3a9 9 0 0 0 0 18c1.5 0 2-1 2-2s-1-2 0-3 2 0 3 0a4 4 0 0 0 4-4c0-5-4-9-9-9zM7.5 11h.01M10 7h.01M15 7h.01",
  type: "M5 6V4h14v2M12 4v16M9 20h6",
  globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  cog: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19 12l2-1-2-4-2 1-2-2V4h-4v2L9 8 7 7l-2 4 2 1v0l-2 1 2 4 2-1 2 2v2h4v-2l2-2 2 1 2-4z",
  image: "M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 5M15 9h.01",
  hash: "M5 9h14M5 15h14M10 4 8 20M16 4l-2 16",
  star: "M12 3l2.6 5.6 6.1.7-4.5 4.2 1.2 6L12 16.6 6.6 19.5l1.2-6L3.3 9.3l6.1-.7z",
};

export function Icon({ name, size = 22, cls = "ic" }) {
  return (
    <svg class={cls} width={size} height={size} viewBox="0 0 24 24" {...P} aria-hidden="true">
      <path d={paths[name] || paths.dots} />
    </svg>
  );
}

export function Sheet({ open, onClose, children }) {
  useEffect(() => {
    if (!open || !tg?.BackButton) return;
    tg.BackButton.show();
    tg.BackButton.onClick(onClose);
    return () => { tg.BackButton.offClick(onClose); tg.BackButton.hide(); };
  }, [open]);
  if (!open) return null;
  return (
    <>
      <div class="scrim" onClick={onClose} />
      <div class="sheet" role="dialog" aria-modal="true">
        <div class="sheet-in"><div class="grab" />
          <button class="sheet-x" aria-label="Закрыть" onClick={onClose}><Icon name="x" size={14} cls="" /></button>
          {children}</div>
      </div>
    </>
  );
}

export function Item({ icon, title, sub, val, onClick, chev = true }) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag class="item" onClick={onClick}>
      {icon && <Icon name={icon} />}
      <span class="tx"><b>{title}</b>{sub && <small>{sub}</small>}</span>
      {val !== undefined && <span class="val">{val}</span>}
      {onClick && chev && <Icon name="chev" size={18} cls="chev" />}
    </Tag>
  );
}

export function Toggle({ on, onChange, label }) {
  return <button class={`toggle${on ? " on" : ""}`} role="switch" aria-checked={on} aria-label={label} onClick={() => onChange(!on)} />;
}

export function Seg({ items, value, onChange }) {
  return (
    <div class="seg" role="tablist">
      {items.map(([k, t]) => (
        <button key={k} role="tab" aria-selected={value === k} class={value === k ? "on" : ""} onClick={() => onChange(k)}>{t}</button>
      ))}
    </div>
  );
}

export function Toast() {
  return toast.value ? <div class="toast" role="status">{toast.value}</div> : null;
}

export function Loading() {
  // скелет главного экрана: интерфейс «проступает», а не крутится спиннер
  return (
    <main class="page" aria-busy="true" aria-label="Загружаю">
      <div class="top"><span class="skel" style="width:140px;height:32px" /><span class="skel" style="width:64px;height:34px;border-radius:99px" /></div>
      <div class="card"><span class="skel" style="width:90px;height:16px" /><span class="skel" style="width:150px;height:56px;margin-top:16px" />
        <span class="skel" style="width:200px;height:14px;margin-top:12px" /><span class="skel" style="height:52px;margin-top:18px;border-radius:14px" />
        <span class="skel" style="height:52px;margin-top:8px;border-radius:14px" /></div>
      <div class="card"><span class="skel" style="height:18px" /><span class="skel" style="height:18px;margin-top:22px" /><span class="skel" style="height:18px;margin-top:22px" /></div>
    </main>
  );
}

export function Meter({ used, limit, n = 24 }) {
  const on = limit ? Math.min(n, Math.round((used / limit) * n)) : 0;
  return <div class="meter" aria-hidden="true">{Array.from({ length: n }, (_, i) => <i key={i} class={i < on ? "on" : ""} />)}</div>;
}

/* Плюшевые переиспользуемые компоненты (soft-craft) */
export function PlushButton({ primary, ghost, big, small, danger, link, furry, icon, onClick, disabled, style, children }) {
  const cls = ["btn", primary && "primary", ghost && "ghost", big && "big", small && "small",
    danger && "danger", link && "link", furry && "furry"].filter(Boolean).join(" ");
  return (
    <button class={cls} onClick={onClick} disabled={disabled} style={style}>
      {icon && <Icon name={icon} size={big ? 20 : 18} cls="" />}{children}
    </button>
  );
}

export function FurryBadge({ tone = "ok", children }) {
  return <span class={`pill ${tone} furry`}>{children}</span>;
}

export function TicketCard({ title, text, action = "Смотреть", onClick }) {
  return (
    <button class="ticket rise" onClick={onClick}>
      <span class="ticket-stub furry" aria-hidden="true" />
      <span class="tx"><b>{title}</b>{text && <small>{text}</small>}</span>
      <span class="ticket-go">{action}</span>
    </button>
  );
}
