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
        
        print(f"Position: {contract.symbol} {contract.secType} | "
              f"Qty: {position} | Avg Cost: ${avgCost:.2f}")
        
        # # Add option-specific details if it's an option
        # if contract.secType == 'OPT':
        #     position_info.update({
        #         'strike': contract.strike,
        #         'expiry': contract.lastTradeDateOrContractMonth,
        #         'right': contract.right
        #     })
        
        # Store by symbol for easy filtering
        if contract.symbol not in self.positions:
            self.positions[contract.symbol] = []
        self.positions[contract.symbol].append(position_info)
        
        # Also store by account
        self.account_positions[account].append(position_info)
        
       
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

def example_monitor_spy_positions():
    """Example: Monitor SPY positions continuously"""
    tracker = TWSPortfolioTracker()
    
    if tracker.connect_tws():
        try:
            positions = tracker.get_all_positions()
            print("\n=== POSITIONS FOR SPY ===")

            total_stock_position = 0
            long_option_contracts = 0
            short_option_contracts = 0
            
            for pos in positions['SPY']:
                if pos['secType'] == 'STK':
                    shares = pos['position']
                    position_type = "LONG" if shares > 0 else "SHORT"
                    print(f"STOCK {position_type}: {abs(shares):,.0f} shares @ ${pos['avgCost']:.2f}")
                    total_stock_position += shares
                
                elif pos['secType'] == 'OPT':
                    contracts = pos['position']
                    strike = pos.get('strike', 'N/A')
                    expiry = pos.get('expiry', 'N/A')
                    right = pos.get('right', 'N/A')
                    
                    # Determine if long or short position
                    position_type = "LONG" if contracts > 0 else "SHORT"
                    contract_count = abs(contracts)
                    
                    print(f"OPTION {position_type}: {contract_count:,.0f} contracts | "
                          f"{right} ${strike} exp {expiry} @ ${pos['avgCost']:.2f}")
                    
                    if contracts > 0:
                        long_option_contracts += contracts
                    else:
                        short_option_contracts += abs(contracts)
      
        finally:
            tracker.client.disconnect()

if __name__ == "__main__":
    example_monitor_spy_positions()
