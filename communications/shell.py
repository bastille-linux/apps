# Shell for the unified Communications window. Combined with mail/main.py and
# messages/main.py by tools/build_comms.py — edit here, then rebuild.
APP_ID = "org.bastilleos.Communications"

COMMS_CSS = """
.cm-seg { background: @s2; border: 1px solid @b; border-radius: 7px; padding: 2px; }
.cm-btn { padding: 3px 14px; border-radius: 5px; font-size: 12px; color: @tm; background: transparent; border: none; box-shadow: none; background-image: none; min-height: 0; font-weight: 500; }
.cm-btn:hover { color: @tp; }
.cm-btn.active { background: @s0; color: @tp; }
.cm-count { background: @ac; color: #fff; font-size: 9px; font-weight: 700; padding: 0 5px; border-radius: 8px; }
"""


class CommunicationsWindow(Adw.ApplicationWindow):
    def __init__(self, app, start="mail"):
        super().__init__(application=app)
        self.add_css_class("b-win")
        self.set_title("Communications")
        self.set_default_size(1024, 680)
        self.set_decorated(False)
        b_css(COMMS_CSS)
        self._pages = {}
        self._views = {}
        root = b_box("v", 0)
        self.set_content(root)

        seg = b_box("h", 2, "cm-seg")
        self._btns = {}
        for key, label, icon in (("mail", "Mail", "mail"), ("messages", "Messages", "send")):
            b = Gtk.Button(); b.add_css_class("cm-btn"); b.set_has_frame(False)
            row = b_box("h", 6); row.append(b_icon(icon, 13, "tm")); row.append(Gtk.Label(label=label))
            cnt = Gtk.Label(); cnt.add_css_class("cm-count"); cnt.set_visible(False); row.append(cnt)
            b.set_child(row)
            b.connect("clicked", lambda *_a, k=key: self.show_page(k))
            seg.append(b)
            self._btns[key] = (b, cnt)
        self._action = Gtk.Box()
        self._tb = b_titlebar(self, "", end_widgets=[self._action])
        cb = self._tb.get_child()
        seg.set_halign(Gtk.Align.CENTER)
        cb.set_center_widget(seg)
        root.append(self._tb)

        self._stack = Gtk.Stack(); self._stack.set_vexpand(True); self._stack.set_hexpand(True)
        root.append(self._stack)
        for key, cls in (("mail", MAIL["MailWindow"]), ("messages", MSG["MessagesWindow"])):
            w = cls(app, embedded=True)
            w._host = self
            widget = w.embed_widget
            w.set_content(None)
            self._views[key] = w
            self._stack.add_named(widget, key)
        self._badges()
        GLib.timeout_add_seconds(30, lambda: (self._badges(), True)[1])
        self.show_page(start)

    def show_page(self, key):
        self._stack.set_visible_child_name(key)
        for k, (b, _c) in self._btns.items():
            (b.add_css_class if k == key else b.remove_css_class)("active")
        while self._action.get_first_child():
            self._action.remove(self._action.get_first_child())
        label, icon = ("Compose", None) if key == "mail" else ("New", "plus")
        self._action.append(b_button(label, icon=icon, kind="primary", on_click=self._views[key].primary, size=12))
        self._badges()

    def _badges(self):
        try:
            mail = self._views["mail"]
            n = sum(1 for m in mail._messages.get("inbox", []) if not m.get("read"))
            msgs = self._views["messages"]
            u = sum(int(c.get("unread", 0)) for c in msgs._convs.values())
        except Exception:
            n = u = 0
        for key, count in (("mail", n), ("messages", u)):
            cnt = self._btns[key][1]
            cnt.set_text(str(count)); cnt.set_visible(count > 0)
        return True


class CommunicationsApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", lambda a: (a.get_active_window() or CommunicationsWindow(a, "messages" if "messages" in sys.argv[1:] else "mail")).present())


if __name__ == "__main__":
    b_install_theme()
    sys.exit(CommunicationsApp().run([sys.argv[0]]))
