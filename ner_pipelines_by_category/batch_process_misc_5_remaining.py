
import subprocess
import time
import os
import sys

# List of tasks: (Input CSV, Pipeline Script, Output CSV, Cache File)
# These are the files identified as missing results from misc 5 batch
# Input files are located in ..\category_csv
TASKS = [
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
    ("浓缩果蔬汁饮料.csv", "ner_pipeline_concentrated_juice.py", "ner_results_concentrated_juice.csv", "ner_cache_concentrated_juice.json")
]

BASE_CSV_DIR = r"..\category_csv"

def run_task(csv_file, script_file, output_file, cache_file):
    input_path = os.path.join(BASE_CSV_DIR, csv_file)
    print(f"==================================================")
    print(f"Starting Task: {script_file}")
    print(f"Input: {input_path}")
    print(f"Output: {output_file}")
    print(f"==================================================")

    # Check if input file exists
    if not os.path.exists(input_path):
        print(f"Error: Input file '{input_path}' not found. Skipping...")
        return

    # Check if script exists
    if not os.path.exists(script_file):
        print(f"Error: Pipeline script '{script_file}' not found. Skipping...")
        return

    try:
        # Execute the pipeline script
        # The scripts expect: script.py input_file output_file cache_file
        cmd = [sys.executable, script_file, input_path, output_file, cache_file]
        start_time = time.time()
        result = subprocess.run(cmd, check=True)
        elapsed_time = time.time() - start_time
        
        print(f"Task finished in {elapsed_time:.2f} seconds.")
        
    except subprocess.CalledProcessError as e:
        print(f"Error executing {script_file}: {e}")
    except Exception as e:
        print(f"Unexpected error: {e}")

    print(f"--------------------------------------------------\n")
    # Small delay between tasks to be nice to the API
    time.sleep(2)

def main():
    print(f"Batch processing started for {len(TASKS)} remaining tasks...")
    
    for csv_file, script_name, output_csv, cache_file in TASKS:
        run_task(csv_file, script_name, output_csv, cache_file)
        
    print("All tasks completed.")

if __name__ == "__main__":
    main()
