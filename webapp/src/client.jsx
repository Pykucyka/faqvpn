import { useEffect, useMemo, useState } from "preact/hooks";
import qrcode from "qrcode-generator";
import { api, cleanHtml, copy, fdate, fdt, gb, haptic, money, openLink, platform, plural, say, tg } from "./api.js";
import { Icon, Item, Meter, Seg, Sheet } from "./ui.jsx";

const PLATFORMS = [["ios", "iPhone"], ["android", "Android"], ["windows", "Windows"], ["macos", "Mac"], ["linux", "Linux"]];

export function Client({ me, reload, open: initial }) {
  const [sheet, setSheet] = useState(initial && initial !== "home" ? initial : "");
  const [payload, setPayload] = useState(null);
  const s = me.settings, sub = me.sub, cur = s.currency;
  const sec = s.theme.sections || {};
  const active = sub.status === "active";
  const go = (name, data = null) => { haptic(); setPayload(data); setSheet(name); };
  const close = () => setSheet("");

  const trial = async () => {
    try { await api("/api/app/trial", { method: "POST" }); haptic("ok"); say(`Пробный период на ${s.trial_days} дн. включён`); await reload(); setSheet("connect"); }
    catch (e) { say(e.message); haptic("err"); }
  };
  const left = sub.days_left || 0;
  const pill = active ? (left <= 3 ? ["warn", "Скоро закончится"] : ["ok", "Активна"]) : sub.status === "expired" ? ["bad", "Закончилась"] : null;

  return (
    <main class="page">
      <header class="top">
        <div class="brand">
          {s.theme.logo ? <img src={s.theme.logo} alt="" /> : <span class="mark" aria-hidden="true">{(s.brand || "V")[0]}</span>}
          <span>{s.brand}</span>
        </div>
        <button class="bal" onClick={() => go("topup")} aria-label="Баланс">{money(me.user.balance, cur)}</button>
      </header>

      {sub.status !== "none" ? (
        <section class="card subcard rise">
          <div class="sub-top">
            <span class="sub-name">{sub.plan || "Подписка"}</span>
            {pill && <span class={`pill ${pill[0]}`}>{pill[1]}</span>}
          </div>
          <div class="sub-days"><b>{active ? left : 0}</b><span>{plural(active ? left : 0, "день", "дня", "дней")}</span></div>
          <p class="sub-date">{active ? `Действует до ${sub.expire_date}` : `Отключена ${sub.expire_date}. Продли — и всё снова заработает.`}</p>
          {active && sub.limit > 0 && <><Meter used={sub.used} limit={sub.limit} /><p class="fine">Трафик: {gb(sub.used)} из {gb(sub.limit)}</p></>}
          <div class="sub-actions">
            {active && <button class="btn primary big" onClick={() => go("connect")}>Подключить</button>}
            <button class={`btn big${active ? "" : " primary"}`} onClick={() => go("plans")}>Продлить</button>
          </div>
          {active && (
            <div class="tools">
              {sec.devices && <button class="tool" onClick={() => go("devices")}><Icon name="phone" />Устройства</button>}
              <button class="tool" onClick={() => go("connect", "qr")}><Icon name="qr" />QR-код</button>
              <button class="tool" onClick={() => copy(sub.sub_url, "Ссылка скопирована")}><Icon name="copy" />Ссылка</button>
            </div>
          )}
        </section>
      ) : me.user.trial_available ? (
        <section class="card trial rise">
          <div class="sub-top"><span class="sub-name">Пробный период</span><span class="pill ok">Бесплатно</span></div>
          <h2 class="trial-title">Попробуй {s.trial_days} {plural(s.trial_days, "день", "дня", "дней")} без оплаты</h2>
          <p class="sub">Без карты и привязок. Подключение займёт минуту.</p>
          <div class="facts">
            <div><b>{s.trial_days}</b><span>{plural(s.trial_days, "день", "дня", "дней")}</span></div>
            <div><b>∞</b><span>скорость</span></div>
            <div><b>{me.plans[0]?.devices || 3}</b><span>устройства</span></div>
          </div>
          <button class="btn primary big" onClick={trial}>Включить пробный период</button>
          <button class="btn link" onClick={() => go("plans")}>Сразу выбрать тариф</button>
        </section>
      ) : (
        <section class="card rise">
          <h2 class="trial-title">Подписки пока нет</h2>
          <p class="sub">Выбери тариф — подключение займёт минуту.</p>
          <button class="btn primary big mt" onClick={() => go("plans")}>Выбрать тариф</button>
        </section>
      )}

      {sec.status && s.status_page?.length > 0 && (
        <button class="servers rise" onClick={() => go("status")} aria-label="Статус серверов">
          {s.status_page.slice(0, 6).map((n, i) => (
            <span key={i} class="srv"><span class="flag">{n.flag || "🌐"}</span>{n.name}<span class={`dot ${n.state === "ok" ? "ok" : n.state === "down" ? "bad" : "warn"}`} /></span>
          ))}
        </button>
      )}

      {s.home_banner?.enabled && s.home_banner.title && (
        <button class="promo-card rise" onClick={() => go(s.home_banner.action || "plans")}>
          <span class="tx"><b>{s.home_banner.title}</b>{s.home_banner.text && <small>{s.home_banner.text}</small>}</span>
          <span class="promo-btn">{s.home_banner.button || "Смотреть"}</span>
        </button>
      )}

      {s.ref_enabled && sec.referral && (
        <div class="card ref-card rise">
          <span class="ref-ic"><Icon name="users" /></span>
          <span class="tx"><b>Пригласи друга</b><small>{s.ref_percent}% с его оплат — тебе на баланс, другу +{s.ref_welcome_days} дн.</small></span>
          <button class="btn primary small" onClick={() => go("ref")}>Позвать</button>
        </div>
      )}

      <div class="card list rise">
        {active && <Item icon="wrench" title="Не работает VPN" onClick={() => go("doctor")} />}
        {sec.promo && <Item icon="ticket" title="Промокод" onClick={() => go("promo")} />}
        <Item icon="wallet" title="Баланс" val={money(me.user.balance, cur)} onClick={() => go("topup")} />
        <Item icon="receipt" title="История оплат" onClick={() => go("history")} />
      </div>

      <div class="card list rise">
        {sec.support && <Item icon="chat" title="Поддержка" onClick={() => openLink(s.support_url)} />}
        {sec.docs && <Item icon="doc" title="Документы" onClick={() => go("docs")} />}
        {me.admin && <Item icon="grid" title="Админка" onClick={() => (location.search = "?open=admin")} />}
      </div>

      <Sheet open={sheet === "connect"} onClose={close}><Connect me={me} qr={payload === "qr"} /></Sheet>
      <Sheet open={sheet === "plans"} onClose={close}><Plans me={me} reload={reload} done={() => go("success", "plan")} /></Sheet>
      <Sheet open={sheet === "topup"} onClose={close}><Topup me={me} reload={reload} done={() => go("success", "topup")} /></Sheet>
      <Sheet open={sheet === "success"} onClose={close}><Success me={me} kind={payload} go={go} close={close} /></Sheet>
      <Sheet open={sheet === "devices"} onClose={close}><Devices /></Sheet>
      <Sheet open={sheet === "ref"} onClose={close}><Ref me={me} /></Sheet>
      <Sheet open={sheet === "promo"} onClose={close}><Promo reload={reload} done={close} /></Sheet>
      <Sheet open={sheet === "history"} onClose={close}><History cur={cur} /></Sheet>
      <Sheet open={sheet === "docs"} onClose={close}><Docs initial={payload} /></Sheet>
      <Sheet open={sheet === "status"} onClose={close}><Status items={s.status_page} /></Sheet>
      <Sheet open={sheet === "doctor"} onClose={close}><Doctor me={me} go={go} /></Sheet>
    </main>
  );
}

/* ---------- подключение ---------- */
const APP_COLORS = { nya: "var(--accent)", happ: "#6c5ce7", v2raytun: "#2e7cf6", hiddify: "#00a3ff", streisand: "#ff7a45" };
const STORE = { ios: "App Store", macos: "App Store", android: "Google Play", windows: "Скачать для Windows", linux: "Скачать для Linux" };

function AppLogo({ app, big }) {
  return <span class={`app-logo${big ? " big" : ""}`} style={{ background: APP_COLORS[app.id] || "var(--card-2)", color: app.nya ? "var(--on-accent)" : "#fff" }}>{app.name[0].toUpperCase()}</span>;
}

function Connect({ me, qr }) {
  const [pf, setPf] = useState(platform());
  const apps = me.apps.filter((a) => a.platforms[pf]);
  const [appId, setAppId] = useState(apps[0]?.id);
  const [showQr, setShowQr] = useState(!!qr);
  const app = apps.find((a) => a.id === appId) || apps[0];
  const link = me.sub.sub_url;
  useEffect(() => { setAppId(apps[0]?.id); }, [pf]);
  const conf = app?.platforms[pf] || {};
  const qrSvg = useMemo(() => {
    if (!link) return "";
    const q = qrcode(0, "M"); q.addData(link); q.make();
    return q.createSvgTag({ cellSize: 4, margin: 0, scalable: true });
  }, [link]);

  return (
    <>
      <h2>Подключение</h2>
      <p class="sub">Три шага, около минуты.</p>
      <Seg items={PLATFORMS} value={pf} onChange={setPf} />
      <div class="steps mt">
        <div class="step"><div>
          <b>Установи приложение</b>
          {app ? (
            <div class="app-hero">
              <AppLogo app={app} big />
              <span class="tx"><b>{app.name}</b><small>{app === apps[0] ? "Рекомендуем для этого устройства" : "Выбрано"}</small></span>
            </div>
          ) : <p class="muted">Подойдёт любое приложение с поддержкой VLESS — добавь ссылку из шага 2.</p>}
          {conf.store && <button class="btn primary big mt" onClick={() => openLink(conf.store)}>{STORE[pf] || "Скачать"}</button>}
          {apps.length > 1 && (
            <>
              <p class="fine">Другое приложение:</p>
              <div class="app-chips">{apps.filter((a) => a.id !== app?.id).map((a) => (
                <button key={a.id} class="app-chip" onClick={() => setAppId(a.id)}><AppLogo app={a} />{a.name}</button>
              ))}</div>
            </>
          )}
        </div></div>
        <div class="step"><div>
          <b>Добавь подписку</b>
          {conf.deeplink ? (
            <button class="btn primary big" onClick={() => openLink(conf.deeplink.replace("{url}", encodeURIComponent(link)))}>Добавить в {app.name}</button>
          ) : (
            <button class="btn primary big" onClick={() => copy(link, "Ссылка скопирована — вставь её в приложение")}>Скопировать ссылку</button>
          )}
          <div class="row2 mt">
            <button class="btn ghost small" onClick={() => copy(link)}><Icon name="copy" cls="" size={18} />Ссылка</button>
            <button class="btn ghost small" onClick={() => setShowQr(!showQr)}><Icon name="qr" cls="" size={18} />{showQr ? "Скрыть QR" : "QR-код"}</button>
          </div>
          {showQr && <><div class="qr" dangerouslySetInnerHTML={{ __html: qrSvg }} /><p class="fine" style="text-align:center">Отсканируй с другого устройства</p></>}
        </div></div>
        <div class="step"><div>
          <b>Включи VPN</b>
          <p class="muted">Открой {app?.name || "приложение"} и нажми большую кнопку подключения. Если что-то не так — «Не работает VPN» на главной.</p>
        </div></div>
      </div>
    </>
  );
}

/* ---------- тарифы и оплата ---------- */
const METHOD_INFO = {
  balance: { name: "С баланса", note: (me) => `На балансе ${money(me.user.balance, me.settings.currency)}`, logo: <span class="pay-logo ic-logo"><Icon name="wallet" size={18} cls="" /></span> },
  stars: { name: "Telegram Stars", note: () => "Звёзды Telegram, оплата в один тап", logo: <span class="pay-logo"><img src="/pay-stars.svg" alt="" /></span> },
  yookassa: { name: "Карта или СБП", note: () => "МИР, Visa, Mastercard, СБП", logo: <span class="pay-logo duo"><img src="/pay-mir.svg" alt="" /><img src="/pay-sbp.svg" alt="" /></span> },
  cryptobot: { name: "Криптовалюта", note: () => "USDT, TON и другие через Crypto Bot", logo: <span class="pay-logo crypto">₮</span> },
  demo: { name: "Тестовая оплата", note: () => "Без денег — чтобы посмотреть, как всё работает", logo: <span class="pay-logo ic-logo"><Icon name="check" size={18} cls="" /></span> },
};

function Methods({ me, value, onChange, allowBalance, price }) {
  const list = [...(allowBalance ? [{ id: "balance" }] : []), ...me.methods];
  if (!list.length) return <p class="muted">Оплата пока не настроена. Напиши в поддержку.</p>;
  return (
    <div class="methods">
      {list.map((m) => {
        const info = METHOD_INFO[m.id] || { name: m.title, note: () => "", logo: <span class="pay-logo" /> };
        const off = m.id === "balance" && me.user.balance < price;
        return (
          <button key={m.id} class={`method${value === m.id ? " on" : ""}${off ? " off" : ""}`} disabled={off} onClick={() => onChange(m.id)}>
            {info.logo}
            <span class="method-tx"><b>{info.name}</b><small>{off ? "Не хватает на балансе" : info.note(me)}</small></span>
            <span class="radio" />
          </button>
        );
      })}
    </div>
  );
}

export function Success({ me, kind, go, close }) {
  const sub = me.sub;
  return (
    <div class="success">
      <svg class="success-mark" viewBox="0 0 80 80" aria-hidden="true">
        <circle cx="40" cy="40" r="36" class="ring" /><circle cx="40" cy="40" r="36" class="draw" /><path d="M25 41l10 10 21-22" class="draw" />
      </svg>
      <h2>{kind === "topup" ? "Баланс пополнен" : "Оплачено"}</h2>
      <p class="sub">{kind === "topup" ? "Деньги уже на балансе — ими можно оплатить тариф." : "Подписка активна, можно подключаться."}</p>
      <div class="card list">
        {kind === "topup" ? <Item title="Баланс" val={money(me.user.balance, me.settings.currency)} />
          : <><Item title="Тариф" val={sub.plan || "Подписка"} /><Item title="Действует до" val={sub.expire_date} /></>}
      </div>
      {kind !== "topup" && <button class="btn primary big mt" onClick={() => go("connect")}>Подключить</button>}
      <button class="btn big mt" onClick={close}>Готово</button>
    </div>
  );
}

async function pay(res, reload, done) {
  if (res.paid) { haptic("ok"); await reload(); return done(); }
  if (res.demo) {
    await api(`/api/app/pay/${res.payment_id}/demo`, { method: "POST" });
    haptic("ok"); await reload(); return done();
  }
  if (res.invoice) {
    tg?.openInvoice ? tg.openInvoice(res.invoice, async (status) => {
      if (status === "paid") { haptic("ok"); setTimeout(async () => { await reload(); done(); }, 1200); }
    }) : openLink(res.invoice);
    return;
  }
  if (res.url) {
    openLink(res.url);
    say("Оплати на открывшейся странице — подписка включится сама");
    const pid = res.payment_id;
    for (let i = 0; i < 60; i++) {
      await new Promise((r) => setTimeout(r, 5000));
      try {
        const st = await api(`/api/app/pay/${pid}`);
        if (st.status === "paid") { haptic("ok"); await reload(); return done(); }
        if (st.status === "failed") return;
      } catch { return; }
    }
  }
}

function Plans({ me, reload, done }) {
  const plans = me.plans;
  const [pid, setPid] = useState(plans[1]?.id || plans[0]?.id);
  const [method, setMethod] = useState(me.methods[0]?.id || "balance");
  const [code, setCode] = useState("");
  const [percent, setPercent] = useState(0);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const plan = plans.find((p) => p.id === pid);
  const cur = me.settings.currency;
  const price = plan ? (percent ? Math.max(1, Math.round((plan.price * (100 - percent)) / 100)) : plan.price) : 0;
  const perMonth = (p) => Math.round(p.price / Math.max(1, p.days / 30));
  const base = [...plans].sort((a, b) => a.days - b.days)[0];

  const checkCode = async () => {
    setErr("");
    try {
      const r = await api("/api/app/promo", { method: "POST", body: { code } });
      if (r.percent) { setPercent(r.percent); say(`Скидка ${r.percent}%`); } else { say(r.text); await reload(); }
    } catch (e) { setErr(e.message); }
  };

  const buy = async () => {
    setBusy(true); setErr("");
    try {
      const res = await api("/api/app/checkout", { method: "POST", body: { kind: "plan", plan_id: pid, method, promo: percent ? code : "" } });
      await pay(res, reload, done);
    } catch (e) { setErr(e.message); haptic("err"); }
    setBusy(false);
  };

  return (
    <>
      <h2>{me.sub.status === "active" ? "Продление" : "Тарифы"}</h2>
      <p class="sub">{me.sub.status === "active" ? `Дни добавятся к текущей подписке (до ${me.sub.expire_date}).` : "Все тарифы — полный доступ ко всем серверам."}</p>
      <div class="plans">
        {plans.map((p) => {
          const save = base && p.days > base.days ? Math.round((base.price / base.days) * p.days - p.price) : 0;
          return (
            <button key={p.id} class={`plan${p.id === pid ? " on" : ""}`} onClick={() => { haptic(); setPid(p.id); }}>
              <b>{p.name}{p.badge && <span class="badge">{p.badge}</span>}</b>
              <small>{p.days > 31 ? `${money(perMonth(p), cur)} в месяц` : `${p.traffic_gb ? `${p.traffic_gb} ГБ` : "Безлимит"}`} · до {p.devices} {plural(p.devices, "устройства", "устройств", "устройств")}</small>
              <span class="price">{p.id === pid && percent ? <><s>{money(p.price, cur)}</s>{money(price, cur)}</> : money(p.price, cur)}
                {save > 0 && <em>выгода {money(save, cur)}</em>}</span>
            </button>
          );
        })}
      </div>
      {me.settings.theme.sections?.promo && (
        <div class="row2 mt" style="grid-template-columns:1fr auto">
          <input class="input" placeholder="Промокод" value={code} onInput={(e) => setCode(e.currentTarget.value.toUpperCase())} />
          <button class="btn ghost small" style="height:48px" disabled={!code} onClick={checkCode}>Применить</button>
        </div>
      )}
      <h3>Способ оплаты</h3>
      <Methods me={me} value={method} onChange={setMethod} allowBalance price={price} />
      {err && <p class="err">{err}</p>}
      <div class="sheet-foot">
        <button class="btn primary big" disabled={busy || !plan || !method} onClick={buy}>
          {busy ? "Создаю счёт…" : `Оплатить ${money(price, cur)}`}
        </button>
        <p class="fine" style="text-align:center">{plan ? `${plan.name} · дни добавятся сразу после оплаты` : ""}</p>
      </div>
    </>
  );
}

function Topup({ me, reload, done }) {
  const [amount, setAmount] = useState(300);
  const [method, setMethod] = useState(me.methods[0]?.id);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const cur = me.settings.currency;
  return (
    <>
      <h2>Баланс</h2>
      <p class="sub">Сейчас {money(me.user.balance, cur)}. С баланса можно оплачивать тарифы.</p>
      <div class="seg">{[200, 300, 500, 1000, 2000].map((v) => (
        <button key={v} class={amount === v ? "on" : ""} onClick={() => setAmount(v)}>{money(v, cur)}</button>))}</div>
      <label class="field mt"><span>Своя сумма</span>
        <input class="input" inputMode="numeric" value={amount} onInput={(e) => setAmount(parseInt(e.currentTarget.value.replace(/\D/g, "")) || 0)} /></label>
      <h3>Способ оплаты</h3>
      <Methods me={me} value={method} onChange={setMethod} price={amount} />
      {err && <p class="err">{err}</p>}
      <button class="btn primary mt" style="width:100%" disabled={busy || amount < 50 || !method} onClick={async () => {
        setBusy(true); setErr("");
        try { await pay(await api("/api/app/checkout", { method: "POST", body: { kind: "topup", amount, method } }), reload, done); }
        catch (e) { setErr(e.message); }
        setBusy(false);
      }}>Пополнить на {money(amount, cur)}</button>
    </>
  );
}

/* ---------- устройства, рефералы, промо, история ---------- */
function Devices() {
  const [data, setData] = useState(null);
  const load = () => api("/api/app/devices").then(setData).catch((e) => setData({ error: e.message }));
  useEffect(() => { load(); }, []);
  if (!data) return <div class="empty"><div class="spin" style="margin:auto" /></div>;
  return (
    <>
      <h2>Устройства</h2>
      <p class="sub">{data.supported ? `Подключено ${data.items.length} из ${data.limit || "∞"}. Удали старое, чтобы освободить место.` : `Лимит: до ${data.limit || "∞"} устройств.`}</p>
      {data.error && <p class="err">{data.error}</p>}
      {data.supported && (data.items.length ? (
        <div class="group">{data.items.map((d) => (
          <div class="item" key={d.hwid}>
            <Icon name="phone" />
            <span class="tx"><b>{d.name}</b><small>{d.os ? `Версия ${d.os} · ` : ""}добавлено {fdate(d.added)}</small></span>
            <button class="btn small danger" aria-label="Удалить устройство" onClick={async () => {
              try { await api(`/api/app/devices/${encodeURIComponent(d.hwid)}`, { method: "DELETE" }); say("Устройство удалено"); load(); }
              catch (e) { say(e.message); }
            }}><Icon name="trash" cls="" size={18} /></button>
          </div>))}
        </div>
      ) : <div class="empty">Пока ни одного устройства. Они появятся после первого подключения.</div>)}
    </>
  );
}

function Ref({ me }) {
  const [st, setSt] = useState(null);
  useEffect(() => { api("/api/app/ref").then(setSt).catch(() => {}); }, []);
  const s = me.settings, link = me.user.ref_link;
  return (
    <>
      <h2>Пригласить друга</h2>
      <p class="sub">Друг получит +{s.ref_welcome_days} дн. к пробному периоду, а ты — {s.ref_percent}% с каждой его оплаты на баланс.</p>
      <div class="code">{link}</div>
      <div class="row2 mt">
        <button class="btn ghost small" onClick={() => copy(link)}>Скопировать</button>
        <button class="btn primary small" onClick={() => openLink(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(s.brand)}`)}>Поделиться</button>
      </div>
      {st && <div class="group mt">
        <Item title="Пришли по ссылке" val={st.invited} />
        <Item title="Из них оплатили" val={st.paid} />
      </div>}
    </>
  );
}

function Promo({ reload, done }) {
  const [code, setCode] = useState("");
  const [err, setErr] = useState("");
  return (
    <>
      <h2>Промокод</h2>
      <p class="sub">Дни и деньги на баланс зачисляются сразу, скидка — при оплате тарифа.</p>
      <input class="input" placeholder="Например, START" value={code} onInput={(e) => setCode(e.currentTarget.value.toUpperCase())} />
      {err && <p class="err">{err}</p>}
      <button class="btn primary mt" style="width:100%" disabled={!code} onClick={async () => {
        setErr("");
        try { const r = await api("/api/app/promo", { method: "POST", body: { code } }); say(r.text); haptic("ok"); await reload(); done(); }
        catch (e) { setErr(e.message); haptic("err"); }
      }}>Активировать</button>
    </>
  );
}

const METHOD_NAMES = { stars: "Telegram Stars", cryptobot: "Криптовалюта", yookassa: "Карта / СБП", demo: "Тестовая оплата", balance: "С баланса" };
function History({ cur }) {
  const [items, setItems] = useState(null);
  useEffect(() => { api("/api/app/history").then(setItems).catch(() => setItems([])); }, []);
  return (
    <>
      <h2>История оплат</h2>
      {!items ? <div class="empty"><div class="spin" style="margin:auto" /></div> : items.length ? (
        <div class="group mt">{items.map((p) => (
          <Item key={p.id} title={p.kind === "plan" ? p.plan || "Тариф" : "Пополнение баланса"} sub={`${fdt(p.paid_at)} · ${METHOD_NAMES[p.method] || p.method}`} val={money(p.amount, cur)} />
        ))}</div>
      ) : <div class="empty">Оплат пока не было.</div>}
    </>
  );
}

function Docs({ initial }) {
  const [name, setName] = useState(initial || "terms");
  const [doc, setDoc] = useState("");
  useEffect(() => {
    setDoc("");
    api(`/api/app/docs/${name}`).then((d) => setDoc(cleanHtml(d.html))).catch(() => setDoc("<p>Документ не найден</p>"));
  }, [name]);
  return (
    <>
      <Seg items={[["terms", "Соглашение"], ["privacy", "Конфиденциальность"]]} value={name} onChange={setName} />
      <div class="doc mt" dangerouslySetInnerHTML={{ __html: doc }} />
    </>
  );
}

function Status({ items }) {
  const label = { ok: "Работает", slow: "Медленно", down: "Не работает" };
  return (
    <>
      <h2>Статус серверов</h2>
      <div class="group mt">{items.map((n, i) => (
        <div class="item" key={i}>
          <span style="font-size:22px">{n.flag || "🌐"}</span>
          <span class="tx"><b>{n.name}</b></span>
          <span class="val"><span class={`dot ${n.state === "ok" ? "ok" : n.state === "down" ? "bad" : ""}`} style="display:inline-block;margin-right:6px" />{label[n.state] || "—"}</span>
        </div>))}
      </div>
    </>
  );
}

function Doctor({ me, go }) {
  const sub = me.sub;
  const checks = [
    { ok: sub.status === "active", title: "Подписка активна", fix: "Продли подписку — VPN включится сам.", act: () => go("plans"), btn: "Продлить" },
    { ok: !sub.limit || sub.used < sub.limit, title: "Трафик не закончился", fix: "Лимит трафика исчерпан — продление сбросит его.", act: () => go("plans"), btn: "Продлить" },
    { ok: true, title: "Ссылка подписки на месте", fix: "", act: null },
  ];
  return (
    <>
      <h2>Не работает VPN</h2>
      <p class="sub">Проверили то, что видно с нашей стороны.</p>
      <div class="group">{checks.map((c, i) => (
        <div class="item" key={i}>
          <Icon name={c.ok ? "check" : "x"} />
          <span class="tx"><b>{c.title}</b>{!c.ok && <small>{c.fix}</small>}</span>
          {!c.ok && c.act && <button class="btn small primary" onClick={c.act}>{c.btn}</button>}
        </div>))}
      </div>
      <h3>Если всё зелёное</h3>
      <div class="steps">
        <div class="step"><div><b>Обнови подписку в приложении</b><p class="muted">Потяни список серверов вниз или нажми «Обновить».</p></div></div>
        <div class="step"><div><b>Выбери другой сервер</b><p class="muted">Иногда оператор режет отдельную страну — соседний сервер помогает сразу.</p></div></div>
        <div class="step"><div><b>Добавь подписку заново</b><p class="muted">Удали её в приложении и добавь снова через «Подключить».</p></div></div>
      </div>
      <div class="row2 mt">
        <button class="btn ghost small" onClick={() => go("connect")}>Подключить заново</button>
        <button class="btn primary small" onClick={() => openLink(me.settings.support_url)}>В поддержку</button>
      </div>
    </>
  );
}
