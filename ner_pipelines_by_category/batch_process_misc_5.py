import os
import subprocess
import time

# 定义任务列表 (csv文件名, pipeline脚本名, 输出文件名, 缓存文件名)
TASKS = [
    ("教育类玩具.csv", "ner_pipeline_educational_toys.py", "ner_results_educational_toys.csv", "ner_cache_educational_toys.json"),
    ("包装水产类.csv", "ner_pipeline_packaged_aquatic.py", "ner_results_packaged_aquatic.csv", "ner_cache_packaged_aquatic.json"),
    ("打扫用具.csv", "ner_pipeline_cleaning_equipment.py", "ner_results_cleaning_equipment.csv", "ner_cache_cleaning_equipment.json"),
    ("笔.csv", "ner_pipeline_pens.py", "ner_results_pens.csv", "ner_cache_pens.json"),
    ("化妆_美容工具.csv", "ner_pipeline_makeup_tools.py", "ner_results_makeup_tools.csv", "ner_cache_makeup_tools.json"),
    ("电热水瓶_电热水壶.csv", "ner_pipeline_electric_kettle.py", "ner_results_electric_kettle.csv", "ner_cache_electric_kettle.json"),
    ("茶.csv", "ner_pipeline_tea.py", "ner_results_tea.csv", "ner_cache_tea.json"),
    ("垃圾袋.csv", "ner_pipeline_garbage_bags.py", "ner_results_garbage_bags.csv", "ner_cache_garbage_bags.json"),
    ("香烟配套商品.csv", "ner_pipeline_cigarette_accessories.py", "ner_results_cigarette_accessories.csv", "ner_cache_cigarette_accessories.json"),
    ("豆制品小菜.csv", "ner_pipeline_bean_side_dishes.py", "ner_results_bean_side_dishes.csv", "ner_cache_bean_side_dishes.json"),
    ("炒锅.csv", "ner_pipeline_wok.py", "ner_results_wok.csv", "ner_cache_wok.json"),
    ("婴儿纸尿片_裤.csv", "ner_pipeline_baby_diapers.py", "ner_results_baby_diapers.csv", "ner_cache_baby_diapers.json"),
    ("国产葡萄酒.csv", "ner_pipeline_domestic_wine.py", "ner_results_domestic_wine.csv", "ner_cache_domestic_wine.json"),
    ("剃须用品.csv", "ner_pipeline_shaving_supplies.py", "ner_results_shaving_supplies.csv", "ner_cache_shaving_supplies.json"),
    ("电饭煲_锅_电压力锅.csv", "ner_pipeline_electric_cooker.py", "ner_results_electric_cooker.csv", "ner_cache_electric_cooker.json"),
    ("整发_染发用品.csv", "ner_pipeline_hair_styling_coloring.py", "ner_results_hair_styling_coloring.csv", "ner_cache_hair_styling_coloring.json"),
    ("其他婴儿纸制品.csv", "ner_pipeline_other_baby_paper.py", "ner_results_other_baby_paper.csv", "ner_cache_other_baby_paper.json"),
    ("冷藏包装肉制品.csv", "ner_pipeline_chilled_meat_products.py", "ner_results_chilled_meat_products.csv", "ner_cache_chilled_meat_products.json"),
    ("包装蔬菜_食用菌.csv", "ner_pipeline_packaged_vegetables_fungi.py", "ner_results_packaged_vegetables_fungi.csv", "ner_cache_packaged_vegetables_fungi.json"),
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
