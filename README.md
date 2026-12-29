# wp-post

Publish Markdown files to a **WordPress.com** site from the terminal.

A tiny, dependency-free (Python standard library only) CLI that talks to the
WordPress.com public REST API. There are several Markdown-to-WordPress tools
around, but almost all of them target *self-hosted* WordPress (`/wp-json` +
application passwords). WordPress.com is different: its public API wants an
OAuth2 access token and lives at `public-api.wordpress.com`. `wp-post` handles
that bit for you.

## Quick start

1. **Install:**

   ```bash
   git clone https://github.com/tonythomas01/wp-post.git
   install -Dm755 wp-post/wp-post.py ~/.local/bin/wp-post
   ```

2. **Get credentials** (one-time):
   - Create an OAuth2 application at <https://developer.wordpress.com/apps/>
     (note its **Client ID** and **Client Secret**). WordPress.com rejects a
     *Redirect URL* that contains "wordpress" — ignore that if you see it, or
     just put a placeholder such as `https://example.com/`; the redirect URL is
     not used by the password-grant flow.
   - Create an **application password** at
     <https://wordpress.com/me/security> → *Two-step authentication* →
     *Application passwords*.

3. **Save them** in `~/.config/wp-post.json` (chmod 600):

   ```json
   {
     "client_id": "...",
     "client_secret": "...",
     "username": "your-wpcom-username",
     "password": "xxxx xxxx xxxx xxxx"
   }
   ```

4. **Post:** write `post.md` starting with `# Title`, then:

   ```bash
   wp-post --site yourblog.wordpress.com --file post.md --image shot.png
   ```

   It uploads the image, converts the Markdown, and creates a **draft** —
   open the printed URL to review and publish.

## Usage

```bash
# create a draft from a Markdown file whose first line is '# Title'
wp-post --site yourblog.wordpress.com --file post.md

# with a screenshot uploaded and inserted at the top
wp-post --site yourblog.wordpress.com --file post.md --image shot.png

# explicit title + body
wp-post --site yourblog.wordpress.com --title "Hello" --markdown post.md

# just upload an image, print its details
wp-post --site yourblog.wordpress.com --upload-image shot.png

# see the HTML that would be sent, without touching the network
wp-post --site yourblog.wordpress.com --file post.md --dry-run

# tags / categories / excerpt / publish instead of draft
wp-post --site yourblog.wordpress.com --file post.md \
        --tags linux,fedora --categories tech --status publish

# featured image, slug, format, date
wp-post --site yourblog.wordpress.com --file post.md \
        --featured-image cover.png --slug my-post \
        --format standard --date "2026-12-29 10:00:00"

# update an existing post
wp-post --site yourblog.wordpress.com --post-id 1234 --file post.md

# script-friendly: print the API response as JSON
wp-post --site yourblog.wordpress.com --file post.md --json
```

The site can be set once with `WP_SITE=yourblog.wordpress.com`.

## Authentication

The WordPress.com public API needs an OAuth2 access token. `wp-post` will
exchange an **application password** for one.

1. Create a WordPress.com **OAuth2 application** (client ID + client secret)
   at <https://developer.wordpress.com/apps/>.

   > **Note:** the app-creation form rejects a *Redirect URL* that contains
   > `wordpress` (e.g. `https://yourblog.wordpress.com/`). That's fine — it
   > isn't used by the password grant. Either ignore the complaint or use any
   > placeholder URL such as `https://example.com/`.
2. Create an **application password** for your account at
   <https://wordpress.com/me/security>.
3. Put them in `~/.config/wp-post.json` (chmod 600):

   ```json
   {
     "client_id": "...",
     "client_secret": "...",
     "username": "your-wpcom-username",
     "password": "xxxx xxxx xxxx xxxx"
   }
   ```

   `wp-post` performs the OAuth2 password-grant exchange
   (`/oauth2/token`), gets an `access_token`, and caches it back into the
   same file.

Alternatively, supply a ready-made OAuth2 access token through the
`WP_TOKEN` environment variable, `~/.config/wp-token`, or `--token`.

## Install

```bash
install -Dm755 wp-post.py ~/.local/bin/wp-post
```

That's it — no dependencies beyond Python 3.

## What Markdown is supported?

`wp-post` has a built-in, dependency-free Markdown renderer:

- ATX headings (`#` … `######`)
- fenced code blocks, with a `language-…` class from the fence info
- GFM tables (with column alignment)
- blockquotes, horizontal rules
- ordered and unordered lists (wrapped continuation lines are folded in)
- `**bold**`, `*italic*`, `~~strike~~`, `` `inline code` ``
- links `[text](url)`, images `![alt](url)`, autolinks `<https://…>`
- HTML escaping of raw `& < >`

Anything fancier can be tweaked in the WordPress editor afterwards (the draft
opens there).

## Development

```bash
python3 test_render.py   # renderer self-check, no dependencies
```

## Licence

MIT
