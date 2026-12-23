# RebuildProof

"If the whole cloud app were deleted today, could you bring it back?"
RebuildProof builds a temporary copy from code, tests it, deletes it and reports the result.

## What works in this starter
- Sample FastAPI app (notes in a database, files in storage)
- Smoke tests, Docker setup, CI, Terraform for Azure
- A first Azure drill: rebuild, test, delete, report (not yet run)
- Backup, restore and verification, with a local drill: `python -m drill.local`

## Not built yet
- Backup and restore inside the Azure drill (it still starts empty)
- Failure diagnosis with AI, dashboard, scheduled runs

## Test all failure cases
    python -m drill.suite          # then open reports/dashboard.html

## Run on your laptop
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements-dev.txt
    python -m pytest -q
    docker compose up --build      # then open http://localhost:8010/docs

## Run a drill on Azure (costs credit)
1. Set a budget alert in the Azure portal.
2. Install Terraform and Azure CLI, then `az login`.
3. PowerShell: `$env:ARM_SUBSCRIPTION_ID = az account show --query id -o tsv`
4. Push this folder to GitHub so CI publishes the image, and make the package public.
5. `python -m drill.run --image ghcr.io/<you>/<repo>:latest`
6. Check in the portal that no `rg-rebuildproof-drill*` group is left.

Your account needs permission to create role assignments (Owner on the subscription).

## Plan
1. Deploy and pass one drill
2. Run the backup and restore steps inside the Azure drill
3. Break it 20 ways and measure what is caught, time and cost
4. AI diagnosis with human approval
5. Dashboard, scheduled drills, second app (KisanSaathi)
