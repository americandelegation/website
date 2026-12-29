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
<meta name="robots" content="noindex,nofollow"><meta name="theme-color" content="#F4F5FA">
<title>Delegation Desk</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Epilogue:wght@800&family=Public+Sans:wght@400;600;700&family=IBM+Plex+Mono:wght@500&display=swap">
<style>
*{box-sizing:border-box}html,body{margin:0;min-height:100%}
body{background:#F4F5FA;color:#141a4f;font:16px/1.45 "Public Sans",-apple-system,BlinkMacSystemFont,Arial,sans-serif;display:grid;place-items:center;min-height:100vh;padding:24px}
.card{width:100%;max-width:400px;background:#fff;border-radius:20px;padding:30px 28px 26px;box-shadow:0 1px 2px rgba(20,26,79,.06),0 16px 40px rgba(20,26,79,.10)}
.logo{height:30px;display:block}
.stripe{display:flex;height:4px;border-radius:2px;overflow:hidden;margin:16px 0 24px}.stripe i{flex:4;background:#F5313C}.stripe i+i{flex:3;background:#C69731}.stripe i+i+i{flex:3;background:#0397F8}
.k{font:500 11px "IBM Plex Mono",ui-monospace,monospace;letter-spacing:.12em;color:#8b8fb0;margin:0}
h1{font:800 30px/1.05 Epilogue,"Arial Black",sans-serif;letter-spacing:-.02em;margin:6px 0 6px;color:#192376}
p.s{margin:0 0 22px;color:#6b7096;font-size:14.5px}
form{display:grid;gap:12px}
label{font:600 13px "Public Sans",sans-serif;color:#5b6090}
input{width:100%;font:inherit;padding:13px 14px;border-radius:12px;border:1.5px solid #e6e8f2;background:#F4F5FA;color:#141a4f}
input:focus{outline:none;border-color:#192376;background:#fff}
button{font:700 15px "Public Sans",sans-serif;padding:13px;border:0;border-radius:12px;background:#192376;color:#fff;cursor:pointer;margin-top:4px}
button:hover{background:#0f1660}
.note{color:#c7202b;font-size:14px;min-height:1.2em;margin:0}
.hint{font-size:13px;color:#6b7096;margin:0}
.foot{margin:18px 0 0;font-size:12.5px;color:#9a9ebd}
</style></head><body>
<main class="card">
<img class="logo" src="/img/email-wordmark.png" alt="The American Delegation">
<p class="k" style="margin-top:22px">AUTHORIZED PERSONNEL ONLY</p>
<h1>Delegation Desk</h1>
<p class="s">Posts, episodes, guests and the kit, all in one place.</p>
<form method="post" action="/desk/login">
<label for="pw">Desk password</label>
<input type="hidden" name="next" id="next">
<input id="pw" name="password" type="password" autocomplete="current-password" required autofocus>
<p class="note">${note}</p>
${hint ? '<p class="hint">Hint: permanent</p>' : ""}
<button type="submit">Open the desk</button>
</form>
<p class="foot">You stay signed in on this device for about a year.</p>
<script>document.getElementById("next").value=location.hash||"";</script>
</main></body></html>`;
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

  // Old signature links
  if (/^\/desk\/signatures(\.html|\/)?$/.test(url.pathname)) {
    return new Response(null, { status: 301, headers: { Location: "/desk/#signatures", "Cache-Control": "no-store" } });
  }
  if (req.method === "POST" && url.pathname.replace(/\/$/, "") === "/desk/login") {
    const form = await req.formData();
    if (form.get("password") === pw) {
      return new Response(null, {
        status: 303,
        headers: {
          "X-Robots-Tag": "noindex, nofollow",
          "Cache-Control": "no-store",
          Location: "/desk/" + (/^#[A-Za-z0-9\/_.-]{0,80}$/.test(String(form.get("next") || "")) ? String(form.get("next")) : ""),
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
