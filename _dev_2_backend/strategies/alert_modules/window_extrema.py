"""波动监控窗口极值：保留相同极值的首次出现时间及原有先进先出过期规则。"""

from collections import deque


class AlertWindowExtrema:
    def __init__(self):
        self.samples = deque()
        self.highs = deque()
        self.lows = deque()

    def __len__(self):
        return len(self.samples)

    def append(self, timestamp, price, window):
        sample = (timestamp, price)
        self.samples.append(sample)
        # 严格比较：相同价格必须保留较早的样本。
        while self.highs and self.highs[-1][1] < price:
            self.highs.pop()
        while self.lows and self.lows[-1][1] > price:
            self.lows.pop()
        self.highs.append(sample)
        self.lows.append(sample)
        cutoff = timestamp - window
        # 按原始队列顺序过期，系统时间回拨时也保持原有行为。
        while self.samples and self.samples[0][0] < cutoff:
            expired = self.samples.popleft()
            if self.highs and self.highs[0] is expired:
                self.highs.popleft()
            if self.lows and self.lows[0] is expired:
                self.lows.popleft()

    def extrema(self):
        maximum, maximum_at = 0.0, 0.0
        minimum, minimum_at = float("inf"), 0.0
        if self.highs and self.highs[0][1] > maximum:
            maximum_at, maximum = self.highs[0]
        if self.lows and self.lows[0][1] < minimum:
            minimum_at, minimum = self.lows[0]
        return maximum, maximum_at, minimum, minimum_at
