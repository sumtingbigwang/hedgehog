# python3 portfolio.py --port 7497 --tau 60
# conda activate hedging
#  source /Users/wangcomputer/Developer/Projects/BSCFHedging/.venv/bin/activate

# --------------------------------------------------------------------------- #
# Environment Utilities
#
# NOTE: toggle debug mode on by setting DEBUG=1 in .env
# --------------------------------------------------------------------------- #
import os
import sys
from tkinter import W
from dotenv import load_dotenv
import math

load_dotenv()

# --------------------------------------------------------------------------- #
# Debugging Utilities
#
# NOTE: EClient sends API requests, EWrapper receives API responses.
# --------------------------------------------------------------------------- #
import argparse
from debug import *  # see debug.py
import json
import logging
import threading  # TODO: implement concurrency if necessary

from ibapi.client import *
from ibapi import connection, utils
from ibapi.contract import Contract
from ibapi.order import Order
from ibapi.order_state import OrderState
from ibapi.execution import Execution
from ibapi.ticktype import TickType
from ibapi.wrapper import EWrapper, TickerId, OrderId
from decimal import Decimal

from typing import Dict, List, Tuple

# --------------------------------------------------------------------------- #
# Timing Utilities
# --------------------------------------------------------------------------- #
import time
import datetime
import pytz

# DEBUGGING FLAGS
connectionDebug = False
printPosition = False
START_HR = 9  # 9 AM
STOP_HR = 16  # 4 PM
EST_TIMEZONE = pytz.timezone("US/Eastern")

def market_open() -> bool:
    return START_HR <= datetime.datetime.now().hour < STOP_HR

# --------------------------------------------------------------------------- #
# CONSTANTS
#
# NOTE: set the tolerance for delta
# --------------------------------------------------------------------------- #
TICKERS: List[str] = ["EA", "AMZN", "SPY", "VOO"]

DELTA_TOL = 10

def PRINT_HLINE():
  print("-" * 50)

# --------------------------------------------------------------------------- #
# Main App Logic
#
# Subclasses EClient and EWrapper to both send and receive API requests.
#
# NOTE: Overridden methods are in camelCase, while snake_case is
# used for custom methods that process the incoming information.
# --------------------------------------------------------------------------- #
class Portfolio(EClient, EWrapper):
    def __init__(self):
        EClient.__init__(self, self)

        if not market_open():
            print("using delayed data")
            self.reqMarketDataType(4)  # Use delayed data when market is closed
        else:
            print("using to real-time data")
            self.reqMarketDataType(4)  # Use real-time data when market is open
            
        self.positions = {}
        self.positions_complete = threading.Event()
        self.position_count = 0

        self.options = {}
        self.options_complete = threading.Event()
        
        # Initialize connection status
        self.connected = False
        self.nextValidOrderID = None

    def error(self, *args) -> None:
        """
        Overrides default method to silence IBKR TWS API
        errors that are just status messages.
        """
        # Handle variable number of arguments based on server version
        if len(args) >= 4:
            reqId, errorTime, errorCode, errorString = args[0], args[1], args[2], args[3]
            advancedOrderRejectJson = args[4] if len(args) > 4 else ""
            
            if errorString.find("is OK") == -1:
                # Always print errors, not just in debug mode
                print(f"IBKR ERROR - reqId: {reqId}, errorCode: {errorCode}, errorString: {errorString}")
                if advancedOrderRejectJson:
                    print(f"Order Reject Details: {json.dumps(advancedOrderRejectJson)}")
                dbg_print(
                    f"reqId: {reqId}, \
                      errorTime: {errorTime}, \
                      errorCode: {errorCode}, \
                      errorString: {errorString}, \
                      orderReject: {json.dumps(advancedOrderRejectJson)}"
                )
        else:
            # Fallback for unexpected argument count
            dbg_print(f"Error with unexpected arguments: {args}")

    # ------------------------------- #
    # Daily Start and Stop Cycle
    # ------------------------------- #
    def start(self, host: str, port: int, clientId: int) -> None:
        dbg_requires(port in (7496, 7497, 4001, 4002), f"Invalid IBKR port: {port}") 
        dbg_requires(host == "127.0.0.1" or host == "localhost", f"Must run locally")
        
        # Initialize orderId to None
        self.orderId = None
        
        try:
            if connectionDebug: print(f"DEBUG: Connecting to TWS at {host}:{port} with clientId {clientId}")
            self.connect(host=host, port=port, clientId=clientId)
            api_thread = threading.Thread(target=self.run, daemon=True)
            api_thread.start()
            
            # Wait for connection and API initialization with polling
            if connectionDebug: print("DEBUG: Waiting for API initialization...")
            max_wait_time = 30  # Maximum wait time in seconds
            wait_interval = 0.5  # Check every 0.5 seconds
            waited_time = 0
            
            while waited_time < max_wait_time:
                time.sleep(wait_interval)
                waited_time += wait_interval
                
                # Check if connection was lost during initialization
                if not self.isConnected():
                    print(f"ERROR: Connection lost during initialization after {waited_time:.1f}s")
                    self.connected = False
                    return
                
                if hasattr(self, 'orderId') and self.orderId is not None:
                    self.connected = True
                    if connectionDebug: print(f"DEBUG: Connected to TWS successfully (orderId: {self.orderId})")
                    return
                
                if connectionDebug: print(f"DEBUG: Still waiting for API initialization... ({waited_time:.1f}s)")
            
            # If we get here, the API didn't initialize
            print("ERROR: API initialization timeout - TWS may not be running or clientId conflict")
            print("ERROR: Please check:")
            print("  1. TWS/IB Gateway is running")
            print("  2. API connections are enabled in TWS")
            print("  3. No other application is using the same clientId")
            self.connected = False
            return

        except Exception as e:
            print(f"Failed to connect: {e}")
            self.connected = False
            sys.exit(1)

    def stop(self) -> None:
        self.disconnect()
        self.connected = False
        dbg_print("Disconnected from TWS")

    # ------------------------------- #
    # Maintain IDs for API Requests
    # ------------------------------- #
    def nextValidId(self, orderId) -> None:
        """
        NOTE: overrides EWrapper method
        Called by TWS to provide the next valid order ID
        """
        if connectionDebug: print(f"DEBUG: Received nextValidId callback with orderId: {orderId}")
        self.orderId = orderId

    def connectAck(self) -> None:
        """Called when connection to TWS is acknowledged"""
        if connectionDebug: print("DEBUG: Connection acknowledged by TWS")

    def connectionClosed(self) -> None:
        """Called when connection to TWS is closed"""
        if connectionDebug: print("DEBUG: Connection to TWS closed")
        self.connected = False
        # Reset orderId when connection is closed
        self.orderId = None

    def nextId(self) -> TickerId:
        self.orderId += 1  # increment request ID
        """
        NOTE: when we make trade orders, 
        assign some arbitrary ID number 
        to them for future reference.
        """
        return self.orderId

    # ------------------------------- #
    # Terminate API Response Request
    # ------------------------------- #
    def positionEnd(self):
        """Called when all positions have been delivered"""
        print(f"All positions received (total: {self.position_count})")
        PRINT_HLINE()
        self.positions_complete.set()

    def tickSnapshotEnd(self, reqId: TickType) -> None:
        print("Market data snapshot received")
        PRINT_HLINE()
        self.options_complete.set()

    # ------------------------------- #
    # Incoming API Responses
    # ------------------------------- #   
    def position(
        self, account: str, contract: Contract, position: Decimal, avgCost: float
    ):
        
        # NOTE: Called after API response to `reqPositions`
        position_info = {
            "account": account,
            "symbol": contract.symbol,
            "secType": contract.secType,
            "exchange": contract.exchange,
            "currency": contract.currency,
            "position": float(position), # cast to float
            "avgCost": avgCost,
            "contract": contract,
        }
        if printPosition:
            print(
                f"Position: {contract.symbol} {contract.secType} | "
                f"Qty: {position} | Avg Cost: ${avgCost:.2f}"
            )

        # Add option-specific details if it's an option
        if contract.secType == "OPT":
            contract.exchange = "SMART"
            position_info.update(
                {
                    "strike": contract.strike,
                    "expiry": contract.lastTradeDateOrContractMonth,
                    "right": contract.right,
                }
            )
            # Don't call get_option_data here as it blocks - we'll get Greeks separately if needed
            position_info["delta"] = 0.0  # Default delta, will be updated later if needed

        # Store by symbol for easy filtering
        if contract.symbol not in self.positions:
            self.positions[contract.symbol] = []
        self.positions[contract.symbol].append(position_info)
        
        # Increment position counter
        self.position_count += 1
        
        # Debug: Print what we're storing
        if connectionDebug: print(f"DEBUG: Stored position #{self.position_count} for {contract.symbol}: {position_info}")

    def tickOptionComputation(
        self,
        reqId: TickerId,
        tickType: TickType,
        tickAttrib: int,
        impliedVol: float,
        delta: float,
        optPrice: float,
        pvDividend: float,
        gamma: float,
        vega: float,
        theta: float,
        undPrice: float,
    ) -> None:
        # NOTE: Called after API response to reqMktData
        print(f"📊 Received option data for reqId {reqId}: Delta={delta:.3f}, Gamma={gamma:.3f}, Vega={vega:.3f}, Theta={theta:.3f}")
        
        dbg_print(
            f"TickOptionComputation. \
              TickerId: {reqId} \
              TickType: {tickType} \
              TickAttrib: {utils.intMaxString(tickAttrib)} \
              ImpliedVolatility: {utils.floatMaxString(impliedVol)} \
              Delta: {utils.floatMaxString(delta)} \
              OptionPrice: {utils.floatMaxString(optPrice)} \
              pvDividend: {utils.floatMaxString(pvDividend)} \
              Gamma: {utils.floatMaxString(gamma)} \
              Vega: {utils.floatMaxString(vega)} \
              Theta: {utils.floatMaxString(theta)} \
              UnderlyingPrice: {utils.floatMaxString(undPrice)}"
        )

        # Store the Greeks by request ID
        if reqId not in self.options:
            self.options[reqId] = {}

        self.options[reqId].update(
            {
                "delta": delta,
                "gamma": gamma,
                "vega": vega,
                "theta": theta,
                "implied_vol": impliedVol,
            }
        )

        return

    def tickPrice(self, reqId: TickerId, tickType: TickType, price: float, attrib: int) -> None:
        """Called when price data is received"""
        if connectionDebug:
            print(f"💰 Price tick for reqId {reqId}: Type={tickType}, Price={price}")

    def tickGeneric(self, reqId: TickerId, tickType: TickType, value: float) -> None:
        """Called when generic tick data is received"""
        if connectionDebug:
            print(f"📈 Generic tick for reqId {reqId}: Type={tickType}, Value={value}")

    # ------------------------------- #
    # Client Getter Methods
    # ------------------------------- #
    def get_all_positions(self, timeout: int = 10) -> Dict[str, List]:
        dbg_requires(self.connected, "Must be connected to TWS API to get positions")
        dbg_requires(timeout >= 0, "Timeout (seconds) must be nonnegative")

        # Check if we have a valid orderId (indicates API is ready)
        if not hasattr(self, 'orderId') or self.orderId is None:
            print("ERROR: API not properly initialized - no orderId available")
            return {}

        self.positions = {}
        self.positions_complete.clear()
        self.position_count = 0  # Track number of positions received

        PRINT_HLINE()
        if connectionDebug: print(f"DEBUG: Requesting all positions... (orderId: {self.orderId})")
        
        try:
            self.reqPositions()
        except Exception as e:
            print(f"ERROR: Failed to request positions: {e}")
            return {}

        # Wait for completion with periodic checks
        start_time = time.time()
        while time.time() - start_time < timeout:
            if self.positions_complete.wait(1):  # Check every second
                self.cancelPositions()  # stop position request
                if connectionDebug: print(f"DEBUG: Retrieved {len(self.positions)} symbols with positions")
                for symbol, positions in self.positions.items():
                    if connectionDebug: print(f"DEBUG: {symbol}: {len(positions)} positions")
                return self.positions
            
            # If we've received positions but no positionEnd signal, wait a bit more
            if self.position_count > 0 and time.time() - start_time > 3:
                if connectionDebug: print(f"DEBUG: Received {self.position_count} positions but no positionEnd signal, proceeding...")
                self.cancelPositions()
                if connectionDebug: print(f"DEBUG: Retrieved {len(self.positions)} symbols with positions")
                for symbol, positions in self.positions.items():
                    if connectionDebug: print(f"DEBUG: {symbol}: {len(positions)} positions")
                return self.positions
        
        # Timeout case
        print(f"ERROR: Timeout waiting for positions after {timeout} seconds")
        if connectionDebug: print(f"DEBUG: Received {self.position_count} positions before timeout")
        PRINT_HLINE()
        return {}

    def get_option_data(self, contract: Contract, timeout: int = 10):
        dbg_requires(self.connected, "Must be connected to TWS API to get option data")
        dbg_requires(timeout >= 0, "Timeout (seconds) must be nonnegative")

        reqId = self.nextId()  # generate ID for this request
        self.options_complete.clear()

        PRINT_HLINE()
        dbg_print(f"Requesting market data for option with id {contract.conId}...")
        self.reqMktData(
            reqId=reqId,
            contract=contract,  # option to get Greeks for
            genericTickList="",  # ref: TWS API documentation, tickTypes
            snapshot=False,  # if true, genericTickList must be "" (empty, no tick vals)
            regulatorySnapshot=False,
            mktDataOptions=[],  # ignore: IBKR TWS API internal use)
        )

        # Wait for completion
        if self.options_complete.wait(timeout):
            self.cancelMktData(reqId)  # stop market data request
            return self.options[reqId]
        else:
            dbg_print("Timeout waiting for market data")
            PRINT_HLINE()
            return {}

    def get_option_data_batch(self, contracts: List[Contract], timeout: int = 15):
        """
        Request market data for multiple option contracts to get Greeks
        Returns a dictionary mapping contract IDs to their Greeks data
        """
        dbg_requires(self.connected, "Must be connected to TWS API to get option data")
        dbg_requires(timeout >= 0, "Timeout (seconds) must be nonnegative")

        if not contracts:
            return {}

        # Clear previous options data
        self.options = {}
        
        # Store contract IDs and their request IDs
        contract_ids = {}
        request_ids = []
        
        print(f"Requesting market data for {len(contracts)} option contracts...")
        
        # Request market data for each contract
        for contract in contracts:
            req_id = self.nextId()
            contract_ids[req_id] = id(contract)
            request_ids.append(req_id)
            # Request all market data including option computations
            self.reqMktData(req_id, contract, "", False, False, [])

        # Wait for all data to arrive
        start_time = time.time()
        received_count = 0
        
        print(f"Waiting for market data (timeout: {timeout}s)...")
        
        while time.time() - start_time < timeout:
            # Check how many requests have received data
            received_count = len([req_id for req_id in request_ids if req_id in self.options])
            
            if received_count >= len(contracts):
                print(f"Received market data for all {len(contracts)} contracts")
                break
                
            if received_count > 0 and time.time() - start_time > 5:
                print(f"Received {received_count}/{len(contracts)} market data responses, waiting for more...")
            
            time.sleep(0.1)  # Small delay to avoid busy waiting

        # Cancel all market data requests
        for req_id in request_ids:
            self.cancelMktData(req_id)

        # Return data mapped by contract ID
        result = {}
        for req_id, contract_id in contract_ids.items():
            if req_id in self.options:
                result[contract_id] = self.options[req_id]
        
        if len(result) == 0:
            print("⚠️  No market data received - this may be due to market being closed")
            print("   Option Greeks are typically not available when markets are closed")
        else:
            print(f"✅ Returning market data for {len(result)} contracts")
        return result
    
def hedge(portfolio, ticker: str, amount: int, action: str = "SELL") -> bool:
    try:

        # Check if connected
        if not portfolio.connected:
            print("ERROR: Not connected to TWS")
            return False
            
        if not hasattr(portfolio, 'orderId') or portfolio.orderId is None:
            print("ERROR: API not properly initialized")
            return False
        
        # Create contract
        mycontract = Contract()
        mycontract.symbol = ticker
        mycontract.secType = "STK"    
        mycontract.exchange = "SMART"
        mycontract.currency = "USD"
        
        # Create order
        myorder = Order()
        myorder.action = action
        myorder.tif = "GTC"  # Good Till Cancelled
        myorder.orderType = "MKT"  # Market order
        myorder.totalQuantity = amount
        ordernum = portfolio.orderId
        
        # Place the order using EClient.placeOrder (not self.placeOrder)
        print(f"Placing {action} order for {amount} shares of {ticker} (Order ID: {ordernum})")
        portfolio.place_order_sync(mycontract, myorder)
        
        # Request order updates to get status callbacks
        portfolio.reqOpenOrders()
        portfolio.msg_queue
        # portfolio.reqAutoOpenOrders(True)
        # portfolio.openOrder(ordernum, mycontract, myorder)
        # portfolio.orderBound(0, client_id, myorder.orderId)
    
        return True
    
        
    except Exception as e:
        print(f"ERROR: Failed to place order for {ticker}: {e}")
        return False

def job(portfolio: Portfolio):
    start = time.time()
    
    # Check connection status
    if not portfolio.connected:
        print("ERROR: Portfolio not connected to TWS")
        return time.time() - start
    
    if not hasattr(portfolio, 'orderId') or portfolio.orderId is None:
        print("ERROR: Portfolio API not properly initialized")
        return time.time() - start
    
    if connectionDebug: print(f"DEBUG: Starting job with orderId: {portfolio.orderId}")
    
    # Get all positions currently held in portfolio
    positions = portfolio.get_all_positions()
    
    if connectionDebug: print(f"DEBUG: Available symbols in positions: {list(positions.keys())}")
    if connectionDebug: print(f"DEBUG: Looking for tickers: {TICKERS}")
    if connectionDebug: print("positions: ", positions)
    
    # First, collect all option contracts that need market data
    option_contracts = []
    for ticker in TICKERS:
        try:
            p = positions[ticker]
            for contract in p:
                if contract['secType'] == "OPT" and contract['position'] != 0:  # Only non-zero positions
                    option_contracts.append(contract['contract'])
        except KeyError:
            continue
    
    for ticker in TICKERS:
        try:
            p = positions[ticker]
            if connectionDebug: print(f"DEBUG: Found {len(p)} positions for {ticker}")
            
        except KeyError:
            print(f"No positions for ticker: {ticker}")
            continue
        
        print(f"\n=== POSITIONS FOR {ticker.upper()} ===")

        delta = 0.0
        for contract in p:
            if connectionDebug: print(f"DEBUG: Processing contract: {contract['secType']} - {contract}")
            
            # Print position summary
            if contract['secType'] == "OPT":
                print(f"  {contract['right']} ${contract['strike']} exp {contract['expiry']} | Qty: {contract['position']:.0f} | Delta: {contract['delta']:.3f}")
            elif contract['secType'] == "STK":
                print(f"  STOCK | Qty: {contract['position']:.0f}")
            
            match contract['secType']:
                case "OPT":
                    delta += contract["delta"] * contract['position'] 
                    if connectionDebug: print(f"DEBUG: Added option delta: {contract['delta']} * {contract['position']} = {contract['delta'] * contract['position']}")
                case "STK":
                    delta += 1 * float(contract['position']) # delta = dS/dS = 1 per share
                    if connectionDebug: print(f"DEBUG: Added stock delta: 1 * {contract['position']} = {float(contract['position'])}")
                case _:
                    dbg_print(f"Unexpected secType: {contract['secType']}")

        print(f"Total Delta for {ticker}: {delta:.3f}")
        if ((abs(delta) > DELTA_TOL) and ticker != "SPY" and ticker != "VOO"):
            print(f"⚠️  |{delta:.2f}| > DELTA_TOL = {DELTA_TOL}: HEDGING REQUIRED")
            
            # Calculate hedging amount (number of shares to trade)
            hedge_amount = int(abs(delta))
            
            # Determine action based on delta sign
            # If delta is positive, we need to sell shares to hedge
            # If delta is negative, we need to buy shares to hedge
            action = "SELL" if delta > 0 else "BUY"
            
            print(f"Hedging: {action} {hedge_amount} shares of {ticker}")
            hedge(portfolio, "LMT", 1, "BUY")

    return time.time() - start

if __name__ == "__main__":
    
    # run with --port 
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", help="port used to connect to TWS API")
    parser.add_argument("-t", "--tau", help="interval (seconds) between checking portfolio delta checks")

    args = parser.parse_args()

    TAU = int(args.tau) # number of seconds between portfolio refreshes 
    PRINT_HLINE()
    print("Hedgehog Capital Investments (HCI)")
    print(f"DEBUG MODE: {'on' if in_dbg_mode() else 'off'}\n")
    PRINT_HLINE()

    portfolio = Portfolio()
    
    # Connecting
    # Try different client IDs to avoid conflicts
    client_ids = [0, 1, 2, 3, 4, 5]
    connected = False
    
    for client_id in client_ids:
        print(f"Trying to connect with client ID {client_id}...")
        try:
            portfolio.start("127.0.0.1", int(args.port), client_id)
            if portfolio.connected:
                connected = True
                print(f"Successfully connected with client ID {client_id}")
                break
            else:
                print(f"Failed to connect with client ID {client_id}")
        except Exception as e:
            print(f"Error connecting with client ID {client_id}: {e}")
            continue
    
    if not connected:
        print("ERROR: Could not connect to TWS with any client ID")
        print("Please check:")
        print("1. TWS/IB Gateway is running")
        print("2. API connections are enabled in TWS")
        print("3. No other applications are connected")
        sys.exit(1)
    
    # Hedging
    while True:
        elapsed = job(portfolio)
        if not market_open():
            print ("Market Closed! Statistics are delayed.")
        print(f"Job took {elapsed} seconds")
        time.sleep(max(0, TAU - elapsed))
    
    
    # portfolio.stop()
    # sys.exit(0)

    # try:
    #     positions = portfolio.get_all_positions()
    #     print("\n=== POSITIONS FOR SPY ===")

    #     total_stock_position = 0
    #     long_option_contracts = 0
    #     short_option_contracts = 0

    #     for pos in positions["SPY"]:
    #         if pos["secType"] == "STK":
    #             shares = pos["position"]
    #             position_type = "LONG" if shares > 0 else "SHORT"
    #             print(
    #                 f"STOCK {position_type}: {abs(shares):,.0f} shares @ ${pos['avgCost']:.2f}"
    #             )
    #             total_stock_position += shares

    #         elif pos["secType"] == "OPT":
    #             contracts = pos["position"]
    #             strike = pos.get("strike", "N/A")
    #             expiry = pos.get("expiry", "N/A")
    #             right = pos.get("right", "N/A")

    #             # Determine if long or short position
    #             position_type = "LONG" if contracts > 0 else "SHORT"
    #             contract_count = abs(contracts)

    #             print(
    #                 f"OPTION {position_type}: {contract_count:,.0f} contracts | "
    #                 f"{right} ${strike} exp {expiry} @ ${pos['avgCost']:.2f}"
    #             )

    #             if contracts > 0:
    #                 long_option_contracts += contracts
    #             else:
    #                 short_option_contracts += abs(contracts)

    # finally:
    #     portfolio.stop()
