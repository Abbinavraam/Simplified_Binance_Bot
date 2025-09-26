"""Interactive TUI for placing Binance Futures Testnet orders.
Usage:
  python tui.py

Requires environment variables (or .env):
  BINANCE_API_KEY, BINANCE_API_SECRET, optional TESTNET_BASE_URL
"""
import os
import logging
from decimal import Decimal
from typing import Optional

from dotenv import load_dotenv
from prompt_toolkit import prompt
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.validation import Validator, ValidationError

from bot.basic_bot import BasicBot

# Configure logging
LOGFILE = os.getenv('BOT_LOGFILE', 'logs/bot.log')
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s %(levelname)s %(name)s %(message)s',
                    handlers=[
                        logging.FileHandler(LOGFILE),
                        logging.StreamHandler()
                    ])
logger = logging.getLogger('tui')

symbol_completer = WordCompleter([
    # Common testnet symbols; users can type others
    'BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'ADAUSDT', 'SOLUSDT'
], ignore_case=True)

type_completer = WordCompleter(['market', 'limit', 'stop-limit', 'stop-market'], ignore_case=True)
side_completer = WordCompleter(['buy', 'sell'], ignore_case=True)

class PositiveDecimalValidator(Validator):
    def validate(self, document):
        text = document.text.strip()
        if not text:
            raise ValidationError(message='This field is required')
        try:
            val = Decimal(text)
        except Exception:
            raise ValidationError(message='Enter a valid number')
        if val <= 0:
            raise ValidationError(message='Value must be positive')

class OptionalPositiveDecimalValidator(Validator):
    def validate(self, document):
        text = document.text.strip()
        if text == '':
            return
        try:
            val = Decimal(text)
        except Exception:
            raise ValidationError(message='Enter a valid number')
        if val <= 0:
            raise ValidationError(message='Value must be positive')

def ask(prompt_text: str, completer=None, validator: Optional[Validator] = None) -> str:
    return prompt(prompt_text, completer=completer, validator=validator, validate_while_typing=False)

def main():
    try:
        load_dotenv()
    except Exception:
        pass

    api_key = os.getenv('BINANCE_API_KEY')
    api_secret = os.getenv('BINANCE_API_SECRET')
    base_url = os.getenv('TESTNET_BASE_URL', 'https://testnet.binancefuture.com')

    if not api_key or not api_secret:
        print('Missing BINANCE_API_KEY/BINANCE_API_SECRET. Set env vars or .env.')
        return

    bot = BasicBot(api_key, api_secret, testnet=True, base_url=base_url)

    print('=== Binance Futures Testnet TUI ===')
    while True:
        try:
            order_type = ask('Order type (market/limit/stop-limit/stop-market): ', completer=type_completer).strip().lower()
            if order_type not in ('market', 'limit', 'stop-limit', 'stop-market'):
                print('Invalid order type.')
                continue

            symbol = ask('Symbol (e.g., BTCUSDT): ', completer=symbol_completer).strip().upper()
            side = ask('Side (buy/sell): ', completer=side_completer).strip().lower()
            if side not in ('buy', 'sell'):
                print('Invalid side.')
                continue

            close_position = False
            quantity: Decimal
            if order_type == 'stop-market':
                cp_input = ask('Close entire position? (y/N): ').strip().lower()
                close_position = cp_input == 'y'
                if close_position:
                    quantity = Decimal('0')
                else:
                    quantity_str = ask('Quantity: ', validator=PositiveDecimalValidator())
                    quantity = Decimal(quantity_str)
            else:
                quantity_str = ask('Quantity: ', validator=PositiveDecimalValidator())
                quantity = Decimal(quantity_str)

            price: Optional[Decimal] = None
            stop_price: Optional[Decimal] = None

            if order_type in ('limit', 'stop-limit'):
                price = Decimal(ask('Price: ', validator=PositiveDecimalValidator()))

            if order_type in ('stop-limit', 'stop-market'):
                stop_price = Decimal(ask('Stop price: ', validator=PositiveDecimalValidator()))

            reduce_only_input = ask('Reduce only? (y/N): ').strip().lower()
            reduce_only = reduce_only_input == 'y'

            print('Placing order...')
            if order_type == 'market':
                resp = bot.place_market_order(symbol=symbol, side=side, quantity=float(quantity), reduce_only=reduce_only)
            elif order_type == 'limit':
                resp = bot.place_limit_order(symbol=symbol, side=side, quantity=float(quantity), price=float(price), reduce_only=reduce_only)
            elif order_type == 'stop-limit':
                resp = bot.place_stop_limit_order(symbol=symbol, side=side, quantity=float(quantity), stop_price=float(stop_price), price=float(price), reduce_only=reduce_only)
            elif order_type == 'stop-market':
                resp = bot.place_stop_market_order(symbol=symbol, side=side, quantity=float(quantity), stop_price=float(stop_price), reduce_only=reduce_only, close_position=close_position)
            else:
                print('Unsupported type.')
                continue

            if isinstance(resp, dict):
                keys = ['orderId', 'clientOrderId', 'symbol', 'side', 'type', 'status', 'price', 'avgPrice', 'origQty', 'executedQty']
                summary = {k: resp.get(k) for k in keys if k in resp}
                print('Order response:', summary)
            else:
                print('Order placed. See logs.')

        except KeyboardInterrupt:
            print('\nExiting...')
            break
        except Exception as e:
            logger.exception('Error: %s', e)
            print('Error:', e)

        again = ask('Place another order? (Y/n): ').strip().lower()
        if again == 'n':
            break

if __name__ == '__main__':
    main()