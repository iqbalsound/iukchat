#!/bin/sh
# Usage: ./build.sh  (builds bundled DEB and RPM; needs pip packages, pyinstaller and rpm)
set -e
V=1.0.5; who="Iqbal Uddin Khan <iqbalsound@yahoo.com>"
rm -rf build dist; pyinstaller --noconfirm --windowed --hidden-import _cffi_backend --name IUKChat app.py >/dev/null
R=$PWD/build/root; mkdir -p $R/opt $R/usr/bin $R/usr/share/applications $R/usr/share/pixmaps
cp -a dist/IUKChat $R/opt/iukchat; cp LICENSE THIRD_PARTY.md $R/opt/iukchat/
ln -s ../../opt/iukchat/IUKChat $R/usr/bin/iukchat
cp icon.png $R/usr/share/pixmaps/iukchat.png
printf '[Desktop Entry]\nType=Application\nName=IUKChat\nExec=iukchat\nIcon=iukchat\nCategories=Network;Chat;\n' > $R/usr/share/applications/iukchat.desktop
printf 'Name: iukchat\nVersion: %s\nRelease: 1\nSummary: Encrypted group chat\nLicense: MIT\nAutoReqProv: no\nRecommends: pulseaudio-utils\nRecommends: google-noto-color-emoji-fonts\n%%global __os_install_post %%{nil}\n%%global _build_id_links none\n%%global debug_package %%{nil}\n%%description\nEncrypted group chat and file sharing.\n%%install\ncp -a %s/. %%{buildroot}/\n%%files\n/opt/iukchat\n/usr/bin/iukchat\n/usr/share/applications/iukchat.desktop\n/usr/share/pixmaps/iukchat.png\n' $V $R > build/iukchat.spec
command -v rpmbuild >/dev/null && rpmbuild -bb build/iukchat.spec --define "_rpmdir $PWD/dist" >/dev/null
mkdir $R/DEBIAN
printf 'Package: iukchat\nVersion: %s\nArchitecture: amd64\nMaintainer: %s\nRecommends: pulseaudio-utils, fonts-noto-color-emoji\nDescription: Encrypted group chat and file sharing\n' $V "$who" > $R/DEBIAN/control
dpkg-deb --root-owner-group --build $R dist/iukchat_${V}_amd64.deb
