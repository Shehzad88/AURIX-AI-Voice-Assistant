"""Tkinter desktop interface for the existing voice assistant backend."""
from __future__ import annotations

import json
import logging
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from datetime import datetime
from pathlib import Path
from automation.task_executor import TaskExecutor
from modern_ui import apply, BG, SIDE, CARD, CARD2, CYAN, BLUE, WHITE, MUTED, BORDER

backend = sys.modules.get("main")
if backend is None:
    import main as backend

TASKS_PATH = Path(backend.PROJECT_DIR) / "assistant_tasks.json"
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("voice-ui")
WARN = "#ffbd69"


class AssistantUI:
    PAGES = ("Home", "PC Control", "YouTube", "Browser & Social", "AI Memory", "History", "Tasks & Projects", "Settings")

    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.busy = False
        self.stop_event = threading.Event()
        self.listener_thread = None
        self.executor = TaskExecutor(backend.handle_command)
        self.muted = False
        self.page = "Home"
        root.title("NEXUS")
        root.geometry("1320x850")
        root.minsize(960, 640)
        root.configure(bg=BG)
        self._style()
        self._layout()
        self.show_page("Home")
        self._poll()

    def _clock(self):
        self.clock.config(text=datetime.now().strftime("%a, %d %b   %H:%M:%S"))
        self.root.after(1000, self._clock)

    def show_page(self, name):
        self.page = name
        self.page_title.config(text=name)
        for w in self.body.winfo_children():
            w.destroy()
        for n, b in self.nav.items():
            b.config(bg=CARD if n == name else SIDE, fg=CYAN if n == name else WHITE)
        {"Home": self.home, "PC Control": self.pc_page, "YouTube": self.youtube_page,
         "Browser & Social": self.browser_page, "AI Memory": self.memory_page,
         "History": self.history_page, "Tasks & Projects": self.tasks_page,
         "Settings": self.settings_page}[name]()

    def _text(self, parent, text, color=None, pady=4):
        tk.Label(parent, text=text, fg=color or WHITE, bg=CARD, anchor="w", justify="left",
                 wraplength=850).pack(fill="x", padx=17, pady=pady)

    def _action_card(self, title, desc, actions, prompt):
        c = self.card(self.body, title, desc)
        c.pack(fill="x", pady=(0, 12))
        e = self._entry(c, prompt)
        e.pack(fill="x", padx=17, pady=12, ipady=9)
        e.bind("<Return>", lambda _ev: self.run_command(e.get()))
        self.button(c, "Run command", lambda: self.run_command(e.get()), True).pack(anchor="e", padx=17, pady=(0, 12))
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x")
        risky = ("restart computer", "shut down computer", "lock computer", "sleep computer")
        for i, (label, command) in enumerate(actions):
            fn = self.confirmed_command if command in risky else self.run_command
            self.button(row, label, lambda f=fn, x=command: f(x)).grid(row=i // 5, column=i % 5, sticky="ew", padx=(0, 7), pady=4)

    def pc_page(self):
        self._action_card("PC Control", "Actions use the existing assistant command router and Windows control modules.",
                          [("Open File Explorer", "open file explorer"), ("Screenshot", "take a screenshot"),
                           ("Volume up", "increase volume"), ("Volume down", "decrease volume"),
                           ("Lock", "lock computer"), ("Sleep", "sleep computer"),
                           ("Restart", "restart computer"), ("Shut down", "shut down computer")],
                          "Try: open Notepad, search files for report, or create a folder…")
        c = self.card(self.body, "System status", "Current machine information")
        c.pack(fill="x", pady=12)
        try:
            info = backend.system_controls.get_system_info()
            self._text(c, f"{info.get('system')} {info.get('release')}  ·  {info.get('machine')}")
            if "memory_total_gb" in info:
                self._text(c, f"RAM available: {info['memory_available_gb']} / {info['memory_total_gb']} GB")
            try:
                import psutil
                self._text(c, f"CPU: {psutil.cpu_percent(interval=0.15):.0f}%  ·  RAM: {psutil.virtual_memory().percent:.0f}%")
            except ImportError:
                self._text(c, "CPU usage: unavailable (psutil is not installed)")
        except Exception as ex:
            self._text(c, f"System information unavailable: {ex}", MUTED)

    def youtube_page(self):
        self._action_card("YouTube Control", "Search and playback through the existing browser integration.",
                          [("Pause", "pause video"), ("Resume", "resume playback"), ("Next", "play another song"),
                           ("Previous", "play previous song"), ("Fullscreen", "make the video full screen"),
                           ("Volume +", "increase the volume"), ("Volume -", "decrease the volume"),
                           ("Mute", "mute youtube"), ("Unmute", "unmute youtube")], "Search YouTube for …")

    def browser_page(self):
        self._action_card("Chrome & Social", "Uses the assistant's persistent browser context and authenticated sessions.",
                          [("New tab", "open a new browser tab"), ("Refresh", "refresh page"), ("Back", "go back"),
                           ("Open Chrome", "open Chrome")], "Open a website, search Google for…, or search Instagram for…")
        c = self.card(self.body, "Current browser", "Live state from the existing browser controller")
        c.pack(fill="x", pady=12)
        try:
            ctrl = backend.browser_controller
            if ctrl.has_active_page():
                info = ctrl.active_page_info()
                self._text(c, f"{info.get('title', 'Untitled')}\n{info.get('url', '')}\nTabs: {ctrl.tab_count()}", pady=12)
            else:
                self._text(c, "No active assistant browser page.", MUTED, 12)
        except Exception as ex:
            self._text(c, f"Browser state unavailable: {ex}", MUTED, 12)

    def memory_rows(self):
        rows = []
        try:
            for line in Path(backend.MEMORY_FILE).read_text(encoding="utf-8").splitlines():
                try:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        rows.append(item)
                except ValueError:
                    continue
        except OSError:
            pass
        return rows

    def write_memory(self, rows):
        path = Path(backend.MEMORY_FILE)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        os.replace(temp, path)

    def _table(self, parent, keys, headings):
        frame = tk.Frame(parent, bg=CARD)
        frame.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        tree = ttk.Treeview(frame, columns=keys, show="headings", selectmode="browse")
        for key, heading in zip(keys, headings):
            tree.heading(key, text=heading)
            tree.column(key, width=130 if key != "text" else 600, anchor="w")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return tree

    def _toolbar(self, bar, actions):
        for label, fn in actions:
            self.button(bar, label, fn).pack(side="left", padx=(7, 0))

    def memory_page(self):
        c = self.card(self.body, "AI Memory", "Persistent records from the assistant's local JSONL store")
        c.pack(fill="both", expand=True)
        bar = tk.Frame(c, bg=CARD)
        bar.pack(fill="x", padx=14, pady=12)
        search = self._entry(bar, "Filter saved memories")
        search.pack(side="left", fill="x", expand=True, ipady=8)
        tree = self._table(c, ("time", "role", "text"), ("Time", "Type", "Memory"))

        def refresh(*_):
            tree.delete(*tree.get_children())
            term = search.get()
            term = "" if term == "Filter saved memories" else term.casefold()
            for i, item in enumerate(self.memory_rows()):
                text = str(item.get("text", ""))
                if term in text.casefold():
                    tree.insert("", "end", iid=str(i), values=(item.get("time", ""), item.get("role", ""), text))

        def add():
            text = simpledialog.askstring("Add memory", "Memory to save:", parent=self.root)
            if text and text.strip():
                backend.record_memory("user", text.strip())
                refresh()

        def edit():
            selected = tree.selection()
            if not selected:
                return
            rows = self.memory_rows()
            item = rows[int(selected[0])]
            value = simpledialog.askstring("Edit memory", "Update saved text:",
                                           initialvalue=str(item.get("text", "")), parent=self.root)
            if value is not None:
                item["text"] = value.strip()
                self.write_memory(rows)
                refresh()

        def delete():
            selected = tree.selection()
            if selected and messagebox.askyesno("Delete memory", "Delete the selected saved record?", parent=self.root):
                rows = self.memory_rows()
                rows.pop(int(selected[0]))
                self.write_memory(rows)
                refresh()

        def clear():
            if messagebox.askyesno("Clear memory", "Permanently clear all saved memory and conversation records?", parent=self.root):
                self.write_memory([])
                refresh()

        self._toolbar(bar, (("Add", add), ("Edit", edit), ("Delete", delete), ("Clear all", clear)))
        search.bind("<KeyRelease>", refresh)
        refresh()

    def history_page(self):
        c = self.card(self.body, "Conversation History", "Previous user and assistant turns from local history")
        c.pack(fill="both", expand=True)
        search = self._entry(c, "Search history")
        search.pack(fill="x", padx=14, pady=12, ipady=8)
        tree = self._table(c, ("role", "text"), ("Speaker", "Conversation"))

        def refresh(*_):
            tree.delete(*tree.get_children())
            term = search.get()
            term = "" if term == "Search history" else term.casefold()
            for i, turn in enumerate(backend.recent_chat_history(60)):
                if term in turn["text"].casefold():
                    tree.insert("", "end", iid=str(i), values=(turn["role"].title(), turn["text"]))

        search.bind("<KeyRelease>", refresh)
        refresh()
        self.button(c, "Continue selected task", lambda: self._continue_history(tree)).pack(anchor="e", padx=14, pady=(0, 12))

    def tasks_read(self):
        try:
            data = json.loads(TASKS_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def tasks_write(self, rows):
        TASKS_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    def tasks_page(self):
        c = self.card(self.body, "Tasks & Projects", "Tasks are stored locally in assistant_tasks.json")
        c.pack(fill="both", expand=True)
        bar = tk.Frame(c, bg=CARD)
        bar.pack(fill="x", padx=14, pady=12)
        tree = self._table(c, ("done", "task"), ("Status", "Task"))

        def refresh():
            tree.delete(*tree.get_children())
            for i, row in enumerate(self.tasks_read()):
                tree.insert("", "end", iid=str(i), values=("Done" if row.get("done") else "Pending", row.get("text", "")))

        def add():
            text = simpledialog.askstring("New task", "Task:", parent=self.root)
            if text and text.strip():
                rows = self.tasks_read()
                rows.append({"text": text.strip(), "done": False})
                self.tasks_write(rows)
                refresh()

        def update(kind):
            sel = tree.selection()
            if not sel:
                return
            rows = self.tasks_read()
            idx = int(sel[0])
            if kind == "complete":
                rows[idx]["done"] = not rows[idx].get("done", False)
            elif kind == "edit":
                val = simpledialog.askstring("Edit task", "Task:", initialvalue=rows[idx].get("text", ""), parent=self.root)
                if val is None:
                    return
                rows[idx]["text"] = val.strip()
            elif messagebox.askyesno("Delete task", "Delete selected task?", parent=self.root):
                rows.pop(idx)
            else:
                return
            self.tasks_write(rows)
            refresh()

        self._toolbar(bar, (("Add task", add), ("Complete / reopen", lambda: update("complete")),
                            ("Edit", lambda: update("edit")), ("Delete", lambda: update("delete"))))
        refresh()

    def settings_page(self):
        c = self.card(self.body, "Voice & Application Settings", "Current configuration from environment; secrets are never shown")
        c.pack(fill="x", pady=10)
        for label, key, default in (("Voice engine", "VOICE_STT_ENGINE", "google"),
                                    ("Recognition language", "VOICE_RECOGNITION_LANGUAGE", "en-PK"),
                                    ("Wake word", "VOICE_WAKE_WORD", "Disabled"),
                                    ("Microphone device", "VOICE_MIC_DEVICE_INDEX", "Default"),
                                    ("Whisper model", "VOICE_WHISPER_MODEL", "base.en")):
            self._text(c, f"{label}:  {os.environ.get(key) or default}", pady=6)
        self._text(c, "Microphone selection: configured through VOICE_MIC_DEVICE_INDEX; device enumeration is available from the console.", MUTED, 8)
        self.button(c, "Open Windows sound settings", lambda: self.run_command("open sound settings")).pack(anchor="w", padx=17, pady=12)

    def send(self):
        text = self.command_entry.get().strip()
        if text and text != "Type a command for your assistant…":
            self.command_entry.delete(0, "end")
            self.run_command(text)

    def _set(self, name, text, color):
        widget = getattr(self, name, None)
        if widget is not None and widget.winfo_exists():
            widget.config(text=text, fg=color)

    def _start_worker(self, label, fn):
        if self.busy:
            return
        self.busy = True
        self.stop_event.clear()
        self._set("status", label.upper(), CYAN)
        self.side_status.config(text=f"●  Assistant online\n◉  {label}", fg=CYAN)

        def work():
            try:
                self.events.put(("result", fn()))
            except Exception as ex:
                self.events.put(("error", str(ex)))
        threading.Thread(target=work, daemon=True).start()

    def run_command(self, text):
        if not text.strip():
            return
        if self.listener_thread and self.listener_thread.is_alive():
            self._queue_command(text)
        else:
            self._start_worker("Processing command", lambda: (backend.handle_command(text), text)[1])

    def _queue_command(self, text):
        self.events.put(("processing", None))
        self.executor.submit(text, lambda status, command, error: self.events.put(("task_complete", (status, command, error))))

    def confirmed_command(self, text):
        if messagebox.askyesno("Confirm system action", f"Are you sure you want to {text}?", parent=self.root):
            self.run_command(text)

    def listen(self):
        # One persistent listener owns the microphone until it is stopped.
        if self.busy or (self.listener_thread and self.listener_thread.is_alive()):
            return
        self.busy = True
        self.stop_event.clear()
        log.info("Continuous listening started")
        self._set("status", "LISTENING", CYAN)
        self.side_status.config(text="●  Assistant online\n◉  LISTENING", fg=CYAN)

        def capture():
            try:
                while not self.stop_event.is_set():
                    # Pause capture while a command runs, to avoid mic/TTS self-trigger.
                    while self.executor.active.is_set() and not self.stop_event.is_set():
                        self.stop_event.wait(0.1)
                    if self.stop_event.is_set():
                        break
                    try:
                        log.info("Microphone capture started")
                        text = backend.listen(max_attempts=1)
                    except Exception as ex:
                        log.exception("Microphone capture failed; retrying")
                        self.events.put(("listener_error", f"Microphone or recognition error: {ex}"))
                        self.stop_event.wait(0.5)
                        continue
                    if self.stop_event.is_set():
                        break
                    if not text:
                        continue
                    log.info("Speech recognized: %s", text)
                    self.events.put(("recognized", text))
                    try:
                        normalized = backend.normalize_transcript(text).casefold().strip(" .,!?:;")
                    except Exception:
                        log.exception("Could not normalize transcript; ignoring and listening again")
                        continue
                    if normalized in ("stop", "exit", "stop listening", "stop voice assistant", "stop assistant", "exit assistant", "nexus stop", "nexus exit"):
                        log.info("Explicit voice stop command recognized")
                        self.stop_event.set()
                        break
                    self._queue_command(text)
            except BaseException:
                log.exception("Continuous listener worker terminated unexpectedly")
                self.events.put(("listener_error", "Listener worker stopped unexpectedly; click Listen to restart."))
                raise
            finally:
                log.info("Continuous listening stopped")
                self.events.put(("listener_stopped", None))

        self.listener_thread = threading.Thread(target=capture, name="voice-listener", daemon=True)
        self.listener_thread.start()

    def stop(self):
        if self.busy:
            log.info("Stop button requested listener shutdown")
            self.stop_event.set()
            self._set("status", "STOPPING · WAITING FOR CURRENT CAPTURE", CYAN)

    def toggle_mute(self):
        self.muted = not self.muted
        self.run_command("mute" if self.muted else "unmute")

    def _global_search(self):
        text = self.search_entry.get().strip()
        if not text or text == "Search or enter a command":
            return
        for page in self.PAGES:
            if page.casefold() == text.casefold():
                self.show_page(page)
                return
        self.run_command(text)

    def _poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "recognized":
                    self._set("transcript", f"Recognized: {value}", WHITE)
                    if self.busy and not self.stop_event.is_set():
                        self._set("status", "LISTENING · PROCESSING COMMAND", CYAN)
                    continue
                if kind == "processing":
                    self._set("status", "PROCESSING", CYAN)
                    continue
                if kind == "listener_error":
                    self._set("status", "ERROR · RETRYING LISTENER", WARN)
                    self._set("transcript", value, WARN)
                    continue
                if kind == "task_complete":
                    status, command, error = value
                    log.info("Queued command %s: %s", status, command)
                    if error:
                        self._set("transcript", f"Command failed: {error}", WARN)
                    if self.listener_thread and self.listener_thread.is_alive() and not self.stop_event.is_set():
                        self._set("status", "LISTENING", CYAN)
                    continue
                if kind == "listener_stopped":
                    self.busy = False
                    self.listener_thread = None
                    self._set("status", "STOPPED", MUTED)
                    self.side_status.config(text="●  Assistant online\n◌  STOPPED", fg=MUTED)
                    continue
                if kind == "error":
                    self._set("status", "ERROR", "#ff7185")
                    messagebox.showerror("Assistant error", value, parent=self.root)
                else:
                    self._set("transcript", str(value), WHITE)
                    self._set("status", "IDLE · ASSISTANT READY", MUTED)
                    if self.page == "Home":
                        self.refresh_home()
                self.busy = False
                self.side_status.config(text="●  Assistant online\n◌  Microphone standby", fg=MUTED)
        except queue.Empty:
            pass
        self.root.after(150, self._poll)


def launch():
    apply(AssistantUI)
    root = tk.Tk()
    AssistantUI(root)
    root.mainloop()