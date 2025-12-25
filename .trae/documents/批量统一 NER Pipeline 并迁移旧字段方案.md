## 未更新清单范围
- 约 40+ 个 `ner_pipeline_*.py` 未包含新字段标志（`flavor_1/attribute_1/function_1`）
- 核心待改：`ner_pipeline_non_food.py`、`ner_pipeline_durable.py`、饮品/粮油调味/婴童/个护家清/休闲/农产等分组脚本
- 工具依赖：`merge_results.py`、`export_cache_to_csv.py`（需移除对 `category_input` 的假设）

## 统一修改项
- 移除 `category_input` 并统一 `OUTPUT_HEADER = ["barcode", "product_name"] + list(FIELD_MAP.values())`
- Prompt删除“参考分类/{category_input}”，套用新字段JSON模板
- 字段迁移：
  - `flavor→flavor_1`；`extra_flavor→flavor_2/3`
  - `attribute→attribute_1`；`extra_attribute→attribute_2/3`
  - `functions→function_1`；`extra_functions→function_2/3`
- 新增抽取：`pack_material`（有明确材料词时填入）
- 非食品策略：禁用 `flavor_1~3`，香型归 `attribute_1~3`
- 后处理：`pack_quantity`数字化；食品固体 `capacity` 置空

## 执行批次
- 批次1：非食品总揽与工具脚本（`non_food.py`、`durable.py`、`merge_results.py`、`export_cache_to_csv.py`）
- 批次2：饮品与粮油调味（统一迁移与校验）
- 批次3：婴童与个护家清
- 批次4：休闲与农产主食

## 验证
- 每批抽样 20–50 条，检查：字段覆盖率、非食品禁用口味、生效的后处理、输出列一致
- 生成 `ner_results_*.csv` 与差异摘要，问题即时回滚修正

确认后我将从批次1开始实施并给出首批产出。