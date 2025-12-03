import time
import threading
from collections import defaultdict
from ibapi.wrapper import EWrapper
from decimal import Decimal
from ibapi.client import EClient
from ibapi.contract import Contract

class PortfolioWrapper(EWrapper):
    def __init__(self):
        super().__init__()
        self.positions = {}
        self.positions_complete = threading.Event()
        self.account_positions = defaultdict(list)
    
    def position(self, account: str, contract: Contract, position: Decimal, avgCost: float):
        """Called for each position in the portfolio"""
        position_info = {
            'account': account,
            'symbol': contract.symbol,
            'secType': contract.secType,
            'exchange': contract.exchange,
            'currency': contract.currency,
            'position': position,
            'avgCost': avgCost,
            'contract': contract
        }
        
        # Add option-specific details if it's an option
        if contract.secType == 'OPT':
            position_info.update({
                'strike': contract.strike,
                'expiry': contract.lastTradeDateOrContractMonth,
                'right': contract.right
            })
        
        # Store by symbol for easy filtering
        if contract.symbol not in self.positions:
            self.positions[contract.symbol] = []
        self.positions[contract.symbol].append(position_info)
        
        # Also store by account
        self.account_positions[account].append(position_info)
        
        print(f"Position: {contract.symbol} {contract.secType} | "
              f"Qty: {position} | Avg Cost: ${avgCost:.2f}")
    
    def positionEnd(self):
        """Called when all positions have been delivered"""
        print("All positions received")
        self.positions_complete.set()

class TWSPortfolioTracker:
    def __init__(self, host='127.0.0.1', port=4002, client_id=2):
        self.wrapper = PortfolioWrapper()
        self.client = EClient(self.wrapper)
        self.host = host
        self.port = port
        self.client_id = client_id
        self.connected = False
    
    def connect_tws(self):
        """Connect to TWS"""
        try:
            self.client.connect(self.host, self.port, self.client_id)
            api_thread = threading.Thread(target=self.client.run, daemon=True)
            api_thread.start()
            time.sleep(2)
            self.connected = True
            print("Connected to TWS")
            return True
        except Exception as e:
            print(f"Failed to connect: {e}")
            return False
    
    def get_all_positions(self, timeout=10):
        """Get all portfolio positions"""
        if not self.connected:
            print("Not connected to TWS")
            return {}
        
        print("Requesting all positions...")
        self.wrapper.positions = {}
        self.wrapper.positions_complete.clear()
        
        # Request positions
        self.client.reqPositions()
        
        # Wait for completion
        if self.wrapper.positions_complete.wait(timeout):
            self.client.cancelPositions()  # Stop position updates
            return self.wrapper.positions
        else:
            print("Timeout waiting for positions")
            return {}
    
    def get_ticker_positions(self, ticker, timeout=10):
        """Get all positions for a specific ticker"""
        all_positions = self.get_all_positions(timeout)
        
        ticker_upper = ticker.upper()
        if ticker_upper in all_positions:
            return all_positions[ticker_upper]
        else:
            print(f"No positions found for {ticker}")
            return []
    
    def display_ticker_positions(self, ticker):
        """Display formatted positions for a ticker"""
        positions = self.get_ticker_positions(ticker)
        
        if not positions:
            print(f"\nNo positions found for {ticker}")
            return
        
        print(f"\n=== POSITIONS FOR {ticker.upper()} ===")
        
        total_stock_position = 0
        total_option_positions = 0
        
        for pos in positions:
            if pos['secType'] == 'STK':
                print(f"STOCK: {pos['position']:,.0f} shares @ ${pos['avgCost']:.2f}")
                total_stock_position += pos['position']
            
            elif pos['secType'] == 'OPT':
                strike = pos.get('strike', 'N/A')
                expiry = pos.get('expiry', 'N/A')
                right = pos.get('right', 'N/A')
                
                print(f"OPTION: {pos['position']:,.0f} contracts | "
                      f"{right} {strike} exp {expiry} @ ${pos['avgCost']:.2f}")
                total_option_positions += abs(pos['position'])
        
        print(f"\nSUMMARY:")
        print(f"Total Stock Position: {total_stock_position:,.0f} shares")
        print(f"Total Option Contracts: {total_option_positions:,.0f}")
    
    def get_position_summary(self, ticker):
        """Get summary statistics for a ticker"""
        positions = self.get_ticker_positions(ticker)
        
        if not positions:
            return None
        
        summary = {
            'ticker': ticker.upper(),
            'total_positions': len(positions),
            'stock_position': 0,
            'option_positions': [],
            'total_market_value': 0
        }
        
        for pos in positions:
            if pos['secType'] == 'STK':
                summary['stock_position'] = pos['position']
            elif pos['secType'] == 'OPT':
                summary['option_positions'].append({
                    'contracts': pos['position'],
                    'strike': pos.get('strike'),
                    'expiry': pos.get('expiry'),
                    'right': pos.get('right'),
                    'avg_cost': pos['avgCost']
                })
        
        return summary
    
    def monitor_ticker_positions(self, ticker, interval_seconds=30):
        """Continuously monitor positions for a ticker"""
        print(f"Monitoring {ticker} positions every {interval_seconds} seconds...")
        print("Press Ctrl+C to stop")
        
        try:
            while True:
                self.display_ticker_positions(ticker)
                print(f"\nNext update in {interval_seconds} seconds...")
                time.sleep(interval_seconds)
        except KeyboardInterrupt:
            print("\nStopping position monitoring")

# Example usage functions
def example_get_aapl_positions():
    """Example: Get all AAPL positions"""
    tracker = TWSPortfolioTracker()
    
    if tracker.connect_tws():
        # Get AAPL positions
        tracker.display_ticker_positions('AAPL')
        
        # Get summary
        summary = tracker.get_position_summary('AAPL')
        if summary:
            print(f"\nAAPL Summary: {summary}")
        
        tracker.client.disconnect()

def example_monitor_spy_positions():
    """Example: Monitor SPY positions continuously"""
    tracker = TWSPortfolioTracker()
    
    if tracker.connect_tws():
        try:
            tracker.monitor_ticker_positions('SPY', interval_seconds=60)
        finally:
            tracker.client.disconnect()

def example_get_multiple_tickers():
    """Example: Check multiple tickers"""
    tracker = TWSPortfolioTracker()
    
    if tracker.connect_tws():
        tickers = ['AAPL', 'GOOGL', 'TSLA', 'SPY']
        
        for ticker in tickers:
            tracker.display_ticker_positions(ticker)
            time.sleep(1)  # Brief pause between requests
        
        tracker.client.disconnect()

# Quick utility function
def quick_position_check(ticker):
    """Quick one-liner to check positions"""
    tracker = TWSPortfolioTracker()
    if tracker.connect_tws():
        tracker.display_ticker_positions(ticker)
        tracker.client.disconnect()

if __name__ == "__main__":
    # Example usage
    print("TWS Portfolio Position Tracker")
    print("1. Check AAPL positions")
    print("2. Monitor SPY positions")
    print("3. Check multiple tickers")
    
    choice = input("Choose option (1-3): ")
    
    if choice == '1':
        example_get_aapl_positions()
    elif choice == '2':
        example_monitor_spy_positions()
    elif choice == '3':
        example_get_multiple_tickers()
    else:
        # Default: quick check
        ticker = input("Enter ticker symbol: ").upper()
        quick_position_check(ticker)