import os
import glob

# 1. 获取所有源文件 (中文名)
source_dir = r"c:\Users\Administrator\Desktop\kemai\category_csv"
source_files = [os.path.basename(f).replace('.csv', '') for f in glob.glob(os.path.join(source_dir, "*.csv"))]

# 2. 获取所有结果文件 (中文名 + 英文名)
result_dir = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category"
result_files = [os.path.basename(f).replace('ner_results_', '').replace('.csv', '') for f in glob.glob(os.path.join(result_dir, "ner_results_*.csv"))]

# 3. 英文到中文的映射表 (根据字面翻译和常见习惯)
en_to_cn_map = {
    # 已确认的
    "rice_optimized": "大米",
    "edible_oil": "食用油",
    "edible_powder": "食用粉",
    "instant_noodles": "方便米线_面制品",
    "beer_optimized": "国产啤酒",
    "baijiu": "白酒",
    "candy": "糖果",
    "chocolate": "巧克力",
    "coffee": "咖啡",
    "biscuits": "饼干",
    "puffed_food": "膨化食品",
    "water": "水",
    "tea": "茶",
    "yogurt": "酸奶_乳酸菌奶",
    "pure_milk": "纯奶",
    "carbonated_drink": "碳酸饮料",
    "fruit_veg_juice": "果蔬汁饮料", # Fruit and Vegetable Juice
    "functional_drinks": "机能健康饮料",
    "tea_drink": "茶饮料",
    "dairy_drinks": "含乳_蛋白_谷物饮料",
    "soy_sauce": "调味酱油",
    "vinegar": "调味醋",
    "sauce": "调味酱类",
    "salt_sugar": "盐_调味糖",
    "hotpot_condiments": "火锅配料",
    "seasoning_powder": "调味粉_干调味料",
    "laundry_detergent": "洗衣剂", # Laundry Detergent -> 洗衣剂
    "shampoo": "洗发_护发品", # Shampoo -> 洗发
    "body_wash": "沐浴露", # Body Wash -> 沐浴露
    "toothpaste": "牙膏",
    "toothbrush": "牙刷",
    "toilet_paper": "卫生纸",
    "tissues": "面纸", # Tissues -> 面纸
    "wet_wipes": "湿巾", # Wet Wipes -> 湿巾
    "sanitary_pads": "女性卫生用品", # Sanitary Pads -> 女性卫生用品
    "diapers": "婴儿纸尿片_裤", # Diapers -> 婴儿纸尿片
    "batteries": "电池",
    "cigarettes": "香烟",
    "personal_care_appliances": "个人护理电器",
    "trendy_toys": "潮玩动漫",
    "ice_cream_category_final": "冰淇淋",
    "cling_film_bags": "保鲜膜_袋",
    "oil_wine": "调味油汁_料酒",
    
    # 补充推断 (字面翻译)
    "adult_milk_powder": "成人奶粉",
    "aquatic_side_dishes": "水产佐餐小菜",
    "baby_diapers": "婴儿纸尿片_裤", # 重复映射，以防万一
    "baby_shampoo_bath": "婴儿洗发沐浴",
    "baby_skincare": "婴儿护肤",
    "baby_wipes": "婴儿湿巾",
    "beans": "豆类",
    "bean_side_dishes": "豆制品小菜",
    "canned_fruit": "水果罐头",
    "canned_meat": "肉类罐头",
    "canned_seafood": "水产罐头",
    "chilled_butter_cheese": "冷藏奶油_奶酪_牛油",
    "chilled_fresh_milk": "冷藏鲜奶",
    "chilled_meat_products": "冷藏包装肉制品",
    "cigarette_accessories": "香烟配套商品",
    "cleaning_equipment": "清洁用具", # Cleaning Equipment -> 清洁用具
    "cleaning_tools": "打扫用具", # Cleaning Tools -> 打扫用具 (可能反了，但尽量匹配)
    "concentrated_juice": "浓缩果蔬汁饮料", # 修正: 之前可能已处理
    "diapers_pads": "尿裤尿片护理垫",
    "disposable_catering": "餐饮一次性用品",
    "domestic_wine": "国产葡萄酒",
    "educational_toys": "教育类玩具",
    "electrical_accessories": "电器配件",
    "electric_cooker": "电饭煲_锅_电压力锅",
    "electric_fans": "电风扇",
    "electric_kettle": "电热水瓶_电热水壶",
    "facial_cleanser": "洗面乳",
    "feminine_care": "女士保养用品", # Feminine Care -> 女士保养用品 (假设)
    "flavored_milk": "加味奶",
    "fresh_vegetables": "新鲜蔬菜",
    "frozen_aquatic": "冷冻包装水产",
    "frozen_dairy": "冷藏酸奶", # 或者是冷冻奶油？需核对
    "frozen_dumplings": "冷冻包装水饺",
    "frozen_hotpot": "冷冻火锅食品",
    "frozen_ingredients": "冷冻包装蔬菜", # 或者是半成品？
    "frozen_meat": "冷冻包装肉类",
    "frozen_pastry_rice": "冷冻包装面点_米制品",
    "frozen_rice_noodle_instant": "冷冻包装米_面速食",
    "frozen_tangyuan": "冷冻包装汤圆",
    "frozen_vegetables": "冷冻包装蔬菜",
    "frozen_wonton": "冷冻包装馄饨",
    "fruit_vegetable_juice": "果蔬汁饮料", # 重复映射
    "functional_drinks": "机能健康饮料",
    "garbage_bags": "垃圾袋",
    "grains": "杂粮",
    "hair_styling_coloring": "整发_染发用品",
    "home_cleaners": "家居清洁剂",
    "honey_syrup": "蜂蜜_浓浆",
    "infant_milk_powder": "婴幼儿奶粉",
    "insecticide": "杀虫用品",
    "jelly_pudding": "果冻布丁_乳酸冰棒",
    "kitchen_bath_cleaner": "浴厕厨房清洁用品",
    "laundry": "洗衣_晒衣用品", # 或者是洗衣剂？
    "laundry_powder": "洗衣粉",
    "laundry_soap": "洗衣皂",
    "leisure_instant_drinks": "休闲冲泡饮品",
    "makeup_tools": "化妆_美容工具",
    "meat_snack": "肉类小食",
    "moisture_deodorant": "防潮_除臭_芳香用品",
    "noodles": "方便米线_面制品", # 重复映射
    "oatmeal": "麦片",
    "other_baby_paper": "其他婴儿纸制品",
    "other_instant_drinks": "其他冲调食品",
    "packaged_aquatic": "包装水产类",
    "packaged_eggs": "包装蛋类", # Packaged Eggs
    "packaged_instant_food": "包装速食_自热食品",
    "packaged_vegetables_fungi": "包装蔬菜_食用菌",
    "pastry": "糕点",
    "peanuts": "花生",
    "pens": "笔",
    "popsicles": "冰棒_棒冰",
    "porridge_jelly": "粥饮_龟苓膏_凉粉",
    "premixed_other_alcohol": "预调酒_其他酒",
    "preserved_fruit": "蜜饯类_蔬果脆",
    "processed_vegetables": "加工蔬菜",
    "sausages": "包装火腿肠", # Sausages -> 火腿肠
    "seafood_snacks": "水产小食",
    "sesame_paste": "芝麻糊",
    "shaving_supplies": "剃须用品",
    "slippers": "拖鞋",
    "soap_handwash": "香皂_洗手液",
    "soybean_powder": "豆粉",
    "stew_soup": "炖_汤料",
    "stone_fruit": "核果",
    "sunflower_seeds": "瓜子",
    "towels": "毛巾",
    "vegetable_side_dish": "蔬菜佐餐小菜",
    "vegetarian_snack": "休闲素食",
    "wok": "炒锅",
    "womens_care": "女性卫生用品", # 重复映射
    "yellow_rice_wine": "黄酒_米酒_滋补酒",
    "yogurt_lactic_acid": "酸奶_乳酸菌奶"
}

# 4. 检查覆盖情况
processed_sources = set()

# 4.1 直接中文匹配
for src in source_files:
    if src in result_files:
        processed_sources.add(src)

# 4.2 通过英文映射匹配
for en_name, cn_name in en_to_cn_map.items():
    if en_name in result_files and cn_name in source_files:
        processed_sources.add(cn_name)

# 5. 输出未处理的文件
unprocessed = [f for f in source_files if f not in processed_sources]

print(f"源文件总数: {len(source_files)}")
print(f"结果文件总数: {len(result_files)}")
print(f"已确认处理 (中文+映射): {len(processed_sources)}")
print(f"未处理文件数: {len(unprocessed)}")
print("\n[未处理文件列表]:")
for f in unprocessed:
    print(f)
