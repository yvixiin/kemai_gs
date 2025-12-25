# 剩余9个文件的批处理脚本

$env:SILICONFLOW_API_KEY='sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot'

# 1. 食品类 (ner_pipeline_general_food.py)
$food_cats = @(
    "休闲即食蛋类",
    "冷藏加工半成品",
    "包装加工蛋类",
    "包装煮食米面_粉_制品",
    "纯果蔬汁饮料"
)

foreach ($cat in $food_cats) {
    # 尝试查找文件 (处理下划线可能被替换为斜杠的情况)
    $f = "c:\Users\Administrator\Desktop\kemai\category_csv\$cat.csv"
    if (-not (Test-Path $f)) {
        $f = "c:\Users\Administrator\Desktop\kemai\category_csv\$($cat -replace '_', '/').csv"
    }

    if (Test-Path $f) {
        $out = "ner_pipelines_by_category/ner_results_$cat.csv"
        $cache = "ner_pipelines_by_category/ner_cache_$cat.json"
        Write-Host "Processing Food: $cat" -ForegroundColor Green
        python ner_pipelines_by_category/ner_pipeline_general_food.py "$f" "$out" "$cache"
    } else {
        Write-Host "Missing: $cat" -ForegroundColor Red
    }
}

# 2. 非食品类 (ner_pipeline_general_non_food.py)
$non_food_cats = @(
    "学生用品",
    "洗衣剂",
    "男孩玩具",
    "面纸"
)

foreach ($cat in $non_food_cats) {
    # 尝试查找文件
    $f = "c:\Users\Administrator\Desktop\kemai\category_csv\$cat.csv"
    if (-not (Test-Path $f)) {
        $f = "c:\Users\Administrator\Desktop\kemai\category_csv\$($cat -replace '_', '/').csv"
    }

    if (Test-Path $f) {
        $out = "ner_pipelines_by_category/ner_results_$cat.csv"
        $cache = "ner_pipelines_by_category/ner_cache_$cat.json"
        Write-Host "Processing Non-Food: $cat" -ForegroundColor Cyan
        python ner_pipelines_by_category/ner_pipeline_general_non_food.py "$f" "$out" "$cache"
    } else {
        Write-Host "Missing: $cat" -ForegroundColor Red
    }
}
