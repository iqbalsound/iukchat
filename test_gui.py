import os, tempfile, unittest
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["IUKCHAT_HOME"] = tempfile.mkdtemp()
from PySide6.QtCore import QUrl, QMimeData
from PySide6.QtWidgets import QApplication
import app, core
qt = QApplication.instance() or QApplication([])

class Relay:
    """In-memory stand-in for a relay."""
    def __init__(s, w): s.w = w
    def is_connected(s): return True
    def subscribe(s, *a, **k): pass
    def publish(s, topic, data, qos=1):
        s.w.inbox.put((topic, data))
        return type("I", (), {"wait_for_publish": lambda *a: None})()

class G(unittest.TestCase):
    def setUp(s):
        s.w = app.Chat()
        s.w.clients = [Relay(s.w)]
        s.w.add("room", core.new_room(s.w.me))
    def test_text_paste_send_copy(s):
        qt.clipboard().setText("hello")
        s.w.entry.paste_clipboard()
        s.w.send(); s.w.poll()
        s.w.log.selectAll(); s.w.copy_items()
        s.assertEqual(qt.clipboard().text(), "hello")
    def test_paste_file_sends(s):
        path, got = os.path.join(os.environ["IUKCHAT_HOME"], "a.txt"), []
        open(path, "w").write("x")
        md = QMimeData(); md.setUrls([QUrl.fromLocalFile(path)]); qt.clipboard().setMimeData(md)
        s.w.entry.on_files = got.extend
        s.w.entry.paste_clipboard()
        s.assertEqual([os.path.normpath(p) for p in got], [os.path.normpath(path)])
    def test_copy_file(s):
        s.w.show_line(s.w.room_name(), "file", "/tmp/a.txt")
        s.w.log.selectAll(); s.w.copy_items()
        s.assertEqual(qt.clipboard().mimeData().urls()[0].toLocalFile(), "/tmp/a.txt")
    def test_close_stays_and_exit(s):
        s.w.show(); s.w.close()
        s.assertFalse(s.w.quitting)
        s.assertEqual([a.text() for a in s.w.menu.actions()], ["Open IUKChat", "Exit"])
        s.w.quit_app()
        s.assertTrue(s.w.quitting)
    def test_themes(s):
        for name in app.THEMES:
            s.w.theme.setCurrentText(name)
            s.assertEqual(s.w.cfg["theme"], name)

class P(G):
    def test_members_and_picture(s):
        path = os.path.join(os.environ["IUKCHAT_HOME"], "p.png")
        app.icon("app").pixmap(64, 64).save(path)
        s.w.cfg.update(nick="Ali", pic=app.encode_picture(path))
        s.w.announce(); s.w.poll()
        s.assertIn("Ali (you)", s.w.members.item(0).text())
        s.assertIn("online, admin", s.w.members.item(0).text())
        s.w.announce(False); s.w.poll()
        s.assertIn("offline", s.w.members.item(0).text())

class V(unittest.TestCase):
    setUp = G.setUp
    def test_rooms_separate(s):
        first = s.w.room_name()
        s.w.entry.setText("one"); s.w.send(); s.w.poll()
        s.w.add("second", core.new_room(s.w.me))
        s.assertEqual(s.w.log.count(), 0)
        s.w.entry.setText("two"); s.w.send(); s.w.poll()
        s.assertEqual(s.w.log.count(), 1)
        s.w.rooms.setCurrentRow([s.w.rooms.item(i).text() for i in range(s.w.rooms.count())].index(first))
        s.assertEqual(s.w.log.item(0).data(app.Qt.UserRole + 1), "one")
    def test_file_menu(s):
        s.w.show_line(s.w.room_name(), "f", "/tmp/a.txt")
        s.assertIn("Open file location", [a.text() for a in s.w.build_menu(s.w.log.item(0)).actions()])
    def test_font(s):
        s.w.font_box.setCurrentText("20")
        s.assertIn("font-size:20px", s.w.styleSheet())
        s.assertEqual(app.Chat().font_box.currentText(), "20")
    def test_selection_contrast(s):
        for c in app.SELECT.values():
            lum = sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
                      for w, v in zip((.2126, .7152, .0722), (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))))
            s.assertGreaterEqual(1.05 / (lum + .05), 4.5, c)

class N(unittest.TestCase):
    setUp = G.setUp
    def test_chat_font_only(s):
        s.w.font_box.setCurrentText("22")
        s.assertIn("QListWidget#chat {font-size:22px}", s.w.styleSheet())
        s.assertIn("font-size:14px", s.w.styleSheet())
    def test_about_is_last(s):
        s.assertEqual(s.w.bar.actions()[-1].text(), "About")
    def test_alert_only_for_others(s):
        calls = []
        s.w.alert = lambda *a, **k: calls.append(1)
        s.w.entry.setText("hi 😊"); s.w.send(); s.w.poll()
        s.assertEqual(calls, [])
        friend = app.SigningKey.generate()
        room = s.w.current()
        theirs = core.join(friend, core.invite(s.w.me, room, bytes(friend.verify_key).hex()))
        s.w.inbox.put((s.w.topic(room), core.seal(friend, theirs, {"type": "text", "text": "yo", "name": "B"})))
        s.w.poll()
        s.assertEqual(calls, [1])
    def test_sounds(s):
        for name in app.SOUNDS:
            s.assertGreater(os.path.getsize(app.make_sound(name)), 1000)

class S(unittest.TestCase):
    setUp = G.setUp
    def test_own_message_right(s):
        s.w.entry.setText("mine"); s.w.send(); s.w.poll()
        s.assertTrue(s.w.log.item(0).data(app.Qt.UserRole + 2))
        s.assertTrue(s.w.log.item(0).text().startswith("You:"))
    def test_status_per_room(s):
        first = s.w.room_name()
        s.w.set_status("Busy"); s.w.poll()
        s.assertIn("busy", s.w.members.item(0).text())
        s.w.entry.setText("x"); s.w.send(); s.w.poll()
        s.assertIn("busy", s.w.members.item(0).text())
        s.w.add("other", core.new_room(s.w.me))
        s.assertEqual(s.w.status_box.currentText(), "Online")
        s.assertEqual(s.w.cfg["rooms"][first]["status"], "Busy")
        s.w.set_status("Offline"); s.w.poll()
        s.assertIn("offline", s.w.members.item(0).text())

class H(unittest.TestCase):
    setUp = G.setUp
    def test_history_survives_restart_per_room(s):
        first = s.w.room_name()
        s.w.entry.setText("keep me"); s.w.send(); s.w.poll()
        s.w.add("h2", core.new_room(s.w.me))
        second = s.w.room_name()
        s.w.entry.setText("other"); s.w.send(); s.w.poll()
        again = app.Chat()
        s.assertEqual([e[3] for e in again.history[first]], ["keep me"])
        s.assertEqual([e[3] for e in again.history[second]], ["other"])
        s.assertTrue(again.history[first][0][4])
        stored = again.history_file(first).read_bytes()
        s.assertNotIn(b"keep me", stored)
        again.history_file(first).write_bytes(stored + b"damaged\n")
        again.load_history(first)
        s.assertEqual(len(again.history[first]), 1)
        again.clear_history()
        s.assertNotIn(again.room_name(), app.Chat().history)
    def test_history_limit(s):
        for n in range(app.KEEP + 5):
            s.w.store(s.w.room_name(), [str(n), None, None, False, None])
        s.w.load_history(s.w.room_name())
        s.assertEqual(len(s.w.history[s.w.room_name()]), app.KEEP)

if __name__ == "__main__": unittest.main()
