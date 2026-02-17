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
# List of Profiles you want to track. The script will handle the rest. - random edit  note
REPORTS_TO_MANAGE = [
    {'profile_id': '10653607', 'report_name': 'CM360_Intraday_V5_Main'},
    # {'profile_id': '789012', 'report_name': 'CM360_Intraday_V5_ClientB'},
]

SCOPES = ['https://www.googleapis.com/auth/dfareporting']
API_NAME = 'dfareporting'
API_VERSION = 'v5'

class CM360Manager:
    def __init__(self):
        self.service = self._authenticate()
        self.mapping_file = 'report_mapping.json'
        self.mapping = self._load_mapping()

    def _authenticate(self):
        """Future-proof OAuth2 handshake for API V5."""
        creds = None
        if os.path.exists('token.pickle'):
            with open('token.pickle', 'rb') as token:
                creds = pickle.load(token)
        
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file('client_secrets.json', SCOPES)
                creds = flow.run_local_server(port=0)
            with open('token.pickle', 'wb') as token:
                pickle.dump(creds, token)
        return build(API_NAME, API_VERSION, credentials=creds)

    def _load_mapping(self):
        """Loads the persistent Profile->ReportID dictionary from disk."""
        if os.path.exists(self.mapping_file):
            with open(self.mapping_file, 'r') as f:
                return json.load(f)
        return {}

    def _update_mapping(self, profile_id, report_id):
        """Updates and saves the mapping file so we don't recreate reports."""
        self.mapping[profile_id] = report_id
        with open(self.mapping_file, 'w') as f:
            json.dump(self.mapping, f, indent=4)

    # --- STEP 1: THE CREATOR ---
    def get_or_create_report(self, profile_id, report_name):
        """Checks if we already know the Report ID; if not, creates it in CM360."""
        if profile_id in self.mapping:
            print(f"-> Existing Report ID found for Profile {profile_id}: {self.mapping[profile_id]}")
            return self.mapping[profile_id]

        print(f"!! No ID found. Creating NEW 'TODAY' report for Profile {profile_id}...")
        report_resource = {
            "name": report_name,
            "type": "STANDARD",
            "criteria": {
                "dateRange": {"relativeDateRange": "TODAY"},
                "dimensions": [
                    {"name": "placement"}, {"name": "placementId"}, {"name": "date"},
                    {"name": "creative"}, {"name": "creativeSize"}, {"name": "advertiser"},
                    {"name": "keyword"}
                ],
                "metricNames": ["impressions", "clicks"]
            }
        }
        
        new_report = self.service.reports().insert(profileId=profile_id, body=report_resource).execute()
        report_id = new_report['id']
        
        self._update_mapping(profile_id, report_id)
        print(f"✓ Report created and saved to mapping: {report_id}")
        return report_id

    # --- STEP 2: THE RUNNER ---
    def execute_and_download(self, profile_id, report_id):
        """Triggers a run and handles the download/cleanup of the CSV."""
        print(f"-> Triggering run for {report_id}...")
        run_request = self.service.reports().run(profileId=profile_id, reportId=report_id).execute()
        file_id = run_request['id']

        # Polling for completion
        while True:
            file = self.service.files().get(reportId=report_id, fileId=file_id).execute()
            if file['status'] == 'REPORT_AVAILABLE':
                break
            elif file['status'] == 'FAILED':
                raise Exception("CM360 Report Generation Failed.")
            print(f"   Status: {file['status']}... waiting 30s")
            time.sleep(30)

        # Download and Clean
        print(f"✓ File ready. Downloading...")
        request = self.service.files().get_media(reportId=report_id, fileId=file_id)
        fh = io.BytesIO()
        downloader = MediaIoBaseDownload(fh, request)
        
        done = False
        while not done:
            _, done = downloader.next_chunk()

        # Dynamic Metadata Stripping
        fh.seek(0)
        lines = fh.getvalue().decode('utf-8').splitlines()
        start_line = next(i for i, line in enumerate(lines) if "Placement" in line and "Report Name" not in line)
        
        df = pd.read_csv(io.StringIO("\n".join(lines[start_line:])))
        
        # Save with timestamp
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        filename = f"Data_P{profile_id}_{ts}.csv"
        df.to_csv(filename, index=False)
        print(f"✓ Saved {len(df)} rows to {filename}")

def main():
    manager = CM360Manager()
    
    while True:
        print(f"\n--- SYNC START: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ---")
        for entry in REPORTS_TO_MANAGE:
            try:
                # 1. ADMIN/SETUP check
                report_id = manager.get_or_create_report(entry['profile_id'], entry['report_name'])
                
                # 2. ROUTINE RUN
                manager.execute_and_download(entry['profile_id'], report_id)
            except Exception as e:
                print(f"ERROR: {e}")

        print("\nBatch Complete. Sleeping for 4 hours...")
        time.sleep(4 * 60 * 60)

if __name__ == '__main__':
    main()