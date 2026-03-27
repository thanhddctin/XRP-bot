import pandas as pd
import numpy as np
import requests
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
import time
import schedule
from dotenv import load_dotenv
import os
from binance.client import Client
import warnings
warnings.filterwarnings('ignore')

load_dotenv()

# ================== CẤU HÌNH ==================
SYMBOL = 'XRPUSDT'
INTERVAL = '5m'
LIMIT = 1000                    # Dữ liệu thật tối đa
QUANTITY = 50.0                 # Số XRP mỗi lệnh (testnet)

USE_TESTNET = True             # Đổi thành True khi muốn trade testnet thật

API_KEY = os.getenv('API_KEY')
API_SECRET = os.getenv('API_SECRET')

if USE_TESTNET and (not API_KEY or not API_SECRET):
    print("❌ Chưa có API Key Testnet! Vui lòng kiểm tra file .env")
    exit()

# ================== CLIENT TESTNET ==================
if USE_TESTNET:
    client = Client(API_KEY, API_SECRET, testnet=True)
    print("🧪 ĐÃ KẾT NỐI TESTNET - Trade thật với tiền test!")
else:
    print("🔍 Chế độ Simulation (dữ liệu thật)")

# ================== LẤY DỮ LIỆU THẬT TỪ BINANCE ==================
def get_real_data():
    url = "https://api.binance.com/api/v3/klines"
    params = {
        'symbol': SYMBOL,
        'interval': INTERVAL,
        'limit': LIMIT
    }
    response = requests.get(url, params=params)
    data = response.json()
    
    df = pd.DataFrame(data, columns=[
        'open_time', 'open', 'high', 'low', 'close', 'volume',
        'close_time', 'quote_volume', 'trades', 'taker_buy_base',
        'taker_buy_quote', 'ignore'
    ])
    df = df[['open', 'high', 'low', 'close', 'volume']].astype(float)
    print(f"✅ Lấy {len(df)} nến XRPUSDT THẬT từ Binance")
    return df

# ================== TÍNH CHỈ BÁO THÊM (Bollinger + Stochastic) ==================
def calculate_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0).rolling(window=period).mean()
    loss = -delta.where(delta < 0, 0).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calculate_momentum(series, period=10):
    return series.diff(period)

def bollinger_bands(close, window=20, num_std=2):
    sma = close.rolling(window).mean()
    std = close.rolling(window).std()
    upper = sma + num_std * std
    lower = sma - num_std * std
    return upper, sma, lower

def stochastic(high, low, close, k=14, d=3):
    lowest_low = low.rolling(k).min()
    highest_high = high.rolling(k).max()
    k_line = 100 * (close - lowest_low) / (highest_high - lowest_low)
    d_line = k_line.rolling(d).mean()
    return k_line, d_line

# ================== TẠO FEATURES ==================
def add_features(df):
    df['rsi'] = calculate_rsi(df['close'])
    df['momentum'] = calculate_momentum(df['close'])
    df['returns'] = df['close'].pct_change()
    df['ema12'] = df['close'].ewm(span=12, adjust=False).mean()
    df['ema26'] = df['close'].ewm(span=26, adjust=False).mean()
    df['macd'] = df['ema12'] - df['ema26']
    
    df['bb_upper'], df['bb_middle'], df['bb_lower'] = bollinger_bands(df['close'])
    df['stoch_k'], df['stoch_d'] = stochastic(df['high'], df['low'], df['close'])
    
    # Target: 1 = BUY nếu giá tăng > 0.5% sau 5 nến
    df['future_return'] = df['close'].shift(-5) / df['close'] - 1
    df['target'] = np.where(df['future_return'] > 0.005, 1, 0)
    
    df = df.dropna().reset_index(drop=True)
    return df

# ================== TRAIN MODEL ==================
def train_model(df):
    features = ['rsi', 'momentum', 'macd', 'returns', 'bb_upper', 'bb_lower', 'stoch_k', 'stoch_d']
    X = df[features]
    y = df['target']
    
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    model = RandomForestClassifier(n_estimators=250, max_depth=12, random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)
    
    acc = accuracy_score(y_test, model.predict(X_test))
    print(f"✅ Model ML cải thiện xong! Accuracy: {acc:.2%}")
    return model, features

# ================== DỰ BÁO SIGNAL (ngưỡng đã điều chỉnh) ==================
def generate_ml_signal(df, model, features):
    latest = df.iloc[-1:]
    X_latest = latest[features]
    
    prob = model.predict_proba(X_latest)[0]
    prediction = model.predict(X_latest)[0]
    
    rsi = latest['rsi'].values[0]
    stoch_k = latest['stoch_k'].values[0]
    
    if prediction == 1 and prob[1] > 0.65 and rsi < 62 and stoch_k < 75:
        return 'BUY', prob[1]
    elif prediction == 0 and prob[0] > 0.67 and rsi > 38 and stoch_k > 25:
        return 'SELL', prob[0]
    else:
        return 'HOLD', max(prob)

# ================== ĐẶT LỆNH TESTNET ==================
def place_testnet_order(signal, current_price):
    if not USE_TESTNET:
        return
    
    try:
        if signal == 'BUY':
            order = client.order_market_buy(symbol=SYMBOL, quantity=QUANTITY)
            print(f"🚀 [TESTNET BUY] Đã mua {QUANTITY} XRP ≈ {current_price:.4f} USDT")
        elif signal == 'SELL':
            order = client.order_market_sell(symbol=SYMBOL, quantity=QUANTITY)
            print(f"🛑 [TESTNET SELL] Đã bán {QUANTITY} XRP ≈ {current_price:.4f} USDT")
    except Exception as e:
        print(f"❌ Lỗi đặt lệnh Testnet: {e}")

# ================== CHẠY BOT ==================
def run_bot(model, features):
    print(f"\n🔄 Bot đang chạy - {time.strftime('%H:%M:%S')}")
    df = get_real_data()
    df = add_features(df)
    
    signal, confidence = generate_ml_signal(df, model, features)
    current_price = df['close'].iloc[-1]
    
    print(f"📊 RSI: {df['rsi'].iloc[-1]:.2f} | Stoch: {df['stoch_k'].iloc[-1]:.2f} | Giá: {current_price:.4f} USDT")
    print(f"🤖 ML Signal: **{signal}** (Confidence: {confidence:.1%})")
    
    if signal != 'HOLD':
        print(f"⚡ Tín hiệu mạnh → Đang xử lý...")
        place_testnet_order(signal, current_price)
    else:
        print("⏸️ HOLD - Chờ tín hiệu rõ ràng hơn")

# ================== KHỞI ĐỘNG ==================
if __name__ == "__main__":
    print("🚀 BOT XRP MACHINE LEARNING ĐÃ CẢI TIẾN (Dữ liệu thật + Testnet)")
    
    df_train = get_real_data()
    df_train = add_features(df_train)
    model, features = train_model(df_train)
    
    run_bot(model, features)
    
    schedule.every(5).minutes.do(run_bot, model=model, features=features)
    
    while True:
        schedule.run_pending()
        time.sleep(1)