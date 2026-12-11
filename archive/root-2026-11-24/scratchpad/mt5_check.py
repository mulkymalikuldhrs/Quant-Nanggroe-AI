import MetaTrader5 as mt5

print("module version:", mt5.__version__)
ok = mt5.initialize()
print("initialize:", ok)
print("last_error:", mt5.last_error())
ai = mt5.account_info()
print("account_info:", ai)
if ai:
    print("login:", ai.login)
    print("server:", ai.server)
    print("balance:", ai.balance)
    print("equity:", ai.equity)
    print("trade_allowed:", ai.trade_allowed)
    print("trade_mode:", ai.trade_mode)
    print("leverage:", ai.leverage)
    print("currency:", ai.currency)
    print("name:", ai.name)
symbols = mt5.symbols_total()
print("symbols_total:", symbols)
enabled = 0
disabled = 0
for s in (mt5.symbols_get() or []):
    tm = getattr(s, "trade_mode", None)
    if tm == 4:
        disabled += 1
    else:
        enabled += 1
print("enabled (trade_mode != 4):", enabled)
print("disabled (trade_mode == 4):", disabled)
mt5.shutdown()