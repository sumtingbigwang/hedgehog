# URL: https://www.interactivebrokers.com/campus/trading-lessons/python-receiving-market-data/

from ibapi.client import *
from ibapi.wrapper import *
import datetime
import time
import threading
from ibapi.ticktype import TickTypeEnum

port = 7497


class TestApp(EClient, EWrapper):
    def __init__(self):
        EClient.__init__(self, self)

    def nextValidId(self, orderId: OrderId):
        self.orderId = orderId
    
    def nextId(self):
        self.orderId += 1
        return self.orderId
    
    def error(self, reqId, errorCode, errorString, advancedOrderReject=""):
        print(f"reqId: {reqId}, errorCode: {errorCode}, errorString: {errorString}, orderReject: {advancedOrderReject}")
      
    def tickPrice(self, reqId, tickType, price, attrib):
        print(f"reqId: {reqId}, tickType: {TickTypeEnum.toStr(tickType)}, price: {price}, attrib: {attrib}")
        # ticktypes: /opt/anaconda3/envs/hedging/lib/python3.10/site-packages/ibapi/ticktype.py
      
    def tickSize(self, reqId, tickType, size):
        print(f"reqId: {reqId}, tickType: {TickTypeEnum.toStr(tickType)}, size: {size}")

    # can reqmarketdata string, news, generic, and even greeks? but how?


app = TestApp()
app.connect("127.0.0.1", port, 0)
threading.Thread(target=app.run).start()
time.sleep(1)

mycontract = Contract()
mycontract.symbol = "AAPL"
mycontract.secType = "STK"
mycontract.exchange = "SMART"
mycontract.currency = "USD"



# 1 real-time streaming data
# 2 frozen market data (from most recent close)
# 3 delayed (15-minute delay)
# 4 delayed frozen (yesterday's closing values)
# if subscribed to market data on a given instrument (meaning financial
# instrument like stock/option?)
# but request delayed mkt data,
# live market data is still returned
app.reqMarketDataType(3)
app.reqMktData(
    app.nextId(), # request ID, generated from nextId()
    mycontract, 
    "232", # "MARK_PRICE" from enum tickType
    False,
    False, 
    [])