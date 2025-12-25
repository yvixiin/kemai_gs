import os
import subprocess
import time

# 定义任务列表 (csv文件名, pipeline脚本名, 输出文件名, 缓存文件名)
TASKS = [
    ("加味奶.csv", "ner_pipeline_flavored_milk.py", "ner_results_flavored_milk.csv", "ner_cache_flavored_milk.json"),
    ("冷藏鲜奶.csv", "ner_pipeline_chilled_fresh_milk.py", "ner_results_chilled_fresh_milk.csv", "ner_cache_chilled_fresh_milk.json"),
    ("酸奶_乳酸菌奶.csv", "ner_pipeline_yogurt_lactic_acid.py", "ner_results_yogurt_lactic_acid.csv", "ner_cache_yogurt_lactic_acid.json"),
    ("牙刷.csv", "ner_pipeline_toothbrush.py", "ner_results_toothbrush.csv", "ner_cache_toothbrush.json"),
    ("调味醋.csv", "ner_pipeline_vinegar.py", "ner_results_vinegar.csv", "ner_cache_vinegar.json"),
    ("盐_调味糖.csv", "ner_pipeline_salt_sugar.py", "ner_results_salt_sugar.csv", "ner_cache_salt_sugar.json"),
    ("蜜饯类_蔬果脆.csv", "ner_pipeline_preserved_fruit.py", "ner_results_preserved_fruit.csv", "ner_cache_preserved_fruit.json"),
    ("火锅配料.csv", "ner_pipeline_hotpot_condiments.py", "ner_results_hotpot_condiments.csv", "ner_cache_hotpot_condiments.json"),
    ("果冻布丁_乳酸冰棒.csv", "ner_pipeline_jelly_pudding.py", "ner_results_jelly_pudding.csv", "ner_cache_jelly_pudding.json"),
    ("水果罐头.csv", "ner_pipeline_canned_fruit.py", "ner_results_canned_fruit.csv", "ner_cache_canned_fruit.json"),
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
