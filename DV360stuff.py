#Borrowed from Sinan
from email import message
from appscript import app, k
import ssl
import os.path
from traceback import FrameSummary
import requests
import sys, json, io
from datetime import date, timedelta, datetime
from googleapiclient import sample_tools, http, discovery
import random, time
from urllib.parse import urlparse
import pandas as pd
#from slack import WebClient
pd.options.mode.chained_assignment = None  # default='warn'
import traceback


# Create Slack Web Client
#slack_token = 'Get Token'
# dss-adops-affiliate Slack Channel Id
#channel_id = '1234'
#client = WebClient(token=slack_token)

### Double Click Manager ###
API_NAME = 'displayvideo'
API_VERSION = 'v2'
API_SCOPES = ['https://www.googleapis.com/auth/display-video',]

#report_id = config.config['report_id']
CHUNK_SIZE = 32 * 1024 * 1024

# Minimum amount of time between polling requests. Defaults to 10 seconds.
MIN_RETRY_INTERVAL = 10
# Maximum amount of time between polling requests. Defaults to 10 minutes.
MAX_RETRY_INTERVAL = 10 * 60
# Maximum amount of time to spend polling. Defaults to 1 hour.
MAX_RETRY_ELAPSED_TIME = 60 * 60

Thresholds = {} #dictionary of items and reporting limits/thresholds

class DV360API:

    def __init__(self, argv):
        self.service, self.flags = sample_tools.init(
            argv, API_NAME, API_VERSION, __doc__, __file__, parents=[],
            scope=API_SCOPES)

        # Get profile ID
        #request = self.service.users().list()
        #response = request.execute()
        #self.profile_id = response['items'][0]['userId']
    def getlineitem(self, AdvertiserId, lineItem):
        #Prompt for line item ID
        #prompt for advertiser ID
        #Check creative status, end date, budget? 
        #print(AdvertiserId,lineItem)
        request = self.service.advertisers().lineItems().get(
        advertiserId= AdvertiserId,
        lineItemId= str(lineItem)
        )
        response = request.execute()
        #print(response)
        #print(response["entityStatus"])
        startdate = date(int(response["flight"]["dateRange"]["startDate"]["year"]),int(response["flight"]["dateRange"]["startDate"]["month"]),int(response["flight"]["dateRange"]["startDate"]["day"]))
        enddate = date(int(response["flight"]["dateRange"]["endDate"]["year"]),int(response["flight"]["dateRange"]["endDate"]["month"]),int(response["flight"]["dateRange"]["endDate"]["day"]))
        #print("Start:",startdate)
        #print("End:",enddate)
        #print(type(response["flight"]["dateRange"]["startDate"]))
        #print("Budget:",response["budget"]["maxAmount"])
        CreativeID = response["creativeIds"]
        budget = response["budget"]["maxAmount"]
        status = response["entityStatus"]
        lineitemname = response["displayName"]
        #print(CreativeID,",",AdvertiserId,",",lineItem,",",lineitemname,",",budget,",",enddate,",",status)
        return CreativeID, lineitemname, budget, enddate, status

    def getCreativeinfo(self,CreativeID,AdvertiserId):
        for id in CreativeID:
            #print(id)
            request = self.service.advertisers().creatives().get(
            advertiserId= AdvertiserId,
            creativeId= id
            )
            response = request.execute()
            #print(response["reviewStatus"]["approvalStatus"])
            approved = response["reviewStatus"]["approvalStatus"]
            return approved
    def getemail(self):
        outlook = app('Microsoft Outlook')
        outlook.home.items.name
    def getDVaudience(self,AdvertiserId,lineItem):
            request = self.service.advertisers().lineItems().targetingTypes().assignedTargetingOptions().list(
            advertiserId= AdvertiserId,
            lineItemId= str(lineItem),
            targetingType = "TARGETING_TYPE_AUDIENCE_GROUP",
            )
            response = request.execute()
            #print(response.items())
            audienceID = response["assignedTargetingOptions"][0]["audienceGroupDetails"]["includedFirstAndThirdPartyAudienceGroups"][0]["settings"][0]["firstAndThirdPartyAudienceId"]
            #print(audienceID)
            #list(audienceID)
            #NEED to figure out to handle multiple audiences
            #for id in audienceID:
            request = self.service.firstAndThirdPartyAudiences().get(
            firstAndThirdPartyAudienceId = audienceID,
            advertiserId = AdvertiserId,
            )
            response = request.execute()
            try:
                audienceSize = response["displayAudienceSize"]
            except:
                audienceSize = "No Audience size found"
            return audienceSize,audienceID
            #print(response["displayAudienceSize"])
    def makeExcel(self):
        lineItemDF = pd.dataFrame()


        

if __name__ == '__main__':
    #try:
    AdvertiserId = "1234"
    while not (AdvertiserId == ""):
        dv360api = DV360API(sys.argv)
        AdvertiserId = str(input("Advertiser ID: ",))
        if AdvertiserId == "":
            print("No advertiser entered")
            break
        LineItemId = input("Line Item ID for multiple line items use "","" :",)
        newList = LineItemId.split(",")
        lineitemids = [int(i) for i in newList]
        lineitemdf = pd.DataFrame()
        #pd.DataFrame(columns = ["line Item ID","Line Item name","Audience ID","Audience Size","Line Item budget","Line Item enddate","Line Item status","Creative ID","Creative Status"])
        for lineItem in lineitemids:
            CreativeID, lineitemname, budget, enddate, status = dv360api.getlineitem(AdvertiserId,lineItem)
            
            approved = dv360api.getCreativeinfo(CreativeID,AdvertiserId)
            if "retargeting" in lineitemname.lower():
                audienceSize,audienceID = dv360api.getDVaudience(AdvertiserId,lineItem)
            
            #print("Line Item id:",lineItem)
            #print("Line Item name:",lineitemname)
            #try:
                #print("Audience ID:",audienceID)
                #print("Audience Size:",audienceSize)
            #except:
                next
            #print("Line Item budget:",budget)
            #print("Line Item enddate:",enddate)
            #print("Line Item status:",status)
            #print("Creative ID:",CreativeID)
            #print("Creative Status:",approved)
            #{"Line Item id":lineItem, "Line Item name":lineitemname,"Audience ID":audienceID,"Audience Size":audienceSize,"Line Item budget":budget,"Line Item enddate":enddate,"Line Item status":status,"CreativeID":CreativeID,"Creative Status":approved}
            tempDf=pd.DataFrame({"Line Item id":lineItem, "Line Item name":lineitemname,"Audience ID":audienceID,"Audience Size":audienceSize,"Line Item budget":budget,"Line Item enddate":enddate,"Line Item status":status,"CreativeID":CreativeID,"Creative Status":approved},index=[0])
            lineitemdf=pd.concat([tempDf,lineitemdf.loc[:]]).reset_index(drop=True)
            print(lineitemdf)

    print(lineitemdf.head())
            

    
                 
