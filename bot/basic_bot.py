"""BasicBot for Binance Futures Testnet (USDT-M).
- Uses python-binance (or compatible) Client
- Place market, limit, and stop-limit orders on testnet
- Logs requests/responses/errors
"""
import os
import logging
import time
from decimal import Decimal, ROUND_DOWN
from typing import Optional, Dict, Any, Tuple

# Try compatibility with different import styles
try:
    # python-binance standard import
    from binance.client import Client
except Exception:
    try:
        # some wrappers expose Client at top-level
        from binance import Client
    except Exception as e:
        Client = None

# Try to import Binance exceptions for granular handling
try:
    from binance.exceptions import BinanceAPIException, BinanceOrderException
except Exception:
    class BinanceAPIException(Exception):  # type: ignore
        pass
    class BinanceOrderException(Exception):  # type: ignore
        pass

logger = logging.getLogger(__name__)

class BasicBot:
    def __init__(self, api_key: str, api_secret: str, testnet: bool = True, base_url: Optional[str] = None):
        if Client is None:
            raise RuntimeError("python-binance Client not found. Install 'python-binance' package.")
        self.api_key = api_key
        self.api_secret = api_secret
        self.testnet = testnet
        self._symbol_cache: Dict[str, Dict[str, Any]] = {}

        # Create client
        self.client = Client(api_key, api_secret)

        # Try to import the module to adjust FUTURES_URL if supported
        try:
            import binance.client as _binance_client_module  # type: ignore
        except Exception:
            _binance_client_module = None  # type: ignore

        # Ensure Futures Testnet base URL is used when provided
        # We attempt multiple strategies for different python-binance versions
        if base_url:
            applied = False
            try:
                # 1) Some versions expose FUTURES_URL on the client instance
                if hasattr(self.client, 'FUTURES_URL'):
                    setattr(self.client, 'FUTURES_URL', base_url)
                    applied = True
            except Exception:
                pass
            if not applied and _binance_client_module is not None:
                try:
                    # 2) Some versions expose FUTURES_URL on the module/class
                    if hasattr(_binance_client_module, 'FUTURES_URL'):
                        setattr(_binance_client_module, 'FUTURES_URL', base_url)
                        applied = True
                except Exception:
                    pass
            if not applied:
                try:
                    # 3) Fallback: set a generic base URL attribute used internally in some versions
                    self.client._base_url = base_url  # type: ignore[attr-defined]
                    applied = True
                except Exception:
                    logger.debug("Could not set base_url on client; ensure your library version supports it.")
            logger.info("Futures base URL configured: %s (applied=%s)", base_url, applied)
        else:
            # Default to Binance Futures Testnet if testnet is True
            if self.testnet:
                default_url = 'https://testnet.binancefuture.com'
                try:
                    if hasattr(self.client, 'FUTURES_URL'):
                        setattr(self.client, 'FUTURES_URL', default_url)
                    elif _binance_client_module is not None and hasattr(_binance_client_module, 'FUTURES_URL'):
                        setattr(_binance_client_module, 'FUTURES_URL', default_url)
                    else:
                        self.client._base_url = default_url  # type: ignore[attr-defined]
                    logger.info("Futures base URL set to default testnet: %s", default_url)
                except Exception:
                    logger.debug("Could not set default testnet base URL; proceed with library default.")

        logger.info("BasicBot initialized (testnet=%s)", testnet)

    # ========== Validation Helpers ==========
    def _get_symbol_info(self, symbol: str) -> Dict[str, Any]:
        symbol = symbol.upper()
        if symbol in self._symbol_cache:
            return self._symbol_cache[symbol]
        try:
            if hasattr(self.client, 'futures_exchange_info'):
                info = self.client.futures_exchange_info()
            else:
                info = self.client.get_exchange_info()
            sym_info = next((s for s in info.get('symbols', []) if s.get('symbol') == symbol), None)
            if not sym_info:
                raise ValueError(f"Symbol not found in exchange info: {symbol}")
            self._symbol_cache[symbol] = sym_info
            return sym_info
        except Exception as e:
            logger.exception("Fetching exchange info failed: %s", e)
            raise

    @staticmethod
    def _adjust_to_step(value: Decimal, step: Decimal) -> Decimal:
        if step <= 0:
            return value
        # Quantize to the step by flooring (ROUND_DOWN)
        precision = max(0, -step.as_tuple().exponent)
        quant = value.quantize(step, rounding=ROUND_DOWN) if precision > 0 else (value // step) * step
        return quant

    def _validate_precision(self, symbol: str, quantity: Decimal, price: Optional[Decimal] = None) -> Tuple[Decimal, Optional[Decimal]]:
        info = self._get_symbol_info(symbol)
        filters = {f['filterType']: f for f in info.get('filters', [])}

        # Quantity step size
        step_size = Decimal(filters.get('LOT_SIZE', {}).get('stepSize', '0'))
        if step_size > 0:
            quantity_adj = self._adjust_to_step(quantity, step_size)
        else:
            # fallback to quantityPrecision if step not available
            q_prec = info.get('quantityPrecision', 0)
            quantity_adj = quantity.quantize(Decimal(str(10 ** -q_prec)), rounding=ROUND_DOWN) if q_prec else quantity

        if quantity_adj <= 0:
            raise ValueError("Quantity too small after precision adjustment.")

        price_adj: Optional[Decimal] = None
        if price is not None:
            tick_size = Decimal(filters.get('PRICE_FILTER', {}).get('tickSize', '0'))
            if tick_size > 0:
                price_adj = self._adjust_to_step(price, tick_size)
            else:
                p_prec = info.get('pricePrecision', 0)
                price_adj = price.quantize(Decimal(str(10 ** -p_prec)), rounding=ROUND_DOWN) if p_prec else price
            if price_adj <= 0:
                raise ValueError("Price must be positive after precision adjustment.")

        return quantity_adj, price_adj

    # ========== Retry Wrapper ==========
    def _call_with_retries(self, func, max_retries: int = 3, base_delay: float = 0.5, **kwargs):
        attempt = 0
        while True:
            try:
                return func(**kwargs)
            except (BinanceAPIException, BinanceOrderException) as e:
                status = getattr(e, 'status_code', None)
                msg = str(e)
                # Retry on rate limit or server errors
                if attempt < max_retries and (status in (418, 429) or (status and 500 <= int(status) < 600)):
                    delay = base_delay * (2 ** attempt)
                    logger.warning("Binance error (status=%s). Retrying in %.2fs... msg=%s", status, delay, msg)
                    time.sleep(delay)
                    attempt += 1
                    continue
                logger.exception("Binance error, not retrying: %s", e)
                raise
            except Exception as e:
                if attempt < max_retries:
                    delay = base_delay * (2 ** attempt)
                    logger.warning("Transient error. Retrying in %.2fs... msg=%s", delay, e)
                    time.sleep(delay)
                    attempt += 1
                    continue
                logger.exception("Unexpected error, not retrying: %s", e)
                raise

    # ========== Order Methods ==========
    def place_market_order(self, symbol: str, side: str, quantity: float, reduce_only: bool = False, **kwargs) -> Dict[str, Any]:
        """Place a market order on USDT-M futures.
        side: 'BUY' or 'SELL'
        """
        side = side.upper()
        if side not in ("BUY", "SELL"):
            raise ValueError("side must be 'BUY' or 'SELL'")
        symbol = symbol.upper()

        if quantity <= 0:
            raise ValueError("quantity must be positive")

        q_adj, _ = self._validate_precision(symbol, Decimal(str(quantity)))

        order_params = {
            'symbol': symbol,
            'side': side,
            'type': 'MARKET',
            'quantity': float(q_adj),
            'reduceOnly': reduce_only
        }
        logger.info("Placing market order: %s", order_params)
        try:
            if hasattr(self.client, 'futures_create_order'):
                resp = self._call_with_retries(self.client.futures_create_order, **order_params)
            else:
                resp = self._call_with_retries(self.client.create_order, **order_params)
            self._log_response('market_order', resp)
            return resp
        except Exception as e:
            logger.exception("Market order failed: %s", e)
            raise

    def place_limit_order(self, symbol: str, side: str, quantity: float, price: float, time_in_force: str = 'GTC', reduce_only: bool = False, **kwargs) -> Dict[str, Any]:
        side = side.upper()
        if side not in ("BUY", "SELL"):
            raise ValueError("side must be 'BUY' or 'SELL'")
        symbol = symbol.upper()

        if quantity <= 0 or price <= 0:
            raise ValueError("quantity and price must be positive")

        q_adj, p_adj = self._validate_precision(symbol, Decimal(str(quantity)), Decimal(str(price)))

        order_params = {
            'symbol': symbol,
            'side': side,
            'type': 'LIMIT',
            'quantity': float(q_adj),
            'price': str(p_adj),
            'timeInForce': time_in_force,
            'reduceOnly': reduce_only
        }
        logger.info("Placing limit order: %s", order_params)
        try:
            if hasattr(self.client, 'futures_create_order'):
                resp = self._call_with_retries(self.client.futures_create_order, **order_params)
            else:
                resp = self._call_with_retries(self.client.create_order, **order_params)
            self._log_response('limit_order', resp)
            return resp
        except Exception as e:
            logger.exception("Limit order failed: %s", e)
            raise

    def place_stop_limit_order(self, symbol: str, side: str, quantity: float, stop_price: float, price: float, reduce_only: bool = False, **kwargs) -> Dict[str, Any]:
        """Place a Stop-Limit order on Binance Futures (type=STOP with limit price)."""
        side = side.upper()
        if side not in ("BUY", "SELL"):
            raise ValueError("side must be 'BUY' or 'SELL'")
        symbol = symbol.upper()

        if quantity <= 0 or price <= 0 or stop_price <= 0:
            raise ValueError("quantity, price, and stop_price must be positive")

        q_adj, p_adj = self._validate_precision(symbol, Decimal(str(quantity)), Decimal(str(price)))
        # Stop price uses price precision too
        _, sp_adj = self._validate_precision(symbol, Decimal(str(quantity)), Decimal(str(stop_price)))

        order_params = {
            'symbol': symbol,
            'side': side,
            'type': 'STOP',
            'quantity': float(q_adj),
            'price': str(p_adj),
            'stopPrice': str(sp_adj),
            'timeInForce': 'GTC',
            'reduceOnly': reduce_only
        }
        logger.info("Placing stop-limit order: %s", order_params)
        try:
            if hasattr(self.client, 'futures_create_order'):
                resp = self._call_with_retries(self.client.futures_create_order, **order_params)
            else:
                resp = self._call_with_retries(self.client.create_order, **order_params)
            self._log_response('stop_limit_order', resp)
            return resp
        except Exception as e:
            logger.exception("Stop-limit order failed: %s", e)
            raise

    def place_stop_market_order(self, symbol: str, side: str, quantity: float, stop_price: float, reduce_only: bool = False, close_position: bool = False, **kwargs) -> Dict[str, Any]:
        """Place a STOP_MARKET order on Binance Futures (triggered Market order)."""
        side = side.upper()
        if side not in ("BUY", "SELL"):
            raise ValueError("side must be 'BUY' or 'SELL'")
        symbol = symbol.upper()

        if quantity <= 0 and not close_position:
            raise ValueError("quantity must be positive unless using close_position")
        if stop_price <= 0:
            raise ValueError("stop_price must be positive")

        q_adj, _ = self._validate_precision(symbol, Decimal(str(max(quantity, 0))))
        _, sp_adj = self._validate_precision(symbol, Decimal(str(max(quantity, 0))), Decimal(str(stop_price)))

        order_params = {
            'symbol': symbol,
            'side': side,
            'type': 'STOP_MARKET',
            'stopPrice': str(sp_adj),
            'reduceOnly': reduce_only
        }
        if not close_position:
            order_params['quantity'] = float(q_adj)
        else:
            order_params['closePosition'] = True

        logger.info("Placing stop-market order: %s", order_params)
        try:
            if hasattr(self.client, 'futures_create_order'):
                resp = self._call_with_retries(self.client.futures_create_order, **order_params)
            else:
                resp = self._call_with_retries(self.client.create_order, **order_params)
            self._log_response('stop_market_order', resp)
            return resp
        except Exception as e:
            logger.exception("Stop-market order failed: %s", e)
            raise

    def get_account(self):
        try:
            if hasattr(self.client, 'futures_account'):
                resp = self.client.futures_account()
            else:
                resp = self.client.get_account()
            self._log_response('account', resp)
            return resp
        except Exception as e:
            logger.exception("Fetching account failed: %s", e)
            raise

if __name__ == '__main__':
    # simple local smoke test (without real API keys this will fail)
    print("BasicBot module loaded")    
