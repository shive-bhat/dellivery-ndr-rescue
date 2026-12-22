#!/bin/sh
# Installs a pre-commit hook that blocks commits containing secrets.
printf '#!/bin/sh\npython3 scripts/secret_scan.py --staged\n' > .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
echo "pre-commit secret scan installed"
