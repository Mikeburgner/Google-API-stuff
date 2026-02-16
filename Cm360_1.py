import os
import time
import io
import json
import pickle
import pandas as pd
from datetime import datetime
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

# --- CONFIGURATION ---
REPORTS_TO_MANAGE = [
    {'profile_id': '123456', 'report_name': 'Intraday_Performance_V5'},
]

SCOPES = ['https://www.googleapis.com/auth/dfareporting']
API_NAME = 'dfareporting'
API_VERSION = 'v5'  # Future-proofed for 2026 sunset

class CM360Auth:
    """Handles OAuth2 and token persistence."""
    @staticmethod
    def get_service():
        creds = None
        if os.path.exists('token.pickle'):
            with open('token.pickle', 'rb') as token:
                creds = pickle.load(token)
        
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists('client_secrets.json'):
                    raise FileNotFoundError("Missing 'client_secrets.json'. Check your VSCode directory.")
                flow = InstalledAppFlow.from_client_secrets_file('client_secrets.json', SCOPES)
                creds = flow.run_local_server(port=0)
            with open('token.pickle', 'wb') as token:
                pickle.dump(creds, token)

        return build(API_NAME, API_VERSION, credentials=creds)

class CM360Reporter:
    def __init__(self, service):
        self.service = service
        self.mapping_file = 'report_mapping.json'
        self.report_ids = self._load_mapping()

    def _load_mapping(self):
        if os.path.exists(self.mapping_file):
            with open(self.mapping_file, 'r') as f:
                return json.load(f)
        return {}

    def _save_mapping(self):
        with open(self.mapping_file, 'w') as f:
            json.dump(self.report_ids, f)

    def create_report_definition(self, profile_id, report_name):
        """Creates report with 'TODAY' relative date range."""
        if profile_id in self.report_ids:
            return self.report_ids[profile_id]

        report_resource = {
            "name": report_name,
            "type": "STANDARD",
            "criteria": {
                # CHANGED: Now pulls intra-day data
                "dateRange": {"relativeDateRange": "TODAY"}, 
                "dimensions": [
                    {"name": "placement"},
                    {"name": "placementId"},
                    {"name": "date"},
                    {"name": "creative"},
                    {"name": "creativeSize"},
                    {"name": "advertiser"},
                    {"name": "keyword"}
                ],
                "metricNames": ["impressions", "clicks"]
            }
        }

        print(f"Creating V5 'TODAY' report for Profile {profile_id}...")
        request = self.service.reports().insert(profileId=profile_id, body=report_resource)
        response = request.execute()
        
        report_id = response['id']
        self.report_ids[profile_id] = report_id
        self._save_mapping()
        return report_id

    def run_and_download(self, profile_id, report_id):
        """Executes the report and cleans the metadata-heavy CSV."""
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Triggering Run...")
        run_file = self.service.reports().run(profileId=profile_id, reportId=report_id).execute()
        file_id = run_file['id']

        # Poll until the report is ready
        while True:
            file_status = self.service.files().get(reportId=report_id, fileId=file_id).execute()
            status = file_status['status']
            if status == 'REPORT_AVAILABLE':
                break
            elif status == 'FAILED':
                print("Error: Report generation failed.")
                return
            time.sleep(30)

        # Stream the download
        request = self.service.files().get_media(reportId=report_id, fileId=file_id)
        fh = io.BytesIO()
        downloader = MediaIoBaseDownload(fh, request)
        
        done = False
        while not done:
            _, done = downloader.next_chunk()

        # Logic to skip Google's metadata rows
        fh.seek(0)
        raw_text = fh.getvalue().decode('utf-8')
        lines = raw_text.splitlines()
        
        start_line = 0
        for i, line in enumerate(lines):
            if "Placement" in line and "Report Name" not in line:
                start_line = i
                break
        
        df = pd.read_csv(io.StringIO("\n".join(lines[start_line:])))
        
        # Save with a timestamp to avoid overwriting previous 4-hour runs
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        filename = f"CM360_TODAY_{profile_id}_{timestamp}.csv"
        df.to_csv(filename, index=False)
        print(f"Done! Saved {len(df)} rows to {filename}")

def main():
    service = CM360Auth.get_service()
    reporter = CM360Reporter(service)
    
    # 4 Hour Loop
    interval = 4 * 60 * 60 
    
    while True:
        print(f"\n--- Starting 4-Hour Sync: {datetime.now()} ---")
        for entry in REPORTS_TO_MANAGE:
            try:
                report_id = reporter.create_report_definition(entry['profile_id'], entry['report_name'])
                reporter.run_and_download(entry['profile_id'], report_id)
            except Exception as e:
                print(f"Error for profile {entry['profile_id']}: {e}")

        print(f"Sync finished. Next run in 4 hours...")
        time.sleep(interval)

if __name__ == '__main__':
    main()