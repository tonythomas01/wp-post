# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-29

### Added

- Richer Markdown renderer: GFM tables (with column alignment), blockquotes,
  horizontal rules, strikethrough, images, autolinks, fenced code blocks with a
  `language-…` class, and wrapped continuation lines for list items.
- New CLI options: `--slug`, `--date`, `--featured-image PATH`,
  `--post-id ID` (update an existing post), `--format`, `--json`.
- `--status` now also accepts `private` and `future`.
- `test_render.py`: dependency-free self-check for the renderer.
- README: "Quick start" section walking through app creation, application
  password, credentials file and first post.

### Changed

- Authentication caches the OAuth2 access token back into
  `~/.config/wp-post.json`.

## [0.1.0] - 2026-12-29

First public release.

### Added

- Publish Markdown files to a WordPress.com site from the terminal.
- OAuth2 password-grant exchange using an application password
  (`~/.config/wp-post.json`), or a ready-made token.
- Image upload (`--image`, `--upload-image`), tags, categories, excerpt,
  draft/publish status and `--dry-run`.
- Built-in Markdown renderer: headings, fenced code, bold/italic, inline code,
  links, lists, paragraphs.

[0.2.0]: https://github.com/tonythomas01/wp-post/releases/tag/v0.2.0
[0.1.0]: https://github.com/tonythomas01/wp-post/releases/tag/v0.1.0
