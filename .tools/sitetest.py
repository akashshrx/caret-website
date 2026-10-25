#!/usr/bin/env python3
"""Pre- and post-deploy checks for justglide.app.  usage: python3 .tools/sitetest.py <base-url>

Run it against the local Netlify preview before a push, and against https://justglide.app after.
Lives in .tools/ because Netlify does not serve dot-folders, so it never becomes a public file.
Never requests /download/mac: that proxies to the real download counter.
"""
import json
import re
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) glide-release-verify"}
fails = []


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


opener = urllib.request.build_opener(NoRedirect)


def get(path, method="GET"):
    req = urllib.request.Request(BASE + path, headers=UA, method=method)
    try:
        r = opener.open(req, timeout=30)
        return r.status, dict(r.headers), r.read().decode("utf-8", "replace") if method == "GET" else ""
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")


def check(cond, msg):
    if not cond:
        fails.append(msg)
    print(("PASS " if cond else "FAIL ") + msg)


PAGES = ["/", "/faq", "/creator", "/privacy", "/community", "/pricing", "/feature-request",
         "/compare/", "/compare/wispr-flow", "/compare/superwhisper", "/compare/willow", "/compare/lemon"]
NOINDEX = {"/community", "/feature-request"}
bodies = {}

for p in PAGES:
    st, h, b = get(p)
    bodies[p] = b
    check(st == 200, f"{p} returns 200 (got {st})")
    canon = re.search(r'<link rel="canonical" href="([^"]+)"', b)
    want = "https://justglide.app" + p
    check(bool(canon) and canon.group(1) == want, f"{p} canonical is {want}")
    robots = re.search(r'<meta name="robots" content="([^"]+)"', b)
    if p in NOINDEX:
        check(bool(robots) and "noindex" in robots.group(1), f"{p} is noindex")
    else:
        check(not robots or "noindex" not in robots.group(1), f"{p} is indexable")
    for blk in re.findall(r'<script type="application/ld\+json">(.*?)</script>', b, re.S):
        try:
            json.loads(blk)
            ok = True
        except ValueError:
            ok = False
        check(ok, f"{p} JSON-LD parses")
    check("—" not in b and "–" not in b, f"{p} has no em or en dash")
    links = re.findall(r'href="(/[^"]*)"', b)
    check(not any(l.split("#")[0].endswith(".html") for l in links), f"{p} internal links use clean URLs")
    nav = re.search(r'<nav class="nav-links">(.*?)</nav>', b, re.S)
    check(bool(nav) and 'href="/pricing"' in nav.group(1), f"{p} nav links to Pricing")
    check('href="/pricing" class="footer-sublink"' in b, f"{p} footer links to Pricing")
    hc = re.findall(r'<script src="/?heycatch\.bundled\.js\?v=(\d+)" defer></script>', b)
    check(len(hc) == 1, f"{p} loads HeyCatch once")

# Every local file the pages reference resolves.
refs = set()
for p, b in bodies.items():
    for u in re.findall(r'(?:href|src)="([^"#?]+)(?:\?[^"]*)?"', b):
        if u.startswith(("http", "mailto:", "data:", "//")) or u == "/download/mac":
            continue
        refs.add(u if u.startswith("/") else re.sub(r"/[^/]*$", "/", p) + u)
for u in sorted(refs):
    st, _, _ = get(u) if u.endswith("/") else get(u, "HEAD")
    check(st == 200, f"ref {u} resolves (got {st})")

# Old .html addresses redirect once to the clean ones, with no loop.
REDIRECTS = {"/faq.html": "/faq", "/privacy.html": "/privacy", "/creator.html": "/creator",
             "/community.html": "/community", "/pricing.html": "/pricing",
             "/feature-request.html": "/feature-request", "/compare/wispr-flow.html": "/compare/wispr-flow",
             "/compare/willow.html": "/compare/willow", "/compare/lemon.html": "/compare/lemon"}
for src, dst in REDIRECTS.items():
    st, h, _ = get(src)
    loc = h.get("Location") or h.get("location") or ""
    check(st == 301 and loc.rstrip("/").endswith(dst.rstrip("/")), f"{src} 301 to {dst} (got {st} {loc})")
    st2, _, _ = get(dst)
    check(st2 == 200, f"{dst} after the redirect is 200")

# The friendly 404: any unknown address, nested or not, is a real 404 with the branded page and a
# working download button, and everything it loads resolves from the nested depth too.
for missing in ["/about", "/compare/nope", "/a/b/c"]:
    st, _, b = get(missing)
    check(st == 404, f"{missing} is a 404 (got {st})")
    check("Page not found | Glide" in b, f"{missing} serves the branded 404 page")
    check('href="/download/mac"' in b and "Download Glide for Mac" in b, f"{missing} 404 page has the download button")
    check('<meta name="robots" content="noindex">' in b, f"{missing} 404 page is noindex")
    for u in re.findall(r'(?:href|src)="(/[^"#?]*)(?:\?[^"]*)?"', b):
        if u == "/download/mac" or not re.search(r"\.(css|js|png|jpg|ico)$", u):
            continue
        st3, _, _ = get(u, "HEAD")
        check(st3 == 200, f"404 page asset {u} resolves (got {st3})")

for hidden in ["/BRAND_MEMORY.md", "/package.json", "/package-lock.json", "/test-privacy.js", "/Glide_macOS.dmg",
               "/.tools/sitetest.py", "/.agents/AGENTS.md"]:
    st, _, _ = get(hidden)
    check(st == 404, f"{hidden} is not served (got {st})")
for f in ["/robots.txt", "/sitemap.xml", "/favicon.ico", "/BingSiteAuth.xml", "/glide-logo-512.png", "/mac-only.js"]:
    st, _, _ = get(f)
    check(st == 200, f"{f} is served")

st, _, sm = get("/sitemap.xml")
for loc in re.findall(r"<loc>https://justglide.app([^<]*)</loc>", sm):
    s2, _, b2 = get(loc)
    r = re.search(r'<meta name="robots" content="([^"]+)"', b2)
    check(s2 == 200 and not (r and "noindex" in r.group(1)), f"sitemap {loc} is 200 and indexable")

# HeyCatch: the 404 and invite pages load it too, every page agrees on one ?v=, and one-character
# paths are short links that carry the campaign to the home page. /r is the invite page, never a short link.
for extra in ["/about", "/r/TESTCODE"]:
    _, _, b = get(extra)
    check(len(re.findall(r'heycatch\.bundled\.js\?v=\d+" defer', b)) == 1, f"{extra} loads HeyCatch once")
vers = {v for b in bodies.values() for v in re.findall(r'heycatch\.bundled\.js\?v=(\d+)', b)}
check(len(vers) == 1, f"every page loads the same HeyCatch version (got {sorted(vers)})")
st, _, _ = get("/heycatch.bundled.js", "HEAD")
check(st == 200, f"/heycatch.bundled.js is served (got {st})")
for c in ["a", "x", "z", "0", "9"]:
    st, h, _ = get("/" + c)
    loc = h.get("Location") or h.get("location") or ""
    check(st == 302 and loc.endswith("/?utm_source=heycatch&utm_campaign=" + c), f"/{c} is a HeyCatch short link (got {st} {loc})")
# Live Netlify adds the folder slash first (/r 301 to /r/); the local preview serves /r directly.
st, h, b = get("/r")
loc = h.get("Location") or h.get("location") or ""
if st == 301 and loc.rstrip().endswith("/r/"):
    st, _, b = get("/r/")
check(st == 200 and "You have been invited to Glide" in b, f"/r is still the invite page, not a short link (got {st} {loc})")

st, h, _ = get("/")
for k in ["X-Content-Type-Options", "Referrer-Policy", "X-Frame-Options", "Permissions-Policy"]:
    check(any(x.lower() == k.lower() for x in h), f"header {k} present")

print("\nRESULT:", "ALL PASS" if not fails else f"{len(fails)} FAIL")
for f in fails:
    print("  -", f)
sys.exit(1 if fails else 0)
