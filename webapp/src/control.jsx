import { useEffect, useState } from "preact/hooks";
import { api, copy, fdate, haptic, money, plural, say } from "./api.js";
import { Icon, Item, Seg, Sheet } from "./ui.jsx";

const LIC = { month: "Pro · месяц", year: "Pro · год", lifetime: "Навсегда", free: "Старт" };

export function Control() {
  const [tab, setTab] = useState("home");
  const [err, setErr] = useState("");
  const [ov, setOv] = useState(null);
  useEffect(() => { api("/api/control/overview").then(setOv).catch((e) => setErr(e.message)); }, []);
  if (err) return <div class="center"><b>Пульт недоступен</b><span>{err}</span></div>;
  return (
    <div class="admin control">
      <div class="page">
        {tab === "home" && <Overview ov={ov} />}
        {tab === "licenses" && <Licenses />}
        {tab === "broadcast" && <Broadcast />}
      </div>
      <nav class="tabbar"><div class="tabbar-in">
        {[["home", "Обзор", "chart"], ["licenses", "Лицензии", "ticket"], ["broadcast", "Рассылка", "megaphone"]].map(([k, t, ic]) => (
          <button key={k} class={tab === k ? "on" : ""} onClick={() => { haptic(); setTab(k); scrollTo(0, 0); }}><Icon name={ic} />{t}</button>
        ))}
      </div></nav>
    </div>
  );
}

function Overview({ ov }) {
  if (!ov) return <div class="center"><div class="spin" /></div>;
  const max = Math.max(...ov.series.map((x) => x.v), 1);
  return (
    <>
      <h1 class="h1">Пульт FAQ VPN</h1>
      <div class="kpis">
        <div class="kpi wide"><span>Выручка за 30 дней · лицензии</span><b>{money(ov.revenue_month)}</b>
          <div class="chart">{ov.series.map((x) => <i key={x.d} class={x.v ? "" : "z"} style={{ height: `${Math.max(2, (x.v / max) * 100)}%` }} />)}</div>
          <div class="chart-x"><span>{ov.series[0].d.slice(5).split("-").reverse().join(".")}</span><span>сегодня</span></div>
        </div>
        <div class="kpi"><span>Активных лицензий</span><b>{ov.licenses_active}</b></div>
        <div class="kpi"><span>Навсегда</span><b>{ov.lifetime}</b></div>
        <div class="kpi"><span>≈ MRR</span><b>{money(ov.mrr)}</b></div>
        <div class="kpi"><span>Выручка всего</span><b>{money(ov.revenue_total)}</b></div>
        <div class="kpi"><span>Установок на связи</span><b>{ov.online} / {ov.installs}</b></div>
        <div class="kpi"><span>Клиентов во всех ботах</span><b>{ov.clients}</b></div>
        <div class="kpi"><span>Истекают за 7 дней</span><b>{ov.expiring}</b></div>
        <div class="kpi"><span>Всего ключей</span><b>{ov.licenses_total}</b></div>
      </div>
      <div class="group-t">Цены</div>
      <div class="group">{ov.prices.map((p) => <Item key={p.id} title={LIC[p.id] || p.id} sub={p.note} val={money(p.price)} />)}</div>
    </>
  );
}

const FILTERS = [["all", "Все"], ["active", "Активные"], ["online", "На связи"], ["stale", "Молчат"], ["expired", "Истекли"], ["revoked", "Отозваны"]];

function Licenses() {
  const [q, setQ] = useState("");
  const [f, setF] = useState("all");
  const [d, setD] = useState(null);
  const [open, setOpen] = useState(null);
  const [add, setAdd] = useState(false);
  const load = () => api(`/api/control/licenses?q=${encodeURIComponent(q)}&filter=${f}`).then(setD).catch((e) => say(e.message));
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q, f]);
  const now = Date.now() / 1000;
  return (
    <>
      <div class="top"><h1 class="h1" style="margin:0">Лицензии</h1><button class="bal" onClick={() => setAdd(true)}>+ Выдать</button></div>
      <input class="input mt" placeholder="Ключ, @бот, домен или ID" value={q} onInput={(e) => setQ(e.currentTarget.value)} />
      <div class="chips mt">{FILTERS.map(([k, t]) => <button key={k} class={`chip${f === k ? " on" : ""}`} onClick={() => setF(k)}>{t}</button>)}</div>
      <div class="group">{d?.items.length ? d.items.map((l) => {
        const st = l.status !== "active" ? ["bad", "отозван"] : l.expires_at && l.expires_at < now ? ["warn", "истёк"] : ["ok", l.expires_at ? `до ${fdate(l.expires_at)}` : "навсегда"];
        return (
          <button class="item" key={l.key} onClick={() => setOpen(l)} style="display:block;text-align:left">
            <div class="sub-top"><b style="font-family:ui-monospace,monospace;font-size:13px">{l.key}</b><span class={`tag ${st[0]}`}>{st[1]}</span></div>
            <small class="muted" style="display:block;margin-top:4px">{LIC[l.plan]} · {l.bot_username ? `@${l.bot_username}` : "не привязан"}{l.online ? " · 🟢 на связи" : l.bot_id ? " · ⚪ молчит" : ""}{l.clients ? ` · ${l.clients} кл.` : ""}{l.version ? ` · v${l.version}` : ""}</small>
          </button>
        );
      }) : <div class="empty">{d ? "Ничего не найдено" : "Загружаю…"}</div>}</div>
      <Sheet open={!!open} onClose={() => { setOpen(null); load(); }}>{open && <LicenseCard lic={open} onDone={() => { setOpen(null); load(); }} />}</Sheet>
      <Sheet open={add} onClose={() => setAdd(false)}><IssueForm onDone={() => { setAdd(false); load(); }} /></Sheet>
    </>
  );
}

function LicenseCard({ lic, onDone }) {
  const [l, setL] = useState(lic);
  const act = async (action, days = 30) => { try { setL(await api(`/api/control/licenses/${l.key}`, { method: "POST", body: { action, days } })); say("Готово"); haptic("ok"); } catch (e) { say(e.message); } };
  return (
    <>
      <h2>Лицензия</h2>
      <button class="code" style="width:100%;text-align:left" onClick={() => copy(l.key, "Ключ скопирован")}>{l.key}</button>
      <div class="group mt" style="padding:14px"><div class="kv">
        <span>Тариф</span><b>{LIC[l.plan]}</b>
        <span>Статус</span><b>{l.status === "active" ? (l.expires_at ? `до ${fdate(l.expires_at)}` : "навсегда") : "отозван"}</b>
        <span>Владелец</span><b>{l.owner_id}</b>
        <span>Бот</span><b>{l.bot_username ? `@${l.bot_username}` : "не привязан"}</b>
        {l.domain && <><span>Домен</span><b>{l.domain}</b></>}
        {l.version && <><span>Версия</span><b>{l.version}</b></>}
        {l.clients ? <><span>Клиентов</span><b>{l.clients}</b></> : null}
        {l.last_check && <><span>На связи</span><b>{fdate(l.last_check)}</b></>}
        {l.note && <><span>Заметка</span><b>{l.note}</b></>}
      </div></div>
      <div class="kb-tools mt">
        {l.expires_at > 0 && <button class="btn small" onClick={() => act("extend", 30)}>+30 дней</button>}
        {l.expires_at > 0 && <button class="btn small" onClick={() => act("extend", 365)}>+год</button>}
        {l.bot_id && <button class="btn small" onClick={() => act("unbind")}>Отвязать бота</button>}
        {l.status === "active" ? <button class="btn small danger" onClick={() => confirm("Отозвать ключ? Установка перестанет принимать новых клиентов.") && act("revoke")}>Отозвать</button>
          : <button class="btn small" onClick={() => act("restore")}>Вернуть</button>}
      </div>
    </>
  );
}

function IssueForm({ onDone }) {
  const [owner, setOwner] = useState("");
  const [plan, setPlan] = useState("year");
  const [note, setNote] = useState("");
  return (
    <>
      <h2>Выдать лицензию</h2>
      <p class="sub">Ключ придёт человеку в личку от бота-пульта.</p>
      <label class="field"><span>Telegram ID владельца</span><input class="input" inputMode="numeric" value={owner} onInput={(e) => setOwner(e.currentTarget.value.replace(/\D/g, ""))} /></label>
      <label class="field"><span>Тариф</span><select class="input select" value={plan} onChange={(e) => setPlan(e.currentTarget.value)}>
        <option value="month">Pro · месяц</option><option value="year">Pro · год</option><option value="lifetime">Навсегда</option></select></label>
      <label class="field"><span>Заметка</span><input class="input" value={note} placeholder="За что / кому" onInput={(e) => setNote(e.currentTarget.value)} /></label>
      <button class="btn primary big" disabled={!owner} onClick={async () => {
        try { await api("/api/control/licenses", { method: "POST", body: { owner_id: +owner, plan, note } }); say("Ключ выдан и отправлен"); haptic("ok"); onDone(); }
        catch (e) { say(e.message); }
      }}>Выдать</button>
    </>
  );
}

const SEGS = [["all", "Всем владельцам"], ["active", "С активной лицензией"], ["expiring", "У кого истекает (7 дн.)"], ["stale", "Чьи боты молчат"]];

function Broadcast() {
  const [text, setText] = useState("");
  const [seg, setSeg] = useState("all");
  const [busy, setBusy] = useState(false);
  return (
    <>
      <h1 class="h1">Рассылка владельцам</h1>
      <p class="muted" style="margin:-8px 0 14px">Сообщение придёт владельцам ботов от бота-пульта. Их клиенты ничего не увидят.</p>
      <h3 class="ctl-h">Кому</h3>
      <select class="input select" value={seg} onChange={(e) => setSeg(e.currentTarget.value)}>{SEGS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
      <h3 class="ctl-h">Текст (HTML)</h3>
      <textarea class="input" rows={6} placeholder="Вышло обновление 0.8 — чиним…" value={text} onInput={(e) => setText(e.currentTarget.value)} />
      <button class="btn primary big mt" disabled={busy || !text.trim()} onClick={async () => {
        if (!confirm("Отправить рассылку владельцам?")) return;
        setBusy(true);
        try { const r = await api("/api/control/broadcast", { method: "POST", body: { text, segment: seg } }); say(`Отправлено ${r.sent} из ${r.total}`); setText(""); }
        catch (e) { say(e.message); }
        setBusy(false);
      }}>Отправить</button>
    </>
  );
}
