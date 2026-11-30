// Password gate for /desk/, the private posting calendar.
// Set DESK_PASSWORD in Netlify (Site configuration > Environment variables).
// One login sets a cookie that lasts about 400 days.
import type { Config, Context } from "@netlify/edge-functions";

const COOKIE = "ad_desk";
const MAX_AGE = 34560000; // 400 days

async function token(pw: string): Promise<string> {
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(pw),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode("delegation-desk-v1"));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function page(note = "", hint = false): string {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex,nofollow"><meta name="theme-color" content="#192376">
<link rel="manifest" href="/desk/manifest.webmanifest">
<link rel="apple-touch-icon" href="/desk/icon-180.png">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Desk"><meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<title>Delegation Desk</title>
<style>
*{box-sizing:border-box}html,body{margin:0;height:100%}
body{background:#192376;color:#F8F4E8;font:16px/1.4 -apple-system,BlinkMacSystemFont,"Helvetica Neue",Arial,sans-serif;display:grid;place-items:center;padding:24px}
form{width:100%;max-width:340px;display:grid;gap:14px}
.flag{display:flex;gap:6px}.flag i{display:block;height:14px;width:28px}
h1{font-size:26px;margin:6px 0 0;letter-spacing:.01em}
p{margin:0;color:#C9CEF2;font-size:14px}
input{width:100%;font:inherit;padding:14px 16px;border-radius:12px;border:1px solid #C9CEF2;background:#0E1450;color:#F8F4E8}
input:focus{outline:2px solid #C69731;outline-offset:2px}
button{font:inherit;font-weight:700;padding:14px;border:0;border-radius:12px;background:#F5313C;color:#FFFFFF}
.note{color:#C69731;min-height:1.2em}
.hint{font-size:13px;margin-top:-6px}
</style></head><body>
<form method="post" action="/desk/login">
<div class="flag"><i style="background:#F5313C"></i><i style="background:#F8F4E8"></i><i style="background:#0397F8"></i></div>
<h1>Delegation Desk</h1>
<p>Credentials, please.</p>
<input type="password" name="password" autocomplete="current-password" placeholder="Password" required autofocus>
${hint ? '<p class="hint">Hint: permanent</p>' : ""}
<button type="submit">Enter</button>
<p class="note">${note}</p>
</form></body></html>`;
}

export default async (req: Request, context: Context) => {
  const url = new URL(req.url);
  const html = {
    "content-type": "text/html; charset=utf-8",
    "X-Robots-Tag": "noindex, nofollow",
    "Cache-Control": "no-store",
  };
  const pw = Netlify.env.get("DESK_PASSWORD");
  if (!pw) return new Response(page("The desk isn't set up yet."), { status: 503, headers: html });
  const t = await token(pw);

  if (req.method === "POST" && url.pathname.replace(/\/$/, "") === "/desk/login") {
    const form = await req.formData();
    if (form.get("password") === pw) {
      return new Response(null, {
        status: 303,
        headers: {
          "X-Robots-Tag": "noindex, nofollow",
          "Cache-Control": "no-store",
          Location: "/desk/",
          "Set-Cookie": `${COOKIE}=${t}; Path=/desk; Max-Age=${MAX_AGE}; HttpOnly; Secure; SameSite=Lax`,
        // (the miss counter expires on its own within a day)
        },
      });
    }
    // Show the hint after three misses in a row (counted in a short-lived cookie).
    const m = (req.headers.get("cookie") || "").match(/(?:^|;\s*)ad_desk_miss=(\d+)/);
    const misses = (m ? +m[1] : 0) + 1;
    return new Response(page("That password didn't match.", misses >= 3), {
      status: 401,
      headers: { ...html, "Set-Cookie": `ad_desk_miss=${misses}; Path=/desk; Max-Age=86400; HttpOnly; Secure; SameSite=Lax` },
    });
  }

  const cookie = (req.headers.get("cookie") || "")
    .split(/;\s*/)
    .find((c) => c.startsWith(COOKIE + "="));
  if (cookie && cookie.slice(COOKIE.length + 1) === t) {
    const res = await context.next();
    const out = new Response(res.body, res);
    out.headers.set("X-Robots-Tag", "noindex, nofollow");
    out.headers.set("Cache-Control", "private, no-cache");
    return out;
  }
  return new Response(page(), { status: 401, headers: html });
};

export const config: Config = {
  path: ["/desk", "/desk/*"],
  excludedPath: ["/desk/manifest.webmanifest", "/desk/icon-*.png"],
};
