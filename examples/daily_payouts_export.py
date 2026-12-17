"""Demo script for `devrecall run`: exports today's payouts to Excel (needs pandas)."""
import pandas as pd

df = pd.DataFrame([{"merchant": "M-20931", "amount": 1180.00}])
df.to_excel("payouts.xlsx", index=False)
print("exported", len(df), "payouts")
