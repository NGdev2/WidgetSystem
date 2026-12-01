# {{name}}

A [WidgetSystem](https://github.com/NGdev2/WidgetSystem) widget.

## Run it

Inside WidgetSystem:

```bash
widgetctl path add .     # once: register this folder
widgetctl add {{id}}     # put it on the desktop; save any file to hot-reload
```

Standalone, without a WidgetSystem install (after `widgetctl export-solo .` has created `run.sh` and `solo/`):

```bash
./run.sh                 # ./run.sh stop to stop it
```

## Files

- `widget.json`: the manifest (id, size, frame, settings, permissions)
- `main.js`: the code; `mount(ctx)` runs once per instance
- `style.css`: styles, scoped to this widget

How to write widgets: [docs/WRITING_WIDGETS.md](https://github.com/NGdev2/WidgetSystem/blob/main/docs/WRITING_WIDGETS.md).

## License

MIT, see [LICENSE](LICENSE).
