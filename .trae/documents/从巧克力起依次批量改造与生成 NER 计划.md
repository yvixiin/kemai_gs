## 目标

* 统一将未处理的 `ner_pipeline_*.py` 迁移到新字段架构：`flavor_1~3`、`attribute_1~3`、`function_1~3`，并新增统一的 `pack_material`；批量生成标准化 CSV。

## 字段架构（统一）

* enterprise, brand, sub\_brand, category

* flavor\_1, flavor\_2, flavor\_3（非食品禁用）

* process, certification

* attribute\_1, attribute\_2, attribute\_3

* function\_1, function\_2, function\_3

* design\_type, bundle\_type

* pack\_type, pack\_material, pack\_quantity, pack\_unit

* spec, capacity（食品固体留空）

* size, color, material, origin, grade, purity, target\_user, scene, model

* CSV 列序：`barcode`, `product_name` + `FIELD_MAP` 英文字段（统一）。

## 迁移与规范

* 旧字段迁移：

  * `flavor`→`flavor_1`；`extra_flavor`→`flavor_2/3`

  * `attribute`→`attribute_1`；`extra_attribute`→`attribute_2/3`

  * `functions`→`function_1`；`extra_functions`→`function_2/3`

* 新增 `pack_material`：仅在标题出现明确材料词（如“玻璃瓶/铝罐/可降解纸盒”）时抽取；否则留空。

* 删除 `category_input`：统一从所有脚本的 `OUTPUT_HEADER` 移除。

## 抽取与后处理

* 全覆盖、一词一用、原文提取、避免与“品类”冲突。

* 包装数量仅保留数字；对应单位抽到 `pack_unit`。

* 食品固体类：`capacity` 留空，净含量在 `spec`；液体/家清/电器保留容量/尺寸。

  <br />

## 品类差异策略

* 非食品（家清、电器、玩具、牙膏等）：统一禁用 `flavor_1~3`，香型/风味归入 `attribute_1~3`；保留自身有意义的 `capacity/size/model`。

* 食品/饮料：启用 `flavor_1~3`，并遵循品类优先与冲突规避。

## Prompt 与运行

* Prompt：品类声明→核心原则→字段定义（新架构）→Few-Shot→固定 JSON 模板（新字段集）。

* 参数：`temperature=0.0`，`response_format=json_object`，`max_tokens≈512`。

* 并发与重试：`CONCURRENCY=15`；限流/网络异常退避重试（3\~5次）。

## 已处理检测与自标记

* 初次扫描：若存在对应 `ner_results_*` 或 `ner_cache_*`，视为历史已运行。

* 自标记：在脚本顶部写入 `# 标识1 | 字段架构：三槽+pack_material | 已迁移日期`，未来跳过以此标记为唯一依据。

## 执行顺序

* 从 `ner_pipeline_chocolate.py` 起按文件名字典序依次：

  1. 扫描并为“已有结果”的脚本补加 `# 标识1`；
  2. 对无标记脚本执行迁移（字段、Prompt、OUTPUT\_HEADER 删除 `category_input`）、生成结果与缓存；
  3. 完成后写入 `# 标识1`。

## 已确认的要求

* 非食品统一禁用口味槽，香型/风味归入特性。

* 不保留任何脚本的 `category_input` 列，统一删除。

* `pack_material` 仅在出现明确材料词时抽取，缺失留空。

如无其他补充，我将按此计划开始逐脚本修改与生成。
