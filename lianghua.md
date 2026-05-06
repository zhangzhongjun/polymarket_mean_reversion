# 策略描述

## 市场背景

Polymarket 上的 BTC Up/Down 5m 是一种二元期权市场。每个市场对应一个 5 分钟时间窗口，问题是："窗口结束时的 BTC 价格 ≥ 窗口开始时的价格吗？"

- 市场有两个代币：token_up（Yes/Up）和 token_down（No/Down）
- 每个代币价格范围 [0, 1]，代表市场对该方向的隐含概率
- 窗口结束时：获胜方代币结算为 $1.00，失败方代币结算为 $0.00
- 在结算前，代币可以在二级市场上自由买卖

## 核心策略逻辑

不赌最终结果，而是赚市场内部的价格波动。

**入场信号：**

```
price(token_x) <= entry_threshold  (e.g. 0.20)
```

**出场信号：**

```
case 1 (take profit): price(token_x) >= entry_price * (1 + profit_target)
                      e.g. buy@0.20 → sell@0.30 (+50%)

case 2 (stop loss):   price(token_x) <= entry_price * (1 - stop_loss_pct)
                      e.g. buy@0.20 → sell@0.12 (-40%)

case 3 (resolution):  窗口关闭，未触发 case1/2 → 按结算价收款
                      win:  pnl = (1.00 - 0.20) / 0.20 = +400%
                      lose: pnl = (0.00 - 0.20) / 0.20 = -100%
```

## 策略的隐含假设

1. **均值回归假设**：当某方向价格被压得很低（如 0.20），存在一定概率在 5 分钟窗口内反弹，不管最终结果如何
2. **BTC 肥尾假设**：BTC 短期走势比正态分布有更高的反转概率，使得"便宜方向"的真实概率 > 市场定价
3. **流动性假设**：能在目标价位实际成交（忽略滑点/买卖价差）

## 参数空间

| 参数 | 含义 | 待扫描值 |
|---|---|---|
| `entry_threshold` | 入场价格上限 | 0.10, 0.15, 0.20, 0.25, 0.30 |
| `profit_target` | 止盈幅度 | 30%, 50%, 75%, 100% |
| `stop_loss_pct` | 止损幅度 | None, 30%, 50% |

## 回测评估指标

- 胜率（win rate）
- 平均/中位数单笔收益（avg/median pnl%）
- 退出类型分布（止盈 / 止损 / 持有结算）
- 总收益（sum of pnl%）
- Sharpe ratio（如果可以计算时序）

## 输出示例

```
2026-05-05 18:47:00  BUY   100 shares [UP]    cost $100.00
2026-05-05 18:50:00  SETTLEMENT  outcome: UP    profit: +$200.00   (case 3: resolution win)

2026-05-05 18:57:00  BUY   100 shares [UP]    cost $100.00
2026-05-05 19:05:00  SETTLEMENT  outcome: DOWN  profit: -$200.00   (case 3: resolution lose)

2026-05-05 19:06:00  BUY   100 shares [UP]    cost $100.00
2026-05-05 19:08:00  CLOSE       take profit    profit: +$100.00   (case 1: take profit)
```

## 数据依赖
- **市场链接**: [BTC Up/Down 5m](https://polymarket.com/event/btc-updown-5m-1777977900)，请注意 1777977900 是市场的时间戳，表示 2026-05-05 18:45:00～18:50:00 的 btc 价格预测市场
- **数据源**：使用 ./.vscode/mcp.json 查询 polymarket openapi 接口信息
- **和polymarket交互**: 使用 https://github.com/Polymarket/py-clob-client-v2 这个 sdk

## 实现细节
- 使用 python 实现
- 依赖  https://github.com/Polymarket/py-clob-client-v2 这个 sdk
- 使用 uv 创建虚拟环境，在虚拟环境中工作
- there is no open api provided to list multiple BTC 5m markets.
- the slug is btc-updown-5m-{unix_timestamp} where the timestamp is the 5-minute window start. I'll calculate timestamps to generate slugs, fetch each by slug from Gamma API, and use the SDK for price history. Let me now write the correct implementation. 