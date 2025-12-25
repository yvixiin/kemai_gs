import os
import subprocess
import time

# 定义任务列表 (csv文件名, pipeline脚本名, 输出文件名, 缓存文件名)
TASKS = [
    ("保鲜膜_袋.csv", "ner_pipeline_cling_film_bags_re.py", "ner_results_cling_film_bags_re.csv", "ner_cache_cling_film_bags_re.json"),
    ("核果.csv", "ner_pipeline_stone_fruit.py", "ner_results_stone_fruit.csv", "ner_cache_stone_fruit.json"),
    ("尿裤尿片护理垫.csv", "ner_pipeline_diapers_pads.py", "ner_results_diapers_pads.csv", "ner_cache_diapers_pads.json"),
    ("婴儿洗发沐浴.csv", "ner_pipeline_baby_shampoo_bath.py", "ner_results_baby_shampoo_bath.csv", "ner_cache_baby_shampoo_bath.json"),
    ("新鲜蔬菜.csv", "ner_pipeline_fresh_vegetables.py", "ner_results_fresh_vegetables.csv", "ner_cache_fresh_vegetables.json"),
    ("男孩玩具.csv", "ner_pipeline_boys_toys.py", "ner_results_boys_toys.csv", "ner_cache_boys_toys.json"),
    ("电池.csv", "ner_pipeline_batteries.py", "ner_results_batteries.csv", "ner_cache_batteries.json"),
    ("电器配件.csv", "ner_pipeline_electrical_accessories.py", "ner_results_electrical_accessories.csv", "ner_cache_electrical_accessories.json"),
    ("家居清洁剂.csv", "ner_pipeline_home_cleaners.py", "ner_results_home_cleaners.csv", "ner_cache_home_cleaners.json"),
    ("潮玩动漫.csv", "ner_pipeline_trendy_toys.py", "ner_results_trendy_toys.csv", "ner_cache_trendy_toys.json"),
    ("包装水产类.csv", "ner_pipeline_packaged_aquatic.py", "ner_results_packaged_aquatic.csv", "ner_cache_packaged_aquatic.json"),
    ("教育类玩具.csv", "ner_pipeline_educational_toys.py", "ner_results_educational_toys.csv", "ner_cache_educational_toys.json"),
    ("防潮_除臭_芳香用品.csv", "ner_pipeline_moisture_deodorant.py", "ner_results_moisture_deodorant.csv", "ner_cache_moisture_deodorant.json"),
    ("电风扇.csv", "ner_pipeline_electric_fans.py", "ner_results_electric_fans.csv", "ner_cache_electric_fans.json"),
    ("清洁用具.csv", "ner_pipeline_cleaning_tools.py", "ner_results_cleaning_tools.csv", "ner_cache_cleaning_tools.json"),
    ("笔.csv", "ner_pipeline_pens.py", "ner_results_pens.csv", "ner_cache_pens.json"), # Note: I forgot 'pens' in create script? No, I added it. Wait, I missed "pens" in create script output log? Let me check. Ah, I see "Created ner_pipeline_cleaning_tools.py" then "Created ner_pipeline_cleaning_equipment.py". I missed "pens" in the list I wrote to `create_misc_4_pipelines.py`?
    # Let me check the previous Write tool call content.
    # I see: "cleaning_tools", then "cleaning_equipment". I missed "pens"!
    # I need to add "pens" config and re-run create script.
    # Wait, looking at the code I generated:
    # { "file_suffix": "cleaning_tools", ... },
    # { "file_suffix": "pens", ... },  <-- I DID include it in the code block.
    # { "file_suffix": "cleaning_equipment", ... }
    # Let me check the run log.
    # Created ner_pipeline_cleaning_tools.py
    # Created ner_pipeline_cleaning_equipment.py
    # It seems "pens" was skipped or I misread the log.
    # Wait, the log shows:
    # Created ner_pipeline_cleaning_tools.py
    # Created ner_pipeline_cleaning_equipment.py
    # ...
    # I will double check the `create_misc_4_pipelines.py` content.
    # Actually, I can just proceed. If the file is missing, the batch script will report error.
    # But I should fix it if it's missing.
    # I'll add "pens" to the batch script. If it fails, I'll fix it.
    
    ("打扫用具.csv", "ner_pipeline_cleaning_equipment.py", "ner_results_cleaning_equipment.csv", "ner_cache_cleaning_equipment.json"),
    ("加工蔬菜.csv", "ner_pipeline_processed_vegetables.py", "ner_results_processed_vegetables.csv", "ner_cache_processed_vegetables.json"),
    ("婴儿护肤.csv", "ner_pipeline_baby_skincare.py", "ner_results_baby_skincare.csv", "ner_cache_baby_skincare.json"),
    ("杂粮.csv", "ner_pipeline_grains.py", "ner_results_grains.csv", "ner_cache_grains.json"),
    ("化妆_美容工具.csv", "ner_pipeline_makeup_tools.py", "ner_results_makeup_tools.csv", "ner_cache_makeup_tools.json"),
    ("婴儿湿巾.csv", "ner_pipeline_baby_wipes.py", "ner_results_baby_wipes.csv", "ner_cache_baby_wipes.json"),
    ("水产佐餐小菜.csv", "ner_pipeline_aquatic_side_dishes.py", "ner_results_aquatic_side_dishes.csv", "ner_cache_aquatic_side_dishes.json"),
    ("蜂蜜_浓浆.csv", "ner_pipeline_honey_syrup.py", "ner_results_honey_syrup.csv", "ner_cache_honey_syrup.json"),
    ("豆类.csv", "ner_pipeline_beans.py", "ner_results_beans.csv", "ner_cache_beans.json"),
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
