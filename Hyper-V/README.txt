GNS3 VM for Hyper-V
===================

This directory contains the scripts used to enable Hyper-V and install the
GNS3 VM on Windows.


FILES
-----

install-hyperv-windows-11-home-edition.cmd

  Enables Hyper-V on Windows 11 Home Edition. The script:

  1. Requests administrator privileges if it was not started from an
     elevated terminal.
  2. Finds the Hyper-V servicing packages in
     %SystemRoot%\servicing\Packages.
  3. Adds those packages with DISM.
  4. Enables the Microsoft-Hyper-V-All feature.

  Restart Windows after the script completes to finish enabling Hyper-V.

  This script is intended only for Windows 11 Home Edition. It is generally
  not needed on Windows 11 Pro or Enterprise, where Hyper-V can be enabled
  through Windows Features.


install-gns3-vm.cmd

  Creates the GNS3 VM in Hyper-V. The script requests administrator
  privileges, runs setup-vm.ps1 with the PowerShell execution policy
  bypassed, and pauses when setup finishes.

  Run this script from the directory containing setup-vm.ps1 and the two
  VHDX disk files:

  * gns3vm-disk1.vhdx
  * gns3vm-disk2.vhdx


setup-vm.ps1

  PowerShell script called by install-gns3-vm.cmd. It creates a Generation
  2 VM named "GNS3 VM" with 2 GB of startup memory, attaches both VHDX
  disks, and enables dynamic memory, processor virtualization extensions,
  MAC address spoofing, Secure Boot, and the Hyper-V Default Switch network.
