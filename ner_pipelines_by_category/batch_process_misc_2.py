import os
import subprocess
import time

# 定义任务列表 (csv文件名, pipeline脚本名, 输出文件名, 缓存文件名)
TASKS = [
    ("水产小食.csv", "ner_pipeline_seafood_snacks.py", "ner_results_seafood_snacks.csv", "ner_cache_seafood_snacks.json"),
    ("香皂_洗手液.csv", "ner_pipeline_soap_handwash.py", "ner_results_soap_handwash.csv", "ner_cache_soap_handwash.json"),
    ("麦片.csv", "ner_pipeline_oatmeal.py", "ner_results_oatmeal.csv", "ner_cache_oatmeal.json"),
    ("成人奶粉.csv", "ner_pipeline_adult_milk_powder.py", "ner_results_adult_milk_powder.csv", "ner_cache_adult_milk_powder.json"),
    ("女士保养用品.csv", "ner_pipeline_womens_care.py", "ner_results_womens_care.csv", "ner_cache_womens_care.json"),
    ("粥饮_龟苓膏_凉粉.csv", "ner_pipeline_porridge_jelly.py", "ner_results_porridge_jelly.csv", "ner_cache_porridge_jelly.json"),
    ("瓜子.csv", "ner_pipeline_sunflower_seeds.py", "ner_results_sunflower_seeds.csv", "ner_cache_sunflower_seeds.json"),
    ("洗衣皂.csv", "ner_pipeline_laundry_soap.py", "ner_results_laundry_soap.csv", "ner_cache_laundry_soap.json"),
    ("洗面乳.csv", "ner_pipeline_facial_cleanser.py", "ner_results_facial_cleanser.csv", "ner_cache_facial_cleanser.json"),
    ("冷藏奶油_奶酪_牛油.csv", "ner_pipeline_chilled_butter_cheese.py", "ner_results_chilled_butter_cheese.csv", "ner_cache_chilled_butter_cheese.json"),
    ("炖_汤料.csv", "ner_pipeline_stew_soup.py", "ner_results_stew_soup.csv", "ner_cache_stew_soup.json"),
    ("巧克力.csv", "ner_pipeline_chocolate.py", "ner_results_chocolate.csv", "ner_cache_chocolate.json"),
    ("花生.csv", "ner_pipeline_peanuts.py", "ner_results_peanuts.csv", "ner_cache_peanuts.json"),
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
        time.sleep(1) # 简单的冷却时间
    
    end_total = time.time()
    print(f"All tasks completed in {end_total - start_total:.2f} seconds.")

if __name__ == "__main__":
    main()
