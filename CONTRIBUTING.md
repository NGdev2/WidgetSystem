# Contributing

Thanks for helping. WidgetSystem is small on purpose: Python standard library + GTK/WebKit on the host,
plain JavaScript in the shell, no build step.

## Issues

- **Bugs:** what you did, what you expected, what happened, and the end of `widgetctl log -n 100`
  (the access token in it is masked). Say your distro, desktop (GNOME, Xfce…), X11 or Wayland, and
  which theme.
- **Ideas and API requests:** what you want to build and what's missing in
  [docs/WIDGET_API.md](docs/WIDGET_API.md).
- **Security problems:** don't open a public issue with the details; ask for a private contact in an
  issue first.

## Pull requests

- **One change per PR.** A bug fix, a feature or a docs change, not all three. Small PRs get reviewed
  faster.
- Match the style around your change. No new dependencies (no pip or npm packages) without talking
  about it in an issue first.
- If you change the widget API, update [docs/WIDGET_API.md](docs/WIDGET_API.md) in the same PR.
- If you touch anything that runs per frame, say how you checked the cost
  ([docs/PERFORMANCE.md](docs/PERFORMANCE.md)): paints are what cost CPU.
- **No secrets and no personal data** in commits: no tokens, keys, passwords, `.env` files, logs with
  tokens, or screenshots that show private things. If one slips in, say so; don't hide it with another
  commit.

## Tests

```bash
python3 -m unittest discover -s tests      # the whole suite (headless, throw-away dirs and free ports)
python3 tests/test_widgetctl.py            # one file
```

The tests never touch your real WidgetSystem (port 47800, `~/.config/widgetsystem`). Widget repos with
JavaScript logic have their own tests: `node --test` (for example CyberTasks' `npm test`). Add a test
for a bug you fix when it can be tested without a desktop.

## Widgets

Widgets live in their own repositories, not in this one (the built-ins in `widgets/` are the
exception). To write one and get it into the Navigator, follow
[docs/WRITING_WIDGETS.md](docs/WRITING_WIDGETS.md): `widgetctl new`, then a pull request to
`registry/index.json` that pins a commit.
