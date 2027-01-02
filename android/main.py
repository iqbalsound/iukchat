"""IUKChat for Android (text chat). SPDX-License-Identifier: MIT"""
import json, os, queue
import certifi
import paho.mqtt.client as mqtt
from nacl.signing import SigningKey
from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
import core

BROKERS = [("broker.emqx.io", 8084), ("broker.hivemq.com", 8884), ("test.mosquitto.org", 8081)]

def row(*widgets):
    box = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(4))
    for w in widgets:
        box.add_widget(w)
    return box

def button(text, fn, **kw):
    return Button(text=text, on_release=lambda _: fn(), **kw)

class IUKChat(App):
    def build(self):
        self.path = os.path.join(self.user_data_dir, "iukchat.json")
        if os.path.exists(self.path):
            with open(self.path) as f:
                self.cfg = json.load(f)
        else:
            self.cfg = {"seed": os.urandom(32).hex(), "rooms": {}}
        self.me = SigningKey(bytes.fromhex(self.cfg["seed"]))
        self.inbox, self.seen, self.log, self.clients = queue.Queue(), set(), {}, []
        Window.softinput_mode = "below_target"

        root = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(4))
        self.rooms = Spinner(text=next(iter(self.cfg["rooms"]), "No room"), values=list(self.cfg["rooms"]))
        self.rooms.bind(text=lambda *_: self.refresh())
        self.status = Label(size_hint_y=None, height=dp(24))
        self.view = Label(size_hint_y=None, halign="left", valign="top", font_size=sp(16))
        self.view.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                       texture_size=lambda w, s: setattr(w, "height", s[1]))
        scroll = ScrollView()
        scroll.add_widget(self.view)
        self.entry = TextInput(hint_text="Message", multiline=False)
        self.entry.bind(on_text_validate=lambda _: self.send())
        root.add_widget(row(self.rooms, button("Name", self.set_name, size_hint_x=.4)))
        root.add_widget(row(button("New room", self.create), button("Join", self.join),
                            button("Add user", self.add_user), button("My ID", self.copy_id)))
        root.add_widget(self.status)
        root.add_widget(scroll)
        root.add_widget(row(self.entry, button("Send", self.send, size_hint_x=.25)))

        for host, port in BROKERS:
            v = (mqtt.CallbackAPIVersion.VERSION2,) if hasattr(mqtt, "CallbackAPIVersion") else ()
            c = mqtt.Client(*v, transport="websockets")
            c.tls_set(ca_certs=certifi.where())
            c.on_connect = self.on_connect
            c.on_message = lambda c, u, m: self.inbox.put((m.topic, m.payload))
            c.connect_async(host, port)
            c.loop_start()
            self.clients.append(c)
        Clock.schedule_interval(lambda _: self.poll(), 0.2)
        Clock.schedule_interval(lambda _: self.announce(), 20)
        return root

    def save(self):
        with open(self.path, "w") as f:
            json.dump(self.cfg, f)

    def topic(self, room):
        return core.topic_of(bytes.fromhex(room["key"]))

    def on_connect(self, client, *_):
        for room in list(self.cfg["rooms"].values()):
            client.subscribe(self.topic(room), qos=1)

    def publish(self, room, msg):
        packet = core.seal(self.me, room, {**msg, "name": self.cfg.get("nick", "user")})
        live = [c for c in self.clients if c.is_connected()]
        for c in live:
            c.publish(self.topic(room), packet, qos=1)
        return bool(live)

    def announce(self):
        for room in self.cfg["rooms"].values():
            self.publish(room, {"type": "presence", "online": True, "status": "Online"})

    def say(self, text, name=None):
        self.log.setdefault(name or self.rooms.text, []).append(text)
        self.refresh()

    def refresh(self):
        self.view.text = "\n\n".join(self.log.get(self.rooms.text, [])[-200:])

    def info(self, text):
        Popup(title="IUKChat", size_hint=(.9, .4),
              content=Label(text=text, text_size=(Window.width * .8, None), halign="center")).open()

    def ask(self, title, done):
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        field = TextInput(multiline=False)
        pop = Popup(title=title, content=box, size_hint=(.95, None), height=dp(220), pos_hint={"top": .95})
        def ok():
            pop.dismiss()
            if field.text.strip():
                try:
                    done(field.text.strip())
                except Exception as e:
                    self.info(str(e) or "Invalid input")
        box.add_widget(row(field, button("Paste", lambda: setattr(field, "text", Clipboard.paste().strip()), size_hint_x=.3)))
        box.add_widget(row(button("Cancel", pop.dismiss), button("OK", ok)))
        pop.open()

    def add_room(self, name, room):
        while name in self.cfg["rooms"]:
            name += "+"
        self.cfg["rooms"][name] = room
        self.save()
        self.rooms.values = list(self.cfg["rooms"])
        self.rooms.text = name
        for c in self.clients:
            c.subscribe(self.topic(room), qos=1)

    def create(self):
        self.ask("Room name", lambda name: self.add_room(name, core.new_room(self.me)))

    def join(self):
        def with_key(code):
            room = core.join(self.me, code)
            Clock.schedule_once(lambda _: self.ask("Name for this room", lambda n: self.add_room(n, room)), .2)
        self.ask("Join key from the admin", with_key)

    def add_user(self):
        room = self.cfg["rooms"].get(self.rooms.text)
        if not room:
            return self.info("Create or select a room first")
        def done(user):
            Clipboard.copy(core.invite(self.me, room, user))
            self.info("Join key copied. Send it to that user.")
        self.ask("User's ID", done)

    def copy_id(self):
        Clipboard.copy(bytes(self.me.verify_key).hex())
        self.info("Your ID was copied")

    def set_name(self):
        def done(name):
            self.cfg["nick"] = name[:40]
            self.save()
        self.ask("Display name", done)

    def send(self):
        room, text = self.cfg["rooms"].get(self.rooms.text), self.entry.text.strip()
        if not room or not text:
            return
        if self.publish(room, {"type": "text", "text": text}):
            self.entry.text = ""
        else:
            self.info("Not connected to any relay")

    def poll(self):
        while not self.inbox.empty():
            topic, payload = self.inbox.get()
            for name, room in self.cfg["rooms"].items():
                got = topic == self.topic(room) and core.unseal(room, payload, self.seen)
                if not got:
                    continue
                sender, m = got
                who = "You" if sender == bytes(self.me.verify_key).hex() else f"{str(m.get('name', 'user'))[:40]} ({sender[:6]})"
                if m.get("type") == "text":
                    self.say(f"{who}: {m.get('text', '')}", name)
                elif m.get("type") == "file" and m.get("i") == 0 and who != "You":
                    self.say(f"{who} sent a file. Open it on a desktop.", name)
        self.status.text = f"Relays connected: {sum(c.is_connected() for c in self.clients)}/{len(self.clients)}"

    def on_pause(self):
        return True

if __name__ == "__main__":
    IUKChat().run()
