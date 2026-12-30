import { render } from "preact";
import { useEffect, useState } from "preact/hooks";
import { api, tg } from "./api.js";
import { Admin } from "./admin.jsx";
import { Client } from "./client.jsx";
import { Loading, Toast } from "./ui.jsx";
import "./styles.css";

const params = new URLSearchParams(location.search);
const open = params.get("open") || tg?.initDataUnsafe?.start_param || "home";

function applyTheme(theme) {
  const name = ["obsidian", "porcelain", "aurora"].includes(theme?.name) ? theme.name : "obsidian";
  document.documentElement.dataset.theme = name;
  const root = document.documentElement.style;
  if (theme?.accent && /^#[0-9a-f]{6}$/i.test(theme.accent)) root.setProperty("--accent", theme.accent);
  else root.removeProperty("--accent");
  const bg = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
  try { tg?.setHeaderColor?.(bg); tg?.setBackgroundColor?.(bg); tg?.setBottomBarColor?.(bg); } catch { /* старый клиент */ }
  document.querySelector(".aurora-sky")?.remove();
  if (name === "aurora") document.body.insertAdjacentHTML("afterbegin", '<div class="aurora-sky" aria-hidden="true"></div>');
}

function App() {
  const [me, setMe] = useState(null);
  const [err, setErr] = useState("");
  const load = async () => {
    try { const d = await api("/api/app/me"); setMe(d); applyTheme(d.settings.theme); document.title = d.settings.brand; }
    catch (e) { setErr(e.message); }
  };
  useEffect(() => { tg?.ready(); tg?.expand(); try { tg?.disableVerticalSwipes?.(); } catch { /* */ } load(); }, []);
  if (err) return <div class="center"><b>{err}</b><span>Открой кабинет кнопкой в боте.</span></div>;
  if (!me) return <Loading />;
  return (
    <>
      {open === "admin" ? <Admin onTheme={applyTheme} /> : <Client me={me} reload={load} open={open} />}
      <Toast />
    </>
  );
}

render(<App />, document.getElementById("app"));
