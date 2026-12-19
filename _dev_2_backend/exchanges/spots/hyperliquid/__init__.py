__all__ = ["SpotHyperliquidAdapter"]


def __getattr__(name):
    if name == "SpotHyperliquidAdapter":
        from .adapter import SpotHyperliquidAdapter

        return SpotHyperliquidAdapter
    raise AttributeError(name)
