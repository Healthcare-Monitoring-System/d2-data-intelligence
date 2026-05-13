# D2 EC2 Ansible Setup

This directory contains Ansible playbooks to completely automate the provisioning of a new EC2 instance from scratch for the D2 Data Intelligence stack.

## What this does
- Installs basic dependencies and sets up UFW firewalls
- Installs K3s (lightweight Kubernetes)
- Installs ArgoCD
- Clones this repository onto the server
- Automatically creates namespaces and applies the ArgoCD Application files

## Prerequisites
1. You must have Ansible installed on your local machine:
   ```bash
   sudo apt install ansible
   ```
2. You must have passwordless SSH access (via SSH keys) to the EC2 instance as the `ubuntu` user.

## How to use

1. Edit the `inventory.ini` file and replace `YOUR_EC2_IP` with the actual public IP address of your new instance:
   ```ini
   [d2_servers]
   ec2-server ansible_host=18.140.213.150 ansible_user=ubuntu ansible_ssh_private_key_file=~/.ssh/id_ed25519
   ```

2. Run the playbook:
   ```bash
   ansible-playbook -i inventory.ini site.yml
   ```

3. Wait for the provisioning to finish. At the very end, Ansible will output the generated initial admin password for ArgoCD.

## Testing locally
If you want to run this playbook directly from inside the newly provisioned instance itself (e.g. via userdata script or SSHing in first):
```bash
ansible-playbook -c local -i "localhost," site.yml
```
