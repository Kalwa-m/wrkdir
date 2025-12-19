from tika import parser
import pandas as pd
import requests
import time
import os,shutil
import zipfile
from tabula import read_pdf
from urllib.request import urlretrieve
from selenium import webdriver
import logging
import sys
from rpaebbills.instance import common, mailing_new
from rpaebbills.lib import QuerryManager
from datetime import datetime
import re
from selenium.webdriver.common.by import By
import camelot
from eb_bills.Utils import  CustomList
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains

class GjpgvclNew:
    # ---------variable define----------
    logger = None
    webUrl = 'https://www.pgvcl.com/index.php'
    OlderThan2019 = 0
    SaveData = 0
    UnSaveData = 0
    NoNewDownload = 0
    LoginFailed = 0
    DownloadDone = 0
    ParsingDone = 0
    BilNotAvl = 0
    meter_Reading_Miss_Match = 0
    ec_flag = 0
    units_flag = 0
    TotalAccountID = 0
    meter_change = 0
    old_Meter_No = None
    old_Meter_StartReading = None
    old_Meter_EndReading = None
    old_Meter_TotalUnit = None
    LoadType = None
    KWH_KVAH = None
    kvahStart = '0'
    kvahEnd = '0'
    consumed_kvah = '0'
    ErrDf, df_login_failed, df_download_failed, df_parsing_failed, df_dbquery_failed, df_seportalissue, df_oldbill, df_othererrors = None, None, None, None, None, None, None, None
    df_outlier = None
    df = None
    df1 = None
    Account_df = None
    browser = None
    session = None
    error_dic = {}
    data_summary = pd.DataFrame()
    custom = None
    error_summary = pd.DataFrame()
    pdf_name = None


    def __init__(self, AccountId, billDate,url,parsingFlag,fromDate,toDate,file_link=None,discom_name='Upclonline_Urban',api=None, job_id = None,client_id=60):
        self.job_id = job_id
        self.api = api
        self.client_id = client_id
        self.discom_id = 1469
        start = datetime.now().strftime('%d-%m-%Y %H:%M:%S')
        self.logger = logging.getLogger(__name__)
        self.logger.setLevel(logging.INFO)
        file_handler = logging.FileHandler(filename=time.strftime(common.get_log_path('GJPGVCLDiscom')))
        formatter = logging.Formatter('%(levelname)s : %(name)s : %(message)s')
        file_handler.setFormatter(formatter)
        self.logger.addHandler(file_handler)
        self.ErrDf, self.df_login_failed, self.df_download_failed, self.df_parsing_failed, self.df_dbquery_failed, self.df_seportalissue, self.df_oldbill, self.df_othererrors, self.df_validationFlag,self.df_outlier  = common.get_mail_dataframe()
        self.custom = CustomList()
        try:

            if parsingFlag == 1:
                self.download_bill(AccountId)
            elif parsingFlag ==2 :
                self.parsebillThroughFolder(file_link, discom_name,client_id=client_id)
                self.data_summary = self.custom.get_df()

            else:
                self.parseBillThtoughAPI(AccountId, billDate,url,fromDate,toDate)
        except Exception as e:
            exc_type, exc_obj, exc_tb = sys.exc_info()  # exc_tb.tb_linenoo
            print(exc_tb.tb_lineno)
            self.ErrDf = self.ErrDf.append({"Error Message": "Downloading Not Completed", "Exception": str(e)},
                                           ignore_index=True)
            # Summary DataFrame show all summary table.
        if api != None:
            self.error_summary = pd.concat(
                [self.error_summary, self.df_login_failed, self.df_dbquery_failed, self.df_download_failed
                    , self.df_parsing_failed,self.df_seportalissue],
                axis=0)
            print("concat successfull")
        else:
            if parsingFlag == 1:
                Summary = mailing_new.GetMailSummary(TotalAccountID=self.TotalAccountID,
                                                     OlderThan_6month=len(self.df_oldbill),
                                                     login_failed_count=len(self.df_login_failed),
                                                     NoNewDownload=self.NoNewDownload, DownloadDone=self.DownloadDone,
                                                     DownloadFail=len(self.df_download_failed),
                                                     ParsingDone=self.ParsingDone,
                                                     ParsingError=len(self.df_parsing_failed),
                                                     DB_query_failed=len(self.df_dbquery_failed)
                                                     , BilNotAvl=self.BilNotAvl,
                                                     SEPortalIssue_count=len(self.df_seportalissue)
                                                     , other_error_count=len(self.df_othererrors),
                                                     df_validationFlag=len(self.df_validationFlag),
                                                     df_outlier=len(self.df_outlier))

                result = {'ErrDf': self.ErrDf, 'Summary': Summary, 'df_login_failed': self.df_login_failed,
                          'df_download_failed': self.df_download_failed, 'df_oldbill': self.df_oldbill,
                          'df_seportalissue': self.df_seportalissue
                    , 'df_parsing_failed': self.df_parsing_failed, 'df_dbquery_failed': self.df_dbquery_failed,
                          'df_othererror': self.df_othererrors, 'df_validationFlag': self.df_validationFlag,'df_outlier': self.df_outlier}
                end = datetime.now().strftime('%d-%m-%Y %H:%M:%S')
                mailing_new.NewSendMail_RunInfo(result, "GJ(PGVCL) discom job has been run successfully", "GJ(PGVCl)",start,end,client_id=client_id)

    ##function to upload bills to AST portal from SE portal
    def download_bill(self,AccountId):
        try:
            # Query to get all site login details for the disco
            query = "exec usp_EBBilldownloading_sites 'www.pgvcl.com'"
            # declare all variable to increasing counting of concern buckets
            self.SaveData, self.UnSaveData, self.OlderThan2019, self.olderthen_6monthbill, self.DownloadDone, self.NoNewDownload, self.BilNotAvl, self.DownloadFail = 0, 0, 0, 0, 0, 0, 0, 0
            self.ParsingError, self.ParsingDone, self.SEPortalIssue = 0, 0, 0
            url = 'www.pgvcl.com'
            Account_df = None

            if 'list' in str(type(AccountId)):
                for acc in AccountId:
                    qry = f"exec usp_EBBilldownloading_sites '{url}', '{acc}',{self.client_id}"
                    Account_df = pd.concat([Account_df, QuerryManager.getdata(qry)], ignore_index=True)
            elif AccountId == 'all':
                qry = f"exec usp_EBBilldownloading_sites '{url}',null,{self.client_id}"
                Account_df = QuerryManager.getdata(qry)
            else:
                qry = f"exec usp_EBBilldownloading_sites '{url}', '{AccountId}',{self.client_id},@IsOverride=2"
                Account_df = QuerryManager.getdata(qry)


            # self.Account_df = self.Account_df[30:60].reset_index(drop=True)
            # Account_df = Account_df.loc[Account_df['CustomerSiteID'] == '010283']
            self.logger.info("Query executed for login details")
            Account_df['BillDate'] = pd.to_datetime(Account_df['BillDate']).dt.date
            Account_df['BillDueDate'] = pd.to_datetime(Account_df['BillDueDate']).dt.date
            self.TotalAccountID = len(Account_df)  # counting no of sites where tried for bill downloading
            print(self.TotalAccountID)
            # code to setup chrome option
            chrome_options = common.get_chrome_driver_optionGUI()
            chrome_options.add_argument("--ignore-certificate-errors")
            chrome_options.add_argument("--allow-running-insecure-content")
            chrome_options.add_argument("--disable-web-security")
            screenshot_path = common.get_local_path() + "PGVCL_Errors"
            errorpath = None
            for i in range(len(Account_df)):
                try:
                    try:
                        if os.path.exists(screenshot_path):
                            shutil.rmtree(screenshot_path)
                            time.sleep(1)
                        # Create the directory
                        os.makedirs(screenshot_path)
                    except Exception as ex:
                        print(ex)
                    self.browser = webdriver.Chrome(service=Service(common.get_driver_path()), options=chrome_options)
                    print(Account_df.loc[i, 'AccountId'])
                    if str(Account_df.loc[i, 'AccountId']).strip() == '0' or str(Account_df.loc[i, 'AccountId']).strip() == '':
                        _msg = 'Invalid Credentials'
                        self.df_login_failed = common.error_Dataframe(df=self.df_login_failed,
                                                                      CustomerSiteID=str(
                                                                          Account_df.loc[i, 'CustomerSiteID'])
                                                                      , AccountId=str(Account_df.loc[i, 'AccountId']),
                                                                      userid=str(Account_df.loc[i, 'userid'])
                                                                      , Password=str(Account_df.loc[i, 'Password']),
                                                                      _ex='0 value in Account id',
                                                                      lineno=114, _msg=_msg,
                                                                      weburl=self.webUrl)
                        QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                             ErrorMsg=_msg, Error_image_path=errorpath,
                                                             Ex=str("The account Id in Master is empty"),
                                                             site_id=str(Account_df.loc[i, 'Site_Id']))

                        try:
                            self.browser.quit()
                        except:
                            pass
                        continue
                    CustomerSiteID = str(Account_df.loc[i, 'CustomerSiteID'])
                    Site_Id = Account_df.loc[i, 'Site_Id']
                    Site_Id = str(Site_Id)
                    AccId = Account_df.loc[i, 'AccountId']
                    AccId = str(AccId)
                    Billing_cycle = str(Account_df.loc[i, 'BillingCycle']).strip()
                    Password = Account_df.loc[i, 'Password']
                    Password = str(Password)
                    billduedate='None'
                    for file in os.listdir(common.get_default_download_dr()):
                        if (file.startswith("PGVCL-eBill-" + AccId) or file.startswith("Bill view") or file.startswith(
                                "PGVCL-Bill")) and file.endswith(".pdf"):
                            latest_file = common.get_default_download_dr() + file
                            os.remove(latest_file)
                    ##Making end reading date of last month's bill to start reading date of current month's bill
                    try:
                        meterReadingStartDate = common.convertDateTimeInGivenFormate(
                            str(Account_df.loc[i, 'Billing_End_Date']).strip(), '%Y-%m-%d')
                        if str(meterReadingStartDate) == 'NaT':
                            meterReadingStartDate = 'None'
                    except:
                        meterReadingStartDate = 'None'
                    self.browser.get(self.webUrl)
                    self.session = requests.Session()
                    # headers = {
                    #     'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/77.0.3865.120 Safari/537.36'}
                    # # headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/75.0.3770.142 Safari/537.36'}
                    # self.session.headers = headers
                    # url = self.session.get(self.webUrl)
                    headers = {
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/77.0.3865.120 Safari/537.36'
                    }
                    self.session.headers.update(headers)
                    url = self.session.get(self.webUrl, verify=False)
                    ##Checking If website is working or not
                    if url.status_code != 200:
                        _msg = "This is Portal issue bill page not open"
                        try:
                            # tdate = datetime.today().strptime('%Y-%m-%d')
                            tdate = datetime.today().date()
                            CustomerSiteID = str(Account_df.loc[i, 'CustomerSiteID'])
                            screenshot_img = screenshot_path + f"{CustomerSiteID}-{tdate}.png"
                            self.browser.save_screenshot(screenshot_img)
                            errorpath, tmp_filename, object_name = QuerryManager.uploadErrorFile(
                                _date=tdate,
                                customersiteid=CustomerSiteID,
                                filetype='png',
                                tmp_filename=screenshot_img)
                            print(errorpath)
                        except Exception as e:
                            print(e)
                        self.df_seportalissue = common.error_Dataframe(df=self.df_seportalissue,
                                                                       CustomerSiteID=str(
                                                                           self.Account_df.loc[i, 'CustomerSiteID'])
                                                                       , AccountId=str(
                                Account_df.loc[i, 'AccountId']),
                                                                       userid=str(Account_df.loc[i, 'userid'])
                                                                       ,
                                                                       Password=str(Account_df.loc[i, 'Password']),
                                                                       _ex=str(url.status_code),
                                                                       lineno=0, _msg=_msg, weburl=self.webUrl)
                        QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                             ErrorMsg=_msg, Error_image_path=errorpath,
                                                             Ex=str("This is Portal issue bill page not open"),
                                                             site_id=str(Account_df.loc[i, 'Site_Id']))

                        self.browser.quit()
                        continue
                except Exception as ex:
                    _msg = "This is Portal issue bill page not open"
                    try:
                        # tdate = datetime.today().strptime('%Y-%m-%d')
                        tdate = datetime.today().date()
                        CustomerSiteID = str(Account_df.loc[i, 'CustomerSiteID'])
                        screenshot_img = screenshot_path + f"{CustomerSiteID}-{tdate}.png"
                        self.browser.save_screenshot(screenshot_img)
                        errorpath, tmp_filename, object_name = QuerryManager.uploadErrorFile(
                            _date=tdate,
                            customersiteid=CustomerSiteID,
                            filetype='png',
                            tmp_filename=screenshot_img)
                        print(errorpath)
                    except Exception as e:
                        print(e)
                    self.BilNotAvl = self.BilNotAvl + 1
                    self.logger.error(str(ex))
                    exc_type, exc_obj, exc_tb = sys.exc_info()
                    self.df_login_failed = common.error_Dataframe(df=self.df_login_failed,
                                                                   CustomerSiteID=str(
                                                                       Account_df.loc[i, 'CustomerSiteID'])
                                                                   , AccountId=str(Account_df.loc[i, 'AccountId']),
                                                                   userid=str(Account_df.loc[i, 'userid'])
                                                                   , Password=str(Account_df.loc[i, 'Password']),
                                                                   _ex=str(ex),
                                                                   lineno=exc_tb.tb_lineno, _msg=_msg,
                                                                   weburl=self.webUrl)
                    QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                         ErrorMsg=_msg, Error_image_path=errorpath,
                                                         Ex=str("This is Portal issue bill page not open"),
                                                         site_id=str(Account_df.loc[i, 'Site_Id']))
                    # self.session.cookies.clear()
                    self.browser.quit()
                    continue
                # start coding if SE porta has been open successfully then make login by passing all login details

                try:
                    time.sleep(5)
                    # self.browser.find_element(By.XPATH,"//*[contains(@type,'button') and text()='Close']").click()
                    time.sleep(2)
                    try:
                        self.browser.find_elements(By.XPATH, "//*[contains(@type,'button') and text()='Close']")[
                            -1].click()
                    except Exception as ex:
                        print(ex)
                        pass

                    time.sleep(2)
                    try:
                        # Locate the element
                        link_element = self.browser.find_element(By.XPATH, "//a[contains(text(), 'View/Pay Bill')]")

                        # Scroll to the element
                        actions = ActionChains(self.browser)
                        actions.move_to_element(link_element).perform()
                        link_element.click()
                    except Exception as ex:
                        print(ex)
                    try:
                        self.browser.find_element(By.PARTIAL_LINK_TEXT, 'Consumer Bill View').click()
                    except Exception as ex:
                        print(ex)
                    time.sleep(3)
                    self.browser.switch_to.window(self.browser.window_handles[1])
                    ##Logging In on SE portal
                    acNo = self.browser.find_element(By.NAME,'txtcno')
                    acNo.send_keys(AccId)
                    time.sleep(10)

                    ##Data site key for recaptcha
                    site_key = self.browser.find_element(By.XPATH,
                        '//*[@id="frmsearch"]/table/tbody/tr[3]/td/div').get_attribute('data-sitekey')

                    print('Data Site Key :',site_key)
                    ##calling captcha solving service api
                    recaptcha_api_url='http://azcaptcha.com/in.php?key=yp9pkvjyctwmhcnfxz87zrqqbmdl3gjf&method=userrecaptcha&googlekey={}&pageurl=https://www.pgvcl.com/consumer/billview/'.format(str(site_key))
                    request_code=requests.get(recaptcha_api_url).content
                    balance_check=re.search(r"(?<=b')(.*)(?=')",str(request_code)).group()

                    if 'ERROR_USER_BALANCE_ZERO'==str(balance_check):
                        raise Exception('No balance left for recaptcha...')
                    request_code=re.search(r"(?<=b')(.*)(?=')",str(request_code)).group().split('|')
                    request_status=request_code[0]
                    ##Extracted request key for solving captcha
                    request_key=request_code[1]
                    print('Request Status :',request_status)
                    print('Request Key :', request_key)
                    ##Checking if request has returned any error
                    if request_status.lower()=='ok':
                        time.sleep(20)
                        recaptcha_request = 'http://azcaptcha.com/res.php?key=yp9pkvjyctwmhcnfxz87zrqqbmdl3gjf&action=get&id={}'.format(
                            str(request_key))
                        # for w in range(0,50):
                        ##Waiting till captcha solves
                        wait_counter=0
                        while True:
                            ##Calling service api again with request key
                            recaptcha_request_call=requests.get(recaptcha_request).content
                            request_stat = re.search(r"(?<=b')(.*)(?=')", str(recaptcha_request_call)).group()
                            print(request_stat)
                            if 'ERROR_CAPTCHA_UNSOLVABLE'==str(request_stat):
                                solved_captcha_key = ''
                                break
                            elif 'OK' in str(request_stat):
                                request_stat1=request_stat.split('|')
                                solved_captcha_key=request_stat1[1]
                                print('Solved Captcha Key :',solved_captcha_key)
                                break
                            else:
                                solved_captcha_key=''
                                # print('Error :',recaptcha_request_call)
                                ##Waiting for 10 seconds...
                                time.sleep(10)
                                ##Stop checking after 15 minutes
                                wait_counter=wait_counter+1
                                if wait_counter==90:
                                    break

                        if solved_captcha_key=='':
                                _msg = "Login Failed"
                                try:
                                    # tdate = datetime.today().strptime('%Y-%m-%d')
                                    tdate = datetime.today().date()
                                    CustomerSiteID = str(Account_df.loc[i, 'CustomerSiteID'])
                                    screenshot_img = screenshot_path + f"{CustomerSiteID}-{tdate}.png"
                                    self.browser.save_screenshot(screenshot_img)
                                    errorpath, tmp_filename, object_name = QuerryManager.uploadErrorFile(
                                        _date=tdate,
                                        customersiteid=CustomerSiteID,
                                        filetype='png',
                                        tmp_filename=screenshot_img)
                                    print(errorpath)
                                except Exception as e:
                                    print(e)
                                self.df_login_failed = common.error_Dataframe(df=self.df_login_failed,
                                                                             CustomerSiteID=str(
                                                                                 Account_df.loc[i, 'CustomerSiteID'])
                                                                             , AccountId=str(
                                        Account_df.loc[i, 'AccountId']),
                                                                             userid=str(Account_df.loc[i, 'userid'])
                                                                             , Password=str(
                                        Account_df.loc[i, 'Password']),
                                                                             _ex="Login failed due to Incorrect Captcha",
                                                                             lineno=226, _msg=_msg,
                                                                             weburl=self.webUrl)
                                QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                                     ErrorMsg=_msg, Error_image_path=errorpath,
                                                                     Ex=str("Login attempt  failed due to Incorrect Captcha"),
                                                                     site_id=str(Account_df.loc[i, 'Site_Id']))
                                self.browser.quit()
                                continue

                    else:
                        _msg = "Login Failed"
                        try:
                            # tdate = datetime.today().strptime('%Y-%m-%d')
                            tdate = datetime.today().date()
                            CustomerSiteID = str(Account_df.loc[i, 'CustomerSiteID'])
                            screenshot_img = screenshot_path + f"{CustomerSiteID}-{tdate}.png"
                            self.browser.save_screenshot(screenshot_img)
                            errorpath, tmp_filename, object_name = QuerryManager.uploadErrorFile(
                                _date=tdate,
                                customersiteid=CustomerSiteID,
                                filetype='png',
                                tmp_filename=screenshot_img)
                            print(errorpath)
                        except Exception as e:
                            print(e)
                        self.df_login_failed = common.error_Dataframe(df=self.df_login_failed,
                                                                     CustomerSiteID=str(
                                                                         Account_df.loc[i, 'CustomerSiteID'])
                                                                     , AccountId=str(Account_df.loc[i, 'AccountId']),
                                                                     userid=str(Account_df.loc[i, 'userid'])
                                                                     , Password=str(Account_df.loc[i, 'Password']),
                                                                     _ex="Login failed due to Incorrect Captcha",
                                                                     lineno=242, _msg=_msg,
                                                                     weburl=self.webUrl)
                        QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                             ErrorMsg=_msg, Error_image_path=errorpath,
                                                             Ex=str("Login attempt  failed due to Incorrect Captcha"),
                                                             site_id=str(Account_df.loc[i, 'Site_Id']))
                        self.browser.quit()
                        continue
                    self.browser.execute_script("document.getElementById('g-recaptcha-response').style.display='block';")
                    time.sleep(2)
                    self.browser.find_element(By.ID,'g-recaptcha-response').send_keys(solved_captcha_key)
                    time.sleep(2)
                    self.browser.execute_script(
                        "document.getElementById('g-recaptcha-response').style.display='none';")
                    time.sleep(2)
                    self.browser.find_element(By.ID,"btnsearch").click()
                    time.sleep(14) ##to be changed to 4 sec once uses recaptcha to login

                    # // *[text() = 'Bill Date'] // following::td[1]
                    try:
                        # df = pd.read_html(self.browser.page_source)
                        # B_info = df[1].values
                        # bill_date = B_info[4, 1]
                        # bill_date = common.convertDateTimeWithtext(bill_date)
                        for file in os.listdir(common.get_default_download_dr()):
                            if (file.startswith("PGVCL-eBill-" + AccId) or file.startswith(
                                    "Bill view")) and file.endswith(".pdf"):
                                latest_file = common.get_default_download_dr() + file
                                os.remove(latest_file)
                        self.browser.find_element(By.XPATH,"//*[text()='Download Latest eBill']").click()
                        time.sleep(5)
                        self.browser.switch_to.window(
                            self.browser.window_handles[2])  # switching from one tab to current tab
                        time.sleep(5)

                        bill_date = self.browser.find_element(By.XPATH, "// *[text() = 'Bill Date'] // following::td[1]").text
                        bill_date = datetime.strptime(bill_date,"%d-%m-%Y").date()
                        print(bill_date)



                        # to check if download is needed or not

                        download_needed = common.downloadedNeedOrNot(bill_date, Account_df.BillDate[i])

                        print('Login Successful...')
                    except Exception as ex:
                        _msg = 'This is Portal issue bill page not open'
                        try:
                            # tdate = datetime.today().strptime('%Y-%m-%d')
                            tdate = datetime.today().date()
                            CustomerSiteID = str(Account_df.loc[i, 'CustomerSiteID'])
                            screenshot_img = screenshot_path + f"{CustomerSiteID}-{tdate}.png"
                            self.browser.save_screenshot(screenshot_img)
                            errorpath, tmp_filename, object_name = QuerryManager.uploadErrorFile(
                                _date=tdate,
                                customersiteid=CustomerSiteID,
                                filetype='png',
                                tmp_filename=screenshot_img)
                            print(errorpath)
                        except Exception as e:
                            print(e)
                        exc_type, exc_obj, exc_tb = sys.exc_info()
                        self.df_seportalissue = common.error_Dataframe(df=self.df_seportalissue,
                                                                      CustomerSiteID=str(
                                                                          Account_df.loc[i, 'CustomerSiteID'])
                                                                      , AccountId=str(Account_df.loc[i, 'AccountId']),
                                                                      userid=str(Account_df.loc[i, 'userid'])
                                                                      , Password=str(Account_df.loc[i, 'Password']),
                                                                      _ex=str(ex),
                                                                      lineno=exc_tb.tb_lineno, _msg=_msg,
                                                                      weburl=self.webUrl)
                        QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                             ErrorMsg=_msg, Error_image_path=errorpath,
                                                             Ex=str("This is Portal issue bill page not open"),
                                                             site_id=str(Account_df.loc[i, 'Site_Id']))

                        try:
                            self.browser.quit()
                        except:
                            pass
                        continue

                except Exception as ex:
                    _msg = 'This is Portal issue bill page not open'
                    try:
                        # tdate = datetime.today().strptime('%Y-%m-%d')
                        tdate = datetime.today().date()
                        CustomerSiteID = str(Account_df.loc[i, 'CustomerSiteID'])
                        screenshot_img = screenshot_path + f"{CustomerSiteID}-{tdate}.png"
                        self.browser.save_screenshot(screenshot_img)
                        errorpath, tmp_filename, object_name = QuerryManager.uploadErrorFile(
                            _date=tdate,
                            customersiteid=CustomerSiteID,
                            filetype='png',
                            tmp_filename=screenshot_img)
                        print(errorpath)
                    except Exception as e:
                        print(e)
                    exc_type, exc_obj, exc_tb = sys.exc_info()
                    print(ex)
                    self.logger.error(str(ex))
                    self.df_login_failed = common.error_Dataframe(df=self.df_login_failed,
                                                                  CustomerSiteID=str(
                                                                      Account_df.loc[i, 'CustomerSiteID'])
                                                                  , AccountId=str(Account_df.loc[i, 'AccountId']),
                                                                  userid=str(Account_df.loc[i, 'userid'])
                                                                  , Password=str(Account_df.loc[i, 'Password']),
                                                                  _ex=str(ex),
                                                                  lineno=exc_tb.tb_lineno, _msg=_msg,
                                                                  weburl=self.webUrl)
                    QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                         ErrorMsg=_msg, Error_image_path=errorpath,
                                                         Ex=str("This is Portal issue bill page not open"),
                                                         site_id=str(Account_df.loc[i, 'Site_Id']))
                    # self.session.cookies.clear()
                    self.browser.quit()
                    continue


                # code to start downloading new bill if avl
                try:
                    if download_needed == 'NO':
                        self.NoNewDownload = self.NoNewDownload + 1
                        print("NO download needed")
                        if self.api != 1 and self.api is not None:
                            QuerryManager.update_api_status(job_id=self.job_id, status=1,
                                                            discom_id=self.discom_id,
                                                            customer_site_id=str(CustomerSiteID))
                        ##Checking Overdue bills
                        if Billing_cycle != 'Monthly' and Billing_cycle != 'Bi-Monthly' and Billing_cycle != 'Quarterly':
                            _msg = 'Billing cycle missing'
                            self.df_seportalissue = common.error_Dataframe(df=self.df_seportalissue,
                                                                           CustomerSiteID=str(
                                                                               Account_df.loc[
                                                                                   i, 'CustomerSiteID'])
                                                                           , AccountId=str(
                                    Account_df.loc[i, 'AccountId']),
                                                                           userid=str(Account_df.loc[
                                                                                          i, 'userid'])
                                                                           , Password=str(
                                    Account_df.loc[i, 'Password']),
                                                                           _ex=str(_msg),
                                                                           lineno=0,
                                                                           _msg=_msg, weburl=self.webUrl)
                            QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                                 ErrorMsg=_msg,
                                                                 site_id=str(Account_df.loc[i, 'Site_Id']))

                        exp_bill_date_Det = common.exp_bill_date(Account_df.loc[i, 'BillDate'], Billing_cycle,
                                                                 str(Account_df.loc[i, 'Site_Id']))
                        if exp_bill_date_Det[0] == 2:
                            _msg = str(exp_bill_date_Det[1])
                            self.df_othererrors = common.error_Dataframe(df=self.df_othererrors,
                                                                         CustomerSiteID=str(
                                                                             Account_df.loc[
                                                                                 i, 'CustomerSiteID'])
                                                                         , AccountId=str(
                                    Account_df.loc[i, 'AccountId']),
                                                                         userid=str(Account_df.loc[
                                                                                        i, 'userid'])
                                                                         , Password=str(
                                    Account_df.loc[i, 'Password']),
                                                                         _ex=str(str(exp_bill_date_Det[2])),
                                                                         lineno=0,
                                                                         _msg=_msg, weburl=self.webUrl)
                            QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                                 ErrorMsg=_msg,
                                                                 site_id=str(Account_df.loc[i, 'Site_Id']))

                        else:
                            QuerryManager.update_download_status(download_status=0, parse_status=0, ErrorMsg='NA',
                                                                 site_id=Site_Id)
                            print(exp_bill_date_Det)
                        # self.session.cookies.clear()
                        self.browser.quit()
                        ##Bill pdf downloads to check download needed
                        for file in os.listdir(common.get_default_download_dr()):
                            if file.startswith("PGVCL-eBill-" + AccId) and file.endswith(".pdf"):
                                os.remove(common.get_default_download_dr() + file)
                        continue
                    elif download_needed == 'YES':
                        # **************** upload pdf file******************
                        try:

                            tmp_filename = common.get_default_download_dr() + CustomerSiteID + "-" + str(bill_date) + '.pdf'
                            if os.path.exists(tmp_filename):
                                os.remove(tmp_filename)

                            # self.browser.find_element(By.LINK_TEXT,'Download eBill').click()
                            # try:
                            #     self.browser.find_element_by_xpath(
                            #         '/html/body/div[2]/table[1]/tbody/tr[11]/td/strong/a').click()
                            # except:
                            #     try:
                            #         self.browser.find_element_by_xpath('/html/body/div[2]/table/tbody/tr[8]/td/strong/a').click()
                            #     except:
                            #         self.browser.find_element_by_xpath(
                            #             '/html/body/div[2]/table/tbody/tr[9]/td/strong/a').click()


                            # self.browser.find_element(By.LINK_TEXT, 'Download eBill').click()
                            # time.sleep(5)
                            # self.browser.switch_to.window(
                            #     self.browser.window_handles[2])  # switching from one tab to current tab
                            # time.sleep(5)
                            for file in os.listdir(common.get_default_download_dr()):
                                if (file.startswith("PGVCL-eBill-" + AccId) or file.startswith("Bill view") or file.startswith("PGVCL-Bill") ) and file.endswith(".pdf"):
                                    latest_file = common.get_default_download_dr() + file
                                    os.rename(latest_file, tmp_filename)
                            # for file in os.listdir(common.get_default_download_dr()):
                            #     if (file.startswith("PGVCL-eBill-" + AccId) or file.startswith("Bill view") or file.startswith("PGVCL") ) and file.endswith(".pdf"):
                            #         latest_file = common.get_default_download_dr() + file
                            #         os.rename(latest_file, tmp_filename)
                            tables = camelot.read_pdf(tmp_filename)
                            df1 = read_pdf(tmp_filename, pandas_options={'header': None},encoding='latin-1')
                            file_data = parser.from_file(tmp_filename)

                            time.sleep(2)
                            # self.browser.execute_script('window.print();')


                        except Exception as ex:
                            _msg = "Download Failed"
                            self.logger.error(str(ex))
                            exc_type, exc_obj, exc_tb = sys.exc_info()
                            self.df_download_failed = common.error_Dataframe(df=self.df_download_failed,
                                                                             CustomerSiteID=str(
                                                                                 Account_df.loc[
                                                                                     i, 'CustomerSiteID'])
                                                                             , AccountId=str(
                                    Account_df.loc[i, 'AccountId']),
                                                                             userid=str(
                                                                                 Account_df.loc[i, 'userid'])
                                                                             , Password=str(
                                    Account_df.loc[i, 'Password']),
                                                                             _ex=str(ex),
                                                                             lineno=exc_tb.tb_lineno, _msg=_msg,
                                                                             weburl=self.webUrl)

                            QuerryManager.update_download_status(download_status=1, parse_status=1, ErrorMsg=_msg,
                                                                 site_id=str(Account_df.loc[i, 'Site_Id']))
                            # self.session.cookies.clear()
                            self.browser.quit()
                            continue

                        try:
                            pdfpath, tmp_filename, object_name = QuerryManager.uploadFile(_date=bill_date,
                                                                                          customersiteid=CustomerSiteID,
                                                                                          filetype='pdf',
                                                                                          tmp_filename=tmp_filename)
                            print(pdfpath)
                            os.remove(tmp_filename)

                            self.DownloadDone = self.DownloadDone + 1



                        except Exception as ex:
                            exc_type, exc_obj, exc_tb = sys.exc_info()
                            self.logger.error(str(ex))
                            os.remove(tmp_filename)
                            _msg = "Download Failed"
                            self.df_download_failed = common.error_Dataframe(df=self.df_download_failed,
                                                                         CustomerSiteID=str(
                                                                             Account_df.loc[i, 'CustomerSiteID'])
                                                                         , AccountId=str(
                                    Account_df.loc[i, 'AccountId']),
                                                                         userid=str(Account_df.loc[i, 'userid'])
                                                                         ,
                                                                         Password=str(
                                                                             Account_df.loc[i, 'Password']),
                                                                         _ex=str(ex),
                                                                         lineno=exc_tb.tb_lineno, _msg=_msg,
                                                                         weburl=self.webUrl)
                            QuerryManager.update_download_status(download_status=1, parse_status=1, ErrorMsg=_msg,
                                                                 site_id=str(Account_df.loc[i, 'Site_Id']))
                            # self.session.cookies.clear()
                            self.browser.quit()
                            continue
                        # ***********parsing begins***********

                            ##Parsing using pandas library
                        df = tables[0].df
                        pdf_type = 0

                        try:
                            if df1[0].values[0][1] == "PASCHIM GUJARAT VIJ COMPANY LIMITED":
                                pdf_type = 1
                        except:
                            pdf_type = 0

                        textData = str(file_data['content']).replace('\n\n', '\n')

                        try:
                            consumer_no = re.search(r'(?<=Consumer No:)(.*)', textData).group().strip()
                        except:
                            consumer_no = None

                        print("Consumer No.: ", consumer_no)

                        if consumer_no != AccId:
                            raise Exception (f"Account ID mismatched {consumer_no}!!!")

                        try:
                            self.bill_parse_save_to_db(df,textData, Account_df, i, self.webUrl, self.browser, CustomerSiteID,
                                                       Site_Id, pdfpath, object_name, 0,pdf_type)

                        except Exception as ex:
                            _msg = "Parsing Failed"
                            self.logger.error(str(ex))
                            exc_type, exc_obj, exc_tb = sys.exc_info()
                            self.df_parsing_failed = common.error_Dataframe(df=self.df_parsing_failed,
                                                                            CustomerSiteID=str(
                                                                                Account_df.loc[
                                                                                    i, 'CustomerSiteID'])
                                                                            , AccountId=str(
                                    Account_df.loc[i, 'AccountId']),
                                                                            userid=str(Account_df.loc[i, 'userid'])
                                                                            , Password=str(
                                    Account_df.loc[i, 'Password']),
                                                                            _ex=str(ex),
                                                                            lineno=exc_tb.tb_lineno, _msg=_msg,
                                                                            weburl=self.webUrl)

                except Exception as ex:
                    _msg = "Download Failed"
                    self.logger.error(str(ex))
                    exc_type, exc_obj, exc_tb = sys.exc_info()
                    self.df_download_failed = common.error_Dataframe(df=self.df_download_failed,
                                                                     CustomerSiteID=str(
                                                                         Account_df.loc[i, 'CustomerSiteID'])
                                                                     ,
                                                                     AccountId=str(Account_df.loc[i, 'AccountId']),
                                                                     userid=str(Account_df.loc[i, 'userid'])
                                                                     , Password=str(Account_df.loc[i, 'Password']),
                                                                     _ex=str(ex),
                                                                     lineno=exc_tb.tb_lineno, _msg=_msg,
                                                                     weburl=self.webUrl)

                    QuerryManager.update_download_status(download_status=1, parse_status=1, ErrorMsg=_msg,
                                                         site_id=str(Account_df.loc[i, 'Site_Id']))
                    # self.session.cookies.clear()
                    self.browser.quit()
                    continue

        except Exception as ex:
            self.ErrDf = self.ErrDf.append({"Error Message": "Downloading Not Completed", "Exception": str(ex)},
                                           ignore_index=True)


    ##Function to add errors in othererrors data frame
    def other_error(self,_msg):
        ex='error while parsing pdf'

        self.df_othererrors = common.error_Dataframe(df=self.df_othererrors,
                                                     CustomerSiteID=str(
                                                         self.Account_df.loc[0, 'CustomerSiteID'])
                                                     , AccountId=str(self.Account_df.loc[0, 'AccountId']),
                                                     userid=str(self.Account_df.loc[0, 'userid'])
                                                     ,
                                                     Password=str(
                                                         self.Account_df.loc[0, 'Password']),
                                                     _ex=str(ex),
                                                     lineno=751, _msg=_msg,
                                                     weburl=self.webUrl)

    #---------parse saved bill through api -----------------
    def parseBillThtoughAPI(self, AccountId, billDate, url, fromDate, toDate):
        AccountId = str(AccountId)
        # Query to get all sites if AccountId sent is all else specific site requested by user
        query = "exec usp_GetEBBillsDetails "
        query += "'" + str(AccountId) + "'" + "," + "'" + str(billDate) + "'" + "," + "'" + str(url) + "'," + "'" + str(
            fromDate) + "'," + "'" + str(toDate) + "'"
        self.Account_df = QuerryManager.getdata(query)
        self.Account_df['BillDate'] = pd.to_datetime(self.Account_df['BillDate']).dt.date
        self.Account_df['BillDueDate'] = pd.to_datetime(self.Account_df['BillDueDate']).dt.date
        df = None
        df1 = None
        pdfPath = None
        try:
            for i in range(len(self.Account_df)):
                try:
                    ##Downloading bill for parsing from server
                    response = requests.get(self.Account_df.loc[i, 'Path'], stream=True)
                    pdfPath = os.path.join(common.getFolderpath("APIParseTemp"), "gjpgvcltemp.pdf")
                    # pdfPath = os.path.join(common.getFolderpath("APIParseTemp"), "BHCGF01-2019-05-15.pdf")
                    chunk_size = 2000
                    with open(pdfPath, 'wb') as fd:
                        for chunk in response.iter_content(chunk_size):
                            fd.write(chunk)

                    try:
                        ##Reading pdf using tika library
                        file_data = parser.from_file(pdfPath)
                        # Get files text content
                        textData = file_data['content']
                        # print(textData)
                    except Exception as e:
                        os.remove(pdfPath)
                        print("failed to read pdf from tika= " + str(e))
                        continue
                except Exception as epr:
                    print("path did not found = " + str(epr))
                    continue

                try:
                    os.remove(pdfPath)
                    self.parsePDF(i, textData, self.Account_df.loc[i, 'Path'], self.Account_df.loc[i, 'BillDate'])
                except Exception as epr:
                    print("Getting error position= " + str(i) + " " + str(epr))
                    continue


        except Exception as epr:
            print(str(epr))

        pass

    ##function for Parsing Bill Pdfs uploaded on AST portal and used to update data in db if needed
    def bill_parse_save_to_db(self, df,textData, Account_df, i, webUrl, browser, CustomerSiteID, Site_Id, pdfpath, object_name,
                              update_flag,pdf_type):
        interest_amount, bill_basis = None, None
        address, consumer_no, bill_no, bill_date, last_paid_date, tariff, hpkw, sub_divsion = None, None, None, None, None, None, None, None
        meter_no, past_reading, present_reading, read_diff, MF, total_consumption, max_demand, adjustment_amount = None, None, None, None, None, None, None, None,
        fixed_charges, energy_charges, minimum_charges, reactive_charges, fuel_charges, ed_charges = 0, 0, 0, 0, 0, 0
        meter_charges, delayed_charges, bill_total, arrears, total_amount_due, theft_arrears, litigation_arrears = 0, 0, 0, 0, 0, 0,0
        load_type = 'KWH'
        print("pdf type",pdf_type)
        govt_subs=None

        try:
            if pdf_type == 0:
                try:
                    consumer_no = re.search(r'(?<=Consumer No:)(.*)', textData).group().strip()
                except:
                    consumer_no = None
                try:
                    feeder_code = re.search(r'(?<=Feeder Code:)(.*)(?=Pole)', textData).group().strip()
                except:
                    feeder_code = None
                try:
                    census_code = re.search(r'(?<=Census Code:)(.*)', textData).group().strip()
                except:
                    census_code = None
                try:
                    root_code = re.search(r'(?<=Root Code)(.*)', textData).group().strip()
                except:
                    root_code = None

                try:
                    pole_no = re.search(r'(?<=Pole No.:)(.*)', textData).group().strip()
                except:
                    pole_no = None

                print("Consumer No.: ", consumer_no)

                # try:
                #     govt_subs = re.search(r'(?<=Govt Relief)(.*)', textData).group().strip()
                # except:
                #     govt_subs = None

                try:
                    txt = re.search(r'(?<=Help Line)([\s\S]*?)(?=VILL)', textData).group().strip()
                    txt=txt.split('\n')
                    name=txt[1]
                    address1=txt[2]
                    address1=re.sub(',','',address1)
                except:
                    name = None
                    address1=None
                print("Bill No: ", bill_no)

                try:
                    bill_date = re.search(r'(?<=Bill Date)(.*)', textData).group().strip()
                    bill_date = datetime.strptime(bill_date, '%d-%m-%Y').date()
                except:
                    bill_date = None
                print("Bill Date: ", bill_date)

                try:
                    last_paid_date = re.search(r'(?<=Last Date For\nPayment)(.*)', textData).group().strip()
                    last_paid_date = datetime.strptime(last_paid_date, '%d-%m-%Y').date()
                except:
                    last_paid_date = None

                print("Due Date: ", last_paid_date)

                try:
                    txt = re.search(r'(?<=S.D.\n)(.*)', textData).group().strip().split()
                    tariff = txt[0]
                    hpkw = txt[2]

                except:
                    tariff = None
                    hpkw = None

                print("Tariff: ", tariff)
                print("Load: ", hpkw)

                try:
                    present_reading = re.search(r'(?<=Present)(.*)', textData).group().strip().split()[0]
                except:
                    present_reading = None

                print("End Reading: ", present_reading)

                try:
                    past_reading = re.search(r'(?<=Past)(.*)', textData).group().strip().split()[0]
                except:
                    past_reading = None

                print("Start Reading: ", past_reading)

                try:
                    fixed_charges = re.search(r'(?<=Fixed Chg)(.*)', textData).group().strip().split()
                    fixed_charges = fixed_charges[0] + '.' + fixed_charges[1]
                except:
                    fixed_charges = None

                print("Fixed Charges: ", fixed_charges)

                try:
                    energy_charges = re.search(r'(?<=Energy Chg)(.*)', textData).group().strip().split()
                    energy_charges = energy_charges[0] + '.' + energy_charges[1]
                except:
                    energy_charges = None

                print("Energy Charges: ", energy_charges)

                try:
                    meter_no = re.search(r'(?<=Meter No)(.*)', textData).group().strip().replace(':', '')
                except:
                    meter_no = None
                print("Meter No.", meter_no)

                try:
                    adjustment_amount = re.search(r'(?<=Adjsmnt Amt)(.*)', textData).group().strip()
                except:
                    adjustment_amount = None

                print("Adjustment Amount: ", adjustment_amount)

                try:
                    theft_arrears = re.search(r'(?<=Theft Arrears)(.*)', textData).group().strip()
                except:
                    theft_arrears = None

                print("Theft Arrears: ", theft_arrears)

                try:
                    litigation_arrears = re.search(r'(?<=Litigation Arrears)(.*)', textData).group().strip()
                except:
                    litigation_arrears = None

                print("Litgation Arrears: ", litigation_arrears)

                try:
                    fuel_charges = re.search(r'(?<=Fuel Chg)(.*)', textData).group().strip().split()
                    fuel_charges = fuel_charges[1] + '.' + fuel_charges[2]
                except:
                    fuel_charges = None

                print("Fuel Charges: ", fuel_charges)

                try:
                    ed_charges = re.search(r'(?<=Ed Chg)(.*)', textData).group().strip().split()
                    ed_charges = ed_charges[1] + '.' + ed_charges[2]
                except:
                    ed_charges = None

                print("Electricity Duty:", ed_charges)

                try:
                    delayed_charges = re.search(r'(?<=DPC)(.*)', textData).group().strip().split()
                    delayed_charges = delayed_charges[0] + '.' + delayed_charges[1]
                except:
                    delayed_charges = None

                try:
                    bill_total = re.search(r'(?<=Total \(1 to 9\))(.*)', textData).group().strip().split()
                    bill_total = bill_total[0] + '.' + bill_total[1]
                except:
                    try:
                        bill_total = re.search(r'(?<=Total \(1 to 11\))(.*)', textData).group().strip().split()
                        bill_total = bill_total[0] + '.' + bill_total[1]
                    except:
                        bill_total = None
                print("Current Bill:", bill_total)

                try:
                    total_amount_due = re.search(r'(?<=Total \(12 ± 13-14-15\))(.*)', textData).group().strip().split()
                    total_amount_due = total_amount_due[0] + '.' + total_amount_due[1]
                except:
                    try:
                        total_amount_due = re.search(r'(?<=Total \(14 ± 15-16-17\))(.*)',
                                                     textData).group().strip().split()
                        total_amount_due = total_amount_due[0] + '.' + total_amount_due[1]
                    except:
                        total_amount_due = None

                print("Total Payment After Due Date", total_amount_due)

                try:
                    grand_total = re.search(r'(?<=Total \(10 ± 11\))(.*)', textData).group().strip().split()
                    grand_total = grand_total[0] + '.' + grand_total[1]
                except:
                    try:
                        grand_total = re.search(r'(?<=Total \(12 ± 13\))(.*)', textData).group().strip().split()
                        grand_total = grand_total[0] + '.' + grand_total[1]
                    except:
                        grand_total = None

                print("Total Payment Before Due Date: ", grand_total)

                try:
                    gov_subsidy = re.search(r'(?<=Govt Relief)(.*)', textData).group().strip().split()
                    gov_subsidy = gov_subsidy[0] + '.' + gov_subsidy[1]
                except:
                    gov_subsidy = None
                print("GOv Subsidy: ", gov_subsidy)

                MF = None
                try:
                    MF = re.search(r'(?<=TotalConsumption\nDifference )(.*)', textData).group().strip().split()[0]
                except:
                    MF = None

                print("MF: ", MF)
                try:
                    read_diff = re.search(r'(?<=Difference)(.*)(?=\nReadings)', textData).group().strip().split()[0]
                except:
                    read_diff = None
                print("Total Consumption: ", read_diff)

                try:
                    max_demand = re.search(r'(?<=Meter status\n)(.*)', textData).group().strip()
                except:
                    max_demand = None
                print("Max Demand:", max_demand)

                try:
                    minimum_charges = re.search(r'(?<=Minimum Chg\/UJALA BULB)(.*)', textData).group().strip().split()
                    minimum_charges = minimum_charges[1] + '.' + minimum_charges[2]
                except:
                    minimum_charges = None

                print("Minimum Charges: ", minimum_charges)

                try:
                    reactive_charges = re.search(r'(?<= Reactive Chg )(.*)', textData).group().strip().split()
                    reactive_charges = reactive_charges[0] + '.' + reactive_charges[1]
                except:
                    reactive_charges = 0

                print("Reactive Charges:", reactive_charges)

                try:
                    fuse_charges = re.search(r'(?<=Fuse Misc Chg)(.*)', textData).group().strip().split()
                    fuse_charges = fuse_charges[0] + '.' + fuse_charges[1]
                except:
                    fuse_charges = 0

                print("Fuse Charges: ", fuse_charges)

                other_charges = float(fuse_charges) + float(reactive_charges)

                print("Other Charges: ", other_charges)

                try:
                    address = re.search(r'(?<=Consumer No)(.*)(?=VILL)', textData.replace('\n', ' ')).group().replace(
                        ':', '').strip().split()
                    address = ' '.join(address[1:])
                except:
                    address = None

                print("Address: ", address)

                try:
                    arrears = re.search(r'(?<=Arrears \d{2}-\d{2}-\d{4})(.*)', textData).group().strip()
                    if arrears == '':
                        raise Exception()
                    try:
                        arrears=arrears.replace(' ','.').strip()
                        arrears=re.sub('[^0-9.]','',arrears)
                    except:
                        arrears=None
                except:
                    arrears = None

                print("Arrears :", arrears)

                try:
                    total_amount = re.search(r'(?<=Total \(10 ± 11\))(.*)', textData).group().strip().split()
                    total_amount = total_amount[0] + '.' + total_amount[1]
                except:
                    total_amount = None

                print("Total Amoount: ", total_amount)
            else:
                for m in range(len(df.values)):
                    for n in range(len(df.values[m])):
                        val = str(df.values[m][n])
                        # print(val)
                        if 'ADDRESS' in val:
                            try:
                                address = re.search(r'(?<=ADDRESS)(.*)', val).group().strip()
                                address = re.sub('[:,-]?', '', address)
                            except:
                                address = None
                            print("Address :", address)

                        elif val.replace(' ', '') == 'MeterNo':

                            try:
                                meter_no = df.values[m + 1][n]
                            except:
                                meter_no = None
                            print('Meter No:', meter_no)

                            try:
                                consumer_no = df.values[m + 1][n - 3]
                            except:
                                consumer_no = None
                            print('Consumer No :', consumer_no)


                        elif 'Sub-division ' in val:
                            try:
                                sub_divsion = df.values[m][n + 3]
                                if len(sub_divsion) == 0:
                                    sub_divsion = df.values[m][n + 4]
                            except:
                                    sub_divsion = None
                            print('Sub Divsion :', sub_divsion)

                        elif 'Bill No' in val and 'Bill Date' in str(df.values[m + 1][n]):
                            try:
                                bill_no = df.values[m][n + 3]
                                if bill_no == '':
                                    bill_no = df.values[m][n + 4]
                            except:
                                    bill_no = None

                            print("Bill No :", bill_no)

                        elif 'Bill Date' in val:
                            try:
                                bill_date = df.values[m][n + 3]
                                bill_date = datetime.strptime(bill_date,'%d-%m-%Y').date()
                            except:
                                try:
                                    bill_date = df.values[m][n + 4]
                                    bill_date = datetime.strptime(bill_date, '%d-%m-%Y').date()
                                except:
                                    bill_date = None
                            print('Bill Date :', bill_date)

                        elif 'Last Date' in val:
                            try:
                                last_paid_date = df.values[m][n + 3]
                                last_paid_date = datetime.strptime(last_paid_date,'%d-%m-%Y').date()
                            except:
                                try:
                                    last_paid_date = df.values[m][n + 4]
                                    last_paid_date = datetime.strptime(last_paid_date, '%d-%m-%Y').date()
                                except:
                                    last_paid_date = None
                            print("Last Paid Date:", last_paid_date)

                        elif 'Seasonal' in val:
                            val_txt = str(df.values[m + 1][n]).split('\n')
                            print(val_txt)

                            try:
                                tariff = val_txt[0]
                                hpkw = val_txt[1]
                                days = val_txt[-2]
                                sd = val_txt[-1]
                                if hpkw.isalpha():
                                    hpkw = val_txt[2]
                                if tariff == 'WWSP':
                                    load_type = 'HP'
                                else:
                                    load_type = 'KW'
                            except:
                                tariff = None
                                hpkw = None
                                days = None
                                sd = None
                            print('Tariff :', tariff)
                            print("HP/KW :", hpkw)
                            print('Days :', days)
                            print('sd :', sd)

                        elif 'Present Reading' == val:
                            try:
                                present_reading = df.values[m][n + 3]
                            except:
                                present_reading = None
                            print('present_reading :', present_reading)




                        elif 'Past Reading' == val:
                            try:
                                past_reading = df.values[m][n + 3]
                            except:
                                past_reading = None
                            print('past_reading :', past_reading)

                        elif 'Total' in val and 'Consump' in val:
                            try:
                                total_consumption = df.values[m][n + 3]
                            except:
                                total_consumption = None
                            print('total_consumption :', total_consumption)

                            try:
                                read_diff = df.values[m - 2][n + 3]
                            except:
                                read_diff = None
                            print("Read Diff:", read_diff)


                        elif 'Max Demand' == val:
                            try:
                                max_demand = df.values[m][n + 3]
                            except:
                                max_demand = None
                            print('Max demand:', max_demand)

                        elif 'Average Max' in val:
                            try:
                                avg_max_demand = df.values[m][n + 3]
                            except:
                                avg_max_demand = None
                            print('avg_max_demand :', avg_max_demand)

                        elif 'Total Company' in val:
                            try:
                                company_charges = df.values[m][n + 3]
                            except:
                                company_charges = None
                            print("Total Company Chagres :", company_charges)

                        elif val.replace(' ', '').strip() == 'ProvisionalBillAmount':
                            try:
                                provision_bill_amount = df.values[m][n + 3]
                            except:
                                provision_bill_amount = None

                        elif 'Adjustment Amount' == val:
                            try:
                                adjustment_amount = df.values[m][n + 3]
                            except:
                                adjustment_amount = None
                            print("adjustment_amount", adjustment_amount)

                        elif 'Fixed Charges' == val:
                            try:
                                fixed_charges = df.values[m][n + 3]
                                print("fc :",fixed_charges)
                            except:
                                try:
                                    fixed_charges = df.values[m][n + 2]
                                except:
                                    fixed_charges = None
                            print('fixed_charges :', fixed_charges)

                        elif 'Energy Charges' == val:
                            try:
                                energy_charges = df.values[m][n + 3]
                            except:
                                try:
                                    energy_charges = df.values[m][n + 2]
                                except:
                                    energy_charges = None
                            print('energy_charges:', energy_charges)

                        elif 'Ujala' in val:
                            try:
                                minimum_charges = df.values[m][n + 3]
                            except:
                                try:
                                    minimum_charges = df.values[m][n + 2]
                                except:
                                    minimum_charges = None
                            print("Ujala Charges :", minimum_charges)

                            try:
                                reactive_charges = df.values[m + 1][n + 3]
                            except:
                                try:
                                    reactive_charges = df.values[m + 1][n + 2]
                                except:
                                    reactive_charges = None
                            print("Reactive Charges:", reactive_charges)
                        elif 'Fuel Charges' in val:
                            try:
                                fuel_charges = df.values[m][n + 3]
                            except:
                                try:
                                    fuel_charges = df.values[m][n + 2]
                                except:
                                    fuel_charges = None
                            print('fuel_charges :', fuel_charges)

                        elif 'Electricity Duty' in val:
                            try:
                                ed_charges = df.values[m][n + 3]
                            except:
                                try:
                                    ed_charges = df.values[m][n + 2]
                                except:
                                    ed_charges = None
                            print('ed_charges :', ed_charges)

                        elif 'Meter Charges' == val:
                            try:
                                meter_charges = df.values[m][n + 3]
                            except:
                                try:
                                    meter_charges = df.values[m][n + 2]
                                except:
                                    meter_charges = None
                            print('meter_charges :', meter_charges)

                        elif 'Delayed Payment Charges' == val:
                            try:
                                delayed_charges = df.values[m][n + 3]
                            except:
                                try:
                                    delayed_charges = df.values[m][n + 2]
                                except:
                                    delayed_charges = None
                            print('Delayed Payement Charges :', delayed_charges)

                        elif 'Bill Total' == val:
                            try:
                                bill_total = df.values[m][n + 3]
                            except:
                                try:
                                    bill_total = df.values[m][n + 2]
                                except:
                                    bill_total = None
                            print('bill_total :', bill_total)

                        elif 'Arrears on date' in val:
                            try:
                                arrears = df.values[m][n + 3]
                            except:
                                try:
                                    arrears = df.values[m][n + 2]
                                except:
                                    arrears = None
                            print('Arrears :', arrears)

                        elif 'solar' in val:
                            try:
                                solar = df.values[m][n + 3]
                            except:
                                try:
                                    solar = df.values[m][n + 2]
                                except:
                                    solar = None
                            print('Solar Pur. :', solar)

                        elif 'Un-Process' in val:
                            try:
                                unprocesss_payment_amount = df.values[m][n + 3]
                            except:
                                try:
                                    unprocesss_payment_amount = df.values[m][n + 2]
                                except:
                                    unprocesss_payment_amount = None
                            print('unprocesss_payment_amount :', unprocesss_payment_amount)

                        elif 'Grand Total' == val:
                            try:
                                grand_total = df.values[m][n + 3]
                            except:
                                try:
                                    grand_total = df.values[m][n + 2]
                                except:
                                    grand_total = None
                            print("Grand Total :", grand_total)

                        elif 'Govt Relief' == val:
                            try:
                                govt_relief = df.values[m][n + 3]
                            except:
                                try:
                                    govt_relief = df.values[m][n + 2]
                                except:
                                    govt_relief = None
                            print('Govt Relief:', govt_relief)

                        elif 'Total Amount Due' == val:
                            try:
                                total_amount_due = df.values[m][n + 3]
                            except:
                                try:
                                    total_amount_due = df.values[m][n + 2]
                                except:
                                    total_amount_due = None
                            print('Total Amount Due :', total_amount_due)

                        elif 'Interest Amount' == val:
                            try:
                                interest_amount = df.values[m][n + 3]
                            except:
                                try:
                                    interest_amount = df.values[m][n + 2]
                                except:
                                    interest_amount = None

                            if str(interest_amount) == '':
                                interest_amount = None
                            print('Interest Amount:', interest_amount)


                        elif 'The' in val and 'Arrears' in val:
                            try:
                                theft_arrears = df.values[m][n + 3]
                            except:
                                try:
                                    theft_arrears = df.values[m][n + 3]
                                except:
                                    try:
                                        theft_arrears = df.values[m][n + 2]
                                    except:
                                        theft_arrears = None
                            print("Theft Arrears:", theft_arrears)

                        elif 'Li' in val and 'Arrears' in val:
                            try:
                                litigation_arrears = df.values[m][n + 3]
                            except:
                                try:
                                    litigation_arrears = df.values[m][n + 2]
                                except:
                                    litigation_arrears = None
                            print('Litigation Arrears :', litigation_arrears)

                        elif val == 'MF':
                            try:
                                MF = df.values[m][n + 3]
                            except:
                                MF = None
                            print("MF :", MF)

            try:
                # Convert to datatime
                meterReadingStartDate = common.convertDateTimeInGivenFormate(
                    str(Account_df.loc[i, 'Billing_End_Date']).strip(), '%Y-%m-%d')
                if str(meterReadingStartDate) == 'NaT':
                    meterReadingStartDate = 'None'
            except:
                meterReadingStartDate = 'None'
            print("Meter Start reading date:", meterReadingStartDate)

            print("DB Billing_End_Date: ", Account_df.loc[i, 'Billing_End_Date'])

            if read_diff is not None:
               if int(read_diff) > -1 :
                   bill_basis = 'MU'
               else:
                   bill_basis = 'NR'


            try:
                bill_days = (bill_date - meterReadingStartDate).days
            except:
                bill_days=None
            print("Bills Days:", bill_days)

            try:
                billing_month = (bill_date.month - meterReadingStartDate.month)
            except:
                billing_month=None
            print("Bill Month :", billing_month)

            bill_month = bill_date.month
            print("Billing Month", bill_month)

            # -----Validations to check whether the extracted values are of correct data type-----#
            try:
                # Function to check the value is exact int , float or not
                EnergyChargeschk = common.exact_match_int_or_float(str(energy_charges))
                if EnergyChargeschk == False:
                    energy_charges = 'None'
                    raise Exception('Parsed string in EnergyCharges')
                # function to check value is 0 or not
                chk2 = common.checking_value_0(str(energy_charges))
                if chk2 == True:
                    raise Exception('Error extracting EnergyCharges or EnergyCharges is 0')

            except Exception as ex:
                _msg = 'Parsed Error in EnergyCharges'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                # Store errors in df
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                if len(common.findNumberAndFloatValueInString(str(max_demand))) > 1:
                    max_demand = 'None'
                    raise Exception('Multiple values in Actual Demand')


            except Exception as ex:

                _msg = 'Parsing Error'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                # check the value of tarrif is zero and raise exception
                if tariff == 'nan' or tariff == '' or tariff == 'None' or tariff == None or tariff == '0' or tariff == '0.0' or tariff == '0.00':
                    raise Exception('Error extracting Tariff')

            except Exception as ex:
                tariff = 'None'
                _msg = 'Parsing Error'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                # Extract the float value of int in connected load and if the len>1 raise error
                if len(common.findNumberAndFloatValueInString(str(hpkw))) > 1:
                    connected_load = 'None'
                    raise Exception('Multiple values in Load')


            except Exception as ex:

                _msg = 'Parsing Error'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                # Check TotalBillUnitchk is int , float or not
                TotalBillUnitchk = common.exact_match_int_or_float(str(total_consumption))
                if TotalBillUnitchk == False:
                    total_consumed_unit = 'None'
                    raise Exception('Parsed string in TotalBillUnit')
                chk5 = common.checking_value_0(str(total_consumption))
                if chk5 == True:
                    raise Exception('Error extracting TotalBillUnit or TotalBillUnit is 0')

            except Exception as ex:
                _msg = 'Parsed Error in TotalBillUnit'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                EBReadingStartchk = common.exact_match_int_or_float(str(past_reading))
                if EBReadingStartchk == False:
                    past_reading = 'None'
                    raise Exception('Parsed string in start_reading_KWH')
                chk6 = common.checking_value_0(str(past_reading))
                if chk6 == True:
                    raise Exception('Error extracting start_reading_KWH or start_reading_KWH is 0')

            except Exception as ex:
                _msg = 'Parsed Error in start_reading_KWH'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                EBReadingEndchk = common.exact_match_int_or_float(str(present_reading))
                if EBReadingEndchk == False:
                    present_reading = 'None'
                    raise Exception('Parsed string in EBReadingStart')
                chk7 = common.checking_value_0(str(present_reading))
                if chk7 == True:
                    raise Exception('Error extracting end_reading_KWH or end_reading_KWH is 0')

            except Exception as ex:
                _msg = 'Parsed Error in end_reading_KWH'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                ElectricityDutychk = common.exact_match_int_or_float(str(ed_charges))
                if ElectricityDutychk == False:
                    ed_charges = 'None'
                    raise Exception('Parsed string in ElectricityDuty')
                chk11 = common.checking_value_0(str(ed_charges))
                if chk11 == True:
                    raise Exception('Error extracting ElectricityDuty or ElectricityDuty is 0')

            except Exception as ex:
                _msg = 'Parsed Error in ElectricityDuty'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                SubTotalchk = common.exact_match_int_or_float(str(bill_total))
                if SubTotalchk == False:
                    bill_total = 'None'
                    raise Exception('Parsed string in SubTotal')
                chk12 = common.checking_value_0(str(bill_total))
                if chk12 == True:
                    raise Exception('Error extracting SubTotal or SubTotal is 0')

            except Exception as ex:
                _msg = 'Parsed Error in SubTotal'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                TotalArrearschk = common.exact_match_int_or_float(str(arrears))
                if TotalArrearschk == False:
                    arrears = 'None'
                    raise Exception('Parsed string in TotalArrears')

            except Exception as ex:
                _msg = 'Parsed Error in TotalArrears'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                bill_adjusmentchk = common.exact_match_int_or_float(str(adjustment_amount))
                if bill_adjusmentchk == False:
                    adjustment_amount = 'None'
                    raise Exception('Parsed string in bill_adjusment')

            except Exception as ex:
                _msg = 'Parsed Error in bill_adjusment'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                otherDuechk = common.exact_match_int_or_float(str(reactive_charges))
                if otherDuechk == False:
                    reactive_charges = 'None'
                    raise Exception('Parsed string in rebate')

            except Exception as ex:
                _msg = 'Parsed Error in rebate'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                fixed_chargeschk = common.exact_match_int_or_float(str(fixed_charges))
                if fixed_chargeschk == False:
                    fixed_charges = 'None'
                    raise Exception('Parsed string in fixed_charges')
                chk13 = common.checking_value_0(str(fixed_charges))
                if chk13 == True:
                    raise Exception('Error extracting fixed_charges or fixed_charges is 0')

            except Exception as ex:
                _msg = 'Parsed Error in fixed_charges'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                total_payablechk = common.exact_match_int_or_float(str(grand_total))
                if total_payablechk == False:
                    grand_total = 'None'
                    raise Exception('Parsed string in billAmount')

            except Exception as ex:
                _msg = 'Parsed Error in total_payable'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                other_chargechk = common.exact_match_int_or_float(str(reactive_charges))
                if other_chargechk == False:
                    reactive_charges = 'None'
                    raise Exception('Parsed string in other_charge')

            except Exception as ex:
                _msg = 'Parsed Error in other_charge'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

            try:
                surchargechk = common.exact_match_int_or_float(str(delayed_charges))
                if surchargechk == False:
                    delayed_charges = 'None'
                    raise Exception('Parsed string in surcharge')

            except Exception as ex:
                _msg = 'Parsed Error in surcharge'
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_validationFlag = common.error_Dataframe(df=self.df_validationFlag,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                ,
                                                                AccountId=str(
                                                                    Account_df.loc[
                                                                        i, 'AccountId']),
                                                                userid=str(
                                                                    Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno,
                                                                _msg=_msg,
                                                                weburl=self.webUrl)

                ##Comparing meter no from last month's bill with current month's bill
                lastMeterNo = str(Account_df['Meter_No'][0])
                print('Last Meter No : ', lastMeterNo)
                LastOldKWHReading = str(Account_df['Last_KWH'][0])
                LastNewKWHReading = str(Account_df['Current_KWH'][0])
                LastTotalUnits = str(Account_df['Total_Unit'][0])
                if str(lastMeterNo) != 'None' and str(meter_no) != 'None':
                    zerochk = common.checking_value_0(str(lastMeterNo))
                    zerochk1 = common.checking_value_0(str(meter_no))
                    if zerochk == False and zerochk1 == False:
                        if meter_no != lastMeterNo:
                            self.meter_change = 1
                            self.old_Meter_No = lastMeterNo
                            self.old_Meter_StartReading = LastOldKWHReading
                            self.old_Meter_EndReading = LastNewKWHReading
                            self.old_Meter_TotalUnit = LastTotalUnits

            self.ParsingDone += 1
            print("Parsing Done Successfully")

            try:
                res, _msg = QuerryManager.save_data_to_db_new(site_id=Site_Id, path=object_name,Billing_Name=name,address=address1,
                                                          invoiceno=bill_no, billdate=bill_date,BookFolioNo=feeder_code,BillingUnitCode=census_code,DTC=root_code
                                                          ,stategov_subsidery=gov_subsidy,
                                                          total_arrear= arrears
                                                          , consumerid=consumer_no, subdivision=sub_divsion,
                                                          billduedate=last_paid_date, meterno=meter_no,
                                                          KWH_reading_old=past_reading,KVAH_reading_new=0,
                                                          KWH_reading_new=present_reading,KVAH_reading_old=0,
                                                          consumed_KWH=read_diff,consumed_KVAH=0,
                                                          total_consumed_unit=read_diff,
                                                          billmonth=bill_month,
                                                          energy_charges=energy_charges,
                                                          fixed_charges=fixed_charges,KWH_KVAH='KWH',
                                                          multiplying_factor=MF,
                                                          meterrent=meter_charges,
                                                          other_charges=reactive_charges,
                                                          minimum_charges=minimum_charges,
                                                          electricity_duty=ed_charges,
                                                          arrear_count=theft_arrears,
                                                          billng_month=billing_month
                                                          , meter_reading_start_date= meterReadingStartDate,
                                                          meter_reading_end_date=bill_date,
                                                          ActualNoofdays=bill_days,
                                                          meter_change=self.meter_change,
                                                          old_Meter_No=self.old_Meter_No,
                                                          total_payble_amount2=grand_total,
                                                          old_Meter_StartReading=self.old_Meter_StartReading,
                                                          old_Meter_EndReading=self.old_Meter_EndReading,
                                                          old_Meter_TotalUnit=self.old_Meter_TotalUnit,
                                                          arrear_energy_charges=litigation_arrears,
                                                          sub_total=bill_total, gross_total=total_amount_due,
                                                          security_intrest=interest_amount,
                                                          current_bill_amount=bill_total,
                                                          total_payble_amount_after_duedate=total_amount_due,
                                                          total_payble_amount=total_amount_due,
                                                          lpf_surcharge=delayed_charges,
                                                          bill_adjusment=adjustment_amount, tariff=tariff,
                                                          connected_load=hpkw,
                                                          LoadType= load_type,Load_KW=hpkw,
                                                          billingtype=bill_basis,
                                                          fuel_Cost_adjusment_chg=fuel_charges,
                                                          actual_demand=max_demand, rebate=0, updateFlag = update_flag
                                                              ,script_path = __file__)
                print(res,_msg)

                if (res == 1):
                    self.custom.insertion(new_bills=str(Account_df.loc[i, 'CustomerSiteID']))
                    print("Data has been uploaded to database")

                    print(_msg + " of siteid ", CustomerSiteID)
                    QuerryManager.update_download_status(download_status=0, parse_status=0, ErrorMsg='NA',
                                                         site_id=Site_Id)
                    if self.api != 1 and self.api is not None:
                        QuerryManager.update_api_status(job_id=self.job_id, status=1, discom_id=self.discom_id,
                                                        customer_site_id=str(self.Account_df.loc[i, 'CustomerSiteID']))

                    pass

                elif (res == 2):
                    self.custom.insertion(no_bills=str(Account_df.loc[i, 'CustomerSiteID']))
                    # increment no new download by 1 if download not needed and update the status in db
                    self.NoNewDownload = self.NoNewDownload + 1
                    print(_msg + " for the siteid ", CustomerSiteID)
                    QuerryManager.update_download_status(download_status=0, parse_status=0, ErrorMsg='NA',
                                                         site_id=Site_Id)
                    if self.api != 1 and self.api is not None:
                        QuerryManager.update_api_status(job_id=self.job_id, status=0, discom_id=self.discom_id,
                                                        customer_site_id=str(self.Account_df.loc[i, 'CustomerSiteID']))
                    pass
                elif (res == 3):

                    self.DownloadDone = self.DownloadDone + 1
                    print(_msg + " of siteid ", CustomerSiteID)
                    QuerryManager.update_download_status(download_status=0, parse_status=0, ErrorMsg='NA',
                                                         site_id=Site_Id)
                    if self.api != 1 and self.api is not None:
                        QuerryManager.update_api_status(job_id=self.job_id, status=1, discom_id=self.discom_id,
                                                        customer_site_id=str(self.Account_df.loc[i, 'CustomerSiteID']))
                else:
                    ##To check if bill is uploaded or not
                    # res = 0
                    time.sleep(6)
                    AccId = str(Account_df.loc[i, 'AccountId'])
                    # Stored query to getting all data from db havinf site www.ugvcl.com
                    query_1 = "exec usp_EBBilldownloading_sites_copy 'www.pgvcl.com'"
                    query_1 = query_1 + ",'" + AccId + "'"
                    BillDf = QuerryManager.getdata(query_1)
                    BillDf['BillDate'] = pd.to_datetime(BillDf['BillDate']).dt.date
                    Billdownloadfailed = common.downloadedNeedOrNot(bill_date,
                                                                    BillDf.BillDate[0])
                    if Billdownloadfailed == 'NO':
                        self.custom.insertion(new_bills=str(Account_df.loc[i, 'CustomerSiteID']))
                        self.SaveData = self.SaveData + 1
                        print("Billing details has been saved into database of siteid =",
                              CustomerSiteID)
                        QuerryManager.update_download_status(download_status=0, parse_status=0,
                                                             ErrorMsg='NA',
                                                             site_id=str(Account_df.loc[i, 'Site_Id']))
                        if self.api != 1 and self.api is not None:
                            QuerryManager.update_api_status(job_id=self.job_id, status=1, discom_id=self.discom_id,
                                                            customer_site_id=str(
                                                                self.Account_df.loc[i, 'CustomerSiteID']))
                    else:
                       raise Exception ("DB Query Failed")

            except Exception as ex:
                print(ex)

                print("Billing details has not been saved into database of siteid ", CustomerSiteID)
                _msg = "DB Query Failed"
                self.custom.insertion(error_bills=f"{self.pdf_name} : {_msg}")
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.df_dbquery_failed = common.error_Dataframe(df=self.df_dbquery_failed,
                                                                CustomerSiteID=str(
                                                                    Account_df.loc[
                                                                        i, 'CustomerSiteID'])
                                                                , AccountId=str(
                        Account_df.loc[i, 'AccountId']),
                                                                userid=str(Account_df.loc[i, 'userid'])
                                                                , Password=str(
                        Account_df.loc[i, 'Password']),
                                                                _ex=str(ex),
                                                                lineno=exc_tb.tb_lineno, _msg=_msg,
                                                                weburl=self.webUrl)
                QuerryManager.update_download_status(download_status=1, parse_status=1,
                                                     ErrorMsg='Data not saved into database',
                                                     site_id=Site_Id)

                # self.session.cookies.clear()
                self.browser.quit()

            ##function to upload bills to AST portal from SE portal
        except  Exception as e:
            _msg = 'Parsing Failed'
            self.custom.insertion(error_bills=f"{self.pdf_name} : Parsing Failed")
            exc_type, exc_obj, exc_tb = sys.exc_info()
            print(exc_tb.tb_lineno)
            self.df_parsing_failed = common.error_Dataframe(df=self.df_parsing_failed,
                                                            CustomerSiteID=str(
                                                                Account_df.loc[i, 'CustomerSiteID'])
                                                            ,
                                                            AccountId=str(
                                                                Account_df.loc[i, 'AccountId']),
                                                            userid=str(Account_df.loc[i, 'userid'])
                                                            ,
                                                            Password=str(Account_df.loc[i, 'Password']),
                                                            _ex=str(ex),
                                                            lineno=exc_tb.tb_lineno, _msg=_msg,
                                                            weburl=webUrl)

            QuerryManager.update_download_status(download_status=0, parse_status=1, ErrorMsg=_msg,
                                                 site_id=str(Account_df.loc[i, 'Site_Id']))



    def parsebillThroughFolder(self, file_link, discom_name,client_id=60):
            try:
                # Making directory in which downloaded folder with bills will be saved
                fol_path = common.get_local_path() + 'FolderParseTemp/' + discom_name
                time.sleep(2)
                #Removing directory if present
                # if os.path.exists(fol_path):
                #     shutil.rmtree(fol_path)
                #     time.sleep(1)
                #     os.mkdir(fol_path)
                # else:
                #     os.mkdir(fol_path)
            except Exception as e:
                self.custom.insertion(error_bills='Error in extracting zip file')
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.error_dic['Error_msg'] = 'Error while creating download directory ' + 'due to ' + str(
                    e) + ' at line no ' + str(exc_tb.tb_lineno)
                return None
            # try:
            #     #Downloading zip file from AWS server
            #     urlretrieve(file_link, f"{fol_path}/{discom_name}.zip")
            # except Exception as e:
            #     self.custom.insertion(error_bills='Error in extracting zip file')
            #     exc_type, exc_obj, exc_tb = sys.exc_info()
            #     self.error_dic['Error_msg'] = 'Error in downloading zip file from server ' + 'due to ' + str(
            #         e) + ' at line no ' + str(exc_tb.tb_lineno)
            #
            #     return None
            # try:
            #     ##Unzipping downloaded file
            #     with zipfile.ZipFile(f"{fol_path}/{discom_name}.zip", 'r') as zip_ref:
            #         zip_ref.extractall(fol_path)
            # except Exception as e:
            #     self.custom.insertion(error_bills='Error in extracting zip file')
            #     exc_type, exc_obj, exc_tb = sys.exc_info()
            #     self.error_dic['Error_msg'] = 'Error unzipping file ' + 'due to ' + str(
            #         e) + ' at line no ' + str(exc_tb.tb_lineno)
            #     return None

            try:
                query = f"exec usp_GridBillAutoDownloadSites 1, 'www.pgvcl.com' ,null,{client_id},@ISOverride=2"
                AccountId = str('all')
                if AccountId != 'all':
                    query = query + ",'" + AccountId + "'"

                Account_df_master = QuerryManager.getdata(query)

            except Exception as e:
                self.custom.insertion(error_bills='Unable to connect Database!!')
                self.error_dic['Error_msg'] = 'Error extracting master data ' + 'due to ' + str(e)
                return None
            try:

                ##Storing pdf in names in an array
                bills = []
                for path, subdirs, files in os.walk(fol_path):
                    for name in files:
                        print(os.path.join(path, name))
                        bills.append(os.path.join(path, name))

                ##Looping in array to parse bills
                for file_name in bills:  # *.pdf
                    if file_name.endswith('.pdf'):
                        # print(file_name)
                        try:
                            pdf_name = file_name.split('/')[-1]
                        except:
                            pdf_name = file_name.split('\\')[-1]
                        print(pdf_name)
                        self.pdf_name = str(pdf_name)
                        try:
                            ##Reading pdf using tika library
                            pdf_type = 0
                            tables = camelot.read_pdf(file_name)
                            df = tables[0].df
                            df1 = read_pdf(file_name, pandas_options={'header': None},encoding='latin-1')
                            try:
                                if df1[0].values[0][1] == "PASCHIM GUJARAT VIJ COMPANY LIMITED":
                                    pdf_type = 1
                            except:
                                pdf_type = 0
                            file_data = parser.from_file(file_name)
                            textData = str(file_data['content']).replace('\n\n', '\n')
                            print(textData)


                        except Exception as e:
                            print(e)
                            self.custom.insertion(error_bills=f"{self.pdf_name} : Unable to read PDF")
                            os.remove(file_name)
                            self.error_dic[pdf_name] = 'Error reading pdf ' + 'due to ' + str(e)
                            continue

                        try:
                            consumer_no = None
                            BillDate = None

                            if pdf_type == 0:
                                try:
                                    consumer_no = re.search(r'(?<=Consumer No:)(.*)', textData).group().strip()
                                except:
                                    consumer_no = None

                                print("Consumer No.: ", consumer_no)

                                try:
                                    BillDate = re.search(r'(?<=Bill Date)(.*)', textData).group().strip()
                                    BillDate = datetime.strptime(BillDate, '%d-%m-%Y').date()
                                except:
                                    BillDate = None
                                print("Bill Date: ", BillDate)
                            else:
                                for m in range(len(df.values)):
                                    for n in range(len(df.values[m])):
                                        val = str(df.values[m][n])
                                        # print(val)

                                        if 'Customer No' in val and consumer_no is None:
                                            try:
                                                consumer_no = df.values[m + 1][n]
                                            except:
                                                consumer_no = None
                                        if 'Consumer No' in val and consumer_no is None:
                                            try:
                                                consumer_no = df.values[m + 1][n]
                                            except:
                                                consumer_no = None


                                        elif 'Bill Date' in val:
                                            try:
                                                BillDate = datetime.strptime(df.values[m][n + 3], "%d-%m-%Y").date()
                                            except:
                                                try:
                                                    BillDate = datetime.strptime(df.values[m][n + 4], "%d-%m-%Y").date()
                                                except:
                                                    BillDate = None
                            # try:
                            #     # universal pattern: works with or without colon, and both date formats
                            #     bill_date_match = re.search(
                            #         r"Bill\s*Date[:\s]*([0-9]{2}-[0-9]{2}-[0-9]{4}|[0-9]{4}-[0-9]{2}-[0-9]{2})",
                            #         textData,
                            #         re.IGNORECASE
                            #     )
                            #
                            #     if bill_date_match:
                            #         raw_date = bill_date_match.group(1)
                            #
                            #         # Normalize YYYY-MM-DD --> DD-MM-YYYY
                            #         if re.match(r"\d{4}-\d{2}-\d{2}", raw_date):
                            #             y, m, d = raw_date.split('-')
                            #             raw_date = f"{d}-{m}-{y}"
                            #
                            #         BillDate = datetime.strptime(raw_date, "%d-%m-%Y").date()
                            #     else:
                            #         BillDate = None
                            #
                            # except Exception as e:
                            #     BillDate = None

                            print('consumer_no :', consumer_no)
                            print('BillDate :', BillDate)



                            if consumer_no is None or BillDate is None:
                                raise Exception("Unable to extract AccountId/BillDate")
                        except Exception as e:
                            self.custom.insertion(error_bills=f"{self.pdf_name} : Unable to extract AccountId/BillDate")
                            self.error_dic[pdf_name] = 'Error parsing consumer no or bill date ' + 'due to ' + str(e)
                            continue

                        ##Checking if extracted account no exists in master data
                        self.Account_df = Account_df_master.loc[Account_df_master['AccountId'] == consumer_no]
                        if len(self.Account_df) == 1:
                            try:
                                print('Account Id {} matched in db'.format(consumer_no))
                                self.Account_df = self.Account_df.reset_index(drop=True)
                                CustomerSiteID = str(self.Account_df['CustomerSiteID'].values[0])
                                Site_Id = str(self.Account_df['Site_Id'].values[0])
                                self.Account_df['BillDate'] = pd.to_datetime(self.Account_df['BillDate']).dt.date
                                Account_df_bill_date = self.Account_df['BillDate'].values[0]
                                download_needed = common.downloadedNeedOrNot(BillDate, Account_df_bill_date)
                                print('Download needed : ',download_needed)

                                download_needed = 'YES'

                                if download_needed == 'NO':
                                    print("no download needed")
                                    try:
                                        os.remove(file_name)
                                    except:
                                        pass
                                    self.custom.insertion(no_bills=CustomerSiteID)
                                    if self.api != 1 and self.api is not None:
                                        QuerryManager.update_api_status(job_id=self.job_id, status=1,
                                                                        discom_id=self.discom_id,
                                                                        customer_site_id=str(CustomerSiteID))
                                    continue

                                elif download_needed == 'YES':
                                    ##Uploading pdf from folder
                                    try:
                                        tmp_filename = fol_path + '/' + CustomerSiteID + "-" + str(BillDate) + '.pdf'
                                        time.sleep(2)
                                        os.rename(file_name, tmp_filename)
                                        print(tmp_filename)

                                        pdfpath, tmp_filename, object_name = QuerryManager.uploadFile(_date=BillDate,
                                                                                                   customersiteid=CustomerSiteID,
                                                                                                   filetype='pdf',
                                                                                                   tmp_filename=tmp_filename)
                                        print(pdfpath)
                                    except Exception as ex:
                                        self.custom.insertion(error_bills=f"{self.pdf_name} : Download Failed")
                                        print(ex)
                                        exc_type, exc_obj, exc_tb = sys.exc_info()
                                        print(exc_tb.tb_lineno)
                                        continue

                                    try:
                                        ##Calling function parse bills

                                        self.bill_parse_save_to_db(df,textData,self.Account_df, 0, self.webUrl, self.browser,
                                                                   CustomerSiteID,
                                                                   Site_Id, pdfpath, object_name, 0,pdf_type)


                                    except Exception as epr:
                                        self.custom.insertion(
                                            error_bills=f"{self.pdf_name} : Unable to extract AccountId/BillDate")
                                        self.error_dic[
                                            pdf_name] = 'Getting error ' + 'due to ' + str(epr)
                                        continue
                            except Exception as e:
                                print(e)
                                exc_type, exc_obj, exc_tb = sys.exc_info()
                                print(exc_tb.tb_lineno)
                                continue

                        else:
                            self.custom.insertion(error_bills=f"{self.pdf_name} : Account ID not matched with Database")
                            print('Account Id {} not found in db'.format(consumer_no))
                            self.error_dic[
                                pdf_name] = 'Account Id {} not found in db'.format(consumer_no)
                            continue

                if os.path.exists(fol_path):
                    time.sleep(1)
                    shutil.rmtree(fol_path)
                    print(f"{fol_path} : Deleted")
                return None

            except Exception as e:
                print(str(e))
                self.custom.insertion(error_bills=self.pdf_name)
                exc_type, exc_obj, exc_tb = sys.exc_info()
                self.error_dic['Error_msg'] = 'Error while reading pdf from directory ' + 'due to ' + str(
                    e) + ' at line no ' + str(exc_tb.tb_lineno)
                return None

# GjpgvclNew('all', '', '', 1, '', '')89669059852,37614005465,31009178970
# GjpgvclNew('76842016630', '', '', 1, '', '',client_id=69)
GjpgvclNew('all', '', '', 2, '', '', '', discom_name='pgvcl',client_id=60)
# print(GjpgvclNew.data_summary)

# 6LfYjxkbAAAAAEBfOf0zVM15Bnl0WvgDQU7VLNo-
