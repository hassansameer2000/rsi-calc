#!/usr/bin/env python
# coding: utf-8

import numpy as np
import pandas as pd
import pandas_ta as pta
import datetime as dt
import warnings
import yfinance as yf
from dateutil.relativedelta import relativedelta 

#warnings.simplefilter(action="ignore", category=SettingWithCopyWarning)
warnings.simplefilter(action='ignore', category=FutureWarning)
warnings.simplefilter(action='ignore', category=pd.errors.PerformanceWarning)
warnings.filterwarnings("ignore")

import sys
#sys.path.insert(1,'../../../../')
import utils # type: ignore

def download_data(start_date,end_date):
    df                 = pd.read_csv("scrips_latest.csv")
    df                 = df.replace(np.nan, '', regex=True)
    count_input_scrip  = df.shape[1]-1

    count_scrip        = df.shape[1]-1
    #name_scrip         = df.columns.values+".NS"
    name_scrip         = np.array([f"{col}.BO" if str(col).isdigit() else f"{col}.NS" for col in df.columns])
    data               = yf.download(name_scrip[1:count_scrip+1].tolist(), 
                                    start=start_date,end=end_date,auto_adjust=False)['Close']
    print(data.tail())
    #step = 100
    #data = pd.DataFrame()
    #for i in range(0,count_scrip,step):
    #    print("downloading scrips "+str(i+1)+" to "+str(i+step))
    #    tickers = name_scrip[i+1:i+step+1].tolist()
    #    data_temp      = yf.download(tickers,start=model_start_date,end=test_end_date)['Close']
    #    data = pd.concat([data, data_temp],axis=1,join="outer")
    data.columns       = data.columns.str[0:-3]
    count_output_scrip = data.shape[1]
    
    if count_output_scrip < count_input_scrip: #date is index in output
        return False
    elif data.shape[0] <= 0: #no data from yfinance
        return False
    else:
        data           = data.round(2)
        data['date']   = data.index
        data['date']   = pd.to_datetime(data['date'],format="%Y-%m-%d").dt.strftime("%Y-%m-%d")
        data           = data.reset_index(drop=True)
        data           = data[data.columns.insert(0,"date")[0:data.columns.shape[0]]]
        data           = data.replace(np.nan, '', regex=True)
        data           = data.reset_index(drop=True)
        
        last_date = data['date'][data.shape[0]-1]
        current_time = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cut_off_time = last_date+" 20:00:00"
        if (cut_off_time > current_time):
            data.drop(data.tail(1).index,inplace=True)  
        data = data.replace('', np.nan, regex=True)
        data.dropna(axis=0, inplace=True, thresh=2)
        data = data.ffill()
        data = data.replace(np.nan, '', regex=True)
        data.to_csv("rsi_data.csv",index=False)
        print(data.tail())
        return True

def get_buy_signal(df):
    
    df_temp = df.copy()
    df_temp['<min'] = (df_temp['rsi']<rsi_low).astype(int)
    df_temp['>min'] = (df_temp['rsi']>rsi_low).astype(int)   
    df_temp['p1-p2 buy'] = df_temp['>min'].rolling(buy_p1+1).sum() - df_temp['>min'].rolling(buy_p2+1).sum()
    df_temp['p2-p3 buy'] = df_temp['<min'].rolling(buy_p2+1).sum() - df_temp['<min'].rolling(buy_p3+1).sum()
    df_temp['p3-0 buy']  = df_temp['>min'].rolling(buy_p3+1).sum() - df_temp['>min'].rolling(0+1).sum()
    df_temp['buy'] = np.where((df_temp['p1-p2 buy'] > (buy_p1-buy_p2)*threshold) &
                              (df_temp['p2-p3 buy'] > (buy_p2-buy_p3)*threshold) & 
                              (df_temp['p3-0 buy']  >  (buy_p3-0)*threshold), 
                                'buy','')
    return df_temp['buy']

def get_sell_signal(df):
    
    df_temp = df.copy()
    df_temp['<max'] = (df_temp['rsi']<rsi_high).astype(int)
    df_temp['>max'] = (df_temp['rsi']>rsi_high).astype(int)
    df_temp['p1-p2 sell'] = df_temp['<max'].rolling(sell_p1+1).sum() - df_temp['<max'].rolling(sell_p2+1).sum()
    df_temp['p2-p3 sell'] = df_temp['>max'].rolling(sell_p2+1).sum() - df_temp['>max'].rolling(sell_p3+1).sum()
    df_temp['p3-0 sell']  = df_temp['<max'].rolling(sell_p3+1).sum() - df_temp['<max'].rolling(0+1).sum()
    df_temp['sell'] = np.where((df_temp['p1-p2 sell'] > (sell_p1-sell_p2)*threshold) &
                              (df_temp['p2-p3 sell']  > (sell_p2-sell_p3)*threshold) & 
                              (df_temp['p3-0 sell']   > (sell_p3-0)*threshold), 
                                'sell','')
    return df_temp['sell']

def get_recommendation():

    start_time1 = dt.datetime.now().strftime("%H:%M:%S")

    # GET RSI VALUES
    print("******* getting rsi ******** ")

    df_data = pd.read_csv("rsi_data.csv")
    print(df_data.tail())
    #df_data = df_data[df_data['date'] <= (pd.to_datetime(last_date_g, format='%d-%m-%Y')).strftime('%Y-%m-%d')] # OFF FOR DAILY RUN
    df_data['date'] = (pd.to_datetime(df_data['date'], format='%Y-%m-%d')).dt.strftime('%d-%m-%Y') #from CSV file
    df_data.index = df_data['date']

    scrips = list(df_data.columns.values)
    scrip_count = len(scrips)-1

    df_rsi = pd.DataFrame()
    df_rsi['date'] = df_data['date']
    df_rsi.index = df_rsi['date']

    for scrip_index in range(0,scrip_count):
        scrip = utils.print_scrip(scrips,scrip_index,scrip_count)
        df_temp = pd.DataFrame()
        df_temp['price'] = df_data.iloc[:, scrip_index+1]
        if df_temp['price'].replace('', np.nan, regex=True).isnull().all():
            df_rsi[scrip] = 0
        else:
            df_temp.dropna(subset=['price'], inplace=True)
            df_rsi[scrip] = pta.rsi(pd.to_numeric(df_temp['price']), length=rsi_period_g)

    #print(df_rsi)
    df_rsi.to_csv('rsi_values.csv',index=False)
    print(df_rsi.tail())

    # GET BUY/SELL RECOMMENDATION BASED ON MIN-MAX THRESHOLD CROSSOVERS
    print("******* getting buy/sell reco ******** ")

    df_reco = pd.DataFrame()
    df_reco['date'] = df_rsi['date']
    df_reco.index = df_reco['date']

    for scrip_index in range(0,scrip_count):
        scrip = utils.print_scrip(scrips,scrip_index,scrip_count)
        df_temp = pd.DataFrame()
        df_temp['rsi'] = df_rsi.iloc[:, scrip_index+1]
        df_temp.dropna(subset=['rsi'], inplace=True)

        df_temp['buy'] = get_buy_signal(df_temp)
        df_temp['sell'] = get_sell_signal(df_temp)

        df_temp['sgn1'] = df_temp['buy']+df_temp['sell']
        df_reco[scrip] = df_temp['sgn1']

    #print(df_reco)
    df_reco.to_csv('rsi_reco_all.csv',index=False)
    print(df_reco.tail())

    print("******* Removing duplicate recommendations ******** ")
    df_reco2 = df_reco.copy()
    for col in df_reco.columns[1:]:
        df_reco[col] = df_reco2[col].where(df_reco2[col] != df_reco2[col].shift(1), '')
    df_reco.to_csv("rsi_reco.csv", index=False)
    print(df_reco.tail())

    print("******* Getting reco counts by date ******** ")
    df_reco2 = df_reco.copy()
    df_reco2["buy_count"] = (df_reco2.iloc[:,1:] == "buy").sum(axis=1)
    df_reco2["sell_count"] = (df_reco2.iloc[:,1:] == "sell").sum(axis=1)
    df_reco2.iloc[:, [0, -2, -1]].to_csv("rsi_reco_count.csv", index=False)

    print("******* Sending email ******** ")
    html,date = utils.get_html(df_reco,model_name_g)
    #utils.save_html(html,date,model_name_g)
    utils.send_email(html,date,model_name_g) # ON FOR DAILY RUN
    #utils.send_email_attachment(html,date,model_name_g)
    print(html) # OFF FOR DAILY RUN
    return

# FLAGS TO CONTROL EXECUTION
yf_download = True # True FOR DAILY RUN
get_reco = True # True FOR DAILY RUN
run_test = False # False FOR DAILY RUN
append_to_analysis_consolidated = False

# VARIABLES USED IN ALL MODELS
count_thread_g = 4
start_date_g = '01-01-2008' #'01-04-2007'
start_month_inc_g = 3  #216 #12   #3 # from one test period to next, what is the difference in start period
end_month_inc_g   = 42  #12  #5*12 #5*12 #207 from 04-2007 to 06-2024 # for each test period what is the difference between start to end, grows as a multiple of this, 3 to 6 to 9 etc
end_month_inc_multiply_g = True # increase end_month in multiples or not
last_date_g = '30-06-2026' #'31-12-2022' #'30-06-2023'
last_date_g = dt.date.today().strftime("%d-%m-%Y")
#end_month_inc_g  = relativedelta(dt.datetime.strptime(last_date_g, "%d-%m-%Y").date(), dt.datetime.strptime(start_date_g, "%d-%m-%Y").date()).years * 12 + \
#                   relativedelta(dt.datetime.strptime(last_date_g, "%d-%m-%Y").date(), dt.datetime.strptime(start_date_g, "%d-%m-%Y").date()).months + 1
model_name_g = "rsi"
invest_g = 10000.0

# VARIABLES USED IN THIS MODEL
rsi_period_g = 14
buy_p1 = 30 #50 #30
buy_p2 = 15 #25 #15
buy_p3 = 3  #5  #3
sell_p1 = 30 #50 #30
sell_p2 = 15 #25 #15
sell_p3 = 3  #5  #3
rsi_low = 30
rsi_high = 70
threshold = 0.75
utils.copy_to_file_array["rsi_buy_p1"] = buy_p1
utils.copy_to_file_array["rsi_buy_p2"] = buy_p2
utils.copy_to_file_array["rsi_buy_p3"] = buy_p3
utils.copy_to_file_array["rsi_sell_p1"] = sell_p1
utils.copy_to_file_array["rsi_sell_p2"] = sell_p2
utils.copy_to_file_array["rsi_sell_p3"] = sell_p3

if __name__ == "__main__":

    # GET DATA
    if (yf_download == False):
        print("******* skipping downloading data ******** ")
    else:
        print("******* getting data ******** ")
        status = download_data('2002-07-01',(pd.to_datetime(dt.date.today(),format="%Y-%m-%d")+pd.DateOffset(days=1)).strftime('%Y-%m-%d'))
        if (status == False):
            print("******* data download not proper; exiting ******** ")
            exit()
    
    # GET RECOMMENDATION
    if (get_reco == False):
        print("******* skipping getting recommendation ******** ")
    else:
        print("******* getting recommendation ******** ")
        get_recommendation()
    '''
    # RUN TEST
    if (run_test == False):
        print("******* skipping running test ******** ")
    else:
        print("******* running tests ******** ")
        # GET ARGUMENTS
        print("******* getting arguments ******** ")
        args = utils.get_arguments(start_date_g, start_month_inc_g, end_month_inc_g, count_thread_g, last_date_g, 
                                   model_name_g, invest_g, utils.copy_to_file_array, append_to_analysis_consolidated, end_month_inc_multiply_g) # second row is not used in func, to be passed on to run_test
        print("Arguments returned: "+str(args))
        # return format: start_date_start,start_date_end,start_month_inc_g,end_month_inc_g,thread_id,total_combo_in_thread,
        #                model_name_g,invest_g,utils.copy_to_file_array,last_date_g,append_to_analysis_consolidated]
        
        count_thread_g = len(args)
        print("Number of threads: "+str(count_thread_g))

        #exit()
        
        print("******* Duplicating files ******** ")
        utils.duplicate_files('rsi_reco','.csv',count_thread_g,start_from=1)

        #utils.run_test(args[0][1],args[-1][2],start_month_inc_g,end_month_inc_g,1,pd.DataFrame(args).iloc[:,4].sum(),
        #               model_name_g,invest_g,utils.copy_to_file_array,last_date_g,append_to_analysis_consolidated)

        import multiprocessing
        manager = multiprocessing.Manager()
        lock = manager.Lock()
        with multiprocessing.get_context('spawn').Pool() as p:
            p.starmap(utils.run_test,args)
            p.close()
            p.join()

        print("******* Consolidating files ******** ")
        utils.consolidate_files('rsi_analysis_consolidated','.csv',count_thread_g,start_from=1)
        utils.consolidate_files('rsi_analysis_summary_consolidated','.csv',count_thread_g,start_from=1)
        utils.consolidate_files('rsi_by_date_consolidated','.csv',count_thread_g,start_from=1)

        print("******* Deleting files ******** ")
        utils.delete_files('rsi_analysis_consolidated','.csv',count_thread_g,start_from=1)
        utils.delete_files('rsi_analysis_summary_consolidated','.csv',count_thread_g,start_from=1)
        utils.delete_files('rsi_by_date_consolidated','.csv',count_thread_g,start_from=1)
        utils.delete_files('rsi_analysis','.csv',count_thread_g,start_from=1)
        utils.delete_files('rsi_analysis_summary','.csv',count_thread_g,start_from=1)
        utils.delete_files('rsi_reco','.csv',count_thread_g,start_from=1)

        print("******* Execution complete ******** ")
        '''
