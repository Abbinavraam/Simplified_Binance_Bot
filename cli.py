"""Command-line interface to interact with BasicBot.
Example usage:
  python cli.py --type market --symbol BTCUSDT --side buy --quantity 0.001
  python cli.py --type limit --symbol BTCUSDT --side sell --quantity 0.001 --price 60000
  python cli.py --type stop-limit --symbol BTCUSDT --side buy --quantity 0.001 --stop-price 50000 --price 49900
"""
import os
import argparse
import logging
from decimal import Decimal
from dotenv import load_dotenv
from bot.basic_bot import BasicBot, logger as bot_logger

# Configure logging
LOGFILE = os.getenv('BOT_LOGFILE', 'logs/bot.log')
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s %(levelname)s %(name)s %(message)s',
                    handlers=[
                        logging.FileHandler(LOGFILE),
                        logging.StreamHandler()
                    ])
logger = logging.getLogger('cli')

def parse_args():
    p = argparse.ArgumentParser(description='Simplified Binance Futures Testnet Trading CLI')
    p.add_argument('--type', required=True, choices=['market', 'limit', 'stop-limit', 'stop-market'], help='Order type')
    p.add_argument('--symbol', required=True, help='Trading symbol, e.g., BTCUSDT')
    p.add_argument('--side', required=True, choices=['buy', 'sell'], help='Order side')
    p.add_argument('--quantity', required=True, type=Decimal, help='Order quantity (contract or base asset amount)')
    p.add_argument('--price', type=Decimal, help='Limit price (required for limit)')
    p.add_argument('--stop-price', type=Decimal, dest='stop_price', help='Stop price (required for stop-limit/stop-market)')
    p.add_argument('--reduce-only', action='store_true', help='Set reduceOnly flag (for closing positions)')
    return p.parse_args()

def main():
    # Load .env if present to pick up API creds
    try:
        load_dotenv()
    except Exception:
        pass

    args = parse_args()

    api_key = os.getenv('BINANCE_API_KEY')
    api_secret = os.getenv('BINANCE_API_SECRET')
    base_url = os.getenv('TESTNET_BASE_URL', 'https://testnet.binancefuture.com')

    if not api_key or not api_secret:
        logger.error('BINANCE_API_KEY and BINANCE_API_SECRET environment variables are required. See README.md')
        return

    bot = BasicBot(api_key, api_secret, testnet=True, base_url=base_url)

    try:
        if args.type == 'market':
            resp = bot.place_market_order(symbol=args.symbol, side=args.side, quantity=float(args.quantity), reduce_only=args.reduce_only)
        elif args.type == 'limit':
            if args.price is None:
                logger.error('Limit orders require --price')
                return
            resp = bot.place_limit_order(symbol=args.symbol, side=args.side, quantity=float(args.quantity), price=float(args.price), reduce_only=args.reduce_only)
        elif args.type == 'stop-limit':
            if args.price is None or args.stop_price is None:
                logger.error('Stop-limit orders require --price and --stop-price')
                return
            resp = bot.place_stop_limit_order(symbol=args.symbol, side=args.side, quantity=float(args.quantity), stop_price=float(args.stop_price), price=float(args.price), reduce_only=args.reduce_only)
        elif args.type == 'stop-market':
            if args.stop_price is None:
                logger.error('Stop-market orders require --stop-price')
                return
            resp = bot.place_stop_market_order(symbol=args.symbol, side=args.side, quantity=float(args.quantity), stop_price=float(args.stop_price), reduce_only=args.reduce_only)
        else:
            logger.error('Unknown order type')
            return

        # Print concise order details
        if isinstance(resp, dict):
            keys = ['orderId', 'clientOrderId', 'symbol', 'side', 'type', 'status', 'price', 'avgPrice', 'origQty', 'executedQty']
            summary = {k: resp.get(k) for k in keys if k in resp}
            print('Order executed:', summary)
        else:
            print('Order executed. See log for details.')
        logger.info('Order response: %s', resp)
    except Exception as e:
        logger.exception('Order placement failed: %s', e)
        print('Order failed:', e)

if __name__ == '__main__':
    main()
