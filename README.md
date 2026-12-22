# Dellivery NDR Rescue

Save failed deliveries (NDRs) by talking to the customer on a WhatsApp-style chat and writing the outcome back to the TMS.

Status: work in progress (India AI Open, Round 2). Full setup, feature status and AI-usage log land before submission.

## Dev setup
```
pip install -r requirements.txt
sh scripts/install_hooks.sh   # blocks commits that contain secrets
cp .env.example .env          # then fill in values; never commit .env
python -m pytest -q
```
