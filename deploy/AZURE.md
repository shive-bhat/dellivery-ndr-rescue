# Deploying on Azure for Students (about 15 minutes)

1. Portal -> Create a resource -> Virtual machine.
   - Region: Central India (or any region where B1s/B2s shows as available).
   - Image: Ubuntu Server 24.04 LTS. Size: Standard_B1s (1 GB). B2s if you want headroom.
   - Auth: SSH public key. Inbound ports: 22, 80, 443.
2. After it is created: VM -> Overview -> DNS name -> set a label, e.g. `ndr-shive`.
   Your hostname becomes `ndr-shive.indiasouthcentral.cloudapp.azure.com` (free, no DuckDNS needed).
3. Networking: set the public IP to Static so the address survives a stop/start.
4. `ssh azureuser@<hostname>`, then:
   git clone https://github.com/shive-bhat/dellivery-ndr-rescue && cd dellivery-ndr-rescue
   export DOMAIN=<hostname>
   bash deploy/azure_setup.sh      # first run creates .env and stops
   nano .env                       # set TMS_API_KEY and CONSOLE_PASSWORD; type secrets only on the server
   bash deploy/azure_setup.sh
5. Open https://<hostname> in an incognito window.

Never commit `.env`. Set a spending alert in Cost Management so credit use is visible.
After 31 Jan, delete the resource group.

## Updating later
`git pull`, then `cd deploy && sudo DOMAIN=<your hostname> docker compose up -d --build`. Always pass DOMAIN: without it Caddy has no site name and refuses to start (compose now stops with a clear message instead).
