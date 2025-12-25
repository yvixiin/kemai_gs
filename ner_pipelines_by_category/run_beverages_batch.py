
import os
import subprocess
import time

# Configuration
pipeline_script = "ner_pipeline_beverages.py"
tasks = [
    {
        "input": r"..\category_csv\茶饮料.csv",
        "output": "ner_results_tea_drink.csv",
        "cache": "ner_cache_beverages.json"
    },
    {
        "input": r"..\category_csv\碳酸饮料.csv",
        "output": "ner_results_carbonated_drink.csv",
        "cache": "ner_cache_beverages.json"
    },
    {
        "input": r"..\category_csv\机能健康饮料.csv",
        "output": "ner_results_functional_drink.csv",
        "cache": "ner_cache_beverages.json"
    },
    {
        "input": r"..\category_csv\含乳_蛋白_谷物饮料.csv",
        "output": "ner_results_dairy_drinks.csv",
        "cache": "ner_cache_beverages.json"
    },
    {
        "input": r"..\category_csv\果蔬汁饮料.csv",
        "output": "ner_results_fruit_veg_juice.csv",
        "cache": "ner_cache_beverages.json"
    },
    {
        "input": r"..\category_csv\纯果蔬汁饮料.csv",
        "output": "ner_results_pure_juice.csv",
        "cache": "ner_cache_beverages.json"
    },
    {
        "input": r"..\category_csv\浓缩果蔬汁饮料.csv",
        "output": "ner_results_concentrated_juice.csv",
        "cache": "ner_cache_beverages.json"
    }
]

def run_task(task):
    input_file = task["input"]
    output_file = task["output"]
    cache_file = task["cache"]
    
    print(f"\n[Batch] Processing {input_file} -> {output_file}...")
    
    # Check if input exists
    if not os.path.exists(os.path.abspath(input_file)):
        print(f"Error: Input file not found: {input_file}")
        return
    
    # Run the pipeline script
    cmd = ["python", pipeline_script, input_file, output_file, cache_file]
    
    try:
        subprocess.run(cmd, check=True)
        print(f"[Batch] Finished {input_file}.")
    except subprocess.CalledProcessError as e:
        print(f"[Batch] Error processing {input_file}: {e}")

if __name__ == "__main__":
    print(f"Starting batch processing of {len(tasks)} files using {pipeline_script}...")
    start_time = time.time()
    
    for task in tasks:
        run_task(task)
        
    elapsed = time.time() - start_time
    print(f"\nAll tasks completed in {elapsed:.1f}s.")
