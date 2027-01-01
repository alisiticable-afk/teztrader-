import streamlit as st
import pandas as pd
import pandas_ta as ta
from fyers_apiv3 import fyersModel
from datetime import datetime, timedelta

# --- ట్యాబ్ స్క్రీన్ సెటప్ ---
st.set_page_config(page_title="TezTrader F&O Scanner", layout="wide")
st.title("⚡ నా Fyers F&O ఇంట్రాడే స్కానర్")

# --- సెషన్ స్టేట్ (లాగిన్ గుర్తుంచుకోవడానికి) ---
if "access_token" not in st.session_state:
    st.session_state["access_token"] = ""

# --- 1. Fyers సులభమైన లాగిన్ విభాగం ---
with st.expander("🔑 Fyers అకౌంట్ లాగిన్ (రోజూ ఉదయం ఒక్కసారి)", expanded=(st.session_state["access_token"] == "")):
    col1, col2 = st.columns(2)
    with col1:
        client_id = st.text_input("Fyers App ID (Client ID)", placeholder="ఉదా: XXXXXXXX-100")
    with col2:
        secret_key = st.text_input("Fyers Secret Key", type="password", placeholder="మీ Secret Key")
        
    redirect_uri = "https://fyers.in"
    
    if client_id and secret_key:
        session = fyersModel.SessionModel(
            client_id=client_id,
            secret_key=secret_key,
            redirect_uri=redirect_uri,
            response_type="code",
            grant_type="authorization_code"
        )
        login_url = session.generate_authcode()
        st.markdown(f"👉 **స్టెప్ 1:** [ఇక్కడ నొక్కి Fyers లో లాగిన్ అవ్వండి]({login_url})")
        
        auth_code = st.text_input("👉 స్టెప్ 2: లాగిన్ అయ్యాక వచ్చిన URL లేదా Auth Code ఇక్కడ పేస్ట్ చేయండి:")
        
        if st.button("✅ టోకెన్ జనరేట్ చేయండి", use_container_width=True):
            try:
                if "auth_code=" in auth_code:
                    auth_code = auth_code.split("auth_code=")[1].split("&")[0]
                session.set_token(auth_code)
                response = session.generate_token()
                if "access_token" in response:
                    st.session_state["access_token"] = response["access_token"]
                    st.success("లాగిన్ విజయవంతమైంది! ఇప్పుడు కింద Scan నొక్కండి.")
                else:
                    st.error(f"లాగిన్ విఫలమైంది: {response}")
            except Exception as e:
                st.error(f"లోపం: {e}")

# --- స్కాన్ చేయాల్సిన NSE F&O స్టాక్స్ ---
WATCHLIST = [
    {"symbol": "NSE:RELIANCE-EQ", "name": "RELIANCE", "step": 20},
    {"symbol": "NSE:HDFCBANK-EQ", "name": "HDFCBANK", "step": 20},
    {"symbol": "NSE:ICICIBANK-EQ", "name": "ICICIBANK", "step": 20},
    {"symbol": "NSE:INFY-EQ", "name": "INFY", "step": 20},
    {"symbol": "NSE:TCS-EQ", "name": "TCS", "step": 50},
    {"symbol": "NSE:SBIN-EQ", "name": "SBIN", "step": 10},
    {"symbol": "NSE:TATAMOTORS-EQ", "name": "TATAMOTORS", "step": 10},
    {"symbol": "NSE:AXISBANK-EQ", "name": "AXISBANK", "step": 20},
    {"symbol": "NSE:BAJFINANCE-EQ", "name": "BAJFINANCE", "step": 100},
    {"symbol": "NSE:LT-EQ", "name": "LT", "step": 50},
    {"symbol": "NSE:KOTAKBANK-EQ", "name": "KOTAKBANK", "step": 20},
    {"symbol": "NSE:MARUTI-EQ", "name": "MARUTI", "step": 100},
    {"symbol": "NSE:SUNPHARMA-EQ", "name": "SUNPHARMA", "step": 20},
    {"symbol": "NSE:M&M-EQ", "name": "M&M", "step": 50},
    {"symbol": "NSE:TITAN-EQ", "name": "TITAN", "step": 50}
]

def get_atm_strike(price, step, option_type):
    atm = round(price / step) * step
    return f"{atm} {option_type}"

def analyze_stock(fyers, stock):
    today = datetime.now().strftime("%Y-%m-%d")
    yesterday = (datetime.now() - timedelta(days=4)).strftime("%Y-%m-%d")
    
    data = {
        "symbol": stock["symbol"],
        "resolution": "5",
        "date_format": "1",
        "range_from": yesterday,
        "range_to": today,
        "cont_flag": "1"
    }
    
    response = fyers.history(data=data)
    if response.get("s") != "ok" or not response.get("candles"):
        return None
        
    df = pd.DataFrame(response["candles"], columns=["epoch", "open", "high", "low", "close", "volume"])
    df["datetime"] = pd.to_datetime(df["epoch"], unit="s") + pd.Timedelta(hours=5, minutes=30)
    df.set_index("datetime", inplace=True)
    
    # ఇండికేటర్స్ (VWAP + EMA + RSI + Volume)
    df["EMA9"] = ta.ema(df["close"], length=9)
    df["EMA21"] = ta.ema(df["close"], length=21)
    df["RSI"] = ta.rsi(df["close"], length=14)
    df["VWAP"] = ta.vwap(df["high"], df["low"], df["close"], df["volume"])
    df["VOL_AVG"] = df["volume"].rolling(20).mean()
    
    last = df.iloc[-1]
    prev = df.iloc[-2]
    
    bullish = (
        last["close"] > last["VWAP"] and
        last["EMA9"] > last["EMA21"] and
        last["RSI"] > 60 and
        last["volume"] > (1.5 * last["VOL_AVG"]) and
        last["close"] > prev["high"]
    )
    
    bearish = (
        last["close"] < last["VWAP"] and
        last["EMA9"] < last["EMA21"] and
        last["RSI"] < 40 and
        last["volume"] > (1.5 * last["VOL_AVG"]) and
        last["close"] < prev["low"]
    )
    
    price = round(last["close"], 2)
    if bullish:
        return {
            "Stock": stock["name"],
            "Signal": "🟢 BUY",
            "Entry": price,
            "SL": round(price * 0.99, 2),
            "Target": round(price * 1.02, 2),
            "Option": get_atm_strike(price, stock["step"], "CE"),
            "RSI": round(last["RSI"], 1)
        }
    elif bearish:
        return {
            "Stock": stock["name"],
            "Signal": "🔴 SELL",
            "Entry": price,
            "SL": round(price * 1.01, 2),
            "Target": round(price * 0.98, 2),
            "Option": get_atm_strike(price, stock["step"], "PE"),
            "RSI": round(last["RSI"], 1)
        }
    return None

# --- 2. ట్యాబ్ కోసం పెద్ద Scan బటన్ & కార్డులు ---
st.divider()
if st.button("🔍 ఇప్పుడే మార్కెట్ స్కాన్ చేయండి (Scan Now)", type="primary", use_container_width=True):
    if not client_id or not st.session_state["access_token"]:
        st.warning("ముందుగా పైన ఉన్న Fyers అకౌంట్ లాగిన్ పూర్తి చేయండి.")
    else:
        fyers = fyersModel.FyersModel(
            client_id=client_id, 
            is_async=False, 
            token=st.session_state["access_token"], 
            log_path=""
        )
        results = []
        progress = st.progress(0)
        
        for idx, stock in enumerate(WATCHLIST):
            res = analyze_stock(fyers, stock)
            if res:
                results.append(res)
            progress.progress((idx + 1) / len(WATCHLIST))
            
        if results:
            st.success(f"మొత్తం {len(results)} ట్రేడ్ సిగ్నల్స్ దొరికాయి!")
            for item in results:
                with st.container(border=True):
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric(item["Stock"], item["Signal"])
                    c2.metric("Entry / Option", f"₹{item['Entry']}", item["Option"])
                    c3.metric("Target", f"₹{item['Target']}")
                    c4.metric("Stop Loss", f"₹{item['SL']}", f"RSI: {item['RSI']}")
        else:
            st.info("ప్రస్తుతం కండిషన్స్ మ్యాచ్ అయిన స్టాక్స్ ఏవీ లేవు. 5 నిమిషాల తర్వాత మళ్లీ Scan నొక్కండి.")
