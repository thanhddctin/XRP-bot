import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
import time
from binance.client import Client
import os
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(page_title="XRP Futures Bot Dashboard", layout="wide")
st.title("🚀 XRP Futures X20 Bot Dashboard (Testnet)")

# Kết nối Binance Testnet
client = Client(os.getenv('API_KEY'), os.getenv('API_SECRET'), testnet=True)

# Sidebar
st.sidebar.header("Thông tin Bot")
st.sidebar.write("**Symbol:** XRPUSDT")
st.sidebar.write("**Leverage:** X20")
st.sidebar.write("**Interval:** 5 phút")
st.sidebar.write("**Chạy bot:** Mỗi 15 phút")

if st.sidebar.button("🔄 Làm mới dữ liệu ngay"):
    st.rerun()

# ================== LẤY DỮ LIỆU NẾN (KHÔNG CẦN KEY) ==================
def get_klines():
    url = "https://api.binance.com/api/v3/klines"
    params = {'symbol': 'XRPUSDT', 'interval': '5m', 'limit': 200}
    response = requests.get(url, params=params)
    data = response.json()
    
    df = pd.DataFrame(data, columns=['open_time','open','high','low','close','volume','close_time','quote_volume','trades','taker_buy_base','taker_buy_quote','ignore'])
    df = df[['open_time', 'open', 'high', 'low', 'close', 'volume']].copy()
    df['open_time'] = pd.to_datetime(df['open_time'], unit='ms')
    df[['open','high','low','close','volume']] = df[['open','high','low','close','volume']].astype(float)
    return df

# ================== SỐ DƯ & VỊ THẾ (có xử lý lỗi) ==================
col1, col2 = st.columns(2)

with col1:
    try:
        balance_info = client.futures_account_balance()
        usdt_balance = next((float(b['balance']) for b in balance_info if b['asset'] == 'USDT'), 0.0)
        st.success(f"💰 Số dư USDT Testnet: **{usdt_balance:.2f}**")
    except Exception as e:
        st.error("❌ Không lấy được số dư Futures. Kiểm tra API Key có quyền Futures chưa?")

with col2:
    try:
        positions = client.futures_position_information(symbol="XRPUSDT")
        pos_amt = next((float(p['positionAmt']) for p in positions if float(p['positionAmt']) != 0), 0)
        entry_price = next((float(p['entryPrice']) for p in positions if float(p['positionAmt']) != 0), 0)
        
        if pos_amt > 0:
            status = f"🟢 LONG ({pos_amt} XRP)"
        elif pos_amt < 0:
            status = f"🔴 SHORT ({abs(pos_amt)} XRP)"
        else:
            status = "⚪ Không có vị thế"
            
        st.success(f"📍 Vị thế hiện tại: **{status}**")
        if entry_price > 0:
            st.caption(f"Entry Price: {entry_price:.4f}")
    except Exception as e:
        st.warning("⚠️ Không lấy được vị thế. Có thể chưa có lệnh nào hoặc API Key chưa hỗ trợ Futures.")

# ================== BIỂU ĐỒ NẾN ==================
st.subheader("📊 Biểu đồ giá XRPUSDT (5 phút)")

df = get_klines()

fig = go.Figure(data=[go.Candlestick(
    x=df['open_time'],
    open=df['open'],
    high=df['high'],
    low=df['low'],
    close=df['close'],
    name="XRPUSDT",
    increasing_line_color='lime',
    decreasing_line_color='red'
)])

df['ema12'] = df['close'].ewm(span=12, adjust=False).mean()
df['ema26'] = df['close'].ewm(span=26, adjust=False).mean()

fig.add_trace(go.Scatter(x=df['open_time'], y=df['ema12'], name='EMA 12', line=dict(color='orange', width=1.5)))
fig.add_trace(go.Scatter(x=df['open_time'], y=df['ema26'], name='EMA 26', line=dict(color='purple', width=1.5)))

fig.update_layout(
    title="Biểu đồ nến XRPUSDT - 5 phút",
    xaxis_title="Thời gian",
    yaxis_title="Giá (USDT)",
    height=650,
    xaxis_rangeslider_visible=False,
    template="plotly_dark",
    legend=dict(yanchor="top", y=0.99, xanchor="left", x=0.01)
)

st.plotly_chart(fig, use_container_width=True)

st.info("💡 Bot chính (xrp.py) đang chạy ngầm mỗi 15 phút. Dashboard tự cập nhật mỗi 10 giây.")
st.caption("Nếu thấy lỗi số dư/vị thế → Tạo lại API Key cho **Futures Testnet** tại https://testnet.binance.vision/")

# Auto refresh
time.sleep(10)
st.rerun()