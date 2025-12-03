---
author: Tyler Yang
last modified: July 17th, 2025
---

# Delta-Gamma Hedge
To hedge a short call $f$ using hedging call $f_2$, 
Solve:
$$\begin{align*}
-N \times f + n_1 \times S + n_2 \times f_2 - B &= 0 \\
-N \times \Delta + n_1 + n_2 \times \Delta_2 &= 0 \\
-N \times \Gamma + 0 + n_2 \times \Gamma_2 &= 0
\end{align*}$$