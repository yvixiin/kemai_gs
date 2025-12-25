import os
import subprocess
import time

# 定义任务列表 (csv文件名, pipeline脚本名, 输出文件名, 缓存文件名)
TASKS = [
    ("冷冻火锅食品.csv", "ner_pipeline_frozen_hotpot.py", "ner_results_frozen_hotpot.csv", "ner_cache_frozen_hotpot.json"),
    ("冷冻包装肉类.csv", "ner_pipeline_frozen_meat.py", "ner_results_frozen_meat.csv", "ner_cache_frozen_meat.json"),
    ("冷冻包装水饺.csv", "ner_pipeline_frozen_dumplings.py", "ner_results_frozen_dumplings.csv", "ner_cache_frozen_dumplings.json"),
    ("冷冻包装面点_米制品.csv", "ner_pipeline_frozen_pastry_rice.py", "ner_results_frozen_pastry_rice.csv", "ner_cache_frozen_pastry_rice.json"),
    ("冷冻包装汤圆.csv", "ner_pipeline_frozen_tangyuan.py", "ner_results_frozen_tangyuan.csv", "ner_cache_frozen_tangyuan.json"),
    ("冷冻包装馄饨.csv", "ner_pipeline_frozen_wonton.py", "ner_results_frozen_wonton.csv", "ner_cache_frozen_wonton.json"),
    ("冷冻包装米_面速食.csv", "ner_pipeline_frozen_rice_noodle_instant.py", "ner_results_frozen_rice_noodle_instant.csv", "ner_cache_frozen_rice_noodle_instant.json"),
    ("冷冻包装水产.csv", "ner_pipeline_frozen_aquatic.py", "ner_results_frozen_aquatic.csv", "ner_cache_frozen_aquatic.json"),
    ("冷冻包装蔬菜.csv", "ner_pipeline_frozen_vegetables.py", "ner_results_frozen_vegetables.csv", "ner_cache_frozen_vegetables.json"),
    ("冷冻奶油_奶酪.csv", "ner_pipeline_frozen_dairy.py", "ner_results_frozen_dairy.csv", "ner_cache_frozen_dairy.json"),
    ("冷冻半成品配料_馅料.csv", "ner_pipeline_frozen_ingredients.py", "ner_results_frozen_ingredients.csv", "ner_cache_frozen_ingredients.json"),
    ("冷冻休闲食品.csv", "ner_pipeline_frozen_snack.py", "ner_results_frozen_snack.csv", "ner_cache_frozen_snack.json"),
]

BASE_CSV_DIR = r"..\category_csv"

def run_task(csv_file, script_file, output_file, cache_file):
    input_path = os.path.join(BASE_CSV_DIR, csv_file)
    print(f"--- Starting {csv_file} ---")
    
    # 检查输入文件是否存在
    if not os.path.exists(input_path):
        print(f"Error: Input file not found: {input_path}")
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
