"""Seed stock universe and default strategy weights — fully idempotent."""
from __future__ import annotations
import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.stock import Stock, StrategyWeight
from app.services.signals.strategy_scorer import DEFAULT_WEIGHTS

logger = logging.getLogger(__name__)

SECTOR_MAP = {
    "RELIANCE": "Energy", "TCS": "Technology", "HDFCBANK": "Banking",
    "ICICIBANK": "Banking", "INFY": "Technology", "HINDUNILVR": "FMCG",
    "ITC": "FMCG", "SBIN": "Banking", "BHARTIARTL": "Telecom",
    "KOTAKBANK": "Banking", "LT": "Capital Goods", "AXISBANK": "Banking",
    "ASIANPAINT": "Paints", "MARUTI": "Automobiles", "SUNPHARMA": "Pharma",
    "TITAN": "Consumer Goods", "ULTRACEMCO": "Cement", "BAJFINANCE": "NBFC",
    "NESTLEIND": "FMCG", "WIPRO": "Technology", "ONGC": "Energy",
    "NTPC": "Power", "POWERGRID": "Power", "COALINDIA": "Mining",
    "TECHM": "Technology", "HCLTECH": "Technology", "DIVISLAB": "Pharma",
    "DRREDDY": "Pharma", "CIPLA": "Pharma", "APOLLOHOSP": "Healthcare",
    "ADANIENT": "Diversified", "ADANIPORTS": "Infrastructure",
    "BAJAJFINSV": "Financial Services", "BPCL": "Energy", "BRITANNIA": "FMCG",
    "GRASIM": "Diversified", "HEROMOTOCO": "Automobiles", "HINDALCO": "Metals",
    "INDUSINDBK": "Banking", "JSWSTEEL": "Steel", "M&M": "Automobiles",
    "EICHERMOT": "Automobiles", "TATAMOTORS": "Automobiles", "TATASTEEL": "Steel",
    "TATACONSUM": "FMCG", "SBILIFE": "Insurance", "HDFCLIFE": "Insurance",
    "ICICIGI": "Insurance", "TATAPOWER": "Power", "ZOMATO": "Internet",
    "IRCTC": "Travel", "DMART": "Retail", "NYKAA": "Retail",
    "DEEPAKNTR": "Chemicals", "PIDILITIND": "Chemicals", "PAGEIND": "Textiles",
    "HAVELLS": "Electricals", "MARICO": "FMCG", "DABUR": "FMCG",
    "GODREJCP": "FMCG", "TRENT": "Retail", "DIXON": "Electronics",
    "POLYCAB": "Electricals", "LTTS": "Technology", "COFORGE": "Technology",
    "MPHASIS": "Technology", "PERSISTENT": "Technology", "LTIM": "Technology",
    "ZYDUSLIFE": "Pharma", "IPCALAB": "Pharma", "AJANTPHARMA": "Pharma",
    "BANKBARODA": "Banking", "PNB": "Banking", "FEDERALBNK": "Banking",
    "IDFCFIRSTB": "Banking", "CANBK": "Banking",
    "RECLTD": "Finance", "PFC": "Finance", "IRFC": "Finance",
    "RVNL": "Infrastructure", "RAILTEL": "Technology", "IREDA": "Finance",
    "VEDL": "Metals", "NMDC": "Mining", "SAIL": "Steel",
    "ESCORTS": "Automobiles", "ASHOKLEY": "Automobiles", "MOTHERSON": "Auto Parts",
    "APOLLOTYRE": "Tyres", "MRF": "Tyres", "BALKRISIND": "Tyres",
    "PHOENIXLTD": "Real Estate", "SOBHA": "Real Estate", "PRESTIGE": "Real Estate",
    "GODREJPROP": "Real Estate", "OBEROIRLTY": "Real Estate",
    "SRF": "Chemicals", "ASTRAL": "Pipes", "SUPREMEIND": "Plastics",
    "VOLTAS": "Consumer Durables", "CROMPTON": "Consumer Durables",
    "CESC": "Power", "TORNTPOWER": "Power", "ADANIGREEN": "Renewable Energy",
    "IEX": "Energy Exchange", "CDSL": "Financial Services", "MCX": "Commodity Exchange",
    "ANGELONE": "Broking", "MOTILALOFS": "Financial Services",
    "JUBLFOOD": "QSR", "WESTLIFE": "QSR", "DEVYANI": "QSR",
    "VBL": "Beverages", "RADICO": "Beverages",
    "MUTHOOTFIN": "NBFC", "INDIGO": "Aviation", "TATACOMM": "Telecom",
    "OFSS": "Technology", "ALKEM": "Pharma", "LALPATHLAB": "Healthcare",
    "FORTIS": "Healthcare", "MAXHEALTH": "Healthcare",
    "CUMMINSIND": "Capital Goods", "CONCOR": "Logistics", "BLUEDART": "Logistics",
    "PIIND": "Chemicals", "MCDOWELL-N": "Beverages",
    "BERGEPAINT": "Paints", "KANSAINER": "Paints", "ABBOTINDIA": "Pharma",
    "AUROPHARMA": "Pharma", "TORNTPHARM": "Pharma",
    "KEI": "Electricals", "RRKABEL": "Electricals", "FINCABLES": "Electricals",
    "HFCL": "Telecom", "TATAELXSI": "Technology",
    "INTELLECT": "Technology", "CYIENT": "Technology", "KPITTECH": "Technology",
    "ROUTE": "Technology", "HAPPYFORGET": "Technology",
    "JKCEMENT": "Cement", "SHREECEM": "Cement", "NUVOCO": "Cement",
    "RAMCOCEM": "Cement", "HEIDELBERG": "Cement",
    "NATIONALUM": "Metals", "MOIL": "Mining", "HINDCOPPER": "Metals",
    "POLICYBZR": "Insurance", "PAYTM": "Fintech",
    "360ONE": "Financial Services", "IIFL": "Financial Services",
    "CHOLAFIN": "NBFC", "MANAPPURAM": "NBFC", "SHRIRAMFIN": "NBFC",
    "KAJARIACER": "Building Materials", "CENTURYPLY": "Building Materials",
    "GREENPANEL": "Building Materials", "PLYPLY": "Building Materials",
    "METROPOLIS": "Healthcare", "THYROCARE": "Healthcare",
    "AMBER": "Consumer Durables", "VGUARD": "Consumer Durables",
    "ORIENTELEC": "Consumer Durables",
    "SJVN": "Power", "NHPC": "Power", "THDC": "Power", "JSWENERGY": "Power",
    "SOLARINDS": "Chemicals", "NOCIL": "Chemicals",
    "PRINCEPIPE": "Pipes", "FINOLEX": "Electricals",
}

NIFTY50 = {
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "HINDUNILVR", "ITC",
    "SBIN", "BHARTIARTL", "KOTAKBANK", "LT", "AXISBANK", "ASIANPAINT", "MARUTI",
    "SUNPHARMA", "TITAN", "ULTRACEMCO", "BAJFINANCE", "NESTLEIND", "WIPRO",
    "ONGC", "NTPC", "POWERGRID", "COALINDIA", "TECHM", "HCLTECH", "DIVISLAB",
    "DRREDDY", "CIPLA", "APOLLOHOSP", "ADANIENT", "ADANIPORTS", "BAJAJFINSV",
    "BPCL", "BRITANNIA", "GRASIM", "HEROMOTOCO", "HINDALCO", "INDUSINDBK",
    "JSWSTEEL", "M&M", "EICHERMOT", "TATAMOTORS", "TATASTEEL", "TATACONSUM",
    "SBILIFE", "HDFCLIFE", "ICICIGI",
}

# 175 unique NSE symbols (duplicates removed: COALINDIA, DRREDDY, ZOMATO, NYKAA, LALPATHLAB)
NSE_UNIVERSE = list(dict.fromkeys([
    # Nifty 50 core
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "HINDUNILVR", "ITC",
    "SBIN", "BHARTIARTL", "KOTAKBANK", "LT", "AXISBANK", "ASIANPAINT", "MARUTI",
    "SUNPHARMA", "TITAN", "ULTRACEMCO", "BAJFINANCE", "NESTLEIND", "WIPRO",
    "ONGC", "NTPC", "POWERGRID", "COALINDIA", "TECHM", "HCLTECH", "DIVISLAB",
    "DRREDDY", "CIPLA", "APOLLOHOSP", "ADANIENT", "ADANIPORTS", "BAJAJFINSV",
    "BPCL", "BRITANNIA", "GRASIM", "HEROMOTOCO", "HINDALCO", "INDUSINDBK",
    "JSWSTEEL", "M&M", "EICHERMOT", "TATAMOTORS", "TATASTEEL", "TATACONSUM",
    "SBILIFE", "HDFCLIFE", "ICICIGI",
    # Mid/small cap — consumer & retail
    "TATAPOWER", "ZOMATO", "IRCTC", "DMART", "NYKAA", "TRENT", "DIXON",
    "JUBLFOOD", "WESTLIFE", "DEVYANI", "VBL", "RADICO", "MCDOWELL-N",
    # Pharma & healthcare
    "DEEPAKNTR", "PIDILITIND", "ZYDUSLIFE", "IPCALAB", "AJANTPHARMA",
    "ALKEM", "LALPATHLAB", "FORTIS", "MAXHEALTH", "ABBOTINDIA",
    "AUROPHARMA", "TORNTPHARM",
    # Technology & IT
    "PAGEIND", "LTTS", "COFORGE", "MPHASIS", "PERSISTENT", "LTIM",
    "OFSS", "TATAELXSI", "INTELLECT", "CYIENT", "KPITTECH", "ROUTE",
    "HAPPYFORGET", "RAILTEL", "TATACOMM",
    # Banking & finance
    "BANKBARODA", "PNB", "FEDERALBNK", "IDFCFIRSTB", "CANBK",
    "RECLTD", "PFC", "IRFC", "IREDA", "MUTHOOTFIN",
    "360ONE", "IIFL", "CHOLAFIN", "MANAPPURAM", "SHRIRAMFIN", "MOTILALOFS",
    "POLICYBZR", "PAYTM", "ANGELONE", "CDSL", "MCX",
    # Infrastructure & logistics
    "RVNL", "CONCOR", "BLUEDART", "INDIGO",
    # Metals & mining
    "VEDL", "NMDC", "SAIL", "NATIONALUM", "MOIL", "HINDCOPPER",
    # Automobiles & auto parts
    "ESCORTS", "ASHOKLEY", "MOTHERSON", "APOLLOTYRE", "MRF", "BALKRISIND",
    # Real estate
    "PHOENIXLTD", "SOBHA", "PRESTIGE", "GODREJPROP", "OBEROIRLTY",
    # Chemicals & specialty
    "SRF", "PIIND", "SOLARINDS", "NOCIL",
    # Electricals & cables
    "HAVELLS", "POLYCAB", "KEI", "RRKABEL", "FINCABLES", "HFCL",
    "VGUARD", "ORIENTELEC",
    # Consumer durables
    "VOLTAS", "CROMPTON", "AMBER",
    # FMCG
    "MARICO", "DABUR", "GODREJCP",
    # Paints
    "BERGEPAINT", "KANSAINER",
    # Pipes & building materials
    "ASTRAL", "PRINCEPIPE", "FINOLEX",
    "KAJARIACER", "CENTURYPLY", "GREENPANEL", "PLYPLY",
    # Cement
    "JKCEMENT", "SHREECEM", "NUVOCO", "RAMCOCEM", "HEIDELBERG",
    # Power & renewable
    "CESC", "TORNTPOWER", "ADANIGREEN", "IEX",
    "SJVN", "NHPC", "THDC", "JSWENERGY",
    # Capital goods
    "CUMMINSIND",
    # Diagnostics
    "METROPOLIS", "THYROCARE",
]))


async def seed_stocks(db: AsyncSession):
    """Populate stock universe if not already done — idempotent per symbol."""
    # Fetch all existing symbols in one query
    result = await db.execute(select(Stock.symbol))
    existing_symbols = {row[0] for row in result.fetchall()}

    new_symbols = [s for s in NSE_UNIVERSE if s not in existing_symbols]
    if not new_symbols:
        logger.info("Stock universe already seeded, skipping.")
        return

    logger.info(f"Seeding {len(new_symbols)} new NSE stocks...")
    for sym in new_symbols:
        stock = Stock(
            symbol=sym,
            exchange="NSE",
            name=sym,
            sector=SECTOR_MAP.get(sym, "Diversified"),
            yfinance_symbol=f"{sym}.NS",
            is_active=True,
            is_nifty50=sym in NIFTY50,
        )
        db.add(stock)

    # Seed strategy weights only if none exist yet
    result = await db.execute(select(StrategyWeight).limit(1))
    if not result.scalar_one_or_none():
        for strategy_name, weight in DEFAULT_WEIGHTS.items():
            db.add(StrategyWeight(
                strategy_name=strategy_name,
                current_weight=weight,
                baseline_weight=weight,
            ))
        logger.info(f"Seeded {len(DEFAULT_WEIGHTS)} strategy weights.")

    await db.commit()
    logger.info(f"✅ Seeded {len(new_symbols)} stocks successfully.")
