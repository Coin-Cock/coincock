"""按类型预备唯一 ID；每八小时补满，领取遇到空池时同步补满。"""

from __future__ import annotations

from main_app.log_text import log_message
import logging
import re
import secrets
import threading
import weakref
from collections import deque

from fastapi import HTTPException
from main_app.frontend_i18n import frontend_i18n as fi18n


ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"
RESERVE_SIZE = 20
TASK_RESERVE_SIZE = 100
CHECK_INTERVAL_SECONDS = 8 * 60 * 60
_POOLS = weakref.WeakSet()
_CHECK_EVENT = threading.Event()
_WORKER_LOCK = threading.Lock()
_WORKER = None


def _check_pools():
    while not _CHECK_EVENT.wait(CHECK_INTERVAL_SECONDS):
        with _WORKER_LOCK:
            pools = list(_POOLS)
        for pool in pools:
            _refill_safely(pool)


def _refill_safely(pool):
    try:
        pool.refill()
    except Exception:
        logging.getLogger(__name__).exception(log_message('main_modules_module_id_pool.refill_safely_01'), pool.kind)


class IdPool:
    def __init__(self, kind, *, length=4, prefix="", suffix="", alphabet=ALPHABET,
                 occupied=(), reserve_size=None):
        self.kind = kind
        self.length = length
        self.prefix = prefix
        self.suffix = suffix
        self.alphabet = alphabet
        self.capacity = len(alphabet) ** length
        self.reserve_size = (TASK_RESERVE_SIZE if suffix == "t" else RESERVE_SIZE) if reserve_size is None else reserve_size
        self.pattern = re.compile(
            re.escape(prefix) + "[" + re.escape(alphabet) + "]{" + str(length) + "}" + re.escape(suffix)
        )
        self.lock = threading.RLock()
        self.fill_lock = threading.Lock()
        self.ready = deque()
        self.used = {str(value).strip().lower() for value in occupied
                     if self.pattern.fullmatch(str(value).strip().lower())}
        self.refill()
        global _WORKER
        with _WORKER_LOCK:
            _POOLS.add(self)
            if _WORKER is None:
                _WORKER = threading.Thread(target=_check_pools, name="id-reserve", daemon=True)
                _WORKER.start()

    def seed(self, occupied, *, refill=True):
        """仅在启动恢复或显式重新载入数据时同步已有占用。"""
        occupied = {str(value).strip().lower() for value in occupied}
        with self.lock:
            self.used.update(value for value in occupied if self.pattern.fullmatch(value))
            self.ready = deque(value for value in self.ready if value not in occupied)

        if refill:
            self.refill()

    def take(self):
        with self.lock:
            if self.ready:
                return self.ready.popleft()
        # 所有补货共用同一把补货锁；等待者取得锁后必须重新确认是否仍为空。
        # 空池补货期间持有领取锁，确保整批备好以后才允许继续领取。
        with self.fill_lock, self.lock:
            if not self.ready:
                self._fill()
            if not self.ready:
                raise HTTPException(status_code=503, detail=fi18n("ui.backend.text.id_reserve_empty"))
            return self.ready.popleft()

    def claim(self, value):
        """登记外部明确指定的 ID，防止它与尚未领取的备用 ID 重复。"""
        with self.lock:
            if value in self.used:
                return False
            self.used.add(value)
            return True

    def release(self, value):
        """归还已经领取但尚未正式使用的 ID，供后续随机补货重新选取。"""
        with self.lock:
            self.used.discard(value)

    def refill(self):
        # 不使用任何业务存储锁，避免创建流程与补货线程互相等待。
        with self.fill_lock:
            self._fill()

    def _fill(self):
        """调用方必须持有补货锁，防止定时补货和空池补货同时生成。"""
        while True:
            with self.lock:
                if len(self.ready) >= self.reserve_size or len(self.used) >= self.capacity:
                    return
            candidate = self._candidate()
            with self.lock:
                if candidate in self.used:
                    continue
                self.used.add(candidate)
                self.ready.append(candidate)

    def _candidate(self):
        # 只有补货阶段执行随机生成和查重；接近空间上限时有限遍历剩余空间。
        for _ in range(128):
            candidate = self.prefix + "".join(secrets.choice(self.alphabet) for _ in range(self.length)) + self.suffix
            with self.lock:
                if candidate not in self.used:
                    return candidate
        start = secrets.randbelow(self.capacity)
        for offset in range(self.capacity):
            number = (start + offset) % self.capacity
            chars = [self.alphabet[0]] * self.length
            for index in range(self.length - 1, -1, -1):
                number, digit = divmod(number, len(self.alphabet))
                chars[index] = self.alphabet[digit]
            candidate = self.prefix + "".join(chars) + self.suffix
            with self.lock:
                if candidate not in self.used:
                    return candidate
        raise RuntimeError("id_space_exhausted:" + self.kind)
