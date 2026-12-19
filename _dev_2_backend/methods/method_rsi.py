"""Shared RSI preparation and Wilder calculation; None means unavailable while genuine zero values remain valid."""

import math


def merge_rsi_klines(old_rows, new_rows, max_len=200):
    """Prefer the latest snapshot for duplicate timestamps, sort chronologically and retain recent candles."""
    candles = {row[0]: row for row in old_rows or []}
    for row in new_rows or []:
        candles[row[0]] = row
    return [candles[key] for key in sorted(candles)[-max_len:]]


def calculate_kline_rsi(rows, period=14):
    """Deduplicate and sort candles, extract closes and validate input."""
    rows = merge_rsi_klines([], rows)
    return calculate_rsi([row[4] for row in rows], period)


def calculate_rsi(closes, period=14):
    """Calculate RSI from closing prices and a period defaulting to 14; return 0-100 or None for insufficient or invalid data."""
    if not closes or len(closes) < period + 1:
        return None
    try:
        closes = [float(value) for value in closes]
    except (TypeError, ValueError, OverflowError):
        return None
    if any(not math.isfinite(value) or value <= 0 for value in closes):
        return None
    
    # Require enough data.
    # Calculate price changes.
    gains = []
    losses = []
    
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i-1]
        if delta > 0:
            gains.append(delta)
            losses.append(0.0)
        else:
            gains.append(0.0)
            losses.append(abs(delta))
            
    # Initial averages
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    
    # Wilder's smoothing
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        
    if avg_loss == 0:
        return 100.0
    
    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))
    
    return rsi
