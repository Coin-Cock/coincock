__all__ = ["HyperliquidAdapter"]


def __getattr__(name):
    if name == "HyperliquidAdapter":
        from .adapter import HyperliquidAdapter

        return HyperliquidAdapter
    raise AttributeError(name)
