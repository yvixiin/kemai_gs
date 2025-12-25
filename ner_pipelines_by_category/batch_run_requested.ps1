$base_csv = "..\category_csv"

Write-Host "Starting batch processing..."

# 1. Makeup Tools
Write-Host "Running ner_pipeline_makeup_tools.py..."
python ner_pipeline_makeup_tools.py "$base_csv\化妆_美容工具.csv" "ner_results_makeup_tools.csv" "ner_cache_makeup_tools.json"

# 2. Cleaning Tools
Write-Host "Running ner_pipeline_cleaning_tools.py..."
python ner_pipeline_cleaning_tools.py "$base_csv\清洁用具.csv" "ner_results_cleaning_tools.csv" "ner_cache_cleaning_tools.json"

# 3. Towels
Write-Host "Running ner_pipeline_towels.py..."
python ner_pipeline_towels.py "$base_csv\毛巾.csv" "ner_results_towels.csv" "ner_cache_towels.json"

# 4. Baby Shampoo Bath
Write-Host "Running ner_pipeline_baby_shampoo_bath.py..."
python ner_pipeline_baby_shampoo_bath.py "$base_csv\婴儿洗发沐浴.csv" "ner_results_baby_shampoo_bath.csv" "ner_cache_baby_shampoo_bath.json"

# 5. Baby Wipes
Write-Host "Running ner_pipeline_baby_wipes.py..."
python ner_pipeline_baby_wipes.py "$base_csv\婴儿湿巾.csv" "ner_results_baby_wipes.csv" "ner_cache_baby_wipes.json"

# 6. Batteries
Write-Host "Running ner_pipeline_batteries.py..."
python ner_pipeline_batteries.py "$base_csv\电池.csv" "ner_results_batteries.csv" "ner_cache_batteries.json"

# 7. Pens
Write-Host "Running ner_pipeline_pens.py..."
python ner_pipeline_pens.py "$base_csv\笔.csv" "ner_results_pens.csv" "ner_cache_pens.json"

Write-Host "Batch processing completed."
