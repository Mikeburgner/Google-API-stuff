# Google-API-stuff
# CM360 Automated Reporting Service

This Python service automates the execution and downloading of Campaign Manager 360 reports for multiple profiles.

## Setup
1. Clone this repository.
2. Install dependencies: `pip install -r requirements.txt`.
3. Place your `client_secrets.json` from Google Cloud Console in the root directory.
4. Update the `REPORTS_TO_RUN` list in `reporting_service.py` with your Profile and Report IDs.

## Usage
Run the service using:
```bash
python reporting_service.py
