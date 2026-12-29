#!/usr/bin/env python3
"""wp-post - publish Markdown files to a WordPress.com site from the terminal.

A tiny, dependency-free (Python standard library only) CLI for the
WordPress.com public REST API. GNOME/KDE/etc. users often keep posts as
Markdown in git; this lets you push one straight to your blog as a draft.

Authentication
--------------
The WordPress.com public REST API needs an OAuth2 *access token*. You can get
one by creating a WordPress.com OAuth2 application (client_id + client_secret)
and an "application password" for your account, then putting them in
~/.config/wp-post.json:

    {
      "client_id": "...",
      "client_secret": "...",
      "username": "your-wpcom-username",
      "password": "xxxx xxxx xxxx xxxx"   // application password
    }

wp-post exchanges those for an access token (OAuth2 password grant) and
caches it in the same file. Alternatively pass a ready-made access token via
$WP_TOKEN, ~/.config/wp-token, or --token.

Examples
--------
    # draft from a file whose first line is '# Title'
    wp-post --site blog.wordpress.com --file post.md --image screenshot.png

    # explicit title and markdown body
    wp-post --site blog.wordpress.com --title "Hello" --markdown post.md

    # just upload an image and print its URL
    wp-post --site blog.wordpress.com --upload-image screenshot.png

    # see the HTML that would be sent, without touching the network
    wp-post --site blog.wordpress.com --file post.md --dry-run

The site can also be set with the WP_SITE environment variable.
"""

import argparse
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid

API = "https://public-api.wordpress.com/rest/v1.1"
OAUTH_TOKEN_URL = "https://public-api.wordpress.com/oauth2/token"
TOKEN_FILE = os.path.expanduser("~/.config/wp-token")
CRED_FILE = os.path.expanduser("~/.config/wp-post.json")
__version__ = "0.1.0"


def load_creds(cli_token=None):
    """Return an OAuth2 access token, exchanging an application password for
    one when needed.

    Sources, in order:
      1. --token (a ready-made OAuth2 access token)
      2. $WP_TOKEN
      3. ~/.config/wp-token (plain access token)
      4. ~/.config/wp-post.json with client_id, client_secret, username,
         password (application password) -- exchanged via the password grant
    """
    if cli_token:
        return cli_token.strip()
    env = os.environ.get("WP_TOKEN")
    if env:
        return env.strip()
    if os.path.isfile(TOKEN_FILE):
        with open(TOKEN_FILE) as f:
            return f.read().strip()

    creds = None
    if os.path.isfile(CRED_FILE):
        try:
            creds = json.load(open(CRED_FILE))
        except ValueError as e:
            raise SystemExit(f"{CRED_FILE}: {e}")
    if creds and creds.get("access_token"):
        return creds["access_token"]
    if creds and all(creds.get(k) for k in ("client_id", "client_secret", "username", "password")):
        body = urllib.parse.urlencode({
            "client_id": creds["client_id"],
            "client_secret": creds["client_secret"],
            "grant_type": "password",
            "username": creds["username"],
            "password": creds["password"],
        }).encode()
        res = api("POST", OAUTH_TOKEN_URL, None, data=body, auth=False,
                  headers={"Content-Type": "application/x-www-form-urlencoded"})
        token = res.get("access_token") if isinstance(res, dict) else None
        if not token:
            raise SystemExit(f"token exchange failed: {res}")
        creds["access_token"] = token
        try:
            with open(CRED_FILE, "w") as f:
                os.chmod(CRED_FILE, 0o600)
                json.dump(creds, f, indent=2)
        except OSError:
            pass
        return token
    return None


def api(method, url, token, data=None, headers=None, auth=True):
    h = {}
    if auth:
        h["Authorization"] = "Bearer " + token
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            try:
                return json.loads(body)
            except ValueError:
                return body
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise SystemExit(f"HTTP {e.code} for {url}:\n{body}")


def upload_image(site, token, path):
    boundary = uuid.uuid4().hex
    filename = os.path.basename(path)
    with open(path, "rb") as f:
        data = f.read()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="media[]"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    url = f"{API}/sites/{site}/media/new"
    res = api("POST", url, token, data=body,
              headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    media = res.get("media") if isinstance(res, dict) else None
    if not media:
        raise SystemExit(f"unexpected upload response: {res}")
    return media[0]


def markdown_to_html(text):
    """Small Markdown renderer: headings, fenced code, bold/italic, inline
    code, links, ordered/unordered lists and paragraphs."""
    out = []
    lines = text.splitlines()
    i = 0
    in_code = False
    code = []
    in_list = False
    para = []

    def flush_para():
        if para:
            out.append("<p>" + " ".join(para) + "</p>")
            para.clear()

    def inline(s):
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", s)
        s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
        return s

    def close_list():
        nonlocal in_list
        if in_list:
            out.append("</ul>" if in_list == "ul" else "</ol>")
            in_list = False

    while i < len(lines):
        line = lines[i]
        if in_code:
            if line.strip().startswith("```"):
                in_code = False
                esc = "\n".join(code).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                out.append("<pre><code>" + esc + "</code></pre>")
                code = []
            else:
                code.append(line)
            i += 1
            continue
        if line.strip().startswith("```"):
            flush_para()
            in_code = True
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush_para()
            close_list()
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
            continue
        if line.startswith("- "):
            flush_para()
            if in_list != "ul":
                close_list()
                out.append("<ul>")
                in_list = "ul"
            out.append("<li>" + inline(line[2:]) + "</li>")
            i += 1
            continue
        m_ol = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if m_ol:
            flush_para()
            if in_list != "ol":
                close_list()
                out.append("<ol>")
                in_list = "ol"
            out.append("<li>" + inline(m_ol.group(1)) + "</li>")
            i += 1
            continue
        if in_list and (line.strip() == "" or not line.strip()):
            close_list()
        if line.strip() == "":
            flush_para()
            i += 1
            continue
        close_list()
        para.append(inline(line))
        i += 1

    flush_para()
    close_list()
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Publish Markdown to a WordPress.com site")
    ap.add_argument("--site", default=os.environ.get("WP_SITE"),
                    help="site host, e.g. blog.wordpress.com (or $WP_SITE)")
    ap.add_argument("--token",
                    help="WordPress.com application password / OAuth token "
                         "(or $WP_TOKEN or ~/.config/wp-token)")
    ap.add_argument("--title", help="post title")
    ap.add_argument("--markdown", help="Markdown body file")
    ap.add_argument("--file", help="Markdown file whose first line may be '# Title'")
    ap.add_argument("--image", help="upload an image and insert it at the top of the post")
    ap.add_argument("--excerpt", help="short excerpt for the post")
    ap.add_argument("--upload-image", metavar="PATH",
                    help="upload an image only, print the returned JSON, exit")
    ap.add_argument("--status", default="draft", choices=["draft", "publish"])
    ap.add_argument("--tags", help="comma-separated tags")
    ap.add_argument("--categories", help="comma-separated category names")
    ap.add_argument("--dry-run", action="store_true", help="print the HTML, no network")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = ap.parse_args()

    if not args.site:
        raise SystemExit("No site given: pass --site or set $WP_SITE.")

    token = load_creds(args.token)
    if not token and not args.dry_run:
        raise SystemExit(
            "No credentials. Set WP_TOKEN, write ~/.config/wp-token, "
            "or create ~/.config/wp-post.json with client_id, "
            "client_secret, username and password (application password)."
        )

    if args.upload_image:
        if args.dry_run:
            raise SystemExit("--upload-image cannot be used with --dry-run")
        media = upload_image(args.site, token, args.upload_image)
        print(json.dumps(media, indent=2))
        return

    title = args.title
    md = ""
    if args.file:
        text = open(args.file).read()
        lines = text.splitlines()
        first = lines[0] if lines else ""
        if first.startswith("# ") and not title:
            title = first[2:].strip()
            md = "\n".join(lines[1:]).lstrip("\n")
        else:
            md = text
    elif args.markdown:
        md = open(args.markdown).read()

    html = markdown_to_html(md)

    if args.image:
        if args.dry_run:
            print(f"[dry-run] would upload {args.image}")
        else:
            media = upload_image(args.site, token, args.image)
            url = media.get("URL") or media.get("guid")
            print(f"uploaded: {url}")
            html = f'<p><img src="{url}" alt="" /></p>\n' + html

    if args.dry_run:
        print(html)
        return

    form = {
        "title": title or "Untitled",
        "content": html,
        "status": args.status,
        "format": "html",
    }
    if args.excerpt:
        form["excerpt"] = args.excerpt
    if args.tags:
        form["tags"] = args.tags
    if args.categories:
        form["categories"] = args.categories
    body = "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in form.items()).encode()
    url = f"{API}/sites/{args.site}/posts/new"
    res = api("POST", url, token, data=body,
              headers={"Content-Type": "application/x-www-form-urlencoded"})
    print(f"created post #{res.get('ID')}: {res.get('URL')} ({res.get('status')})")


if __name__ == "__main__":
    main()
