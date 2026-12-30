import { useEffect, useMemo, useState } from "preact/hooks";
import qrcode from "qrcode-generator";
import { api, cleanHtml, copy, fdate, fdt, gb, haptic, money, openLink, platform, plural, say, tg } from "./api.js";
import { Icon, Item, Meter, Seg, Sheet } from "./ui.jsx";

const PLATFORMS = [["ios", "iPhone"], ["android", "Android"], ["windows", "Windows"], ["macos", "Mac"], ["linux", "Linux"]];

const TABS = [["home", "Главная", "bolt"], ["plans", "Тарифы", "cart"], ["friends", "Друзья", "users"], ["profile", "Профиль", "wallet"]];
const TAB_OPEN = { plans: "plans", ref: "friends", friends: "friends", profile: "profile" };

export function Client({ me, reload, open: initial }) {
  const [tab, setTab] = useState(TAB_OPEN[initial] || "home");
  const [sheet, setSheet] = useState(initial && !TAB_OPEN[initial] && initial !== "home" ? initial : "");
  const [payload, setPayload] = useState(null);
  const s = me.settings, cur = s.currency;
  const go = (name, data = null) => {
    haptic();
    if (TAB_OPEN[name]) { setTab(TAB_OPEN[name]); setSheet(""); scrollTo(0, 0); return; }
    setPayload(data); setSheet(name);
  };
  const close = () => setSheet("");
  const paid = (kind) => { setTab("home"); go("success", kind); };

  return (
    <div class="app-shell">
      <main class="page" key={tab}>
        {tab === "home" && <Home me={me} reload={reload} go={go} setSheet={setSheet} />}
        {tab === "plans" && <div class="rise"><Plans me={me} reload={reload} done={() => paid("plan")} page /></div>}
        {tab === "friends" && <Friends me={me} />}
        {tab === "profile" && <Profile me={me} go={go} />}
      </main>
      <nav class="tabbar"><div class="tabbar-in">
        {TABS.filter(([k]) => k !== "friends" || (s.ref_enabled && s.theme.sections?.referral)).map(([k, t, ic]) => (
          <button key={k} class={tab === k ? "on" : ""} onClick={() => { haptic(); setTab(k); setSheet(""); scrollTo(0, 0); }}><Icon name={ic} />{t}</button>
        ))}
      </div></nav>

      <Sheet open={sheet === "connect"} onClose={close}><Connect me={me} qr={payload === "qr"} /></Sheet>
      <Sheet open={sheet === "topup"} onClose={close}><Topup me={me} reload={reload} done={() => go("success", "topup")} /></Sheet>
      <Sheet open={sheet === "success"} onClose={close}><Success me={me} kind={payload} go={go} close={close} /></Sheet>
      <Sheet open={sheet === "devices"} onClose={close}><Devices /></Sheet>
      <Sheet open={sheet === "promo"} onClose={close}><Promo reload={reload} done={close} /></Sheet>
      <Sheet open={sheet === "history"} onClose={close}><History cur={cur} /></Sheet>
      <Sheet open={sheet === "docs"} onClose={close}><Docs initial={payload} /></Sheet>
      <Sheet open={sheet === "status"} onClose={close}><Status items={s.status_page} /></Sheet>
      <Sheet open={sheet === "doctor"} onClose={close}><Doctor me={me} go={go} /></Sheet>
      {me.store && <Sheet open={sheet === "license"} onClose={close}><LicenseStore me={me} reload={reload} /></Sheet>}
    </div>
  );
}

function Greeting({ me, go }) {
  const s = me.settings;
  const tgUser = tg?.initDataUnsafe?.user || {};
  const h = new Date().getHours();
  const hello = h < 6 ? "Доброй ночи" : h < 12 ? "Доброе утро" : h < 18 ? "Добрый день" : "Добрый вечер";
  return (
    <header class="hello">
      {tgUser.photo_url ? <img class="ava" src={tgUser.photo_url} alt="" /> : <span class="ava">{(me.user.name || "Д")[0]}</span>}
      <span class="tx"><small>{hello}</small><b>{me.user.name || "друг"}</b></span>
      <span class="brandmark">{s.theme.logo ? <img src={s.theme.logo} alt="" /> : <span class="mark" aria-hidden="true">{(s.brand || "V")[0]}</span>}{s.brand}</span>
    </header>
  );
}

function Home({ me, reload, go, setSheet }) {
  const s = me.settings, sub = me.sub;
  const sec = s.theme.sections || {};
  const active = sub.status === "active";
  const left = sub.days_left || 0;
  const period = sub.is_trial ? s.trial_days || 3 : (me.plans.find((p) => p.name === sub.plan)?.days || 30);
  const frac = active ? Math.max(0.03, Math.min(1, left / Math.max(period, left))) : 0;
  const pill = active ? (left <= 3 ? ["warn", "Скоро закончится"] : ["ok", "Активна"]) : sub.status === "expired" ? ["bad", "Закончилась"] : null;
  const trial = async () => {
    try { await api("/api/app/trial", { method: "POST" }); haptic("ok"); say(`Пробный период на ${s.trial_days} дн. включён`); await reload(); setSheet("connect"); }
    catch (e) { say(e.message); haptic("err"); }
  };

  return (
    <>
      <Greeting me={me} go={go} />

      {sub.status !== "none" ? (
        <section class={`card hero rise${active ? " live" : ""}`}>
          <div class="sub-top">
            <span class="sub-name">{sub.plan || "Подписка"}</span>
            {pill && <span class={`pill ${pill[0]}${active ? " furry" : ""}`}>{pill[1]}</span>}
          </div>
          <div class="sub-days"><b>{active ? left : 0}</b><span>{plural(active ? left : 0, "день", "дня", "дней")}</span></div>
          <div class="period" aria-hidden="true"><i style={{ width: `${frac * 100}%` }} /></div>
          <p class="sub-date">{active ? `Действует до ${sub.expire_date}` : `Отключена ${sub.expire_date}. Продли — и всё снова заработает.`}</p>
          {active && sub.limit > 0 && <p class="fine">Трафик: {gb(sub.used)} из {gb(sub.limit)}</p>}
          <div class="sub-actions">
            {active ? <button class="btn primary big furry" onClick={() => go("connect")}><Icon name="bolt" size={20} cls="" />Подключить</button>
              : <button class="btn primary big" onClick={() => go("plans")}>Продлить подписку</button>}
          </div>
          {active && (
            <div class="tools four">
              <button class="tool" onClick={() => go("plans")}><Icon name="star" />Продлить</button>
              {sec.devices && <button class="tool" onClick={() => go("devices")}><Icon name="phone" />Устройства</button>}
              <button class="tool" onClick={() => go("connect", "qr")}><Icon name="qr" />QR-код</button>
              <button class="tool" onClick={() => copy(sub.sub_url, "Ссылка скопирована")}><Icon name="copy" />Ссылка</button>
            </div>
          )}
        </section>
      ) : me.user.trial_available ? (
        <section class="card hero trial rise">
          <div class="sub-top"><span class="sub-name">Пробный период</span><span class="pill ok">Бесплатно</span></div>
          <h2 class="trial-title">{s.trial_days} {plural(s.trial_days, "день", "дня", "дней")} без оплаты</h2>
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
        <section class="card hero rise">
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
        <button class="ticket rise" onClick={() => go(s.home_banner.action || "plans")}>
          <span class="ticket-stub furry" aria-hidden="true" />
          <span class="tx"><b>{s.home_banner.title}</b>{s.home_banner.text && <small>{s.home_banner.text}</small>}</span>
          <span class="ticket-go">{s.home_banner.button || "Смотреть"}</span>
        </button>
      )}


      <div class="card list rise">
        {active && <Item icon="wrench" title="Не работает VPN" sub="Проверим по шагам" onClick={() => go("doctor")} />}
        {sec.support && <Item icon="chat" title="Поддержка" sub="Отвечаем в Telegram" onClick={() => openLink(s.support_url)} />}
      </div>
      {me.admin && <button class="btn link" onClick={() => (location.search = "?open=admin")}>Открыть админку</button>}
    </>
  );
}

function Friends({ me }) {
  const [st, setSt] = useState(null);
  useEffect(() => { api("/api/app/ref").then(setSt).catch(() => setSt({ invited: 0, paid: 0, earned: 0 })); }, []);
  const s = me.settings, link = me.user.ref_link;
  return (
    <div class="rise">
      <h1 class="page-title">Друзья</h1>
      <section class="card friends-hero">
        <b>{s.ref_percent}%</b>
        <p>с каждой оплаты друга — тебе на баланс. Другу — +{s.ref_welcome_days} {plural(s.ref_welcome_days, "день", "дня", "дней")} к пробному периоду.</p>
      </section>
      <div class="stats3">
        <div class="card"><b>{st?.invited ?? "—"}</b><span>пришли</span></div>
        <div class="card"><b>{st?.paid ?? "—"}</b><span>оплатили</span></div>
        <div class="card"><b>{st ? money(st.earned, s.currency) : "—"}</b><span>заработано</span></div>
      </div>
      <section class="card">
        <span class="sub-name">Твоя ссылка</span>
        <div class="code mt" style="margin-top:8px">{link}</div>
        <div class="row2 mt">
          <button class="btn" onClick={() => copy(link)}><Icon name="copy" size={18} cls="" />Скопировать</button>
          <button class="btn primary" onClick={() => openLink(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(s.brand + " — VPN, который просто работает")}`)}><Icon name="send" size={18} cls="" />Поделиться</button>
        </div>
      </section>
      <div class="steps">
        <div class="step"><div><b>Отправь ссылку другу</b><p class="muted">В личку, в чат или в сторис.</p></div></div>
        <div class="step"><div><b>Друг подключается</b><p class="muted">И получает бонусные дни к пробному периоду.</p></div></div>
        <div class="step"><div><b>Ты получаешь {s.ref_percent}%</b><p class="muted">С каждой его оплаты — сразу на баланс, без ограничений по сроку.</p></div></div>
      </div>
    </div>
  );
}

function Profile({ me, go }) {
  const s = me.settings, sec = s.theme.sections || {};
  const sub = me.sub, active = sub.status === "active";
  const tgUser = tg?.initDataUnsafe?.user || {};
  return (
    <div class="rise profile">
      <header class="prof-head">
        {tgUser.photo_url ? <img class="ava big" src={tgUser.photo_url} alt="" /> : <span class="ava big">{(me.user.name || "Д")[0]}</span>}
        <div class="tx"><b>{me.user.name || "Профиль"}</b><small>{me.user.username ? `@${me.user.username}` : `ID ${me.user.id}`}</small></div>
      </header>

      {/* Кошелёк: баланс и подписка в одной крупной карте */}
      <section class="wallet">
        <div class="wallet-row">
          <div class="wallet-cell">
            <span class="wallet-l">Баланс</span>
            <b class="wallet-v">{money(me.user.balance, s.currency)}</b>
            <button class="btn small ghost" onClick={() => go("topup")}>Пополнить</button>
          </div>
          <div class="wallet-div" aria-hidden="true" />
          <div class="wallet-cell">
            <span class="wallet-l">{active ? "Подписка" : "Нет подписки"}</span>
            <b class="wallet-v">{active ? sub.days_left : "—"}<i>{active ? " " + plural(sub.days_left, "день", "дня", "дней") : ""}</i></b>
            <button class="btn small primary furry" onClick={() => go(active ? "connect" : "plans")}>{active ? "Подключить" : "Тариф"}</button>
          </div>
        </div>
      </section>

      {/* Плитки действий в две колонки */}
      <div class="tiles">
        {active && sec.devices && <button class="tile" onClick={() => go("devices")}><Icon name="phone" /><b>Устройства</b><small>до {sub.devices || "∞"}</small></button>}
        {sec.promo && <button class="tile" onClick={() => go("promo")}><Icon name="ticket" /><b>Промокод</b><small>ввести код</small></button>}
        <button class="tile" onClick={() => go("history")}><Icon name="receipt" /><b>История</b><small>оплаты</small></button>
        {s.ref_enabled && sec.referral && <button class="tile" onClick={() => go("friends")}><Icon name="users" /><b>Друзья</b><small>{s.ref_percent}% на баланс</small></button>}
        {sec.status && s.status_page?.length > 0 && <button class="tile" onClick={() => go("status")}><Icon name="server" /><b>Серверы</b><small>статус</small></button>}
        {sec.docs && <button class="tile" onClick={() => go("docs")}><Icon name="doc" /><b>Документы</b><small>соглашение</small></button>}
      </div>

      {/* Поддержка — широкой строкой */}
      {sec.support && <button class="card support-row" onClick={() => openLink(s.support_url)}>
        <span class="banner-ic"><Icon name="chat" size={20} cls="" /></span>
        <span class="tx"><b>Поддержка</b><small>Ответим в Telegram</small></span>
        <Icon name="chev" size={18} cls="chev" />
      </button>}
      {me.admin && <button class="btn link mt" onClick={() => (location.search = "?open=admin")}>Открыть админку</button>}
      <p class="fine center-text">{s.brand} · ID {me.user.id}</p>
    </div>
  );
}

const LIC_FEATURES = ["Бот с конструктором экранов, кнопок и гифок", "Кабинет в стиле Telegram: тарифы, подключение, рефералы", "Remnawave, 3x-ui, Marzban", "Stars, карты, СБП, крипта", "Установка одной командой, обновления из бота"];

function LicenseStore({ me, reload }) {
  const plans = me.store.plans;
  const [pid, setPid] = useState("year");
  const methods = me.store.methods;
  const [method, setMethod] = useState(methods[0]?.id);
  const [busy, setBusy] = useState(false);
  const plan = plans.find((p) => p.id === pid);
  const install = "curl -fsSL https://raw.githubusercontent.com/Pykucyka/faqvpn/main/install.sh | sudo bash";
  return (
    <>
      <h2>FAQ VPN для своего сервиса</h2>
      <p class="sub">Этот бот и кабинет — на твоём сервере, под твоим брендом. Бесплатно до {me.store.free_limit} активных клиентов.</p>
      {me.store.mine.length > 0 && (
        <>
          <h3>Мои лицензии</h3>
          {me.store.mine.map((l) => (
            <div class="card lic-key" key={l.key}>
              <div class="sub-top"><b>{plans.find((p) => p.id === l.plan)?.title || l.plan}</b>
                <span class={`pill ${l.status === "active" ? "ok" : "bad"}`}>{l.status !== "active" ? "отозвана" : l.expires_at ? `до ${fdate(l.expires_at)}` : "навсегда"}</span></div>
              <button class="code mt" style="width:100%;text-align:left;margin-top:10px" onClick={() => copy(l.key, "Ключ скопирован")}>{l.key}</button>
              <p class="fine">{l.bot_username ? `Привязан к @${l.bot_username}` : "Привяжется к боту при первой проверке"}</p>
            </div>
          ))}
          <button class="btn mt" style="width:100%" onClick={() => copy(install, "Команда установки скопирована")}><Icon name="copy" size={18} cls="" />Команда установки</button>
        </>
      )}
      <h3>{me.store.mine.length ? "Продлить или перейти на другой тариф" : "Тарифы"}</h3>
      <div class="plans">
        {plans.map((p) => (
          <button key={p.id} class={`plan${p.id === pid ? " on" : ""}`} onClick={() => { haptic(); setPid(p.id); }}>
            <b>{p.title}{p.id === "year" && <span class="badge">Выгодно</span>}{p.old_price > 0 && <span class="badge">Старт</span>}</b>
            <small>{p.note}</small>
            <span class="price">{p.old_price > 0 && <s>{money(p.old_price)}</s>}{money(p.price)}</span>
          </button>
        ))}
      </div>
      <h3>Что внутри</h3>
      <div class="card list">{LIC_FEATURES.map((f) => <Item key={f} icon="check" title={f} />)}</div>
      <h3>Оплата</h3>
      <Methods me={{ ...me, methods }} value={method} onChange={setMethod} price={plan?.price || 0} />
      <div class="sheet-foot">
        <button class="btn primary big" disabled={busy || !method} onClick={async () => {
          setBusy(true);
          try { await pay(await api("/api/app/checkout", { method: "POST", body: { kind: "license", license_plan: pid, method } }), reload, () => say("Ключ отправлен тебе в чат с ботом")); }
          catch (e) { say(e.message); haptic("err"); }
          setBusy(false);
        }}>{busy ? "Создаю счёт…" : `Купить за ${money(plan?.price || 0)}`}</button>
        <p class="fine" style="text-align:center">Ключ придёт в чат сразу после оплаты</p>
      </div>
    </>
  );
}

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
            <><button class="btn primary big" onClick={() => openLink(conf.deeplink.replace("{url}", encodeURIComponent(link)))}>Добавить в {app.name}</button>
              <p class="fine">{app.name} откроется сам и добавит подписку. Не открылся — скопируй ссылку вручную:</p></>
          ) : (
            <><button class="btn primary big" onClick={() => copy(link, "Ссылка скопирована — вставь её в приложение")}>Скопировать ссылку</button>
              <p class="fine">Открой приложение, нажми «+» или «Добавить из буфера» и вставь ссылку.</p></>
          )}
          <div class="row2 mt">
            <button class="btn ghost small" onClick={() => copy(link)}><Icon name="copy" cls="" size={18} />Ссылка</button>
            <button class="btn ghost small" onClick={() => setShowQr(!showQr)}><Icon name="qr" cls="" size={18} />{showQr ? "Скрыть QR" : "QR-код"}</button>
          </div>
          {showQr && <><div class="qr" dangerouslySetInnerHTML={{ __html: qrSvg }} /><p class="fine" style="text-align:center">Отсканируй камерой с другого устройства</p></>}
        </div></div>
        <div class="step"><div>
          <b>Включи VPN</b>
          <p class="muted">Открой {app?.name || "приложение"} и нажми большую кнопку подключения. Готово — интернет без ограничений 🎉</p>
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

function Plans({ me, reload, done, page }) {
  const plans = me.plans;
  const [pid, setPid] = useState(plans[1]?.id || plans[0]?.id);
  const [method, setMethod] = useState(me.methods[0]?.id || "balance");
  const [code, setCode] = useState("");
  const [codePercent, setCodePercent] = useState(0);
  const offerPercent = me.offer?.percent || 0;
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const plan = plans.find((p) => p.id === pid);
  const cur = me.settings.currency;
  const percent = Math.max(codePercent, offerPercent);   // купон воронки действует без ввода кода
  const disc = (v) => (percent ? Math.max(1, Math.round((v * (100 - percent)) / 100)) : v);
  const price = plan ? disc(plan.price) : 0;
  const perMonth = (p) => Math.round(p.price / Math.max(1, p.days / 30));
  const base = [...plans].sort((a, b) => a.days - b.days)[0];

  const checkCode = async () => {
    setErr("");
    try {
      const r = await api("/api/app/promo", { method: "POST", body: { code } });
      if (r.percent) { setCodePercent(r.percent); say(`Скидка ${r.percent}%`); } else { say(r.text); await reload(); }
    } catch (e) { setErr(e.message); }
  };

  const buy = async () => {
    setBusy(true); setErr("");
    try {
      const res = await api("/api/app/checkout", { method: "POST", body: { kind: "plan", plan_id: pid, method, promo: codePercent ? code : "" } });
      await pay(res, reload, done);
    } catch (e) { setErr(e.message); haptic("err"); }
    setBusy(false);
  };

  return (
    <>
      {page ? <h1 class="page-title">Тарифы</h1> : <h2>{me.sub.status === "active" ? "Продление" : "Тарифы"}</h2>}
      {me.offer && <div class="offer-badge"><b>−{me.offer.percent}%</b><span>Скидка закреплена за тобой · применится при оплате</span></div>}
      <p class="sub">{me.sub.status === "active" ? `Дни добавятся к текущей подписке (до ${me.sub.expire_date}).` : "Все тарифы — полный доступ ко всем серверам."}</p>
      <div class="plans">
        {plans.map((p) => {
          const save = base && p.days > base.days ? Math.round((base.price / base.days) * p.days - p.price) : 0;
          const best = p.days === Math.max(...plans.map((x) => x.days));
          return (
            <button key={p.id} class={`plan${p.id === pid ? " on" : ""}${best ? " best" : ""}`} onClick={() => { haptic(); setPid(p.id); }}>
              <b>{p.name}{p.badge && <span class="badge">{p.badge}</span>}</b>
              <small>{p.days > 31 ? `${money(perMonth(p), cur)} в месяц` : `${p.traffic_gb ? `${p.traffic_gb} ГБ` : "Безлимит"}`} · до {p.devices} {plural(p.devices, "устройства", "устройств", "устройств")}</small>
              <span class="price">{percent ? <><s>{money(p.price, cur)}</s>{money(disc(p.price), cur)}</> : money(p.price, cur)}
                {percent ? <em>−{percent}%</em> : save > 0 ? <em>выгода {money(save, cur)}</em> : null}</span>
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
      <div class={page ? "sheet-foot in-page" : "sheet-foot"}>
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
