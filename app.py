"""IUKChat desktop app (outbound connections only). SPDX-License-Identifier: MIT"""
import base64, hashlib, json, math, os, shutil, struct, subprocess, wave, sys, tempfile, threading, time, queue
from pathlib import Path
import paho.mqtt.client as mqtt
from nacl.signing import SigningKey
from nacl.secret import SecretBox
from PySide6.QtCore import Qt, QTimer, QUrl, QMimeData, QByteArray, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter, QAction, QKeySequence, QDesktopServices, QImage, QColor
from PySide6.QtCore import QBuffer
from PySide6.QtGui import QCursor, QShortcut
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import *
import core
try:
    import certifi
    CA = certifi.where()
except ImportError:
    CA = None
VERSION = "1.0.5"
KEEP = 500  # messages kept per room
STATUSES = {"Online": "#22c55e", "Busy": "#ef4444", "Away": "#f59e0b", "Offline": "#9ca3af"}
EMOJIS = "😀 😂 😊 😍 😘 😎 🤔 😅 😢 😭 😡 😴 👍 👎 👏 🙏 👌 ✌ 💪 🤝 ❤ 💔 🔥 ⭐ 🎉 🎂 🎁 ✅ ❌ ❓ 💡 📌 📎 📁 💻 📱 ☕ 🚀 ⏰ 👋".split()
SOUNDS = {"Chime": [(660, .12), (880, .18)], "Ping": [(1200, .15)], "Double beep": [(900, .08), (0, .06), (900, .08)]}
SELECT = {"Dark": "#2f63d6", "Light": "#2563eb", "Ocean": "#0b7268", "Purple": "#8b2fd9"}
SIZES = ["11", "12", "14", "16", "18", "20", "22"]
COLORS = ["#2563eb", "#16a34a", "#dc2626", "#9333ea", "#ea580c", "#0891b2"]
ABOUT = f"""<h3>IUKChat {VERSION}</h3><p>Encrypted group chat and file sharing.</p>
<p><b>Author:</b> Iqbal Uddin Khan<br>Assistant Professor, DIT, FEST, Hamdard University<br>
<a href="mailto:iqbalsound@yahoo.com">iqbalsound@yahoo.com</a><br>
<a href="https://github.com/iqbalsound/iukchat">github.com/iqbalsound/iukchat</a></p>
<p>MIT licence. Built with Python, Qt/PySide6 (LGPL-3.0), PyNaCl, paho-mqtt and certifi.<br>
Uses free public relays. Not independently security audited.</p>"""
HELP = """<b>Add a user to a group or room</b><ol><li>The user clicks Copy my ID and sends it to the admin.</li>
<li>The admin creates or selects the room, clicks Add user and pastes the ID.</li>
<li>The admin sends the copied join key back to that user.</li><li>The user clicks Join and pastes the key.</li></ol>"""

def avatar(name, pic="", color=0):
    pm = QPixmap()
    if pic and len(pic) < 40000 and pm.loadFromData(base64.b64decode(pic)):
        return QIcon(pm)
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(COLORS[int(color) % len(COLORS)]))
    p.drawEllipse(0, 0, 64, 64)
    f = p.font(); f.setPixelSize(32); p.setFont(f); p.setPen(QColor("white"))
    p.drawText(pm.rect(), Qt.AlignCenter, (name[:1] or "?").upper())
    p.end()
    return QIcon(pm)

def make_sound(name):
    path = os.path.join(tempfile.mkdtemp(), "alert.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
        for freq, secs in SOUNDS[name]:
            n = int(22050 * secs)
            w.writeframes(b"".join(struct.pack("<h", int(12000 * (1 - i / n) * math.sin(2 * math.pi * freq * i / 22050))) for i in range(n)))
    return path

def play_wav(path):
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        return
    for player in ("paplay", "pw-play", "aplay"):
        if shutil.which(player):
            subprocess.Popen([player, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    QApplication.beep()

def encode_picture(path):
    img = QImage(path)
    if img.isNull():
        raise ValueError("Not a readable picture")
    img = img.scaled(64, 64, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    img = img.copy((img.width() - 64) // 2, (img.height() - 64) // 2, 64, 64)
    buf = QBuffer(); buf.open(QBuffer.WriteOnly); img.save(buf, "JPG", 85)
    return base64.b64encode(bytes(buf.data())).decode()

BROKERS = [("broker.emqx.io", 8084), ("broker.hivemq.com", 8884), ("test.mosquitto.org", 8081)]
HOME = Path(os.environ.get("IUKCHAT_HOME", Path.home()))
CONF = HOME / ".iukchat.json"
THEMES = {  # background, panel, text, accent
    "Dark": ("#15171c", "#20242c", "#e8eaf0", "#4f8cff"),
    "Light": ("#f4f6fb", "#ffffff", "#1c2230", "#2563eb"),
    "Ocean": ("#08202b", "#0f3140", "#e0f4f8", "#19b5a5"),
    "Purple": ("#14102a", "#221a44", "#efe9ff", "#a855f7")}
ICONS = {
    "me": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M4 21c0-8 16-8 16 0", "how": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M9 9c0-4 7-3 5 1l-2 2v2 M12 17v.1", "info": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M12 11v6 M12 7v.1",
    "down": "M6 9l6 6 6-6",
    "app": "M4 4h16v12H9l-5 4z M8 9h8 M8 12h5", "new": "M12 5v14 M5 12h14",
    "join": "M14 4h6v16h-6 M4 12h11 M11 8l4 4-4 4", "add": "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M2 21c0-8 14-8 14 0 M19 8v6 M16 11h6",
    "file": "M6 3h9l4 4v14H6z M14 3v5h5", "id": "M3 5h18v14H3z M7 10h4 M7 14h10", "send": "M3 4l18 8-18 8 4-8z M7 12h14",
    "theme": "M12 3a9 9 0 1 0 0 18z M12 3a9 9 0 0 1 0 18", "exit": "M10 4H4v16h6 M9 12h11 M16 8l4 4-4 4"}

def icon(name, color="#4f8cff"):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="{ICONS[name]}"/></svg>'
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    return QIcon(pm)

def dot(color, base=None):
    """A status dot, alone or on the corner of an avatar."""
    pm = base.pixmap(64, 64) if base else QPixmap(64, 64)
    if not base:
        pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(*((40, 40, 24, 24) if base else (16, 16, 32, 32)))
    p.end()
    return QIcon(pm)

class Bubble(QStyledItemDelegate):
    """Shows your own messages on the right."""
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if index.data(Qt.UserRole + 2):
            option.decorationPosition = QStyleOptionViewItem.Right
            option.displayAlignment = Qt.AlignRight | Qt.AlignVCenter

class Input(QLineEdit):
    """Ctrl+V of copied files or images sends them; text pastes normally."""
    def __init__(self, on_files):
        super().__init__()
        self.on_files = on_files
    def paste_clipboard(self):
        md = QApplication.clipboard().mimeData()
        paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        if not paths and md.hasImage():
            path = os.path.join(tempfile.mkdtemp(), "pasted.png")
            QApplication.clipboard().image().save(path)
            paths = [path]
        if paths:
            self.on_files(paths)
        else:
            self.paste()
    def keyPressEvent(self, e):
        if e.matches(QKeySequence.Paste):
            self.paste_clipboard()
        else:
            super().keyPressEvent(e)

class Chat(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = json.loads(CONF.read_text()) if CONF.exists() else {"seed": os.urandom(32).hex(), "rooms": {}}
        self.me = SigningKey(bytes.fromhex(self.cfg["seed"]))
        self.my_id = bytes(self.me.verify_key).hex()
        self.inbox, self.seen, self.parts, self.clients, self.quitting = queue.Queue(), set(), {}, [], False
        self.setWindowTitle(f"IUKChat {VERSION}")
        self.resize(1000, 600)
        self.setWindowIcon(icon("app"))
        self.bar = self.addToolBar("Main")
        self.bar.setMovable(False)
        self.bar.setIconSize(QSize(22, 22))
        self.bar.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.actions_ = {}
        for key, label, fn in [("new", "New room", self.create), ("join", "Join", self.join_room),
                ("add", "Add user", self.add_user), ("file", "Send file", self.pick_file), ("id", "Copy my ID", self.copy_id)]:
            self.actions_[key] = self.bar.addAction(label, self.guard(fn))
        self.actions_["me"] = self.bar.addAction("My profile", self.guard(self.profile))
        self.actions_["how"] = self.bar.addAction("How to add", lambda: QMessageBox.information(self, "Add users", HELP))
        gap = QWidget()
        gap.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.bar.addWidget(gap)
        self.actions_["info"] = self.bar.addAction("About", lambda: QMessageBox.about(self, "About IUKChat", ABOUT))
        self.theme = QComboBox()
        self.theme.addItems(THEMES)
        self.font_box = QComboBox()
        self.font_box.addItems(SIZES)
        size = str(self.cfg.get("font", 14))
        self.font_box.setCurrentText(size if size in SIZES else "14")
        self.sound_box = QComboBox()
        self.sound_box.addItems([*SOUNDS, "Custom WAV...", "None"])
        saved = self.cfg.get("sound", "Chime")
        self.sound_box.setCurrentText(saved if saved in SOUNDS or saved == "None" else "Custom WAV...")
        self.sound_box.textActivated.connect(self.set_sound)
        self.last_sound = 0
        self.addToolBarBreak()
        view_bar = self.addToolBar("View")
        view_bar.setMovable(False)
        for label, box in (("Theme", self.theme), ("Chat font", self.font_box), ("Alert sound", self.sound_box)):
            box.setView(QListView())
            box.setMinimumWidth(110)
            view_bar.addWidget(QLabel(f" {label} "))
            view_bar.addWidget(box)
        self.rooms = QListWidget()
        self.rooms.addItems(list(self.cfg["rooms"]))
        self.rooms.setCurrentRow(0)
        self.log = QListWidget()
        self.log.setObjectName("chat")
        self.log.setItemDelegate(Bubble(self.log))
        self.log.setWordWrap(True)
        self.log.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.history, self.unread = {}, set()
        copy = QAction("Copy", self.log)
        copy.setShortcut(QKeySequence.Copy)
        copy.setShortcutContext(Qt.WidgetShortcut)
        copy.triggered.connect(self.copy_items)
        self.log.addAction(copy)
        self.log.setContextMenuPolicy(Qt.CustomContextMenu)
        self.log.customContextMenuRequested.connect(lambda _: self.item_menu(self.log.currentItem()))
        self.log.itemClicked.connect(lambda i: i.data(Qt.UserRole) and not QApplication.keyboardModifiers() and self.item_menu(i))
        self.log.itemDoubleClicked.connect(self.open_item)
        for keys, step in (("Ctrl++", 1), ("Ctrl+=", 1), ("Ctrl+-", -1)):
            QShortcut(QKeySequence(keys), self).activated.connect(lambda step=step: self.font_box.setCurrentIndex(
                max(0, min(len(SIZES) - 1, self.font_box.currentIndex() + step))))
        self.entry = Input(self.guard(self.send_paths))
        self.entry.setPlaceholderText("Type a message, or paste text / files with Ctrl+V")
        self.entry.returnPressed.connect(self.guard(self.send))
        self.send_btn = QPushButton("Send")
        self.send_btn.clicked.connect(self.guard(self.send))
        row, right, box = QHBoxLayout(), QVBoxLayout(), QWidget()
        emoji, grid_box, pop = QToolButton(), QWidget(), QMenu(self)
        grid = QGridLayout(grid_box)
        for n, e in enumerate(EMOJIS):
            b = QToolButton()
            b.setText(e)
            b.clicked.connect(lambda _=False, e=e: (self.entry.insert(e), pop.close(), self.entry.setFocus()))
            grid.addWidget(b, n // 8, n % 8)
        act = QWidgetAction(pop)
        act.setDefaultWidget(grid_box)
        pop.addAction(act)
        emoji.setText("😊")
        emoji.setToolTip("Insert emoji")
        emoji.setMenu(pop)
        emoji.setPopupMode(QToolButton.InstantPopup)
        row.addWidget(emoji)
        row.addWidget(self.entry)
        row.addWidget(self.send_btn)
        right.addWidget(self.log)
        right.addLayout(row)
        box.setLayout(right)
        split = QSplitter()
        split.addWidget(self.rooms)
        split.addWidget(box)
        self.members, self.live = QListWidget(), {}
        self.status_box = QComboBox()
        self.status_box.setView(QListView())
        for name, color in STATUSES.items():
            self.status_box.addItem(dot(color), name)
        self.status_box.textActivated.connect(self.set_status)
        side, col = QWidget(), QVBoxLayout()
        for w in (QLabel("My status in this room"), self.status_box, QLabel("Members"), self.members):
            col.addWidget(w)
        side.setLayout(col)
        split.addWidget(side)
        split.setSizes([170, 520, 220])
        self.rooms.currentRowChanged.connect(lambda _: self.switch_room())
        self.setCentralWidget(split)
        self.tray = QSystemTrayIcon(icon("app"), self)
        self.menu = QMenu()
        self.menu.addAction(icon("app"), "Open IUKChat", self.reveal)
        self.menu.addAction(icon("exit"), "Exit", self.quit_app)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda why: why == QSystemTrayIcon.Trigger and self.reveal())
        self.tray.show()
        self.theme.currentTextChanged.connect(self.apply_theme)
        self.font_box.currentTextChanged.connect(lambda _: self.apply_theme(self.theme.currentText()))
        self.theme.setCurrentText(self.cfg.get("theme", "Dark"))
        self.apply_theme(self.theme.currentText())
        for name in self.cfg["rooms"]:
            self.load_history(name)
        self.switch_room()
        clear = QAction("Clear history of this room", self.rooms)
        clear.triggered.connect(lambda: QMessageBox.question(self, "IUKChat", "Delete the saved history of this room?") == QMessageBox.Yes and self.clear_history())
        self.rooms.addAction(clear)
        self.rooms.setContextMenuPolicy(Qt.ActionsContextMenu)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(200)
        self.beat = QTimer(self)
        self.beat.timeout.connect(self.announce)

    def apply_theme(self, name):
        bg, panel, fg, accent = THEMES[name]
        sel, size = SELECT[name], int(self.font_box.currentText())
        arrow = os.path.join(tempfile.mkdtemp(), "down.png")
        icon("down", "#ffffff").pixmap(28, 28).save(arrow)
        arrow = arrow.replace(os.sep, "/")
        self.setStyleSheet(f"""QWidget {{background:{bg}; color:{fg}; font-size:14px}}
            QListWidget#chat {{font-size:{size}px}}
            QListWidget, QLineEdit, QComboBox {{background:{panel}; border:1px solid #66{accent[1:]}; border-radius:8px; padding:6px}}
            QListWidget::item {{padding:8px; border-radius:6px}} QListWidget::item:selected {{background:{sel}; color:white}}
            QComboBox QAbstractItemView {{background:{panel}; outline:0}} QComboBox QAbstractItemView::item {{padding:6px; color:{fg}}}
            QComboBox QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:hover {{background:{sel}; color:white}}
            QMenu {{background:{panel}; border:1px solid {accent}}} QMenu::item {{padding:6px 22px}} QMenu::item:selected {{background:{sel}; color:white}}
            QComboBox {{border-radius:16px; padding:2px 40px 2px 14px; min-height:28px}}
            QComboBox::drop-down {{subcontrol-origin:border; subcontrol-position:center right; width:30px; height:22px; right:5px; border:0; border-radius:11px; background:{sel}}}
            QComboBox::down-arrow {{image:url({arrow}); width:14px; height:14px}}
            QToolButton::menu-indicator {{image:none}}
            QToolBar {{border:0; spacing:8px; padding:6px}} QToolButton {{padding:4px 8px; border-radius:8px}}
            QToolButton:hover {{background:{panel}}} QPushButton {{background:{accent}; color:white; border-radius:8px; padding:8px 18px}}""")
        for key, a in self.actions_.items():
            a.setIcon(icon(key, accent))
        self.send_btn.setIcon(icon("send", "#ffffff"))
        for i in range(self.theme.count()):
            self.theme.setItemIcon(i, icon("theme", THEMES[self.theme.itemText(i)][3]))
        for i in range(self.rooms.count()):
            self.rooms.item(i).setIcon(icon("app", accent))
        self.cfg["theme"], self.cfg["font"] = name, size
        self.menu.setStyleSheet(self.styleSheet())
        self.save()

    def save(self):
        with open(os.open(CONF, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(self.cfg, f)

    def topic(self, r): return core.topic_of(bytes.fromhex(r["key"]))

    def connect_relays(self):
        def on_connect(c, *a):
            for r in list(self.cfg["rooms"].values()):
                c.subscribe(self.topic(r), qos=1)
        for host, port in BROKERS:
            v = (mqtt.CallbackAPIVersion.VERSION2,) if hasattr(mqtt, "CallbackAPIVersion") else ()
            c = mqtt.Client(*v, transport="websockets")
            c.tls_set(ca_certs=CA)
            c.on_connect = on_connect
            c.on_message = lambda c, u, m: self.inbox.put((m.topic, m.payload))
            c.connect_async(host, port)
            c.loop_start()
            self.clients.append(c)

    def announce(self, online=True):
        for r in list(self.cfg["rooms"].values()):
            try:
                status = r.get("status", "Online") if online else "Offline"
                self.publish(r, {"type": "presence", "online": status != "Offline", "status": status, "pic": self.cfg.get("pic", ""), "color": self.cfg.get("color", 0)})
            except Exception:
                pass

    def note_member(self, room_name, sender, m):
        name = str(m.get("name", "user"))[:40]
        known = self.cfg["rooms"][room_name].setdefault("members", {})
        if known.get(sender) != name:
            known[sender] = name
            self.save()
        old = self.live.get((room_name, sender), {})
        status = old.get("status", "Online")
        if m.get("type") == "presence":
            status = m.get("status") if m.get("status") in STATUSES else ("Online" if m.get("online", True) else "Offline")
        self.live[(room_name, sender)] = {"pic": m.get("pic", old.get("pic", "")), "color": m.get("color", old.get("color", 0)),
                                          "status": status, "seen": time.time()}
        self.show_members()

    def set_status(self, status):
        if self.room_name():
            self.current()["status"] = status
            self.save()
            self.announce()

    def show_members(self):
        self.members.clear()
        item = self.rooms.currentItem()
        if not item:
            return
        room = self.cfg["rooms"][item.text()]
        for uid, name in room.get("members", {}).items():
            i = self.live.get((item.text(), uid), {})
            status = i.get("status", "Online") if time.time() - i.get("seen", 0) < 60 else "Offline"
            state = status.lower()
            role = ", admin" if uid == room["admin"] else ""
            you = " (you)" if uid == self.my_id else ""
            self.members.addItem(QListWidgetItem(dot(STATUSES[status], avatar(name, i.get("pic", ""), i.get("color", 0))),
                                                 f"{name}{you}\n{state}{role}, {uid[:6]}"))

    def profile(self):
        d, pic = QDialog(self), [self.cfg.get("pic", ""), self.cfg.get("color", 0)]
        d.setWindowTitle("My profile")
        name, view = QLineEdit(self.cfg.get("nick", "")), QLabel()
        name.setMaxLength(40)
        def refresh():
            view.setPixmap(avatar(name.text(), *pic).pixmap(64, 64))
        def choose():
            path = QFileDialog.getOpenFileName(d, "Picture", "", "Images (*.png *.jpg *.jpeg)")[0]
            if path:
                pic[0] = encode_picture(path); refresh()
        def next_avatar():
            pic[0], pic[1] = "", (pic[1] + 1) % len(COLORS); refresh()
        lay = QVBoxLayout(d)
        for w in (view, QLabel("Display name"), name):
            lay.addWidget(w)
        for label, fn in (("Choose picture", self.guard(choose)), ("Use avatar / next colour", next_avatar), ("Save", d.accept)):
            b = QPushButton(label); b.clicked.connect(fn); lay.addWidget(b)
        name.textChanged.connect(lambda _: refresh())
        refresh()
        if d.exec():
            self.cfg.update(nick=name.text().strip() or "user", pic=pic[0], color=pic[1])
            self.save()
            self.announce()

    def set_sound(self, name):
        if name == "Custom WAV...":
            name = QFileDialog.getOpenFileName(self, "Alert sound", "", "WAV sound (*.wav)")[0]
            if not name:
                return
        self.cfg["sound"] = name
        self.save()
        self.alert(force=True)

    def alert(self, force=False):
        name = self.cfg.get("sound", "Chime")
        if name == "None" or (not force and time.time() - self.last_sound < 1):
            return
        self.last_sound = time.time()
        try:
            play_wav(make_sound(name) if name in SOUNDS else name)
        except Exception:
            QApplication.beep()

    def guard(self, fn):
        def run(*args):
            try:
                fn(*[a for a in args if isinstance(a, list)])
            except Exception as e:
                QMessageBox.warning(self, "IUKChat", str(e) or "Invalid input")
        return run

    def ask(self, label):
        text, ok = QInputDialog.getText(self, "IUKChat", label)
        return text.strip() if ok else ""

    def current(self):
        item = self.rooms.currentItem()
        if not item:
            raise ValueError("Create or select a room first")
        return self.cfg["rooms"][item.text()]

    def add(self, name, room):
        while name in self.cfg["rooms"]:
            name += "+"
        self.cfg["rooms"][name] = room
        self.save()
        self.load_history(name)
        self.rooms.addItem(name)
        self.rooms.setCurrentRow(self.rooms.count() - 1)
        self.apply_theme(self.theme.currentText())
        for c in self.clients:
            c.subscribe(self.topic(room), qos=1)

    def create(self):
        name = self.ask("Room or group name:")
        if name:
            self.add(name, core.new_room(self.me))

    def join_room(self):
        code = self.ask("Join key from the admin:")
        name = code and self.ask("Name for this room:")
        if name:
            self.add(name, core.join(self.me, code))

    def copy_id(self):
        QApplication.clipboard().setText(self.my_id)
        self.statusBar().showMessage("Your ID was copied", 4000)

    def add_user(self):
        room = self.current()
        user = self.ask("User's ID:")
        if user:
            QApplication.clipboard().setText(core.invite(self.me, room, user))
            QMessageBox.information(self, "IUKChat", "Join key copied. Send it to that user.")

    def publish(self, room, msg):
        packet = core.seal(self.me, room, {**msg, "name": self.cfg.get("nick", "user")})
        live = [c for c in self.clients if c.is_connected()]
        if not live:
            raise ConnectionError("Not connected to any relay")
        return [c.publish(self.topic(room), packet, qos=1) for c in live]

    def send(self):
        room, text = self.current(), self.entry.text().strip()
        if text:
            self.publish(room, {"type": "text", "text": text})
            self.entry.clear()

    def pick_file(self):
        self.current()
        paths = QFileDialog.getOpenFileNames(self, "Send files")[0]
        if paths:
            self.send_paths(paths)

    def send_paths(self, paths):
        room = self.current()
        jobs = [(p, list(core.file_messages(p))) for p in paths]
        name = self.room_name()
        def work():
            for path, msgs in jobs:
                try:
                    for m in msgs:
                        for info in self.publish(room, m):
                            info.wait_for_publish(10)
                        time.sleep(0.2)
                    self.inbox.put((None, (name, f"Sent {os.path.basename(path)}", path)))
                except Exception as e:
                    self.inbox.put((None, (name, f"Sending {os.path.basename(path)} failed: {e}")))
        threading.Thread(target=work, daemon=True).start()

    def room_name(self):
        item = self.rooms.currentItem()
        return item.text() if item else None

    def history_file(self, name):
        return HOME / ".iukchat_history" / hashlib.sha256(bytes.fromhex(self.cfg["rooms"][name]["key"])).hexdigest()

    def history_box(self):
        return SecretBox(hashlib.sha256(b"history" + bytes.fromhex(self.cfg["seed"])).digest())

    def store(self, name, record):
        path = self.history_file(name)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        line = base64.b64encode(self.history_box().encrypt(json.dumps(record).encode()))
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "ab") as f:
            f.write(line + b"\n")

    def load_history(self, name):
        path = self.history_file(name)
        if not path.exists():
            return
        lines = path.read_bytes().splitlines()
        if len(lines) > KEEP:
            lines = lines[-KEEP:]
            path.write_bytes(b"\n".join(lines) + b"\n")
        entries = []
        for line in lines:
            try:
                text, file, raw, mine, face = json.loads(self.history_box().decrypt(base64.b64decode(line)))
                entries.append((text, file, avatar(*face) if face else None, raw, mine))
            except Exception:
                pass  # skip a damaged line
        self.history[name] = entries

    def clear_history(self):
        name = self.room_name()
        if name:
            self.history_file(name).unlink(missing_ok=True)
            self.history.pop(name, None)
            self.log.clear()

    def show_line(self, room, text, path=None, pic=None, raw=None, mine=False, face=None):
        text = f"{text}\n{time.strftime('%d %b %H:%M')}"
        try:
            self.store(room, [text, path, raw, mine, face])
        except OSError:
            self.statusBar().showMessage("Could not save chat history", 5000)
        entry = (text, path, pic, raw, mine)
        self.history.setdefault(room, []).append(entry)
        if room == self.room_name():
            self.add_item(*entry)
        else:
            self.unread.add(room)
            self.mark_unread()

    def add_item(self, text, path, pic, raw, mine=False):
        item = QListWidgetItem(pic or icon("file" if path else "app", THEMES[self.theme.currentText()][3]), text)
        item.setData(Qt.UserRole, path)
        item.setData(Qt.UserRole + 1, raw)
        item.setData(Qt.UserRole + 2, mine)
        self.log.addItem(item)
        self.log.scrollToBottom()

    def mark_unread(self):
        for i in range(self.rooms.count()):
            item = self.rooms.item(i)
            f = item.font(); f.setBold(item.text() in self.unread); item.setFont(f)

    def switch_room(self):
        room = self.cfg["rooms"].get(self.room_name(), {})
        self.status_box.setCurrentText(room.get("status", "Online"))
        self.log.clear()
        for entry in self.history.get(self.room_name(), []):
            self.add_item(*entry)
        self.unread.discard(self.room_name())
        self.mark_unread()
        self.show_members()

    def copy_items(self):
        items = self.log.selectedItems()
        if not items:
            return
        md = QMimeData()
        paths = [i.data(Qt.UserRole) for i in items if i.data(Qt.UserRole)]
        if paths:
            md.setUrls([QUrl.fromLocalFile(p) for p in paths])
        md.setText("\n".join(i.data(Qt.UserRole + 1) or i.text() for i in items))
        QApplication.clipboard().setMimeData(md)

    def build_menu(self, item):
        menu = QMenu(self)
        menu.addAction("Copy", self.copy_items)
        if item.data(Qt.UserRole):
            menu.addAction(icon("file"), "Open file location", lambda: self.open_item(item))
        return menu

    def item_menu(self, item):
        if item:
            self.build_menu(item).exec(QCursor.pos())

    def open_item(self, item):
        path = item.data(Qt.UserRole)
        if not path:
            return
        if not os.path.exists(path):
            QMessageBox.warning(self, "IUKChat", "The file was moved or deleted")
        elif sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def poll(self):
        while not self.inbox.empty():
            t, payload = self.inbox.get()
            if t is None:
                self.show_line(*payload, mine=True)
                continue
            for name, r in self.cfg["rooms"].items():
                got = t == self.topic(r) and core.unseal(r, payload, self.seen)
                if not got:
                    continue
                sender, m = got
                self.note_member(name, sender, m)
                if m.get("type") == "presence":
                    continue
                who = "You" if sender == self.my_id else f"{str(m.get('name', 'user'))[:40]} ({sender[:6]})"
                info = self.live.get((name, sender), {})
                spec = [str(m.get("name", "user"))[:40], info.get("pic", ""), info.get("color", 0)]
                face = avatar(*spec)
                if m["type"] == "text":
                    self.show_line(name, f"{who}: {m['text']}", pic=face, raw=m["text"], mine=sender == self.my_id, face=spec)
                elif sender != self.my_id:
                    path = core.receive_chunk(self.parts, sender, m, str(HOME / "IUKChat"))
                    if not path:
                        continue
                    self.show_line(name, f"{who} sent {os.path.basename(path)}", path)
                else:
                    continue
                if sender != self.my_id and r.get("status") != "Busy":
                    self.alert()
                if sender != self.my_id and not self.isVisible():
                    self.tray.showMessage("IUKChat", f"New message in {name}", icon("app"))
        self.statusBar().showMessage(f"Relays connected: {sum(c.is_connected() for c in self.clients)}/{len(self.clients)}")

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        self.announce(False)
        time.sleep(0.3)
        self.quitting = True
        self.tray.hide()
        QApplication.quit()

    def closeEvent(self, e):
        if self.quitting:
            return e.accept()
        e.ignore()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
        else:
            self.showMinimized()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        os.environ["LD_LIBRARY_PATH"] = os.environ.get("LD_LIBRARY_PATH_ORIG", "")
        for var in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
            os.environ.pop(var, None)
    app.setQuitOnLastWindowClosed(False)
    w = Chat()
    w.connect_relays()
    QTimer.singleShot(3000, w.announce)
    w.beat.start(20000)
    if not w.cfg.get("nick"):
        QTimer.singleShot(0, w.profile)
    w.show()
    sys.exit(app.exec())
