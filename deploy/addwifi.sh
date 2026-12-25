#!/bin/bash
# One-time script: adds a WiFi network, then removes itself.
# Edit ONLY the two lines marked EDIT below (keep the quotes off - type the
# name and password exactly as they are, case-sensitive).

cat > /etc/NetworkManager/system-connections/newwifi.nmconnection <<'EOF'
[connection]
id=newwifi
type=wifi
autoconnect=true

[wifi]
mode=infrastructure
# EDIT: put the WiFi name after ssid=
ssid=NEW_WIFI_NAME

[wifi-security]
key-mgmt=wpa-psk
# EDIT: put the WiFi password after psk=
psk=NEW_WIFI_PASSWORD

[ipv4]
method=auto

[ipv6]
method=auto
EOF

chmod 600 /etc/NetworkManager/system-connections/newwifi.nmconnection

# Take ourselves back out of the boot command line so this only runs once.
sed -i 's| systemd.run=[^ ]*||g; s| systemd.run_success_action=[^ ]*||g; s| systemd.unit=kernel-command-line.target||g' /boot/firmware/cmdline.txt
rm -f /boot/firmware/addwifi.sh
exit 0
