import { useEffect, useMemo, useState } from "preact/hooks";
import qrcode from "qrcode-generator";
import { api, cleanHtml, copy, fdate, fdt, gb, haptic, money, openLink, platform, plural, say, tg } from "./api.js";
import { Icon, Item, Meter, Orbit, Seg, Sheet } from "./ui.jsx";

const PLATFORMS = [["ios", "iPhone"], ["android", "Android"], ["windows", "Windows"], ["macos", "Mac"], ["linux", "Linux"]];

export function Client({ me, reload, open: initial }) {
  const [sheet, setSheet] = useState(initial && initial !== "home" ? initial : "");
  const [payload, setPayload] = useState(null);
  const s = me.settings, sub = me.sub, cur = s.currency;
  const sec = s.theme.sections || {};
  const active = sub.status === "active";
  const go = (name, data = null) => { haptic(); setPayload(data); setSheet(name); };
  const close = () => setSheet("");

  const total = useMemo(() => {
    if (!active) return 30;
    return sub.is_trial ? s.trial_days || 3 : Math.max(30, sub.days_left);
  }, [sub]);

  return (
    <div class="page">
      <header class="top">
        <div class="brand">
          {s.theme.logo ? <img src={s.theme.logo} alt="" /> : <span class="mark" aria-hidden="true" />}
          {s.brand}
        </div>
        <button class="pill" onClick={() => go("topup")} aria-label="Баланс">{money(me.user.balance, cur)}</button>
      </header>

      <section class="hero enter">
        <Orbit days={active ? sub.days_left : 0} total={total} live={active}>
          {active ? (
            <>
              <span class="big">{sub.days_left}</span>
              <span class="big-l">{plural(sub.days_left, "день остался", "дня осталось", "дней осталось")}</span>
            </>
          ) : (
            <>
              <span class="big">{sub.status === "expired" ? "0" : "—"}</span>
              <span class="big-l">{sub.status === "expired" ? "подписка закончилась" : "подписки пока нет"}</span>
            </>
          )}
        </Orbit>
        <div class="status">
          <span class={`dot ${active ? "ok" : sub.status === "expired" ? "bad" : ""}`} />
          {active ? `${sub.plan || "Подписка"} до ${sub.expire_date}` : sub.status === "expired" ? `Отключено ${sub.expire_date}` : s.tagline}
        </div>
      </section>

      <div class="actions">
        {active && <button class="btn primary" onClick={() => go("connect")}><Icon name="bolt" cls="" size={20} />Подключить</button>}
        {!active && me.user.trial_available && (
          <button class="btn primary" onClick={async () => {
            try { await api("/api/app/trial", { method: "POST" }); haptic("ok"); say(`Пробный период на ${s.trial_days} дн. включён`); await reload(); setSheet("connect"); }
            catch (e) { say(e.message); haptic("err"); }
          }}>Попробовать {s.trial_days} {plural(s.trial_days, "день", "дня", "дней")} бесплатно</button>
        )}
        <button class={`btn ${active || me.user.trial_available ? "ghost" : "primary"}`} onClick={() => go("plans")}>
          {active ? "Продлить" : sub.status === "expired" ? "Продлить подписку" : "Выбрать тариф"}
        </button>
      </div>

      {active && (
        <div class="group enter">
          <div class="item">
            <Icon name="signal" />
            <span class="tx"><b>Трафик</b>{sub.limit ? <Meter used={sub.used} limit={sub.limit} /> : <small>Безлимит</small>}</span>
            <span class="val">{sub.limit ? `${gb(sub.used)} / ${gb(sub.limit)}` : gb(sub.used)}</span>
          </div>
          {sec.devices && <Item icon="phone" title="Устройства" val={`до ${sub.devices || "∞"}`} onClick={() => go("devices")} />}
        </div>
      )}

      <div class="group">
        {active && <Item icon="wrench" title="Не работает VPN" sub="Проверим по шагам" onClick={() => go("doctor")} />}
        {s.ref_enabled && sec.referral && <Item icon="users" title="Пригласить друга" sub={`${s.ref_percent}% с оплат друзей на баланс`} onClick={() => go("ref")} />}
        {sec.promo && <Item icon="ticket" title="Промокод" onClick={() => go("promo")} />}
        <Item icon="receipt" title="История оплат" onClick={() => go("history")} />
      </div>

      <div class="group">
        {sec.status && s.status_page?.length > 0 && <Item icon="server" title="Статус серверов" onClick={() => go("status")} />}
        {sec.support && <Item icon="chat" title="Поддержка" onClick={() => openLink(s.support_url)} />}
        {sec.docs && <Item icon="doc" title="Документы" onClick={() => go("docs")} />}
        {me.admin && <Item icon="grid" title="Админка" onClick={() => (location.search = "?open=admin")} />}
      </div>

      <Sheet open={sheet === "connect"} onClose={close}><Connect me={me} /></Sheet>
      <Sheet open={sheet === "plans"} onClose={close}><Plans me={me} reload={reload} done={close} /></Sheet>
      <Sheet open={sheet === "topup"} onClose={close}><Topup me={me} reload={reload} done={close} /></Sheet>
      <Sheet open={sheet === "devices"} onClose={close}><Devices /></Sheet>
      <Sheet open={sheet === "ref"} onClose={close}><Ref me={me} /></Sheet>
      <Sheet open={sheet === "promo"} onClose={close}><Promo reload={reload} done={close} /></Sheet>
      <Sheet open={sheet === "history"} onClose={close}><History cur={cur} /></Sheet>
      <Sheet open={sheet === "docs"} onClose={close}><Docs initial={payload} /></Sheet>
      <Sheet open={sheet === "status"} onClose={close}><Status items={s.status_page} /></Sheet>
      <Sheet open={sheet === "doctor"} onClose={close}><Doctor me={me} go={go} /></Sheet>
    </div>
  );
}

/* ---------- подключение ---------- */
function Connect({ me }) {
  const [pf, setPf] = useState(platform());
  const apps = me.apps.filter((a) => a.platforms[pf]);
  const [appId, setAppId] = useState(apps[0]?.id);
  const [showQr, setShowQr] = useState(false);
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
          <div class="apps">
            {apps.map((a) => (
              <button key={a.id} class={`app${a.id === app?.id ? " on" : ""}${a.nya ? " nya" : ""}`} onClick={() => setAppId(a.id)}>
                <span class="logo">{a.name[0].toUpperCase()}</span>
                <span class="tx"><b>{a.name}</b>{a.nya && <small>Рекомендуем: подключение в одно касание</small>}</span>
                <span class="radio" />
              </button>
            ))}
            {!apps.length && <p class="muted">Для этой системы подойдёт любое приложение с поддержкой VLESS — добавь ссылку из шага 2.</p>}
          </div>
          {conf.store && <button class="btn ghost small mt" onClick={() => openLink(conf.store)}>Скачать {app.name}</button>}
        </div></div>
        <div class="step"><div>
          <b>Добавь подписку</b>
          {conf.deeplink ? (
            <button class="btn primary" onClick={() => openLink(conf.deeplink.replace("{url}", encodeURIComponent(link)))}>Добавить в {app.name}</button>
          ) : (
            <button class="btn primary" onClick={() => copy(link, "Ссылка скопирована — вставь её в приложение")}>Скопировать ссылку</button>
          )}
          <div class="row2 mt">
            <button class="btn ghost small" onClick={() => copy(link)}><Icon name="copy" cls="" size={18} />Ссылка</button>
            <button class="btn ghost small" onClick={() => setShowQr(!showQr)}><Icon name="qr" cls="" size={18} />QR-код</button>
          </div>
          {showQr && <div class="qr" dangerouslySetInnerHTML={{ __html: qrSvg }} />}
        </div></div>
        <div class="step"><div>
          <b>Включи VPN</b>
          <p class="muted">Нажми большую кнопку в приложении. Если что-то не так — «Не работает VPN» на главной.</p>
        </div></div>
      </div>
    </>
  );
}

/* ---------- тарифы и оплата ---------- */
function Methods({ me, value, onChange, allowBalance, price }) {
  const list = [...(allowBalance ? [{ id: "balance", title: `С баланса · ${money(me.user.balance, me.settings.currency)}` }] : []), ...me.methods];
  if (!list.length) return <p class="muted">Оплата пока не настроена. Напиши в поддержку.</p>;
  return (
    <div class="methods">
      {list.map((m) => (
        <button key={m.id} class={`method${value === m.id ? " on" : ""}`} disabled={m.id === "balance" && me.user.balance < price}
          onClick={() => onChange(m.id)} style={m.id === "balance" && me.user.balance < price ? "opacity:.5" : ""}>
          <span class="radio" /><span>{m.title}</span>
        </button>
      ))}
    </div>
  );
}

async function pay(res, reload, done) {
  if (res.paid) { haptic("ok"); say("Оплачено"); await reload(); return done(); }
  if (res.demo) {
    await api(`/api/app/pay/${res.payment_id}/demo`, { method: "POST" });
    haptic("ok"); say("Тестовая оплата прошла"); await reload(); return done();
  }
  if (res.invoice) {
    tg?.openInvoice ? tg.openInvoice(res.invoice, async (status) => {
      if (status === "paid") { haptic("ok"); say("Оплачено"); setTimeout(async () => { await reload(); done(); }, 1200); }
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
        if (st.status === "paid") { haptic("ok"); say("Оплачено"); await reload(); return done(); }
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
        {plans.map((p) => (
          <button key={p.id} class={`plan${p.id === pid ? " on" : ""}`} onClick={() => { haptic(); setPid(p.id); }}>
            <b>{p.name}{p.badge && <span class="badge">{p.badge}</span>}</b>
            <small>{p.traffic_gb ? `${p.traffic_gb} ГБ` : "Безлимит"} · до {p.devices} {plural(p.devices, "устройства", "устройств", "устройств")}{p.days > 31 ? ` · ${money(perMonth(p), cur)}/мес` : ""}</small>
            <span class="price">{p.id === pid && percent ? <><s>{money(p.price, cur)}</s>{money(price, cur)}</> : money(p.price, cur)}</span>
          </button>
        ))}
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
      <button class="btn primary mt" style="width:100%" disabled={busy || !plan || !method} onClick={buy}>
        {busy ? "Создаю счёт…" : `Оплатить ${money(price, cur)}`}
      </button>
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
