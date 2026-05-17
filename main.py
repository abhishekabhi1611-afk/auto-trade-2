import datetime
import math
from fastapi import FastAPI, Request

app = FastAPI()

# Configuration: Change this to match your asset's strike spacing (e.g., Nifty = 50, BankNifty = 100)
STRIKE_SPACING = 50 

def get_expiry_week():
    """
    Applies the 3-day rule: if the current weekly expiry is <= 3 days away,
    roll over to the next week's expiry to avoid aggressive theta decay.
    """
    today = datetime.date.today()
    
    # Find the upcoming Thursday (weekday 3 in Python's datetime where Monday=0, Sunday=6)
    days_until_thursday = (3 - today.weekday()) % 7
    
    # If today is Thursday, days_until_thursday is 0. 
    # If we are within 3 days of Thursday (Mon, Tue, Wed, Thu), shift to the following week.
    if days_until_thursday <= 3:
        return "NEXT_WEEK"
    return "CURRENT_WEEK"

def broker_place_order(strike: int, option_type: str, action: str, quantity: int, expiry: str, ticker: str):
    """
    MIDDLEWARE CONNECTOR: Replace the print statement below with your 
    actual broker API client execution code (e.g., Zerodha Kite, Angel One, 
    Interactive Brokers, Alice Blue, etc.)
    """
    # Example structured log statement
    print(f"[BROKER API] Order Sent -> {action} {quantity} Lot(s) | {ticker} | Strike: {strike} | Type: {option_type} | Expiry Ref: {expiry}")
    
    # Your broker integration goes here, for example:
    # broker.place_order(
    #     tradingsymbol=f"{ticker}",
    #     exchange="NFO",
    #     transaction_type=action,
    #     quantity=quantity * MARKET_LOT_SIZE,
    #     order_type="MARKET",
    #     product="MIS"
    # )
    pass

@app.post("/webhook")
async def receive_tradingview_alert(request: Request):
    payload = await request.json()
    
    action = payload.get("action")      # "BUY_SPREAD" or "SELL_SPREAD"
    spot_price = payload.get("price")    # Dynamic price from TradingView
    ticker = payload.get("ticker")       # The symbol being traded
    lots = payload.get("lots", 1)        # Locked at 1 lot by default
    
    if not action or not spot_price or not ticker:
        return {"status": "error", "message": "Missing required payload fields"}
    
    # 1. Calculate the exact ATM Strike (rounds mathematically to nearest interval)
    atm_strike = int(round(spot_price / STRIKE_SPACING) * STRIKE_SPACING)
    
    # 2. Run the Expiry Filter
    expiry_preference = get_expiry_week()
    
    # 3. Fire orders sequentially to optimize margin, secure hedges, and avoid rejections
    if action == "BUY_SPREAD":
        print(f"Processing 1-Lot Bull Call Spread for {ticker} ({expiry_preference})")
        
        # --- ORDER 1: BUY THE ATM CALL LEG FIRST (Secures margin safety) ---
        broker_place_order(strike=atm_strike, option_type="CE", action="BUY", quantity=lots, expiry=expiry_preference, ticker=ticker)
        
        # --- ORDER 2: SELL THE OTM CALL LEG SECOND ---
        broker_place_order(strike=atm_strike + STRIKE_SPACING, option_type="CE", action="SELL", quantity=lots, expiry=expiry_preference, ticker=ticker)
        
    elif action == "SELL_SPREAD":
        print(f"Processing 1-Lot Bear Put Spread for {ticker} ({expiry_preference})")
        
        # --- ORDER 1: BUY THE ATM PUT LEG FIRST (Secures margin safety) ---
        broker_place_order(strike=atm_strike, option_type="PE", action="BUY", quantity=lots, expiry=expiry_preference, ticker=ticker)
        
        # --- ORDER 2: SELL THE OTM PUT LEG SECOND ---
        broker_place_order(strike=atm_strike - STRIKE_SPACING, option_type="PE", action="SELL", quantity=lots, expiry=expiry_preference, ticker=ticker)

    return {"status": "success", "message": f"1-Lot {action} executed sequentially."}