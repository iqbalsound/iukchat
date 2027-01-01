"""IUKChat core: identity, admin-issued join keys, encryption. SPDX-License-Identifier: MIT"""
import base64, hashlib, json, os, time, uuid
from nacl.public import SealedBox
from nacl.secret import SecretBox
from nacl.signing import SigningKey, VerifyKey

def topic_of(key): return "iukchat/v1/" + hashlib.sha256(key).hexdigest()

def new_room(me):
    key = os.urandom(32)
    return make_room(me, key, bytes(me.verify_key), me.sign(b"member" + topic_of(key).encode() + bytes(me.verify_key)).signature)

def make_room(me, key, admin, cert):
    return {"key": key.hex(), "admin": admin.hex(), "cert": cert.hex()}

def invite(me, room, user_id):
    """Admin only. The result works only for the owner of user_id."""
    if bytes(me.verify_key).hex() != room["admin"]:
        raise PermissionError("Only the room admin can issue join keys")
    user = VerifyKey(bytes.fromhex(user_id.strip()))
    key = bytes.fromhex(room["key"])
    cert = me.sign(b"member" + topic_of(key).encode() + bytes(user)).signature
    sealed = SealedBox(user.to_curve25519_public_key()).encrypt(key + cert)
    return base64.urlsafe_b64encode(bytes(me.verify_key) + sealed).decode()

def join(me, code):
    raw = base64.urlsafe_b64decode(code.strip())
    admin, sealed = raw[:32], raw[32:]
    plain = SealedBox(me.to_curve25519_private_key()).decrypt(sealed)
    key, cert = plain[:32], plain[32:]
    VerifyKey(admin).verify(b"member" + topic_of(key).encode() + bytes(me.verify_key), cert)
    return make_room(me, key, admin, cert)

def seal(me, room, msg):
    key = bytes.fromhex(room["key"])
    body = json.dumps({**msg, "id": uuid.uuid4().hex, "ts": time.time()}).encode()
    sig = me.sign(topic_of(key).encode() + body).signature
    return SecretBox(key).encrypt(bytes(me.verify_key) + bytes.fromhex(room["cert"]) + sig + body)

def unseal(room, packet, seen, max_age=600):
    """Return (sender_id, message), or None for forged, stale or repeated packets."""
    try:
        key = bytes.fromhex(room["key"])
        p = SecretBox(key).decrypt(packet)
        sender, cert, sig, body = p[:32], p[32:96], p[96:160], p[160:]
        topic = topic_of(key).encode()
        VerifyKey(bytes.fromhex(room["admin"])).verify(b"member" + topic + sender, cert)
        VerifyKey(sender).verify(topic + body, sig)
        msg = json.loads(body)
        if msg["id"] in seen or abs(time.time() - msg["ts"]) > max_age:
            return None
        seen.add(msg["id"])
        return sender.hex(), msg
    except Exception:
        return None

CHUNK, MAX_FILE = 48 * 1024, 5 * 1024 * 1024

def file_messages(path):
    if os.path.getsize(path) > MAX_FILE:
        raise ValueError("File is larger than 5 MB")
    with open(path, "rb") as f:
        data = f.read()
    n, fid = max(1, -(-len(data) // CHUNK)), uuid.uuid4().hex
    for i in range(n):
        yield {"type": "file", "fid": fid, "file": os.path.basename(path), "i": i, "n": n,
               "data": base64.b64encode(data[i * CHUNK:(i + 1) * CHUNK]).decode()}

def receive_chunk(parts, sender, m, folder):
    """Collect chunks; return the saved path once complete."""
    if not 0 <= m["i"] < m["n"] <= MAX_FILE // CHUNK + 1:
        return None
    got = parts.setdefault((sender, m["fid"]), {})
    got[m["i"]] = base64.b64decode(m["data"])
    if len(got) < m["n"]:
        return None
    del parts[(sender, m["fid"])]
    name = os.path.basename(m["file"].replace("\\", "/")).lstrip(".")
    name = "".join(c for c in name if c.isalnum() or c in " ._-")[:100] or "file"
    os.makedirs(folder, exist_ok=True)
    path, k = os.path.join(folder, name), 1
    while os.path.exists(path):
        path, k = os.path.join(folder, f"{k}_{name}"), k + 1
    with open(path, "xb") as f:
        f.write(b"".join(got[i] for i in range(m["n"])))
    return path
