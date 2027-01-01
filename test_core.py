import os, tempfile, unittest
from nacl.signing import SigningKey
import core

def uid(k): return bytes(k.verify_key).hex()

class T(unittest.TestCase):
    def setUp(s):
        s.admin, s.user, s.other = (SigningKey.generate() for _ in range(3))
        s.room = core.new_room(s.admin)
        s.code = core.invite(s.admin, s.room, uid(s.user))
        s.joined = core.join(s.user, s.code)
    def msg(s): return core.seal(s.user, s.joined, {"type": "text", "text": "secret"})
    def test_both_directions(s):
        self = s
        self.assertEqual(core.unseal(s.room, s.msg(), set())[1]["text"], "secret")
        p = core.seal(s.admin, s.room, {"type": "text", "text": "hi"})
        self.assertEqual(core.unseal(s.joined, p, set())[0], uid(s.admin))
    def test_encrypted(s): s.assertNotIn(b"secret", s.msg())
    def test_only_admin_invites(s):
        with s.assertRaises(PermissionError): core.invite(s.user, s.joined, uid(s.other))
    def test_stolen_key_useless(s):
        with s.assertRaises(Exception): core.join(s.other, s.code)
    def test_uninvited_sender_rejected(s):
        fake = {**s.joined}
        s.assertIsNone(core.unseal(s.room, core.seal(s.other, fake, {"type": "text"}), set()))
    def test_tamper_replay_stale(s):
        p, seen = s.msg(), set()
        s.assertIsNone(core.unseal(s.room, p[:-1] + bytes([p[-1] ^ 1]), set()))
        s.assertIsNotNone(core.unseal(s.room, p, seen))
        s.assertIsNone(core.unseal(s.room, p, seen))
        s.assertIsNone(core.unseal(s.room, p, set(), max_age=-1))
    def test_other_room(s):
        s.assertIsNone(core.unseal(core.new_room(s.admin), s.msg(), set()))
    def test_file_roundtrip_and_safe_name(s):
        with tempfile.TemporaryDirectory() as d:
            src, data = os.path.join(d, "a.bin"), os.urandom(core.CHUNK * 2 + 7)
            open(src, "wb").write(data)
            parts, out = {}, None
            for m in core.file_messages(src):
                got = core.unseal(s.room, core.seal(s.user, s.joined, m), set())
                got[1]["file"] = "../../evil.bin"
                out = core.receive_chunk(parts, *got, os.path.join(d, "in"))
            s.assertEqual(out, os.path.join(d, "in", "evil.bin"))
            s.assertEqual(open(out, "rb").read(), data)
    def test_size_limit(s):
        with tempfile.NamedTemporaryFile() as f:
            f.truncate(core.MAX_FILE + 1)
            with s.assertRaises(ValueError): list(core.file_messages(f.name))

if __name__ == "__main__": unittest.main()
