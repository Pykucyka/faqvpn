import { useEffect, useRef, useState } from "preact/hooks";
import { api, haptic, say, tg } from "./api.js";
import { Icon, Item, Sheet } from "./ui.jsx";

const ACTIONS = { screen: "Открыть экран", webapp: "Раздел кабинета", url: "Ссылка", trial: "Включить пробник", share: "Поделиться" };
const WEBAPP = { home: "Главная кабинета", plans: "Тарифы / продление", connect: "Подключение", topup: "Пополнить баланс",
  devices: "Устройства", ref: "Пригласить друга", promo: "Промокод", history: "История оплат", docs: "Документы",
  status: "Статус серверов", doctor: "Не работает VPN" };
const STYLES = [["", "#2b3f55", "Обычная"], ["primary", "#3e7bd6", "Синяя"], ["success", "#3a9b5c", "Зелёная"], ["danger", "#c9503f", "Красная"]];

function sample() {
  const name = tg?.initDataUnsafe?.user?.first_name || "Юрич";
  return { name, brand: "Proxima VPN", status_block: "<b>Твоя подписка</b>\n📱 Устройств: 3\n📊 Трафик: ▰▰▰▱▱▱▱▱▱▱ 4.2 ГБ / ∞\n⏳ До 26.01.2027 · осталось 27 дн.",
    days_left: 27, expire_date: "26.01.2027", traffic_bar: "▰▰▰▱▱▱▱▱▱▱", traffic_used: "4.2 ГБ", traffic_limit: "∞", devices: 3,
    plan: "3 месяца", balance: 150, currency: "₽", ref_link: "https://t.me/bot?start=ref_1", ref_count: 4, ref_percent: 20,
    ref_welcome_days: 3, trial_days: 3, support_url: "https://t.me/support", user_id: 1 };
}

const TG_TAGS = new Set(["B", "STRONG", "I", "EM", "U", "INS", "S", "STRIKE", "DEL", "CODE", "PRE", "A", "BR", "TG-EMOJI", "BLOCKQUOTE", "TG-SPOILER"]);
function tgHtml(text, ctx) {
  const filled = text.replace(/\{([a-z_]+)\}/g, (m, k) => (k in ctx ? String(ctx[k]) : m));
  const doc = new DOMParser().parseFromString(`<div>${filled}</div>`, "text/html");
  const walk = (el) => {
    for (const ch of [...el.children]) {
      if (!TG_TAGS.has(ch.tagName)) {
        if (["SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "TEMPLATE"].includes(ch.tagName)) { ch.remove(); continue; }
        walk(ch); ch.replaceWith(...ch.childNodes); continue;
      }
      for (const a of [...ch.attributes]) if (!(ch.tagName === "A" && a.name === "href" && /^https?:|^tg:/.test(a.value))) ch.removeAttribute(a.name);
      walk(ch);
    }
  };
  walk(doc.body.firstChild);
  return doc.body.firstChild.innerHTML;
}
const plainLen = (t) => t.replace(/<[^>]+>/g, "").length;

export function Constructor({ readonly }) {
  const [data, setData] = useState(null);
  const [edit, setEdit] = useState(null);
  const [status, setStatus] = useState(false);
  const load = () => api("/api/admin/screens").then(setData).catch((e) => say(e.message));
  useEffect(() => { load(); }, []);
  if (!data) return <div class="empty"><div class="spin" style="margin:auto" /></div>;

  const create = () => {
    const key = prompt("Короткий ключ экрана латиницей, например promo")?.trim().toLowerCase();
    if (!key) return;
    if (!/^[a-z0-9_]{1,32}$/.test(key)) return say("Ключ: латиница, цифры и _");
    if (data.items.some((s) => s.key === key)) return say("Такой экран уже есть");
    setEdit({ key, title: "Новый экран", text: "<b>Заголовок</b>\n\nТекст экрана.", buttons: [[{ text: "Назад", action: "screen", value: "main" }]],
      media_type: "", media_url: "", sort: data.items.length, system: 0, isNew: true });
  };

  return (
    <>
      <h1 class="h1">Конструктор</h1>
      <p class="muted" style="margin:-8px 0 16px">Экраны бота: текст, гифка или картинка, кнопки. Клиент ходит между ними, а сообщение меняется на месте.</p>
      <div class="group">
        {data.items.map((s) => (
          <Item key={s.key} icon={s.media_type ? "image" : "chat"} title={s.title} sub={`${s.key}${s.system ? " · стартовый" : ""} · ${s.buttons.flat().length} кн.`} onClick={() => setEdit(s)} />
        ))}
      </div>
      <div class="row2">
        <button class="btn ghost small" disabled={readonly} onClick={create}><Icon name="plus" cls="" size={18} />Новый экран</button>
        <button class="btn ghost small" onClick={() => setStatus(true)}>Блок статуса</button>
      </div>
      <p class="hint mt">Подсказка: ответь в боте командой /emoji на сообщение с премиум-эмодзи — бот пришлёт ID для иконок кнопок и текста.</p>
      <Sheet open={!!edit} onClose={() => setEdit(null)}>
        {edit && <ScreenEditor key={edit.key} screen={edit} screens={data.items} vars={data.variables} rules={data.show_rules} readonly={readonly}
          done={() => { setEdit(null); load(); }} />}
      </Sheet>
      <Sheet open={status} onClose={() => setStatus(false)}>
        <StatusLines lines={data.status_lines} readonly={readonly} done={() => { setStatus(false); load(); }} />
      </Sheet>
    </>
  );
}

function ScreenEditor({ screen, screens, vars, rules, readonly, done }) {
  const [s, setS] = useState(() => JSON.parse(JSON.stringify(screen)));
  const [sel, setSel] = useState(null); // [row, col]
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const area = useRef();
  const ctx = sample();
  const limit = s.media_type ? 1024 : 4096;
  const len = plainLen(s.text);
  const set = (patch) => setS({ ...s, ...patch });

  const insert = (v) => {
    const el = area.current, tok = `{${v}}`;
    if (!el) return set({ text: s.text + tok });
    const a = el.selectionStart, b = el.selectionEnd;
    set({ text: s.text.slice(0, a) + tok + s.text.slice(b) });
    setTimeout(() => { el.focus(); el.selectionStart = el.selectionEnd = a + tok.length; }, 0);
  };
  const wrap = (tag) => {
    const el = area.current; if (!el) return;
    const a = el.selectionStart, b = el.selectionEnd;
    set({ text: s.text.slice(0, a) + `<${tag}>` + s.text.slice(a, b) + `</${tag}>` + s.text.slice(b) });
  };

  const rows = s.buttons;
  const setRows = (r) => set({ buttons: r });
  const btn = sel ? rows[sel[0]]?.[sel[1]] : null;
  const setBtn = (patch) => { const r = rows.map((row) => row.map((b) => ({ ...b }))); Object.assign(r[sel[0]][sel[1]], patch); setRows(r); };
  const addBtn = (ri) => {
    const r = rows.map((row) => [...row]);
    if (ri === r.length) r.push([]);
    if (r[ri].length >= 4) return say("В ряду максимум 4 кнопки");
    r[ri].push({ text: "Кнопка", action: "screen", value: "main" });
    setRows(r); setSel([ri, r[ri].length - 1]); haptic();
  };
  const move = (dr, dc) => {
    const r = rows.map((row) => [...row]); const [ri, ci] = sel; const b = r[ri][ci];
    if (dc) { const nc = ci + dc; if (nc < 0 || nc >= r[ri].length) return; r[ri].splice(ci, 1); r[ri].splice(nc, 0, b); setRows(r); setSel([ri, nc]); return; }
    const nr = ri + dr; if (nr < 0 || nr >= r.length) return;
    if (r[nr].length >= 4) return say("В том ряду уже 4 кнопки");
    r[ri].splice(ci, 1); r[nr].push(b); setRows(r.filter((x) => x.length)); setSel(null);
  };
  const del = () => { const r = rows.map((row) => [...row]); r[sel[0]].splice(sel[1], 1); setRows(r.filter((x) => x.length)); setSel(null); };

  const save = async () => {
    setBusy(true); setErr("");
    try {
      await api(`/api/admin/screens/${s.key}`, { method: "PUT", body: { title: s.title, text: s.text, buttons: s.buttons, media_type: s.media_type, sort: s.sort || 0 } });
      haptic("ok"); say("Экран сохранён"); setS({ ...s, isNew: false });
      return true;
    } catch (e) { setErr(e.message); haptic("err"); return false; } finally { setBusy(false); }
  };
  const upload = async (file) => {
    if (!file) return;
    if (s.isNew && !(await save())) return;
    const form = new FormData(); form.append("file", file);
    try { const r = await api(`/api/admin/screens/${s.key}/media`, { method: "POST", form }); set({ ...r, isNew: false }); say("Медиа загружено"); }
    catch (e) { say(e.message); }
  };

  return (
    <>
      <h2>{s.title || s.key}</h2>
      <p class="sub">Экран «{s.key}». Нажми на кнопку в превью, чтобы её настроить.</p>
      <div class="tgprev">
        <div class="bubble">
          {s.media_url && (s.media_url.endsWith(".mp4") ? <video src={s.media_url} autoplay muted loop playsinline disableRemotePlayback /> : <img src={s.media_url} alt="" />)}
          <div class="bt" dangerouslySetInnerHTML={{ __html: tgHtml(s.text, ctx) }} />
        </div>
        <div class="kb">
          {rows.map((row, ri) => (
            <div class="kb-row" key={ri}>
              {row.map((b, ci) => (
                <button key={ci} class={`kb-b ${b.style || ""}${sel && sel[0] === ri && sel[1] === ci ? " sel" : ""}${b.show && b.show !== "always" ? " hidden" : ""}`}
                  onClick={() => setSel([ri, ci])} title={b.show && b.show !== "always" ? rules[b.show] : ""}>
                  {b.text.replace(/\{([a-z_]+)\}/g, (m, k) => ctx[k] ?? m)}
                </button>
              ))}
              {!readonly && row.length < 4 && <button class="kb-add" aria-label="Добавить кнопку в ряд" onClick={() => addBtn(ri)}>+</button>}
            </div>
          ))}
          {!readonly && <button class="kb-add" style="width:100%;flex:none" onClick={() => addBtn(rows.length)}>+ новый ряд</button>}
        </div>
      </div>

      {btn && (
        <div class="group" style="padding:14px">
          <label class="field"><span>Текст кнопки</span><input class="input" value={btn.text} onInput={(e) => setBtn({ text: e.currentTarget.value })} /></label>
          <label class="field"><span>Что делает</span>
            <select class="input select" value={btn.action} onChange={(e) => setBtn({ action: e.currentTarget.value, value: e.currentTarget.value === "screen" ? "main" : e.currentTarget.value === "webapp" ? "home" : "" })}>
              {Object.entries(ACTIONS).map(([k, t]) => <option value={k} key={k}>{t}</option>)}
            </select></label>
          {btn.action === "screen" && <label class="field"><span>Какой экран</span>
            <select class="input select" value={btn.value} onChange={(e) => setBtn({ value: e.currentTarget.value })}>
              {screens.map((x) => <option value={x.key} key={x.key}>{x.title}</option>)}
            </select></label>}
          {btn.action === "webapp" && <label class="field"><span>Раздел кабинета</span>
            <select class="input select" value={btn.value} onChange={(e) => setBtn({ value: e.currentTarget.value })}>
              {Object.entries(WEBAPP).map(([k, t]) => <option value={k} key={k}>{t}</option>)}
            </select></label>}
          {(btn.action === "url" || btn.action === "share") && <label class="field"><span>{btn.action === "url" ? "Адрес (https:// или {support_url})" : "Чем делиться (обычно {ref_link})"}</span>
            <input class="input" value={btn.value} onInput={(e) => setBtn({ value: e.currentTarget.value })} /></label>}
          <div class="field"><span>Цвет</span><div class="styles">
            {STYLES.map(([k, c, t]) => <button key={k} class={`swatch${(btn.style || "") === k ? " on" : ""}`} style={{ background: c }} aria-label={t} onClick={() => setBtn({ style: k })} />)}
          </div></div>
          <label class="field"><span>Когда показывать</span>
            <select class="input select" value={btn.show || "always"} onChange={(e) => setBtn({ show: e.currentTarget.value })}>
              {Object.entries(rules).map(([k, t]) => <option value={k} key={k}>{t}</option>)}
            </select></label>
          <label class="field"><span>Премиум-эмодзи иконка (ID, необязательно)</span>
            <input class="input" inputMode="numeric" value={btn.icon || ""} onInput={(e) => setBtn({ icon: e.currentTarget.value.replace(/\D/g, "") })} /></label>
          <div class="kb-tools">
            <button class="btn ghost small" aria-label="Левее" onClick={() => move(0, -1)}><Icon name="back" cls="" size={18} /></button>
            <button class="btn ghost small" aria-label="Правее" onClick={() => move(0, 1)}><Icon name="chev" cls="" size={18} /></button>
            <button class="btn ghost small" aria-label="В ряд выше" onClick={() => move(-1, 0)}><Icon name="up" cls="" size={18} /></button>
            <button class="btn ghost small" aria-label="В ряд ниже" onClick={() => move(1, 0)}><Icon name="down" cls="" size={18} /></button>
            <button class="btn ghost small danger" onClick={del}><Icon name="trash" cls="" size={18} />Удалить</button>
          </div>
        </div>
      )}

      <label class="field"><span>Название в админке</span><input class="input" value={s.title} onInput={(e) => set({ title: e.currentTarget.value })} /></label>
      <div class="field"><span>Гифка, видео или картинка</span>
        <div class="media-box">
          {s.media_url ? (s.media_url.endsWith(".mp4") ? <video class="thumb" src={s.media_url} muted autoplay loop playsinline disableRemotePlayback /> : <img class="thumb" src={s.media_url} alt="" />) : <div class="thumb" />}
          <label class="btn ghost small" style={readonly ? "pointer-events:none;opacity:.5" : ""}>
            Загрузить<input type="file" hidden accept="image/jpeg,image/png,image/webp,image/gif,video/mp4" onChange={(e) => upload(e.currentTarget.files[0])} />
          </label>
          {s.media_url && <button class="btn small danger" disabled={readonly} onClick={async () => {
            await api(`/api/admin/screens/${s.key}/media`, { method: "DELETE" }); set({ media_url: "", media_type: "" });
          }}>Убрать</button>}
        </div>
        <p class="hint">GIF или MP4 до 20 МБ — в Telegram это живая анимация. Квадрат или 16:9 смотрятся лучше всего.</p>
      </div>
      <div class="field"><span>Текст</span>
        <div class="kb-tools" style="margin:0 0 8px">
          <button class="btn ghost small" onClick={() => wrap("b")}><b>Ж</b></button>
          <button class="btn ghost small" onClick={() => wrap("i")}><i>К</i></button>
          <button class="btn ghost small" onClick={() => wrap("code")}>код</button>
          <button class="btn ghost small" onClick={() => wrap("tg-spoiler")}>спойлер</button>
        </div>
        <textarea ref={area} class="input" rows={8} value={s.text} onInput={(e) => set({ text: e.currentTarget.value })} />
        <div class={`counter${len > limit ? " over" : ""}`}>{len} / {limit}{s.media_type ? " (подпись к медиа)" : ""}</div>
        <div class="vars">{Object.entries(vars).map(([k, t]) => <button key={k} class="var" title={t} onClick={() => insert(k)}>{`{${k}}`}</button>)}</div>
        <p class="hint">Переменные подставятся для каждого клиента. Премиум-эмодзи: {'<tg-emoji emoji-id="ID">⭐</tg-emoji>'}</p>
      </div>
      {err && <p class="err">{err}</p>}
      <div class="row2">
        <button class="btn primary" disabled={readonly || busy} onClick={async () => { if (await save()) done(); }}>Сохранить</button>
        <button class="btn ghost" onClick={async () => {
          if (!readonly && !(await save())) return;
          try { await api(`/api/admin/screens/${s.key}/preview`, { method: "POST" }); say("Отправил тебе в бота"); } catch (e) { say(e.message); }
        }}><Icon name="send" cls="" size={18} />В бота</button>
      </div>
      {!s.system && !s.isNew && <button class="btn link danger mt" disabled={readonly} onClick={async () => {
        if (!confirm(`Удалить экран «${s.title}»?`)) return;
        try { await api(`/api/admin/screens/${s.key}`, { method: "DELETE" }); say("Экран удалён"); done(); } catch (e) { say(e.message); }
      }}>Удалить экран</button>}
      {readonly && <p class="ro mt">Демо: можно всё покрутить и отправить себе превью, но сохранение выключено.</p>}
    </>
  );
}

function StatusLines({ lines, readonly, done }) {
  const [v, setV] = useState(lines);
  const names = { has_sub: "Есть подписка", no_sub: "Нет подписки", expired: "Подписка закончилась" };
  return (
    <>
      <h2>Блок статуса</h2>
      <p class="sub">Подставляется вместо {"{status_block}"} и сам меняется в зависимости от подписки клиента.</p>
      {Object.entries(names).map(([k, t]) => (
        <label class="field" key={k}><span>{t}</span>
          <textarea class="input" rows={k === "has_sub" ? 5 : 3} value={v[k]} onInput={(e) => setV({ ...v, [k]: e.currentTarget.value })} /></label>
      ))}
      <button class="btn primary" style="width:100%" disabled={readonly} onClick={async () => {
        try { await api("/api/admin/status_lines", { method: "PUT", body: { lines: v } }); say("Сохранено"); done(); } catch (e) { say(e.message); }
      }}>Сохранить</button>
    </>
  );
}
