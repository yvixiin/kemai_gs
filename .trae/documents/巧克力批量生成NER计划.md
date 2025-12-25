## 目标

- 先处理“巧克力.csv”，随后依次处理同一零食甜品序列中的文件（优先：糖果、饼干、果冻布丁），按既有规范批量生成NER结果。

## 返回字段（统一）

- 列顺序：`barcode`, `product_name`，随后：企业, 品牌, 子品牌/系列, 品类, 口味1, 口味2, 口味3, 加工工艺, 认证/标准, 特性1, 特性2, 特性3, 功能1, 功能2, 功能3, 设计类型, 套装/组合, 包装类型, 包装材质, 包装数量, 包装单位, 规格, 容量, 尺寸, 颜色, 材质, 产地, 等级, 纯度, 适用人群/对象, 场景, 型号。

## 识别与归类规则（沿用既有逻辑）

- 一词一用：不重复；若已属“品类”，不再抽为“口味”。
- 口味索引：按出现顺序填充至`口味1~3`，保持原文语义完整。
- 包装数量：只保留数字（如“30粒”→ 数量=30，单位=粒）。
- 规格：净含量（g、kg为主；对果冻布丁支持“g/杯”等）。
- 容量：固体场景留空；若明确液体容量再填（如饮品型果冻）。
- 纯度：若出现“≥x%可可固形物/高纯度”等，抽取到`纯度`；否则作为`特性`即可。
- 特性/功能：如“丝滑/减糖/送礼”等按定义填入。

## 批量处理顺序与对应脚本

1. 巧克力：`..\category_csv\巧克力.csv` → `ner_pipeline_chocolate.py` → `ner_results_chocolate.csv`
2. 糖果：`..\category_csv\糖果.csv` → `ner_pipeline_candy.py` → `ner_results_candy.csv`
3. 饼干：`..\category_csv\饼干.csv` → `ner_pipeline_biscuits.py` → `ner_results_biscuits.csv`
4. 果冻布丁：`..\category_csv\果冻布丁_乳酸冰棒.csv`（若需） → `ner_pipeline_jelly_pudding.py` → `ner_results_jelly_pudding.csv`

- 如需扩展到“膨化食品”等，其规则与字段不变，仅类别词表不同，可随后追加。

## 输出与缓存

- 输出：各脚本默认生成到`ner_pipelines_by_category`目录下的`ner_results_*.csv`。
- 缓存：命中同条则跳过调用；失败自动重试；并发受控提升速度。

## 运行方式

- 默认：直接运行各脚本（支持传参指定输入/输出/缓存）。
- 示例：`python ner_pipeline_chocolate.py ..\category_csv\巧克力.csv ner_results_chocolate.csv ner_cache_chocolate.json`。

## 待确认

- 字段集与列序是否按上面“统一字段”执行（全流程一致）？
- `纯度`：巧克力是否强制抽取可可含量到`纯度`，还是仅在出现时抽取？
- 顺序：是否采用“巧克力→糖果→饼干→果冻布丁”的顺序，或需微调？
- 输出路径：结果CSV是否统一放在`ner_pipelines_by_category`目录？

——确认后我将按上述顺序依次运行并生成对应CSV。