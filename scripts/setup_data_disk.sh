#!/bin/bash

set -euo pipefail

fdisk -l

if [[ -b "/dev/vdb" ]]
then
  DATA_DISK="/dev/vdb"
elif [[ -b "/dev/sdb" ]]
then
  DATA_DISK="/dev/sdb"
else
  echo "No supported second data disk found" >&2
  exit 1
fi

if mountpoint -q /opt || [[ -n "$(find /opt -mindepth 1 -maxdepth 1 -print -quit)" ]]
then
  echo "/opt is mounted or contains data; refusing to set up a new data disk" >&2
  exit 1
fi

signatures=$(wipefs --noheadings --output TYPE "$DATA_DISK")
if [[ -n "$signatures" ]]
then
  echo "$DATA_DISK already contains disk signatures; refusing to overwrite it" >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y lvm2

pvcreate "$DATA_DISK"
vgcreate gns3_data "$DATA_DISK"
lvcreate -l 100%FREE -n opt gns3-data
mkfs.ext4 -L GNS3-DATA-DISK /dev/gns3-data/opt
echo "LABEL=GNS3-DATA-DISK  /opt  ext4  nodiratime  0  2" >> /etc/fstab
mount /opt
cat /etc/fstab
echo "Data disk has been configured with LVM and mounted on /opt"
