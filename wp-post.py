#!/usr/bin/env python3
"""wp-post - publish Markdown files to a WordPress.com site from the terminal.

A tiny, dependency-free (Python standard library only) CLI for the
WordPress.com public REST API.

Authentication
--------------
The WordPress.com public API wants an OAuth2 access token. Create a
WordPress.com OAuth2 application (client_id + client_secret) and an
"application password" for your account, then put them in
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
    # draft from a file whose first line is '# Title', with a screenshot
    wp-post --site blog.wordpress.com --file post.md --image shot.png

    # set a featured image, slug, tags and category; publish
    wp-post --site blog.wordpress.com --file post.md \
        --featured-image shot.png --slug my-post \
        --tags linux,fedora --categories tech --status publish

    # update an existing post
    wp-post --site blog.wordpress.com --post-id 1234 --file post.md

    # preview the generated HTML without touching the network
    wp-post --site blog.wordpress.com --file post.md --dry-run

The site can also be set with the WP_SITE environment variable.
"""

import argparse
import html as htmllib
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
__version__ = "0.2.0"


# --------------------------------------------------------------------------
# authentication
# --------------------------------------------------------------------------

def load_creds(cli_token=None):
    """Return an OAuth2 access token, exchanging an application password for
    one when needed.

    Sources, in order:
      1. --token (a ready-made OAuth2 access token)
      2. $WP_TOKEN
      3. ~/.config/wp-token (plain access token)
      4. ~/.config/wp-post.json with client_id, client_secret, username,
         password (application password) - exchanged via the password grant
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
            with open(CRED_FILE) as f:
                creds = json.load(f)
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
            os.chmod(CRED_FILE, 0o600)
            with open(CRED_FILE, "w") as f:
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


# --------------------------------------------------------------------------
# Markdown -> HTML (small, dependency-free)
# --------------------------------------------------------------------------

_INLINE = [
    (re.compile(r"\*\*(.+?)\*\*"), r"<strong>\1</strong>"),
    (re.compile(r"__(.+?)__"), r"<strong>\1</strong>"),
    (re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)"), r"<em>\1</em>"),
    (re.compile(r"(?<![_\w])_(?!_)(.+?)(?<![_\w])_(?!\w)"), r"<em>\1</em>"),
    (re.compile(r"~~(.+?)~~"), r"<del>\1</del>"),
    (re.compile(r"`([^`]+)`"), r"<code>\1</code>"),
    (re.compile(r"!\[([^\]]*)\]\((\S+?)\)"), r'<img src="\2" alt="\1" />'),
    (re.compile(r"\[([^\]]+)\]\((\S+?)\)"), r'<a href="\2">\1</a>'),
]


def _inline(s):
    # protect autolinks (<https://...>) from being escaped, then escape HTML
    autolinks = []

    def _stash(m):
        autolinks.append(m.group(1))
        return f"\x00AUTOLINK{len(autolinks) - 1}\x00"

    s = re.sub(r"<((?:https?|mailto):[^\s<>]+)>", _stash, s)
    s = htmllib.escape(s, quote=False)
    for pat, repl in _INLINE:
        s = pat.sub(repl, s)
    for n, url in enumerate(autolinks):
        s = s.replace(f"\x00AUTOLINK{n}\x00", f'<a href="{url}">{url}</a>')
    return s


def _is_table_sep(line):
    return bool(re.match(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$", line))


def _table(lines, i):
    """Render a GFM table starting at lines[i] (header row).  Returns
    (html, next_index) or (None, i) if it is not a table."""
    if i + 1 >= len(lines) or not _is_table_sep(lines[i + 1]):
        return None, i
    def cells(row):
        row = row.strip()
        if row.startswith("|"):
            row = row[1:]
        if row.endswith("|"):
            row = row[:-1]
        return [c.strip() for c in row.split("|")]
    head = cells(lines[i])
    sep = cells(lines[i + 1])
    align = []
    for c in sep:
        c = c.strip()
        if c.startswith(":") and c.endswith(":"):
            align.append("center")
        elif c.endswith(":"):
            align.append("right")
        elif c.startswith(":"):
            align.append("left")
        else:
            align.append(None)
    def td(tag, cols):
        out = []
        for k, c in enumerate(cols):
            a = align[k] if k < len(align) else None
            style = f' style="text-align:{a}"' if a else ""
            out.append(f"<{tag}{style}>{_inline(c)}</{tag}>")
        return "".join(out)
    html = ["<table>", "<thead><tr>" + td("th", head) + "</tr></thead>", "<tbody>"]
    j = i + 2
    while j < len(lines) and "|" in lines[j] and lines[j].strip():
        html.append("<tr>" + td("td", cells(lines[j])) + "</tr>")
        j += 1
    html.append("</tbody></table>")
    return "\n".join(html), j


def markdown_to_html(text):
    """Render common Markdown: ATX headings, fenced code blocks (with a
    language class), GFM tables, blockquotes, horizontal rules, ordered and
    unordered lists (with wrapped continuation lines), bold/italic/strike,
    inline code, links and images, and paragraphs."""
    out = []
    lines = text.splitlines()
    i = 0
    para = []
    in_list = False

    def flush_para():
        if para:
            joined = " ".join(s.strip() for s in para)
            out.append("<p>" + _inline(joined) + "</p>")
            para.clear()

    def close_list():
        nonlocal in_list
        if in_list:
            out.append("</ul>" if in_list == "ul" else "</ol>")
            in_list = False

    def open_list(kind):
        nonlocal in_list
        if in_list != kind:
            close_list()
            out.append("<ul>" if kind == "ul" else "<ol>")
            in_list = kind

    while i < len(lines):
        line = lines[i]

        # fenced code block
        fm = re.match(r"^\s*```+\s*(\S+)?\s*$", line)
        if fm:
            flush_para()
            close_list()
            lang = (fm.group(1) or "").strip()
            code = []
            i += 1
            while i < len(lines) and not re.match(r"^\s*```+\s*$", lines[i]):
                code.append(lines[i])
                i += 1
            i += 1  # skip closing fence
            esc = "\n".join(code).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            cls = f' class="language-{htmllib.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{esc}</code></pre>")
            continue

        # ATX heading
        hm = re.match(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if hm:
            flush_para()
            close_list()
            lvl = len(hm.group(1))
            out.append(f"<h{lvl}>{_inline(hm.group(2))}</h{lvl}>")
            i += 1
            continue

        # horizontal rule
        if re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", line) and not line.lstrip().startswith(("- ", "* ")):
            flush_para()
            close_list()
            out.append("<hr />")
            i += 1
            continue

        # table
        if "|" in line:
            tbl, ni = _table(lines, i)
            if tbl:
                flush_para()
                close_list()
                out.append(tbl)
                i = ni
                continue

        # blockquote (one or more '>' lines)
        if re.match(r"^\s*>\s?", line):
            flush_para()
            close_list()
            quoted = []
            while i < len(lines) and re.match(r"^\s*>\s?", lines[i]):
                quoted.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            inner = markdown_to_html("\n".join(quoted))
            out.append("<blockquote>\n" + inner + "\n</blockquote>")
            continue

        # unordered list
        if re.match(r"^\s*[-*+]\s+", line):
            flush_para()
            open_list("ul")
            out.append("<li>" + _inline(re.sub(r"^\s*[-*+]\s+", "", line)) + "</li>")
            i += 1
            continue

        # ordered list
        om = re.match(r"^\s*\d+[.)]\s+(.*)$", line)
        if om:
            flush_para()
            open_list("ol")
            out.append("<li>" + _inline(om.group(1)) + "</li>")
            i += 1
            continue

        # blank line
        if line.strip() == "":
            flush_para()
            close_list()
            i += 1
            continue

        # continuation of the previous list item (indented, non-blank)
        if in_list and line.startswith((" ", "\t")):
            out[-1] = out[-1][:-5] + " " + _inline(line.strip()) + "</li>"
            i += 1
            continue

        # ordinary paragraph text
        close_list()
        para.append(line)
        i += 1

    flush_para()
    close_list()
    return "\n".join(out)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def read_post_file(args):
    """Return (title, markdown) from --file / --markdown / --title."""
    title = args.title
    md = ""
    if args.file:
        with open(args.file) as f:
            text = f.read()
        lines = text.splitlines()
        first = lines[0] if lines else ""
        if first.startswith("# ") and not title:
            title = first[2:].strip()
            md = "\n".join(lines[1:]).lstrip("\n")
        else:
            md = text
    elif args.markdown:
        with open(args.markdown) as f:
            md = f.read()
    return title, md


def main():
    ap = argparse.ArgumentParser(
        description="Publish Markdown to a WordPress.com site",
        epilog="Set WP_SITE / WP_TOKEN, or a credentials file at ~/.config/wp-post.json")
    ap.add_argument("--site", default=os.environ.get("WP_SITE"),
                    help="site host, e.g. blog.wordpress.com (or $WP_SITE)")
    ap.add_argument("--token", help="OAuth2 access token (or $WP_TOKEN or ~/.config/wp-token)")
    ap.add_argument("--file", help="Markdown file whose first line may be '# Title'")
    ap.add_argument("--markdown", help="Markdown body file")
    ap.add_argument("--title", help="post title")
    ap.add_argument("--excerpt", help="short excerpt for the post")
    ap.add_argument("--slug", help="post slug (URL name)")
    ap.add_argument("--date", help="publish date, e.g. '2026-12-29 10:00:00'")
    ap.add_argument("--status", default="draft", choices=["draft", "publish", "private", "future"])
    ap.add_argument("--format", default="standard", choices=["standard", "aside", "chat", "gallery", "link", "image", "quote", "status", "video", "audio"])
    ap.add_argument("--tags", help="comma-separated tags")
    ap.add_argument("--categories", help="comma-separated category names")
    ap.add_argument("--image", help="upload an image and insert it at the top of the post")
    ap.add_argument("--featured-image", metavar="PATH",
                    help="upload an image and set it as the featured image")
    ap.add_argument("--post-id", type=int, help="update this post id instead of creating a new one")
    ap.add_argument("--upload-image", metavar="PATH",
                    help="upload an image only, print the returned JSON, exit")
    ap.add_argument("--json", action="store_true", help="print the API response as JSON")
    ap.add_argument("--dry-run", action="store_true", help="print the HTML that would be sent, no network")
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

    title, md = read_post_file(args)

    html = markdown_to_html(md)

    def upload(path):
        media = upload_image(args.site, token, path)
        return media

    if args.image:
        if args.dry_run:
            print(f"[dry-run] would upload {args.image}")
        else:
            media = upload(args.image)
            url = media.get("URL") or media.get("guid")
            print(f"uploaded: {url}")
            html = f'<p><img src="{url}" alt="" /></p>\n' + html

    featured_id = None
    if args.featured_image:
        if args.dry_run:
            print(f"[dry-run] would upload and set featured image {args.featured_image}")
        else:
            media = upload(args.featured_image)
            featured_id = media.get("ID")
            print(f"featured image: {media.get('URL')} (id {featured_id})")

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
    if args.slug:
        form["slug"] = args.slug
    if args.date:
        form["date"] = args.date
    if args.tags:
        form["tags"] = args.tags
    if args.categories:
        form["categories"] = args.categories
    if featured_id is not None:
        form["featured_image"] = str(featured_id)
    body = urllib.parse.urlencode(form).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if args.post_id:
        url = f"{API}/sites/{args.site}/posts/{args.post_id}"
        verb = "updated"
    else:
        url = f"{API}/sites/{args.site}/posts/new"
        verb = "created"
    res = api("POST", url, token, data=body, headers=headers)
    if args.json:
        print(json.dumps(res, indent=2))
        return
    print(f"{verb} post #{res.get('ID')}: {res.get('URL')} ({res.get('status')})")


if __name__ == "__main__":
    main()
