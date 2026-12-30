import { useEffect, useState } from "preact/hooks";
import { api, copy, fdate, fdt, haptic, money, plural, say, tg } from "./api.js";
import { Constructor } from "./constructor.jsx";
import { Icon, Item, Seg, Sheet, Toggle } from "./ui.jsx";

const TABS = [["home", "Обзор", "chart"], ["users", "Клиенты", "users"], ["builder", "Конструктор", "grid"], ["sales", "Продажи", "cart"], ["more", "Ещё", "dots"]];

export function Admin({ onTheme }) {
  const [tab, setTab] = useState("home");
  const [dash, setDash] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api("/api/admin/dashboard").then(setDash).catch((e) => setErr(e.message)); }, []);
  if (err) return <div class="center"><b>{err}</b><button class="btn ghost small" onClick={() => (location.search = "")}>В кабинет</button></div>;
  if (!dash) return <div class="center"><div class="spin" /></div>;
  const ro = dash.readonly;
  return (
    <div class="admin">
      <div class="page">
        {ro && <div class="ro">Демо-админка: всё можно открыть и посмотреть, изменения не сохраняются.</div>}
        {tab === "home" && <Dashboard d={dash} go={(t) => { setTab(t); scrollTo(0, 0); }} />}
        {tab === "users" && <Users ro={ro} />}
        {tab === "builder" && <Constructor readonly={ro} />}
        {tab === "sales" && <Sales ro={ro} />}
        {tab === "more" && <More ro={ro} onTheme={onTheme} />}
      </div>
      <nav class="nav"><div class="nav-in">
        {TABS.map(([k, t, ic]) => (
          <button key={k} class={tab === k ? "on" : ""} onClick={() => { haptic(); setTab(k); scrollTo(0, 0); }}><Icon name={ic} />{t}</button>
        ))}
      </div></nav>
    </div>
  );
}

/* ---------- обзор ---------- */
function UpdateBanner() {
  const [s, setS] = useState(null);
  useEffect(() => { api("/api/admin/system").then(setS).catch(() => {}); }, []);
  if (!s?.has_update) return null;
  return (
    <div class="update-banner">
      <div><b>Вышла версия {s.latest}</b><small>{s.notes[0]?.title || "Новые функции и исправления"}</small></div>
      <span class="tag ok">новое</span>
    </div>
  );
}

const SETUP = [["panel", "Подключи панель", "Remnawave, 3x-ui или Marzban — сюда будут выдаваться подписки", "more"],
  ["kassa", "Включи кассу", "Stars, карта или СБП, крипта", "sales"],
  ["brand", "Назови сервис", "Название, логотип и цвет кабинета", "more"],
  ["screen", "Оформи главный экран", "Своя гифка, текст и кнопки бота", "builder"],
  ["support", "Укажи поддержку", "Куда писать клиентам, если что-то не так", "more"]];

function Setup({ s, go }) {
  if (!s) return null;
  const done = SETUP.filter(([k]) => s[k]).length;
  if (done === SETUP.length) return null;
  return (
    <div class="card setup">
      <div class="sub-top"><b>Запуск за 5 шагов</b><span class="tag">{done} из {SETUP.length}</span></div>
      <div class="progress"><i style={{ width: `${(done / SETUP.length) * 100}%` }} /></div>
      <div class="setup-list">{SETUP.map(([k, t, sub, tab]) => (
        <button key={k} class={`setup-row${s[k] ? " done" : ""}`} onClick={() => !s[k] && go(tab)}>
          <span class="setup-dot">{s[k] && <Icon name="check" size={14} cls="" />}</span>
          <span class="tx"><b>{t}</b><small>{sub}</small></span>
        </button>))}
      </div>
    </div>
  );
}

function gbFmt(b) { const g = (b || 0) / 1024 ** 3; return g >= 1024 ? `${(g / 1024).toFixed(1)} ТБ` : g >= 1 ? `${g.toFixed(0)} ГБ` : `${Math.round(g * 1024)} МБ`; }

function Dashboard({ d, go }) {
  const max = Math.max(...d.series.map((x) => x.revenue), 1);
  const jmax = Math.max(...d.series.map((x) => x.joins), 1);
  const kind = { join: "Новый клиент", pay: "Оплата", grant: "Подписка", admin: "Админ", error: "Ошибка", news: "Новость", winback: "Возврат", license: "Лицензия", control: "Пульт" };
  const p = d.panel;
  const trend = d.revenue_week_prev > 0 ? Math.round((d.revenue_week - d.revenue_week_prev) / d.revenue_week_prev * 100) : (d.revenue_week > 0 ? 100 : 0);
  return (
    <>
      <div class="top"><h1 class="h1" style="margin:0">Обзор</h1><button class="bal" onClick={() => (location.search = "")}>Кабинет</button></div>
      <UpdateBanner />
      {!d.readonly && <Setup s={d.setup} go={go} />}
      {d.license && !d.license.valid && !d.license.server && d.license.clients >= d.license.limit * 0.8 && (
        <div class={`limit-banner${d.license.clients >= d.license.limit ? " full" : ""}`}>
          <b>{d.license.clients >= d.license.limit ? "Лимит бесплатного тарифа исчерпан" : "Скоро упрёшься в бесплатный лимит"}</b>
          <span>Активных клиентов: {d.license.clients} из {d.license.limit}. {d.license.clients >= d.license.limit ? "Новые клиенты сейчас не подключаются." : ""} Лицензия Pro снимает лимит.</span>
          <button class="btn primary small" onClick={() => tg?.openTelegramLink?.("https://t.me/FAQvpnbot?start=license")}>Купить лицензию</button>
        </div>
      )}

      {/* Главный блок выручки */}
      <section class="rev-hero">
        <div class="rev-top">
          <div><span class="rev-label">Выручка за 30 дней</span><b class="rev-big">{money(d.month_revenue)}</b></div>
          {trend !== 0 && <span class={`trend ${trend > 0 ? "up" : "down"}`}>{trend > 0 ? "↑" : "↓"} {Math.abs(trend)}%<small>за неделю</small></span>}
        </div>
        <div class="chart tall">{d.series.map((x) => <i key={x.d} class={x.revenue ? "" : "z"} style={{ height: `${Math.max(3, (x.revenue / max) * 100)}%` }} title={`${x.d}: ${x.revenue}`} />)}</div>
        <div class="chart-x"><span>{d.series[0].d.slice(5).split("-").reverse().join(".")}</span><span>сегодня {money(d.today_revenue)}</span></div>
      </section>

      {/* Живые цифры сервиса */}
      <div class="live-row">
        {p && <div class="live"><span class="live-dot" />{p.online}<small>онлайн сейчас</small></div>}
        <div class="live">{d.active}<small>активных</small></div>
        <div class="live">{d.users}<small>всего клиентов</small></div>
        {p && p.traffic_bytes > 0 && <div class="live">{gbFmt(p.traffic_bytes)}<small>трафик</small></div>}
      </div>

      {/* Ключевые метрики */}
      <div class="grid2">
        <div class="mcard"><span>Сегодня</span><b>{money(d.today_revenue)}</b><em>новых {d.today_joins}</em></div>
        <div class="mcard"><span>За неделю</span><b>{money(d.revenue_week)}</b><em>средний чек {money(d.avg_check)}</em></div>
        <div class="mcard"><span>Платных подписок</span><b>{d.active_paid}</b><em>на пробнике {d.trials_active}</em></div>
        <div class="mcard"><span>Пробник → оплата</span><b>{d.trial_conversion}%</b><em>платили {d.payers}</em></div>
        <div class="mcard"><span>ARPU</span><b>{money(d.arpu)}</b><em>с платящего</em></div>
        <div class="mcard warn-tile" onClick={() => go("users")}><span>Истекают за 3 дня</span><b>{d.expiring_3d}</b><em>напомнить →</em></div>
      </div>
      {p && (p.nodes_total > 0) && <div class="nodes-line"><span class={`dot ${p.nodes_online >= p.nodes_total ? "ok" : p.nodes_online ? "warn" : "bad"}`} />Серверы: {p.nodes_online} из {p.nodes_total} в строю</div>}

      <div class="group-t">Последние события</div>
      <div class="group">{d.log.length ? d.log.map((l, i) => (
        <Item key={i} title={kind[l.kind] || l.kind} sub={`${l.text}${l.user_id ? ` · ${l.user_id}` : ""}`} val={fdt(l.at)} />
      )) : <div class="empty">Пока тихо. События появятся, когда придут первые клиенты.</div>}</div>
    </>
  );
}

/* ---------- клиенты ---------- */
const FILTERS = [["all", "Все"], ["active", "Активные"], ["trial", "Пробник"], ["expired", "Закончилась"], ["none", "Без подписки"], ["banned", "Бан"]];
function Users({ ro }) {
  const [q, setQ] = useState("");
  const [f, setF] = useState("all");
  const [data, setData] = useState(null);
  const [open, setOpen] = useState(null);
  const load = () => api(`/api/admin/users?q=${encodeURIComponent(q)}&filter=${f}`).then(setData).catch((e) => say(e.message));
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q, f]);
  const now = Date.now() / 1000;
  return (
    <>
      <h1 class="h1">Клиенты</h1>
      <div class="search"><input class="input" placeholder="ID, @username или имя" value={q} onInput={(e) => setQ(e.currentTarget.value)} /></div>
      <div class="chips">{FILTERS.map(([k, t]) => <button key={k} class={`chip${f === k ? " on" : ""}`} onClick={() => setF(k)}>{t}</button>)}</div>
      {data && <p class="hint" style="margin:-4px 0 10px">Найдено: {data.total}</p>}
      <div class="group">{data?.items.length ? data.items.map((u) => {
        const st = !u.expire_at ? ["нет подписки", ""] : u.expire_at > now ? [u.is_trial ? "пробник" : `до ${fdate(u.expire_at)}`, u.is_trial ? "warn" : "ok"] : ["закончилась", "bad"];
        return (
          <button class="item" key={u.id || u.id_masked} onClick={() => (u.id ? setOpen(u.id) : say("В демо карточки клиентов скрыты"))}>
            <span class="tx"><b>{u.first_name || "Без имени"} {u.banned ? "🚫" : ""}</b><small>{u.username ? `@${u.username} · ` : ""}{u.id || u.id_masked}</small></span>
            <span class={`tag ${st[1]}`}>{st[0]}</span>
          </button>);
      }) : <div class="empty">{data ? "Никого не нашёл." : "Загружаю…"}</div>}</div>
      <Sheet open={!!open} onClose={() => { setOpen(null); load(); }}>{open && <UserCard id={open} ro={ro} />}</Sheet>
    </>
  );
}

function UserCard({ id, ro }) {
  const [d, setD] = useState(null);
  const [days, setDays] = useState(30);
  const [bal, setBal] = useState(100);
  const [msg, setMsg] = useState("");
  useEffect(() => { api(`/api/admin/users/${id}`).then(setD).catch((e) => say(e.message)); }, [id]);
  if (!d) return <div class="empty"><div class="spin" style="margin:auto" /></div>;
  const u = d.user, s = d.sub;
  const act = async (body, ok) => {
    try { setD(await api(`/api/admin/users/${id}`, { method: "POST", body })); say(ok); haptic("ok"); } catch (e) { say(e.message); }
  };
  return (
    <>
      <h2>{u.first_name || "Без имени"}</h2>
      <p class="sub">{u.username ? `@${u.username} · ` : ""}ID {u.id} · с нами с {fdate(u.created_at)}</p>
      <div class="group" style="padding:14px"><div class="kv">
        <span>Подписка</span><b>{s.status === "none" ? "нет" : `${s.plan || "—"} до ${s.expire_date}`}</b>
        <span>Статус</span><b>{{ active: "активна", expired: "закончилась", none: "—" }[s.status]}</b>
        {s.status !== "none" && <><span>Устройств</span><b>до {s.devices || "∞"}</b></>}
        <span>Баланс</span><b>{money(u.balance)}</b>
        <span>Пригласил</span><b>{d.refs}</b>
        {u.ref_by && <><span>Пришёл от</span><b>{u.ref_by}</b></>}
        {u.source && <><span>Источник</span><b>{u.source}</b></>}
      </div></div>
      <h3>Дни подписки</h3>
      <div class="row2" style="grid-template-columns:1fr auto auto">
        <input class="input" inputMode="numeric" value={days} onInput={(e) => setDays(parseInt(e.currentTarget.value) || 0)} />
        <button class="btn ghost small" style="height:48px" disabled={ro} onClick={() => act({ days }, `+${days} дн.`)}>Добавить</button>
        <button class="btn ghost small" style="height:48px" disabled={ro} onClick={() => act({ days: -days }, `−${days} дн.`)}>Снять</button>
      </div>
      <h3>Баланс</h3>
      <div class="row2" style="grid-template-columns:1fr auto auto">
        <input class="input" inputMode="numeric" value={bal} onInput={(e) => setBal(parseInt(e.currentTarget.value) || 0)} />
        <button class="btn ghost small" style="height:48px" disabled={ro} onClick={() => act({ balance: bal }, "Баланс пополнен")}>Начислить</button>
        <button class="btn ghost small" style="height:48px" disabled={ro} onClick={() => act({ balance: -bal }, "Списано")}>Списать</button>
      </div>
      <h3>Написать клиенту</h3>
      <textarea class="input" rows={3} placeholder="Сообщение придёт от имени бота" value={msg} onInput={(e) => setMsg(e.currentTarget.value)} />
      <button class="btn ghost small mt" disabled={ro || !msg} onClick={() => { act({ message: msg }, "Отправлено"); setMsg(""); }}>Отправить</button>
      <h3>Оплаты</h3>
      <div class="group">{d.payments.length ? d.payments.map((p) => (
        <Item key={p.id} title={`${money(p.amount)} · ${p.method}`} sub={`${fdt(p.created_at)} · ${p.kind === "plan" ? "тариф" : "пополнение"}`} val={p.status === "paid" ? "оплачено" : p.status} />
      )) : <div class="empty">Оплат не было</div>}</div>
      <button class={`btn ${u.banned ? "ghost" : "danger"} mt`} style="width:100%" disabled={ro} onClick={() => act({ banned: !u.banned }, u.banned ? "Разбанен" : "Забанен")}>
        {u.banned ? "Разбанить" : "Забанить"}</button>
    </>
  );
}

/* ---------- продажи: тарифы, промокоды, кассы, оплаты ---------- */
function Sales({ ro }) {
  const [t, setT] = useState("plans");
  return (
    <>
      <h1 class="h1">Продажи</h1>
      <Seg items={[["plans", "Тарифы"], ["promos", "Промокоды"], ["kassa", "Кассы"], ["pays", "Оплаты"]]} value={t} onChange={setT} />
      <div class="mt">
        {t === "plans" && <Plans ro={ro} />}
        {t === "promos" && <Promos ro={ro} />}
        {t === "kassa" && <Kassa ro={ro} />}
        {t === "pays" && <Payments />}
      </div>
    </>
  );
}

function Plans({ ro }) {
  const [items, setItems] = useState([]);
  const [edit, setEdit] = useState(null);
  const load = () => api("/api/admin/plans").then(setItems);
  useEffect(() => { load(); }, []);
  const save = async () => {
    try {
      const body = { ...edit, days: +edit.days, price: +edit.price, traffic_gb: +edit.traffic_gb, devices: +edit.devices, sort: +edit.sort || 0 };
      setItems(await api(edit.id ? `/api/admin/plans/${edit.id}` : "/api/admin/plans", { method: edit.id ? "PUT" : "POST", body }));
      setEdit(null); say("Тариф сохранён");
    } catch (e) { say(e.message); }
  };
  return (
    <>
      <div class="group">{items.map((p) => (
        <Item key={p.id} title={<>{p.name}{p.badge && <span class="badge">{p.badge}</span>}</>} sub={`${p.days} дн. · ${p.traffic_gb || "∞"} ГБ · до ${p.devices} устр.${p.active ? "" : " · скрыт"}`} val={money(p.price)} onClick={() => setEdit({ ...p, active: !!p.active })} />
      ))}</div>
      <button class="btn ghost small" disabled={ro} onClick={() => setEdit({ name: "", days: 30, price: 199, traffic_gb: 0, devices: 3, badge: "", sort: items.length, active: true })}><Icon name="plus" cls="" size={18} />Тариф</button>
      <Sheet open={!!edit} onClose={() => setEdit(null)}>{edit && <>
        <h2>{edit.id ? "Тариф" : "Новый тариф"}</h2>
        <label class="field"><span>Название</span><input class="input" value={edit.name} onInput={(e) => setEdit({ ...edit, name: e.currentTarget.value })} placeholder="1 месяц" /></label>
        <div class="row2">
          <label class="field"><span>Дней</span><input class="input" inputMode="numeric" value={edit.days} onInput={(e) => setEdit({ ...edit, days: e.currentTarget.value })} /></label>
          <label class="field"><span>Цена, ₽</span><input class="input" inputMode="numeric" value={edit.price} onInput={(e) => setEdit({ ...edit, price: e.currentTarget.value })} /></label>
          <label class="field"><span>Трафик, ГБ (0 — безлимит)</span><input class="input" inputMode="numeric" value={edit.traffic_gb} onInput={(e) => setEdit({ ...edit, traffic_gb: e.currentTarget.value })} /></label>
          <label class="field"><span>Устройств</span><input class="input" inputMode="numeric" value={edit.devices} onInput={(e) => setEdit({ ...edit, devices: e.currentTarget.value })} /></label>
        </div>
        <label class="field"><span>Плашка (необязательно)</span><input class="input" value={edit.badge} maxLength={16} placeholder="−20% или Хит" onInput={(e) => setEdit({ ...edit, badge: e.currentTarget.value })} /></label>
        <div class="item" style="padding:8px 0"><span class="tx"><b>Показывать клиентам</b></span><Toggle on={edit.active} onChange={(v) => setEdit({ ...edit, active: v })} label="Показывать" /></div>
        <button class="btn primary mt" style="width:100%" disabled={ro} onClick={save}>Сохранить</button>
        {edit.id && <button class="btn link danger mt" disabled={ro} onClick={async () => { setItems(await api(`/api/admin/plans/${edit.id}`, { method: "DELETE" })); setEdit(null); }}>Удалить тариф</button>}
      </>}</Sheet>
    </>
  );
}

function Promos({ ro }) {
  const [items, setItems] = useState([]);
  const [n, setN] = useState({ code: "", kind: "days", value: 7, uses: 100, days_valid: 30 });
  useEffect(() => { api("/api/admin/promos").then(setItems); }, []);
  const kinds = { days: "дней", percent: "% скидки", balance: "₽ на баланс" };
  return (
    <>
      <div class="group" style="padding:14px">
        <div class="row2">
          <label class="field"><span>Код (пусто — случайный)</span><input class="input" value={n.code} onInput={(e) => setN({ ...n, code: e.currentTarget.value.toUpperCase() })} /></label>
          <label class="field"><span>Тип</span><select class="input select" value={n.kind} onChange={(e) => setN({ ...n, kind: e.currentTarget.value })}>
            <option value="days">Дни подписки</option><option value="percent">Скидка %</option><option value="balance">Деньги на баланс</option></select></label>
          <label class="field"><span>Значение</span><input class="input" inputMode="numeric" value={n.value} onInput={(e) => setN({ ...n, value: +e.currentTarget.value || 0 })} /></label>
          <label class="field"><span>Активаций</span><input class="input" inputMode="numeric" value={n.uses} onInput={(e) => setN({ ...n, uses: +e.currentTarget.value || 1 })} /></label>
        </div>
        <label class="field"><span>Действует дней (0 — бессрочно)</span><input class="input" inputMode="numeric" value={n.days_valid} onInput={(e) => setN({ ...n, days_valid: +e.currentTarget.value || 0 })} /></label>
        <button class="btn primary small" disabled={ro} onClick={async () => { try { setItems(await api("/api/admin/promos", { method: "POST", body: n })); say("Промокод создан"); setN({ ...n, code: "" }); } catch (e) { say(e.message); } }}>Создать</button>
      </div>
      <div class="group">{items.length ? items.map((p) => (
        <div class="item" key={p.code}>
          <span class="tx"><b>{p.code}</b><small>{p.value} {kinds[p.kind]} · использовано {p.used}, осталось {p.uses_left}{p.expires_at ? ` · до ${fdate(p.expires_at)}` : ""}</small></span>
          <button class="btn small danger" disabled={ro} aria-label="Удалить" onClick={async () => setItems(await api(`/api/admin/promos/${p.code}`, { method: "DELETE" }))}><Icon name="trash" cls="" size={18} /></button>
        </div>)) : <div class="empty">Промокодов пока нет</div>}</div>
      <p class="hint">Ссылка-активатор: t.me/твой_бот?start=promo_КОД — клиент получит бонус в один тап.</p>
    </>
  );
}

function Kassa({ ro }) {
  const [d, setD] = useState(null);
  useEffect(() => { api("/api/admin/payments").then(setD); }, []);
  if (!d) return null;
  const c = d.conf;
  const set = (m, patch) => setD({ ...d, conf: { ...c, [m]: { ...(c[m] || {}), ...patch } } });
  const labels = { token: "API-токен", shop_id: "shopId", secret: "Секретный ключ" };
  return (
    <>
      {Object.entries(d.methods).map(([m, info]) => (
        <div class="group" key={m} style="padding:14px">
          <div class="item" style="padding:0 0 4px;min-height:auto"><span class="tx"><b>{info.title}</b>
            <small>{{ stars: "Без договора, деньги приходят звёздами на бота", cryptobot: "Вебхук: /pay/cryptobot", yookassa: "HTTP-уведомления: /pay/yookassa", demo: "Мгновенная оплата без денег — для проверки" }[m]}</small></span>
            <Toggle on={!!c[m]?.enabled} onChange={(v) => set(m, { enabled: v })} label={info.title} /></div>
          {c[m]?.enabled && info.fields.map((f) => (
            <label class="field mt" key={f}><span>{labels[f] || f}</span><input class="input" value={c[m]?.[f] || ""} onInput={(e) => set(m, { [f]: e.currentTarget.value })} /></label>
          ))}
        </div>
      ))}
      <button class="btn primary" style="width:100%" disabled={ro} onClick={async () => { try { const r = await api("/api/admin/payments/conf", { method: "PUT", body: d.conf }); setD({ ...d, conf: r.conf }); say("Кассы сохранены"); } catch (e) { say(e.message); } }}>Сохранить</button>
    </>
  );
}

function Payments() {
  const [st, setSt] = useState("paid");
  const [d, setD] = useState(null);
  useEffect(() => { api(`/api/admin/payments?status=${st}`).then(setD); }, [st]);
  return (
    <>
      <div class="chips">{[["paid", "Оплачены"], ["pending", "Ждут оплаты"], ["error", "Не выдана подписка"], ["failed", "Отменены"]].map(([k, t]) => <button key={k} class={`chip${st === k ? " on" : ""}`} onClick={() => setSt(k)}>{t}</button>)}</div>
      <div class="group">{d?.items.length ? d.items.map((p) => (
        <Item key={p.id} title={`${money(p.amount)} · ${p.first_name || p.user_id}`} sub={`#${p.id} · ${fdt(p.paid_at || p.created_at)} · ${p.method}${p.promo ? ` · ${p.promo}` : ""}`} val={p.kind === "plan" ? "тариф" : "баланс"} />
      )) : <div class="empty">Пусто</div>}</div>
    </>
  );
}

/* ---------- ещё ---------- */
// Разделы «Ещё», сгруппированные по смыслу
const MORE_GROUPS = [
  ["Рост и продажи", [
    ["sources", "Источники и ссылки", "hash", "UTM-метки, откуда клиенты, конверсия"],
    ["bc", "Рассылки", "megaphone", "Сообщения клиентам по сегментам"],
    ["integrations", "Интеграции", "bolt", "Вебхук событий для CRM и автоматизаций"],
  ]],
  ["Бот и кабинет", [
    ["look", "Внешний вид", "palette", "Тема, логотип, цвет, разделы"],
    ["texts", "Тексты бота", "type", "Уведомления и ответы"],
    ["settings", "Настройки", "cog", "Пробник, партнёрка, напоминания, документы"],
    ["site", "Сайт", "globe", "Лендинг на своём домене в два клика"],
  ]],
  ["Инфраструктура", [
    ["panels", "Панели", "server", "Remnawave, 3x-ui, Marzban"],
    ["system", "Система и обновления", "up", "Версия, обновление в один тап, бэкапы"],
    ["license", "Лицензия", "ticket", "Тариф, лимит клиентов, ключ"],
  ]],
];
const MORE_PROJECT = [["community", "Сообщество", "chat", "Топики, правила, новости — только у нас"],
  ["sales", "Продажа лицензий", "cart", "Ключи, выручка, выдача и отзыв"]];

function More({ ro, onTheme }) {
  const [open, setOpen] = useState("");
  const [server, setServer] = useState(false);
  useEffect(() => { api("/api/admin/license").then((l) => setServer(!!l.server)).catch(() => {}); }, []);
  return (
    <>
      <h1 class="h1">Ещё</h1>
      {MORE_GROUPS.map(([title, items]) => (
        <div key={title}><div class="group-t">{title}</div>
          <div class="group">{items.map(([k, t, ic, sub]) => <Item key={k} icon={ic} title={t} sub={sub} onClick={() => setOpen(k)} />)}</div></div>
      ))}
      {server && <div><div class="group-t">Проект FAQ VPN</div>
        <div class="group">{MORE_PROJECT.map(([k, t, ic, sub]) => <Item key={k} icon={ic} title={t} sub={sub} onClick={() => setOpen(k)} />)}</div></div>}
      <Sheet open={!!open} onClose={() => setOpen("")}>
        {open === "system" && <System ro={ro} />}
        {open === "sources" && <Sources ro={ro} />}
        {open === "integrations" && <Integrations ro={ro} />}
        {open === "license" && <LicenseAdmin ro={ro} />}
        {open === "sales" && <LicenseSales ro={ro} />}
        {open === "look" && <Look ro={ro} onTheme={onTheme} />}
        {open === "panels" && <Panels ro={ro} />}
        {open === "bc" && <Broadcasts ro={ro} />}
        {open === "texts" && <Texts ro={ro} />}
        {open === "settings" && <Settings ro={ro} />}
        {open === "site" && <Site ro={ro} />}
        {open === "community" && <Community ro={ro} />}
      </Sheet>
    </>
  );
}

const THEMES = [["lime", "Лайм", "#262626", "#d6f35a", "#fff"], ["sky", "Небо", "#262626", "#4c8dff", "#fff"], ["graphite", "Графит", "#262626", "#f2f2f2", "#fff"]];
const THEME_ALIAS = { obsidian: "lime", porcelain: "sky", aurora: "graphite" };
const SECTIONS = { devices: "Устройства", referral: "Пригласить друга", promo: "Промокоды", support: "Поддержка", docs: "Документы", status: "Статус серверов" };

function Look({ ro, onTheme }) {
  const [s, setS] = useState(null);
  useEffect(() => { api("/api/admin/settings").then(setS); }, []);
  if (!s) return null;
  const th = s.theme;
  const setTh = (patch) => { const t = { ...th, ...patch }; setS({ ...s, theme: t }); onTheme(t); };
  return (
    <>
      <h2>Внешний вид</h2>
      <p class="sub">Светлая или тёмная — как в Telegram у клиента. Тема меняет акцент.</p>
      <div class="themes">{THEMES.map(([k, t, bg, ac, fg]) => (
        <button key={k} class={`theme-card${(THEME_ALIAS[th.name] || th.name) === k ? " on" : ""}`} onClick={() => setTh({ name: k })}>
          <div class="sw" style={{ background: bg, color: fg }}><span style={{ background: ac, color: "#141414", borderRadius: 8, padding: "2px 10px", fontSize: 15 }}>27</span></div><b>{t}</b>
        </button>))}</div>
      <label class="field mt"><span>Акцентный цвет (пусто — цвет темы)</span>
        <div class="row2" style="grid-template-columns:auto 1fr"><input type="color" value={th.accent || "#d6f35a"} onInput={(e) => setTh({ accent: e.currentTarget.value })} style="width:48px;height:48px;border:0;background:none" />
          <input class="input" value={th.accent} placeholder="#d6f35a" onInput={(e) => setTh({ accent: e.currentTarget.value })} /></div></label>
      <label class="field"><span>Название сервиса</span><input class="input" value={s.brand} onInput={(e) => setS({ ...s, brand: e.currentTarget.value })} /></label>
      <label class="field"><span>Слоган</span><input class="input" value={s.tagline} onInput={(e) => setS({ ...s, tagline: e.currentTarget.value })} /></label>
      <div class="field"><span>Логотип</span><div class="media-box">
        {th.logo ? <img class="thumb" src={th.logo} alt="" /> : <div class="thumb" />}
        <label class="btn ghost small" style={ro ? "pointer-events:none;opacity:.5" : ""}>Загрузить<input type="file" hidden accept="image/png,image/jpeg,image/webp,image/svg+xml" onChange={async (e) => {
          const form = new FormData(); form.append("file", e.currentTarget.files[0]);
          try { const r = await api("/api/admin/logo", { method: "POST", form }); setTh({ logo: r.logo }); say("Логотип загружен"); } catch (er) { say(er.message); }
        }} /></label>
        {th.logo && <button class="btn small danger" onClick={() => setTh({ logo: "" })}>Убрать</button>}
      </div></div>
      <h3>Промо-баннер на главной</h3>
      <div class="group" style="padding:14px">
        <div class="item" style="padding:0 0 10px;min-height:auto"><span class="tx"><b>Показывать баннер</b><small>Яркая плашка над списком — акция, скидка, новость</small></span>
          <Toggle on={!!s.home_banner?.enabled} onChange={(v) => setS({ ...s, home_banner: { ...s.home_banner, enabled: v } })} label="Баннер" /></div>
        {s.home_banner?.enabled && <>
          <label class="field"><span>Заголовок</span><input class="input" maxLength={40} placeholder="−20% на 12 месяцев" value={s.home_banner.title} onInput={(e) => setS({ ...s, home_banner: { ...s.home_banner, title: e.currentTarget.value } })} /></label>
          <label class="field"><span>Подпись</span><input class="input" maxLength={70} placeholder="Только до 11 января" value={s.home_banner.text} onInput={(e) => setS({ ...s, home_banner: { ...s.home_banner, text: e.currentTarget.value } })} /></label>
          <div class="row2">
            <label class="field"><span>Кнопка</span><input class="input" maxLength={14} value={s.home_banner.button} onInput={(e) => setS({ ...s, home_banner: { ...s.home_banner, button: e.currentTarget.value } })} /></label>
            <label class="field"><span>Открывает</span><select class="input select" value={s.home_banner.action} onChange={(e) => setS({ ...s, home_banner: { ...s.home_banner, action: e.currentTarget.value } })}>
              <option value="plans">Тарифы</option><option value="ref">Пригласить друга</option><option value="promo">Промокод</option><option value="topup">Баланс</option><option value="connect">Подключение</option></select></label>
          </div>
        </>}
      </div>
      <h3>Разделы кабинета</h3>
      <div class="group">{Object.entries(SECTIONS).map(([k, t]) => (
        <div class="item" key={k}><span class="tx"><b>{t}</b></span><Toggle on={!!th.sections?.[k]} onChange={(v) => setTh({ sections: { ...th.sections, [k]: v } })} label={t} /></div>))}</div>
      <div class="item" style="padding:8px 0"><span class="tx"><b>Предлагать nya первым</b><small>Рекомендуемое приложение на экране подключения</small></span>
        <Toggle on={s.nya_app} onChange={(v) => setS({ ...s, nya_app: v })} label="nya" /></div>
      <button class="btn primary mt" style="width:100%" disabled={ro} onClick={async () => { try { await api("/api/admin/settings", { method: "PUT", body: { theme: s.theme, brand: s.brand, tagline: s.tagline, nya_app: s.nya_app, home_banner: s.home_banner } }); say("Сохранено"); haptic("ok"); } catch (e) { say(e.message); } }}>Сохранить</button>
    </>
  );
}

const PANEL_FIELDS = {
  remnawave: { url: "Адрес панели (https://panel.example.com)", creds: [["token", "API-токен"]], opts: [["prefix", "Префикс имён пользователей", "px"]] },
  "3x-ui": { url: "Адрес панели с путём (https://host:2053/путь)", creds: [["username", "Логин"], ["password", "Пароль"]], opts: [["inbound_id", "ID инбаунда", "1"], ["sub_base", "Адрес подписок (https://host:2096/sub)", ""], ["prefix", "Префикс", "px"]] },
  marzban: { url: "Адрес панели", creds: [["username", "Логин админа"], ["password", "Пароль"]], opts: [["prefix", "Префикс", "px"]] },
  demo: { url: "", creds: [], opts: [] },
};

function Panels({ ro }) {
  const [d, setD] = useState(null);
  const [edit, setEdit] = useState(null);
  const [opts, setOpts] = useState(null);
  const load = () => api("/api/admin/panels").then(setD);
  useEffect(() => { load(); }, []);
  if (!d) return null;
  const f = edit ? PANEL_FIELDS[edit.kind] : null;
  const save = async () => {
    try { setD(await api(edit.id ? `/api/admin/panels/${edit.id}` : "/api/admin/panels", { method: edit.id ? "PUT" : "POST", body: edit })); setEdit(null); say("Панель сохранена"); }
    catch (e) { say(e.message); }
  };
  return (
    <>
      <h2>Панели</h2>
      <p class="sub">Новые подписки выдаются на первую включённую настоящую панель. Демо — для пробы без серверов.</p>
      {!edit && <>
        <div class="group">{d.items.map((p) => (
          <Item key={p.id} icon="server" title={p.name} sub={`${p.title} · ${d.users[p.id] || 0} активных${p.active ? "" : " · выключена"}`} onClick={() => { setOpts(null); setEdit(p); }} />))}</div>
        <div class="chips">{Object.entries(d.kinds).filter(([k]) => k !== "demo").map(([k, t]) => (
          <button key={k} class="chip" disabled={ro} onClick={() => setEdit({ kind: k, name: t, url: "", creds: {}, opts: {}, active: true })}>+ {t}</button>))}</div>
      </>}
      {edit && <>
        <h3>{edit.id ? edit.name : `Новая: ${d.kinds[edit.kind]}`}</h3>
        <label class="field"><span>Название</span><input class="input" value={edit.name} onInput={(e) => setEdit({ ...edit, name: e.currentTarget.value })} /></label>
        {f.url && <label class="field"><span>{f.url}</span><input class="input" value={edit.url} onInput={(e) => setEdit({ ...edit, url: e.currentTarget.value })} /></label>}
        {f.creds.map(([k, t]) => <label class="field" key={k}><span>{t}</span><input class="input" type={k === "password" ? "password" : "text"} value={edit.creds[k] || ""} onInput={(e) => setEdit({ ...edit, creds: { ...edit.creds, [k]: e.currentTarget.value } })} /></label>)}
        {f.opts.map(([k, t, ph]) => <label class="field" key={k}><span>{t}</span><input class="input" placeholder={ph} value={edit.opts[k] || ""} onInput={(e) => setEdit({ ...edit, opts: { ...edit.opts, [k]: e.currentTarget.value } })} /></label>)}
        {edit.kind === "remnawave" && edit.id && <>
          <button class="btn ghost small" onClick={async () => { try { setOpts(await api(`/api/admin/panels/${edit.id}/options`)); } catch (e) { say(e.message); } }}>Загрузить сквады</button>
          {opts?.squads && <div class="group mt">{opts.squads.map((sq) => {
            const on = (edit.opts.squads || []).includes(sq.id);
            return <div class="item" key={sq.id}><span class="tx"><b>{sq.name}</b></span><Toggle on={on} onChange={(v) => setEdit({ ...edit, opts: { ...edit.opts, squads: v ? [...(edit.opts.squads || []), sq.id] : (edit.opts.squads || []).filter((x) => x !== sq.id) } })} label={sq.name} /></div>;
          })}</div>}
        </>}
        <div class="item" style="padding:8px 0"><span class="tx"><b>Включена</b></span><Toggle on={!!edit.active} onChange={(v) => setEdit({ ...edit, active: v })} label="Включена" /></div>
        <div class="row2 mt">
          <button class="btn primary" disabled={ro} onClick={save}>Сохранить</button>
          {edit.id ? <button class="btn ghost" onClick={async () => { const r = await api(`/api/admin/panels/${edit.id}/test`, { method: "POST" }); say((r.ok ? "✓ " : "✗ ") + r.info); }}>Проверить</button>
            : <button class="btn ghost" onClick={() => setEdit(null)}>Отмена</button>}
        </div>
        {edit.id && <button class="btn link danger mt" disabled={ro} onClick={async () => { try { setD(await api(`/api/admin/panels/${edit.id}`, { method: "DELETE" })); setEdit(null); } catch (e) { say(e.message); } }}>Удалить панель</button>}
        {edit.id && <button class="btn link mt" onClick={() => setEdit(null)}>← Ко всем панелям</button>}
      </>}
    </>
  );
}

function Broadcasts({ ro }) {
  const [d, setD] = useState(null);
  const [n, setN] = useState({ text: "", segment: "all", button: "" });
  const load = () => api("/api/admin/broadcasts").then(setD);
  useEffect(() => { load(); const t = setInterval(load, 4000); return () => clearInterval(t); }, []);
  if (!d) return null;
  return (
    <>
      <h2>Рассылка</h2>
      <label class="field"><span>Кому</span><select class="input select" value={n.segment} onChange={(e) => setN({ ...n, segment: e.currentTarget.value })}>
        {Object.entries(d.segments).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></label>
      <label class="field"><span>Текст (HTML: &lt;b&gt;, &lt;i&gt;, ссылки)</span><textarea class="input" rows={5} value={n.text} onInput={(e) => setN({ ...n, text: e.currentTarget.value })} /></label>
      <label class="field"><span>Кнопка (необязательно)</span><input class="input" placeholder="Продлить|webapp:plans  или  Канал|https://t.me/…" value={n.button} onInput={(e) => setN({ ...n, button: e.currentTarget.value })} /></label>
      <button class="btn primary" style="width:100%" disabled={ro || !n.text.trim()} onClick={async () => {
        if (!confirm(`Отправить рассылку: ${d.segments[n.segment]}?`)) return;
        try { setD(await api("/api/admin/broadcasts", { method: "POST", body: n })); setN({ ...n, text: "" }); say("Рассылка поставлена в очередь"); } catch (e) { say(e.message); }
      }}>Отправить</button>
      <h3>История</h3>
      <div class="group">{d.items.length ? d.items.map((b) => (
        <div class="item" key={b.id} style="display:block">
          <b style="display:block">{b.text.replace(/<[^>]+>/g, "").slice(0, 60)}</b>
          <small class="muted">{d.segments[b.segment]} · {fdt(b.created_at)} · {{ queued: "в очереди", running: "идёт", done: "готово", cancelled: "отменена" }[b.status]} · {b.sent}/{b.total}{b.failed ? `, не дошло ${b.failed}` : ""}</small>
          {b.status === "running" && <div class="progress"><i style={{ width: `${((b.sent + b.failed) / Math.max(1, b.total)) * 100}%` }} /></div>}
          {(b.status === "running" || b.status === "queued") && <button class="btn link danger" disabled={ro} onClick={async () => setD(await api(`/api/admin/broadcasts/${b.id}/cancel`, { method: "POST" }))}>Остановить</button>}
        </div>)) : <div class="empty">Рассылок ещё не было</div>}</div>
    </>
  );
}

const TEXT_NAMES = { trial_ok: "Пробник включён", trial_used: "Пробник уже был", trial_off: "Пробник выключен", paid_ok: "Оплата прошла", topup_ok: "Баланс пополнен",
  expire_soon: "Скоро закончится", expire_today: "Заканчивается сегодня", expired: "Закончилась", banned: "Бан", ref_joined: "Пришёл реферал",
  ref_reward: "Начисление за реферала", panel_error: "Панель не отвечает" };
function Texts({ ro }) {
  const [d, setD] = useState(null);
  useEffect(() => { api("/api/admin/texts").then(setD); }, []);
  if (!d) return null;
  return (
    <>
      <h2>Тексты бота</h2>
      <p class="sub">Сообщения, которые бот шлёт сам. В фигурных скобках — подстановки, их лучше оставить.</p>
      {Object.entries(TEXT_NAMES).map(([k, t]) => (
        <label class="field" key={k}><span>{t}</span>
          <textarea class="input" rows={3} style="min-height:80px" value={d.texts[k]} onInput={(e) => setD({ ...d, texts: { ...d.texts, [k]: e.currentTarget.value } })} />
          {d.texts[k] !== d.defaults[k] && <button class="btn link" onClick={() => setD({ ...d, texts: { ...d.texts, [k]: d.defaults[k] } })}>Вернуть как было</button>}
        </label>
      ))}
      <button class="btn primary" style="width:100%" disabled={ro} onClick={async () => { try { await api("/api/admin/texts", { method: "PUT", body: d.texts }); say("Тексты сохранены"); } catch (e) { say(e.message); } }}>Сохранить</button>
    </>
  );
}

function Settings({ ro }) {
  const [s, setS] = useState(null);
  useEffect(() => { api("/api/admin/settings").then(setS); }, []);
  if (!s) return null;
  const num = (k) => (e) => setS({ ...s, [k]: +e.currentTarget.value || 0 });
  const row = (k, t, sub) => <div class="item"><span class="tx"><b>{t}</b>{sub && <small>{sub}</small>}</span><Toggle on={!!s[k]} onChange={(v) => setS({ ...s, [k]: v })} label={t} /></div>;
  return (
    <>
      <h2>Настройки</h2>
      <h3>Пробный период</h3>
      <div class="group">{row("trial_enabled", "Пробник включён")}</div>
      <div class="row2">
        <label class="field"><span>Дней</span><input class="input" inputMode="numeric" value={s.trial_days} onInput={num("trial_days")} /></label>
        <label class="field"><span>Трафик, ГБ</span><input class="input" inputMode="numeric" value={s.trial_traffic_gb} onInput={num("trial_traffic_gb")} /></label>
        <label class="field"><span>Устройств</span><input class="input" inputMode="numeric" value={s.trial_devices} onInput={num("trial_devices")} /></label>
      </div>
      <h3>Партнёрка</h3>
      <div class="group">{row("ref_enabled", "Реферальная программа")}</div>
      <div class="row2">
        <label class="field"><span>% с оплат друга</span><input class="input" inputMode="numeric" value={s.ref_percent} onInput={num("ref_percent")} /></label>
        <label class="field"><span>Бонус другу, дней</span><input class="input" inputMode="numeric" value={s.ref_welcome_days} onInput={num("ref_welcome_days")} /></label>
      </div>
      <h3>Связь</h3>
      <label class="field"><span>Поддержка (ссылка на аккаунт или чат)</span><input class="input" value={s.support_url} onInput={(e) => setS({ ...s, support_url: e.currentTarget.value })} /></label>
      <label class="field"><span>Канал (необязательно)</span><input class="input" value={s.channel_url} onInput={(e) => setS({ ...s, channel_url: e.currentTarget.value })} /></label>
      <label class="field"><span>Курс Stars: рублей за звезду</span><input class="input" inputMode="decimal" value={s.stars_rate} onInput={(e) => setS({ ...s, stars_rate: e.currentTarget.value })} /></label>
      <label class="field"><span>Напоминать до окончания, дней (через запятую)</span><input class="input" value={(s.remind_days || []).join(", ")} onInput={(e) => setS({ ...s, remind_days: e.currentTarget.value.split(",").map((x) => parseInt(x)).filter((x) => x >= 0) })} /></label>
      <h3>Напоминания и возврат</h3>
      <label class="field"><span>Напомнить до конца подписки, часов (через запятую)</span>
        <input class="input" value={(s.remind_hours || []).join(", ")} onInput={(e) => setS({ ...s, remind_hours: e.currentTarget.value.split(",").map((x) => parseInt(x)).filter((x) => x > 0) })} /></label>
      <div class="item" style="padding:4px 0"><span class="tx"><b>Воронка возврата</b><small>Письма со скидкой тем, кто не продлил</small></span>
        <Toggle on={!!s.winback?.enabled} onChange={(v) => setS({ ...s, winback: { ...s.winback, enabled: v } })} label="Воронка" /></div>
      {s.winback?.enabled && <div class="group" style="padding:4px 14px 14px">{(s.winback.steps || []).map((st, i) => (
        <div key={i} class="wb-step">
          <div class="row2" style="grid-template-columns:1fr 1fr 1fr">
            <label class="field" style="margin:0"><span>Через, ч</span><input class="input" inputMode="numeric" value={st.after_h} onInput={(e) => { const w = { ...s.winback }; w.steps = w.steps.map((x, j) => j === i ? { ...x, after_h: +e.currentTarget.value || 0 } : x); setS({ ...s, winback: w }); }} /></label>
            <label class="field" style="margin:0"><span>Скидка %</span><input class="input" inputMode="numeric" value={st.percent || 0} onInput={(e) => { const w = { ...s.winback }; w.steps = w.steps.map((x, j) => j === i ? { ...x, percent: +e.currentTarget.value || 0 } : x); setS({ ...s, winback: w }); }} /></label>
            <label class="field" style="margin:0"><span>Срок, ч</span><input class="input" inputMode="numeric" value={st.ttl_h || 48} onInput={(e) => { const w = { ...s.winback }; w.steps = w.steps.map((x, j) => j === i ? { ...x, ttl_h: +e.currentTarget.value || 0 } : x); setS({ ...s, winback: w }); }} /></label>
          </div>
          <textarea class="input mt" rows={2} value={st.text} onInput={(e) => { const w = { ...s.winback }; w.steps = w.steps.map((x, j) => j === i ? { ...x, text: e.currentTarget.value } : x); setS({ ...s, winback: w }); }} />
          <button class="btn link danger" onClick={() => { const w = { ...s.winback }; w.steps = w.steps.filter((_, j) => j !== i); setS({ ...s, winback: w }); }}>Убрать шаг</button>
        </div>
      ))}
        <button class="btn ghost small" onClick={() => { const w = { ...s.winback, steps: [...(s.winback.steps || []), { after_h: 24, percent: 20, ttl_h: 48, text: "Вернись со скидкой −{percent}%" }] }; setS({ ...s, winback: w }); }}>+ Шаг воронки</button>
        <p class="hint">В тексте можно использовать {"{percent}"} и {"{ttl_h}"}. Скидка применяется в кабинете сама.</p>
      </div>}
      <h3>Статус серверов</h3>
      <p class="hint" style="margin:-4px 0 8px">По строке на сервер: флаг, название, состояние (ok / slow / down)</p>
      <textarea class="input" rows={4} value={(s.status_page || []).map((n) => `${n.flag || ""} ${n.name} ${n.state}`.trim()).join("\n")}
        onInput={(e) => setS({ ...s, status_page: e.currentTarget.value.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => { const p = l.split(/\s+/); const state = ["ok", "slow", "down"].includes(p[p.length - 1]) ? p.pop() : "ok"; const flag = /\p{Extended_Pictographic}|\p{Regional_Indicator}/u.test(p[0]) ? p.shift() : ""; return { flag, name: p.join(" "), state }; }) })} />
      <h3>Документы</h3>
      <label class="field"><span>Пользовательское соглашение (HTML)</span><textarea class="input" rows={5} value={s.docs.terms} onInput={(e) => setS({ ...s, docs: { ...s.docs, terms: e.currentTarget.value } })} /></label>
      <label class="field"><span>Политика конфиденциальности (HTML)</span><textarea class="input" rows={5} value={s.docs.privacy} onInput={(e) => setS({ ...s, docs: { ...s.docs, privacy: e.currentTarget.value } })} /></label>
      <button class="btn primary" style="width:100%" disabled={ro} onClick={async () => { try { await api("/api/admin/settings", { method: "PUT", body: { ...s, stars_rate: parseFloat(s.stars_rate) || 1.8, remind_hours: s.remind_hours, winback: s.winback } }); say("Сохранено"); haptic("ok"); } catch (e) { say(e.message); } }}>Сохранить</button>
    </>
  );
}

function Site({ ro }) {
  const [d, setD] = useState(null);
  const [f, setF] = useState({ domain: "", target: "remote", host: "", port: 22, user: "root", password: "", key: "" });
  const [auth, setAuth] = useState("password");
  const load = () => api("/api/admin/site").then((x) => { setD(x); if (x.domain && !f.domain) setF((o) => ({ ...o, domain: x.domain })); });
  useEffect(() => { load(); }, []);
  useEffect(() => { if (d?.status !== "running") return; const t = setInterval(load, 2000); return () => clearInterval(t); }, [d?.status]);
  if (!d) return null;
  const ip = f.target === "remote" ? f.host || "IP сервера" : d.local_ip || "IP этого сервера";
  return (
    <>
      <h2>Сайт</h2>
      <p class="sub">Лендинг с тарифами, вопросами и документами — из твоих настроек, в цветах выбранной темы. HTTPS выпускается сам.</p>
      <div class="steps">
        <div class="step"><div><b>Укажи домен</b>
          <input class="input" placeholder="vpn.example.com" value={f.domain} onInput={(e) => setF({ ...f, domain: e.currentTarget.value.trim().toLowerCase() })} /></div></div>
        <div class="step"><div><b>Где разместить</b>
          <Seg items={[["remote", "Другой сервер"], ["local", "Этот сервер"]]} value={f.target} onChange={(v) => setF({ ...f, target: v })} />
          {f.target === "remote" && <div class="mt">
            <div class="row2" style="grid-template-columns:1fr 90px">
              <input class="input" placeholder="IP сервера" value={f.host} onInput={(e) => setF({ ...f, host: e.currentTarget.value.trim() })} />
              <input class="input" inputMode="numeric" value={f.port} onInput={(e) => setF({ ...f, port: +e.currentTarget.value || 22 })} />
            </div>
            <input class="input mt" placeholder="Пользователь" value={f.user} onInput={(e) => setF({ ...f, user: e.currentTarget.value })} />
            <div class="mt"><Seg items={[["password", "Пароль"], ["key", "SSH-ключ"]]} value={auth} onChange={setAuth} /></div>
            {auth === "password" ? <input class="input mt" type="password" placeholder="Пароль root" value={f.password} onInput={(e) => setF({ ...f, password: e.currentTarget.value, key: "" })} />
              : <textarea class="input mt" rows={4} placeholder="-----BEGIN OPENSSH PRIVATE KEY-----" value={f.key} onInput={(e) => setF({ ...f, key: e.currentTarget.value, password: "" })} />}
            <p class="hint">Пароль или ключ используется один раз для установки и нигде не сохраняется.</p>
          </div>}
        </div></div>
        <div class="step"><div><b>Направь домен на сервер</b>
          <p class="muted">В DNS у регистратора создай A-запись: <b>{f.domain || "домен"}</b> → <b>{ip}</b>.</p></div></div>
      </div>
      <button class="btn primary mt" style="width:100%" disabled={ro || !f.domain || d.status === "running" || (f.target === "remote" && !f.host)} onClick={async () => {
        try { await api("/api/admin/site/deploy", { method: "POST", body: f }); setF({ ...f, password: "", key: "" }); say("Разворачиваю сайт"); setTimeout(load, 800); } catch (e) { say(e.message); }
      }}>{d.status === "running" ? "Разворачиваю…" : d.status === "done" ? "Обновить сайт" : "Развернуть сайт"}</button>
      {d.log && <><h3>Журнал{d.domain ? ` · ${d.domain}` : ""}</h3><div class="log">{d.log}</div></>}
    </>
  );
}

function Community({ ro }) {
  const [d, setD] = useState(null);
  const [text, setText] = useState("");
  useEffect(() => { api("/api/admin/community").then(setD); }, []);
  if (!d) return null;
  return (
    <>
      <h2>Сообщество</h2>
      <p class="sub">{d.chat_id ? "Чат подключён." : "Добавь бота в чат сообщества админом с правом «Управление темами» — он подключится сам."}</p>
      <div class="group">{d.topics_all.map((t) => (
        <div class="item" key={t.key}><span style="font-size:20px">{t.emoji}</span><span class="tx"><b>{t.name}</b></span><span class={`tag ${d.topics?.[t.key] ? "ok" : ""}`}>{d.topics?.[t.key] ? "есть" : "нет"}</span></div>))}</div>
      <button class="btn ghost small" disabled={ro || !d.chat_id} onClick={async () => { const r = await api("/api/admin/community/setup", { method: "POST" }); say(r.text); setD(await api("/api/admin/community")); }}>Создать топики и правила</button>
      <div class="item" style="padding:14px 0"><span class="tx"><b>Публиковать обновления FAQ VPN</b><small>После каждого обновления — пост «что нового» в «Новостях»</small></span>
        <Toggle on={!!d.announce_releases} onChange={async (v) => { try { setD(await api("/api/admin/community", { method: "PUT", body: { announce_releases: v } })); } catch (e) { say(e.message); } }} label="Публиковать обновления" /></div>
      <h3>Новость</h3>
      <textarea class="input" rows={4} placeholder="Текст новости (HTML)" value={text} onInput={(e) => setText(e.currentTarget.value)} />
      <button class="btn primary mt" style="width:100%" disabled={ro || !text.trim()} onClick={async () => { const r = await api("/api/admin/community/news", { method: "POST", body: { text } }); say(r.text); setText(""); }}>Опубликовать в «Новостях»</button>
    </>
  );
}

function System({ ro }) {
  const [s, setS] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = (force = 0) => api(`/api/admin/system?force=${force}`).then(setS).catch((e) => say(e.message));
  useEffect(() => { load(); }, []);
  const running = s?.status?.state === "running" && Date.now() / 1000 - (s.status.at || 0) < 900;
  useEffect(() => {
    if (!running) return;
    const t = setInterval(async () => {
      try { await load(); } catch { /* перезапуск — ответа пока нет */ }
    }, 3000);
    return () => clearInterval(t);
  }, [running]);
  if (!s) return <div class="empty"><div class="spin" style="margin:auto" /></div>;
  const icons = { "Новое": "✨", "Улучшено": "⚡️", "Исправлено": "🩹", "Важно": "⚠️" };
  const kb = (n) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} МБ` : `${Math.max(1, Math.round(n / 1024))} КБ`);
  const up = s.uptime > 86400 ? `${Math.floor(s.uptime / 86400)} дн.` : s.uptime > 3600 ? `${Math.floor(s.uptime / 3600)} ч` : `${Math.floor(s.uptime / 60)} мин`;
  return (
    <>
      <h2>Система</h2>
      <div class="version-card">
        <span class="muted">Установлена</span>
        <b class="ver">{s.current}</b>
        {s.has_update ? <span class="tag ok">доступна {s.latest}</span> : <span class="tag">{s.error || "последняя версия"}</span>}
      </div>
      {running && (
        <div class="group" style="padding:14px">
          <b>Обновляю{s.status.version ? ` до ${s.status.version}` : ""}…</b>
          <p class="muted">{s.status.message}</p>
          <div class="progress indet"><i /></div>
          <p class="hint">Бот перезапустится и пришлёт сообщение, когда всё будет готово.</p>
        </div>
      )}
      {!running && s.status?.state === "error" && <p class="err">Последнее обновление не удалось: {s.status.message}</p>}
      {s.has_update && !running && (
        <>
          <h3>Что нового</h3>
          {s.notes.map((n) => (
            <div class="group" key={n.version} style="padding:14px">
              <b>{n.version}</b>{n.title && <p class="muted" style="margin:2px 0 8px">{n.title}</p>}
              {Object.entries(n.items).map(([sec, items]) => (
                <div key={sec} style="margin-top:8px"><b style="font-size:14px">{icons[sec] || "•"} {sec}</b>
                  <ul class="notes">{items.map((it, i) => <li key={i}>{it}</li>)}</ul></div>
              ))}
            </div>
          ))}
          {s.updater ? (
            <button class="btn primary" style="width:100%" disabled={ro || busy} onClick={async () => {
              if (!confirm(`Обновить FAQ VPN до ${s.latest}? Перед обновлением сохранится бэкап базы.`)) return;
              setBusy(true);
              try { await api("/api/admin/system/update", { method: "POST" }); haptic("ok"); say("Обновление запущено"); await load(); }
              catch (e) { say(e.message); }
              setBusy(false);
            }}>Обновить до {s.latest}</button>
          ) : <p class="hint">Обновление по кнопке работает после установки через установщик. Сейчас — на сервере: <b>faqvpn update</b></p>}
        </>
      )}
      <button class="btn ghost small mt" onClick={() => load(1)}>Проверить обновления</button>
      <h3>Сервер</h3>
      <div class="group" style="padding:14px"><div class="kv">
        <span>Работает без перезапуска</span><b>{up}</b>
        <span>База</span><b>{kb(s.db_size)} · {s.users} {plural(s.users, "клиент", "клиента", "клиентов")}</b>
        <span>Обновление из бота</span><b>{s.updater ? "включено" : "через сервер"}</b>
      </div></div>
      <h3>Бэкапы базы</h3>
      <div class="group">{s.backups.length ? s.backups.map((b) => <Item key={b.name} title={fdt(b.at)} sub={b.name} val={kb(b.size)} />)
        : <div class="empty">Бэкапов пока нет. Они делаются и сами — перед каждым обновлением.</div>}</div>
      <button class="btn ghost small" disabled={ro || busy} onClick={async () => {
        setBusy(true); try { setS(await api("/api/admin/system/backup", { method: "POST" })); say("Бэкап сохранён"); } catch (e) { say(e.message); } setBusy(false);
      }}>Сделать бэкап сейчас</button>
      <h3>Команды на сервере</h3>
      <div class="group">{[["faqvpn update", "обновиться"], ["faqvpn status", "состояние"], ["faqvpn doctor", "диагностика"], ["faqvpn logs", "логи"], ["faqvpn backup", "бэкап базы"]].map(([c, t]) => (
        <div class="item" key={c}><span class="tx"><code class="cmd">{c}</code></span><span class="val">{t}</span></div>))}</div>
    </>
  );
}

const LIC_NAMES = { free: "Старт — бесплатно", month: "Pro · месяц", year: "Pro · год", lifetime: "Навсегда" };

function LicenseAdmin({ ro }) {
  const [l, setL] = useState(null);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api("/api/admin/license").then(setL).catch((e) => say(e.message)); }, []);
  if (!l) return <div class="empty"><div class="spin" style="margin:auto" /></div>;
  const pct = l.limit ? Math.min(100, (l.clients / l.limit) * 100) : 0;
  return (
    <>
      <h2>Лицензия</h2>
      <div class="version-card">
        <span class="muted">Тариф</span>
        <b class="ver" style="font-size:30px">{LIC_NAMES[l.plan] || l.plan}</b>
        {l.valid ? <span class="tag ok">{l.expires_at ? `до ${fdate(l.expires_at)}` : "бессрочно"}</span>
          : l.reason ? <span class="tag bad">{l.reason}</span> : <span class="tag">до {l.free_limit} активных клиентов</span>}
      </div>
      {!l.valid && !l.server && (
        <div class="group" style="padding:14px">
          <div class="sub-top"><b>Активных клиентов</b><span class="tag">{l.clients} из {l.limit}</span></div>
          <div class="progress"><i style={{ width: `${pct}%`, background: pct >= 100 ? "var(--bad)" : undefined }} /></div>
          <p class="hint">Сверх лимита не подключаются только новые клиенты — старые продлеваются, оплаченное выдаётся всегда.</p>
        </div>
      )}
      {!l.server && <>
        <h3>Ключ</h3>
        <input class="input" placeholder="FAQ-XXXXX-XXXXX-XXXXX-XXXXX" value={key} onInput={(e) => setKey(e.currentTarget.value.toUpperCase())} />
        {l.key && <p class="hint">Сейчас: {l.key}</p>}
        <div class="row2 mt">
          <button class="btn primary" disabled={ro || busy || !key} onClick={async () => {
            setBusy(true); try { setL(await api("/api/admin/license", { method: "PUT", body: { key } })); setKey(""); say("Лицензия активирована"); haptic("ok"); } catch (e) { say(e.message); haptic("err"); } setBusy(false);
          }}>Активировать</button>
          <button class="btn" onClick={() => tg?.openTelegramLink?.("https://t.me/FAQvpnbot?start=license")}>Купить</button>
        </div>
        <h3>Цены</h3>
        <div class="group">{l.plans.map((p) => <Item key={p.id} title={p.title} sub={p.note} val={money(p.price)} />)}</div>
      </>}
      {l.server && <p class="hint">Это сервер лицензий — у него бессрочная лицензия. Продажи — в «Ещё → Продажа лицензий».</p>}
    </>
  );
}

function LicenseSales({ ro }) {
  const [d, setD] = useState(null);
  const [q, setQ] = useState("");
  const [n, setN] = useState({ owner_id: "", plan: "year", note: "" });
  const load = () => api(`/api/admin/licenses?q=${encodeURIComponent(q)}`).then(setD).catch((e) => say(e.message));
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q]);
  if (!d) return <div class="empty"><div class="spin" style="margin:auto" /></div>;
  const act = async (key, action, days = 30) => { try { setD(await api(`/api/admin/licenses/${key}`, { method: "POST", body: { action, days } })); say("Готово"); } catch (e) { say(e.message); } };
  return (
    <>
      <h2>Продажа лицензий</h2>
      <div class="kpis">
        <div class="kpi"><span>Активных</span><b>{d.stats.active ?? 0}</b></div>
        <div class="kpi"><span>Навсегда</span><b>{d.stats.lifetime ?? 0}</b></div>
        <div class="kpi"><span>За 30 дней</span><b>{money(d.stats.month_revenue)}</b></div>
        <div class="kpi"><span>Всего</span><b>{money(d.stats.revenue)}</b></div>
      </div>
      <h3>Выдать вручную</h3>
      <div class="group" style="padding:14px">
        <div class="row2">
          <label class="field"><span>Telegram ID</span><input class="input" inputMode="numeric" value={n.owner_id} onInput={(e) => setN({ ...n, owner_id: e.currentTarget.value.replace(/\D/g, "") })} /></label>
          <label class="field"><span>Тариф</span><select class="input select" value={n.plan} onChange={(e) => setN({ ...n, plan: e.currentTarget.value })}>
            <option value="month">Pro · месяц</option><option value="year">Pro · год</option><option value="lifetime">Навсегда</option></select></label>
        </div>
        <label class="field"><span>Заметка</span><input class="input" value={n.note} placeholder="За что выдана" onInput={(e) => setN({ ...n, note: e.currentTarget.value })} /></label>
        <button class="btn primary small" disabled={ro || !n.owner_id} onClick={async () => {
          try { setD(await api("/api/admin/licenses", { method: "POST", body: { ...n, owner_id: +n.owner_id } })); say("Ключ выдан и отправлен человеку"); setN({ ...n, owner_id: "", note: "" }); } catch (e) { say(e.message); }
        }}>Выдать и отправить</button>
      </div>
      <h3>Ключи</h3>
      <input class="input" placeholder="Ключ, @бот или ID владельца" value={q} onInput={(e) => setQ(e.currentTarget.value)} />
      <div class="group mt">{d.items.length ? d.items.map((l) => (
        <div class="item" key={l.key} style="display:block">
          <div class="sub-top"><button class="cmd" onClick={() => copy(l.key, "Ключ скопирован")}>{l.key}</button>
            <span class={`tag ${l.status !== "active" ? "bad" : l.expires_at && l.expires_at < Date.now() / 1000 ? "warn" : "ok"}`}>{l.status !== "active" ? "отозван" : l.expires_at ? `до ${fdate(l.expires_at)}` : "навсегда"}</span></div>
          <small class="muted" style="display:block;margin-top:4px">{LIC_NAMES[l.plan]} · владелец {l.owner_id}{l.bot_username ? ` · @${l.bot_username}` : " · не привязан"}{l.clients ? ` · ${l.clients} клиентов` : ""}{l.version ? ` · v${l.version}` : ""}</small>
          <div class="kb-tools">
            {l.expires_at > 0 && <button class="btn small" disabled={ro} onClick={() => act(l.key, "extend", 30)}>+30 дней</button>}
            {l.bot_id && <button class="btn small" disabled={ro} onClick={() => act(l.key, "unbind")}>Отвязать бота</button>}
            {l.status === "active" ? <button class="btn small danger" disabled={ro} onClick={() => confirm("Отозвать ключ?") && act(l.key, "revoke")}>Отозвать</button>
              : <button class="btn small" disabled={ro} onClick={() => act(l.key, "restore")}>Вернуть</button>}
          </div>
        </div>)) : <div class="empty">Ключей пока нет</div>}</div>
    </>
  );
}

function Sources({ ro }) {
  const [d, setD] = useState(null);
  const [n, setN] = useState({ title: "", source: "", medium: "", campaign: "" });
  const load = () => api("/api/admin/sources").then(setD).catch((e) => say(e.message));
  useEffect(() => { load(); }, []);
  if (!d) return <div class="empty"><div class="spin" style="margin:auto" /></div>;
  const link = (c) => `https://t.me/${d.bot}?start=c_${c.code}`;
  return (
    <>
      <h2>Источники и ссылки</h2>
      <p class="sub">Создай ссылку с меткой для рекламы — и увидишь, сколько с неё пришло и купило.</p>
      <div class="group" style="padding:14px">
        <div class="row2"><label class="field" style="margin:0"><span>Метка (латиницей)</span><input class="input" placeholder="telegram_ads" value={n.source} onInput={(e) => setN({ ...n, source: e.currentTarget.value })} /></label>
          <label class="field" style="margin:0"><span>Название</span><input class="input" placeholder="Реклама в канале" value={n.title} onInput={(e) => setN({ ...n, title: e.currentTarget.value })} /></label></div>
        <button class="btn primary small mt" disabled={ro || !n.source} onClick={async () => { try { setD(await api("/api/admin/sources", { method: "POST", body: n })); say("Ссылка создана"); setN({ title: "", source: "", medium: "", campaign: "" }); } catch (e) { say(e.message); } }}>Создать ссылку</button>
      </div>
      {d.campaigns.length > 0 && <><h3>Ссылки</h3><div class="group">{d.campaigns.map((c) => (
        <div class="item" key={c.code} style="display:block">
          <div class="sub-top"><b>{c.title || c.source}</b><span class="val">{c.clicks} переходов</span></div>
          <button class="code" style="width:100%;text-align:left;margin-top:8px" onClick={() => copy(link(c), "Ссылка скопирована")}>{link(c)}</button>
          <button class="btn link danger" disabled={ro} onClick={async () => setD(await api(`/api/admin/sources/${c.code}`, { method: "DELETE" }))}>Удалить</button>
        </div>))}</div></>}
      <h3>Откуда приходят</h3>
      <div class="group">{d.items.map((x) => (
        <div class="item" key={x.source}><span class="tx"><b>{x.source}</b><small>{x.users} чел. · купили {x.payers} · CR {x.cr}%</small></span><span class="val">{money(x.revenue)}</span></div>
      ))}</div>
    </>
  );
}

function Integrations({ ro }) {
  const [url, setUrl] = useState("");
  const [has, setHas] = useState(false);
  useEffect(() => { api("/api/admin/integrations").then((d) => { setUrl(d.webhook_url); setHas(d.has); }).catch((e) => say(e.message)); }, []);
  return (
    <>
      <h2>Интеграции</h2>
      <p class="sub">FAQ VPN отправит событие на твой адрес при каждой регистрации и оплате. Подключай CRM, Google Sheets, n8n, Make — что угодно.</p>
      <label class="field"><span>Адрес вебхука (https://)</span><input class="input" placeholder="https://hook.example.com/faqvpn" value={url} onInput={(e) => setUrl(e.currentTarget.value)} /></label>
      <p class="hint">Формат: POST JSON {"{ event, at, user_id, amount, … }"}. События: регистрация клиента, оплата.</p>
      <div class="row2 mt">
        <button class="btn primary" disabled={ro} onClick={async () => { try { await api("/api/admin/integrations", { method: "PUT", body: { webhook_url: url } }); setHas(!!url); say("Сохранено"); } catch (e) { say(e.message); } }}>Сохранить</button>
        <button class="btn" disabled={ro || !has} onClick={async () => { try { await api("/api/admin/integrations/test", { method: "POST" }); say("Тестовое событие отправлено"); } catch (e) { say(e.message); } }}>Проверить</button>
      </div>
    </>
  );
}
