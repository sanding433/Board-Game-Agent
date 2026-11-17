# 伯明翰行动指令

## 指令

直接写这一次行动。座位由当前轮到的玩家决定，写入日志时才记上。

```json
{ "type": "build" }
```

编号：

- `card_type`：卡牌类型，即牌面上印的内容。`location:伯明翰` 是地点牌，`industry:coal` 是产业牌，`industry:cotton/manufactured_goods` 是棉花或箱牌，`wild-location` 是百搭地点牌，`wild-industry` 是百搭产业牌。相同牌面是同一种类型。
- `location_id`：地点。`贝柏`、`伯明翰`、`特伦河畔伯顿`、`达德利`、`德比`、`伍拓希特尔`、`基德明斯特`、`坎诺克`、`考文垂`、`柯尔布鲁德尔`、`雷迪奇`、`利克`、`纳尼顿`、`史丹佛`、`斯东`、`斯托克`、`谭沃思`、`沃尔索尔`、`伍尔弗汉普顿`、`伍斯特`、`坎诺克农场`、`基德明斯特农场`。
- `slot`：该地点上的格子序号，从 0 起。
- `link_id`：一条线路。`canal:伯明翰--达德利` 或 `rail:伯明翰--达德利`。两端地名按编码顺序排列。
- `tile_id`：棋盘上的一块产业。`tile-1`。
- `merchant_id`：商人格。`格洛斯特/0` 这种「城市/序号」。城市为 `格洛斯特`、`诺丁汉`、`牛津`、`舒兹伯利`、`沃灵顿`。
- `industry`：产业种类。`coal` 煤、`iron` 铁、`brewery` 啤酒厂、`cotton` 棉花、`manufactured_goods` 箱、`pottery` 陶器。

## Build

```json
{
  "type": "build",
  "card_type": "location:伯明翰",
  "location_id": "伯明翰",
  "industry": "cotton",
  "slot": 0,
  "coal_ties": [{ "cube": 0, "tile_id": "tile-2" }],
  "iron": ["tile-4", "tile-9"]
}
```

- `type`：建造。
- `card_type`：打出的卡牌类型。
- `location_id`：建造地点。
- `industry`：建造的产业。
- `slot`：这个地点上的第几格，从 0 起。
- `coal_ties`：选中的煤矿。
- `cube`：第几份煤，从 0 起。
- `tile_id`：选中的那座煤矿。
- `iron`：取自铁厂的铁。每一项是一座铁厂，一份铁一个。

## Network

```json
{
  "type": "network",
  "card_type": "industry:coal",
  "links": ["rail:伯明翰--达德利", "rail:伍尔弗汉普顿--达德利"],
  "coal_ties": [{ "link": 0, "tile_id": "tile-2" }],
  "beer": [{ "kind": "brewery", "tile_id": "tile-8" }]
}
```

- `type`：连接。
- `card_type`：打出的卡牌类型。
- `links`：放下的线路，按顺序。每人场上同时存在的连接不能超过 14 条。
- `coal_ties`：选中的煤矿。
- `link`：`links` 里的第几条，从 0 起。
- `tile_id`：选中的那座煤矿，或啤酒所在的啤酒厂。
- `beer`：喝掉的啤酒。
- `kind`：`brewery`，啤酒厂。

## Develop

```json
{
  "type": "develop",
  "card_type": "location:史丹佛",
  "industries": ["coal", "iron"],
  "iron": ["tile-4", "tile-9"]
}
```

- `type`：研发。
- `card_type`：打出的卡牌类型。
- `industries`：移除的产业，按顺序。
- `iron`：取自铁厂的铁。每一项是一座铁厂，一份铁一个。

## Sell

```json
{
  "type": "sell",
  "card_type": "wild-location",
  "sales": [
    {
      "tile_id": "tile-15",
      "merchant_id": "格洛斯特/0",
      "beer": [
        { "kind": "brewery", "tile_id": "tile-8" },
        { "kind": "merchant" }
      ],
      "bonus_industry": "iron"
    }
  ]
}
```

- `type`：出售。
- `card_type`：打出的卡牌类型。
- `sales`：出售的各笔，按顺序。
- `tile_id`：出售的那块产业。
- `merchant_id`：卖给的商人。
- `beer`：喝掉的啤酒，按顺序。
- `kind`：`brewery` 是啤酒厂，`merchant` 是商人啤酒。
- `tile_id`（在 `beer` 里）：啤酒所在的啤酒厂。
- `bonus_industry`：格洛斯特奖励移除的产业。

## Loan

```json
{ "type": "loan", "card_type": "industry:iron" }
```

- `type`：贷款。
- `card_type`：打出的卡牌类型。

## Scout

```json
{ "type": "scout", "card_types": ["industry:coal", "industry:coal", "location:史丹佛"] }
```

- `type`：侦查。
- `card_types`：弃掉的三张牌的类型。

## Liquidate

回合结束时付不起负收入，并且场上还有自己的产业，引擎不会代选。轮到该玩家提交：

```json
{ "type": "liquidate", "tile_ids": ["tile-2"] }
```

- `type`：抵债。
- `tile_ids`：拆掉的产业。半价（向下取整）加上手头的钱必须够付；不够时只能把该玩家的产业全部拆掉，差额再扣胜利分。

## Pass

```json
{ "type": "pass", "card_type": "location:德比" }
```

- `type`：跳过。
- `card_type`：弃掉的卡牌类型。
