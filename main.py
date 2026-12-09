#!/usr/bin/env python
# coding: utf-8

import numpy as np
import pandas as pd
import pandas_ta as pta
import datetime as dt
import warnings
import yfinance as yf

#warnings.simplefilter(action="ignore", category=SettingWithCopyWarning)
warnings.simplefilter(action='ignore', category=FutureWarning)
warnings.simplefilter(action='ignore', category=pd.errors.PerformanceWarning)

import time
#sys.path.insert(1,'../../../../')
import utils # type: ignore

def download_data(start_date, end_date):
    """Download close prices for the configured watchlist and save rsi_data.csv.

    The download period is deliberately unchanged: the existing RSI/recommendation
    history continues to be rebuilt from the configured start date on each run.
    """
    #watchlist = pd.read_csv("scrips_latest.csv")
    #if watchlist.empty or len(watchlist.columns) < 2:
    #    raise ValueError("scrips_latest.csv must contain a date column and at least one stock column.")

    # The first column is the date column; remaining headers are Yahoo symbols
    # without the exchange suffix, matching the original file format.
    scrips = [str(col).strip() for col in watchlist.columns[1:]]
    if any(not scrip for scrip in scrips):
        raise ValueError("scrips_latest.csv contains an empty stock-symbol column name.")

    ticker_to_scrip = {
        f"{scrip}.BO" if scrip.isdigit() else f"{scrip}.NS": scrip
        for scrip in scrips
    }
    tickers = list(ticker_to_scrip)

    close = None
    missing_tickers = tickers
    last_error = None

    # Yahoo sometimes returns transient empty/partial responses. Retry a small
    # number of times with backoff; do not proceed with an incomplete watchlist.
    for attempt in range(1, 4):
        try:
            downloaded = yf.download(
                tickers=tickers,
                start=start_date,
                end=end_date,
                auto_adjust=False,
                progress=False,
                threads=True,
                timeout=30,
            )

            if downloaded.empty:
                raise RuntimeError("Yahoo Finance returned an empty price table.")

            if isinstance(downloaded.columns, pd.MultiIndex):
                close_level = None
                for level in range(downloaded.columns.nlevels):
                    if "Close" in downloaded.columns.get_level_values(level):
                        close_level = level
                        break
                if close_level is None:
                    raise KeyError("The Yahoo Finance response does not contain a Close-price field.")
                close = downloaded.xs("Close", axis=1, level=close_level)
            elif "Close" in downloaded.columns:
                close = downloaded["Close"]
            else:
                raise KeyError("The Yahoo Finance response does not contain a Close-price field.")

            if isinstance(close, pd.Series):
                close = close.to_frame(name=tickers[0])

            close.columns = [str(col) for col in close.columns]
            missing_tickers = [ticker for ticker in tickers if ticker not in close.columns]
            if not missing_tickers:
                break
            last_error = RuntimeError(
                "Yahoo Finance omitted ticker(s): " + ", ".join(missing_tickers)
            )
        except Exception as exc:
            last_error = exc
            close = None

        if attempt < 3:
            wait_seconds = 2 ** (attempt - 1)
            print(f"Yahoo Finance attempt {attempt} was incomplete: {last_error}. Retrying in {wait_seconds}s.")
            time.sleep(wait_seconds)

    if close is None or missing_tickers:
        print(f"Price download failed. Missing ticker(s): {', '.join(missing_tickers)}. Details: {last_error}")
        return False

    # Rename exchange-qualified Yahoo tickers back to the input file's headers
    # and keep the same stock-column order as scrips_latest.csv.
    close = close.rename(columns=ticker_to_scrip)
    close = close.loc[:, scrips]
    if close.empty:
        print("Yahoo Finance returned no price rows.")
        return False

    data = close.round(2).copy()
    data.insert(0, "date", pd.to_datetime(data.index).strftime("%Y-%m-%d"))
    data = data.reset_index(drop=True)

    # Use India time explicitly. GitHub-hosted runners use UTC, unlike the
    # laptop's local clock; this keeps the existing 8 PM India cutoff consistent.
    last_date = data["date"].iloc[-1]
    cutoff_time = pd.Timestamp(f"{last_date} 20:00:00")
    current_time_ist = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)
    if cutoff_time > current_time_ist:
        data = data.iloc[:-1].copy()

    if data.empty:
        print("No completed trading-day rows remain after applying the 8 PM IST cutoff.")
        return False

    data = data.replace("", np.nan)
    data = data.dropna(axis=0, thresh=2)
    data = data.ffill()
    data = data.replace(np.nan, "")
    data.to_csv("rsi_data.csv", index=False)
    print(f"Saved {len(data):,} rows for {len(scrips):,} stocks to rsi_data.csv.")
    return True

def get_buy_signal(df):
    """Return the original rolling-window buy rule without building a temp DataFrame."""
    rsi = pd.to_numeric(df["rsi"], errors="coerce")
    below_min = rsi.lt(rsi_low).astype("int8")
    above_min = rsi.gt(rsi_low).astype("int8")

    p1_p2 = above_min.rolling(buy_p1 + 1).sum() - above_min.rolling(buy_p2 + 1).sum()
    p2_p3 = below_min.rolling(buy_p2 + 1).sum() - below_min.rolling(buy_p3 + 1).sum()
    p3_0 = above_min.rolling(buy_p3 + 1).sum() - above_min.rolling(1).sum()

    buy_mask = (
        (p1_p2 > (buy_p1 - buy_p2) * threshold)
        & (p2_p3 > (buy_p2 - buy_p3) * threshold)
        & (p3_0 > buy_p3 * threshold)
    )
    return pd.Series(np.where(buy_mask, "buy", ""), index=df.index, name="buy")

def get_sell_signal(df):
    """Return the original rolling-window sell rule without building a temp DataFrame."""
    rsi = pd.to_numeric(df["rsi"], errors="coerce")
    below_max = rsi.lt(rsi_high).astype("int8")
    above_max = rsi.gt(rsi_high).astype("int8")

    p1_p2 = below_max.rolling(sell_p1 + 1).sum() - below_max.rolling(sell_p2 + 1).sum()
    p2_p3 = above_max.rolling(sell_p2 + 1).sum() - above_max.rolling(sell_p3 + 1).sum()
    p3_0 = below_max.rolling(sell_p3 + 1).sum() - below_max.rolling(1).sum()

    sell_mask = (
        (p1_p2 > (sell_p1 - sell_p2) * threshold)
        & (p2_p3 > (sell_p2 - sell_p3) * threshold)
        & (p3_0 > sell_p3 * threshold)
    )
    return pd.Series(np.where(sell_mask, "sell", ""), index=df.index, name="sell")

def get_recommendation():
    """Calculate RSI/recommendations and send the latest daily email."""
    print("******* getting rsi ******** ")

    df_data = pd.read_csv("rsi_data.csv", low_memory=False)
    if df_data.empty or "date" not in df_data.columns:
        raise ValueError("rsi_data.csv is empty or does not contain a date column.")

    df_data["date"] = pd.to_datetime(df_data["date"], format="%Y-%m-%d").dt.strftime("%d-%m-%Y")
    df_data.index = df_data["date"]
    scrips = list(df_data.columns[1:])
    if not scrips:
        raise ValueError("rsi_data.csv does not contain any stock-price columns.")

    # Build the RSI table from a column dictionary rather than inserting one
    # DataFrame column at a time (which can fragment large pandas frames).
    rsi_columns = {"date": df_data["date"]}
    for scrip_index, scrip in enumerate(scrips, start=1):
        utils.print_scrip(["date", *scrips], scrip_index - 1, len(scrips))
        prices = pd.to_numeric(df_data[scrip].replace("", np.nan), errors="coerce")
        valid_prices = prices.dropna()
        if valid_prices.empty:
            rsi_columns[scrip] = pd.Series(0, index=df_data.index, dtype="float64")
        else:
            rsi_values = pta.rsi(valid_prices, length=rsi_period_g)
            rsi_columns[scrip] = rsi_values.reindex(df_data.index)

    df_rsi = pd.DataFrame(rsi_columns, index=df_data.index)
    df_rsi.to_csv("rsi_values.csv", index=False)

    print("******* getting buy/sell reco ******** ")
    reco_columns = {"date": df_rsi["date"]}
    for scrip_index, scrip in enumerate(scrips, start=1):
        utils.print_scrip(["date", *scrips], scrip_index - 1, len(scrips))
        rsi_values = df_rsi[scrip].dropna()
        df_temp = pd.DataFrame({"rsi": rsi_values})
        buy = get_buy_signal(df_temp)
        sell = get_sell_signal(df_temp)
        reco_columns[scrip] = buy + sell

    df_reco = pd.DataFrame(reco_columns, index=df_rsi.index)
    df_reco.to_csv("rsi_reco_all.csv", index=False)

    print("******* Removing duplicate recommendations ******** ")
    signal_columns = df_reco.columns[1:]
    signals = df_reco.loc[:, signal_columns]
    df_reco.loc[:, signal_columns] = signals.where(signals.ne(signals.shift(1)), "")
    df_reco.to_csv("rsi_reco.csv", index=False)

    print("******* Getting reco counts by date ******** ")
    signals = df_reco.iloc[:, 1:]
    counts = pd.DataFrame({
        "date": df_reco["date"],
        "buy_count": signals.eq("buy").sum(axis=1),
        "sell_count": signals.eq("sell").sum(axis=1),
    })
    counts.to_csv("rsi_reco_count.csv", index=False)

    print("******* Sending email ******** ")
    html, email_date = utils.get_html(df_reco, model_name_g)
    utils.send_email(html, email_date, model_name_g)
    print("Stock RSI email sent.")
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
