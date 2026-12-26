# Implementation Decisions

- Preserve `main.handle_command`, the existing registered tools, JSONL memory API, and existing browser automation entry points.
- Treat `BrowserAgent` as the browser automation engine and add a manager-compatible layer around it; avoid two independent browser processes.
- Keep optional features disabled or gracefully unavailable when dependencies or credentials are missing.
- Add changes in the requested order. The workspace is not a Git repository, so the requested per-step commits cannot be created here.
- Run hardware/network-independent tests using the installed `.venv313` interpreter. Do not launch the application during implementation.
- Secrets and page contents are not added to diagnostics or memory by new features.
