import numpy as np
import pandas as pd
import datetime as dt
import warnings
import os
from pyxirr import xirr
import smtplib, ssl

#from pandas.core.common import SettingWithCopyWarning
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from os.path import basename
from dateutil.relativedelta import relativedelta

#warnings.simplefilter(action="ignore", category=SettingWithCopyWarning)
warnings.simplefilter(action='ignore', category=FutureWarning)
warnings.simplefilter(action='ignore', category=pd.errors.PerformanceWarning)
warnings.filterwarnings("ignore")

copy_to_file_array = {
    "rsi_buy_p1": 0,
    "rsi_buy_p2": 0,
    "rsi_buy_p3": 0,
    "rsi_sell_p1": 0,
    "rsi_sell_p2": 0,
    "rsi_sell_p3": 0,

    "st_period": 0,
    "st_multiplier": 0,
    "st_rsi_crossover_time_threshold": 0,
    "st_buy_time_threshold": 0,

    "ma_period_g": 0,

    "sr_lead_period_g": 0,
    "sr_lag_period_g": 0,

    "dummy_1": 0,
    "dummy_2": 0
}

data_file_names = {
    "rsi": "rsi_data",
    "st" : "st_data_w_Close",
    "ma" : "ma_data",
    "sr" : "sr_data_Close"
}

reco_file_names = {
    "rsi": "rsi_reco",
    "st" : "st_reco",
    "ma" : "ma_reco",
    "sr" : "sr_reco"
}

model_name_for_email = {
    "rsi": "RSI",
    "st" : "Supertrend",
    "ma" : "Moving Average",
    "sr" : "Support-Resistance"
}

def print_scrip(scrips,scrip_index,scrip_count):
    scrip = scrips[scrip_index+1]
    print("                     ",end='\r')
    print(str(scrip_index+1)+"/"+str(scrip_count)+". "+scrip,end='\r')
    return scrip
    
def print_date(date):
    print("                                  ",end='\r')
    print(str(date),end='\r')
    return

def get_subset(df,start_date,end_date):
    df_temp = df.copy()
    df_temp['date2'] = pd.to_datetime(df_temp['date'],format="%d-%m-%Y")  
    df_temp = df_temp.loc[(df_temp['date2'] >= pd.to_datetime(start_date,format="%d-%m-%Y")) &
                          (df_temp['date2'] <= pd.to_datetime(end_date,format="%d-%m-%Y"))]
    start_date = df_temp['date2'][0].strftime('%d-%m-%Y')
    end_date = df_temp['date2'][-1].strftime('%d-%m-%Y')
    df_temp = df_temp.drop(['date2'],axis=1)
    return df_temp, start_date, end_date

def set_date_yyyymmdd(date):
    for i in range(date.shape[0]):
        date[i] = pd.to_datetime(date[i]).strftime('%Y')+"-"+\
                  pd.to_datetime(date[i]).strftime('%m')+"-"+\
                  pd.to_datetime(date[i]).strftime('%d')
    return date

class StopExecution(Exception):
    def _render_traceback_(self):
        pass

def get_html(df_reco, model_name_g):    
    df_date = df_reco.iloc[[-1]] #CHANGE
    email_date1 = df_date['date'][0]
    email_date2 = pd.to_datetime(email_date1,format='%d-%m-%Y').strftime('%b %d %Y')
    df_date.replace('',np.nan,inplace=True)
    df_date.dropna(how='all', axis=1, inplace=True)
    df_date = df_date.drop(['date'], axis=1)
   
    table_style = "style='border-collapse:collapse;'"

    html = f"""
    <html>
        <head>
            <style>
                p {{
                    color:#1E6086;
                }}

                table {{
                    border-collapse:collapse;
                }}

                th {{
                    border:1px solid #dddddd;
                    background-color:#333333;
                    color:#dddddd;
                    padding-left:3px;
                    padding-right:3px;
                    text-align:center;
                }}

                td {{
                    border:1px solid black;
                    padding-left:3px;
                    padding-right:3px;
                    text-align:left;
                }}

                .buy-row td {{
                    background-color:#D1F1DA;
                }}

                .sell-row td {{
                    background-color:#FBD6D2;
                }}
            </style>
        </head>

        <body>
            Please find below the {model_name_for_email[model_name_g]} model output
            for {email_date2}.<br><br>
    """

    scrip_count = df_date.shape[1]

    if scrip_count == 0:
        html += "<br>No signals"
    else:
        html += f"""
        <table {table_style}>
            <tr>
                <th>sl. no.</th>
                <th>scrip</th>
                <th>signal</th>
            </tr>
        """

        for i in range(scrip_count):
            signal = str(df_date.iloc[0, i]).lower()
            row_class = "buy-row" if signal == "buy" else "sell-row"

            html += f"""
            <tr class="{row_class}">
                <td>{i + 1}</td>
                <td>{df_date.columns[i]}</td>
                <td>{signal}</td>
            </tr>
            """

        html += "</table>"

    html += """
        <br>
        <p>* from pc</p>
        </body>
    </html>
    """

    return html, email_date2

def save_html(html, email_date, model_name_g):
    file = open(model_name_g+"_"+email_date+".html","w")
    file.write(html)
    file.close()
    return
    
def send_email(html, email_date, model_name_g):

    # Read credentials from GitHub Secrets (environment variables)
    sender_email = os.environ["EMAIL_FROM"]
    receiver_email = os.environ["EMAIL_TO"]
    username = os.environ["SMTP_USERNAME"]
    password = os.environ["SMTP_PASSWORD"].replace(" ", "")

    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "465"))

    # Support multiple recipients separated by commas
    receiver_emails = [
        email.strip()
        for email in receiver_email.split(",")
        if email.strip()
    ]

    message = MIMEMultipart("alternative")

    message["Subject"] = (
        model_name_for_email[model_name_g]
        + " model output for "
        + email_date
    )

    message["From"] = sender_email
    message["To"] = ", ".join(receiver_emails)

    part2 = MIMEText(html, "html", "utf-8")
    message.attach(part2)

    # Connect to Gmail SMTP using SSL
    context = ssl.create_default_context()

    with smtplib.SMTP_SSL(
        smtp_host,
        smtp_port,
        context=context,
        timeout=30
    ) as server:

        server.login(username, password)

        server.sendmail(
            sender_email,
            receiver_emails,
            message.as_string()
        )

    print("Email sent successfully")

    return True
    
def send_email_attachment(html, email_date, model_name_g):
    file = open(model_name_g+"_"+email_date+".html","w")
    file.write(html)
    file.close()    
    
    file2 = open("results/"+model_name_g+"_result.html","w")
    file2.write(html)
    file2.close()    
    
    sender_email       = "noreply@planurfinances.com"
    receiver_email     = "hassan.sameer2000@gmail.com" #"hassan.sameer2000@gmail.com,sameer.hassan@iiml.org"
    password           = "chadwicK*7"

    message            = MIMEMultipart("alternative")
    message["Subject"] = model_name_for_email[model_name_g]+" model output for "+email_date
    message["From"]    = sender_email
    message["To"]      = receiver_email
    part2              = MIMEText("Please check attached for output on "+email_date, "html")
    message.attach(part2)
    
    f = model_name_g+"_"+email_date+".html"
    with open(f, "rb") as fil:
        part1 = MIMEApplication(
            fil.read(),
            Name=basename(f)
        )
    part1['Content-Disposition'] = 'attachment; filename="%s"' % basename(f)
    message.attach(part1)
    
    # Create secure connection with server and send email
    context         = ssl.create_default_context()
    #with smtplib.SMTP_SSL("sg2plcpnl0217.prod.sin2.secureserver.net", 465, context=context) as server:
    with smtplib.SMTP_SSL("sg2plzcpnl506337.prod.sin2.secureserver.net", 465, context=context) as server:
        server.login(sender_email, password)
        server.sendmail(sender_email, receiver_email.split(','), message.as_string())
        server.quit()
    os.remove(model_name_g+"_"+email_date+".html")
    print("Email sent")
    return

def append_to_file(df, filename, filetype, append_to_analysis_consolidated):
    if (append_to_analysis_consolidated == True):
        if (os.path.isfile(filename+filetype)):
            df_temp = pd.read_csv(filename+filetype)
            df_temp = df_temp._append(df)
            df_temp.to_csv(filename+filetype,index=False)
        else:
            df.to_csv(filename+filetype,index=False)
    return

def run_test(start_date_first, start_date_last, start_month_inc_g, end_month_inc_g, thread_id, cumu_start_date_count, 
             model_name_g, invest_g, copy_to_file_array, last_date_g, append_to_analysis_consolidated=True, end_month_inc_multiply_g=True):
    invest = invest_g
    start_time1 = dt.datetime.now().strftime("%H:%M:%S")

    df_data_original = pd.read_csv(data_file_names[model_name_g]+".csv")
    df_data_original['date'] = (pd.to_datetime(df_data_original['date'], format='%Y-%m-%d')).dt.strftime('%d-%m-%Y') #from CSV file
    df_data_original.index = df_data_original['date']

    start_date_original = start_date_first #'01-04-2007'
    end_date_original   = (pd.to_datetime(start_date_original, format='%d-%m-%Y') + 
                           relativedelta(months=end_month_inc_g,days=-1)).strftime('%d-%m-%Y')

    iteration = 1
    while (True):
        print("Thread  "+str(thread_id)+" | "+"current dates : "+start_date_original+" to "+end_date_original)
        print("Thread  "+str(thread_id)+" | "+"iteration " + str(iteration) + " of "+str(cumu_start_date_count))
        iteration = iteration + 1
        start_date = start_date_original
        end_date   = end_date_original
        start_time2 = dt.datetime.now().strftime("%H:%M:%S")

        # READ SAVED DATA
        print("Thread  "+str(thread_id)+" | "+"******* getting saved data, values, reco ******** ")

        df_data = df_data_original.copy()
        scrips = list(df_data.columns.values)
        scrip_count = len(scrips)-1

        df_reco = pd.read_csv(reco_file_names[model_name_g]+str(thread_id)+".csv")
        df_reco.index = df_reco['date']

        # RESTRICT WITHIN START AND END DATES
        print("Thread  "+str(thread_id)+" | "+"******* trimming data to limits ******** ")

        df_data, start_date, end_date = get_subset(df_data,start_date,end_date)
        df_reco, start_date, end_date = get_subset(df_reco,start_date,end_date)

        # FILL BLANK SPACES WITH LAST BUY/SELL RECO
        print("Thread  "+str(thread_id)+" | "+"******* filling buy/sell reco gaps ******** ")

        df_sgn1 = pd.DataFrame()
        df_sgn1['date'] = df_reco['date']
        df_sgn1.index = df_sgn1['date']

        df_sgn1 = df_reco.copy()
        df_sgn1  = df_sgn1.replace('', np.nan, regex=True)
        df_sgn1 = df_sgn1.fillna(method='ffill')
        #df_sgn1.to_csv(model_name_g+'_sgn1'+str(thread_id)+'.csv')

        # GET ONLY THE FIRST INSTANCE IN A SERIES OF BUY/SELL RECO
        print("Thread  "+str(thread_id)+" | "+"******* getting first instance of reco in a series ******** ")

        df_sgn2 = pd.DataFrame()
        df_sgn2['date'] = df_sgn1['date']
        df_sgn2.index = df_sgn2['date']

        df_sgn2   = df_sgn1.copy()
        df_sgn2_1 = (df_sgn1.copy()).shift(+1)
        df_sgn2_1['date'] = df_sgn2_1.index
        df_sgn2_2 = df_sgn2.compare(df_sgn2_1,align_axis=1,keep_shape=True)
        df_sgn2_2 = df_sgn2_2.loc(axis=1)[:,'self'].droplevel(1, axis=1)
        df_sgn2_2['date'] = df_sgn2_2.index
        df_sgn2 = df_sgn2_2
        #df_sgn2.to_csv(model_name_g+'_sgn2'+str(thread_id)+'.csv')

        # ELIMINATE SELL RECO BEFORE BUY RECO // THIS IS THE KEY DATAFRAME
        print("Thread  "+str(thread_id)+" | "+"******* eliminate sells before first buy ******** ")

        df_sgn3 = pd.DataFrame()
        df_sgn3['date'] = df_sgn2['date']
        df_sgn3.index = df_sgn3['date']

        for scrip_index in range(0,scrip_count):
            scrip = print_scrip(scrips,scrip_index,scrip_count)
            df_temp = pd.DataFrame()
            df_temp['sgn2'] = df_sgn2.iloc[:, scrip_index+1]
            df_temp['buy_count'] = (df_temp['sgn2']=='buy').cumsum()
            df_temp['sell_count'] = (df_temp['sgn2']=='sell').cumsum()
            df_temp['sgn3'] = np.where((df_temp['buy_count'] == 0),
                                        '', df_temp['sgn2'])
            df_sgn3[scrip] = df_temp['sgn3']

        #df_sgn3.to_csv(model_name_g+'_sgn3'+str(thread_id)+'.csv')

        # FILL BLANK SPACES WITH LAST BUY/SELL RECO
        print("Thread  "+str(thread_id)+" | "+"******* filling buy/sell reco gaps ******** ")

        df_sgn4 = pd.DataFrame()
        df_sgn4['date'] = df_sgn3['date']
        df_sgn4.index = df_sgn4['date']

        for scrip_index in range(0,scrip_count):
            scrip = print_scrip(scrips,scrip_index,scrip_count)
            df_temp = pd.DataFrame()
            df_temp['sgn3'] = df_sgn3.iloc[:, scrip_index+1]
            df_temp['sgn4'] = df_temp['sgn3'].fillna(method='ffill')
            df_sgn4[scrip] = df_temp['sgn4']

        #df_sgn4.to_csv(model_name_g+'_sgn4'+str(thread_id)+'.csv')

        # MARK BUY RECO AS 100 AND REST AS 0
        '''
        print("Thread  "+str(thread_id)+" | "+"******* marking buy as 100 and rest as 0 ******** ")
        df_sgn5 = pd.DataFrame()
        df_sgn5['date'] = df_sgn4['date']
        df_sgn5.index = df_sgn5['date']

        for scrip_index in range(0,scrip_count):
            scrip = print_scrip(scrips,scrip_index,scrip_count)
            df_temp = pd.DataFrame()
            df_temp['sgn4'] = df_sgn4.iloc[:, scrip_index+1]
            df_temp['sgn5'] = np.where((df_temp['sgn4'] == 'buy'),
                                        100, 0)
            df_sgn5[scrip] = df_temp['sgn5']

        df_sgn5.to_csv(model_name_g+'_sgn5'+str(thread_id)+'.csv')
        '''

        # FIND BUY/SELL PRICES AT RECO
        '''
        print("Thread  "+str(thread_id)+" | "+"******* finding buy/sell prices at reco ******** ")
        df_sgn6 = pd.DataFrame()
        df_sgn6['date'] = df_sgn3['date']
        df_sgn6.index = df_sgn6['date']

        for scrip_index in range(0,scrip_count):
            scrip = print_scrip(scrips,scrip_index,scrip_count)
            df_temp = pd.DataFrame()
            df_temp['sgn3'] = df_sgn3.iloc[:, scrip_index+1]
            df_temp['sgn6'] = np.where((df_temp['sgn3'] == 'buy') | (df_temp['sgn3'] == 'sell'),
                                        df_data.iloc[:, scrip_index+1], '')
            df_sgn6[scrip] = df_temp['sgn6']

        df_sgn6.to_csv(model_name_g+'_sgn6'+str(thread_id)+'.csv')
        '''

        # PREPARE TABLE WITH BUY AND SELL TRANSACTIONS
        print("Thread  "+str(thread_id)+" | "+"******* preparing table with all buy/sell transactions ******** ")

        df_sgn7 = pd.DataFrame(columns=['date','sgn3','sgn4','price','scrip'])
        for scrip_index in range(0,scrip_count):
            scrip = print_scrip(scrips,scrip_index,scrip_count)
            df_temp = pd.DataFrame()
            df_temp['sgn3'] = df_sgn3.iloc[:, scrip_index+1]
            df_temp['sgn4'] = df_sgn4.iloc[:, scrip_index+1]
            df_temp['price'] = np.where((df_temp.index == end_date) & (df_temp['sgn4'] == 'buy'),
                                        df_data.iloc[:, scrip_index+1], 
                                        np.where((df_temp['sgn3'] == 'buy') | (df_temp['sgn3'] == 'sell'),
                                                    df_data.iloc[:, scrip_index+1], ''))
            df_temp['scrip'] = scrip
            df_temp['date'] = df_temp.index
            df_temp = df_temp[df_temp['price']!='']
            df_temp['sgn3'] = df_temp['sgn3'].replace(np.nan, 'sell', regex=True)

            df_temp['buy_count'] = (df_temp['sgn3']=='buy').cumsum()
            df_temp['sell_count'] = (df_temp['sgn3']=='sell').cumsum()

            df_temp = df_temp.pivot(index=['scrip','buy_count'],columns=['sgn3'],values=['date','price'])
            df_sgn7 = df_sgn7._append(df_temp)
        #TABLE WITH BUY AND SELL TRANSACTIONS PREPARED
        
        # PREPARE SUMMARY TABLE
        #IF THERE ARE NO TRANSACTIONS, APPEND 0 TO THE SUMMARY TABLE; OTHERWISE PREPARE SUMMARY
        if (df_sgn7.shape[0] <= 0):
            df_sgn9 = pd.DataFrame(columns=['start','end','total buy (incl reinv)',
                                            'max invest at a time','realized value','unrealized value',
                                            'not reinv','net return','multiple',
                                            '# years','invest',
                                            'irr','xirr1','xirr2','xirr3','xirr4',
                                            '# buy','# sell','# hold',
                                            'rsi_buy_p1','rsi_buy_p2','rsi_buy_p3',
                                            'rsi_sell_p1','rsi_sell_p2','rsi_sell_p3',
                                            'st_period','st_multiplier',
                                            'st_rsi_crossover_time_threshold','st_buy_time_threshold',
                                            'ma_period_g',
                                            'sr_lead_period_g','sr_lag_period_g'])
            years = round(((pd.to_datetime(end_date,format="%d-%m-%Y")-pd.to_datetime(start_date,format="%d-%m-%Y"))//np.timedelta64(1, 'D'))/365,0)
            row = pd.Series([start_date,end_date,0,
                                0,0,0,
                                0,0,0,
                                years,invest,
                                0,0,0,0,0,
                                0,0,0,
                                copy_to_file_array["rsi_buy_p1"],copy_to_file_array["rsi_buy_p2"],copy_to_file_array["rsi_buy_p3"],
                                copy_to_file_array["rsi_sell_p1"],copy_to_file_array["rsi_sell_p2"],copy_to_file_array["rsi_sell_p3"],
                                copy_to_file_array["st_period"],copy_to_file_array["st_multiplier"],
                                copy_to_file_array["st_rsi_crossover_time_threshold"],copy_to_file_array["st_buy_time_threshold"],
                                copy_to_file_array["ma_period_g"],
                                copy_to_file_array["sr_lead_period_g"],copy_to_file_array["sr_lag_period_g"]], index=df_sgn9.columns)
            df_sgn9 = df_sgn9._append(row,ignore_index=True)
        else:
            df_sgn7.to_csv(model_name_g+'_analysis'+str(thread_id)+'.csv')
            df_sgn7 = pd.read_csv(model_name_g+"_analysis"+str(thread_id)+".csv")

            df_sgn7 = df_sgn7.drop(['date','price','scrip','sgn3','sgn4'],axis=1)
            ##### START CHANGING COLUMN NAMES
            #df_sgn7.columns = ['scrip_count','buy_date','sell_date','buy_price','sell_price']
            old_columns     = ["('date', 'buy')","('date', 'sell')","('price', 'buy')","('price', 'sell')"]
            new_columns     = ['buy_date',       'sell_date',       'buy_price',       'sell_price']
            for i in range(len(old_columns)):
                df_sgn7 = df_sgn7.rename(columns={old_columns[i]:new_columns[i]})
            df_sgn7 = df_sgn7.rename(columns={df_sgn7.columns[0]:'scrip_count'})
            ##### END
            df_sgn7["scrip_count"] = df_sgn7["scrip_count"].str.replace("(", "")
            df_sgn7["scrip_count"] = df_sgn7["scrip_count"].str.replace(")", "")
            df_sgn7["scrip_count"] = df_sgn7["scrip_count"].str.replace("'", "")
            df_sgn7[['scrip','count']] = df_sgn7['scrip_count'].str.split(',',expand=True)
            df_sgn7 = df_sgn7.drop(['scrip_count'],axis=1)

            df_sgn7['buy_price'] = df_sgn7['buy_price'].astype(float)
            df_sgn7['# shares'] = 1/(df_sgn7['buy_price'].div(invest))
            df_sgn7['# shares'] = df_sgn7['# shares'].apply(np.floor)

            df_sgn7['investment'] = df_sgn7["# shares"]*df_sgn7['buy_price']
            df_sgn7['return'] = df_sgn7["# shares"]*df_sgn7['sell_price']
            df_sgn7['gain vs max inv'] = df_sgn7['return']-invest
            df_sgn7['gain vs act inv'] = df_sgn7['return']-df_sgn7['investment']
            df_sgn7['gain x'] = df_sgn7['return']/df_sgn7['investment']
            df_sgn7['# days'] = (pd.to_datetime(df_sgn7['sell_date'],format="%d-%m-%Y") -
                                    pd.to_datetime(df_sgn7['buy_date'],format="%d-%m-%Y"))//np.timedelta64(1, 'D')
            df_sgn7['# years'] = df_sgn7['# days']/365
            df_sgn7['xirr'] = df_sgn7['gain x'].pow(1/(df_sgn7['# years']))-1
            df_sgn7['status'] = np.where((df_sgn7['sell_date']==end_date),'hold','sell')
            df_sgn7['start'] = start_date
            df_sgn7['end'] = end_date

            df_sgn7.to_csv(model_name_g+'_analysis'+str(thread_id)+'.csv',index=False)
            append_to_file(df_sgn7,model_name_g+'_analysis_consolidated'+str(thread_id),'.csv',append_to_analysis_consolidated)

            # PREPARE SUMMARY TABLE
            print("Thread  "+str(thread_id)+" | "+"******* preparing summary of returns and irr ******** ")
                                    
            df_sgn8 = pd.DataFrame()
            df_sgn8['date'] = df_sgn4['date']
            df_sgn8.index = df_sgn8['date']
            df_sgn8['buy'] = 0
            df_sgn8['sell'] = 0
            df_sgn8['hold'] = 0
            df_sgn8['cumu buy'] = 0
            df_sgn8['cumu sell'] = 0
            df_sgn8['not reinv'] = 0
            df_sgn8['for xirr'] = 0
            
            # START: GET DATEWISE DATA FOR PREVIOUS COMBO IF IT EXISTS, START FROM LAST ROW OF THAT. OTHERWISE START AFRESH.
            df_sgn8['from bank'] = 0
            df_sgn8['start bal'] = 0
            df_sgn8['add to bal'] = 0
            df_sgn8['from bal'] = 0
            df_sgn8['end bal'] = 0
            df_sgn8['not reinv3'] = 0
            df_sgn8['daily_hold'] = 0
            df_sgn8['buy_value_of_holding'] = 0

            df_sgn8['for xirr1'] = 0
            df_sgn8['for xirr2'] = 0
            df_sgn8['for xirr3'] = 0
            df_sgn8['for xirr4'] = 0
            df_sgn8['start'] = start_date
            df_sgn8['end'] = end_date
            start_index = 0
            if (os.path.isfile(model_name_g+'_by_date_consolidated'+str(thread_id)+'.csv')):
                df_temp = pd.read_csv(model_name_g+'_by_date_consolidated'+str(thread_id)+'.csv')
                df_temp = df_temp[df_temp['start'] == start_date]
                if (df_temp.shape[0]>0):
                    df_temp = df_temp[df_temp['end'] == df_temp['end'].values[-1]]
                    df_temp.index = df_temp['date']
                    df_temp['hold'][-1] = 0
                    df_temp['for xirr1'][-1] = 0
                    df_temp['for xirr2'][-1] = 0
                    df_temp['for xirr3'][-1] = 0
                    df_temp['for xirr4'][-1] = 0
                    df_sgn8.loc[df_temp.index,:] = df_temp
                    start_index = df_temp.shape[0]-2
            
            df_sgn8['buy']  = df_sgn8['date'].map(df_sgn7.groupby('buy_date')['investment'].sum().to_dict()).fillna(0)
            df_sgn8['sell'] = df_sgn8['date'].map(df_sgn7[df_sgn7['status']=='sell'].groupby('sell_date')['return'].sum().to_dict()).fillna(0)
            df_sgn8['hold'] = df_sgn8['date'].map(df_sgn7[df_sgn7['status']=='hold'].groupby('sell_date')['return'].sum().to_dict()).fillna(0)

            #for i in range(start_index,df_sgn8.shape[0]):
            #for i in range(0,df_sgn8.shape[0]):
            # 
            #    print_date(df_sgn8['date'][i])
            #    temp_date = df_sgn8['date'][i]
            #    df_sgn8['buy'][i] = df_sgn7[df_sgn7['buy_date'] == temp_date]['investment'].sum()
            #    df_sgn8['sell'][i] = df_sgn7[(df_sgn7['sell_date'] == temp_date) & (df_sgn7['status'] == 'sell')]['return'].sum()
            #    df_sgn8['hold'][i] = df_sgn7[(df_sgn7['sell_date'] == temp_date) & (df_sgn7['status'] == 'hold')]['return'].sum()
            # END

            df_sgn8['cumu buy'] = df_sgn8['buy'].cumsum()
            df_sgn8['cumu sell'] = df_sgn8['sell'].cumsum()
            df_sgn8['not reinv'] = df_sgn8['cumu buy']-df_sgn8['cumu sell']

            # SH added on 15/02/2023
            df_sgn8['sell sgn2'] = np.where((df_sgn8['cumu sell']>0),1,0)
            df_sgn8['buy after first sell'] = df_sgn8['buy']*df_sgn8['sell sgn2']
            df_sgn8['sell after first sell'] = df_sgn8['sell']*df_sgn8['sell sgn2']
            df_sgn8['cumu buy2'] = df_sgn8['buy after first sell'].cumsum()
            df_sgn8['cumu sell2'] = df_sgn8['sell after first sell'].cumsum()
            df_sgn8['not reinv2'] = df_sgn8['cumu buy2']-df_sgn8['cumu sell2']

            # START: GET DATEWISE DATA FOR PREVIOUS COMBO IF IT EXISTS, START FROM LAST ROW OF THAT. OTHERWISE START AFRESH.               
            for i in range(start_index,df_sgn8.shape[0]):
            #for i in range(0,df_sgn8.shape[0]):
            # END
                print_date(df_sgn8['date'][i])
                if (i==0):
                    df_sgn8['start bal'][i] = 0
                else:
                    df_sgn8['start bal'][i] = df_sgn8['end bal'][i-1]
                df_sgn8['from bank'][i] = max(0, df_sgn8['buy'][i]-df_sgn8['start bal'][i])
                df_sgn8['add to bal'][i] = df_sgn8['sell'][i]
                df_sgn8['from bal'][i] = min(df_sgn8['buy'][i],df_sgn8['start bal'][i])
                df_sgn8['end bal'][i] = df_sgn8['start bal'][i]+df_sgn8['add to bal'][i]-df_sgn8['from bal'][i]
                df_sgn8['not reinv3'][i] = df_sgn8['start bal'][i]+df_sgn8['add to bal'][i]-df_sgn8['from bal'][i]

                temp_buy_date = (pd.to_datetime(df_sgn7['buy_date'], format='%d-%m-%Y')).dt.strftime('%Y-%m-%d')
                temp_sell_date = (pd.to_datetime(df_sgn7['sell_date'], format='%d-%m-%Y')).dt.strftime('%Y-%m-%d')
                temp_date = (pd.to_datetime(df_sgn8['date'][i], format='%d-%m-%Y')).strftime('%Y-%m-%d')
                temp_status = df_sgn7['status']
                hold_value = 0
                buy_value = 0
                if (i == df_sgn8.shape[0]-1):
                    scrips = pd.DataFrame(df_sgn7[(temp_buy_date<=temp_date) & (temp_status=='hold')]['scrip'])
                    counts = pd.DataFrame(df_sgn7[(temp_buy_date<=temp_date) & (temp_status=='hold')]['# shares'])
                    buy_prices = pd.DataFrame(df_sgn7[(temp_buy_date<=temp_date) & (temp_status=='hold')]['buy_price'])
                    for j in range(0, scrips.shape[0]):
                        scrip = scrips.iloc[j,0]
                        count = counts.iloc[j,0]
                        buy_price = buy_prices.iloc[j,0]
                        price = df_data[scrip][i]
                        hold_value = hold_value + price*count
                        buy_value = buy_value + buy_price*count
                else:
                    scrips = pd.DataFrame(df_sgn7[(temp_buy_date<=temp_date) & (temp_sell_date>temp_date)]['scrip'])
                    counts = pd.DataFrame(df_sgn7[(temp_buy_date<=temp_date) & (temp_sell_date>temp_date)]['# shares'])
                    buy_prices = pd.DataFrame(df_sgn7[(temp_buy_date<=temp_date) & (temp_sell_date>temp_date)]['buy_price'])
                    for j in range(0, scrips.shape[0]):
                        scrip = scrips.iloc[j,0]
                        count = counts.iloc[j,0]
                        buy_price = buy_prices.iloc[j,0]
                        price = df_data[scrip][i]
                        hold_value = hold_value + price*count
                        buy_value = buy_value + buy_price*count
                df_sgn8['daily_hold'][i] = hold_value
                df_sgn8['buy_value_of_holding'][i] = buy_value

            df_sgn8['for xirr1'] = -df_sgn8['buy']+df_sgn8['sell']+df_sgn8['hold']
            df_sgn8['for xirr2'] = -df_sgn8['buy']+df_sgn8['hold']
            df_sgn8['for xirr2'][-1] = df_sgn8['for xirr2'][-1]+df_sgn8['not reinv3'][-1]
            df_sgn8['for xirr3'] = -df_sgn8['buy']
            df_sgn8['for xirr3'][-1] = df_sgn8['hold'][-1]+df_sgn8['cumu sell'][-1]
            df_sgn8['for xirr4'] = -df_sgn8['from bank']
            df_sgn8['for xirr4'][-1] = df_sgn8['hold'][-1]+df_sgn8['not reinv3'][-1]
            df_sgn8['start'] = start_date
            df_sgn8['end'] = end_date

            append_to_file(df_sgn8,model_name_g+'_by_date_consolidated'+str(thread_id),'.csv',append_to_analysis_consolidated)
            
            df_sgn9 = pd.DataFrame(columns=['start','end','total buy (incl reinv)',
                                            'max invest at a time','realized value','unrealized value',
                                            'not reinv'])
            row = pd.Series([start_date,end_date,df_sgn8['buy'].sum(),
                                df_sgn8['from bank'].sum(),df_sgn8['sell'].sum(),df_sgn8['hold'].sum(), # SH added on 03/03/2023
                                df_sgn8['not reinv3'][-1]], index=df_sgn9.columns) # SH added on 03/03/2023
            df_sgn9 = df_sgn9._append(row,ignore_index=True)
            df_sgn9['net return'] = df_sgn9['unrealized value']+df_sgn9['not reinv']
            df_sgn9['multiple'] = df_sgn9['net return']/df_sgn9['max invest at a time']
            df_sgn9['# years'] = ((pd.to_datetime(end_date,format="%d-%m-%Y")-
                                    pd.to_datetime(start_date,format="%d-%m-%Y"))// np.timedelta64(1, 'D'))/365
            df_sgn9['invest']   = invest
            df_sgn9['irr'] = pow(df_sgn9['multiple'],1/df_sgn9['# years'])-1
            df_sgn9['multiple'] = df_sgn9['multiple']

            if (df_sgn8['for xirr1'][df_sgn8['for xirr1']<0].count() > 0 and 
                df_sgn8['for xirr1'][df_sgn8['for xirr1']>0].count() > 0):
                df_sgn9['xirr1'] = xirr(pd.to_datetime(df_sgn8['date'],format="%d-%m-%Y"),df_sgn8['for xirr1'])
            else:
                df_sgn9['xirr1'] = 0
            if (df_sgn8['for xirr2'][df_sgn8['for xirr2']<0].count() > 0 and 
                df_sgn8['for xirr2'][df_sgn8['for xirr2']>0].count() > 0):
                df_sgn9['xirr2'] = xirr(pd.to_datetime(df_sgn8['date'],format="%d-%m-%Y"),df_sgn8['for xirr2'])
            else:
                df_sgn9['xirr2'] = 0
            if (df_sgn8['for xirr3'][df_sgn8['for xirr3']<0].count() > 0 and 
                df_sgn8['for xirr3'][df_sgn8['for xirr3']>0].count() > 0):
                df_sgn9['xirr3'] = xirr(pd.to_datetime(df_sgn8['date'],format="%d-%m-%Y"),df_sgn8['for xirr3'])
            else:
                df_sgn9['xirr3'] = 0
            if (df_sgn8['for xirr4'][df_sgn8['for xirr4']<0].count() > 0 and 
                df_sgn8['for xirr4'][df_sgn8['for xirr4']>0].count() > 0):
                df_sgn9['xirr4'] = xirr(pd.to_datetime(df_sgn8['date'],format="%d-%m-%Y"),df_sgn8['for xirr4'])
            else:
                df_sgn9['xirr4'] = 0
            df_sgn9['# buy'] = df_sgn7.shape[0]
            df_sgn9['# sell'] = df_sgn7[df_sgn7['status']=='sell']['status'].count()
            df_sgn9['# hold'] = df_sgn7[df_sgn7['status']=='hold']['status'].count()

            df_sgn9['rsi_buy_p1'] = copy_to_file_array["rsi_buy_p1"]
            df_sgn9['rsi_buy_p2'] = copy_to_file_array["rsi_buy_p2"]
            df_sgn9['rsi_buy_p3'] = copy_to_file_array["rsi_buy_p3"]
            df_sgn9['rsi_sell_p1'] = copy_to_file_array["rsi_sell_p1"]
            df_sgn9['rsi_sell_p2'] = copy_to_file_array["rsi_sell_p2"]
            df_sgn9['rsi_sell_p3'] = copy_to_file_array["rsi_sell_p3"]
            df_sgn9['st_period'] = copy_to_file_array["st_period"]
            df_sgn9['st_multiplier'] = copy_to_file_array["st_multiplier"]
            df_sgn9['st_rsi_crossover_time_threshold'] = copy_to_file_array["st_rsi_crossover_time_threshold"]
            df_sgn9['st_buy_time_threshold'] = copy_to_file_array["st_buy_time_threshold"]
            df_sgn9['ma_period_g'] = copy_to_file_array["ma_period_g"]
            df_sgn9['sr_lead_period_g'] = copy_to_file_array["sr_lead_period_g"]
            df_sgn9['sr_lag_period_g'] = copy_to_file_array["sr_lag_period_g"]
           
            df_sgn9['total buy (incl reinv)']  = df_sgn9['total buy (incl reinv)'].astype(float).round(0)
            df_sgn9['max invest at a time']    = df_sgn9['max invest at a time'].astype(float).round(0)
            df_sgn9['realized value']          = df_sgn9['realized value'].astype(float).round(0)
            df_sgn9['unrealized value']        = df_sgn9['unrealized value'].astype(float).round(0)
            df_sgn9['not reinv']               = df_sgn9['not reinv'].astype(float).round(0)
            df_sgn9['net return']              = df_sgn9['net return'].astype(float).round(0)
            df_sgn9['multiple'] = df_sgn9['multiple'].astype(float).round(2)
            df_sgn9['# years']  = ((df_sgn9['# years']*4).astype(float).round(0)/4)
            df_sgn9['irr']      = df_sgn9['irr'].astype(float).round(4)
            df_sgn9['xirr1']    = df_sgn9['xirr1'].astype(float).round(4)
            df_sgn9['xirr2']    = df_sgn9['xirr2'].astype(float).round(4)
            df_sgn9['xirr3']    = df_sgn9['xirr3'].astype(float).round(4)
            df_sgn9['xirr4']    = df_sgn9['xirr4'].astype(float).round(4)
            df_sgn9['# gain']   = df_sgn7[df_sgn7['gain x']>=1]['gain x'].count()
            df_sgn9['# loss']   = df_sgn7[df_sgn7['gain x']<1]['gain x'].count()
            df_sgn9['# 0qty']   = df_sgn7[df_sgn7['# shares']==0]['# shares'].count()
            df_sgn9['# last']   = df_sgn9['# buy']-df_sgn7[df_sgn7['sell_date']!=""]['sell_date'].count()
        
        df_sgn9.to_csv(model_name_g+'_analysis_summary'+str(thread_id)+'.csv',index=False)
        append_to_file(df_sgn9,model_name_g+'_analysis_summary_consolidated'+str(thread_id),'.csv',append_to_analysis_consolidated)
        #SUMMARY TABLE PREPARED
        
        print("Thread  "+str(thread_id)+" | ")
        print(df_sgn9)

        end_time = dt.datetime.now().strftime("%H:%M:%S")
        #print("Thread  "+str(thread_id)+" | "+"Start time2 : "+start_time2)
        #print("Thread  "+str(thread_id)+" | "+"Start time1 : "+start_time1)
        #print("Thread  "+str(thread_id)+" | "+"Curr time : "+end_time)
        print("Thread  "+str(thread_id)+" | "+"Exec time : "+str((pd.to_datetime(end_time,format="%H:%M:%S")-pd.to_datetime(start_time2,format="%H:%M:%S"))//np.timedelta64(1, 's'))+'s/'
                                                            +str((pd.to_datetime(end_time,format="%H:%M:%S")-pd.to_datetime(start_time1,format="%H:%M:%S"))//np.timedelta64(1, 's'))+'s')
        print("Thread  "+str(thread_id)+" | "+"**********************************")                  
           
        start_date_original, end_date_original, break_status = get_next_dates(start_date_original, end_date_original, last_date_g, start_month_inc_g, end_month_inc_g, end_month_inc_multiply_g)
        if break_status == True:
            break
        if ((pd.to_datetime(start_date_original, format='%d-%m-%Y')) > pd.to_datetime(start_date_last, format='%d-%m-%Y')):
            print("Thread"+str(thread_id)+" | "+" break 4");
            break
    return

def get_next_dates(start_date, end_date, last_date_g, start_month_inc_g, end_month_inc_g, end_month_inc_multiply_g):
    break_status = False

    if (end_month_inc_multiply_g == False):
        start_date = (pd.to_datetime(start_date, format='%d-%m-%Y') + 
                               relativedelta(months=start_month_inc_g)).strftime('%d-%m-%Y')
        end_date   = (pd.to_datetime(start_date, format='%d-%m-%Y') + 
                               relativedelta(months=end_month_inc_g,days=-1)).strftime('%d-%m-%Y')
        if (pd.to_datetime(end_date, format='%d-%m-%Y') > pd.to_datetime(last_date_g, format='%d-%m-%Y')):
            break_status = True
        return start_date, end_date, break_status

    end_date = (pd.to_datetime(end_date, format='%d-%m-%Y') + 
                relativedelta(months=end_month_inc_g)).strftime('%d-%m-%Y')
    if ((pd.to_datetime(start_date, format='%d-%m-%Y') + relativedelta(months=end_month_inc_g)) > 
        (pd.to_datetime(last_date_g, format='%d-%m-%Y') + relativedelta(days=1))):
        break_status = True
    if ((pd.to_datetime(start_date, format='%d-%m-%Y') + relativedelta(months=start_month_inc_g)) > 
        (pd.to_datetime(last_date_g, format='%d-%m-%Y') + relativedelta(days=1))):
        break_status = True
    if ((pd.to_datetime(start_date, format='%d-%m-%Y') + relativedelta(months=end_month_inc_g+start_month_inc_g)) > 
        (pd.to_datetime(last_date_g, format='%d-%m-%Y') + relativedelta(days=1))):
        break_status = True
    if (pd.to_datetime(end_date, format='%d-%m-%Y') > pd.to_datetime(last_date_g, format='%d-%m-%Y')):
        start_date = (pd.to_datetime(start_date, format='%d-%m-%Y') + 
                               relativedelta(months=start_month_inc_g)).strftime('%d-%m-%Y')
        end_date   = (pd.to_datetime(start_date, format='%d-%m-%Y') + 
                               relativedelta(months=end_month_inc_g,days=-1)).strftime('%d-%m-%Y')
    
    return start_date, end_date, break_status

def get_arguments(start_date_g, start_month_inc_g, end_month_inc_g, count_thread_g, last_date_g, model_name_g, invest_g, copy_to_file_array, append_to_analysis_consolidated, end_month_inc_multiply_g):
    args = []
    start_date = start_date_g
    end_date   = (pd.to_datetime(start_date, format='%d-%m-%Y') + 
                                   relativedelta(months=end_month_inc_g,days=-1)).strftime('%d-%m-%Y')
   
    date_combo = pd.DataFrame(columns=['start_date','end_date'])
    while (1):
        date_combo = date_combo._append(pd.Series([start_date, end_date],index=date_combo.columns),ignore_index=True)
        start_date, end_date, break_status = get_next_dates(start_date, end_date, last_date_g, start_month_inc_g, end_month_inc_g, end_month_inc_multiply_g)
        if break_status == True:
            break
    #date_combo['count_months'] = round(((pd.to_datetime(date_combo['end_date'],format="%d-%m-%Y")-
    #                                     pd.to_datetime(date_combo['start_date'],format="%d-%m-%Y"))// np.timedelta64(1, 'M'))+1,0)
    start = pd.to_datetime(date_combo['start_date'], format="%d-%m-%Y")
    end   = pd.to_datetime(date_combo['end_date'], format="%d-%m-%Y")
    date_combo['count_months'] = ((end.dt.year - start.dt.year) * 12 + (end.dt.month - start.dt.month) + 1)
    date_combo['count_months'] = round(date_combo['count_months']/12,0)*12
    date_combo['count_combos'] = 1
    print(date_combo)

    #combo_length = date_combo['count_months'].sum()
    #count_dates_per_thread = max(1,int(combo_length/count_thread))
    #print("Number of combos: "+str(combo_length))
    #print("Number of combos per thread: "+str(count_dates_per_thread))
    
    combo_count = date_combo['count_combos'].sum()
    count_dates_per_thread = max(1,int(combo_count/count_thread_g))
    print("Number of combos: "+str(combo_count))
    print("Number of combos per thread: "+str(count_dates_per_thread))
        
    start_date_count = pd.DataFrame(date_combo['start_date'].drop_duplicates())
    start_date_count = start_date_count.reset_index(drop=True)
    start_date_count['count1'] = 0 # month count
    start_date_count['count2'] = 0 # combo count
    for i in range(start_date_count.shape[0]):
        count1 = 0
        count2 = 0 
        for j in range(date_combo.shape[0]):
            if (start_date_count['start_date'][i] == date_combo['start_date'][j]):
                count1 = count1+date_combo['count_months'][j]
                count2 = count2+1 
        start_date_count['count1'][i] = count1
        start_date_count['count2'][i] = count2 
    #max_start_date_count = max(count_dates_per_thread, start_date_count['count1'].max())
    max_start_date_count = max(count_dates_per_thread, start_date_count['count2'].max())
    print("Start date combos and months: ")
    print(start_date_count)
    print("Max combos per thread: "+str(max_start_date_count))
    
    cumu_start_date_count1 = 0
    cumu_start_date_count2 = 0 
    start = start_date_count['start_date'][0]
    thread_id = 1
    for i in range(0,start_date_count.shape[0]):
        cumu_start_date_count1 = cumu_start_date_count1 + start_date_count['count1'][i]
        cumu_start_date_count2 = cumu_start_date_count2 + start_date_count['count2'][i]
        #if ((cumu_start_date_count1 >= max_start_date_count) & (i<start_date_count.shape[0]-1)):
        if ((cumu_start_date_count2 >= max_start_date_count) & (i<start_date_count.shape[0]-1)):
            end = start_date_count['start_date'][i]
            
            args.append([start, end, start_month_inc_g, end_month_inc_g, thread_id, cumu_start_date_count2, 
                         model_name_g, invest_g, copy_to_file_array, last_date_g, append_to_analysis_consolidated,end_month_inc_multiply_g])
            start = start_date_count['start_date'][i+1]
            thread_id = thread_id+1
            cumu_start_date_count1 = 0
            cumu_start_date_count2 = 0
            
    args.append([start,start_date_count['start_date'][i],start_month_inc_g,end_month_inc_g,thread_id,cumu_start_date_count2,
                 model_name_g,invest_g,copy_to_file_array,last_date_g,append_to_analysis_consolidated,end_month_inc_multiply_g])
    return args 

def duplicate_files(filename, filetype, count, start_from=1):
    print("                                                                      ",end='\r')
    print("Duplicating files: "+filename,end='\r')
    for index_id in range(start_from,count+start_from):
        pd.read_csv(filename+filetype).to_csv(filename+str(index_id)+filetype,index=False)
    return

def consolidate_files(filename, filetype, count, start_from=1):
    print("                                                                      ",end='\r')
    print("Consolidating files: "+filename,end='\r')
    df_temp2 = pd.DataFrame()
    for index_id in range(start_from,count+start_from):
        if (os.path.isfile(filename+str(index_id)+filetype)):
            df_temp1 = pd.read_csv(filename+str(index_id)+filetype)
            df_temp2 = df_temp2._append(df_temp1)
        df_temp2.to_csv(filename+filetype,index=False)
    return

def delete_files(filename, filetype, count, start_from=1):
    print("                                                                      ",end='\r')
    print("Deleting files: "+filename,end='\r')
    for index_id in range(start_from,count+start_from):
        if (os.path.isfile(filename+str(index_id)+filetype)):
            os.remove(filename+str(index_id)+filetype)
    return

def support(df_low, sr_lead_period_g, sr_lag_period_g):
    df_low = pd.DataFrame(df_low, columns=['low'])
    df_low['low-1'] = df_low['low'].shift(1)
    df_low['0<-1'] = (df_low['low']<df_low['low-1']).astype(int)
    df_low['0>-1'] = (df_low['low']>df_low['low-1']).astype(int)
    df_low['p1-p2 dec'] = df_low['0<-1'].rolling(sr_lead_period_g+sr_lag_period_g+1).sum() - df_low['0<-1'].rolling(sr_lag_period_g+1).sum()
    df_low['p2-p3 inc'] = df_low['0>-1'].rolling(sr_lag_period_g+1).sum() - df_low['0>-1'].rolling(0+1).sum()
    df_low['idx'] = df_low.reset_index().index
    df_low['support'] = np.where((df_low['idx']<sr_lead_period_g) | (df_low['idx']>df_low.shape[0]-sr_lag_period_g),
                                   '',
                                   np.where((df_low['p1-p2 dec'] >= (sr_lead_period_g)*0.75) &
                                            (df_low['p2-p3 inc'] >= (sr_lag_period_g)*0.75),
                                            df_low['low'].shift(sr_lag_period_g),
                                            ''))
    df_low['support'] = df_low['support'].apply(pd.to_numeric)
    df_low['support'] = df_low['support'].replace('', np.nan, regex=True)
    df_low['support'] = df_low['support'].fillna(method='ffill')
    df_low['support'] = df_low['support'].replace(np.nan, '', regex=True)
    return df_low['support']

def resistance(df_high, sr_lead_period_g, sr_lag_period_g):
    df_high = pd.DataFrame(df_high, columns=['high'])
    df_high['high-1'] = df_high['high'].shift(1)
    df_high['0>-1'] = (df_high['high']>df_high['high-1']).astype(int)
    df_high['0<-1'] = (df_high['high']<df_high['high-1']).astype(int)
    df_high['p1-p2 inc'] = df_high['0>-1'].rolling(sr_lead_period_g+sr_lag_period_g+1).sum() - df_high['0>-1'].rolling(sr_lag_period_g+1).sum()
    df_high['p2-p3 dec'] = df_high['0<-1'].rolling(sr_lag_period_g+1).sum() - df_high['0<-1'].rolling(0+1).sum()
    df_high['idx'] = df_high.reset_index().index
    df_high['resistance'] =  np.where((df_high['idx']<sr_lead_period_g) | (df_high['idx']>df_high.shape[0]-sr_lag_period_g),
                                         '',
                                         np.where((df_high['p1-p2 inc'] >= (sr_lead_period_g)*0.75) &
                                                  (df_high['p2-p3 dec'] >= (sr_lag_period_g)*0.75),
                                                  df_high['high'].shift(sr_lag_period_g),
                                                  ''))
    df_high['resistance'] = df_high['resistance'].apply(pd.to_numeric)
    df_high['resistance'] = df_high['resistance'].replace('', np.nan, regex=True)
    df_high['resistance'] = df_high['resistance'].fillna(method='ffill')
    df_high['resistance'] = df_high['resistance'].replace(np.nan, '', regex=True)
    return df_high['resistance']

def sr(df_high, df_low, sr_lead_period_g, sr_lag_period_g):
    sr = pd.DataFrame()
    sr['support'] = support(df_low,sr_lead_period_g,sr_lag_period_g)
    sr['resistance'] = resistance(df_high,sr_lead_period_g,sr_lag_period_g)
    return sr #df with support in column0 and resistance in column1