# Build and install the IUKChat APK (step by step)

## 1. Add the files to your repository
On your Kubuntu PC, download `iukchat-android-addon.zip` to `~/Downloads`.

    cd ~
    git clone git@github.com:iqbalsound/iukchat.git iukchat-android
    cd iukchat-android
    unzip ~/Downloads/iukchat-android-addon.zip
    ls core.py icon.png android .github/workflows

`core.py` and `icon.png` must be listed. If they are not, your repository is not up to date:
copy the files from `iukchat-1.0.5-final.zip` first and commit them.

## 2. Push
    git add ANDROID.md android .github/workflows/android.yml
    git commit -m "Add Android app (text chat) and APK build"
    git push origin main

## 3. Wait for the build
Open https://github.com/iqbalsound/iukchat/actions and select **android**.
The first run can take a long time (it downloads the Android SDK and NDK).
The push also starts your existing desktop **build** workflow; that is normal.

## 4. Download the APK
Open the green run, and under **Artifacts** download **IUKChat-apk**. Unzip it.

## 5. Install on the phone (Android 7 or newer)
1. Copy the `.apk` to the phone (USB cable, or upload it to Drive).
2. Tap it. Allow **Install unknown apps** for the file manager when asked.
3. If Play Protect warns, choose to install anyway. It is your own unsigned-by-Play test build.

## 6. Join a room with your PC
1. Phone: tap **Name**, then **My ID**. Send the ID to the PC.
2. PC: create or select a room, **Add user**, paste the ID. Send the join key to the phone.
3. Phone: **Join**, **Paste**, **OK**, name the room.
4. Send a message each way. The status line should show at least 1 of 3 relays.

The phone can also be admin: **New room**, then **Add user**.

## If the build fails
Open the failed step, copy the last 50 lines that contain the first error, and send them in the chat
with this handoff.

## What this APK does not do yet
No file send or receive, member list, saved history, themes, sounds or notifications.
Messages arrive only while the app is running, and Android may disconnect it in the background.
Emoji may show as empty boxes. It is a debug build: each GitHub build has a new signing key, so
uninstall the old APK before installing a newer one. **Uninstalling deletes your ID and rooms**,
so you must be invited again. The phone's clock must be correct.
