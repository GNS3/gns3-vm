#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Copyright (C) 2015 GNS3 Technologies Inc.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import re
import locale
import os
import platform
import sys
import time
import subprocess
import configparser
import urllib.request
import json
import bcrypt
import shlex

from dialog import Dialog

try:
    locale.setlocale(locale.LC_ALL, '')
except locale.Error:
    # Not supported via SSH
    pass


def get_ip():
    """
    Returns eth0 IP address.
    """

    my_ip = subprocess.Popen([r"ip addr show eth0 | awk '/inet / {print $2}' | cut -d/ -f1"],
                             stdout=subprocess.PIPE,
                             shell=True)

    (IP, errors) = my_ip.communicate()
    my_ip.stdout.close()
    if len(IP) == 0:
        return None
    return IP.decode().strip()


def get_server_config():
    """
    Returns the server config.
    """

    config = configparser.RawConfigParser()
    path = "/opt/gns3/server/gns3_server.conf"
    config.read([path], encoding="utf-8")
    return config


def write_config(config):
    """
    Writes the server config.
    """

    with open("/opt/gns3/server/gns3_server.conf", 'w') as f:
        config.write(f)


def gns3_major_version():
    """
    Returns the GNS3 major server version
    """

    version = gns3_version()
    if version:
        match = re.search(r"\d+.\d+", version)
        return match.group(0)
    return ""


def gns3_version():
    """
    Returns the GNS3 server version.
    """

    try:
        return subprocess.check_output(". /home/gns3/.venv/gns3server-venv/bin/activate && python3 -m gns3server --version", shell=True).strip().decode()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def gns3vm_version():
    """
    Returns the GNS3 VM version.
    """
    with open('/home/gns3/.config/GNS3/gns3vm_version') as f:
        return f.read().strip()


d = Dialog(dialog="dialog", autowidgetsize=True)
if gns3_version() is None:
    d.set_background_title("GNS3")
else:
    d.set_background_title("GNS3 {}".format(gns3_version()))


def set_release_channel():
    """
    Selects the GNS3 release channel.
    """

    if d.yesno("This feature is for testers only. You may break your GNS3 installation. Are you REALLY sure you want to continue?", yes_label="Exit (Safe option)", no_label="Continue") == d.OK:
        return
    code, tag = d.menu("Select the GNS3 release channel",
                       choices=[
                           ("2.2", "Stable release"),
                           ("3.1", "Next stable release"),
                           ("3.1dev", "Totally unstable version")
                       ])
    d.clear()
    if code == Dialog.OK:
        os.makedirs(os.path.expanduser("~/.config/GNS3"), exist_ok=True)
        with open(os.path.expanduser("~/.config/GNS3/gns3_release_channel"), "w+") as f:
            f.write(tag)
        upgrade(force=True)


def get_release_channel():
    """
    Returns the current release channel.
    """

    try:
        with open(os.path.expanduser("~/.config/GNS3/gns3_release_channel")) as f:
            content = f.read()
            return content
    except OSError:
        return "3.1"


def get_all_releases(release_channel, dev=False):
    """
    Returns all releases for a corresponding release channel (e.g. 2.1, 2.2 etc.)
    Excludes alphas, betas, RCs and development releases by default.
    """

    releases = []
    try:
        tags_url = urllib.request.urlopen("https://api.github.com/repos/GNS3/gns3-server/tags")
        raw_data = tags_url.read()
    except urllib.request.URLError as e:
        d.infobox("Cannot connect to GitHub to get the GNS3 versions: {}".format(str(e)))
        return None
    encoding = tags_url.info().get_content_charset("utf-8")
    try:
        json_data = json.loads(raw_data.decode(encoding))
    except ValueError as e:
        d.infobox("Invalid JSON data received: {}".format(str(e)))
        return None
    for tag in json_data:
        release = tag.get("name")
        if release and release[1:].startswith(release_channel):
            if dev is False:
                if not re.search("dev|a|rc|b", release):
                    releases.append(release)
            else:
                releases.append(release)

    def atoi(text):
        return int(text) if text.isdigit() else text

    def natural_keys(text):
        return [atoi(c) for c in re.split(r"(\d+)", text)]

    return sorted(releases, key=natural_keys, reverse=True)


def upgrade(force=False):
    """
    Upgrade the GNS3 VM.
    """

    if not force:
        if d.yesno("PLEASE SNAPSHOT THE VM BEFORE RUNNING THE UPGRADE IN CASE OF FAILURE. The server will reboot at the end of the upgrade process. Continue?") != d.OK:
            return

    release_channel = get_release_channel()
    choices = []
    match = re.search("(.*)dev|a|rc|b", release_channel)
    if match:
        # development release (unstable)
        releases = get_all_releases(match.group(1), dev=True)
        script_url = "https://raw.githubusercontent.com/GNS3/gns3-vm/resolute-unstable/scripts/upgrade_{}.sh".format(release_channel)
        choices.append((match.group(1), "Latest development version on {} branch".format(match.group(1))))
    else:
        # current release (stable)
        releases = get_all_releases(release_channel)
        script_url = "https://raw.githubusercontent.com/GNS3/gns3-vm/resolute-stable/scripts/upgrade_{}.sh".format(release_channel)

    if releases is None:
        return
    elif len(releases) > 1:
        # only show the menu if more than 1 release
        for release_tag in releases:
            choices.append((release_tag, "Release {}".format(release_tag)))
        code, gns3_version = d.menu("Select a GNS3 version", choices=choices)
        d.clear()
        if code == Dialog.OK:
            # download and execute upgrade script from the corresponding branch on GitHub and pass the GNS3 version we want
            ret = subprocess.run(["bash", "-c", "curl -Lk {} > /tmp/upgrade.sh && bash -x /tmp/upgrade.sh {}".format(shlex.quote(script_url), shlex.quote(gns3_version))]).returncode
        else:
            return
    else:
        # download and execute upgrade script from the corresponding branch on GitHub, the latest GNS3 version will be installed
        ret = subprocess.run(["bash", "-c", "curl -Lk {} > /tmp/upgrade.sh && bash -x /tmp/upgrade.sh".format(shlex.quote(script_url))]).returncode

    if ret != 0:
        print("ERROR DURING THE UPGRADE PROCESS PLEASE, TAKE A SCREENSHOT IF YOU NEED SUPPORT")
        time.sleep(30)


def shrink_disk():
    """
    Shrinks the VM disk.
    """

    ret = subprocess.run(["bash", "-c", "lspci | grep -i vmware"]).returncode
    if ret != 0:
        d.msgbox("Shrinking the disk is only supported when running the GNS3 VM with VMware")
        return

    if d.yesno("Would you like to shrink the VM disk? The VM will reboot at the end of the process. Continue?") != d.OK:
        return

    subprocess.run(["sudo", "service", "gns3", "stop"])
    subprocess.run(["sudo", "service", "docker", "stop"])
    subprocess.run(["sudo", "vmware-toolbox-cmd", "disk", "shrink", "/opt"])
    subprocess.run(["sudo", "vmware-toolbox-cmd", "disk", "shrink", "/"])
    d.msgbox("Process completed, the GNS3 VM will reboot now")
    os.execvp("sudo", ['/usr/bin/sudo', "reboot"])


def vm_information():
    """
    Show the VM information (IP, KVM support, SSH settings etc).
    """

    content = "Welcome to GNS3 VM\n\n"
    version = gns3_version()
    if version is None:
        content += "The GNS3 server is not installed, please manually install it or download a pre-installed VM.\n\n"
    else:
        content = """GNS3 server version: {gns3_version}
Release channel: {release_channel}
VM version: {gns3vm_version}
Ubuntu version: {ubuntu_version}
System architecture: {architecture}
Qemu version: {qemu_version}
Virtualization: {virt}
KVM support available: {kvm}
Uptime: {uptime}\n\n""".format(
            gns3vm_version=gns3vm_version(),
            release_channel=get_release_channel(),
            gns3_version=version,
            ubuntu_version=ubuntu_version(),
            architecture=platform.machine(),
            qemu_version=qemu_version(),
            virt=virt_what(),
            kvm=kvm_support(),
            uptime=uptime())

    config = get_server_config()
    port_string = ":3080"
    server_port = "3080"
    protocol = "http"
    if config.has_section("Server"):
        try:
            server_port = config.get("Server", "port")
            if server_port == "80" or server_port == "443":
                port_string = ""
            else:
                port_string = ":" + server_port
            if server_port == "443":
                protocol = "https"
        except configparser.NoOptionError:
            server_port = "3080"

    ip = get_ip()
    if ip:
        mdns_hostname = None
        try:
            mdns_hostname = json.loads(subprocess.check_output(["busctl", "--json=short", "call", "org.freedesktop.Avahi", "/", "org.freedesktop.Avahi.Server", "GetHostNameFqdn"]))["data"][0]
        finally:
            if not mdns_hostname:
                mdns_hostname = "gns3vm.local"
        content += "IP: {ip} PORT: {server_port}\n\nTo log in using SSH: ssh gns3@{ip}\nDefault SSH password: gns3\n\nTo launch the Web-Ui, use {hostname} or {protocol}://{ip}{url_port} (default username/password is admin/admin)\n\nImages and projects are stored in '/opt/gns3'""".format(hostname=mdns_hostname, protocol=protocol, ip=ip, server_port=server_port, url_port=port_string)
    else:
        content += "eth0 is not configured (no IP address found). Please manually configure by selecting the 'Network' entry in the menu."

    try:
        d.msgbox(content)
    except:
        subprocess.run(["bash"])


def migrate():
    """
    Migrate GNS3 VM data.
    """

    code, option = d.menu("Select an option",
                          choices=[("Setup", "Configure this VM to send data to another GNS3 VM"),
                                   ("Send", "Send images and projects to another GNS3 VM")])
    d.clear()
    if code == Dialog.OK:
        (answer, destination) = d.inputbox("What is IP address or hostname of the other GNS3 VM?", init="172.16.1.128")
        if answer != d.OK:
            return
        if destination == get_ip():
            d.msgbox("The destination cannot be the same as this VM IP address ({})".format(destination))
            return
        if option == "Send":
            # first make sure they are no files belonging to root
            subprocess.run(["sudo", "chown", "-R", "gns3:gns3", "/opt/gns3"])
            # then rsync the data
            command = "rsync -az --progress -e 'ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -i ~/.ssh/gns3-vm-key' /opt/gns3 gns3@{}:/opt".format(shlex.quote(destination))
            ret = subprocess.run(["bash", "-c", command]).returncode
            time.sleep(10)
            if ret != 0:
                d.msgbox("Could not send data to the other GNS3 VM located at {}".format(destination))
            else:
                d.msgbox("Images and projects have been successfully sent to the other GNS3 VM located at {}".format(destination))
        elif option == "Setup":
            script = """
if [ ! -f ~/.ssh/gns3-vm-key ]
then
    ssh-keygen -f ~/.ssh/gns3-vm-key -N '' -C gns3@{}
fi
ssh-copy-id -i ~/.ssh/gns3-vm-key gns3@{}
""".format(shlex.quote(get_ip()), shlex.quote(destination))
            ret = subprocess.run(["bash", "-c", script]).returncode
            time.sleep(10)
            if ret != 0:
                d.msgbox("Error while setting up the migrate feature")
            else:
                d.msgbox("Configuration successful, you can now send data to the GNS3 VM located at {} without password".format(destination))


def check_internet_connectivity():
    """
    Checks for Internet connectivity.
    """

    d.pause("Checking connection. Please wait...\n\n")
    try:
        urllib.request.urlopen('http://pypi.python.org/', timeout=5)
    except urllib.request.URLError as err:
        d.infobox("Cannot connect to Internet (pypi.python.org): {}".format(str(err)))
        time.sleep(15)
        return
    d.infobox("Connection to Internet: OK")
    time.sleep(2)


def keyboard_configuration():
    """
    Allows users to change the keyboard layout
    """

    subprocess.run(["sudo", "dpkg-reconfigure", "keyboard-configuration"])


def console_configuration():
    """
    Allows users to change the console settings
    """

    subprocess.run(["sudo", "dpkg-reconfigure", "console-setup"])


def set_security():
    """
    Configures SSL encryption on the GNS3 server.
    """

    if d.yesno("Do you want to configure SSL encryption?") == d.OK:
        certfile = "/opt/gns3/server/ssl/server.cert"
        certkey = "/opt/gns3/server/ssl/server.key"
        os.makedirs("/opt/gns3/server/ssl", exist_ok=True)
        subj = "/C=US/ST=Texas/O=GNS3SELF/localityName=Austin/commonName=localhost/organizationalUnitName=GNS3Server/emailAddress=gns3cert@gns3.com"
        ret = subprocess.run(["openssl", "req", "-nodes", "-new", "-x509", "-keyout", certkey, "-out", certfile, "-subj", subj]).returncode
        if ret != 0:
            d.msgbox("Could not set up SSL encryption")
        else:
            config = get_server_config()
            if not config.has_section("Server"):
                config.add_section("Server")
            config.set("Server", "protocol", "https")
            if get_release_channel() == "2.2":
                # version 2.2 uses the old config option name
                config.set("Server", "ssl", True)
            else:
                config.set("Server", "enable_ssl", True)
            config.set("Server", "port", 443)
            config.set("Server", "certfile", certfile)
            config.set("Server", "certkey", certkey)
            write_config(config)
            subprocess.run(["sudo", "service", "gns3", "restart"])
            d.infobox("SSL configured with self-signed certificate created in '/opt/gns3/server/ssl'")


def reset_password():
    """
    Resets the controller admin password.
    """

    if d.yesno("Do you want to reset the admin password for the GNS3 controller?") == d.OK:
        # sqlite3 gns3_controller.db "UPDATE users SET hashed_password = null WHERE username = 'admin';"
        salt = bcrypt.gensalt()
        default_password = "admin"
        hashed_password = bcrypt.hashpw(password=default_password.encode('utf-8'), salt=salt).decode('utf-8')
        subprocess.run(["sqlite3", "/opt/gns3/server/gns3_controller.db",
                        "UPDATE users SET hashed_password = '{}' WHERE username = 'admin';".format(hashed_password)])
        d.infobox("Admin password has been reset to 'admin'")


def change_ssh_password():
    """
    Changes the SSH password for the gns3 user.
    """

    try:
        subprocess.run(["sudo", "passwd", "gns3"], check=True)
    except KeyboardInterrupt:
        return
    except (OSError, subprocess.CalledProcessError) as err:
        d.msgbox("Could not change the SSH password for 'gns3': {}".format(err))
    else:
        d.msgbox("SSH password for 'gns3' changed.")
    finally:
        d.clear()


def web_wireshark():
    """
    Install the web-wireshark container.
    """

    version = gns3_version()
    if version is None:
        d.msgbox("The GNS3 server is not installed, please manually install it or download a pre-installed VM.")
        return
    if not version.startswith("3"):
        d.msgbox("Web-Wireshark is not available for version {}".format(version))
    subprocess.run(["bash", "-c", "source /home/gns3/.venv/gns3server-venv/bin/activate && gns3server-web-wireshark-setup && exit"])


def time_sync():
    """
    Switch the time synchronization method between chrony (NTP) and ptp4l (PTP).
    """

    def active(service):
        return subprocess.run(["systemctl", "is-active", "--quiet", service]).returncode == 0

    if active("ptp4l-mgmt"):
        current = "ptp4l (PTP)"
    elif active("chrony") or active("systemd-timesyncd"):
        current = "chrony (NTP)"
    else:
        current = "none"
    code, tag = d.menu("Time synchronization (currently: {})".format(current),
                       choices=[("NTP", "Synchronize with external NTP servers using chrony"),
                                ("PTP", "Synchronize with the other GNS3 VMs using ptp4l (IEEE 1588 PTP)")])
    if code != Dialog.OK:
        return
    d.clear()
    if tag == "PTP":
        subprocess.run(["sudo", "systemctl", "disable", "--now", "chrony", "systemd-timesyncd"],
                       stderr=subprocess.DEVNULL)
        subprocess.run(["sudo", "timedatectl", "set-ntp", "false"], stderr=subprocess.DEVNULL)
        if subprocess.run(["sudo", "systemctl", "enable", "--now", "ptp4l-mgmt"]).returncode != 0:
            d.msgbox("Could not start ptp4l-mgmt (is linuxptp installed?)")
            return
        d.msgbox("Time synchronization switched to ptp4l (PTP).\n\n"
                 "The VMs elect a master among themselves (BMCA) and converge\n"
                 "within ~25 s. Check the status with\n"
                 "'sudo pmc -u -b 0 \"GET PORT_DATA_SET\"'")
    else:
        subprocess.run(["sudo", "systemctl", "disable", "--now", "ptp4l-mgmt"], stderr=subprocess.DEVNULL)
        if subprocess.run(["sudo", "systemctl", "enable", "--now", "chrony"]).returncode != 0:
            d.msgbox("Could not start chrony (is it installed?)")
            return
        d.msgbox("Time synchronization switched to chrony (NTP).")


def log():
    """
    Displays the GNS3 server log.
    """

    subprocess.run(["sudo", "chmod", "755", "/var/log/gns3/gns3.log"])
    try:
        subprocess.run(["tail", "-n", "20", "-f", "/var/log/gns3/gns3.log"])
    except KeyboardInterrupt:
        pass
    d.clear()


def advanced_settings():
    """
    Advanced settings and configuration submenu.
    """
    while True:
        code, tag = d.menu("Advanced Settings",
                          choices=[("Security", "Configure server security"),
                                   ("Reset", "Reset controller admin password"),
                                   ("SSH password", "Change SSH password for user gns3"),
                                   ("Keyboard", "Change keyboard layout"),
                                   ("Console", "Change console settings (font size etc.)"),
                                   ("Configure", "Edit server configuration (advanced users ONLY)"),
                                   ("Proxy", "Configure proxy settings"),
                                   ("Network", "Configure network settings"),
                                   ("Migrate", "Migrate data to another GNS3 VM"),
                                   ("Restore", "Restore the VM (if an upgrade has failed)"),
                                   ("Shrink", "Shrink the VM disk"),
                                   ("Time sync", "Switch time synchronization (chrony NTP / ptp4l PTP)")])
        d.clear()
        if code == Dialog.OK:
            if tag == "Security":
                set_security()
            elif tag == "Reset":
                reset_password()
            elif tag == "SSH password":
                change_ssh_password()
            elif tag == "Keyboard":
                keyboard_configuration()
            elif tag == "Console":
                console_configuration()
            elif tag == "Configure":
                edit_config()
            elif tag == "Network":
                edit_network()
            elif tag == "Proxy":
                edit_proxy()
            elif tag == "Migrate":
                migrate()
            elif tag == "Restore":
                if d.yesno("Are you sure you want to restore the VM?") == d.OK:
                    os.execvp("sudo", ['/usr/bin/sudo', "/usr/local/bin/gns3restore"])
            elif tag == "Shrink":
                shrink_disk()
            elif tag == "Time sync":
                time_sync()
        else:
            break


def edit_config():
    """
    Edits GNS3 server configuration file.
    """

    subprocess.run(["nano", "/opt/gns3/server/gns3_server.conf"])


def edit_network():
    """
    Edits network configuration file.
    """

    if d.yesno("The server will reboot at the end of the process. Continue?") != d.OK:
        return
    subprocess.run(["sudo", "nano", "/etc/netplan/90_gns3vm_static_netcfg.yaml"])
    subprocess.run(["sudo", "netplan", "apply"])
    os.execvp("sudo", ['/usr/bin/sudo', "reboot"])


def edit_proxy():
    """
    Configures GNS3 VM proxy settings.
    """

    res, http_proxy = d.inputbox(text="HTTP proxy string, for example http://<user>:<password>@<proxy>:<port>. Leave empty for no proxy.")
    if res != d.OK:
        return
    res, https_proxy = d.inputbox(text="HTTPS proxy string, for example http://<user>:<password>@<proxy>:<port>. Leave empty for no proxy.")
    if res != d.OK:
        return

    with open('/tmp/00proxy', 'w+') as f:
        f.write('Acquire::http::Proxy "' + http_proxy + '";')
    subprocess.run(["sudo", "mv", "/tmp/00proxy", "/etc/apt/apt.conf.d/00proxy"])
    subprocess.run(["sudo", "chown", "root", "/etc/apt/apt.conf.d/00proxy"])
    subprocess.run(["sudo", "chmod", "744", "/etc/apt/apt.conf.d/00proxy"])

    with open('/tmp/proxy.sh', 'w+') as f:
        f.write('export http_proxy="' + http_proxy + '"\n')
        f.write('export https_proxy="' + https_proxy + '"\n')
        f.write('export HTTP_PROXY="' + http_proxy + '"\n')
        f.write('export HTTPS_PROXY="' + https_proxy + '"\n')

    subprocess.run(["sudo", "mv", "/tmp/proxy.sh", "/etc/profile.d/proxy.sh"])
    subprocess.run(["sudo", "chown", "root", "/etc/profile.d/proxy.sh"])
    subprocess.run(["sudo", "chmod", "744", "/etc/profile.d/proxy.sh"])
    subprocess.run(["sudo", "cp", "/etc/profile.d/proxy.sh", "/etc/default/docker"])

    d.msgbox("The GNS3 VM will reboot now")
    os.execvp("sudo", ['/usr/bin/sudo', "reboot"])


def kvm_support():
    """
    Returns true if KVM is supported.
    """

    if os.path.exists("/tmp/kvm-detected"):
        return True
    result = subprocess.call("kvm-ok") == 0
    if result is True:
        with open("/tmp/kvm-detected", "w+") as f:
            f.write("1")
    return result


def ubuntu_version():
    """
    Returns the codename of the current Ubuntu distribution
    """

    return subprocess.check_output(["lsb_release", "-sc"]).strip().decode()


def virt_what():
    """
    Returns the virtualization technology used to run the GNS3 VM.
    """

    virt = subprocess.check_output(["sudo", "virt-what"]).strip().decode()
    if virt == "":
        virt = "unknown"
    return virt


def uptime():
    """
    Returns the server uptime.
    """

    return subprocess.check_output(["uptime", "--pretty"]).strip().decode()


def qemu_version():
    """
    Returns Qemu version
    """

    try:
        output = subprocess.check_output(["qemu-system-x86_64", "-version"]).strip().decode()
        match = re.search(r"version\s+([0-9a-z\-\.]+)", output)
        if match:
            version = match.group(1)
            return version
        else:
            return "N/A"
    except (OSError, subprocess.SubprocessError):
        return "Not installed"


def kvm_control():
    """
    Checks if KVM is correctly configured for the GNS3 server.
    """

    kvm_ok = kvm_support()
    config = get_server_config()
    try:
        if config.getboolean("Qemu", "enable_kvm") is True:
            if kvm_ok is False:
                if d.yesno("KVM is not supported!\n\nQemu VMs will run extremely slowly!!\n\nThis could be due to unsupported hardware or another virtualization solution is already running.\n\nDisable KVM and get lower performance?") == d.OK:
                    config.set("Qemu", "enable_kvm", False)
                    write_config(config)
                    os.execvp("sudo", ['/usr/bin/sudo', "reboot"])
        else:
            if kvm_ok is True:
                if d.yesno("KVM is supported on this host.\n\nEnable KVM and get better performance?") == d.OK:
                    config.set("Qemu", "enable_kvm", True)
                    write_config(config)
                    os.execvp("sudo", ['/usr/bin/sudo', "reboot"])
    except configparser.NoSectionError:
        return




vm_information()
kvm_control()

# rsync -e "ssh -o StrictHostKeyChecking=no" -rtz /opt/gns3 gns3@IP:/opt

try:
    while True:
        code, tag = d.menu("GNS3 {}".format(gns3_version()),
                           choices=[("Information", "Display VM information"),
                            ("Channel", "Select the release channel"),
                            ("Upgrade", "Upgrade the GNS3 VM"),
                            ("Shell", "Open a shell"),
                            ("Log", "Show the GNS3 server log"),
                            ("Test", "Check Internet connection"),
                            ("Web Wireshark", "Install web-wireshark"),
                            ("Advanced", "Advanced settings and configuration"),
                            ("Reboot", "Reboot the VM"),
                            ("Shutdown", "Shutdown the VM")])
        d.clear()
        if code == Dialog.OK:
            if tag == "Shell":
                subprocess.run(["bash"])
                d.clear()
            elif tag == "Channel":
                set_release_channel()
            elif tag == "Reboot":
                if d.yesno("Are you sure you want to reboot the VM?") == d.OK:
                    os.execvp("sudo", ['/usr/bin/sudo', "reboot"])
            elif tag == "Shutdown":
                if d.yesno("Are you sure you want to shutdown the VM?") == d.OK:
                    os.execvp("sudo", ['/usr/bin/sudo', "poweroff"])
            elif tag == "Upgrade":
                upgrade()
            elif tag == "Information":
                vm_information()
            elif tag == "Web Wireshark":
                web_wireshark()
            elif tag == "Log":
                log()
            elif tag == "Test":
                check_internet_connectivity()
            elif tag == "Advanced":
                advanced_settings()
        else:
            break
finally:
    d.clear()
    sys.exit(0)
