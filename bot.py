max(c["high"] for c in c1[-5:])
    low = min(c["low"] for c in c1[-5:])
    is_sideways = (high - low) < 0.001
    trend_5_up = c5[-1]["close"] > c5[-5]["close"] if len(c5) > 5 else True
    trend_15_up = c15[-1]["close"] > c15[-5]["close"] if len(c15) > 5 else True
    trend_up = trend_5_up and trend_15_up
    vol = last.get("volume", 100)
    avg_vol = sum(c.get("volume", 100) for c in c1[-10:]) / 10
    vol_good = vol > avg_vol
    hour = datetime.now().hour
    good_session = 17 <= hour <= 22
    candle_size = abs(last["close"] - last["open"])
    avg_size = sum(abs(c["close"] - c["open"]) for c in c1[-10:]) / 10
    big_candle = candle_size > avg_size * 2.5
    double_up = candle_up and prev["close"] > prev["open"]
    double_down = (not candle_up) and prev["close"] < prev["open"]
    double_confirm = double_up or double_down
    score = 50
    if ema_up:
        score += 8
    if candle_up:
        score += 8
    if 50 < rsi < 70:
        score += 7
    if break_high:
        score += 7
    if trend_up:
        score += 10
    if vol_good:
        score += 8
    if good_session:
        score
