
-- 1. 创建临时表，存储需要更新的 barcode
CREATE TEMPORARY TABLE `temp_barcodes_to_update` (
    `barcode` VARCHAR(50) NOT NULL,
    PRIMARY KEY (`barcode`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `temp_barcodes_to_update` (`barcode`)
SELECT `barcode` FROM `bigdata_main_data2`.`ner_key_product_info`;

-- 3. 更新美团数据 (type = 2)
-- 使用临时表关联 dim_third_item_barcode_20241203，只处理相关数据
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
INNER JOIN
    `temp_barcodes_to_update` t ON d.item_barcode = t.barcode
WHERE
    d.item_barcode IS NOT NULL AND d.item_barcode != '' AND d.type = 2
ON DUPLICATE KEY UPDATE
    `mt_item_name` = IF(VALUES(`mt_item_name`) IS NOT NULL AND VALUES(`mt_item_name`) != '', VALUES(`mt_item_name`), `mt_item_name`),
    `mt_category_id` = IF(VALUES(`mt_category_id`) IS NOT NULL AND VALUES(`mt_category_id`) != '', VALUES(`mt_category_id`), `mt_category_id`),
    `mt_category_name` = IF(VALUES(`mt_category_name`) IS NOT NULL AND VALUES(`mt_category_name`) != '', VALUES(`mt_category_name`), `mt_category_name`),
    `mt_brand_id` = IF(VALUES(`mt_brand_id`) IS NOT NULL AND VALUES(`mt_brand_id`) != '', VALUES(`mt_brand_id`), `mt_brand_id`),
    `mt_brand_name` = IF(VALUES(`mt_brand_name`) IS NOT NULL AND VALUES(`mt_brand_name`) != '', VALUES(`mt_brand_name`), `mt_brand_name`);

-- 4. 更新淘宝数据 (type = 3)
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
INNER JOIN
    `temp_barcodes_to_update` t ON d.item_barcode = t.barcode
WHERE
    d.item_barcode IS NOT NULL AND d.item_barcode != '' AND d.type = 3
ON DUPLICATE KEY UPDATE
    `tb_item_name` = IF(VALUES(`tb_item_name`) IS NOT NULL AND VALUES(`tb_item_name`) != '', VALUES(`tb_item_name`), `tb_item_name`),
    `tb_category_id` = IF(VALUES(`tb_category_id`) IS NOT NULL AND VALUES(`tb_category_id`) != '', VALUES(`tb_category_id`), `tb_category_id`),
    `tb_category_name` = IF(VALUES(`tb_category_name`) IS NOT NULL AND VALUES(`tb_category_name`) != '', VALUES(`tb_category_name`), `tb_category_name`),
    `tb_brand_id` = IF(VALUES(`tb_brand_id`) IS NOT NULL AND VALUES(`tb_brand_id`) != '', VALUES(`tb_brand_id`), `tb_brand_id`),
    `tb_brand_name` = IF(VALUES(`tb_brand_name`) IS NOT NULL AND VALUES(`tb_brand_name`) != '', VALUES(`tb_brand_name`), `tb_brand_name`);

DROP TEMPORARY TABLE IF EXISTS `temp_barcodes_to_update`;
