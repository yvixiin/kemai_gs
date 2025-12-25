$categories = @(
    "包装干果类",
    "包装腌腊品",
    "冷冻休闲食品",
    "核桃粉",
    "食用冰",
    "儿童_学生奶粉",
    "冷冻包装蔬菜",
    "蔬菜罐头",
    "冷冻粽子",
    "进口烈酒",
    "浓缩果蔬汁饮料",
    "婴幼儿羊奶粉",
    "半成品配料",
    "营养品",
    "保健品",
    "冷冻奶油_奶酪",
    "冲调用糖",
    "国产浆果类",
    "冷冻包装水果",
    "孕产妇奶粉",
    "传统滋补品",
    "冷冻半成品配料_馅料",
    "冷藏饮品",
    "烘焙原料",
    "婴儿辅食"
)

$env:SILICONFLOW_API_KEY='sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot'

foreach ($cat in $categories) {
    # 尝试多种可能的后缀
    $possibleFiles = @(
        "c:\Users\Administrator\Desktop\kemai\category_csv\$cat.csv",
        "c:\Users\Administrator\Desktop\kemai\category_csv\${cat}类.csv"
    )
    
    $inputFile = ""
    foreach ($f in $possibleFiles) {
        if (Test-Path $f) {
            $inputFile = $f
            break
        }
    }
    
    # 特殊名称映射处理（如斜杠替换为下划线后需找回原文件）
    if (-not $inputFile) {
        $origCat = $cat -replace "_", "/"
        $f = "c:\Users\Administrator\Desktop\kemai\category_csv\$origCat.csv"
        if (Test-Path $f) {
            $inputFile = $f
        }
    }

    if ($inputFile) {
        $outputFile = "ner_pipelines_by_category/ner_results_$cat.csv"
        $cacheFile = "ner_pipelines_by_category/ner_cache_$cat.json"
        
        Write-Host "Processing $cat ..." -ForegroundColor Green
        python ner_pipelines_by_category/ner_pipeline_general_food.py "$inputFile" "$outputFile" "$cacheFile"
    } else {
        Write-Host "Warning: Input file for $cat not found." -ForegroundColor Yellow
    }
}
