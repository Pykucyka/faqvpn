import { render } from "preact";
import { useEffect, useState } from "preact/hooks";
import { api, tg } from "./api.js";
import { Admin } from "./admin.jsx";
import { Client } from "./client.jsx";
import { Control } from "./control.jsx";
import { Loading, Toast } from "./ui.jsx";
import "./styles.css";

const params = new URLSearchParams(location.search);
const open = params.get("open") || tg?.initDataUnsafe?.start_param || "home";

const ALIAS = { obsidian: "lime", porcelain: "sky", aurora: "graphite" };
let current = null;
function applyTheme(theme) {
  current = theme || current;
  let name = ALIAS[current?.name] || current?.name;
  if (!["lime", "sky", "graphite"].includes(name)) name = "lime";
  const root = document.documentElement;
  root.dataset.theme = name;
  root.classList.remove("light");  // wallet — всегда светлая тема, независимо от Telegram
  if (current?.accent && /^#[0-9a-f]{6}$/i.test(current.accent)) root.style.setProperty("--accent", current.accent);
  else root.style.removeProperty("--accent");
  const bg = getComputedStyle(root).getPropertyValue("--bg").trim();
  try { tg?.setHeaderColor?.(bg); tg?.setBackgroundColor?.(bg); tg?.setBottomBarColor?.(bg); } catch { /* старый клиент */ }
}
tg?.onEvent?.("themeChanged", () => applyTheme());

function App() {
  if (open === "control") { applyTheme({ name: "lime" }); return <Control />; }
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
      {open === "control" ? <Control /> : open === "admin" ? <Admin onTheme={applyTheme} /> : <Client me={me} reload={load} open={open} />}
      <Toast />
    </>
  );
}

render(<App />, document.getElementById("app"));
