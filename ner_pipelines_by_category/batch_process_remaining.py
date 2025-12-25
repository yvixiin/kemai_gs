
import subprocess
import time
import os
import sys

# List of tasks: (Input CSV, Pipeline Script, Output CSV, Cache File)
# These are the files identified as missing results
TASKS = [
    ("test_baby_diapers.csv", "ner_pipeline_baby_diapers.py", "ner_results_baby_diapers.csv", "ner_cache_baby_diapers.json"),
    ("test_bean_side_dishes.csv", "ner_pipeline_bean_side_dishes.py", "ner_results_bean_side_dishes.csv", "ner_cache_bean_side_dishes.json"),
    ("test_chilled_meat_products.csv", "ner_pipeline_chilled_meat_products.py", "ner_results_chilled_meat_products.csv", "ner_cache_chilled_meat_products.json"),
    ("test_cigarette_accessories.csv", "ner_pipeline_cigarette_accessories.py", "ner_results_cigarette_accessories.csv", "ner_cache_cigarette_accessories.json"),
    ("test_concentrated_juice.csv", "ner_pipeline_concentrated_juice.py", "ner_results_concentrated_juice.csv", "ner_cache_concentrated_juice.json"),
    ("test_domestic_wine.csv", "ner_pipeline_domestic_wine.py", "ner_results_domestic_wine.csv", "ner_cache_domestic_wine.json"),
    ("test_electric_cooker.csv", "ner_pipeline_electric_cooker.py", "ner_results_electric_cooker.csv", "ner_cache_electric_cooker.json"),
    ("test_electric_kettle.csv", "ner_pipeline_electric_kettle.py", "ner_results_electric_kettle.csv", "ner_cache_electric_kettle.json"),
    ("test_garbage_bags.csv", "ner_pipeline_garbage_bags.py", "ner_results_garbage_bags.csv", "ner_cache_garbage_bags.json"),
    ("test_hair_styling_coloring.csv", "ner_pipeline_hair_styling_coloring.py", "ner_results_hair_styling_coloring.csv", "ner_cache_hair_styling_coloring.json"),
    ("test_other_baby_paper.csv", "ner_pipeline_other_baby_paper.py", "ner_results_other_baby_paper.csv", "ner_cache_other_baby_paper.json"),
    ("test_packaged_vegetables_fungi.csv", "ner_pipeline_packaged_vegetables_fungi.py", "ner_results_packaged_vegetables_fungi.csv", "ner_cache_packaged_vegetables_fungi.json"),
    ("test_shaving_supplies.csv", "ner_pipeline_shaving_supplies.py", "ner_results_shaving_supplies.csv", "ner_cache_shaving_supplies.json"),
    ("test_tea.csv", "ner_pipeline_tea.py", "ner_results_tea.csv", "ner_cache_tea.json"),
    ("test_wok.csv", "ner_pipeline_wok.py", "ner_results_wok.csv", "ner_cache_wok.json")
]

def run_pipeline(input_csv, script_name, output_csv, cache_file):
    print(f"==================================================")
    print(f"Starting Task: {script_name}")
    print(f"Input: {input_csv}")
    print(f"Output: {output_csv}")
    print(f"==================================================")

    # Check if input file exists
    if not os.path.exists(input_csv):
        print(f"Error: Input file '{input_csv}' not found. Skipping...")
        return

    # Check if script exists
    if not os.path.exists(script_name):
        print(f"Error: Pipeline script '{script_name}' not found. Skipping...")
        return

    try:
        # Execute the pipeline script
        cmd = [sys.executable, script_name, input_csv, output_csv, cache_file]
        start_time = time.time()
        result = subprocess.run(cmd, check=True)
        elapsed_time = time.time() - start_time
        
        print(f"Task finished in {elapsed_time:.2f} seconds.")
        
    except subprocess.CalledProcessError as e:
        print(f"Error executing {script_name}: {e}")
    except Exception as e:
        print(f"Unexpected error: {e}")

    print(f"--------------------------------------------------\n")
    # Small delay between tasks to be nice to the API
    time.sleep(2)

def main():
    print(f"Batch processing started for {len(TASKS)} remaining tasks...")
    
    for input_csv, script_name, output_csv, cache_file in TASKS:
        run_pipeline(input_csv, script_name, output_csv, cache_file)
        
    print("All tasks completed.")

if __name__ == "__main__":
    main()
