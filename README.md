# IUKChat 1.0.5
Free end-to-end encrypted group chat and file sharing for Linux (DEB, RPM) and Windows 11 (MSI).

**Author:** Iqbal Uddin Khan, Assistant Professor, DIT, FEST, Hamdard University (iqbalsound@yahoo.com). MIT licence.

## Add users to a group or room
1. User: **Copy my ID**, send it to the admin.
2. Admin: **New room**, **Add user**, paste the ID, send back the join key.
3. User: **Join**, paste the key. The right-hand list shows members and who is online.

Set your name and picture or avatar in **My profile**.

## Install (dependencies are bundled)
- `sudo apt install ./iukchat_1.0.5_amd64.deb`
- `sudo dnf install ./iukchat-1.0.5-1.x86_64.rpm`
- Windows 11: run the MSI (unsigned, so Windows may warn).

## Run from source
`pip install PySide6 pynacl paho-mqtt certifi`, then `python app.py`

## Limits
- Free public relays, no uptime guarantee. They see IP addresses, timing and sizes, not content.
- Needs outbound ports 8084, 8884 or 8081. No firewall changes are made.
- Recipients must be online. The last 500 messages per room are kept, encrypted, in `~/.iukchat_history`; the key is in `~/.iukchat.json`, so protect your user account. Right-click a room to clear its history. Files up to 5 MB.
- The member list shows people seen online in the room, not everyone who was issued a key.
- Removing a member needs a new room. No forward secrecy or independent security audit.
- 64-bit PCs; Linux needs glibc 2.35 or newer.
