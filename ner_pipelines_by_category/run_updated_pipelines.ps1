
Write-Host "Starting NER Pipeline Execution..."

Write-Host "1. Running Domestic Wine Pipeline..."
python ner_pipeline_domestic_wine.py

Write-Host "2. Running Beer Pipeline..."
python ner_pipeline_beer_optimized.py

Write-Host "3. Running Instant Noodles Pipeline..."
python ner_pipeline_instant_noodles.py

Write-Host "4. Running Pastry Pipeline..."
python ner_pipeline_pastry.py

Write-Host "5. Running Sausages Pipeline..."
python ner_pipeline_sausages.py

Write-Host "6. Running Ice Cream Pipeline..."
python ner_pipeline_ice_cream.py

Write-Host "7. Running Cigarettes Pipeline..."
python ner_pipeline_cigarettes.py

Write-Host "8. Running Dairy Drinks Pipeline..."
python ner_pipeline_dairy_drinks.py

Write-Host "All pipelines finished."
