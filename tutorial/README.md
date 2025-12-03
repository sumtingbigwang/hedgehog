---
author: Tyler Yang
last modified: July 17th, 2025
---
# Notes from TWS Tutorials

Two main classes handle communication between API program and TWS/IBGateway
- Eclient: outgoing messages
- Ewrapper: incoming messages

Use the right port (4002 for IBGateway paper trade)

Might have to do some concurrency stuff and threading?

For error message filtering, can look at the error string and ignore anything that includes "is OK"
