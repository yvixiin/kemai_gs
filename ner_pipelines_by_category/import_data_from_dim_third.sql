-- 从 dim_third_item_barcode_20241203 导入数据到 ner_key_product_info
-- 关联键：item_barcode -> barcode
-- source_type (type) 映射规则：
--   type = 2 (美团闪购) -> 填充 mt_ 相关字段
--   type = 3 (淘宝饿百) -> 填充 tb_ 相关字段
-- 字段映射：
--   item_barcode -> barcode
--   tpp_item_name -> mt_item_name / tb_item_name
--   tpp_category_id -> mt_category_id / tb_category_id
--   tpp_category_name -> mt_category_name / tb_category_name
--   tpp_brand_id -> mt_brand_id / tb_brand_id
--   tpp_brand_name -> mt_brand_name / tb_brand_name

-- 1. 导入/更新美团数据 (type = 2)
INSERT INTO `bigdata_main_data2`.`ner_key_product_info` (
    `barcode`,
    `mt_item_name`,
    `mt_category_id`,
    `mt_category_name`,
    `mt_brand_id`,
    `mt_brand_name`
)
SELECT
    d.item_barcode,
    d.tpp_item_name,
    d.tpp_category_id,
    d.tpp_category_name,
    d.tpp_brand_id,
    d.tpp_brand_name
FROM
    `bigdata_main_data2`.`dim_third_item_barcode_20241203` d
WHERE
    d.item_barcode IS NOT NULL AND d.item_barcode != '' AND d.type = 2
ON DUPLICATE KEY UPDATE
    `mt_item_name` = IF(VALUES(`mt_item_name`) IS NOT NULL AND VALUES(`mt_item_name`) != '', VALUES(`mt_item_name`), `mt_item_name`),
    `mt_category_id` = IF(VALUES(`mt_category_id`) IS NOT NULL AND VALUES(`mt_category_id`) != '', VALUES(`mt_category_id`), `mt_category_id`),
    `mt_category_name` = IF(VALUES(`mt_category_name`) IS NOT NULL AND VALUES(`mt_category_name`) != '', VALUES(`mt_category_name`), `mt_category_name`),
    `mt_brand_id` = IF(VALUES(`mt_brand_id`) IS NOT NULL AND VALUES(`mt_brand_id`) != '', VALUES(`mt_brand_id`), `mt_brand_id`),
    `mt_brand_name` = IF(VALUES(`mt_brand_name`) IS NOT NULL AND VALUES(`mt_brand_name`) != '', VALUES(`mt_brand_name`), `mt_brand_name`);

-- 2. 导入/更新淘宝数据 (type = 3)
INSERT INTO `bigdata_main_data2`.`ner_key_product_info` (
    `barcode`,
    `tb_item_name`,  
    `tb_category_id`,
    `tb_category_name`,
    `tb_brand_id`,
    `tb_brand_name`
)

SELECT
    d.item_barcode,
    d.tpp_item_name,
    d.tpp_category_id,
    d.tpp_category_name,
    d.tpp_brand_id,
    d.tpp_brand_name
FROM   
    `bigdata_main_data2`.`dim_third_item_barcode_20241203` d
WHERE
    d.item_barcode IS NOT NULL AND d.item_barcode != '' AND d.type = 3
ON DUPLICATE KEY UPDATE
    `tb_item_name` = IF(VALUES(`tb_item_name`) IS NOT NULL AND VALUES(`tb_item_name`) != '', VALUES(`tb_item_name`), `tb_item_name`),
    `tb_category_id` = IF(VALUES(`tb_category_id`) IS NOT NULL AND VALUES(`tb_category_id`) != '', VALUES(`tb_category_id`), `tb_category_id`),
    `tb_category_name` = IF(VALUES(`tb_category_name`) IS NOT NULL AND VALUES(`tb_category_name`) != '', VALUES(`tb_category_name`), `tb_category_name`),
    `tb_brand_id` = IF(VALUES(`tb_brand_id`) IS NOT NULL AND VALUES(`tb_brand_id`) != '', VALUES(`tb_brand_id`), `tb_brand_id`),
    `tb_brand_name` = IF(VALUES(`tb_brand_name`) IS NOT NULL AND VALUES(`tb_brand_name`) != '', VALUES(`tb_brand_name`), `tb_brand_name`);
