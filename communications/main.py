#!/usr/bin/env python3
"""Bastille Communications — Mail and Messages in one app window."""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Soup', '3.0')
import sys
import json
import os
import re
import subprocess
import hashlib
import datetime
from pathlib import Path
from gi.repository import Gtk, Adw, Gio, GLib, Soup

APP_ID = "org.bastilleos.Communications"
MESSAGES_DATA_DIR = Path.home() / ".local/share/bastille-messages"  # legacy Messages data stays in place
CONV_FILE = MESSAGES_DATA_DIR / "conversations.json"
PINS_FILE = MESSAGES_DATA_DIR / "pins.json"
BACKENDS = ["Signal", "Session", "GPG"]
BACKEND_ICONS = {"Signal": "security-high-symbolic", "Session": "network-vpn-symbolic", "GPG": "channel-secure-symbolic"}



DATA_DIR = Path.home() / ".local/share/bastille-mail"  # legacy Mail data stays in place
ACCOUNTS_FILE = DATA_DIR / "accounts.json"
MESSAGES_FILE = DATA_DIR / "messages.json"
GUERRILLA_API = "https://api.guerrillamail.com/ajax"

EVENT_RE = re.compile(
    r'\b(?:meet(?:ing)?|call|appointment|zoom|event|conference|interview)\b.*?'
    r'(?:on|at|this|next)?\s*'
    r'(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|'
    r'\d{1,2}[/\-]\d{1,2}|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))',
    re.IGNORECASE
)

def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default

def save_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

def detect_events(body: str) -> list:
    return EVENT_RE.findall(body)

def gpg_encrypt(text: str, recipient: str) -> tuple:
    try:
        r = subprocess.run(
            ["gpg", "--batch", "--yes", "--encrypt", "--armor", "-r", recipient],
            input=text, capture_output=True, text=True, timeout=15)
        return r.returncode == 0, r.stdout, r.stderr
    except FileNotFoundError:
        return False, "", "gpg not found"

def gpg_sign(text: str) -> tuple:
    try:
        r = subprocess.run(
            ["gpg", "--batch", "--yes", "--clearsign"],
            input=text, capture_output=True, text=True, timeout=15)
        return r.returncode == 0, r.stdout, r.stderr
    except FileNotFoundError:
        return False, "", "gpg not found"


class MessageRow(Adw.ActionRow):
    def __init__(self, msg):
        super().__init__()
        self.msg = msg
        self.set_title(msg.get("subject", "(no subject)"))
        self.set_subtitle(msg.get("from", ""))
        self.set_activatable(True)
        if not msg.get("read"):
            self.add_css_class("bold")
        if msg.get("gpg_signed"):
            lock = Gtk.Image.new_from_icon_name("channel-secure-symbolic")
            lock.set_tooltip_text("GPG signed")
            self.add_suffix(lock)
        ts = Gtk.Label(label=msg.get("date", ""))
        ts.add_css_class("caption")
        ts.add_css_class("dim-label")
        self.add_suffix(ts)


class ComposeWindow(Adw.Window):
    def __init__(self, parent, accounts, reply_to=None):
        super().__init__(transient_for=parent, modal=True)
        self.set_title("Compose")
        self.set_default_size(640, 480)
        self._accounts = accounts
        self._reply_to = reply_to

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        hdr = Adw.HeaderBar()
        send_btn = Gtk.Button.new_with_label("Send")
        send_btn.add_css_class("suggested-action")
        send_btn.connect("clicked", self._send)
        hdr.pack_end(send_btn)
        box.append(hdr)

        grp = Adw.PreferencesGroup()
        grp.set_margin_start(12); grp.set_margin_end(12); grp.set_margin_top(8)

        self._to = Adw.EntryRow(); self._to.set_title("To")
        self._subject = Adw.EntryRow(); self._subject.set_title("Subject")
        if reply_to:
            self._to.set_text(reply_to.get("from", ""))
            self._subject.set_text("Re: " + reply_to.get("subject", ""))

        self._from_row = Adw.ComboRow()
        self._from_row.set_title("From")
        acc_names = Gtk.StringList()
        for a in accounts:
            acc_names.append(a.get("address", ""))
        self._from_row.set_model(acc_names)

        self._gpg_enc = Adw.SwitchRow(); self._gpg_enc.set_title("GPG Encrypt")
        self._gpg_sign_row = Adw.SwitchRow(); self._gpg_sign_row.set_title("GPG Sign")

        for r in [self._to, self._subject, self._from_row, self._gpg_enc, self._gpg_sign_row]:
            grp.add(r)
        box.append(grp)

        self._tv = Gtk.TextView()
        self._tv.set_wrap_mode(Gtk.WrapMode.WORD)
        self._tv.set_left_margin(16); self._tv.set_right_margin(16)
        self._tv.set_top_margin(8); self._tv.set_bottom_margin(8)
        sw = Gtk.ScrolledWindow()
        sw.set_child(self._tv)
        sw.set_vexpand(True)
        sw.set_margin_start(12); sw.set_margin_end(12); sw.set_margin_bottom(12)
        box.append(sw)
        self.set_content(box)

    def _send(self, *_):
        buf = self._tv.get_buffer()
        body = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        to_addr = self._to.get_text()
        subject = self._subject.get_text()
        if self._gpg_enc.get_active():
            ok, body, err = gpg_encrypt(body, to_addr)
            if not ok:
                self._show_err(f"GPG encrypt failed: {err}")
                return
        elif self._gpg_sign_row.get_active():
            ok, body, err = gpg_sign(body)
            if not ok:
                self._show_err(f"GPG sign failed: {err}")
                return
        try:
            subprocess.run(
                ["msmtp", to_addr],
                input=f"To: {to_addr}\nSubject: {subject}\n\n{body}",
                text=True, timeout=30, check=True)
            self.close()
        except FileNotFoundError:
            self._show_err("msmtp not installed — message not sent")
        except subprocess.CalledProcessError as e:
            self._show_err(f"Send error: {e}")

    def _show_err(self, msg):
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Error")
        dlg.set_body(msg)
        dlg.add_response("ok", "OK")
        dlg.present()


def pin_hash(pin: str) -> str:
    return hashlib.sha256(pin.encode()).hexdigest()

def send_via_backend(backend, recipient, message):
    if backend == "Signal":
        try:
            r = subprocess.run(
                ["signal-cli", "-u", "self", "send", "-m", message, recipient],
                capture_output=True, text=True, timeout=15)
            return r.returncode == 0, r.stderr.strip()
        except FileNotFoundError:
            return False, "signal-cli not installed"
        except subprocess.TimeoutExpired:
            return False, "timed out"
    elif backend == "Session":
        try:
            r = subprocess.run(
                ["session-cli", "send", "--to", recipient, "--message", message],
                capture_output=True, text=True, timeout=15)
            return r.returncode == 0, r.stderr.strip()
        except FileNotFoundError:
            return False, "session-cli not installed"
        except subprocess.TimeoutExpired:
            return False, "timed out"
    elif backend == "GPG":
        try:
            r = subprocess.run(
                ["gpg", "--batch", "--yes", "--sign", "--encrypt", "-r", recipient],
                input=message, capture_output=True, text=True, timeout=15)
            return r.returncode == 0, r.stderr.strip()
        except FileNotFoundError:
            return False, "gpg not installed"
    return False, "unknown backend"


class MessageBubble(Gtk.Box):
    def __init__(self, text, sent=True, timestamp=""):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.set_halign(Gtk.Align.END if sent else Gtk.Align.START)
        self.set_margin_start(8 if sent else 48)
        self.set_margin_end(48 if sent else 8)
        self.set_margin_top(2)

        bubble = Gtk.Label(label=text)
        bubble.set_wrap(True)
        bubble.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        bubble.set_selectable(True)
        bubble.set_max_width_chars(50)
        bubble.set_xalign(0)
        bubble.set_margin_start(10)
        bubble.set_margin_end(10)
        bubble.set_margin_top(6)
        bubble.set_margin_bottom(6)
        if sent:
            bubble.add_css_class("accent")
        bubble.add_css_class("card")
        self.append(bubble)

        if timestamp:
            ts = Gtk.Label(label=timestamp)
            ts.add_css_class("caption")
            ts.add_css_class("dim-label")
            ts.set_halign(Gtk.Align.END if sent else Gtk.Align.START)
            self.append(ts)


class ConvRow(Adw.ActionRow):
    def __init__(self, conv_id, conv_data):
        super().__init__()
        self.conv_id = conv_id
        self.set_title(conv_data.get("name", conv_id))
        backend = conv_data.get("backend", "Signal")
        self.backend = backend
        self.set_subtitle(backend)
        self.set_activatable(True)
        icon = Gtk.Image.new_from_icon_name(BACKEND_ICONS.get(backend, "user-available-symbolic"))
        self.add_prefix(icon)
        if conv_data.get("pin_protected"):
            lock = Gtk.Image.new_from_icon_name("changes-prevent-symbolic")
            lock.set_tooltip_text("PIN protected")
            self.add_suffix(lock)


class MailPage(Gtk.Box):
    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._host = host
        self._accounts = load_json(ACCOUNTS_FILE, [])
        self._messages = load_json(MESSAGES_FILE, {"inbox": []})
        self._current_folder = "inbox"
        self._soup = Soup.Session()
        self._guerrilla_email = None

        # 3-pane layout: folder sidebar | message list | message view
        paned_outer = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned_inner = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)

        # Folder sidebar
        folder_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        hdr = Adw.HeaderBar()
        hdr.set_title_widget(Adw.WindowTitle.new("Mail", ""))
        compose_btn = Gtk.Button()
        compose_btn.set_icon_name("mail-send-symbolic")
        compose_btn.set_tooltip_text("Compose")
        compose_btn.connect("clicked", self._compose)
        hdr.pack_end(compose_btn)
        folder_box.append(hdr)

        folder_list = Gtk.ListBox()
        folder_list.add_css_class("navigation-sidebar")
        folder_list.connect("row-selected", self._on_folder_selected)

        folders = [
            ("Inbox", "mail-inbox-symbolic"),
            ("Sent", "mail-sent-symbolic"),
            ("Drafts", "mail-draft-symbolic"),
            ("Archive", "mail-archive-symbolic"),
            ("Trash", "user-trash-symbolic"),
        ]
        self._folder_rows = {}
        for name, icon in folders:
            row = Adw.ActionRow()
            row.set_title(name)
            row.set_activatable(True)
            img = Gtk.Image.new_from_icon_name(icon)
            row.add_prefix(img)
            folder_list.append(row)
            self._folder_rows[name.lower()] = row

        sep = Gtk.Separator()
        sep.set_margin_top(8); sep.set_margin_bottom(4)

        disp_row = Adw.ActionRow()
        disp_row.set_title("Get Disposable Address")
        disp_row.set_subtitle("via Guerrilla Mail")
        disp_row.set_activatable(True)
        disp_img = Gtk.Image.new_from_icon_name("mail-unread-symbolic")
        disp_row.add_prefix(disp_img)
        disp_row.connect("activated", self._get_disposable)

        folder_scroll = Gtk.ScrolledWindow()
        folder_scroll.set_vexpand(True)
        inner_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        inner_box.append(folder_list)
        inner_box.append(sep)
        inner_box.append(disp_row)
        folder_scroll.set_child(inner_box)
        folder_box.append(folder_scroll)

        # Message list
        msg_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        msg_hdr = Adw.HeaderBar()
        self._folder_title = Adw.WindowTitle.new("Inbox", "")
        msg_hdr.set_title_widget(self._folder_title)
        refresh_btn = Gtk.Button()
        refresh_btn.set_icon_name("view-refresh-symbolic")
        refresh_btn.connect("clicked", self._refresh)
        msg_hdr.pack_end(refresh_btn)
        msg_list_box.append(msg_hdr)

        self._mail_search = Gtk.SearchEntry()
        self._mail_search.set_placeholder_text("Search messages")
        self._mail_search.set_margin_start(10); self._mail_search.set_margin_end(10)
        self._mail_search.set_margin_top(6); self._mail_search.set_margin_bottom(4)
        self._mail_search.connect("search-changed", lambda *_: self._msg_list.invalidate_filter())
        msg_list_box.append(self._mail_search)

        self._msg_list = Gtk.ListBox()
        self._msg_list.add_css_class("boxed-list")
        self._msg_list.set_filter_func(self._filter_mail_message)
        self._msg_list.set_margin_start(8); self._msg_list.set_margin_end(8)
        self._msg_list.set_margin_top(8)
        self._msg_list.connect("row-selected", self._on_message_selected)
        msg_scroll = Gtk.ScrolledWindow()
        msg_scroll.set_child(self._msg_list)
        msg_scroll.set_vexpand(True)
        msg_list_box.append(msg_scroll)

        # Message view
        view_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        view_hdr = Adw.HeaderBar()
        reply_btn = Gtk.Button()
        reply_btn.set_icon_name("mail-reply-sender-symbolic")
        reply_btn.set_tooltip_text("Reply")
        reply_btn.connect("clicked", self._reply)
        archive_btn = Gtk.Button()
        archive_btn.set_icon_name("mail-archive-symbolic")
        archive_btn.set_tooltip_text("Move to Archive")
        archive_btn.connect("clicked", self._archive_message)
        self._cal_btn = Gtk.Button()
        self._cal_btn.set_icon_name("x-office-calendar-symbolic")
        self._cal_btn.set_tooltip_text("Add detected event to calendar")
        self._cal_btn.set_visible(False)
        self._cal_btn.connect("clicked", self._add_to_calendar)
        view_hdr.pack_end(reply_btn)
        view_hdr.pack_end(archive_btn)
        view_hdr.pack_end(self._cal_btn)
        view_box.append(view_hdr)

        self._msg_meta = Adw.PreferencesGroup()
        self._msg_meta.set_margin_start(12); self._msg_meta.set_margin_end(12)
        self._msg_meta.set_margin_top(8); self._msg_meta.set_margin_bottom(0)
        self._from_lbl = Adw.ActionRow(); self._from_lbl.set_title("From")
        self._date_lbl = Adw.ActionRow(); self._date_lbl.set_title("Date")
        self._subj_lbl = Adw.ActionRow(); self._subj_lbl.set_title("Subject")
        self._security_lbl = Adw.ActionRow(); self._security_lbl.set_title("PGP status")
        self._event_lbl = Adw.ActionRow(); self._event_lbl.set_title("Calendar")
        self._msg_meta.add(self._from_lbl); self._msg_meta.add(self._date_lbl)
        self._msg_meta.add(self._subj_lbl); self._msg_meta.add(self._security_lbl)
        self._msg_meta.add(self._event_lbl)
        view_box.append(self._msg_meta)

        self._body_tv = Gtk.TextView()
        self._body_tv.set_editable(False)
        self._body_tv.set_wrap_mode(Gtk.WrapMode.WORD)
        self._body_tv.set_left_margin(16); self._body_tv.set_right_margin(16)
        self._body_tv.set_top_margin(12); self._body_tv.set_bottom_margin(12)
        body_scroll = Gtk.ScrolledWindow()
        body_scroll.set_child(self._body_tv)
        body_scroll.set_vexpand(True)
        view_box.append(body_scroll)

        paned_outer.set_start_child(folder_box)
        paned_outer.set_end_child(paned_inner)
        paned_outer.set_position(200)
        paned_inner.set_start_child(msg_list_box)
        paned_inner.set_end_child(view_box)
        paned_inner.set_position(280)

        self.append(paned_outer)
        self._load_folder("inbox")
        self._current_msg = None

    def _on_folder_selected(self, lb, row):
        if row is None:
            return
        for name, r in self._folder_rows.items():
            if r is row:
                self._load_folder(name)
                break

    def _load_folder(self, folder):
        self._current_folder = folder
        self._folder_title.set_title(folder.capitalize())
        while self._msg_list.get_first_child():
            self._msg_list.remove(self._msg_list.get_first_child())
        msgs = self._messages.get(folder, [])
        if not msgs:
            row = Adw.ActionRow()
            row.set_title("No messages")
            self._msg_list.append(row)
            return
        for msg in msgs:
            self._msg_list.append(MessageRow(msg))

    def _filter_mail_message(self, row):
        if not isinstance(row, MessageRow):
            return True
        query = self._mail_search.get_text().strip().casefold()
        if not query:
            return True
        return any(query in str(row.msg.get(key, "")).casefold()
                   for key in ("subject", "from", "body", "date"))

    def _on_message_selected(self, lb, row):
        if row is None or not isinstance(row, MessageRow):
            return
        msg = row.msg
        self._current_msg = msg
        msg["read"] = True
        save_json(MESSAGES_FILE, self._messages)
        self._from_lbl.set_subtitle(msg.get("from", ""))
        self._date_lbl.set_subtitle(msg.get("date", ""))
        self._subj_lbl.set_subtitle(msg.get("subject", ""))
        self._security_lbl.set_subtitle("Signed message marker" if msg.get("gpg_signed") else "No signature marker")
        body = msg.get("body", "")
        self._body_tv.get_buffer().set_text(body)
        events = detect_events(body)
        self._cal_btn.set_visible(bool(events))
        self._event_lbl.set_subtitle(events[0] if events else "No event detected")
        if events:
            self._detected_events = events

    def _compose(self, *_):
        w = ComposeWindow(self._host, self._accounts)
        w.present()

    def _archive_message(self, *_):
        msg = self._current_msg
        if not msg or self._current_folder == "archive":
            return
        current = self._messages.setdefault(self._current_folder, [])
        try:
            current.remove(msg)
        except ValueError:
            return
        self._messages.setdefault("archive", []).append(msg)
        save_json(MESSAGES_FILE, self._messages)
        self._current_msg = None
        self._load_folder(self._current_folder)

    def _reply(self, *_):
        if not self._current_msg:
            return
        w = ComposeWindow(self._host, self._accounts, reply_to=self._current_msg)
        w.present()

    def _add_to_calendar(self, *_):
        dlg = Adw.MessageDialog.new(self._host)
        dlg.set_heading("Add to Calendar")
        events = getattr(self, "_detected_events", [])
        body = "Detected events:\n" + "\n".join(f"• {e}" for e in events[:5])
        dlg.set_body(body)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("add", "Add to Calendar")
        dlg.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        def resp(d, r):
            if r == "add":
                try:
                    subprocess.Popen(["bastille-calendar"])
                except Exception:
                    pass
        dlg.connect("response", resp)
        dlg.present()

    def _refresh(self, *_):
        try:
            r = subprocess.run(
                ["notmuch", "new"],
                capture_output=True, text=True, timeout=30)
            if r.returncode == 0:
                self._load_from_notmuch()
        except FileNotFoundError:
            pass

    def _load_from_notmuch(self):
        try:
            r = subprocess.run(
                ["notmuch", "search", "--format=json", "--output=messages",
                 "tag:inbox", "date:1w.."],
                capture_output=True, text=True, timeout=30)
            if r.returncode == 0:
                msg_ids = json.loads(r.stdout)
                msgs = []
                for mid in msg_ids[:50]:
                    show = subprocess.run(
                        ["notmuch", "show", "--format=json", mid],
                        capture_output=True, text=True, timeout=15)
                    if show.returncode == 0:
                        data = json.loads(show.stdout)
                        if data and data[0] and data[0][0]:
                            headers = data[0][0][0].get("headers", {})
                            body_parts = data[0][0][0].get("body", [{}])
                            body = body_parts[0].get("content", "") if body_parts else ""
                            msgs.append({
                                "from": headers.get("From", ""),
                                "subject": headers.get("Subject", ""),
                                "date": headers.get("Date", ""),
                                "body": body,
                                "read": False,
                            })
                self._messages["inbox"] = msgs
                save_json(MESSAGES_FILE, self._messages)
                self._load_folder("inbox")
        except Exception:
            pass

    def _get_disposable(self, *_):
        msg = Soup.Message.new("GET", f"{GUERRILLA_API}?f=get_email_address&lang=en")
        self._soup.send_and_read_async(msg, GLib.PRIORITY_DEFAULT, None, self._on_guerrilla_response)

    def _on_guerrilla_response(self, session, result):
        try:
            data_bytes = session.send_and_read_finish(result)
            data = json.loads(data_bytes.get_data().decode())
            email = data.get("email_addr", "")
            self._guerrilla_email = email
            GLib.idle_add(self._show_disposable_addr, email)
        except Exception as e:
            GLib.idle_add(self._show_disposable_err, str(e))

    def _show_disposable_addr(self, email):
        dlg = Adw.MessageDialog.new(self._host)
        dlg.set_heading("Disposable Address")
        dlg.set_body(f"Your temporary address:\n\n{email}\n\nMessages will appear in your inbox.")
        dlg.add_response("ok", "OK")
        dlg.present()
        return False

    def _show_disposable_err(self, err):
        dlg = Adw.MessageDialog.new(self._host)
        dlg.set_heading("Error")
        dlg.set_body(f"Could not get disposable address:\n{err}")
        dlg.add_response("ok", "OK")
        dlg.present()
        return False
class MessagesPage(Gtk.Box):
    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._host = host
        self._convs = load_json(CONV_FILE, {})
        self._pins = load_json(PINS_FILE, {})
        self._active_conv = None

        split = Adw.NavigationSplitView()
        split.set_min_sidebar_width(240)
        split.set_max_sidebar_width(300)

        # --- Sidebar ---
        sidebar_nav = Adw.NavigationPage()
        sidebar_nav.set_title("Messages")
        sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        hdr = Adw.HeaderBar()
        hdr.set_title_widget(Adw.WindowTitle.new("Messages", ""))
        new_btn = Gtk.Button()
        new_btn.set_icon_name("list-add-symbolic")
        new_btn.set_tooltip_text("New conversation")
        new_btn.connect("clicked", self._new_conv)
        hdr.pack_end(new_btn)
        sidebar_box.append(hdr)

        self._conversation_search = Gtk.SearchEntry()
        self._conversation_search.set_placeholder_text("Search conversations…")
        self._conversation_search.set_margin_start(10); self._conversation_search.set_margin_end(10)
        self._conversation_search.set_margin_top(6); self._conversation_search.set_margin_bottom(4)
        self._conversation_search.connect("search-changed", lambda *_: self._list.invalidate_filter())
        sidebar_box.append(self._conversation_search)

        filters = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        filters.set_margin_start(6); filters.set_margin_end(6); filters.set_margin_bottom(4)
        self._backend_filter = "All"
        self._filter_buttons = {}
        for backend in ("All", "Signal", "Session", "PGP"):
            button = Gtk.ToggleButton(label=backend)
            button.add_css_class("pill")
            button.connect("toggled", self._on_backend_filter, backend)
            self._filter_buttons[backend] = button
            filters.append(button)
        sidebar_box.append(filters)

        self._list = Gtk.ListBox()
        self._list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._list.add_css_class("navigation-sidebar")
        self._list.set_filter_func(self._filter_conversation)
        self._list.connect("row-selected", self._on_conv_selected)

        gesture = Gtk.GestureClick()
        gesture.set_button(3)
        gesture.connect("pressed", self._on_right_click)
        self._list.add_controller(gesture)

        scroll = Gtk.ScrolledWindow()
        scroll.set_child(self._list)
        scroll.set_vexpand(True)
        sidebar_box.append(scroll)
        sidebar_nav.set_child(sidebar_box)

        # --- Content ---
        self._content_nav = Adw.NavigationPage()
        self._content_nav.set_title("Chat")
        self._content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        self._chat_hdr = Adw.HeaderBar()
        self._chat_title = Adw.WindowTitle.new("Select a conversation", "")
        self._chat_hdr.set_title_widget(self._chat_title)
        self._content_box.append(self._chat_hdr)

        self._msg_scroll = Gtk.ScrolledWindow()
        self._msg_scroll.set_vexpand(True)
        self._msg_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._msg_box.set_margin_start(8)
        self._msg_box.set_margin_end(8)
        self._msg_box.set_margin_top(8)
        self._msg_box.set_margin_bottom(8)
        self._msg_scroll.set_child(self._msg_box)
        self._content_box.append(self._msg_scroll)

        # Compose bar
        compose = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        compose.set_margin_start(12)
        compose.set_margin_end(12)
        compose.set_margin_top(8)
        compose.set_margin_bottom(12)
        self._entry = Gtk.Entry()
        self._entry.set_hexpand(True)
        self._entry.set_placeholder_text("Message…")
        self._entry.connect("activate", self._send_message)
        send_btn = Gtk.Button()
        send_btn.set_icon_name("mail-send-symbolic")
        send_btn.add_css_class("suggested-action")
        send_btn.connect("clicked", self._send_message)
        compose.append(self._entry)
        compose.append(send_btn)
        self._content_box.append(compose)

        self._content_nav.set_child(self._content_box)

        split.set_sidebar(sidebar_nav)
        split.set_content(self._content_nav)
        self.append(split)

        self._host.add_action(self._parameter_action("set_pin", self._set_pin_dialog))
        self._host.add_action(self._parameter_action("remove_pin", self._remove_pin))
        self._host.add_action(self._parameter_action("delete_conv", self._delete_conv))
        self._filter_buttons["All"].set_active(True)
        self._populate_list()

    def _parameter_action(self, name, callback):
        action = Gio.SimpleAction.new_with_parameter(name, GLib.VariantType.new("s"))
        action.connect("activate", lambda _action, parameter: callback(parameter.get_string()))
        return action

    def _populate_list(self):
        while self._list.get_first_child():
            self._list.remove(self._list.get_first_child())
        for cid, cdata in self._convs.items():
            row = ConvRow(cid, cdata)
            self._list.append(row)

    def _on_backend_filter(self, button, backend):
        if not button.get_active():
            if self._backend_filter == backend:
                button.set_active(True)
            return
        self._backend_filter = backend
        for other in self._filter_buttons.values():
            if other is not button:
                other.set_active(False)
        self._list.invalidate_filter()

    def _filter_conversation(self, row):
        if not isinstance(row, ConvRow):
            return True
        backend = "PGP" if row.backend == "GPG" else row.backend
        if self._backend_filter != "All" and backend != self._backend_filter:
            return False
        query = self._conversation_search.get_text().strip().casefold()
        if not query:
            return True
        data = self._convs.get(row.conv_id, {})
        messages = data.get("messages", [])
        last = messages[-1].get("text", "") if messages else ""
        return query in str(data.get("name", row.conv_id)).casefold() or query in str(last).casefold()

    def _on_conv_selected(self, lb, row):
        if row is None or not isinstance(row, ConvRow):
            return
        cid = row.conv_id
        cdata = self._convs.get(cid, {})
        if cdata.get("pin_protected") and cid not in getattr(self, "_unlocked", set()):
            self._prompt_pin(cid, cdata)
            return
        self._open_conv(cid, cdata)

    def _prompt_pin(self, cid, cdata):
        dlg = Adw.MessageDialog.new(self._host)
        dlg.set_heading("PIN required")
        dlg.set_body(f'Enter the PIN to view "{cdata.get("name", cid)}".')
        entry = Gtk.PasswordEntry()
        entry.set_show_peek_icon(True)
        entry.set_placeholder_text("PIN")
        entry.set_margin_start(16); entry.set_margin_end(16)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Unlock")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        def resp(d, r):
            if r == "ok":
                entered = entry.get_text()
                stored = self._pins.get(cid)
                if stored is None or pin_hash(entered) == stored:
                    if not hasattr(self, "_unlocked"):
                        self._unlocked = set()
                    self._unlocked.add(cid)
                    self._open_conv(cid, cdata)
                else:
                    self._show_toast("Wrong PIN")
        dlg.connect("response", resp)
        dlg.present()

    def _open_conv(self, cid, cdata):
        self._active_conv = cid
        self._chat_title.set_title(cdata.get("name", cid))
        self._chat_title.set_subtitle(cdata.get("backend", "Signal"))
        while self._msg_box.get_first_child():
            self._msg_box.remove(self._msg_box.get_first_child())
        for msg in cdata.get("messages", []):
            bubble = MessageBubble(msg["text"], msg.get("sent", True), msg.get("time", ""))
            self._msg_box.append(bubble)
        GLib.idle_add(self._scroll_to_bottom)

    def _scroll_to_bottom(self):
        adj = self._msg_scroll.get_vadjustment()
        adj.set_value(adj.get_upper())
        return False

    def _send_message(self, *_):
        if not self._active_conv:
            return
        text = self._entry.get_text().strip()
        if not text:
            return
        cdata = self._convs[self._active_conv]
        backend = cdata.get("backend", "Signal")
        recipient = cdata.get("address", "")
        ok, err = send_via_backend(backend, recipient, text)
        now = datetime.datetime.now().strftime("%H:%M")
        msg = {"text": text, "sent": True, "time": now}
        cdata.setdefault("messages", []).append(msg)
        save_json(CONV_FILE, self._convs)
        bubble = MessageBubble(text, True, now)
        self._msg_box.append(bubble)
        self._entry.set_text("")
        GLib.idle_add(self._scroll_to_bottom)
        if not ok and err:
            self._show_toast(f"Send failed: {err}")

    def _on_right_click(self, gesture, n, x, y):
        row = self._list.get_row_at_y(int(y))
        if row is None or not isinstance(row, ConvRow):
            return
        menu = Gio.Menu()
        menu.append("Require PIN to view", f"win.set_pin::{row.conv_id}")
        menu.append("Remove PIN", f"win.remove_pin::{row.conv_id}")
        menu.append("Delete conversation", f"win.delete_conv::{row.conv_id}")
        popover = Gtk.PopoverMenu.new_from_model(menu)
        popover.set_parent(row)


        popover.popup()

    def _set_pin_dialog(self, cid):
        dlg = Adw.MessageDialog.new(self._host)
        dlg.set_heading("Set PIN")
        dlg.set_body("Set a PIN to protect this conversation.")
        entry = Gtk.PasswordEntry()
        entry.set_show_peek_icon(True)
        entry.set_placeholder_text("New PIN")
        entry.set_margin_start(16); entry.set_margin_end(16)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("set", "Set PIN")
        dlg.set_response_appearance("set", Adw.ResponseAppearance.SUGGESTED)
        def resp(d, r):
            if r == "set" and entry.get_text():
                self._convs[cid]["pin_protected"] = True
                self._pins[cid] = pin_hash(entry.get_text())
                save_json(CONV_FILE, self._convs)
                save_json(PINS_FILE, self._pins)
                self._populate_list()
                self._show_toast("PIN set")
        dlg.connect("response", resp)
        dlg.present()

    def _remove_pin(self, cid):
        if cid in self._convs:
            self._convs[cid]["pin_protected"] = False
        self._pins.pop(cid, None)
        save_json(CONV_FILE, self._convs)
        save_json(PINS_FILE, self._pins)
        self._populate_list()
        self._show_toast("PIN removed")

    def _delete_conv(self, cid):
        self._convs.pop(cid, None)
        save_json(CONV_FILE, self._convs)
        if self._active_conv == cid:
            self._active_conv = None
            self._chat_title.set_title("Select a conversation")
            self._chat_title.set_subtitle("")
            while self._msg_box.get_first_child():
                self._msg_box.remove(self._msg_box.get_first_child())
        self._populate_list()

    def _new_conv(self, *_):
        dlg = Adw.MessageDialog.new(self._host)
        dlg.set_heading("New conversation")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_start(16); box.set_margin_end(16)

        name_e = Gtk.Entry(); name_e.set_placeholder_text("Contact name")
        addr_e = Gtk.Entry(); addr_e.set_placeholder_text("Phone / Session ID / GPG fingerprint")

        backend_combo = Gtk.DropDown.new_from_strings(BACKENDS)

        box.append(name_e); box.append(addr_e); box.append(backend_combo)
        dlg.set_extra_child(box)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("add", "Add")
        dlg.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)

        def resp(d, r):
            if r == "add" and name_e.get_text():
                cid = name_e.get_text().lower().replace(" ", "_")
                backend = BACKENDS[backend_combo.get_selected()]
                self._convs[cid] = {
                    "name": name_e.get_text(),
                    "address": addr_e.get_text(),
                    "backend": backend,
                    "messages": [],
                }
                save_json(CONV_FILE, self._convs)
                self._populate_list()
        dlg.connect("response", resp)
        dlg.present()

    def _show_toast(self, msg):
        overlay = Adw.ToastOverlay()
        toast = Adw.Toast.new(msg)
        toast.set_timeout(3)
        # Find existing overlay or just use a simple dialog fallback
        print(f"[bastille-messages] {msg}")

class CommunicationsWindow(Adw.ApplicationWindow):
    """One window with Mail and Messages sections; each section keeps its own data store."""
    def __init__(self, app):
        super().__init__(application=app)
        self.add_css_class("bapp")
        self.add_css_class("b2")
        self.set_title("Communications")
        self.set_default_size(1120, 720)
        try:
            import sys as _sys
            _sys.path.insert(0, "/usr/local/lib/bastille-shell")
            import appstyle
            import bdesign
            appstyle.install()
            bdesign.apply(self)
            bdesign.enable_maximize(self)
        except Exception:
            pass

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        header = Adw.HeaderBar()
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                               transition_duration=160, vhomogeneous=False)
        switcher = Gtk.StackSwitcher()
        switcher.set_stack(self.stack)
        header.set_title_widget(switcher)
        root.append(header)

        self.mail_page = MailPage(self)
        self.messages_page = MessagesPage(self)
        self.stack.add_titled(self.mail_page, "mail", "Mail")
        self.stack.add_titled(self.messages_page, "messages", "Messages")
        root.append(self.stack)
        self.set_content(root)


class CommunicationsApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", self._on_activate)

    def _on_activate(self, app):
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        win = app.get_active_window() or CommunicationsWindow(app)
        win.present()


if __name__ == "__main__":
    sys.exit(CommunicationsApp().run(sys.argv))
