// Shared state for the Delegation Desk: ticks, Reel bank days, episode checklists,
// guest details and edited emails. Same login cookie as the desk itself.
import { getStore } from "@netlify/blobs";
import crypto from "node:crypto";

export const config = { path: "/desk/api/state" };

const SECTIONS = ["posts", "reel", "eps", "guests", "emails", "guestlist"];
const COOKIE = "ad_desk";
const MAX = 900_000; // bytes of JSON

const env = (k) => (globalThis.Netlify?.env?.get?.(k)) ?? process.env[k];
const token = (pw) => crypto.createHmac("sha256", pw).update("delegation-desk-v1").digest("hex");
const json = (o, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { "content-type": "application/json", "cache-control": "no-store", "x-robots-tag": "noindex" } });

export default async (req) => {
  const pw = env("DESK_PASSWORD");
  if (!pw) return json({ error: "not set up" }, 503);
  const c = (req.headers.get("cookie") || "").split(/;\s*/).find((x) => x.startsWith(COOKIE + "="));
  if (!c || c.slice(COOKIE.length + 1) !== token(pw)) return json({ error: "locked" }, 401);

  const store = getStore({ name: "desk", consistency: "strong" });
  const read = async () => (await store.get("state", { type: "json" })) || {};

  if (req.method === "GET") return json(await read());

  if (req.method === "POST") {
    let b;
    try { b = await req.json(); } catch { return json({ error: "bad json" }, 400); }
    const { section, key, value } = b || {};
    if (!SECTIONS.includes(section) || typeof key !== "string" || !key || key.length > 200) return json({ error: "bad request" }, 400);
    const s = await read();
    s[section] = s[section] || {};
    if (value === null || value === undefined) delete s[section][key];
    else s[section][key] = value;
    const out = JSON.stringify(s);
    if (out.length > MAX) return json({ error: "too big" }, 413);
    await store.set("state", out);
    return json({ ok: true });
  }
  return json({ error: "method" }, 405);
};
