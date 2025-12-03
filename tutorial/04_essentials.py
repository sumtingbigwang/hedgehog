# URL: https://www.interactivebrokers.com/campus/trading-lessons/essential-components-of-tws-api-programs/

from ibapi.client import EClient
from ibapi.wrapper import EWrapper
import time
import threading
import json

class TestApp(EClient, EWrapper):
  def __init__(self):
    EClient.__init__(self, self)
  

  """
  To receive orderIds from EWrapper, 
  gets the next valid order ID and retains valid sessions IDs
  throughout the day to prevent duplicate values
  """
  def nextValidId(self, orderId):
    self.orderId = orderId
  
  def nextId(self):
    """
    Only retaining the job
    """
    self.orderId += 1
    """
    maintain an orderId throughout future requests and return the order ID to our request
  
    NOTE: this is basically just when we make trade orders, we want to assign some aribtrary ID number to them
    for future reference.
    """
    return self.orderId
  
  def currentTime(self, time):
    # current epoch time from TWS
    # NOTE: epoch time is a single integer time representing current timestamp in milliseconds
    # can use print(datetime.datetime.fromtimestamp(int(timeStamp))) to convert to human readable
    # connection time
    # between EClient.reqCurrentTime and EWrapper.currentTime
    # NOTE: pattern, one request -> one or more async responses
    print(time)

  def error(
      self, 
      reqId, 
      errorCode, 
      errorString, 
      advancedOrderRejectJson=""):
    if (errorString.find("is OK") != -1):
        return
    print(f"reqId: {reqId}, \
          errorCode: {errorCode},\
          errorString: {errorString}, \
          orderReject: {json.dumps(advancedOrderRejectJson)}")

app = TestApp()



# Host, Port, Client ID
# Host can just be "localhost"
# Client ID is arbitrary as long as we don't reuse it across multiple connections
app.connect("127.0.0.1", 4002, 0)
# app.connect("localhost", 7497, 0)

threading.Thread(target=app.run).start()
"""
Allow object to instantiate before we send our requests. This value
depends on the internal machine and can be tweaked as necessary
"""
time.sleep(1)

# NOTE: example code
# for i in range(0,5):
#   print(app.nextId())
app.reqCurrentTime()

# NOTE: if connection succeeds, it can be seen on IBKR gateway