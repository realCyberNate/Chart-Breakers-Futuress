from datetime import datetime, timedelta
from bson import ObjectId
from pymongo import MongoClient
from config import MONGODB_URI

client = None
db = None
signals_collection = None


def connect():
    global client, db, signals_collection
    if not MONGODB_URI:
        print("[MONGO] No MONGODB_URI set - signal history disabled")
        return False
    try:
        client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
        client.server_info()
        db = client["crypto_signals"]
        signals_collection = db["signals"]
        signals_collection.create_index([("symbol", 1), ("timestamp", -1)])
        signals_collection.create_index([("status", 1)])
        print("[MONGO] Connected successfully")
        return True
    except Exception as e:
        print(f"[MONGO] Connection failed: {e}")
        return False


def save_signal(signal_data):
    if signals_collection is None:
        return None
    try:
        doc = {
            **signal_data,
            "timestamp": datetime.utcnow(),
            "status": "active",
            "tp1_hit": False,
            "tp2_hit": False,
            "tp3_hit": False,
            "sl_hit": False,
        }
        result = signals_collection.insert_one(doc)
        return result.inserted_id
    except Exception as e:
        print(f"[MONGO] Error saving signal: {e}")
        return None


def get_active_signals():
    if signals_collection is None:
        return []
    try:
        cursor = signals_collection.find({"status": "active"})
        return list(cursor)
    except Exception as e:
        print(f"[MONGO] Error fetching active signals: {e}")
        return []


def mark_tp_hit(signal_id, tp_level):
    if signals_collection is None:
        return
    try:
        update = {f"tp{tp_level}_hit": True, f"tp{tp_level}_hit_at": datetime.utcnow()}
        if tp_level == 3:
            update["status"] = "completed"
        signals_collection.update_one({"_id": signal_id}, {"$set": update})
    except Exception as e:
        print(f"[MONGO] Error marking TP{tp_level} hit: {e}")


def mark_sl_hit(signal_id):
    if signals_collection is None:
        return
    try:
        signals_collection.update_one(
            {"_id": signal_id},
            {"$set": {"sl_hit": True, "sl_hit_at": datetime.utcnow(), "status": "stopped"}}
        )
    except Exception as e:
        print(f"[MONGO] Error marking SL hit: {e}")


def is_duplicate_signal(symbol, direction):
    if signals_collection is None:
        return False
    try:
        count = signals_collection.count_documents({
            "symbol": symbol,
            "direction": direction,
            "status": "active",
        })
        return count > 0
    except Exception as e:
        print(f"[MONGO] Error checking duplicate: {e}")
        return False


def get_daily_signal_count():
    if signals_collection is None:
        return 0
    try:
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        count = signals_collection.count_documents({
            "timestamp": {"$gte": today_start},
            "source": "auto_scan",
        })
        return count
    except Exception as e:
        print(f"[MONGO] Error counting daily signals: {e}")
        return 0


def get_daily_remaining():
    from config import DAILY_SIGNAL_LIMIT
    if signals_collection is None:
        return DAILY_SIGNAL_LIMIT
    used = get_daily_signal_count()
    return max(0, DAILY_SIGNAL_LIMIT - used)


def get_weekly_signals(week_start, week_end):
    if signals_collection is None:
        return []
    try:
        cursor = signals_collection.find({
            "timestamp": {"$gte": week_start, "$lt": week_end},
            "source": "auto_scan",
        })
        return list(cursor)
    except Exception as e:
        print(f"[MONGO] Error fetching weekly signals: {e}")
        return []


def get_week_boundaries():
    now = datetime.utcnow()
    days_since_monday = now.weekday()
    week_start = (now - timedelta(days=days_since_monday + 7)).replace(hour=0, minute=0, second=0, microsecond=0)
    week_end = week_start + timedelta(days=7)
    return week_start, week_end


def get_current_week_start():
    now = datetime.utcnow()
    days_since_monday = now.weekday()
    return (now - timedelta(days=days_since_monday)).replace(hour=0, minute=0, second=0, microsecond=0)


def get_recent_signals(symbol=None, limit=10):
    if signals_collection is None:
        return []
    try:
        query = {}
        if symbol:
            query["symbol"] = symbol
        cursor = signals_collection.find(query).sort("timestamp", -1).limit(limit)
        return list(cursor)
    except Exception as e:
        print(f"[MONGO] Error fetching signals: {e}")
        return []
