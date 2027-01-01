def macd(values):
    fast = ema_series(values, 12)
    slow = ema_series(values, 26)

    if not fast or not slow:
        return None, None

    macd_values = [
        fast[i - 11] - slow[i - 25]
        for i in range(25, len(values))
    ]

    signal = ema_series(macd_values, 9)

    if not signal:
        return macd_values[-1], None

    return macd_values[-1], signal[-1]
