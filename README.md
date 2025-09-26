# Simplified Binance Futures Testnet Trading Bot (USDT-M)

This project is a small, structured starter kit that demonstrates how to place **market**, **limit**, and **stop-limit**
orders on the Binance Futures **Testnet (USDT-M)** using Python.

**Files**
- `bot/basic_bot.py` — `BasicBot` class wrapping order placement and logging.
- `cli.py` — Simple CLI to place orders.
- `requirements.txt` — Python dependencies.
- `.env.example` — Example environment variables.
- `logs/` — Directory where logs are written.

## Setup

1. Register and activate a Binance Futures Testnet account:
   - Testnet base URL (used by this project): `https://testnet.binancefuture.com`
   - Create API keys on the testnet and make sure they have trading permissions.

2. Clone or unzip this project, then create a Python environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. Set environment variables (example using bash):
   ```bash
   export BINANCE_API_KEY="<your_testnet_api_key>"
   export BINANCE_API_SECRET="<your_testnet_api_secret>"
   export TESTNET_BASE_URL="https://testnet.binancefuture.com"
   ```
   Or copy `.env.example` to `.env` and load with your preferred method.

4. Run examples:
   - Market buy:
     ```bash
     python cli.py --type market --symbol BTCUSDT --side buy --quantity 0.001
     ```
   - Limit sell:
     ```bash
     python cli.py --type limit --symbol BTCUSDT --side sell --quantity 0.001 --price 60000
     ```
   - Stop-limit buy:
     ```bash
     python cli.py --type stop-limit --symbol BTCUSDT --side buy --quantity 0.001 --stop-price 50000 --price 49900
     ```

## Notes & Safety
- This project is configured for **Testnet only**. Do **not** run it with real funds unless you clearly understand the risks.
- The `BasicBot` class tries to be compatible with a few python-binance client versions. You may need to adapt `base_url` handling depending on the installed library.
- Logging is configured to write to `logs/bot.log`. Check it for API requests and responses.

## Extending
- Add TWAP, Grid, or OCO strategies as separate modules.
- Implement a small web UI or a TUI (text user interface) for improved UX.
- Add robust input validation and symbol precision handling (step size, tick size).

## Disclaimer
This is a learning/example project and provided **as-is**. The author is not responsible for losses from misuse.


Enforce all filters: minQty/maxQty/notional checks and clear pre-send adjustments.
Show adjusted quantity/price to user before sending.
Query order after placement and print final status (or stream fills).
Add TAKE_PROFIT / TAKE_PROFIT_MARKET.
Add leverage and margin/position mode controls.
WebSocket user-data stream for live execution updates.
More logging context (latency, correlation IDs).
README update for TUI and new order type.