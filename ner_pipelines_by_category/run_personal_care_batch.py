
import os
import subprocess
import time

# Configuration
pipeline_script = "ner_pipeline_personal_care.py"
tasks = [
    {
        "input": r"..\category_csv\洗发_护发品.csv",
        "output": "ner_results_shampoo_haircare.csv",
        "cache": "ner_cache_personal_care.json"
    },
    {
        "input": r"..\category_csv\沐浴露.csv",
        "output": "ner_results_body_wash.csv",
        "cache": "ner_cache_personal_care.json"
    },
    {
        "input": r"..\category_csv\香皂_洗手液.csv",
        "output": "ner_results_soap_handwash.csv",
        "cache": "ner_cache_personal_care.json"
    },
    {
        "input": r"..\category_csv\婴儿洗发沐浴.csv",
        "output": "ner_results_baby_wash.csv",
        "cache": "ner_cache_personal_care.json"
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
