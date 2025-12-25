import os
import subprocess
import time

# 定义任务列表 (csv文件名, pipeline脚本名, 输出文件名, 缓存文件名)
TASKS = [
    ("其他冲调食品.csv", "ner_pipeline_other_instant_drinks.py", "ner_results_other_instant_drinks.csv", "ner_cache_other_instant_drinks.json"),
    ("黄酒_米酒_滋补酒.csv", "ner_pipeline_yellow_rice_wine.py", "ner_results_yellow_rice_wine.csv", "ner_cache_yellow_rice_wine.json"),
    ("预调酒_其他酒.csv", "ner_pipeline_premixed_other_alcohol.py", "ner_results_premixed_other_alcohol.csv", "ner_cache_premixed_other_alcohol.json"),
    ("纯果蔬汁饮料.csv", "ner_pipeline_fruit_vegetable_juice.py", "ner_results_fruit_vegetable_juice.csv", "ner_cache_fruit_vegetable_juice.json"),
    ("咖啡.csv", "ner_pipeline_coffee.py", "ner_results_coffee.csv", "ner_cache_coffee.json"),
    ("婴幼儿奶粉.csv", "ner_pipeline_infant_milk_powder.py", "ner_results_infant_milk_powder.csv", "ner_cache_infant_milk_powder.json"),
    ("保鲜膜_袋.csv", "ner_pipeline_cling_film_bags.py", "ner_results_cling_film_bags.csv", "ner_cache_cling_film_bags.json"),
    ("个人护理电器.csv", "ner_pipeline_personal_care_appliances.py", "ner_results_personal_care_appliances.csv", "ner_cache_personal_care_appliances.json"),
    ("毛巾.csv", "ner_pipeline_towels.py", "ner_results_towels.csv", "ner_cache_towels.json"),
    ("休闲冲泡饮品.csv", "ner_pipeline_leisure_instant_drinks.py", "ner_results_leisure_instant_drinks.csv", "ner_cache_leisure_instant_drinks.json"),
    ("豆粉.csv", "ner_pipeline_soybean_powder.py", "ner_results_soybean_powder.csv", "ner_cache_soybean_powder.json"),
    ("包装速食_自热食品.csv", "ner_pipeline_packaged_instant_food.py", "ner_results_packaged_instant_food.csv", "ner_cache_packaged_instant_food.json"),
    ("肉类罐头.csv", "ner_pipeline_canned_meat.py", "ner_results_canned_meat.csv", "ner_cache_canned_meat.json"),
    ("水产罐头.csv", "ner_pipeline_canned_seafood.py", "ner_results_canned_seafood.csv", "ner_cache_canned_seafood.json"),
    ("拖鞋.csv", "ner_pipeline_slippers.py", "ner_results_slippers.csv", "ner_cache_slippers.json"),
    ("湿巾.csv", "ner_pipeline_wet_wipes.py", "ner_results_wet_wipes.csv", "ner_cache_wet_wipes.json"),
    ("芝麻糊.csv", "ner_pipeline_sesame_paste.py", "ner_results_sesame_paste.csv", "ner_cache_sesame_paste.json"),
    ("餐饮一次性用品.csv", "ner_pipeline_disposable_catering.py", "ner_results_disposable_catering.csv", "ner_cache_disposable_catering.json"),
]

BASE_CSV_DIR = r"..\category_csv"

def run_task(csv_file, script_file, output_file, cache_file):
    input_path = os.path.join(BASE_CSV_DIR, csv_file)
    print(f"--- Starting {csv_file} ---")
    
    # 检查输入文件是否存在
    if not os.path.exists(input_path):
        print(f"Error: Input file not found: {input_path}")
        return
    
    # 检查脚本文件是否存在
    if not os.path.exists(script_file):
        print(f"Error: Pipeline script not found: {script_file}")
        return

    cmd = ["python", script_file, input_path, output_file, cache_file]
    
    try:
        # 使用 subprocess.run 执行命令
        result = subprocess.run(cmd, check=True)
        print(f"--- Finished {csv_file} (Return Code: {result.returncode}) ---\n")
    except subprocess.CalledProcessError as e:
        print(f"--- Failed {csv_file} (Error: {e}) ---\n")

def main():
    start_total = time.time()
    for task in TASKS:
        run_task(*task)
        time.sleep(2) # 简单的冷却时间
    
    end_total = time.time()
    print(f"All tasks completed in {end_total - start_total:.2f} seconds.")

if __name__ == "__main__":
    main()
