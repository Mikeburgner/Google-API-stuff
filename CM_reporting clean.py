#Borrowed from Sinan
from email import message
import ssl
import os.path
from traceback import FrameSummary
import requests
import sys, json, io
from datetime import date, timedelta
from googleapiclient import sample_tools, http
import random, time
from urllib.parse import urlparse
import pandas as pd
from slack import WebClient
pd.options.mode.chained_assignment = None  # default='warn'
import traceback


# Create Slack Web Client
slack_token = 'Get Token'
# dss-adops-affiliate Slack Channel Id
#channel_id = '1234'
client = WebClient(token=slack_token)

### Double Click Manager ###
API_NAME = 'dfareporting'
API_VERSION = 'v3.5'
API_SCOPES = ['https://www.googleapis.com/auth/dfareporting',
            'https://www.googleapis.com/auth/dfatrafficking',
            'https://www.googleapis.com/auth/ddmconversions']

#report_id = config.config['report_id']
CHUNK_SIZE = 32 * 1024 * 1024

# Minimum amount of time between polling requests. Defaults to 10 seconds.
MIN_RETRY_INTERVAL = 10
# Maximum amount of time between polling requests. Defaults to 10 minutes.
MAX_RETRY_INTERVAL = 10 * 60
# Maximum amount of time to spend polling. Defaults to 1 hour.
MAX_RETRY_ELAPSED_TIME = 60 * 60

Thresholds = {} #dictionary of items and reporting limits/thresholds

class DcmAPI:

    def __init__(self, argv):
        self.service, self.flags = sample_tools.init(
            argv, API_NAME, API_VERSION, __doc__, __file__, parents=[],
            scope=API_SCOPES)

        # Get profile ID
        request = self.service.userProfiles().list()
        response = request.execute()
        self.profile_id = response['items'][0]['profileId']


    def getDcmReport(self,report_id):

        # Get File ID
        request = self.service.reports().get(profileId=self.profile_id, reportId=report_id)
        response = request.execute()
        #print(json.dumps(response, indent=4))

        # Update date range
        self.updateDcmReport(report_id, response['lastModifiedTime'], response['name'], response['ownerProfileId'], response['accountId'])

        # Create instance of report
        response = self.service.reports().run(profileId=self.profile_id, reportId=report_id).execute()

        # Get report and download
        sleep = 60
        start_time = time.time()
        while True:
            report_file = self.service.files().get(reportId=report_id, fileId=response['id']).execute()

            status = report_file['status']
            print(status)
            if status == 'REPORT_AVAILABLE':
                print('File status is %s, ready to download.' % status)
                
                out_file = io.FileIO(f'DConversionReport.csv', mode='wb')
                request = self.service.files().get_media(reportId=report_id, fileId=response['id'])
                downloader = http.MediaIoBaseDownload(out_file, request, chunksize=CHUNK_SIZE)
                
                download_finished = False
                while download_finished is False:
                    _, download_finished = downloader.next_chunk()
                
                return
            elif status != 'PROCESSING':
                print('File status is %s, processing failed.' % status)
                return
            elif time.time() - start_time > MAX_RETRY_ELAPSED_TIME:
                print('File processing deadline exceeded.')
                return

            #sleep = nextSleepInterval(sleep)
            print('File status is %s, sleeping for %d seconds.' % (status, sleep))
            time.sleep(sleep)

    def updateAds(self, adId):
        
        start = time.time()
        # Get all Ads
        request = self.service.ads().get(profileId=self.profile_id, id=adId)
        response = request.execute()
        #print(json.dumps(response, indent=4), '\n')

        try:
            for ads in response['creativeRotation']['creativeAssignments']:
                ads.pop("richMediaExitOverrides", None)
                
                if ads['clickThroughUrl']['defaultLandingPage'] == True:
                    pass
                else:
                    newAdUrl = urlParse(ads['clickThroughUrl']['customClickThroughUrl'])
                    ads['clickThroughUrl']['customClickThroughUrl'] = newAdUrl
                    ads['clickThroughUrl']['computedClickThroughUrl'] = newAdUrl
        except:
            pass
                
        request = self.service.ads().update(profileId=self.profile_id, body=response)
        response = request.execute()

        end = time.time()
        print(end-start)
        return end-start


    def getAllAds(self):
        request = self.service.ads().list(profileId=self.profile_id, active=True)
        response = request.execute()

        while True:
            try:
                # print(len(response['ads']))
                # print(response['nextPageToken'])
                with open('allDcmAds.json', 'a+') as f:
                    for ad in response['ads']:
                        #if ad['advertiserID'] in advertiserID:
                        #print(ad)
                        json.dump(ad, f)

                if response['ads'] and response['nextPageToken']:
                    request = self.service.ads().list_next(request, response)
                    response = request.execute()
                else:
                    break
            except:
                pass

    
    def getAdvertiser(self, advertiserID):
        #request = self.service.advertisers().list(profileId=self.profile_id)
        request = self.service.advertisers().get(profileId=self.profile_id, id=advertiserID)
        response = request.execute()
        print(response)
        # for i in response['advertisers']:
        #     print(i,'\n')

    def updateDcmReport(self, report_id, lastmodtime, name, ownerProfileId, dcm_account):
        end_date = date.today() - timedelta(days=1)
        start_date = end_date

        report_request_body = {
            "accountId": dcm_account,
            "id": report_id,
            "lastModifiedTime": lastmodtime,
            "name": name,
            "ownerProfileId": ownerProfileId,
            "type": "FLOODLIGHT",
            "floodlightCriteria": {
                "dateRange": {
                    'startDate': start_date.strftime('%Y-%m-%d'),
                    'endDate': end_date.strftime('%Y-%m-%d')
                },
                "floodlightConfigId": {
                    "kind": "dfareporting#dimensionValue",
                    "etag": "",
                    "dimensionName": "floodlightConfigId",
                    "value": "",
                    "matchType": "EXACT"
                },
                "dimensions": [
                    {
                        "kind": "dfareporting#sortedDimension",
                        "name": "activity"
                    },
                    {
                        "kind": "dfareporting#sortedDimension",
                        "name": "date"
                    },

                ],
                "dimensionFilters": [
                    {
                        "kind": "reporting#dimensionValue",
                        "etag": "",
                        "dimensionName": "activity",
                        "id": "",
                        "matchType": "EXACT"
                    },
                ],
                "reportProperties": {
                    "includeUnattributedIPConversions": 'false',
                    "includeUnattributedCookieConversions": 'true'
                },   
                    "metricNames": [
                        "floodlightImpressions"
                    ]
                }
            }

        request = self.service.reports().update(profileId=self.profile_id, reportId=report_id,body=report_request_body)
        response = request.execute()
    
#Takes most recently generated report and finds values below x
    def ReportStuff(self):
        df1 = pd.read_csv('DConversionReport.csv',skiprows=35)
        df2 = pd.read_csv('EConversionReport.csv',skiprows=24)
    
        allData = pd.concat([df1, df2],ignore_index=True)
        #print(allData)
        newList = []
        newdict = {}
        #find activity and impressions in dataFrame(report) and compare to threshold of same activity
        for i in allData.index:
            newList.append([allData['Activity'][i],allData['Floodlight Impressions'][i]])
            newdict[allData['Activity'][i]] = allData['Floodlight Impressions'][i]
        #print(newList)
        #print(newdict)
        #print(Thresholds)
     
        lowfloods = ""
        missingfloods = ""
        #print(newdict)
        #print(Thresholds)
        
        for activity in newdict:
            if activity in Thresholds:
                #print(activity)
                #print(Thresholds[k])
                #print(newdict[k])
                if Thresholds[activity] > newdict[activity]:
                    lowfloods += str(activity) + " " + str(newdict[activity]) + " impressions are below Threshold " + str(Thresholds[activity]) + '\n'
                    #print("Bad")
                else:
                    print("Threshold exists for activity in report")
            elif activity == "Grand Total:":
                next
            else:
                lowfloods += str(activity) + " Activity is not found in Report" + '\n'
                #print(activity)
        for activity in Thresholds:
            #print(activity)
            if activity in newdict:
                #print(activity)
                print(" Threshold activity in report")
            else:
                missingfloods += str(activity) + " Is not found in the report, Likely no Impressions yesterday " + str(date.today() - timedelta(days=1)) + '\n'
                #print(activity + " Threshold activity missing from report")    

        message = ("Floodlights below Threshold" + '\n' + "{}" + '\n' + "Floodlights not found in report" + '\n' + "{}").format(lowfloods,missingfloods)
        
        #empty string to store result     
        
        #Set Threshold for each floodlight and then compare impression to that
        #floods += item[0] + " impressions" + " " + str(item[2]) + '\n'

        #print(message)
        return message
        
    def send_slack_msg(self,message):
        """Posts a slack message to the appropriate channel
        Arguements:
            message - The message to be posted to Slack
        Return:
            No return, but the message will be posted to the appropriate channel
        
        """
        response = client.chat_postMessage(
                channel="12345",
                text=message
            )
    
if __name__ == '__main__':
    #try:
    dcmAPI = DcmAPI(sys.argv)
    #getDcmReport(service)
    ###### Are report IDs the same?
    dcmAPI.getDcmReport('12345')
    message = dcmAPI.ReportStuff()
    dcmAPI.send_slack_msg(message)
    #Missing = dcmAPI.AreFloodlightsActive()
    #dcmAPI.slack_test("Msg Success")

    
                 
